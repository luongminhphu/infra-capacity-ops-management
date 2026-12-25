"""Bản vẽ mặt tủ PDF + mục mặt sàn / tổng hợp khu vực của Rack PDF / Excel (same dict as /api/racks)."""
import datetime as dt
import io
import time

import pdfplumber
from openpyxl import load_workbook

from app.racks import service
from app.racks.text import area_summary, floor_grids

from test_racks_api import _asset, clean  # noqa: F401,F811  (fixture)
from test_spend_opex import admin, app_  # noqa: F401,F811  (fixtures)


def _pages(content: bytes):
    with pdfplumber.open(io.BytesIO(content)) as pdf:
        return [p.extract_text() or "" for p in pdf.pages]


def _setup(admin):
    s1 = admin.post("/api/racks/sites", json={"code": "DC", "name": "Data Center"}).json()["id"]
    s2 = admin.post("/api/racks/sites", json={"code": "DR", "name": "Disaster"}).json()["id"]
    cage = admin.post("/api/racks/cages", json={"siteId": s1, "name": "CAGE-A", "rows": 1, "cols": 2}).json()["id"]
    r1 = admin.post("/api/racks", json={"name": "RK-ONE", "uCount": 42, "powerKw": 2, "siteId": s1, "cageId": cage, "gridRow": 1, "gridCol": 1}).json()["id"]
    r2 = admin.post("/api/racks", json={"name": "RK-TWO", "uCount": 42, "powerKw": 2, "siteId": s2}).json()["id"]
    a = _asset("svr-a", "SNA")
    assert admin.put(f"/api/racks/placement/{a}", json={"rackId": r1, "uStart": 5, "uHeight": 2, "powerW": 500}).status_code == 200
    assert admin.post(f"/api/racks/{r1}/items", json={"kind": "patch_panel", "label": "PP-01", "uStart": 10}).status_code == 200
    return s1, s2, r1, r2


def test_elevation_pdf_pages_filters_and_404(app_, admin, clean):
    s1, s2, r1, r2 = _setup(admin)
    resp = admin.get("/api/racks/elevation.pdf")
    assert resp.status_code == 200 and resp.content.startswith(b"%PDF")
    pages = _pages(resp.content)
    assert len(pages) == 2 and "RK-ONE" in pages[0] and "svr-a" in pages[0] and "PP-01" in pages[0] and "RK-TWO" in pages[1]
    one = _pages(admin.get(f"/api/racks/elevation.pdf?rack={r1}").content)
    assert len(one) == 1 and "RK-ONE" in one[0]
    site = _pages(admin.get(f"/api/racks/elevation.pdf?site={s2}").content)
    assert len(site) == 1 and "RK-TWO" in site[0] and "RK-ONE" not in site[0]
    assert admin.get("/api/racks/elevation.pdf?rack=999999").status_code == 404
    assert admin.get(f"/api/racks/elevation.pdf?site={s2}&rack={r1}").status_code == 404      # rack outside the site


def test_elevation_escapes_names(app_, admin, clean):
    from app.database import SessionLocal
    from app.report_rack_elevation import rack_page
    rid = admin.post("/api/racks", json={"name": "<script>x</script>", "uCount": 4}).json()["id"]
    a = _asset("<b>dev</b>", "SNX")
    admin.put(f"/api/racks/placement/{a}", json={"rackId": rid, "uStart": 1, "uHeight": 1, "powerW": 10})
    with SessionLocal() as db:
        html = rack_page(service.report(db, dt.datetime.utcnow())["racks"][0])
    assert "<script>" not in html and "<b>dev</b>" not in html and "&lt;script&gt;" in html


def test_area_summary_and_floor_strips(app_, admin, clean):
    from app.database import SessionLocal
    _setup(admin)
    with SessionLocal() as db:
        d = service.report(db, dt.datetime.utcnow())
    rows = {a["label"]: a for a in area_summary(d)}
    assert list(rows) == ["DC · CAGE-A", "Chưa xếp khu vực"]
    assert rows["DC · CAGE-A"]["racks"] == 1 and rows["DC · CAGE-A"]["usedU"] == 3 and rows["DC · CAGE-A"]["kw"] == 0.5
    assert rows["DC · CAGE-A"]["btuH"] == round(500 * 3.412) and rows["Chưa xếp khu vực"]["racks"] == 1
    g = floor_grids(d)[0]
    assert g["title"] == "DC · CAGE-A" and len(g["strips"]) == 1 and [r["name"] if r else None for r in g["strips"][0]["rows"][0][1]] == ["RK-ONE", None]
    wide = {**d, "cages": [{**d["cages"][0], "cols": 31}]}
    assert [len(s["cols"]) for s in floor_grids(wide)[0]["strips"]] == [15, 15, 1]


def test_rack_excel_new_sheets_and_pdf_sections(app_, admin, clean):
    _setup(admin)
    wb = load_workbook(io.BytesIO(admin.get("/api/racks/report.xlsx").content))
    area = [r for r in wb["Tổng hợp khu vực"].iter_rows(values_only=True) if r[0]]
    by = {r[0]: r for r in area}
    assert by["DC · CAGE-A"][1:4] == (1, 3, 42) and by["Chưa xếp khu vực"][1] == 1
    assert any("RK-ONE" in str(c) for r in wb["Sơ đồ mặt sàn"].iter_rows(values_only=True) for c in r)
    head = [r for r in wb["Rack"].iter_rows(values_only=True) if r[0] == "Rack"][0]
    assert head[12:] == ("Nhánh điện (% tải)", "Dự phòng A/B", "BTU/h", "kg", "Lý do")
    assert "Chỗ giữ" in wb.sheetnames
    text = "\n".join(_pages(admin.get("/api/racks/report.pdf").content))
    assert "Sơ đồ mặt sàn" in text and "Tổng hợp theo khu vực" in text and "Chưa xếp khu vực" in text


def test_reservation_sheet(app_, admin, clean):
    _s1, _s2, r1, _r2 = _setup(admin)
    until = (dt.date.today() + dt.timedelta(days=30)).isoformat()
    resp = admin.post(f"/api/racks/{r1}/reservations", json={"uStart": 20, "uHeight": 2, "face": "full", "powerW": 300, "project": "PRJ-X", "until": until})
    assert resp.status_code == 200, resp.text
    wb = load_workbook(io.BytesIO(admin.get("/api/racks/report.xlsx").content))
    rows = [r for r in wb["Chỗ giữ"].iter_rows(values_only=True) if r[0] == "RK-ONE"]
    assert len(rows) == 1 and rows[0][1] == "U20–21" and rows[0][5] == "PRJ-X" and rows[0][8] == "Còn hạn"


def test_elevation_time_on_demo(app_, admin, clean):
    from app.database import SessionLocal
    from app.report_rack_elevation import build
    s = [admin.post("/api/racks", json={"name": f"T-{i:02d}", "uCount": 42, "powerKw": 5}).json()["id"] for i in range(10)]
    for i, rid in enumerate(s):
        for k in range(8):
            a = _asset(f"dev-{i}-{k}", f"SN{i}-{k}")
            admin.put(f"/api/racks/placement/{a}", json={"rackId": rid, "uStart": 1 + 4 * k, "uHeight": 2, "powerW": 200})
    with SessionLocal() as db:
        d = service.report(db, dt.datetime.utcnow())
    t = time.time()
    pdf = build(d)
    print(f"elevation 10 racks: {time.time() - t:.2f}s")
    assert len(_pages(pdf)) == 10


def test_elevation_60u_one_page_and_legend(app_, admin, clean):
    rid = admin.post("/api/racks", json={"name": "RK-60", "uCount": 60, "powerKw": 5}).json()["id"]
    for k in range(10):
        a = _asset(f"d60-{k}", f"SN60-{k}")
        admin.put(f"/api/racks/placement/{a}", json={"rackId": rid, "uStart": 1 + 6 * k, "uHeight": 2, "powerW": 100})
    pages = _pages(admin.get(f"/api/racks/elevation.pdf?rack={rid}").content)
    assert len(pages) == 1 and "BTU/h" in pages[0] and "Giữ chỗ" in pages[0]


def test_rack_pdf_excel_feed_btu_held(app_, admin, clean):
    _s1, _s2, r1, _r2 = _setup(admin)
    until = (dt.date.today() + dt.timedelta(days=30)).isoformat()
    admin.post(f"/api/racks/{r1}/reservations", json={"uStart": 20, "uHeight": 2, "face": "full", "powerW": 300, "project": "PRJ-X", "until": until})
    text = "\n".join(_pages(admin.get("/api/racks/report.pdf").content))
    assert "Nhánh" in text and "BTU/h" in text and "7. Chỗ giữ" in text and "PRJ-X" in text
    wb = load_workbook(io.BytesIO(admin.get("/api/racks/report.xlsx").content))
    head = [r for r in wb["Thiết bị"].iter_rows(values_only=True) if r[0] == "Rack"][0]
    assert "Nhánh" in head
