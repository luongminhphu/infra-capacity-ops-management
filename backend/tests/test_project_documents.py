"""Quản lý dự án — tài liệu tải lẻ + CO / CQ, checklist, xoá dự án (P-03)."""
import pytest

from app.database import SessionLocal
from app.spend import files
from app.spend.models import (
    CapexProject, Contract, DocBundle, DocItem, DocLink, Quotation, QuoteRequest, RenovationProject, SpendFile, SpendVendor,
)

from test_spend_opex import _login, admin, app_, editor  # noqa: F401  (fixtures)

U = "/api/spend/renovations"
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


@pytest.fixture(autouse=True)
def _clean_docs(app_):
    yield
    db = SessionLocal()
    db.query(DocItem).delete()
    db.query(DocLink).delete()
    db.query(DocBundle).delete()
    db.commit()
    db.close()


def _project(c, **kw):
    r = c.post(U, json={"kind": "it", "name": "Nâng cấp VMware", "year": 2026, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def _up(c, code, data=PDF, **form):
    form = {"category": "co", "title": "CO lô 1", **form}
    return c.post(f"{U}/{code}/documents", data=form, files={"file": ("co.pdf", data)})


def test_upload_edit_download_delete(admin, editor):
    code = _project(editor)["code"]
    r = _up(editor, code, docNumber="CO-01", issuedOn="2026-11-02", vendorName="Dell", amount="12.500.000", serials="sn-1\nSN 2, sn-1")
    assert r.status_code == 200, r.text
    d = r.json()["documents"][0]
    assert (d["category"], d["categoryLabel"], d["docNumber"], d["issuedOn"], d["amount"], d["source"]) == ("co", "CO", "CO-01", "2026-11-02", 12_500_000, "upload")
    assert d["serials"] == ["sn-1", "SN 2"] and d["serialKeys"] == ["SN1", "SN2"] and d["fileName"] == "co.pdf"
    db = SessionLocal()
    it = db.query(DocItem).filter_by(project_id=db.query(RenovationProject.id).filter_by(code=code).scalar()).one()
    assert it.bundle_id is None and it.file_id and it.confidence == "manual" and it.source == "manual"
    fid = it.file_id
    row = db.get(SpendFile, fid)
    assert files.exists(row)
    db.close()
    assert editor.get(f"{U}/{code}/documents/{d['id']}/file").content == PDF
    up = editor.put(f"{U}/{code}/documents/{d['id']}", json={"category": "cq", "title": "CQ", "serials": ["A-1"]})
    assert up.status_code == 200 and up.json()["documents"][0]["category"] == "cq" and up.json()["documents"][0]["serialKeys"] == ["A1"]
    assert editor.put(f"{U}/{code}/documents/{d['id']}", json={"category": "zzz"}).status_code == 400
    assert editor.delete(f"{U}/{code}/documents/{d['id']}").json()["documents"] == []
    db = SessionLocal()
    assert db.get(SpendFile, fid) is None and db.query(DocItem).count() == 0
    db.close()
    assert not files.exists(row)


def test_validation_and_permissions(admin, editor, app_):
    code = _project(editor)["code"]
    bad = _up(editor, code, b"GIF89a....")
    assert bad.status_code == 415 and "scan thành PDF" in bad.json()["detail"]
    assert _up(editor, code, category="zzz").status_code == 400
    assert _up(editor, code, serials="\n".join(f"S{i}" for i in range(201))).status_code == 400
    assert _up(editor, code, serials="x" * 65).status_code == 400
    assert _up(editor, code, vendorId="999999").status_code == 422
    viewer = _login(app_, "viewer1")
    assert _up(viewer, code).status_code == 403
    doc = _up(editor, code).json()["documents"][0]
    assert viewer.get(f"{U}/{code}/documents/{doc['id']}/file").content == PDF
    assert viewer.get(f"{U}/{code}").json()["canEditDocs"] is False and editor.get(f"{U}/{code}").json()["canEditDocs"] is True
    assert viewer.put(f"{U}/{code}/documents/{doc['id']}", json={"category": "co"}).status_code == 403
    assert viewer.delete(f"{U}/{code}/documents/{doc['id']}").status_code == 403
    other = _project(editor, name="Khác")["code"]                      # a document of another project is not found
    assert editor.get(f"{U}/{other}/documents/{doc['id']}/file").status_code == 404
    assert editor.put(f"{U}/{other}/documents/{doc['id']}", json={"category": "co"}).status_code == 404
    assert editor.delete(f"{U}/{other}/documents/{doc['id']}").status_code == 404


def test_closed_project_needs_approver(admin, editor, app_):
    code = _project(editor)["code"]
    doc = _up(editor, code).json()["documents"][0]
    approver = _login(app_, "approver1")
    assert approver.post(f"{U}/{code}/close").status_code == 200
    assert _up(editor, code).status_code == 403
    assert editor.delete(f"{U}/{code}/documents/{doc['id']}").status_code == 403
    assert approver.get(f"{U}/{code}").json()["canEditDocs"] is True
    assert _up(approver, code).status_code == 200


def test_checklist_sources_and_project_delete(admin, editor):
    code = _project(editor)["code"]
    editor.put(f"{U}/{code}/phase", json={"phase": "approve"})
    done = lambda: {c["category"]: c["done"] for c in editor.get(f"{U}/{code}").json()["checklist"]}
    assert done() == {"quotation": False, "contract": False}
    _up(editor, code, category="contract")
    assert done()["contract"] is True
    assert admin.delete(f"{U}/{code}").status_code == 409
    assert "tài liệu" in admin.delete(f"{U}/{code}").json()["detail"]
    ids = [d["id"] for d in editor.get(f"{U}/{code}").json()["documents"]]
    for i in ids:
        editor.delete(f"{U}/{code}/documents/{i}")
    assert admin.delete(f"{U}/{code}").status_code == 200


def _file(db, name="q.pdf", key="kq"):
    f = SpendFile(storage_key=key, sha256="0" * 64, size_bytes=1, mime="application/pdf", original_name=name, uploaded_by="t")
    db.add(f)
    db.flush()
    return f


def test_quotation_and_contract_tick_from_linked_records(admin, editor):
    db = SessionLocal()
    try:
        cpx = CapexProject(code="CPX-2026-0007", fiscal_year=2026, name="Mở rộng", created_by="t")
        db.add(cpx)
        db.flush()
        v = SpendVendor(name="NCC A", name_norm="ncc a")
        db.add(v)
        db.flush()
        qr = QuoteRequest(code="BG-2026-0007", title="Gói", workstream="other", capex_project_id=cpx.id, created_by="t")
        db.add(qr)
        db.flush()
        qt = Quotation(request_id=qr.id, vendor_id=v.id, created_by="t")           # no file yet: does not count (F2)
        db.add(qt)
        ct = Contract(code="HD-2026-0007", title="HĐ", capex_project_id=cpx.id, created_by="t")      # draft: does not count
        db.add(ct)
        db.commit()
        qid, cid = qt.id, ct.id
    finally:
        db.close()
    it = _project(editor, capexCode="CPX-2026-0007")
    reno = _project(editor, kind="renovation", name="x", floor="FL7")
    editor.put(f"{U}/{it['code']}/phase", json={"phase": "approve"})
    editor.put(f"{U}/{reno['code']}/phase", json={"phase": "approve"})
    done = lambda c: {x["category"]: x["done"] for x in editor.get(f"{U}/{c}").json()["checklist"]}
    assert done(it["code"]) == {"quotation": False, "contract": False}
    db = SessionLocal()
    db.get(Quotation, qid).file_id = _file(db).id
    c = db.get(Contract, cid)
    c.status, c.final_version_no, c.current_version_no, c.signed_file_id = "signed", 1, 1, _file(db, "hd.pdf", "kc").id
    db.commit()
    assert done(it["code"]) == {"quotation": True, "contract": True}
    assert done(reno["code"]) == {"quotation": False, "contract": False}              # Capex package does not belong to a renovation project
    db.query(QuoteRequest).filter_by(code="BG-2026-0007").update({"renovation_project_id": db.query(RenovationProject.id).filter_by(code=reno["code"]).scalar()})
    db.commit()
    db.close()
    assert done(reno["code"]) == {"quotation": True, "contract": False}
    db = SessionLocal()                                                              # test cleanup: the shared wipe keeps these rows
    db.query(QuoteRequest).filter_by(code="BG-2026-0007").update({"selected_quotation_id": None})
    db.query(Quotation).delete()
    db.query(QuoteRequest).delete()
    db.query(Contract).delete()
    db.query(SpendFile).filter(SpendFile.storage_key.in_(["kq", "kc"])).delete(synchronize_session=False)
    db.commit()
    db.close()


def test_documents_include_linked_bundle_items_and_filter(admin, editor):
    code = _project(editor)["code"]
    db = SessionLocal()
    pid = db.query(RenovationProject.id).filter_by(code=code).scalar()
    f = _file(db, "scan.pdf", "kb")
    child = _file(db, "bb.pdf", "kb2")
    b = DocBundle(code="HSCT-2026-0001", title="Hồ sơ", file_id=f.id, page_count=2, created_by="t", split_at=None)
    db.add(b)
    db.flush()
    db.add(DocLink(bundle_id=b.id, project_id=pid))
    db.add(DocItem(bundle_id=b.id, seq=1, category="handover", source="ai", page_from=1, page_to=1, file_id=child.id, title="BBBG"))    # AI, unsaved
    db.add(DocItem(bundle_id=b.id, seq=2, category="acceptance", source="manual", page_from=2, page_to=2, file_id=child.id, title="BBNT", created_by="u"))
    db.commit()
    db.close()
    _up(editor, code, serials="ABC-123")
    docs = editor.get(f"{U}/{code}").json()["documents"]
    assert [(d["category"], d["source"], d["bundleCode"]) for d in docs] == [("co", "upload", None), ("acceptance", "bundle", "HSCT-2026-0001")]
    assert docs[1]["fileName"] == "bb.pdf"
    q = lambda s: [d["category"] for d in editor.get(f"{U}/{code}/documents", params={"q": s}).json()["items"]]
    assert q("abc 123") == ["co"] and q("ABC123") == ["co"] and q("bbnt") == ["acceptance"] and q("zzz") == []
    db = SessionLocal()
    db.query(DocItem).filter(DocItem.bundle_id.isnot(None)).delete()
    db.query(DocLink).delete()
    db.query(DocBundle).delete()
    db.query(SpendFile).filter(SpendFile.storage_key.in_(["kb", "kb2"])).delete(synchronize_session=False)
    db.commit()
    db.close()
