"""Hồ sơ khoản chi: GET /api/spend/workspace/{kind}/{code} (spend/workspace.py)."""
import datetime as dt

from sqlalchemy import event

from app.database import engine
from app.spend.models import (
    ContractPayment, DocBundle, DocLink, PaymentDocument, Proposal, ProposalOpex, QuoteRequest,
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
    assert bl["payments"]["state"] == "current" and bl["payments"]["action"]["nav"] == "ct-goto"
    assert [x["code"] for x in bl["docs"]["items"]] == ["HSCT-WS-1"]
    assert bl["quote"]["items"] == [] and bl["quote"]["state"] == "optional"
    assert all(b["action"]["label"] for b in d["blocks"])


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


def test_query_count_is_fixed(editor, db):
    counts = []
    for n_contracts in (1, 5):
        code, oid = _new_opex(editor)
        for i in range(n_contracts):
            _contract(db, f"HD-Q{oid}-{i}", "signed", 1, [(1, "pending")] * (2 if n_contracts == 1 else 4), opex_id=oid)
        db.commit()
        n = [0]

        def count(*a, **k):
            n[0] += 1
        event.listen(engine, "before_cursor_execute", count)
        try:
            assert _get(editor, "opex", code).status_code == 200
        finally:
            event.remove(engine, "before_cursor_execute", count)
        counts.append(n[0])
    assert counts[0] == counts[1]
