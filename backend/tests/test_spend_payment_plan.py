"""Payment schedule from a template (POST /contracts/{code}/payments/plan), contract steps list / count / detail."""
from app.database import SessionLocal
from app.spend import payments as payment_ops
from app.spend.models import (
    Contract, ContractPayment, OpexItem, Proposal, Quotation, QuoteRequest, SpendVendor,
)

from test_spend_opex import _login, _opex, admin, app_, editor  # noqa: F401  (fixtures)
from test_spend_proposals import _create, tpl  # noqa: F401  (fixtures / helper)


def _opex_contract(editor, cycle="quarterly", start="2027-01-01", end="2027-12-31", net=100_000_000, value=None, **kw):
    o = editor.post("/api/spend/opex", json=_opex(assets=[], vatPct=0, amountNet=net, billingCycle=cycle, startDate=start, endDate=end, **kw))
    assert o.status_code == 200, o.text
    o = o.json()
    c = editor.post("/api/spend/contracts", json={"title": "HĐ", "opexCode": o["code"], **({"value": value} if value else {})}).json()
    return o, c


def _plan(editor, c, **body):
    return editor.post(f"/api/spend/contracts/{c['code']}/payments/plan", json=body)


def test_pure_split_remainder():
    from decimal import Decimal
    assert payment_ops.split(100_000_001, [Decimal(30), Decimal(70)]) == [30_000_000, 70_000_001]
    assert payment_ops.split(10, [Decimal(1)] * 3) == [3, 3, 4]
    assert payment_ops.share(185, Decimal("0.5"), Decimal(1)) == 93       # half-up


def test_split_and_full(editor, app_):
    _, c = _opex_contract(editor, cycle="yearly", value=100_000_001)
    r = _plan(editor, c, template="split", parts=[30, 70])
    assert r.status_code == 200, r.text
    d = r.json()
    assert [i["amount"] for i in d["items"]] == [30_000_000, 70_000_001] and d["contractValue"] == 100_000_001
    assert [i["title"] for i in d["items"]] == ["Đợt 1 (30%)", "Đợt 2 (70%)"] and d["plannedTotal"] == 100_000_001
    assert _plan(editor, c, template="full").status_code == 409            # already has instalments
    _, c2 = _opex_contract(editor, cycle="yearly", value=99_000_000)
    r = _plan(editor, c2, template="full").json()
    assert len(r["items"]) == 1 and r["items"][0]["amount"] == 99_000_000 and r["items"][0]["title"] == "Thanh toán 100%"
    _, c3 = _opex_contract(editor, cycle="yearly")
    assert _plan(editor, c3, template="split", parts=[50, 49]).status_code == 400
    assert _plan(editor, c3, template="split", parts=[100]).status_code == 400
    assert _plan(editor, c3, template="nope").status_code == 400
    r = _plan(editor, c3, template="split", parts=[60, 40], value=1_000)                       # Opex budget already gives a value: no override
    assert r.status_code == 409 and "100.000.000" in r.text
    assert editor.get(f"/api/spend/contracts/{c3['code']}").json()["valueOverridden"] is False          # still follows the budget
    assert _plan(editor, c3, template="full", value=0).status_code == 400
    _, c5 = _opex_contract(editor, cycle="yearly", value=7_000_000)
    r = _plan(editor, c5, template="full", value=8_000_000)                                                  # differs from stored value
    assert r.status_code == 409 and "7.000.000" in r.text
    assert _plan(editor, c5, template="full", value=7_000_000).status_code == 200                           # same value: ignored
    approver = _login(app_, "approver1")
    _, c4 = _opex_contract(editor, cycle="yearly")
    approver.put(f"/api/spend/contracts/{c4['code']}/value", json={"value": None})                  # back to the Opex budget: still usable
    assert _plan(editor, c4, template="full").json()["items"][0]["amount"] == 100_000_000


def test_plan_rejects_tiny_value_and_survives_race(editor, monkeypatch):
    _, c = _opex_contract(editor, cycle="yearly", value=3)
    assert _plan(editor, c, template="split", parts=[1] * 6).status_code == 400      # 3 đ over 6 instalments -> 0 / negative
    assert editor.get(f"/api/spend/contracts/{c['code']}/payments").json()["items"] == []
    from app.routers import spend_payments
    _, c = _opex_contract(editor, cycle="yearly")

    def racer(db):      # another request wins after the "no instalments yet" check
        other = SessionLocal()
        cid = other.query(Contract.id).filter_by(code=c["code"]).scalar()
        other.add(ContractPayment(contract_id=cid, seq=1, status="pending", title="x", amount=1, row_version=1, created_by="t"))
        other.commit()
        other.close()
        return []
    monkeypatch.setattr(spend_payments, "_default_docs", racer)
    assert _plan(editor, c, template="split", parts=[50, 50]).status_code == 409


def test_checklist_defaults(editor):
    defaults = [d["name"] for d in editor.get("/api/spend/admin/payment-docs").json() if d["active"]]
    assert defaults
    _, c = _opex_contract(editor)
    d = _plan(editor, c, template="split", parts=[50, 50]).json()
    assert all([x["name"] for x in i["documents"]] == defaults for i in d["items"])


def test_cycle_quarters_and_edges(editor):
    _, c = _opex_contract(editor)
    d = _plan(editor, c, template="cycle").json()
    assert [i["dueDate"] for i in d["items"]] == ["2027-01-01", "2027-04-01", "2027-07-01", "2027-10-01"]
    assert [i["amount"] for i in d["items"]] == [25_000_000] * 4
    assert d["items"][0]["title"] == "Kỳ 01/01/2027 – 31/03/2027" and d["items"][3]["title"] == "Kỳ 01/10/2027 – 31/12/2027"
    _, c = _opex_contract(editor, end="2028-01-31")                          # 13 months by quarter -> 5 periods, last one short
    d = _plan(editor, c, template="cycle").json()
    assert len(d["items"]) == 5 and d["items"][4]["title"] == "Kỳ 01/01/2028 – 31/01/2028" and sum(i["amount"] for i in d["items"]) == 100_000_000
    _, c = _opex_contract(editor, cycle="monthly", start="2027-01-31", end="2027-03-31")
    d = _plan(editor, c, template="cycle").json()
    assert [i["dueDate"] for i in d["items"]] == ["2027-01-31", "2027-02-28", "2027-03-31"]
    assert sum(i["amount"] for i in d["items"]) == 100_000_000
    _, c = _opex_contract(editor, cycle="monthly", start="2027-01-31", end="2027-04-30")      # day 31: periods tile
    d = _plan(editor, c, template="cycle").json()
    assert [i["title"] for i in d["items"]] == ["Kỳ 31/01/2027 – 27/02/2027", "Kỳ 28/02/2027 – 30/03/2027",
                                                "Kỳ 31/03/2027 – 29/04/2027", "Kỳ 30/04/2027 – 30/04/2027"]
    _, c = _opex_contract(editor, cycle="monthly", start="2027-01-01", end="2032-12-31")      # 72 periods
    assert _plan(editor, c, template="cycle").status_code == 400
    _, c = _opex_contract(editor, cycle="one_time")
    assert _plan(editor, c, template="cycle").status_code == 400


def test_capex_contract_full_only(editor):
    from test_spend_workflow import _capex
    code, _ = _capex(editor)
    c = editor.post("/api/spend/contracts", json={"title": "HĐ", "capexCode": code}).json()
    assert _plan(editor, c, template="cycle").status_code == 400
    d = _plan(editor, c, template="split", parts=[40, 60]).json()
    assert [i["amount"] for i in d["items"]] == [400_000_000, 600_000_000]


def test_steps_count_list_and_detail(editor, app_):
    approver = _login(app_, "approver1")
    o1, c1 = _opex_contract(editor)                                          # draft, 0 versions -> upload
    o2, c2 = _opex_contract(editor)
    approver.post(f"/api/spend/contracts/{c2['code']}/sign", files={"file": ("k.pdf", b"%PDF-1.7 s")})   # signed, no instalments -> schedule
    o3, c3 = _opex_contract(editor)
    approver.post(f"/api/spend/contracts/{c3['code']}/sign", files={"file": ("k.pdf", b"%PDF-1.7 s")})
    _plan(editor, c3, template="full")                                       # signed + pending instalment -> submit
    r = editor.get("/api/spend/contracts/steps").json()
    assert r["total"] == 3 and r["counts"] == {"upload": 1, "finalize": 0, "sign": 0, "schedule": 1, "submit": 1, "pay": 0, "done": 0}
    rows = {x["code"]: x for x in editor.get("/api/spend/contracts").json()}
    assert rows[c1["code"]]["step"]["key"] == "upload" and rows[c3["code"]]["step"]["label"] == "Nộp hồ sơ đợt 1" and rows[c3["code"]]["step"]["seq"] == 1
    assert rows[c2["code"]]["step"]["role"] == "editor"
    d = editor.get(f"/api/spend/contracts/{c3['code']}").json()
    assert d["step"]["key"] == "submit" and d["flow"]["steps"] and d["related"]["line"] == {"kind": "opex", "code": o3["code"], "title": d["related"]["line"]["title"]}
    assert d["related"]["proposals"] == [] and d["related"]["quotes"] == []


def test_value_from_chosen_quote(editor, tpl):
    p, o = _create(editor, tpl)
    db = SessionLocal()
    v = SpendVendor(name="NCC Báo giá", name_norm="ncc bao gia", short_name="NCCB")
    db.add(v)
    oid = db.query(OpexItem.id).filter_by(code=o["code"]).scalar()
    qr = QuoteRequest(code="BG-2026-9001", title="Gói BG", workstream="other", opex_id=oid, min_quotes=1, status="draft", created_by="t")
    db.add(qr)
    db.flush()
    q = Quotation(request_id=qr.id, vendor_id=v.id, currency="VND", stated_total=55_000_000, state="pending", created_by="t")
    db.add(q)
    db.flush()
    qr.selected_quotation_id, qr.status = q.id, "selected"
    db.query(Proposal).filter_by(code=p["code"]).update({"quote_request_id": qr.id, "status": "approved"})
    db.commit()
    vid, qid = v.id, q.id
    db.close()
    c = editor.post("/api/spend/contracts", json={"title": "HĐ", "opexCode": o["code"], "proposalCode": p["code"]})
    assert c.status_code == 200, c.text
    c = c.json()
    assert c["valueOverridden"] is False and c["vendorId"] == vid          # no stated VAT: vendor applies, value does not
    db = SessionLocal()
    db.query(Quotation).filter_by(id=qid).update({"stated_vat": 5_000_000})
    db.commit()
    db.close()
    c = editor.post("/api/spend/contracts", json={"title": "HĐ", "opexCode": o["code"], "proposalCode": p["code"]}).json()
    assert c["value"] == 55_000_000 and c["vendorId"] == vid and c["valueSource"] == "Theo báo giá NCCB · BG-2026-9001"
    d = editor.get(f"/api/spend/contracts/{c['code']}").json()
    assert [x["code"] for x in d["related"]["proposals"]] == [p["code"]] and [x["code"] for x in d["related"]["quotes"]] == ["BG-2026-9001"]
