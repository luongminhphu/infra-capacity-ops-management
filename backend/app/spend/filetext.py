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


def tick(db: Optional[Session] = None) -> Optional[Dict[str, int]]:
    """Process up to BATCH files that have no text row yet. None when there was nothing to do. A store outage stops the round without writing
    rows (retried next round); a missing / altered file or a file the child cannot read gets status error (delete the row to extract again)."""
    if db is None:
        from ..database import SessionLocal
        with SessionLocal() as own:
            return tick(own)
    rows = (db.query(SpendFile).filter(SpendFile.purged_at.is_(None), ~exists().where(SpendFileText.file_id == SpendFile.id))
            .order_by(SpendFile.id.desc()).limit(BATCH).all())
    if not rows:
        return None
    done = failed = 0
    started = time.monotonic()
    for f in rows:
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
        db.add(SpendFileText(file_id=file_id, status=res["status"], text=text, text_norm=norm_text(text) if text else None,
                             pages=res["pages"], truncated=res["truncated"], error=res["error"], extracted_at=dt.datetime.utcnow()))
        try:
            db.commit()
        except IntegrityError:      # another pod got there first
            db.rollback()
            continue
        done += 1
        failed += res["status"] == "error"
    return {"done": done, "failed": failed}


def _error(msg: str) -> Dict[str, Any]:
    return {"status": "error", "text": None, "pages": None, "truncated": False, "error": msg}
