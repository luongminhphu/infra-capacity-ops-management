"""NS-3: budget report counts the part of an Opex item that falls in each fiscal year."""
import datetime as dt

import pytest

from app.database import SessionLocal
from app.spend import report
from app.spend.models import Contract, ContractPayment, OpexItem, SpendVatRate
from app.spend.settings import SpendSettings

from test_spend_opex import _opex, admin, app_, editor  # noqa: F401  (fixtures)
from test_spend_vat_periods import DATES, P1, P2

TODAY = dt.date(2026, 11, 14)
CFG = SpendSettings(fiscal_start_month=1)


@pytest.fixture(autouse=True)
def _no_rates(app_):
    db = SessionLocal()
    db.query(SpendVatRate).delete()
    db.commit()
    db.close()


def _report(filters=None):
    db = SessionLocal()
    try:
        return report.build_budget_report(db, report.parse_filters({"kind": "opex", **(filters or {})}, CFG, TODAY), CFG, TODAY)
    finally:
        db.close()


def _pure(ed):
    r = ed.post("/api/spend/opex", json=_opex(title="PureStorage", amountNet=1, **DATES, periods=[P1, P2]))
    assert r.status_code == 200, r.text
    return r.json()


def test_item_with_periods_gives_one_row_per_year(editor):
    o = _pure(editor)
    r = _report({"fiscalYears": [2026, 2027]})
    rows = [x for x in r["rows"] if x["code"] == o["code"]]
    assert [(x["fiscalYear"], x["amountGross"], x["split"]) for x in rows] == [(2026, 456_828_120, True), (2027, 938_268_100, True)]
    assert all(x["itemGross"] == 1_395_096_220 for x in rows)
    assert [(y["fiscalYear"], y["opex"]) for y in r["byYear"]] == [(2026, 456_828_120), (2027, 938_268_100)]
    assert r["totals"]["opex"] == 1_395_096_220


def test_year_filter_keeps_only_that_years_part(editor):
    _pure(editor)
    r = _report({"fiscalYears": [2027]})
    assert [x["amountGross"] for x in r["rows"]] == [938_268_100]


def test_item_without_periods_is_split_by_days(editor):
    r0 = editor.post("/api/spend/opex", json=_opex(title="Gói năm tài chính lệch", startDate="2026-07-01", endDate="2027-06-30",
                                                   amountNet=100_000_000, vatPct=10))
    assert r0.status_code == 200, r0.text
    r = _report({"fiscalYears": [2026, 2027]})
    assert [(x["fiscalYear"], x["amountGross"]) for x in r["rows"] if x["title"] == "Gói năm tài chính lệch"] == [
        (2026, 55_452_055), (2027, 54_547_945)]


def test_amount_filter_uses_the_whole_item(editor):
    o = _pure(editor)
    r = _report({"fiscalYears": [2026, 2027], "amountMin": 1_000_000_000})
    assert [x["fiscalYear"] for x in r["rows"] if x["code"] == o["code"]] == [2026, 2027]


def test_items_are_counted_once_not_per_year(editor):
    r = editor.post("/api/spend/opex", json=_opex(title="Gia hạn từ Capex", startDate="2026-07-01", endDate="2027-06-30",
                                                  amountNet=100_000_000, vatPct=10, status="planned"))
    assert r.status_code == 200, r.text
    db = SessionLocal()
    db.query(OpexItem).filter(OpexItem.title == "Gia hạn từ Capex").update({"origin": "capex"})
    db.commit()
    db.close()
    rep = _report({"fiscalYears": [2026, 2027], "opexStatuses": ["planned"]})
    assert len(rep["rows"]) == 2 and rep["fromCapex"]["count"] == 1
    assert [d["title"] for d in rep["decisions"] if "dự kiến" in d["title"]] == ["1 khoản Opex dự kiến của FY 2027"]


def test_execution_spreads_paid_over_the_years_of_the_item(editor):
    o = _pure(editor)
    db = SessionLocal()
    try:
        oid = db.query(OpexItem.id).filter(OpexItem.code == o["code"]).scalar()
        c = Contract(code="HD-ALLOC-1", title="HD", opex_id=oid, status="draft", created_by="t")
        db.add(c)
        db.flush()
        db.add(ContractPayment(contract_id=c.id, seq=1, title="Đợt 1", amount=1_000_000_000, created_by="t", status="paid",
                               paid_at=dt.date(2026, 10, 1), paid_amount=1_000_000_000))
        db.commit()
        rep = report.build_budget_report(db, report.parse_filters({"kind": "opex", "fiscalYears": [2026, 2027]}, CFG, TODAY), CFG, TODAY)
    finally:
        db.close()
    by = {e["fiscalYear"]: e for e in rep["execution"]["byYear"]}
    assert by[2026]["budget"] == 456_828_120 and by[2027]["budget"] == 938_268_100
    assert by[2026]["paid"] + by[2027]["paid"] == 1_000_000_000 == rep["execution"]["totals"]["paid"]
    assert by[2026]["paid"] == 327_452_769           # 1.000.000.000 x 456.828.120 / 1.395.096.220
    assert rep["execution"]["totals"]["items"] == 1
    assert [(y["fiscalYear"], y["paid"]) for y in rep["byYear"]] == [(2026, by[2026]["paid"]), (2027, by[2027]["paid"])]


def test_zero_amount_item_spanning_two_years_does_not_break_the_report(editor):
    r0 = editor.post("/api/spend/opex", json=_opex(title="Gói 0 đồng", startDate="2026-07-01", endDate="2027-06-30", amountNet=0, vatPct=10))
    assert r0.status_code == 200, r0.text
    r = _report({"fiscalYears": [2026, 2027]})
    assert [x["amountGross"] for x in r["rows"] if x["code"] == r0.json()["code"]] == [0, 0]
