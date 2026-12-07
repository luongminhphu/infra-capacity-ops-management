"""Hồ sơ khoản chi: GET /api/spend/workspace/{kind}/{code} (spend/workspace.py)."""
import datetime as dt

from sqlalchemy import event

from app.database import engine
from app.spend.models import (
    ContractPayment, DocBundle, OpexItem, DocLink, PaymentDocument, Proposal, ProposalOpex, QuoteRequest,
)

from test_spend_opex import _login, app_, editor  # noqa: F401  (fixtures)
from test_spend_workflow import _capex, _contract, _file, _new_opex, _template, db  # noqa: F401  (fixtures)


def _get(c, kind, code):
    return c.get(f"/api/spend/workspace/{kind}/{code}")


def _blocks(r):
    return {b["key"]: b for b in r.json()["blocks"]}


def test_opex_chain(editor, db):
    code, oid = _new_opex(editor)
    t = _template(db)
    p = Proposal(code="TT-WS-1", kind="A", template_id=t.id, subject="s", status="approved", created_by="t")
    db.add(p)
    db.flush()
    db.add(ProposalOpex(proposal_id=p.id, opex_id=oid))
    c = _contract(db, "HD-WS-1", "signed", 1, [(600_000_000, "paid"), (500_000_000, "pending")], opex_id=oid)
    c.value_amount = 120_000_000
    pays = {x.seq: x.id for x in db.query(ContractPayment).filter_by(contract_id=c.id)}
    db.add_all([PaymentDocument(payment_id=pays[2], name="Hoá đơn", required=True, done=True, done_at=dt.datetime(2026, 3, 1)),
                PaymentDocument(payment_id=pays[2], name="Biên bản", required=True, done=False)])
    b = DocBundle(code="HSCT-WS-1", title="Bộ", file_id=_file(db).id, page_count=1, created_by="t")
    db.add(b)
    db.flush()
    db.add(DocLink(bundle_id=b.id, contract_id=c.id))
    db.commit()
    r = _get(editor, "opex", code)
    assert r.status_code == 200
    d, bl = r.json(), _blocks(r)
    assert (d["kind"], d["code"], d["budget"], d["vendor"]) == ("opex", code, 1_100_000_000, "Dell Việt Nam")
    assert [b["key"] for b in d["blocks"]] == ["line", "proposal", "quote", "contract", "payments", "docs"]
    assert bl["proposal"]["state"] == "done" and [i["code"] for i in bl["proposal"]["items"]] == ["TT-WS-1"]
    ct = bl["contract"]["items"]
    assert bl["contract"]["state"] == "done" and len(ct) == 1 and ct[0]["value"] == 120_000_000 and ct[0]["valueOverridden"] is True
    pi = bl["payments"]["items"]
    assert [(x["seq"], x["status"]) for x in pi] == [(1, "paid"), (2, "pending")]
    assert pi[0]["requiredMissing"] == [] and pi[1]["requiredMissing"] == ["Biên bản"] and pi[1]["reached"] is True
    assert bl["payments"]["state"] == "current"
    nxt = [b["key"] for b in d["blocks"] if b["next"]]
    assert nxt == ["payments"] and bl["payments"]["next"]["action"] == "ct-goto" and bl["payments"]["next"]["role"] == "editor"
    assert all("action" not in b for b in d["blocks"]) and d["inheritedFrom"] is None
    assert [x["code"] for x in bl["docs"]["items"]] == ["HSCT-WS-1"]
    assert bl["quote"]["items"] == [] and bl["quote"]["state"] == "optional"


def test_capex_quote_and_roles(editor, db, app_):
    code, pid = _capex(editor)
    db.add(QuoteRequest(code="BG-WS-1", title="Gói", status="comparing", capex_project_id=pid, created_by="t"))
    db.commit()
    r = _get(editor, "capex", code)
    assert r.status_code == 200 and _blocks(r)["quote"]["items"] == [{"code": "BG-WS-1", "status": "comparing"}]
    assert _get(_login(app_, "viewer1"), "capex", code).status_code == 200
    assert _get(_login(app_, "nobody1"), "capex", code).status_code == 403
    assert _get(editor, "opex", "OPX-NOPE").status_code == 404
    assert _get(editor, "capex", "CPX-NOPE").status_code == 404
    assert _get(editor, "other", code).status_code == 400


def _count(editor, kind, code):
    n = [0]

    def count(*a, **k):
        n[0] += 1
    event.listen(engine, "before_cursor_execute", count)
    try:
        assert _get(editor, kind, code).status_code == 200
    finally:
        event.remove(engine, "before_cursor_execute", count)
    return n[0]


def test_query_count_is_fixed(editor, db):
    counts = []
    for n_contracts in (1, 5):
        code, oid = _new_opex(editor)
        for i in range(n_contracts):
            _contract(db, f"HD-Q{oid}-{i}", "signed", 1, [(1, "pending")] * (2 if n_contracts == 1 else 4), opex_id=oid)
        db.commit()
        counts.append(_count(editor, "opex", code))
    assert counts[0] == counts[1]


def test_query_count_paid_capex_renewal(editor, db):
    paid, capex, renew = [], [], []
    for n in (1, 4):
        code, oid = _new_opex(editor)
        for i in range(n):
            _contract(db, f"HD-P{oid}-{i}", "signed", 1, [(1, "paid")] * (n + 1), opex_id=oid)
        db.commit()
        paid.append(_count(editor, "opex", code))
        code, pid = _capex(editor)
        for i in range(n):
            _contract(db, f"HD-C{pid}-{i}", "signed", 1, [(1, "pending")] * (n + 1), capex_id=pid)
        db.commit()
        capex.append(_count(editor, "capex", code))
        a_code, aid = _new_opex(editor)
        for i in range(n):
            _contract(db, f"HD-R{aid}-{i}", "signed", 1, [(1, "pending")] * (n + 1), opex_id=aid)
        db.commit()
        b_code, bid = _new_opex(editor)
        db.query(OpexItem).filter_by(id=bid).update({"renewed_from_id": aid})
        db.commit()
        renew.append(_count(editor, "opex", b_code))
    assert paid[0] == paid[1] and capex[0] == capex[1] and renew[0] == renew[1]


def test_renewal_inherits_contract_and_budget(editor, db):
    a_code, aid = _new_opex(editor)
    _contract(db, "HD-INH-1", "signed", 1, [(1, "pending")], opex_id=aid)
    db.commit()
    b_code, bid = _new_opex(editor)
    db.query(OpexItem).filter_by(id=bid).update({"renewed_from_id": aid, "amount_gross": 777, "amount_net": 777})
    db.commit()
    d = _get(editor, "opex", b_code).json()
    bl = {b["key"]: b for b in d["blocks"]}
    assert d["inheritedFrom"] == a_code and d["budget"] == 777
    ct = bl["contract"]
    assert ct["inheritedFrom"] == a_code and ct["items"][0]["value"] == 1_100_000_000 and ct["items"][0]["valueOverridden"] is False
    assert bl["payments"]["inheritedFrom"] == a_code and bl["docs"]["inheritedFrom"] == a_code
    assert bl["line"]["summary"]["contracts"] == 0 and "inheritedFrom" not in bl["line"]


def test_capex_line_state_and_warn_note(editor, db):
    code, pid = _capex(editor)
    bl = _blocks(_get(editor, "capex", code))
    assert bl["line"]["state"] == "current" and bl["line"]["next"]["action"] == "cpx-approve"
    # paid instalment without documents -> docs block warns with a note
    ocode, oid = _new_opex(editor)
    _contract(db, "HD-W-9", "signed", 1, [(1, "paid")], opex_id=oid)
    db.commit()
    docs = _blocks(_get(editor, "opex", ocode))["docs"]
    assert docs["state"] == "warn" and docs["note"]


def test_viewer_still_sees_role(editor, db, app_):
    code, pid = _capex(editor)
    r = _get(_login(app_, "viewer1"), "capex", code)
    assert _blocks(r)["line"]["next"]["role"] == "approver"
