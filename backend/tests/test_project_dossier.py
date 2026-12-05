"""Hồ sơ dự án xuất PDF / Excel: tiến độ + tài liệu cùng số với trang; checklist theo lô (P-07b)."""
import datetime as dt
import io

import pytest
from openpyxl import load_workbook
from sqlalchemy import event

from app import report_renovation
from app.database import SessionLocal, engine
from app.routers.spend_renovations import _export_data
from app.spend import renovation as rv
from app.spend.fiscal import today_vn
from app.spend.models import (
    CapexProject, Contract, DocBundle, DocItem, DocLink, ProjectMilestone, Quotation, QuoteRequest, RenovationProject, SpendFile, SpendVendor,
)

from test_project_documents import _file, _project, _up
from test_spend_opex import admin, app_, editor  # noqa: F401  (fixtures)

U = "/api/spend/renovations"


@pytest.fixture(autouse=True)
def _clean(app_):
    yield
    db = SessionLocal()
    db.query(QuoteRequest).update({"selected_quotation_id": None})
    for m in (DocItem, DocLink, DocBundle, Quotation, QuoteRequest, Contract):
        db.query(m).delete()
    db.query(SpendFile).filter(SpendFile.storage_key.in_(["dq", "dc", "db", "db2"])).delete(synchronize_session=False)
    db.commit()
    db.close()


def test_doc_categories_many_matches_detail_and_query_count(admin, editor):
    db = SessionLocal()
    cpx = CapexProject(code="CPX-2026-0042", fiscal_year=2026, name="Mở rộng", created_by="t")
    v = SpendVendor(name="NCC B", name_norm="ncc b")
    db.add_all([cpx, v])
    db.flush()
    qr = QuoteRequest(code="BG-2026-0042", title="Gói", workstream="other", capex_project_id=cpx.id, created_by="t")
    db.add(qr)
    db.flush()
    db.add(Quotation(request_id=qr.id, vendor_id=v.id, created_by="t", file_id=_file(db, "q.pdf", "dq").id))
    c = Contract(code="HD-2026-0042", title="HĐ", capex_project_id=cpx.id, created_by="t", status="signed", final_version_no=1,
                 current_version_no=1, signed_file_id=_file(db, "hd.pdf", "dc").id)
    db.add(c)
    db.commit()
    it = _project(editor, capexCode="CPX-2026-0042")["code"]               # sources: Capex quotation + signed contract
    own = _project(editor, name="Có CO")["code"]                           # source: own upload
    bun = _project(editor, name="Có hồ sơ")["code"]                        # sources: trusted + untrusted bundle items
    _up(editor, own)
    pid = db.query(RenovationProject.id).filter_by(code=bun).scalar()
    f, child = _file(db, "scan.pdf", "db"), _file(db, "bb.pdf", "db2")
    b = DocBundle(code="HSCT-2026-0042", title="Hồ sơ", file_id=f.id, page_count=2, created_by="t", split_at=None)
    db.add(b)
    db.flush()
    db.add(DocLink(bundle_id=b.id, project_id=pid))
    db.add(DocItem(bundle_id=b.id, seq=1, category="handover", source="ai", page_from=1, page_to=1, file_id=child.id, title="BBBG"))
    db.add(DocItem(bundle_id=b.id, seq=2, category="acceptance", source="manual", page_from=2, page_to=2, file_id=child.id, title="BBNT", created_by="u"))
    db.commit()
    for code in (it, own, bun):
        assert admin.put(f"{U}/{code}/phase", json={"phase": "handover"}).status_code == 200, code
    ps = db.query(RenovationProject).filter(RenovationProject.code.in_([it, own, bun])).all()
    many = rv.doc_categories_many(db, ps)
    for p in ps:
        shown = {x["category"] for x in editor.get(f"{U}/{p.code}").json()["checklist"] if x["done"]}
        assert shown == many[p.id] & set(rv.DOC_LABELS), p.code
    by = {p.code: many[p.id] for p in ps}
    assert by[it] == {"quotation", "contract"} and by[own] == {"co"} and by[bun] == {"acceptance"}      # AI item not trusted

    def count(projects):
        n = []
        listener = lambda *_a: n.append(1)                                                 # noqa: E731
        event.listen(engine, "before_cursor_execute", listener)
        try:
            rv.doc_categories_many(db, projects)
        finally:
            event.remove(engine, "before_cursor_execute", listener)
        return len(n)
    more = [_project(editor, name=f"P{i}")["code"] for i in range(2)]
    ps = db.query(RenovationProject).filter(RenovationProject.code.in_([it, own, bun, *more])).all()
    assert len(ps) == 5 and count(ps[:1]) == count(ps)
    db.close()


def test_export_progress_documents_escaped_and_historical(admin, editor):
    code = _project(editor)["code"]
    for name, due in (("Chốt báo giá", -3), ("Ký HĐ", 40)):
        assert editor.post(f"{U}/{code}/milestones", json={"name": name, "phase": "quote", "dueDate": (today_vn() + dt.timedelta(days=due)).isoformat()}).status_code == 200
    serials = "\n".join(f"SN{i}" for i in range(7))
    for title in ("<img src=x>", "=1+1"):
        assert _up(editor, code, title=title, serials=serials).status_code == 200
    db = SessionLocal()
    d = _export_data(db, db.query(RenovationProject).filter_by(code=code).one())
    html = report_renovation.render_html(d, "tester")
    assert "Tiến độ" in html and "Tài liệu" in html and "Quá hạn" in html
    assert "&lt;img src=x&gt;" in html and "<img src=x>" not in html and "… +2" in html and "SN4" in html and "SN5" not in html.split("SN4")[1].split("</td>")[0]
    assert report_renovation.build_pdf(d, "tester")[:4] == b"%PDF"
    r = editor.get(f"{U}/{code}/export.xlsx")
    wb = load_workbook(io.BytesIO(r.content))
    assert {"Tiến độ", "Tài liệu"} <= set(wb.sheetnames)
    cell = next(c for row in wb["Tài liệu"].iter_rows() for c in row if c.value == "=1+1")
    assert cell.data_type == "s"
    assert any("SN6" in str(c.value) for row in wb["Tài liệu"].iter_rows() for c in row)
    # historical renovation project: no progress blocks
    h = admin.post(U, json={"kind": "renovation", "name": "Cũ", "floor": "FL3", "year": 2020, "isHistorical": True}).json()["code"]
    dh = _export_data(db, db.query(RenovationProject).filter_by(code=h).one())
    assert dh["isHistorical"] and "Tiến độ" not in report_renovation.render_html(dh, "t")
    assert "Tiến độ" not in load_workbook(io.BytesIO(editor.get(f"{U}/{h}/export.xlsx").content)).sheetnames
    db.close()


def test_checklist_sources_edge_cases(admin, editor):
    db = SessionLocal()
    cpx = CapexProject(code="CPX-2026-0043", fiscal_year=2026, name="Capex", created_by="t")
    v = SpendVendor(name="NCC C", name_norm="ncc c")
    db.add_all([cpx, v])
    db.commit()
    ren = editor.post(U, json={"kind": "renovation", "name": "CT", "year": 2026, "floor": "FL5", "capexCode": cpx.code}).json()["code"]
    it_open = _project(editor, name="Chưa ký", capexCode=None)["code"]
    rid = db.query(RenovationProject.id).filter_by(code=ren).scalar()
    # quotation through the renovation link
    qr = QuoteRequest(code="BG-2026-0043", title="Gói", workstream="cabling", renovation_project_id=rid, created_by="t")
    db.add(qr)
    db.flush()
    db.add(Quotation(request_id=qr.id, vendor_id=v.id, created_by="t", file_id=_file(db, "q.pdf", "dq").id))
    # a draft contract on the Capex, and a signed one: a renovation project never gets "contract"
    db.add(Contract(code="HD-2026-0043", title="HĐ", capex_project_id=cpx.id, created_by="t", status="signed", final_version_no=1,
                    current_version_no=1, signed_file_id=_file(db, "hd.pdf", "dc").id))
    # superseded trusted item
    pid = db.query(RenovationProject.id).filter_by(code=it_open).scalar()
    b = DocBundle(code="HSCT-2026-0043", title="Hồ sơ", file_id=_file(db, "scan.pdf", "db").id, page_count=1, created_by="t", split_at=None)
    db.add(b)
    db.flush()
    db.add(DocLink(bundle_id=b.id, project_id=pid))
    db.add(DocItem(bundle_id=b.id, seq=1, category="handover", source="manual", page_from=1, page_to=1, title="Cũ", created_by="u",
                   superseded_at=dt.datetime(2026, 1, 1)))
    db.commit()
    ps = db.query(RenovationProject).filter(RenovationProject.code.in_([ren, it_open])).all()
    many = rv.doc_categories_many(db, ps)
    by = {p.code: many[p.id] for p in ps}
    assert by[ren] == {"quotation"} and by[it_open] == set()
    db.close()


def test_milestone_state_and_done_date_vn():
    today = dt.date(2026, 12, 5)
    mk = lambda **kw: rv.milestone_out(ProjectMilestone(id=1, phase="quote", name="M", **kw), today)     # noqa: E731
    assert mk(due_date=today - dt.timedelta(days=1))["state"] == "overdue"
    assert mk(due_date=today + dt.timedelta(days=14))["state"] == "soon" and mk(due_date=today + dt.timedelta(days=15))["state"] == "open"
    done = mk(due_date=today, done_at=dt.datetime(2026, 12, 4, 23, 30), done_by="u")                       # 23:30 UTC = 06:30 VN, next day
    assert (done["state"], done["stateLabel"], done["doneDate"]) == ("done", "Xong", "2026-12-05")


def test_portfolio_query_count_flat(admin, editor):
    def count():
        n = []
        listener = lambda *_a: n.append(1)                                                 # noqa: E731
        event.listen(engine, "before_cursor_execute", listener)
        try:
            assert editor.get(f"{U}/portfolio.xlsx").status_code == 200
        finally:
            event.remove(engine, "before_cursor_execute", listener)
        return len(n)
    _project(editor, name="P0")
    count()                                                                                # warm caches (first call also loads settings)
    one = count()
    for i in range(1, 5):
        _project(editor, name=f"P{i}")
    assert count() == one
