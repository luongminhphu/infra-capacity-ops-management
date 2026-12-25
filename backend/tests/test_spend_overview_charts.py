"""Budget overview chart data: cash flow by month, expiry matrix, vendors outside the top (P-11). Each block must
add up to a number already on the page."""
import datetime as dt

import pytest

from app.database import SessionLocal
from app.spend import execution
from app.models import AppSetting
from app.spend.models import CapexProject, Contract, ContractPayment, CapexItem, OpexItem, SpendFile

from test_spend_opex import _cat_id, _opex, app_, editor  # noqa: F401  (fixtures)
from test_spend_report import CFG, TODAY, _report, data  # noqa: F401  (fixtures)

D = dt.date


def _add(db, code, opex_code, status, pays):
    """pays: (amount, due, paid_amount, paid_at) — paid_at set means the instalment is paid."""
    c = Contract(code=code, title=code, opex_id=db.query(OpexItem.id).filter_by(code=opex_code).scalar(), status=status, created_by="t")
    if status == "signed":
        f = SpendFile(storage_key=f"oc-{code}", sha256="0" * 64, size_bytes=1, mime="application/pdf", original_name="a.pdf", uploaded_by="t")
        db.add(f)
        db.flush()
        c.signed_file_id = f.id
    db.add(c)
    db.flush()
    for seq, (amount, due, paid_amount, paid_at) in enumerate(pays, 1):
        db.add(ContractPayment(contract_id=c.id, seq=seq, title=f"Đợt {seq}", amount=amount, due_date=due, created_by="t",
                               status="paid" if paid_at else "pending", paid_at=paid_at, paid_amount=paid_amount))


@pytest.fixture()
def flows(data):
    db = SessionLocal()
    _add(db, "HD-C-1", data["a"]["code"], "signed", [
        (100_000_000, D(2026, 3, 1), 95_000_000, D(2026, 3, 5)),     # paid less than scheduled
        (10_000_000, D(2025, 12, 20), None, D(2025, 12, 22)),         # paid before the axis, no paid_amount
        (20_000_000, D(2026, 11, 15), None, None)])                   # due, signed
    _add(db, "HD-C-2", data["b"]["code"], "draft", [
        (50_000_000, D(2026, 11, 20), None, None),                    # due, unsigned
        (10_000_000, None, None, None),                               # no due date
        (30_000_000, D(2027, 3, 15), None, None),
        (40_000_000, D(2027, 4, 15), None, None),
        (5_000_000, D(2029, 1, 10), None, None)])                     # after the axis
    db.commit()
    db.close()


def _ex(r, years, start_month):
    db = SessionLocal()
    try:
        return execution.for_report(db, r["rows"], years, start_month)
    finally:
        db.close()


def _cols(cf):
    return {c["key"]: c for c in cf["columns"]}


def test_cashflow_identities_and_special_columns(flows):
    r = _report()
    ex = _ex(r, [2026, 2027], 1)
    cf = ex["cashflow"]
    cols = _cols(cf)
    assert [c["key"] for c in cf["columns"]][:2] == ["before", "2026-01"] and cf["columns"][-1]["key"] == "none"
    assert len(cf["columns"]) == 24 + 3 and cf["granularity"] == "month"
    assert sum(c["paid"] for c in cf["columns"]) == ex["totals"]["paid"] == 105_000_000        # 95 + 10
    assert sum(c["dueSigned"] + c["dueUnsigned"] for c in cf["columns"]) == 155_000_000
    assert cols["2026-03"]["paid"] == 95_000_000                      # paid_amount, not the 100 tr scheduled, in the paid month
    assert cols["before"]["paid"] == 10_000_000                       # paid_amount None: the instalment amount
    assert (cols["2026-11"]["dueSigned"], cols["2026-11"]["dueUnsigned"]) == (20_000_000, 50_000_000)
    assert cols["none"]["dueUnsigned"] == 10_000_000 and cols["none"]["dueSigned"] == 0
    assert cols["after"]["dueUnsigned"] == 5_000_000


def test_cashflow_current_column_follows_the_report_day(flows):
    r = _report()
    db = SessionLocal()
    cur = lambda years, day, start=1: execution.for_report(db, r["rows"], years, start, today=day)["cashflow"]["current"]      # noqa: E731
    try:
        assert cur([2026], D(2026, 11, 14)) == "2026-11" and cur([2026, 2027], D(2027, 2, 1), 4) == "2027-02"
        assert cur([2027], D(2026, 11, 14)) == "before" and cur([2025], D(2026, 11, 14)) == "after"
        assert cur([2024, 2025, 2026], D(2026, 11, 14)) == "2026-Q4"
    finally:
        db.close()


def test_cashflow_fiscal_start_month_4(flows):
    r = _report()
    wide = _cols(_ex(r, [2026, 2027], 4)["cashflow"])
    assert wide["2027-03"]["dueUnsigned"] == 30_000_000 and wide["2027-04"]["dueUnsigned"] == 40_000_000
    one = _cols(_ex(r, [2026], 4)["cashflow"])
    assert one["2027-03"]["dueUnsigned"] == 30_000_000                # 15/03/2027 is FY 2026
    assert one["after"]["dueUnsigned"] == 40_000_000 + 5_000_000      # 15/04/2027 is FY 2027, outside the filter
    assert one["before"]["paid"] == 105_000_000 - 0   # 05/03/2026 is FY 2025 when FY starts in April


def test_cashflow_axis_has_no_gap_between_filtered_years(flows, data):
    db = SessionLocal()
    _add(db, "HD-C-3", data["a"]["code"], "draft", [(7_000_000, D(2026, 6, 10), None, None)])
    db.commit()
    db.close()
    cf = _ex(_report(), [2025, 2027], 1)["cashflow"]          # 36 months in a row: 2026 is on the axis
    cols = _cols(cf)
    assert cf["granularity"] == "quarter" and "quarterKey" not in cf["columns"][1]
    assert cols["2026-Q2"]["dueUnsigned"] == 7_000_000
    assert cols["after"]["dueUnsigned"] == 5_000_000            # only the 2029 instalment


def test_cashflow_quarters_past_24_months_and_coverage(flows):
    r = _report()
    cf = _ex(r, [2024, 2025, 2026, 2027], 1)["cashflow"]
    assert cf["granularity"] == "quarter" and len(cf["columns"]) == 16 + 3
    assert [c["label"] for c in cf["columns"][1:3]] == ["Q1/FY 2024", "Q2/FY 2024"]
    ten = _ex(r, list(range(2020, 2030)), 1)["cashflow"]
    assert len(ten["columns"]) == 43
    cov = cf["coverage"]
    assert (cov["items"], cov["itemsWithSchedule"], cov["scheduled"]) == (4, 2, 265_000_000)
    assert cov["budget"] == 1_868_000_000 and cov["pct"] == 14.2
    t = _ex(r, [2026], 1)["totals"]
    assert t["noContract"] == 2


def test_expiry_matrix_sums_match_quarters(data, editor):
    editor.post("/api/spend/opex", json=_opex(assets=[], title="Hết hạn rồi", vendorName="Dell", startDate="2025-11-02", endDate="2026-11-01",
                                              amountNet=10_000_000, vatPct=0))
    r = _report()
    m = r["expiryMatrix"]
    assert m["granularity"] == "month" and [c["key"] for c in m["columns"]][:3] == ["overdue", "2026-11", "2026-12"]
    assert m["totals"]["total"] == sum(g["total"] for g in r["expiringByQuarter"]) == 10_000_000 + 110_000_000 + 220_000_000
    assert m["totals"]["count"] == sum(g["count"] for g in r["expiringByQuarter"]) == 3
    assert m["totals"]["cells"][0] == {"count": 1, "total": 10_000_000}                 # overdue column
    assert [(x["group"], x["label"], x["count"], x["total"]) for x in m["rows"]] == [
        ("hw_warranty", "Bảo hành phần cứng", 2, 120_000_000), ("license", "License", 1, 220_000_000)]
    cell = {c["key"]: c for c in m["columns"]}
    i = list(cell).index("2026-12")
    assert m["rows"][0]["cells"][i] == {"count": 1, "total": 110_000_000}
    long = _report({"expiryFrom": "2026-11-01", "expiryTo": "2029-12-31"})["expiryMatrix"]
    long_q = _report({"expiryFrom": "2026-11-01", "expiryTo": "2029-12-31"})
    assert long["granularity"] == "quarter" and long["totals"]["total"] == sum(g["total"] for g in long_q["expiringByQuarter"]) > 340_000_000


def test_expiry_matrix_caps_columns_and_keeps_the_sum(data, editor):
    editor.post("/api/spend/opex", json=_opex(assets=[], title="Rất xa", vendorName="Dell", startDate="2041-01-01", endDate="2041-06-30",
                                              amountNet=10_000_000, vatPct=0))
    r = _report({"expiryFrom": "2026-11-01", "expiryTo": "2042-01-01"})
    m = r["expiryMatrix"]
    keys = [c["key"] for c in m["columns"]]
    assert m["granularity"] == "quarter" and len(keys) == 1 + 12 + 1 and keys[-1] == "after"
    assert m["totals"]["cells"][-1] == {"count": 1, "total": 10_000_000}                # the 2041 item
    assert m["totals"]["total"] == sum(g["total"] for g in r["expiringByQuarter"])
    assert m["totals"]["count"] == sum(g["count"] for g in r["expiringByQuarter"])


def test_budget_endpoint_fiscal_start_april_and_capex_counted_once(data, editor):
    db = SessionLocal()
    db.add(AppSetting(key="spend.fiscal_start_month", value="4"))
    pid = db.query(CapexProject.id).filter_by(code=data["capex"]["code"]).scalar()
    c = Contract(code="HD-CX-1", title="Hợp đồng dự án", capex_project_id=pid, status="draft", created_by="t")
    db.add(c)
    db.flush()
    for seq, due in enumerate([D(2027, 3, 31), D(2027, 4, 15)], 1):      # last day of FY 2026, first day of FY 2027
        db.add(ContractPayment(contract_id=c.id, seq=seq, title=f"Đợt {seq}", amount=10_000_000, due_date=due, created_by="t"))
    db.commit()
    db.close()
    ex = editor.post("/api/spend/reports/budget", json={"fiscalYears": [2025, 2026, 2027]}).json()["execution"]
    cols = _cols(ex["cashflow"])
    assert ex["cashflow"]["granularity"] == "quarter"
    assert (cols["2026-Q4"]["dueUnsigned"], cols["2027-Q1"]["dueUnsigned"]) == (10_000_000, 10_000_000)
    assert ex["cashflow"]["coverage"]["items"] == ex["totals"]["items"] and ex["totals"]["scheduled"] == 20_000_000
    assert ex["totals"]["contracts"] == 1                                # a two-item project: one line, one contract


def test_vendors_other_and_top3(data, editor):
    r = _report()
    assert r["vendorsOther"] == {"vendors": 0, "unassigned": 0, "total": 0} and r["top3SharePct"] == 100.0
    for i in range(9):          # 3 + 9 = 12 vendors: two fall outside the top 10
        editor.post("/api/spend/opex", json=_opex(assets=[], title=f"NCC {i}", vendorName=f"NCC-{i:02d}", amountNet=1_000_000, vatPct=0))
    db = SessionLocal()
    db.query(CapexItem).filter_by(description="Triển khai").update({"vendor_id": None})
    db.commit()
    db.close()
    r = _report()
    top = sum(v["total"] for v in r["topVendors"])
    assert len(r["topVendors"]) == 10 and r["vendorsOther"]["vendors"] == 2
    assert r["vendorsOther"]["unassigned"] == 108_000_000 and r["vendorsOther"]["total"] == 2_000_000 + 108_000_000
    assert top + r["vendorsOther"]["total"] == r["totals"]["total"]
    assert r["top3SharePct"] == round(sum(v["total"] for v in r["topVendors"][:3]) * 100.0 / r["totals"]["total"], 1)


def test_fiscal_years_span_is_capped_so_the_cashflow_axis_stays_short(editor):
    assert editor.post("/api/spend/reports/budget", json={"fiscalYears": [2000, 2100]}).status_code == 400
    assert editor.post("/api/spend/reports/budget", json={"fiscalYears": [2020, 2030]}).status_code == 400
    assert editor.post("/api/spend/reports/budget", json={"fiscalYears": [2020, 2029]}).status_code == 200


def test_expiry_dates_are_bounded_so_the_heatmap_axis_stays_short(editor):
    assert editor.post("/api/spend/reports/budget", json={"expiryTo": "9999-12-31"}).status_code == 400
    assert editor.post("/api/spend/reports/budget", json={"expiryFrom": "1999-12-31"}).status_code == 400
    assert editor.post("/api/spend/reports/budget", json={"expiryFrom": "2026-01-01", "expiryTo": "2100-12-31"}).status_code == 200


def test_item_scope_flag_and_exports_carry_schedule_over_lines(flows, data):
    import io
    from openpyxl import load_workbook
    from app import excel_spend, report_spend
    r = _report()
    ex = r["execution"]
    assert ex["itemScope"] is True
    over = {(i["kind"], i["code"]): i["over"] for i in ex["scheduleOverLines"]}
    assert over, "fixture has a contract schedule above the item budget"
    code = next(iter(over))[1]
    assert _report({"vendorIds": [1]})["execution"]["itemScope"] is False
    assert _report({"categoryIds": [_cat_id("LIC_FIREWALL")]})["execution"]["itemScope"] is False
    assert _report({"amountMin": 1})["execution"]["itemScope"] is False
    assert _report({"expiryFrom": "2026-01-01"})["execution"]["itemScope"] is True

    html = report_spend.render_budget_html(r, "test")
    assert code in html and "lịch đợt vượt giá trị" in html and "Lịch thanh toán" in html
    assert "THEO DÕI" in html or "CẢNH BÁO" in html or "VƯỢT NGƯỠNG" in html or "AN TOÀN" in html
    narrowed = report_spend.render_budget_html(_report({"amountMin": 1}), "test")
    assert "không in lịch thanh toán và đã trả" in narrowed

    wb = load_workbook(io.BytesIO(excel_spend.build_budget_xlsx(r, "test")))
    cells = [str(c.value) for row in wb["Tổng quan"].iter_rows() for c in row if c.value is not None]
    assert code in cells and "Hợp đồng có lịch đợt vượt giá trị" in cells and "Lịch thanh toán" in cells
    levels = [row[6].value for row in wb["Hết hạn theo quý"].iter_rows(min_row=1) if row[6].value in ("AN TOÀN", "THEO DÕI", "CẢNH BÁO", "VƯỢT NGƯỠNG")]
    assert levels
    narrow_wb = load_workbook(io.BytesIO(excel_spend.build_budget_xlsx(_report({"amountMin": 1}), "test")))
    assert "Lịch thanh toán" not in [str(c.value) for row in narrow_wb["Tổng quan"].iter_rows() for c in row]


def test_by_year_carries_scheduled_paid_only_under_item_scope_and_exports_skip_cashflow(flows, data):
    ex = _report()["execution"]
    sched = {e["fiscalYear"]: (e["scheduled"], e["paid"]) for e in ex["byYear"]}
    r = _report()
    assert {y["fiscalYear"]: (y["scheduled"], y["paid"]) for y in r["byYear"]} == {y: sched.get(y, (0, 0)) for y in (2026, 2027)}
    assert any(s for s, _ in sched.values()), "fixture has scheduled instalments"
    narrowed = _report({"amountMin": 1})
    assert all("scheduled" not in y and "paid" not in y for y in narrowed["byYear"])
    db = SessionLocal()
    try:
        from app.spend import report
        lean = report.build_budget_report(db, report.parse_filters(None, CFG, TODAY), CFG, TODAY, cashflow=False)
    finally:
        db.close()
    assert "cashflow" in ex and "cashflow" not in lean["execution"]
    assert lean["byYear"] == r["byYear"]
