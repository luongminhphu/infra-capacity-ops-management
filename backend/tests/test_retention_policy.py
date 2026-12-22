"""Settings → Lưu trữ dữ liệu: registry, effective values, API guards, purges that follow the admin's value."""
import datetime as dt
import json

import pytest
from fastapi.testclient import TestClient

from app import metrics, retention_policy as rp
from app.collectors import retention
from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.hardware.models import HwAlert
from app.models import AppLog, AppSetting, AuditLog, MetricPoint, MetricRollup, User
from app.security import hash_password

ADMIN = {"username": "admin", "password": "Admin12345!"}
NOW = dt.datetime.utcnow()


@pytest.fixture()
def db():
    Base.metadata.create_all(bind=engine)
    s = SessionLocal()
    for m in (AppLog, MetricPoint, MetricRollup, HwAlert):
        s.query(m).delete()
    s.query(AppSetting).filter(AppSetting.key.like("retention.%")).delete(synchronize_session=False)
    s.commit()
    yield s
    for m in (AppLog, MetricPoint, MetricRollup, HwAlert):
        s.query(m).delete()
    s.query(AppSetting).filter(AppSetting.key.like("retention.%")).delete(synchronize_session=False)
    s.commit()
    s.close()


@pytest.fixture()
def client(db):
    from app.main import app
    with TestClient(app) as c:
        assert c.post("/api/auth/login", json=ADMIN).status_code == 200
        yield c


def test_get_env_default_then_override_then_out_of_range_ignored(db, monkeypatch):
    monkeypatch.setattr(get_settings(), "obs_retention_days", 45)
    assert rp.get(db, "app_logs") == 45 and rp.get(db, "ops_event") == 13
    rp.set_value(db, "app_logs", 10)
    db.commit()
    assert rp.get(db, "app_logs") == 10
    db.add(AppSetting(key="retention.ops_event", value="11"))     # below the ISO minimum: ignored
    db.add(AppSetting(key="retention.job_runs", value="abc"))
    db.commit()
    assert rp.get(db, "ops_event") == 13 and rp.get(db, "job_runs") == 90


def test_validate_bounds():
    assert rp.validate({"ops_event": 12}) == {"ops_event": 12}
    for bad in ({"ops_event": 11}, {"audit_log": 364}, {"nope": 1}, {"app_logs": 1.5}, {"app_logs": True}, {"app_logs": 0}):
        with pytest.raises(ValueError):
            rp.validate(bad)


def test_preview_counts_old_app_logs(db, client):
    for i in range(10):
        age = 40 if i < 5 else 5
        db.add(AppLog(at=NOW - dt.timedelta(days=age), level="WARNING", logger="t", message=f"m{i}", fingerprint="f"))
    db.commit()
    r = client.get("/api/admin/retention/preview", params={"key": "app_logs", "value": 30})
    assert r.status_code == 200 and r.json()["willDelete"] == 5
    assert client.get("/api/admin/retention/preview", params={"key": "ops_event", "value": 6}).status_code == 422
    item = next(i for i in client.get("/api/admin/retention").json()["items"] if i["key"] == "app_logs")
    assert item["rows"] == 10 and item["willDelete"] == 5 and item["value"] == 30 and item["unit"] == "ngày"


def test_put_422_409_then_saved_with_audit(db, client):
    r = client.put("/api/admin/retention", json={"values": {"ops_event": 11}})
    assert r.status_code == 422
    for i in range(3):
        db.add(AppLog(at=NOW - dt.timedelta(days=20), level="WARNING", logger="t", message=f"m{i}", fingerprint="f"))
    db.commit()
    r = client.put("/api/admin/retention", json={"values": {"app_logs": 7}})
    assert r.status_code == 409 and "3 dòng" in r.json()["detail"] and rp.get(db, "app_logs") != 7
    r = client.put("/api/admin/retention", json={"values": {"app_logs": 7}, "confirm": True})
    assert r.status_code == 200 and r.json()["willDelete"] == {"app_logs": 3}
    assert rp.get(db, "app_logs") == 7
    a = db.query(AuditLog).filter(AuditLog.action == "retention.update").order_by(AuditLog.id.desc()).first()
    assert json.loads(a.detail)["changes"]["app_logs"] == {"from": 30, "to": 7}
    # no rows to delete: no confirmation needed
    assert client.put("/api/admin/retention", json={"values": {"job_runs": 120}}).status_code == 200


def test_non_admin_forbidden(db):
    from app.main import app
    s = SessionLocal()
    s.query(User).filter(User.username == "ret-viewer").delete()
    s.add(User(username="ret-viewer", password_hash=hash_password("Viewer12345!"), email="v@example.com"))
    s.commit()
    with TestClient(app) as c:
        assert c.post("/api/auth/login", json={"username": "ret-viewer", "password": "Viewer12345!"}).status_code == 200
        assert c.get("/api/admin/retention").status_code == 403
        assert c.put("/api/admin/retention", json={"values": {"app_logs": 7}}).status_code == 403
        assert c.post("/api/admin/retention/run").status_code == 403
    s.query(User).filter(User.username == "ret-viewer").delete()
    s.commit()
    s.close()


def test_purge_all_uses_app_setting(db):
    db.add(HwAlert(source_key="ome", alert_id=1, at=NOW - dt.timedelta(days=62), severity="warn", message="old"))
    db.add(HwAlert(source_key="ome", alert_id=2, at=NOW - dt.timedelta(days=5), severity="warn", message="new"))
    db.commit()
    assert retention.purge_all(db, NOW, months=0)["hw_alert"] == 0            # default 13 months keeps both
    rp.set_value(db, "hw_alert", 1)
    db.commit()
    assert retention.purge_all(db, NOW, months=0)["hw_alert"] == 1
    assert db.query(HwAlert).count() == 1


def test_metrics_rollup_uses_app_setting(db):
    metrics.record(db, "datastore", [("e", "usedGB", 1)], NOW - dt.timedelta(days=4))
    db.commit()
    assert metrics.rollup(db, NOW)["purgedRaw"] == 0                          # default 7 days
    rp.set_value(db, "metrics_raw", 3)
    db.commit()
    out = metrics.rollup(db, NOW)
    db.commit()
    assert out["purgedRaw"] == 1


def test_run_now_background(db, client):
    import time
    db.add(HwAlert(source_key="ome", alert_id=9, at=NOW - dt.timedelta(days=500), severity="warn", message="old"))
    db.commit()
    r = client.post("/api/admin/retention/run")
    assert r.status_code == 202
    rid = r.json()["runId"]
    for _ in range(100):
        st = client.get(f"/api/admin/retention/runs/{rid}").json()
        if st["done"]:
            break
        time.sleep(0.1)
    assert st["done"] and st["run"]["status"] == "ok"
    db.expire_all()
    assert db.query(HwAlert).count() == 0


def test_series_falls_back_to_hourly_when_raw_does_not_reach_back(db):
    rp.set_value(db, "metrics_raw", 30)                     # raised from 7: raw only holds the last 5 days
    db.commit()
    metrics.record(db, "ds", [("e", "m", 1.0)], NOW - dt.timedelta(days=5))
    for d in range(2, 20):
        db.add(MetricRollup(kind="ds", entity="e", metric="m", period="hour", start=(NOW - dt.timedelta(days=d)).replace(minute=0, second=0, microsecond=0),
                            count=1, sum=7.0, min=7, max=7, last=7))
    db.commit()
    pts = metrics.series(db, "ds", ["e"], "m", NOW - dt.timedelta(days=20), NOW)["e"]
    assert pts[0][1] == 7.0 and (NOW - pts[0][0]).days == 19 and len(pts) == 18     # hourly buckets of days 19..2


def test_raw_retention_floor_keeps_yesterdays_daily_bucket(db):
    now = dt.datetime(2026, 12, 1, 12, 30)
    for h in range(24):
        metrics.record(db, "ds", [("e", "m", 50.0)], dt.datetime(2026, 11, 30, h, 0))
    db.commit()
    metrics.rollup(db, now)
    db.add(AppSetting(key="retention.metrics_raw", value="1"))      # old env value below the new minimum
    db.commit()
    metrics.rollup(db, now + dt.timedelta(minutes=10))
    db.commit()
    day = db.query(MetricRollup).filter_by(period="day", start=dt.datetime(2026, 11, 30)).one()
    assert (day.count, day.sum / day.count) == (24, 50.0)


def test_scan_counts_only_expired_rows_and_disabled(db):
    for d in (1, 3, 40, 50):
        db.add(AppLog(at=NOW - dt.timedelta(days=d), level="WARNING", logger="x", message="m", fingerprint="f"))
    db.commit()
    spec = rp.BY_KEY["app_logs"]
    st = rp.scan(db, spec, 30, NOW)
    assert (st["rows"], st["willDelete"], st["disabled"]) == (4, 2, False)
    off = rp.scan(db, spec, 0, NOW)
    assert (off["rows"], off["willDelete"], off["disabled"]) == (4, 0, True)


def test_put_counting_timeout_asks_for_confirm(db, client, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("statement timeout")
    monkeypatch.setattr(rp, "scan", boom)
    r = client.put("/api/admin/retention", json={"values": {"app_logs": 7}})
    assert r.status_code == 409 and "không đếm được" in r.json()["detail"]
    assert client.put("/api/admin/retention", json={"values": {"app_logs": 7}, "confirm": True}).status_code == 200
    p = client.get("/api/admin/retention/preview", params={"key": "app_logs", "value": 5}).json()
    assert p["willDelete"] is None and p["note"]


def test_snapshots_full_validate_env_and_preview_matches_purge(db, monkeypatch):
    from app.models import SnapshotRun
    assert rp.validate({"snapshots_full": 0}) == {"snapshots_full": 0}
    with pytest.raises(ValueError):
        rp.validate({"snapshots_full": 61})
    monkeypatch.setattr(get_settings(), "snapshot_full_days", 0)
    assert rp.values(db)["snapshots_full"] == 0
    now = dt.datetime(2026, 11, 15, 3, 0)
    start = dt.datetime(2026, 10, 1)
    db.add_all(SnapshotRun(vcenter_key="vc-pol-thin", source="live", status="ok", started_at=start + dt.timedelta(hours=h),
                           finished_at=start) for h in range(24 * 20))
    db.commit()
    spec = rp.BY_KEY["snapshots_full"]
    assert rp.scan(db, spec, 0, now)["willDelete"] == 0
    will = rp.scan(db, spec, 14, now)["willDelete"]
    assert will > 0
    assert retention.purge_snapshots(db, 120, now, pause_s=0, full_days=14)["thinned_runs"] == will
