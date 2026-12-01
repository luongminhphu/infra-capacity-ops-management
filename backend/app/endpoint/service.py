"""Sức khoẻ hạ tầng → Bảo vệ endpoint (đợt E7): one source of numbers for the page, PDF, Excel, inbox and ISO A.8.7."""
import datetime as dt
from ..cmdb.query import parse_attrs
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..config import get_settings
from ..correlation.models import NetIface
from ..timeutil import to_iso_utc
from .models import EpAlert, EpEndpoint, EpSourceState

HEALTH_LEVEL = {"bad": "bad", "suspicious": "warn", "good": "ok", "unknown": "warn"}
SEV_LEVEL = {"high": "crit", "medium": "bad", "low": "warn"}
STALE_DAYS = 7


def is_stale(last_seen_at: Optional[dt.datetime], now: dt.datetime) -> bool:
    """No contact for STALE_DAYS; an agent never seen (None) is not flagged."""
    return bool(last_seen_at and last_seen_at < now - dt.timedelta(days=STALE_DAYS))


def _vm_cis(db: Session) -> Dict[str, Dict[str, Any]]:
    """endpoint id → {id, key, name, vcenterKey, ip} of the VM the CI build matched it to (attrs.sophos); IP from vm_ip
    like every VM list (CLAUDE.md rule 9)."""
    from .. import vm_ip
    from ..cmdb.models import Ci
    out = {}
    for cid, key, name, attrs in db.query(Ci.id, Ci.source_key, Ci.name, Ci.attrs).filter(
            Ci.type == "vm", Ci.status == "active", Ci.attrs.like('%"sophos"%')):
        a = parse_attrs(attrs)
        s = a.get("sophos") or {}
        if s.get("endpointId"):
            out[s["endpointId"]] = {"id": cid, "key": key, "name": name, "vcenterKey": a.get("vcenterKey") or "",
                                    "matchedBy": s.get("matchedBy")}
    vm_ip.attach(db, list(out.values()), vm_key="name")
    return out


def _last_run(db: Session, job: str) -> Dict[str, Any]:
    from ..models import JobRun
    r = db.query(JobRun).filter(JobRun.job == job).order_by(JobRun.started_at.desc(), JobRun.id.desc()).first()
    if r is None:
        return {"status": "never", "startedAt": None, "error": None}
    return {"status": r.status, "startedAt": to_iso_utc(r.started_at), "error": (r.error or "")[:300] or None}


def _count_pairs(db: Session, *filters) -> int:
    """Distinct (source_key, owner_ref) of net_iface rows matching the filters."""
    sub = db.query(NetIface.source_key, NetIface.owner_ref).filter(*filters).distinct().subquery()
    return db.query(func.count()).select_from(sub).scalar() or 0


def diagnostics(db: Session, matched_vms: int, open_p01: int, now: dt.datetime) -> Dict[str, Any]:
    """Why agents may not be matched to VMs: last cmdb / xcheck run, P01 pause reason, how many NICs each side reported."""
    from .. import source_status
    from ..cmdb.models import Ci
    from ..correlation import engine, rules
    cfg = engine.config(db)["P01"]
    bad = engine.blocked_sources(source_status.status_all(db, now), rules.RULES["P01"].needs)
    reason = "; ".join(f"{s['familyLabel']} “{s['name']}”: {s['stateText'].lower()}" for s in bad)
    sophos = NetIface.source_kind == "sophos"
    return {"cmdb": _last_run(db, "cmdb"), "xcheck": _last_run(db, "xcheck"),
            "p01": {"enabled": bool(cfg["on"]), "paused": bool(cfg["on"] and bad), "reason": reason or None, "openFindings": open_p01},
            "net": {"endpointsWithMac": _count_pairs(db, sophos, NetIface.mac.isnot(None)),
                    "endpointsWithIp": _count_pairs(db, sophos, NetIface.ip.isnot(None)),
                    "vmsWithNic": _count_pairs(db, NetIface.source_kind == "vcenter", NetIface.owner_kind == "vm"),
                    "vmsTotal": db.query(func.count(Ci.id)).filter(Ci.type == "vm", Ci.status == "active").scalar() or 0},
            "matchedVms": matched_vms}


def report(db: Session, osc=None, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    from ..correlation.models import XcheckFinding
    from ..correlation.service import ci_brief, scope_ci_ids
    now = now or dt.datetime.utcnow()
    keys = [c.key for c in get_settings().endpoint()] or [""]
    states = db.query(EpSourceState).filter(EpSourceState.source_key.in_(keys)).all()
    vm_of = _vm_cis(db)
    scope = scope_ci_ids(db, osc)

    def shown(vm) -> bool:                         # owner filter: only endpoints of a VM in scope
        return scope is None or (vm is not None and vm["id"] in scope)
    rows = []
    for e in db.query(EpEndpoint).filter(EpEndpoint.source_key.in_(keys)).order_by(EpEndpoint.hostname):
        vm = vm_of.get(e.endpoint_id)
        if not shown(vm):
            continue
        stale = is_stale(e.last_seen_at, now)
        level = HEALTH_LEVEL.get(e.health, "warn")
        if e.tamper_protection is False or stale:
            level = "bad" if level == "ok" else level
        rows.append({"endpointId": e.endpoint_id, "hostname": e.hostname, "type": e.type, "os": e.os_name, "health": e.health,
                     "level": level, "tamper": e.tamper_protection, "agentVersion": e.agent_version,
                     "lastSeenAt": to_iso_utc(e.last_seen_at), "stale": stale, "vm": vm, "sourceKey": e.source_key})
    since = now - dt.timedelta(days=30)
    alerts = []
    for a in db.query(EpAlert).filter(EpAlert.source_key.in_(keys), EpAlert.raised_at >= since).order_by(EpAlert.raised_at.desc()).limit(500):
        vm = vm_of.get(a.endpoint_id or "")
        if not shown(vm):
            continue
        alerts.append({"alertId": a.alert_id, "at": to_iso_utc(a.raised_at), "severity": a.severity, "level": SEV_LEVEL[a.severity],
                       "category": a.category, "type": a.type, "description": a.description, "hostname": a.hostname, "vm": vm})
    unprot = db.query(XcheckFinding).filter(XcheckFinding.state == "open", XcheckFinding.rule == "P01").all()
    cis = ci_brief(db, [f.ci_id for f in unprot])
    missing = [{"code": f.code, "level": f.level, "title": f.title, "vm": cis.get(f.ci_id)} for f in unprot
               if scope is None or f.ci_id in scope]
    servers = len([r for r in rows if r["vm"]])
    kpi = {"endpoints": len(rows), "vmsProtected": servers, "vmsMissing": len(missing),
           "coveragePct": round(servers * 100 / (servers + len(missing)), 1) if servers + len(missing) else None,
           "unhealthy": sum(1 for r in rows if r["health"] in ("bad", "suspicious")),
           "tamperOff": sum(1 for r in rows if r["tamper"] is False), "stale": sum(1 for r in rows if r["stale"]),
           "alerts7d": sum(1 for a in alerts if a["at"] and a["at"] >= to_iso_utc(now - dt.timedelta(days=7))),
           "alertsHigh": sum(1 for a in alerts if a["severity"] == "high")}
    open_p01 = len(unprot)
    return {"configured": keys != [""], "kpi": kpi, "endpoints": rows, "alerts": alerts, "missing": missing,
            "diagnostics": diagnostics(db, len({v["id"] for v in vm_of.values()}), open_p01, now),
            "sources": [{"key": s.source_key, "name": s.name, "capturedAt": to_iso_utc(s.captured_at), "lastError": s.last_error,
                         "tenants": s.tenants} for s in states]}


def inbox_items(db: Session, now: Optional[dt.datetime] = None) -> List[Dict[str, Any]]:
    """Inbox nguồn "endpoint": one item per endpoint with a high / medium alert in the last 7 days (CI = its VM)."""
    from ..inbox import _event, _key, item
    now = now or dt.datetime.utcnow()
    keys = [c.key for c in get_settings().endpoint()]
    if not keys:
        return []
    vm_of = _vm_cis(db)
    by_ep: Dict[str, List[EpAlert]] = {}
    for a in db.query(EpAlert).filter(EpAlert.source_key.in_(keys), EpAlert.raised_at >= now - dt.timedelta(days=7),
                                      EpAlert.severity.in_(("high", "medium"))).order_by(EpAlert.raised_at.desc()):
        by_ep.setdefault(a.endpoint_id or a.hostname or a.alert_id, []).append(a)
    out = []
    for ep, al in by_ep.items():
        worst = "crit" if any(a.severity == "high" for a in al) else "bad"
        vm = vm_of.get(ep)
        host = al[0].hostname or ep
        out.append(item("endpoint", worst, _key("ep", ep, worst, len(al)), f"{host}: {len(al)} cảnh báo Sophos trong 7 ngày",
                        al[0].description or "", page="infra-endpoint", query=f"q={host}", alert_key=_key("ep", ep),
                        ci={"type": "vm", "key": vm["key"]} if vm else None,
                        events=[_event(SEV_LEVEL[a.severity], a.description or a.type or "", at=to_iso_utc(a.raised_at)) for a in al]))
    return out
