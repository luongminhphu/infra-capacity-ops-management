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
    assert len(t["lines"]) == 22 and t["lines"][0] == "08:03:00 ERROR line 3" and t["lines"][-1].endswith("line 29")
    assert sum(len(x.encode()) + 1 for x in t["lines"]) <= client.TRY_LOG_MAX_BYTES


def test_try_log_truncates_message_and_total_size():
    big = [{"timestamp": "2026-12-09T01:00:00.000Z", "severity": "ERROR", "message": "x" * 2000} for _ in range(30)]
    t = client.parse_try_log({"tryLog": big[:1]})
    assert len(t["lines"][0]) == len("08:00:00 ERROR ") + 500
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
    got = collector.pick_try_log_jobs(jobs, set())
    assert [(j["status"], j["storageUnit"]) for j in got] == [(129, "stu-a"), (58, "stu-b")]
    assert got[0]["jobId"] == 700 and got[1]["jobId"] == 102
    # 700 already has a log: the whole (129, stu-a) cluster is skipped, not just that job
    got = collector.pick_try_log_jobs(jobs, {700})
    assert [(j["status"], j["storageUnit"]) for j in got] == [(58, "stu-b")]
    assert [j["jobId"] for j in collector.pick_try_log_jobs(jobs, set(), since=T0 + dt.timedelta(minutes=3))] == [700]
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
        assert all(v["state"] == "UP" for s in db.query(BackupStorageSnapshot).filter(BackupStorageSnapshot.run_id == snap.run_id)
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


def test_try_log_cut_drops_info_first_then_lowest_severity():
    log = [{"timestamp": "2026-12-09T01:00:00.000Z", "severity": "ERROR", "message": "root cause " + "e" * 100}]
    log += [{"timestamp": "2026-12-09T01:01:00.000Z", "severity": "WARNING", "message": "w" * 100} for _ in range(300)]
    log += [{"timestamp": "2026-12-09T01:02:00.000Z", "severity": "INFO", "message": "i" * 100} for _ in range(20)]
    t = client.parse_try_log({"tryLog": log})
    assert t["lines"][0] == "…" and any("root cause" in x for x in t["lines"]) and not any(" INFO " in x for x in t["lines"])
    assert sum(len(x.encode()) + 1 for x in t["lines"]) <= client.TRY_LOG_MAX_BYTES


def _old_trim(lines, cap):
    """The former O(n^2) trim (reference): drop the lowest severity, then oldest, one line at a time."""
    lines, size, cut = list(lines), sum(len(x[1].encode()) + 1 for x in lines), False
    while lines and size > cap:
        size -= len(lines.pop(min(range(len(lines)), key=lambda k: (lines[k][0], k)))[1].encode()) + 1
        cut = True
    return ["…"] * cut + [x[1] for x in lines]


def test_try_log_trim_matches_the_old_algorithm_and_is_fast_on_2000_lines(monkeypatch):
    import time
    sev = ["INFO", "WARNING", "ERROR", "WARNING", "CRITICAL", "INFO"]
    log = [{"timestamp": f"2026-12-09T01:{i // 60:02d}:{i % 60:02d}.000Z", "severity": sev[i % 6], "message": f"m{i} " + "x" * (30 + i % 40)} for i in range(60)]
    monkeypatch.setattr(client, "TRY_LOG_MAX_BYTES", 900)
    got = client.parse_try_log({"tryLog": log, "tryNumber": 1})["lines"]
    monkeypatch.setattr(client, "TRY_LOG_MAX_BYTES", 10 ** 9)
    full = client.parse_try_log({"tryLog": log, "tryNumber": 1})["lines"]
    ranks = [client._SEVERITY_RANK.get(sev[i % 6], 0) for i in range(60)]
    kept = [i for i in range(60) if ranks[i] >= 1 or i >= 60 - client.TRY_LOG_TAIL]
    assert got == _old_trim(list(zip([ranks[i] for i in kept], full)), 900)
    monkeypatch.setattr(client, "TRY_LOG_MAX_BYTES", 8192)
    big = [{"timestamp": "2026-12-09T01:00:00.000Z", "severity": "WARNING", "message": f"w{i} " + "y" * 50} for i in range(2500)]
    t0 = time.monotonic()
    out = client.parse_try_log({"tryLog": big})["lines"]
    assert time.monotonic() - t0 < 1.0 and out[0] == "…" and out[-1].endswith("w2499 " + "y" * 50) and sum(len(x.encode()) + 1 for x in out) <= 8192


def test_try_no_falls_back_to_position():
    tries = [{"attributes": {"tryStatusCode": 1}}, {"attributes": {"tryNumber": 0}}]
    assert [client.parse_try_log(x, n)["tryNo"] for n, x in enumerate(tries)] == [1, 2]


def test_fetch_try_logs_envelope(monkeypatch):
    c = client.NetBackupClient(_cfg())
    for res, expect in (({"data": {"attributes": {"tryNumber": 3}}}, [3]), ({"data": []}, [])):
        monkeypatch.setattr(c, "get", lambda path, res=res: res)
        assert [t["tryNo"] for t in c.fetch_try_logs(5)] == expect
    for res in ({}, {"data": "oops"}):
        monkeypatch.setattr(c, "get", lambda path, res=res: res)
        try:
            c.fetch_try_logs(5)
            raise AssertionError("expected NetBackupError")
        except client.NetBackupError:
            pass


def test_demo_sync_twice_does_not_add_try_logs():
    ensure_schema()
    db = SessionLocal()
    try:
        db.query(BackupTryLog).delete()
        db.commit()
        now = dt.datetime.utcnow()
        collector.sync_netbackup(db, _cfg(), now=now)
        first = db.query(BackupTryLog).count()
        assert first > 0
        collector.sync_netbackup(db, _cfg(), now=now)
        assert db.query(BackupTryLog).count() == first
    finally:
        db.close()


def test_lone_404_skips_that_job_only(monkeypatch):
    real, calls = demo_generator.try_logs_payload, []

    def flaky(cfg, job):
        calls.append(job["jobId"])
        if len(calls) == 1:
            raise client.NetBackupError("404", status=404)
        return real(cfg, job)

    ensure_schema()
    monkeypatch.setattr(demo_generator, "try_logs_payload", flaky)
    db = SessionLocal()
    try:
        db.query(BackupTryLog).delete()
        db.commit()
        run = collector.sync_netbackup(db, _cfg())
        db.refresh(run)
        assert collector.TRY_LOG_DENIED not in (run.error_message or "")
        assert len(calls) > 1 and db.query(BackupTryLog).count() > 0
        assert calls[0] not in {r.job_id for r in db.query(BackupTryLog).all()}
    finally:
        db.close()


def test_missing_try_number_stores_both_tries(monkeypatch):
    real = demo_generator.try_logs_payload

    def two(cfg, job):
        t = real(cfg, job)[0]
        t["attributes"].pop("tryNumber")
        return [t, t]

    ensure_schema()
    monkeypatch.setattr(demo_generator, "try_logs_payload", two)
    db = SessionLocal()
    try:
        db.query(BackupTryLog).delete()
        db.commit()
        collector.sync_netbackup(db, _cfg())
        by_job = {}
        for r in db.query(BackupTryLog).all():
            by_job.setdefault(r.job_id, []).append(r.try_no)
        assert by_job and all(sorted(v) == [1, 2] for v in by_job.values())
    finally:
        db.close()
