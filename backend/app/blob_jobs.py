"""Leader job: copy old rows into the object store (report archive, monthly reports, Chi phí files when the store is s3)
and a daily integrity check. The check only REPORTS (missing objects, orphan objects) — nothing is deleted here."""
import datetime as dt
import hashlib
import json
import logging
import uuid
from typing import Any, Dict, List, Optional

from sqlalchemy import func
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


def _models(db: Session) -> list:
    return [ReportArchive, MonthlyReportRun] + ([SpendFile] if blobstore.configured_backend() == "s3" else [])


def _copy_report_row(db: Session, model, row_id: int) -> int:
    """Copy one row's bytes to the reports bucket; the size copied (0 = row gone / already done)."""
    row = db.get(model, row_id)
    if row is None or row.storage_key is not None:
        return 0
    data = row.content if model is ReportArchive else row.pdf
    sha = row.sha256 or hashlib.sha256(data).hexdigest()
    bucket = get_settings().s3_bucket_reports
    key = ("archive/" if model is ReportArchive else f"monthly/{row.month}-") + uuid.uuid4().hex
    backend = blobstore.configured_backend()
    _put(backend, bucket, key, data, "application/pdf")
    try:
        blobstore.read_verified(backend, bucket, key, sha)
        done = db.query(model).filter(model.id == row_id, model.storage_key.is_(None)).update(
            {"storage_key": key, "blob_backend": backend, **({} if model is ReportArchive else {"sha256": sha})},
            synchronize_session=False)
        db.commit()
    except Exception:
        db.rollback()
        blobstore.delete_quiet(backend, bucket, key)
        raise
    if not done:                                   # another pod copied it first
        blobstore.delete_quiet(backend, bucket, key)
    return len(data) if done else 0


def _copy_spend_row(db: Session, row_id: int) -> int:
    row = db.get(SpendFile, row_id)
    if row is None or row.purged_at is not None or row.blob_backend not in (None, "fs"):
        return 0
    bucket = get_settings().s3_bucket_files
    data = blobstore.read_verified("fs", bucket, row.storage_key, row.sha256)
    _put("s3", bucket, row.storage_key, data, row.mime)
    blobstore.read_verified("s3", bucket, row.storage_key, row.sha256)
    db.query(SpendFile).filter(SpendFile.id == row_id, SpendFile.purged_at.is_(None),
                               SpendFile.blob_backend.is_(None) | (SpendFile.blob_backend == "fs")) \
        .update({"blob_backend": "s3"}, synchronize_session=False)
    db.commit()
    return len(data)


def migrate(db: Session, max_rows: int = 200, max_bytes: int = 200 * 1024 * 1024) -> Dict[str, int]:
    """Copy up to max_rows rows / max_bytes bytes (one row at a time, one commit each). Stops at the first store outage."""
    copied = failed = used = 0
    stop = False
    for model in _models(db):
        if stop or copied + failed >= max_rows or used >= max_bytes:
            break
        ids = [i for (i,) in db.query(model.id).filter(_todo(model)).order_by(model.id).limit(max_rows - copied - failed)]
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
                logger.warning("blob migrate row failed: %s", safe_error(exc))
                continue
            copied += 1 if size else 0
            used += size
    remaining = sum(db.query(func.count(m.id)).filter(_todo(m)).scalar() or 0 for m in _models(db))
    return {"copied": copied, "failed": failed, "remaining": remaining}


def _db_keys(db: Session, model):
    q = db.query(model.id, model.storage_key, model.blob_backend).filter(model.storage_key.isnot(None))
    last = 0
    while True:
        rows = q.filter(model.id > last).order_by(model.id).limit(BATCH).all()
        if not rows:
            return
        last = rows[-1].id
        yield from rows


def check(db: Session) -> Dict[str, Any]:
    """{missing, orphans} or {error}. Missing = a row points at an object the store does not have; orphans = objects with no row."""
    try:
        reports, files = get_settings().s3_bucket_reports, get_settings().s3_bucket_files
        missing = 0
        known: List[str] = []
        for model in (ReportArchive, MonthlyReportRun):
            for r in _db_keys(db, model):
                known.append(r.storage_key)
                if blobstore.store(r.blob_backend or "fs").stat(reports, r.storage_key) is None:
                    missing += 1
        orphans = 0
        keep = set(known)
        for prefix in ("archive/", "monthly/"):
            orphans += sum(1 for k in blobstore.store().keys(reports, prefix) if k not in keep)
        if blobstore.configured_backend() == "s3":
            held = set()
            for r in _db_keys(db, SpendFile):
                held.add(r.storage_key)
                if r.blob_backend == "s3" and blobstore.store("s3").stat(files, r.storage_key) is None:
                    missing += 1
            orphans += sum(1 for k in blobstore.store("s3").keys(files) if k not in held)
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


def tick() -> Dict[str, Any]:
    """One round step at the leader: migrate, and run the check when the last one is a day old."""
    from .database import SessionLocal
    with SessionLocal() as db:
        out: Dict[str, Any] = dict(migrate(db))
        last = last_check(db)
        if last and dt.datetime.utcnow() - dt.datetime.fromisoformat(last["at"]) < CHECK_EVERY:
            return out
        res = check(db)
        db.rollback()
        value = json.dumps({"at": dt.datetime.utcnow().isoformat(), **res}, ensure_ascii=False)[:255]
        row = db.get(AppSetting, CHECK_KEY)
        if row:
            row.value = value
        else:
            db.add(AppSetting(key=CHECK_KEY, value=value))
        db.commit()
        out.update({k: v for k, v in res.items() if isinstance(v, int)})
        if "error" in res:
            out["error"] = res["error"]
        return out
