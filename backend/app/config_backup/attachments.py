"""Spend attachments as numbered packs of at most 25 MB (B-D11). Each pack is self-contained: index.json + blobs/<sha256>."""
import io
import json
import zipfile
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from ..shared.blobstore import BlobError
from ..spend import files as spend_files
from ..spend.models import SpendFile

PACK_BYTES = 25 * 1024 * 1024


def _groups(db: Session, limit: int) -> List[List[SpendFile]]:
    """Live files by id, filled up to `limit`; a file bigger than the limit gets a pack of its own."""
    packs: List[List[SpendFile]] = []
    size = 0
    for f in db.query(SpendFile).filter(SpendFile.purged_at.is_(None)).order_by(SpendFile.id):
        if not packs or size + f.size_bytes > limit:
            packs.append([])
            size = 0
        packs[-1].append(f)
        size += f.size_bytes
    return packs


def plan(db: Session, limit: int = PACK_BYTES) -> List[Dict[str, int]]:
    return [{"part": i, "files": len(p), "bytes": sum(f.size_bytes for f in p)} for i, p in enumerate(_groups(db, limit), 1)]


def part(db: Session, n: int, limit: int = PACK_BYTES) -> bytes:
    """Zip of pack n (1-based). A blob that is missing or fails its sha256 is listed with bad=true and not written."""
    packs = _groups(db, limit)
    if not 1 <= n <= len(packs):
        raise LookupError(n)
    index: List[Dict[str, Any]] = []
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        written = set()
        for f in packs[n - 1]:
            item = {"id": f.id, "sha256": f.sha256, "size": f.size_bytes, "mime": f.mime, "name": f.original_name}
            try:
                data = spend_files.read_bytes(f)
                if f.sha256 not in written:
                    z.writestr(f"blobs/{f.sha256}", data)
                    written.add(f.sha256)
            except BlobError:
                item["bad"] = True
            index.append(item)
        z.writestr("index.json", json.dumps({"part": n, "files": index}, ensure_ascii=False, indent=1))
    return buf.getvalue()
