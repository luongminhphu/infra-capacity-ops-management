"""Hiệu suất VM: the contention report with, for each VM, its causes (diagnose.py) and its groups. Kept apart from service.report, which the
Inbox, the health score and the ISO evidence read and which needs none of this.

  slow   Đang chậm        the contention level of rules.assess is not ok
  short  Thiếu tài nguyên  more vCPU / RAM is proposed, or a limit is set below what the VM was given
  extra  Thừa tài nguyên   a vCPU / RAM cut of Dọn rác hệ thống (showback/reclaim.rightsizing)
A VM may be in several. Everything is read in one batch per table, whatever the number of VMs."""
import datetime as dt
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from .. import capacity, data_access
from ..baseline import service as baseline
from ..cmdb.registry import chunks
from ..config import get_settings
from ..models import VmSnapshotState
from ..showback import calc, plan, reclaim, service as showback
from ..storage import chain
from ..timeutil import parse_iso_utc, to_vn_date, to_vn_str
from ..vcenter.perf import vm_key
from . import diagnose, roots, rules as R, service, usage
from .models import VmCpuDay

GROUPS = ("slow", "short", "extra")
MAX_CUTS = MAX_CHANGES = 3
READY_DAYS = 7
BEFORE = dt.timedelta(hours=24)
Key = Tuple[str, str]                    # (vCenter, VM or host name)


def _key(r: Dict[str, Any], name: str = "vm") -> Key:
    return r.get("vcenterKey") or "", r.get(name) or ""


def _hot_days(db: Session, vms: List[Dict[str, Any]], now: dt.datetime) -> Dict[Key, int]:
    """Days with at least two half-hours of CPU at 80 % or more, of VMs measured long enough, at their present vCPU count."""
    by = {(v.get("vcenterKey") or "", vm_key(v)): v for v in vms if (v.get("cpuDays") or 0) >= capacity.RIGHT_CPU_MIN_DAYS}
    out: Dict[Key, int] = Counter()
    if not by:
        return out
    q = db.query(VmCpuDay.vcenter_key, VmCpuDay.vm_key, VmCpuDay.vcpu, VmCpuDay.hot_slots).filter(
        VmCpuDay.vcenter_key.in_({vc for vc, _ in by}), VmCpuDay.hot_slots > 0, VmCpuDay.day > to_vn_date(now) - dt.timedelta(days=usage.WINDOW_DAYS))
    if len(by) == 1:
        q = q.filter(VmCpuDay.vm_key == next(iter(by))[1])
    for vc, key, vcpu, hot in q:
        v = by.get((vc, key))
        if v is not None and vcpu == int(v.get("vcpu") or 0) and hot.bit_count() >= 2:
            out[_key(v)] += 1
    return out


def _changes(db: Session, rows: Dict[Key, Dict[str, Any]]) -> Dict[Key, List[Dict[str, Any]]]:
    """What people changed on each slow VM in the 24 hours before it got slow, newest first."""
    from ..events.changes import CHANGE_ACTIONS, KIND_LABELS, is_note
    from ..events.models import ChangeLog
    since = {k: parse_iso_utc(r["hotSince"]) for k, r in rows.items() if r.get("hotSince")}
    out: Dict[Key, List[Dict[str, Any]]] = {}
    for part in chunks(sorted({name for _, name in since})):
        for c in (db.query(ChangeLog).filter(ChangeLog.object_type == "vm", ChangeLog.object_name.in_(part), ChangeLog.kind.in_(CHANGE_ACTIONS),
                                             ChangeLog.vcenter_key.in_({vc for vc, _ in since}),
                                             ChangeLog.at.between(min(since.values()) - BEFORE, max(since.values()))).order_by(ChangeLog.at.desc())):
            key = (c.vcenter_key, c.object_name)
            got = out.setdefault(key, [])
            if key in since and since[key] - BEFORE <= c.at <= since[key] and len(got) < MAX_CHANGES:
                if is_note(c.kind, c.detail):
                    continue
                what = f": {c.message}" if c.kind == "vm_reconfigured" and c.message else ""
                got.append({"at": to_vn_str(c.at, "%H:%M %d/%m"), "label": KIND_LABELS[c.kind] + what, "user": c.user_name})
    return out


def plan_for_vm(db: Session, v: Dict[str, Any], found: List[Dict[str, Any]], mem: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """The plan of one VM, also of one without contention figures (off, not measured). found: its causes."""
    now, key = dt.datetime.utcnow(), _key(v)
    findings = capacity.build_compliance_findings([], [v], data_access.get_effective_policy(db, get_settings()))
    picked, ram = reclaim.rightsizing(findings, {key: v}, {key: mem})
    prices = showback.prices(db, showback.fiscal_year(db))
    cost = {key: {**v, "cost": None}}
    if any(kind != "rightsize" for kind, _f, _a in picked):       # only the VM reclaimed whole needs its systems, tier and backup
        cost = {key: {**x, "cost": calc.vm_cost(x, prices)} for x in showback.vm_inputs(db, [v])}
    return plan.steps(v, reclaim.vm_items(db, now, picked, ram, {key: v}, cost, prices, {key: mem}), found, prices)


def _cut(v: Dict[str, Any], vcpu: Optional[int], ram: Optional[int], found: List[Dict[str, Any]]) -> Dict[str, Any]:
    out: Dict[str, Any] = {k: x for k, x in (("vcpuAfter", vcpu), ("ramAfter", ram)) if x}
    out["text"] = "Giảm " + ", ".join(filter(None, (f"{int(v['vcpu'])} → {vcpu} vCPU" if vcpu else "", f"RAM {v['ramGB']:g} → {ram} GB" if ram else "")))
    held = [x["label"] for x in found if x["key"] in ("cpu_limit", "ram", "storage") or x.get("limited")]
    if held:
        out["note"] = f"Xử lý trước: {', '.join(held).lower()}. Mức dùng đo được có thể thấp hơn nhu cầu thật."
    return out


def diagnose_vms(db: Session, rows: Dict[Key, Dict[str, Any]], host_rows: Dict[Key, Dict[str, Any]], vms: List[Dict[str, Any]],
                 mem: Dict[Key, Optional[Dict[str, Any]]], now: Optional[dt.datetime] = None, path=None) -> Dict[str, Any]:
    """rows / host_rows: contention rows of the VMs to diagnose and of their hosts; vms: inventory rows of those VMs and of the others on
    the same hosts; mem: Zabbix memory per VM; path: storage hops already read (chain.hops).
    → {"vms": {key: {groups, causes, unmeasured, cut}}, "picked" / "ram": reclaim.rightsizing of `vms`,
    "facts" / "hops": VM facts and storage path by key}."""
    now = now or dt.datetime.utcnow()
    twice = {k for k, n in Counter(map(_key, vms)).items() if n > 1}       # configuration and load of two VMs of one name: not told apart
    inv = {_key(v): v for v in vms if _key(v) not in twice}
    vcs = sorted({vc for vc, _ in rows} | {vc for vc, _ in inv})
    one = [name for _, name in rows] + [name for _, name in host_rows] if len(rows) == 1 else None
    facts = baseline.by_name(db, vcs, ("vm", "host"), one)
    laggy = [k for k, r in rows.items() if (r.get("latencyMs") or 0) >= R.LATENCY[0]             # only they need their storage path
             or any(d.get("iopsLimit") for d in facts.get((k[0], "vm", k[1]), {}).get("disks") or [])]
    if path is None:
        path = chain.hops(db, [inv[k] for k in laggy if k in inv], inventory=vms)
    snaps = {(s.vcenter_key, s.vm): {"days": (now - s.oldest_at).days if s.oldest_at else 0, "count": s.snapshot_count, "sizeGB": s.size_gb}
             for s in db.query(VmSnapshotState).filter(VmSnapshotState.vcenter_key.in_(vcs), *([VmSnapshotState.vm.in_(one)] if one else []))}
    mine = [inv[k] for k in rows if k in inv]
    hot = _hot_days(db, mine, now)
    week = (now - dt.timedelta(days=READY_DAYS), now)
    ready = service.p95s(db, {k: week for k, n in hot.items() if n >= diagnose.HOT_DAYS}, names=("readyPct",))
    changes = _changes(db, {k: r for k, r in rows.items() if r["level"] != "ok"})
    findings = capacity.build_compliance_findings([], vms, data_access.get_effective_policy(db, get_settings()))
    picked, ram = reclaim.rightsizing([f for f in findings if (f.get("vcenterKey") or "", f["entity"]) not in twice], inv, mem)
    cuts = {(f.get("vcenterKey") or "", f["entity"]): after for kind, f, after in picked if kind == "rightsize"}
    per_host: Dict[Key, List[Dict[str, Any]]] = {}
    for k, after in sorted(cuts.items(), key=lambda x: (x[1] - inv[x[0]]["vcpu"], x[0])):
        v = inv[k]
        per_host.setdefault(_key(v, "host"), []).append({"vm": v["vm"], "ip": v.get("ipAddress"), "vcpu": int(v["vcpu"]), "vcpuAfter": after})
    out: Dict[Key, Dict[str, Any]] = {}
    for k, row in rows.items():
        v, hk = inv.get(k) or {}, (k[0], row.get("host") or "")
        host, f = host_rows.get(hk) or {}, facts.get((k[0], "vm", k[1]), {}) if k not in twice else {}
        c = {"row": row, "vm": v, "facts": f, "hostFacts": facts.get((k[0], "host", hk[1]), {}), "host": host, "hops": path.get((k[0], vm_key(v))),
             "snapshot": snaps.get(k), "mem": mem.get(k) if reclaim.trusted_mem(v, mem.get(k)) else None, "hotDays": hot.get(k, 0),
             "readyP95": (ready.get(k) or {}).get("readyPct"), "cut": cuts.get(k), "cuts": [x for x in per_host.get(hk, ()) if x["vm"] != k[1]][:MAX_CUTS], "changes": changes.get(k)}
        found = diagnose.causes(c)
        cut = _cut(v, cuts.get(k), ram.get(k), found) if k in cuts or k in ram else None
        member = {"slow": row["level"] != "ok", "short": diagnose.is_short(found), "extra": cut is not None}
        out[k] = {"groups": [g for g in GROUPS if member[g]], "causes": found, "cut": cut,
                  "unmeasured": diagnose.unmeasured(c) if member["slow"] or found else []}
    return {"vms": out, "picked": picked, "ram": ram, "facts": {k: facts.get((k[0], "vm", k[1]), {}) for k in out},
            "hops": {k: path.get((k[0], vm_key(inv[k]))) or [] for k in out if k in inv}}


def _roots(rows: Dict[Key, Dict[str, Any]], res: Dict[str, Any]) -> List[Dict[str, Any]]:
    """One root behind many VMs (roots.py). rows / res of diagnose_vms; VMs of one name are not told apart, so they are left out."""
    return roots.find({k: {"cluster": rows[k].get("cluster"), "host": rows[k].get("host"), "causes": res["vms"][k]["causes"], "hops": hops}
                       for k, hops in res["hops"].items()}, res["facts"])


def cluster_roots(db: Session, vc: str, cluster: str) -> Tuple[List[Dict[str, Any]], Optional[dt.datetime]]:
    """(roots of one cluster that hold at least one contended VM, when its VMs were measured); for the incident assistant."""
    rows, at = service.of_cluster(db, vc, cluster)
    of = {kind: {_key(r, "name"): r for r in rows if r["kind"] == kind} for kind in ("vm", "host")}
    signs = [r for r in of["vm"].values() if r["limitedPct"] or r["balloonMB"] or r["swappedMB"] or (r["latencyMs"] or 0) >= R.LATENCY[0]]
    if len(signs) < roots.MIN_VMS:             # no root is possible: spare the whole diagnosis
        return [], at
    res = diagnose_vms(db, of["vm"], of["host"], data_access.get_latest_combined(db, [vc])[1], {})
    hot = {name for (_vc, name), r in of["vm"].items() if r["level"] != "ok"}
    return [r for r in _roots(of["vm"], res) if r["cluster"] == cluster and hot & set(r["vms"])], at


def report(db: Session, osc=None, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """service.report + groups / causes / cut / unmeasured / plan / helps on every VM row; `roots` = one pool or host behind many slow VMs;
    `others` = VMs with a plan but no figures (off, not measured); `held` = VMs whose vCPU cut waits."""
    from ..monitoring.service import vm_metrics
    now = now or dt.datetime.utcnow()
    rep = service.report(db, osc)
    vms = data_access.get_latest_combined(db, None)[1]             # all of them, also under the owner filter: a host is shared
    rows = {_key(r, "name"): r for r in rep["vms"]}
    mem = {k: m["memory"] for k, m in vm_metrics(db).items()}
    res = diagnose_vms(db, rows, {_key(h, "name"): h for h in rep["hosts"]}, vms, mem, now)
    names = Counter(_key(r, "name") for r in rep["vms"])
    for r in rep["vms"]:
        r.update(res["vms"][_key(r, "name")] if names[_key(r, "name")] == 1 else
                 {"groups": ["slow"] if r["level"] != "ok" else [], "causes": [], "cut": None, "unmeasured": ["nguyên nhân, vì vCenter có hai VM cùng tên"]})
    rep["roots"] = [] if osc is not None and osc.active else _roots(rows, res)        # a pool is shared: its share cannot be told from some owners' VMs
    sb = showback.report(db, osc=osc, with_basis=False, vms=vms)
    raw, cost = {_key(v): v for v in vms}, {_key(v): v for v in sb["vms"]}
    rows_of = reclaim.vm_items(db, now, res["picked"], res["ram"], raw, cost, sb["prices"], mem)
    reclaim.helps(rows_of, raw, service.shortages(db))
    items: Dict[Key, List[Dict[str, Any]]] = {}
    for it in rows_of:
        items.setdefault(_key(it), []).append(it)
    for r in rep["vms"]:
        k = _key(r, "name")
        r["system"], r["plan"] = calc.system_label(cost.get(k) or {}, None), plan.steps(raw.get(k) or {}, items.get(k, []), r["causes"], sb["prices"]) if names[k] == 1 else None
        r["helps"] = next((it["helps"] for it in items.get(k, []) if it.get("helps")), None)
    rep["others"] = sorted(({"name": k[1], "vcenterKey": k[0], "ip": cost[k].get("ip"), "cluster": cost[k].get("cluster"), "system": calc.system_label(cost[k], None),
                             "plan": plan.steps(raw[k], got, [], sb["prices"])} for k, got in items.items() if k not in rows), key=lambda r: (-r["plan"]["saving"], r["name"]))
    rep["held"] = reclaim.held(vms, cost, res["picked"])
    rep["year"] = sb["year"]
    return rep


def plan_report(db: Session, osc=None) -> Dict[str, Any]:
    """Kế hoạch tối ưu VM (PDF / Excel): every VM with something to do, those that relieve contention first, then by money; the VMs whose
    vCPU cut waits; and the load before / after the cuts already made."""
    from ..showback import reclaim_track
    rep = report(db, osc)
    rows = [{"name": r["name"], "ip": r.get("ip"), "vcenterKey": r["vcenterKey"], "cluster": r.get("cluster"), "system": r["system"], "level": r.get("level"),
             "slow": r.get("level", "ok") != "ok", "helps": r.get("helps"), **r["plan"]} for r in rep["vms"] + rep["others"] if r["plan"] and r["plan"]["steps"]]
    rows.sort(key=lambda r: (not (r["slow"] or r["helps"]), -r["saving"], r["name"]))
    cuts = [r for r in reclaim_track.cleaned(db, osc)["items"] if r["effect"]]
    return {"year": rep["year"], "ownerScope": rep["ownerScope"], "rows": rows, "held": rep["held"], "cuts": cuts,
            "summary": {"vms": len(rows), "relief": sum(r["slow"] or bool(r["helps"]) for r in rows), "off": sum(r["off"] for r in rows),
                        "saving": sum(r["saving"] for r in rows), "cost": sum(r["cost"] for r in rows), "held": len(rep["held"]),
                        "worse": sum(r["effect"]["level"] == "bad" for r in cuts)}}


def for_vm(db: Session, v: Dict[str, Any], vms: List[Dict[str, Any]], mem: Optional[Dict[str, Any]], hops: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """The contention row of one VM with its diagnosis, reading only this VM and the VMs of its host. hops: its storage path
    (chain.hops with the whole inventory: shares of a volume's load)."""
    vc = v.get("vcenterKey") or ""
    row = service.for_entity(db, "vm", v["vm"], vc)
    if row is None:
        return None
    host = service.for_entity(db, "host", row["host"], vc) if row.get("host") else None
    near = [x for x in vms if (x.get("vcenterKey") or "") == vc and (x.get("host") == row.get("host") or x["vm"] == v["vm"])]
    res = diagnose_vms(db, {(vc, v["vm"]): row}, {(vc, row["host"]): host} if host else {}, near, {(vc, v["vm"]): mem},
                       path={(vc, vm_key(v)): hops})
    return {**row, **res["vms"][(vc, v["vm"])]}
