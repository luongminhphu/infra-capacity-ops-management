"""vCenter access review — storage, confirmation and the one report every consumer reads (page, PDF, Excel, evidence)."""
import datetime as dt
import json
from typing import Any, Dict, List, Optional, Sequence

from sqlalchemy.orm import Session

from ..config import get_settings
from ..timeutil import to_iso_utc, to_vn_date
from . import rules as R
from .models import VcAccessState, VcPermReview, VcPermState

STALE_HOURS = 26
NOTE = "Không gồm Global Permission (SSO) và thành viên group — xem ở vSphere Client."


def store(db: Session, vcenter_key: str, extras: Dict[str, Any], now: Optional[dt.datetime] = None) -> int:
    """Replace the access state of one vCenter. extras["permissions"] None = could not read (keep the previous state); missing =
    a source without vCenter permissions (Proxmox / Nutanix): its state is cleared. Caller commits."""
    extras = extras or {}
    if "permissions" in extras and extras["permissions"] is None:
        return 0
    now = now or dt.datetime.utcnow()
    old = {(r.principal_key, r.is_group, r.role_id, r.entity_moid): r for r in db.query(VcPermState).filter(VcPermState.vcenter_key == vcenter_key)}
    first_seen = {k: (r.grant_hash, r.first_seen) for k, r in old.items()}
    prev = db.get(VcAccessState, vcenter_key)
    prev_ico = (prev.ico_extra, prev.ico_checked_at or prev.captured_at) if prev and prev.ico_extra is not None else None
    db.query(VcPermState).filter(VcPermState.vcenter_key == vcenter_key).delete(synchronize_session=False)
    if prev:
        db.delete(prev)
        db.flush()
    data = extras.get("permissions")
    if not data:
        return 0
    privs = {r["id"]: list(r.get("privileges") or []) for r in data.get("roles") or []}
    roles = {}
    for r in data.get("roles") or []:
        t = R.tier(r["id"], privs[r["id"]])
        if t:
            roles[str(r["id"])] = {"name": r["name"], "label": r.get("label"), "tier": t, "sensitive": R.sensitive(privs[r["id"]])}
    ico_user = data.get("user")
    rows: Dict[tuple, Dict[str, Any]] = {}
    for p in data.get("permissions") or []:
        role = roles.get(str(p["roleId"]))
        if not role:
            continue
        ent = p.get("entity") or {}
        pkey = (p["principal"] or "").lower()
        k = (pkey, bool(p["group"]), p["roleId"], ent.get("moid") or "")
        h = R.grant_hash(p["roleId"], bool(p["propagate"]), privs[p["roleId"]])
        seen = first_seen.get(k)
        rows[k] = {"vcenter_key": vcenter_key, "principal": p["principal"][:255], "principal_key": pkey[:255], "is_group": bool(p["group"]),
                   "kind": R.kind(p["principal"], bool(p["group"]), ico_user), "role_id": p["roleId"], "role_name": role["name"][:255],
                   "tier": role["tier"], "entity_moid": k[3], "entity_type": ent.get("type"), "entity_path": (ent.get("path") or "")[:1000],
                   "is_root": bool(ent.get("isRoot")), "propagate": bool(p["propagate"]), "grant_hash": h,
                   "first_seen": seen[1] if seen and seen[0] == h else now, "captured_at": now}
    db.bulk_insert_mappings(VcPermState, list(rows.values()))
    if data.get("icoExtra") is not None:
        ico_extra, checked, note = json.dumps(list(data["icoExtra"]), ensure_ascii=False), now, None
    else:   # not checkable this time: keep the last real check and say why
        (ico_extra, checked), note = prev_ico or (None, None), (data.get("icoNote") or "")[:500] or None
    db.add(VcAccessState(vcenter_key=vcenter_key, captured_at=now, ico_user=ico_user, roles=json.dumps(roles, ensure_ascii=False),
                         ico_extra=ico_extra, ico_checked_at=checked, ico_note=note))
    db.flush()
    return len(rows)


def confirm(db: Session, ids: Sequence[int], user: str, note: str, now: Optional[dt.datetime] = None) -> int:
    """Append one review per existing permission id (captures its key + grant_hash now). Caller commits. Returns the number written."""
    now = now or dt.datetime.utcnow()
    rows = db.query(VcPermState).filter(VcPermState.id.in_(list(ids))).all()
    db.add_all([VcPermReview(vcenter_key=r.vcenter_key, principal_key=r.principal_key, is_group=r.is_group, role_id=r.role_id,
                             entity_moid=r.entity_moid, propagate=r.propagate, grant_hash=r.grant_hash, reviewed_by=user,
                             reviewed_at=now, note=(note or "")[:500] or None) for r in rows])
    return len(rows)


def _camel(r: VcPermState, sens: List[str]) -> Dict[str, Any]:
    return {"id": r.id, "vcenterKey": r.vcenter_key, "principal": r.principal, "principalKey": r.principal_key, "isGroup": r.is_group,
            "kind": r.kind, "roleId": r.role_id, "roleName": r.role_name, "tier": r.tier, "entityMoid": r.entity_moid,
            "entityType": r.entity_type, "entityPath": r.entity_path, "isRoot": r.is_root, "propagate": r.propagate,
            "grantHash": r.grant_hash, "firstSeen": r.first_seen, "sensitive": sens}


def report(db: Session, now: Optional[dt.datetime] = None, vcenter: Optional[str] = None) -> Dict[str, Any]:
    """One read per table; the same dict for the page, the PDF / Excel and the evidence pack."""
    now = now or dt.datetime.utcnow()
    today = to_vn_date(now)
    cfgs = [c for c in get_settings().vcenters() if getattr(c, "platform", "vmware") == "vmware" and (not vcenter or c.key == vcenter)]
    keys = [c.key for c in cfgs]
    states = {s.vcenter_key: s for s in db.query(VcAccessState).filter(VcAccessState.vcenter_key.in_(keys))} if keys else {}
    roles = {k: json.loads(s.roles or "{}") for k, s in states.items()}
    perms = db.query(VcPermState).filter(VcPermState.vcenter_key.in_(keys)).order_by(VcPermState.vcenter_key, VcPermState.principal_key,
                                                                                     VcPermState.id).all() if keys else []
    revs = [{"vcenterKey": r.vcenter_key, "principalKey": r.principal_key, "isGroup": r.is_group, "roleId": r.role_id,
             "entityMoid": r.entity_moid, "grantHash": r.grant_hash, "reviewedAt": r.reviewed_at, "reviewedBy": r.reviewed_by, "note": r.note}
            for r in db.query(VcPermReview).filter(VcPermReview.vcenter_key.in_(keys)).all()] if keys else []
    rows = [_camel(p, (roles.get(p.vcenter_key, {}).get(str(p.role_id)) or {}).get("sensitive", [])) for p in perms]
    def _checked(s):    # the retained check counts only while it is recent
        at = s.ico_checked_at or s.captured_at
        return s.ico_extra is not None and (now - at).total_seconds() <= STALE_HOURS * 3600

    ico = [{"vcenterKey": k, "icoUser": s.ico_user, "icoExtra": json.loads(s.ico_extra) if _checked(s) else None,
            "icoCheckedAt": to_iso_utc(s.ico_checked_at or s.captured_at) if s.ico_extra is not None else None, "icoNote": s.ico_note}
           for k, s in states.items()]
    found = R.findings(rows, ico, revs, today)
    names = {c.key: getattr(c, "name", None) or c.key for c in cfgs}
    for f in found:
        f["vcenterName"] = names.get(f["vcenterKey"], f["vcenterKey"])
    by_row: Dict[int, List[str]] = {}
    for f in found:
        if f["stateId"] is not None:
            by_row.setdefault(f["stateId"], []).append(f["code"])
    idx = R.review_index(revs)
    for r in rows:
        r.update(review=R.review_status(r, idx, today), findings=by_row.get(r["id"], []), vcenterName=names.get(r["vcenterKey"]))
        r["firstSeen"] = to_iso_utc(r["firstSeen"])
        r["review"]["reviewedAt"] = to_iso_utc(r["review"]["reviewedAt"])
    vcs = []
    for c in cfgs:
        s = states.get(c.key)
        ico_row = next((i for i in ico if i["vcenterKey"] == c.key), None)
        status = "unknown" if not ico_row or ico_row["icoExtra"] is None else ("bad" if ico_row["icoExtra"] else "ok")
        mine = [r for r in rows if r["vcenterKey"] == c.key]
        vcs.append({"key": c.key, "name": names[c.key], "read": bool(s), "capturedAt": to_iso_utc(s.captured_at) if s else None,
                    "stale": bool(s) and (now - s.captured_at).total_seconds() > STALE_HOURS * 3600,
                    "icoUser": s.ico_user if s else None, "icoExtra": ico_row["icoExtra"] if ico_row else None, "icoStatus": status,
                    "icoCheckedAt": ico_row["icoCheckedAt"] if ico_row else None, "icoNote": ico_row["icoNote"] if ico_row else None,
                    "counts": {"person": sum(r["kind"] == "person" for r in mine), "builtin": sum(r["kind"] != "person" for r in mine),
                               "tierA": sum(r["kind"] == "person" and r["tier"] == "A" for r in mine),
                               "findings": sum(f["vcenterKey"] == c.key and f["level"] is not None for f in found)}})
    grants = [r for r in rows if r["kind"] == "person"]
    builtin = [r for r in rows if r["kind"] != "person"]
    summary = {"vcenters": len(vcs), "unread": sum(not v["read"] for v in vcs), "stale": sum(v["stale"] for v in vcs),
               "grants": len(grants), "tierA": sum(r["tier"] == "A" for r in grants), "builtin": len(builtin),
               "builtinPending": sum(r["review"]["status"] == "pending" for r in builtin),
               **{rule: sum(f["rule"] == rule for f in found) for rule in ("V01", "V02", "V03", "V04")},
               "icoUnknown": sum(v["icoStatus"] == "unknown" for v in vcs)}
    return {"vcenters": vcs, "grants": grants, "builtin": builtin, "findings": found, "summary": summary, "note": NOTE}
