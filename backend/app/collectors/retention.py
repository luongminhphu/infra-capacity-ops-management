"""Retention for the vCenter snapshot history (snapshot_runs and its four child tables).

Every poll appends a full inventory (hosts, VMs, cluster aggregates, findings), so without a
purge the history tables grow forever (audit PERF-01 / QRY-01). Policy:

* Runs that started more than the configured number of (snapshots) calendar months ago are deleted
  (0 disables the purge).
* The most recent successful run of each (vcenter_key, source) is never deleted, even when it
  is older than the cutoff: it is what the dashboards show for a vCenter that stopped polling.
* Runs older than `snapshots_full` days are thinned: only the first good run of each 6-hour Vietnam-time window
  (00-06, 06-12, 12-18, 18-24) per (vcenter_key, source) is kept; manual imports are never thinned. 0 disables.
* Deletion goes by run-id chunks, children first, one commit per chunk, so the first purge of a
  large database never holds long locks or one huge transaction.
* Runs at most once a day, called from the scheduler loop; the retention of every kind is set in Settings (retention_policy).
"""
import datetime as dt
import logging
import threading
import time
from typing import Dict, List, Optional

from sqlalchemy import delete, func
from sqlalchemy.orm import Session

from ..models import ClusterAggregate, ComplianceFindingSnapshot, HostSnapshot, SnapshotRun, VmSnapshot
from ..timeutil import VN_TZ, to_vn_date, vn_to_utc

logger = logging.getLogger("vco.retention")

# ~3 000 VMs per run → about 60 000 child rows per chunk: short transactions on PostgreSQL.
RUN_CHUNK = 20
PURGE_EVERY = dt.timedelta(days=1)
RECLAIM_KEEP_MONTHS = 36                # closed rows of "Đã dọn" (reclaim_item)
# One purge pass works at most this long, pausing between chunks (WAL / autovacuum get air, the
# next poll is not held back); the remainder goes in the next pass (SCH-06).
TIME_BUDGET_S = 60.0
PAUSE_S = 0.2
CHILD_MODELS = (VmSnapshot, HostSnapshot, ClusterAggregate, ComplianceFindingSnapshot)

_last_purge: Optional[dt.datetime] = None
_purge_lock = threading.Lock()


def months_ago(now: dt.datetime, months: int) -> dt.datetime:
    """Same day-of-month `months` calendar months earlier (clamped to the month's last day)."""
    y, m = divmod(now.year * 12 + (now.month - 1) - months, 12)
    m += 1
    nxt = dt.date(y + (m == 12), m % 12 + 1, 1)
    last_day = (nxt - dt.timedelta(days=1)).day
    return now.replace(year=y, month=m, day=min(now.day, last_day))


def _protected_run_ids(db: Session) -> List[int]:
    """Latest successful run per (vcenter_key, source) — one grouped query."""
    return [rid for (rid,) in db.query(func.max(SnapshotRun.id)).filter(SnapshotRun.status == "ok")
            .group_by(SnapshotRun.vcenter_key, SnapshotRun.source).all() if rid is not None]


def thin_keep(runs, cutoff: dt.datetime, full: Optional[set] = None) -> set:
    """Ids kept among the runs older than `cutoff`: imports, and per (vcenter_key, source, VN day, 6-hour window) the
    earliest good run, preferring runs in `full` (runs that stored cluster rows: an empty "ok" read must not stand for
    the window). `runs` = (id, vcenter_key, source, status, started_at). started_at is used (SnapshotRun has no
    captured_at; child rows are written in the same pass, so they differ by seconds only)."""
    keep, best, full = set(), {}, full or set()
    for rid, vc, source, status, started in runs:
        if started >= cutoff:
            continue
        if source == "import":
            keep.add(rid)
        elif status == "ok":
            vn = started.replace(tzinfo=dt.timezone.utc).astimezone(VN_TZ)
            k = (vc, source, vn.date(), vn.hour // 6)
            rank = (rid not in full, started, rid)
            if k not in best or rank < best[k][0]:
                best[k] = (rank, rid)
    return keep | {rid for _t, rid in best.values()}


def thin_victims(db: Session, full_days: int, now: Optional[dt.datetime] = None,
                 floor: Optional[dt.datetime] = None, protected: Optional[List[int]] = None) -> List[int]:
    """Run ids the thinning deletes (cutoff = start of the VN day `full_days` ago; newest good runs stay); shared with the
    preview, which passes `floor` (the month cutoff) to leave out runs the month purge deletes anyway."""
    if full_days <= 0:
        return []
    cutoff = vn_to_utc(to_vn_date(now or dt.datetime.utcnow()) - dt.timedelta(days=full_days))
    conds = [SnapshotRun.started_at < cutoff] + ([SnapshotRun.started_at >= floor] if floor else [])
    runs = db.query(SnapshotRun.id, SnapshotRun.vcenter_key, SnapshotRun.source, SnapshotRun.status,
                    SnapshotRun.started_at).filter(*conds).all()
    full = {rid for (rid,) in db.query(ClusterAggregate.run_id).join(SnapshotRun, SnapshotRun.id == ClusterAggregate.run_id)
            .filter(*conds).distinct()}
    keep = thin_keep(runs, cutoff, full) | set(_protected_run_ids(db) if protected is None else protected)
    return sorted(r[0] for r in runs if r[0] not in keep)


def _delete_runs(db: Session, next_ids, counts: Dict[str, int], started: float, budget_s: float, pause_s: float) -> bool:
    """Delete run chunks from `next_ids()` (children first, one commit per chunk) until it is empty; True = stopped by the budget."""
    while True:
        if time.monotonic() - started > budget_s:
            return True
        ids = next_ids()
        if not ids:
            return False
        for model in CHILD_MODELS:
            counts[model.__tablename__] += db.execute(
                delete(model).where(model.run_id.in_(ids)).execution_options(synchronize_session=False)).rowcount or 0
        counts[SnapshotRun.__tablename__] += db.execute(
            delete(SnapshotRun).where(SnapshotRun.id.in_(ids)).execution_options(synchronize_session=False)).rowcount or 0
        db.commit()
        if pause_s:
            time.sleep(pause_s)


def purge_snapshots(db: Session, months: int, now: Optional[dt.datetime] = None,
                    chunk: int = RUN_CHUNK, budget_s: float = TIME_BUDGET_S, pause_s: float = PAUSE_S,
                    full_days: int = 0) -> Dict[str, int]:
    """Delete snapshot runs (and their rows) older than `months`, then thin those older than `full_days` days to one
    good run per 6-hour VN window; return rows deleted per table. One time budget for both parts: when it runs out
    the rest is deleted on the next pass and `counts["more"]` = 1."""
    counts = {m.__tablename__: 0 for m in CHILD_MODELS}
    counts[SnapshotRun.__tablename__] = 0
    counts["thinned_runs"] = counts["aged_runs"] = 0
    if months <= 0:
        return counts
    now = now or dt.datetime.utcnow()
    cutoff = months_ago(now, months)
    keep = _protected_run_ids(db)
    started = time.monotonic()

    def _next_old() -> List[int]:
        q = db.query(SnapshotRun.id).filter(SnapshotRun.started_at < cutoff)
        if keep:
            q = q.filter(SnapshotRun.id.notin_(keep))
        return [rid for (rid,) in q.order_by(SnapshotRun.id).limit(chunk).all()]

    more = _delete_runs(db, _next_old, counts, started, budget_s, pause_s)
    counts["aged_runs"] = counts[SnapshotRun.__tablename__]
    if not more and full_days > 0:
        victims = thin_victims(db, full_days, now, protected=keep)
        before = counts[SnapshotRun.__tablename__]
        chunks = iter([victims[i:i + chunk] for i in range(0, len(victims), chunk)])
        more = _delete_runs(db, lambda: next(chunks, []), counts, started, budget_s, pause_s)
        counts["thinned_runs"] = counts[SnapshotRun.__tablename__] - before
    counts["more"] = int(more)
    if counts[SnapshotRun.__tablename__]:
        logger.info("Snapshot retention (%d months, full %d days, cutoff %s): deleted %s", months, full_days,
                    cutoff.date().isoformat(), ", ".join(f"{t}={n}" for t, n in counts.items()))
    return counts


def delete_chunked(db: Session, model, cond, chunk: int = 5000, deadline: Optional[float] = None,
                   pause_s: float = 0.0, order=None) -> int:
    """Delete the rows of `model` matching `cond` by id chunks (picked in `order`: pass the indexed range column of a big
    table, or finding nothing to delete walks the whole table by id), one commit per chunk: short transactions and locks on
    PostgreSQL even when a first purge removes millions of rows. `deadline` (time.monotonic()) stops between chunks;
    the caller finds out whether rows remain."""
    total = 0
    while deadline is None or time.monotonic() < deadline:
        ids = [i for (i,) in db.query(model.id).filter(cond).order_by(model.id if order is None else order).limit(chunk)]
        if not ids:
            break
        total += db.execute(delete(model).where(model.id.in_(ids)).execution_options(synchronize_session=False)).rowcount or 0
        db.commit()
        if pause_s:
            time.sleep(pause_s)
    return total


def purge_older_than(db: Session, model, col, months: int, now: Optional[dt.datetime] = None, chunk: int = 5000) -> int:
    """Delete rows of `model` whose `col` is older than `months` calendar months, in chunks; 0 disables."""
    if months <= 0:
        return 0
    cutoff = months_ago(now or dt.datetime.utcnow(), months)
    total = delete_chunked(db, model, col < cutoff, chunk)
    if total:
        logger.info("%s retention (%d months, cutoff %s): deleted %d", model.__tablename__, months, cutoff.date().isoformat(), total)
    return total


def purge_hw_alerts(db: Session, months: int, now: Optional[dt.datetime] = None, chunk: int = 5000) -> int:
    """Delete OME hardware alerts (hw_alert) older than `months` calendar months, in chunks; 0 disables."""
    from ..hardware.models import HwAlert
    return purge_older_than(db, HwAlert, HwAlert.at, months, now, chunk)


def purge_all(db: Session, now: Optional[dt.datetime] = None, months: Optional[int] = None) -> Dict[str, int]:
    """Every purge that runs with the daily pass, with the admin-set retention (retention_policy). `months` overrides the
    snapshot retention (0 = keep the snapshot history; the other kinds keep their own)."""
    from .. import retention_policy
    from ..correlation.engine import purge as purge_correlation
    from ..events.service import purge as purge_events
    v = retention_policy.values(db)
    m = v["snapshots"] if months is None else months
    counts = purge_snapshots(db, m, now, full_days=v["snapshots_full"]) if m > 0 else {}
    counts["hw_alert"] = purge_hw_alerts(db, v["hw_alert"], now)
    from ..endpoint.models import EpAlert
    counts["ep_alert"] = purge_older_than(db, EpAlert, EpAlert.raised_at, v["ep_alert"], now)
    counts["report_archive"] = retention_policy.purge_report_archive(db, v["report_archive"], now)
    counts["page_flow"] = retention_policy.purge_page_flow(db, v["page_flow"], now)
    counts.update(purge_events(db, now))                   # ops_event + change_log (incidents stay)
    counts["ip_binding"] = purge_correlation(db, now)      # IP history, resolved findings, unseen serial rows
    from ..showback.models import ReclaimItem
    counts["reclaim_item"] = purge_older_than(db, ReclaimItem, ReclaimItem.decided_at, RECLAIM_KEEP_MONTHS, now)      # open rows: NULL, kept
    from .. import undo
    counts["undo"] = undo.purge(db)
    return counts


def maybe_purge(months: Optional[int] = None, now: Optional[dt.datetime] = None) -> Optional[Dict[str, int]]:
    """Run purge_all at most once per PURGE_EVERY in this process; never raises."""
    global _last_purge
    from ..database import SessionLocal
    now = now or dt.datetime.utcnow()
    from ..leader import db_source_lock
    if not _purge_lock.acquire(blocking=False):
        return None
    try:
        if _last_purge is not None and now - _last_purge < PURGE_EVERY:
            return None
        # Lock on its own connection: the purge commits per chunk, so a session-level lock taken on `db` would
        # move to a pooled connection and never be released.
        with db_source_lock("job", "retention") as mine, SessionLocal() as db:
            if not mine:                         # another pod is purging right now
                return None
            counts = purge_all(db, now, months)
        if not counts.get("more"):               # finished: next pass tomorrow; otherwise next cycle
            _last_purge = now
        return counts
    except Exception:  # noqa: BLE001 — a failed purge must not stop polling; retried next cycle
        logger.exception("Snapshot retention purge failed; will retry next cycle")
        return None
    finally:
        _purge_lock.release()
