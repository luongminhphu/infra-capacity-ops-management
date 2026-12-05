"""Leader job: copy old rows into the object store (report archive, monthly reports, Chi phí files when the store is s3)
and a daily integrity check. The check only REPORTS (missing objects, orphan objects) — nothing is deleted here."""
import datetime as dt
import hashlib
import json
import logging
import time
from typing import Any, Dict, Optional, Set, Tuple

from sqlalchemy import func, inspect
from sqlalchemy.orm import Session

from .config import get_settings
from .models import AppSetting, ReportArchive
from .monthly.models import MonthlyReportRun
from .shared import blobstore
from .shared.blobstore import BlobError, safe_error
from .spend.models import SpendFile

logger = logging.getLogger("vco.blob_jobs")

CHECK_KEY = "blob.check"
CHECK_EVERY = dt.timedelta(hours=24)
RETRY_EVERY = dt.timedelta(hours=1)          # after a store error
BATCH = 1000


class _Outage(Exception):
    """The store refused a write: stop the pass (a bad row would only fail one row)."""


def _put(backend: str, bucket: str, key: str, data: bytes, content_type: str) -> None:
    try:
        blobstore.store(backend).put(bucket, key, data, content_type)
    except BlobError as exc:
        raise _Outage(safe_error(exc)) from None


def _todo(model):
    """Rows still to copy into the store, as a query filter, per table."""
    if model is SpendFile:
        return (SpendFile.purged_at.is_(None)) & (SpendFile.blob_backend.is_(None) | (SpendFile.blob_backend == "fs"))
    return model.storage_key.is_(None)


# Rows whose copy failed for a row-specific reason, per table, for this process: skipped so they cannot block the head of the queue.
_BAD: Dict[str, Set[int]] = {}
# Per table: no scan before this monotonic time, set when a pass found nothing left to copy (in-process, so a restart rescans).
_next_scan: Dict[str, float] = {}
RESCAN_EVERY = 3600


def _models() -> list:
    # report objects exist only beside a non-fs store (fs: the DB column is the one copy); Chi phí files only for s3
    backend = blobstore.configured_backend()
    return ([ReportArchive, MonthlyReportRun] if backend != "fs" else []) + ([SpendFile] if backend == "s3" else [])


def _copy_report_row(db: Session, model, row_id: int) -> int:
    """Copy one row's bytes to the reports bucket; the size copied (0 = row gone / already done)."""
    archive = model is ReportArchive
    row = db.query(model.content if archive else model.pdf, model.sha256, *(() if archive else (model.month,))) \
        .filter(model.id == row_id, _todo(model)).first()
    if row is None:
        return 0
    data, sha, *month = row
    sha = sha or hashlib.sha256(data).hexdigest()
    bucket = get_settings().s3_bucket_reports
    key = blobstore.report_key("archive") if archive else blobstore.report_key("monthly", month[0])
    backend = blobstore.configured_backend()
    _put(backend, bucket, key, data, "application/pdf")
    try:
        blobstore.read_verified(backend, bucket, key, sha)
        done = db.query(model).filter(model.id == row_id, _todo(model)).update(
            {"storage_key": key, "blob_backend": backend, **({} if archive else {"sha256": sha})}, synchronize_session=False)
        db.commit()
    except Exception:
        db.rollback()
        blobstore.delete_quiet(backend, bucket, key)
        raise
    if not done:                                   # another pod copied it first
        blobstore.delete_quiet(backend, bucket, key)
    return len(data) if done else 0


def _copy_spend_row(db: Session, row_id: int) -> int:
    row = db.query(SpendFile.storage_key, SpendFile.sha256, SpendFile.mime).filter(SpendFile.id == row_id, _todo(SpendFile)).first()
    if row is None:
        return 0
    bucket = get_settings().s3_bucket_files
    data = blobstore.read_verified("fs", bucket, row.storage_key, row.sha256)
    _put("s3", bucket, row.storage_key, data, row.mime)
    blobstore.read_verified("s3", bucket, row.storage_key, row.sha256)
    done = db.query(SpendFile).filter(SpendFile.id == row_id, _todo(SpendFile)).update({"blob_backend": "s3"}, synchronize_session=False)
    db.commit()
    if not done:                                   # purged / deleted meanwhile → drop the object just written; another pod's copy stays
        now = db.query(SpendFile.purged_at).filter(SpendFile.id == row_id).first()
        if now is None or now.purged_at is not None:
            blobstore.delete_quiet("s3", bucket, row.storage_key)
    return len(data)


def migrate(db: Session, max_rows: int = 200, max_bytes: int = 200 * 1024 * 1024) -> Dict[str, int]:
    """Copy up to max_rows rows / max_bytes bytes (one row at a time, one commit each). Stops at the first store outage.
    A table with nothing left to copy is not scanned again for an hour."""
    copied = failed = used = remaining = 0
    stop = False
    for model in _models():
        name = model.__tablename__
        if stop or copied + failed >= max_rows or used >= max_bytes:
            remaining += db.query(func.count(model.id)).filter(_todo(model)).scalar() or 0
            continue
        if time.monotonic() < _next_scan.get(name, 0):
            continue
        bad = _BAD.setdefault(name, set())
        q = db.query(model.id).filter(_todo(model))
        if bad:
            q = q.filter(model.id.notin_(bad))
        limit = max_rows - copied - failed
        ids = [i for (i,) in q.order_by(model.id).limit(limit)]
        handled = 0
        for row_id in ids:
            if used >= max_bytes:
                break
            try:
                size = _copy_spend_row(db, row_id) if model is SpendFile else _copy_report_row(db, model, row_id)
            except _Outage as exc:
                db.rollback()
                logger.warning("blob migrate stopped: %s", exc)
                failed += 1
                stop = True
                break
            except Exception as exc:  # noqa: BLE001 — one bad row must not stop the pass
                db.rollback()
                failed += 1
                bad.add(row_id)
                logger.warning("blob migrate row failed: %s", safe_error(exc))
                continue
            handled += 1
            copied += 1 if size else 0
            used += size
        if len(ids) < limit and not bad:                 # every row was in `ids`: nothing is left beyond the unhandled ones
            remaining += len(ids) - handled
            if handled == len(ids):
                _next_scan[name] = time.monotonic() + RESCAN_EVERY
        else:
            remaining += db.query(func.count(model.id)).filter(_todo(model)).scalar() or 0
    return {"copied": copied, "failed": failed, "remaining": remaining}


def _released() -> list:
    """(model, byte column) pairs whose DB bytes can be released: report tables beside a non-fs store."""
    return [(ReportArchive, ReportArchive.content), (MonthlyReportRun, MonthlyReportRun.pdf)] if blobstore.configured_backend() != "fs" else []


def release(db: Session, max_rows: int = 200, max_bytes: int = 200 * 1024 * 1024) -> Tuple[int, int]:
    """With BLOB_DB_RELEASE on: set the byte column of a row to NULL once its object, read back, matches the sha256 kept in the DB.
    Anything that fails or differs keeps its bytes (counted by the caller as failed). Returns (released, failed)."""
    released = failed = used = 0
    if not get_settings().blob_db_release:
        return 0, 0
    backend, bucket = blobstore.configured_backend(), get_settings().s3_bucket_reports
    insp = inspect(db.get_bind())
    for model, col in _released():
        if next((c for c in insp.get_columns(model.__tablename__) if c["name"] == col.key), {}).get("nullable") is False:
            continue                                 # an old SQLite table keeps NOT NULL: only ever used with fs
        bad = _BAD.setdefault("release:" + model.__tablename__, set())
        q = db.query(model.id, model.storage_key, model.sha256).filter(
            model.storage_key.isnot(None), model.sha256.isnot(None), model.blob_backend == backend, col.isnot(None))
        if bad:
            q = q.filter(model.id.notin_(bad))
        for row in q.order_by(model.id).limit(max(0, max_rows - released - failed)).all():
            if used >= max_bytes:
                break
            try:
                data = blobstore.read_verified(backend, bucket, row.storage_key, row.sha256)
                released += db.query(model).filter(model.id == row.id, model.storage_key == row.storage_key) \
                    .update({col.key: None}, synchronize_session=False)
                db.commit()
                used += len(data)
            except (blobstore.BlobNotFound, blobstore.BlobCorrupt) as exc:
                db.rollback()
                failed += 1
                bad.add(row.id)
                logger.warning("blob release row kept: %s", safe_error(exc))
            except blobstore.BlobError as exc:       # store outage: stop the pass, retry every row next round
                db.rollback()
                logger.warning("blob release stopped, store unreachable: %s", safe_error(exc))
                return released, failed + 1
            except Exception as exc:  # noqa: BLE001 — one bad row keeps its bytes and must not stop the pass
                db.rollback()
                failed += 1
                bad.add(row.id)
                logger.warning("blob release row kept: %s", safe_error(exc))
    return released, failed


def pending(db: Session) -> Dict[str, int]:
    """toCopy = rows not yet in the store (as migrate counts them); inDb = report rows still holding bytes beside a non-fs store."""
    return {"toCopy": sum(db.query(func.count(m.id)).filter(_todo(m)).scalar() or 0 for m in _models()),
            "inDb": sum(db.query(func.count(m.id)).filter(c.isnot(None)).scalar() or 0 for m, c in _released())}


def _db_keys(db: Session, model, *extra):
    q = db.query(model.id, model.storage_key, model.blob_backend, *extra).filter(model.storage_key.isnot(None))
    last = 0
    while True:
        rows = q.filter(model.id > last).order_by(model.id).limit(BATCH).all()
        if not rows:
            return
        last = rows[-1].id
        yield from rows


def check(db: Session) -> Dict[str, Any]:
    """{missing, orphans} or {error}. Missing = a row points at an object the store does not have; orphans = objects with no row.
    One listing per (bucket, backend); only the few rows absent from it are stat-ed again."""
    try:
        s = get_settings()
        reports, files = s.s3_bucket_reports, s.s3_bucket_files
        listed: Dict[tuple, Set[str]] = {}

        def listing(backend: str, bucket: str) -> Set[str]:
            if (backend, bucket) not in listed:
                listed[(backend, bucket)] = set(blobstore.store(backend).keys(bucket))
            return listed[(backend, bucket)]

        def gone(model, r, backend: str, bucket: str) -> bool:
            """Absent from the listing, still absent now, and the row still exists unchanged."""
            if r.storage_key in listing(backend, bucket) or blobstore.store(backend).stat(bucket, r.storage_key) is not None:
                return False
            return db.query(model.storage_key).filter(model.id == r.id).scalar() == r.storage_key

        missing = 0
        known: Set[str] = set()
        for model in (ReportArchive, MonthlyReportRun):
            for r in _db_keys(db, model):
                known.add(r.storage_key)
                backend = r.blob_backend or "fs"
                missing += gone(model, r, backend, reports)
        orphans = sum(1 for k in listing(blobstore.configured_backend(), reports)
                      if k.startswith(blobstore.REPORT_PREFIXES) and k not in known)
        if blobstore.configured_backend() == "s3":
            held: Set[str] = set()
            for r in _db_keys(db, SpendFile, SpendFile.purged_at):
                held.add(r.storage_key)
                if r.blob_backend == "s3" and r.purged_at is None:
                    missing += gone(SpendFile, r, "s3", files)
            # thumbnails live at thumbs/<scan key>/<page>-<size>
            orphans += sum(1 for k in listing("s3", files)
                           if k not in held and not (k.startswith("thumbs/") and k.split("/")[1] in held))
        return {"missing": missing, "orphans": orphans}
    except Exception as exc:  # noqa: BLE001
        logger.warning("blob check failed: %s", safe_error(exc))
        return {"error": safe_error(exc)}


def last_check(db: Session) -> Optional[Dict[str, Any]]:
    row = db.get(AppSetting, CHECK_KEY)
    try:
        return json.loads(row.value) if row else None
    except ValueError:
        return None


def tick() -> Optional[Dict[str, Any]]:
    """One round step at the leader: migrate, and run the check when the last one is due (a day; an hour after a store error).
    None (job skipped) when nothing was copied and no check ran."""
    from .database import SessionLocal
    with SessionLocal() as db:
        out: Dict[str, Any] = dict(migrate(db))
        out["released"], rel_failed = release(db)
        out["failed"] += rel_failed
        last = last_check(db)
        if last:
            wait = RETRY_EVERY if "error" in last else CHECK_EVERY
            if dt.datetime.utcnow() - dt.datetime.fromisoformat(last["at"]) < wait:
                if out["copied"] or out["released"]:     # keep toCopy / inDb current between daily checks
                    db.merge(AppSetting(key=CHECK_KEY, value=json.dumps({**last, **pending(db)}, ensure_ascii=False)[:255]))
                    db.commit()
                return out if out["copied"] or out["failed"] or out["released"] else None
        res = {**check(db), **pending(db)}
        db.rollback()
        if "error" in res and last:                      # keep the numbers of the last good run beside the error
            res = {**{k: v for k, v in last.items() if k in ("missing", "orphans")}, **res}
        value = json.dumps({"at": dt.datetime.utcnow().isoformat(), **res}, ensure_ascii=False)[:255]
        db.merge(AppSetting(key=CHECK_KEY, value=value))
        db.commit()
        out.update(res)
        return out
