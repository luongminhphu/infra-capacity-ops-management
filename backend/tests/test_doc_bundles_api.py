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
    assert editor.get("/api/doc-bundles?q=thanh toán").json()["items"][0]["itemCount"] == 3
    # re-split keeps the old child files
    old_ids = {i["file"]["id"] for i in its}
    assert editor.post(f"/api/doc-bundles/{code}/split").status_code == 200
    db = SessionLocal()
    assert db.query(SpendFile).filter(SpendFile.id.in_(old_ids)).count() == 3
    db.close()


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
    assert [(i["category"], i["pageFrom"], i["pageTo"], i["source"]) for i in d["items"]] == [("contract", 1, 2, "manual"), ("cq", 4, 6, "ai")]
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
