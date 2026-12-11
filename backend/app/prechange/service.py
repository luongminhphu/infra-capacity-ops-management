"""Kiểm tra trước thay đổi, DB side: one source of numbers for the page (and the PDF / Excel after it). Reads the database only
(rule 1: nothing is called on the infrastructure); the page does not follow the owner filter (the verdict and the recipients must
cover every affected VM)."""
import datetime as dt
from typing import Any, Dict, List, Optional, Set

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..timeutil import parse_iso_utc, to_iso_utc, vn_to_utc
from . import calc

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


def _backup(db: Session, vms: List[Dict[str, Any]], sys_of: Dict[tuple, Dict[str, Any]], now: dt.datetime):
    """(section, reasons). Module off / no NetBackup declared → not checked (no reason); a source in error / stale / never read →
    unknown (the verdict stays at "Cần xem lại")."""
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
    rows = {(v["vcenterKey"], v["vm"]): v for v in vms if v.get("isPoweredOn")}
    res = dr.vm_backups(db, rows, now, systems=sys_of)
    items = [{"vm": k[1], "vcenterKey": k[0], **b, "criticality": (sys_of.get(k) or {}).get("criticality")} for k, b in res.items()]
    return {"checked": True, "note": None, "items": items}, calc.backup_reasons(items)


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
    resolve = events.CiResolver(db)
    ci_of = {(v["vcenterKey"], v["vm"]): resolve({"type": "vm", "vc": vc, "name": v["vm"]}) for v in aff}
    systems = systems_of_vms(db, {c for c in ci_of.values() if c})
    sys_of = {k: systems[c] for k, c in ci_of.items() if c in systems}
    host_cis = {h["host"]: resolve({"type": "hypervisor_host", "vc": vc, "name": h["host"]}) for h in calc.target_hosts(tgt, hosts)}
    ds_cis = {n: resolve({"type": "datastore", "vc": vc, "name": n}) for n in {tgt["name"] if tgt["type"] == "datastore" else None, *(v.get("datastore") for v in aff)} - {None}}
    cluster_ci = resolve({"key": vc_key(vc, name), "type": "cluster"}) if tgt["type"] == "cluster" else None
    target_ci = cluster_ci if tgt["type"] == "cluster" else host_cis.get(name) if tgt["type"] == "host" else ds_cis.get(name)

    reasons: List[Dict[str, str]] = []
    synced = next((parse_iso_utc(m["finishedAt"]) for m in meta if m.get("vcenterKey") == vc and m.get("finishedAt")), None)
    if synced is None or now - synced > dt.timedelta(hours=STALE_HOURS):
        reasons.append(calc.reason("unknown", f"Dữ liệu vCenter {vc} cũ hơn {STALE_HOURS} giờ hoặc chưa có: số liệu có thể đã đổi.", "fresh"))
    if target_ci is None:
        reasons.append(calc.reason("unknown", "Mục tiêu chưa có trong sổ CI: chưa kiểm được sự cố và cửa sổ bảo trì.", "fresh"))
    cap_reasons, cap = calc.capacity(tgt, hosts, vms, health, policy)
    reasons += cap_reasons + calc.local_datastore(tgt, hosts, vms, datastores) + calc.datastore_unlisted(tgt, len(aff), datastores)
    backup, b_reasons = _backup(db, aff, sys_of, now)
    reasons += b_reasons

    vm_cis = {c for c in ci_of.values() if c}
    blocking = {c for c in (target_ci, *host_cis.values(), *ds_cis.values()) if c}
    all_cis = vm_cis | blocking
    open_ = events.open_on(db, all_cis)
    seen = {(e["source"], e["ciId"]) for e in open_["events"]}
    items = open_["events"] + [i for i in open_["incidents"] if (i["source"], i["ciId"]) not in seen]
    reasons += calc.event_reasons(items, blocking)

    own, others, mute = None, [], {"hosts": 0, "vms": 0}
    if target_ci is not None:
        types = _cover_types(db, sla.ci_cover(db, {target_ci})[target_ci])
        mute = {"hosts": sum(t == "hypervisor_host" for t in types.values()), "vms": sum(t == "vm" for t in types.values())}
    wins = sla.windows(db, lo, hi)
    ci_cover = sla.ci_cover(db, {w.scope_id for w in wins if w.scope == "ci" and w.scope_id})
    sys_cover = related_cis(db, [w.scope_id for w in wins if w.scope == "system" and w.scope_id]) if any(w.scope == "system" for w in wins) else {}
    for w in wins:
        row = {"id": w.id, "title": w.title, "scope": w.scope, "scopeId": w.scope_id, "startsAt": to_iso_utc(w.starts_at), "endsAt": to_iso_utc(w.ends_at)}
        if w.scope == "ci" and target_ci is not None and w.scope_id == target_ci:
            own = row
        elif w.scope == "all" or (ci_cover.get(w.scope_id, set()) | sys_cover.get(w.scope_id, set())) & all_cis:
            others.append(row)
    if others:
        reasons.append(calc.reason("warn", f"{len(others)} cửa sổ bảo trì khác trùng khung giờ và phủ đối tượng bị ảnh hưởng.", "window"))

    sys_list: Dict[int, Dict[str, Any]] = {}
    for s in sys_of.values():
        sys_list.setdefault(s["id"], {**s, "vmCount": 0})["vmCount"] += 1
    rows = [{"vm": v["vm"], "vcenterKey": v["vcenterKey"], "ip": v.get("ip"), "host": v.get("host"), "cluster": v.get("cluster"),
             "powerOn": bool(v.get("isPoweredOn")), "ramGB": v.get("ramGB"), "vcpu": v.get("vcpu"), "datastore": v.get("datastore"),
             "ciId": ci_of[(v["vcenterKey"], v["vm"])], "system": (sys_of.get((v["vcenterKey"], v["vm"])) or {}).get("id")} for v in aff]
    return {"target": {**tgt, "id": target, "ciId": target_ci}, "from": lo, "to": hi, "dataAt": synced, "ownerScopeNote": OWNER_SCOPE_NOTE,
            "limitNote": LIMIT_NOTE, "vms": rows, "systems": list(sys_list.values()), "capacity": cap, "backup": backup,
            "events": items, "windows": others, "ownWindow": own, "muteCount": mute,
            "noRecipient": {"vms": sum(1 for r in rows if r["system"] is None),
                            "systems": sum(1 for s in sys_list.values() if not s.get("ownerEmail"))},
            "reasons": reasons, "verdict": calc.verdict(reasons)}
