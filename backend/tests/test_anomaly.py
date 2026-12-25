"""AD: a datastore / array / backup client growing far beyond its own habit (anomaly.py): pure rules, DB reads, Inbox, API."""
import datetime as dt
import json

import pytest
from fastapi.testclient import TestClient

from app import alert_rules, anomaly as an, inbox, metrics
from app.database import Base, SessionLocal, engine
from app.models import (AppSetting, AuditLog, BackupJob, CacheEntry, DatastoreState, MetricPoint, MetricRollup, SnapshotRun,
                        StorageArrayState, User, VmSnapshot)
from app.security import hash_password
from test_cmdb import db  # noqa: F401,F811  (fixture: private SQLite)

NOW = dt.datetime(2026, 12, 22, 3, 0)            # 10:00 VN: operating day 21/12 is running
TODAY = dt.date(2026, 12, 21)
MED = an.SENSITIVITY["medium"]
DAY = dt.timedelta(days=1)


def _d(ago):
    return TODAY - DAY * ago


def _used(growths, start=1000.0):
    """used / cap at the start of each day; growths[-1] = the running day."""
    used, v = {}, start
    first = _d(len(growths) - 1)
    for i, g in enumerate(growths):
        used[first + DAY * i] = v
        v += g
    used[TODAY + DAY] = v
    return used


def _hits(growths, cap=10000.0, days=4, s=MED, **kw):
    used = _used(growths)
    caps = {d: cap for d in used}
    return an.growth_hits(used, caps, an.daily_growth(used, caps), an._days_back(TODAY, days), s, **kw)


# ---------------------------------------------------------------- pure: growth
def test_steady_growth_then_a_jump():
    (h,) = _hits([10] * 29 + [2000, 10])
    assert (h["day"], h["gb"], h["usual"], h["level"], h["daysToFull"]) == (_d(1), 2000, 10, "warn", None)     # one day only: no pace
    assert _hits([10] * 31) == []
    assert _hits([10] * 30 + [499]) == []            # under 5 % of 10 TB
    assert len(_hits([10] * 30 + [499], s=an.SENSITIVITY["high"])) == 1
    assert len(_hits([10] * 30 + [499], pct_factor=0.5)) == 1        # array: 2,5 %


def test_pace_that_holds_and_fills_soon_is_bad():
    hits = _hits([10] * 29 + [2000, 1800], cap=6000)        # used 1000 + 290 + 3800 = 5090; 910 left at 1800 a day
    assert [(h["day"], h["level"]) for h in hits] == [(_d(1), "bad"), (_d(0), "warn")]
    assert round(hits[0]["daysToFull"], 3) == 0.455        # today is not over: at least yesterday's 2000 a day
    assert _hits([10] * 29 + [2000, 1800], cap=20000)[0]["level"] == "warn" and _hits([10] * 29 + [2000, 900], cap=6000)[0]["daysToFull"] is None


def test_days_in_a_row_stay_one_alert_for_a_week():
    """Gate 2 F2: 3 TB a day on 50 TB must not become the habit after two days."""
    for n in (2, 5, 7):
        hits = _hits([10] * 30 + [3000] * n, cap=50000)
        assert len(hits) == min(n, 4) and {h["since"] for h in hits} == {_d(n - 1)}
    assert _hits([10] * 30 + [3000] * 12, cap=50000) == []          # the new habit


def test_weekly_jump_is_a_habit_and_one_old_jump_hides_nothing():
    weekly = [2000 if i % 7 == 0 else 10 for i in range(36)]
    assert _hits(weekly, cap=50000) == []
    once = [10] * 36
    once[10] = 2000
    once[-1] = 1500
    assert [h["gb"] for h in _hits(once)] == [1500]


def test_short_history_resize_and_missing_days_give_nothing():
    assert _hits([10] * 13 + [2000]) == []
    assert len(_hits([10] * 14 + [2000])) == 1
    used = _used([10] * 30 + [2000])
    caps = {d: 10000.0 for d in used}
    caps[TODAY + DAY] = 12000.0                      # datastore extended that day
    assert TODAY not in an.daily_growth(used, caps)
    del used[TODAY]
    assert _d(1) not in an.daily_growth(used, caps) and TODAY not in an.daily_growth(used, caps)


def test_given_back():
    used = _used([10] * 29 + [2000, -900])
    hit = {"day": _d(1), "gb": 2000}
    assert not an.given_back(used, hit)
    assert an.given_back(_used([10] * 29 + [2000, -1000]), hit)


# ---------------------------------------------------------------- pure: backup nights
def _nights(vals):
    """{day: (GB, 1)} ending yesterday."""
    return {_d(len(vals) - i): (v, 1) for i, v in enumerate(vals)}


def test_incremental_ten_times_is_bad_and_full_is_not():
    (h,) = an.night_hits(_nights([20.0] * 12 + [200]), "REST", [_d(1)], MED)
    assert (h["level"], h["gb"], h["usual"]) == ("bad", 200, 20)
    assert an.night_hits(_nights([20.0] * 12 + [110]), "REST", [_d(1)], MED) == []            # + 90 GB: under the floor
    assert an.night_hits(_nights([20.0] * 12 + [130]), "REST", [_d(1)], MED)[0]["level"] == "warn"
    assert an.night_hits(_nights([20.0] * 9 + [200]), "REST", [_d(1)], MED) == []             # 9 nights: no habit yet
    assert an.night_hits(_nights([100.0] * 4 + [2000]), "FULL", [_d(1)], MED)[0]["level"] == "warn"


def test_monthly_large_job_is_a_habit():
    vals = [20.0] * 120
    for i in range(29, 120, 30):
        vals[i] = 400.0
    assert an.night_hits(_nights(vals), "REST", [_d(1)], MED) == []


def test_no_measured_day_gives_no_hit():
    assert an.growth_hits({}, {}, {}, an._days_back(TODAY, 4), MED) == []


def test_incremental_after_failed_nights_is_spread():
    ran = {_d(i) for i in range(5, 20)} | {_d(1)}
    nights = an.per_night({**{d: 40.0 for d in ran}, _d(1): 200.0}, ran, full=False)
    assert nights[_d(1)] == (50.0, 4) and nights[_d(6)] == (40.0, 1)
    assert an.per_night({_d(1): 200.0}, ran, full=True) == {_d(1): (200.0, 1)}


# ---------------------------------------------------------------- DB
def _roll(db, kind, entity, d, used, cap):
    """Value at the start of day d, as the hourly bucket just before it."""
    for m, v in (("usedGB", used), ("capacityGB", cap)):
        db.add(MetricRollup(kind=kind, entity=entity, metric=m, period="hour", start=an.day_start(d) - dt.timedelta(hours=1), count=1, sum=v,
                            min=v, max=v, last=v))


def _volume(db, growths, kind="datastore", entity="vc1:ds-1", cap=10000.0):
    used = _used(growths)
    for d, v in used.items():
        if d <= TODAY - DAY:
            _roll(db, kind, entity, d, v, cap)
        else:                                       # today's start and now: raw points only
            at = NOW - dt.timedelta(minutes=5) if d > TODAY else an.day_start(d) - dt.timedelta(minutes=5)
            metrics.record(db, kind, [(entity, "usedGB", v), (entity, "capacityGB", cap)], at)


def _datastore(db, growths, **kw):
    db.add(DatastoreState(vcenter_key="vc1", ds_key="ds-1", name="DS-PROD-01", capacity_gb=10000, free_gb=5000))
    _volume(db, growths, **kw)


def _run(db, at, vms):
    r = SnapshotRun(vcenter_key="vc1", source="live", status="ok", started_at=at, finished_at=at)
    db.add(r)
    db.flush()
    for name, ds, gb in vms:
        db.add(VmSnapshot(run_id=r.id, vcenter_key="vc1", vm=name, instance_uuid=f"u-{name}", datastore=ds, disk_used_gb=gb,
                          ip_address="10.0.0.9", captured_at=at))


def test_datastore_item_with_vm_evidence(db):  # noqa: F811
    _datastore(db, [10] * 29 + [2000, 10])
    _run(db, an.day_start(_d(1)) - dt.timedelta(hours=2), [("sql-01", "DS-PROD-01", 100), ("web-01", "DS-PROD-01", 50), ("app-01", "DS-X", 300)])
    _run(db, NOW - dt.timedelta(minutes=10), [("sql-01", "DS-PROD-01", 1500), ("web-01", "DS-PROD-01", 50), ("app-01", "DS-PROD-01", 310),
                                              ("new-01", "DS-PROD-01", 200), ("far-01", "DS-X", 900)])
    db.commit()
    (i,) = an.scan(db, "medium", NOW)
    assert i["title"] == "Datastore DS-PROD-01 tăng bất thường 2.000 GB trong ngày CN 20→21/12" and i["level"] == "warn"
    assert i["alertKey"] == "anom|datastore|vc1|ds-1|2026-12-20" and i["key"] == i["alertKey"] + "|warn"
    assert (i["page"], i["query"]) == ("infra-ds", "ds=vc1%7Cds-1") and i["feature"] is None
    assert [e["title"] for e in i["events"]] == ["sql-01: +1.400 GB (tăng)", "app-01: +310 GB (chuyển từ DS-X)", "new-01: +200 GB (VM mới)"]
    assert all(e["entity"]["type"] == "vm" for e in i["events"])                # the Inbox adds the IP (rule 9)


def test_growth_across_midnight_is_one_day(db):  # noqa: F811
    """22:00 → 02:00 VN: both halves belong to the operating day that began at 12:00."""
    _datastore(db, [10] * 30 + [10])
    for at, add in ((dt.datetime(2026, 12, 21, 15, 0), 800), (dt.datetime(2026, 12, 21, 19, 0), 1600)):
        metrics.record(db, "datastore", [("vc1:ds-1", "usedGB", 1300 + add), ("vc1:ds-1", "capacityGB", 10000)], at)
    metrics.record(db, "datastore", [("vc1:ds-1", "usedGB", 2900), ("vc1:ds-1", "capacityGB", 10000)], NOW)
    db.commit()
    (i,) = an.scan(db, "medium", NOW)
    assert "1.600 GB trong ngày T2 21→22/12" in i["title"]


def test_cleaned_datastore_and_deleted_datastore_leave(db):  # noqa: F811
    _datastore(db, [10] * 29 + [2000, -1500])
    db.commit()
    assert an.scan(db, "medium", NOW) == []
    db.query(MetricPoint).delete(), db.query(MetricRollup).delete()
    _volume(db, [10] * 29 + [2000, 10])
    db.commit()
    assert len(an.scan(db, "medium", NOW)) == 1
    db.query(DatastoreState).delete()
    db.commit()
    assert an.scan(db, "medium", NOW) == []


def test_array_item(db):  # noqa: F811
    db.add(StorageArrayState(source_key="pure1", vendor="pure", name="PURE-A"))
    _volume(db, [100] * 30 + [3000], kind="array", entity="pure1", cap=100000.0)
    db.commit()
    (i,) = an.scan(db, "medium", NOW)
    assert i["title"].startswith("Mảng PURE-A tăng bất thường 3.000 GB") and i["query"] == "array=pure1"


_job = iter(range(1, 10 ** 6))


def _backup(db, d, gb, sched="Differential Incremental Backup", status=0, client="srv-01", hour=15, parent=None, category="backup"):
    jid = next(_job)
    db.add(BackupJob(nbu_key="nbu1", job_id=jid, parent_job_id=parent, category=category, schedule_type=sched, client_name=client,
                     client_key=client, status=status, start_time=dt.datetime.combine(d, dt.time(hour)), kbytes=gb * 1024 ** 2))
    return jid


def test_backup_reads_leaf_successful_backup_jobs_only(db):  # noqa: F811
    for i in range(2, 16):
        parent = _backup(db, _d(i), 20)
        _backup(db, _d(i), 12, parent=parent), _backup(db, _d(i), 8, parent=parent, status=1)      # 20 GB, not 40
    parent = _backup(db, _d(1), 500, status=191)                    # failed parent, its children count
    _backup(db, _d(1), 150, parent=parent)
    _backup(db, _d(1), 60, hour=20)                                 # 03:00 VN next day: same night
    _backup(db, _d(1), 900, status=6), _backup(db, _d(1), 900, category="restore")
    _backup(db, _d(1), 700, sched="Full Backup")                    # another kind, no habit yet
    db.commit()
    (i,) = an.scan(db, "medium", NOW)
    assert i["title"] == "Backup srv-01: bản Incremental đêm CN 20→21/12 210 GB, gấp 10,5 lần thường lệ"
    assert i["level"] == "bad" and "mã hoá hàng loạt" in i["detail"] and i["feature"] == "backup"


def test_backup_after_a_weekend_shows_the_real_size_and_empty_nights_count(db):  # noqa: F811
    for i in range(4, 18):
        _backup(db, _d(i), 0 if i % 2 else 10)                      # 0 KB is a night that ran
    _backup(db, _d(1), 600)
    db.commit()
    (i,) = an.scan(db, "medium", NOW)
    assert i["title"] == "Backup srv-01: bản Incremental đêm CN 20→21/12 600 GB cho 3 đêm, gấp 40,0 lần thường lệ" and i["level"] == "bad"
    assert {f["label"]: f["value"] for f in i["facts"]}["Tính mỗi đêm"] == "200 GB"


# ---------------------------------------------------------------- scan state, Inbox, API
@pytest.fixture()
def app_db():
    Base.metadata.create_all(bind=engine)
    s = SessionLocal()

    def wipe():
        s.rollback()
        for m in (MetricPoint, MetricRollup, DatastoreState):
            s.query(m).delete()
        s.query(AppSetting).filter(AppSetting.key == an.SETTING).delete()
        s.query(CacheEntry).delete()
        s.commit()
    wipe()
    yield s
    wipe()
    s.close()


def test_off_by_default_then_hourly(app_db):
    _datastore(app_db, [10] * 29 + [2000, 10])
    app_db.commit()
    assert an.maybe_scan(now=NOW) is None and an.items(app_db, NOW) == []
    an.save(app_db, "medium")
    app_db.commit()
    with pytest.raises(RuntimeError):                                # on, not scanned yet: unknown
        an.items(app_db, NOW)
    assert an.maybe_scan(now=NOW) == {"items": 1, "bad": 0}
    assert an.maybe_scan(now=NOW + dt.timedelta(minutes=30)) is None
    app_db.expire_all()
    assert len(an.items(app_db, NOW)) == 1
    with pytest.raises(RuntimeError):                                # unknown, never "Đã hết"
        an.items(app_db, NOW + dt.timedelta(hours=7))
    an.save(app_db, "low")                                           # result of another sensitivity: unknown, scanned at once
    app_db.commit()
    with pytest.raises(RuntimeError):
        an.items(app_db, NOW)
    assert an.maybe_scan(now=NOW) == {"items": 1, "bad": 0}
    app_db.expire_all()
    assert len(an.items(app_db, NOW)) == 1


def test_rule_is_off_and_not_an_incident():
    from app.events.service import SOURCES
    assert alert_rules.SOURCES["anomaly"][1:] == (False, "bad") and "anomaly" in inbox.SOURCE_LABELS and "anomaly" not in SOURCES
    with pytest.raises(ValueError):
        an.save(None, "max")


def test_preview_counts(app_db):
    _datastore(app_db, [10] * 25 + [400] + [10] * 4 + [2000, 10])       # 400 GB: ≥ 3 % only at "high"
    app_db.commit()
    p = an.preview(app_db, NOW)
    assert {k: v["total"] for k, v in p["counts"].items()} == {"low": 1, "medium": 1, "high": 2}
    assert (p["objects"], p["ready"]) == (1, 1)
    assert p["examples"] == [{"kind": "Datastore", "name": "DS-PROD-01", "day": "CN 20→21/12", "level": "warn", "gb": 2000.0, "usualGb": 10.0}]
    app_db.query(DatastoreState).delete()
    app_db.commit()
    assert an.preview(app_db, NOW + dt.timedelta(hours=5)) == p         # kept 6 hours
    assert an.preview(app_db, NOW + dt.timedelta(hours=7))["objects"] == 0


def test_settings_api(app_db):
    from app.main import app
    with TestClient(app) as c:                                       # start-up creates the admin of an empty database
        app_db.query(User).filter(User.username == "anom-viewer").delete()
        app_db.add(User(username="anom-viewer", password_hash=hash_password("Viewer12345!"), email="anom@example.com"))
        app_db.commit()
        assert c.post("/api/auth/login", json={"username": "anom-viewer", "password": "Viewer12345!"}).status_code == 200
        assert c.get("/api/settings/anomaly").status_code == 403
        assert c.put("/api/settings/anomaly", json={"sensitivity": "high"}).status_code == 403
        c.post("/api/auth/logout")
        assert c.post("/api/auth/login", json={"username": "admin", "password": "Admin12345!"}).status_code == 200
        r = c.get("/api/settings/anomaly").json()
        assert r["sensitivity"] == "off" and r["scannedAt"] is None and r["preview"]["days"] == 14
        assert c.put("/api/settings/anomaly", json={"sensitivity": "max"}).status_code == 400
        r = c.put("/api/settings/anomaly", json={"sensitivity": "medium"}).json()
        assert r["sensitivity"] == "medium" and r["scannedAt"]
        r = c.put("/api/settings/anomaly", json={"sensitivity": "off"}).json()
        assert r["scannedAt"] is None and r["active"] == 0
    log = app_db.query(AuditLog).filter(AuditLog.action == "settings.anomaly").order_by(AuditLog.id.desc()).first()
    assert json.loads(log.detail) == {"before": "medium", "after": "off"}
    app_db.query(User).filter(User.username == "anom-viewer").delete()
    app_db.commit()
