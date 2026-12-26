"""Search (Ctrl + K) and entity cards (thẻ Host / VM) as a service: used by routers/entities.py
and by Hỏi ICO's read-only tools, always with the calling user's features and roles.

One object, one page: a host or a VM gathers what every module knows about it
(capacity, hardware / ESXi, guest OS, backup, compliance, Opex warranty devices).
Every part is filtered by the caller's features and roles; reads only."""
import datetime as dt
import json
import math
import re
import threading
import time
import unicodedata
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from fastapi import HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from .. import capacity, data_access
from ..access import can, can_open, prune
from ..access.routes import CARD_AREA, HIT_AREA
from ..config import get_settings
from ..features import get_features, is_on
from ..baseline import service as baseline
from ..contention import advice, service as contention
from ..cmdb import query as cq
from ..config import noise_networks
from ..models import DatastoreState, User, utcnow
from ..shared.identity import is_noise_ip, norm_ip, norm_serial, short_name
from ..shared.text import like_pattern
from ..spend.roles import has_role
from ..storage import chain, paths as lun_paths
from ..timeutil import iso_z
from ..vcenter.perf import vm_key

PER_TYPE = 8
INCIDENT_RX = re.compile(r"^(s[ựu]\s+c[ốo]\s*(?:số\s*)?)?#?(\d{1,9})$", re.I)
CODE_RX = re.compile(r"^[a-z][a-z0-9]{1,5}-[0-9a-f]{3,8}$")      # fnv_code / finding_code shape: PREFIX-HEX
CACHE_SECONDS = 30
_cache: Dict[str, Any] = {}
_lock = threading.Lock()


def _cached(name: str, ttl: float, fn):
    """Small process cache: the latest snapshot and the backup report are read once per `ttl`
    seconds whatever the number of searches / entity pages (one per keystroke)."""
    now = time.monotonic()
    with _lock:
        hit = _cache.get(name)
        if hit and now - hit[0] < ttl:
            return hit[1]
    val = fn()
    with _lock:
        _cache[name] = (time.monotonic(), val)
    return val


def _latest(db: Session):
    return _cached("latest", CACHE_SECONDS, lambda: data_access.get_latest_combined(db, None)[:2])


CLIENT_WINDOW_DAYS = 35      # covers monthly full backups
CLIENT_CACHE_SECONDS = 60
MAX_CLIENTS = 20000


def _backup_clients(db: Session) -> List[str]:
    """Distinct backup client names seen in the last CLIENT_WINDOW_DAYS, cached CLIENT_CACHE_SECONDS.

    Ctrl + K searches on every keystroke; matching `lower(client_name) LIKE '%q%'` + DISTINCT on
    backup_jobs scanned the whole table (400 days of jobs) each time (audit QRY-02). Instead one
    query per minute reads the recent window through the start_time index, and keystrokes filter
    this small in-memory list. A client with no job in the window is not an active client and is
    still reachable from the Backup → Clients page. No pg_trgm index: it would be PostgreSQL-only."""
    from ..models import BackupJob

    def load() -> List[str]:
        since = dt.datetime.utcnow() - dt.timedelta(days=CLIENT_WINDOW_DAYS)
        rows = (db.query(BackupJob.client_name)
                .filter(BackupJob.start_time >= since, BackupJob.client_name.isnot(None))
                .distinct().limit(MAX_CLIENTS).all())
        return sorted({c for (c,) in rows if c}, key=str.lower)

    return _cached("backup_clients", CLIENT_CACHE_SECONDS, load)


def _num(v):
    return v if isinstance(v, (int, float)) and math.isfinite(v) else None


def _spend_ok(user: User, features: Dict[str, bool]) -> bool:
    return is_on(features, "spend") and has_role(user, "viewer")


# ================================================================ search
FULL_HITS = 500      # "Xem tất cả" of one type


def search(db: Session, user: User, q: str, full: str = "") -> Dict[str, Any]:
    """Hosts, VMs (name / IP / guest hostname), backup clients and — with a spend role — every
    business code (OPX / CPX / HD / BG / CTVP / TT) and vendors. At most 8 hits per type."""
    term = " ".join(q.split())
    t = term.lower()
    if len(t) < 2:
        raise HTTPException(400, "Nhập ít nhất 2 ký tự.")
    features = get_features(db)
    show_os = is_on(features, "license") and can_open(user, CARD_AREA["os"])
    out: List[Dict[str, Any]] = []
    # without the right no VM hit may stand for a backup client / endpoint of the same name
    hosts, vms = _latest(db) if can_open(user, HIT_AREA["vm"]) else ([], [])
    cap = lambda typ: FULL_HITS if full == typ else PER_TYPE
    matched = sorted((h for h in hosts if t in (h.get("host") or "").lower()),
                     key=lambda h: (_label_rank(t, h["host"]), h["host"].lower()))
    for h in matched[:cap("host")]:
        out.append({"type": "host", "label": h["host"], "sub": f"Host · cluster {h.get('cluster') or '—'} · {h.get('vcenterKey') or 'import'}",
                    "entity": {"type": "host", "name": h["host"], "vcenterKey": h.get("vcenterKey") or ""}})
    more = {"host": len(matched)} if len(matched) > cap("host") else {}
    ipmap, nets = _vm_ips(db), noise_networks()
    ranked = []
    for v in vms:
        ips = _ips_of(v, ipmap, nets)
        r = _vm_rank(t, v, ips)
        if r:
            ranked.append((r, v, ips))
    ranked.sort(key=lambda x: (x[0][0], not x[1].get("isPoweredOn"), (x[1].get("vm") or "").lower()))
    best = ranked[0][0][0] if ranked else 9
    if len(ranked) > cap("vm"):      # a `full` list keeps the true total: the palette says how many it shows
        more["vm"] = len(ranked)
    for (_rank, kind, val), v, ips in ranked[:cap("vm")]:
        out.append({"type": "vm", "label": v["vm"], "sub": f"VM · {v.get('cluster') or '—'} · {v.get('ipAddress') or 'không có IP'}",
                    "entity": {"type": "vm", "name": v["vm"], "vcenterKey": v.get("vcenterKey") or ""},
                    "matched": kind, "matchedValue": val,
                    "vm": {"ips": ips[:4], "ipMore": max(0, len(ips) - 4), "guestHostname": v.get("guestHostname"),
                           "isPoweredOn": bool(v.get("isPoweredOn")), "cluster": v.get("cluster"), "host": v.get("host"),
                           "vcpu": v.get("vcpu"), "ramGB": v.get("ramGB"), "diskProvGB": v.get("diskProvGB"),
                           "os": (v.get("guestFullName") or v.get("toolsGuestFullName")) if show_os else None}})
    if is_on(features, "backup"):
        known_vms = {(v.get("vm") or "").lower() for v in vms}
        n = 0
        for c in _backup_clients(db):
            if t in c.lower() and c.lower() not in known_vms:
                out.append({"type": "client", "label": c, "sub": "Client backup", "page": "bk-clients",
                            "query": f"client={quote(c)}"})
                n += 1
                if n >= PER_TYPE:
                    break
    out.extend(_ci_hits(db, term))
    out.extend(_pattern_hits(db, user, term, features))
    # an endpoint row of a VM already listed is the same machine twice
    names = {n for _, v, _ in ranked[:cap("vm")] for n in ((v.get("vm") or "").lower(), (short_name(v.get("guestHostname") or "") or "").lower()) if n}
    out.extend(x for x in _like_hits(db, user, t)
               if x["type"] != "endpoint" or not {x["label"].lower(), (short_name(x["label"]) or "").lower()} & names)
    out = [x for x in out if can_open(user, HIT_AREA.get(x["type"], "settings"))]
    more = {typ: n for typ, n in more.items() if can_open(user, HIT_AREA[typ])}
    # Ctrl + K is global: the Owner filter (OwnerScope) is deliberately not applied (decision D-Đ2a).
    spend = _spend_hits(db, t) if _spend_ok(user, features) else []
    # the exact name first, then "starts with" (stable: the order by type holds inside a rank); a VM keeps its own rank (IP, hostname)
    vm_rank = {(v.get("vcenterKey") or "", v["vm"]): 0 if r <= 1 else r - 1 for (r, _, _), v, _ in ranked}
    items = sorted(out + spend, key=lambda i: vm_rank.get((i["entity"]["vcenterKey"], i["label"]), 2) if i["type"] == "vm"
                   else _label_rank(t, i["label"]))
    if norm_ip(term) and best > 1:         # a full IP no VM holds exactly: the "Tra IP" line first
        items.sort(key=lambda i: i["type"] != "ip")
    return {"q": term, "items": items, "more": more}


def _label_rank(t: str, label: str) -> int:
    low = (label or "").lower()
    return 0 if low == t else 1 if low.startswith(t) else 2


def _vm_ips(db: Session) -> Dict[tuple, List[str]]:
    """{(vCenter key, VM instanceUuid or name): extra IPs} from net_iface, noise networks dropped, cached."""
    from ..correlation.models import NetIface

    def load():
        nets = noise_networks()
        out: Dict[tuple, set] = {}
        for sk, ref, ip in (db.query(NetIface.source_key, NetIface.owner_ref, NetIface.ip)
                            .filter(NetIface.source_kind == "vcenter", NetIface.owner_kind == "vm", NetIface.ip.isnot(None))):
            if not is_noise_ip(ip, nets):
                out.setdefault((sk, ref), set()).add(ip)
        return {k: sorted(x) for k, x in out.items()}

    return _cached("vm_ips", CACHE_SECONDS, load)


def _ips_of(v: Dict[str, Any], ipmap: Dict[tuple, List[str]], nets=None) -> List[str]:
    """Every IP of a VM: the primary one (guest.ipAddress) first, then the other NIC addresses."""
    main = v.get("ipAddress")
    first = [main] if main and not is_noise_ip(main, nets if nets is not None else noise_networks()) else []
    rest = ipmap.get((v.get("vcenterKey") or "", str(v.get("instanceUuid") or v.get("vm") or "")), [])
    seen = {norm_ip(main)} if first else set()
    return first + [x for x in rest if norm_ip(x) not in seen]


def _vm_rank(t: str, v: Dict[str, Any], ips: List[str]):
    """Best (rank, matched, value) of a VM for the lower-case term, or None. 0 = exact primary IP; 1 = exact name / other IP /
    guest hostname; 2 = starts with; 3 = contains."""
    main = ips[0] if ips and ips[0] == v.get("ipAddress") else ""     # a noise primary IP is not searchable
    host = v.get("guestHostname") or ""
    cands = [("ip", main), ("name", v.get("vm") or "")]
    cands += [("ip2", x) for x in ips if x != main]
    cands += [("hostname", host), ("hostname", short_name(host) or "")]
    best = None
    for kind, val in cands:
        low = val.lower()
        if not low or t not in low:
            continue
        r = 0 if low == t and kind == "ip" else 1 if low == t else 2 if low.startswith(t) else 3
        if best is None or r < best[0]:
            best = (r, kind, val)          # the value as the source wrote it, for display
    return best


def _pattern_hits(db: Session, user: User, term: str, features: Dict[str, bool]) -> List[Dict[str, Any]]:
    """Hits that exist only for a recognisable shape of the query (exact / prefix, indexed): incident #N, CFG- / reconciliation
    codes, ServiceDesk request numbers. Visibility: events._hidden_sources, correlation.service.visible; the request hit
    carries number + kind + status only (D-Đ2c)."""
    from ..events import service as events
    from ..events.models import STATUS_LABELS, OpsIncident
    hits: List[Dict[str, Any]] = []
    m = INCIDENT_RX.match(unicodedata.normalize("NFC", term))      # macOS / iOS may send decomposed accents
    if m:
        inc = db.query(OpsIncident).filter(OpsIncident.id == int(m.group(2)), OpsIncident.source.notin_(events._hidden_sources(db))).first()
        if inc:
            hits.append({"type": "incident", "label": f"Sự cố #{inc.id}", "sub": f"{STATUS_LABELS.get(inc.status, inc.status)} · {inc.title}"[:120], "page": "incidents",
                         "query": f"id={inc.id}"})
        if not m.group(1) and len(m.group(2)) >= 3:
            from ..itsm.models import ItsmRequest
            for r in db.query(ItsmRequest).filter(ItsmRequest.req_id.like(m.group(2) + "%")).order_by(ItsmRequest.req_id).limit(PER_TYPE):
                hits.append({"type": "sdp", "label": f"Phiếu #{r.req_id}", "sub": f"ServiceDesk · {r.kind} · {r.status or '—'}",
                             "page": "itsm-requests", "query": f"q={quote(r.req_id)}"})
    t = term.lower()
    if CODE_RX.match(t):
        if t.startswith("cfg-"):
            rep = _cached("cfg_report", CLIENT_CACHE_SECONDS, lambda: baseline.report(db))
            for f in [f for f in rep["findings"] if f["code"].lower().startswith(t)][:PER_TYPE]:
                hits.append({"type": "config", "label": f["code"], "sub": f"Lệch cấu hình · {f['label']} · {f['entity']}", "page": "infra-config",
                             "query": f"q={quote(f['code'])}"})
        else:
            from ..correlation.models import XcheckFinding
            from ..correlation.service import visible
            for f in visible(db.query(XcheckFinding), _spend_ok(user, features)).filter(func.lower(XcheckFinding.code).like(t + "%")).limit(PER_TYPE):
                hits.append({"type": "xcheck", "label": f.code, "sub": f"Đối soát · {f.title}"[:120], "page": "assets-xcheck",
                             "query": f"tab=findings&state={quote(f.state)}&q={quote(f.code)}"})
    return hits


def _like_hits(db: Session, user: User, t: str) -> List[Dict[str, Any]]:
    """LIKE hits, each type limited to PER_TYPE: clusters and storage arrays / volumes (CI registry, `cmdb.query.hidden_types`),
    business systems and Sophos endpoints."""
    from ..cmdb.models import Ci
    from ..endpoint.models import EpEndpoint
    from ..owners.models import System
    like = like_pattern(t)
    hits: List[Dict[str, Any]] = []
    for typ, label in (("cluster", "Cluster"), ("storage_array", "Mảng lưu trữ"), ("storage_volume", "Volume lưu trữ")):
        if typ in cq.hidden_types(db, user):
            continue
        for c in (db.query(Ci).filter(Ci.type == typ, Ci.status == "active", func.lower(Ci.name).like(like, escape="\\")).order_by(Ci.name).limit(PER_TYPE)):
            a = cq.attrs_of(c)
            ent = ({"type": "cluster", "name": c.name, "vcenterKey": a.get("vcenterKey") or ""} if typ == "cluster"
                   else {"type": "ci", "name": c.name, "vcenterKey": "", "id": c.id})
            hits.append({"type": typ, "label": c.name, "sub": f"{label} · {a.get('vcenterKey') or a.get('array') or '—'}", "entity": ent})
    for s in (db.query(System).filter(System.status == "active", or_(func.lower(System.code).like(like, escape="\\"), func.lower(System.name).like(like, escape="\\"),
                                                                      func.lower(System.owner_email).like(like, escape="\\")))
              .order_by(System.code).limit(PER_TYPE)):
        hits.append({"type": "system", "label": f"{s.code} — {s.name}", "sub": f"Hệ thống · {s.owner_email or 'chưa có owner'}", "page": "systems",
                     "query": f"id={s.id}"})
    for e in (db.query(EpEndpoint).filter(func.lower(EpEndpoint.hostname).like(like, escape="\\")).order_by(EpEndpoint.hostname).limit(PER_TYPE)):
        hits.append({"type": "endpoint", "label": e.hostname, "sub": f"Endpoint Sophos · {e.os_name or e.type or '—'}", "page": "infra-endpoint",
                     "query": f"q={quote(e.hostname)}"})
    return hits


def _ci_hits(db: Session, term: str) -> List[Dict[str, Any]]:
    """Physical servers by serial / asset tag (prefix, through the CI registry) and datastores by name."""
    from ..cmdb.models import Ci, CiKey, CiLink
    hits: List[Dict[str, Any]] = []
    sk = norm_serial(term)
    if len(sk) >= 3:
        rows = (db.query(Ci).join(CiKey, CiKey.ci_id == Ci.id)
                .filter(CiKey.kind.in_(("serial", "asset_tag")), CiKey.value_norm.like(sk + "%"),
                        Ci.type.in_(("physical_server", "dc_asset")), Ci.status == "active")
                .distinct().limit(PER_TYPE * 2).all())
        servers: Dict[int, Any] = {c.id: c for c in rows if c.type == "physical_server"}
        assets = [c.id for c in rows if c.type == "dc_asset"]
        if assets:                                   # an asset tag → the server it records
            for c in (db.query(Ci).join(CiLink, CiLink.to_ci == Ci.id)
                      .filter(CiLink.from_ci.in_(assets), CiLink.relation == "records", Ci.status == "active")):
                servers.setdefault(c.id, c)
        for c in sorted(servers.values(), key=lambda c: c.name)[:PER_TYPE]:
            a = cq.attrs_of(c)
            model = " ".join(x for x in (a.get("vendor"), a.get("model")) if x) or "—"
            ome = f" · {a['omeName']}" if a.get("omeName") else ""
            hits.append({"type": "server", "label": c.source_key, "sub": f"Máy chủ vật lý · {model}{ome}",
                         "entity": {"type": "server", "name": c.source_key, "vcenterKey": ""}})
    hits.extend(_xcheck_hits(db, term, sk))
    for c in (db.query(Ci).filter(Ci.type == "datastore", Ci.status == "active", func.lower(Ci.name).like(like_pattern(term.lower()), escape="\\"))
              .order_by(Ci.name).limit(PER_TYPE)):
        a = cq.attrs_of(c)
        hits.append({"type": "datastore", "label": c.name, "sub": f"Datastore · {a.get('dsType') or '—'} · {a.get('vcenterKey') or '—'}",
                     "entity": {"type": "datastore", "name": c.name, "vcenterKey": a.get("vcenterKey") or "", "id": c.id}})
    return hits


def _xcheck_hits(db: Session, term: str, sk: str) -> List[Dict[str, Any]]:
    """Đối soát (đợt E): an IP → who holds it now (Tra IP); a part serial (disk / PSU / RAM) → the server it sits in."""
    from ..cmdb.models import Ci
    from ..correlation.models import IpBinding, SerialIndex
    from ..correlation.service import ROLE_LABELS
    from ..shared.identity import norm_ip
    hits: List[Dict[str, Any]] = []
    ip = norm_ip(term)
    if ip:
        rows = db.query(IpBinding).filter(IpBinding.ip == ip, IpBinding.ended_at.is_(None)).limit(PER_TYPE).all()
        hits.append({"type": "ip", "label": ip, "page": "assets-ip", "query": f"ip={quote(ip)}",
                     "sub": "IP · " + (", ".join(f"{ROLE_LABELS.get(b.role, b.role)} {b.label or ''}".strip() for b in rows)
                                       or "không nguồn nào đang báo — xem lịch sử")})
    if len(sk) >= 4:
        rows = (db.query(SerialIndex.serial_key, SerialIndex.label, Ci.source_key)
                .join(Ci, Ci.id == SerialIndex.ci_id)
                .filter(SerialIndex.scope == "component", SerialIndex.serial_key.like(sk + "%"), Ci.type == "physical_server")
                .limit(PER_TYPE).all())
        for part_sn, label, server in rows:
            hits.append({"type": "server", "label": f"{part_sn} · {label}", "sub": f"Linh kiện của máy chủ {server}",
                         "entity": {"type": "server", "name": server, "vcenterKey": ""}})
    return hits


def _spend_hits(db: Session, t: str) -> List[Dict[str, Any]]:
    from ..spend import service
    from ..spend.fiscal import today_vn
    from ..spend.models import CapexProject, Contract, DocBundle, OpexItem, Proposal, QuoteRequest, RenovationProject, SpendVendor
    like = like_pattern(t)
    hits: List[Dict[str, Any]] = []

    def add(rows, typ, page, label, sub, query=None):
        for r in rows:
            hits.append({"type": typ, "label": label(r), "sub": sub(r), "page": page, "query": query(r) if query else ""})

    add(db.query(OpexItem).filter(or_(func.lower(OpexItem.code).like(like, escape="\\"), func.lower(OpexItem.title).like(like, escape="\\"))).limit(PER_TYPE),
        "opex", "spend-opex", lambda r: f"{r.code} — {r.title}", lambda r: f"Opex · {service.status_label(r, today_vn()) if service.not_started(r, today_vn()) else 'hết hạn ' + service.date_vn(r.end_date)}",
        lambda r: f"code={r.code}")
    add(db.query(CapexProject).filter(or_(func.lower(CapexProject.code).like(like, escape="\\"), func.lower(CapexProject.name).like(like, escape="\\"))).limit(PER_TYPE),
        "capex", "spend-capex", lambda r: f"{r.code} — {r.name}", lambda r: f"Capex · FY {r.fiscal_year}", lambda r: f"code={r.code}")
    add(db.query(Contract).filter(or_(func.lower(Contract.code).like(like, escape="\\"), func.lower(Contract.title).like(like, escape="\\"))).limit(PER_TYPE),
        "contract", "spend-contracts", lambda r: f"{r.code} — {r.title}", lambda r: "Hợp đồng", lambda r: f"code={r.code}")
    add(db.query(QuoteRequest).filter(or_(func.lower(QuoteRequest.code).like(like, escape="\\"), func.lower(QuoteRequest.title).like(like, escape="\\"))).limit(PER_TYPE),
        "quote", "spend-quotes", lambda r: f"{r.code} — {r.title}", lambda r: "Gói báo giá", lambda r: f"code={r.code}")
    add(db.query(RenovationProject).filter(or_(func.lower(RenovationProject.code).like(like, escape="\\"), func.lower(RenovationProject.name).like(like, escape="\\"),
                                               func.lower(RenovationProject.floor).like(like, escape="\\"))).limit(PER_TYPE),
        "renovation", "spend-renovations", lambda r: f"{r.floor} ({r.year}) — {r.name}" if r.floor else f"{r.name} ({r.year})",
        lambda r: f"{'Cải tạo văn phòng' if r.kind == 'renovation' else 'Dự án IT'} · {r.code}",
        lambda r: f"code={r.code}")
    add(db.query(Proposal).filter(or_(func.lower(Proposal.code).like(like, escape="\\"), func.lower(Proposal.subject).like(like, escape="\\"))).limit(PER_TYPE),
        "proposal", "spend-proposals", lambda r: f"{r.code} — {r.subject}", lambda r: "Tờ trình", lambda r: f"code={r.code}")
    add(db.query(DocBundle).filter(or_(func.lower(DocBundle.code).like(like, escape="\\"), func.lower(DocBundle.title).like(like, escape="\\"))).limit(PER_TYPE),
        "docbundle", "spend-docs", lambda r: f"{r.code} — {r.title}", lambda r: "Hồ sơ chứng từ", lambda r: f"code={r.code}")
    vendors = (db.query(SpendVendor).filter(or_(func.lower(SpendVendor.name).like(like, escape="\\"), func.lower(SpendVendor.short_name).like(like, escape="\\"),
                                                func.lower(SpendVendor.aliases).like(like, escape="\\"))).limit(PER_TYPE).all())
    for v in vendors:
        hits.append({"type": "vendor", "label": service.vendor_label(v), "sub": f"Nhà cung cấp · {v.name}", "page": "spend-vendors",
                     "query": f"vendor={v.id}"})
    return hits


# ================================================================ entity pages
def _find(rows: List[Dict[str, Any]], field: str, name: str, vcenter_key: str) -> Optional[Dict[str, Any]]:
    cands = [r for r in rows if (r.get(field) or "") == name]
    if vcenter_key:
        cands = [r for r in cands if (r.get("vcenterKey") or "") == vcenter_key] or cands
    return cands[0] if cands else None


def _status(s: Dict[str, str]) -> Dict[str, str]:
    return {"text": s.get("text"), "cls": s.get("cls")}


def _findings_for(hosts, vms, policy, entity: str) -> List[Dict[str, Any]]:
    """Findings of one entity. Codes need the whole inventory, so they are built once per cached snapshot + policy
    and indexed by entity, not once per card."""
    pkey = json.dumps(policy, sort_keys=True, default=str)
    with _lock:
        hit = _cache.get("findings")
    if hit is None or hit[0] is not hosts or hit[1] != pkey:
        idx: Dict[str, List[Dict[str, Any]]] = {}
        for f in capacity.assign_finding_codes(capacity.build_compliance_findings(hosts, vms, policy)):
            idx.setdefault(f.get("entity"), []).append({"code": f.get("code"), "severity": f["severity"], "level": f.get("level"), "typeLabel": f["typeLabel"],
                                                        "metric": f.get("metric"), "recommendation": f.get("recommendation")})
        hit = (hosts, pkey, idx)
        with _lock:
            _cache["findings"] = hit
    return hit[2].get(entity, [])


def _opex_rows(rows) -> List[Dict[str, Any]]:
    from ..spend.fiscal import today_vn
    from ..spend import service
    return [{"code": o.code, "title": o.title, "serial": a.serial, "endDate": o.end_date.isoformat(), "status": o.status,
             "statusLabel": service.status_label(o, today_vn())} for a, o in rows]


def _opex_for_server(db: Session, server) -> List[Dict[str, Any]]:
    """Opex items that cover a physical server: incoming strong "covers" links of the CI registry."""
    from ..cmdb.models import Ci, CiLink
    from ..spend.models import OpexAsset, OpexItem
    codes = [code for (code,) in db.query(Ci.source_key).join(CiLink, CiLink.from_ci == Ci.id)
             .filter(CiLink.to_ci == server.id, CiLink.relation == "covers", CiLink.confidence == "strong", Ci.type == "opex_item")]
    if not codes:
        return []
    rows = (db.query(OpexAsset, OpexItem).join(OpexItem, OpexItem.id == OpexAsset.opex_id)
            .filter(OpexItem.code.in_(codes)).order_by(OpexItem.end_date.desc()).limit(200).all())
    return [dict(r, matchedBy="serial") for r in _opex_rows([(a, o) for a, o in rows if norm_serial(a.serial) == server.source_key])][:50]


def _devices_for_host(db: Session, host: str, serial: Optional[str] = None) -> List[Dict[str, Any]]:
    """Warranty / contract lines of a host: through its physical server (same serial, strong) when the host reports
    a serial known to the CI registry; otherwise by host name (labelled "ghép theo tên")."""
    from ..spend.models import OpexAsset, OpexItem
    sk = norm_serial(serial)
    server = cq.find(db, "physical_server", sk) if sk else None
    if server is not None:
        return _opex_for_server(db, server)
    short = host.split(".")[0].lower()
    rows = (db.query(OpexAsset, OpexItem).join(OpexItem, OpexItem.id == OpexAsset.opex_id)
            .filter(or_(func.lower(OpexAsset.host_name) == host.lower(),
                        func.lower(OpexAsset.host_name).startswith(short + ".", autoescape=True),
                        func.lower(OpexAsset.host_name) == short))
            .order_by(OpexItem.end_date.desc()).limit(50).all())
    return [dict(r, matchedBy="name") for r in _opex_rows(rows)]


def host_card(db: Session, user: User, name: str, vcenter: str = "") -> Dict[str, Any]:
    hosts, vms = _latest(db)
    h = _find(hosts, "host", name, vcenter)
    if not h:
        raise HTTPException(404, f"Không có host “{name}” trong dữ liệu mới nhất.")
    policy = data_access.get_effective_policy(db, get_settings())
    row = next((r for r in capacity.build_host_rows([h], vms, policy)), {})
    same = lambda x: x.get("cluster") == h.get("cluster") and (x.get("vcenterKey") or "") == (h.get("vcenterKey") or "")  # noqa: E731
    cluster = next((c for c in capacity.build_cluster_rows([x for x in hosts if same(x)], [v for v in vms if same(v)], policy)), None)
    features = get_features(db)
    on_host = sorted((v for v in vms if v.get("host") == h["host"] and (v.get("vcenterKey") or "") == (h.get("vcenterKey") or "")),
                     key=lambda v: (not v.get("isPoweredOn"), v.get("vm") or ""))
    out = {
        "type": "host", "name": h["host"], "vcenterKey": h.get("vcenterKey") or "", "cluster": h.get("cluster"),
        "hardware": {k: h.get(k) for k in ("vendor", "model", "cpuModel", "cpuSockets", "cores", "cpuThreads", "ramGB", "status",
                                           "serial", "hwUuid", *(("esxiVersion", "esxiBuild") if is_on(features, "license") else ()))},
        "capacity": {"vcpuUsed": row.get("vcpuUsed"), "ramUsedGB": row.get("ramUsedGB"), "cpuPct": _num(row.get("cpuPct")),
                     "ramPct": _num(row.get("ramPct")), "vmCount": row.get("vmCount"),
                     "overall": _status(row["overall"]) if row.get("overall") else None},
        "clusterStatus": {"name": cluster["name"], "hosts": cluster["hosts"], "vms": cluster["vms"],
                          "cpuPct": _num(cluster["model"]["cpuPct"]), "ramPct": _num(cluster["model"]["ramPct"]),
                          "overall": _status(cluster["overall"]), "ha": h.get("clusterHa"), "drs": h.get("clusterDrs")} if cluster else None,
        "vms": [{"name": v["vm"], "powerOn": bool(v.get("isPoweredOn")), "vcpu": v.get("vcpu"), "ramGB": v.get("ramGB"),
                 "ip": v.get("ipAddress")} for v in on_host[:300]],
        "findings": _findings_for(hosts, vms, policy, h["host"]),
        "devices": _devices_for_host(db, h["host"], h.get("serial")) if _spend_ok(user, features) else None,
        "server": _server_ref(db, h.get("serial")),
        "ome": _ome_block(db, h.get("serial"), user, features),
        "ci": cq.card_extras(db, user, cq.find(db, "hypervisor_host", f"{h.get('vcenterKey') or ''}:{h['host']}")),
        "cfgFindings": baseline.for_entity(db, "host", h["host"], h.get("vcenterKey") or ""),
        "contention": contention.for_entity(db, "host", h["host"], h.get("vcenterKey") or ""),
        **({"paths": _host_paths(db, h.get("vcenterKey") or "", h["host"])} if h.get("platform", "vmware") == "vmware" else {}),
    }
    return prune(user, out)


def _host_paths(db: Session, vc: str, host: str) -> Optional[Dict[str, Any]]:
    """Paths of one host to its LUNs (VC-5); None = no current reading."""
    reading = lun_paths.current(db, hosts=[host]).get((vc, host))
    if reading is None:
        return None
    found = lun_paths.problems(vc, reading, lun_paths.used_luns(db.query(DatastoreState).filter(DatastoreState.vcenter_key == vc)))
    rows = [{"kind": k, **{x: r[x] for x in ("lun", "up", "total", "datastore", "vms")}} for k in lun_paths.KINDS for r in found.get(k, [])]
    return {"at": iso_z(reading["at"]), "luns": len(reading["luns"]), "problems": rows[:20], "more": max(0, len(rows) - 20)}


def _ome_block(db: Session, serial: Optional[str], user: User, features: Dict[str, bool], brief: bool = False) -> Optional[Dict[str, Any]]:
    sk = norm_serial(serial)
    if not sk:
        return None
    from ..hardware import service as hw
    from ..spend.fiscal import today_vn
    return hw.card_block(db, sk, today_vn(), _spend_ok(user, features), brief)


def _server_ref(db: Session, serial: Optional[str]) -> Optional[Dict[str, Any]]:
    sk = norm_serial(serial)
    c = cq.find(db, "physical_server", sk) if sk else None
    return {"serial": c.name, "id": c.id} if c is not None else None


def _vm_ci(db: Session, v: Dict[str, Any]):
    vc = v.get("vcenterKey") or ""
    from ..prechange.service import vm_cands
    for key in vm_cands({**v, "vcenterKey": vc}):
        c = cq.find(db, "vm", key)
        if c is not None and (cq.attrs_of(c).get("vcenterKey") or "") == vc:
            return c
    return None


def vm_card(db: Session, user: User, name: str, vcenter: str = "") -> Dict[str, Any]:
    from ..licensing import os_classify
    from ..licensing.inventory import _overrides_map
    hosts, vms = _latest(db)
    v = _find(vms, "vm", name, vcenter)
    if not v:
        raise HTTPException(404, f"Không có VM “{name}” trong dữ liệu mới nhất.")
    policy = data_access.get_effective_policy(db, get_settings())
    features = get_features(db)
    os_ = None
    if is_on(features, "license"):
        ov = _overrides_map(db).get(os_classify.override_key(v.get("vcenterKey"), v.get("instanceUuid"), v.get("vm")))
        os_ = os_classify.classify_vm(v, ov)
    out = {
        "type": "vm", "name": v["vm"], "vcenterKey": v.get("vcenterKey") or "", "cluster": v.get("cluster"), "host": v.get("host"),
        "config": {k: v.get(k) for k in ("powerState", "isPoweredOn", "vcpu", "ramGB", "diskProvGB", "diskUsedGB", "datastore",
                                         "ipAddress", "guestHostname", "toolsStatus", "lastActivityDays", "powerOffDays")},
        "os": {"category": os_.get("category"), "label": os_.get("categoryLabel"), "version": os_.get("osVersion"),
               "edition": os_.get("osEdition"), "source": os_.get("source"), "overridden": bool(os_.get("overridden"))} if os_ else None,
        "findings": _findings_for(hosts, vms, policy, v["vm"]),
        "backup": None,
        "ci": None,
    }
    ci = _vm_ci(db, v)
    if is_on(features, "backup"):
        out["backup"] = _backup_for_vm(db, v, ci)
    out["ci"] = cq.card_extras(db, user, ci)
    from ..owners import service as owners
    out["system"] = owners.system_of_vm(db, ci.id) if ci is not None else None
    if ci is not None and get_settings().monitoring():
        from ..monitoring import service as monitoring
        out["zabbix"] = monitoring.vm_block(db, cq.attrs_of(ci).get("zabbix"))
    out["canAssignSystem"] = ci is not None and owners.can_manage(user)
    out["ips"] = _ips_of(v, _vm_ips(db))[:16]
    out["infra"] = _vm_infra(db, user, features, _find(hosts, "host", v.get("host") or "", v.get("vcenterKey") or ""), ci,
                             v.get("datastore"))
    out["storagePath"] = chain.hops(db, [v], inventory=vms)[(v.get("vcenterKey") or "", vm_key(v))]
    twin = sum(x["vm"] == v["vm"] and x.get("vcenterKey") == v.get("vcenterKey") for x in vms) > 1
    disks = None if twin else baseline.vm_facts(db, v.get("vcenterKey") or "", v["vm"]).get("disks")
    ds_names = {h["dsKey"]: h["datastore"] for h in out["storagePath"]}
    out["vdisks"] = disks and [{**d, "datastore": ds_names.get(d.get("ds"))} for d in disks]
    if out["backup"] and disks:
        from ..dr import disks as dr_disks
        out["backup"]["disks"] = dr_disks.for_vm(db, v, disks, vms)
    out["agents"] = _vm_agents(db, ci)
    out["cfgFindings"] = baseline.for_entity(db, "vm", v["vm"], v.get("vcenterKey") or "")
    mem = (out.get("zabbix") or {}).get("memory")
    out["contention"] = advice.for_vm(db, v, vms, mem, out["storagePath"])
    out["plan"] = None if twin else advice.plan_for_vm(db, v, (out["contention"] or {}).get("causes") or [], mem)
    if ci is not None and get_settings().itsm():
        from ..itsm.link import vm_requests
        out["itsm"] = vm_requests(db, ci.id, out["config"])
        from ..itsm import fulfil
        out["provision"] = fulfil.for_vm(db, ci.id)
    if out["infra"]["server"] and not can(user, "dcim"):
        out["infra"]["server"]["level"] = None
    return prune(user, out)


def _vm_infra(db: Session, user: User, features: Dict[str, bool], host: Optional[Dict[str, Any]], ci,
              ds_name: Optional[str]) -> Dict[str, Any]:
    """Where a VM runs: physical server under its host and its main datastore (the snapshot's config.datastore, else the first
    stored_on link) with volume / array."""
    from ..cmdb.models import Ci, CiLink
    server = None
    ref = _server_ref(db, host.get("serial")) if host else None
    if ref is not None:
        ome = _ome_block(db, host.get("serial"), user, features, brief=True) or {}
        server = {**ref, "model": ome.get("model") or host.get("model"), "level": ome.get("level")}
    datastore = None
    if ci is not None:
        dss = (db.query(Ci.id, Ci.name).join(CiLink, CiLink.to_ci == Ci.id)
               .filter(CiLink.from_ci == ci.id, CiLink.relation == "stored_on", Ci.status == "active").order_by(Ci.name).all())
        main = next((d for d in dss if d.name == ds_name), dss[0] if dss else None)
        if main is not None:
            datastore = {"name": main.name, "others": [d.name for d in dss if d is not main], "storage": _ds_storage(db, main)}
    if datastore is None and ds_name and ds_name != "UNKNOWN":     # "UNKNOWN" = the collector's no-datastore placeholder
        datastore = {"name": ds_name, "others": [], "storage": None}
    return {"server": server, "datastore": datastore}


def _vm_agents(db: Session, ci) -> Optional[Dict[str, Any]]:
    """Standard agent cells of one VM (the compliance matrix); None without a CI or a configured agent source."""
    if ci is None:
        return None
    from ..std_agents import compliance
    now = utcnow()
    sources = _cached("agent_sources", CACHE_SECONDS, lambda: compliance.agent_sources(db, now))
    cols = [a for a in compliance.AGENTS if sources[a["code"]]["configured"]]
    if not cols:
        return None
    head = [{"code": a["code"], "label": a["label"]} for a in cols]
    codes = [a["code"] for a in cols]
    for _ci, _attrs, cells in compliance.matrix(db, {ci.id}, now, sources, codes):
        return {"cols": head, "cells": {c: cells[c] for c in codes}}
    return {"cols": head, "cells": None, "note": "Không áp dụng (VM tắt hoặc template)"}


def _protected_by(db: Session, ci) -> Dict[str, str]:
    """nbu_client key → matchedBy of the VM's "protected_by" links (CI registry)."""
    import json
    from ..cmdb.models import Ci, CiKey, CiLink
    rows = (db.query(CiKey.value_norm, CiLink.attrs).join(CiLink, CiLink.to_ci == CiKey.ci_id).join(Ci, Ci.id == CiKey.ci_id)
            .filter(CiLink.from_ci == ci.id, CiLink.relation == "protected_by", CiKey.kind == "nbu_client", Ci.status == "active"))
    return {k: json.loads(a or "{}").get("matchedBy") or "" for k, a in rows}


def _backup_for_vm(db: Session, v: Dict[str, Any], ci=None) -> Optional[Dict[str, Any]]:
    if not get_settings().netbackups():
        return None
    from ..backup.client import vm_client_keys
    from ..backup.service import build_summary
    rep = _cached("backup", 60, lambda: build_summary(db, "all", 7))
    linked = _protected_by(db, ci) if ci is not None else {}
    # The registry link when there is one; before the first build, the same name / IP rule directly.
    keys = set(linked) or set(vm_client_keys(v))
    client = next((c for c in rep.get("clients") or [] if c.get("key") in keys), None)
    cov = rep.get("coverage") or {}
    state = None
    for st, lst in (("unprotected", cov.get("unprotectedVms") or []), ("failing", cov.get("failingVms") or [])):
        if any(r.get("vm") == v.get("vm") and (r.get("vcenterKey") or "") == (v.get("vcenterKey") or "") for r in lst):
            state = st
    if state is None and cov.get("available") and v.get("isPoweredOn"):
        state = "protected" if client else None
    return {"coverage": state, "client": {k: client.get(k) for k in ("key", "client", "policies", "lastSuccessAt", "hoursSinceSuccess",
                                                                    "rpoHours", "rpoSource", "rpoLabel", "criticality", "consecutiveFail", "status", "statusLabel",
                                                                    "lastStatusText", "note")} if client else None,
            "matchedBy": linked.get(client.get("key")) if client and linked else None}


# ================================================================ physical server / datastore (CI registry, G1c)
def server_card(db: Session, user: User, serial: str) -> Dict[str, Any]:
    """Physical server by serial: model, DC asset rows, Opex warranty (spend role), ESXi hosts running on it."""
    from ..cmdb.models import Ci, CiLink
    from ..models import DcAsset
    sk = norm_serial(serial)
    c = cq.find(db, "physical_server", sk) if sk else None
    if c is None:
        raise HTTPException(404, f"Không có máy chủ vật lý serial “{serial[:64]}” trong sổ CI.")
    a = cq.attrs_of(c)
    peers = (db.query(Ci, CiLink.relation).join(CiLink, CiLink.from_ci == Ci.id)
             .filter(CiLink.to_ci == c.id, CiLink.relation.in_(("runs_on", "records")), Ci.status == "active").all())
    hosts = [{"name": p.name, "vcenterKey": cq.attrs_of(p).get("vcenterKey") or "", "cluster": cq.attrs_of(p).get("cluster"),
              "platform": cq.attrs_of(p).get("platform")} for p, rel in peers if rel == "runs_on"]
    keys = [p.source_key for p, rel in peers if rel == "records"]
    assets = []
    if keys:
        for d in db.query(DcAsset).filter(DcAsset.asset_key.in_(keys)).order_by(DcAsset.device_id):
            assets.append({"id": d.id, "deviceId": d.device_id, "category": d.category, "brand": d.brand, "model": d.model,
                           "serial": d.serial, "assetTag": d.asset_tag, "location": d.location, "env": d.env,
                           "acquiredOn": d.acquired_on.isoformat() if d.acquired_on else None})
    from ..correlation import service as xc
    features = get_features(db)
    spend = _spend_ok(user, features)
    return prune(user, {"type": "server", "name": c.name, "serial": c.source_key, "status": c.status, "vendor": a.get("vendor"), "model": a.get("model"),
            "origins": a.get("origins") or [], "hosts": sorted(hosts, key=lambda h: (h["vcenterKey"], h["name"])), "dcAssets": assets,
            "opex": _opex_for_server(db, c) if spend else None,
            "ome": _ome_block(db, c.source_key, user, features),
            "xcheck": xc.device(db, c.id, c.source_key, [p.id for p, rel in peers if rel == "runs_on"], spend),
            "ci": cq.card_extras(db, user, c)})


def _ds_vms(db: Session, vms) -> List[Dict[str, Any]]:
    from .. import vm_ip
    out = [{"name": v.name, "vcenterKey": cq.attrs_of(v).get("vcenterKey") or "", "powerOn": cq.attrs_of(v).get("powerOn")} for v in vms]
    return vm_ip.attach(db, out, vm_key="name")


def cluster_ci(db: Session, user: User, name: str, vcenter: str) -> Dict[str, Any]:
    """Resolve a cluster (name + vCenter) to its CI id; the page is the generic CI card. Without a vCenter only an unambiguous name resolves."""
    from ..cmdb.models import Ci, vc_key
    q = db.query(Ci).filter(Ci.type == "cluster", Ci.status == "active")
    rows = q.filter(Ci.source_key == vc_key(vcenter, name)[:255]).all() if vcenter else q.filter(Ci.name == name).limit(2).all()
    if len(rows) > 1:
        raise HTTPException(404, "Có nhiều cluster cùng tên — cần chọn vCenter.")
    if not rows:
        raise HTTPException(404, "Cluster chưa có trong sổ CI.")
    return {"id": cq.visible_ci(db, user, rows[0].id).id}


def _ds_storage(db: Session, ds) -> Optional[Dict[str, Any]]:
    """Volumes (backed_by) and their array (on) behind a datastore CI, the main one first (`others`: the rest); None without a volume."""
    from ..cmdb.models import Ci, CiLink, primary_links
    vols = (db.query(Ci, CiLink.confidence, CiLink.attrs).join(CiLink, CiLink.to_ci == Ci.id)
            .filter(CiLink.from_ci == ds.id, CiLink.relation == "backed_by").order_by(primary_links().desc(), Ci.name).all())
    if not vols:
        return None
    arrays = dict(db.query(CiLink.from_ci, Ci).join(Ci, Ci.id == CiLink.to_ci)
                  .filter(CiLink.from_ci.in_([v.id for v, _c, _a in vols]), CiLink.relation == "on", Ci.type == "storage_array").all())
    out = []
    for v, conf, raw in vols:
        array = arrays.get(v.id)
        out.append({"volume": v.name, "volumeId": v.id, "confidence": conf, "matchedBy": json.loads(raw or "{}").get("matchedBy"),
                    "array": array.name if array else None, "arrayId": array.id if array else None,
                    "vendor": cq.attrs_of(array).get("vendor") if array else None})
    return {**out[0], "others": out[1:]}


def datastore_card(db: Session, user: User, ci_id: int) -> Dict[str, Any]:
    """Datastore by CI id: capacity (latest state), the array volume behind it, VMs on it, impact."""
    from ..cmdb.models import Ci, CiLink
    c = cq.visible_ci(db, user, ci_id)
    if c.type != "datastore":
        raise HTTPException(404, "CI này không phải datastore.")
    a = cq.attrs_of(c)
    vc = a.get("vcenterKey") or ""
    st = db.query(DatastoreState).filter(DatastoreState.vcenter_key == vc,
                                         DatastoreState.ds_key == c.source_key[len(vc) + 1:]).first()
    vms = (db.query(Ci).join(CiLink, CiLink.from_ci == Ci.id).filter(CiLink.to_ci == c.id, CiLink.relation == "stored_on", Ci.type == "vm", Ci.status == "active")
           .order_by(Ci.name).limit(500).all())
    cap = st.capacity_gb if st else None
    used_pct, level, reasons = None, None, []
    if st is not None:                      # same rule (alert_rules thresholds + days-to-full) as the Datastore list
        from .. import infra
        _u, pct, _o, _f, _d, level, reasons = infra.datastore_assess_one(db, st)
        used_pct = round(pct, 1) if pct is not None else None
    return prune(user, {"type": "datastore", "id": c.id, "name": c.name, "vcenterKey": vc, "status": c.status, "dsType": a.get("dsType"),
            "capacity": {"capacityGB": cap, "freeGB": st.free_gb if st else None, "usedPct": used_pct,
                         "accessible": st.accessible if st else None, "clusters": json.loads(st.clusters or "[]") if st else []},
            "level": level, "levelReasons": reasons, "storageConfigured": bool(get_settings().storages()),
            "storage": _ds_storage(db, c),
            "vms": _ds_vms(db, vms),
            "ci": cq.card_extras(db, user, c)})
