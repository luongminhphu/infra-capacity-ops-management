"""Leader step "xcheck": serial index + IP history, then the reconciliation rules → xcheck_finding (set-based diff).
Settings (Cài đặt → Đối soát & mô phỏng, khối "Quy tắc đối soát"): one app_settings row per rule, key "xcheck.rule.<mã>"."""
import datetime as dt
import json
import logging
from collections import defaultdict
from typing import Any, Dict, Optional, Set

from sqlalchemy.orm import Session

from .. import metrics
from ..collectors.retention import delete_chunked
from ..config import get_settings
from ..models import AppSetting
from ..shared.identity import short_name
from ..shared.errors import FieldError
from . import index, rules
from .models import IpBinding, SerialIndex, XcheckFinding

logger = logging.getLogger(__name__)

SETTINGS_PREFIX = "xcheck.rule."     # one app_settings row per rule: {"on": bool, "<param>": int} (value ≤ 255 chars)


def _param(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 3650


def config(db: Session) -> Dict[str, Dict[str, Any]]:
    """rule → {on, <params>}; defaults from rules.RULES, overridden by the saved rows."""
    saved = {}
    for row in db.query(AppSetting).filter(AppSetting.key.like(SETTINGS_PREFIX + "%")):
        try:
            v = json.loads(row.value)
        except ValueError:
            continue
        if isinstance(v, dict):
            saved[row.key[len(SETTINGS_PREFIX):]] = v
    out = {}
    for rid, r in rules.RULES.items():
        s = saved.get(rid, {})
        out[rid] = {"on": s.get("on", r.on) is not False, **{k: s[k] if _param(s.get(k)) else d for k, d in r.params.items()}}
    return out


def save_config(db: Session, body: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Unknown rules are ignored. A value out of range refuses the whole save (nothing is written)."""
    cur = config(db)
    changed = []
    for rid, v in (body or {}).items():
        if rid not in cur or not isinstance(v, dict):
            continue
        if "on" in v:
            cur[rid]["on"] = bool(v["on"])
        for k in rules.RULES[rid].params:
            if k not in v:
                continue
            top = 100 if k == "pct" else 3650
            if not (_param(v[k]) and v[k] <= top):
                raise FieldError(f"Quy tắc {rid}: nhập số nguyên từ 1 đến {top}.", f"rules.{rid}.{k}")
            cur[rid][k] = v[k]
        changed.append(rid)
    for rid in changed:
        key = SETTINGS_PREFIX + rid
        row = db.get(AppSetting, key) or AppSetting(key=key)
        row.value = json.dumps(cur[rid], sort_keys=True)
        db.add(row)
    db.commit()
    return cur


# ---------------------------------------------------------------- inputs of the rules
def prepare(db: Session, c: index.Ctx) -> None:
    from ..hardware import warranty
    from ..owners.models import System, SystemMember
    from ..std_agents import compliance
    running: Dict[str, dt.datetime] = {}
    comps: Dict[str, list] = defaultdict(list)
    for sk, typ, ref, scope, ci, first, last in db.query(SerialIndex.serial_key, SerialIndex.ref_type, SerialIndex.ref_id,
                                                         SerialIndex.scope, SerialIndex.ci_id, SerialIndex.first_seen,
                                                         SerialIndex.last_seen):
        c.db_first[(sk, typ, ref)] = first
        if typ in rules.RUNNING:
            running[sk] = max(running.get(sk, last), last)
        if scope == "component":
            comps[sk].append((ci, first))
    c.db_running_last, c.db_components = running, dict(comps)
    tags = {d.service_tag for d in c.ome if d.service_tag}
    if tags:
        c.dell = warranty.dell_coverage(db, tags)
        c.critical = warranty.critical_systems(db, tags)
        c.hw_status = {d.service_tag: d.status for d in c.ome if d.service_tag}
        if c.fam_ok.get("hardware"):
            c.warranty = warranty.reconcile(db, c.now.date(), c.dell, c.critical)
    for ci, code, name, crit, owner in (db.query(SystemMember.ci_id, System.code, System.name, System.criticality, System.owner_email)
                                        .join(System, System.id == SystemMember.system_id)):
        c.systems[ci] = {"code": code, "name": name, "criticality": crit, "hasOwner": bool(owner)}
    if c.configured.get("endpoint"):
        try:                                      # a failure here pauses P01 (None) instead of aborting every other rule
            c.sophos_missing = compliance.sophos_missing(db, c.now, compliance.agent_sources(db, c.now, c.statuses))
        except Exception:
            logger.warning("sophos_missing failed; P01 paused", exc_info=True)
            c.sophos_missing = None
    for v in c.vms:
        ci = c.uuid_ci.get(str(v.get("instanceUuid") or "").lower())
        if ci and v.get("guestHostname"):
            c.guest_names.setdefault(ci, set()).add(short_name(v["guestHostname"]))


def blocked_sources(statuses, needs) -> list:
    """Sources (source_status.status_all rows) that are configured, not ok, and in a family a rule needs — why it pauses."""
    return [s for s in statuses if s["family"] in needs and s["state"] != "ok"]


def evaluate(c: index.Ctx, cfg: Dict[str, Dict[str, Any]]):
    """(findings by code, rules paused this round, rules switched off). Pure on the Ctx."""
    found: Dict[str, rules.Finding] = {}
    paused: Set[str] = set()
    off = {rid for rid, s in cfg.items() if not s.get("on")}
    for rid, r in rules.RULES.items():
        if rid in off:
            continue
        if not all(c.fam_ok.get(f, not c.configured.get(f)) for f in r.needs):
            paused.add(rid)
            continue
        try:
            got = r.fn(c, cfg.get(rid) or {})
        except Exception:  # noqa: BLE001 — one broken rule must not stop the others; it keeps its findings
            logger.exception("Correlation rule %s failed", rid)
            got = None
        if got is None:
            paused.add(rid)
            continue
        for f in got:
            found.setdefault(f.code, f)
    return found, paused, off


def store(db: Session, found: Dict[str, rules.Finding], paused: Set[str], now: dt.datetime, held=()) -> Dict[str, int]:
    """Set-based diff. Loads only the live rows (+ resolved ones found again); a row still true is written only when it changed
    or its last_seen is older than index.TOUCH_MINUTES."""
    have = {f.code: f for f in db.query(XcheckFinding).filter(
        (XcheckFinding.state != "resolved") | (XcheckFinding.code.in_(list(found) or [""])))}
    touch = now - dt.timedelta(minutes=index.TOUCH_MINUTES)
    n = {"new": 0, "reopened": 0, "resolved": 0}
    for code, f in found.items():
        row = have.get(code)
        detail = json.dumps(f.detail, ensure_ascii=False, default=str)
        if row is None:
            db.add(XcheckFinding(code=code, rule=f.rule, subject_kind=f.subject_kind, subject=f.subject[:255], ci_id=f.ci_id,
                                 level=f.level, title=f.title[:300], detail=detail, role_hint=rules.RULES[f.rule].role,
                                 state="open", first_seen=now, last_seen=now))
            n["new"] += 1
            continue
        if (row.level, row.title, row.detail, row.ci_id) != (f.level, f.title[:300], detail, f.ci_id) or row.last_seen < touch:
            row.last_seen, row.level, row.title, row.detail, row.ci_id = now, f.level, f.title[:300], detail, f.ci_id
        if row.state == "resolved" or (row.state == "ignored" and row.ignored_until and row.ignored_until < now):
            row.state, row.resolved_at = "open", None
            n["reopened"] += 1
    for code, row in have.items():
        if code in found or row.state == "resolved" or row.rule in paused or (row.rule, row.subject.rsplit("|", 1)[0]) in held:
            continue
        row.state, row.resolved_at = "resolved", now           # condition gone (or rule switched off)
        n["resolved"] += 1
    db.commit()
    n["open"] = db.query(XcheckFinding).filter(XcheckFinding.state == "open").count()
    return n


def run(db: Session, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    from ..owners import spof
    ctx, counts = index.build(db, now)
    cfg = config(db)
    prepare(db, ctx)
    on = {rid for rid, s in cfg.items() if s["on"]}
    if on & {"X09", "X10", "X12", "X13", "X14"}:
        index.load_host_state(db, ctx)
    if on & {"X09", "X10"}:
        index.load_paths(db, ctx)
    if on & {"X12", "X13"}:
        index.load_vnet(db, ctx)
    found, paused, off = evaluate(ctx, cfg)
    counts.update(store(db, found, paused, ctx.now, ctx.held))
    counts["paused"] = sorted(paused)
    spof.save_paused(db, paused | off, ctx.now)
    metrics.record(db, "correlation", [("build", "seconds", (counts.get("ms") or 0) / 1000),
                                       ("build", "serials", counts.get("serials")), ("findings", "open", counts["open"])], at=ctx.now)
    db.commit()
    return counts


def purge(db: Session, now: Optional[dt.datetime] = None) -> int:
    """Ended IP bindings and resolved findings older than their retention (13 months by default, decision 14.3 of
    ico-correlation.md), serial rows unseen for CMDB_RETIRE_DAYS. Chunked."""
    from .. import retention_policy as rp
    now = now or dt.datetime.utcnow()
    cutoff = rp.cutoff_of(db, "correlation", now)
    n = delete_chunked(db, IpBinding, IpBinding.ended_at < cutoff)
    n += delete_chunked(db, XcheckFinding, (XcheckFinding.state == "resolved") & (XcheckFinding.resolved_at < cutoff))
    n += delete_chunked(db, SerialIndex, SerialIndex.last_seen < now - dt.timedelta(days=max(1, get_settings().cmdb_retire_days)))
    return n
