"""ICO v2 G9e: showback — fixed VM set, exact VND per system / department, powered-off VM, prices per fiscal year, totals
equal resources × prices (no VM lost), suggestion from Opex / Capex, review savings use the table."""
import datetime as dt

import pytest

from app.showback import calc, service
from app.showback.models import UnitPrice
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)

CORE = {"id": 1, "code": "SYS-0001", "name": "Core", "department": "Khối Ngân hàng"}
WEB = {"id": 2, "code": "SYS-0002", "name": "Web", "department": "Khối Công nghệ"}
PRICES = {"vcpu": 150_000, "ram_gb": 45_000, "disk_gb": {"": 1_200, "pure-1": 2_500}, "backup_gb": 800, "win_vm": 350_000}
VMS = [
    {"vm": "core-db", "vcenterKey": "vc1", "cluster": "PRD", "system": CORE, "poweredOn": True, "vcpu": 8, "ramGB": 64, "diskGB": 500,
     "tier": "pure-1", "backupGB": 300.5, "windows": True},
    {"vm": "core-app", "vcenterKey": "vc1", "cluster": "PRD", "system": CORE, "poweredOn": True, "vcpu": 4, "ramGB": 16, "diskGB": 100,
     "tier": "", "backupGB": None, "windows": False},
    {"vm": "web-01", "vcenterKey": "vc1", "cluster": "PRD", "system": WEB, "poweredOn": False, "vcpu": 2, "ramGB": 8, "diskGB": 80,
     "tier": "", "backupGB": 40, "windows": True},
    {"vm": "orphan", "vcenterKey": "vc1", "cluster": "DEV", "system": None, "poweredOn": True, "vcpu": 1, "ramGB": 2, "diskGB": 33.3,
     "tier": "", "backupGB": None, "windows": False},
]


def test_vm_cost_components():
    c = calc.vm_cost(VMS[0], PRICES)
    # 8 × 150 000 · 64 × 45 000 · 500 × 2 500 (tier pure-1) · 300,5 × 800 · Windows licence
    assert c == {"cpu": 1_200_000, "ram": 2_880_000, "disk": 1_250_000, "backup": 240_400, "license": 350_000, "total": 5_920_400}
    off = calc.vm_cost(VMS[2], PRICES)                     # powered off: disk + backup only, no CPU / RAM / licence
    assert off == {"cpu": 0, "ram": 0, "disk": 96_000, "backup": 32_000, "license": 0, "total": 128_000}
    assert calc.vm_cost(VMS[3], PRICES)["disk"] == 39_960      # 33,3 × 1 200, ROUND_HALF_UP once


def test_rollups_and_no_vm_lost():
    r = calc.showback(VMS, PRICES)
    by_sys = {g["label"]: g["total"] for g in r["bySystem"]}
    assert by_sys == {"SYS-0001 — Core": 5_920_400 + 600_000 + 720_000 + 120_000, "SYS-0002 — Web": 128_000,
                      "Chưa gán hệ thống": 150_000 + 90_000 + 39_960}
    assert {g["label"]: g["vms"] for g in r["byDepartment"]} == {"Khối Ngân hàng": 2, "Khối Công nghệ": 1, "Chưa có phòng ban": 1}
    assert r["totals"]["total"] == sum(by_sys.values()) == sum(v["cost"]["total"] for v in r["vms"])
    assert r["totals"]["vms"] == 4 and r["bySystem"][0]["vcpu"] == 12


def test_suggest():
    assert calc.suggest(100_000_000, {"vcpu": 1000, "ramGB": 8000, "diskGB": 100_000}, service.WEIGHTS) == \
        {"vcpu": 50_000, "ram_gb": 4_375, "disk_gb": 150}
    assert calc.suggest(1, {"vcpu": 0}, service.WEIGHTS)["vcpu"] is None


def test_prices_per_fiscal_year_and_review_fallback(db, monkeypatch):  # noqa: F811
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "review_unit_cost_vcpu", 99)
    service.save_prices(db, 2026, {"vcpu": "150.000", "ram_gb": 45000, "disk_gb": {"": 1200, "pure-1": 2500}, "win_vm": ""}, "t")
    service.save_prices(db, 2027, {"vcpu": 160000}, "t")
    db.commit()
    assert service.prices(db, 2026)["vcpu"] == 150_000 and service.prices(db, 2026)["disk_gb"] == {"": 1200, "pure-1": 2500}
    assert service.prices(db, 2027)["vcpu"] == 160_000 and service.prices(db, 2027)["ram_gb"] == get_settings().review_unit_cost_ram_gb
    assert service.prices(db, 2025)["vcpu"] == 99                      # no table row for the year: REVIEW_UNIT_COST_* (G3b)
    assert db.query(UnitPrice).filter_by(fiscal_year=2026).count() == 4    # blank win_vm not stored
    service.save_prices(db, 2026, {"vcpu": 1}, "t")                    # a save replaces the year
    db.commit()
    assert db.query(UnitPrice).filter_by(fiscal_year=2026).count() == 1
    assert service.prices(db, 2025)["saved"] == [] and service.prices(db, 2026)["saved"] == ["vcpu"]
    service.save_prices(db, 2026, {"vcpu": 1, "disk_gb": {"pure-1": 5}}, "t")
    db.commit()
    assert sorted(service.prices(db, 2026)["saved"]) == ["disk_gb|pure-1", "vcpu"]
    with pytest.raises(ValueError):
        service.save_prices(db, 2026, {"vcpu": -5}, "t")


def test_basis_from_opex_and_capex(db):  # noqa: F811
    from app.spend.models import CapexItem, CapexProject, OpexItem, SpendCategory, SpendVendor
    cat = SpendCategory(code="HW_SERVER", name="BH máy chủ", grp="hw_warranty", active=True)
    other = SpendCategory(code="OUT", name="Thuê ngoài", grp="outsourced", active=True)
    vendor = SpendVendor(name="Dell", name_norm="dell")
    db.add_all([cat, other, vendor])
    db.flush()
    d = dt.date(2026, 1, 1)
    common = {"start_date": d, "end_date": dt.date(2026, 12, 31), "billing_cycle": "yearly", "vat_pct": 10, "fiscal_year": 2026,
              "status": "active", "origin": "manual", "row_version": 1, "created_by": "t", "vendor_id": vendor.id, "owner_name": "IT"}
    db.add_all([OpexItem(code="OPX-1", title="BH", category_id=cat.id, amount_net=120_000_000, amount_gross=132_000_000, **common),
                OpexItem(code="OPX-2", title="SOC", category_id=other.id, amount_net=999_000_000, amount_gross=999_000_000, **common)])
    p = CapexProject(code="CPX-1", fiscal_year=2024, name="Host", status="closed", row_version=1, created_by="t")
    db.add(p)
    db.flush()
    db.add(CapexItem(project_id=p.id, category_id=cat.id, description="x", quantity=1, amount_net=600_000_000, vat_pct=10,
                     amount_gross=660_000_000, coverage_years=0))
    db.commit()
    b = service.basis(db, 2026, {"vcpu": 1000, "ramGB": 4000, "diskGB": 100_000})
    assert (b["opexYear"], b["capex5y"], b["monthly"]) == (120_000_000, 600_000_000, 20_000_000)    # 10 M + 10 M; outsourced excluded
    assert b["suggested"] == {"vcpu": 10_000, "ram_gb": 1_750, "disk_gb": 30}


def test_missing_prices_are_named_not_zero():
    from app.showback import calc
    pr = {"vcpu": 1000, "ram_gb": 0, "disk_gb": {"": 0}, "backup_gb": 0, "win_vm": 0, "saved": ["backup_gb"]}
    assert calc.missing_parts(pr) == ["ram", "disk", "license"]          # a saved 0 (backup) is a decision, not a gap
    assert calc.missing_note(["ram", "license"]) == "chưa gồm RAM, license Windows"
