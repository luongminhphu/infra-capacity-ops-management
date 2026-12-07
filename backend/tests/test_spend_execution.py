"""Budget execution (spend/execution.py): payment schedule / paid of contracts against the Opex / Capex budget."""
import datetime as dt

import pytest

from app.database import SessionLocal
from app.spend import execution
from app.spend.models import CapexProject, Contract, ContractPayment, OpexItem

from test_spend_opex import _cat_id, _opex, app_, editor  # noqa: F401  (fixtures)


@pytest.mark.parametrize("args, expected", [
    ((100, 100, 101, 1, 0), "bad"),        # paid over budget
    ((0, 0, 5, 1, 0), "bad"),              # paid with no budget at all
    ((100, 120, 50, 2, 0), "warn"),        # schedule over budget
    ((100, 0, 0, 0, 0), "na"),             # no contract
    ((0, 0, 0, 1, 1), "na"),               # no budget
    ((100, 0, 0, 2, 2), "na"),             # contracts without instalments
    ((100, 100, 39, 2, 1), "ok"),
])
def test_level(args, expected):
    assert execution.level(*args)[0] == expected


def _contract(db, code, payments, opex_id=None, capex_id=None, status="draft"):
    c = Contract(code=code, title=code, opex_id=opex_id, capex_project_id=capex_id, status=status, created_by="t")
    db.add(c)
    db.flush()
    for seq, (amount, paid) in enumerate(payments, 1):
        db.add(ContractPayment(contract_id=c.id, seq=seq, title=f"Đợt {seq}", amount=amount, created_by="t",
                               status="paid" if paid is not None else "pending",
                               paid_at=dt.date(2026, 3, 1) if paid is not None else None,
                               paid_amount=None if paid in (None, True) else paid))     # True: paid, amount not entered
    return c


def test_opex_line_detail_and_contract_list(app_, editor):
    o = editor.post("/api/spend/opex", json=_opex(amountNet=100_000_000, vatPct=0, assets=[])).json()
    db = SessionLocal()
    oid = db.query(OpexItem.id).filter_by(code=o["code"]).scalar()
    _contract(db, "HD-T-1", [(40_000_000, 39_000_000), (60_000_000, None)], opex_id=oid)
    _contract(db, "HD-T-2", [], opex_id=oid)
    db.commit()
    e = execution.by_line(db, opex_ids=[oid])[("opex", oid)]
    db.close()
    assert {k: e[k] for k in ("budget", "scheduled", "paid", "contracts", "noSchedule", "level")} == {
        "budget": 100_000_000, "scheduled": 100_000_000, "paid": 39_000_000, "contracts": 2, "noSchedule": 1, "level": "ok"}
    d = editor.get(f"/api/spend/opex/{o['code']}").json()
    assert d["execution"]["paid"] == 39_000_000
    assert [(c["code"], c["scheduled"], c["paid"]) for c in d["contracts"]] == [("HD-T-1", 100_000_000, 39_000_000), ("HD-T-2", 0, 0)]
    rows = {c["code"]: c for c in editor.get("/api/spend/contracts").json()}
    assert (rows["HD-T-1"]["paid"], rows["HD-T-1"]["linkBudget"], rows["HD-T-2"]["scheduled"]) == (39_000_000, 100_000_000, 0)


def test_capex_project_counts_once_against_full_budget(app_, editor):
    p = editor.post("/api/spend/capex", json={"name": "Mở rộng PROD", "fiscalYear": 2027, "ownerName": "B", "items": [
        {"categoryId": _cat_id("HW_SERVER"), "description": "Máy chủ", "vendorName": "Dell", "amountNet": 9_000_000_000, "vatPct": 0, "coverageYears": 0},
        {"categoryId": _cat_id("LIC_VMWARE"), "description": "License", "vendorName": "Broadcom", "amountNet": 1_000_000_000, "vatPct": 0, "coverageYears": 0},
    ]}).json()
    db = SessionLocal()
    pid = db.query(CapexProject.id).filter_by(code=p["code"]).scalar()
    _contract(db, "HD-T-3", [(6_000_000_000, True), (4_000_000_000, None)], capex_id=pid)
    db.commit()
    db.close()
    base = {"fiscalYears": [2027], "kind": "capex", "capexStatuses": ["draft", "approved", "in_progress", "closed"]}
    whole = editor.post("/api/spend/reports/budget", json=base).json()["execution"]
    lic = editor.post("/api/spend/reports/budget", json={**base, "categoryIds": [_cat_id("LIC_VMWARE")]}).json()["execution"]
    for ex in (whole, lic):         # two item rows, one project; the license filter still compares with the full 10 tỷ
        t = ex["totals"]
        assert (t["budget"], t["scheduled"], t["paid"], t["contracts"], t["level"]) == (
            10_000_000_000, 10_000_000_000, 6_000_000_000, 1, "ok")
        assert ex["byYear"] == [{"fiscalYear": 2027, "budget": 10_000_000_000, "scheduled": 10_000_000_000, "paid": 6_000_000_000}]
    d = editor.get(f"/api/spend/capex/{p['code']}").json()
    assert d["execution"]["paid"] == 6_000_000_000 and [c["code"] for c in d["contracts"]] == ["HD-T-3"]


def test_overview_level_is_the_worst_line(app_, editor):
    """One Opex (FY 2026) paid over its budget is not hidden by a Capex (FY 2027) with headroom."""
    o = editor.post("/api/spend/opex", json=_opex(amountNet=100_000_000, vatPct=0, assets=[])).json()
    p = editor.post("/api/spend/capex", json={"name": "Dự án dư", "fiscalYear": 2027, "ownerName": "B", "items": [
        {"categoryId": _cat_id("HW_SERVER"), "description": "Máy chủ", "vendorName": "Dell", "amountNet": 1_000_000_000, "vatPct": 0, "coverageYears": 0}]}).json()
    db = SessionLocal()
    oid = db.query(OpexItem.id).filter_by(code=o["code"]).scalar()
    pid = db.query(CapexProject.id).filter_by(code=p["code"]).scalar()
    _contract(db, "HD-T-4", [(100_000_000, 150_000_000)], opex_id=oid)          # paid more than the instalment and the budget
    _contract(db, "HD-T-5", [(300_000_000, None)], capex_id=pid)
    db.commit()
    db.close()
    ex = editor.post("/api/spend/reports/budget", json={"fiscalYears": [2026, 2027], "capexStatuses": ["draft", "approved"]}).json()["execution"]
    t = ex["totals"]
    assert (t["budget"], t["scheduled"], t["paid"], t["over"], t["level"], t["note"]) == (
        1_100_000_000, 400_000_000, 150_000_000, 1, "bad", "1 khoản đã trả vượt ngân sách")
    assert ex["byYear"] == [{"fiscalYear": 2026, "budget": 100_000_000, "scheduled": 100_000_000, "paid": 150_000_000},
                            {"fiscalYear": 2027, "budget": 1_000_000_000, "scheduled": 300_000_000, "paid": 0}]
