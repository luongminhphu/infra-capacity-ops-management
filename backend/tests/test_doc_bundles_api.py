"""Hồ sơ chứng từ API — upload, items, split, links, payment checklist copy, roles, concurrent analysis."""
import datetime as dt
import io

import pypdfium2 as pdfium
import pytest

from app.database import SessionLocal
from app.spend import doc_ai
from app.spend.models import Contract, ContractPayment, DocBundle, DocItem, DocLink, PaymentDocument, SpendFile

from test_spend_opex import _login, _opex, admin, app_, editor  # noqa: F401  (fixtures)


def make_pdf(n):
    pdf = pdfium.PdfDocument.new()
    for _ in range(n):
        pdf.new_page(200, 300)
    buf = io.BytesIO()
    pdf.save(buf)
    return buf.getvalue()


def seg(a, b, cat="invoice", **kw):
    return {"pageFrom": a, "pageTo": b, "category": cat, **kw}


@pytest.fixture()
def dapp(app_):
    yield app_
    db = SessionLocal()
    for m in (DocLink, DocItem, DocBundle):
        db.query(m).delete()
    db.commit()
    db.close()


@pytest.fixture()
def sync_threads(monkeypatch):
    from app.routers import spend_docs
    monkeypatch.setattr(spend_docs, "_start", lambda fn, *a: fn(*a))


def _upload(c, pages=12, **form):
    return c.post("/api/doc-bundles", files={"file": ("scan.pdf", make_pdf(pages), "application/pdf")}, data=form)


def _contract_payment(editor):
    o = editor.post("/api/spend/opex", json=_opex(assets=[], amountNet=1_000_000_000)).json()
    c = editor.post("/api/spend/contracts", json={"title": "HĐ", "opexCode": o["code"]}).json()
    d = editor.post(f"/api/spend/contracts/{c['code']}/payments", json={"title": "Đợt 1", "amount": 100}).json()
    return c, o, d["items"][0]


def test_upload_edit_split_link(dapp, editor):
    r = _upload(editor, 12, title="Hồ sơ thanh toán đợt 1")
    assert r.status_code == 200, r.text
    b = r.json()
    code = b["code"]
    assert code.startswith("HSCT-") and b["status"] == "uploaded" and b["pageCount"] == 12
    assert editor.get(f"/api/doc-bundles/{code}/pages/3.png?size=s").headers["content-type"] == "image/jpeg"
    big = editor.get(f"/api/doc-bundles/{code}/pages/12.png?size=l")
    assert big.status_code == 200 and "immutable" in big.headers["cache-control"] and len(big.content) > 100
    assert editor.get(f"/api/doc-bundles/{code}/pages/13.png").status_code == 404
    # gap -> 422; full cover -> review
    assert editor.put(f"/api/doc-bundles/{code}/items", json={"items": [seg(1, 4), seg(6, 12)]}).status_code == 422
    items = [seg(1, 4, "payment_request", title="Đề nghị", docNumber="01", issuedOn="2026-11-02", amount=5_000, serials=["SN1"]),
             seg(5, 9, "invoice"), seg(10, 12, "acceptance")]
    r = editor.put(f"/api/doc-bundles/{code}/items", json={"items": items})
    assert r.status_code == 200 and r.json()["status"] == "review" and r.json()["items"][0]["serials"] == ["SN1"]
    r = editor.post(f"/api/doc-bundles/{code}/split")
    assert r.status_code == 200 and r.json()["files"] == 3 and r.json()["status"] == "split"
    its = r.json()["items"]
    pages = [len(pdfium.PdfDocument(editor.get(f"/api/doc-bundles/{code}/items/{i['id']}/file").content)) for i in its]
    assert pages == [4, 5, 3] and its[0]["file"]["name"] == f"{code}-01-payment_request.pdf"
    # links
    c, o, pay = _contract_payment(editor)
    r = editor.put(f"/api/doc-bundles/{code}/links", json={"links": [{"kind": "contract", "id": 99999}]})
    assert r.status_code == 404
    db = SessionLocal()
    cid = db.query(Contract).filter_by(code=c["code"]).one().id
    db.close()
    r = editor.put(f"/api/doc-bundles/{code}/links", json={"links": [{"kind": "contract", "id": cid}, {"kind": "payment", "id": pay["id"]}]})
    assert r.status_code == 200 and {(x["kind"], x["code"]) for x in r.json()["links"]} == {("contract", c["code"]), ("payment", c["code"])}
    assert editor.get(f"/api/doc-bundles?payment_id={pay['id']}").json()["items"][0]["code"] == code
    # an Opex item (BAU renewal) is a link target too
    oid = next(x["id"] for x in editor.get("/api/spend/opex?status=open&size=200").json()["items"] if x["code"] == o["code"])
    r = editor.put(f"/api/doc-bundles/{code}/links", json={"links": [{"kind": "opex", "id": oid}]})
    assert r.status_code == 200 and [(x["kind"], x["code"], x["label"]) for x in r.json()["links"]] == [("opex", o["code"], o["title"])]
    assert editor.get(f"/api/doc-bundles?opex_id={oid}").json()["items"][0]["code"] == code
    editor.put(f"/api/doc-bundles/{code}/links", json={"links": [{"kind": "contract", "id": cid}, {"kind": "payment", "id": pay["id"]}]})
    assert editor.get("/api/doc-bundles?q=thanh toán").json()["items"][0]["itemCount"] == 3
    # splitting again with nothing changed creates no file
    old_ids = {i["file"]["id"] for i in its}
    r = editor.post(f"/api/doc-bundles/{code}/split")
    assert r.status_code == 200 and r.json()["created"] == 0 and r.json()["history"] == []
    assert {i["file"]["id"] for i in r.json()["items"]} == old_ids
    # renaming a split bundle keeps it split; empty title and a stale rowVersion are refused
    rv = r.json()["rowVersion"]
    assert editor.put(f"/api/doc-bundles/{code}/title", json={"title": "  ", "rowVersion": rv}).status_code == 400
    r = editor.put(f"/api/doc-bundles/{code}/title", json={"title": " CMC - Opex - Renew bảo hành NetApp ", "rowVersion": rv})
    assert r.status_code == 200 and (r.json()["title"], r.json()["status"]) == ("CMC - Opex - Renew bảo hành NetApp", "split")
    assert editor.put(f"/api/doc-bundles/{code}/title", json={"title": "x", "rowVersion": rv}).status_code == 409
    assert editor.get("/api/doc-bundles?q=Renew bảo hành").json()["items"][0]["code"] == code


def test_roles_and_bad_pdf(app_, dapp, editor):
    viewer = _login(app_, "viewer1")
    code = _upload(editor, 3).json()["code"]
    assert viewer.get(f"/api/doc-bundles/{code}").status_code == 200
    assert viewer.get(f"/api/doc-bundles/{code}/original").status_code == 200
    assert _upload(viewer, 3).status_code == 403
    assert viewer.put(f"/api/doc-bundles/{code}/items", json={"items": [seg(1, 3)]}).status_code == 403
    assert viewer.post(f"/api/doc-bundles/{code}/split").status_code == 403
    assert viewer.post(f"/api/doc-bundles/{code}/analyze").status_code == 403
    assert viewer.put(f"/api/doc-bundles/{code}/links", json={"links": []}).status_code == 403
    assert viewer.put(f"/api/doc-bundles/{code}/title", json={"title": "x"}).status_code == 403
    assert editor.delete(f"/api/doc-bundles/{code}").status_code == 403
    assert editor.post("/api/doc-bundles", files={"file": ("x.pdf", b"%PDF-1.4 garbage", "application/pdf")}).status_code == 422
    assert editor.post("/api/doc-bundles", files={"file": ("x.pdf", make_pdf(101), "application/pdf")}).status_code == 422
    assert editor.post("/api/doc-bundles", files={"file": ("x.txt", b"hello", "text/plain")}).status_code in (400, 415, 422)
    assert _login(app_, "nobody1").get("/api/doc-bundles").status_code == 403


def test_analyze_ai_fallback_and_single_claim(dapp, editor, sync_threads, monkeypatch):
    code = _upload(editor, 6).json()["code"]
    monkeypatch.setattr(doc_ai, "enabled", lambda db: False)
    assert editor.post(f"/api/doc-bundles/{code}/analyze").status_code == 202
    d = editor.get(f"/api/doc-bundles/{code}").json()
    assert d["status"] == "review" and [(i["category"], i["pageFrom"], i["pageTo"]) for i in d["items"]] == [("other", 1, 6)]
    assert "chưa bật" in d["analyzeNote"]
    # AI on: manual item kept, AI items replaced, overlap dropped
    editor.put(f"/api/doc-bundles/{code}/items", json={"items": [seg(1, 2, "contract", source="manual"), seg(3, 6, "other", source="ai")]})
    monkeypatch.setattr(doc_ai, "enabled", lambda db: True)
    monkeypatch.setattr(doc_ai, "analyze", lambda db, u, pdf, n: ([seg(1, 3, "invoice", source="ai", confidence="high"), seg(4, 6, "cq", source="ai", confidence="high")], None))
    assert editor.post(f"/api/doc-bundles/{code}/analyze").status_code == 202
    d = editor.get(f"/api/doc-bundles/{code}").json()
    assert [(i["category"], i["pageFrom"], i["pageTo"], i["source"]) for i in d["items"]] == [
        ("contract", 1, 2, "manual"), ("invoice", 3, 3, "ai"), ("cq", 4, 6, "ai")]      # AI segment cut around the manual one
    # claim is a conditional UPDATE: a bundle already analyzing refuses a second run
    db = SessionLocal()
    db.query(DocBundle).filter_by(code=code).update({"status": "analyzing", "analyzing_at": dt.datetime.utcnow()})
    db.commit()
    db.close()
    assert editor.post(f"/api/doc-bundles/{code}/analyze").status_code == 409
    assert editor.put(f"/api/doc-bundles/{code}/items", json={"items": [seg(1, 6)]}).status_code == 409
    # stuck for > 15 minutes = failed, can be started again
    db = SessionLocal()
    db.query(DocBundle).filter_by(code=code).update({"analyzing_at": dt.datetime.utcnow() - dt.timedelta(minutes=16)})
    db.commit()
    db.close()
    assert editor.get(f"/api/doc-bundles/{code}").json()["status"] == "failed"
    assert editor.post(f"/api/doc-bundles/{code}/analyze").status_code == 202


def test_analyze_error_marks_failed(dapp, editor, sync_threads, monkeypatch):
    code = _upload(editor, 2).json()["code"]
    monkeypatch.setattr(doc_ai, "enabled", lambda db: True)

    def boom(*a):
        raise RuntimeError("x")
    monkeypatch.setattr(doc_ai, "analyze", boom)
    editor.post(f"/api/doc-bundles/{code}/analyze")
    assert editor.get(f"/api/doc-bundles/{code}").json()["status"] == "failed"


def test_attach_copy_to_payment(dapp, editor, admin):
    code = _upload(editor, 4).json()["code"]
    editor.put(f"/api/doc-bundles/{code}/items", json={"items": [seg(1, 2, "payment_request"), seg(3, 4, "invoice")]})
    d = editor.post(f"/api/doc-bundles/{code}/split").json()
    c, o, pay = _contract_payment(editor)
    s = editor.get(f"/api/doc-bundles/{code}/payment-suggest?payment_id={pay['id']}").json()
    names = {x["category"]: x["documentName"] for x in s["suggestions"]}
    assert names["payment_request"] == "Đề nghị thanh toán" and names["invoice"] == "Hóa đơn GTGT"
    item, line = d["items"][1], next(x for x in s["suggestions"] if x["category"] == "invoice")
    r = editor.post(f"/api/doc-bundles/{code}/attach-to-payment", json={"itemId": item["id"], "documentId": line["documentId"]})
    assert r.status_code == 200, r.text
    attached = next(x for x in r.json()["items"][0]["documents"] if x["id"] == line["documentId"])["file"]
    assert attached["id"] != item["file"]["id"]            # a copy, not the same SpendFile
    assert admin.delete(f"/api/doc-bundles/{code}").status_code == 200   # copy survives the bundle
    db = SessionLocal()
    assert db.get(SpendFile, attached["id"]) is not None and db.query(DocBundle).count() == 0
    db.close()


def test_attach_paid_payment_409(dapp, editor):
    code = _upload(editor, 2).json()["code"]
    editor.put(f"/api/doc-bundles/{code}/items", json={"items": [seg(1, 2, "invoice")]})
    item = editor.post(f"/api/doc-bundles/{code}/split").json()["items"][0]
    c, o, pay = _contract_payment(editor)
    db = SessionLocal()
    db.query(ContractPayment).filter_by(id=pay["id"]).update({"status": "paid", "paid_at": dt.date(2026, 11, 20)})
    db.commit()
    db.close()
    r = editor.post(f"/api/doc-bundles/{code}/attach-to-payment", json={"itemId": item["id"], "documentId": pay["documents"][0]["id"]})
    assert r.status_code == 409
    db = SessionLocal()
    assert db.query(PaymentDocument).filter(PaymentDocument.file_id.isnot(None)).count() == 0
    db.close()


def test_search_finds_bundle(dapp, editor):
    code = _upload(editor, 2, title="Biên bản kho Hà Nội").json()["code"]
    hits = editor.get("/api/search?q=kho hà").json()["items"]
    assert any(h["type"] == "docbundle" and code in h["label"] for h in hits)


def _cnt(model, **kw):
    db = SessionLocal()
    try:
        return db.query(model).filter_by(**kw).count()
    finally:
        db.close()


def test_failed_duplicate_upload_keeps_other_bundle_thumbs(dapp, editor, monkeypatch):
    pdf = make_pdf(3)
    a = editor.post("/api/doc-bundles", files={"file": ("a.pdf", pdf, "application/pdf")}).json()["code"]
    from app.spend import codes

    def boom(*x, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(codes, "next_code", boom)
    assert editor.post("/api/doc-bundles", files={"file": ("b.pdf", pdf, "application/pdf")}).status_code == 500
    monkeypatch.undo()
    assert editor.get(f"/api/doc-bundles/{a}/pages/2.png?size=l").status_code == 200


def test_missing_thumb_is_rendered_again(dapp, editor):
    from app.shared import blobstore
    from app.spend import doc_bundles as svc, files
    code = _upload(editor, 2).json()["code"]
    db = SessionLocal()
    row = db.get(SpendFile, db.query(DocBundle).filter_by(code=code).one().file_id)
    blobstore.store(row.blob_backend or "fs").delete(files._bucket(), svc.thumb_key(row.storage_key, 1, 160))
    db.close()
    assert editor.get(f"/api/doc-bundles/{code}/pages/1.png?size=s").status_code == 200


def test_resplit_history_and_delete(dapp, editor, admin):
    code = _upload(editor, 6).json()["code"]
    editor.put(f"/api/doc-bundles/{code}/items", json={"items": [seg(1, 3, "invoice"), seg(4, 6, "cq")]})
    first = editor.post(f"/api/doc-bundles/{code}/split").json()
    inv, cq = first["items"]
    # edit: the invoice keeps its pages (file kept, title only), the cq is cut differently
    r = editor.put(f"/api/doc-bundles/{code}/items", json={"items": [seg(1, 3, "invoice", title="HĐ 01"), seg(4, 5, "cq"), seg(6, 6, "other")]})
    assert r.status_code == 200 and r.json()["status"] == "review"
    assert [h["id"] for h in r.json()["history"]] == [cq["id"]] and r.json()["items"][0]["file"]["id"] == inv["file"]["id"]
    second = editor.post(f"/api/doc-bundles/{code}/split").json()
    assert second["created"] == 2 and second["files"] == 3 and second["status"] == "split"
    hist = second["history"][0]
    assert hist["file"]["id"] == cq["file"]["id"] and hist["supersededAt"]
    assert len(pdfium.PdfDocument(editor.get(f"/api/doc-bundles/{code}/items/{hist['id']}/file").content)) == 3
    assert [i["seq"] for i in second["items"]] == [1, 2, 3]
    assert editor.get(f"/api/doc-bundles?q={code}").json()["items"][0]["itemCount"] == 3
    db = SessionLocal()
    ids = {i.file_id for i in db.query(DocItem).filter(DocItem.file_id.isnot(None))}
    orig = db.query(DocBundle).filter_by(code=code).one().file_id
    db.close()
    assert len(ids) == 4                       # 2 first split + 2 re-cut (the unchanged invoice kept its file)
    assert admin.delete(f"/api/doc-bundles/{code}").status_code == 200
    db = SessionLocal()
    assert db.query(SpendFile).filter(SpendFile.id.in_(ids | {orig})).count() == 0 and db.query(DocItem).count() == 0
    db.close()


def test_stale_analysis_does_not_overwrite(dapp, editor, monkeypatch):
    from app.spend import doc_bundles as svc
    code = _upload(editor, 4).json()["code"]
    monkeypatch.setattr(doc_ai, "enabled", lambda db: True)
    monkeypatch.setattr(doc_ai, "analyze", lambda db, u, pdf, n: ([seg(1, 4, "cq", source="ai")], None))
    db = SessionLocal()
    b = db.query(DocBundle).filter_by(code=code).one()
    user = db.query(svc.User).first()
    uname = user.username
    old = svc.claim_analysis(db, b, user, None)
    # the first run goes stale (15 min) and a second one takes over with a new token
    db.query(DocBundle).filter_by(code=code).update({"analyzing_at": dt.datetime.utcnow() - dt.timedelta(minutes=16)})
    db.commit()
    db.close()
    db = SessionLocal()
    user = db.query(svc.User).filter_by(username=uname).one()
    new = svc.claim_analysis(db, db.query(DocBundle).filter_by(code=code).one(), user, None)
    db.close()
    assert svc.run_analysis(db_id(code), uname, old) is None          # old thread: nothing written
    assert _cnt(DocItem) == 0 and _status(code) == "analyzing"
    assert svc.run_analysis(db_id(code), uname, new) == {"pages": 4, "segments": 1}
    assert _status(code) == "review" and _cnt(DocItem) == 1


def db_id(code):
    db = SessionLocal()
    try:
        return db.query(DocBundle).filter_by(code=code).one().id
    finally:
        db.close()


def _status(code):
    db = SessionLocal()
    try:
        return db.query(DocBundle).filter_by(code=code).one().status
    finally:
        db.close()


def test_cancel_analysis_and_failed_is_editable(dapp, editor, monkeypatch):
    from app.spend import doc_bundles as svc
    code = _upload(editor, 4).json()["code"]
    editor.put(f"/api/doc-bundles/{code}/items", json={"items": [seg(1, 4, "invoice")]})
    assert editor.post(f"/api/doc-bundles/{code}/analyze/cancel").status_code == 409      # not analyzing
    monkeypatch.setattr(svc.threading if hasattr(svc, "threading") else __import__("threading"), "Thread", lambda *a, **k: type("T", (), {"start": lambda self: None})())
    assert editor.post(f"/api/doc-bundles/{code}/analyze").status_code == 202
    assert _status(code) == "analyzing"
    r = editor.post(f"/api/doc-bundles/{code}/analyze/cancel")
    assert r.status_code == 200 and r.json()["status"] == "review" and len(r.json()["items"]) == 1
    db = SessionLocal()
    db.query(DocBundle).filter_by(code=code).update({"status": "failed"})
    db.commit()
    db.close()
    r = editor.put(f"/api/doc-bundles/{code}/items", json={"items": [seg(1, 2, "invoice"), seg(3, 4, "cq")]})
    assert r.status_code == 200 and r.json()["status"] == "review"


def test_link_audit_normalized_and_search_escape(dapp, editor):
    code = _upload(editor, 2, title="100% hồ_sơ").json()["code"]
    assert editor.get("/api/doc-bundles?q=100%25").json()["items"][0]["code"] == code
    assert editor.get("/api/doc-bundles?q=zz%25").json()["items"] == []


def test_for_payment_picks_from_opex_bundle(app_, dapp, editor):
    c, o, pay = _contract_payment(editor)
    code = _upload(editor, 4).json()["code"]
    editor.put(f"/api/doc-bundles/{code}/links", json={"links": [{"kind": "opex", "id": o["id"]}]})
    editor.put(f"/api/doc-bundles/{code}/items", json={"items": [seg(1, 2, "contract"), seg(3, 4, "invoice")]})
    editor.post(f"/api/doc-bundles/{code}/split")
    other = _upload(editor, 2).json()["code"]                       # not linked to this contract / Opex
    editor.put(f"/api/doc-bundles/{other}/items", json={"items": [seg(1, 2, "invoice")]})
    editor.post(f"/api/doc-bundles/{other}/split")
    r = editor.get(f"/api/doc-bundles/for-payment/{pay['id']}")
    assert r.status_code == 200, r.text
    d = r.json()
    inv = next(x for x in pay["documents"] if x["name"] == "Hóa đơn GTGT")
    assert [(i["bundleCode"], i["category"]) for i in d["items"]] == [(code, "contract"), (code, "invoice")]
    con = [x["id"] for x in pay["documents"] if "hợp đồng" in x["name"].lower()]      # the default checklist has a contract line too
    assert [i["matchDocumentIds"] for i in d["items"]] == [con, [inv["id"]]] and len(con) == 1
    assert d["payment"]["id"] == pay["id"] and any(x["name"] == "Hóa đơn GTGT" and not x["hasFile"] for x in d["lines"])
    assert editor.get("/api/doc-bundles/for-payment/999999").status_code == 404
    assert _login(app_, "viewer1").get(f"/api/doc-bundles/for-payment/{pay['id']}").status_code == 200
