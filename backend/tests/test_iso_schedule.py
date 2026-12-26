"""ISO-3: recurring work — dates ICO reads from its own records, tasks people record, reminders, rights."""
import datetime as dt
import io

import pytest
from openpyxl import load_workbook

from app import inbox
from app.dr.models import RestoreDrill
from app.iso import schedule as S
from app.iso.models import IsoTask, IsoTaskLog
from app.owners.models import ReviewCampaign, System
from app.spend.fiscal import today_vn
from app.vcaccess import service as vcaccess
from app.vcaccess.models import VcPermReview, VcPermState
from test_access import admin, app_, by_role  # noqa: F401  (fixtures)
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)

TODAY = dt.date(2026, 12, 26)
EVERY = lambda area: True  # noqa: E731


def _of(db, key):  # noqa: F811
    return next(t for t in S.listing(db, TODAY, EVERY)["tasks"] if t["key"] == key)


def test_one_drill_does_not_move_the_whole_task(db):  # noqa: F811
    a, b = System(code="SYS-1", name="A", name_norm="a", criticality=1, status="active"), System(code="SYS-2", name="B", name_norm="b", criticality=2, status="active")
    db.add_all([a, b])
    db.flush()
    t = _of(db, "drill")
    assert t["late"] and t["lastOn"] is None and t["detail"] == "0 / 2 hệ thống còn hạn"
    db.add(RestoreDrill(system_id=a.id, drilled_on=dt.date(2026, 12, 1), performed_by="A", result="ok", created_by="u"))
    db.flush()
    t = _of(db, "drill")
    assert t["late"] and t["lastOn"] == "2026-12-01" and t["detail"] == "1 / 2 hệ thống còn hạn"
    bad = RestoreDrill(system_id=b.id, drilled_on=TODAY, performed_by="A", result="failed", created_by="u")
    db.add(bad)
    db.flush()
    assert _of(db, "drill")["detail"] == "1 / 2 hệ thống còn hạn"      # failed today is not valid
    db.delete(bad)
    db.add(RestoreDrill(system_id=b.id, drilled_on=dt.date(2026, 6, 1), performed_by="A", result="ok", created_by="u"))
    db.flush()
    t = _of(db, "drill")
    assert not t["late"] and t["due"] == "2027-06-01" and t["detail"] == "2 / 2 hệ thống còn hạn"      # the earliest of the two


def test_a_dry_run_review_does_not_count(db):  # noqa: F811
    at = dt.datetime(2026, 10, 1, 3)
    db.add(ReviewCampaign(period_label="2026-H2", opened_at=at, opened_by="u", due_at=dt.date(2026, 10, 30), status="closed", dry_run=True))
    db.flush()
    assert not _of(db, "owner_review")["late"]                    # no system yet, nothing to review
    db.add(System(code="S1", name="A", name_norm="a", criticality=3, status="active"))
    db.flush()
    assert _of(db, "owner_review")["late"] and _of(db, "owner_review")["lastOn"] is None
    db.add(ReviewCampaign(period_label="2026-H2b", opened_at=at, opened_by="u", due_at=dt.date(2026, 10, 30), status="open", dry_run=False))
    db.flush()
    t = _of(db, "owner_review")
    assert not t["late"] and (t["lastOn"], t["due"]) == ("2026-10-01", "2027-04-01")


def test_a_split_review_counts_from_its_first_sent_part(db):  # noqa: F811
    def add(label, day, **kw):
        c = ReviewCampaign(**{"period_label": label, "opened_at": dt.datetime(2026, 10, day, 3), "opened_by": "u", "due_at": dt.date(2026, 10, 30), "status": "open", "dry_run": False, **kw})
        db.add(c)
        db.flush()
        return c.id
    db.add(System(code="S1", name="A", name_norm="a", criticality=1, status="active"))
    root = add("2026-H2", 1, batched=True)
    assert _of(db, "owner_review")["never"]                       # nothing sent yet
    add("2026-H2/1", 5, parent_id=root)
    add("2026-H2/2", 9, parent_id=root)
    add("2026-H2/x", 20, parent_id=root, status="closed")
    assert _of(db, "owner_review")["lastOn"] == "2026-10-05"


def _perm(who, kind="person"):
    return VcPermState(vcenter_key="vc1", principal=who, principal_key=who, is_group=False, kind=kind, role_id=-1, role_name="Admin", tier="A", entity_moid="group-d1",
                       entity_type="Folder", entity_path="/", is_root=True, propagate=True, grant_hash="h", first_seen=dt.datetime(2026, 1, 1), captured_at=dt.datetime(2026, 12, 25))


def _review(who, at):
    return VcPermReview(vcenter_key="vc1", principal_key=who, is_group=False, role_id=-1, entity_moid="group-d1", grant_hash="h", reviewed_by="x", reviewed_at=at)


def test_vcenter_confirmations(db, monkeypatch):  # noqa: F811
    from types import SimpleNamespace as N
    monkeypatch.setattr(vcaccess, "get_settings", lambda: N(vcenters=lambda: [N(key="vc1")]))
    db.add_all([_perm("a@x"), _perm("b@x"), _perm("machine-1", "builtin"), _review("a@x", dt.datetime(2026, 9, 1, 3))])
    db.flush()
    t = _of(db, "vc_access")
    assert t["late"] and t["detail"] == "1 / 2 quyền đã xác nhận còn hạn; chưa đọc được quyền của 1 vCenter"                          # b was never confirmed
    db.add(_review("b@x", dt.datetime(2026, 7, 10, 3)))
    db.flush()
    t = _of(db, "vc_access")
    assert not t["late"] and (t["lastOn"], t["due"], t["daysLeft"]) == ("2026-09-01", "2027-01-09", 14)
    assert [x["key"] for x in S.reminders(db, TODAY, 30)] == ["vc_access"]


def _task(db, **kw):  # noqa: F811
    row = S.save(db, {"title": "Đánh giá nhà cung cấp", "everyMonths": 12, "firstDue": "2027-01-10", "controls": ["A.5.22"], "owner": "Người A", **kw}, "u")
    db.commit()
    return row


def test_manual_task_done_then_cancelled(db):  # noqa: F811
    t = _task(db)
    key = f"task-{t.id}"
    assert (_of(db, key)["due"], _of(db, key)["daysLeft"]) == ("2027-01-10", 15)
    for bad, why in (({"on": "2026-12-27"}, "tương lai"), ({"on": "2023-01-01"}, "3 năm"), ({"on": "2026-12-20", "by": ""}, "người làm"), ({"on": "2026-12-20", "evidence": " "}, "biên bản")):
        with pytest.raises(ValueError, match=why):
            S.done(db, t, {"by": "Người B", "evidence": "BB-1", **bad}, "u", TODAY)
    log = S.done(db, t, {"on": "2026-12-20", "by": "Người B", "evidence": "BB-1"}, "u@x", TODAY)
    assert (_of(db, key)["lastOn"], _of(db, key)["due"]) == ("2026-12-20", "2027-12-20")
    with pytest.raises(ValueError, match="đã có"):
        S.done(db, t, {"on": "2026-12-20", "by": "Người B", "evidence": "BB-1"}, "u", TODAY)
    with pytest.raises(ValueError, match="lý do"):
        S.cancel(db, log, " ", "u")
    S.cancel(db, log, "Ghi nhầm việc", "v@x")
    got = _of(db, key)
    assert got["due"] == "2027-01-10" and got["lastOn"] is None and got["log"][0]["cancelled"] == {"by": "v", "reason": "Ghi nhầm việc"}
    with pytest.raises(ValueError, match="đã huỷ"):
        S.cancel(db, log, "lần nữa", "u")
    S.done(db, t, {"on": "2026-12-20", "by": "Người B", "evidence": "BB-2"}, "u", TODAY)           # the day is free again
    assert db.query(IsoTaskLog).count() == 3
    book = load_workbook(io.BytesIO(S.build_xlsx(S.listing(db, TODAY, EVERY))))
    text = "\n".join(str(c.value) for ws in book for r in ws.iter_rows() for c in r if c.value is not None)
    assert "v: Ghi nhầm việc" in text and "BB-2" in text and "@" not in text


def test_reminders_and_hidden_tasks(db):  # noqa: F811
    db.add(System(code="S1", name="A", name_norm="a", criticality=3, status="active"))
    _task(db)
    off = _task(db, title="Ngừng", firstDue="2026-01-01")
    S.save(db, {"title": "Ngừng", "everyMonths": 12, "firstDue": "2026-01-01", "active": False}, "u", off)
    _task(db, title="Bảo trì UPS", firstDue="2026-12-01")
    got = [(i["level"], i["title"], i["role"]) for i in inbox.iso_items(db, TODAY)]
    assert got == [("crit", "Bảo trì UPS: việc định kỳ", None), ("bad", "Rà soát owner hệ thống và VM: việc định kỳ", "admin"), ("warn", "Đánh giá nhà cung cấp: việc định kỳ", None)]
    d = S.listing(db, TODAY, lambda area: area == "iso")
    assert d["hidden"] == 3 and {t["area"] for t in d["tasks"]} == {"iso"}
    with pytest.raises(ValueError, match="60 tháng"):
        _task(db, everyMonths=61)


def test_api(by_role, admin):  # noqa: F811
    from app.database import SessionLocal
    today = today_vn()
    body = {"title": "Bảo trì UPS", "everyMonths": 6, "firstDue": (today + dt.timedelta(days=3)).isoformat(), "controls": ["A.7.11"]}
    try:
        op = by_role("operator")
        assert op.post("/api/iso/tasks", json=body).status_code == 403 and by_role("finance").get("/api/iso/schedule").status_code == 403
        got = op.get("/api/iso/schedule").json()
        assert got["hidden"] == 1 and "vc_access" not in {t["key"] for t in got["tasks"]}                    # no right on "Quyền quản trị vCenter"
        d = admin.post("/api/iso/tasks", json=body).json()
        t = next(t for t in d["tasks"] if not t["auto"])
        assert any(i["title"] == "Bảo trì UPS" and i["kind"] == "iso" for i in op.get("/api/agenda?days=30").json()["items"])
        r = admin.post(f"/api/iso/tasks/{t['id']}/done", json={"on": today.isoformat(), "by": "A", "evidence": "BB-9"})
        log = next(x for x in r.json()["tasks"] if x["id"] == t["id"])["log"][0]
        assert admin.delete(f"/api/iso/tasks/{t['id']}").status_code == 409
        assert op.post(f"/api/iso/tasks/logs/{log['id']}/cancel", json={"reason": "x"}).status_code == 403
        assert admin.post(f"/api/iso/tasks/logs/{log['id']}/cancel", json={"reason": "nhầm"}).status_code == 200
        assert admin.put(f"/api/iso/tasks/{t['id']}", json={**body, "active": False}).status_code == 200
        assert admin.get("/api/iso/schedule.xlsx").content[:2] == b"PK"
        assert admin.delete("/api/iso/tasks/999999").status_code == 404
    finally:
        with SessionLocal() as s:
            s.query(IsoTaskLog).delete()
            s.query(IsoTask).delete()
            s.commit()
