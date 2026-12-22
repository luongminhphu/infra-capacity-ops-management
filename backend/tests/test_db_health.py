"""Database size watch: thresholds, the five Inbox conditions (numbers from metrics / job_runs), settings API."""
import datetime as dt
import json

import pytest
from fastapi.testclient import TestClient

from app import db_health as dbh, metrics
from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.models import AppSetting, AuditLog, JobRun, MetricPoint, MetricRollup, User
from app.security import hash_password

ADMIN = {"username": "admin", "password": "Admin12345!"}
NOW = dt.datetime(2026, 12, 22, 3, 0, 0)
GIB, MIB = 1024 ** 3, 1024 ** 2


@pytest.fixture()
def db(monkeypatch):
    Base.metadata.create_all(bind=engine)
    monkeypatch.setattr(get_settings(), "db_volume_gb", "")
    s = SessionLocal()

    def wipe():
        for m in (MetricPoint, MetricRollup, JobRun):
            s.query(m).delete()
        s.query(AppSetting).filter(AppSetting.key.like("retention.alert.%")).delete(synchronize_session=False)
        s.commit()
    wipe()
    yield s
    wipe()
    s.close()


def _vol(db, gb=100):
    dbh.save(db, {"volume_gb": gb})
    db.commit()


def _total(db, *gib_by_age):
    """(gib, days ago) points of the database size."""
    for gib, age in gib_by_age:
        metrics.record(db, "db", [("total", "bytes", gib * GIB)], NOW - dt.timedelta(days=age))
    db.commit()


def _keys(db):
    return {(i["level"], i["alertKey"]) for i in dbh.items(db, NOW)}


def test_total_levels_and_alert_keys(db):
    _vol(db)
    _total(db, (91, 0))
    assert _keys(db) == {("crit", "db|total|crit")}
    db.query(MetricPoint).delete()
    _total(db, (81, 0))
    assert _keys(db) == {("bad", "db|total")}
    db.query(MetricPoint).delete()
    _total(db, (69, 0))
    assert dbh.items(db, NOW) == []


def test_no_volume_and_env_parse(db, monkeypatch):
    _total(db, (50, 0))
    monkeypatch.setattr(get_settings(), "db_volume_gb", "20Gi")
    assert dbh.env_volume_gb() is None
    assert _keys(db) == {("warn", "db|novolume")}
    for raw, want in (("19", 19.0), ("19.5", 19.5), ("", None), ("0", None), ("-3", None), ("nan", None)):
        monkeypatch.setattr(get_settings(), "db_volume_gb", raw)
        assert dbh.env_volume_gb() == want
    monkeypatch.setattr(get_settings(), "db_volume_gb", "50")      # env 50 GiB, DB 50 GiB → 100 % → crit; override wins
    assert _keys(db) == {("crit", "db|total|crit")}
    _vol(db, 1000)
    assert dbh.items(db, NOW) == []


def test_forecast_ten_daily_points_growing_one_gib(db):
    _vol(db)
    _total(db, *[(79 - i, i) for i in range(10)])           # 70 → 79 GiB, +1 GiB a day: 90 % in 11 days
    assert ("bad", "db|forecast") in _keys(db)
    db.query(MetricPoint).delete()
    _total(db, *[(79 - i, i) for i in range(6)])            # only 6 points: no forecast
    assert all(k != "db|forecast" for _l, k in _keys(db))


def _table(db, name, mb_by_age):
    for mb, age in mb_by_age:
        metrics.record(db, "db", [(name, "bytes", mb * MIB)], NOW - dt.timedelta(days=age))
    db.commit()


def test_table_growth(db):
    _vol(db)
    _total(db, (10, 0))
    _table(db, "vm_snapshots", [(400, 7), (700, 0)])
    assert ("warn", "db|table|vm_snapshots") in _keys(db)
    db.query(MetricPoint).filter(MetricPoint.entity == "vm_snapshots").delete()
    _table(db, "vm_snapshots", [(400, 7), (550, 0)])
    assert all("db|table" not in k for _l, k in _keys(db))


def test_vacuum_three_runs(db):
    _vol(db)
    _total(db, (10, 0))
    for age in (2, 1, 0):
        metrics.record(db, "db", [("t", "bytes", MIB), ("t", "dead", 500_000), ("t", "live", 1_500_000)], NOW - dt.timedelta(days=age))
    db.commit()                                              # 25 % but only 500k dead
    assert all("db|vacuum" not in k for _l, k in _keys(db))
    db.query(MetricPoint).filter(MetricPoint.metric == "dead").delete()
    for age in (2, 1, 0):
        metrics.record(db, "db", [("t", "dead", 500_000 * 4)], NOW - dt.timedelta(days=age))     # 2 M dead, 25 % of 8 M
    db.query(MetricPoint).filter(MetricPoint.metric == "live").delete()
    for age in (2, 1, 0):
        metrics.record(db, "db", [("t", "live", 6_000_000)], NOW - dt.timedelta(days=age))
    db.commit()
    assert ("warn", "db|vacuum|t") in _keys(db)
    db.query(MetricPoint).filter(MetricPoint.metric == "dead", MetricPoint.at < NOW - dt.timedelta(hours=1)).filter(
        MetricPoint.at < NOW - dt.timedelta(days=1.5)).delete()          # only two measurements left
    db.commit()
    assert all("db|vacuum" not in k for _l, k in _keys(db))


def _job(db, job, hours_ago, counters=None, status="ok"):
    db.add(JobRun(job=job, trigger="schedule", started_at=NOW - dt.timedelta(hours=hours_ago), status=status,
                  counters=json.dumps(counters) if counters else None))
    db.commit()


def test_job_conditions(db):
    assert dbh.items(db, NOW) == []                           # fresh install: no job_runs → silent
    _job(db, "retention", 50)
    assert _keys(db) == set()                                 # nothing at all for 48 h: scheduler down, heartbeat's job
    _job(db, "retention", 1, status="error")
    assert ("bad", "db|job|retention") in _keys(db)           # running, but no ok in 48 h
    _job(db, "retention", 1, {"more": 0})
    assert all("db|job|retention" != k for _l, k in _keys(db))
    db.query(JobRun).delete()
    _job(db, "retention", 1, {"more": 1})
    _job(db, "retention", 25, {"more": 1})
    assert _keys(db) == set()                                 # left data for one day only: not yet
    _job(db, "retention", 49, {"more": 1})
    assert ("bad", "db|job|retention") in _keys(db)           # every pass for 48 h+ left data
    _job(db, "metrics", 60)
    _job(db, "metrics", 2, status="error")
    assert ("bad", "db|job|metrics") in _keys(db)


def test_stale_measurement_and_measured_at_after_rollup(db):
    _vol(db)
    for d in range(10, 2, -1):                                # daily readings at 17:05 UTC (00:05 VN), last 3 days ago
        at = (NOW - dt.timedelta(days=d)).replace(hour=17, minute=5, second=0, microsecond=0)
        metrics.record(db, "db", [("total", "bytes", 60 * GIB)], at)
    db.commit()
    metrics.rollup(db, NOW)
    keys = _keys(db)
    assert ("bad", "db|stale") in keys and not any(k.startswith("db|total") for _l, k in keys)
    r = dbh.report(db, NOW)
    want = (NOW - dt.timedelta(days=3)).replace(hour=17, minute=5, second=0, microsecond=0)
    assert r["measuredAt"] == want.isoformat() + "+00:00"          # raw reading time, not the day bucket
    metrics.record(db, "db", [("total", "bytes", 60 * GIB)], NOW - dt.timedelta(hours=1))
    db.commit()
    assert ("bad", "db|stale") not in _keys(db)


def test_measure_skips_sqlite(db):
    assert dbh.measure(db, NOW) is None and dbh.maybe_measure(NOW) is None
    assert db.query(MetricPoint).filter(MetricPoint.kind == "db").count() == 0


def test_validate():
    cur = dbh.DEFAULTS
    assert dbh.validate({"warn_pct": 60, "bad_pct": 75}, cur) == {"warn_pct": 60, "bad_pct": 75}
    for bad in ({"warn_pct": 85}, {"crit_pct": 100}, {"volume_gb": 0}, {"volume_gb": 100001}, {"table_growth_pct": 0}):
        with pytest.raises(ValueError):
            dbh.validate(bad, cur)
    assert dbh.validate({"volume_gb": None}, cur) == {"volume_gb": None}


@pytest.fixture()
def client(db):
    from app.main import app
    with TestClient(app) as c:
        assert c.post("/api/auth/login", json=ADMIN).status_code == 200
        yield c


def test_routes_admin_get_put(db, client):
    r = client.get("/api/admin/retention/alerts")
    assert r.status_code == 200 and r.json()["settings"]["warnPct"] == 70 and r.json()["totalBytes"] is None
    assert client.put("/api/admin/retention/alerts", json={"warnPct": 80, "badPct": 85}).status_code == 200
    assert client.put("/api/admin/retention/alerts", json={"warnPct": 90}).status_code == 422       # 90 ≥ bad 85
    assert client.put("/api/admin/retention/alerts", json={"volumeGb": 19.5}).status_code == 200
    s = client.get("/api/admin/retention/alerts").json()["settings"]
    assert (s["volumeGb"], s["warnPct"], s["badPct"], s["critPct"]) == (19.5, 80, 85, 90)
    assert client.put("/api/admin/retention/alerts", json={"volumeGb": None}).status_code == 200
    assert client.get("/api/admin/retention/alerts").json()["settings"]["volumeGb"] is None
    assert db.query(AuditLog).filter(AuditLog.action == "retention.alert.update").count() == 3


def test_routes_non_admin_forbidden(db):
    from app.main import app
    db.query(User).filter(User.username == "db-viewer").delete()
    db.add(User(username="db-viewer", password_hash=hash_password("Viewer12345!"), email="dbv@example.com"))
    db.commit()
    with TestClient(app) as c:
        assert c.post("/api/auth/login", json={"username": "db-viewer", "password": "Viewer12345!"}).status_code == 200
        assert c.get("/api/admin/retention/alerts").status_code == 403
        assert c.put("/api/admin/retention/alerts", json={"warnPct": 60}).status_code == 403
    db.query(User).filter(User.username == "db-viewer").delete()
    db.commit()


def test_report_tables_and_history(db):
    _vol(db, 10)
    _total(db, (5, 1), (6, 0))
    metrics.record(db, "db", [("t", "bytes", 100 * MIB), ("t", "dead", 10), ("t", "live", 90)], NOW)
    db.commit()
    r = dbh.report(db, NOW)
    assert r["totalBytes"] == 6 * GIB and r["pct"] == 60.0 and len(r["history"]) == 2
    assert r["tables"] == [{"name": "t", "bytes": 100 * MIB, "deadPct": 10.0}]
