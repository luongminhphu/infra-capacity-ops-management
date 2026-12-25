"""Biên bản kiểm kê tài sản Data Center (KK): the lines are exactly the chosen devices in use, nothing about warranty / Opex / level, the
signature block is never cut, PDF and Excel carry the same lines."""
import datetime as dt
import io

import pdfplumber
import pytest
from openpyxl import load_workbook

from app import dc_assets, report_dc_inventory as form
from app.database import SessionLocal
from app.models import AuditLog, DcAsset

from pdf_fill import page_fill
from test_dc_catalog import _add
from test_racks_api import clean  # noqa: F401,F811  (fixture)
from test_spend_opex import admin, app_  # noqa: F401,F811  (fixtures)

FRAME = {"numbered": True, "code": "ITD-BM-TS-01", "version": "0.1", "classification": "HẠN CHẾ", "logo": None}
URL = "/api/assets/dc/inventory-form."


def _item(i, **k):
    return {"id": i, "removed": False, "component": False, "parentId": None, "slot": None, "siteCode": "DC", "siteFrom": "rack", "rackId": 1, "rackName": "A1", "uStart": 1,
            "uHeight": 1, "location": None, "deviceId": f"dev-{i}", "assetTag": f"TS-{i}", "serial": f"SN{i}", "brand": "Dell", "model": "R760", "qty": 1, **k}


def _build(items, ids=None, **k):
    a = {"filters": "", "period": "", "date": None, "by": "A", **k}
    return form.build({"items": items, "today": "2026-12-26"}, {x["id"] for x in items} if ids is None else ids, **a)


def _lines(d):
    return [x for xs in d["groups"].values() for x in xs]


def test_order_place_and_groups():
    d = _build([_item(1, rackName="A10", uStart=5), _item(2, rackName="A2", uStart=3), _item(3, rackName="A2", uStart=20, uHeight=2), _item(4, siteCode=None, rackId=None),
                _item(5, siteCode="HO", rackId=None, siteFrom="device", location="Kho tầng 2", qty=24), _item(6, siteCode="HO", rackId=None, siteFrom="location", location="HO")])
    assert list(d["groups"]) == ["DC", "HO", "Chưa rõ"]
    assert [(x["no"], x["id"], x["place"]) for x in _lines(d)] == [(1, 3, "A2 · U20–21"), (2, 2, "A2 · U3"), (3, 1, "A10 · U5"), (4, 5, "Kho tầng 2"), (5, 6, ""), (6, 4, "")]
    assert (d["rows"], d["qty"]) == (6, 29) and d["scope"] == "Toàn bộ sổ: 6 dòng, tổng số lượng 29"


def test_component_keeps_its_line_and_the_parents_place():
    kid = {"component": True, "parentId": 1, "rackId": None, "rackName": None, "uStart": None}
    items = [_item(1, rackName="B1"), _item(2, slot="Controller B", siteCode="HO", **kid), _item(3, slot="Controller A", siteCode=None, **kid), _item(4, siteCode="DR"),
             _item(5, removed=True)]
    d = _build(items)
    assert {s: [x["id"] for x in xs] for s, xs in d["groups"].items()} == {"DC": [1, 3, 2], "DR": [4]}      # one group per site, the retired device left out
    assert [x["place"] for x in _lines(d)][1] == "Trong dev-1 · Controller A" and "gồm 2 thành phần trong" in d["scope"]
    d = _build(items, {2, 5})                                 # the parent is not chosen: the component still has its line
    assert [(x["id"], x["site"], x["place"]) for x in _lines(d)] == [(2, "DC", "Trong dev-1 · Controller B")]
    assert d["scope"].startswith("Kiểm kê một phần: 1 dòng") and d["scope"].endswith("trên 4 dòng đang dùng của sổ")


@pytest.mark.parametrize("n", (1, 6, 9, 13, 17, 33, 60))
def test_pdf_pages_are_full_and_the_signatures_stay_whole(n):
    pdf = form.build_pdf(_build([_item(i, siteCode="DC" if i % 3 else "DR", uStart=i % 40 + 1) for i in range(1, n + 1)]), FRAME)
    with pdfplumber.open(io.BytesIO(pdf)) as doc:
        pages = [p.extract_text() for p in doc.pages]
        assert doc.pages[0].width > doc.pages[0].height
    fill = page_fill(pdf, form.TOP_MM, form.BOTTOM_MM)
    assert min(fill[:-1] or fill) >= 0.85, fill
    assert all(p in pages[-1] for p in (*form.PARTIES, "Họ tên:", "Ba bên xác nhận", "tính đến 26/12/2026")) and not any("Ba bên" in p for p in pages[:-1])
    for text in pages:
        if "DC-ROW" in text or "dev-" in text:
            assert "STT" in text and "Ghi chú" in text                                       # the header row is on every page of the list
        assert not text.strip().splitlines()[-2].startswith("Địa điểm")                      # a site heading never ends a page


def test_tall_rows_do_not_push_the_signatures_to_a_page_of_their_own():
    tall = {"rackId": None, "siteFrom": "device", "location": "Kho thiết bị dự phòng tầng hầm B2 cạnh phòng điện, kệ số 4 ngăn dưới cùng bên trái " * 2, "model": "PowerEdge R760xs " * 4}
    items = [_item(i, uStart=i, model="PowerEdge R760") for i in range(1, 19)] + [_item(i, **tall) for i in range(19, 22)]
    d = _build(items)
    with pdfplumber.open(io.BytesIO(form.build_pdf(d, FRAME))) as doc, pdfplumber.open(io.BytesIO(form.html_to_pdf_bytes(form.render_html(d, FRAME)))) as plain:
        assert len(doc.pages) == len(plain.pages) and all(p in doc.pages[-1].extract_text() for p in form.PARTIES)


def test_html_is_escaped_and_blank_fields_are_dotted():
    html = form.render_html(_build([_item(1, deviceId="<img src=x>")], filters="<b>x", by="<i>A"), FRAME)
    assert "<img" not in html and "&lt;img src=x&gt;" in html and "<b>x" not in html and "<i>A" not in html
    assert "Kỳ kiểm kê: ...." in html and "Ngày kiểm kê: ...." in html and "Số biên bản: ...." in html and "Mã biểu mẫu: <b>ITD-BM-TS-01</b>" in html
    assert 'src="data:image/png;base64,AA=="' in form.render_html(_build([_item(1)], date=dt.date(2026, 12, 31)), {**FRAME, "logo": "data:image/png;base64,AA=="})


@pytest.fixture
def fleet(app_, admin, clean):  # noqa: F811
    return {n: _add(admin, n, m, serial_key=dc_assets.serial_key(f"SN-{n}"), **kw) for n, m, kw in (
        ("srv", 70, {"qty": 3}), ("=cmd()", 5, {}), ("gone", 90, {"removed": True, "disposed_on": dt.date(2026, 1, 5), "exit_kind": "dispose"}))}


def test_both_files_through_the_api(fleet, admin):  # noqa: F811
    body = {"ids": list(fleet.values()), "filters": "Tìm: =x", "period": "Cuối năm 2026", "date": "2026-12-31"}
    r = admin.post(URL + "pdf", json=body)
    assert r.status_code == 200 and r.content.startswith(b"%PDF"), r.text
    with pdfplumber.open(io.BytesIO(r.content)) as doc:
        text = "\n".join(p.extract_text() for p in doc.pages)
    assert "SN-srv" in text and "gone" not in text and "31/12/2026" in text and "Cuối năm 2026" in text
    assert not any(w in text.lower() for w in ("bảo hành", "opex", "vượt ngưỡng", "cảnh báo", "an toàn"))

    r = admin.post(URL + "xlsx", json=body)
    assert r.status_code == 200, r.text
    ws = load_workbook(io.BytesIO(r.content)).active
    head = next(i for i in range(1, 20) if ws.cell(i, 1).value == "STT")
    assert [c.value for c in ws[head]] == [c[0] for c in form.COLS] and ws.print_title_rows == f"${head}:${head}"
    rows = [[c.value for c in x] for x in ws.iter_rows(min_row=head + 1) if isinstance(x[0].value, int)]
    assert sorted((x[2], x[4], x[7]) for x in rows) == [("=cmd()", "SN-=cmd()", 1), ("srv", "SN-srv", 3)]
    formulas = [c for x in ws.iter_rows() for c in x if c.data_type == "f"]
    assert len(formulas) == 1 and "COUNTIF" in formulas[0].value and "2-COUNTA" in formulas[0].value     # the only formula is the code's own
    assert "Khớp,Lệch,Không thấy" in ws.data_validations.dataValidation[0].formula1
    sign = next(c.row for x in ws.iter_rows() for c in x if str(c.value).startswith(form.PARTIES[0]))
    assert ws.row_breaks.brk[0].id < sign and not ws.sheet_properties.pageSetUpPr.fitToPage
    with SessionLocal() as db:
        assert db.query(AuditLog).filter(AuditLog.action == "dc_assets.inventory_form.download").count() >= 2


def test_refusals(fleet, admin):  # noqa: F811
    post = lambda **b: admin.post(URL + "pdf", json=b).status_code  # noqa: E731
    assert post(ids=[]) == 400 and post(ids=[fleet["srv"]], date="31/12/2026") == 400 and post(ids=[fleet["gone"]]) == 400
    with SessionLocal() as db:
        db.query(DcAsset).filter(DcAsset.id == fleet["srv"]).delete()
        db.commit()
    assert post(ids=[fleet["srv"], fleet["=cmd()"]]) == 409                                   # a line gone since the page loaded is said, not dropped
