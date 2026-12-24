"""Standard-agent compliance (Bảo mật & tuân thủ → Agent tiêu chuẩn): one source of numbers for the page, Excel and PDF.
Rows = active, powered-on VM CIs of the registry; the agent ↔ VM match is done by cmdb/builder.py (attrs.agents / attrs.sophos
/ attrs.agentsUnknown), so this module only reads the registry, the exemption table and the source status."""
import datetime as dt
import json
from typing import Any, Dict, List, Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..cmdb.models import Ci
from ..cmdb.query import parse_attrs
from ..config import get_settings
from ..endpoint.models import EpEndpoint, EpVmMatch
from ..models import AppSetting, utcnow
from ..shared.text import vn_num
from ..shared.vm_scope import RULE_ACTIONS, RULE_MATCHES, agent_scope, default_hit, rule_hit
from ..timeutil import parse_iso_utc, to_iso_utc, to_vn_date
from . import source_keys
from .models import AGENT_CODES, StdAgentExemption, StdAgentHost, StdAgentSourceState

AGENTS = [{"code": "hsoc", "label": "HSOC", "desc": "Elastic Agent", "kind": "elastic"},
          {"code": "sophos", "label": "Sophos", "desc": "Sophos Central", "kind": "sophos"},
          {"code": "pmp", "label": "Patch Mgmt", "desc": "ManageEngine PMP", "kind": "pmp"},
          {"code": "sdp", "label": "SDP", "desc": "ManageEngine SDP", "kind": "sdp"}]
assert tuple(a["code"] for a in AGENTS) == AGENT_CODES
CODE_OF_KIND = {a["kind"]: a["code"] for a in AGENTS}
STALE_DAYS = {"hsoc": 7, "sophos": 7, "pmp": 7, "sdp": 14}      # no contact for longer = not ok (compared by date)
HEALTHY = ("online", "updating", "enrolling", "unknown")        # source states that need no note on the cell (unknown = PMP / Fleet gave none)
LOST = ("orphaned",)        # Fleet: agent gone from the host (audit_unenrolled_reason), Defend left behind → never ok
STATUS_NOTE = {"degraded": "Agent báo lỗi (degraded)", "error": "Agent báo lỗi (error)", "offline": "Offline lúc đồng bộ",
               "inactive": "Fleet báo không hoạt động", "unenrolling": "Đang gỡ khỏi Fleet", "orphaned": "Agent mồ côi (orphaned)"}
SDP_STALE = dt.timedelta(hours=18)                              # 3 × the 6-hour read of the SDP inventory
SRC_DOWN = "Nguồn không đồng bộ được"
UNMATCHED = {"ambiguous": "Trùng nhiều VM", "none": "Không thấy VM theo tên / IP / MAC"}      # listed agents with no VM assigned
COUNT_KEYS = ("agentsTotal", "agentsMatched", "agentsUnmatched", "agentsWorkstation", "agentsPending")   # total = the other four added up
COUNT_OF_STATE = {"matched": "agentsMatched", "pinned": "agentsMatched", "ambiguous": "agentsUnmatched", "none": "agentsUnmatched",
                  "workstation": "agentsWorkstation", None: "agentsPending"}          # match_state (None = CI build pending) → counter
STATES = ("ok", "stale", "missing", "exempt", "unknown", "na")
LEVELS = ((95, "ok"), (85, "warn"), (70, "bad"))                # % ok → level, below = crit (D13)


def level_of(pct: Optional[float]) -> Optional[str]:
    if pct is None:
        return None
    return next((lv for lo, lv in LEVELS if pct >= lo), "crit")


def _dt(v: Optional[str]) -> Optional[dt.datetime]:
    try:
        return parse_iso_utc(v) if v else None
    except ValueError:
        return None


def agent_sources(db: Session, now: dt.datetime, statuses=None) -> Dict[str, Dict[str, Any]]:
    """{code: {"configured": bool, "ok": bool}} from the real sync state (one source_status call, or the caller's `statuses`)."""
    from ..source_status import state_of, status_all
    keys = source_keys(get_settings())
    out = {a["code"]: {"configured": False, "ok": True} for a in AGENTS}
    for it in statuses if statuses is not None else status_all(db, now):
        code = CODE_OF_KIND.get(it["kind"])
        if code and code != "sdp" and it["family"] in ("std_agents", "endpoint"):
            out[code]["configured"] = True
            out[code]["ok"] = out[code]["ok"] and it["state"] == "ok"
    # SDP column = the workstation inventory read (StdAgentSourceState), not the ticket sync of the same source
    if keys.get("sdp"):
        st = {k: (a, e) for k, a, e in db.query(StdAgentSourceState.source_key, StdAgentSourceState.last_ok_at,
                                                StdAgentSourceState.last_error_at).filter(StdAgentSourceState.kind == "sdp",
                                                                                           StdAgentSourceState.source_key.in_(keys["sdp"]))}
        out["sdp"] = {"configured": True, "ok": all(k in st and state_of(*st[k], now, SDP_STALE) == "ok" for k in keys["sdp"])}
    _pending(db, out, keys)
    return out


PENDING = "Đang chờ ghép với VM (sổ CI dựng lại sau lần đồng bộ đầu)"


def _pending(db: Session, out: Dict[str, Dict[str, Any]], keys: Dict[str, List[str]]) -> None:
    """A column whose agents were synced but never matched yet (first sync, CI registry not rebuilt) reads "unknown", not "missing".
    Rows left behind by a removed source (key not in `keys`) must not hide the pending state of the current one."""
    rows = [(CODE_OF_KIND[kind], key, n, m, first) for kind, key, n, m, first in db.query(
        StdAgentHost.kind, StdAgentHost.source_key, func.count(), func.count(StdAgentHost.match_state), func.min(StdAgentHost.first_seen)
    ).group_by(StdAgentHost.kind, StdAgentHost.source_key) if key in keys.get(kind, ())]
    if keys.get("sophos"):
        rows += [("sophos", *r) for r in db.query(
            EpEndpoint.source_key, func.count(EpEndpoint.id), func.count(EpVmMatch.id), func.min(EpEndpoint.first_seen)
        ).select_from(EpEndpoint).outerjoin(
            EpVmMatch, (EpVmMatch.source_key == EpEndpoint.source_key) & (EpVmMatch.endpoint_id == EpEndpoint.endpoint_id)
        ).filter(EpEndpoint.source_key.in_(keys["sophos"])).group_by(EpEndpoint.source_key)]
    for code, key, n, m, first in rows:
        # a source that read agents but matched none; a real error stays an error, not "pending"
        if n and not m and out[code]["configured"] and out[code]["ok"]:
            out[code].setdefault("pendingKeys", []).append(key)
            out[code]["pendingSince"] = min(filter(None, (out[code].get("pendingSince"), first)), default=None)
    for o in out.values():
        if o.get("pendingKeys"):
            o.update(ok=False, reason=PENDING)


def new_days(db: Session) -> int:
    """A VM younger than this is not expected to carry agents yet: the `days` parameter of rule P01 (one value for the matrix and P01)."""
    from ..correlation import engine
    return engine.config(db)["P01"]["days"]


def is_new(first_seen: dt.datetime, oldest: Optional[dt.datetime], now: dt.datetime, days: int) -> bool:
    """New only once the registry is older than the VM: a fresh install would otherwise show every cell as N/A for a week."""
    return oldest is not None and first_seen > now - dt.timedelta(days=days) and first_seen > oldest + dt.timedelta(days=1)


def _cell(state: str, detail: Optional[Dict[str, Any]] = None, weak: bool = False) -> Dict[str, Any]:
    """`weak` = the match rests on the short host name only (medium confidence)."""
    return {"state": state, "weak": weak, "detail": detail}


def cell_state(code: str, attrs: Dict[str, Any], src_ok: bool, exempt: Optional[StdAgentExemption], new: bool,
               now: dt.datetime, src_reason: str) -> Dict[str, Any]:
    """Cell of one VM × agent (pure, no DB). Order: exempt > na > unknown > ok > stale > missing (PLAN D11)."""
    if exempt is not None and exempt.agent == "all":       # appliance: outside the denominator, unlike a per-agent exemption
        return _cell("na", {"reason": f"Appliance: {exempt.reason}"})
    if exempt is not None:
        return _cell("exempt", {"reason": exempt.reason, "by": exempt.created_by,
                                "expiresOn": exempt.expires_on.isoformat() if exempt.expires_on else None})
    if attrs.get("agentScope") or new:
        return _cell("na", {"reason": attrs.get("agentScope") or "VM mới tạo, chưa yêu cầu agent"})
    a = (attrs.get("agents") or {}).get(code)
    if a is None:
        if not src_ok or code in attrs.get("agentsUnknown", []):
            return _cell("unknown", {"reason": src_reason if not src_ok else "Ghép chưa rõ"})
        return _cell("missing")
    last, status = _dt(a.get("lastCheckin")), a.get("status")
    # only the last contact decides (by VN date): a live state such as Fleet degraded / offline or PMP live status is a note
    fresh = to_vn_date(last) >= to_vn_date(now - dt.timedelta(days=STALE_DAYS[code])) if last else code == "sdp"   # SDP without scan date: present
    ok = fresh and status not in LOST
    if not ok and not src_ok:           # only a cell that is not ok becomes unknown when its source is down
        return _cell("unknown", {"reason": src_reason})
    note = None if status in HEALTHY else STATUS_NOTE.get(status, "Trạng thái nguồn không rõ")
    return _cell("ok" if ok else "stale", {"source": a.get("source"), "lastCheckin": to_iso_utc(last), "matchedBy": a.get("matchedBy") or [],
                                           "note": note}, a.get("confidence") == "medium")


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
            out.append({"match": r["match"], "value": str(r["value"]), "reason": str(r.get("reason") or ""),
                        "action": r["action"] if r.get("action") in RULE_ACTIONS else "exclude"})
    return out


def rule_counts(db: Session, rules: List[Dict[str, str]]):
    """(VMs the built-in words match, [VMs each of `rules` matches], VMs counted) over the active, powered-on, non-template VM CIs: one pass,
    so an over-broad rule shows its reach before the next CI build applies it. An include rule counts only the VMs it would bring
    into scope (currently out of scope)."""
    default, per, total = 0, [0] * len(rules), 0
    excludes = [r for r in rules if r.get("action") != "include"]
    for ci in _vm_cis(db, None):
        attrs = parse_attrs(ci.attrs)
        if not attrs.get("powerOn") or attrs.get("template"):
            continue
        total += 1
        vm = {"vm": ci.name, "guestFullName": attrs.get("osText") or attrs.get("os")}
        default += default_hit(vm)
        for i, r in enumerate(rules):
            if rule_hit(vm, r) and (r.get("action") != "include" or agent_scope(vm, excludes) is not None):
                per[i] += 1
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
    recent = base.filter(Ci.last_seen >= newest - dt.timedelta(hours=2))
    if scope is None:
        yield from recent
        return
    ids = sorted(scope)
    for i in range(0, len(ids), 500):                  # batches keep the IN list small
        yield from recent.filter(Ci.id.in_(ids[i:i + 500]))


def matrix(db: Session, scope: Optional[set], now: dt.datetime, sources: Dict[str, Dict[str, Any]], cols: List[str]):
    """Yield (ci row, attrs, {code: cell}) for every active, powered-on, non-template VM CI: the one definition of the matrix."""
    today = to_vn_date(now)                            # an exemption lasts through its Vietnam-time expiry date
    exempt = {(e.ci_id, e.agent): e for e in db.query(StdAgentExemption).filter(
        or_(StdAgentExemption.expires_on.is_(None), StdAgentExemption.expires_on >= today))}
    oldest = db.query(func.min(Ci.first_seen)).filter(Ci.type == "vm").scalar()
    days = new_days(db)
    for ci in _vm_cis(db, scope):
        attrs = parse_attrs(ci.attrs)
        if not attrs.get("powerOn") or attrs.get("template"):
            continue
        new = is_new(ci.first_seen, oldest, now, days)
        yield ci, attrs, {c: cell_state(c, attrs, sources[c]["ok"], exempt.get((ci.id, "all")) or exempt.get((ci.id, c)), new, now,
                                        sources[c].get("reason", SRC_DOWN)) if c in cols else _cell("na")
                          for c in (a["code"] for a in AGENTS)}


def sophos_missing(db: Session, now: dt.datetime, sources: Dict[str, Dict[str, Any]]) -> Optional[set]:
    """VM CI ids whose Sophos cell is `missing` (D14): the set rule P01 reports, the page KPI counts and the matrix shows.
    `sources` = `agent_sources` of the caller's round."""
    if not sources["sophos"]["configured"]:
        return set()
    if sources["sophos"].get("reason") == PENDING:       # not matched yet: every VM would read missing, so P01 pauses (None)
        return None
    return {ci.id for ci, _a, cells in matrix(db, None, now, sources, ["sophos"]) if cells["sophos"]["state"] == "missing"}


def sophos_column(db: Session, now: dt.datetime, sources: Dict[str, Dict[str, Any]], scope: Optional[set] = None):
    """Only the Sophos column (D14), for the Endpoint page and the asset summary: (its `_stats` row, the `missing` VMs as
    [{ciId, name, vcenterKey}] by name). No IP / system join: the callers have those already."""
    rows = [{"ciId": ci.id, "name": ci.name, "vcenterKey": attrs.get("vcenterKey"), "cells": {"sophos": cells["sophos"]}}
            for ci, attrs, cells in matrix(db, scope, now, sources, ["sophos"])]
    sp = sources["sophos"]
    stat = _stats(next(a for a in AGENTS if a["code"] == "sophos"), rows, sp["configured"], sp["ok"])
    return stat, sorted((r for r in rows if r["cells"]["sophos"]["state"] == "missing"), key=lambda r: r["name"].lower())


INBOX_CODES = ("hsoc", "pmp", "sdp")        # Sophos has its own per-VM items (rule P01)
PENDING_HOURS = 6


def column_stats(db: Session, now: dt.datetime, sources: Optional[Dict[str, Dict[str, Any]]] = None):
    """(sources, {code: `_stats` row}) of the configured columns: one `matrix` pass, no system / IP join (Inbox)."""
    sources = sources or agent_sources(db, now)
    cols = [a["code"] for a in AGENTS if sources[a["code"]]["configured"]]
    rows = [{"cells": cells} for _ci, _attrs, cells in matrix(db, None, now, sources, cols)]
    return sources, {a["code"]: _stats(a, rows, True, sources[a["code"]]["ok"]) for a in AGENTS if a["code"] in cols}


def inbox_items(db: Session, now: Optional[dt.datetime] = None) -> List[Dict[str, Any]]:
    """Inbox nguồn "agents": a column of HSOC / PMP / SDP at warn / bad / crit, or one never matched to a VM for > 6 hours."""
    from ..inbox import _key, _num, item
    now = now or utcnow()
    sources = agent_sources(db, now)
    if not any(sources[c]["configured"] for c in INBOX_CODES + ("sophos",)):
        return []
    sources, stats = column_stats(db, now, sources)
    out = []
    for a in AGENTS:
        code, label = a["code"], a["label"]
        src = sources[code]
        if not src["configured"]:
            continue
        if src.get("reason") == PENDING:
            seen = src.get("pendingSince")
            if seen and seen < now - dt.timedelta(hours=PENDING_HOURS):
                out.append(item("agents", "bad", _key("agents", code, "pending"), f"{label}: chưa ghép agent với VM",
                                "Sổ CI chưa dựng lại sau lần đồng bộ agent. Kiểm tra job dựng sổ CI ở Cài đặt."
                                + (" Quy tắc P01 tạm dừng." if code == "sophos" else ""),
                                page="ops-conform", alert_key=_key("agents", code, "pending")))
            continue
        st = stats.get(code)
        if code in INBOX_CODES and src["ok"] and st and st["level"] in ("warn", "bad", "crit"):
            out.append(item("agents", st["level"], _key("agents", code, st["level"]),
                            f"{label}: {_num(st['pct'])} % VM đạt",
                            f"Thiếu {_num(st['missing'], 0)} · Mất liên lạc {_num(st['stale'], 0)} VM trên {_num(st['den'], 0)} VM cần agent",
                            page="ops-conform", alert_key=_key("agents", code)))
    return out


def build(db: Session, osc=None, now: Optional[dt.datetime] = None, sources: Optional[Dict[str, Dict[str, Any]]] = None,
          reverse: bool = False) -> Dict[str, Any]:
    """`reverse` adds the agent → VM view (`unmatched` + the agents* counters): only the compliance page / PDF / Excel ask for it."""
    from ..correlation.service import scope_ci_ids
    from ..owners.models import System, SystemMember
    from ..vm_ip import attach
    now = now or utcnow()
    sources = sources or agent_sources(db, now)
    ci_scope = scope_ci_ids(db, osc)
    systems = {ci_id: (name, owner_name, owner_email) for ci_id, name, owner_name, owner_email in db.query(
        SystemMember.ci_id, System.name, System.owner_name, System.owner_email).join(System, System.id == SystemMember.system_id)}
    cols = [a["code"] for a in AGENTS if sources[a["code"]]["configured"]]
    rows: List[Dict[str, Any]] = []
    for ci, attrs, cells in matrix(db, ci_scope, now, sources, cols):
        live = [cells[c]["state"] for c in cols if cells[c]["state"] != "na"]
        system, owner_name, owner_email = systems.get(ci.id, (None, None, None))
        rows.append({"ciId": ci.id, "name": ci.name, "vcenterKey": attrs.get("vcenterKey"), "cluster": attrs.get("cluster"),
                     "system": system, "ownerName": owner_name, "ownerEmail": owner_email, "os": attrs.get("os"), "cells": cells,
                     "okCount": sum(s in ("ok", "exempt") for s in live), "applicable": len(live)})
    rows.sort(key=lambda r: (-sum(c["state"] in ("stale", "missing") for c in r["cells"].values()), r["name"].lower()))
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
    from ..correlation.models import NetIface
    keys = source_keys(get_settings())
    counts = {code: dict.fromkeys(COUNT_KEYS, 0) for code in cols}

    def tally(code: str, state: Optional[str], n: int) -> None:
        c = counts[code]
        c["agentsTotal"] += n
        if state in COUNT_OF_STATE:
            c[COUNT_OF_STATE[state]] += n

    out: List[Dict[str, Any]] = []
    std = {a["kind"]: a["code"] for a in AGENTS if a["code"] in cols and a["code"] != "sophos"}        # rows of a removed source stay behind: filter by key
    for kind, key, state, n in db.query(StdAgentHost.kind, StdAgentHost.source_key, StdAgentHost.match_state, func.count()).group_by(
            StdAgentHost.kind, StdAgentHost.source_key, StdAgentHost.match_state):
        if kind in std and key in keys.get(kind, ()):
            tally(std[kind], state, n)
    for h in db.query(StdAgentHost).filter(StdAgentHost.match_state.in_(tuple(UNMATCHED))):
        if h.kind in std and h.source_key in keys.get(h.kind, ()):
            out.append({"agent": std[h.kind], "source": h.source_key, "hostname": h.hostname or h.fqdn,
                        "ips": json.loads(h.ips_json or "[]"), "os": h.os, "lastCheckin": to_iso_utc(h.last_checkin), "state": h.match_state,
                        "reason": UNMATCHED[h.match_state], "candidates": json.loads(h.match_candidates or "[]")})
    if "sophos" in cols:
        join = db.query(EpEndpoint, EpVmMatch.state, EpVmMatch.candidates).outerjoin(
            EpVmMatch, (EpVmMatch.source_key == EpEndpoint.source_key) & (EpVmMatch.endpoint_id == EpEndpoint.endpoint_id)
        ).filter(EpEndpoint.source_key.in_(keys.get("sophos", [])))
        for state, n in join.with_entities(EpVmMatch.state, func.count()).group_by(EpVmMatch.state):
            tally("sophos", state, n)
        hit = join.filter(EpVmMatch.state.in_(tuple(UNMATCHED))).all()
        ips: Dict[str, List[str]] = {}
        if hit:
            for ref, ip in db.query(NetIface.owner_ref, NetIface.ip).filter(
                    NetIface.source_kind == "sophos", NetIface.source_key.in_(keys["sophos"]), NetIface.ip.isnot(None)):
                ips.setdefault(ref, []).append(ip)
        out += [{"agent": "sophos", "source": e.source_key, "hostname": e.hostname, "ips": sorted(set(ips.get(e.endpoint_id, []))),
                 "os": e.os_name, "lastCheckin": to_iso_utc(e.last_seen_at), "state": st, "reason": UNMATCHED[st],
                 "candidates": [c.get("name") for c in json.loads(cand or "[]") if c.get("name")]} for e, st, cand in hit]
    out.sort(key=lambda u: (u["agent"], (u["hostname"] or "").lower()))
    return out, counts


def _stats(agent: Dict[str, str], rows: List[Dict[str, Any]], configured: bool, source_ok: bool) -> Dict[str, Any]:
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
        text = f"{vn_num(pct, 1)}\u00a0% VM có đủ {len(use)} agent tiêu chuẩn — {vn_num(len(sure) - full)} VM còn thiếu ít nhất một agent."
        if worst:
            parts = [f"{vn_num(worst['missing'])} VM thiếu"] + ([f"{vn_num(worst['stale'])} mất liên lạc"] if worst["stale"] else [])
            text += f" Thấp nhất: {worst['label']} {vn_num(worst['pct'], 1)}\u00a0% ({', '.join(parts)})."
    if down:
        notes: Dict[str, List[str]] = {}
        for s in down:
            notes.setdefault(_lower1(s.get("sourceNote") or SRC_DOWN), []).append(s["label"])
        text += "".join(f" Chưa xác định {', '.join(labels)}: {note}." for note, labels in notes.items())
    return {"total": {"vms": len(scoped), "full": full, "den": len(sure), "pct": pct, "level": level_of(pct)},
            "worst": worst["code"] if worst else None, "conclusion": text}
