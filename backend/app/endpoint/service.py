"""Sức khoẻ hạ tầng → Bảo vệ endpoint (đợt E7): one source of numbers for the page, PDF, Excel, inbox and ISO A.8.7."""
import datetime as dt
import json
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from ..config import get_settings
from ..timeutil import to_iso_utc
from .models import EpAlert, EpEndpoint, EpSourceState

HEALTH_LEVEL = {"bad": "bad", "suspicious": "warn", "good": "ok", "unknown": "warn"}
SEV_LEVEL = {"high": "crit", "medium": "bad", "low": "warn"}
STALE_DAYS = 7


def _vm_cis(db: Session) -> Dict[str, Dict[str, Any]]:
    """endpoint id → {id, name, ip} of the VM the CI build matched it to (attrs.sophos), IPs in one query."""
    from ..cmdb.models import Ci
    from ..correlation.service import _cis
    out = {}
    for cid, name, attrs in db.query(Ci.id, Ci.name, Ci.attrs).filter(Ci.type == "vm", Ci.status == "active",
                                                                     Ci.attrs.like('%"sophos"%')):
        s = json.loads(attrs or "{}").get("sophos") or {}
        if s.get("endpointId"):
            out[s["endpointId"]] = {"id": cid, "name": name, "matchedBy": s.get("matchedBy")}
    ips = _cis(db, [v["id"] for v in out.values()])
    for v in out.values():
        v["ip"] = (ips.get(v["id"]) or {}).get("ip")
    return out


def report(db: Session, osc=None, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    from ..correlation.models import XcheckFinding
    from ..correlation.service import _cis, scope_ci_ids
    now = now or dt.datetime.utcnow()
    keys = [c.key for c in get_settings().endpoint()]
    states = db.query(EpSourceState).filter(EpSourceState.source_key.in_(keys or [""])).all()
    vm_of = _vm_cis(db)
    scope = scope_ci_ids(db, osc)
    rows = []
    for e in db.query(EpEndpoint).filter(EpEndpoint.source_key.in_(keys or [""])).order_by(EpEndpoint.hostname):
        vm = vm_of.get(e.endpoint_id)
        if scope is not None and (vm is None or vm["id"] not in scope):
            continue
        stale = bool(e.last_seen_at and e.last_seen_at < now - dt.timedelta(days=STALE_DAYS))
        level = HEALTH_LEVEL.get(e.health, "warn")
        if e.tamper_protection is False or stale:
            level = "bad" if level == "ok" else level
        rows.append({"endpointId": e.endpoint_id, "hostname": e.hostname, "type": e.type, "os": e.os_name, "health": e.health,
                     "level": level, "tamper": e.tamper_protection, "agentVersion": e.agent_version,
                     "lastSeenAt": to_iso_utc(e.last_seen_at), "stale": stale, "vm": vm, "sourceKey": e.source_key})
    since = now - dt.timedelta(days=30)
    alerts = []
    for a in db.query(EpAlert).filter(EpAlert.source_key.in_(keys or [""]), EpAlert.raised_at >= since).order_by(EpAlert.raised_at.desc()).limit(500):
        vm = vm_of.get(a.endpoint_id or "")
        if scope is not None and (vm is None or vm["id"] not in scope):
            continue
        alerts.append({"alertId": a.alert_id, "at": to_iso_utc(a.raised_at), "severity": a.severity, "level": SEV_LEVEL[a.severity],
                       "category": a.category, "type": a.type, "description": a.description, "hostname": a.hostname, "vm": vm})
    unprot = db.query(XcheckFinding).filter(XcheckFinding.state == "open", XcheckFinding.rule == "P01").all()
    cis = _cis(db, [f.ci_id for f in unprot])
    missing = [{"code": f.code, "level": f.level, "title": f.title, "vm": cis.get(f.ci_id)} for f in unprot
               if scope is None or f.ci_id in scope]
    servers = len([r for r in rows if r["vm"]])
    kpi = {"endpoints": len(rows), "vmsProtected": servers, "vmsMissing": len(missing),
           "coveragePct": round(servers * 100 / (servers + len(missing)), 1) if servers + len(missing) else None,
           "unhealthy": sum(1 for r in rows if r["health"] in ("bad", "suspicious")),
           "tamperOff": sum(1 for r in rows if r["tamper"] is False), "stale": sum(1 for r in rows if r["stale"]),
           "alerts7d": sum(1 for a in alerts if a["at"] and a["at"] >= to_iso_utc(now - dt.timedelta(days=7))),
           "alertsHigh": sum(1 for a in alerts if a["severity"] == "high")}
    return {"configured": bool(keys), "kpi": kpi, "endpoints": rows, "alerts": alerts, "missing": missing,
            "sources": [{"key": s.source_key, "name": s.name, "capturedAt": to_iso_utc(s.captured_at), "lastError": s.last_error,
                         "tenants": s.tenants} for s in states]}


def inbox_items(db: Session, now: Optional[dt.datetime] = None) -> List[Dict[str, Any]]:
    """Hộp việc nguồn "endpoint": one item per endpoint with a high / medium alert in the last 7 days (CI = its VM)."""
    from ..inbox import _event, _key, item
    now = now or dt.datetime.utcnow()
    keys = [c.key for c in get_settings().endpoint()]
    if not keys:
        return []
    from ..cmdb.models import Ci
    vm_of = _vm_cis(db)
    key_of = dict(db.query(Ci.id, Ci.source_key).filter(Ci.id.in_([v["id"] for v in vm_of.values()] or [-1])))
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
                        ci={"type": "vm", "key": key_of.get(vm["id"])} if vm and key_of.get(vm["id"]) else None,
                        events=[_event(SEV_LEVEL[a.severity], a.description or a.type or "", at=to_iso_utc(a.raised_at)) for a in al]))
    return out
