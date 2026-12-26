"""ISO-2: the document register — validation, code shared with ICO's report templates, Excel round trip, reminders, roles."""
import datetime as dt
import io

import pytest
from openpyxl import load_workbook

from app import inbox
from app.evidence import service as evidence
from app.iso import documents as D
from app.iso.models import IsoDocument
from app.spend.fiscal import today_vn
from test_access import admin, app_, by_role  # noqa: F401  (fixtures)
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)

TODAY = dt.date(2026, 12, 26)
BASE = {"title": "Quy trình sao lưu", "kind": "QT", "code": "vd-01", "version": "2.1", "owner": "Người A", "approver": "Người B", "status": "active",
        "approvedOn": "2026-01-10", "reviewOn": "2027-01-10", "controls": ["A.8.13", "A.5.30"], "link": "https://example.sharepoint.com/a?x=1"}


def _add(db, **kw):  # noqa: F811
    out = D.save(db, {**BASE, **kw}, "u", TODAY)["after"]
    db.commit()
    return out


def test_save_checks_values(db):  # noqa: F811
    got = _add(db)
    assert (got["code"], got["controls"], got["daysLeft"]) == ("VD-01", ["A.5.30", "A.8.13"], 15)
    for bad, why in (({"link": "http://x.vn/a"}, "https"), ({"link": "javascript:alert(1)"}, "https"), ({"link": "https://u:p@x.vn"}, "https"),
                     ({"link": 'https://x.vn/"onclick'}, "https"), ({"approvedOn": "2026-12-27", "reviewOn": "2028-01-01"}, "tương lai"),
                     ({"reviewOn": None}, "cần ngày duyệt"), ({"reviewOn": "2025-12-01"}, "phải sau"), ({"controls": ["A.9.9"]}, "Không có biện pháp"),
                     ({"kind": "ZZ"}, "Loại"), ({"title": "  "}, "Cần tên"), ({"code": "Mã có dấu"}, "không dấu")):
        with pytest.raises(ValueError, match=why):
            D.save(db, {**BASE, "code": "VD-99", **bad}, "u", TODAY)
    with pytest.raises(D.reports.CodeTaken):
        D.save(db, BASE, "u", TODAY)
    assert db.query(IsoDocument).count() == 1


def test_code_space_is_shared_with_the_report_templates(db):  # noqa: F811
    from app.documents import service as reports
    mine = next(d for d in reports.listing(db) if d["code"])
    with pytest.raises(reports.CodeTaken, match="đang dùng"):
        D.save(db, {**BASE, "code": mine["code"]}, "u", TODAY)
    _add(db)
    with pytest.raises(reports.CodeTaken, match="ISO 27001"):
        reports.save(db, mine["reportKey"], "VD-01", "1.0", mine["classification"], "u")


def test_excel_round_trip_then_edit_add_and_refuse(db):  # noqa: F811
    _add(db)
    _add(db, code=None, title="=Biểu mẫu", kind="BM", status="draft", approvedOn=None, reviewOn=None, controls=[], link=None)
    data = D.build_xlsx(D.rows(db, TODAY))
    plan, _ = D.plan(db, data, TODAY)
    assert (plan["create"], plan["update"], plan["errors"], plan["same"]) == ([], [], [], 2)

    wb = load_workbook(io.BytesIO(data))
    ws = wb.active
    head = next(r for r in ws.iter_rows() if any(c.value == "Tên tài liệu" for c in r))
    col = {c.value: c.column for c in head}
    row = next(r[0].row for r in ws.iter_rows(min_row=head[0].row + 1) if r[col["Mã"] - 1].value == "VD-01")
    ws.cell(row, col["Phiên bản"]).value = "2.2"
    new = ws.max_row + 1
    for k, v in (("Tên tài liệu", "Hướng dẫn ESXi"), ("Loại", "Hướng dẫn"), ("Mã", "VD-09"), ("Trạng thái", "Nháp"), ("Ngày duyệt", "05/12/2026")):
        ws.cell(new, col[k]).value = v

    def book():
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()
    done = D.commit(db, book(), "u", TODAY)
    db.commit()
    assert [x["title"] for x in done["create"]] == ["Hướng dẫn ESXi"] and [x["changed"] for x in done["update"]] == [["Phiên bản"]]
    assert db.query(IsoDocument).filter_by(code="VD-01").one().version == "2.2" and db.query(IsoDocument).count() == 3

    ws.cell(new, col["Link bản gốc"]).value = "http://x.vn"
    ws.cell(row, col["Phiên bản"]).value = "9.9"
    with pytest.raises(ValueError, match="1 dòng lỗi"):
        D.commit(db, book(), "u", TODAY)
    db.rollback()
    assert db.query(IsoDocument).filter_by(code="VD-01").one().version == "2.2"            # all or nothing


def test_import_twice_wrong_id_and_emptied_cells(db):  # noqa: F811
    _add(db)
    wb = load_workbook(io.BytesIO(D.build_xlsx(D.rows(db, TODAY))))
    ws = wb.active
    top = next(r[0].row for r in ws.iter_rows() if any(c.value == "Tên tài liệu" for c in r))
    col = {c.value: c.column for c in ws[top]}
    assert ws.cell(top + 1, col["Phiên bản"]).number_format == ws.column_dimensions["E"].number_format == "@"
    for k, v in (("Tên tài liệu", "Biên bản mới"), ("Loại", "BM")):
        ws.cell(top + 2, col[k]).value = v
    ws.cell(top + 1, col["Trạng thái"]).value = ws.cell(top + 1, col["Phiên bản"]).value = None

    def book():
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()
    for new in (1, 0):                                       # a typed line has no ID and no code: the second import finds it by title
        done = D.commit(db, book(), "u", TODAY)
        db.commit()
        assert (len(done["create"]), done["update"]) == (new, [])
    assert {(r.title, r.status, r.version) for r in db.query(IsoDocument)} == {("Quy trình sao lưu", "active", "2.1"), ("Biên bản mới", "draft", "0.1")}
    ws.cell(top + 1, col["Mã"]).value, ws.cell(top + 1, col["Tên tài liệu"]).value = "XX-1", "Tài liệu của nơi khác"
    assert "ID ở cột ẩn" in D.plan(db, book(), TODAY)[0]["errors"][0]["message"]
    for n in range(D.MAX_ROWS):
        ws.cell(top + 3 + n, col["Tên tài liệu"]).value = f"T{n}"
    with pytest.raises(ValueError, match="1000 dòng"):
        D.plan(db, book(), TODAY)


def test_two_documents_may_swap_codes_in_one_file(db):  # noqa: F811
    a, b = _add(db, code="VD-01", title="Một"), _add(db, code="VD-02", title="Hai")
    rows = [{**r, "code": {"VD-01": "VD-02", "VD-02": "VD-01"}[r["code"]]} for r in D.rows(db, TODAY)]
    D.commit(db, D.build_xlsx(rows), "u", TODAY)
    db.commit()
    assert {r.id: r.code for r in db.query(IsoDocument)} == {a["id"]: "VD-02", b["id"]: "VD-01"}


def test_reminders_and_evidence(db):  # noqa: F811
    run = lambda: evidence._run(evidence.Ctx(db, "2026-Q4", "u", TODAY), "A.5.37")  # noqa: E731
    assert run()["state"] == "gap" and run()["empty"]
    _add(db, code="VD-01", reviewOn="2026-12-20")
    _add(db, code="VD-02", reviewOn="2027-01-20", owner="kt.a@hsc.example")
    _add(db, code="VD-03", reviewOn="2027-06-20")
    _add(db, code="VD-04", reviewOn="2026-11-20", status="retired")
    got = [(i["level"], i["title"][:5], i["source"]) for i in inbox.iso_items(db, TODAY) if i["page"] == "iso-documents"]
    assert got == [("crit", "VD-01", "iso"), ("warn", "VD-02", "iso")]
    r = run()
    assert r["facts"] == [["Tài liệu trong danh mục", 4], ["Đang áp dụng", 3], ["Quá hạn rà soát", 1], ["Bản nháp", 0]]
    assert r["missing"] == "1 tài liệu quá hạn rà soát"
    cells = [str(c.value) for ws in load_workbook(io.BytesIO(r["files"]()[0][1])) for row in ws.iter_rows() for c in row]
    assert "kt.a" in cells and not any("@" in c for c in cells)
    s = D.listing(db, TODAY)
    assert s["summary"] == {"total": 4, "active": 3, "draft": 0, "overdue": 1, "soon": 1} and "A.8.13" not in s["uncovered"]


def test_api_roles_and_calendar(by_role, admin):  # noqa: F811
    from app.database import SessionLocal
    today = today_vn()
    body = {**BASE, "code": "VD-API", "approvedOn": "2026-01-02", "reviewOn": (today + dt.timedelta(days=5)).isoformat()}
    try:
        assert by_role("finance").get("/api/iso/documents").status_code == 403
        for role in ("operator", "engineer", "auditor"):
            c = by_role(role)
            assert c.get("/api/iso/documents").status_code == 200 and c.post("/api/iso/documents", json=body).status_code == 403
        got = admin.post("/api/iso/documents", json=body)
        assert got.status_code == 200, got.text
        doc = next(d for d in got.json()["documents"] if d["code"] == "VD-API")
        assert admin.post("/api/iso/documents", json=body).status_code == 409
        assert admin.put(f"/api/iso/documents/{doc['id']}", json={**body, "link": "http://x"}).status_code == 422
        titles = lambda role: [i["title"] for i in by_role(role).get("/api/agenda?days=30").json()["items"] if i["kind"] == "iso"]  # noqa: E731
        assert titles("operator") == ["Rà soát lại VD-API Quy trình sao lưu"] and titles("finance") == []
        assert admin.get("/api/iso/documents.xlsx").content[:2] == b"PK"
        assert admin.delete(f"/api/iso/documents/{doc['id']}").status_code == 200
        assert admin.delete(f"/api/iso/documents/{doc['id']}").status_code == 404
    finally:
        with SessionLocal() as s:
            s.query(IsoDocument).delete()
            s.commit()
