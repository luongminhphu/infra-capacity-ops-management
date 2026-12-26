"""Staged upgrade plan, DB side (N2): one source of numbers for the page and the PDF / Excel after it. Reads the database only (rule 1:
nothing is called on the infrastructure); the only writes are the plan tables and, on request, maintenance windows (events/sla)."""
import datetime as dt
import json
from collections import defaultdict
from contextlib import contextmanager
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..config import get_settings
from ..collectors.locks import SourceBusy, source_lock
from ..shared.identity import usable_serial
from ..shared.levels import LEVEL_RANK
from ..timeutil import iso_tree
from ..vlcm import service as vlcm_service
from . import calc
from .models import ITEM_STATES, PLAN_SCOPES, RolloutItem, RolloutPlan

DEFAULTS = {"minutesPerHost": 90, "maxPerNight": 4, "pilot": True}
RUNBOOK = {
    "esxi": ["Kiểm tra backup gần nhất của các VM trên host và sự cố đang mở.",
             "Đưa host vào maintenance mode, chờ DRS chuyển hết VM (cluster giữ đủ chỗ cho đợt này).",
             "Cập nhật ESXi tới build đích bằng vLCM / image profile của đơn vị.",
             "Khởi động lại, kiểm tra host kết nối lại vCenter và thoát maintenance mode.",
             "Host theo image vLCM: chạy Check compliance trên cluster trước khi bắt đầu và sau khi xong — ICO chỉ đọc kết quả gần nhất, không tự chạy.",
             "Đánh dấu host trong kế hoạch; ICO tự xác nhận khi lần đồng bộ sau thấy build mới."],
    "firmware": ["Kiểm tra backup gần nhất của các VM trên host và sự cố đang mở.",
                 "Đưa host vào maintenance mode, chờ DRS chuyển hết VM.",
                 "Cập nhật firmware các linh kiện trong danh sách đích bằng OME / iDRAC.",
                 "Khởi động lại, kiểm tra host kết nối lại vCenter và thoát maintenance mode.",
                 "Host có gói hỗ trợ phần cứng (HSP) trong image vLCM: chạy Check compliance trên cluster trước và sau — ICO chỉ đọc kết quả gần nhất, không tự chạy.",
                 "Firmware do OME đọc lại sau tối đa {hours} giờ: xác nhận firmware có độ trễ, xem “firmware đo lúc”."],
}


def _runbook(scope: str, hours: int) -> List[str]:
    steps = RUNBOOK["esxi"] if scope == "esxi" else RUNBOOK["firmware"]
    if scope == "both":
        steps = RUNBOOK["firmware"][:2] + ["Cập nhật firmware linh kiện trong danh sách đích bằng OME / iDRAC.", "Cập nhật ESXi tới build đích."] + RUNBOOK["firmware"][3:]
    return [s.format(hours=hours) for s in steps]


# ---------------------------------------------------------------- inputs (read once)
def _vc_keys() -> List[str]:
    return sorted(c.key for c in get_settings().vmware_vcenters())


class Inputs:
    """Everything a plan needs from the database, read once per request."""

    def __init__(self, db: Session, now: dt.datetime, light: bool = False, extra_tags: Any = ()):
        """`light`: hosts + firmware only (progress of a plan), no VMs / health / datastores / vSAN / policy / VMSA / EoGS.
        `extra_tags`: service tags of plan items whose host may be gone."""
        from .. import data_access
        from ..baseline.service import placement
        from ..cmdb.registry import chunks
        from ..hardware.models import HwDeviceState, HwFirmwareState, HwSourceState
        from ..lifecycle import service as lifecycle
        from ..models import DatastoreState, HostHealthState
        from ..spend.fiscal import today_vn
        from ..correlation.models import NetIface
        st, keys = get_settings(), _vc_keys()
        self.now, self.today, self.ome_hours, self.keys = now, today_vn(now), st.ome_inventory_hours, keys
        self.vlcm = vlcm_service.rows(db, keys, now)
        self.hosts, self.vms, _ = data_access.get_latest_combined(db, keys, include_import=False)
        self.health, self.datastores, self.policy, self.vmsa, self.eogs, self.vsan, self.facts = {}, {}, None, [], [], set(), {}
        if light:
            self.vms = []
        else:
            self.health = {(vc, h): {"maintenance": m, "connection": c} for vc, h, m, c in
                           db.query(HostHealthState.vcenter_key, HostHealthState.host, HostHealthState.maintenance, HostHealthState.connection)
                           .filter(HostHealthState.vcenter_key.in_(keys or [""]))}
            self.datastores = {(vc, n): {"hostCount": hc, "vmCount": vmc} for vc, n, hc, vmc in
                               db.query(DatastoreState.vcenter_key, DatastoreState.name, DatastoreState.host_count, DatastoreState.vm_count)
                               .filter(DatastoreState.vcenter_key.in_(keys or [""]))}
            self.facts = placement(db, keys, now)
            self.policy = data_access.get_effective_policy(db, st)
            self.vmsa, self.eogs = lifecycle.vmsa_rows(db), [e for e in lifecycle.eogs_rows(db) if e["product"] == "esxi"]
            self.vsan = {(k, ref) for k, ref in db.query(NetIface.source_key, NetIface.owner_ref)
                         .filter(NetIface.role == "vsan", NetIface.owner_kind == "host", NetIface.source_kind == "vcenter")}
        self.tags = {(h["vcenterKey"], h["host"]): usable_serial(h.get("serial")) for h in self.hosts}
        count: Dict[str, int] = defaultdict(int)
        for t in self.tags.values():
            count[t] += 1
        # a serial seen on two hosts (cloned image, board swap) is no identity: those hosts match by (vCenter, name)
        self.by_serial = {t: h for h in self.hosts for t in [self.tag_of(h)] if t and count[t] == 1}
        self.by_name = {(h["vcenterKey"], h["host"]): h for h in self.hosts}
        self.by_vc: Dict[Any, Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]] = {}
        for h in self.hosts:
            self.by_vc.setdefault(h["vcenterKey"], ([], []))[0].append(h)
        for v in self.vms:
            if v.get("vcenterKey") in self.by_vc:
                self.by_vc[v["vcenterKey"]][1].append(v)
        self.fw: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        tags = sorted({t for t in self.tags.values() if t} | {t for t in extra_tags if t})
        for part in chunks(tags):
            q = (db.query(HwDeviceState.service_tag, HwFirmwareState.source_key, HwFirmwareState.device_id, HwFirmwareState.component,
                          HwFirmwareState.version, HwFirmwareState.baseline_version, HwFirmwareState.compliance, HwFirmwareState.captured_at)
                 .join(HwDeviceState, (HwDeviceState.source_key == HwFirmwareState.source_key) & (HwDeviceState.device_id == HwFirmwareState.device_id))
                 .filter(HwDeviceState.service_tag.in_(part)).order_by(HwFirmwareState.component))
            for tag, sk, dev, comp, ver, base, comp_state, at in q:
                self.fw[tag].append({"sourceKey": sk, "deviceId": dev, "component": comp, "version": ver, "baselineVersion": base,
                                     "compliance": comp_state, "capturedAt": at})
        self.fw_ok = {k: e is None and ok is not None for k, e, ok in db.query(HwSourceState.source_key, HwSourceState.last_error, HwSourceState.last_ok_at)}

    def host_now(self, tag: Optional[str], vc: str, name: str) -> Optional[Dict[str, Any]]:
        """Service tag first (a renamed host stays the same plan item), then (vCenter, name)."""
        return self.by_serial.get(tag or "") or self.by_name.get((vc, name))

    def tag_of(self, host: Dict[str, Any]) -> str:
        return self.tags[(host["vcenterKey"], host["host"])]

    def scope(self, vc: Any) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """(hosts, VMs) of one vCenter, for the capacity checks."""
        return self.by_vc.get(vc, ([], []))

    def vlcm_of(self, host: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        return self.vlcm.get((host["vcenterKey"], host["host"]))

    def fw_of(self, host: Dict[str, Any]) -> List[Dict[str, Any]]:
        return self.fw.get(self.tag_of(host), [])

    def default_line(self) -> Optional[str]:
        lines = [e["version"] for e in self.eogs]
        return max(lines, key=lambda v: [int(p) for p in v.split(".") if p.isdigit()], default=None)


def _impact(db: Session, inp: Inputs, hosts: List[Dict[str, Any]]) -> Dict[Tuple[Any, str], Dict[str, Any]]:
    """(vCenter, host) → {crit: smallest criticality number of the systems with a powered-on VM there, vms: powered-on VM count}."""
    from ..owners.service import systems_of_vms
    from ..prechange.service import _vm_ci
    keys = {(h["vcenterKey"], h["host"]) for h in hosts}
    on = [v for v in inp.vms if v.get("isPoweredOn") and (v.get("vcenterKey"), v.get("host")) in keys]
    cis = _vm_ci(db, on)
    systems = systems_of_vms(db, {c for c in cis if c})
    out: Dict[Tuple[Any, str], Dict[str, Any]] = {k: {"crit": None, "vms": 0} for k in keys}
    for v, c in zip(on, cis):
        rec = out[(v["vcenterKey"], v["host"])]
        rec["vms"] += 1
        crit = (systems.get(c) or {}).get("criticality")
        if crit is not None:
            rec["crit"] = crit if rec["crit"] is None else min(rec["crit"], crit)
    return out


# ---------------------------------------------------------------- params
def _bad(msg: str):
    raise HTTPException(422, msg)


def _hm(v: Any, label: str) -> str:
    try:
        h, m = str(v).split(":")
        if not (0 <= int(h) < 24 and 0 <= int(m) < 60):
            raise ValueError
        return f"{int(h):02d}:{int(m):02d}"
    except ValueError:
        _bad(f"{label} không hợp lệ: dùng dạng HH:MM.")


def parse_params(raw: Any, scope: Any) -> Tuple[str, Dict[str, Any]]:
    """(scope, normalised params) — ISO date text, 0 = Monday weekdays. 422 in Vietnamese on a bad value."""
    if scope not in PLAN_SCOPES:
        _bad("Phạm vi phải là ESXi, firmware hoặc cả hai.")
    p = raw if isinstance(raw, dict) else {}
    try:
        from ..spend.fiscal import today_vn
        start, today = dt.date.fromisoformat(str(p.get("startDate"))), today_vn()
    except (ValueError, OverflowError):
        _bad("Ngày bắt đầu không hợp lệ: dùng dạng yyyy-mm-dd.")
    if not today - dt.timedelta(days=1) <= start <= today + dt.timedelta(days=366):
        _bad("Ngày bắt đầu phải từ hôm qua đến 366 ngày tới.")
    days = p.get("weekdays")
    if not isinstance(days, list) or not days or not all(isinstance(d, int) and not isinstance(d, bool) and 0 <= d <= 6 for d in days):
        _bad("Chọn ít nhất một thứ trong tuần.")
    nums = {}
    for k in ("minutesPerHost", "maxPerNight"):
        v = p.get(k, DEFAULTS[k])
        if not isinstance(v, int) or isinstance(v, bool) or v <= 0 or v > 100000:
            _bad(f"{'Thời gian mỗi host' if k == 'minutesPerHost' else 'Số host mỗi đêm'} phải là số nguyên dương.")
        nums[k] = v
    par = p.get("parallel") or {}
    if not isinstance(par, dict) or not all(isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 100 for k, v in par.items()):
        _bad("Số host song song mỗi nhóm phải từ 1 đến 100.")
    line = str(p.get("esxiTargetLine") or "").strip()[:16] or None
    return scope, {"startDate": start.isoformat(), "weekdays": sorted(set(days)), "startTime": _hm(p.get("startTime"), "Giờ bắt đầu"),
                   "endTime": _hm(p.get("endTime"), "Giờ kết thúc"), **nums, "pilot": bool(p.get("pilot", DEFAULTS["pilot"])),
                   "esxiTargetLine": line, "parallel": par, "skipTaken": bool(p.get("skipTaken"))}


# ---------------------------------------------------------------- preview / create
@contextmanager
def _locked(kind: str, key: str, busy: str):
    """One writer at a time per key (this pod and the others); a busy key is a 409."""
    try:
        with source_lock(kind, key):
            yield
    except SourceBusy:
        raise HTTPException(409, busy)


def _plan_lock(plan_id: int):
    return _locked("rollout-windows", str(plan_id), "Kế hoạch này đang được xử lý, thử lại sau.")


def _cell_capacity(inp: Inputs, cells: Dict[Tuple[str, dt.datetime], List[Dict[str, Any]]]) -> Dict[Tuple[str, dt.datetime], List[Dict[str, str]]]:
    """Capacity reasons of every (group, start) cell: its hosts out together."""
    return {ck: calc.wave_capacity(hs, *inp.scope(hs[0]["vcenterKey"]), inp.health, inp.policy, inp.facts) for ck, hs in cells.items()}


def _taken(db: Session, hosts: List[str]) -> Dict[Tuple[Any, str], int]:
    """(vCenter, host) → active plan it is still waiting in."""
    from ..cmdb.registry import chunks
    return {(vc, h): pid for part in chunks(sorted(set(hosts)))
            for vc, h, pid in db.query(RolloutItem.vcenter_key, RolloutItem.host, RolloutItem.plan_id).join(RolloutPlan, RolloutPlan.id == RolloutItem.plan_id)
            .filter(RolloutPlan.status == "active", RolloutItem.state == "planned", RolloutItem.host.in_(part))}


def _build(db: Session, scope: str, params: Dict[str, Any], now: dt.datetime) -> Dict[str, Any]:
    """The whole plan without saving: public dict + `flat` rows for the items."""
    from ..events.models import MaintWindow
    inp = Inputs(db, now)
    line = params.get("esxiTargetLine") or inp.default_line()
    needs, work, stale = {}, [], 0
    for h in inp.hosts:
        n = calc.host_needs(h, scope, inp.vmsa, inp.eogs, inp.fw_of(h), inp.today, line, vlcm=inp.vlcm_of(h))
        stale += n["vlcmStale"]
        if n["reasons"]:
            needs[(h["vcenterKey"], h["host"])] = n
            work.append(h)
    taken = _taken(db, [h["host"] for h in work])
    excluded = len(inp.hosts) - len(work)
    if params["skipTaken"]:
        work = [h for h in work if (h["vcenterKey"], h["host"]) not in taken]
    impact = _impact(db, inp, work)
    by_group: Dict[Tuple[Any, str], List[Dict[str, Any]]] = defaultdict(list)
    for h in calc.order_hosts(work, impact):
        by_group[calc.group_key(h)].append(h)
    groups, queues = [], []
    for gk in sorted(by_group, key=str):
        hs, key = by_group[gk], calc.group_id(by_group[gk][0])
        safe, why = calc.safe_parallel(hs, *inp.scope(gk[0]), inp.health, inp.policy, any((h["vcenterKey"], h["host"]) in inp.vsan for h in hs), inp.datastores)
        par = min(params["parallel"].get(key) or 1, safe)
        groups.append({"key": key, "label": gk[1][5:] if gk[1].startswith("host:") else gk[1], "vcenter": hs[0].get("vcenter") or gk[0], "hosts": [h["host"] for h in hs],
                       "safeParallel": safe, "parallel": par, "reasons": why})
        queues.append((gk, hs, par))
    try:
        sched = calc.schedule(queues, {**params, "startDate": dt.date.fromisoformat(params["startDate"])}, impact=impact) if queues else []
    except (ValueError, OverflowError) as e:
        _bad(str(e))
    cells: Dict[Tuple[str, dt.datetime], List[Dict[str, Any]]] = defaultdict(list)
    by_wave: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    wave_cells: Dict[int, set] = defaultdict(set)
    flat = []
    for s in sched:
        h, key = s["host"], calc.group_id(s["host"])
        n = needs[(h["vcenterKey"], h["host"])]
        cells[(key, s["startsAt"])].append(h)
        wave_cells[s["wave"]].add((key, s["startsAt"]))
        flat.append({"vcenterKey": h["vcenterKey"], "host": h["host"], "cluster": h.get("cluster"), "serviceTag": inp.tag_of(h) or None,
                     "wave": s["wave"], "night": s["night"], "group": key, "startsAt": s["startsAt"], "endsAt": s["endsAt"],
                     "target": n["target"], "reasons": n["reasons"]})
        by_wave[s["wave"]].append(flat[-1])
    cap = _cell_capacity(inp, cells)
    all_wins = db.query(MaintWindow).filter(MaintWindow.scope == "all", MaintWindow.starts_at < max(f["endsAt"] for f in flat),
                                            MaintWindow.ends_at > min(f["startsAt"] for f in flat)).all() if flat else []
    waves = []
    for w, its in sorted(by_wave.items()):
        lo, hi = min(i["startsAt"] for i in its), max(i["endsAt"] for i in its)
        waves.append({"wave": w, "night": its[0]["night"], "items": its,
                      "capacity": [{"group": k, "startsAt": at, "hosts": [h["host"] for h in cells[(k, at)]], "reasons": cap[(k, at)]} for k, at in sorted(wave_cells[w])],
                      "notes": [f"Đêm này trùng cửa sổ bảo trì toàn bộ: {x.title}." for x in all_wins if x.starts_at < hi and x.ends_at > lo]})
    conflicts = [{"vcenterKey": f["vcenterKey"], "host": f["host"], "planId": taken[(f["vcenterKey"], f["host"])]} for f in flat if (f["vcenterKey"], f["host"]) in taken]
    held = [taken[k] for k in needs if k in taken] if params["skipTaken"] else []
    return {"scope": scope, "params": params, "groups": groups, "waves": waves, "excluded": excluded, "skippedTaken": len(held), "takenPlans": sorted(set(held)), "flat": flat, "conflicts": conflicts,
            "totals": {"hosts": len(flat), "groups": len(groups), "waves": len(waves)}, "keys": inp.keys, "vlcmStale": stale}


def preview(db: Session, scope: Any, raw_params: Any, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    scope, params = parse_params(raw_params, scope)
    out = _build(db, scope, params, now or dt.datetime.utcnow())
    out.pop("flat")
    out["vlcmNote"] = vlcm_service.note(db, out.pop("keys"), out.pop("vlcmStale"))
    return iso_tree({**out, "waves": [{**w, "night": w["night"].isoformat()} for w in out["waves"]]})


def create(db: Session, user, title: Any, scope: Any, raw_params: Any, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    with _locked("rollout-create", "all", "Một kế hoạch khác đang được lưu, thử lại."):
        return _create(db, user, title, scope, raw_params, now)


def _create(db: Session, user, title: Any, scope: Any, raw_params: Any, now: Optional[dt.datetime]) -> Dict[str, Any]:
    from ..owners.service import audit
    title = str(title or "").strip()
    if not title or len(title) > 255:
        _bad("Nhập tên kế hoạch (tối đa 255 ký tự).")
    scope, params = parse_params(raw_params, scope)
    built = _build(db, scope, params, now or dt.datetime.utcnow())
    if not built["flat"]:
        _bad("Không có host nào cần nâng cấp theo phạm vi này.")
    if built["conflicts"]:
        names = ", ".join(f"{c['host']} (kế hoạch #{c['planId']})" for c in built["conflicts"][:10])
        _bad(f"Host đã nằm trong kế hoạch khác đang chạy: {names}{'…' if len(built['conflicts']) > 10 else ''}.")
    plan = RolloutPlan(title=title, scope=scope, params=json.dumps(params), status="active", created_by=user.username)
    db.add(plan)
    db.flush()
    db.add_all(RolloutItem(plan_id=plan.id, vcenter_key=f["vcenterKey"], host=f["host"], cluster=f["cluster"], service_tag=f["serviceTag"],
                           wave=f["wave"], starts_at=f["startsAt"], ends_at=f["endsAt"], target=json.dumps(f["target"]), reasons=json.dumps(f["reasons"]))
               for f in built["flat"])
    audit(db, user, "rollout.create", plan=plan.id, title=title, scope=scope, hosts=len(built["flat"]), waves=built["totals"]["waves"])
    db.commit()
    return {"id": plan.id, "totals": built["totals"]}


# ---------------------------------------------------------------- read
def _item_view(it: RolloutItem, plan: RolloutPlan, inp: Optional[Inputs], params: Dict[str, Any], needs_now: bool = True) -> Dict[str, Any]:
    """`inp` None = only the saved state is shown (closed plan). `needs_now` False skips host_needs (newReasons stays empty). The resolved host rides on the view as `_host` (private: detail drops it)."""
    host = inp.host_now(it.service_tag, it.vcenter_key, it.host) if inp else None
    target, fw_now = json.loads(it.target), (inp.fw.get(it.service_tag or "", []) if inp else [])
    wanted = {calc.fw_key(t) for t in target.get("firmware") or []}
    measured = [f["capturedAt"] for f in fw_now if calc.fw_key(f) in wanted and f.get("capturedAt")]
    if plan.status == "closed":
        status = {"state": it.final_state or it.state, "reasons": [it.note] if it.note else []}
    elif it.state != "planned":
        status = {"state": it.state, "reasons": [it.note] if it.note else []}
    else:
        ok = all(inp.fw_ok.get(k, False) for k in {t["sourceKey"] for t in target.get("firmware") or []})
        status = calc.item_status({"target": target, "startsAt": it.starts_at}, host, fw_now, ok, inp.vlcm_of(host) if host else None)
    needs = calc.host_needs(host, plan.scope, inp.vmsa, inp.eogs, fw_now, inp.today, params.get("esxiTargetLine") or inp.default_line(),
                           vlcm=inp.vlcm_of(host)) \
        if host and needs_now and plan.status == "active" else {"reasons": []}
    return {"id": it.id, "vcenterKey": it.vcenter_key, "host": it.host, "cluster": it.cluster, "serviceTag": it.service_tag,
            "wave": it.wave, "startsAt": it.starts_at, "endsAt": it.ends_at, "target": target, "reasons": json.loads(it.reasons),
            "targetText": calc.target_text(target), "manualState": it.state, "note": it.note, "maintWindowId": it.maint_window_id, "currentHost": host["host"] if host else None,
            "state": status["state"], "stateReasons": status["reasons"],
            "overdue": bool(plan.status == "active" and status["state"] == "pending" and it.ends_at < inp.now), "newReasons": calc.new_reasons(target, needs),
            "fwMeasuredAt": max(measured, default=None), "group": f"{it.vcenter_key}|{it.cluster or 'host:' + it.host}", "_host": host}


def _inputs_for(db: Session, now: dt.datetime, items: List[RolloutItem], light: bool) -> Inputs:
    return Inputs(db, now, light=light, extra_tags={i.service_tag for i in items if i.service_tag})


def _progress(views: List[Dict[str, Any]]) -> Dict[str, int]:
    p = {k: 0 for k in ("done", "pending", "unconfirmed", "skipped", "failed")}
    for v in views:
        p[v["state"]] += 1
    return {**p, "total": len(views), "overdue": sum(1 for v in views if v["overdue"])}      # overdue is part of pending


def _plan_out(plan: RolloutPlan) -> Dict[str, Any]:
    return {"id": plan.id, "title": plan.title, "scope": plan.scope, "params": json.loads(plan.params), "status": plan.status,
            "createdBy": plan.created_by, "createdAt": plan.created_at, "closedAt": plan.closed_at}


def listing(db: Session, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    plans = db.query(RolloutPlan).order_by(RolloutPlan.created_at.desc(), RolloutPlan.id.desc()).all()
    if not plans:
        return {"items": []}
    by_plan: Dict[int, List[RolloutItem]] = defaultdict(list)
    for it in db.query(RolloutItem).filter(RolloutItem.plan_id.in_([p.id for p in plans])):
        by_plan[it.plan_id].append(it)
    active = [i for p in plans if p.status == "active" for i in by_plan[p.id]]
    inp = _inputs_for(db, now or dt.datetime.utcnow(), active, light=False) if active else None
    out = []
    for p in plans:
        base = _plan_out(p)
        views = [_item_view(i, p, inp, base["params"], needs_now=False) for i in by_plan[p.id]]
        out.append({**base, "progress": _progress(views), "risk": _risk(inp, views) if p.status == "active" else None,
                    "firstAt": min((i.starts_at for i in by_plan[p.id]), default=None), "lastAt": max((i.ends_at for i in by_plan[p.id]), default=None)})
    return iso_tree({"items": out})


def _waiting_capacity(inp: Inputs, views: List[Dict[str, Any]]) -> Dict[Tuple[str, dt.datetime], List[Dict[str, str]]]:
    """Capacity reasons of the (group, start) cells still to be done. Takes the private `_host` off the views."""
    cells: Dict[Tuple[str, dt.datetime], List[Dict[str, Any]]] = defaultdict(list)
    for v in views:
        host = v.pop("_host")
        if host and v["state"] in ("pending", "unconfirmed"):
            cells[(v["group"], v["startsAt"])].append(host)
    return _cell_capacity(inp, cells)


def _risk(inp: Inputs, views: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Worst bad / crit capacity reason of the waves still to come (soonest first among equals)."""
    ahead = [v for v in views if not v["overdue"]]
    wave = {(v["group"], v["startsAt"]): v["wave"] for v in ahead}
    found = [{"wave": wave[k], "startsAt": k[1], "level": r["level"], "text": r["text"]}
             for k, rs in _waiting_capacity(inp, ahead).items() for r in rs if r["level"] in ("bad", "crit")]
    return min(found, key=lambda r: (LEVEL_RANK[r["level"]], r["startsAt"]), default=None)


def _plan_or_404(db: Session, plan_id: int) -> RolloutPlan:
    plan = db.get(RolloutPlan, plan_id)
    if plan is None:
        raise HTTPException(404, "Không có kế hoạch này.")
    return plan


def detail(db: Session, plan_id: int, now: Optional[dt.datetime] = None, with_note: bool = True) -> Dict[str, Any]:
    """`with_note` False for the PDF / Excel files, which do not print the vLCM note."""
    from ..events.models import MaintWindow
    plan = _plan_or_404(db, plan_id)
    now = now or dt.datetime.utcnow()
    rows = db.query(RolloutItem).filter(RolloutItem.plan_id == plan.id).order_by(RolloutItem.wave, RolloutItem.starts_at, RolloutItem.host).all()
    active = plan.status == "active"
    inp, params = _inputs_for(db, now, rows, light=not active), json.loads(plan.params)
    views = [_item_view(i, plan, inp, params) for i in rows]
    if active:
        cap = _waiting_capacity(inp, views)
    else:
        cap = {}
        for v in views:
            v.pop("_host")
    live = {i for (i,) in db.query(MaintWindow.id).filter(MaintWindow.id.in_([v["maintWindowId"] for v in views if v["maintWindowId"]] or [0]))}
    for v in views:
        v["capacity"] = cap.get((v["group"], v["startsAt"]), [])
        v["maintWindowId"] = v["maintWindowId"] if v["maintWindowId"] in live else None
    return iso_tree({"plan": _plan_out(plan), "items": views, "progress": _progress(views), "runbook": _runbook(plan.scope, inp.ome_hours),
                     "vlcmNote": vlcm_service.note(db, inp.keys) if with_note else None})


# ---------------------------------------------------------------- write
def _item_cis(db: Session, scope: str, items: List[RolloutItem]) -> Dict[int, int]:
    """item id → CI id its maintenance window is made for: the physical server for firmware work, else the hypervisor host."""
    from ..cmdb.models import vc_key
    from ..prechange.service import _lookup
    phys = _lookup(db, "physical_server", (i.service_tag for i in items)) if scope != "esxi" else {}
    hyp = _lookup(db, "hypervisor_host", (vc_key(i.vcenter_key, i.host) for i in items))
    return {i.id: ci for i in items for ci in [phys.get(i.service_tag) or hyp.get(vc_key(i.vcenter_key, i.host))] if ci is not None}


def _delete_future_windows(db: Session, user, plan: RolloutPlan, items: List[RolloutItem], now: dt.datetime) -> None:
    """Remove only the windows this plan made and nobody changed: scope ci on the item's CI, same start, not started yet (audited like the SLA page)."""
    from ..events.models import MaintWindow
    from ..owners.service import audit
    items = [i for i in items if i.maint_window_id and i.starts_at > now]
    wins = {w.id: w for w in db.query(MaintWindow).filter(MaintWindow.id.in_([i.maint_window_id for i in items]))} if items else {}
    cis = _item_cis(db, plan.scope, items) if wins else {}
    for i in items:
        w = wins.get(i.maint_window_id)
        if w and w.scope == "ci" and w.scope_id == cis.get(i.id) and w.starts_at == i.starts_at:
            audit(db, user, "maintenance.delete", title=w.title, scope=w.scope, scopeId=w.scope_id)
            db.delete(w)
            i.maint_window_id = None


def mark(db: Session, user, item_id: int, state: Any, note: Any, now: Optional[dt.datetime] = None) -> None:
    plan_id = db.query(RolloutItem.plan_id).filter(RolloutItem.id == item_id).scalar()
    if plan_id is None:
        raise HTTPException(404, "Không có host này trong kế hoạch.")
    with _plan_lock(plan_id):
        _mark(db, user, item_id, state, note, now or dt.datetime.utcnow())


def _mark(db: Session, user, item_id: int, state: Any, note: Any, now: dt.datetime) -> None:
    from ..owners.service import audit
    it = db.get(RolloutItem, item_id)
    if it is None:
        raise HTTPException(404, "Không có host này trong kế hoạch.")
    if state not in ITEM_STATES:
        _bad("Trạng thái phải là planned, skipped hoặc failed.")
    plan = _plan_or_404(db, it.plan_id)
    if plan.status == "closed":
        raise HTTPException(409, "Kế hoạch đã đóng.")
    it.state, it.note, it.updated_by, it.updated_at = state, str(note or "").strip()[:500] or None, user.username, now
    if state != "planned":
        _delete_future_windows(db, user, plan, [it], now)
    audit(db, user, "rollout.mark", plan=it.plan_id, item=it.id, host=it.host, state=state)
    db.commit()


def open_windows(db: Session, user, plan_id: int, wave: int, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """One maintenance window per planned host of the wave that has none (idempotent through maint_window_id); hosts whose slot is
    over or that are already done get none."""
    with _locked("rollout-windows", str(plan_id), "Đang mở cửa sổ cho kế hoạch này, thử lại sau."):
        return _open_windows(db, user, plan_id, wave, now or dt.datetime.utcnow())


def _open_windows(db: Session, user, plan_id: int, wave: int, now: dt.datetime) -> Dict[str, Any]:
    from ..events import sla
    from ..events.models import MaintWindow
    plan = _plan_or_404(db, plan_id)
    if plan.status == "closed":
        raise HTTPException(409, "Kế hoạch đã đóng.")
    items = db.query(RolloutItem).filter(RolloutItem.plan_id == plan.id, RolloutItem.wave == wave, RolloutItem.state == "planned").order_by(RolloutItem.id).all()
    if not items:
        raise HTTPException(404, "Không có host nào ở đợt này.")
    live = {i for (i,) in db.query(MaintWindow.id).filter(MaintWindow.id.in_([i.maint_window_id for i in items if i.maint_window_id] or [0]))}
    todo = [i for i in items if i.maint_window_id not in live]
    out = {"created": 0, "existing": len(items) - len(todo), "noCi": 0, "skippedPast": 0, "skippedDone": 0, "ids": []}      # ids: the windows just made, for "Hoàn tác"
    future = [i for i in todo if i.ends_at > now]
    out["skippedPast"] = len(todo) - len(future)
    if future:
        inp, params = _inputs_for(db, now, future, light=True), json.loads(plan.params)
        done = {i.id for i in future if _item_view(i, plan, inp, params, needs_now=False)["state"] == "done"}
        out["skippedDone"] = len(done)
        todo = [i for i in future if i.id not in done]
    else:
        todo = []
    cis = _item_cis(db, plan.scope, todo)
    for i in todo:
        ci = cis.get(i.id)
        if ci is None:
            out["noCi"] += 1
            continue
        w = sla.save_window(db, user, {"title": f"Nâng cấp {i.host} — kế hoạch #{plan.id} đợt {wave}", "scope": "ci", "scopeId": ci,
                                       "startsAt": i.starts_at.isoformat() + "Z", "endsAt": i.ends_at.isoformat() + "Z"})
        i.maint_window_id = w.id
        db.commit()
        out["created"] += 1
        out["ids"].append(w.id)
    return out


def close(db: Session, user, plan_id: int, now: Optional[dt.datetime] = None) -> None:
    with _plan_lock(plan_id):
        _close(db, user, plan_id, now or dt.datetime.utcnow())


def _close(db: Session, user, plan_id: int, now: dt.datetime) -> None:
    from ..owners.service import audit
    plan = _plan_or_404(db, plan_id)
    if plan.status == "closed":
        return
    items = db.query(RolloutItem).filter(RolloutItem.plan_id == plan.id).all()
    inp, params = _inputs_for(db, now, items, light=True), json.loads(plan.params)
    for i in items:
        i.final_state = _item_view(i, plan, inp, params, needs_now=False)["state"]
    _delete_future_windows(db, user, plan, items, now)
    plan.status, plan.closed_at = "closed", now
    audit(db, user, "rollout.close", plan=plan.id, title=plan.title)
    db.commit()


def delete(db: Session, user, plan_id: int, now: Optional[dt.datetime] = None) -> None:
    with _plan_lock(plan_id):
        _delete(db, user, plan_id, now or dt.datetime.utcnow())


def _delete(db: Session, user, plan_id: int, now: dt.datetime) -> None:
    from ..owners.service import audit
    plan = _plan_or_404(db, plan_id)
    items = db.query(RolloutItem).filter(RolloutItem.plan_id == plan.id).all()
    _delete_future_windows(db, user, plan, items, now)
    for i in items:
        db.delete(i)
    db.delete(plan)
    audit(db, user, "rollout.delete", plan=plan_id, title=plan.title)
    db.commit()
