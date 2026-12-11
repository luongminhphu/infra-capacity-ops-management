"""N0b-2b: Flex Appliance PDF / Excel (report_flex.py, excel_flex.py) — same numbers as flex.service.report."""
import io

import pdfplumber
from openpyxl import load_workbook

from app import report_flex
from app.flex.models import FlexNode
from test_flex_service import KEY, db  # noqa: F401  (fixture)
from test_spend_opex import admin, app_  # noqa: F401  (fixtures)

SHEETS = ["Tổng quan", "Vấn đề", "Linh kiện", "Volume", "Instance", "Disk pool"]


def _text(content: bytes) -> str:
    with pdfplumber.open(io.BytesIO(content)) as pdf:
        return "\n".join(p.extract_text() or "" for p in pdf.pages)


def test_pdf_demo(db, admin):
    r = admin.get("/api/flex/report.pdf", params={"source": KEY})
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/pdf")
    assert "ICO_Flex_Appliance_" in r.headers["content-disposition"]
    t = _text(r.content)
    assert "Power Supply 2" in t and "VƯỢT NGƯỠNG" in t and "linh kiện bình thường" in t and "không cho biết phần đã dùng" in t


def test_xlsx_demo(db, admin):
    r = admin.get("/api/flex/report.xlsx", params={"source": KEY})
    assert r.status_code == 200
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == SHEETS
    rows = lambda name: [r for r in wb[name].iter_rows(values_only=True) if r[0] == "Flex test"]  # noqa: E731
    assert len(rows("Vấn đề")) == 2
    ov = rows("Tổng quan")[0]
    assert ov[2] == 62.0 and isinstance(ov[3], (int, float))
    assert all(r[2] for r in rows("Instance")) and rows("Instance")


def test_no_source(app_, admin):
    for ext in ("pdf", "xlsx"):
        assert admin.get(f"/api/flex/report.{ext}", params={"source": "khong-co"}).status_code == 200
    assert "Chưa khai nguồn Flex Appliance" in _text(admin.get("/api/flex/report.pdf", params={"source": "khong-co"}).content)


def test_escape(db):
    n = db.query(FlexNode).one()
    n.name = "<script>alert(1)</script>"
    db.commit()
    from app.flex import service
    from app.timeutil import iso_tree
    html = report_flex.render_html(iso_tree(service.report(db, KEY)), "<b>u</b>")
    assert "<script>" not in html and "&lt;script&gt;" in html and "<b>u</b>" not in html
