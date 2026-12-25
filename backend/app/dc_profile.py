"""Hồ sơ thiết bị 360° (DX-2): what one Data Center device carries (hosts, VMs with IP, systems / owners, backup), its Dell OME
hardware, open events / incidents and its Opex cost. Read-only, from the DB only (CI registry, rule 1): the same numbers as the
CI impact walk, one query per level, never the 300-item display cut of `impact.walk`."""
import datetime as dt
import json
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Set, Tuple

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from . import vm_ip
from .access import can, prune
from .cmdb import query as cq
from .cmdb.impact import reach
from .cmdb.models import Ci, CiLink
from .cmdb.registry import chunks
from .config import get_settings
from .dc_assets import _LIMITS, is_live, opex_links, serial_key
from .events.service import SOURCE_NAMES, _ci_names, open_on
from .features import get_features
from .models import DcAsset, User
from .owners.models import System, SystemMember
from .shared.identity import norm_serial
from .monitoring import devices as zdev
from .monitoring.models import ZbxDevice, ZbxHost, ZbxSourceState
from .shared.money import mul_minor
from .timeutil import to_iso_utc
from .spend.report import GROUP_LABELS
from .shared.levels import LEVEL_RANK
from .spend import capex
from .spend.execution import budgets
from .spend.models import BudgetPlan, BudgetPlanLine, CapexAsset, CapexProject, Contract, OpexAsset, QuoteRequest

MAX_VM_ROWS = 50
MAX_EVENTS = 20
MATCHED = ("server", "storage")                      # the groups the CI builder matches to a physical server / array


def _targets(db: Session, a: DcAsset) -> Dict[str, Any]:
    """CIs this device records (own + components); a component without any records follows its parent ("via": "parent").
    A disposed device carries nothing."""
    if a.removed:
        return {"dcIds": [], "items": [], "via": None, "hasDcCi": False}
    kids = db.query(DcAsset.asset_key).filter(DcAsset.parent_id == a.id, DcAsset.removed.is_(False)).all()
    keys = [a.asset_key] + [k for (k,) in kids]
    parent_key = db.query(DcAsset.asset_key).filter(DcAsset.id == a.parent_id).scalar() if a.parent_id else None

    def records(asset_keys: List[str]):
        dc = {i: k for i, k in db.query(Ci.id, Ci.source_key).filter(Ci.type == "dc_asset", Ci.source_key.in_(asset_keys))}
        to = [t for (t,) in db.query(CiLink.to_ci).filter(CiLink.relation == "records", CiLink.from_ci.in_(list(dc) or [-1]))]
        rows = db.query(Ci.id, Ci.type, Ci.name).filter(Ci.id.in_(to or [-1]), Ci.status == "active").order_by(Ci.type, Ci.name).all()
        return list(dc), [{"id": i, "type": t, "name": n} for i, t, n in rows]

    dc_ids, found = records(keys)
    via = "self"
    if not found and parent_key:
        dc_ids, found = records([parent_key])
        via = "parent"
    return {"dcIds": dc_ids, "items": found, "via": via if found else None, "hasDcCi": bool(dc_ids)}


def _reason(a: DcAsset, t: Dict[str, Any]) -> Optional[str]:
    if t["items"]:
        return None
    if a.removed:
        return "Thiết bị đã thanh lý, không còn gánh tải."
    if a.category not in MATCHED:
        return "Nhóm thiết bị này không ghép với máy chủ / mảng lưu trữ trong sổ CI."
    if not t["hasDcCi"]:
        return "Thiết bị chưa có trong sổ CI — sổ cập nhật sau lượt đồng bộ kế tiếp."
    return "Chưa ghép được thiết bị nguồn (serial khớp máy chủ vật lý / mảng lưu trữ) nên chưa biết máy gánh gì."


def _vm_rows(db: Session, cis: List[Any], protected: Optional[Set[int]]) -> List[Dict[str, Any]]:
    """VM dicts with host, system, backup flag (None = backup not tracked) and IP — one query per kind and chunk."""
    ids = [c.id for c in cis]
    host: Dict[int, str] = {}
    system: Dict[int, Dict[str, Any]] = {}
    for part in chunks(ids):
        host.update(db.query(CiLink.from_ci, Ci.name).join(Ci, Ci.id == CiLink.to_ci)
                    .filter(CiLink.relation == "hosted_on", CiLink.from_ci.in_(part)))
        for vm_id, s in db.query(SystemMember.ci_id, System).join(System, System.id == SystemMember.system_id).filter(SystemMember.ci_id.in_(part)):
            system[vm_id] = {"id": s.id, "code": s.code, "name": s.name, "criticality": s.criticality, "ownerEmail": s.owner_email}
    rows = []
    for c in cis:
        at = cq.parse_attrs(c.attrs)
        rows.append({"ciId": c.id, "name": c.name, "vcenterKey": at.get("vcenterKey") or "", "powerOn": bool(at.get("powerOn")),
                     "host": host.get(c.id), "system": system.get(c.id), "backup": (c.id in protected) if protected is not None else None})
    return vm_ip.attach(db, rows, vm_key="name")


def _money(db: Session, links: List[Dict[str, Any]], today: dt.date) -> Dict[str, Any]:
    ids = [o["id"] for o in links]
    serials: Dict[int, Set[str]] = defaultdict(set)
    for oid, sn in db.query(OpexAsset.opex_id, OpexAsset.serial).filter(OpexAsset.opex_id.in_(ids or [-1])):
        serials[oid].add(serial_key(sn))
    totals = {"hw_warranty": 0, "license": 0, "other": 0}
    items = []
    for o in links:
        days = max(365, (o["end"] - o["start"]).days + 1)          # a term under a year is not scaled up
        n = max(1, len(serials[o["id"]]))
        per_year = mul_minor(o["amountGross"], 365, days)
        share = mul_minor(per_year, 1, n)
        counted = is_live(o, today)
        if counted:
            totals[o["grp"] if o["grp"] in totals else "other"] += share
        items.append({"id": o["id"], "code": o["code"], "title": o["title"], "grp": o["grp"], "grpLabel": GROUP_LABELS.get(o["grp"], o["grp"]), "category": o["category"],
                      "vendor": o["vendor"], "contractRef": o["contractRef"],
                      "start": o["start"].isoformat(), "end": o["end"].isoformat(), "status": o["status"],
                      "amountGross": o["amountGross"], "devices": n, "perYear": per_year, "share": share, "counted": counted})
    items.sort(key=lambda x: (not x["counted"], x["start"], x["code"]))
    return {"items": items, "totals": totals, "total": sum(totals.values())}


def _events(db: Session, ids: Set[int], dropped: Set[int]) -> Dict[str, Any]:
    """Open incidents + the open events not already part of one of them; an incident on a VM the owner filter dropped is left out."""
    found = open_on(db, ids)
    order = lambda r: (LEVEL_RANK.get(r["level"], 9), r["openedAt"] or "")  # noqa: E731
    incs = sorted((r for r in found["incidents"] if r["ciId"] not in dropped), key=order)
    shown_inc = {r["id"] for r in incs}
    evs = sorted((r for r in found["events"] if r["incidentId"] not in shown_inc), key=order)
    shown = incs[:MAX_EVENTS] + evs[:MAX_EVENTS]
    names = _ci_names(db, [r["ciId"] for r in shown])
    for r in shown:
        r["ciName"] = (names.get(r["ciId"]) or {}).get("name")
        r["sourceLabel"] = SOURCE_NAMES.get(r["source"], r["source"])
    return {"incidents": incs[:MAX_EVENTS], "events": evs[:MAX_EVENTS], "incidentTotal": len(incs), "eventTotal": len(evs)}


def _lifecycle(db: Session, a: DcAsset, spend: bool) -> Dict[str, Any]:
    """DX-6: replacement chain through Capex + the plan line. Everyone gets the other devices and two flags; plan / Capex codes,
    statuses and money only with the Chi phí permission."""
    from . import dc_assets
    from .spend.budget_plan import STATUS_LABELS, plan_label
    ref = capex.replacements(db, [a.id]).get(a.id) or {"replacedBy": [], "replaces": []}
    latest = (db.query(BudgetPlan.fiscal_year.label("y"), func.max(BudgetPlan.version).label("v"))
              .group_by(BudgetPlan.fiscal_year).subquery())
    lines = (db.query(BudgetPlanLine, BudgetPlan).join(BudgetPlan, BudgetPlan.id == BudgetPlanLine.plan_id)
             .join(latest, (latest.c.y == BudgetPlan.fiscal_year) & (latest.c.v == BudgetPlan.version))
             .filter(BudgetPlanLine.source == "replace", BudgetPlanLine.included.is_(True), BudgetPlanLine.plan_assets.isnot(None)).all())
    ids, _skipped = dc_assets.plan_line_asset_ids(db, [l for l, _pl in lines])
    hit = [(l, pl, len(ids[l.id])) for l, pl in lines if a.id in ids.get(l.id, ())]
    pids = [pid for (pid,) in db.query(CapexAsset.project_id).filter(CapexAsset.asset_id == a.id).distinct()]
    out: Dict[str, Any] = {"replacedBy": ref["replacedBy"], "replaces": ref["replaces"], "inPlan": bool(hit), "hasCapex": bool(pids)}
    if not spend:
        return out
    out["plans"] = [{"code": plan_label(pl), "status": pl.status, "statusLabel": STATUS_LABELS.get(pl.status, pl.status), "title": l.title,
                     "amountGross": l.amount_gross, "deviceCount": n, "appliedCode": l.applied_code}
                    for l, pl, n in sorted(hit, key=lambda x: (-x[1].fiscal_year, x[1].version))]
    out["capex"] = []
    if not pids:
        return out
    gross = budgets(db, capex_ids=pids)
    replaced = dict(db.query(CapexAsset.project_id, func.count(CapexAsset.id)).filter(CapexAsset.project_id.in_(pids), CapexAsset.role == "replaced")
                    .group_by(CapexAsset.project_id))
    quotes = dict(db.query(QuoteRequest.capex_project_id, func.count(QuoteRequest.id)).filter(QuoteRequest.capex_project_id.in_(pids))
                  .group_by(QuoteRequest.capex_project_id))
    contracts = dict(db.query(Contract.capex_project_id, func.count(Contract.id)).filter(Contract.capex_project_id.in_(pids))
                     .group_by(Contract.capex_project_id))
    out["capex"] = [{"code": p.code, "name": p.name, "status": p.status, "statusLabel": capex.PROJECT_LABELS[p.status],
                     "amountGross": gross[("capex", p.id)], "deviceCount": replaced.get(p.id, 0),
                     "quoteCount": quotes.get(p.id, 0), "contractCount": contracts.get(p.id, 0)}
                    for p in db.query(CapexProject).filter(CapexProject.id.in_(pids)).order_by(CapexProject.code)]
    return out


MAX_COMPONENTS = 20


def _zabbix_devices(db: Session, assets: List[DcAsset]) -> Dict[int, Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]]:
    """device id → (attrs.zabbix of its dc_asset CI, the matching zbx_device rows), only devices with a match — one query
    per table however many devices are asked."""
    by_key = {a.asset_key: a.id for a in assets}
    ci = db.query(Ci.source_key, Ci.attrs).filter(Ci.type == "dc_asset", Ci.attrs.like('%"zabbix"%'))
    if len(by_key) == 1:
        ci = ci.filter(Ci.source_key.in_(by_key))
    found: Dict[int, List[Dict[str, Any]]] = {}
    for key, raw in ci:
        matches = [m for m in (cq.parse_attrs(raw).get("zabbix") or []) if isinstance(m, dict)] if key in by_key else []
        if matches:
            found[by_key[key]] = matches
    wanted = {(m["source"], m["hostid"]) for ms in found.values() for m in ms}
    if not wanted:
        return {}
    srcs, hosts = {k[0] for k in wanted}, {k[1] for k in wanted}
    names = {(h.source_key, h.hostid): h.host for h in db.query(ZbxHost).filter(ZbxHost.source_key.in_(srcs), ZbxHost.hostid.in_(hosts))}
    devs = {(r.source_key, r.hostid): {
        "source": r.source_key, "hostid": r.hostid, "host": names.get((r.source_key, r.hostid)), "vendor": r.vendor,
        "model": r.model, "firmware": r.firmware, "serials": json.loads(r.serials_json or "[]"), "level": r.level,
        "components": json.loads(r.components_json or "[]"), "ports": json.loads(r.ports_json or "{}"), "unknownN": r.unknown_n or 0,
        "measuredAt": r.measured_at} for r in db.query(ZbxDevice).filter(ZbxDevice.source_key.in_(srcs), ZbxDevice.hostid.in_(hosts))}
    out = {}
    for aid, matches in found.items():
        keys = dict.fromkeys((m["source"], m["hostid"]) for m in matches)
        out[aid] = (matches, [devs[k] for k in keys if k in devs])
    return out


def _proposals(a: DcAsset, matches, devs, now: dt.datetime) -> List[Dict[str, Any]]:
    """Nothing for a removed row or an old reading (C-25); values cut to the ledger column sizes."""
    if a.removed or any(not zdev.is_fresh(d["measuredAt"], now) for d in devs):
        return []
    out = zdev.proposals({"serial": a.serial, "model": a.model, "brand": a.brand}, matches, devs)
    return [{**p, "new": p["new"][:_LIMITS[p["field"]]]} for p in out]


def measured_proposals(db: Session, a: DcAsset, now: Optional[dt.datetime] = None) -> List[Dict[str, Any]]:
    """The ledger fields Zabbix numbers would change — also what apply-measured re-derives server-side."""
    matches, devs = _zabbix_devices(db, [a]).get(a.id, ([], []))
    return _proposals(a, matches, devs, now or dt.datetime.utcnow())


def measured(db: Session, user: User, a: DcAsset, now: Optional[dt.datetime] = None) -> Optional[Dict[str, Any]]:
    """Block "Thông số đo được (Zabbix)": None when no Zabbix device describes the row."""
    matches, devs = _zabbix_devices(db, [a]).get(a.id, ([], []))
    if not devs:
        return None
    now = now or dt.datetime.utcnow()
    srcs = {k: n for k, n in db.query(ZbxSourceState.source_key, ZbxSourceState.name).filter(ZbxSourceState.source_key.in_({d["source"] for d in devs}))}
    by = {(m["source"], m["hostid"]): m for m in matches}
    out = []
    for d in devs:
        m = by[(d["source"], d["hostid"])]
        at, stale = d["measuredAt"], not zdev.is_fresh(d["measuredAt"], now)
        comps = sorted(d["components"], key=lambda c: LEVEL_RANK.get(c.get("level"), 9))[:MAX_COMPONENTS]
        out.append({**{k: d[k] for k in ("source", "hostid", "host", "vendor", "model", "firmware", "serials", "ports", "unknownN")},
                    "sourceName": srcs.get(d["source"]) or d["source"], "member": m.get("member"), "matchedBy": m.get("matchedBy"),
                    "level": None if stale else d["level"], "stale": stale, "components": comps, "measuredAt": to_iso_utc(at)})
    return {"devices": sorted(out, key=lambda x: (x["source"], x["hostid"])),
            "proposals": _proposals(a, matches, devs, now), "canApply": can(user, "dcim", "edit")}


def profile(db: Session, user: User, asset_id: int, osc, today: dt.date) -> Dict[str, Any]:
    from .hardware.service import card_block
    from .services.entities import _spend_ok
    a = db.get(DcAsset, asset_id)
    if a is None:
        raise HTTPException(404, "Không tìm thấy thiết bị.")
    features = get_features(db)
    hidden = cq.hidden_types(db, user)
    t = _targets(db, a)
    root_ids = [x["id"] for x in t["items"]]
    reached, truncated = reach(db, root_ids, "down") if root_ids else ({}, False)
    cis = []
    for part in chunks(list(reached)):
        cis += db.query(Ci.id, Ci.type, Ci.name, Ci.attrs).filter(Ci.id.in_(part), Ci.status == "active", Ci.type.notin_(hidden)).all()

    resolved = osc.resolve(db) if osc is not None else None
    vm_cis = [c for c in cis if c.type == "vm"]
    dropped: Set[int] = set()
    if resolved is not None:
        dropped = {c.id for c in vm_cis if c.id not in resolved["ciIds"]}
        vm_cis = [c for c in vm_cis if c.id not in dropped]
    client_of: Dict[int, Set[int]] = defaultdict(set)     # VM → its backup clients ("protected_by"), one read for every VM
    for part in chunks([c.id for c in cis if c.type == "vm"]):
        for f, to in db.query(CiLink.from_ci, CiLink.to_ci).filter(CiLink.relation == "protected_by", CiLink.from_ci.in_(part)):
            client_of[f].add(to)
    backup_on = "backup_client" not in hidden and bool(get_settings().netbackups())
    vms = _vm_rows(db, vm_cis, set(client_of) if backup_on else None)

    if dropped:                                          # a dropped VM takes its backup client out of the events too
        gone = {to for v in dropped for to in client_of.get(v, ())}
        cis = [c for c in cis if c.id not in dropped and c.id not in gone]
    counts = Counter(c.type for c in cis)
    hosts = [{"ciId": c.id, "name": c.name, "vcenterKey": at.get("vcenterKey") or "", "cluster": at.get("cluster"), "weak": reached[c.id][1]}
             for c, at in ((c, cq.parse_attrs(c.attrs)) for c in sorted(cis, key=lambda c: c.name) if c.type == "hypervisor_host")]

    systems: Dict[int, Dict[str, Any]] = {}
    for v in vms:
        s = v["system"]
        if s:
            systems.setdefault(s["id"], {**s, "vms": 0})["vms"] += 1
    vms.sort(key=lambda v: (not v["powerOn"], v["name"].lower()))
    links = opex_links(db, [a.serial_key]).get(a.serial_key or "", [])
    spend = _spend_ok(user, features)
    tag = norm_serial(a.serial)
    if not can(user, "owners"):
        vms, systems = [{**v, "system": None} for v in vms], {}
    return prune(user, {
        "id": a.id, "deviceId": a.device_id, "category": a.category, "removed": bool(a.removed),
        "targets": t["items"], "via": t["via"], "reason": _reason(a, t), "truncated": truncated,
        "ownerScope": osc.describe(db) if resolved is not None else "", "hiddenVms": len(dropped),
        "counts": dict(counts), "hosts": hosts,
        "kpi": {"vms": len(vms), "vmsOn": sum(v["powerOn"] for v in vms), "systems": len(systems) if can(user, "owners") else None,
                "noBackupOn": sum(1 for v in vms if v["powerOn"] and v["backup"] is False) if backup_on else None},
        "backupTracked": backup_on,
        "systems": sorted(systems.values(), key=lambda s: (s["criticality"], s["code"])),
        "vmRows": vms[:MAX_VM_ROWS], "vmTotal": len(vms),
        "hardware": card_block(db, tag, today, spend, brief=True) if tag else None,
        "events": _events(db, set(t["dcIds"]) | set(root_ids) | {c.id for c in cis}, dropped),
        "opexCount": len(links), "money": _money(db, links, today) if spend else None,
        "lifecycle": _lifecycle(db, a, spend),
        "measured": measured(db, user, a),
    }, {"events": "incidents"})
