"""Kiểm tra trước thay đổi, DB side: one source of numbers for the page (and the PDF / Excel after it). Reads the database only
(rule 1: nothing is called on the infrastructure); the page does not follow the owner filter (the verdict and the recipients must
cover every affected VM)."""
import datetime as dt
from typing import Any, Dict, List, Optional, Set, Tuple

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..shared.identity import vm_ident
from ..timeutil import parse_iso_utc, vn_to_utc
from . import calc, mail

MAX_DAYS = 14
STALE_HOURS = 24
OWNER_SCOPE_NOTE = "Trang này không áp bộ lọc owner."


def parse_window(start: Optional[str], end: Optional[str], now: Optional[dt.datetime] = None):
    """(from, to) in UTC; default tomorrow 22:00 → 02:00 Vietnam time. to > from and at most 14 days, else 422."""
    from ..spend.fiscal import today_vn
    now = now or dt.datetime.utcnow()
    try:
        lo = parse_iso_utc(start) if start else vn_to_utc(today_vn(now) + dt.timedelta(days=1), 22)
        hi = parse_iso_utc(end) if end else lo + dt.timedelta(hours=4)
    except (ValueError, OverflowError):
        raise HTTPException(422, "Khung giờ không hợp lệ: dùng định dạng ISO 8601.")
    if hi <= lo or hi - lo > dt.timedelta(days=MAX_DAYS):
        raise HTTPException(422, f"Khung giờ phải có giờ kết thúc sau giờ bắt đầu và không quá {MAX_DAYS} ngày.")
    if hi <= now:
        raise HTTPException(422, "Khung giờ đã qua.")
    return lo, hi


def _parse_target(t: str) -> Dict[str, Any]:
    from ..outage.calc import parse_target
    try:
        if len(t) > 300:
            raise ValueError
        parsed = parse_target(t)
    except ValueError:
        parsed = {}
    if parsed.get("type") not in calc.TYPES:
        raise HTTPException(422, "Mục tiêu không hợp lệ: dùng host / cluster / datastore:vCenter:tên.")
    return parsed


def _cover_types(db: Session, ids: Set[int]) -> Dict[int, str]:
    from ..cmdb.models import Ci
    from ..cmdb.registry import chunks
    return {i: t for part in chunks(list(ids)) for i, t in db.query(Ci.id, Ci.type).filter(Ci.id.in_(part))}


def _lookup(db: Session, typ: str, keys) -> Dict[str, int]:
    """source_key → CI id of the active CIs of one type, in chunks (the builder's own keys: no scan of the whole table)."""
    from ..cmdb.models import Ci
    from ..cmdb.registry import chunks
    return {k: i for part in chunks(sorted({k for k in keys if k}))
            for i, k in db.query(Ci.id, Ci.source_key).filter(Ci.type == typ, Ci.status == "active", Ci.source_key.in_(part))}


def _below(db: Session, ids: Set[int], rels, hops: int = 1) -> Set[int]:
    """CIs reachable from `ids` over CiLink (from → to) with these relations, up to `hops` steps (the ids themselves excluded)."""
    seen, front = set(ids), set(ids)
    for _ in range(hops):
        front = {t for _f, t in _links_from(db, front, rels)} - seen
        seen |= front
    return seen - set(ids)


def _links_from(db: Session, ids: Set[int], rels):
    """(from, to) CiLink pairs leaving `ids` with these relations, in chunks."""
    from ..cmdb.models import CiLink
    from ..cmdb.registry import chunks
    return [(f, t) for part in chunks(list(ids)) for f, t in db.query(CiLink.from_ci, CiLink.to_ci).filter(CiLink.from_ci.in_(part), CiLink.relation.in_(rels))]


def host_state(db: Session, keys: List[str]) -> Tuple[Dict[Any, Any], Dict[Any, Any], Set[Any]]:
    """(health, datastores, hosts using vSAN) of these vCenters, keyed (vCenter, name): what decides whether a host may be emptied."""
    from ..correlation.models import NetIface
    from ..models import DatastoreState as D, HostHealthState as H
    health = {(vc, h): {"maintenance": m, "connection": c} for vc, h, m, c in
              db.query(H.vcenter_key, H.host, H.maintenance, H.connection).filter(H.vcenter_key.in_(keys))}
    datastores = {(vc, n): {"hostCount": hc, "vmCount": vmc} for vc, n, hc, vmc in
                  db.query(D.vcenter_key, D.name, D.host_count, D.vm_count).filter(D.vcenter_key.in_(keys))}
    vsan = {(k, ref) for k, ref in db.query(NetIface.source_key, NetIface.owner_ref)
            .filter(NetIface.role == "vsan", NetIface.owner_kind == "host", NetIface.source_kind == "vcenter")}
    return health, datastores, vsan


def _vms_on(db: Session, vc: str, ds_key: str) -> Optional[Set[str]]:
    """Instance UUIDs (else names) of the VMs with data on this datastore; None when the source does not list them."""
    from ..models import VmDatastoreState as S
    rows = db.query(S.instance_uuid, S.vm).filter(S.vcenter_key == vc, S.ds_key == ds_key).all()
    if not rows and db.query(S.id).filter(S.vcenter_key == vc).first() is None:
        return None
    return {vm_ident(u, vm) for u, vm in rows}


def _ds_text(tgt: Dict[str, Any], v: Dict[str, Any]) -> Optional[str]:
    main = v.get("datastore")
    return main if tgt["type"] != "datastore" or main == tgt["name"] else f"{tgt['name']} (chính: {main or 'không rõ'})"


def vm_cands(v: Dict[str, Any]) -> List[str]:
    """CI source keys a VM row can have, best first: the builder keys a VM by instanceUuid (else "<vCenter>:<uuid or name>"), so two
    VMs of one name in a vCenter stay two CIs."""
    vc, uuid = v["vcenterKey"], str(v.get("instanceUuid") or "").strip().lower()
    return ([uuid, f"{vc}:{uuid}"] if uuid else []) + [f"{vc}:{v['vm']}"]


def _vm_ci(db: Session, vms: List[Dict[str, Any]]) -> List[Optional[int]]:
    """CI id of each VM, same order."""
    found = _lookup(db, "vm", (k for v in vms for k in vm_cands(v)))
    return [next((found[k] for k in vm_cands(v) if k in found), None) for v in vms]


def _backup(db: Session, vms: List[Dict[str, Any]], sys_of: Dict[int, Dict[str, Any]], now: dt.datetime, universe, off_too: bool):
    """(section, reasons, per-VM) for `vms` (per-VM keyed by position: {state, label, lastBackupAt, hoursSince, rpoHours}). Module off /
    no NetBackup declared → not checked (no reason); a source in error / stale / never read → unknown (the verdict stays at
    "Cần xem lại"). Powered-off VMs are checked only when off_too."""
    from ..dr import service as dr
    why = dr.backup_unusable(db, now)
    if why and why[0] in ("off", "nosource"):
        return {"checked": False, "note": f"{why[1]}: không kiểm backup."}, [], {}
    if why:
        text = why[1]
        return ({"checked": False, "note": f"{text}: chưa kiểm được backup."},
                [calc.reason("unknown", f"Không kiểm được backup: {text[0].lower() + text[1:]}.", "backup")], {})
    rows = {i: v for i, v in enumerate(vms) if off_too or v.get("isPoweredOn")}
    res = dr.vm_backups(db, rows, now, systems=sys_of, universe=universe)
    per_vm = {i: {"state": b["state"], "label": calc.BACKUP_LABEL[b["state"]], "lastBackupAt": b["lastBackupAt"], "hoursSince": b["hoursSince"], "rpoHours": b["rpoHours"]}
              for i, b in res.items()}
    reasons = calc.backup_reasons([{"vm": rows[i]["vm"], "state": b["state"], "criticality": (sys_of.get(i) or {}).get("criticality")} for i, b in per_vm.items()])
    off = len(vms) - len(rows)
    if off:
        reasons.append(calc.reason("info", f"{off} VM tắt không kiểm backup.", "backup"))
    return {"checked": True, "note": None}, reasons, per_vm


def report(db: Session, target: str, start: Optional[str] = None, end: Optional[str] = None, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    from .. import data_access, vm_ip
    from ..cmdb.models import vc_key
    from ..baseline.service import placement
    from ..config import get_settings
    from ..events import service as events, sla
    from ..models import DatastoreState, HostHealthState
    from ..owners.profile import related_cis
    from ..owners.service import systems_of_vms
    from ..sources import platform_of
    now = now or dt.datetime.utcnow()
    lo, hi = parse_window(start, end, now)
    tgt = _parse_target(target)
    vc, name = tgt["vcenterKey"], tgt["name"]
    all_hosts, all_vms, meta = data_access.get_latest_combined(db, include_import=False)
    hosts, vms = ([r for r in rows if r["vcenterKey"] == vc] for rows in (all_hosts, all_vms))
    ds_rows = {n: (key, hc, vmc) for n, key, hc, vmc in db.query(DatastoreState.name, DatastoreState.ds_key, DatastoreState.host_count, DatastoreState.vm_count)
               .filter(DatastoreState.vcenter_key == vc)}
    known = {"host": {h["host"] for h in hosts}, "cluster": {h.get("cluster") for h in hosts}, "datastore": set(ds_rows)}[tgt["type"]]
    if name not in known:
        raise HTTPException(422, f"Không có trong dữ liệu: {name[:80]}.")
    health = {(vc, host): {"maintenance": m, "connection": c}
              for host, m, c in db.query(HostHealthState.host, HostHealthState.maintenance, HostHealthState.connection).filter(HostHealthState.vcenter_key == vc)}
    datastores = {(vc, n): {"hostCount": hc, "vmCount": vmc} for n, (_k, hc, vmc) in ds_rows.items()}
    policy = data_access.get_effective_policy(db, get_settings())

    on = _vms_on(db, vc, ds_rows[name][0]) if tgt["type"] == "datastore" else None
    aff_raw = calc.affected_vms(tgt, hosts, vms, on)
    unmatched = None if on is None else len(on - {vm_ident(v.get("instanceUuid"), v["vm"]) for v in aff_raw})
    aff = vm_ip.attach(db, [dict(v) for v in aff_raw])
    cap_reasons, cap = calc.capacity(tgt, hosts, vms, health, policy, [v for v in aff_raw if v.get("isPoweredOn")])
    vm_ci = _vm_ci(db, aff)
    systems = systems_of_vms(db, {c for c in vm_ci if c})
    sys_of = {i: systems[c] for i, c in enumerate(vm_ci) if c in systems}
    t_names = [h["host"] for h in calc.target_hosts(tgt, hosts)]
    host_ci = _lookup(db, "hypervisor_host", (vc_key(vc, n) for n in {*t_names, *(cap or {}).get("remainingNames", [])}))
    by_name = {n: host_ci.get(vc_key(vc, n)) for n in {*t_names, *(cap or {}).get("remainingNames", [])}}
    target_hosts_ci = {n: by_name[n] for n in t_names if by_name[n]}
    ds_id = {n: ds_rows[n][0] for n in {name if tgt["type"] == "datastore" else None, *(v.get("datastore") for v in aff)} if n in ds_rows}
    ds_cis = _lookup(db, "datastore", (vc_key(vc, k) for k in ds_id.values()))
    ds_ci = {n: ds_cis.get(vc_key(vc, k)) for n, k in ds_id.items()}
    cluster_ci = _lookup(db, "cluster", [vc_key(vc, name)]).get(vc_key(vc, name)) if tgt["type"] == "cluster" else None
    target_ci = (cluster_ci if tgt["type"] == "cluster" else target_hosts_ci.get(name) if tgt["type"] == "host" else ds_ci.get(name))

    reasons: List[Dict[str, str]] = []
    synced = next((parse_iso_utc(m["finishedAt"]) for m in meta if m.get("vcenterKey") == vc and m.get("finishedAt")), None)
    if synced is None or now - synced > dt.timedelta(hours=STALE_HOURS):
        reasons.append(calc.reason("unknown", f"Dữ liệu vCenter {vc} cũ hơn {STALE_HOURS} giờ hoặc chưa có: số liệu có thể đã đổi.", "fresh"))
    if target_ci is None:
        reasons.append(calc.reason("unknown", "Mục tiêu chưa có trong sổ CI: chưa kiểm được sự cố và cửa sổ bảo trì.", "fresh"))
    tied = []
    if tgt["type"] != "datastore":
        near = sorted({n for v in aff for n in (v["vm"], v.get("cluster")) if n})
        tied = calc.stuck_vms(tgt, hosts, vms, health, placement(db, [vc], now, near) if platform_of(vc) == "vmware" else None)
    reasons += cap_reasons + calc.local_datastore(tgt, hosts, vms, datastores) + tied + calc.datastore_unlisted(tgt, len(aff), datastores, unmatched)
    backup, b_reasons, per_vm = _backup(db, aff, sys_of, now, all_vms, off_too=tgt["type"] == "datastore")
    reasons += b_reasons
    missing = sum(1 for v, c in zip(aff, vm_ci) if c is None and v.get("isPoweredOn"))
    if missing:
        reasons.append(calc.reason("unknown", f"{missing} VM chưa có trong sổ CI: chưa kiểm sự cố / hệ thống của chúng.", "fresh"))

    vm_cis = {c for c in vm_ci if c}
    # the (other) datastores of the VMs are listed, never blocking: only a datastore target is
    base = {c for c in (target_ci, *target_hosts_ci.values()) if c}
    blocking = base | _below(db, base, ("runs_on", "backed_by", "on"), hops=2)      # host → server, datastore → volume → array
    rest_names = {by_name[n]: n for n in (cap or {}).get("remainingNames", []) if by_name[n]}
    for f, t in _links_from(db, set(rest_names), ("runs_on",)):
        rest_names[t] = rest_names[f]
    all_cis = vm_cis | _below(db, vm_cis, ("protected_by",)) | {c for c in ds_ci.values() if c} | blocking | set(rest_names)
    items = events.open_on(db, all_cis)["items"]
    own_cis = {c for c in (target_ci, *(target_hosts_ci.values() if tgt["type"] == "cluster" else ())) if c}
    reasons += calc.event_reasons(items, blocking, rest_names, own_cis)

    wins = sla.windows(db, lo, hi)
    cover = sla.ci_cover(db, {c for c in (target_ci, *(w.scope_id for w in wins if w.scope == "ci")) if c})
    own, others, mute = None, [], {"hosts": 0, "vms": 0}
    if target_ci is not None:
        types = _cover_types(db, cover[target_ci])
        mute = {"hosts": sum(t == "hypervisor_host" for t in types.values()), "vms": sum(t == "vm" for t in types.values())}
    covers = {"ci": cover, "system": related_cis(db, [w.scope_id for w in wins if w.scope == "system" and w.scope_id]) if any(w.scope == "system" for w in wins) else {}}
    for w in wins:
        row = sla.window_out(w, {}, now)
        if w.scope == "ci" and target_ci is not None and w.scope_id == target_ci:
            own = row
        elif w.scope == "all" or covers.get(w.scope, {}).get(w.scope_id, set()) & all_cis:
            others.append(row)
    if others:
        reasons.append(calc.reason("warn", f"{len(others)} cửa sổ bảo trì khác trùng khung giờ và phủ đối tượng bị ảnh hưởng.", "window"))

    sys_list: Dict[int, Dict[str, Any]] = {}
    for s in sys_of.values():
        sys_list.setdefault(s["id"], {**s, "vmCount": 0})["vmCount"] += 1
    rows = [{"vm": v["vm"], "vcenterKey": v["vcenterKey"], "ip": v.get("ip"), "host": v.get("host"), "cluster": v.get("cluster"),
             "powerOn": bool(v.get("isPoweredOn")), "ramGB": v.get("ramGB"), "vcpu": v.get("vcpu"), "datastore": _ds_text(tgt, v),
             "ciId": ci, "system": (sys_of.get(i) or {}).get("id"), "backup": per_vm.get(i)} for i, (v, ci) in enumerate(zip(aff, vm_ci))]
    reasons.sort(key=lambda r: (calc.REASON_ORDER[r["level"]], r["kind"] != "target"))
    rep = {"target": {**tgt, "id": target, "ciId": target_ci, "typeText": calc.TYPE_TEXT[tgt["type"]]}, "from": lo, "to": hi, "dataAt": synced, "ownerScopeNote": OWNER_SCOPE_NOTE,
           "vms": rows, "systems": list(sys_list.values()), "capacity": cap, "backup": backup,
           "events": items, "windows": others, "ownWindow": own, "muteCount": mute,
           "noRecipient": {"vms": sum(1 for r in rows if r["system"] is None),
                           "systems": sum(1 for s in sys_list.values() if not s.get("ownerEmail"))},
           "reasons": reasons, "verdict": calc.verdict(reasons)}
    rep["recipients"] = mail.recipients(rep)
    return rep
