"""Mô phỏng sự cố, PDF / Excel (report_outage.py, excel_outage.py, routers/outage.py): same query and numbers as GET /api/outage."""
import io
import re

import pdfplumber
from openpyxl import load_workbook

from app import report_outage
from test_outage_api import get, world  # noqa: F401,F811  (fixture + helper)
from test_owner_access import owners  # noqa: F401  (fixture)
from test_spend_opex import _login, admin, app_  # noqa: F401  (fixtures)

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
    assert f"{report_outage._vn(page['kpi']['totalCost'])} đ" in text and f"{total}" in text
    x = admin.get("/api/outage/report.xlsx", params={**Q, **at})
    assert x.status_code == 200 and "spreadsheetml" in x.headers["content-type"]
    wb = load_workbook(io.BytesIO(x.content))
    assert wb.sheetnames == ["Tóm tắt", "Hệ thống", "Kịch bản", "VM", "Dữ liệu tắt"]
    rows = list(wb["VM"].iter_rows(values_only=True))
    assert any(row[:3] == ("VM", "IP", "vCenter") for row in rows)
    names = {row[0]: row[1] for row in rows if row[0] and str(row[1] or "").startswith("10.1.0.")}
    assert names == {v["vm"]: v["ip"] for v in page["vms"]}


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
