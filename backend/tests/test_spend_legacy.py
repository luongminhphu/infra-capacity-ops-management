"""Old-data entry paths: instalment paid straight from pending, signing date, imported approved tờ trình,
quotation packages tied to an Opex item."""
import datetime as dt

import pytest

from app.database import SessionLocal
from app.models import AuditLog
from app.spend.fiscal import today_vn
from app.spend.models import Contract, ContractPayment, Proposal

from test_spend_opex import _cat_id, _login, _opex, admin, app_, editor  # noqa: F401  (fixtures)
from test_spend_proposals import template
from test_spend_quotes import _new_request, _quote_file, _upload

PDF = b"%PDF-1.7 old signed"


@pytest.fixture()
def opex(editor):
    return editor.post("/api/spend/opex", json=_opex(assets=[], amountNet=1_000_000_000)).json()


@pytest.fixture()
def contract(editor, opex):
    return editor.post("/api/spend/contracts", json={"title": "HĐ bảo hành", "opexCode": opex["code"]}).json()


def _pay_url(c, *parts):
    return "/".join([f"/api/spend/contracts/{c['code']}/payments", *map(str, parts)])


def test_legacy_paid_from_pending(app_, admin, editor, contract):
    approver = _login(app_, "approver1")
    pid = editor.post(_pay_url(contract), json={"title": "Đợt 1", "amount": 500_000_000}).json()["items"][0]["id"]
    url = _pay_url(contract, pid, "paid")
    assert editor.post(url, json={"legacy": True, "paidAt": "2024-03-01"}).status_code == 403
    assert approver.post(url, json={}).status_code == 409                          # no legacy flag: old rule
    assert approver.post(url, json={"legacy": True}).status_code == 400            # paidAt required
    future = (today_vn() + dt.timedelta(days=1)).isoformat()
    assert approver.post(url, json={"legacy": True, "paidAt": future}).status_code == 400
    # instalment created today: paid today is a live payment (checklist route), 1999 is a typo
    assert approver.post(url, json={"legacy": True, "paidAt": today_vn().isoformat()}).status_code == 400
    assert approver.post(url, json={"legacy": True, "paidAt": "1999-12-31"}).status_code == 400
    r = approver.post(url, json={"legacy": True, "paidAt": "2024-03-01", "paidAmount": 450_000_000, "paymentRef": "UNC-77"})
    assert r.status_code == 200, r.text
    it = r.json()["items"][0]
    assert (it["status"], it["paidAt"], it["paidAmount"], it["paymentRef"], it["submittedAt"]) == (
        "paid", "2024-03-01", 450_000_000, "UNC-77", None)
    db = SessionLocal()
    try:
        assert db.get(ContractPayment, pid).submitted_by is None
        a = db.query(AuditLog).filter_by(action="spend.payment.paid_legacy").order_by(AuditLog.id.desc()).first()
        assert contract["code"] in a.detail and '"seq": 1' in a.detail and '"paymentRef": "UNC-77"' in a.detail
    finally:
        db.close()
    assert admin.post(_pay_url(contract, pid, "unpay")).json()["items"][0]["status"] == "pending"


def test_sign_with_signing_date(app_, editor, contract):
    approver = _login(app_, "approver1")
    code = contract["code"]
    future = (today_vn() + dt.timedelta(days=1)).isoformat()
    assert approver.post(f"/api/spend/contracts/{code}/sign", files={"file": ("a.pdf", PDF)}, data={"signedAt": future}).status_code == 400
    r = approver.post(f"/api/spend/contracts/{code}/sign", files={"file": ("a.pdf", PDF)}, data={"signedAt": "2024-03-15"})
    assert r.status_code == 200, r.text
    assert r.json()["signedAt"].startswith("2024-03-15")
    db = SessionLocal()
    try:
        assert db.query(Contract).filter_by(code=code).one().signed_at == dt.datetime(2024, 3, 15, 5, 0)
    finally:
        db.close()


def _tpl(admin, kind="A"):
    r = admin.post("/api/spend/proposals/templates", files={"file": ("mau.docx", template())}, data={"kind": kind, "name": f"Mẫu {kind}"})
    assert r.status_code == 200, r.text


def test_normal_approval_records_approver(app_, admin, editor, opex):
    _tpl(admin)
    approver = _login(app_, "approver1")
    tid = admin.get("/api/spend/proposals/templates").json()[0]["id"]
    p = editor.post("/api/spend/proposals", json={"kind": "A", "templateId": tid, "subject": "Gia hạn", "opexCodes": [opex["code"]]}).json()
    assert p["approvedAt"] is None and p["imported"] is False
    db = SessionLocal()
    db.query(Proposal).update({"status": "submitted", "file_id": None})
    db.commit()
    db.close()
    r = approver.post(f"/api/spend/proposals/{p['code']}/status/approve")
    assert r.status_code == 200, r.text
    assert r.json()["approvedAt"] is not None and r.json()["approvedBy"] == "approver1" and r.json()["imported"] is False


def test_import_approved_proposal(app_, admin, editor, opex):
    approver = _login(app_, "approver1")
    viewer = _login(app_, "viewer1")
    form = {"kind": "A", "subject": "Gia hạn bảo hành 2024", "opexCodes": opex["code"], "approvedAt": "2024-02-20"}
    files = {"file": ("tt.pdf", PDF)}
    assert viewer.post("/api/spend/proposals/import", data=form, files=files).status_code == 403
    assert editor.post("/api/spend/proposals/import", data=form, files=files).status_code == 403
    assert approver.post("/api/spend/proposals/import", data=form, files=files).status_code == 409      # no template yet
    _tpl(admin)
    assert approver.post("/api/spend/proposals/import", data=form, files={"file": ("tt.docx", b"PK\x03\x04 x")}).status_code == 415
    future = (today_vn() + dt.timedelta(days=1)).isoformat()
    assert approver.post("/api/spend/proposals/import", data={**form, "approvedAt": future}, files=files).status_code == 400
    r = approver.post("/api/spend/proposals/import", data=form, files=files)
    assert r.status_code == 200, r.text
    p = r.json()
    assert (p["status"], p["imported"], p["approvedBy"], [o["code"] for o in p["opex"]]) == ("approved", True, "approver1", [opex["code"]])
    assert p["approvedAt"].startswith("2024-02-20") and p["code"].split("-")[1] == "2024"
    assert editor.get(f"/api/spend/files/{p['file']['id']}").content == PDF
    assert approver.post("/api/spend/proposals/import", data={**form, "approvedAt": "0204-02-20"}, files=files).status_code == 400
    # typed in by mistake: admin can delete an imported one, never a normally approved one
    assert admin.delete(f"/api/spend/proposals/{p['code']}").status_code == 200
    assert admin.get(f"/api/spend/proposals/{p['code']}").status_code == 404


def test_quote_package_tied_to_opex(app_, editor, opex):
    r = editor.post("/api/spend/quotes", json={"title": "Gói Opex", "workstream": "network", "opexCode": opex["code"]})
    assert r.status_code == 200 and r.json()["opexCode"] == opex["code"]
    cpx = editor.post("/api/spend/quotes", json={"title": "Gói 2", "workstream": "network", "opexCode": opex["code"],
                                                 "capexCode": "CPX-2026-9999"})
    assert cpx.status_code == 400
    code = r.json()["code"]
    # PUT without the keys keeps the link
    r2 = editor.put(f"/api/spend/quotes/{code}", json={"title": "Gói Opex đổi tên", "workstream": "network"})
    assert r2.status_code == 200 and r2.json()["opexCode"] == opex["code"]
    assert editor.put(f"/api/spend/quotes/{code}", json={"title": "x", "opexCode": ""}).json()["opexCode"] is None


def test_quote_opex_to_capex_and_contract_and_delete(app_, admin, editor, opex):
    code = _new_request(editor, title="Thay switch FL9", opexCode=opex["code"])["code"]
    q = _upload(editor, code, "Alpha", _quote_file(price_core=450_000_000)).json()["quotations"][-1]
    editor.post(f"/api/spend/quotes/{code}/quotations/{q['id']}/verify")
    _login(app_, "approver1").post(f"/api/spend/quotes/{code}/select", json={"quotationId": q["id"], "reason": "Giá thấp nhất"})
    assert editor.post(f"/api/spend/quotes/{code}/capex", json={"categoryId": _cat_id()}).status_code == 409
    c = editor.post(f"/api/spend/quotes/{code}/contract")
    assert c.status_code == 200, c.text
    ct = editor.get(f"/api/spend/contracts/{c.json()['contractCode']}").json()
    assert ct["linkKind"] == "opex" and ct["linkCode"] == opex["code"]
    assert editor.post(f"/api/spend/quotes/{code}/contract").status_code == 409
    # capex + opex together is refused on update too
    cp = _new_request(editor, title="Gói Capex")
    assert editor.put(f"/api/spend/quotes/{cp['code']}", json={"title": "x", "opexCode": opex["code"], "capexCode": "CPX-X"}).status_code == 400
    # a quote package blocks deleting the Opex item (check on a fresh item without contract / proposal)
    o2 = editor.post("/api/spend/opex", json=_opex(assets=[])).json()
    editor.put(f"/api/spend/quotes/{cp['code']}", json={"title": "x", "opexCode": o2["code"]})
    d = admin.delete(f"/api/spend/opex/{o2['code']}")
    assert d.status_code == 409 and "gói báo giá" in d.json()["detail"]


def test_capex_back_to_draft_keeps_opex_with_quote_package(app_, editor):
    from test_spend_capex import _opex_of, _project
    approver = _login(app_, "approver1")
    p = editor.post("/api/spend/capex", json=_project()).json()
    approver.post(f"/api/spend/capex/{p['code']}/status", json={"status": "approved"})
    codes = sorted(c for c, *_ in _opex_of(p["code"]).values())
    assert len(codes) == 2
    assert editor.post("/api/spend/quotes", json={"title": "Chào giá gia hạn", "workstream": "network",
                                                  "opexCode": codes[0]}).status_code == 200
    r = approver.post(f"/api/spend/capex/{p['code']}/status", json={"status": "draft"})
    assert r.status_code == 200, r.text
    assert r.json()["reconcile"]["kept"] == [codes[0]] and r.json()["reconcile"]["removed"] == [codes[1]]
