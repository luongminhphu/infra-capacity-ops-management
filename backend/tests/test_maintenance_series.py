"""Repeated maintenance windows: occurrences on the Vietnam calendar, checks before any write, series delete."""
import datetime as dt

import pytest
from fastapi import HTTPException
from sqlalchemy import inspect, text

from app import database
from app.database import SessionLocal
from app.events import sla
from app.events.models import MaintWindow
from app.models import AuditLog, User
from test_spend_opex import _login, admin, app_  # noqa: F401  (fixtures)

H = dt.timedelta(hours=1)
NOW = dt.datetime(2026, 12, 23, 0, 0)


def test_weekly_occurrences_until_is_inclusive():
    start = dt.datetime(2027, 1, 4, 15, 0)                       # 22:00 Vietnam, Monday 04/01
    occ = sla.occurrences(start, start + 2 * H, "weekly", dt.date(2027, 1, 18), NOW)
    assert [a for a, _ in occ] == [start, start + 168 * H, start + 336 * H]
    assert all(b - a == 2 * H for a, b in occ)
    assert len(sla.occurrences(start, start + H, "weekly", dt.date(2027, 1, 17), NOW)) == 2


def test_monthly_month_end_and_vietnam_first_day():
    start = dt.datetime(2027, 1, 31, 3, 0)                       # 10:00 Vietnam 31/01
    occ = sla.occurrences(start, start + H, "monthly", dt.date(2027, 4, 30), NOW)
    assert [a for a, _ in occ] == [start, dt.datetime(2027, 2, 28, 3), dt.datetime(2027, 3, 31, 3), dt.datetime(2027, 4, 30, 3)]
    start = dt.datetime(2026, 12, 31, 18, 0)                     # 01:00 Vietnam 01/01/2027, still 31/12 in UTC
    occ = sla.occurrences(start, start + H, "monthly", dt.date(2027, 3, 1), NOW)
    assert [a for a, _ in occ] == [start, dt.datetime(2027, 1, 31, 18), dt.datetime(2027, 2, 28, 18)]


def test_series_limits(monkeypatch):
    start = dt.datetime(2027, 1, 4, 15, 0)
    for until, word in ((dt.date(2028, 6, 1), "364"), (dt.date(2027, 1, 5), "ít nhất 2"), (dt.date(2026, 1, 1), "ít nhất 2")):
        with pytest.raises(HTTPException, match=word):
            sla.occurrences(start, start + H, "weekly", until, NOW)
    monkeypatch.setattr(sla, "SERIES_MAX", 3)                    # weekly within 364 days never reaches the real 60
    with pytest.raises(HTTPException, match="Tối đa 3"):
        sla.occurrences(start, start + H, "weekly", dt.date(2027, 3, 1), NOW)


@pytest.fixture()
def clean(app_):  # noqa: F811
    with SessionLocal() as d:
        d.query(MaintWindow).delete()
        d.query(AuditLog).filter(AuditLog.action.like("maintenance.%")).delete(synchronize_session=False)
        d.commit()


def _body(days=1, **kw):
    start = dt.datetime.utcnow().replace(microsecond=0) + dt.timedelta(days=days)
    return {"title": "Vá lỗi", "scope": "all", "startsAt": start.isoformat() + "Z", "endsAt": (start + 2 * H).isoformat() + "Z",
            "repeat": "weekly", "until": (start + dt.timedelta(days=21, hours=7)).date().isoformat(), **kw}


def _count():
    with SessionLocal() as d:
        return d.query(MaintWindow).count()


def test_api_dry_run_create_and_reject(admin, app_, clean):  # noqa: F811
    r = admin.post("/api/maintenance", json=_body(dryRun=True)).json()
    assert r["count"] == 4 and len(r["occurrences"]) == 4 and _count() == 0
    for bad in (_body(days=-1), _body(repeat="daily"), _body(until="x"), _body(until="2035-01-01"),
                _body(endsAt=(dt.datetime.utcnow() + dt.timedelta(days=3)).isoformat() + "Z"),
                _body(repeat=None, dryRun=True), _body(scope="system", scopeId=999999)):
        assert admin.post("/api/maintenance", json=bad).status_code == 422, bad
    def grant(on):
        with SessionLocal() as d:
            d.query(User).filter(User.username == "viewer1").update({"owner_admin": on})
            d.commit()

    grant(True)
    owner = _login(app_, "viewer1")
    assert owner.post("/api/maintenance", json=_body()).status_code == 403
    assert owner.post("/api/maintenance", json=_body(dryRun=True)).status_code == 403
    grant(False)
    assert _count() == 0
    r = admin.post("/api/maintenance", json=_body()).json()
    assert r["count"] == 4 and r["seriesId"] and _count() == 4
    assert {w["seriesId"] for w in admin.get("/api/maintenance").json()["items"]} == {r["seriesId"]}
    with SessionLocal() as d:
        logs = d.query(AuditLog).filter(AuditLog.action == "maintenance.create").all()
        assert len(logs) == 1 and r["seriesId"] in str(logs[0].__dict__)


def test_delete_series_keeps_started_and_other_windows(admin, clean):  # noqa: F811
    sid = admin.post("/api/maintenance", json=_body()).json()["seriesId"]
    other = admin.post("/api/maintenance", json=_body()).json()["seriesId"]
    single = admin.post("/api/maintenance", json=_body(repeat=None)).json()["id"]
    now = dt.datetime.utcnow()
    with SessionLocal() as d:
        first, second = d.query(MaintWindow).filter_by(series_id=sid).order_by(MaintWindow.starts_at).limit(2)
        first.starts_at, first.ends_at = now - 48 * H, now - 46 * H          # done
        second.starts_at, second.ends_at = now - H, now + H                  # running
        d.commit()
        wid, running = first.id, second.id
    assert admin.delete(f"/api/maintenance/{single}?series=1").status_code == 422 and _count() == 9
    assert admin.delete(f"/api/maintenance/{wid}?series=1").json() == {"ok": True, "count": 2}
    with SessionLocal() as d:
        assert d.query(MaintWindow).filter_by(series_id=sid).count() == 2 and d.get(MaintWindow, running)
        assert d.query(MaintWindow).filter_by(series_id=other).count() == 4 and d.get(MaintWindow, single)
        assert d.query(AuditLog).filter(AuditLog.action == "maintenance.delete").count() == 1


def test_middle_occurrence_holds_alerts(admin, clean):  # noqa: F811
    admin.post("/api/maintenance", json=_body())
    with SessionLocal() as d:
        mid = d.query(MaintWindow).order_by(MaintWindow.starts_at).offset(2).first()
        items = [{"key": "a", "ci": None}]
        assert sla.muted_alert_keys(d, items, now=mid.starts_at + H) == {"a"}
        assert sla.muted_alert_keys(d, items, now=mid.starts_at + 24 * H) == set()


def test_series_id_added_to_old_table(app_):  # noqa: F811
    with database.engine.begin() as c:
        c.execute(text("ALTER TABLE maint_window DROP COLUMN series_id"))
    database.ensure_schema()
    assert "series_id" in {col["name"] for col in inspect(database.engine).get_columns("maint_window")}


def test_update_single_window(admin, app_, clean):  # noqa: F811
    from app.rollout.models import RolloutItem, RolloutPlan
    wid = admin.post("/api/maintenance", json=_body(repeat=None, scope="all")).json()["id"]
    body = _body(days=3, repeat=None, title="Đổi giờ")
    assert _login(app_, "viewer1").put(f"/api/maintenance/{wid}", json=body).status_code == 403
    assert admin.put(f"/api/maintenance/{wid}", json={**body, "title": " "}).status_code == 422          # same checks as create
    assert admin.put(f"/api/maintenance/{wid}", json={**body, "endsAt": body["startsAt"]}).status_code == 422
    assert admin.put("/api/maintenance/999999", json=body).status_code == 404
    assert admin.put(f"/api/maintenance/{wid}", json=body).json() == {"id": wid}
    row = admin.get("/api/maintenance").json()["items"][0]
    assert (row["title"], row["startsAt"][:19], row["rollout"]) == ("Đổi giờ", body["startsAt"][:19], False) and _count() == 1
    with SessionLocal() as d:
        assert d.query(AuditLog).filter(AuditLog.action == "maintenance.update").count() == 1
        plan = RolloutPlan(title="p", scope="esxi", params="{}", status="active", created_by="admin")
        d.add(plan)
        d.flush()
        d.add(RolloutItem(plan_id=plan.id, vcenter_key="vc", host="h", cluster="c", wave=1, starts_at=dt.datetime.utcnow(),
                          ends_at=dt.datetime.utcnow(), target="{}", reasons="[]", maint_window_id=wid))
        d.commit()
    assert admin.put(f"/api/maintenance/{wid}", json=body).status_code == 422                            # rollout window
    assert admin.get("/api/maintenance").json()["items"][0]["rollout"] is True
    with SessionLocal() as d:
        d.query(RolloutItem).filter(RolloutItem.maint_window_id == wid).delete()
        d.query(RolloutPlan).filter(RolloutPlan.title == "p").delete()
        d.commit()
    series = admin.post("/api/maintenance", json=_body()).json()["id"]
    assert admin.put(f"/api/maintenance/{series}", json=body).status_code == 422                         # series


def test_window_targets_by_name_and_ip(admin, app_, clean):  # noqa: F811
    from app.cmdb.models import Ci, CiKey
    with SessionLocal() as d:
        c = Ci(type="vm", source_kind="vcenter", source_key="t-mw-vm", name="t-mw-vm", attrs='{"vcenterKey": "vc"}')
        d.add(c)
        d.flush()
        d.add(CiKey(ci_id=c.id, kind="ip", value_norm="10.99.88.77"))
        d.commit()
        cid = c.id
    for q in ("t-mw", "10.99.88"):
        hit = admin.get("/api/maintenance/targets", params={"q": q}).json()["items"]
        assert [(h["id"], h["type"], h["vcenterKey"]) for h in hit] == [(cid, "vm", "vc")] and "ip" in hit[0]
    with SessionLocal() as d:
        d.query(CiKey).filter(CiKey.ci_id == cid).delete()
        d.query(Ci).filter(Ci.id == cid).delete()
        d.commit()
