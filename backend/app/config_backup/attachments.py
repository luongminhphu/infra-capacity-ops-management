"""Spend attachments as packs of at most 25 MB (B-D11). A pack is a range of file ids fixed by `plan`, so it stays the
same if the DB changes between downloads. Each pack is self-contained: index.json + blobs/<sha256>."""
import io
import json
import zipfile
from typing import Any, Dict, List

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..shared.blobstore import BlobError
from ..spend import files as spend_files
from ..spend.models import SpendFile

PACK_BYTES = 25 * 1024 * 1024


def plan(db: Session, limit: int = PACK_BYTES) -> List[Dict[str, int]]:
    """Live files by id, filled up to `limit`; a file bigger than the limit gets a pack of its own."""
    packs: List[Dict[str, int]] = []
    for fid, size in db.execute(select(SpendFile.id, SpendFile.size_bytes).where(SpendFile.purged_at.is_(None)).order_by(SpendFile.id)):
        if not packs or packs[-1]["bytes"] + size > limit:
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
