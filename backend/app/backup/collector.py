"""Sync one NetBackup primary server into the database.

* Jobs are upserted by (server key, jobId). Each poll re-reads the window from
  the previous poll minus an overlap (and from the oldest job still running),
  so a job first seen ACTIVE gets its final status on a later poll.
* Policies and disk pools are stored as a snapshot of the run — enough to show
  current configuration and the storage-usage trend / days-to-full forecast.
* A failed poll is still recorded (status='error') so the UI shows the reason.
"""
import datetime as dt
import json
import logging
import time
from typing import Any, Dict, List, Optional

from sqlalchemy import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import data_access
from ..config import NetBackupConfig, Settings, get_settings
from ..models import BackupJob, BackupPolicySnapshot, BackupStorageSnapshot, BackupSyncRun, BackupTryLog, NbuHostService
from . import analysis
from . import client as nbu_client
from . import status_codes as nbu_status
from . import demo_generator

logger = logging.getLogger("vco.netbackup")

OVERLAP = dt.timedelta(hours=48)
MAX_RUNNING_LOOKBACK = dt.timedelta(days=7)
DEEP_LOOKBACK = dt.timedelta(days=7)      # manual "Đồng bộ ngay": re-read a week to fill jobs an earlier sync missed
POLICY_SNAPSHOT_KEEP = dt.timedelta(days=14)
TRY_LOG_KEEP = dt.timedelta(days=14)
TRY_LOG_WINDOW = dt.timedelta(hours=24)
TRY_LOG_JOBS = 15                         # representative failed jobs read per sync
TRY_LOG_BUDGET = 120.0                    # seconds for the whole try-log step (the source lock is held meanwhile)
NBU_HOST_KEEP = dt.timedelta(days=7)         # a Flex host stays in nbu_host_service this long after it leaves the instance list
TRY_LOG_DENIED = "Không đọc được try-log (thiếu quyền VIEW job / bản NetBackup không hỗ trợ)"


def _since(db: Session, cfg: NetBackupConfig, settings: Settings, now: dt.datetime, deep: bool = False) -> dt.datetime:
    last = (db.query(BackupSyncRun).filter(BackupSyncRun.nbu_key == cfg.key, BackupSyncRun.status == "ok",
                                           BackupSyncRun.jobs_fetched.isnot(None), BackupSyncRun.finished_at.isnot(None))
            .order_by(BackupSyncRun.started_at.desc()).first())
    if not last or not db.query(BackupJob.id).filter(BackupJob.nbu_key == cfg.key).first():
        return now - dt.timedelta(days=max(1, settings.backup_initial_days))
    since = min(last.started_at - OVERLAP, now - DEEP_LOOKBACK) if deep else last.started_at - OVERLAP
    oldest_running = (db.query(BackupJob.start_time).filter(BackupJob.nbu_key == cfg.key, BackupJob.status.is_(None),
                                                            BackupJob.start_time >= now - MAX_RUNNING_LOOKBACK)
                      .order_by(BackupJob.start_time.asc()).first())
    if oldest_running and oldest_running[0] and oldest_running[0] < since:
        since = oldest_running[0] - dt.timedelta(minutes=5)
    return since


def _known_vm_names(db: Session, settings: Optional[Settings]) -> List[str]:
    _, vms, _ = data_access.get_latest_combined(db, include_import=True)
    names = [v["vm"] for v in vms if v.get("vm")]
    if names or settings is None:
        return names
    # The first poll syncs NetBackup beside vCenter, before any inventory is stored: read the demo vCenters directly
    # (deterministic), or the demo clients get made-up names that match no VM and coverage reads 0 %.
    from ..vcenter import demo_generator as vc_demo
    return [v["vm"] for c in settings.vcenters() if c.demo for v in vc_demo.collect_inventory(c)[1] if v.get("vm")]


def _job_columns(j: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "parent_job_id": j.get("parentJobId"), "job_type": j.get("jobType"), "category": j.get("category") or "other",
        "policy_name": j.get("policyName"), "policy_type": j.get("policyType"), "schedule_name": j.get("scheduleName"),
        "schedule_type": j.get("scheduleType"), "client_name": j.get("clientName"),
        "client_key": nbu_client.client_key(j.get("clientName")), "state": j.get("state"), "status": j.get("status"),
        "start_time": j.get("startTime"), "end_time": j.get("endTime"), "elapsed_sec": j.get("elapsedSec"),
        "kbytes": j.get("kbytes"), "files": j.get("files"), "storage_unit": j.get("storageUnit"),
        "media_server": j.get("mediaServer"),
    }


def _upsert_jobs(db: Session, key: str, jobs: List[Dict[str, Any]]) -> int:
    """Insert new jobs in bulk; update existing ones only when something changed (the
    overlap window re-reads thousands of finished, unchanged jobs on every poll)."""
    if not jobs:
        return 0
    by_id = {j["jobId"]: _job_columns(j) for j in jobs}
    ids = list(by_id)
    existing: Dict[int, BackupJob] = {}
    for i in range(0, len(ids), 500):
        for row in db.query(BackupJob).filter(BackupJob.nbu_key == key, BackupJob.job_id.in_(ids[i:i + 500])).all():
            existing[row.job_id] = row
    now = dt.datetime.utcnow()
    new_rows = []
    for jid, cols in by_id.items():
        row = existing.get(jid)
        if row is None:
            new_rows.append({"nbu_key": key, "job_id": jid, "updated_at": now, **cols})
            continue
        changed = {k: v for k, v in cols.items() if getattr(row, k) != v}
        if changed:
            for k, v in changed.items():
                setattr(row, k, v)
            row.updated_at = now
    if new_rows:
        _insert_new_jobs(db, key, new_rows)
    return len(by_id)


def _insert_new_jobs(db: Session, key: str, new_rows: List[Dict[str, Any]]) -> None:
    """Bulk INSERT inside a savepoint. If another writer inserted some of these jobs meanwhile
    (uq_backup_job — normally prevented by the per-source lock, kept as a safety net), roll back
    only the savepoint and write the batch again as insert-or-update, so the sync goes on."""
    try:
        with db.begin_nested():
            db.execute(insert(BackupJob), new_rows)
        return
    except IntegrityError:
        logger.warning("NetBackup %s: %d new jobs collided with rows written by another sync; retrying as updates",
                       key, len(new_rows))
    ids = [r["job_id"] for r in new_rows]
    present: Dict[int, BackupJob] = {}
    for i in range(0, len(ids), 500):
        for row in db.query(BackupJob).filter(BackupJob.nbu_key == key, BackupJob.job_id.in_(ids[i:i + 500])).all():
            present[row.job_id] = row
    missing = []
    for r in new_rows:
        row = present.get(r["job_id"])
        if row is None:
            missing.append(r)
            continue
        for k, v in r.items():
            if k not in ("nbu_key", "job_id") and getattr(row, k) != v:
                setattr(row, k, v)
    for r in missing:                     # one savepoint per row: a second collision is just skipped
        try:
            with db.begin_nested():
                db.execute(insert(BackupJob), [r])
        except IntegrityError:
            logger.warning("NetBackup %s: job %s written concurrently; kept the other writer's row", key, r["job_id"])


def _store_snapshot(db: Session, run: BackupSyncRun, key: str, policies: List[Dict[str, Any]], pools: List[Dict[str, Any]],
                    at: dt.datetime) -> None:
    if policies:
        db.execute(insert(BackupPolicySnapshot), [{
            "run_id": run.id, "nbu_key": key, "name": p["name"], "policy_type": p.get("policyType"), "active": p.get("active"),
            "clients_json": json.dumps(p.get("clients") or []), "schedules_json": json.dumps(p.get("schedules") or []),
            "storage": p.get("storage"), "selection": p.get("selection"), "captured_at": at} for p in policies])
    if pools:
        db.execute(insert(BackupStorageSnapshot), [{
            "run_id": run.id, "nbu_key": key, "name": s["name"], "storage_type": s.get("storageType"),
            "total_bytes": s.get("totalBytes"), "used_bytes": s.get("usedBytes"), "free_bytes": s.get("freeBytes"),
            "high_water_pct": s.get("highWaterPct"), "state": s.get("state"), "volumes_json": json.dumps(s.get("volumes") or []),
            "captured_at": at} for s in pools])


def _demo_backfill_storage(db: Session, cfg: NetBackupConfig, now: dt.datetime, days: int = 45) -> None:
    """First demo sync: one storage-only run per past day so the trend / forecast
    has history immediately (a real server accumulates it through polling)."""
    if db.query(BackupSyncRun.id).filter(BackupSyncRun.nbu_key == cfg.key).count() > 1:
        return
    for d in range(days, 0, -1):
        at = now - dt.timedelta(days=d)
        r = BackupSyncRun(nbu_key=cfg.key, source="demo", status="ok", started_at=at, finished_at=at, jobs_fetched=None)
        db.add(r)
        db.flush()
        pools = [p for p in (nbu_client.parse_disk_pool(x) for x in demo_generator.pools_payload(cfg, at)) if p]
        _store_snapshot(db, r, cfg.key, [], pools, at)
        r.pool_count = len(pools)


PURGE_BATCH = 5000


def _delete_in_batches(db: Session, model, *conds) -> int:
    """DELETE in id batches: short statements and row locks even when a lot of history goes at once
    (first run after the retention changed) — SCH-05. Same transaction as the sync."""
    total = 0
    while True:
        ids = [r[0] for r in db.query(model.id).filter(*conds).limit(PURGE_BATCH).all()]
        if not ids:
            return total
        db.query(model).filter(model.id.in_(ids)).delete(synchronize_session=False)
        total += len(ids)


def pick_try_log_jobs(jobs: List[Dict[str, Any]], have: set, limit: int = TRY_LOG_JOBS,
                      since: Optional[dt.datetime] = None) -> List[Dict[str, Any]]:
    """Representative failed jobs whose try-log is worth reading: finished leaf backup jobs with status > 1 (ended at / after
    `since`), one per (status, storage unit) cluster — the newest — biggest clusters first. A cluster that already has a job in
    `have` is skipped whole. `jobs` = camelCase dicts (analysis shape); parents are found over all of `jobs`."""
    clusters: Dict[Any, List[Dict[str, Any]]] = {}
    for j in analysis._leaf_jobs(jobs):
        if j.get("endTime") and (since is None or j["endTime"] >= since) and nbu_status.outcome(j.get("status")) == "failed" and j.get("category") == "backup":
            clusters.setdefault((j["status"], j.get("storageUnit")), []).append(j)
    clusters = {k: c for k, c in clusters.items() if not any(x["jobId"] in have for x in c)}
    ranked = sorted(clusters.values(), key=lambda c: (-len(c), -max(x["endTime"] for x in c).timestamp()))
    return [max(c, key=lambda x: x["endTime"]) for c in ranked[:limit]]


def _try_log_fetcher(cfg: NetBackupConfig):
    """(fetch(job) -> tries, close) — demo payloads or one logged-in client for the whole batch."""
    if cfg.demo:
        return (lambda j: [nbu_client.parse_try_log(x, n) for n, x in enumerate(demo_generator.try_logs_payload(cfg, j))]), (lambda: None)
    c = nbu_client.NetBackupClient(cfg)
    c.login()
    return (lambda j: c.fetch_try_logs(j["jobId"])), c.logout


def _clip(v: Any) -> Optional[str]:
    return str(v)[:255] if v is not None else None


def _sync_try_logs(db: Session, cfg: NetBackupConfig, run: BackupSyncRun, now: dt.datetime) -> None:
    """Try-log of one failed job per cluster (N0). Runs after the sync commit, no DB transaction across the network;
    a failure never fails the sync. The batch stops on 403 / 404 of the first two jobs (warning on the run), on two network
    errors in a row, or after TRY_LOG_BUDGET seconds."""
    rows = (db.query(BackupJob.job_id, BackupJob.parent_job_id, BackupJob.status, BackupJob.category, BackupJob.storage_unit,
                     BackupJob.end_time)
            .filter(BackupJob.nbu_key == cfg.key, BackupJob.start_time >= now - dt.timedelta(days=8),
                    BackupJob.end_time >= now - 2 * TRY_LOG_WINDOW).all())      # 48 h: a parent may end after its children
    have = {r[0] for r in db.query(BackupTryLog.job_id).filter(BackupTryLog.nbu_key == cfg.key,
                                                                BackupTryLog.fetched_at >= now - TRY_LOG_KEEP).all()}
    picked = pick_try_log_jobs([{"nbuKey": cfg.key, "jobId": r[0], "parentJobId": r[1], "status": r[2], "category": r[3],
                                 "storageUnit": r[4], "endTime": r[5]} for r in rows],
                               have, since=now - TRY_LOG_WINDOW)
    if not picked:
        return
    db.rollback()                                    # no read transaction open while waiting on the network
    out: Dict[int, List[Dict[str, Any]]] = {}
    warning = None
    try:
        fetch, close = _try_log_fetcher(cfg)
    except nbu_client.NetBackupError as exc:
        logger.warning("NetBackup %s: try-log login failed: %s", cfg.key, exc)
        return
    deadline, net_fails, denied_head, empty = time.monotonic() + TRY_LOG_BUDGET, 0, 0, 0
    try:
        for n, j in enumerate(picked):
            if time.monotonic() > deadline:
                logger.warning("NetBackup %s: try-log step stopped after %d s", cfg.key, TRY_LOG_BUDGET)
                break
            try:
                tries = fetch(j)
            except nbu_client.NetBackupError as exc:
                net_fails = net_fails + 1 if exc.status is None else 0
                if n < 2 and exc.status in (403, 404):
                    denied_head += 1
                    if denied_head == min(2, len(picked)) == n + 1:
                        warning = TRY_LOG_DENIED
                        logger.warning("NetBackup %s: try-logs not readable (HTTP %s); skipped", cfg.key, exc.status)
                        break
                logger.warning("NetBackup %s: try-log of job %s skipped (%s)", cfg.key, j["jobId"], exc.status or "error")
                if net_fails >= 2:
                    logger.warning("NetBackup %s: try-log step stopped after 2 network errors in a row", cfg.key)
                    break
                continue
            net_fails = 0
            if not tries:                            # mark as read: an empty try-log is not asked again every sync
                empty += 1
                tries = [{"tryNo": 0, "status": None, "message": None, "mediaServer": None, "storageUnit": None,
                          "start": None, "end": None, "lines": []}]
            seen: set = set()
            out[j["jobId"]] = [{"nbu_key": cfg.key, "job_id": j["jobId"], "try_no": t["tryNo"], "status": t["status"],
                                "message": t["message"], "media_server": _clip(t["mediaServer"]), "storage_unit": _clip(t["storageUnit"]),
                                "started_at": t["start"], "ended_at": t["end"], "lines": "\n".join(t["lines"]), "fetched_at": now}
                               for t in tries if not (t["tryNo"] in seen or seen.add(t["tryNo"]))]
    finally:
        close()
    stored = 0
    for job_id, job_rows in out.items():             # one savepoint per job: a bad one is skipped, not retried every sync
        try:
            with db.begin_nested():
                db.execute(insert(BackupTryLog), job_rows)
            stored += 1
        except Exception as exc:  # noqa: BLE001 — the exception text may carry the try-log content: log the type only
            logger.warning("NetBackup %s: try-log of job %s not stored (%s)", cfg.key, job_id, type(exc).__name__)
    if empty:
        logger.info("NetBackup %s: %d job(s) had an empty try-log", cfg.key, empty)
    if warning:
        run.error_message = "; ".join(x for x in (run.error_message, warning) if x)
    if stored or warning:
        db.commit()
    else:
        db.rollback()


def _sync_host_services(db: Session, cfg: NetBackupConfig, now: dt.datetime) -> None:
    """Service state of the NetBackup hosts that run on Flex (FX-2): one row per host, `bad_streak` counts reads in a row that were a
    problem (an essential service stopped, or readable before and not now). Read-only GETs, own session, no DB transaction while waiting."""
    from ..flex import service as fx
    hosts = fx.nbu_service_hosts(db, cfg.key)
    rows = {r.host: r for r in db.query(NbuHostService).filter(NbuHostService.nbu_key == cfg.key)}
    for h in rows.keys() - set(hosts):             # a host missing from one read of the instances is kept for a week (F1)
        if rows[h].read_at is None or now - rows[h].read_at > NBU_HOST_KEEP:
            db.delete(rows[h])
    if not hosts:
        db.commit()
        return
    known = {h: (rows[h].uuid if h in rows else None) for h in hosts}
    db.commit()                                   # keep the deletes; no transaction stays open across the network
    if cfg.demo:
        read = {h: {"uuid": None, "services": nbu_client.parse_host_services(d), "error": None, "kind": "ok"}
                for h, d in demo_generator.host_services_payload(cfg, hosts).items()}
    else:                                          # raises on ICO's own network / permission problem: the caller logs it, no row changes
        read = nbu_client.collect_host_services(cfg, known)
    rows = {r.host: r for r in db.query(NbuHostService).filter(NbuHostService.nbu_key == cfg.key)}
    for h, r in read.items():
        row = rows.get(h) or NbuHostService(nbu_key=cfg.key, host=h, bad_streak=0)
        db.add(row)
        row.uuid, row.read_at, row.error = r["uuid"], now, r["error"]
        services = r["services"]
        if services is None:
            # only "the primary cannot reach it" counts; 404 / not listed = unknown, which is no problem either: the streak restarts
            row.bad_streak = (row.bad_streak or 0) + 1 if r["kind"] == "unreachable" and row.last_ok_at is not None else 0
            continue
        row.services_json = json.dumps(services, ensure_ascii=False)
        names = {x["name"] for x in services}
        missing = [n for n in fx.ESSENTIAL_NBU if n not in names]
        if missing:                                # an empty / odd answer is not "all fine": unknown, no last_ok_at, streak restarts
            row.error, row.bad_streak = fx.NBU_MISSING + ", ".join(missing), 0
            continue
        row.last_ok_at = now
        stopped = any(x["name"] in fx.ESSENTIAL_NBU and x["status"] == "STOPPED" for x in services)
        row.bad_streak = (row.bad_streak or 0) + 1 if stopped else 0
    db.commit()


def _purge(db: Session, cfg: NetBackupConfig, settings: Settings, now: dt.datetime) -> None:
    """Keep the configured days of backup history (Settings → Lưu trữ dữ liệu; BACKUP_RETENTION_DAYS is the default, 183 = 6 months, decision 16/11/2026):
    jobs, sync runs and storage snapshots older than that go; policy snapshots after 14 days (only
    the latest is read). The newest successful run of the server is always kept, whatever its age —
    the pages read the current policies / pools from it."""
    from .. import retention_policy
    cutoff = now - dt.timedelta(days=max(30, retention_policy.get(db, "backup")))
    jobs = _delete_in_batches(db, BackupJob, BackupJob.nbu_key == cfg.key, BackupJob.start_time < cutoff)
    latest_ok = (db.query(BackupSyncRun.id).filter(BackupSyncRun.nbu_key == cfg.key, BackupSyncRun.status == "ok")
                 .order_by(BackupSyncRun.started_at.desc(), BackupSyncRun.id.desc()).limit(1).scalar())
    keep = [latest_ok] if latest_ok else []
    old_policy_runs = db.query(BackupSyncRun.id).filter(BackupSyncRun.nbu_key == cfg.key,
                                                        BackupSyncRun.started_at < now - POLICY_SNAPSHOT_KEEP,
                                                        BackupSyncRun.id.notin_(keep))
    policies = _delete_in_batches(db, BackupPolicySnapshot, BackupPolicySnapshot.run_id.in_(old_policy_runs.scalar_subquery()))
    old_runs = db.query(BackupSyncRun.id).filter(BackupSyncRun.nbu_key == cfg.key, BackupSyncRun.started_at < cutoff,
                                                 BackupSyncRun.id.notin_(keep))
    pools = _delete_in_batches(db, BackupStorageSnapshot, BackupStorageSnapshot.run_id.in_(old_runs.scalar_subquery()))
    # a run still referenced by a policy snapshot (kept run) is not old; children are gone for the rest
    runs = _delete_in_batches(db, BackupSyncRun, BackupSyncRun.nbu_key == cfg.key, BackupSyncRun.started_at < cutoff,
                              BackupSyncRun.id.notin_(keep),
                              ~BackupSyncRun.id.in_(db.query(BackupPolicySnapshot.run_id).filter(
                                  BackupPolicySnapshot.nbu_key == cfg.key).scalar_subquery()))
    _delete_in_batches(db, BackupTryLog, BackupTryLog.nbu_key == cfg.key, BackupTryLog.fetched_at < now - TRY_LOG_KEEP)
    if jobs or policies or pools or runs:
        logger.info("Backup purge %s: %d jobs, %d policy snapshots, %d storage snapshots, %d runs older than %s",
                    cfg.key, jobs, policies, pools, runs, cutoff.date().isoformat())


def sync_netbackup(db: Session, cfg: NetBackupConfig, settings: Optional[Settings] = None,
                   now: Optional[dt.datetime] = None, deep: bool = False) -> BackupSyncRun:
    """Poll one primary server; raises client.NetBackupError on failure (the run
    is still persisted with status='error')."""
    from ..collectors.locks import source_lock
    with source_lock("netbackup", cfg.key):          # raises SourceBusy while another sync runs
        return _sync_netbackup_locked(db, cfg, settings or get_settings(), now or dt.datetime.utcnow(), deep)


def _sync_netbackup_locked(db: Session, cfg: NetBackupConfig, settings: Settings, now: dt.datetime,
                           deep: bool = False) -> BackupSyncRun:
    try:
        since = _since(db, cfg, settings, now, deep)
        if cfg.demo:
            vm_names = _known_vm_names(db, settings)
            jobs = [j for j in (nbu_client.parse_job(x) for x in demo_generator.jobs_payload(cfg, since, vm_names, now)) if j]
            policies = [p for p in (nbu_client.parse_policy(x) for x in demo_generator.policies_payload(cfg, vm_names)) if p]
            pools = [p for p in (nbu_client.parse_disk_pool(x) for x in demo_generator.pools_payload(cfg, now)) if p]
            warnings: List[str] = []
        else:
            db.rollback()                         # _since() began a read transaction: never hold it open across the network
            jobs, policies, pools, warnings = nbu_client.collect(cfg, since)
        # The run row is written only once NetBackup has answered: no DB transaction (and, on
        # SQLite, no database write lock) stays open while waiting on the network.
        run = BackupSyncRun(nbu_key=cfg.key, source="demo" if cfg.demo else "live", status="ok", started_at=now)
        db.add(run)
        db.flush()
        if cfg.demo:
            _demo_backfill_storage(db, cfg, now)
        run.jobs_fetched = _upsert_jobs(db, cfg.key, jobs)
        _store_snapshot(db, run, cfg.key, policies, pools, now)
        run.policy_count, run.pool_count = len(policies), len(pools)
        run.error_message = "; ".join(warnings) or None
        run.status = "ok"
        run.finished_at = dt.datetime.utcnow()
        _purge(db, cfg, settings, now)
        db.commit()
        from ..dr import service as dr
        if dr.sync_catalog(db, cfg, now) is not None:     # newest restorable image + immutable copy per client (G9d)
            db.commit()
        try:
            _sync_try_logs(db, cfg, run, now)
        except Exception as exc:  # noqa: BLE001 — jobs are committed; the evidence step never turns the sync into an error
            logger.warning("NetBackup %s: try-log step failed (%s)", cfg.key, type(exc).__name__)   # no exc_info: SQL params carry log text
            db.rollback()
        try:
            _sync_host_services(db, cfg, now)
        except Exception as exc:  # noqa: BLE001 — the service step never turns the sync into an error
            logger.warning("NetBackup %s: host service step failed (%s)", cfg.key, type(exc).__name__)
            db.rollback()
        logger.info("Synced NetBackup %s: %d jobs, %d policies, %d pools", cfg.key, run.jobs_fetched, len(policies), len(pools))
        return run
    except Exception as exc:  # noqa: BLE001 — logged, recorded as an error run, re-raised
        # Log the original error first: if the database is down, recording the run fails too.
        logger.exception("NetBackup sync failed for %s", cfg.key)
        try:
            db.rollback()
            failed = BackupSyncRun(nbu_key=cfg.key, source="demo" if cfg.demo else "live", status="error",
                                   error_message=str(exc), started_at=now, finished_at=dt.datetime.utcnow())
            db.add(failed)
            db.commit()
        except Exception:  # noqa: BLE001 — keep the original error as the one raised
            logger.exception("Could not record the failed sync run of NetBackup %s", cfg.key)
            try:
                db.rollback()
            except Exception:  # noqa: BLE001
                pass
        raise


def probe_job(db: Session, cfg: NetBackupConfig, job_id: int, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """Admin check 'why is job N missing': what NetBackup returns for it (read-only) and whether ICO stored it."""
    now = now or dt.datetime.utcnow()
    since = now - DEEP_LOOKBACK
    if cfg.demo:
        items = [x for x in demo_generator.jobs_payload(cfg, since, _known_vm_names(db, None), now)
                 if str((x.get("attributes") or {}).get("jobId")) == str(job_id)]
        res = {"direct": nbu_client.parse_job(items[0]) if items else None,
               "directError": None if items else "Không tìm thấy job (demo).", "inSyncFilter": bool(items), "listError": None,
               "rawStartTime": (items[0]["attributes"].get("startTime") if items else None)}
    else:
        db.rollback()                       # never hold a read transaction across the network
        res = nbu_client.probe_job(cfg, job_id, since)
    stored = db.query(BackupJob).filter(BackupJob.nbu_key == cfg.key, BackupJob.job_id == job_id).first()
    res["inIco"] = stored is not None
    res["since"] = since
    runs = (db.query(BackupSyncRun).filter(BackupSyncRun.nbu_key == cfg.key)
            .order_by(BackupSyncRun.started_at.desc()).limit(5).all())
    res["recentSyncs"] = [{"startedAt": r.started_at, "finishedAt": r.finished_at, "status": r.status, "jobs": r.jobs_fetched,
                           "message": r.error_message} for r in runs]
    return res
