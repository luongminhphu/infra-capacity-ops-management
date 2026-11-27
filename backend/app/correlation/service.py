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
