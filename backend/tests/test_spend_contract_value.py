"""Contract value: pre-filled from Opex / quotation, editable after signing, base for % instalments."""
import json

from app.database import SessionLocal
from app.models import AuditLog
from app.spend.models import Proposal, ProposalContract

from test_spend_opex import _login, _opex, admin, app_, editor  # noqa: F401  (fixtures)
from test_spend_proposals import _create, tpl  # noqa: F401  (fixtures / helper)


def _contract(editor, **kw):
    o = editor.post("/api/spend/opex", json=_opex(assets=[], amountNet=100_000_000)).json()     # 110.000.000 after VAT
    c = editor.post("/api/spend/contracts", json={"title": "HĐ", "opexCode": o["code"], **kw}).json()
    return o, c


def _approve(code):
    db = SessionLocal()
    db.query(Proposal).filter_by(code=code).update({"status": "approved"})
    db.commit()
    db.close()


def test_opex_contract_follows_live_budget(editor):
    o, c = _contract(editor)
    assert (c["value"], c["valueOverridden"]) == (110_000_000, False) and c["valueSource"] == f"Theo ngân sách khoản Opex {o['code']}"
    r = editor.put(f"/api/spend/opex/{o['code']}", json={**_opex(assets=[], amountNet=120_000_000), "rowVersion": o["rowVersion"]})
    assert r.status_code == 200, r.text
    assert editor.get(f"/api/spend/contracts/{c['code']}").json()["value"] == 132_000_000
    r = editor.post(f"/api/spend/contracts/{c['code']}/payments", json={"title": "Đợt", "percent": 30}).json()
    assert r["items"][0]["amount"] == 39_600_000


def test_created_from_opex_and_edited_after_signing(app_, editor):
    approver = _login(app_, "approver1")
    o, c = _contract(editor)
    assert approver.put(f"/api/spend/contracts/{c['code']}/value", json={}).status_code == 400      # key missing: not a clear
    approver.put(f"/api/spend/contracts/{c['code']}/value", json={"value": 110_000_000, "note": f"Theo khoản Opex {o['code']}"})
    ok = approver.post(f"/api/spend/contracts/{c['code']}/sign", files={"file": ("ky.pdf", b"%PDF-1.7 signed")})
    assert ok.status_code == 200 and ok.json()["status"] == "signed"
    url = f"/api/spend/contracts/{c['code']}/value"
    assert editor.put(url, json={"value": 99_000_000}).status_code == 403
    assert approver.put(url, json={"value": -1}).status_code == 400
    d = approver.put(url, json={"value": 99_000_000, "note": "Theo hợp đồng đã ký"}).json()
    assert (d["value"], d["valueOverridden"], d["valueSource"]) == (99_000_000, True, "Theo hợp đồng đã ký")
    row = next(x for x in editor.get("/api/spend/contracts").json() if x["code"] == c["code"])      # list and detail agree
    assert (row["value"], row["valueOverridden"], row["valueSource"]) == (99_000_000, True, "Theo hợp đồng đã ký")
    db = SessionLocal()
    rows = [json.loads(r.detail) for r in db.query(AuditLog).filter_by(action="spend.contract.value")]
    detail = next(d for d in rows if d["code"] == c["code"] and d["after"]["value"] == 99_000_000)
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
    assert editor.post("/api/spend/contracts", json={"title": "HĐ", "opexCode": o["code"], "proposalCode": p["code"]}).status_code == 400
    _approve(p["code"])
    c = editor.post("/api/spend/contracts", json={"title": "HĐ", "opexCode": o["code"], "proposalCode": p["code"],
                                                  "value": 50_000_000, "valueNote": "Theo thương lượng"}).json()
    assert (c["value"], c["valueSource"]) == (50_000_000, "Theo thương lượng")
    db = SessionLocal()
    assert db.query(ProposalContract).count() == 1
    audit = [json.loads(r.detail) for r in db.query(AuditLog).filter_by(action="spend.proposal.link_contract")]
    db.close()
    assert audit == [{"code": p["code"], "contract": c["code"]}]      # same audit row as linking from the tờ trình
    # Proposal about another line, unknown proposal.
    other = editor.post("/api/spend/opex", json=_opex(assets=[])).json()
    body = {"title": "HĐ", "opexCode": other["code"]}
    assert editor.post("/api/spend/contracts", json={**body, "proposalCode": p["code"]}).status_code == 400
    assert editor.post("/api/spend/contracts", json={**body, "proposalCode": "TT-0000-0000"}).status_code == 400
    assert editor.post("/api/spend/contracts", json={**body, "value": -5}).status_code == 400


def test_zero_value_rejected(app_, editor):
    o, c = _contract(editor)
    assert editor.post("/api/spend/contracts", json={"title": "HĐ", "opexCode": o["code"], "value": 0}).status_code == 400
    r = _login(app_, "approver1").put(f"/api/spend/contracts/{c['code']}/value", json={"value": 0})
    assert r.status_code == 400 and "lớn hơn 0" in r.text
    assert editor.get(f"/api/spend/contracts/{c['code']}").json()["value"] == 110_000_000


def test_can_create_contract_from_proposal(editor, tpl):
    p, o = _create(editor, tpl)
    get = lambda: editor.get(f"/api/spend/proposals/{p['code']}").json()  # noqa: E731
    assert get()["canCreateContract"] is False                      # not approved yet
    _approve(p["code"])
    assert get()["canCreateContract"] is True
    editor.post("/api/spend/contracts", json={"title": "HĐ", "opexCode": o["code"], "proposalCode": p["code"]})
    assert get()["canCreateContract"] is False                      # already has a contract


def test_payments_list_filters_in_sql(editor):
    o1, c1 = _contract(editor)
    o2, c2 = _contract(editor)
    for c in (c1, c2):
        editor.post(f"/api/spend/contracts/{c['code']}/payments", json={"title": "Đợt", "percent": 100})
    url = "/api/spend/payments"
    assert {x["contractCode"] for x in editor.get(url).json()["items"]} == {c1["code"], c2["code"]}
    assert [x["contractCode"] for x in editor.get(f"{url}?contract={c1['code']}").json()["items"]] == [c1["code"]]
    assert [x["contractCode"] for x in editor.get(f"{url}?opex={o2['code']}").json()["items"]] == [c2["code"]]
    both = editor.get(f"{url}?contract={c1['code']},{c2['code']}").json()
    assert len(both["items"]) == 2 and both["openTotal"] == 220_000_000
