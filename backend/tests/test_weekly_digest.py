"""Đ5-F5: weekly operations digest — ISO week window in Vietnam time, counts only (no Cost items), one e-mail per
(week, recipient), dry run builds nothing and sends nothing, cheap checks before `_compute`."""
import datetime as dt

from app import inbox
from app.events.models import OpsIncident
from app.monthly import service, weekly
from app.monthly.models import MonthlyReportNotice, WeeklyDigestNotice
from app.spend.models import SpendSmtpConfig
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)

MONDAY = dt.date(2026, 11, 23)          # reports week 2026-W47: 16/11 – 22/11
START = dt.datetime(2026, 11, 15, 17)   # 16/11 00:00 VN


def _item(source, level, title, **kw):
    return {"source": source, "level": level, "title": title, "feature": None, "role": None, "facts": [], "ci": None, **kw}


def _setup(db, monkeypatch, items=None, **cfg):  # noqa: F811
    calls = []
    monkeypatch.setattr(inbox, "_compute", lambda d, t: (calls.append(1) or items or [], []))
    db.add(SpendSmtpConfig(id=1, host="smtp.example.com", port=25, security="none", from_addr="ico@example.com", updated_by="t"))
    service.save_config(db, {"enabled": True, "weeklyEnabled": True, "recipients": "a@example.com", **cfg}, "admin")
    db.commit()
    return calls


def _inc(db, opened, resolved=None, source="capacity", acked=None):  # noqa: F811
    db.add(OpsIncident(group_key=f"k{opened}", source=source, title="SECRET-INCIDENT-TITLE", status="resolved" if resolved else "open",
                       peak_level="bad", opened_at=opened, resolved_at=resolved, acked_at=acked))
    db.commit()


def test_iso_week_windows():
    assert weekly.last_week(MONDAY) == ("2026-W47", START, START + dt.timedelta(days=7))
    assert weekly.last_week(dt.date(2027, 1, 4)) == ("2026-W53", dt.datetime(2026, 12, 27, 17), dt.datetime(2027, 1, 3, 17))
    hol = frozenset({MONDAY, MONDAY + dt.timedelta(days=1)})
    assert weekly.send_day(MONDAY + dt.timedelta(days=3), hol) == dt.date(2026, 11, 25)
    assert weekly.send_day(MONDAY, frozenset(MONDAY + dt.timedelta(days=i) for i in range(5))) is None


def test_off_dry_run_and_once_per_week(db, monkeypatch):  # noqa: F811
    sent = []
    send = lambda cfg, to, subject, text, html, att: sent.append((tuple(to), subject, html))  # noqa: E731
    assert weekly.tick_weekly(db, MONDAY, send=send) is None                         # nothing configured
    calls = _setup(db, monkeypatch)
    r = weekly.tick_weekly(db, MONDAY, send=send)                                    # dry run (default): preview only
    assert r == {"week": "2026-W47", "dryRun": True, "recipients": 1, "sent": 0, "failed": 0} and sent == [] and calls == []
    assert [n.status for n in db.query(WeeklyDigestNotice)] == ["preview"] and db.query(MonthlyReportNotice).count() == 0
    service.save_config(db, {"enabled": True, "weeklyDryRun": False, "recipients": "a@example.com"}, "admin")
    db.commit()
    assert db.query(WeeklyDigestNotice).one().status == "preview"
    r = weekly.tick_weekly(db, MONDAY, send=send)
    assert r["sent"] == 1 and calls == [1] and sent[0][1] == "[ICO] Bản tin vận hành tuần 2026-W47"
    other = type(db)(bind=db.get_bind())
    assert weekly.tick_weekly(other, MONDAY, send=send) is None and weekly.tick_weekly(db, MONDAY, send=send) is None
    assert len(sent) == 1 and calls == [1]                                           # no second build
    other.close()


def test_monthly_dry_run_is_independent(db, monkeypatch):  # noqa: F811
    _setup(db, monkeypatch, weeklyDryRun=False, dryRun=True)
    service.save_config(db, {"enabled": True, "dryRun": False, "recipients": "a@example.com"}, "admin")
    assert service.config(db).weekly_dry_run is False                                # key absent → unchanged
    service.save_config(db, {"enabled": True, "dryRun": True, "recipients": "a@example.com"}, "admin")
    assert service.config(db).weekly_dry_run is False


def test_holiday_monday_postponed_and_sunday_utc_is_monday_vn(db, monkeypatch):  # noqa: F811
    sent = []
    send = lambda cfg, to, subject, text, html, att: sent.append(subject)  # noqa: E731
    _setup(db, monkeypatch, weeklyDryRun=False, holidays="2026-11-23")
    assert weekly.tick_weekly(db, MONDAY, send=send) is None                         # Monday is a holiday
    assert weekly.tick_weekly(db, now=dt.datetime(2026, 11, 22, 17, 30), send=send) is None   # Monday in VN, but a holiday
    assert weekly.tick_weekly(db, MONDAY + dt.timedelta(days=1), send=send)["sent"] == 1
    assert len(sent) == 1


def test_sunday_17_30_utc_sends(db, monkeypatch):  # noqa: F811
    sent = []
    _setup(db, monkeypatch, weeklyDryRun=False)
    r = weekly.tick_weekly(db, now=dt.datetime(2026, 11, 22, 17, 30), send=lambda *a: sent.append(a))
    assert r["week"] == "2026-W47" and r["sent"] == 1


def test_no_recipients_never_builds(db, monkeypatch):  # noqa: F811
    calls = _setup(db, monkeypatch, weeklyDryRun=False, recipients="")
    assert weekly.tick_weekly(db, MONDAY, send=lambda *a: None) is None and calls == []


def test_content_counts_only_and_escapes(db, monkeypatch):  # noqa: F811
    items = [_item("capacity", "crit", "<script>alert(1)</script>"), _item("capacity", "bad", "x"), _item("backup", "warn", "y"),
             _item("spend", "crit", "HOP-DONG-BI-MAT", role="spend:viewer", feature="spend"),
             _item("capacity", "crit", "hidden by feature", feature="planning_off"),
             _item("runway", "bad", "t", ci={"type": "cluster", "name": "Cl<b>1", "vc": "vc1"},
                   facts=[{"label": "Ngày dự kiến", "value": "01/02/2027"}])]
    _setup(db, monkeypatch, items, weeklyDryRun=False)
    monkeypatch.setattr("app.features.get_features", lambda d: {"planning_off": False})
    # opened before the week, resolved in it: counted as closed, not as opened; and an incident opened in the week.
    _inc(db, START - dt.timedelta(days=3), START + dt.timedelta(days=1))
    _inc(db, START + dt.timedelta(days=2), acked=START + dt.timedelta(days=2, minutes=10))
    d = weekly.build_week(db, MONDAY)
    assert (d["incidents"]["incidents"], d["resolved"], d["stillOpen"], d["incidents"]["mttaMin"]) == (1, 1, 1, 10.0)
    assert d["counts"]["capacity"] == {"crit": 1, "bad": 1, "warn": 0} and d["counts"]["backup"]["warn"] == 1
    body = weekly.render(d)["html"]
    assert "HOP-DONG-BI-MAT" not in body and "SECRET-INCIDENT-TITLE" not in body and "<script>" not in body and "hidden by feature" not in body
    assert "Cl&lt;b&gt;1" in body and "01/02/2027" in body and "tại thời điểm gửi" in body


def test_week_spanning_two_months(db, monkeypatch):  # noqa: F811
    _setup(db, monkeypatch)
    today = dt.date(2026, 11, 2)                                                     # week 26/10 – 01/11
    _, start, _end = weekly.last_week(today)
    _inc(db, start + dt.timedelta(days=1), start + dt.timedelta(days=1, minutes=30))      # October
    _inc(db, start + dt.timedelta(days=6, hours=2), start + dt.timedelta(days=6, hours=3))  # 01/11 VN: November
    d = weekly.build_week(db, today)
    assert d["incidents"]["incidents"] == 2 and d["incidents"]["mttrMin"] == 45.0 and d["resolved"] == 2


def _recipients_sent(db, monkeypatch, run, sent, **cfg):  # noqa: F811
    """dry run with A, switch to B, dry run off: only B is mailed."""
    _setup(db, monkeypatch, **cfg)
    run()                                                                            # previews for A
    service.save_config(db, {"enabled": True, "weeklyDryRun": False, "dryRun": False, "recipients": "b@example.com"}, "admin")
    db.commit()
    run()
    assert sorted(sent) == ["b@example.com"]


def test_removed_recipient_preview_never_mailed_weekly(db, monkeypatch):  # noqa: F811
    sent = []
    send = lambda cfg, to, *a: sent.extend(to)  # noqa: E731
    _recipients_sent(db, monkeypatch, lambda: weekly.tick_weekly(db, MONDAY, send=send), sent)
    assert {n.recipient: n.status for n in db.query(WeeklyDigestNotice)} == {"a@example.com": "preview", "b@example.com": "sent"}
    service.save_config(db, {"enabled": True, "recipients": ""}, "admin")
    db.commit()
    assert weekly.tick_weekly(db, MONDAY, send=send) is None and sent == ["b@example.com"]


def test_removed_recipient_preview_never_mailed_monthly(db, monkeypatch):  # noqa: F811
    sent = []
    send = lambda cfg, to, *a: sent.extend(to)  # noqa: E731
    monkeypatch.setattr(service, "_ensure_run", lambda d, m: type("R", (), {"month": m, "headline": "h", "pdf": b"x", "storage_key": None, "blob_backend": None, "sha256": ""})())
    _recipients_sent(db, monkeypatch, lambda: service.tick(db, dt.date(2026, 12, 1), send=send), sent)
    assert {n.recipient: n.status for n in db.query(MonthlyReportNotice)} == {"a@example.com": "preview", "b@example.com": "sent"}


def test_weekly_independent_of_monthly_enabled(db, monkeypatch):  # noqa: F811
    sent = []
    _setup(db, monkeypatch, weeklyDryRun=False)
    service.save_config(db, {"enabled": False, "weeklyEnabled": True, "recipients": "a@example.com"}, "admin")
    db.commit()
    assert weekly.tick_weekly(db, MONDAY, send=lambda cfg, to, *a: sent.extend(to))["sent"] == 1 and sent == ["a@example.com"]


def test_text_part_has_inbox_counts_and_runway(db, monkeypatch):  # noqa: F811
    items = [_item("capacity", "crit", "x"), _item("runway", "bad", "t", ci={"type": "cluster", "name": "Cl1", "vc": "vc1"},
                                                 facts=[{"label": "Ngày dự kiến", "value": "01/02/2027"}])]
    monkeypatch.setattr(inbox, "_compute", lambda d, t: (items, ["spend", "capacity"]))
    d = weekly.build_week(db, MONDAY)
    assert d["errors"] == ["capacity"]                                               # only sources the digest shows
    m = weekly.render(d)
    assert "VƯỢT NGƯỠNG 1" in m["text"] and "Cl1 (vc1)" in m["text"] and "spend" not in m["html"].lower()


def test_run_and_preview_need_admin(db, monkeypatch):  # noqa: F811
    from fastapi.testclient import TestClient
    from app.main import app
    from app.security import get_current_user
    from app.models import User
    app.dependency_overrides[get_current_user] = lambda: User(username="plainuser", auth_source="entra", is_admin=False)
    try:
        c = TestClient(app)
        assert c.post("/api/monthly-report/run-weekly").status_code == 403
        assert c.get("/api/monthly-report/weekly/preview").status_code == 403
    finally:
        app.dependency_overrides.pop(get_current_user, None)
