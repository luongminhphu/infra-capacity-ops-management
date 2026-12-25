"""Mô phỏng sự cố, PDF / Excel (report_outage.py, excel_outage.py, routers/outage.py): same query and numbers as GET /api/outage."""
import io
import re

import pdfplumber
from openpyxl import load_workbook

from app import report_outage
from pdf_fill import page_fill
from test_outage_api import get, world  # noqa: F401,F811  (fixture + helper)
from test_owner_access import owners  # noqa: F401  (fixture)
from test_spend_opex import _login, admin, app_  # noqa: F401  (fixtures)
import pytest

pytestmark = pytest.mark.slow       # PDF layout tests: skipped on pull requests (backend/pytest.ini)

Q = {"t": "cluster:vc-acc:PRD"}


def _pdf_text(body: bytes) -> str:
    with pdfplumber.open(io.BytesIO(body)) as pdf:
        return re.sub(r"\s+", " ", " ".join(p.extract_text() or "" for p in pdf.pages))


def test_downloads_match_the_page(world, admin):  # noqa: F811
    page = get(admin, **Q).json()
    at = {"at": page["at"]}                                                        # fixed instant: same numbers in every file
    r = admin.get("/api/outage/report.pdf", params={**Q, **at})
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")
    text = _pdf_text(r.content)
    assert "Kịch bản phục hồi" in text and "Phụ lục VM" in text
    assert report_outage.headline(page) in text
    total = sum(page["kpi"]["vmStates"].values())
    assert total == len(page["vms"]) > 0
    assert page["kpi"]["totalCost"] == 0 and page["kpi"]["costMissing"] == total and f"{total} VM chưa có đơn giá" in text and f"{total}" in text
    x = admin.get("/api/outage/report.xlsx", params={**Q, **at})
    assert x.status_code == 200 and "spreadsheetml" in x.headers["content-type"]
    wb = load_workbook(io.BytesIO(x.content))
    assert wb.sheetnames == ["Tóm tắt", "Hệ thống", "Kịch bản", "VM", "Dữ liệu tắt"]
    rows = list(wb["VM"].iter_rows(values_only=True))
    assert any(row[:3] == ("VM", "IP", "vCenter") for row in rows)
    names = {row[0]: row[1] for row in rows if row[0] and str(row[1] or "").startswith("10.1.0.")}
    assert names == {v["vm"]: v["ip"] for v in page["vms"]}


def test_headline_never_says_all_when_data_is_lost():
    d = {"kpi": {"recoveryHours": 6.0, "lostVms": 2}, "systems": [],
         "vms": [{"state": "restore", "downHours": 5.5}, {"state": "ha", "downHours": 0.1}, {"state": "lost", "downHours": 72.0}, {"state": "lost", "downHours": 72.0}]}
    assert report_outage.headline(d) == "Sau 5,5 giờ chỉ chạy lại được 2 / 4 VM; 2 VM mất hẳn dữ liệu. 0 hệ thống vượt RTO."
    d["vms"] = d["vms"][2:]
    assert report_outage.headline(d).startswith("Không VM nào chạy lại được; 2 VM mất hẳn dữ liệu.")
    d["kpi"]["lostVms"] = 0
    assert report_outage.headline(d).startswith("Mất 6,0 giờ để chạy lại toàn bộ.")


def test_bad_target(world, admin):  # noqa: F811
    for ext in ("pdf", "xlsx"):
        assert admin.get(f"/api/outage/report.{ext}", params={"t": "bogus:x"}).status_code == 422
        assert admin.get(f"/api/outage/report.{ext}").status_code == 422


def test_owner_scope_is_forbidden(world, app_, owners):  # noqa: F811
    c = _login(app_, "owner.a@corp.example")
    for ext in ("pdf", "xlsx"):
        assert c.get(f"/api/outage/report.{ext}", params=Q).status_code == 403


def test_html_is_escaped(world, admin):  # noqa: F811
    d = get(admin, **Q).json()
    d["systems"][0]["system"] = d["vms"][0]["system"] = "<script>alert(1)</script>"
    d["vms"][0]["vm"] = "<img src=x>"
    html = report_outage.render_html(d, "<b>u</b>")
    assert "<script>" not in html and "<img src=x>" not in html and "<b>u</b>" not in html
    assert "&lt;script&gt;" in html


def test_target_labels_and_chart_reaches_repair_time():
    assert report_outage.target_label("datastore:vc-acc:DS:1") == "Datastore DS:1 (vc-acc)"
    assert report_outage.target_label("host:vc:esx-p1") == "Host esx-p1 (vc)"
    assert report_outage.target_label("site:DC") == "Site DC" and report_outage.target_label("bogus") == "bogus"
    d = {"kpi": {"vmStates": {"ha": 1, "restore_local": 0, "restore_dr": 0, "wait_repair": 1, "lost": 0}}, "params": {"rto": "4,8,24,72", "repairHours": 72},
         "timeline": [{"minute": 0, "running": 0}, {"minute": 300, "running": 1}]}
    svg = report_outage.timeline_svg(d)
    assert "Chờ sửa: 72,0 giờ" in svg and "72 giờ" in svg                       # x axis runs past the 8 h RTO, not cut there


def test_every_page_but_the_last_is_filled(world, admin):  # noqa: F811
    for q in (Q, {"t": "host:vc-acc:esx-p1"}):
        page = get(admin, **q).json()
        fills = page_fill(report_outage.build_pdf(page, "u"), 18, 14)
        assert len(fills) >= 2 and all(f >= 0.85 for f in fills[:-1]), fills


def test_cascade_and_gantt():
    d = {"kpi": {"vmStates": {"ha": 2, "restore_local": 0, "restore_dr": 1, "wait_repair": 0, "lost": 3}}, "targets": ["site:DC"],
         "deadHosts": ["a"], "deadDatastores": [], "deadArrays": [], "deadUnits": []}
    svg = report_outage.cascade_svg(d)
    assert "Site DC" in svg and "1 host" in svg and "6 VM ngừng" in svg and "3 VM" in svg
    assert report_outage.gantt_svg(None, 5, 10) == "—" and 'width="55.0"' in report_outage.gantt_svg(0, 330, 660, 110)


def test_cost_is_unknown_not_zero_when_no_unit_price_exists():
    k = {"vmStates": {"ha": 1, "restore_local": 0, "restore_dr": 0, "wait_repair": 0, "lost": 0}, "totalCost": 0, "slaBreached": 0}
    cost = lambda missing: dict((a, (b, c)) for a, b, c in report_outage.kpi_rows({"kpi": {**k, "costMissing": missing}, "coverage": {"poweredOnVms": 1}}))["Chi phí hạ tầng ước tính"]  # noqa: E731
    assert cost(1) == ("—", "1 VM chưa có đơn giá") and cost(0)[0].startswith("0")
