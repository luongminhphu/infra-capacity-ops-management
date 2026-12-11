"""Kiểm tra trước thay đổi, DB side: one source of numbers for the page (and the PDF / Excel after it). Reads the database only
(rule 1: nothing is called on the infrastructure); the page does not follow the owner filter (the verdict and the recipients must
cover every affected VM)."""
import datetime as dt
from typing import Any, Dict, List, Optional, Set

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..timeutil import parse_iso_utc, to_iso_utc, vn_to_utc
from . import calc, mail

MAX_DAYS = 14
STALE_HOURS = 24
OWNER_SCOPE_NOTE = "Trang này không áp bộ lọc owner."
LIMIT_NOTE = "VM chỉ được ghép theo datastore chính; datastore phụ của VM không có trong dữ liệu kiểm kê."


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
    from ..cmdb.impact import CHUNK
    from ..cmdb.models import Ci
    ids = list(ids)
    return {i: t for k in range(0, len(ids), CHUNK) for i, t in db.query(Ci.id, Ci.type).filter(Ci.id.in_(ids[k:k + CHUNK]))}


def _lookup(db: Session, typ: str, keys) -> Dict[str, int]:
    """source_key → CI id of the active CIs of one type, in chunks (the builder's own keys: no scan of the whole table)."""
    from ..cmdb.impact import CHUNK
    from ..cmdb.models import Ci
    ks = sorted({k for k in keys if k})
    return {k: i for n in range(0, len(ks), CHUNK)
            for i, k in db.query(Ci.id, Ci.source_key).filter(Ci.type == typ, Ci.status == "active", Ci.source_key.in_(ks[n:n + CHUNK]))}


def _below(db: Session, ids: Set[int], rels, hops: int = 1) -> Set[int]:
    """CIs reachable from `ids` over CiLink (from → to) with these relations, up to `hops` steps (the ids themselves excluded)."""
    from ..cmdb.impact import CHUNK
    from ..cmdb.models import CiLink
    seen, front = set(ids), set(ids)
    for _ in range(hops):
        cur = list(front)
        front = {t for n in range(0, len(cur), CHUNK) for (t,) in db.query(CiLink.to_ci).filter(CiLink.from_ci.in_(cur[n:n + CHUNK]), CiLink.relation.in_(rels))} - seen
        seen |= front
    return seen - set(ids)


def _links_from(db: Session, ids: Set[int], rels):
    """(from, to) CiLink pairs leaving `ids` with these relations, in chunks."""
    from ..cmdb.impact import CHUNK
    from ..cmdb.models import CiLink
    cur = list(ids)
    return [(f, t) for n in range(0, len(cur), CHUNK) for f, t in db.query(CiLink.from_ci, CiLink.to_ci).filter(CiLink.from_ci.in_(cur[n:n + CHUNK]), CiLink.relation.in_(rels))]


def _vm_ci(db: Session, vms: List[Dict[str, Any]]) -> List[Optional[int]]:
    """CI id of each VM, same order. The builder keys a VM by instanceUuid (else "<vCenter>:<uuid or name>"), so two VMs of one
    name in a vCenter stay two CIs."""
    def cands(v):
        vc, uuid = v["vcenterKey"], str(v.get("instanceUuid") or "").strip().lower()
        return ([uuid, f"{vc}:{uuid}"] if uuid else []) + [f"{vc}:{v['vm']}"]
    found = _lookup(db, "vm", (k for v in vms for k in cands(v)))
    return [next((found[k] for k in cands(v) if k in found), None) for v in vms]


def _backup(db: Session, vms: List[Dict[str, Any]], sys_of: Dict[int, Dict[str, Any]], now: dt.datetime, universe, off_too: bool):
    """(section, reasons) for `vms` (keyed by position). Module off / no NetBackup declared → not checked (no reason); a source in
    error / stale / never read → unknown (the verdict stays at "Cần xem lại"). Powered-off VMs are checked only when off_too."""
    from .. import source_status
    from ..dr import service as dr
    from ..features import get_features, is_on
    if not is_on(get_features(db), "backup"):
        return {"checked": False, "note": "Module backup đang tắt: không kiểm backup."}, []
    if not any(f == "backup" for f, _k, _c in source_status.configured()):
        return {"checked": False, "note": "Chưa khai báo nguồn NetBackup: không kiểm backup."}, []
    bad = [s for s in source_status.status_all(db, now) if s["family"] == "backup" and s["state"] != "ok"]
    if bad:
        names = ", ".join(s["name"] for s in bad)
        return ({"checked": False, "note": f"Không đọc được dữ liệu NetBackup ({names}): chưa kiểm được backup."},
                [calc.reason("unknown", f"Không kiểm được backup: nguồn NetBackup {names} lỗi hoặc dữ liệu cũ.", "backup")])
    rows = {i: v for i, v in enumerate(vms) if off_too or v.get("isPoweredOn")}
    res = dr.vm_backups(db, rows, now, systems=sys_of, universe=universe)
    items = [{"vm": rows[i]["vm"], "vcenterKey": rows[i]["vcenterKey"], **b, "criticality": (sys_of.get(i) or {}).get("criticality")} for i, b in res.items()]
    reasons = calc.backup_reasons(items)
    off = len(vms) - len(rows)
    if off:
        reasons.append(calc.reason("info", f"{off} VM tắt không kiểm backup.", "backup"))
    return {"checked": True, "note": None, "items": items}, reasons


def report(db: Session, target: str, start: Optional[str] = None, end: Optional[str] = None, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    from .. import data_access, vm_ip
    from ..cmdb.models import vc_key
    from ..config import get_settings
    from ..events import service as events, sla
    from ..models import DatastoreState, HostHealthState
    from ..owners.profile import related_cis
    from ..owners.service import systems_of_vms
    now = now or dt.datetime.utcnow()
    lo, hi = parse_window(start, end, now)
    tgt = _parse_target(target)
    vc, name = tgt["vcenterKey"], tgt["name"]
    hosts, vms, meta = data_access.get_latest_combined(db, include_import=False)
    ds_rows = {(d.vcenter_key, d.name): d for d in db.query(DatastoreState)}
    known = {"host": {(h["vcenterKey"], h["host"]) for h in hosts}, "cluster": {(h["vcenterKey"], h.get("cluster")) for h in hosts},
             "datastore": set(ds_rows)}[tgt["type"]]
    if (vc, name) not in known:
        raise HTTPException(422, f"Không có trong dữ liệu: {name[:80]}.")
    health = {(r.vcenter_key, r.host): {"maintenance": r.maintenance, "connection": r.connection} for r in db.query(HostHealthState)}
    datastores = {k: {"hostCount": d.host_count, "vmCount": d.vm_count} for k, d in ds_rows.items()}
    policy = data_access.get_effective_policy(db, get_settings())

    aff = vm_ip.attach(db, [dict(v) for v in calc.affected_vms(tgt, hosts, vms)])
    vm_ci = _vm_ci(db, aff)
    systems = systems_of_vms(db, {c for c in vm_ci if c})
    sys_of = {i: systems[c] for i, c in enumerate(vm_ci) if c in systems}
    host_cis = _lookup(db, "hypervisor_host", (vc_key(vc, h["host"]) for h in calc.target_hosts(tgt, hosts)))
    ds_id = {n: ds_rows[(vc, n)].ds_key for n in {tgt["name"] if tgt["type"] == "datastore" else None, *(v.get("datastore") for v in aff)} if (vc, n) in ds_rows}
    ds_cis = _lookup(db, "datastore", (vc_key(vc, k) for k in ds_id.values()))
    ds_ci = {n: ds_cis.get(vc_key(vc, k)) for n, k in ds_id.items()}
    cluster_ci = _lookup(db, "cluster", [vc_key(vc, name)]).get(vc_key(vc, name)) if tgt["type"] == "cluster" else None
    target_ci = (cluster_ci if tgt["type"] == "cluster" else host_cis.get(vc_key(vc, name)) if tgt["type"] == "host" else ds_ci.get(name))

    reasons: List[Dict[str, str]] = []
    synced = next((parse_iso_utc(m["finishedAt"]) for m in meta if m.get("vcenterKey") == vc and m.get("finishedAt")), None)
    if synced is None or now - synced > dt.timedelta(hours=STALE_HOURS):
        reasons.append(calc.reason("unknown", f"Dữ liệu vCenter {vc} cũ hơn {STALE_HOURS} giờ hoặc chưa có: số liệu có thể đã đổi.", "fresh"))
    if target_ci is None:
        reasons.append(calc.reason("unknown", "Mục tiêu chưa có trong sổ CI: chưa kiểm được sự cố và cửa sổ bảo trì.", "fresh"))
    cap_reasons, cap = calc.capacity(tgt, hosts, vms, health, policy)
    reasons += cap_reasons + calc.local_datastore(tgt, hosts, vms, datastores) + calc.datastore_unlisted(tgt, len(aff), datastores)
    backup, b_reasons = _backup(db, aff, sys_of, now, vms, off_too=tgt["type"] == "datastore")
    reasons += b_reasons
    missing = sum(1 for v, c in zip(aff, vm_ci) if c is None and v.get("isPoweredOn"))
    if missing:
        reasons.append(calc.reason("unknown", f"{missing} VM chưa có trong sổ CI: chưa kiểm sự cố / hệ thống của chúng.", "fresh"))

    vm_cis = {c for c in vm_ci if c}
    # a host / cluster change does not touch the datastores of its VMs (listed, never blocking); only a datastore target blocks on it
    base = {c for c in (target_ci, *host_cis.values(), *(ds_ci.values() if tgt["type"] == "datastore" else ())) if c}
    blocking = base | _below(db, base, ("runs_on", "backed_by", "on"), hops=2)      # host → server, datastore → volume → array
    rest_hosts = _lookup(db, "hypervisor_host", (vc_key(vc, n) for n in (cap or {}).get("remainingNames", [])))
    rest_names = {i: k.removeprefix(f"{vc}:") for k, i in rest_hosts.items()}
    for f, t in _links_from(db, set(rest_names), ("runs_on",)):
        rest_names[t] = rest_names[f]
    all_cis = vm_cis | _below(db, vm_cis, ("protected_by",)) | {c for c in ds_ci.values() if c} | blocking | set(rest_names)
    open_ = events.open_on(db, all_cis)
    seen = {(e["source"], e["ciId"]) for e in open_["events"]}
    items = open_["events"] + [i for i in open_["incidents"] if (i["source"], i["ciId"]) not in seen]
    reasons += calc.event_reasons(items, blocking, rest_names)

    own, others, mute = None, [], {"hosts": 0, "vms": 0}
    if target_ci is not None:
        types = _cover_types(db, sla.ci_cover(db, {target_ci})[target_ci])
        mute = {"hosts": sum(t == "hypervisor_host" for t in types.values()), "vms": sum(t == "vm" for t in types.values())}
    wins = sla.windows(db, lo, hi)
    covers = {"ci": sla.ci_cover(db, {w.scope_id for w in wins if w.scope == "ci" and w.scope_id}),
              "system": related_cis(db, [w.scope_id for w in wins if w.scope == "system" and w.scope_id]) if any(w.scope == "system" for w in wins) else {}}
    for w in wins:
        row = {"id": w.id, "title": w.title, "scope": w.scope, "scopeId": w.scope_id, "startsAt": to_iso_utc(w.starts_at), "endsAt": to_iso_utc(w.ends_at)}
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
             "powerOn": bool(v.get("isPoweredOn")), "ramGB": v.get("ramGB"), "vcpu": v.get("vcpu"), "datastore": v.get("datastore"),
             "ciId": ci, "system": (sys_of.get(i) or {}).get("id")} for i, (v, ci) in enumerate(zip(aff, vm_ci))]
    rep = {"target": {**tgt, "id": target, "ciId": target_ci}, "from": lo, "to": hi, "dataAt": synced, "ownerScopeNote": OWNER_SCOPE_NOTE,
            "limitNote": LIMIT_NOTE, "vms": rows, "systems": list(sys_list.values()), "capacity": cap, "backup": backup,
            "events": items, "windows": others, "ownWindow": own, "muteCount": mute,
            "noRecipient": {"vms": sum(1 for r in rows if r["system"] is None),
                            "systems": sum(1 for s in sys_list.values() if not s.get("ownerEmail"))},
            "reasons": reasons, "verdict": calc.verdict(reasons)}
    rep["recipients"] = [{**o, "vms": [{"vm": v["vm"], "ip": v["ip"]} for v in o["vms"]]} for o in mail.recipients(rep)]
    return rep
