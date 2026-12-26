"""Reads of the correlation layer — one source of numbers for the pages, the device card, PDF / Excel and the inbox."""
import datetime as dt
import ipaddress
import json
import re
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy import and_, case, func, or_
from sqlalchemy.orm import Session

from ..cmdb.models import Ci, vc_key
from ..cmdb.query import attrs_of
from ..cmdb.registry import chunks
from ..config import get_settings, noise_networks
from ..models import User
from ..shared.identity import is_noise_ip, norm_ip, norm_serial
from ..shared.levels import LEVEL_RANK
from ..timeutil import to_iso_utc
from .models import IpBinding, NetIface, SerialAlias, VnetPortgroup, VnetSwitch, XcheckFinding
from .rules import RUNNING, SOURCE_NAMES

ROLE_LABELS = {"guest": "IP của VM", "mgmt": "Quản lý (vmkernel)", "vmotion": "vMotion", "vsan": "vSAN", "other": "vmkernel khác",
               "idrac": "iDRAC", "data": "LIF dữ liệu storage", "backup": "Client backup", "declared": "Khai trong IPAM"}
SOURCE_LABELS = FAMILY_LABELS = SOURCE_NAMES     # one wording of the source families (correlation/rules.py)
MAX_HISTORY = 200
MAX_CIDR_ADDRESSES = 1024


def ci_brief(db: Session, ids) -> Dict[int, Dict[str, Any]]:
    """CI id → {id, type, name, ip} — ip = an IP the CI holds now (VM: its guest IP, CLAUDE.md rule 9)."""
    ids = {i for i in ids if i}
    if not ids:
        return {}
    out = {cid: {"id": cid, "type": t, "name": n, "ip": None} for cid, t, n in db.query(Ci.id, Ci.type, Ci.name).filter(Ci.id.in_(ids))}
    for cid, ip in (db.query(IpBinding.ci_id, IpBinding.ip).filter(IpBinding.ci_id.in_(list(out)), IpBinding.ended_at.is_(None),
                                                                  IpBinding.role.in_(("guest", "mgmt", "idrac", "data")))
                    .order_by(IpBinding.role.desc(), IpBinding.ip)):
        if out[cid]["ip"] is None:
            out[cid]["ip"] = ip
    return out


def binding_out(b: IpBinding, cis: Dict[int, Dict[str, Any]]) -> Dict[str, Any]:
    return {"ip": b.ip, "role": b.role, "roleLabel": ROLE_LABELS.get(b.role, b.role), "source": b.source,
            "sourceLabel": SOURCE_LABELS.get(b.source, b.source), "sourceKey": b.source_key, "ref": b.ref, "label": b.label,
            "ci": cis.get(b.ci_id), "firstSeen": to_iso_utc(b.first_seen), "lastSeen": to_iso_utc(b.last_seen),
            "endedAt": to_iso_utc(b.ended_at), "current": b.ended_at is None}


def _held_at(b: IpBinding, at: Optional[dt.datetime]) -> bool:
    if at is None:
        return b.ended_at is None
    return b.first_seen <= at and (b.ended_at is None or b.ended_at >= at)


IPAM_COLUMNS = ("owner", "usage", "zone")      # custom columns shown; the rest stays in the IPAM (its admin may keep anything there)


def _readable(db: Session, user: User, q):
    """ip_binding rows without the backup clients and Sophos endpoints a reader may not see (names of a closed area)."""
    from ..access import can
    from ..cmdb.query import hidden_types
    if "backup_client" in hidden_types(db, user):
        q = q.filter(IpBinding.role != "backup")
    return q if can(user, "security") else q.filter(IpBinding.source != "endpoint")


def ip_lookup(db: Session, user: User, ip: str, at: Optional[dt.datetime] = None, spend_ok: bool = False) -> Dict[str, Any]:
    """Who holds `ip` now (or at `at`), its history, whether CIs conflict over it, its IPAM entry and the open findings about it."""
    v = norm_ip(ip)
    if v is None:
        raise HTTPException(422, "Địa chỉ IP không hợp lệ.")
    base = db.query(IpBinding).filter(IpBinding.ip == v)
    rows = (_readable(db, user, base).order_by(IpBinding.first_seen.desc()).limit(MAX_HISTORY).all())
    cis = ci_brief(db, (b.ci_id for b in rows))
    holders = [binding_out(b, cis) for b in rows if _held_at(b, at)]
    owners = {h["ci"]["id"] for h in holders if h["ci"] and h["role"] not in ("declared", "backup")}      # a client named by its IP is the VM itself
    found = visible(db.query(XcheckFinding), spend_ok).filter(XcheckFinding.state == "open", XcheckFinding.subject_kind == "ip",
                                                              or_(XcheckFinding.subject == v, XcheckFinding.subject.startswith(f"{v}|", autoescape=True))).all()
    fcis = ci_brief(db, (f.ci_id for f in found))
    return {"ip": v, "at": to_iso_utc(at), "holders": holders, "history": [binding_out(b, cis) for b in rows], "conflict": len(owners) > 1,
            # nobody to show is not "free" when a source the reader may not see reports the address
            "closed": not holders and any(_held_at(b, at) for b in base),
            "findings": _evidence_ips(db, sorted((finding_out(f, fcis) for f in found), key=lambda f: (_rank(f["level"]), f["code"]))),
            "ipamState": ipam_state(db), "ipam": ipam_of(db, user, [v]).get(v)}


def ipam_state(db: Session) -> Dict[str, Any]:
    """Is an IPAM source declared, and when was it last read: "not in the IPAM" means nothing when it never was."""
    from ..ipam.models import IpamSourceState
    keys = [c.key for c in get_settings().ipam()]
    read = [t for (t,) in db.query(IpamSourceState.last_ok_at).filter(IpamSourceState.source_key.in_(keys)) if t] if keys else []
    return {"configured": bool(keys), "readAt": to_iso_utc(max(read)) if read else None}


def ipam_of(db: Session, user: User, ips: List[str]) -> Dict[str, Dict[str, Any]]:
    """IP → its IPAM entry and the smallest declared network that holds it; an IP the IPAM knows nothing about is absent."""
    from ..access import can
    from ..ipam.gestioip import network_of
    from ..ipam.models import IpamHost, IpamNetwork, IpamVlan
    keys = [c.key for c in get_settings().ipam()]
    if not keys or not ips:
        return {}
    allowed = [c for c in IPAM_COLUMNS if c != "owner" or can(user, "owners")]
    custom = lambda raw: {k: str(v) for k, v in json.loads(raw or "{}").items() if k.strip().lower() in allowed and v not in (None, "")}      # noqa: E731
    entry: Dict[str, IpamHost] = {}
    for h in db.query(IpamHost).filter(IpamHost.source_key.in_(keys), IpamHost.ip.in_(ips)).order_by(IpamHost.id):
        entry.setdefault(h.ip, h)
    nets = {n.cidr: n for n in db.query(IpamNetwork).filter(IpamNetwork.source_key.in_(keys), IpamNetwork.rootnet.is_(False))}
    cidrs = [{"cidr": c} for c in nets]
    vlans = {str(v.number): v.name for v in db.query(IpamVlan).filter(IpamVlan.source_key.in_(keys))}
    out = {}
    for ip in ips:
        h, n = entry.get(ip), nets.get(network_of(ip, cidrs) or "")
        if h is None and n is None:
            continue
        out[ip] = {"entry": {"hostname": h.hostname, "descr": h.descr, "custom": custom(h.custom)} if h else None,
                   "network": {"cidr": n.cidr, "descr": n.descr, "site": n.site, "vlan": n.vlan,
                               "vlanName": vlans.get(str(n.vlan or "").strip())} if n else None}
    return out


def _one_vlan(text: Any) -> Optional[int]:
    """The VLAN a free-text IPAM column names, when it names exactly one."""
    found = re.findall(r"\d+", str(text or ""))
    return int(found[0]) if len(found) == 1 else None


def _card_out(n: NetIface) -> Dict[str, Any]:
    return {"nic": n.nic, "mac": n.mac, "portgroup": n.portgroup, "vswitch": n.vswitch, "vlanType": n.vlan_type, "vlanId": n.vlan_id, "vlan": n.vlan, "connected": n.connected}


def _nic_refs(c: Ci) -> List[Tuple[str, str, str]]:
    """(vCenter, owner kind, owner ref in lower case) of the net_iface rows of a VM / host CI, also when it holds no IP."""
    vc = attrs_of(c).get("vcenterKey") or ""
    if c.type == "vm":
        return [(vc, "vm", c.source_key.removeprefix(f"{vc}:").lower())]
    return [(vc, "host", c.name.lower())] if c.type == "hypervisor_host" else []


def ci_network(db: Session, user: User, ci_id: int) -> Dict[str, Any]:
    """Every address and network card of one CI now: the NICs of its hypervisor record (also those without an IP) with their port group and
    VLAN, then the addresses other sources report (iDRAC, storage LIF, backup client), each with its IPAM entry; the virtual switches under them."""
    nets, c = noise_networks(), db.get(Ci, ci_id)
    rows = [b for b in _readable(db, user, db.query(IpBinding).filter(IpBinding.ci_id == ci_id, IpBinding.ended_at.is_(None))).order_by(IpBinding.id)
            if not is_noise_ip(b.ip, nets)]
    refs = {(b.source_key, "vm" if b.role == "guest" else "host", b.ref.lower()) for b in rows if b.source == "virtualization"}
    refs |= set(_nic_refs(c)) if c.status == "active" else set()
    out = []
    for key, kind, ref in sorted(refs):
        for n in (db.query(NetIface).filter(NetIface.source_kind == "vcenter", NetIface.source_key == key, NetIface.owner_kind == kind, func.lower(NetIface.owner_ref) == ref)
                  .order_by(NetIface.nic, NetIface.ip)):
            if n.ip is None or not is_noise_ip(n.ip, nets):
                out.append({"ip": n.ip, "role": n.role, "source": "virtualization", **_card_out(n)})
    have = {r["ip"] for r in out}
    for b in rows:
        if b.ip not in have:
            have.add(b.ip)
            out.append({"ip": b.ip, "role": b.role, "source": b.source, **_card_out(NetIface())})
    ipam = ipam_of(db, user, [ip for ip in have if ip])
    for r in out:
        r["ipam"] = ipam.get(r["ip"])
        said = _one_vlan(((r["ipam"] or {}).get("network") or {}).get("vlan"))
        r["vlanDiffers"] = bool(said and r["vlanType"] == "access" and said != r["vlanId"])      # one plain VLAN on both sides
        r["roleLabel"], r["sourceLabel"] = ROLE_LABELS.get(r["role"], r["role"]), SOURCE_LABELS.get(r["source"], r["source"])
    return {"ipamState": ipam_state(db), "rows": out, "switches": _switches(db, c, {r["vswitch"] for r in out if r["vswitch"]})}


def _switches(db: Session, c: Ci, used: set) -> List[Dict[str, Any]]:
    """Virtual switches with their physical NICs: every one of a host, for a VM those its cards use on its host."""
    a = attrs_of(c)
    host = c.name if c.type == "hypervisor_host" else a.get("host") if c.type == "vm" else None
    if not host or c.status != "active":
        return []
    q = db.query(VnetSwitch).filter(VnetSwitch.vcenter_key == (a.get("vcenterKey") or ""), VnetSwitch.host == host)
    return [{"name": s.name, "kind": s.kind, "mtu": s.mtu, "version": s.version, "uplinks": [{k: v for k, v in u.items() if k not in ("toldAt", "downAt")} for u in json.loads(s.uplinks)]}
            for s in q.order_by(VnetSwitch.id) if c.type != "vm" or s.name in used]


MAX_VLAN_NICS = 500


def vlan_lookup(db: Session, user: User, vlan: int) -> Dict[str, Any]:
    """One VLAN as the vCenters carry it: port groups (access, private and the trunks that let it through), the cards on them, the IPAM networks
    declared on it."""
    from ..ipam.models import IpamNetwork, IpamVlan
    from ..vcenter.network import in_ranges
    groups: Dict[tuple, Dict[str, Any]] = {}
    trunks = set()
    for p in (db.query(VnetPortgroup).filter(or_(VnetPortgroup.vlan_id == vlan, VnetPortgroup.vlan_type == "trunk"))
              .order_by(VnetPortgroup.vlan_type, VnetPortgroup.vcenter_key, VnetPortgroup.name)):
        if p.vlan_type == "trunk":
            if not in_ranges(p.vlan, vlan):
                continue
            trunks.add(p.vlan)
        key = (p.vcenter_key, p.name, p.vswitch, p.vlan_type, p.vlan)
        if key not in groups:           # a standard port group has one row per host
            groups[key] = {"vcenterKey": p.vcenter_key, "name": p.name, "vswitch": p.vswitch, "kind": p.kind, "vlanType": p.vlan_type, "vlan": p.vlan, "hosts": 0,
                           "promiscuous": False, "macChanges": False, "forged": False, "cards": 0, **json.loads(p.teaming)}
        g = groups[key]
        g["hosts"] += p.kind == "std"
        for k, v in (("promiscuous", p.promiscuous), ("macChanges", p.mac_changes), ("forged", p.forged)):
            g[k] = g[k] or bool(v)
    q = db.query(NetIface).filter(NetIface.source_kind == "vcenter", or_(NetIface.vlan_id == vlan, and_(NetIface.vlan_type == "trunk", NetIface.vlan.in_(trunks))))
    by = (NetIface.source_key, NetIface.portgroup, NetIface.vswitch, NetIface.vlan_type, NetIface.vlan)
    count = {tuple(r[:-1]): r[-1] for r in q.with_entities(*by, func.count()).group_by(*by)}
    for key, g in groups.items():
        g["cards"] = count.get(key, 0)
    cards = q.order_by(NetIface.vlan_id.is_(None), NetIface.owner_name, NetIface.id).limit(MAX_VLAN_NICS).all()
    cis = _nic_cis(db, cards)
    keys = [c.key for c in get_settings().ipam()]
    named = db.query(IpamVlan.name).filter(IpamVlan.source_key.in_(keys), IpamVlan.number == vlan).first() if keys else None
    return {"vlan": vlan, "name": named[0] if named else None, "ipamState": ipam_state(db), "portgroups": list(groups.values()), "total": sum(count.values()),
            "networks": [{"cidr": n.cidr, "descr": n.descr} for n in db.query(IpamNetwork).filter(
                IpamNetwork.source_key.in_(keys), IpamNetwork.rootnet.is_(False), IpamNetwork.vlan.contains(str(vlan)))
                         if _one_vlan(n.vlan) == vlan] if keys else [],
            "cards": [{"ip": n.ip, "role": n.role, "roleLabel": ROLE_LABELS.get(n.role, n.role), "name": n.owner_name, "kind": n.owner_kind, "vcenterKey": n.source_key,
                       "ci": cis.get(n.id), **_card_out(n)} for n in cards]}


def _nic_cis(db: Session, cards: List[NetIface]) -> Dict[int, Dict[str, Any]]:
    """net_iface id → {id, type, name} of its CI (keys as cmdb/builder.py makes them)."""
    from ..prechange.service import vm_cands
    want = {n.id: [("hypervisor_host", vc_key(n.source_key, n.owner_ref))] if n.owner_kind == "host" else
            [("vm", k) for k in vm_cands({"vcenterKey": n.source_key, "instanceUuid": n.owner_ref, "vm": n.owner_ref})] for n in cards}
    keys, found = sorted({k for ks in want.values() for _t, k in ks}), {}
    for part in chunks(keys):
        found.update({(t, k): {"id": i, "type": t, "name": name} for i, t, k, name in
                      db.query(Ci.id, Ci.type, Ci.source_key, Ci.name).filter(Ci.type.in_(("vm", "hypervisor_host")), Ci.source_key.in_(part))})
    return {i: hit for i, ks in want.items() if (hit := next((found[k] for k in ks if k in found), None))}


def cidr_lookup(db: Session, user: User, cidr: str) -> Dict[str, Any]:
    """Current holders of every address of a network (at most MAX_CIDR_ADDRESSES addresses)."""
    try:
        net = ipaddress.ip_network(cidr.strip(), strict=False)
    except ValueError:
        raise HTTPException(422, "Dải mạng không hợp lệ (vd 10.1.2.0/24).")
    if net.num_addresses > MAX_CIDR_ADDRESSES:
        raise HTTPException(422, f"Dải quá lớn: tối đa {MAX_CIDR_ADDRESSES} địa chỉ (/22 với IPv4).")
    q = _readable(db, user, db.query(IpBinding).filter(IpBinding.ended_at.is_(None)))
    if net.version == 4:          # IPs are text: narrow in SQL by the octets the prefix fixes, then test membership
        fixed = net.prefixlen // 8
        if fixed:
            q = q.filter(IpBinding.ip.like(".".join(str(net.network_address).split(".")[:fixed]) + ".%"))
    rows = [b for b in q if ipaddress.ip_address(b.ip) in net]
    cis = ci_brief(db, (b.ci_id for b in rows))
    rows.sort(key=lambda b: (ipaddress.ip_address(b.ip), b.role))
    return {"cidr": str(net), "rows": [binding_out(b, cis) for b in rows]}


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
IGNORE_DAYS = 90                    # "Bỏ qua" without a date: hidden this long, then open again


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
    from .rules import GROUP_LABELS, RULES
    r = RULES.get(f.rule)
    return {"code": f.code, "rule": f.rule, "ruleLabel": r.label if r else f.rule, "group": r.group if r else "",
            "groupLabel": GROUP_LABELS.get(r.group, "") if r else "", "level": f.level, "title": f.title,
            "subjectKind": f.subject_kind, "subject": f.subject, "ci": cis.get(f.ci_id), "state": f.state,
            "detail": json.loads(f.detail or "[]"), "firstSeen": to_iso_utc(f.first_seen), "lastSeen": to_iso_utc(f.last_seen),
            "resolvedAt": to_iso_utc(f.resolved_at), "ignoredBy": f.ignored_by, "ignoredReason": f.ignored_reason,
            "ignoredUntil": to_iso_utc(f.ignored_until), "spend": f.role_hint == "spend"}


VM_EVIDENCE = ("guest", "VM khớp")      # evidence lines whose value is a VM name (I01 / I02 guest address, I07 candidates)
VM_EVIDENCE_SOURCES = ("Ảo hoá", "NetBackup")      # a Sophos "guest" line is an endpoint hostname, not a VM name


def _evidence_ips(db: Session, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Give the VM evidence lines of findings their IP (CLAUDE.md rule 9): a line with an "ip" key is a VM, the key is None when unknown.
    A line that names its vCenter ("vcenterKey") is matched in that vCenter only."""
    from ..vm_ip import attach
    attach(db, [e for f in items for e in f["detail"]], vm_key="value", only=lambda e: e["field"] in VM_EVIDENCE and e["source"] in VM_EVIDENCE_SOURCES)
    return items


def visible(q, spend_ok: bool):
    """Findings on Opex data (role_hint "spend") only for users who may see Chi phí."""
    return q if spend_ok else q.filter((XcheckFinding.role_hint.is_(None)) | (XcheckFinding.role_hint != "spend"))


def ignored_codes(db: Session, rules) -> set:
    """Codes of the findings of `rules` someone chose to "Bỏ qua" — hidden by every page that lists them (inbox, warranty)."""
    return {c for (c,) in db.query(XcheckFinding.code).filter(XcheckFinding.state == "ignored", XcheckFinding.rule.in_(list(rules)))}


def _rank(lv: str) -> int:
    return LEVEL_RANK.get(lv, 9)                      # info (not a status level) sorts last


def findings_query(db: Session, spend_ok: bool, osc=None, rule: Optional[str] = None, level: Optional[str] = None,
                   state: Optional[str] = "open", q: Optional[str] = None, ci_id: Optional[int] = None):
    from ..shared.text import like_pattern
    qry = visible(db.query(XcheckFinding), spend_ok)
    if rule:
        qry = qry.filter(XcheckFinding.rule.in_([r for r in rule.split(",") if r]))
    if level:
        qry = qry.filter(XcheckFinding.level.in_([lv for lv in level.split(",") if lv]))
    if state:
        qry = qry.filter(XcheckFinding.state == state)
    if ci_id is not None:
        qry = qry.filter(XcheckFinding.ci_id == ci_id)
    if q:
        like = like_pattern(q.strip())
        qry = qry.filter((XcheckFinding.code.ilike(like, escape="\\")) | (XcheckFinding.title.ilike(like, escape="\\")) | (XcheckFinding.subject.ilike(like, escape="\\")))
    scope = scope_ci_ids(db, osc)
    if scope is not None:
        qry = qry.filter(XcheckFinding.ci_id.in_(scope or {-1}))
    return qry


def findings(db: Session, spend_ok: bool, osc=None, offset: int = 0, limit: int = 500, **flt) -> Dict[str, Any]:
    """Sorted, paged and counted in SQL: only the page is loaded as rows."""
    from .rules import RULES
    qry = findings_query(db, spend_ok, osc, **flt)
    counts = dict(qry.with_entities(XcheckFinding.level, func.count()).group_by(XcheckFinding.level).all())
    by_rule = dict(qry.with_entities(XcheckFinding.rule, func.count()).group_by(XcheckFinding.rule).all())
    total = sum(counts.values())
    order = case({lv: r for lv, r in LEVEL_RANK.items()}, value=XcheckFinding.level, else_=9)
    page = qry.order_by(order, XcheckFinding.rule, XcheckFinding.code).offset(offset).limit(limit).all()
    cis = ci_brief(db, (f.ci_id for f in page))
    return {"items": _evidence_ips(db, [finding_out(f, cis) for f in page]), "total": total, "offset": offset, "hasMore": offset + limit < total,
            "levels": counts, "rules": [{"rule": k, "label": RULES[k].label if k in RULES else k, "count": v}
                                        for k, v in sorted(by_rule.items())]}


def decide(db: Session, user: User, code: str, action: str, reason: Optional[str] = None, until: Optional[dt.date] = None) -> Dict[str, Any]:
    """ignore (reason + until, default 90 days) / resolve (closed by hand; reopens next round if still true) / reopen."""
    from ..access import can
    from ..owners.service import audit, can_manage
    from ..spend.roles import has_role
    f = db.query(XcheckFinding).filter(XcheckFinding.code == code).first()
    if f is None:
        raise HTTPException(404, "Không có phát hiện này.")
    if not (can(user, "inventory", "edit") or can_manage(user) or (f.role_hint == "spend" and has_role(user, "editor"))):
        raise HTTPException(403, "Cần quyền Thao tác ở phần Kiểm kê hoặc quyền quản trị Hệ thống & Owner (quy tắc Opex: vai trò Chi phí từ editor).")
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
    return finding_out(f, ci_brief(db, [f.ci_id]))


def rules_out(cfg: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    from .rules import GROUP_LABELS, RULES, WHEN
    return [{"rule": rid, "when": WHEN[rid].format(**{k: cfg[rid].get(k, v) for k, v in r.params.items()}), "label": r.label, "level": r.level, "group": r.group, "groupLabel": GROUP_LABELS.get(r.group, ""),
             "on": cfg[rid]["on"], "params": {k: cfg[rid].get(k, v) for k, v in r.params.items()}, "spend": r.role == "spend"}
            for rid, r in RULES.items()]


# ---------------------------------------------------------------- device card (Hồ sơ thiết bị, E4)
KEY_LABELS = {"serial": "Serial", "hw_uuid": "BIOS UUID", "idrac_ip": "iDRAC", "mac": "MAC", "fqdn": "FQDN",
              "short_name": "Tên ngắn", "ip": "IP", "asset_tag": "Asset tag"}
STRONG_KEYS = ("serial", "hw_uuid", "mac", "asset_tag")


def device(db: Session, ci_id: int, serial: str, host_ids: List[int], spend_ok: bool) -> Dict[str, Any]:
    """Định danh & khoá (who reports each key, last seen, strong / weak), linh kiện, IP theo vai trò + lịch sử, phát hiện
    đối soát of one physical server and the hosts running on it. Five indexed queries."""
    from ..cmdb.models import CiKey
    from .models import SerialIndex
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
    fq = visible(db.query(XcheckFinding).filter(XcheckFinding.state == "open",
                                                (XcheckFinding.ci_id.in_(ids)) | (XcheckFinding.subject == serial)), spend_ok)
    found = sorted(fq.limit(100).all(), key=lambda f: (_rank(f.level), f.rule))
    fcis = ci_brief(db, [f.ci_id for f in found])
    return {"seenBy": seen, "keys": keys, "components": parts, "ips": [binding_out(b, {}) for b in binds],
            "findings": _evidence_ips(db, [finding_out(f, fcis) for f in found])}


# ---------------------------------------------------------------- device matrix (Kiểm kê → Đối soát, E5)
MATRIX_FAMILIES = ("virtualization", "hardware", "storage", "asset", "finance")


def devices(db: Session, spend_ok: bool, osc=None, q: Optional[str] = None, missing: Optional[str] = None,
            rule: Optional[str] = None, level: Optional[str] = None, offset: int = 0, limit: int = 500) -> Dict[str, Any]:
    """Matrix device (serial) × source + KPI. Four queries: serial rows, open findings, Dell warranty ends, CIs in scope.
    A finding on a component's serial (disk predicting failure…) shows on the server that holds it (same CI); S15 (a part
    that moved between machines) stays on the findings list only. rule= / level= match the server row the same way."""
    from ..hardware.models import HwWarranty
    from .models import SerialIndex
    today = dt.datetime.utcnow().date()
    by: Dict[str, List[SerialIndex]] = {}
    for r in db.query(SerialIndex).filter(SerialIndex.scope == "device"):
        by.setdefault(r.serial_key, []).append(r)
    opened = visible(db.query(XcheckFinding.code, XcheckFinding.rule, XcheckFinding.level, XcheckFinding.subject,
                              XcheckFinding.subject_kind, XcheckFinding.ci_id).filter(XcheckFinding.state == "open"), spend_ok).all()
    finds: Dict[str, List[Dict[str, Any]]] = {}
    parts: Dict[int, List[Dict[str, Any]]] = {}       # server CI → findings on serials that are not a device row of their own
    for code, rid, lv, subject, kind, ci_id in opened:
        if kind == "serial":
            sk, f = subject.split("|")[0], {"code": code, "rule": rid, "level": lv}
            if sk in by:
                finds.setdefault(sk, []).append(f)
            elif ci_id and rid != "S15":
                parts.setdefault(ci_id, []).append(f)
    dell: Dict[str, dt.date] = {}
    for tag, end in db.query(HwWarranty.service_tag, HwWarranty.end_date).filter(HwWarranty.end_date.isnot(None)):
        dell[tag] = max(end, dell.get(tag, end))
    scope = scope_ci_ids(db, osc)
    rows, kpi = [], {"devices": 0, "running": 0, "complete": 0}
    has_asset = False                                  # no asset-register source at all -> "complete" is not 0 %, it is unknown
    for sk, rs in by.items():
        fams = {r.family for r in rs}
        if not fams & {"virtualization", "hardware", "storage", "asset"}:
            continue                                   # Opex / IPAM only: shown as finding S06, not as a device row
        cis = dict.fromkeys(r.ci_id for r in rs if r.ci_id and r.ref_type in RUNNING)      # an ESXi Dell host has two: hypervisor + server
        ci = next(iter(cis), None)
        if scope is not None and ci not in scope:
            continue
        running = bool(fams & {"virtualization", "hardware", "storage"})
        opex = [r for r in rs if r.family == "finance"]
        attrs = [json.loads(r.attrs or "{}") for r in opex]
        opex_ok = any(a.get("group") == "hw_warranty" and (a.get("end") or "9999") >= today.isoformat() for a in attrs)
        warranty_ok = (dell.get(sk) and dell[sk] >= today) or opex_ok
        has_asset = has_asset or "asset" in fams
        kpi["devices"] += 1
        kpi["running"] += running
        kpi["complete"] += bool(running and "asset" in fams and warranty_ok)
        f = sorted(finds.get(sk, []) + [p for c in cis for p in parts.get(c, [])], key=lambda x: (_rank(x["level"]), x["rule"]))
        diff = any(x["rule"] == "S04" for x in f)
        name = next((r.label for t in ("host", "ome_device", "storage_controller", "dc_asset") for r in rs if r.ref_type == t and r.label), sk)
        model = next((r.model for t in ("ome_device", "host", "storage_controller", "dc_asset") for r in rs if r.ref_type == t and r.model), None)
        cells = {fam: ("diff" if diff and fam in fams and fam in ("virtualization", "hardware", "asset") else "yes" if fam in fams else "no")
                 for fam in MATRIX_FAMILIES}
        if not spend_ok:
            cells.pop("finance")
        row = {"serial": sk, "name": name, "model": model, "ciId": ci, "cells": cells,
               "dellEnd": dell[sk].isoformat() if sk in dell else None, "findings": f}
        if missing and cells.get(missing) != "no":
            continue
        if rule and not any(x["rule"] in rule.split(",") for x in f):
            continue
        if level and not any(x["level"] in level.split(",") for x in f):
            continue
        if q and q.strip().lower() not in f"{sk} {name} {model or ''}".lower():
            continue
        rows.append(row)
    rows.sort(key=lambda r: (min((_rank(x["level"]) for x in r["findings"]), default=9), r["serial"]))
    from .rules import RULES
    worst = min(opened, key=lambda o: (_rank(o.level), o.rule, o.code), default=None)
    if worst:       # the page verdict names it: title + rule label are its cause
        title = db.query(XcheckFinding.title).filter(XcheckFinding.code == worst.code).scalar()
        kpi["worst"] = {"code": worst.code, "rule": worst.rule, "level": worst.level, "title": title,
                        "ruleLabel": RULES[worst.rule].label if worst.rule in RULES else worst.rule}
    kpi.update({"completePct": round(kpi["complete"] * 100 / kpi["running"], 1) if kpi["running"] and has_asset else None,
                "findingsOpen": len(opened), "findingsCrit": sum(1 for o in opened if o.level == "crit"),
                "findingsBad": sum(1 for o in opened if o.level == "bad"), "findingsWarn": sum(1 for o in opened if o.level == "warn"),
                "ipConflicts": sum(1 for o in opened if o.rule == "I01")})
    return {"kpi": kpi, "families": [f for f in MATRIX_FAMILIES if spend_ok or f != "finance"],
            "familyLabels": FAMILY_LABELS, "items": rows[offset:offset + limit], "total": len(rows), "offset": offset,
            "hasMore": offset + limit < len(rows)}


def open_bindings(db: Session, limit: int = 50000) -> List[Dict[str, Any]]:
    """Every IP held now (Excel sheet "IP đang dùng"), CI names in one query."""
    rows = db.query(IpBinding).filter(IpBinding.ended_at.is_(None)).order_by(IpBinding.ip, IpBinding.role).limit(limit).all()
    cis = ci_brief(db, (b.ci_id for b in rows))
    return [binding_out(b, cis) for b in rows]
