"""Leader job: extract the text of Chi phí files (PDF text layer / docx / xlsx) once, in the sandbox child process."""
import datetime as dt
import logging
import time
from typing import Any, Dict, Optional

from sqlalchemy import exists
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import ObjectDeletedError
from sqlalchemy.orm import Session

from ..shared import pdf_sandbox
from ..shared.blobstore import BlobCorrupt, BlobError, BlobNotFound
from ..shared.pdf_sandbox import PdfSandboxError
from ..shared.text import norm_text
from . import files
from .models import SpendFile, SpendFileText

logger = logging.getLogger("vco.spend.filetext")
BATCH = 20
BUDGET_SECONDS = 90          # one poll round never waits on more than this (a hung file costs up to the 60 s child timeout)


def extract(data: bytes, mime: str) -> Dict[str, Any]:
    """{status, text, pages, error}; never raises."""
    try:
        out = pdf_sandbox.extract_text(data, mime)
    except PdfSandboxError as exc:
        return _error(str(exc)[:255])
    text = out["text"].strip()
    return {"status": "ok" if text else "empty", "text": text or None, "pages": out["pages"], "truncated": out["truncated"], "error": None}


RETRY_AFTER = dt.timedelta(days=7)
RETRY_PER_ROUND = 3          # error rows retried per round, with whatever budget the new files left


def tick(db: Optional[Session] = None) -> Optional[Dict[str, int]]:
    """Process up to BATCH files that have no text row yet (newest first), then retry up to RETRY_PER_ROUND `error` rows older than
    RETRY_AFTER (oldest attempt first) with the budget left. None when there was nothing to do. A store outage stops the round without
    writing (retried next round); a missing / altered file or a file the child cannot read gets status error, rewritten in place on retry."""
    if db is None:
        from ..database import SessionLocal
        with SessionLocal() as own:
            return tick(own)
    rows = (db.query(SpendFile).filter(SpendFile.purged_at.is_(None), ~exists().where(SpendFileText.file_id == SpendFile.id))
            .order_by(SpendFile.id.desc()).limit(BATCH).all())
    retry = (db.query(SpendFile).join(SpendFileText, SpendFileText.file_id == SpendFile.id)
             .filter(SpendFile.purged_at.is_(None), SpendFileText.status == "error", SpendFileText.extracted_at < dt.datetime.utcnow() - RETRY_AFTER)
             .order_by(SpendFileText.extracted_at).limit(RETRY_PER_ROUND).all()) if len(rows) < BATCH else []   # a full batch uses the budget
    if not rows and not retry:
        return None
    done = failed = 0
    started = time.monotonic()
    for f, again in [(f, False) for f in rows] + [(f, True) for f in retry]:
        if time.monotonic() - started > BUDGET_SECONDS:
            break
        try:                                                # commits expire the rows: this reloads, and a deleted file raises
            file_id, purged = f.id, f.purged_at is not None
        except ObjectDeletedError:
            continue
        if purged:                                          # purged meanwhile
            continue
        try:
            res = extract(files.read_bytes(f), f.mime)
        except (BlobNotFound, BlobCorrupt):
            res = _error("Không đọc được file trong kho.")
        except BlobError:                                   # store unreachable: retry next round
            logger.warning("file store unreachable, text extraction stops for this round")
            break
        except Exception:  # noqa: BLE001 — one bad file must not block the older ones behind it
            logger.exception("text extraction failed for file %s", file_id)
            res = _error("Không đọc được nội dung file.")
        text = res["text"]
        vals = dict(status=res["status"], text=text, text_norm=norm_text(text) if text else None, pages=res["pages"],
                    truncated=res["truncated"], error=res["error"], extracted_at=dt.datetime.utcnow())   # stamped even on error: next retry in 7 days
        try:
            if again:       # only a row still in error: another pod may have rewritten it already
                if not db.query(SpendFileText).filter(SpendFileText.file_id == file_id, SpendFileText.status == "error").update(vals):
                    db.rollback()
                    continue
            else:
                db.add(SpendFileText(file_id=file_id, **vals))
            db.commit()
        except IntegrityError:      # another pod got there first
            db.rollback()
            continue
        done += 1
        failed += res["status"] == "error"
    return {"done": done, "failed": failed}


def _error(msg: str) -> Dict[str, Any]:
    return {"status": "error", "text": None, "pages": None, "truncated": False, "error": msg}
