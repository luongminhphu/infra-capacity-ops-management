"""Uploaded files: content checks and storage through `shared.blobstore` (volume SPEND_FILES_DIR or S3).

* Only PDF, .docx and .xlsx; the type is decided from the CONTENT, not the file name.
* Office files must be a sane ZIP: required parts present, no macros, bounded number of
  entries and uncompressed size (zip bomb), no absolute / ".." paths.
* Files are stored under a random name; the user's file name is metadata only.
* The object is written under its final key before the DB commit; a failed commit deletes it again (`discard`).
"""
import hashlib
import logging
import os
import uuid
from pathlib import Path
from typing import NamedTuple, Optional, Tuple

from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..config import get_settings
from ..shared import blobstore
from ..shared.blobstore import BlobError, safe_error
from .models import SpendFile

from ..shared.filetype import (DOCX, EXT, MAX_UNZIPPED, MAX_ZIP_ENTRIES, PDF, XLSX, FileRejected,  # noqa: E402,F401
                                 detect_type, office_type as _office_type)

logger = logging.getLogger("vco.spend.files")


class Handle(NamedTuple):
    """Opaque (backend, key) the caller passes back to `finalize` / `discard`."""
    backend: str
    key: str


def clean_name(name: Optional[str], mime: str) -> str:
    base = os.path.basename((name or "").replace("\\", "/")).strip()
    base = "".join(ch for ch in base if ch.isprintable() and ch not in '<>:"|?*')[:200] or "file"
    stem, ext = os.path.splitext(base)
    return (stem or "file") + EXT[mime] if ext.lower() != EXT[mime] else base


def files_dir() -> Path:
    return Path(get_settings().spend_files_dir)


def _bucket() -> str:
    return get_settings().s3_bucket_files


def read_bytes(row: SpendFile) -> bytes:
    """The stored bytes, checked against the sha256 kept in the DB. BlobError when missing, unreadable or altered."""
    data = blobstore.store(row.blob_backend or "fs").get(_bucket(), row.storage_key)
    if hashlib.sha256(data).hexdigest() != row.sha256:
        logger.error("blob sha256 mismatch for spend_file id=%s", row.id)
        raise BlobError("File trong kho lưu trữ không khớp mã băm đã ghi.")
    return data


def exists(row: SpendFile) -> bool:
    return blobstore.store(row.blob_backend or "fs").exists(_bucket(), row.storage_key)


async def read_upload(upload: UploadFile) -> bytes:
    limit = get_settings().spend_max_upload_mb * 1024 * 1024
    buf = bytearray()
    while True:
        chunk = await upload.read(1024 * 1024)
        if not chunk:
            break
        buf.extend(chunk)
        if len(buf) > limit:
            raise HTTPException(413, f"File vượt quá {get_settings().spend_max_upload_mb} MB.")
    if not buf:
        raise HTTPException(400, "File rỗng.")
    return bytes(buf)


def store(db: Session, data: bytes, filename: Optional[str], username: str,
          allowed=(PDF, DOCX, XLSX)) -> Tuple[SpendFile, Handle, Handle]:
    """Validate, write the object and add the DB row (flushed). The caller commits, then calls
    `finalize(tmp, final)`; on error it calls `discard(tmp)`, which deletes the object again."""
    try:
        mime = detect_type(data, allowed)
    except FileRejected as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    key = uuid.uuid4().hex
    backend = blobstore.configured_backend()
    row = SpendFile(storage_key=key, sha256=hashlib.sha256(data).hexdigest(), size_bytes=len(data), mime=mime,
                    original_name=clean_name(filename, mime), uploaded_by=username, blob_backend=backend)
    try:
        blobstore.store(backend).put(_bucket(), key, data, mime)
    except BlobError as exc:
        raise HTTPException(503, safe_error(exc)) from exc
    handle = Handle(backend, key)
    db.add(row)
    db.flush()
    return row, handle, handle


def finalize(tmp: Handle, final: Handle) -> None:
    """No-op: the object is written under its final key before the commit (S3 has no rename)."""


def discard(tmp: Optional[Handle]) -> None:
    if tmp is not None:
        _delete(tmp.backend, tmp.key)


def _delete(backend: str, key: str) -> None:
    try:
        blobstore.store(backend).delete(_bucket(), key)
    except BlobError as exc:
        logger.warning("blob delete failed: %s", safe_error(exc))


def remove(row: SpendFile) -> None:
    """Delete the bytes after the DB commit (already missing counts as removed; a store error is only logged)."""
    backend = row.blob_backend or "fs"
    _delete(backend, row.storage_key)
    if backend == "s3":                                  # a copy left on the volume by the migration
        _delete("fs", row.storage_key)


def disk_usage() -> dict:
    if blobstore.configured_backend() != "fs":
        return {"backend": blobstore.configured_backend()}
    d = files_dir()
    try:
        d.mkdir(parents=True, exist_ok=True)
        st = os.statvfs(d)
        return {"backend": "fs", "path": str(d), "freeBytes": st.f_bavail * st.f_frsize, "totalBytes": st.f_blocks * st.f_frsize}
    except OSError:
        return {"backend": "fs", "path": str(d), "freeBytes": None, "totalBytes": None}
