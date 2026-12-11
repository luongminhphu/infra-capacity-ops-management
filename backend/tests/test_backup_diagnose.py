"""N0a-2: failure clusters of one Vietnam day, evidence with measuring time and confidence, the DB reader."""
import datetime as dt

from app.backup import diagnose, service
from app.database import SessionLocal, ensure_schema
from app.models import BackupJob, BackupStorageSnapshot, BackupSyncRun, BackupTryLog
from app.outage.models import OutageStorageUnit
from app.timeutil import to_iso_utc, vn_to_utc

DAY = dt.date(2026, 12, 9)


def vn(h, m=0, day=DAY):
    return vn_to_utc(day, h, m)


def job(jid, status, end, stu="stu-a", client=None, parent=None, sched="Full", media="ms1"):
    return {"nbuKey": "n", "jobId": jid, "parentJobId": parent, "category": "backup", "status": status, "endTime": end,
            "clientName": client or f"c{jid}", "clientKey": client or f"c{jid}", "policyName": "P", "scheduleName": sched,
            "storageUnit": stu, "mediaServer": media}


def pool(name, pct, at, state="UP", vols=None, hwm=95.0):
    return {"nbuKey": "n", "name": name, "capturedAt": at, "usedBytes": pct, "totalBytes": 100.0, "highWaterPct": hwm, "state": state,
            "volumes": vols or []}


def run(jobs, pools=(), unit_pool=None, try_logs=None):
    return diagnose.diagnose(jobs, DAY, pool_history=list(pools), unit_pool=unit_pool or {("n", "stu-a"): "dp-a"}, try_logs=try_logs or {})


def full_pool_jobs(stu="stu-a"):
    return [job(i, 129, vn(1) + dt.timedelta(minutes=i * 1.5), stu=stu) for i in range(1, 41)]


def test_full_pool_at_the_time_is_matched_and_names_the_pool():
    out = run(full_pool_jobs(), [pool("dp-a", 97, vn(1, 30))])
    assert len(out["diagnoses"]) == 1 and out["totals"] == {"leafJobs": 40, "failed": 40, "failedClients": 40}
    d = out["diagnoses"][0]
    assert d["level"] == "crit" and d["confidence"] == "matched" and "dp-a" in d["cause"] and d["jobs"] == 40
    ev = next(e for e in d["evidence"] if e["kind"] == "pool")
    assert ev["measuredAt"] == to_iso_utc(vn(1, 30)) and ev["confidence"] == "matched" and "97%" in ev["text"]
    assert d["codes"][0] == {"code": 129, "desc": "Disk storage unit đã đầy", "jobs": 40} and len(d["sampleJobs"]) == 40
    assert [t["at"] for t in d["timeline"]] == sorted(t["at"] for t in d["timeline"]) and "dp-a" in out["headline"]


def test_other_pool_full_is_not_blamed_for_jobs_on_another_unit():
    unit_pool = {("n", "stu-a"): "dp-a", ("n", "stu-b"): "dp-b"}
    out = run(full_pool_jobs("stu-b"), [pool("dp-a", 97, vn(1, 30)), pool("dp-b", 40, vn(1, 30))], unit_pool)
    d = out["diagnoses"][0]
    assert "dp-a" not in d["cause"] and d["confidence"] == "code_only" and d["scope"] == "stu-b"
    assert not any("dp-a" in e["text"] for e in d["evidence"])


def test_scattered_failures_stay_below_the_baseline():
    base = [job(1000 + k * 100 + i, 58, vn(3, 0, DAY - dt.timedelta(days=k + 1)) + dt.timedelta(hours=i * 3), stu=None, client=f"x{i}")
            for k in range(14) for i in range(3)]
    today = [job(i, 58, vn(4 + i * 3), stu=None) for i in range(3)]
    out = run(base + today)
    assert out["diagnoses"] == [] and out["scattered"]["jobs"] == 3 and out["scattered"]["byGroup"][0]["group"] == "client"
    assert out["scattered"]["sampleJobs"][0]["client"] and "rải rác" in out["headline"]


def test_retry_chain_with_a_good_last_try_is_no_failure():
    jobs = [job(1, None, vn(1), client="app"), job(2, 129, vn(1, 10), parent=1, client="app"), job(3, 129, vn(1, 20), parent=1, client="app"),
            job(4, 0, vn(1, 30), parent=1, client="app")]
    jobs[0]["status"] = 129
    out = run(jobs)
    assert out["totals"] == {"leafJobs": 1, "failed": 0, "failedClients": 0}
    assert out["diagnoses"] == [] and out["scattered"]["jobs"] == 0


def test_partial_status_is_not_a_failure():
    assert run([job(i, 1, vn(2)) for i in range(10)])["totals"]["failed"] == 0


def test_diagnosis_id_is_stable():
    a = run(full_pool_jobs(), [pool("dp-a", 97, vn(1, 30))])["diagnoses"][0]["id"]
    assert a == run(list(reversed(full_pool_jobs())), [pool("dp-a", 97, vn(1, 30))])["diagnoses"][0]["id"] and a.startswith("BKD-")
    other = diagnose.diagnose(full_pool_jobs(), DAY + dt.timedelta(days=1), pool_history=[], unit_pool={}, try_logs={})
    assert other["totals"]["failed"] == 0


def test_stale_snapshot_is_current_only_and_not_matched():
    out = run(full_pool_jobs(), [pool("dp-a", 97, vn(8, 0))])
    d = out["diagnoses"][0]
    ev = next(e for e in d["evidence"] if e["kind"] == "pool")
    assert ev["confidence"] == "current_only" and "không chắc lúc lỗi" in ev["text"] and d["confidence"] == "code_only"
    assert "dp-a" not in d["cause"]


def test_trylog_with_the_same_status_matches_without_a_pool():
    jobs = [job(i, 58, vn(2, i), stu=None, media="ms2") for i in range(1, 7)]
    tl = {("n", 6): {"status": 58, "endedAt": vn(2, 6), "lines": ["01:00 INFO ok"] + [f"02:0{i} ERROR cannot connect {i}" for i in range(5)]}}
    d = run(jobs, try_logs=tl)["diagnoses"][0]
    assert d["confidence"] == "matched" and d["scope"] == "ms2" and d["level"] == "warn"
    assert next(e for e in d["evidence"] if e["kind"] == "trylog")["text"].count("\n") == 4
    tl[("n", 6)]["status"] = 25
    assert run(jobs, try_logs=tl)["diagnoses"][0]["confidence"] == "code_only"


def test_volume_down_explains_code_2074():
    jobs = [job(i, 2074, vn(1, i)) for i in range(1, 8)]
    d = run(jobs, [pool("dp-a", 10, vn(1, 5), vols=[{"name": "vol1", "state": "DOWN"}])])["diagnoses"][0]
    assert d["cause"] == "Disk volume vol1 DOWN" and d["confidence"] == "matched"


def test_job_ending_2330_utc_belongs_to_the_next_vn_day():
    j = job(1, 129, dt.datetime(2026, 12, 8, 23, 30))
    assert run([j])["totals"]["failed"] == 1
    assert diagnose.diagnose([j], DAY - dt.timedelta(days=1), pool_history=[], unit_pool={}, try_logs={})["totals"]["leafJobs"] == 0


def test_burst_of_three_clients_in_two_hours_is_a_diagnosis():
    jobs = [job(i, 58, vn(2, i * 10), stu=None, media="ms3") for i in range(3)]
    assert len(run(jobs)["diagnoses"]) == 1
    spread = [job(i, 58, vn(2 + i * 3), stu=None, media="ms3") for i in range(3)]
    assert run(spread)["diagnoses"] == []


def test_diagnose_report_reads_the_database_and_attaches_ip():
    ensure_schema()
    db = SessionLocal()
    try:
        for m in (BackupTryLog, BackupJob, BackupStorageSnapshot, BackupSyncRun, OutageStorageUnit):
            db.query(m).filter(m.nbu_key == "dgtest").delete()
        r = BackupSyncRun(nbu_key="dgtest", status="ok", started_at=vn(1), pool_count=1)
        db.add(r)
        db.flush()
        db.add(BackupStorageSnapshot(run_id=r.id, nbu_key="dgtest", name="dp-a", total_bytes=100.0, used_bytes=97.0, high_water_pct=95.0,
                                     state="UP", volumes_json="[]", captured_at=vn(1, 30)))
        db.add(OutageStorageUnit(nbu_key="dgtest", name="stu-a", disk_pool="dp-a"))
        for i in range(1, 9):
            db.add(BackupJob(nbu_key="dgtest", job_id=i, category="backup", policy_name="P", schedule_name="Full", client_name=f"vm{i}",
                             client_key=f"vm{i}", status=129, start_time=vn(0, 50), end_time=vn(1, i), storage_unit="stu-a", media_server="ms1"))
        db.add(BackupTryLog(nbu_key="dgtest", job_id=8, try_no=1, status=129, ended_at=vn(1, 8), lines="old ERROR x"))
        db.add(BackupTryLog(nbu_key="dgtest", job_id=8, try_no=2, status=129, ended_at=vn(1, 8), lines="01:08:00 ERROR disk full"))
        db.commit()
        out = service.diagnose_report(db, ["dgtest"], DAY, now=vn(12))
        assert out["day"] == "2026-12-09" and out["generatedAt"] and len(out["diagnoses"]) == 1
        d = out["diagnoses"][0]
        assert d["confidence"] == "matched" and "dp-a" in d["cause"] and d["jobs"] == 8
        assert all("ip" in s for s in d["sampleJobs"]) and "disk full" in next(e for e in d["evidence"] if e["kind"] == "trylog")["text"]
        assert service.diagnose_report(db, ["dgtest"], None, now=vn(12))["day"] == "2026-12-09"
    finally:
        for m in (BackupTryLog, BackupJob, BackupStorageSnapshot, BackupSyncRun, OutageStorageUnit):
            db.query(m).filter(m.nbu_key == "dgtest").delete()
        db.commit()
        db.close()


def test_history_covers_15_days_with_per_day_counts():
    d3 = DAY - dt.timedelta(days=3)
    jobs = [job(i, 58, vn(2 + i, 0, d3), client=f"h{i}") for i in range(1, 5)] + [job(9, 0, vn(5, 0, d3), client="ok")] + full_pool_jobs()
    h = run(jobs)["history"]
    assert len(h) == 15 and h[-1]["day"] == DAY.isoformat() and h[0]["day"] == (DAY - dt.timedelta(days=14)).isoformat()
    assert h[-4]["failed"] == 4 and h[-4]["byGroup"] == {"client": 4} and h[-4]["leafJobs"] == 5 and h[-4]["failedClients"] == 4
    assert h[-1]["failed"] == 40 and h[-1]["byGroup"] == {"storage": 40} and h[0] == {**h[0], "leafJobs": 0, "byGroup": {}}
