"""Opex contract codes derived from the contracts attached to the line (F-13a): list, search, query count, proposal payload."""
from sqlalchemy import event

from app.database import SessionLocal, engine
from app.routers import spend_proposals
from app.spend.models import Contract, Proposal, ProposalOpex, ProposalTemplate, SpendFile

from test_spend_opex import _opex, app_, editor  # noqa: F401  (fixtures)


def _contract(db, code, opex_id):
    db.add(Contract(code=code, title=code, opex_id=opex_id, status="draft", created_by="t"))


def _mk(editor, n, **kw):
    return [editor.post("/api/spend/opex", json=_opex(title=f"Khoản {i}", assets=[], **kw)).json() for i in range(n)]


def test_list_contracts_search_legacy_ref(app_, editor):
    a, b = _mk(editor, 2)
    old = editor.post("/api/spend/opex", json=_opex(title="Cũ", assets=[], contractRef="HD-CU-1")).json()
    db = SessionLocal()
    _contract(db, "HD-0009", a["id"])
    _contract(db, "HD-0002", a["id"])
    db.commit()
    db.close()
    items = {i["code"]: i for i in editor.get("/api/spend/opex?size=50").json()["items"]}
    assert [c["code"] for c in items[a["code"]]["contracts"]] == ["HD-0002", "HD-0009"]
    assert items[b["code"]]["contracts"] == []
    assert items[old["code"]]["contracts"] == [] and items[old["code"]]["contractRef"] == "HD-CU-1"
    hit = editor.get("/api/spend/opex?q=HD-0009").json()["items"]
    assert [i["code"] for i in hit] == [a["code"]]
    assert [c["code"] for c in editor.get(f"/api/spend/opex/{a['code']}").json()["contracts"]] == ["HD-0002", "HD-0009"]


def _count_queries(editor):
    n = []
    fn = lambda *a, **k: n.append(1)  # noqa: E731
    event.listen(engine, "before_cursor_execute", fn)
    try:
        assert editor.get("/api/spend/opex?size=100").status_code == 200
    finally:
        event.remove(engine, "before_cursor_execute", fn)
    return len(n)


def test_list_query_count_does_not_grow_with_rows(app_, editor):
    rows = _mk(editor, 3)
    db = SessionLocal()
    for r in rows:
        _contract(db, f"HD-A{r['id']}", r["id"])
    db.commit()
    db.close()
    few = _count_queries(editor)
    rows = _mk(editor, 27)
    db = SessionLocal()
    for r in rows:
        _contract(db, f"HD-B{r['id']}", r["id"])
    db.commit()
    db.close()
    assert _count_queries(editor) == few


def test_proposal_payload_prefers_attached_contract(app_, editor):
    a, b = _mk(editor, 2, contractRef="HD-CU")
    db = SessionLocal()
    _contract(db, "HD-0100", a["id"])
    f = SpendFile(storage_key="f13a", sha256="0" * 64, size_bytes=1, mime="application/pdf", original_name="a.pdf", uploaded_by="t")
    db.add(f)
    db.flush()
    t = ProposalTemplate(kind="A", name="A", file_id=f.id, outline_json="{}", uploaded_by="t")
    db.add(t)
    db.flush()
    p = Proposal(code="TT-T1", kind="A", template_id=t.id, subject="s", status="draft", created_by="t")
    db.add(p)
    db.flush()
    db.add_all([ProposalOpex(proposal_id=p.id, opex_id=a["id"]), ProposalOpex(proposal_id=p.id, opex_id=b["id"])])
    db.commit()
    out = {o["ma"]: o["ma_hop_dong"] for o in spend_proposals._payload(db, db.get(Proposal, p.id))["khoan_opex"]}
    db.close()
    assert out == {a["code"]: "HD-0100", b["code"]: "HD-CU"}


def test_update_without_contract_ref_keeps_legacy_value(app_, editor):
    o = editor.post("/api/spend/opex", json=_opex(assets=[], contractRef="HD-CU-2")).json()
    body = {k: v for k, v in o.items() if k != "contractRef"}
    r = editor.put(f"/api/spend/opex/{o['code']}", json={**body, "assets": []})
    assert r.status_code == 200 and r.json()["contractRef"] == "HD-CU-2"
