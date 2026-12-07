"""Gắn tài liệu đã tách vào đợt = tự liên kết bộ hồ sơ với hợp đồng (D14): chỉ thêm, idempotent, cùng commit."""
from app.database import SessionLocal
from app.models import AuditLog
from app.spend.models import Contract, DocBundle, DocLink, OpexItem

from test_doc_bundles_api import _contract_payment, _upload, dapp, seg  # noqa: F401  (fixtures)
from test_spend_doc_bulk import _all_pairs, _url
from test_spend_opex import _login, admin, app_, editor  # noqa: F401  (fixtures)


BASE = [0]     # audit rows of earlier tests (bundle codes repeat after cleanup)


def _bundle(editor, link, cats=("invoice",)):
    """Split bundle with one link (`link` = (kind, id))."""
    db = SessionLocal()
    BASE[0] = db.query(AuditLog.id).order_by(AuditLog.id.desc()).limit(1).scalar() or 0
    db.close()
    code = _upload(editor, 2 * len(cats)).json()["code"]
    editor.put(f"/api/doc-bundles/{code}/links", json={"links": [{"kind": link[0], "id": link[1]}]})
    editor.put(f"/api/doc-bundles/{code}/items", json={"items": [seg(2 * k + 1, 2 * k + 2, c) for k, c in enumerate(cats)]})
    return code, editor.post(f"/api/doc-bundles/{code}/split").json()["items"]


def _state(code, cid):
    db = SessionLocal()
    try:
        b = db.query(DocBundle).filter_by(code=code).one()
        n = db.query(DocLink).filter_by(bundle_id=b.id, contract_id=cid).count()
        a = [x for x in db.query(AuditLog).filter_by(action="spend.docs.links") if f'"code": "{code}"' in x.detail
             and '"auto": true' in x.detail and x.id > BASE[0]]
        return n, b.row_version, len(a)
    finally:
        db.close()


def _ids(c, o):
    db = SessionLocal()
    try:
        return db.query(Contract.id).filter_by(code=c["code"]).scalar(), db.query(OpexItem.id).filter_by(code=o["code"]).scalar()
    finally:
        db.close()


def _pair(code, item, doc):
    return {"pairs": [{"bundle": code, "itemId": item["id"], "documentId": doc["id"]}]}


def test_links_contract_once(dapp, editor):
    c, o, pay = _contract_payment(editor)
    cid, oid = _ids(c, o)
    pay2 = editor.post(f"/api/spend/contracts/{c['code']}/payments", json={"title": "Đợt 2", "amount": 100}).json()["items"][-1]
    code, items = _bundle(editor, ("opex", oid), ("invoice", "invoice"))
    assert _state(code, cid) == (0, _state(code, cid)[1], 0)
    v0 = _state(code, cid)[1]
    r = editor.post(_url(c, pay), json=_pair(code, items[0], pay["documents"][0]))
    assert r.status_code == 200, r.text
    assert _state(code, cid) == (1, v0 + 1, 1)
    r = editor.post(_url(c, pay2), json=_pair(code, items[1], pay2["documents"][0]))
    assert r.status_code == 200, r.text
    assert _state(code, cid) == (1, v0 + 1, 1)


def test_payment_linked_bundle_also_gets_contract_link(dapp, editor):
    """A link to the instalment alone does not show on the contract card (Gate 2 F3): the contract link is added once."""
    c, o, pay = _contract_payment(editor)
    cid, _ = _ids(c, o)
    code, items = _bundle(editor, ("payment", pay["id"]))
    v0 = _state(code, cid)[1]
    assert editor.post(_url(c, pay), json=_pair(code, items[0], pay["documents"][0])).status_code == 200
    assert _state(code, cid) == (1, v0 + 1, 1)
    assert editor.post(_url(c, pay), json=_pair(code, items[1] if len(items) > 1 else items[0], pay["documents"][0])).status_code in (200, 409)
    assert _state(code, cid)[0] == 1


def test_bulk_two_bundles_each_linked(dapp, editor):
    c, o, pay = _contract_payment(editor)
    cid, oid = _ids(c, o)
    editor.post(f"/api/spend/contracts/{c['code']}/payments/{pay['id']}/documents", json={"name": "Hóa đơn GTGT bổ sung 1"})
    a, _ = _bundle(editor, ("opex", oid))
    b, _ = _bundle(editor, ("opex", oid))
    pairs = _all_pairs(editor, pay)
    assert {p["bundle"] for p in pairs} == {a, b}
    assert editor.post(_url(c, pay), json={"pairs": pairs}).status_code == 200
    assert _state(a, cid)[0] == 1 and _state(b, cid)[0] == 1


def test_error_writes_no_link(dapp, editor):
    c, o, pay = _contract_payment(editor)
    cid, oid = _ids(c, o)
    code, items = _bundle(editor, ("opex", oid), ("invoice", "invoice"))
    v0 = _state(code, cid)[1]
    body = _pair(code, items[0], pay["documents"][0])
    assert editor.post(_url(c, pay), json=body).status_code == 200
    db = SessionLocal()
    db.query(DocLink).filter_by(contract_id=cid).delete()          # undo, then the retry hits require_empty
    db.commit()
    db.close()
    assert editor.post(_url(c, pay), json=body).status_code == 409
    assert _state(code, cid)[0] == 0 and _state(code, cid)[1] == v0 + 1


def test_plain_upload_creates_no_link(dapp, editor):
    c, o, pay = _contract_payment(editor)
    cid, _ = _ids(c, o)
    r = editor.post(f"/api/spend/contracts/{c['code']}/payments/{pay['id']}/documents/{pay['documents'][0]['id']}/file",
                    files={"file": ("a.pdf", b"%PDF-1.4\n%%EOF\n", "application/pdf")})
    db = SessionLocal()
    n = db.query(DocLink).filter_by(contract_id=cid).count()
    db.close()
    assert n == 0, r.text


def test_attach_to_payment_single_line_links(dapp, editor):
    c, o, pay = _contract_payment(editor)
    cid, oid = _ids(c, o)
    code, items = _bundle(editor, ("opex", oid))
    r = editor.post(f"/api/doc-bundles/{code}/attach-to-payment", json={"itemId": items[0]["id"], "documentId": pay["documents"][0]["id"]})
    assert r.status_code == 200, r.text
    assert _state(code, cid)[0] == 1
