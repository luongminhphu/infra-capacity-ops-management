"""Wizard steps of a budget line (spend/workflow.py): derived from contracts / instalments / tờ trình / báo giá."""
import datetime as dt
import itertools

import pytest
from sqlalchemy import event

from app.database import SessionLocal, engine
from app.spend import workflow
from app.spend.models import (
    BudgetPlan, BudgetPlanLine, CapexProject, Contract, ContractPayment, DocBundle, DocLink, OpexItem, PaymentDocument,
    Proposal, ProposalTemplate, QuoteRequest, SpendFile,
)

from test_spend_opex import _cat_id, _opex, app_, editor  # noqa: F401  (fixtures)

_n = itertools.count(1)


def _file(db):
    n = next(_n)
    f = SpendFile(storage_key=f"wf{n}-{id(db)}", sha256="0" * 64, size_bytes=1, mime="application/pdf", original_name="a.pdf", uploaded_by="t")
    db.add(f)
    db.flush()
    return f


def _contract(db, code, status="draft", versions=0, payments=(), opex_id=None, capex_id=None):
    """payments: [(amount, status)] -> seq 1..n."""
    kw = {}
    if status == "signed":
        kw["signed_file_id"] = _file(db).id
    if status == "final":
        kw["final_version_no"] = versions
    c = Contract(code=code, title=code, opex_id=opex_id, capex_project_id=capex_id, status=status,
                 current_version_no=versions, created_by="t", **kw)
    db.add(c)
    db.flush()
    for seq, (amount, st) in enumerate(payments, 1):
        db.add(ContractPayment(contract_id=c.id, seq=seq, title=f"Đợt {seq}", amount=amount, status=st, created_by="t",
                               paid_at=dt.date(2026, 3, 1) if st == "paid" else None))
    db.flush()
    return c


@pytest.fixture()
def db(app_):
    s = SessionLocal()
    yield s
    s.rollback()
    s.query(DocLink).delete()
    s.query(DocBundle).delete()
    s.commit()
    s.close()


def _new_opex(editor, **kw):
    o = editor.post("/api/spend/opex", json=_opex(assets=[], vatPct=0, amountNet=1_100_000_000, **kw)).json()
    return o["code"], o["id"]


def _flow(db, kind, i):
    db.commit()
    return workflow.for_lines(db, **{f"{kind}_ids": [i]})[(kind, i)]


def _states(w):
    return {s["key"]: s["state"] for s in w["steps"]}


def _brief(w):
    n = w["next"]
    return w["current"], w["index"], n and (n["label"], n["role"])


def test_new_opex_starts_at_contract(editor, db):
    _, oid = _new_opex(editor)
    w = _flow(db, "opex", oid)
    assert _brief(w) == ("contract", 3, ("Tạo hợp đồng", "editor"))
    assert w["total"] == 7 and w["label"] == "Hợp đồng"
    assert _states(w) == {"info": "done", "proposal": "optional", "contract": "current", "schedule": "todo",
                          "payment": "todo", "docs": "todo", "done": "todo"}


def test_contract_next_labels(editor, db):
    _, oid = _new_opex(editor)
    _contract(db, "HD-W-1", "draft", 0, opex_id=oid)
    assert _brief(_flow(db, "opex", oid))[2] == ("Tải bản v1 · HD-W-1", "editor")
    db.query(Contract).filter_by(code="HD-W-1").update({"current_version_no": 2})
    assert _brief(_flow(db, "opex", oid))[2] == ("Chốt bản HD-W-1", "approver")
    db.query(Contract).filter_by(code="HD-W-1").update({"status": "final", "final_version_no": 2})
    w = _flow(db, "opex", oid)
    assert _brief(w) == ("contract", 3, ("Tải bản ký HD-W-1", "approver")) and w["next"]["code"] == "HD-W-1"


def test_two_contracts_one_signed(editor, db):
    _, oid = _new_opex(editor)
    _contract(db, "HD-W-1", "signed", 1, [(100, "pending")], opex_id=oid)
    _contract(db, "HD-W-2", "draft", 0, opex_id=oid)
    w = _flow(db, "opex", oid)
    assert _states(w)["contract"] == "current"
    assert w["next"]["label"] == "Tải bản v1 · HD-W-2" and w["next"]["code"] == "HD-W-2"


def test_signed_without_schedule_then_pending_payment(editor, db):
    _, oid = _new_opex(editor)
    _contract(db, "HD-W-1", "signed", 1, opex_id=oid)
    w = _flow(db, "opex", oid)
    assert _brief(w) == ("schedule", 4, ("Khai đợt thanh toán · HD-W-1", "editor"))
    assert _states(w)["contract"] == "done" and _states(w)["payment"] != "done"
    db.add(ContractPayment(contract_id=db.query(Contract.id).filter_by(code="HD-W-1").scalar(), seq=1, title="Đợt 1", amount=1,
                           status="pending", created_by="t"))
    w = _flow(db, "opex", oid)
    assert _brief(w) == ("payment", 5, ("Nộp hồ sơ đợt 1 · HD-W-1", "editor"))
    db.query(ContractPayment).update({"status": "submitted"})
    assert _brief(_flow(db, "opex", oid))[2] == ("Ghi nhận thanh toán đợt 1 · HD-W-1", "approver")


def test_all_paid_legacy_docs_warn_and_coverage_note(editor, db):
    _, oid = _new_opex(editor)
    _contract(db, "HD-W-1", "signed", 1, [(300_000_000, "paid"), (360_000_000, "paid")], opex_id=oid)
    w = _flow(db, "opex", oid)
    st = _states(w)
    assert (w["current"], w["index"], w["label"]) == (None, None, "Hoàn tất")
    assert w["next"] == {"label": "Liên kết hồ sơ chứng từ đợt 1 · HD-W-1", "action": "ct-goto", "code": "HD-W-1", "role": "editor",
                    "paymentId": w["next"]["paymentId"], "seq": 1}
    assert (st["payment"], st["docs"], st["done"]) == ("done", "warn", "done")
    assert [s["note"] for s in w["steps"] if s["key"] == "docs"] == ["Thiếu chứng từ ở 2 đợt"]
    assert w["note"] == "Lịch thanh toán mới phủ 60% ngân sách"     # 660.000.000 / 1.100.000.000
    assert workflow.step_key(w) == "done"


def test_paid_payment_with_doc_link_has_docs_done(editor, db):
    _, oid = _new_opex(editor)
    c = _contract(db, "HD-W-1", "signed", 1, [(1_100_000_000, "paid")], opex_id=oid)
    pid = db.query(ContractPayment.id).filter_by(contract_id=c.id).scalar()
    b = DocBundle(code="HSCT-W-1", title="t", file_id=_file(db).id, page_count=1, created_by="t")
    db.add(b)
    db.flush()
    db.add(DocLink(bundle_id=b.id, payment_id=pid))
    w = _flow(db, "opex", oid)
    assert _states(w)["docs"] == "done" and w["note"] is None
    # a checklist with every required document done also counts
    db.query(DocLink).delete()
    for done in (True, False):
        db.add(PaymentDocument(payment_id=pid, name=f"d{done}", required=True, done=done, done_at=dt.datetime(2026, 3, 1) if done else None))
    assert _states(_flow(db, "opex", oid))["docs"] == "warn"
    db.query(PaymentDocument).filter_by(done=False).update({"done": True, "done_at": dt.datetime(2026, 3, 1)})
    assert _states(_flow(db, "opex", oid))["docs"] == "done"


def _capex(editor):
    p = editor.post("/api/spend/capex", json={"name": "Mở rộng PROD", "fiscalYear": 2027, "ownerName": "B", "items": [
        {"categoryId": _cat_id("HW_SERVER"), "description": "Máy chủ", "vendorName": "Dell", "amountNet": 1_000_000_000, "vatPct": 0, "coverageYears": 0}]}).json()
    return p["code"], p["id"]


def _template(db):
    t = ProposalTemplate(kind="A", name="A", file_id=_file(db).id, outline_json="{}", uploaded_by="t")
    db.add(t)
    db.flush()
    return t


def test_capex_draft_quote_and_proposal(editor, db):
    _, pid = _capex(editor)
    w = _flow(db, "capex", pid)
    assert _brief(w) == ("approve", 4, ("Duyệt dự án", "approver"))
    assert w["total"] == 9 and _states(w)["quote"] == "optional" and _states(w)["proposal"] == "optional"
    db.add(QuoteRequest(code="BG-W-1", title="Gói", status="comparing", capex_project_id=pid, created_by="t"))
    assert _states(_flow(db, "capex", pid))["quote"] == "optional"
    # a selected package needs a quotation (CHECK ck_quote_selected): the pure rule is checked on facts
    w = workflow.steps("capex", {"status": "draft", "quotes": ["selected"]})
    assert _states(w)["quote"] == "done"
    t = _template(db)
    db.add(Proposal(code="TT-W-1", kind="A", template_id=t.id, subject="s", status="submitted", capex_project_id=pid, created_by="t"))
    w = _flow(db, "capex", pid)
    assert _states(w)["proposal"] == "optional" and [s["note"] for s in w["steps"] if s["key"] == "proposal"] == ["Đang trình"]
    db.query(Proposal).update({"status": "approved"})
    assert _states(_flow(db, "capex", pid))["proposal"] == "done"
    db.query(CapexProject).update({"status": "approved"})
    w = _flow(db, "capex", pid)
    assert _states(w)["approve"] == "done" and w["current"] == "contract" and w["next"]["label"] == "Tạo hợp đồng"


def test_pure_rules():
    w = workflow.steps("opex", {"status": "stopped"})
    assert (w["current"], w["index"], w["label"], w["next"]) == (None, None, "Đã ngừng", None)
    assert workflow.steps("opex", {"status": "renewed"})["label"] == "Đã gia hạn"
    assert workflow.steps("capex", {"status": "closed"})["label"] == "Đã đóng"
    paid = {"id": 1, "code": "HD-1", "status": "signed", "versions": 1, "payments": [{"seq": 1, "status": "paid", "docsMissing": 0}]}
    w = workflow.steps("opex", {"status": "active", "contracts": [paid], "daysLeft": 20, "reminderDays": 90, "budget": 10, "scheduled": 10})
    assert w["next"] == {"label": "Gia hạn", "action": "renew", "code": None, "role": "editor"} and w["label"] == "Hoàn tất"
    assert workflow.steps("opex", {"status": "active", "contracts": [paid], "daysLeft": 200, "reminderDays": 90})["next"] is None


def test_inherited_contract(editor, db):
    code, oid = _new_opex(editor)
    pcode, pid = _capex(editor)
    _contract(db, "HD-W-9", "signed", 1, [(1, "pending")], capex_id=pid)
    db.query(OpexItem).filter_by(id=oid).update({"capex_project_id": pid, "origin": "capex"})
    w = _flow(db, "opex", oid)
    st = _states(w)
    assert (st["contract"], st["schedule"], st["payment"], st["docs"]) == ("optional",) * 4
    assert [s["note"] for s in w["steps"] if s["key"] == "contract"] == [f"Hợp đồng ở {pcode}"]
    assert w["current"] is None and w["label"] == "Hoàn tất"
    # renewed from a line that has a contract
    code2, oid2 = _new_opex(editor)
    _contract(db, "HD-W-8", "signed", 1, [(1, "pending")], opex_id=oid2)
    db.query(OpexItem).filter_by(id=oid).update({"capex_project_id": None, "origin": "renewal"})
    db.commit()
    nxt = OpexItem(code="OPX-W-NEXT", fiscal_year=2027, category_id=_cat_id(), title="t", vendor_id=db.get(OpexItem, oid2).vendor_id, billing_cycle="yearly",
                   start_date=dt.date(2027, 1, 1), end_date=dt.date(2027, 12, 31), amount_net=1, vat_pct=0, amount_gross=1,
                   owner_name="x", status="planned", origin="renewal", renewed_from_id=oid2, created_by="t")
    db.add(nxt)
    db.flush()
    w = _flow(db, "opex", nxt.id)
    assert [s["note"] for s in w["steps"] if s["key"] == "contract"] == [f"Hợp đồng ở {code2}"]
    db.query(OpexItem).filter_by(id=nxt.id).update({"renewed_from_id": None})
    db.commit()
    db.delete(db.get(OpexItem, nxt.id))
    db.commit()


def test_plan_lines_refs(editor, db):
    code, oid = _new_opex(editor)
    plan = BudgetPlan(fiscal_year=2027, version=1, name="KH", status="draft", created_by="t")
    db.add(plan)
    db.flush()

    def line(source, source_id, **kw):
        db.add(BudgetPlanLine(plan_id=plan.id, source=source, source_id=source_id, kind="opex", category_id=_cat_id(), title=f"{source}-{source_id}",
                              amount_net=1, amount_gross=1, **kw))
    line("warranty", oid)                     # same id, other source: must NOT match
    line("renewal", oid)
    line("new", None, applied_code=code)
    db.commit()
    from app.spend.workflow import refs
    got = refs(db, "opex", db.get(OpexItem, oid))["planLines"]
    assert [(p["title"], p["applied"], p["fiscalYear"], p["version"], p["planStatus"]) for p in got] == [
        (f"renewal-{oid}", False, 2027, 1, "draft"), ("new-None", True, 2027, 1, "draft")]


def _renewal(db, code, src_id, status="planned", cycle="yearly"):
    src = db.get(OpexItem, src_id)
    o = OpexItem(code=code, fiscal_year=2027, category_id=_cat_id(), title="t", vendor_id=src.vendor_id, billing_cycle=cycle,
                 start_date=dt.date(2027, 1, 1), end_date=dt.date(2027, 12, 31), amount_net=1, vat_pct=0, amount_gross=1,
                 owner_name="x", status=status, origin="renewal", renewed_from_id=src_id, created_by="t")
    db.add(o)
    db.flush()
    return o


def _chain(editor, db):
    """A (renewed, contract with 3 instalments: paid + 2 pending) <- B <- C."""
    ca, a = _new_opex(editor)
    db.query(OpexItem).filter_by(id=a).update({"status": "renewed"})
    _contract(db, f"HD-{ca}", "signed", 1, [(1, "paid"), (2, "pending"), (3, "pending")], opex_id=a)
    b = _renewal(db, f"OPX-{ca}-B", a)
    c = _renewal(db, f"OPX-{ca}-C", b.id)
    db.commit()
    return ca, a, b, c


def test_inherited_chain_keeps_unpaid_instalments(editor, db):
    ca, a, b, c = _chain(editor, db)
    flows = workflow.for_lines(db, opex_ids=[a, b.id, c.id])
    assert flows[("opex", a)]["label"] == "Đã gia hạn"
    for line in (b, c):
        w = flows[("opex", line.id)]
        assert (w["current"], w["next"]["action"], w["next"]["code"], w["note"]) == ("payment", "ct-goto", f"HD-{ca}", None)
        assert all(ca in s["note"] for s in w["steps"] if s["key"] in ("contract", "schedule", "payment", "docs"))
        assert _states(w)["schedule"] == "done"
    assert [workflow.step_key(flows[("opex", x.id)]) for x in (b, c)] == ["payment", "payment"]
    counts = {x["key"]: x["count"] for x in workflow.summary(db)["opex"]}
    assert counts["payment"] >= 2 and counts["done"] == 0


def test_renew_next_skips_one_time():
    paid = {"id": 1, "code": "HD-1", "status": "signed", "versions": 1, "payments": [{"seq": 1, "status": "paid", "docsMissing": 0}]}
    f = {"status": "active", "contracts": [paid], "daysLeft": 20, "reminderDays": 90, "budget": 10, "scheduled": 10}
    assert workflow.steps("opex", {**f, "cycle": "yearly"})["next"]["action"] == "renew"
    assert workflow.steps("opex", {**f, "cycle": "one_time"})["next"] is None
    assert workflow.steps("opex", {**f, "cycle": "yearly", "daysLeft": -30})["next"]["action"] == "renew"
    assert workflow.filter_ids([(1,), (2,)], {("opex", 1): workflow.steps("opex", {"status": "stopped"})}, "opex", "contract") == []


def test_query_count_is_fixed(editor, db):
    ca, a, b, c = _chain(editor, db)
    ids = [b.id, a, c.id] + [_new_opex(editor)[1] for _ in range(30)]
    db.commit()
    counts = []
    for subset in ([b.id], ids):
        n = [0]

        def count(*a, **k):
            n[0] += 1
        event.listen(engine, "before_cursor_execute", count)
        try:
            workflow.for_lines(db, opex_ids=subset)
        finally:
            event.remove(engine, "before_cursor_execute", count)
        counts.append(n[0])
    assert counts[0] == counts[1]


def test_api_list_filter_detail_summary(editor, db):
    (c1, o1), (c2, o2), (c3, o3) = (_new_opex(editor) for _ in range(3))
    _contract(db, "HD-W-1", "draft", 0, opex_id=o2)
    _contract(db, "HD-W-2", "signed", 1, opex_id=o3)       # no instalments -> schedule
    db.commit()
    r = editor.get("/api/spend/opex?step=contract&size=1").json()
    assert (r["total"], len(r["items"]), r["sumGross"]) == (2, 1, 2_200_000_000)
    assert r["items"][0]["step"]["key"] == "contract" and r["items"][0]["step"]["label"] == "Hợp đồng"
    r = editor.get("/api/spend/opex?step=contract&size=1&page=2").json()
    assert (r["total"], len(r["items"]), r["page"]) == (2, 1, 2) and r["items"][0]["step"]["key"] == "contract"
    assert editor.get("/api/spend/opex?step=done").json()["total"] == 0
    r = editor.get("/api/spend/opex?step=schedule").json()
    assert [i["code"] for i in r["items"]] == [c3] and r["total"] == 1
    assert editor.get("/api/spend/opex").json()["items"][0]["step"]["total"] == 7
    d = editor.get(f"/api/spend/opex/{c1}").json()
    assert d["workflow"]["current"] == "contract" and set(d["refs"]) == {"proposals", "quotes", "projects", "planLines"}
    s = editor.get("/api/spend/workflow/summary").json()
    assert {x["key"]: x["count"] for x in s["opex"]} == {"contract": 2, "schedule": 1, "payment": 0, "done": 0}
    assert [x["key"] for x in s["capex"]] == ["approve", "contract", "schedule", "payment", "done"]
    _, pid = _capex(editor)
    assert editor.get("/api/spend/capex?step=approve").json()[0]["step"]["key"] == "approve"
    assert editor.get("/api/spend/capex?step=payment").json() == []
    code, _ = db.query(CapexProject.code, CapexProject.id).first()
    assert editor.get(f"/api/spend/capex/{code}").json()["workflow"]["current"] == "approve"


def test_contract_step_every_state_matches_next(editor, db):
    cases = [("draft", 0, [], "upload", "Tải bản v1", "editor"), ("negotiating", 2, [], "finalize", "Chốt bản", "approver"),
             ("draft", 1, [], "finalize", "Chốt bản", "approver"), ("final", 1, [], "sign", "Tải bản ký", "approver"),
             ("signed", 1, [], "schedule", "Khai đợt thanh toán", "editor"),
             ("signed", 1, [(1, "paid"), (1, "pending"), (1, "submitted")], "submit", "Nộp hồ sơ đợt 2", "editor"),
             ("signed", 1, [(1, "paid"), (1, "submitted")], "pay", "Ghi nhận thanh toán đợt 2", "approver")]
    for status, versions, pays, key, step_label, role in cases:
        facts = {"code": "HD-X", "status": status, "versions": versions,
                 "payments": [{"id": 100 + i, "seq": i, "status": s} for i, (_, s) in enumerate(pays, 1)]}
        on_payment = {"paymentId": 102, "seq": 2} if key in ("submit", "pay") else {}
        assert workflow.contract_step(facts) == {"key": key, "label": step_label, "action": "ct-goto", "role": role, "code": "HD-X", **on_payment}
        label = step_label + (" " if key in ("finalize", "sign") else " · ") + "HD-X"      # wizard wording is unchanged
        # wizard `_next` of a line holding only this contract speaks the same label
        f = {"contracts": [{"id": 1, **facts}]}
        cur = {"upload": "contract", "finalize": "contract", "sign": "contract", "schedule": "schedule"}.get(key, "payment")
        assert workflow._next("opex", cur, f, False)["label"] == label
    done = {"code": "HD-X", "status": "signed", "versions": 1, "payments": [{"seq": 1, "status": "paid"}]}
    assert workflow.contract_step(done) == {"key": "done", "label": "Hoàn tất", "action": None, "role": None, "code": "HD-X"}


def test_docs_step_before_renew(editor, db):
    _, oid = _new_opex(editor)
    _contract(db, "HD-D-1", "signed", 1, [(1_100_000_000, "paid")], opex_id=oid)
    w = _flow(db, "opex", oid)
    assert w["next"]["label"] == "Liên kết hồ sơ chứng từ đợt 1 · HD-D-1" and w["next"]["role"] == "editor"
    f = {"status": "active", "cycle": "yearly", "daysLeft": 5, "reminderDays": 30, "contracts": [
        {"id": 1, "code": "HD-D-1", "status": "signed", "versions": 1, "payments": [{"seq": 1, "status": "paid", "docsMissing": 0}]}]}
    assert workflow._next("opex", None, f, True)["label"] == "Gia hạn"
    f["contracts"][0]["payments"][0]["docsMissing"] = 1
    assert workflow._next("opex", None, f, True)["label"] == "Liên kết hồ sơ chứng từ đợt 1 · HD-D-1"
    f["inheritedFrom"] = "OPX-OLD"              # borrowed contract: nothing to link here
    assert workflow._next("opex", None, f, True)["label"] == "Gia hạn"


def _paid_signed():
    return {"id": 1, "code": "HD-1", "status": "signed", "versions": 1,
            "payments": [{"id": 1, "seq": 1, "status": "paid", "docsMissing": 1}]}


def test_bar_is_one_way_after_current():
    f = {"status": "draft", "contracts": [_paid_signed()], "proposalList": [], "quotes": ["selected"], "budget": 10, "scheduled": 10}
    w = workflow.steps("capex", f)
    assert w["current"] == "approve" and w["index"] == 4 and w["label"] == "Duyệt dự án"
    s = {x["key"]: x for x in w["steps"]}
    assert s["quote"]["state"] == "done" and s["proposal"]["state"] == "optional"           # before current: untouched
    assert [s[k]["state"] for k in ("contract", "schedule", "payment", "docs", "done")] == ["todo"] * 5
    assert s["docs"]["note"] is None                                                         # "Thiếu chứng từ" note masked too
    # terminal: nothing masked
    t = {x["key"]: x["state"] for x in workflow.steps("capex", {**f, "status": "closed"})["steps"]}
    assert t["contract"] == t["schedule"] == t["payment"] == "done" and t["docs"] == "warn"
    # terminal lines have no current step and no next action; the flag (not the step states) drives the closed bar
    for kind, status, label in (("opex", "renewed", "Đã gia hạn"), ("opex", "stopped", "Đã ngừng"), ("capex", "closed", "Đã đóng")):
        w = workflow.steps(kind, {**f, "status": status, "contracts": []})
        assert w["terminal"] is True and w["label"] == label and w["current"] is None and w["next"] is None
        assert "current" not in {x["state"] for x in w["steps"]}
        assert len(w["steps"]) == (7 if kind == "opex" else 9)
    assert workflow.steps("opex", {"status": "active"})["terminal"] is False


def test_stopped_line_without_contract_keeps_contract_step_open():
    w = workflow.steps("opex", {"status": "stopped", "contracts": [], "proposalList": [], "quotes": [], "budget": 10, "scheduled": 0})
    s = {x["key"]: x["state"] for x in w["steps"]}
    assert w["terminal"] is True and s["contract"] == "todo" and s["contract"] != "done"


def test_opex_draft_contract_all_paid_is_done():
    f = {"status": "active", "contracts": [{"id": 1, "code": "HD-1", "status": "draft", "versions": 0,
                                            "payments": [{"id": 1, "seq": 1, "status": "paid", "docsMissing": 0}]}], "budget": 10, "scheduled": 10}
    w = workflow.steps("opex", f)
    assert w["current"] is None and w["label"] == "Hoàn tất"
    assert {x["key"]: x["state"] for x in w["steps"]}["contract"] == "done"                  # draft with every instalment paid


def test_contract_step_reached_draft():
    c = {"code": "HD-X", "status": "draft", "versions": 0, "payments": [{"id": 1, "seq": 1, "status": "paid"}, {"id": 2, "seq": 2, "status": "pending"}]}
    s = workflow.contract_step(c)
    assert (s["key"], s["seq"], s["paymentId"]) == ("submit", 2, 2)
    s = workflow.contract_step({**c, "status": "final", "payments": [{"id": 1, "seq": 1, "status": "submitted"}]})
    assert (s["key"], s["seq"]) == ("pay", 1)


def test_summary_counts_unchanged_by_mask(editor, db):
    _, oid = _new_opex(editor)
    _contract(db, "HD-W-1", "draft", 0, [(1, "paid")], opex_id=oid)
    db.commit()
    s = editor.get("/api/spend/workflow/summary").json()
    assert {x["key"]: x["count"] for x in s["opex"]} == {"contract": 0, "schedule": 0, "payment": 0, "done": 1}
