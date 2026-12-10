"""Spend attachments as packs of at most 25 MB (B-D11). A pack is a range of file ids fixed by `plan`, so it stays the
same if the DB changes between downloads. Each pack is self-contained: index.json + blobs/<sha256>."""
import hashlib
import io
import json
import zipfile
from typing import Any, Dict, List

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..shared import blobstore
from ..shared.blobstore import BlobError
from ..spend import files as spend_files
from ..spend.models import SpendFile

PACK_BYTES = 25 * 1024 * 1024
PACK_FILES = 400          # blobs + index.json stay under restore.MAX_ENTRIES
LOAD_ENTRIES = 2000       # a pack made by an older build may hold more files


def plan(db: Session, limit: int = PACK_BYTES) -> List[Dict[str, int]]:
    """Live files by id, filled up to `limit` bytes and PACK_FILES files; a file bigger than the limit gets a pack of its own."""
    packs: List[Dict[str, int]] = []
    for fid, size in db.execute(select(SpendFile.id, SpendFile.size_bytes).where(SpendFile.purged_at.is_(None)).order_by(SpendFile.id)):
        if not packs or packs[-1]["bytes"] + size > limit or packs[-1]["files"] >= PACK_FILES:
            packs.append({"part": len(packs) + 1, "firstId": fid, "lastId": fid, "files": 0, "bytes": 0})
        p = packs[-1]
        p["lastId"] = fid
        p["files"] += 1
        p["bytes"] += size
    return packs


def part(db: Session, n: int, first: int, last: int) -> bytes:
    """Zip of the live files with first <= id <= last (a plan entry). A blob that is missing or fails its sha256 is
    listed with bad=true and not written. Blobs are stored (not deflated): attachments are already compressed."""
    rows = db.query(SpendFile).filter(SpendFile.purged_at.is_(None), SpendFile.id.between(first, last)).order_by(SpendFile.id).all()
    if not rows:
        raise LookupError(n)
    index: List[Dict[str, Any]] = []
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        written = set()
        for f in rows:
            item = {"id": f.id, "sha256": f.sha256, "size": f.size_bytes, "mime": f.mime, "name": f.original_name}
            try:
                data = spend_files.read_bytes(f)
                if f.sha256 not in written:
                    z.writestr(f"blobs/{f.sha256}", data)
                    written.add(f.sha256)
            except BlobError:
                item["bad"] = True
            index.append(item)
        z.writestr("index.json", json.dumps({"part": n, "firstId": first, "lastId": last, "files": index}, ensure_ascii=False, indent=1),
                   compress_type=zipfile.ZIP_DEFLATED)
    return buf.getvalue()


def restore_part(db: Session, data: bytes) -> Dict[str, int]:
    """Load one pack into the blob store. A file is written only when its `spend_files` row exists with the same sha256
    (the configuration restore brought the rows); the row then points at the store of this install (`blob_backend`)."""
    from . import restore as R       # zip checks shared with the configuration file
    z = R._open_zip(data, LOAD_ENTRIES)
    try:
        meta = json.loads(R._read_entry(z, "index.json", R.MAX_MANIFEST))
        first, last, files = meta["firstId"], meta["lastId"], meta["files"]
        part_no = meta["part"]
        if not all(type(v) is int for v in (first, last, part_no)) or not isinstance(files, list):
            raise ValueError
    except (ValueError, KeyError, TypeError):
        raise R.RestoreError("File không phải gói đính kèm ICO (thiếu hoặc hỏng index.json).") from None
    out = {"part": part_no, "stored": 0, "already": 0, "skipped": 0, "failed": 0}
    items = [i for i in files if isinstance(i, dict) and type(i.get("id")) is int and first <= i["id"] <= last]
    out["skipped"] += len(files) - len(items)
    rows = {r.id: r for r in db.query(SpendFile).filter(SpendFile.id.in_([i["id"] for i in items]))} if items else {}
    backend = blobstore.configured_backend()
    for it in items:
        row, sha = rows.get(it["id"]), it.get("sha256")
        if it.get("bad") or row is None or row.sha256 != sha:
            out["skipped" if not it.get("bad") else "failed"] += 1
            continue
        try:
            spend_files.read_bytes(row)
            out["already"] += 1
            continue
        except BlobError:
            pass
        body = R._read_entry(z, f"blobs/{sha}")
        if hashlib.sha256(body).hexdigest() != sha:       # missing entry reads as b"" → fails the check too
            out["failed"] += 1
            continue
        try:
            blobstore.store(backend).put(spend_files._bucket(), row.storage_key, body, row.mime)
        except BlobError:
            out["failed"] += 1
            continue
        row.blob_backend = backend
        out["stored"] += 1
    db.commit()
    return out
