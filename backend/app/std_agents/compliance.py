"""Standard-agent compliance (Vận hành → Tuân thủ): one source of numbers for the page, Excel and PDF.
Rows = active, powered-on VM CIs of the registry; the agent ↔ VM match is done by cmdb/builder.py (attrs.agents / attrs.sophos
/ attrs.agentsUnknown), so this module only reads the registry, the exemption table and the source status."""
import datetime as dt
import json
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..cmdb.models import Ci
from ..cmdb.query import parse_attrs
from ..models import AppSetting, utcnow
from ..timeutil import to_vn_date
from ..shared.text import vn_num
from ..shared.vm_scope import RULE_MATCHES, default_hit, rule_hit
from .models import AGENT_CODES, StdAgentExemption, StdAgentHost, StdAgentSourceState

AGENTS = [{"code": "hsoc", "label": "HSOC", "desc": "Elastic Agent", "kind": "elastic"},
          {"code": "sophos", "label": "Sophos", "desc": "Sophos Central", "kind": "sophos"},
          {"code": "pmp", "label": "Patch Mgmt", "desc": "ManageEngine PMP", "kind": "pmp"},
          {"code": "sdp", "label": "SDP", "desc": "ManageEngine SDP", "kind": "sdp"}]
assert tuple(a["code"] for a in AGENTS) == AGENT_CODES
CODE_OF_KIND = {a["kind"]: a["code"] for a in AGENTS}
STALE_DAYS = {"hsoc": 7, "sophos": 7, "pmp": 7, "sdp": 14}      # no contact for longer = not ok (compared by date)
ONLINE = ("online", "updating", "enrolling")                    # Fleet states that still count as reachable
SDP_STALE = dt.timedelta(hours=18)                              # 3 × the 6-hour read of the SDP inventory
UNMATCHED = {"ambiguous": "Trùng nhiều VM", "none": "Không thấy VM theo tên / IP / MAC"}      # listed agents with no VM assigned
COUNT_KEYS = ("agentsTotal", "agentsMatched", "agentsUnmatched", "agentsWorkstation", "agentsPending")   # total = the other four added up
STATES = ("ok", "stale", "missing", "exempt", "unknown", "na")
LEVELS = ((95, "ok"), (85, "warn"), (70, "bad"))                # % ok → level, below = crit (D13)


def level_of(pct: Optional[float]) -> Optional[str]:
    if pct is None:
        return None
    return next((lv for lo, lv in LEVELS if pct >= lo), "crit")


def _dt(v: Optional[str]) -> Optional[dt.datetime]:
    try:
        return dt.datetime.fromisoformat(v) if v else None
    except ValueError:
        return None


def _sources(db: Session, now: dt.datetime, statuses=None) -> Dict[str, Dict[str, Any]]:
    """{code: {"configured": bool, "ok": bool}} from the real sync state (one source_status call, or the caller's `statuses`)."""
    from ..config import get_settings
    from ..source_status import state_of, status_all
    out = {a["code"]: {"configured": False, "ok": True} for a in AGENTS}
    for it in statuses if statuses is not None else status_all(db, now):
        code = CODE_OF_KIND.get(it["kind"])
        if code and code != "sdp" and it["family"] in ("std_agents", "endpoint"):
            out[code]["configured"] = True
            out[code]["ok"] = out[code]["ok"] and it["state"] == "ok"
    # SDP column = the workstation inventory read (StdAgentSourceState), not the ticket sync of the same source
    keys = [c.key for c in get_settings().itsm()]
    if keys:
        st = {k: (a, e) for k, a, e in db.query(StdAgentSourceState.source_key, StdAgentSourceState.last_ok_at,
                                                StdAgentSourceState.last_error_at).filter(StdAgentSourceState.kind == "sdp",
                                                                                           StdAgentSourceState.source_key.in_(keys))}
        out["sdp"] = {"configured": True, "ok": all(k in st and state_of(*st[k], now, SDP_STALE) == "ok" for k in keys)}
    _pending(db, out)
    return out


PENDING = "Đang chờ ghép với VM (sổ CI dựng lại sau lần đồng bộ đầu)"


def _pending(db: Session, out: Dict[str, Dict[str, Any]]) -> None:
    """A column whose agents were synced but never matched yet (first sync, CI registry not rebuilt) reads "unknown", not "missing"."""
    from ..config import get_settings
    from ..endpoint.models import EpEndpoint, EpVmMatch
    cfg = get_settings()      # rows left behind by a removed source must not hide the pending state of the current one
    std, sdp = cfg.std_agents(), [c.key for c in cfg.itsm()]
    seen = {}
    for kind, code in CODE_OF_KIND.items():
        keys = sdp if kind == "sdp" else [c.key for c in std if c.kind == kind] if kind != "sophos" else []
        if keys:
            seen[code] = db.query(func.count(), func.count(StdAgentHost.match_state)).filter(StdAgentHost.kind == kind,
                                                                                            StdAgentHost.source_key.in_(keys)).one()
    sk = [c.key for c in cfg.endpoint()]
    seen["sophos"] = (db.query(func.count(EpEndpoint.id)).filter(EpEndpoint.source_key.in_(sk)).scalar(),
                      db.query(func.count(EpVmMatch.id)).filter(EpVmMatch.source_key.in_(sk)).scalar()) if sk else (0, 0)
    for code, (n, m) in seen.items():
        if out[code]["configured"] and out[code]["ok"] and n and not m:     # a real error stays an error, not "pending"
            out[code].update(ok=False, reason=PENDING)


def _weak(a: Dict[str, Any]) -> Optional[str]:
    """Medium-confidence match = matched by the short host name only."""
    return "name" if a.get("confidence") == "medium" else None


def new_days(db: Session) -> int:
    """A VM younger than this is not expected to carry agents yet: the `days` parameter of rule P01 (one value for the matrix and P01)."""
    from ..correlation import engine
    return engine.config(db)["P01"]["days"]


def is_new(first_seen: dt.datetime, oldest: Optional[dt.datetime], now: dt.datetime, days: int) -> bool:
    """New only once the registry is older than the VM: a fresh install would otherwise show every cell as N/A for a week."""
    return oldest is not None and first_seen > now - dt.timedelta(days=days) and first_seen > oldest + dt.timedelta(days=1)


def cell_state(code: str, attrs: Dict[str, Any], src_ok: bool, exempt: Optional[StdAgentExemption], new: bool,
               now: dt.datetime, src_reason: str = "Nguồn không đồng bộ được") -> Dict[str, Any]:
    """Cell of one VM × agent (pure, no DB). Order: exempt > na > unknown > ok > stale > missing (PLAN D11)."""
    if exempt is not None and exempt.agent == "all":       # appliance: outside the denominator, unlike a per-agent exemption
        return {"state": "na", "weak": None, "detail": {"reason": f"Appliance: {exempt.reason}"}}
    if exempt is not None:
        return {"state": "exempt", "weak": None, "detail": {"reason": exempt.reason, "by": exempt.created_by,
                                                                 "expiresOn": exempt.expires_on.isoformat() if exempt.expires_on else None}}
    if attrs.get("agentScope") or new:
        return {"state": "na", "weak": None, "detail": {"reason": attrs.get("agentScope") or "VM mới tạo, chưa yêu cầu agent"}}
    a = attrs.get("sophos") if code == "sophos" else (attrs.get("agents") or {}).get(code)
    if a is None:
        if not src_ok or code in attrs.get("agentsUnknown", []):
            return {"state": "unknown", "weak": None, "detail": {"reason": src_reason if not src_ok else "Ghép chưa rõ"}}
        return {"state": "missing", "weak": None, "detail": None}
    last = _dt(a.get("lastSeen") if code == "sophos" else a.get("lastCheckin"))
    online = code == "sophos" or a.get("status") in ONLINE
    fresh = last is not None and last.date() >= (now - dt.timedelta(days=STALE_DAYS[code])).date()
    if not (online and fresh) and not src_ok:           # only a cell that is not ok becomes unknown when its source is down
        return {"state": "unknown", "weak": None, "detail": {"reason": src_reason}}
    return {"state": "ok" if online and fresh else "stale", "weak": _weak(a),
            "detail": {"source": a.get("source"), "lastCheckin": last.isoformat() if last else None,
                       "matchedBy": a.get("matchedBy") or []}}


RULES_KEY = "agents.appliance_rules."     # one app_settings row per rule (value ≤ 255 chars): <prefix><index> = JSON
MAX_RULES, MAX_VALUE, MAX_REASON = 200, 100, 80


def appliance_rules(db: Session) -> List[Dict[str, str]]:
    out = []
    for (v,) in db.query(AppSetting.value).filter(AppSetting.key.like(RULES_KEY + "%")).order_by(AppSetting.key):
        try:
            r = json.loads(v)
        except ValueError:
            continue
        if isinstance(r, dict) and r.get("match") in RULE_MATCHES and r.get("value"):
            out.append({"match": r["match"], "value": str(r["value"]), "reason": str(r.get("reason") or "")})
    return out


def rule_counts(db: Session, rules: List[Dict[str, str]]):
    """(VMs the built-in words match, [VMs each of `rules` matches], VMs counted) over the active, powered-on, non-template VM CIs: one pass,
    so an over-broad rule shows its reach before the next CI build applies it."""
    default, per, total = 0, [0] * len(rules), 0
    for ci in _vm_cis(db, None):
        attrs = parse_attrs(ci.attrs)
        if not attrs.get("powerOn") or attrs.get("template"):
            continue
        total += 1
        vm = {"vm": ci.name, "guestFullName": attrs.get("os")}
        default += default_hit(vm)
        for i, r in enumerate(rules):
            per[i] += rule_hit(vm, r)
    return default, per, total


def check_rule(r: Dict[str, str]) -> bool:
    """A rule must fit one app_settings value (255 chars) once stored as JSON."""
    return len(json.dumps(r, ensure_ascii=False, sort_keys=True)) <= 255


def save_appliance_rules(db: Session, rules: List[Dict[str, str]]) -> None:
    """Replace the whole list (the caller validated it); the next CI build applies it. Caller commits (with its audit row)."""
    db.query(AppSetting).filter(AppSetting.key.like(RULES_KEY + "%")).delete(synchronize_session=False)
    db.add_all(AppSetting(key=f"{RULES_KEY}{i:03d}", value=json.dumps(r, ensure_ascii=False, sort_keys=True)) for i, r in enumerate(rules))


def _vm_cis(db: Session, scope: Optional[set]):
    """Active VM CIs seen in the latest registry build (last_seen within 2 h of the newest): a deleted VM drops out at once."""
    base = db.query(Ci.id, Ci.name, Ci.attrs, Ci.first_seen, Ci.last_seen).filter(Ci.type == "vm", Ci.status == "active")
    newest = base.with_entities(func.max(Ci.last_seen)).scalar()
    if newest is None:
        return
    base = base.filter(Ci.last_seen >= newest - dt.timedelta(hours=2))
    if scope is None:
        yield from base
        return
    ids = list(scope)
    for i in range(0, len(ids), 900):                  # SQLite caps bound parameters
        yield from base.filter(Ci.id.in_(ids[i:i + 900]))


def _matrix(db: Session, scope: Optional[set], now: dt.datetime, sources: Dict[str, Dict[str, Any]], cols: List[str],
            days: Optional[int] = None):
    """Yield (ci row, attrs, {code: cell}) for every active, powered-on, non-template VM CI: the one definition of the matrix."""
    today = to_vn_date(now)                            # an exemption lasts through its Vietnam-time expiry date
    exempt = {(e.ci_id, e.agent): e for e in db.query(StdAgentExemption)
              if e.expires_on is None or e.expires_on >= today}
    oldest = db.query(func.min(Ci.first_seen)).filter(Ci.type == "vm").scalar()
    days = new_days(db) if days is None else days
    for ci in _vm_cis(db, scope):
        attrs = parse_attrs(ci.attrs)
        if not attrs.get("powerOn") or attrs.get("template"):
            continue
        new = is_new(ci.first_seen, oldest, now, days)
        yield ci, attrs, {c: cell_state(c, attrs, sources[c]["ok"], exempt.get((ci.id, "all")) or exempt.get((ci.id, c)), new, now,
                                             sources[c].get("reason", "Nguồn không đồng bộ được")) if c in cols
                          else {"state": "na", "weak": None, "detail": None} for c in (a["code"] for a in AGENTS)}


def sophos_missing(db: Session, now: Optional[dt.datetime] = None, sources: Optional[Dict[str, Dict[str, Any]]] = None,
                   days: Optional[int] = None) -> Optional[set]:
    """VM CI ids whose Sophos cell is `missing` (D14): the set rule P01 reports, the page KPI counts and the matrix shows.
    `sources` / `days` = values the caller already computed (`_sources`, `new_days`)."""
    now = now or utcnow()
    sources = sources or _sources(db, now)
    if not sources["sophos"]["configured"]:
        return set()
    if sources["sophos"].get("reason") == PENDING:       # not matched yet: every VM would read missing, so P01 pauses (None)
        return None
    return {ci.id for ci, _a, cells in _matrix(db, None, now, sources, ["sophos"], days) if cells["sophos"]["state"] == "missing"}


def build(db: Session, osc=None, now: Optional[dt.datetime] = None, sources: Optional[Dict[str, Dict[str, Any]]] = None,
          days: Optional[int] = None, scope: Any = False, reverse: bool = False) -> Dict[str, Any]:
    """`reverse` adds the agent → VM view (`unmatched` + the agents* counters): only the compliance page / PDF / Excel ask for it."""
    from ..correlation.service import scope_ci_ids
    from ..owners.models import System, SystemMember
    from ..vm_ip import attach
    now = now or utcnow()
    sources = sources or _sources(db, now)
    ci_scope = scope_ci_ids(db, osc) if scope is False else scope
    systems = dict(db.query(SystemMember.ci_id, System.name).join(System, System.id == SystemMember.system_id))
    cols = [a["code"] for a in AGENTS if sources[a["code"]]["configured"]]
    rows: List[Dict[str, Any]] = []
    for ci, attrs, cells in _matrix(db, ci_scope, now, sources, cols, days):
        live = [cells[c]["state"] for c in cols if cells[c]["state"] != "na"]
        rows.append({"ciId": ci.id, "name": ci.name, "vcenterKey": attrs.get("vcenterKey"), "cluster": attrs.get("cluster"),
                     "system": systems.get(ci.id), "os": attrs.get("os"), "cells": cells,
                     "okCount": sum(s in ("ok", "exempt") for s in live), "applicable": len(live),
                     "_gap": sum(s in ("stale", "missing") for s in live)})
    rows.sort(key=lambda r: (-r["_gap"], r["name"].lower()))
    for r in rows:
        del r["_gap"]
    attach(db, rows, vm_key="name")
    stats = [{**_stats(a, rows, sources[a["code"]]["configured"], sources[a["code"]]["ok"]), "sourceNote": sources[a["code"]].get("reason")}
             for a in AGENTS]
    unmatched, counts = _reverse(db, cols) if reverse and ci_scope is None else ([], {})      # an owner filter cannot place an agent in a system
    for st in stats:
        st.update(counts.get(st["code"], dict.fromkeys(COUNT_KEYS)))
    return {"agents": AGENTS, "stats": stats, "rows": rows, "unmatched": unmatched, **_overall(rows, cols, stats)}


def _reverse(db: Session, cols: List[str]):
    """Agent → VM view (D15) for the configured columns: (agents no VM was matched to, {code: COUNT_KEYS}).
    Organisation-wide: build() skips it under an owner filter, so `unmatched` is [] there. Workstations are counted, not listed;
    agents whose match is still NULL (the CI build has not run for them) count as pending. States are the builder's stored result."""
    from ..config import get_settings
    from ..correlation.models import NetIface
    from ..endpoint.models import EpEndpoint, EpVmMatch
    cfg = get_settings()
    keys = {"sophos": [c.key for c in cfg.endpoint()], "sdp": [c.key for c in cfg.itsm()]}
    std = cfg.std_agents()
    out: List[Dict[str, Any]] = []
    counts: Dict[str, Dict[str, int]] = {}

    def add(code: str, state: Optional[str]) -> bool:
        c = counts[code]
        c["agentsTotal"] += 1
        c["agentsMatched"] += state in ("matched", "pinned")
        c["agentsUnmatched"] += state in UNMATCHED
        c["agentsWorkstation"] += state == "workstation"
        c["agentsPending"] += state is None
        return state in UNMATCHED

    for code in cols:
        counts[code] = dict.fromkeys(COUNT_KEYS, 0)
        if code == "sophos":
            q = db.query(EpEndpoint, EpVmMatch.state, EpVmMatch.candidates).outerjoin(
                EpVmMatch, (EpVmMatch.source_key == EpEndpoint.source_key) & (EpVmMatch.endpoint_id == EpEndpoint.endpoint_id)
            ).filter(EpEndpoint.source_key.in_(keys["sophos"]))
            hit = [(e, st, cand) for e, st, cand in q if add(code, st)]
            ips: Dict[str, List[str]] = {}
            for ref, ip in db.query(NetIface.owner_ref, NetIface.ip).filter(
                    NetIface.source_kind == "sophos", NetIface.source_key.in_(keys["sophos"]), NetIface.ip.isnot(None),
                    NetIface.owner_ref.in_([e.endpoint_id for e, _s, _c in hit])):
                ips.setdefault(ref, []).append(ip)
            out += [{"agent": code, "source": e.source_key, "hostname": e.hostname, "ips": sorted(set(ips.get(e.endpoint_id, []))),
                     "os": e.os_name, "lastCheckin": e.last_seen_at.isoformat() if e.last_seen_at else None, "state": st,
                     "reason": UNMATCHED[st], "candidates": [c.get("name") for c in json.loads(cand or "[]") if c.get("name")]}
                    for e, st, cand in hit]
            continue
        kind = next(a["kind"] for a in AGENTS if a["code"] == code)
        wanted = keys["sdp"] if kind == "sdp" else [c.key for c in std if c.kind == kind]       # a removed source leaves rows behind
        for h in db.query(StdAgentHost).filter(StdAgentHost.kind == kind, StdAgentHost.source_key.in_(wanted)):
            if add(code, h.match_state):
                out.append({"agent": code, "source": h.source_key, "hostname": h.hostname or h.fqdn,
                            "ips": json.loads(h.ips_json or "[]"), "os": h.os,
                            "lastCheckin": h.last_checkin.isoformat() if h.last_checkin else None, "state": h.match_state,
                            "reason": UNMATCHED[h.match_state]})
    out.sort(key=lambda u: (u["agent"], (u["hostname"] or "").lower()))
    return out, counts


def _stats(agent: Dict[str, str], rows: List[Dict[str, Any]], configured: bool, source_ok: bool = True) -> Dict[str, Any]:
    code = agent["code"]
    n = {s: 0 for s in STATES}
    by_name = 0
    for r in rows:
        c = r["cells"][code]
        n[c["state"]] += 1
        by_name += bool(c["weak"] and c["state"] == "ok")
    den = n["ok"] + n["stale"] + n["missing"]
    # a down source turns its missing / stale cells into unknown, so the % of the cells left would read 100 for a wrong reason
    pct = round(n["ok"] * 100 / den, 1) if configured and source_ok and den else None
    return {"code": code, "label": agent["label"], "desc": agent["desc"], "configured": configured, "sourceOk": source_ok, **n, "den": den,
            "pct": pct, "level": level_of(pct), "weak": by_name}


def _lower1(t: str) -> str:
    return t[:1].lower() + t[1:]


def _overall(rows: List[Dict[str, Any]], cols: List[str], stats: List[Dict[str, Any]]) -> Dict[str, Any]:
    """VMs with at least one applicable cell in a column whose source is ok; `full` = every such cell ok / exempt. A VM whose only
    gaps are unknown cells is outside the denominator; one with a missing / stale cell is already "not full" whatever the unknown
    cells say. A column whose source cannot be read is left out of every number and named in the conclusion."""
    down = [s for s in stats if s["configured"] and not s["sourceOk"]]
    use = [c for c in cols if c not in {s["code"] for s in down}]
    live = {r["ciId"]: [r["cells"][c]["state"] for c in use if r["cells"][c]["state"] != "na"] for r in rows}
    scoped = [r for r in rows if r["applicable"]]
    sure = [r for r in scoped if live[r["ciId"]] and ("unknown" not in live[r["ciId"]] or any(s in ("stale", "missing") for s in live[r["ciId"]]))]
    full = sum(all(s in ("ok", "exempt") for s in live[r["ciId"]]) for r in sure)
    pct = round(full * 100 / len(sure), 1) if sure else None
    ranked = [s for s in stats if s["pct"] is not None]
    worst = min(ranked, key=lambda s: s["pct"]) if ranked else None
    if pct is None:
        text = "Chưa đủ dữ liệu để kết luận."
    else:
        text = f"{vn_num(pct, 1)}% VM có đủ {len(use)} agent tiêu chuẩn — {vn_num(len(sure) - full)} VM còn thiếu ít nhất một agent."
        if worst:
            parts = [f"{vn_num(worst['missing'])} VM thiếu"] + ([f"{vn_num(worst['stale'])} mất liên lạc"] if worst["stale"] else [])
            text += f" Thấp nhất: {worst['label']} {vn_num(worst['pct'], 1)}% ({', '.join(parts)})."
    if down:
        notes: Dict[str, List[str]] = {}
        for s in down:
            notes.setdefault(_lower1(s.get("sourceNote") or "nguồn không đồng bộ được"), []).append(s["label"])
        text += "".join(f" Chưa xác định {', '.join(labels)}: {note}." for note, labels in notes.items())
    return {"total": {"vms": len(scoped), "full": full, "den": len(sure), "pct": pct, "level": level_of(pct)},
            "worst": worst["code"] if worst else None, "conclusion": text}
