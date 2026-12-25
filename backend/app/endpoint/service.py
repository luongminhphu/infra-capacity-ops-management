"""Bảo mật & tuân thủ → Bảo vệ endpoint (đợt E7): one source of numbers for the page, PDF, Excel, inbox and ISO A.8.7."""
import datetime as dt
import json
import logging
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..cmdb.query import parse_attrs
from ..config import get_settings
from ..correlation.models import NetIface
from ..shared.levels import LEVEL_RANK, worst as worst_level
from ..timeutil import parse_iso_utc, to_iso_utc
from .models import EpAlert, EpEndpoint, EpSourceState, EpVmMatch, EpVmPin

HEALTH_LEVEL = {"bad": "bad", "suspicious": "warn", "good": "ok", "unknown": "warn"}
SEV_LEVEL = {"high": "crit", "medium": "bad", "low": "warn"}
BLOCKED_TYPES = {"cleanedup", "cleaned", "blocked", "quarantined", "prevented"}     # last "::" segment, exact match
REPEAT_DAYS, REPEAT_MIN = 7, 2
ALERT_CAP = 500                                    # rows sent to the page / PDF / Excel; KPIs count every alert
logger = logging.getLogger(__name__)
STALE_DAYS = 7


def is_stale(last_seen_at: Optional[dt.datetime], now: dt.datetime) -> bool:
    """No contact for STALE_DAYS; an agent never seen (None) is not flagged."""
    return bool(last_seen_at and last_seen_at < now - dt.timedelta(days=STALE_DAYS))


def sophos_healthy(s: Optional[Dict[str, Any]], now: dt.datetime) -> bool:
    """`s` = a VM CI's attrs.sophos: health good, tamper protection not off, contact within STALE_DAYS."""
    if not s or s.get("health") != "good" or s.get("tamper") is False:
        return False
    try:
        seen = parse_iso_utc(s.get("lastSeen"))
    except (ValueError, AttributeError):          # bad string / not a date
        return False
    if not isinstance(seen, dt.datetime):
        return False
    return not is_stale(seen, now)


def is_blocked(a) -> bool:
    """Sophos already stopped / cleaned the threat. Only the event type is trusted (never the free text, which an attacker
    can shape, e.g. a file name): its last "::" segment must be a known outcome and the type must not mention a failure."""
    t = (getattr(a, "type", None) or "").lower()
    return "fail" not in t and t.rsplit("::", 1)[-1] in BLOCKED_TYPES


def alert_level(a, repeats: int = 1) -> str:
    """Level of one alert. High + blocked is THEO DÕI unless the endpoint raised ≥ REPEAT_MIN high alerts in REPEAT_DAYS days
    (`repeats` = blocked high alerts of the endpoint); medium blocked is THEO DÕI; low keeps SEV_LEVEL."""
    sev, blocked = a.severity, is_blocked(a)
    if sev == "high":
        return "warn" if blocked and repeats < REPEAT_MIN else "crit"
    return "warn" if sev == "medium" and blocked else SEV_LEVEL[sev]


def high_repeats(alerts, now: dt.datetime) -> Dict[str, int]:
    """Endpoint → number of BLOCKED high alerts in the last REPEAT_DAYS days (an unblocked one is crit by itself); keyed like
    the inbox: endpoint id, else hostname."""
    since, out = now - dt.timedelta(days=REPEAT_DAYS), {}
    for a in alerts:
        if a.severity == "high" and a.raised_at >= since and is_blocked(a):
            k = a.endpoint_id or a.hostname or a.alert_id
            out[k] = out.get(k, 0) + 1
    return out


def threat_reason(alerts, repeats: int) -> str:
    """Why these crit alerts of one endpoint need a person: "mã độc" only when Sophos files it as malware."""
    live = [a for a in alerts if not is_blocked(a)]
    if not live:
        return f"{repeats} cảnh báo mức cao đã chặn trong {REPEAT_DAYS} ngày"
    return "mã độc chưa xử lý" if any(is_malware(a) for a in live) else "cảnh báo mức cao chưa xử lý"


def is_malware(a) -> bool:
    return "malware" in (a.category or "").lower()


PENDING = {"state": "pending", "reason": "Chờ lần dựng sổ CI kế tiếp", "matchedBy": [], "confidence": None, "candidates": [],
           "pinnedBy": None, "vm": None}
MATCH_STATES = ("matched", "pinned", "ambiguous", "none", "workstation", "pending")


def _matches(db: Session, keys: List[str], pins: Dict[Tuple[str, str], EpVmPin]) -> Dict[Tuple[str, str], Dict[str, Any]]:
    """(source, endpoint id) → {state, reason, matchedBy, confidence, candidates, pinnedBy, vm} from ep_vm_match (the CI build's
    result). A pin shows at once, before the next build; a pin removed since the build shows as pending. `vm` = {id, key,
    name, vcenterKey} of the matched / pinned VM CI, IP attached by the caller."""
    from ..cmdb.models import Ci
    rows = {(r.source_key, r.endpoint_id): r for r in db.query(EpVmMatch).filter(EpVmMatch.source_key.in_(keys))}
    ids = {r.ci_id for r in rows.values() if r.ci_id and r.state in ("matched", "pinned")}
    # a pin newer than the stored row (or without a pinned row) is resolved by (vCenter, name); older pins use the row's CI
    fresh = {k for k, p in pins.items() if not (k in rows and rows[k].state == "pinned" and rows[k].ci_id and p.created_at <= rows[k].computed_at)}
    names = {pins[k].vm_name for k in fresh}
    info: Dict[int, Dict[str, Any]] = {}
    pin_vm: Dict[Tuple[str, str], int] = {}
    if ids or names:
        for cid, key, name, attrs in db.query(Ci.id, Ci.source_key, Ci.name, Ci.attrs).filter(
                Ci.type == "vm", Ci.status == "active", or_(Ci.id.in_(ids), Ci.name.in_(names))).order_by(Ci.last_seen, Ci.id):
            vc = parse_attrs(attrs).get("vcenterKey") or ""
            info[cid] = {"id": cid, "key": key, "name": name, "vcenterKey": vc}
            pin_vm[(vc, name)] = cid
    out: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for k in rows.keys() | pins.keys():
        r, p = rows.get(k), pins.get(k)
        m = {**PENDING, "candidates": json.loads(r.candidates) if r else []}
        if p:
            vm = info.get(pin_vm.get((p.vcenter_key or "", p.vm_name)) if k in fresh else r.ci_id)      # same name twice: newest last_seen, then id
            if vm:
                m.update(state="pinned", reason="Ghép tay", matchedBy=["pin"], confidence="high", pinnedBy=p.created_by, vm=vm)
            else:
                m.update(state="none", reason="VM đã ghim không còn")
        elif r and r.state != "pinned":
            m.update(state=r.state, reason=r.reason or "", matchedBy=[x for x in (r.matched_by or "").split(",") if x],
                     confidence=r.confidence, vm=info.get(r.ci_id) if r.state == "matched" else None)
        elif r:
            m["reason"] = "Đã bỏ ghim, chờ dựng lại"
        out[k] = m
    return out


def matches(db: Session, keys: List[str]) -> Dict[Tuple[str, str], Dict[str, Any]]:
    """`_matches` with the stored pins: one source for every page that maps an agent to its VM."""
    return _matches(db, keys, {(p.source_key, p.endpoint_id): p for p in db.query(EpVmPin).filter(EpVmPin.source_key.in_(keys))})


def match_pending(matches: Dict[Tuple[str, str], Dict[str, Any]], alive_ids) -> Tuple[bool, int]:
    """(every agent pending, pending agent count): an agent without an ep_vm_match row, or in state pending, is not matched yet."""
    settled = {e for (_s, e), m in matches.items() if m["state"] != "pending"}
    pend = len(set(alive_ids) - settled)
    return bool(alive_ids) and pend == len(alive_ids), pend


def protected_vm_ids(db: Session) -> set:
    """VM CIs that an agent of a configured Sophos source is matched / pinned to (ep_vm_match) — KPI and system profile."""
    keys = [c.key for c in get_settings().endpoint()]
    return {cid for (cid,) in db.query(EpVmMatch.ci_id).filter(EpVmMatch.source_key.in_(keys), EpVmMatch.state.in_(("matched", "pinned")),
                                                               EpVmMatch.ci_id.isnot(None))}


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


def diagnostics(db: Session, matched_vms: int, open_p01: int, statuses, cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Why agents may not be matched to VMs: last cmdb / xcheck run, P01 pause reason (`statuses` = source_status.status_all rows,
    `cfg` = the P01 settings), how many NICs each side reported."""
    from ..cmdb.models import Ci
    from ..correlation import engine, rules
    bad = engine.blocked_sources(statuses, rules.RULES["P01"].needs)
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
    from ..std_agents import compliance
    from .. import source_status
    from ..correlation import engine
    now = now or dt.datetime.utcnow()
    keys = [c.key for c in get_settings().endpoint()] or [""]
    statuses = source_status.status_all(db, now)               # read once: sources, matrix and diagnostics share it
    p01 = engine.config(db)["P01"]
    states = db.query(EpSourceState).filter(EpSourceState.source_key.in_(keys)).all()
    pins = {(p.source_key, p.endpoint_id): p for p in db.query(EpVmPin).filter(EpVmPin.source_key.in_(keys))}
    matches = _matches(db, keys, pins)
    scope = scope_ci_ids(db, osc)

    def shown(vm) -> bool:                         # owner filter: only endpoints of a VM in scope
        return scope is None or (vm is not None and vm["id"] in scope)
    rows, seen_vm = [], set()
    for e in db.query(EpEndpoint).filter(EpEndpoint.source_key.in_(keys)).order_by(EpEndpoint.hostname, EpEndpoint.endpoint_id):
        m = matches.get((e.source_key, e.endpoint_id), PENDING)
        vm = m["vm"]
        if not shown(vm):
            continue
        if vm and vm["id"] in seen_vm:
            m = {**m, "reason": f"{m['reason']} · trùng agent trên cùng VM"}
        elif vm:
            seen_vm.add(vm["id"])
        stale = is_stale(e.last_seen_at, now)
        level = HEALTH_LEVEL.get(e.health, "warn")
        if e.tamper_protection is False or stale:
            level = "bad" if level == "ok" else level
        rows.append({"endpointId": e.endpoint_id, "hostname": e.hostname, "type": e.type, "os": e.os_name, "health": e.health,
                     "level": level, "tamper": e.tamper_protection, "agentVersion": e.agent_version,
                     "lastSeenAt": to_iso_utc(e.last_seen_at), "stale": stale, "vm": vm, "sourceKey": e.source_key,
                     "match": {k: m[k] for k in ("state", "reason", "matchedBy", "confidence", "candidates", "pinnedBy")}})
    since = now - dt.timedelta(days=30)
    ep_alerts = db.query(EpAlert).filter(EpAlert.source_key.in_(keys), EpAlert.raised_at >= since).all()      # no limit: the KPIs count all
    repeats = high_repeats(ep_alerts, now)
    alerts, hot = [], {}                                                      # hot = endpoint → its crit alerts
    for a in ep_alerts:
        vm = matches.get((a.source_key, a.endpoint_id or ""), PENDING)["vm"]
        if not shown(vm):
            continue
        alerts.append({"alertId": a.alert_id, "at": to_iso_utc(a.raised_at), "severity": a.severity,
                       "level": alert_level(a, repeats.get(a.endpoint_id or a.hostname or a.alert_id, 0)), "blocked": is_blocked(a),
                       "category": a.category, "type": a.type, "description": a.description, "hostname": a.hostname, "vm": vm})
        if alerts[-1]["level"] == "crit":
            hot.setdefault((a.source_key, a.endpoint_id), []).append(a)
    for r in rows:                                  # one severity per agent: an unhandled threat outranks its health
        if al := hot.get((r["sourceKey"], r["endpointId"])):
            r["level"], r["reason"] = "crit", threat_reason(al, repeats.get(r["endpointId"], 0))
    alerts.sort(key=lambda a: a["at"] or "", reverse=True)
    alerts.sort(key=lambda a: LEVEL_RANK[a["level"]])                       # worst first, newest first inside a level
    # D14: the Sophos column of the compliance matrix is the one definition of "VM without Sophos"
    sources = compliance.agent_sources(db, now, statuses)
    sophos, miss = compliance.sophos_column(db, now, sources, scope)
    pending = match_pending(matches, {r["endpointId"] for r in rows})[0]      # nothing matched yet: coverage would read 0 % for a wrong reason
    live = sources["sophos"]["ok"]
    open_p01 = {f.ci_id: f for f in db.query(XcheckFinding).filter(XcheckFinding.state == "open", XcheckFinding.rule == "P01")}   # a small set
    if live:
        gap = [r["ciId"] for r in miss]
        found = {i: open_p01[i] for i in gap if i in open_p01}
    else:                                           # source down: cells are unknown, so fall back to the last reconciliation
        found = {i: f for i, f in open_p01.items() if scope is None or i in scope}
        gap = list(found)
    if pending:
        gap = []
    cis = ci_brief(db, gap)
    missing = [{"code": found[i].code if i in found else None, "level": found[i].level if i in found else "bad",
                "title": found[i].title if i in found else f"VM {cis[i]['name']} đang chạy nhưng không có agent Sophos", "vm": cis.get(i)}
               for i in gap if i in cis]
    from .. import vm_ip
    vm_ip.attach(db, [r["vm"] for r in rows if r["vm"]] + [c for r in rows for c in r["match"]["candidates"]], vm_key="name")
    protected, servers = sophos["ok"] + sophos["stale"], sophos["den"]
    known = live and not pending                    # otherwise the matrix cannot say who is missing
    kpi = {"endpoints": len(rows), "vmsProtected": protected if known else None,
           "vmsMissing": sophos["missing"] if known else None if pending else len(missing),
           "coveragePct": round(protected * 100 / servers, 1) if servers and known else None,
           "coverageLevel": compliance.level_of(round(protected * 100 / servers, 1) if servers and known else None),     # thresholds of Agent tiêu chuẩn
           "unhealthy": sum(1 for r in rows if r["health"] in ("bad", "suspicious")),
           "tamperOff": sum(1 for r in rows if r["tamper"] is False), "stale": sum(1 for r in rows if r["stale"]),
           "alerts7d": sum(1 for a in alerts if a["at"] and a["at"] >= to_iso_utc(now - dt.timedelta(days=7))),
           "alertsHigh": sum(1 for a in alerts if a["severity"] == "high"),
           "alertsActive": sum(1 for a in alerts if a["level"] == "crit"), "alerts30d": len(alerts), "vmsServers": servers}
    have = {(e["sourceKey"], e["endpointId"]) for e in rows} if scope is None else None
    orphans = [] if have is None else [
        {"sourceKey": p.source_key, "endpointId": p.endpoint_id, "vcenterKey": p.vcenter_key, "vm": p.vm_name, "reason": p.reason,
         "createdBy": p.created_by} for k, p in pins.items() if k not in have]
    if scope is not None:                           # owner filter: never name a VM outside the selected systems
        for r in rows:
            r["match"]["candidates"] = [c for c in r["match"]["candidates"] if c.get("ciId") in scope]
    summary = {st: sum(1 for r in rows if r["match"]["state"] == st) for st in MATCH_STATES}
    out = {"configured": keys != [""], "kpi": kpi, "newDays": p01["days"], "endpoints": rows, "alerts": alerts[:ALERT_CAP], "missing": missing,
           "matchSummary": summary, "pinsOrphan": orphans,
            "sources": [{"key": s.source_key, "name": s.name, "capturedAt": to_iso_utc(s.captured_at), "lastError": s.last_error,
                         "tenants": s.tenants} for s in states]}
    if pending:
        out["note"] = "Chưa dựng lại sổ CI sau khi thêm / đồng bộ Sophos — chờ vòng đồng bộ kế tiếp."
    elif not live and sources["sophos"]["configured"]:
        out["note"] = "Nguồn Sophos không đồng bộ được — hiện danh sách đối soát gần nhất."
    if scope is None:                               # organisation-wide counts: not for an owner-filtered view
        out["diagnostics"] = diagnostics(db, len({m["vm"]["id"] for m in matches.values() if m["vm"]}), len(found), statuses, p01)
    return out


def inbox_items(db: Session, now: Optional[dt.datetime] = None) -> List[Dict[str, Any]]:
    """Inbox nguồn "endpoint": one item per endpoint with a high / medium alert in the last 7 days (CI = its VM)."""
    from ..inbox import _event, _key, item
    now = now or dt.datetime.utcnow()
    keys = [c.key for c in get_settings().endpoint()]
    if not keys:
        return []
    matches_ = matches(db, keys)
    by_ep: Dict[str, List[EpAlert]] = {}
    recent = db.query(EpAlert).filter(EpAlert.source_key.in_(keys), EpAlert.raised_at >= now - dt.timedelta(days=7),
                                      EpAlert.severity.in_(("high", "medium"))).order_by(EpAlert.raised_at.desc()).all()
    repeats = high_repeats(recent, now)
    for a in recent:
        by_ep.setdefault(a.endpoint_id or a.hostname or a.alert_id, []).append(a)
    out = []
    for ep, al in by_ep.items():
        lv = [alert_level(a, repeats.get(ep, 0)) for a in al]
        worst = worst_level(*lv)
        for a, l in zip(al, lv):
            if LEVEL_RANK[l] > LEVEL_RANK[SEV_LEVEL[a.severity]]:
                logger.info("endpoint alert downgraded: id=%s, type=%s", a.alert_id, a.type)
        vm = matches_.get((al[0].source_key, al[0].endpoint_id or ""), PENDING)["vm"]
        host = al[0].hostname or ep
        live = [a for a, l in zip(al, lv) if l == "crit" and not is_blocked(a)]
        # threat: how the home page ranks it (display only, not part of any key)
        out.append({"threat": "malware" if any(is_malware(a) for a in live) else "open" if live else None, **item("endpoint", worst, _key("ep", ep, worst, len(al)), f"{host}: {len(al)} cảnh báo Sophos trong 7 ngày",
                        al[0].description or "", page="infra-endpoint", query=f"q={host}", alert_key=_key("ep", ep),
                        ci={"type": "vm", "key": vm["key"]} if vm else None,
                        events=[_event(l, a.description or a.type or "", at=to_iso_utc(a.raised_at)) for a, l in zip(al, lv)])})
    return out
