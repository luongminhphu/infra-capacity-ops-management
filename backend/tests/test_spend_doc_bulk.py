"""Gắn hàng loạt tài liệu đã tách vào checklist một đợt — gợi ý 1–1, all-or-nothing, quyền."""
import os


from app.database import SessionLocal
from app.spend import files
from app.spend.models import ContractPayment, PaymentDocument

from test_doc_bundles_api import _contract_payment, _upload, dapp, seg  # noqa: F401  (fixtures)
from test_spend_opex import _login, admin, app_, editor  # noqa: F401  (fixtures)


def _setup(editor, cats, extra_invoice_lines=1):
    """A payment with `extra_invoice_lines` more invoice lines, and one split bundle linked to it with `cats`."""
    c, o, pay = _contract_payment(editor)
    for n in range(extra_invoice_lines):
        editor.post(f"/api/spend/contracts/{c['code']}/payments/{pay['id']}/documents", json={"name": f"Hóa đơn GTGT bổ sung {n + 1}"})
    code = _upload(editor, 2 * len(cats)).json()["code"]
    editor.put(f"/api/doc-bundles/{code}/links", json={"links": [{"kind": "payment", "id": pay["id"]}]})
    editor.put(f"/api/doc-bundles/{code}/items", json={"items": [seg(2 * k + 1, 2 * k + 2, cat) for k, cat in enumerate(cats)]})
    items = editor.post(f"/api/doc-bundles/{code}/split").json()["items"]
    return c, pay, code, items


def _lines(pay_id):
    db = SessionLocal()
    try:
        return {d.name: (d.file_id, d.done) for d in db.query(PaymentDocument).filter_by(payment_id=pay_id)}
    finally:
        db.close()


def _url(c, pay):
    return f"/api/spend/contracts/{c['code']}/payments/{pay['id']}/documents/attach-items"


def _blobs():
    d = files.files_dir()
    return {os.path.join(r, f) for r, _, fs in os.walk(d) for f in fs}


def test_plan_is_one_to_one(dapp, editor):
    c, pay, code, items = _setup(editor, ["invoice", "invoice", "invoice"])      # default invoice line + 1 extra = 2 lines
    plan = editor.get(f"/api/doc-bundles/payment-plan/{pay['id']}").json()
    assert [p["bundle"] for p in plan["pairs"]] == [code, code] and len({p["documentId"] for p in plan["pairs"]}) == 2
    assert [p["itemId"] for p in plan["pairs"]] == [items[0]["id"], items[1]["id"]]
    assert [u["itemId"] for u in plan["unmatched"]] == [items[2]["id"]] and plan["attached"] == []
    assert editor.get("/api/doc-bundles/payment-plan/999999").status_code == 404
    assert _login(dapp, "viewer1").get(f"/api/doc-bundles/payment-plan/{pay['id']}").status_code == 200


def test_attach_items_ok_keeps_done_false(dapp, editor):
    c, pay, code, items = _setup(editor, ["invoice", "invoice"])
    plan = editor.get(f"/api/doc-bundles/payment-plan/{pay['id']}").json()["pairs"]
    r = editor.post(_url(c, pay), json={"pairs": [{"bundle": p["bundle"], "itemId": p["itemId"], "documentId": p["documentId"]} for p in plan]})
    assert r.status_code == 200, r.text
    st = _lines(pay["id"])
    assert all(st[p["documentName"]][0] and st[p["documentName"]][1] is False for p in plan)
    assert editor.get(f"/api/doc-bundles/payment-plan/{pay['id']}").json()["attached"] != []


def test_attach_items_foreign_document_writes_nothing(dapp, editor):
    c, pay, code, items = _setup(editor, ["invoice", "invoice"])
    other_pay = _contract_payment(editor)[2]
    mine = editor.get(f"/api/doc-bundles/payment-plan/{pay['id']}").json()["pairs"]
    before = _blobs()
    r = editor.post(_url(c, pay), json={"pairs": [
        {"bundle": code, "itemId": items[0]["id"], "documentId": mine[0]["documentId"]},
        {"bundle": code, "itemId": items[1]["id"], "documentId": other_pay["documents"][0]["id"]}]})
    assert r.status_code == 404
    assert all(v[0] is None for v in _lines(pay["id"]).values()) and _blobs() == before


def test_attach_items_store_error_rolls_back(dapp, editor, monkeypatch):
    c, pay, code, items = _setup(editor, ["invoice", "invoice"])
    mine = editor.get(f"/api/doc-bundles/payment-plan/{pay['id']}").json()["pairs"]
    real, calls, discarded = files.store, [], []
    def flaky(*a, **k):
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("disk full")
        return real(*a, **k)
    real_discard = files.discard
    monkeypatch.setattr(files, "store", flaky)
    monkeypatch.setattr(files, "discard", lambda t: (discarded.append(t), real_discard(t)))
    before = _blobs()
    r = editor.post(_url(c, pay), json={"pairs": [{"bundle": p["bundle"], "itemId": p["itemId"], "documentId": p["documentId"]} for p in mine]})
    assert r.status_code == 500
    assert len(discarded) == 1 and all(v[0] is None for v in _lines(pay["id"]).values()) and _blobs() == before


def test_attach_items_conflicts_and_roles(dapp, editor):
    c, pay, code, items = _setup(editor, ["invoice", "invoice"])
    mine = editor.get(f"/api/doc-bundles/payment-plan/{pay['id']}").json()["pairs"]
    one = {"pairs": [{"bundle": code, "itemId": items[0]["id"], "documentId": mine[0]["documentId"]}]}
    assert _login(dapp, "viewer1").post(_url(c, pay), json=one).status_code == 403
    assert editor.post(_url(c, pay), json={"pairs": []}).status_code == 400
    dup = {"pairs": [one["pairs"][0], {**one["pairs"][0], "itemId": items[1]["id"]}]}
    assert editor.post(_url(c, pay), json=dup).status_code == 400
    assert editor.post(_url(c, pay), json=one).status_code == 200
    r = editor.post(_url(c, pay), json=one)                                         # line already has a file
    assert r.status_code == 409 and mine[0]["documentName"] in r.json()["detail"]
    db = SessionLocal()
    db.query(ContractPayment).filter_by(id=pay["id"]).update({"status": "submitted"})
    db.commit()
    db.close()
    assert editor.post(_url(c, pay), json={"pairs": [{"bundle": code, "itemId": items[1]["id"], "documentId": mine[1]["documentId"]}]}).status_code == 409


def _all_pairs(editor, pay):
    plan = editor.get(f"/api/doc-bundles/payment-plan/{pay['id']}").json()["pairs"]
    return [{"bundle": p["bundle"], "itemId": p["itemId"], "documentId": p["documentId"]} for p in plan]


def test_plan_skips_attached_across_payments(dapp, editor):
    c, pay, code, items = _setup(editor, ["invoice", "invoice"])
    body = {"pairs": _all_pairs(editor, pay)}
    assert editor.post(_url(c, pay), json=body).status_code == 200
    plan = editor.get(f"/api/doc-bundles/payment-plan/{pay['id']}").json()
    assert plan["pairs"] == [] and [a["itemId"] for a in plan["attached"]] == [items[0]["id"], items[1]["id"]]
    pay2 = editor.post(f"/api/spend/contracts/{c['code']}/payments", json={"title": "Đợt 2", "amount": 1000}).json()["items"][-1]
    db = SessionLocal()
    cid = db.query(ContractPayment.contract_id).filter_by(id=pay["id"]).scalar()
    db.close()
    editor.put(f"/api/doc-bundles/{code}/links", json={"links": [{"kind": "payment", "id": pay["id"]}, {"kind": "contract", "id": cid}]})
    assert editor.get(f"/api/doc-bundles/for-payment/{pay2['id']}").json()["items"] != []        # visible to the 2nd instalment...
    plan2 = editor.get(f"/api/doc-bundles/payment-plan/{pay2['id']}").json()
    assert plan2["pairs"] == [] and len(plan2["attached"]) == 2                                   # ...but not suggested again


def test_attach_items_conflicts_are_found_before_any_blob_is_read(dapp, editor, monkeypatch):
    from app.spend import doc_bundles
    c, pay, code, items = _setup(editor, ["invoice", "invoice"])
    body = {"pairs": _all_pairs(editor, pay)}
    reads = []
    real = doc_bundles.read_file
    monkeypatch.setattr(doc_bundles, "read_file", lambda row: reads.append(row.id) or real(row))
    before = _blobs()
    other = SessionLocal()
    other.query(ContractPayment).filter_by(id=pay["id"]).update({"status": "submitted"})      # submitted meanwhile
    other.commit()
    assert editor.post(_url(c, pay), json=body).status_code == 409
    other.query(ContractPayment).filter_by(id=pay["id"]).update({"status": "pending"})
    d = other.query(PaymentDocument).filter_by(id=body["pairs"][1]["documentId"]).one()
    f, tmp, final = files.store(other, b"%PDF-1.4 other", "other.pdf", "t")                    # a competitor filled line 2
    d.file_id = f.id
    other.commit()
    files.finalize(tmp, final)
    other.close()
    kept = _blobs() - before
    r = editor.post(_url(c, pay), json=body)
    assert r.status_code == 409 and "đã có file" in r.json()["detail"]
    assert reads == [] and _blobs() - before == kept and len(kept) == 1                        # nothing read, only the competitor's file
    assert _lines(pay["id"])[body_name(pay, body, 0)][0] is None


def body_name(pay, body, k):
    db = SessionLocal()
    try:
        return db.get(PaymentDocument, body["pairs"][k]["documentId"]).name
    finally:
        db.close()


def test_attach_items_total_size_limit(dapp, editor, monkeypatch):
    from app.routers import spend_payments
    c, pay, code, items = _setup(editor, ["invoice", "invoice"])
    monkeypatch.setattr(spend_payments, "MAX_BULK_BYTES", 10)
    before = _blobs()
    r = editor.post(_url(c, pay), json={"pairs": _all_pairs(editor, pay)})
    assert r.status_code == 413 and "100 MB" in r.json()["detail"]
    assert all(v[0] is None for v in _lines(pay["id"]).values()) and _blobs() == before


def test_attach_items_rejects_bundle_not_linked_to_the_payment(dapp, editor):
    """Only bundles linked to the instalment / contract / its Opex or Capex — same scope as the suggestion."""
    c, pay, code, items = _setup(editor, ["invoice"])
    c2, pay2, code2, items2 = _setup(editor, ["invoice"])      # another contract's bundle
    line = editor.get(f"/api/doc-bundles/payment-plan/{pay['id']}").json()["pairs"][0]["documentId"]
    r = editor.post(_url(c, pay), json={"pairs": [{"bundle": code2, "itemId": items2[0]["id"], "documentId": line}]})
    assert r.status_code == 404
    assert all(v[0] is None for v in _lines(pay["id"]).values())
