"""Procurement M-04: PDF "Tờ trình kế hoạch mua sắm" + Excel BOM / Dự toán / Thiết bị, built from procurement/dossier.build."""
import io
import os

import pdfplumber
from openpyxl import load_workbook

from app import excel_procurement, report_procurement as rp
from app.procurement import dossier
from pdf_fill import page_fill
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)
from test_procurement_dossier import CAP_NODES, TODAY, UNIT, _world
from test_spend_opex import admin, app_, _login  # noqa: F401  (fixtures)
import pytest

pytestmark = pytest.mark.slow       # PDF layout tests: skipped on pull requests (backend/pytest.ini)

DUMP = os.environ.get("PROC_PDF_OUT")           # set to a folder to keep the PDFs for a look


def _text(pdf: bytes) -> str:
    with pdfplumber.open(io.BytesIO(pdf)) as p:
        return "\n".join(pg.extract_text() or "" for pg in p.pages)


def _flat(s: str) -> str:
    return " ".join(s.split())


def _dump(name: str, pdf: bytes) -> None:
    if DUMP:
        open(f"{DUMP}/{name}.pdf", "wb").write(pdf)


def _full(pdf: bytes) -> list:
    return [round(f, 2) for f in page_fill(pdf)]


def test_pdf_numbers_match_the_dossier_and_pages_are_full(db):  # noqa: F811
    p, lines, _ = _world(db)
    d = dossier.build(db, p, today=TODAY)
    pdf = rp.build_pdf(d, "tester")
    _dump("demo", pdf)
    text = _flat(_text(pdf))
    assert "Tờ trình kế hoạch mua sắm năm 2027" in text and "KH-2027-v1" in text and "Nháp" in text
    assert f"Cần báo giá: {rp._need_count(d)} dòng" in text and rp._need_count(d) > 0
    for it in d["items"]:
        assert it["title"] in text
        assert rp.money_vn(it["amountNet"]) in text and rp.money_vn(it["amountGross"]) in text
    assert rp.money_vn(sum(i["amountNet"] for i in d["items"])) in text
    assert rp.money_vn(CAP_NODES * UNIT) in text                              # capacity item = BOM total
    assert "Phụ lục A. BOM host mở rộng" in text and "Phụ lục B. Danh sách thiết bị" in text
    assert "PROD +3 host" in text and "PROD CPU" in rp.render_html(d, "t")                             # before / after figure of the cluster
    fills = _full(pdf)
    assert all(f >= 0.85 for f in fills[:-1]) and (len(fills) > 1 or fills[0] >= 0.85), fills


def test_escape_and_empty_plan(db):  # noqa: F811
    p, lines, _ = _world(db)
    lines["capacity"].title = "<script>alert(1)</script> Mở rộng"
    lines["replace0"].title = '<img src="http://evil.example/x.png">'
    db.commit()
    d = dossier.build(db, p, today=TODAY)
    d["items"][0]["bom"]["lines"][0]["desc"] = "<b>x</b>&<script>"
    html = rp.render_html(d, "<i>u</i>")
    assert "<script>" not in html and "<img src" not in html and "<i>u</i>" not in html
    assert "&lt;script&gt;" in html
    _dump("escape", rp.build_pdf(d, "u"))
    for l in lines.values():
        l.included = False
    db.commit()
    empty = dossier.build(db, p, today=TODAY)
    pdf = rp.build_pdf(empty, "tester")
    _dump("empty", pdf)
    assert "chưa có dòng nào" in _flat(_text(pdf)) and len(_full(pdf)) == 1


def test_many_rows_split_across_pages_and_cap(db):  # noqa: F811
    p, lines, _ = _world(db)
    d = dossier.build(db, p, today=TODAY)
    it = next(i for i in d["items"] if i["key"] == "replace")
    it["lines"] = it["lines"] * 8                                              # 16 lines: capped at 10, the rest summed
    bom = next(i["bom"] for i in d["items"] if i.get("bom"))
    bom["lines"] = bom["lines"] * 20                                            # 60 BOM lines -> 40 + "xem Excel"
    it["lines"][0]["devices"] = [{"serial": f"S{n}", "model": "R750", "acquiredOn": "2019-01-01", "age": "7 năm"} for n in range(70)]
    pdf = rp.build_pdf(d, "tester")
    _dump("long", pdf)
    text = _flat(_text(pdf))
    assert "6 dòng còn lại" in text and "dòng còn lại — xem Excel" in text and "thiết bị còn lại — xem sheet Thiết bị" in text
    fills = _full(pdf)
    assert len(fills) >= 3 and all(f >= 0.85 for f in fills[:-1]), fills


def test_excel_bom_formulas_and_estimate_sheet(db):  # noqa: F811
    p, lines, _ = _world(db)
    d = dossier.build(db, p, today=TODAY)
    wb = load_workbook(io.BytesIO(excel_procurement.build_xlsx(d, "tester")))
    assert wb.sheetnames[0] == "BOM" and "Dự toán" in wb.sheetnames and "Thiết bị" in wb.sheetnames
    bom = wb["BOM"]
    assert any(isinstance(c.value, str) and c.value.startswith("=SUM(") for r in bom.iter_rows() for c in r)
    est = wb["Dự toán"]
    vals = [[c.value for c in r] for r in est.iter_rows()]
    body = [r for r in vals if r[0] in {i["title"] for i in d["items"]}]
    assert sorted(r[3] for r in body) == sorted(l["amountNet"] for i in d["items"] for l in i["lines"])
    assert any(isinstance(c.value, str) and c.value.startswith("=SUM(") for r in est.iter_rows() for c in r)
    # no standard configuration -> only Dự toán (+ Thiết bị)
    for i in d["items"]:
        i["bom"] = None
    wb2 = load_workbook(io.BytesIO(excel_procurement.build_xlsx(d, "tester")))
    assert wb2.sheetnames == ["Dự toán", "Thiết bị"]


def test_routes_permissions_and_files(app_, admin):  # noqa: F811
    from test_procurement_dossier import _app_world, _cleanup
    pid, _ids = _app_world()
    try:
        assert _login(app_, "nobody1").get(f"/api/spend/plans/{pid}/dossier.pdf").status_code == 403
        assert _login(app_, "nobody1").get(f"/api/spend/plans/{pid}/dossier-bom.xlsx").status_code == 403
        v = _login(app_, "viewer1")
        r = v.get(f"/api/spend/plans/{pid}/dossier.pdf")
        assert r.status_code == 200 and r.content.startswith(b"%PDF") and "attachment" in r.headers["content-disposition"]
        x = v.get(f"/api/spend/plans/{pid}/dossier-bom.xlsx")
        assert x.status_code == 200 and x.content[:2] == b"PK"
        assert v.get("/api/spend/plans/999999/dossier.pdf").status_code == 404
    finally:
        _cleanup()
