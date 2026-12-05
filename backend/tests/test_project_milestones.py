"""Quản lý dự án — giai đoạn, mốc, checklist tài liệu, nhắc hạn (P-02)."""
import datetime as dt

from app import inbox
from app.database import SessionLocal
from app.spend import codes, renovation as rv
from app.spend.fiscal import today_vn
from app.spend.models import DocBundle, DocItem, DocLink, ProjectMilestone, RenovationProject, SpendFile

from test_spend_opex import _login, admin, app_, editor  # noqa: F401  (fixtures)

U = "/api/spend/renovations"


def _iso(days):
    return (today_vn() + dt.timedelta(days=days)).isoformat()


def _project(c, **kw):
    r = c.post(U, json={"kind": "it", "name": "Nâng cấp VMware", "year": 2026, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def _ms(c, code, **kw):
    return c.post(f"{U}/{code}/milestones", json={"name": "Chốt báo giá", "phase": "quote", "dueDate": _iso(5), **kw})


# ---------------------------------------------------------------- pure logic
def test_checklist_and_phase_helpers():
    assert rv.checklist({"quotation", "co"}, "approve") == [
        {"phase": "quote", "category": "quotation", "label": "Báo giá", "done": True},
        {"phase": "approve", "category": "contract", "label": "Hợp đồng", "done": False}]
    assert [c["category"] for c in rv.checklist(set(), "init")] == []
    assert [(c["category"], c["done"]) for c in rv.checklist({"co"}, "closed")][-3:] == [("handover", False), ("co", True), ("cq", False)]
    assert rv.status_for_phase("approve") == "planning" and rv.status_for_phase("execute") == "executing"
    assert [p["key"] for p in rv.phase_list() if p["gated"]] == ["accept", "handover"] and rv.phase_list()[-1] == {"key": "closed", "label": "Đóng", "gated": False}
    assert rv.milestone_needs_approver("accept", "accept", True, False) and not rv.milestone_needs_approver("accept", "accept", False, False)
    assert rv.phase_needs_approver("init", "accept") and rv.phase_needs_approver("handover", None) and not rv.phase_needs_approver("init", "execute")


# ---------------------------------------------------------------- API
def test_milestone_crud_and_validation(admin, editor):
    code = _project(editor)["code"]
    d = _ms(editor, code, note="ghi chú").json()
    assert d["phase"] == "init" and d["phaseLabel"] == "Khởi tạo" and len(d["milestones"]) == 1
    m = d["milestones"][0]
    assert (m["name"], m["phase"], m["dueDate"], m["doneAt"], m["overdue"]) == ("Chốt báo giá", "quote", _iso(5), None, False)
    for body in ({"name": ""}, {"name": "x" * 256}, {"note": "n" * 2001}, {"dueDate": None}, {"dueDate": "31/12/2026"}, {"phase": "closed"}):
        assert _ms(editor, code, **body).status_code in (400, 422), body
    mid = m["id"]
    d = editor.put(f"{U}/{code}/milestones/{mid}", json={"name": "Đổi tên", "dueDate": _iso(-2)}).json()
    assert d["milestones"][0]["name"] == "Đổi tên" and d["milestones"][0]["overdue"] is True
    d = editor.put(f"{U}/{code}/milestones/{mid}", json={"done": True}).json()
    assert d["milestones"][0]["doneAt"] and d["milestones"][0]["doneBy"] == "editor1" and d["milestones"][0]["overdue"] is False
    d = editor.put(f"{U}/{code}/milestones/{mid}", json={"done": False}).json()
    assert d["milestones"][0]["doneAt"] is None
    assert editor.delete(f"{U}/{code}/milestones/{mid}").json()["milestones"] == []
    assert editor.delete(f"{U}/{code}/milestones/{mid}").status_code == 404
    other = _project(editor, name="Khác")
    m2 = _ms(editor, code).json()["milestones"][0]["id"]
    assert editor.put(f"{U}/{other['code']}/milestones/{m2}", json={"done": True}).status_code == 404    # id of another project


def test_list_has_phase_and_next_milestone(editor):
    code = _project(editor)["code"]
    _ms(editor, code, name="Xa", dueDate=_iso(30))
    _ms(editor, code, name="Gần", dueDate=_iso(3))
    row = next(r for r in editor.get(U).json() if r["code"] == code)
    assert row["phase"] == "init" and row["nextMilestone"]["name"] == "Gần"


def test_gates_need_approver(app_, admin, editor):
    approver = _login(app_, "approver1")
    code = _project(editor)["code"]
    # project phase
    assert editor.put(f"{U}/{code}/phase", json={"phase": "accept"}).status_code == 403
    assert editor.put(f"{U}/{code}/phase", json={"phase": "closed"}).status_code == 422
    d = editor.put(f"{U}/{code}/phase", json={"phase": "execute"}).json()
    assert d["phase"] == "execute" and d["status"] == "executing"
    assert approver.put(f"{U}/{code}/phase", json={"phase": "accept"}).json()["phase"] == "accept"
    assert editor.put(f"{U}/{code}/phase", json={"phase": "execute"}).status_code == 403          # leaving accept
    assert approver.put(f"{U}/{code}/phase", json={"phase": "survey"}).json()["status"] == "planning"
    # milestone of accept: done / un-done / delete / change phase
    mid = _ms(editor, code, phase="accept").json()["milestones"][0]["id"]
    assert editor.put(f"{U}/{code}/milestones/{mid}", json={"done": True}).status_code == 403
    assert editor.put(f"{U}/{code}/milestones/{mid}", json={"phase": "quote"}).status_code == 403
    assert approver.put(f"{U}/{code}/milestones/{mid}", json={"done": True}).json()["milestones"][0]["doneAt"]
    assert editor.delete(f"{U}/{code}/milestones/{mid}").status_code == 403         # finished: needs approver
    assert editor.put(f"{U}/{code}/milestones/{mid}", json={"done": False}).status_code == 403     # un-tick too
    assert approver.delete(f"{U}/{code}/milestones/{mid}").json()["milestones"] == []
    # editor may move a plain milestone into accept? no: new phase is gated
    plain = _ms(editor, code).json()["milestones"][0]["id"]
    assert editor.put(f"{U}/{code}/milestones/{plain}", json={"phase": "handover"}).status_code == 403


def test_closed_project_is_read_only_and_phase_follows_status(app_, editor):
    approver = _login(app_, "approver1")
    code = _project(editor, manualEstimate=10)["code"]
    mid = _ms(editor, code).json()["milestones"][0]["id"]
    d = approver.post(f"{U}/{code}/close").json()
    assert d["phase"] == "closed" and d["phaseLabel"] == "Đóng"
    assert editor.put(f"{U}/{code}/phase", json={"phase": "execute"}).status_code == 409
    assert _ms(editor, code).status_code == 409
    assert editor.put(f"{U}/{code}/milestones/{mid}", json={"done": True}).status_code == 409
    assert editor.delete(f"{U}/{code}/milestones/{mid}").status_code == 409
    d = approver.post(f"{U}/{code}/reopen").json()
    assert d["phase"] == "execute" and d["status"] == "executing"         # closed before phases existed (phase init) -> execute


def test_editor_gated_milestone_rules(app_, editor):
    approver = _login(app_, "approver1")
    code = _project(editor)["code"]
    mid = _ms(editor, code, phase="accept").json()["milestones"][0]["id"]               # plan an undone gated milestone: ok
    assert editor.put(f"{U}/{code}/milestones/{mid}", json={"name": "Nghiệm thu A"}).status_code == 200
    assert editor.put(f"{U}/{code}/milestones/{mid}", json={"done": "yes"}).status_code == 422
    assert approver.put(f"{U}/{code}/milestones/{mid}", json={"done": True}).status_code == 200
    assert editor.put(f"{U}/{code}/milestones/{mid}", json={"name": "Đổi tên"}).status_code == 403   # done: needs approver
    assert editor.delete(f"{U}/{code}/milestones/{mid}").status_code == 403
    plain = _ms(editor, code).json()["milestones"][-1]["id"]
    assert editor.delete(f"{U}/{code}/milestones/{plain}").status_code == 200
    late = _ms(editor, code, phase="handover").json()["milestones"][-1]["id"]
    assert editor.delete(f"{U}/{code}/milestones/{late}").status_code == 200


def test_milestone_flags_follow_the_gate(app_, editor):
    approver = _login(app_, "approver1")
    code = _project(editor)["code"]
    _ms(editor, code, phase="accept")
    d = _ms(editor, code).json()
    flags = {m["phase"]: (m["canTick"], m["canEdit"], m["phaseLabel"]) for m in d["milestones"]}
    assert flags == {"accept": (False, True, "Nghiệm thu"), "quote": (True, True, "Chào giá")}
    assert [p["key"] for p in d["phases"]][-1] == "closed"
    d = approver.get(f"{U}/{code}").json()
    assert all(m["canTick"] and m["canEdit"] for m in d["milestones"])
    mid = next(m["id"] for m in d["milestones"] if m["phase"] == "accept")
    d = approver.put(f"{U}/{code}/milestones/{mid}", json={"done": True}).json()
    assert next(m for m in editor.get(f"{U}/{code}").json()["milestones"] if m["id"] == mid)["canEdit"] is False
    d = approver.post(f"{U}/{code}/close").json()
    assert not any(m["canTick"] or m["canEdit"] for m in d["milestones"])


def test_closed_project_has_no_next_milestone_and_done_at_is_utc(app_, editor):
    approver = _login(app_, "approver1")
    code = _project(editor, manualEstimate=10)["code"]
    mid = _ms(editor, code).json()["milestones"][0]["id"]
    assert editor.put(f"{U}/{code}/milestones/{mid}", json={"done": True}).json()["milestones"][0]["doneAt"].endswith("+00:00")
    _ms(editor, code, name="Mở")
    approver.post(f"{U}/{code}/close")
    assert next(r for r in editor.get(U).json() if r["code"] == code)["nextMilestone"] is None


def test_status_catch_up_on_rollout():
    from sqlalchemy import text
    with SessionLocal() as db:
        db.add(RenovationProject(code="CU-1", kind="it", name="x", year=2026, status="planning", phase="accept", created_by="t"))
        db.flush()
        db.execute(text("UPDATE renovation_projects SET status = 'executing' "
                        "WHERE status = 'planning' AND phase IN ('execute', 'accept', 'handover')"))
        assert db.query(RenovationProject).filter_by(code="CU-1").one().status == "executing"
        db.rollback()


def test_status_in_body_is_ignored(editor):
    d = _project(editor, status="executing")
    assert d["status"] == "planning"


def test_checklist_counts_only_current_trusted_items(admin, editor):
    code = _project(editor)["code"]
    editor.put(f"{U}/{code}/phase", json={"phase": "approve"})
    db = SessionLocal()
    p = db.query(RenovationProject).filter_by(code=code).one()
    f = SpendFile(storage_key="k1", sha256="0" * 64, size_bytes=1, mime="application/pdf", original_name="a.pdf", uploaded_by="t")
    db.add(f)
    db.flush()
    b = DocBundle(code=codes.next_code(db, "doc_bundle", 2026), title="x", file_id=f.id, page_count=3, created_by="t")
    db.add(b)
    db.flush()
    db.add(DocLink(bundle_id=b.id, project_id=p.id))
    db.add(DocItem(bundle_id=b.id, seq=1, category="quotation", source="ai", page_from=1, page_to=1))             # AI, bundle not saved
    db.add(DocItem(bundle_id=b.id, seq=2, category="contract", source="manual", superseded_at=dt.datetime.utcnow()))   # superseded
    db.commit()
    done = lambda: {c["category"]: c["done"] for c in editor.get(f"{U}/{code}").json()["checklist"]}
    assert done() == {"quotation": False, "contract": False}
    db.add(DocItem(bundle_id=b.id, seq=3, category="contract", source="manual"))
    b.split_at = dt.datetime.utcnow()
    db.commit()
    assert done() == {"quotation": True, "contract": True}
    db.delete(b)                       # the shared wipe of the spend tests does not know the document tables
    db.flush()
    db.delete(f)
    db.commit()
    db.close()


def _inbox(c):
    inbox.invalidate()
    return [i for i in c.get("/api/inbox").json()["items"] if i["source"] == "spend" and "mốc " in i["title"]]


def test_inbox_and_agenda(app_, admin, editor):
    approver = _login(app_, "approver1")
    code = _project(editor)["code"]
    late = _ms(editor, code, name="Quá hạn", dueDate=_iso(-1)).json()["milestones"][0]["id"]
    _ms(editor, code, name="Sắp tới", dueDate=_iso(10))
    _ms(editor, code, name="Xa", dueDate=_iso(60))
    _ms(editor, code, name="Cũ", dueDate=_iso(-120))
    items = {i["title"].split("mốc ", 1)[1]: i for i in _inbox(editor)}
    assert items["Quá hạn"]["level"] == "crit" and items["Sắp tới"]["level"] == "warn" and "Xa" not in items
    assert items["Quá hạn"]["query"] == f"code={code}"
    ag = [i for i in editor.get("/api/agenda?days=30").json()["items"] if i["kind"] == "milestone"]
    assert {i["title"].split("mốc ", 1)[1] for i in ag} == {"Quá hạn", "Sắp tới"}          # 120 days late is cut, 60 days ahead is out
    editor.put(f"{U}/{code}/milestones/{late}", json={"done": True})
    assert "Quá hạn" not in {i["title"].split("mốc ", 1)[1] for i in _inbox(editor)}
    approver.post(f"{U}/{code}/close")
    assert not _inbox(editor)
    assert not [i for i in editor.get("/api/agenda?days=30").json()["items"] if i["kind"] == "milestone"]


def test_delete_project_removes_milestones(admin, editor):
    code = _project(editor)["code"]
    _ms(editor, code)
    assert admin.delete(f"{U}/{code}").status_code == 200
    db = SessionLocal()
    assert db.query(ProjectMilestone).count() == 0
    db.close()
