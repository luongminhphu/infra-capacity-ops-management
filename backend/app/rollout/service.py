"""Staged upgrade plan, DB side (N2): one source of numbers for the page and the PDF / Excel after it. Reads the database only (rule 1:
nothing is called on the infrastructure); the only writes are the plan tables and, on request, maintenance windows (events/sla)."""
import datetime as dt
import json
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..shared.identity import usable_serial
from ..timeutil import iso_tree
from . import calc
from .models import ITEM_STATES, PLAN_SCOPES, RolloutItem, RolloutPlan

DEFAULTS = {"minutesPerHost": 90, "maxPerNight": 4, "pilot": True}
RUNBOOK = {
    "esxi": ["Kiểm tra backup gần nhất của các VM trên host và sự cố đang mở.",
             "Đưa host vào maintenance mode, chờ DRS chuyển hết VM (cluster giữ đủ chỗ cho đợt này).",
             "Cập nhật ESXi tới build đích bằng vLCM / image profile của đơn vị.",
             "Khởi động lại, kiểm tra host kết nối lại vCenter và thoát maintenance mode.",
             "Đánh dấu host trong kế hoạch; ICO tự xác nhận khi lần đồng bộ sau thấy build mới."],
    "firmware": ["Kiểm tra backup gần nhất của các VM trên host và sự cố đang mở.",
                 "Đưa host vào maintenance mode, chờ DRS chuyển hết VM.",
                 "Cập nhật firmware các linh kiện trong danh sách đích bằng OME / iDRAC.",
                 "Khởi động lại, kiểm tra host kết nối lại vCenter và thoát maintenance mode.",
                 "Firmware do OME đọc lại sau tối đa {hours} giờ: xác nhận firmware có độ trễ, xem “firmware đo lúc”."],
}


def _runbook(scope: str, hours: int) -> List[str]:
    steps = RUNBOOK["esxi"] if scope == "esxi" else RUNBOOK["firmware"]
    if scope == "both":
        steps = RUNBOOK["firmware"][:2] + ["Cập nhật firmware linh kiện trong danh sách đích bằng OME / iDRAC.", "Cập nhật ESXi tới build đích."] + RUNBOOK["firmware"][3:]
    return [s.format(hours=hours) for s in steps]


# ---------------------------------------------------------------- inputs (read once)
class Inputs:
    """Everything a plan needs from the database, read once per request."""

    def __init__(self, db: Session, now: dt.datetime, light: bool = False, extra_tags: Any = ()):
        """`light`: hosts + firmware only (progress of a plan), no VMs / health / datastores / vSAN / policy / VMSA / EoGS.
        `extra_tags`: service tags of plan items whose host may be gone."""
        from .. import data_access
        from ..cmdb.registry import chunks
        from ..config import get_settings
        from ..hardware.models import HwDeviceState, HwFirmwareState, HwSourceState
        from ..lifecycle import service as lifecycle
        from ..models import DatastoreState, HostHealthState
        from ..spend.fiscal import today_vn
        from ..correlation.models import NetIface
        st = get_settings()
        keys = sorted(c.key for c in st.vcenters() if getattr(c, "platform", "vmware") == "vmware")
        self.now, self.today, self.ome_hours = now, today_vn(now), st.ome_inventory_hours
        self.hosts, self.vms, self.meta = data_access.get_latest_combined(db, keys, include_import=False)
        self.health, self.datastores, self.policy, self.vmsa, self.eogs, self.vsan = {}, {}, None, [], [], set()
        if light:
            self.vms = []
        else:
            self.health = {(vc, h): {"maintenance": m, "connection": c} for vc, h, m, c in
                           db.query(HostHealthState.vcenter_key, HostHealthState.host, HostHealthState.maintenance, HostHealthState.connection)
                           .filter(HostHealthState.vcenter_key.in_(keys or [""]))}
            self.datastores = {(vc, n): {"hostCount": hc, "vmCount": vmc} for vc, n, hc, vmc in
                               db.query(DatastoreState.vcenter_key, DatastoreState.name, DatastoreState.host_count, DatastoreState.vm_count)
                               .filter(DatastoreState.vcenter_key.in_(keys or [""]))}
            self.policy = data_access.get_effective_policy(db, st)
            self.vmsa, self.eogs = lifecycle.vmsa_rows(db), [e for e in lifecycle.eogs_rows(db) if e["product"] == "esxi"]
            self.vsan = {(k, ref) for k, ref in db.query(NetIface.source_key, NetIface.owner_ref)
                         .filter(NetIface.role == "vsan", NetIface.owner_kind == "host", NetIface.source_kind == "vcenter")}
        count: Dict[str, int] = defaultdict(int)
        for h in self.hosts:
            count[usable_serial(h.get("serial"))] += 1
        # a serial seen on two hosts (cloned image, board swap) is no identity: those hosts match by (vCenter, name)
        self.by_serial = {s: h for h in self.hosts for s in [usable_serial(h.get("serial"))] if s and count[s] == 1}
        self.by_name = {(h["vcenterKey"], h["host"]): h for h in self.hosts}
        self.fw: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        tags = sorted({t for h in self.hosts for t in [usable_serial(h.get("serial"))] if t} | {t for t in extra_tags if t})
        for part in chunks(tags):
            q = (db.query(HwDeviceState.service_tag, HwFirmwareState.source_key, HwFirmwareState.device_id, HwFirmwareState.component,
                          HwFirmwareState.version, HwFirmwareState.baseline_version, HwFirmwareState.compliance, HwFirmwareState.captured_at)
                 .join(HwDeviceState, (HwDeviceState.source_key == HwFirmwareState.source_key) & (HwDeviceState.device_id == HwFirmwareState.device_id))
                 .filter(HwDeviceState.service_tag.in_(part)).order_by(HwFirmwareState.component))
            for tag, sk, dev, comp, ver, base, comp_state, at in q:
                self.fw[tag].append({"sourceKey": sk, "deviceId": dev, "component": comp, "version": ver, "baselineVersion": base,
                                     "compliance": comp_state, "capturedAt": at})
        self.fw_ok = {k: e is None and ok is not None for k, e, ok in db.query(HwSourceState.source_key, HwSourceState.last_error, HwSourceState.last_ok_at)}

    def host_now(self, serial: Optional[str], vc: str, name: str) -> Optional[Dict[str, Any]]:
        """Serial first (a renamed host stays the same plan item), then (vCenter, name)."""
        return self.by_serial.get(serial or "") or self.by_name.get((vc, name))

    def fw_of(self, host: Dict[str, Any]) -> List[Dict[str, Any]]:
        return self.fw.get(usable_serial(host.get("serial")), [])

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
                   "esxiTargetLine": line, "parallel": par}


# ---------------------------------------------------------------- preview / create
def _gkey(host: Dict[str, Any]) -> str:
    vc, name = calc.group_key(host)
    return f"{vc}|{name}"


def _build(db: Session, scope: str, params: Dict[str, Any], now: dt.datetime) -> Dict[str, Any]:
    """The whole plan without saving: public dict + `flat` rows for the items."""
    from ..events import sla
    inp = Inputs(db, now)
    line = params.get("esxiTargetLine") or inp.default_line()
    needs, work = {}, []
    for h in inp.hosts:
        n = calc.host_needs(h, scope, inp.vmsa, inp.eogs, inp.fw_of(h), inp.today, line)
        if n["reasons"]:
            needs[(h["vcenterKey"], h["host"])] = n
            work.append(h)
    impact = _impact(db, inp, work)
    by_group: Dict[Tuple[Any, str], List[Dict[str, Any]]] = defaultdict(list)
    for h in calc.order_hosts(work, impact):
        by_group[calc.group_key(h)].append(h)
    groups, queues = [], []
    for gk in sorted(by_group, key=str):
        hs, key = by_group[gk], f"{gk[0]}|{gk[1]}"
        safe, why = calc.safe_parallel(hs, inp.hosts, inp.vms, inp.health, inp.policy, any((h["vcenterKey"], h["host"]) in inp.vsan for h in hs), inp.datastores)
        par = min(params["parallel"].get(key) or 1, safe)
        groups.append({"key": key, "label": gk[1][5:] if gk[1].startswith("host:") else gk[1], "vcenter": hs[0].get("vcenter") or gk[0], "hosts": [h["host"] for h in hs],
                       "safeParallel": safe, "parallel": par, "reasons": why})
        queues.append((gk, hs, par))
    try:
        sched = calc.schedule(queues, {**params, "startDate": dt.date.fromisoformat(params["startDate"])}, impact=impact) if queues else []
    except (ValueError, OverflowError) as e:
        _bad(str(e))
    cells: Dict[Tuple[str, dt.datetime], List[Dict[str, Any]]] = defaultdict(list)
    flat = []
    for s in sched:
        h, key = s["host"], f"{s['group'][0]}|{s['group'][1]}"
        n = needs[(h["vcenterKey"], h["host"])]
        cells[(key, s["startsAt"])].append(h)
        flat.append({"vcenterKey": h["vcenterKey"], "host": h["host"], "cluster": h.get("cluster"), "serial": usable_serial(h.get("serial")) or None,
                     "serviceTag": usable_serial(h.get("serial")) or None, "wave": s["wave"], "night": s["night"], "group": key,
                     "startsAt": s["startsAt"], "endsAt": s["endsAt"], "target": n["target"], "reasons": n["reasons"]})
    cap = {ck: calc.wave_capacity({calc.group_key(hs[0]): hs}, inp.hosts, inp.vms, inp.health, inp.policy) for ck, hs in cells.items()}
    all_wins = [w for w in sla.windows(db, min(f["startsAt"] for f in flat), max(f["endsAt"] for f in flat)) if w.scope == "all"] if flat else []
    waves = []
    for w in sorted({f["wave"] for f in flat}):
        its = [f for f in flat if f["wave"] == w]
        lo, hi = min(i["startsAt"] for i in its), max(i["endsAt"] for i in its)
        waves.append({"wave": w, "night": its[0]["night"], "items": its,
                      "capacity": [{"group": k, "startsAt": at, "hosts": [h["host"] for h in cells[(k, at)]], "reasons": cap[(k, at)]}
                                   for k, at in sorted(cells) if any(i["group"] == k and i["startsAt"] == at for i in its)],
                      "notes": [f"Đêm này trùng cửa sổ bảo trì toàn bộ: {x.title}." for x in all_wins if x.starts_at < hi and x.ends_at > lo]})
    taken = {(vc, h): pid for vc, h, pid in db.query(RolloutItem.vcenter_key, RolloutItem.host, RolloutItem.plan_id).join(RolloutPlan, RolloutPlan.id == RolloutItem.plan_id)
                                                .filter(RolloutPlan.status == "active", RolloutItem.state == "planned", RolloutItem.host.in_([f["host"] for f in flat] or [""]))}
    conflicts = [{"vcenterKey": f["vcenterKey"], "host": f["host"], "planId": taken[(f["vcenterKey"], f["host"])]} for f in flat if (f["vcenterKey"], f["host"]) in taken]
    return {"scope": scope, "params": params, "groups": groups, "waves": waves, "excluded": len(inp.hosts) - len(work), "flat": flat, "conflicts": conflicts,
            "totals": {"hosts": len(flat), "groups": len(groups), "waves": len(waves)}}


def preview(db: Session, scope: Any, raw_params: Any, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    scope, params = parse_params(raw_params, scope)
    out = _build(db, scope, params, now or dt.datetime.utcnow())
    out.pop("flat")
    return iso_tree({**out, "waves": [{**w, "night": w["night"].isoformat()} for w in out["waves"]]})


def create(db: Session, user, title: Any, scope: Any, raw_params: Any, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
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
    db.add_all(RolloutItem(plan_id=plan.id, vcenter_key=f["vcenterKey"], host=f["host"], cluster=f["cluster"], serial=f["serial"], service_tag=f["serviceTag"],
                           wave=f["wave"], starts_at=f["startsAt"], ends_at=f["endsAt"], target=json.dumps(f["target"]), reasons=json.dumps(f["reasons"]))
               for f in built["flat"])
    audit(db, user, "rollout.create", plan=plan.id, title=title, scope=scope, hosts=len(built["flat"]), waves=built["totals"]["waves"])
    db.commit()
    return {"id": plan.id, "totals": built["totals"]}


# ---------------------------------------------------------------- read
def _item_view(it: RolloutItem, plan: RolloutPlan, inp: Optional[Inputs], params: Dict[str, Any], needs_now: bool = True) -> Dict[str, Any]:
    """`inp` None = only the saved state is shown (closed plan). `needs_now` False skips host_needs (newReasons stays empty)."""
    host = inp.host_now(it.serial, it.vcenter_key, it.host) if inp else None
    target, fw_now = json.loads(it.target), (inp.fw.get(it.service_tag or "", []) if inp else [])
    wanted = {calc._fw_key(t) for t in target.get("firmware") or []}
    measured = [f["capturedAt"] for f in fw_now if calc._fw_key(f) in wanted and f.get("capturedAt")]
    if plan.status == "closed":
        status = {"state": it.final_state or it.state, "reasons": [it.note] if it.note else []}
    elif it.state != "planned":
        status = {"state": it.state, "reasons": [it.note] if it.note else []}
    else:
        ok = all(inp.fw_ok.get(k, False) for k in {t["sourceKey"] for t in target.get("firmware") or []})
        status = calc.item_status({"target": target, "startsAt": it.starts_at}, host, fw_now, ok)
    needs = calc.host_needs(host, plan.scope, inp.vmsa, inp.eogs, fw_now, inp.today, params.get("esxiTargetLine") or inp.default_line()) \
        if host and needs_now and plan.status == "active" else {"reasons": []}
    return {"id": it.id, "vcenterKey": it.vcenter_key, "host": it.host, "cluster": it.cluster, "serial": it.serial, "serviceTag": it.service_tag,
            "wave": it.wave, "startsAt": it.starts_at, "endsAt": it.ends_at, "target": target, "reasons": json.loads(it.reasons),
            "manualState": it.state, "note": it.note, "maintWindowId": it.maint_window_id, "currentHost": host["host"] if host else None,
            "state": status["state"], "stateReasons": status["reasons"], "newReasons": calc.new_reasons(target, needs),
            "fwMeasuredAt": max(measured, default=None), "group": f"{it.vcenter_key}|{it.cluster or 'host:' + it.host}"}


def _inputs_for(db: Session, now: dt.datetime, items: List[RolloutItem], light: bool) -> Inputs:
    return Inputs(db, now, light=light, extra_tags={i.service_tag for i in items if i.service_tag})


def _progress(views: List[Dict[str, Any]]) -> Dict[str, int]:
    p = {k: 0 for k in ("done", "pending", "unconfirmed", "skipped", "failed")}
    for v in views:
        p[v["state"]] += 1
    return {**p, "total": len(views)}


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
    inp = _inputs_for(db, now or dt.datetime.utcnow(), active, light=True) if active else None
    return iso_tree({"items": [{
        **_plan_out(p),
        "progress": _progress([_item_view(i, p, inp, json.loads(p.params), needs_now=False) for i in by_plan[p.id]]),
        "firstAt": min((i.starts_at for i in by_plan[p.id]), default=None),
        "lastAt": max((i.ends_at for i in by_plan[p.id]), default=None),
    } for p in plans]})


def _plan_or_404(db: Session, plan_id: int) -> RolloutPlan:
    plan = db.get(RolloutPlan, plan_id)
    if plan is None:
        raise HTTPException(404, "Không có kế hoạch này.")
    return plan


def detail(db: Session, plan_id: int, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    from ..events.models import MaintWindow
    plan = _plan_or_404(db, plan_id)
    now = now or dt.datetime.utcnow()
    rows = db.query(RolloutItem).filter(RolloutItem.plan_id == plan.id).order_by(RolloutItem.wave, RolloutItem.starts_at, RolloutItem.host).all()
    active = plan.status == "active"
    inp, params = _inputs_for(db, now, rows, light=not active), json.loads(plan.params)
    views = [_item_view(i, plan, inp, params) for i in rows]
    cells: Dict[Tuple[str, dt.datetime], List[Dict[str, Any]]] = defaultdict(list)
    for v in views:
        host = inp.host_now(v["serial"], v["vcenterKey"], v["host"])
        if active and host and v["state"] in ("pending", "unconfirmed"):
            cells[(v["group"], v["startsAt"])].append(host)
    cap = {ck: calc.wave_capacity({calc.group_key(hs[0]): hs}, inp.hosts, inp.vms, inp.health, inp.policy) for ck, hs in cells.items()}
    live = {i for (i,) in db.query(MaintWindow.id).filter(MaintWindow.id.in_([v["maintWindowId"] for v in views if v["maintWindowId"]] or [0]))}
    for v in views:
        v["capacity"] = cap.get((v["group"], v["startsAt"]), [])
        v["maintWindowId"] = v["maintWindowId"] if v["maintWindowId"] in live else None
    return iso_tree({"plan": _plan_out(plan), "items": views, "progress": _progress(views), "runbook": _runbook(plan.scope, inp.ome_hours)})


# ---------------------------------------------------------------- write
def _delete_future_windows(db: Session, user, items: List[RolloutItem], now: dt.datetime) -> None:
    """Remove only the windows this plan made and nobody changed: scope ci, same start, not started yet (audited like the SLA page)."""
    from ..events.models import MaintWindow
    from ..owners.service import audit
    ids = [i.maint_window_id for i in items if i.maint_window_id and i.starts_at > now]
    wins = {w.id: w for w in db.query(MaintWindow).filter(MaintWindow.id.in_(ids))} if ids else {}
    for i in items:
        w = wins.get(i.maint_window_id)
        if w and w.scope == "ci" and w.starts_at == i.starts_at and w.starts_at > now:
            audit(db, user, "maintenance.delete", title=w.title, scope=w.scope, scopeId=w.scope_id)
            db.delete(w)
            i.maint_window_id = None


def mark(db: Session, user, item_id: int, state: Any, note: Any, now: Optional[dt.datetime] = None) -> None:
    from ..owners.service import audit
    now = now or dt.datetime.utcnow()
    it = db.get(RolloutItem, item_id)
    if it is None:
        raise HTTPException(404, "Không có host này trong kế hoạch.")
    if state not in ITEM_STATES:
        _bad("Trạng thái phải là planned, skipped hoặc failed.")
    if _plan_or_404(db, it.plan_id).status == "closed":
        raise HTTPException(409, "Kế hoạch đã đóng.")
    it.state, it.note, it.updated_by, it.updated_at = state, str(note or "").strip()[:500] or None, user.username, now
    if state != "planned":
        _delete_future_windows(db, user, [it], now)
    audit(db, user, "rollout.mark", plan=it.plan_id, item=it.id, host=it.host, state=state)
    db.commit()


def open_windows(db: Session, user, plan_id: int, wave: int, now: Optional[dt.datetime] = None) -> Dict[str, int]:
    """One maintenance window per planned host of the wave that has none (idempotent through maint_window_id); hosts whose slot is
    over or that are already done get none."""
    from ..collectors.locks import SourceBusy, source_lock
    try:
        with source_lock("rollout-windows", str(plan_id)):
            return _open_windows(db, user, plan_id, wave, now or dt.datetime.utcnow())
    except SourceBusy:
        raise HTTPException(409, "Đang mở cửa sổ cho kế hoạch này, thử lại sau.")


def _open_windows(db: Session, user, plan_id: int, wave: int, now: dt.datetime) -> Dict[str, int]:
    from ..cmdb.models import vc_key
    from ..events import sla
    from ..events.models import MaintWindow
    from ..prechange.service import _lookup
    plan = _plan_or_404(db, plan_id)
    if plan.status == "closed":
        raise HTTPException(409, "Kế hoạch đã đóng.")
    items = db.query(RolloutItem).filter(RolloutItem.plan_id == plan.id, RolloutItem.wave == wave, RolloutItem.state == "planned").order_by(RolloutItem.id).all()
    if not items:
        raise HTTPException(404, "Không có host nào ở đợt này.")
    live = {i for (i,) in db.query(MaintWindow.id).filter(MaintWindow.id.in_([i.maint_window_id for i in items if i.maint_window_id] or [0]))}
    todo = [i for i in items if i.maint_window_id not in live]
    out = {"created": 0, "existing": len(items) - len(todo), "noCi": 0, "skippedPast": 0, "skippedDone": 0}
    future = [i for i in todo if i.ends_at > now]
    out["skippedPast"] = len(todo) - len(future)
    if future:
        inp, params = _inputs_for(db, now, future, light=True), json.loads(plan.params)
        done = {i.id for i in future if _item_view(i, plan, inp, params, needs_now=False)["state"] == "done"}
        out["skippedDone"] = len(done)
        todo = [i for i in future if i.id not in done]
    else:
        todo = []
    phys = _lookup(db, "physical_server", (i.service_tag for i in todo)) if plan.scope != "esxi" else {}
    hyp = _lookup(db, "hypervisor_host", (vc_key(i.vcenter_key, i.host) for i in todo))
    for i in todo:
        ci = phys.get(i.service_tag) or hyp.get(vc_key(i.vcenter_key, i.host))
        if ci is None:
            out["noCi"] += 1
            continue
        w = sla.save_window(db, user, {"title": f"Nâng cấp {i.host} — kế hoạch #{plan.id} đợt {wave}", "scope": "ci", "scopeId": ci,
                                       "startsAt": i.starts_at.isoformat() + "Z", "endsAt": i.ends_at.isoformat() + "Z"})
        i.maint_window_id = w.id
        db.commit()
        out["created"] += 1
    return out


def close(db: Session, user, plan_id: int, now: Optional[dt.datetime] = None) -> None:
    from ..owners.service import audit
    plan = _plan_or_404(db, plan_id)
    now = now or dt.datetime.utcnow()
    if plan.status == "closed":
        return
    items = db.query(RolloutItem).filter(RolloutItem.plan_id == plan.id).all()
    inp, params = _inputs_for(db, now, items, light=True), json.loads(plan.params)
    for i in items:
        i.final_state = _item_view(i, plan, inp, params, needs_now=False)["state"]
    _delete_future_windows(db, user, items, now)
    plan.status, plan.closed_at = "closed", now
    audit(db, user, "rollout.close", plan=plan.id, title=plan.title)
    db.commit()


def delete(db: Session, user, plan_id: int, now: Optional[dt.datetime] = None) -> None:
    from ..owners.service import audit
    plan = _plan_or_404(db, plan_id)
    items = db.query(RolloutItem).filter(RolloutItem.plan_id == plan.id).all()
    _delete_future_windows(db, user, items, now or dt.datetime.utcnow())
    for i in items:
        db.delete(i)
    db.delete(plan)
    audit(db, user, "rollout.delete", plan=plan_id, title=plan.title)
    db.commit()
