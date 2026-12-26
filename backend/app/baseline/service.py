"""Configuration baseline — storage, settings and the one report every consumer reads (page, Excel, PDF, Inbox, cards)."""
import datetime as dt
import json
from collections import Counter, defaultdict
from typing import Any, Dict, Iterable, List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session

from . import rules as R
from ..models import AppSetting
from ..timeutil import parse_iso_utc, to_iso_utc
from .models import CfgException, CfgFactState, CfgRule

SPBM_KEEP_HOURS = 48      # an SPBM read error keeps the previous policy facts this long (D-R4-8)
CLUSTER_KEEP_HOURS = 48   # same for a cluster whose configuration could not be read this time
FRESH_HOURS = 24          # older facts say nothing about where a VM may go today
POLICY_KEYS = ("policyCompliance", "storagePolicies", "policyCheckedAt", "policyReadAt")
SCOPE_LABELS = {"host": "Host ESXi", "cluster": "Cluster", "vm": "VM"}


def store(db: Session, vcenter_key: str, extras: Dict[str, Any], now: Optional[dt.datetime] = None) -> int:
    """Replace the facts of one vCenter. extras["config"] None = could not read (keep the previous facts); missing = a source
    without a baseline (Proxmox / Nutanix): its facts are cleared. Caller commits."""
    if "config" in (extras or {}) and extras["config"] is None:
        return 0
    cfg = (extras or {}).get("config") or {}
    now = now or dt.datetime.utcnow()
    sp = cfg.get("spbm")
    _store_spbm(db, vcenter_key, sp)
    q = db.query(CfgFactState).filter(CfgFactState.vcenter_key == vcenter_key)
    old = _old_policy_facts(q, now) if sp and sp.get("status") == "error" else {}     # noPermission: the old result is not coming back
    seen = Counter(v["vm"] for v in cfg.get("vms") or [])
    for v in cfg.get("vms") or []:     # by name: skip names that are not unique (the old rows carry no moid)
        if v["vm"] in old and seen[v["vm"]] == 1 and "policyCompliance" not in v["facts"]:
            v["facts"] = {**v["facts"], **old[v["vm"]]}
    ages = _carry_clusters(q, cfg.get("clusters") or [], now)
    q.delete(synchronize_session=False)
    rows = ([{"scope": "host", "entity": h["host"], "cluster": h.get("cluster"), "facts": h["facts"]} for h in cfg.get("hosts") or []]
            + [{"scope": "cluster", "entity": c["cluster"], "cluster": c["cluster"], "facts": c["facts"]} for c in cfg.get("clusters") or []]
            + [{"scope": "vm", "entity": v["vm"], "cluster": v.get("cluster"), "facts": v["facts"]} for v in cfg.get("vms") or []])
    db.bulk_insert_mappings(CfgFactState, [{"vcenter_key": vcenter_key, "scope": r["scope"], "entity": str(r["entity"])[:255],
                                            "cluster": (r["cluster"] or None) and str(r["cluster"])[:255],
                                            "facts": json.dumps(r["facts"], ensure_ascii=False),
                                            "captured_at": ages.get(r["entity"], now) if r["scope"] == "cluster" else now} for r in rows])
    return len(rows)


def _carry_clusters(q, clusters: List[Dict[str, Any]], now: dt.datetime) -> Dict[str, dt.datetime]:
    """What the new facts of a cluster take from the previous ones: all of them when its configuration was not readable (with their age:
    {cluster: captured_at}), and per DRS rule the time its violation was first seen, or its last verdict while a host is out."""
    ages = {}
    old = {f.entity: (json.loads(f.facts or "{}"), f.captured_at) for f in q.filter(CfgFactState.scope == "cluster")}
    for c in clusters:
        was, at = old.get(c["cluster"], ({}, now))
        if not c["facts"] and now - at <= dt.timedelta(hours=CLUSTER_KEEP_HOURS):
            c["facts"], ages[c["cluster"]] = was, at
            continue
        before = {r["key"]: r for r in was.get("rules") or []}
        for r in c["facts"].get("rules") or []:
            prev = before.get(r["key"]) or {}
            if r.get("broken"):
                r["since"] = (prev.get("since") if prev.get("broken") else None) or r.get("since") or to_iso_utc(now)      # the demo brings its own
            elif "broken" in r and r["broken"] is None:
                r.update({k: prev[k] for k in ("broken", "since", "where", "crowded") if k in prev})
    return ages


def _store_spbm(db: Session, vcenter_key: str, sp: Optional[Dict[str, Any]]) -> None:
    key = f"spbm.{vcenter_key}"[:64]
    if not sp:                     # no baseline, or a platform without SPBM (Proxmox / Nutanix)
        row = db.get(AppSetting, key)
        if row:
            db.delete(row)
        return
    db.merge(AppSetting(key=key, value=json.dumps({"s": sp.get("status") or "error", "c": sp.get("cut") or 0}, separators=(",", ":"))))


def _old_policy_facts(q, now: dt.datetime) -> Dict[str, Dict[str, Any]]:
    """{VM name: policy facts} of the previous read, only those read within SPBM_KEEP_HOURS."""
    out = {}
    for f in q.filter(CfgFactState.scope == "vm", CfgFactState.facts.like('%"policyCompliance"%')):
        facts = json.loads(f.facts or "{}")
        try:
            read = parse_iso_utc(facts.get("policyReadAt"))
        except (ValueError, TypeError, AttributeError):
            continue
        if read and now - read <= dt.timedelta(hours=SPBM_KEEP_HOURS):
            out[f.entity] = None if f.entity in out else {k: facts[k] for k in POLICY_KEYS if k in facts}
    return {k: v for k, v in out.items() if v}


def spbm_note(spbm: List[Dict[str, Any]]) -> str:
    """One line for the page, the PDF and the Excel when the storage policy rule did not see every VMware vCenter."""
    parts = []
    for v in spbm:
        if v["status"] == "noPermission":
            parts.append(f"{v['name']} chưa cấp quyền View VM storage policies")
        elif v["status"] != "ok":
            parts.append(f"{v['name']} đọc lỗi lượt gần nhất (giữ kết quả cũ ≤ {SPBM_KEEP_HOURS} giờ)")
        elif v.get("cut"):
            parts.append(f"{v['name']} còn {v['cut']} VM chưa đọc được tên policy")
    return f"Storage policy: {'; '.join(parts)}." if parts else ""


def rules(db: Session) -> List[Dict[str, Any]]:
    return R.effective({o.rule: {"enabled": o.enabled, "level": o.level, "param": o.param} for o in db.query(CfgRule)})


def exceptions(db: Session) -> List[Dict[str, Any]]:
    return [{"id": e.id, "rule": e.rule, "scope": e.scope, "vcenterKey": e.vcenter_key or "", "entity": e.entity, "reason": e.reason,
             "until": e.until, "createdBy": e.created_by} for e in db.query(CfgException).order_by(CfgException.until)]


def report(db: Session, today: Optional[dt.date] = None) -> Dict[str, Any]:
    """Findings, accepted deviations, rule list with counts — the same dict for the page, the Excel / PDF and Inbox."""
    from .. import vm_ip
    from ..spend.fiscal import today_vn
    today = today or today_vn()
    facts = fact_rows(db.query(CfgFactState))
    rl = rules(db)
    exc = exceptions(db)
    res = R.evaluate(facts, rl, exc, today)
    per = defaultdict(lambda: {"findings": 0, "excepted": 0})
    for f in res["findings"]:
        per[f["rule"]]["findings"] += 1
    for f in res["excepted"]:
        per[f["rule"]]["excepted"] += 1
    for r in rl:
        r.update({"checked": res["checked"].get(r["rule"], 0), **per[r["rule"]], "scopeLabel": SCOPE_LABELS[r["scope"]]})
    is_vm = lambda r: r["scope"] == "vm"  # noqa: E731
    vm_ip.attach(db, res["findings"], vm_key="entity", only=is_vm)
    vm_ip.attach(db, res["excepted"], vm_key="entity", only=is_vm)
    captured = db.query(func.max(CfgFactState.captured_at)).scalar()
    from ..config import get_settings
    names = {c.key: c.name for c in get_settings().vcenters()}      # a removed source leaves its key behind: skip it
    spbm = [{"vcenterKey": a.key[5:], "name": names[a.key[5:]], "status": v.get("s"), "cut": v.get("c", 0)}
            for a in db.query(AppSetting).filter(AppSetting.key.like("spbm.%")).order_by(AppSetting.key) if a.key[5:] in names
            for v in [json.loads(a.value)]]
    return {"rules": rl, "spbm": spbm, "spbmNote": spbm_note(spbm), "findings": res["findings"], "excepted": res["excepted"],
            "exceptions": [{**e, "until": e["until"].isoformat()} for e in exc],
            "summary": {"findings": len(res["findings"]), "excepted": len(res["excepted"]),
                        "byLevel": {lv: sum(1 for f in res["findings"] if f["level"] == lv) for lv in ("crit", "bad", "warn")},
                        "hosts": sum(1 for f in facts if f["scope"] == "host"), "vms": sum(1 for f in facts if f["scope"] == "vm"),
                        "capturedAt": captured.isoformat() + "Z" if captured else None}}


def fact_rows(q) -> List[Dict[str, Any]]:
    return [{"vcenterKey": f.vcenter_key, "scope": f.scope, "entity": f.entity, "cluster": f.cluster, "facts": json.loads(f.facts or "{}")}
            for f in q]


def by_name(db: Session, vcenter_keys: Iterable[str], scopes: Tuple[str, ...], names: Optional[List[str]] = None,
            newer_than: Optional[dt.datetime] = None) -> Dict[Tuple[str, str, str], Dict[str, Any]]:
    """(vCenter, scope, name) → facts, in one query. Objects of one name in a vCenter cannot be told apart: none of them is there."""
    q = db.query(CfgFactState.vcenter_key, CfgFactState.scope, CfgFactState.entity, CfgFactState.facts).filter(
        CfgFactState.vcenter_key.in_(list(vcenter_keys)), CfgFactState.scope.in_(scopes))
    if names is not None:
        q = q.filter(CfgFactState.entity.in_(names))
    if newer_than is not None:
        q = q.filter(CfgFactState.captured_at >= newer_than)
    rows = q.all()
    seen = Counter((vc, scope, name) for vc, scope, name, _ in rows)
    return {(vc, scope, name): json.loads(facts or "{}") for vc, scope, name, facts in rows if seen[(vc, scope, name)] == 1}


def placement(db: Session, vcenter_keys: Iterable[str], now: dt.datetime, names: Optional[List[str]] = None) -> Dict[Tuple[str, str, str], Dict[str, Any]]:
    """Facts of clusters and VMs that decide where a VM may run (prechange/calc.stuck_vms); old ones left out: "not checked"."""
    return by_name(db, vcenter_keys, ("cluster", "vm"), names, newer_than=now - dt.timedelta(hours=FRESH_HOURS))


def for_entity(db: Session, scope: str, name: str, vcenter_key: str) -> List[Dict[str, Any]]:
    """Deviations (and accepted ones) of one host / VM for its card — reads only that object's facts; a host also gets its
    cluster's rows (HA / DRS / build drift)."""
    from ..spend.fiscal import today_vn
    q = db.query(CfgFactState).filter(CfgFactState.vcenter_key == (vcenter_key or ""))
    own = fact_rows(q.filter(CfgFactState.scope == scope, CfgFactState.entity == name))
    if not own:
        return []
    cluster = own[0]["cluster"]
    if scope == "host" and cluster:
        own = fact_rows(q.filter(CfgFactState.cluster == cluster, CfgFactState.scope.in_(("host", "cluster"))))
    res = R.evaluate(own, rules(db), exceptions(db), today_vn())
    keep = lambda f: (f["scope"] == scope and f["entity"] == name) or (scope == "host" and f["scope"] == "cluster")  # noqa: E731
    return [f for f in res["findings"] if keep(f)] + [f for f in res["excepted"] if keep(f)]


def vm_facts(db: Session, vcenter_key: str, name: str) -> Dict[str, Any]:
    """Facts of one VM; {} when not read or when two VMs of that vCenter share the name."""
    return by_name(db, [vcenter_key], ("vm",), [name]).get((vcenter_key, "vm", name), {})


def save_rule(db: Session, rule: str, data: Dict[str, Any], user: str) -> None:
    if rule not in R.RULES:
        raise ValueError("Quy tắc không tồn tại.")
    level = data.get("level") or R.RULES[rule][2]
    if level not in ("warn", "bad", "crit"):
        raise ValueError("Mức không hợp lệ.")
    param = data.get("param")
    if R.RULES[rule][4]:
        try:
            param = str(int(param)) if param not in (None, "") else None
        except (TypeError, ValueError):
            raise ValueError(f"{R.RULES[rule][4]} phải là số nguyên.") from None
        if param is not None and not 1 <= int(param) <= 99:
            raise ValueError(f"{R.RULES[rule][4]} từ 1 đến 99.")
    else:
        param = None
    o = db.query(CfgRule).filter(CfgRule.rule == rule).first() or CfgRule(rule=rule)
    o.enabled, o.level, o.param, o.updated_by, o.updated_at = bool(data.get("enabled", True)), level, param, user, dt.datetime.utcnow()
    db.add(o)


def add_exception(db: Session, data: Dict[str, Any], user: str, today: dt.date) -> CfgException:
    rule, scope = data.get("rule"), data.get("scope")
    if rule not in R.RULES:
        raise ValueError("Quy tắc không tồn tại.")
    if scope not in ("host", "cluster", "vm") or (scope != "cluster" and scope != R.RULES[rule][0]):
        raise ValueError("Phạm vi không hợp lệ cho quy tắc này (đối tượng của quy tắc, hoặc cả cluster).")
    entity, reason = str(data.get("entity") or "").strip()[:255], str(data.get("reason") or "").strip()[:500]
    if not entity or not reason:
        raise ValueError("Cần đối tượng và lý do.")
    try:
        until = dt.date.fromisoformat(str(data.get("until") or ""))
    except ValueError:
        raise ValueError("Ngày hết hạn ngoại lệ không hợp lệ (yyyy-mm-dd).") from None
    if not today < until <= today + dt.timedelta(days=366):
        raise ValueError("Ngoại lệ có hạn từ ngày mai tới tối đa 1 năm.")
    e = CfgException(rule=rule, scope=scope, vcenter_key=str(data.get("vcenterKey") or "")[:64], entity=entity, reason=reason,
                     until=until, created_by=user)
    db.add(e)
    return e
