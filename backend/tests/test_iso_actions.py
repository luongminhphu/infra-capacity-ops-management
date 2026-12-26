"""ISO-4: corrective actions (own check refused), information security incidents, operation log in the pack, wipe record, period report."""
import datetime as dt
import io
import json

import pytest
from openpyxl import load_workbook

from app import inbox, report_iso
from app.events import service as ev
from app.events.models import OpsIncident
from app.evidence import controls, service as evidence
from app.iso import actions as A
from app.iso.models import IsoAction, IsoActionLog
from app.models import AuditLog, DcAsset, User
from test_access import admin, app_, by_role  # noqa: F401  (fixtures)
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)

TODAY = dt.date(2026, 12, 26)
AT = dt.datetime(2026, 11, 3, 3)
A_USER, B_USER = User(id=1, username="a@x"), User(id=2, username="b@x")


def _action(db, **kw):  # noqa: F811
    row = A.save(db, {"title": "Chưa diễn tập khôi phục", "dueOn": "2026-12-20", "owner": "Người A", "controls": ["A.5.30"], "source": "Đánh giá nội bộ", **kw}, "a@x")
    db.commit()
    return row


def _incident(db, **kw):  # noqa: F811
    i = OpsIncident(**{"source": "health", "group_key": "g", "title": "Máy chủ bị truy cập lạ", "status": "resolved", "peak_level": "crit", "opened_at": AT, "resolved_at": AT, "event_count": 1, **kw})
    db.add(i)
    db.flush()
    return i


def test_steps_and_own_check_is_refused(db):  # noqa: F811
    r = _action(db)
    day = {"on": "2026-12-26", "note": "BB-3"}
    with pytest.raises(ValueError, match="nguyên nhân gốc"):
        A.done(db, r, day, A_USER, TODAY)
    A.save(db, {"title": r.title, "dueOn": "2026-12-22", "rootCause": "Chưa có lịch", "prevent": "Đưa vào Lịch định kỳ"}, "a@x", r)
    with pytest.raises(A.Conflict):
        A.verify(db, r, {"ok": True, "note": "ổn"}, B_USER, TODAY)            # nothing to check yet
    for bad in ({"on": "2026-12-27", "note": "x"}, {"on": "2026-12-26", "note": ""}):
        with pytest.raises(ValueError):
            A.done(db, r, bad, A_USER, TODAY)
    A.done(db, r, day, A_USER, TODAY)
    with pytest.raises(A.Conflict, match="khác"):
        A.verify(db, r, {"ok": True, "note": "ổn"}, A_USER, TODAY)
    with pytest.raises(A.Conflict):
        A.save(db, {"title": "đổi", "dueOn": "2027-01-01"}, "a@x", r)
    A.verify(db, r, {"ok": False, "note": "chưa đủ"}, B_USER, TODAY)
    assert r.status == "open" and r.done_by is None
    A.done(db, r, day, B_USER, TODAY)
    A.verify(db, r, {"ok": True, "note": "đã xem"}, A_USER, TODAY)
    db.commit()
    a = A.rows(db, TODAY, B_USER)[0]
    assert (a["status"], a["verifiedOn"], a["mine"]) == ("verified", "2026-12-26", True)
    assert [(x["step"], x["by"]) for x in a["log"]] == [("create", "a@x"), ("due", "a@x"), ("done", "a@x"), ("reject", "b@x"), ("done", "b@x"), ("accept", "a@x")]
    assert a["log"][1]["note"] == "20/12/2026 → 22/12/2026"
    wb = load_workbook(io.BytesIO(A.build_xlsx([a], TODAY)))
    assert wb.sheetnames == ["Khắc phục", "Các bước"]


def test_overdue_action_is_in_the_inbox(db):  # noqa: F811
    _action(db)
    _action(db, dueOn="2027-06-01")
    got = [(i["level"], i["title"], i["page"]) for i in inbox.iso_items(db, TODAY) if i["page"] == "iso-actions"]
    assert got == [("crit", "KP-1 Chưa diễn tập khôi phục: khắc phục", "iso-actions")]


def test_renamed_account_still_cannot_check_its_own_fix(db):  # noqa: F811
    r = _action(db, rootCause="x", prevent="y")
    A.done(db, r, {"on": "2026-12-10", "note": "BB-1"}, A_USER, TODAY)
    db.commit()
    with pytest.raises(A.Conflict):
        A.verify(db, r, {"ok": True, "note": "ổn"}, User(id=1, username="a.new@x"), TODAY)
    titles = lambda day: [i["title"] for i in inbox.iso_items(db, day) if "chờ kiểm tra" in i["title"]]  # noqa: E731
    assert len(titles(dt.date(2026, 12, 17))) == 1 and not titles(dt.date(2026, 12, 16))


def test_security_incident_needs_cause_and_lessons(db):  # noqa: F811
    ctx = lambda: evidence.Ctx(db, "2026-Q4", "u", TODAY)  # noqa: E731
    i = _incident(db)
    assert controls.a524(ctx())["missing"] is None
    i.security = True
    db.flush()
    r = controls.a524(ctx())
    assert r["missing"].startswith("1 sự cố an toàn thông tin") and ("Sự cố an toàn thông tin trong kỳ", 1) in r["facts"]
    i.root_cause, i.lessons, i.assignee = "Mật khẩu yếu", "Bật MFA", "ops@hsc.local"
    db.flush()
    r = controls.a524(ctx())
    assert r["missing"] is None
    book = load_workbook(io.BytesIO(dict(r["files"]())["Nguyen_nhan_bai_hoc.xlsx"]))
    text = "|".join(str(c) for ws in book for row in ws.iter_rows(values_only=True) for c in row if c is not None)
    assert "Mật khẩu yếu" in text and "Bật MFA" in text and "hsc.local" not in text


def test_merging_incidents_keeps_the_review_and_the_action(db):  # noqa: F811
    a = _incident(db, status="open", resolved_at=None)
    b = _incident(db, status="open", resolved_at=None, group_key="g2", security=True, root_cause="Mật khẩu yếu", lessons="Bật MFA")
    act = _action(db, incidentId=str(b.id))
    c = ev._Correlator.__new__(ev._Correlator)
    c.db, c.incidents, c.by_id = db, {}, {}
    c._merge(b, a)
    db.commit()
    db.refresh(act)
    assert (a.security, a.root_cause, a.lessons, act.incident_id) == (True, "Mật khẩu yếu", "Bật MFA", a.id)
    with pytest.raises(ValueError, match="sự cố"):
        _action(db, incidentId="999")


def test_operation_log_in_the_pack_has_no_detail_or_address(db):  # noqa: F811
    db.add_all([AuditLog(at=AT, username="ops@hsc.local", action="settings.update", detail='{"old":"bi mat"}', client_ip="10.9.8.7"),
                AuditLog(at=dt.datetime(2026, 9, 1), username="old", action="login")])
    db.flush()
    r = controls.a528(evidence.Ctx(db, "2026-Q4", "u", TODAY))
    assert r["facts"] == [("Dòng nhật ký thao tác trong kỳ", 1), ("Tài khoản có thao tác", 1)] and not r["missing"]
    book = load_workbook(io.BytesIO(r["files"]()[0][1]))
    text = "|".join(str(c) for ws in book for row in ws.iter_rows(values_only=True) for c in row if c is not None)
    assert "settings.update" in text and not any(x in text for x in ("bi mat", "10.9.8.7", "hsc.local"))


def test_wipe_record_closes_the_gap(db):  # noqa: F811
    a = DcAsset(asset_key="k9", device_id="SRV-9", category="server", removed=True, disposed_on=dt.date(2026, 11, 1), exit_kind="dispose")
    db.add(a)
    db.flush()
    ctx = lambda: evidence.Ctx(db, "2026-Q4", "u", TODAY)  # noqa: E731
    assert controls.a714(ctx())["missing"].startswith("1 thiết bị thanh lý")
    a.wiped_on, a.wipe_method, a.wipe_ref = dt.date(2026, 11, 2), "destroy", "BB-7"
    db.flush()
    assert controls.a714(ctx())["missing"] is None


def test_period_report(db, monkeypatch):  # noqa: F811
    monkeypatch.setattr("app.spend.fiscal.today_vn", lambda *_a: TODAY)
    _action(db, title="<b>Lỗi</b>", owner="a.nguyen@hsc.local")
    _incident(db, security=True)
    db.commit()
    d = report_iso.build(db, "2026-Q4", "u")
    assert [x["code"] for x in d["open"]] == ["KP-1"] and len(d["security"]) == 1
    asks = " ".join(a for a, _ in d["decisions"])
    assert "1 điểm khắc phục quá hạn" in asks and "1 sự cố an toàn thông tin" in asks
    html = report_iso.render_html(d, "u")
    assert "&lt;b&gt;Lỗi" in html and "<b>Lỗi" not in html and "hsc.local" not in html and "đạt chuẩn" not in html
    assert "(hiện trạng)" in html
    with pytest.raises(ValueError):
        report_iso.build(db, "2027-Q3", "u")


def test_api(by_role, admin):  # noqa: F811
    from app.database import SessionLocal
    body = {"title": "Thiếu biên bản xoá ổ đĩa", "dueOn": "2099-01-01", "rootCause": "x", "prevent": "y"}
    with SessionLocal() as s:
        iid = _incident(s).id
        s.commit()
    try:
        op = by_role("operator")
        assert op.post("/api/iso/actions", json=body).status_code == 403 and by_role("finance").get("/api/iso/actions").status_code == 403
        a = admin.post("/api/iso/actions", json={**body, "incidentId": iid}).json()["actions"][0]
        today = dt.date.today().isoformat()
        assert admin.post(f"/api/iso/actions/{a['id']}/done", json={"on": today, "note": "BB-1"}).status_code in (200, 422)
        with SessionLocal() as s:                                        # the VN day can be ahead of the UTC one; the state is what matters here
            row = s.get(IsoAction, a["id"])
            row.status, row.done_by = "done", "admin"
            s.commit()
        assert admin.post(f"/api/iso/actions/{a['id']}/verify", json={"ok": True, "note": "tự xem"}).status_code == 409
        assert admin.get("/api/iso/actions.xlsx").content[:2] == b"PK"
        url = f"/api/incidents/{iid}/security"
        assert by_role("auditor").post(url, json={"security": True}).status_code == 403
        assert op.post(url, json={}).status_code == 422
        r = op.post(url, json={"security": True, "rootCause": "Mật khẩu yếu", "lessons": "Bật MFA"})
        assert r.status_code == 200 and (r.json()["security"], r.json()["rootCause"]) == (True, "Mật khẩu yếu")
        assert by_role("engineer").get("/api/evidence/period-report.pdf?period=2026-Q4").status_code == 403
        assert admin.get("/api/evidence/period-report.pdf?period=bad").status_code == 400
        with SessionLocal() as s:
            log = s.query(AuditLog).filter(AuditLog.action == "incident.security").order_by(AuditLog.id.desc()).first()
            assert json.loads(log.detail)["security"] is True
    finally:
        with SessionLocal() as s:
            s.query(IsoActionLog).delete()
            s.query(IsoAction).delete()
            s.query(OpsIncident).filter(OpsIncident.id == iid).delete()
            s.commit()
