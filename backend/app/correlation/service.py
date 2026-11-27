"""Reads of the correlation layer — one source of numbers for the pages, the device card, PDF / Excel and the inbox."""
import datetime as dt
import ipaddress
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..cmdb.models import Ci
from ..models import User
from ..shared.identity import norm_ip, norm_serial
from ..timeutil import to_iso_utc
from .models import IpBinding, SerialAlias

ROLE_LABELS = {"guest": "IP của VM", "mgmt": "Quản lý (vmkernel)", "vmotion": "vMotion", "vsan": "vSAN", "other": "vmkernel khác",
               "idrac": "iDRAC", "data": "LIF dữ liệu storage", "backup": "Client backup", "declared": "Khai trong IPAM"}
SOURCE_LABELS = {"virtualization": "Ảo hoá", "hardware": "Dell OME", "storage": "Storage", "backup": "NetBackup",
                 "ipam": "IPAM", "endpoint": "Sophos"}
MAX_HISTORY = 200
MAX_CIDR_ADDRESSES = 1024


def _cis(db: Session, ids) -> Dict[int, Dict[str, Any]]:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return {cid: {"id": cid, "type": t, "name": n} for cid, t, n in db.query(Ci.id, Ci.type, Ci.name).filter(Ci.id.in_(ids))}


def binding_out(b: IpBinding, cis: Dict[int, Dict[str, Any]]) -> Dict[str, Any]:
    return {"ip": b.ip, "role": b.role, "roleLabel": ROLE_LABELS.get(b.role, b.role), "source": b.source,
            "sourceLabel": SOURCE_LABELS.get(b.source, b.source), "sourceKey": b.source_key, "ref": b.ref, "label": b.label,
            "ci": cis.get(b.ci_id), "firstSeen": to_iso_utc(b.first_seen), "lastSeen": to_iso_utc(b.last_seen),
            "endedAt": to_iso_utc(b.ended_at), "current": b.ended_at is None}


def _held_at(b: IpBinding, at: Optional[dt.datetime]) -> bool:
    if at is None:
        return b.ended_at is None
    return b.first_seen <= at and (b.ended_at is None or b.ended_at >= at)


def ip_lookup(db: Session, ip: str, at: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """Who holds `ip` now (or at `at`), its history and whether CIs conflict over it."""
    v = norm_ip(ip)
    if v is None:
        raise HTTPException(422, "Địa chỉ IP không hợp lệ.")
    rows = (db.query(IpBinding).filter(IpBinding.ip == v).order_by(IpBinding.first_seen.desc()).limit(MAX_HISTORY).all())
    cis = _cis(db, (b.ci_id for b in rows))
    holders = [binding_out(b, cis) for b in rows if _held_at(b, at)]
    owners = {h["ci"]["id"] for h in holders if h["ci"] and h["role"] != "declared"}
    return {"ip": v, "at": to_iso_utc(at), "holders": holders, "history": [binding_out(b, cis) for b in rows],
            "conflict": len(owners) > 1}


def cidr_lookup(db: Session, cidr: str) -> Dict[str, Any]:
    """Current holders of every address of a network (at most MAX_CIDR_ADDRESSES addresses)."""
    try:
        net = ipaddress.ip_network(cidr.strip(), strict=False)
    except ValueError:
        raise HTTPException(422, "Dải mạng không hợp lệ (vd 10.1.2.0/24).")
    if net.num_addresses > MAX_CIDR_ADDRESSES:
        raise HTTPException(422, f"Dải quá lớn: tối đa {MAX_CIDR_ADDRESSES} địa chỉ (/22 với IPv4).")
    q = db.query(IpBinding).filter(IpBinding.ended_at.is_(None))
    if net.version == 4:          # IPs are text: narrow in SQL by the octets the prefix fixes, then test membership
        fixed = net.prefixlen // 8
        if fixed:
            q = q.filter(IpBinding.ip.like(".".join(str(net.network_address).split(".")[:fixed]) + ".%"))
    rows = [b for b in q if ipaddress.ip_address(b.ip) in net]
    cis = _cis(db, (b.ci_id for b in rows))
    rows.sort(key=lambda b: (ipaddress.ip_address(b.ip), b.role))
    return {"cidr": str(net), "rows": [binding_out(b, cis) for b in rows]}


def ips_of_ci(db: Session, ci_id: int, history_days: int = 400) -> List[Dict[str, Any]]:
    since = dt.datetime.utcnow() - dt.timedelta(days=history_days)
    rows = (db.query(IpBinding).filter(IpBinding.ci_id == ci_id, (IpBinding.ended_at.is_(None)) | (IpBinding.ended_at >= since))
            .order_by(IpBinding.ended_at.isnot(None), IpBinding.first_seen.desc()).limit(MAX_HISTORY).all())
    return [binding_out(b, {}) for b in rows]


# ---------------------------------------------------------------- serial aliases (admin)
def aliases(db: Session) -> List[Dict[str, Any]]:
    return [{"alias": a.alias_key, "canonical": a.canonical_key, "reason": a.reason, "createdBy": a.created_by,
             "createdAt": to_iso_utc(a.created_at)} for a in db.query(SerialAlias).order_by(SerialAlias.canonical_key)]


def add_alias(db: Session, user: User, alias: str, canonical: str, reason: str) -> Dict[str, Any]:
    from ..owners.service import audit
    a, c = norm_serial(alias), norm_serial(canonical)
    if not a or not c or a == c:
        raise HTTPException(422, "Cần hai số serial khác nhau.")
    if db.get(SerialAlias, c) is not None:
        raise HTTPException(422, f"{c} đã là bí danh của số khác: không dùng làm số chính.")
    if db.query(SerialAlias).filter(SerialAlias.canonical_key == a).first():
        raise HTTPException(422, f"{a} đang là số chính của bí danh khác.")
    row = db.get(SerialAlias, a) or SerialAlias(alias_key=a)
    row.canonical_key, row.reason, row.created_by = c, reason.strip()[:255], user.username
    db.add(row)
    audit(db, user, "correlation.alias.add", alias=a, canonical=c, reason=row.reason)
    db.commit()
    return {"alias": a, "canonical": c}


def remove_alias(db: Session, user: User, alias: str) -> None:
    from ..owners.service import audit
    row = db.get(SerialAlias, norm_serial(alias))
    if row is None:
        raise HTTPException(404, "Không có bí danh này.")
    audit(db, user, "correlation.alias.remove", alias=row.alias_key, canonical=row.canonical_key)
    db.delete(row)
    db.commit()


# ---------------------------------------------------------------- findings
LEVEL_ORDER = {"crit": 0, "bad": 1, "warn": 2, "info": 3}


def scope_ci_ids(db: Session, osc) -> Optional[set]:
    """CIs of the owner filter: events.scope_ci_ids (VMs + one hop) + the physical servers under their hosts."""
    from ..cmdb.models import CiLink
    from ..events.service import scope_ci_ids as base
    ids = base(db, osc)
    if ids is None:
        return None
    hosts = list(ids)
    for i in range(0, len(hosts), 500):
        ids |= {t for (t,) in db.query(CiLink.to_ci).filter(CiLink.relation == "runs_on", CiLink.from_ci.in_(hosts[i:i + 500]))}
    return ids


def finding_out(f, cis: Dict[int, Dict[str, Any]]) -> Dict[str, Any]:
    import json
    from .rules import GROUP_LABELS, RULES
    r = RULES.get(f.rule)
    return {"code": f.code, "rule": f.rule, "ruleLabel": r.label if r else f.rule, "group": r.group if r else "",
            "groupLabel": GROUP_LABELS.get(r.group, "") if r else "", "level": f.level, "title": f.title,
            "subjectKind": f.subject_kind, "subject": f.subject, "ci": cis.get(f.ci_id), "state": f.state,
            "detail": json.loads(f.detail or "[]"), "firstSeen": to_iso_utc(f.first_seen), "lastSeen": to_iso_utc(f.last_seen),
            "resolvedAt": to_iso_utc(f.resolved_at), "ignoredBy": f.ignored_by, "ignoredReason": f.ignored_reason,
            "ignoredUntil": to_iso_utc(f.ignored_until), "spend": f.role_hint == "spend"}


def findings_query(db: Session, spend_ok: bool, osc=None, rule: Optional[str] = None, level: Optional[str] = None,
                   state: Optional[str] = "open", q: Optional[str] = None, ci_id: Optional[int] = None):
    from .models import XcheckFinding
    qry = db.query(XcheckFinding)
    if not spend_ok:
        qry = qry.filter((XcheckFinding.role_hint.is_(None)) | (XcheckFinding.role_hint != "spend"))
    if rule:
        qry = qry.filter(XcheckFinding.rule.in_([r for r in rule.split(",") if r]))
    if level:
        qry = qry.filter(XcheckFinding.level.in_([lv for lv in level.split(",") if lv]))
    if state:
        qry = qry.filter(XcheckFinding.state == state)
    if ci_id is not None:
        qry = qry.filter(XcheckFinding.ci_id == ci_id)
    if q:
        like = "%" + q.strip().replace("%", " ").replace("_", " ") + "%"
        qry = qry.filter((XcheckFinding.code.ilike(like)) | (XcheckFinding.title.ilike(like)) | (XcheckFinding.subject.ilike(like)))
    scope = scope_ci_ids(db, osc)
    if scope is not None:
        qry = qry.filter(XcheckFinding.ci_id.in_(scope or {-1}))
    return qry


def findings(db: Session, spend_ok: bool, osc=None, offset: int = 0, limit: int = 500, **flt) -> Dict[str, Any]:
    from .rules import RULES
    qry = findings_query(db, spend_ok, osc, **flt)
    rows = sorted(qry.all(), key=lambda f: (LEVEL_ORDER.get(f.level, 9), f.rule, f.code))
    page = rows[offset:offset + limit]
    cis = _cis(db, (f.ci_id for f in page))
    counts: Dict[str, int] = {}
    for f in rows:
        counts[f.level] = counts.get(f.level, 0) + 1
    by_rule: Dict[str, int] = {}
    for f in rows:
        by_rule[f.rule] = by_rule.get(f.rule, 0) + 1
    return {"items": [finding_out(f, cis) for f in page], "total": len(rows), "offset": offset, "hasMore": offset + limit < len(rows),
            "levels": counts, "rules": [{"rule": k, "label": RULES[k].label if k in RULES else k, "count": v}
                                        for k, v in sorted(by_rule.items())]}


def decide(db: Session, user: User, code: str, action: str, reason: Optional[str] = None, until: Optional[dt.date] = None) -> Dict[str, Any]:
    """ignore (reason + until, default 90 days) / resolve (closed by hand; reopens next round if still true) / reopen."""
    from ..owners.service import audit, can_manage
    from ..spend.roles import has_role
    from .engine import IGNORE_DAYS
    from .models import XcheckFinding
    f = db.query(XcheckFinding).filter(XcheckFinding.code == code).first()
    if f is None:
        raise HTTPException(404, "Không có phát hiện này.")
    if not (can_manage(user) or (f.role_hint == "spend" and has_role(user, "editor"))):
        raise HTTPException(403, "Cần quyền quản trị Hệ thống & Owner (quy tắc Opex: vai trò Chi phí từ editor).")
    now = dt.datetime.utcnow()
    if action == "ignore":
        if not reason or len(reason.strip()) < 5:
            raise HTTPException(422, "Ghi lý do bỏ qua (ít nhất 5 ký tự).")
        end = until or (now + dt.timedelta(days=IGNORE_DAYS)).date()
        if end <= now.date() or end > now.date() + dt.timedelta(days=366):
            raise HTTPException(422, "Hạn bỏ qua phải trong vòng 1 năm tới.")
        f.state, f.ignored_by, f.ignored_reason = "ignored", user.username, reason.strip()[:500]
        f.ignored_until = dt.datetime.combine(end, dt.time(23, 59))
    elif action == "resolve":
        f.state, f.resolved_at = "resolved", now
    elif action == "reopen":
        f.state, f.resolved_at, f.ignored_until = "open", None, None
    else:
        raise HTTPException(422, "Thao tác không hợp lệ.")
    audit(db, user, f"correlation.finding.{action}", code=code, reason=reason, until=until)
    db.commit()
    return finding_out(f, _cis(db, [f.ci_id]))


def rules_out(cfg: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    from .rules import GROUP_LABELS, RULES
    return [{"rule": rid, "label": r.label, "level": r.level, "group": r.group, "groupLabel": GROUP_LABELS.get(r.group, ""),
             "on": cfg[rid]["on"], "params": {k: cfg[rid].get(k, v) for k, v in r.params.items()}, "spend": r.role == "spend"}
            for rid, r in RULES.items()]


# ---------------------------------------------------------------- device card (Hồ sơ thiết bị, E4)
FAMILY_LABELS = {"virtualization": "Ảo hoá", "hardware": "Dell OME", "storage": "Storage", "asset": "Sổ thiết bị DC",
                 "finance": "Opex", "ipam": "IPAM"}
KEY_LABELS = {"serial": "Serial", "hw_uuid": "BIOS UUID", "idrac_ip": "iDRAC", "mac": "MAC", "fqdn": "FQDN",
              "short_name": "Tên ngắn", "ip": "IP", "asset_tag": "Asset tag"}
STRONG_KEYS = ("serial", "hw_uuid", "mac", "asset_tag")


def device(db: Session, ci_id: int, serial: str, host_ids: List[int], spend_ok: bool) -> Dict[str, Any]:
    """Định danh & khoá (who reports each key, last seen, strong / weak), linh kiện, IP theo vai trò + lịch sử, phát hiện
    đối soát of one physical server and the hosts running on it. Five indexed queries."""
    import json
    from ..cmdb.models import CiKey
    from .models import SerialIndex, XcheckFinding
    rows = (db.query(SerialIndex).filter((SerialIndex.serial_key == serial) | (SerialIndex.ci_id == ci_id))
            .order_by(SerialIndex.scope, SerialIndex.family, SerialIndex.label).all())
    seen = []
    for r in rows:
        if r.scope != "device" or r.serial_key != serial or (r.family == "finance" and not spend_ok):
            continue
        seen.append({"family": r.family, "familyLabel": FAMILY_LABELS.get(r.family, r.family), "ref": r.ref_type,
                     "label": r.label, "model": r.model, "lastSeen": to_iso_utc(r.last_seen)})
    parts = [{"serial": r.serial_key, "label": r.label, "model": r.model, "kind": r.ref_type,
              "predictive": bool(json.loads(r.attrs or "{}").get("predictive")), "lastSeen": to_iso_utc(r.last_seen)}
             for r in rows if r.scope == "component"]
    keys = [{"kind": k, "label": KEY_LABELS.get(k, k), "value": v, "strong": k in STRONG_KEYS}
            for k, v in db.query(CiKey.kind, CiKey.value_norm).filter(CiKey.ci_id == ci_id).order_by(CiKey.kind, CiKey.value_norm)]
    ids = [ci_id, *host_ids]
    since = dt.datetime.utcnow() - dt.timedelta(days=400)
    binds = (db.query(IpBinding).filter(IpBinding.ci_id.in_(ids), (IpBinding.ended_at.is_(None)) | (IpBinding.ended_at >= since))
             .order_by(IpBinding.ended_at.isnot(None), IpBinding.role, IpBinding.ip).limit(MAX_HISTORY).all())
    fq = db.query(XcheckFinding).filter(XcheckFinding.state == "open",
                                        (XcheckFinding.ci_id.in_(ids)) | (XcheckFinding.subject == serial))
    if not spend_ok:
        fq = fq.filter((XcheckFinding.role_hint.is_(None)) | (XcheckFinding.role_hint != "spend"))
    found = sorted(fq.limit(100).all(), key=lambda f: (LEVEL_ORDER.get(f.level, 9), f.rule))
    return {"seenBy": seen, "keys": keys, "components": parts, "ips": [binding_out(b, {}) for b in binds],
            "findings": [finding_out(f, {}) for f in found]}
