"""N0a-1: pool volumes, try-log parser / picker, background try-log collection."""
import datetime as dt
import json

from app.backup import client, collector, demo_generator
from app.config import get_settings
from app.database import SessionLocal, ensure_schema
from app.models import BackupStorageSnapshot, BackupSyncRun, BackupTryLog

T0 = dt.datetime(2026, 12, 9, 10, 0, 0)


def test_try_log_keeps_warnings_and_tail_within_8kb():
    log = [{"timestamp": f"2026-12-09T01:{i:02d}:00.000Z", "severity": "ERROR" if i in (3, 4) else "INFO", "message": f"line {i}"}
           for i in range(30)]
    t = client.parse_try_log({"attributes": {"tryNumber": 2, "tryStatusCode": 129, "tryDestinationStorageUnit": "stu-a",
                                             "trySourceStorageUnit": "src", "tryLog": log}})
    assert t["tryNo"] == 2 and t["status"] == 129 and t["storageUnit"] == "stu-a"
    assert len(t["lines"]) == 22 and t["lines"][0] == "01:03:00 ERROR line 3" and t["lines"][-1].endswith("line 29")
    assert sum(len(x.encode()) + 1 for x in t["lines"]) <= client.TRY_LOG_MAX_BYTES


def test_try_log_truncates_message_and_total_size():
    big = [{"timestamp": "2026-12-09T01:00:00.000Z", "severity": "ERROR", "message": "x" * 2000} for _ in range(30)]
    t = client.parse_try_log({"tryLog": big[:1]})
    assert len(t["lines"][0]) == len("01:00:00 ERROR ") + 500
    t = client.parse_try_log({"tryLog": big})
    assert t["lines"][0] == "…" and sum(len(x.encode()) + 1 for x in t["lines"]) <= client.TRY_LOG_MAX_BYTES
    assert client.parse_try_log({"tryNumber": 1})["lines"] == []
    assert client.parse_try_log({"attributes": {"trySourceStorageUnit": "s"}})["storageUnit"] == "s"


def _j(jid, status, stu, mins, parent=None, cat="backup"):
    return {"nbuKey": "n", "jobId": jid, "parentJobId": parent, "status": status, "category": cat, "storageUnit": stu,
            "endTime": T0 + dt.timedelta(minutes=mins)}


def test_pick_one_job_per_cluster_biggest_first():
    jobs = [_j(i, 129, "stu-a", i) for i in range(1, 41)] + [_j(100 + i, 58, "stu-b", i) for i in range(3)]
    jobs += [_j(500, 129, "stu-a", 999), _j(501, 129, "stu-a", 5, parent=500)]      # 500 is a parent: not picked
    jobs += [_j(600, 0, "stu-a", 1), _j(601, 1, "stu-a", 1), _j(602, 129, "stu-a", 1, cat="copy")]
    jobs += [_j(700, 129, "stu-a", 998)]                                              # newest 129, already logged
    got = collector.pick_try_log_jobs(jobs, {700})
    assert [(j["status"], j["storageUnit"]) for j in got] == [(129, "stu-a"), (58, "stu-b")]
    assert got[0]["jobId"] == 40 and got[1]["jobId"] == 102
    assert len(collector.pick_try_log_jobs(jobs, set(), limit=1)) == 1


def test_parse_disk_pool_volumes_never_carry_cloud_attributes():
    item = {"id": "p", "attributes": {"name": "p", "usableSizeBytes": 10, "diskVolumes": [
        {"name": "v1", "state": "UP", "rawSizeBytes": 10, "freeSizeBytes": 4,
         "cloudAttributes": {"proxyServerDetails": {"proxyCredentials": {"password": "SECRET"}}}}] + [{"name": f"x{i}"} for i in range(80)]}}
    p = client.parse_disk_pool(item)
    assert p["volumes"][0] == {"name": "v1", "state": "UP", "totalBytes": 10.0, "freeBytes": 4.0} and len(p["volumes"]) == 64
    assert "SECRET" not in json.dumps(p) and "cloud" not in json.dumps(p).lower()


def test_response_over_cap_is_refused(monkeypatch):
    class _R:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n=-1):
            return b"x" * n

    monkeypatch.setattr(client.urllib.request, "urlopen", lambda *a, **k: _R())
    monkeypatch.setattr(client, "MAX_RESPONSE_BYTES", 10)
    c = client.NetBackupClient(next(x for x in get_settings().netbackups() if x.key == "nbu-test"))
    try:
        c.get("/admin/jobs")
        raise AssertionError("expected NetBackupError")
    except client.NetBackupError as e:
        assert "vượt giới hạn" in str(e) and "xxx" not in str(e)


def _cfg():
    return next(x for x in get_settings().netbackups() if x.key == "nbu-test")


def test_demo_sync_stores_try_logs_and_volumes_once():
    ensure_schema()
    db = SessionLocal()
    try:
        db.query(BackupTryLog).delete()
        db.commit()
        collector.sync_netbackup(db, _cfg())
        rows = db.query(BackupTryLog).all()
        assert rows and len(rows) <= collector.TRY_LOG_JOBS
        assert any("Disk storage unit is full" in (r.lines or "") or "can't connect" in (r.lines or "") for r in rows)
        snap = db.query(BackupStorageSnapshot).order_by(BackupStorageSnapshot.id.desc()).first()
        vols = json.loads(snap.volumes_json)
        assert vols and {"name", "state", "totalBytes", "freeBytes"} == set(vols[0])
        assert any(v["state"] == "DOWN" for s in db.query(BackupStorageSnapshot).filter(BackupStorageSnapshot.run_id == snap.run_id)
                   for v in json.loads(s.volumes_json))
        keys = [(r.job_id, r.try_no) for r in rows]
        assert len(keys) == len(set(keys))
        collector.sync_netbackup(db, _cfg())
        keys = [(r.job_id, r.try_no) for r in db.query(BackupTryLog).all()]
        assert len(keys) == len(set(keys))
    finally:
        db.close()


def test_try_log_403_warns_without_failing_sync(monkeypatch):
    def denied(cfg, job):
        raise client.NetBackupError("403", status=403)

    ensure_schema()
    monkeypatch.setattr(demo_generator, "try_logs_payload", denied)
    db = SessionLocal()
    try:
        db.query(BackupTryLog).delete()
        db.commit()
        run = collector.sync_netbackup(db, _cfg())
        db.refresh(run)
        assert run.status == "ok" and collector.TRY_LOG_DENIED in (run.error_message or "")
        assert db.query(BackupTryLog).count() == 0
        assert db.query(BackupSyncRun).filter(BackupSyncRun.status == "error").count() == 0
    finally:
        db.close()
