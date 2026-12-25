"""Budget report: concrete numbers, and the web JSON, Excel and PDF showing the same totals."""
import datetime as dt
import io
import json

import pytest
from openpyxl import load_workbook

from app import report_spend
from app.database import SessionLocal
from app.spend import report
from app.spend.settings import SpendSettings

from test_spend_opex import _cat_id, _login, _opex, admin, app_, editor  # noqa: F401  (fixtures)

TODAY = dt.date(2026, 11, 14)
CFG = SpendSettings(fiscal_start_month=1)


@pytest.fixture()
def data(app_, editor):
    """2 active + 1 stopped Opex in FY2026, 1 planned in FY2027, an approved Capex (FY2027) and a draft one."""
    approver = _login(app_, "approver1")
    mk = lambda **kw: editor.post("/api/spend/opex", json=_opex(assets=[], **kw)).json()  # noqa: E731
    a = mk(title="Bảo hành Dell R750", vendorName="Dell", startDate="2026-01-01", endDate="2026-12-31", amountNet=100_000_000)
    b = mk(categoryId=_cat_id("LIC_FIREWALL"), title="License FortiGate", vendorName="FPT", startDate="2026-03-01",
           endDate="2027-02-28", amountNet=200_000_000)
    c = mk(title="Thiết bị đã thanh lý", vendorName="HPE", startDate="2026-01-01", endDate="2026-12-31", amountNet=50_000_000)
    editor.post(f"/api/spend/opex/{c['code']}/stop", json={"reason": "Thanh lý"})
    d = mk(categoryId=_cat_id("LIC_VMWARE"), title="VMware VCF", vendorName="Broadcom", startDate="2027-06-01",
           endDate="2028-05-31", amountNet=300_000_000, status="planned")
    p = editor.post("/api/spend/capex", json={"name": "Cụm PROD", "fiscalYear": 2027, "goLiveDate": "2027-01-15", "items": [
        {"categoryId": _cat_id("HW_SERVER"), "description": "4 máy chủ", "vendorName": "Dell", "amountNet": 1_000_000_000,
         "vatPct": 10, "coverageYears": 1},
        {"categoryId": _cat_id("OTHER"), "description": "Triển khai", "vendorName": "FPT", "amountNet": 100_000_000,
         "vatPct": 8, "coverageYears": 0}]}).json()
    approver.post(f"/api/spend/capex/{p['code']}/status", json={"status": "approved"})
    editor.post("/api/spend/capex", json={"name": "Đề xuất DR", "fiscalYear": 2027, "items": [
        {"categoryId": _cat_id("OTHER"), "description": "Site DR", "vendorName": "FPT", "amountNet": 500_000_000}]})
    return {"a": a, "b": b, "c": c, "d": d, "capex": p}


def _report(filters=None):
    db = SessionLocal()
    try:
        return report.build_budget_report(db, report.parse_filters(filters, CFG, TODAY), CFG, TODAY)
    finally:
        db.close()


def test_totals_by_year_category_vendor(data):
    r = _report()
    assert r["filters"]["fiscalYears"] == [2026, 2027]
    assert r["totals"] == {"total": 1_730_950_820, "opex": 522_950_820, "capex": 1_208_000_000, "net": 1_575_409_836,
                           "count": 6, "vendorCount": 3}     # NS-3: VMware VCF (06/2027–05/2028) counts only its FY 2027 part; FortiGate is two rows
    assert r["byYear"] == [{"fiscalYear": 2026, "opex": 294_438_356, "capex": 0, "total": 294_438_356, "scheduled": 0, "paid": 0},
                           {"fiscalYear": 2027, "opex": 228_512_464, "capex": 1_208_000_000, "total": 1_436_512_464,
                            "scheduled": 0, "paid": 0}]
    assert r["compare"]["deltaPct"] == 387.9 and r["compare"]["inFilter"]
    assert [(c["category"], c["total"]) for c in r["byCategory"]] == [
        ("Bảo hành máy chủ", 1_210_000_000), ("License firewall", 220_000_000), ("License VMware", 192_950_820), ("Khác", 108_000_000)]
    assert r["byCategory"][0]["sharePct"] == 69.9
    assert [(v["vendor"], v["total"]) for v in r["topVendors"]] == [("Dell", 1_210_000_000), ("FPT", 328_000_000), ("Broadcom", 192_950_820)]
    assert r["headline"] == "Ngân sách FY 2027: 228.512.464 đ Opex (-22,4% so với FY 2026); 1.208.000.000 đ Capex."
    # next year empty under the filter: no "giảm 100%" conclusion
    fw = _report({"kind": "opex", "categoryIds": [_cat_id("HW_SERVER")]})   # FortiGate now has a FY 2027 part
    assert fw["headline"].startswith("Chưa có Opex / Capex nào cho FY 2027") and "giảm" not in fw["headline"]


def test_expiring_by_fiscal_quarter_and_decisions(data):
    r = _report()
    assert [(g["label"], g["count"], g["total"]) for g in r["expiringByQuarter"]] == [
        ("Q4/FY 2026", 1, 110_000_000), ("Q1/FY 2027", 1, 220_000_000)]
    assert r["expiringByQuarter"][0]["items"][0]["daysLeft"] == 47
    assert [(d["cls"], d["amount"]) for d in r["decisions"]] == [("bad", 110_000_000), ("warn", 192_950_820)]
    assert {i["status"] for g in r["expiringByQuarter"] for i in g["items"]} <= {"planned", "active"}      # the "N đang hiệu lực, N dự kiến" split reads it
    # Fiscal year starting in April: 31/12/2026 is Q3 of FY 2026, 28/02/2027 Q4 of FY 2026.
    q = report.fiscal_quarter
    assert q(dt.date(2026, 12, 31), 4)["label"] == "Q3/FY 2026" and q(dt.date(2027, 2, 28), 4)["label"] == "Q4/FY 2026"
    assert q(dt.date(2027, 4, 1), 4)["label"] == "Q1/FY 2027"


def test_expiring_includes_a_term_that_started_last_fiscal_year(data, editor):
    """FY 2025 item (01/12/2025 → 30/11/2026) expires in 16 days: it is outside the year filter (2026, 2027) but must be
    in the expiring list and the decisions; the totals by year stay on the filtered years."""
    editor.post("/api/spend/opex", json=_opex(assets=[], title="Hỗ trợ SAN", vendorName="HPE", startDate="2025-12-01",
                                              endDate="2026-11-30", amountNet=100_000_000))
    r = _report()
    items = [i for g in r["expiringByQuarter"] for i in g["items"]]
    old = next(i for i in items if i["title"] == "Hỗ trợ SAN")
    assert old["daysLeft"] == 16
    assert r["decisions"][0]["cls"] == "bad" and r["decisions"][0]["amount"] == 220_000_000      # 110 + 110 triệu (whole items)
    assert r["totals"]["opex"] == 623_608_354         # + 334/365 of 110 triệu: its 31 days of FY 2025 are not counted


def test_filters(data):
    assert _report({"kind": "opex"})["totals"]["total"] == 522_950_820
    assert _report({"kind": "capex", "capexStatuses": ["draft", "approved"]})["totals"]["capex"] == 1_758_000_000
    assert _report({"opexStatuses": ["stopped"], "kind": "opex"})["totals"]["total"] == 55_000_000
    assert _report({"categoryIds": [_cat_id("LIC_FIREWALL")]})["totals"]["total"] == 220_000_000
    assert _report({"amountMin": 200_000_000, "amountMax": 400_000_000})["totals"]["count"] == 3   # by the whole item: 220M (two year rows) + 330M (one row)
    r = _report({"expiryFrom": "2026-12-01", "expiryTo": "2027-03-31"})                              # capex left out
    assert r["totals"]["total"] == 330_000_000 and r["totals"]["capex"] == 0
    fc = _report({"fiscalYears": [2026, 2027, 2028]})["fromCapex"]
    assert fc["count"] == 1 and fc["total"] == 158_688_525 and fc["byYear"] == [{"fiscalYear": 2028, "total": 158_688_525}]
    # 15/01/2028–14/01/2029: 352 of 366 days fall in FY 2028
    with pytest.raises(report.FilterError):
        report.parse_filters({"kind": "x"}, CFG, TODAY)
    with pytest.raises(report.FilterError):
        report.parse_filters({"amountMin": 5, "amountMax": 1}, CFG, TODAY)


def test_web_excel_pdf_show_the_same_numbers(data, editor):
    body = {"fiscalYears": [2026, 2027, 2028]}
    j = editor.post("/api/spend/reports/budget", json=body)
    assert j.status_code == 200, j.text
    j = j.json()
    x = editor.post("/api/spend/reports/budget.xlsx", json=body)
    assert x.status_code == 200 and x.headers["content-type"].startswith("application/vnd.openxmlformats")
    wb = load_workbook(io.BytesIO(x.content))
    ws = wb["Chi tiết"]
    head = [c.value for c in ws[4]]          # rows 1-2: title band, row 4: header
    col = head.index("Sau VAT") + 1
    detail = [ws.cell(row=r, column=col).value for r in range(5, ws.max_row + 1)]
    assert len(detail) == j["totals"]["count"] == j["rowsTotal"] and sum(detail) == j["totals"]["total"]
    years = {ws.cell(row=r, column=1).value: ws.cell(row=r, column=4).value for r in range(1, wb["Tổng quan"].max_row + 1)
             for ws in [wb["Tổng quan"]] if isinstance(ws.cell(row=r, column=1).value, int)}
    assert years == {y["fiscalYear"]: y["total"] for y in j["byYear"]}
    html = report_spend.render_budget_html(_report(body), "FY 2026, 2027, 2028")
    assert report_spend.money_vn(j["totals"]["total"]) in html
    for y in j["byYear"]:
        assert report_spend.money_vn(y["total"]) in html
    p = editor.get("/api/spend/reports/budget.pdf?filters=" + json.dumps(body))
    assert p.status_code == 200 and p.content[:5] == b"%PDF-"


def test_formula_injection_and_escaping(data, editor):
    editor.post("/api/spend/opex", json=_opex(assets=[], title='=HYPERLINK("http://evil","x")', vendorName="<b>NCC</b>",
                                              startDate="2026-01-01", endDate="2026-12-31"))
    x = editor.post("/api/spend/reports/budget.xlsx", json={})
    ws = load_workbook(io.BytesIO(x.content))["Chi tiết"]
    cells = [c for row in ws.iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("=HYPERLINK")]
    assert cells and all(c.data_type == "s" for c in cells)
    html = report_spend.render_budget_html(_report(), "x")
    assert "<b>NCC</b>" not in html and "&lt;b&gt;NCC&lt;/b&gt;" in html


def test_saved_filters_private_unless_shared(app_, editor):
    viewer = _login(app_, "viewer1")
    r = editor.post("/api/spend/reports/filters", json={"name": "Ngân sách HW", "filters": {"kind": "opex", "fiscalYears": [2027]}})
    assert r.status_code == 200 and r.json()["filters"]["kind"] == "opex"
    assert viewer.get("/api/spend/reports/filters").json() == []
    assert viewer.delete(f"/api/spend/reports/filters/{r.json()['id']}").status_code == 404
    editor.post("/api/spend/reports/filters", json={"name": "Ngân sách HW", "filters": {"kind": "opex"}, "shared": True})
    assert [f["name"] for f in viewer.get("/api/spend/reports/filters").json()] == ["Ngân sách HW"]
    assert editor.post("/api/spend/reports/filters", json={"name": "x", "filters": {"kind": "bad"}}).status_code == 400
    assert editor.delete(f"/api/spend/reports/filters/{r.json()['id']}").status_code == 200
    assert _login(app_, "nobody1").post("/api/spend/reports/budget", json={}).status_code == 403


def _fy(year, opex, capex):
    return {"fiscalYear": year, "opex": opex, "capex": capex, "total": opex + capex}


def test_compare_is_like_for_like():
    c = report._compare(_fy(2026, 1_000_000_000, 500_000_000), _fy(2027, 1_100_000_000, 0), True)
    assert c["deltaOpexPct"] == 10.0 and c["deltaCapexPct"] is None and c["deltaPct"] == -26.7
    assert c["deltaText"] == "Opex +10,0% · chưa có Capex"
    h = report._headline_compare(c)
    assert "1.100.000.000" in h and "(+10,0% so với FY 2026)" in h and "chưa có Capex (FY 2026: 500.000.000" in h and "-100" not in h
    c = report._compare(_fy(2026, 1_000_000_000, 500_000_000), _fy(2027, 1_100_000_000, 250_000_000), True)
    assert c["deltaCapexPct"] == -50.0 and c["deltaText"] == "Opex +10,0% · Capex -50,0%"
    assert "250.000.000" in report._headline_compare(c) and "Capex (-50,0%)" in report._headline_compare(c)


def test_compare_text_in_excel_pdf_and_headline(data, editor):
    body = {"fiscalYears": [2026, 2027]}
    r = _report(body)
    c = r["compare"]
    assert c["deltaText"].startswith("Opex ") and ("chưa có Capex" not in c["deltaText"])   # FY2027 has approved Capex
    assert "so với FY 2026" in r["headline"]
    x = editor.post("/api/spend/reports/budget.xlsx", json=body)
    ws = load_workbook(io.BytesIO(x.content))["Tổng quan"]
    assert any(c["deltaText"] in str(cell.value) for row in ws.iter_rows(min_row=1, max_row=6) for cell in row if cell.value)
    assert c["deltaText"] in report_spend.render_budget_html(r, "FY 2026, 2027")
