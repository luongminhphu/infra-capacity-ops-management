"""Contract value: pre-filled from Opex / quotation, editable after signing, base for % instalments."""
import json

from app.database import SessionLocal
from app.models import AuditLog
from app.spend.models import ProposalContract

from test_spend_opex import _login, _opex, admin, app_, editor  # noqa: F401  (fixtures)
from test_spend_proposals import _create, tpl  # noqa: F401  (fixtures / helper)


def _contract(editor, **kw):
    o = editor.post("/api/spend/opex", json=_opex(assets=[], amountNet=100_000_000)).json()     # 110.000.000 after VAT
    c = editor.post("/api/spend/contracts", json={"title": "HĐ", "opexCode": o["code"], **kw}).json()
    return o, c


def test_created_from_opex_and_edited_after_signing(app_, editor):
    approver = _login(app_, "approver1")
    o, c = _contract(editor)
    assert (c["value"], c["valueSource"]) == (110_000_000, f"Theo khoản Opex {o['code']}")
    ok = approver.post(f"/api/spend/contracts/{c['code']}/sign", files={"file": ("ky.pdf", b"%PDF-1.7 signed")})
    assert ok.status_code == 200 and ok.json()["status"] == "signed"
    url = f"/api/spend/contracts/{c['code']}/value"
    assert editor.put(url, json={"value": 99_000_000}).status_code == 403
    assert approver.put(url, json={"value": -1}).status_code == 400
    d = approver.put(url, json={"value": 99_000_000, "note": "Theo hợp đồng đã ký"}).json()
    assert (d["value"], d["valueSource"]) == (99_000_000, "Theo hợp đồng đã ký")
    db = SessionLocal()
    row = db.query(AuditLog).filter_by(action="spend.contract.value").one()
    detail = json.loads(row.detail)
    db.close()
    assert detail["before"]["value"] == 110_000_000 and detail["after"]["value"] == 99_000_000
    # Percent instalments use the contract value, not the Opex budget; the one completing 100 % takes the remainder.
    pay = f"/api/spend/contracts/{c['code']}/payments"
    r = editor.post(pay, json={"title": "Đợt 1", "percent": 30}).json()
    assert r["contractValue"] == 99_000_000 and r["items"][0]["amount"] == 29_700_000
    r = editor.post(pay, json={"title": "Đợt 2", "percent": 70}).json()
    assert r["items"][1]["amount"] == 69_300_000 and r["plannedTotal"] == 99_000_000


def test_explicit_value_and_proposal_link(editor, tpl):
    p, o = _create(editor, tpl)
    c = editor.post("/api/spend/contracts", json={"title": "HĐ", "opexCode": o["code"], "proposalCode": p["code"],
                                                  "value": 50_000_000, "valueNote": "Theo thương lượng"}).json()
    assert (c["value"], c["valueSource"]) == (50_000_000, "Theo thương lượng")
    db = SessionLocal()
    assert db.query(ProposalContract).count() == 1
    db.close()
    # Proposal about another line, unknown proposal.
    other = editor.post("/api/spend/opex", json=_opex(assets=[])).json()
    body = {"title": "HĐ", "opexCode": other["code"]}
    assert editor.post("/api/spend/contracts", json={**body, "proposalCode": p["code"]}).status_code == 400
    assert editor.post("/api/spend/contracts", json={**body, "proposalCode": "TT-0000-0000"}).status_code == 400
    assert editor.post("/api/spend/contracts", json={**body, "value": -5}).status_code == 400
