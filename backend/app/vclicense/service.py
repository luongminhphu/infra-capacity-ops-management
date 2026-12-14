"""Store the vSphere licenses of each vCenter and build the one report the page reads (R3)."""
import datetime as dt
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from ..config import get_settings
from ..licensing import assess, inventory, vsphere
from ..timeutil import parse_iso_utc, to_iso_utc
from .models import KINDS, VcLicenseAssign, VcLicenseState

STALE_HOURS = 48     # license rows older than this are not used to judge hosts (the host list is fresher)


def store(db: Session, vcenter_key: str, extras: Dict[str, Any], now: Optional[dt.datetime] = None) -> int:
    """Replace the licenses of one vCenter. No "licenses" key = a source without them (cleared); None = could not be read
    (previous rows kept). Caller commits. Returns the number of keys stored."""
    extras = extras or {}
    if "licenses" in extras and extras["licenses"] is None:
        return 0
    for m in (VcLicenseState, VcLicenseAssign):
        db.query(m).filter(m.vcenter_key == vcenter_key).delete(synchronize_session=False)
    data = extras.get("licenses")
    if not data:
        db.flush()
        return 0
    now = now or dt.datetime.utcnow()
    keys, assigns = {}, {}
    for l in data.get("licenses") or []:
        keys[l["keyId"][:160]] = {
            "vcenter_key": vcenter_key, "key_id": l["keyId"][:160], "key_tail": (l.get("keyTail") or "")[:8] or None,
            "name": (l.get("name") or "")[:255], "edition_key": (l.get("editionKey") or "")[:128],
            "cost_unit": (l.get("costUnit") or "")[:64], "total": float(l.get("total") or 0), "used": float(l.get("used") or 0),
            "expires_at": parse_iso_utc(l.get("expiresAt")), "is_eval": bool(l.get("eval")), "captured_at": now}
    for a in data.get("assignments") or []:
        kid, eid = a["keyId"][:160], str(a["entityId"])[:128]
        assigns[(eid, kid)] = {
            "vcenter_key": vcenter_key, "entity_id": eid, "entity_name": str(a.get("entityName") or "")[:255],
            "kind": a.get("kind") if a.get("kind") in KINDS else "other", "key_id": kid, "captured_at": now}
    if keys:
        db.bulk_insert_mappings(VcLicenseState, list(keys.values()))
    if assigns:
        db.bulk_insert_mappings(VcLicenseAssign, list(assigns.values()))
    db.flush()
    return len(keys)


def _load(db: Session, vcenter_keys: Optional[List[str]]):
    """(vCenter keys in scope, licenses by vCenter, assignments by vCenter, oldest captured_at by vCenter)."""
    vmware = [c.key for c in get_settings().vmware_vcenters()]
    keys = [k for k in vmware if not vcenter_keys or k in vcenter_keys]
    lic_by_vc: Dict[str, list] = {k: [] for k in keys}
    asg_by_vc: Dict[str, list] = {k: [] for k in keys}
    captured: Dict[str, dt.datetime] = {}
    if keys:
        for r in db.query(VcLicenseState).filter(VcLicenseState.vcenter_key.in_(keys)):
            captured[r.vcenter_key] = min(captured.get(r.vcenter_key, r.captured_at), r.captured_at)
            lic_by_vc[r.vcenter_key].append({
                "keyId": r.key_id, "keyTail": r.key_tail, "name": r.name, "editionKey": r.edition_key, "costUnit": r.cost_unit,
                "total": r.total, "used": r.used, "expiresAt": to_iso_utc(r.expires_at), "eval": r.is_eval})
        for r in db.query(VcLicenseAssign).filter(VcLicenseAssign.vcenter_key.in_(keys)):
            asg_by_vc[r.vcenter_key].append({"entityId": r.entity_id, "entityName": r.entity_name, "kind": r.kind, "keyId": r.key_id})
    return keys, lic_by_vc, asg_by_vc, captured


def idle(db: Session, now: Optional[dt.datetime] = None) -> List[Dict[str, Any]]:
    """Keys with nothing assigned across every vCenter (Dọn rác). Reads only the license tables."""
    _, lic_by_vc, asg_by_vc, _ = _load(db, None)
    return vsphere.idle_keys(vsphere.merged(lic_by_vc, asg_by_vc, now or dt.datetime.utcnow()))


def report(db: Session, vcenter_keys: Optional[List[str]] = None, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    from .. import data_access
    now = now or dt.datetime.utcnow()
    keys, lic_by_vc, asg_by_vc, captured = _load(db, vcenter_keys)
    fresh = now - dt.timedelta(hours=STALE_HOURS)
    read_vcs = {k for k, at in captured.items() if at >= fresh}
    host_rows, _, _ = data_access.get_latest_combined(db, keys, include_import=False)
    hosts = [{"vcenterKey": h["vcenterKey"], "host": h["host"], "cluster": h.get("cluster"),
              "connected": str(h.get("status") or "connected").lower() == "connected"}
             for h in host_rows if h.get("vcenterKey") in lic_by_vc and h.get("platform", "vmware") == "vmware"]
    entitled = assess.vmware_entitled(inventory._entitlements(db), keys)
    out = vsphere.report(lic_by_vc, asg_by_vc, hosts, read_vcs, entitled, now, whole_estate=not vcenter_keys)
    out["vcenters"] = [{"key": k, "read": k in read_vcs, "capturedAt": to_iso_utc(captured.get(k))} for k in keys]
    out["hostCount"] = len(hosts)
    return out
