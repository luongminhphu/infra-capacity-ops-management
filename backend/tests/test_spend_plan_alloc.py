"""NS-3: Kế hoạch năm sau counts the service period inside the year (committed + renewal parts, stale manual lines, actuals)."""
import datetime as dt
from decimal import Decimal

import pytest

from app.database import SessionLocal
from app.spend import budget_plan as bp
from app.spend.models import BudgetPlan, BudgetPlanLine, OpexItem, SpendVatRate
from app.spend.settings import SpendSettings

from test_spend_opex import _opex, admin, app_  # noqa: F401  (fixtures)

D = dt.date
CFG = SpendSettings(fiscal_start_month=1)


@pytest.fixture(autouse=True)
def _no_rates(app_):
    def clear():
        db = SessionLocal()
        db.query(SpendVatRate).delete()
        db.commit()
        db.close()
    clear()
    yield
    clear()


def _suggest(year=2027):
    db = SessionLocal()
    try:
        return [s for s in bp.suggest(db, year, CFG) if s["kind"] == "opex"]
    finally:
        db.close()


def _yearly(ed, **kw):
    r = ed.post("/api/spend/opex", json=_opex(title="Hợp đồng năm", startDate="2026-07-01", endDate="2027-06-30",
                                              amountNet=100_000_000, assets=[], **kw))
    assert r.status_code == 200, r.text
    return r.json()


def test_yearly_item_is_half_committed_half_renewal_and_refresh_is_stable(admin):
    _yearly(admin)
    got = {s["source"]: s for s in _suggest()}
    c, r = got["committed"], got["renewal"]
    # 01/01–30/06/2027 = 181 of 365 days of 110 M gross / 100 M net
    assert (c["baseNet"], c["grossExact"], c["vatPct"], c["startDate"]) == (49_589_041, 54_547_945, Decimal("10.00"), D(2027, 1, 1))
    assert "phần năm" in c["detail"]
    # renewal term 01/07/2027–30/06/2028 (366 days), 184 inside 2027: 100 M x 184 / 366 = 50 273 224
    assert (r["baseNet"], r["terms"], r["startDate"], r["vatPct"]) == (50_273_224, 1, D(2027, 7, 1), Decimal("10"))
    assert c["baseNet"] + r["baseNet"] == 99_862_265                       # about one year, not 1.5
    plan = admin.post("/api/spend/plans", json={"fiscalYear": 2027, "upliftPct": 0}).json()
    again = admin.post(f"/api/spend/plans/{plan['id']}/refresh").json()
    again = admin.post(f"/api/spend/plans/{plan['id']}/refresh").json()
    assert (len(again["lines"]), again["summary"]["total"]) == (len(plan["lines"]), plan["summary"]["total"]) == (2, 54_547_945 + 55_300_546)


def test_two_step_chain_has_no_renewal_from_the_renewed_item(admin):
    a = _yearly(admin)
    b = admin.post(f"/api/spend/opex/{a['code']}/renew", json={"amountNet": 120_000_000}).json()
    got = sorted((s["source"], s["sourceCode"]) for s in _suggest())
    # A (renewed) keeps its 2027 part, B (active, ends 2028) is committed for its 2027 part; nobody has a renewal in 2027
    assert got == sorted([("committed", a["code"]), ("committed", b["code"])])


def test_quarterly_item_renews_four_terms(admin):
    admin.post("/api/spend/opex", json=_opex(title="Theo quý", startDate="2026-10-01", endDate="2026-12-31", billingCycle="quarterly",
                                             amountNet=30_000_000, assets=[]))
    (s,) = _suggest()
    assert (s["source"], s["terms"], s["baseNet"], s["startDate"]) == ("renewal", 4, 120_000_000, D(2027, 1, 1))


def test_renewal_uses_the_vat_rate_in_force(admin):
    db = SessionLocal()
    db.add_all([SpendVatRate(from_date=D(2025, 7, 1), vat_pct=8), SpendVatRate(from_date=D(2027, 1, 1), vat_pct=10)])
    db.commit()
    db.close()
    admin.post("/api/spend/opex", json=_opex(title="Theo quý", startDate="2026-10-01", endDate="2026-12-31", billingCycle="quarterly",
                                             amountNet=30_000_000, vatPct=8, assets=[]))
    (s,) = _suggest()
    assert s["vatPct"] == Decimal(10)


def test_manual_line_whose_base_changed_is_marked_stale(admin):
    a = _yearly(admin)
    plan = admin.post("/api/spend/plans", json={"fiscalYear": 2027}).json()
    line = next(l for l in plan["lines"] if l["source"] == "renewal")
    admin.put(f"/api/spend/plans/{plan['id']}/lines/{line['id']}", json={"amountNet": 70_000_000})
    r = admin.put(f"/api/spend/opex/{a['code']}", json={**_opex(title="Hợp đồng năm", startDate="2026-07-01", endDate="2027-06-30", assets=[]), "amountNet": 120_000_000, "rowVersion": a["rowVersion"]})
    assert r.status_code == 200, r.text
    plan = admin.post(f"/api/spend/plans/{plan['id']}/refresh").json()
    got = next(l for l in plan["lines"] if l["id"] == line["id"])
    assert got["amountMode"] == "manual" and got["amountNet"] == 70_000_000
    assert got["stale"] is True and "cơ sở đổi theo kỳ dịch vụ" in got["detail"]
    plan = admin.post(f"/api/spend/plans/{plan['id']}/refresh").json()      # stays flagged, suffix not repeated
    got = next(l for l in plan["lines"] if l["id"] == line["id"])
    assert got["stale"] is True and got["detail"].count("cơ sở đổi theo kỳ dịch vụ") == 1
    plan = admin.put(f"/api/spend/plans/{plan['id']}/lines/{line['id']}", json={"amountNet": 75_000_000}).json()
    got = next(l for l in plan["lines"] if l["id"] == line["id"])
    assert got["stale"] is False and "cơ sở đổi" not in (got["detail"] or "")


def test_actuals_of_a_renewal_line_without_committed_line_count_source_and_successor(admin):
    a = _yearly(admin)
    b = admin.post(f"/api/spend/opex/{a['code']}/renew", json={"amountNet": 100_000_000}).json()
    plan = admin.post("/api/spend/plans", json={"fiscalYear": 2027}).json()
    db = SessionLocal()
    try:
        p = db.get(BudgetPlan, plan["id"])
        # a plan approved before NS-3 had a renewal line for A and no committed lines
        db.query(BudgetPlanLine).filter(BudgetPlanLine.plan_id == p.id).delete()
        src = db.query(OpexItem).filter_by(code=a["code"]).one()
        db.add(BudgetPlanLine(plan_id=p.id, kind="opex", source="renewal", source_id=src.id, source_code=src.code, category_id=src.category_id,
                              title=src.title, start_date=D(2027, 7, 1), terms=1, base_net=100_000_000, amount_net=100_000_000,
                              amount_gross=110_000_000, vat_pct=10, amount_mode="auto", priority="must", included=True, sort_order=1))
        db.flush()
        lines = db.query(BudgetPlanLine).filter(BudgetPlanLine.plan_id == p.id).all()
        lid = lines[0].id
        act = bp.actuals(db, p, lines, 1)
    finally:
        db.rollback()
        db.close()
    # A: 54 547 945 (181 / 365 days of 110 M); B (01/07/2027–30/06/2028, 110 M): 184 / 366 days = 55 300 546
    assert act["lines"][lid]["actual"] == 54_547_945 + 55_300_546
    assert act["lines"][lid]["refs"] == [a["code"], b["code"]] and act["unplanned"] == []


def test_successor_with_its_own_committed_line_is_not_counted_twice(admin):
    a = _yearly(admin)
    b = admin.post(f"/api/spend/opex/{a['code']}/renew", json={"amountNet": 100_000_000}).json()
    plan = admin.post("/api/spend/plans", json={"fiscalYear": 2027}).json()
    db = SessionLocal()
    try:
        p = db.get(BudgetPlan, plan["id"])
        db.query(BudgetPlanLine).filter(BudgetPlanLine.plan_id == p.id).delete()
        src = db.query(OpexItem).filter_by(code=a["code"]).one()
        nxt = db.query(OpexItem).filter_by(code=b["code"]).one()
        common = dict(plan_id=p.id, kind="opex", category_id=src.category_id, terms=1, base_net=100_000_000, amount_net=100_000_000,
                      amount_gross=110_000_000, vat_pct=10, amount_mode="auto", priority="must", included=True)
        db.add(BudgetPlanLine(source="renewal", source_id=src.id, source_code=src.code, title=src.title, start_date=D(2027, 7, 1),
                              sort_order=1, **common))
        db.add(BudgetPlanLine(source="committed", source_id=nxt.id, source_code=nxt.code, title=nxt.title, start_date=D(2027, 7, 1),
                              sort_order=2, **common))
        db.flush()
        lines = db.query(BudgetPlanLine).filter(BudgetPlanLine.plan_id == p.id).order_by(BudgetPlanLine.sort_order).all()
        ren, com = lines[0].id, lines[1].id
        act = bp.actuals(db, p, lines, 1)
    finally:
        db.rollback()
        db.close()
    assert act["lines"][ren]["actual"] == 54_547_945          # A only
    assert act["lines"][com]["actual"] == 55_300_546          # B on its own line
