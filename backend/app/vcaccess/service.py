"""vCenter access review — storage, confirmation and the one report every consumer reads (page, PDF, Excel, evidence)."""
import datetime as dt
import json
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy import and_, func
from sqlalchemy.orm import Session

from ..config import get_settings
from ..timeutil import to_iso_utc, to_vn_date
from . import rules as R
from .models import VcAccessState, VcPermReview, VcPermState
from .text import KPI

# optional parts of one vCenter read (vcenter/client.py): None in extras = that part could not be read
PARTS = {"alarms": "cảnh báo vCenter", "config": "cấu hình host và VM", "network": "mạng ảo", "permissions": "phân quyền", "licenses": "license vSphere",
         "perf": "số đo hiệu suất", "events": "nhật ký sự kiện"}
STALE = dt.timedelta(hours=26)
NOTE = "Không gồm Global Permission (SSO) và thành viên group — xem ở vSphere Client."


def _fresh(at: dt.datetime, now: dt.datetime) -> bool:
    return now - at <= STALE


def _reads(extras: Dict[str, Any]) -> str:
    failed = ["datastore, snapshot và sức khoẻ host"] if extras.get("error") else []
    failed += [label for k, label in PARTS.items() if k in extras and extras[k] is None]
    spbm = ((extras.get("config") or {}).get("spbm") or {}).get("status", "ok")
    if spbm != "ok":
        failed.append("storage policy" + (" (thiếu quyền StorageProfile.View)" if spbm == "noPermission" else ""))
    return json.dumps({"failed": failed, "blocked": extras.get("blocked") or []}, ensure_ascii=False)


def store(db: Session, vcenter_key: str, extras: Dict[str, Any], now: Optional[dt.datetime] = None) -> int:
    """Update the access state of one vCenter in place (rows keep their id). extras["permissions"] None / without roles or
    permissions = could not read (keep the previous state); missing = a source without vCenter permissions (Proxmox / Nutanix):
    its state is cleared. A different vcenterUuid than the stored one = another vCenter behind the key: nothing is inherited.
    Caller commits."""
    extras = extras or {}
    data = extras.get("permissions")
    prev = db.get(VcAccessState, vcenter_key)
    if prev:
        prev.reads = _reads(extras)       # also when the permissions themselves could not be read
    if "permissions" in extras and not (data and data.get("permissions") and data.get("roles")):
        return 0
    now = now or dt.datetime.utcnow()
    if not data:
        db.query(VcPermState).filter(VcPermState.vcenter_key == vcenter_key).delete(synchronize_session=False)
        if prev:
            db.delete(prev)
        db.flush()
        return 0
    uuid = (str(extras["vcenterUuid"])[:64] if extras.get("vcenterUuid") else None)
    same_vc = not (prev and prev.vcenter_uuid and uuid and prev.vcenter_uuid != uuid)
    ico_user = data.get("user")
    keep_ico = bool(prev and same_vc and prev.ico_extra is not None and (prev.ico_user or "").lower() == (ico_user or "").lower())
    prev_ico = (prev.ico_extra, prev.ico_checked_at or prev.captured_at) if keep_ico else None
    old = {(r.principal_key, r.is_group, r.role_id, r.entity_moid): r for r in db.query(VcPermState).filter(VcPermState.vcenter_key == vcenter_key)} if same_vc else {}
    if not same_vc:
        db.query(VcPermState).filter(VcPermState.vcenter_key == vcenter_key).delete(synchronize_session=False)
    privs = {r["id"]: list(r.get("privileges") or []) for r in data["roles"]}
    roles = {}
    for r in data["roles"]:
        t = R.tier(r["id"], privs[r["id"]])
        if t:
            roles[str(r["id"])] = {"name": r["name"], "tier": t, "sensitive": R.sensitive(privs[r["id"]]),
                                   "browseOnly": R.ico_allowed(privs[r["id"]], R.ICO_ROLE_OK)}
    rows: Dict[tuple, Dict[str, Any]] = {}
    for p in data["permissions"]:
        role = roles.get(str(p["roleId"]))
        if not role:
            continue
        ent = p.get("entity") or {}
        pkey = (p["principal"] or "").lower()
        k = (pkey[:255], bool(p["group"]), p["roleId"], ent.get("moid") or "")
        h = R.grant_hash(p["roleId"], bool(p["propagate"]), privs[p["roleId"]])
        seen = old.get(k)
        rows[k] = {"vcenter_key": vcenter_key, "principal": p["principal"][:255], "principal_key": k[0], "is_group": k[1],
                   "kind": R.kind(p["principal"], k[1], ico_user), "role_id": p["roleId"], "role_name": role["name"][:255],
                   "tier": role["tier"], "entity_moid": k[3], "entity_type": ent.get("type"), "entity_path": (ent.get("path") or "")[:1000],
                   "is_root": bool(ent.get("isRoot")), "propagate": bool(p["propagate"]), "grant_hash": h,
                   "first_seen": seen.first_seen if seen and seen.grant_hash == h else now, "captured_at": now}
    db.query(VcPermState).filter(VcPermState.id.in_([r.id for k, r in old.items() if k not in rows])).delete(synchronize_session=False)
    db.bulk_update_mappings(VcPermState, [{**v, "id": old[k].id} for k, v in rows.items() if k in old])
    db.bulk_insert_mappings(VcPermState, [v for k, v in rows.items() if k not in old])
    if data.get("icoExtra") is not None:
        ico_extra, checked, note = json.dumps(list(data["icoExtra"]), ensure_ascii=False), now, None
    else:   # not checkable this time: keep the last real check and say why
        (ico_extra, checked), note = prev_ico or (None, None), (data.get("icoNote") or "")[:500] or None
    state = prev or VcAccessState(vcenter_key=vcenter_key)
    state.vcenter_uuid, state.captured_at, state.ico_user = uuid, now, ico_user
    state.roles, state.ico_extra, state.ico_checked_at, state.ico_note = json.dumps(roles, ensure_ascii=False), ico_extra, checked, note
    state.reads = _reads(extras)
    db.add(state)
    db.flush()
    return len(rows)


def confirm(db: Session, items: Sequence[Tuple[int, str]], user: str, note: str, now: Optional[dt.datetime] = None) -> Dict[str, int]:
    """Append one review per (id, grant_hash) that still exists with the same hash on a vCenter whose read is not stale — what the
    admin saw is what gets confirmed. Caller commits."""
    now = now or dt.datetime.utcnow()
    want = dict(items)
    rows = db.query(VcPermState).filter(VcPermState.id.in_(list(want))).all() if want else []
    fresh = {s.vcenter_key for s in db.query(VcAccessState).filter(VcAccessState.vcenter_key.in_({r.vcenter_key for r in rows}))
             if _fresh(s.captured_at, now)} if rows else set()
    ok = [r for r in rows if want[r.id] == r.grant_hash and r.vcenter_key in fresh]
    db.add_all([VcPermReview(vcenter_key=r.vcenter_key, principal_key=r.principal_key, is_group=r.is_group, role_id=r.role_id,
                             entity_moid=r.entity_moid, grant_hash=r.grant_hash, reviewed_by=user,
                             reviewed_at=now, note=(note or "")[:500] or None) for r in ok])
    return {"confirmed": len(ok), "skipped": len(want) - len(ok)}


def _camel(r: VcPermState, sens: List[str]) -> Dict[str, Any]:
    return {"id": r.id, "vcenterKey": r.vcenter_key, "principal": r.principal, "principalKey": r.principal_key, "isGroup": r.is_group,
            "kind": r.kind, "roleId": r.role_id, "roleName": r.role_name, "tier": r.tier, "entityMoid": r.entity_moid,
            "entityType": r.entity_type, "entityPath": r.entity_path, "isRoot": r.is_root, "propagate": r.propagate,
            "grantHash": r.grant_hash, "firstSeen": r.first_seen, "sensitive": sens}


def _latest_reviews(db: Session, keys: Sequence[str]) -> List[Dict[str, Any]]:
    """The newest review per permission and grant hash (a review only counts for the same hash; the newest one decides)."""
    cols = (VcPermReview.vcenter_key, VcPermReview.principal_key, VcPermReview.is_group, VcPermReview.role_id, VcPermReview.entity_moid,
            VcPermReview.grant_hash)
    last = db.query(*cols, func.max(VcPermReview.reviewed_at).label("m")).filter(VcPermReview.vcenter_key.in_(keys)).group_by(*cols).subquery()
    q = db.query(VcPermReview).join(last, and_(*[c == last.c[c.key] for c in cols], VcPermReview.reviewed_at == last.c.m))
    return [{"vcenterKey": r.vcenter_key, "principalKey": r.principal_key, "isGroup": r.is_group, "roleId": r.role_id,
             "entityMoid": r.entity_moid, "grantHash": r.grant_hash, "reviewedAt": r.reviewed_at, "reviewedDate": to_vn_date(r.reviewed_at),
             "reviewedBy": r.reviewed_by, "note": r.note} for r in q]


def _vcenters() -> List[Any]:
    return [c for c in get_settings().vcenters() if getattr(c, "platform", "vmware") == "vmware"]


def report(db: Session, now: Optional[dt.datetime] = None, vcenter: Optional[str] = None) -> Dict[str, Any]:
    """One read per table; the same dict for the page, the PDF / Excel and the evidence pack."""
    now = now or dt.datetime.utcnow()
    today = to_vn_date(now)
    cfgs = [c for c in _vcenters() if not vcenter or c.key == vcenter]
    keys = [c.key for c in cfgs]
    states = {s.vcenter_key: s for s in db.query(VcAccessState).filter(VcAccessState.vcenter_key.in_(keys))} if keys else {}
    roles = {k: json.loads(s.roles or "{}") for k, s in states.items()}
    perms = db.query(VcPermState).filter(VcPermState.vcenter_key.in_(keys)).order_by(VcPermState.vcenter_key, VcPermState.principal_key,
                                                                                     VcPermState.id).all() if keys else []
    idx = R.review_index(_latest_reviews(db, keys) if keys else [])
    rows = [_camel(p, (roles.get(p.vcenter_key, {}).get(str(p.role_id)) or {}).get("sensitive", [])) for p in perms]
    names = {c.key: getattr(c, "name", None) or c.key for c in cfgs}
    for r in rows:      # review_status once per row; findings read it
        r["review"] = R.review_status(r, idx, today)
        r["browseOnly"] = bool((roles.get(r["vcenterKey"], {}).get(str(r["roleId"])) or {}).get("browseOnly"))
    ds_scan = {c.key for c in cfgs if getattr(c, "ds_scan", False)}
    ico = {}
    for k, s in states.items():
        at = s.ico_checked_at or s.captured_at    # the retained check counts only while it is recent
        extra = json.loads(s.ico_extra) if s.ico_extra is not None and _fresh(at, now) else None
        ico[k] = {"vcenterKey": k, "icoUser": s.ico_user, "icoExtra": extra, "icoNote": s.ico_note, "dsScan": k in ds_scan,
                  "icoCheckedAt": to_iso_utc(at) if s.ico_extra is not None else None}
    found = R.findings(rows, list(ico.values()))
    by_row: Dict[int, List[str]] = {}
    found_n: Dict[str, int] = {}
    for f in found:
        f["vcenterName"] = names.get(f["vcenterKey"], f["vcenterKey"])
        if f["stateId"] is not None:
            by_row.setdefault(f["stateId"], []).append(f["code"])
        if f["level"] is not None:
            found_n[f["vcenterKey"]] = found_n.get(f["vcenterKey"], 0) + 1
    by_vc: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        r.update(findings=by_row.get(r["id"], []), vcenterName=names.get(r["vcenterKey"]), firstSeen=to_iso_utc(r["firstSeen"]))
        r["review"]["reviewedAt"] = to_iso_utc(r["review"]["reviewedAt"])
        by_vc.setdefault(r["vcenterKey"], []).append(r)
    vcs = []
    for c in cfgs:
        s, i, mine = states.get(c.key), ico.get(c.key), by_vc.get(c.key, [])
        extra = i["icoExtra"] if i else None
        bad_extra, bad_rows = R.ico_excess(i or {}, [r for r in mine if r["kind"] == "ico"])
        allowed_held = [p for p in extra or [] if p not in bad_extra]
        reads = json.loads(s.reads) if s and s.reads else {}
        status = "bad" if bad_rows else "unknown" if extra is None else "bad" if bad_extra else "ok"
        vcs.append({"key": c.key, "name": names[c.key], "read": bool(s), "capturedAt": to_iso_utc(s.captured_at) if s else None,
                    "stale": bool(s) and not _fresh(s.captured_at, now),
                    "icoUser": s.ico_user if s else None, "icoExtra": extra, "icoExtraText": R.head(bad_extra, 5) if bad_extra else "",
                    "icoAllowedText": R.head([f"{p} ({R.ALLOWED_WHY[p]})" for p in allowed_held], 5), "icoStatus": status,
                    "icoCheckedAt": i["icoCheckedAt"] if i else None, "icoNote": i["icoNote"] if i else None,
                    "readFailed": reads.get("failed"), "readBlocked": reads.get("blocked") or [],      # readFailed None = no sync since the lock
                    "counts": {"person": sum(r["kind"] == "person" for r in mine), "builtin": sum(r["kind"] != "person" for r in mine),
                               "tierA": sum(r["kind"] == "person" and r["tier"] == "A" for r in mine), "findings": found_n.get(c.key, 0)}})
    grants = [r for r in rows if r["kind"] == "person"]
    builtin = [r for r in rows if r["kind"] != "person"]
    summary = {"vcenters": len(vcs), "unread": sum(not v["read"] for v in vcs), "stale": sum(v["stale"] for v in vcs),
               "grants": len(grants), "tierA": sum(r["tier"] == "A" for r in grants), "builtin": len(builtin),
               "builtinPending": sum(r["review"]["status"] == "pending" for r in builtin),
               **{rule: sum(f["rule"] == rule for f in found) for rule in ("V01", "V02", "V03")}}
    return {"vcenters": vcs, "grants": grants, "builtin": builtin, "findings": found, "summary": summary, "note": NOTE,
            "rules": R.RULE_TEXT, "kpi": [{"key": k, "label": label} for k, label in KPI]}


def next_confirm(db: Session, today: dt.date) -> Dict[str, Any]:
    """For the ISO schedule: people's permissions on the configured vCenters, how many hold a valid confirmation, and the day the first one runs out."""
    keys = [c.key for c in _vcenters()]
    perms = db.query(VcPermState).filter(VcPermState.vcenter_key.in_(keys), VcPermState.kind == "person").all() if keys else []
    idx = R.review_index(_latest_reviews(db, keys) if perms else [])
    seen = [R.review_status(_camel(p, []), idx, today) for p in perms]
    days = [to_vn_date(s["reviewedAt"]) for s in seen if s["reviewedAt"]]
    read = db.query(VcAccessState.vcenter_key).filter(VcAccessState.vcenter_key.in_(keys)).count() if keys else 0
    return {"unread": len(keys) - read, "total": len(seen), "confirmed": sum(s["status"] == "confirmed" for s in seen), "pending": sum(s["status"] == "pending" for s in seen),
            "due": min(days) + dt.timedelta(days=R.REVIEW_DAYS) if days else None, "last": max(days, default=None)}
