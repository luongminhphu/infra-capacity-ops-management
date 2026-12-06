"""Showback — prices per fiscal year, VM inputs from the latest sync, and the one report every consumer reads (page, system card,
Owner portal, PDF / Excel, review savings G3b)."""
import datetime as dt
from typing import Any, Dict, Iterable, List, Optional

from sqlalchemy.orm import Session

from . import calc
from .models import ITEMS, UnitPrice

ITEM_LABELS = {"vcpu": "vCPU", "ram_gb": "GB RAM", "disk_gb": "GB disk", "backup_gb": "GB backup (front-end)", "win_vm": "VM Windows (license)"}
WEIGHTS = {"vcpu": 0.5, "ram_gb": 0.35, "disk_gb": 0.15}       # share of the infrastructure cost per resource (suggestion only)
INFRA_GROUPS = ("hw_warranty", "license", "dc_maintenance")     # Opex category groups counted as infrastructure
DEPRECIATION_MONTHS = 60


def fiscal_year(db: Session, day: Optional[dt.date] = None) -> int:
    from ..spend import fiscal, settings as spend_settings
    return fiscal.fiscal_year(day or fiscal.today_vn(), spend_settings.load(db).fiscal_start_month)


def prices(db: Session, year: int) -> Dict[str, Any]:
    """Prices of `year`; vCPU / RAM / disk fall back to REVIEW_UNIT_COST_* (G3b) when the table has none for the year."""
    from ..config import get_settings
    s = get_settings()
    out: Dict[str, Any] = {"vcpu": s.review_unit_cost_vcpu, "ram_gb": s.review_unit_cost_ram_gb, "disk_gb": {"": s.review_unit_cost_disk_gb},
                           "backup_gb": 0, "win_vm": 0, "saved": []}      # saved: keys stored for `year` (the rest are defaults)
    for p in db.query(UnitPrice).filter(UnitPrice.fiscal_year == year):
        out["saved"].append(f"disk_gb|{p.tier}" if p.item == "disk_gb" else p.item)
        if p.item == "disk_gb":
            out["disk_gb"][p.tier] = int(p.amount)
        else:
            out[p.item] = int(p.amount)
    return out


def save_prices(db: Session, year: int, data: Dict[str, Any], user: str) -> None:
    """{vcpu, ram_gb, backup_gb, win_vm, disk_gb: {tier: amount}} — VND per unit per month; blank = remove the row."""
    from ..shared.text import parse_number
    if not 2000 <= year <= 2100:
        raise ValueError("Năm tài chính không hợp lệ.")
    wanted = []
    for item in ITEMS:
        vals = data.get(item)
        tiers = vals if item == "disk_gb" and isinstance(vals, dict) else {"": vals}
        for tier, v in tiers.items():
            if v in (None, ""):
                continue
            n = parse_number(v)
            if n is None or n < 0 or n > 10 ** 12:
                raise ValueError(f"Đơn giá {ITEM_LABELS[item]} không hợp lệ.")
            wanted.append((item, str(tier or "")[:64], int(round(n))))
    db.query(UnitPrice).filter(UnitPrice.fiscal_year == year).delete(synchronize_session=False)
    now = dt.datetime.utcnow()
    db.add_all([UnitPrice(fiscal_year=year, item=i, tier=t, amount=a, updated_by=user, updated_at=now) for i, t, a in wanted])


def vm_inputs(db: Session, vms: Optional[List[Dict[str, Any]]] = None, ds_key: Optional[Dict[tuple, str]] = None,
              backing: Optional[Dict[tuple, Dict[str, Any]]] = None, protected: Optional[set] = None) -> List[Dict[str, Any]]:
    """Latest VMs with their system, storage tier, protected front-end GB and Windows flag. A caller that already read the
    latest VM rows / datastore keys / backing / protected client keys passes them in (no second read)."""
    import json
    from .. import data_access, infra
    from ..backup.client import vm_client_keys
    from ..cmdb.models import Ci
    from ..dr.models import BackupImageState
    from ..licensing import os_classify
    from ..owners.models import System, SystemMember
    if vms is None:
        vms = data_access.get_latest_combined(db, None)[1]
    systems = {s.id: {"id": s.id, "code": s.code, "name": s.name, "department": s.department, "ownerEmail": s.owner_email} for s in db.query(System)}
    member = {}
    for sid, name, attrs in db.query(SystemMember.system_id, Ci.name, Ci.attrs).join(Ci, Ci.id == SystemMember.ci_id).filter(Ci.type == "vm"):
        member[(json.loads(attrs or "{}").get("vcenterKey") or "", name)] = systems.get(sid)
    ds_key = infra.datastore_keys(db) if ds_key is None else ds_key
    backing = infra.datastore_backing(db) if backing is None else backing
    protected = {k for (k,) in db.query(BackupImageState.client_key)} if protected is None else protected
    out = []
    for v in vms:
        if not v.get("vm"):
            continue
        vc = v.get("vcenterKey") or ""
        b = backing.get((vc, ds_key.get((vc, v.get("datastore")))))
        keys = set(vm_client_keys(v))
        out.append({"vm": v["vm"], "vcenterKey": vc, "cluster": v.get("cluster"), "ip": v.get("ipAddress"), "system": member.get((vc, v["vm"])),
                    "poweredOn": bool(v.get("isPoweredOn")), "vcpu": v.get("vcpu") or 0, "ramGB": v.get("ramGB") or 0,
                    "diskGB": v.get("diskProvGB") or 0, "tier": b["sourceKey"] if b else "", "tierName": b["array"] if b else None,
                    "backupGB": (v.get("diskUsedGB") or 0) if keys & protected else None,
                    "windows": os_classify.classify_vm(v).get("category") in ("windows_server", "windows_client")})
    return out


def basis(db: Session, year: int, used: Dict[str, float]) -> Dict[str, Any]:
    """How the suggested prices are reached: infrastructure Opex of the year / 12 + Capex of the last 5 years / 60, split by WEIGHTS."""
    from ..spend.budget_plan import CAPEX_SPENT, OPEX_SPENT
    from ..spend.models import CapexItem, CapexProject, OpexItem, SpendCategory
    opex = sum(a for (a,) in db.query(OpexItem.amount_net).join(SpendCategory, SpendCategory.id == OpexItem.category_id)
               .filter(OpexItem.fiscal_year == year, OpexItem.status.in_(OPEX_SPENT), SpendCategory.grp.in_(INFRA_GROUPS)))
    capex = sum(a for (a,) in db.query(CapexItem.amount_net).join(CapexProject, CapexProject.id == CapexItem.project_id)
                .filter(CapexProject.fiscal_year.between(year - 4, year), CapexProject.status.in_(CAPEX_SPENT)))
    monthly = int(round(opex / 12 + capex / DEPRECIATION_MONTHS))
    return {"opexYear": int(opex), "capex5y": int(capex), "monthly": monthly, "weights": WEIGHTS, "used": used,
            "suggested": calc.suggest(monthly, used, WEIGHTS)}


def report(db: Session, year: Optional[int] = None, system_ids: Optional[Iterable[int]] = None, with_basis: bool = True,
           osc=None) -> Dict[str, Any]:
    """Showback of `year` prices. system_ids: only the VMs of these systems (Owner portal); osc: the app's owner filter
    (scope.OwnerScope). The suggested unit prices (basis) always divide the whole infrastructure cost by everything used."""
    year = year or fiscal_year(db)
    pr = prices(db, year)
    vms = vm_inputs(db)
    used = {k: round(sum(v[k] for v in vms if v["poweredOn"] or k == "diskGB"), 1) for k in ("vcpu", "ramGB", "diskGB")}
    if system_ids is not None:
        ids = set(system_ids)
        vms = [v for v in vms if v["system"] and v["system"]["id"] in ids]
    scoped = osc is not None and osc.active
    if scoped:
        vms = osc.filter_vms(db, vms)
    res = calc.showback(vms, pr)
    tiers = sorted({(v["tier"], v["tierName"]) for v in vms if v["tier"]}) if with_basis else []
    return {"year": year, "prices": pr, "tiers": [{"key": k, "name": n} for k, n in tiers], **res,
            **({"basis": basis(db, year, used)} if with_basis else {}), "ownerScope": osc.describe(db) if scoped else ""}


def system_month(db: Session, system_id: int, rep: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    rep = rep or report(db, system_ids=[system_id], with_basis=False)
    return next((g for g in rep["bySystem"] if g["key"] == system_id), None)
