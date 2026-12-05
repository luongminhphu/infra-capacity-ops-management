"""Quản lý dự án — tìm dự án và nội dung tài liệu (P-04b). Text rows are seeded directly (no sandbox)."""
import pytest

from app.database import SessionLocal
from app.shared.text import norm_text
from app.spend import renovation as rv
from app.spend.models import (
    CapexProject, Contract, DocBundle, DocItem, DocLink, Quotation, QuoteRequest, RenovationProject, SpendFile, SpendFileText, SpendVendor,
)

from test_spend_opex import _login, admin, app_, editor  # noqa: F401  (fixtures)

U = "/api/spend/renovations"
_n = [0]


@pytest.fixture(autouse=True)
def _clean(app_):
    yield
    db = SessionLocal()
    db.query(DocItem).delete()
    db.query(DocLink).delete()
    db.query(DocBundle).delete()
    db.query(Quotation).delete()
    db.query(QuoteRequest).delete()
    db.query(Contract).delete()
    db.query(SpendFileText).delete()
    db.commit()
    db.query(SpendFile).filter(SpendFile.storage_key.like("ps-%")).delete(synchronize_session=False)
    db.commit()
    db.close()


def _text_file(db, text, status="ok", purged=False, name="f.pdf"):
    from datetime import datetime
    _n[0] += 1
    f = SpendFile(storage_key=f"ps-{_n[0]}", sha256="0" * 64, size_bytes=1, mime="application/pdf", original_name=name, uploaded_by="t",
                  purged_at=datetime(2026, 1, 1) if purged else None)
    db.add(f)
    db.flush()
    db.add(SpendFileText(file_id=f.id, status=status, text=text, text_norm=norm_text(text) if text else None, truncated=False))
    db.flush()
    return f


def _project(c, **kw):
    r = c.post(U, json={"kind": "it", "name": "Nâng cấp VMware", "year": 2026, **kw})
    assert r.status_code == 200, r.text
    return r.json()["code"]


def _doc(db, code, f, category="co", title="CO lô 1"):
    pid = db.query(RenovationProject.id).filter_by(code=code).scalar()
    db.add(DocItem(project_id=pid, file_id=f.id, category=category, title=title, source="manual", confidence="manual", seq=1, created_by="t"))


def _search(c, q):
    return c.get(U + "/search", params={"q": q})


def test_upload_text_found_with_excerpt_and_accents(editor):
    code = _project(editor)
    db = SessionLocal()
    _doc(db, code, _text_file(db, "Certificate of Origin. Cisco C9300 SN FOC1234X shipped from Malaysia."))
    _doc(db, code, _text_file(db, "Biên bản nghiệm thu hệ thống", name="bb.pdf"), category="acceptance", title="BBNT")
    db.commit()
    db.close()
    for q in ("c9300", "foc1234x"):
        d = _search(editor, q).json()["documents"]
        assert len(d) == 1 and d[0]["projectCode"] == code and d[0]["source"] == "upload"
        assert q in d[0]["excerpt"].lower() and "FOC1234X" in d[0]["excerpt"]
        a, b = d[0]["mark"]
        assert d[0]["excerpt"][a:b].lower() == q
    d = _search(editor, "bien ban").json()["documents"]
    assert len(d) == 1 and d[0]["excerpt"] == "Biên bản nghiệm thu hệ thống" and d[0]["categoryLabel"]


def test_project_matched_by_name_any_kind_and_validation(app_, editor):
    it = _project(editor)
    reno = editor.post(U, json={"kind": "renovation", "name": "Cải tạo tầng", "floor": "FL9", "year": 2026}).json()["code"]
    r = _search(editor, "vmware").json()
    assert [p["code"] for p in r["projects"]] == [it] and r["projects"][0]["kind"] == "it"
    assert [p["code"] for p in _search(editor, "tầng").json()["projects"]] == [reno]
    assert _search(editor, "x").status_code == 422 and _search(editor, " a ").status_code == 422 and _search(editor, "a-").status_code == 422
    assert [p["code"] for p in _search(editor, "nang cap").json()["projects"]] == [it]
    assert _login(app_, "viewer1").get(U + "/search", params={"q": "vmware"}).status_code == 200
    assert _login(app_, "nobody1").get(U + "/search", params={"q": "vmware"}).status_code == 403


def test_error_purged_and_unattached_files_not_returned(editor):
    code = _project(editor)
    db = SessionLocal()
    _doc(db, code, _text_file(db, "secret-ZZ9 ok", status="error"))
    _doc(db, code, _text_file(db, "secret-ZZ9 gone", purged=True))
    _text_file(db, "secret-ZZ9 contract file")                 # no project: a contract / payment file
    cpx = CapexProject(code="CPX-2026-0001", fiscal_year=2026, name="C", created_by="t")
    db.add(cpx)
    db.flush()
    ct = Contract(code="HD-2026-0001", title="HĐ", capex_project_id=cpx.id, created_by="t")
    db.add(ct)
    ct.status, ct.final_version_no, ct.current_version_no, ct.signed_file_id = "signed", 1, 1, _text_file(db, "secret-ZZ9 signed").id
    db.commit()
    db.close()
    assert _search(editor, "secret zz9").json()["documents"] == []


def test_quotation_file_of_project_quote_request_found(editor):
    code = _project(editor)
    db = SessionLocal()
    pid = db.query(RenovationProject.id).filter_by(code=code).scalar()
    v = SpendVendor(name="NCC A", name_norm="ncc a")
    db.add(v)
    qr = QuoteRequest(code="BG-2026-0001", title="Gói", workstream="other", renovation_project_id=pid, created_by="t")
    other = QuoteRequest(code="BG-2026-0002", title="Gói 2", workstream="other", created_by="t")
    db.add_all([qr, other])
    db.flush()
    db.add(Quotation(request_id=qr.id, vendor_id=v.id, quote_no="BG-77", file_id=_text_file(db, "Báo giá switch Catalyst 9300 giá 100").id, created_by="t"))
    v2 = SpendVendor(name="NCC B", name_norm="ncc b")
    db.add(v2)
    db.flush()
    db.add(Quotation(request_id=other.id, vendor_id=v2.id, file_id=_text_file(db, "Báo giá Catalyst 9300 khác").id, created_by="t"))
    db.commit()
    db.close()
    d = _search(editor, "catalyst 9300").json()["documents"]
    assert len(d) == 1 and d[0]["source"] == "quotation" and d[0]["projectCode"] == code and d[0]["title"] == "BG-77"


def test_linked_bundle_item_found_only_when_trusted(editor):
    code = _project(editor)
    db = SessionLocal()
    pid = db.query(RenovationProject.id).filter_by(code=code).scalar()
    src = _text_file(db, "x")
    ok, ai = _text_file(db, "Hóa đơn HSCT-keyword-AA1"), _text_file(db, "Hóa đơn ai-keyword-AA1")
    b = DocBundle(code="HSCT-2026-0001", title="Hồ sơ", file_id=src.id, page_count=2, created_by="t")
    db.add(b)
    db.flush()
    db.add(DocLink(bundle_id=b.id, project_id=pid))
    db.add(DocItem(bundle_id=b.id, file_id=ok.id, seq=1, category="other", title="Tay", source="manual", confidence="manual", created_by="t"))
    db.add(DocItem(bundle_id=b.id, file_id=ai.id, seq=2, category="other", title="AI", source="ai", confidence="high", created_by="t"))
    db.commit()
    db.close()
    d = _search(editor, "aa1").json()["documents"]
    assert [(x["title"], x["source"], x["bundleCode"]) for x in d] == [("Tay", "bundle", "HSCT-2026-0001")]


def test_excerpt_keeps_raw_text_and_ellipsis():
    text = "Phần mở đầu " * 20 + "Biên bản NGHIỆM thu" + " đuôi dài" * 30
    r = rv.excerpt(text, norm_text("nghiem thu"))
    e, (a, b) = r["excerpt"], r["mark"]
    assert "NGHIỆM thu" in e and e.startswith("…") and e.endswith("…") and len(e) <= 165
    assert e[a:b] == "NGHIỆM thu"
    assert rv.excerpt("abc", "zzz") == {"excerpt": "", "mark": None}


def test_excerpt_nfd_text_ending_in_combining_mark():
    r = rv.excerpt("Ban giao  nghiệm".replace("ệ", "e\u0323\u0302"), "nghiem")     # NFD: ends with combining marks
    assert r["excerpt"].endswith("nghiệm".replace("ệ", "e\u0323\u0302")) and r["excerpt"][slice(*r["mark"])].startswith("ngh")


def test_quotation_of_same_capex_it_vs_renovation(editor):
    it = _project(editor)
    reno = editor.post(U, json={"kind": "renovation", "name": "Cải tạo", "floor": "FL1", "year": 2026}).json()["code"]
    db = SessionLocal()
    cpx = CapexProject(code="CPX-2026-0009", fiscal_year=2026, name="C", created_by="t")
    db.add(cpx)
    db.flush()
    db.query(RenovationProject).filter(RenovationProject.code.in_([it, reno])).update({"capex_project_id": cpx.id}, synchronize_session=False)
    v = SpendVendor(name="NCC C", name_norm="ncc c")
    db.add(v)
    qr = QuoteRequest(code="BG-2026-0009", title="Gói", workstream="other", capex_project_id=cpx.id, created_by="t")
    db.add(qr)
    db.flush()
    db.add(Quotation(request_id=qr.id, vendor_id=v.id, quote_no="BG-9", file_id=_text_file(db, "Báo giá firewall zz-capex-77").id, created_by="t"))
    db.commit()
    db.close()
    assert [d["projectCode"] for d in _search(editor, "zz capex 77").json()["documents"]] == [it]
