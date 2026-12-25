"""Kho báo cáo (super app SA6): keep a copy of each PDF report the user chose to archive.

The browser sends `X-ICO-Archive: 1` with a PDF export when "Lưu vào kho" is ticked in the report
center; ArchiveMiddleware stores the 200 `application/pdf` response of that request. The endpoint
itself already authenticated the user, so a response only exists when they were allowed to export it.
Reading back keeps the same boundary: spend PDFs need a spend role, disabled modules are hidden."""
import datetime as dt
import hashlib
import logging
import re
from typing import Any, Dict, Optional, Tuple
from urllib.parse import parse_qsl, unquote, urlencode

from sqlalchemy.orm import Session

from . import retention_policy
from .config import get_settings
from .database import SessionLocal
from .models import ReportArchive, User
from .shared import blobstore

logger = logging.getLogger("vco.report_archive")

HEADER = "x-ico-archive"
MAX_BYTES = 25 * 1024 * 1024
MAX_ROWS = 1000                     # listing cap
MAX_PER_USER = 100                  # each user's oldest copies are trimmed beyond this (never other users')
# Only exports declared archivable in exports.EXPORTS are kept. The scope is the minimum right to READ
# the copy and comes from the export's own role: "spend" = spend viewer, "admin" = admins only.
from . import exports as _exports  # noqa: E402

KINDS = [(e["rx"], e["group"], _exports.GROUP_LABELS[e["group"]], e["feature"], "spend" if (e["role"] or "").startswith("spend:") else "admin" if e["area"] == "audit" else "general", e["area"])
         for e in _exports.EXPORTS if e["archive"]]
_KIND_RX = [(re.compile(rx), k, s, a) for rx, k, _, _, s, a in KINDS]
KIND_LABELS = {k: lbl for _, k, lbl, _, _, _ in KINDS}
KIND_FEATURE = {k: f for _, k, _, f, _, _ in KINDS}


def _area_text(area) -> str:
    """Area of an export as stored: "a+b" = all of them, "a|b" = any."""
    return "+".join(sorted(area)) if isinstance(area, frozenset) else "|".join(area) if isinstance(area, tuple) else area


_PRICED = re.compile(r"ICO_(Showback|License)_")          # reports that carry Opex / Capex totals or unit prices

# A copy saved before the column `area` existed: every area its group ("kind") can hold is needed.
KIND_AREAS = {k: frozenset(a for x in KINDS if x[1] == k and x[4] == "general" for a in re.split(r"[+|]", _area_text(x[5])) if a != "*") for k in KIND_LABELS}


def _areas_ok(row: ReportArchive, user: User) -> bool:
    from .access import can_open
    if row.scope == "admin":
        return can_open(user, "audit")
    if row.scope == "spend":                              # require_spend decides, as on the page
        return True
    if not row.area:
        return can_open(user, KIND_AREAS[row.kind])
    return can_open(user, tuple(row.area.split("|")) if "|" in row.area else row.area if row.area == "*" else frozenset(row.area.split("+")))


_SECRET_PARAM = re.compile(r"(token|key|secret|password|logo)", re.IGNORECASE)


def _match(path: str) -> Optional[Tuple[str, str, str]]:
    """(kind, scope, area) of an archivable report route, None for anything else (files, archive downloads…)."""
    return next(((k, s, _area_text(a)) for rx, k, s, a in _KIND_RX if rx.match(path)), None)


def kind_of(path: str) -> Optional[Tuple[str, str]]:
    m = _match(path)
    return m[:2] if m else None


def _filename(content_disposition: str, path: str) -> str:
    m = re.search(r"filename\*=UTF-8''([^;]+)", content_disposition or "") or re.search(r'filename="?([^";]+)"?', content_disposition or "")
    name = unquote(m.group(1)) if m else path.rstrip("/").rsplit("/", 1)[-1] + ".pdf"
    name = re.sub(r"[\x00-\x1f/\\]", "_", name).strip()[:200] or "bao-cao.pdf"
    return name if name.lower().endswith(".pdf") else name + ".pdf"


def _bucket() -> str:
    return get_settings().s3_bucket_reports


def content_of(row: ReportArchive) -> bytes:
    """The PDF: from the object store when the row has one and it is intact, else the DB column."""
    return blobstore.read_or(row.blob_backend or "fs", _bucket(), row.storage_key, row.sha256, lambda: row.content, "report archive")


def delete_where(db: Session, cond, chunk: int = 500) -> int:
    """Delete the rows matching `cond` (chunked, one commit per chunk), then their objects. One query per chunk, no N+1."""
    total = 0
    while True:
        rows = db.query(ReportArchive.id, ReportArchive.storage_key, ReportArchive.blob_backend).filter(cond) \
            .order_by(ReportArchive.id).limit(chunk).all()
        if not rows:
            return total
        total += db.query(ReportArchive).filter(ReportArchive.id.in_([r.id for r in rows])).delete(synchronize_session=False)
        db.commit()
        for r in rows:
            blobstore.delete_quiet(r.blob_backend, _bucket(), r.storage_key)
        if len(rows) < chunk:
            return total


def save(username: str, path: str, query: str, content_disposition: str, body: bytes, now: Optional[dt.datetime] = None) -> Optional[int]:
    """Store one archived PDF (own DB session; runs in a worker thread). Returns its id."""
    ks = _match(path)
    if ks is None or not body.startswith(b"%PDF") or len(body) > MAX_BYTES:
        return None
    kind, scope, area = ks
    now = now or dt.datetime.utcnow()
    digest = hashlib.sha256(body).hexdigest()
    fname = _filename(content_disposition, path)
    params = urlencode([(k, v[:100]) for k, v in parse_qsl(query or "", keep_blank_values=False) if not _SECRET_PARAM.search(k)][:30])[:1000]
    db = SessionLocal()
    key = backend = None
    try:
        try:
            if db.query(ReportArchive.id).filter(ReportArchive.created_by == username, ReportArchive.sha256 == digest).first():
                return None                                      # same bytes already archived by this user
            key = blobstore.report_key("archive")
            backend = blobstore.put_quiet(_bucket(), key, body, "application/pdf")
            row = ReportArchive(kind=kind, scope=scope, area=area,
                                title=f"{KIND_LABELS[kind]} — {fname[:-4]}"[:255], filename=fname, params=params or None,
                                size_bytes=len(body), sha256=digest, content=body,
                                created_by=username, created_at=now,
                                storage_key=key if backend else None, blob_backend=backend)
            db.add(row)
            db.commit()
            row_id = row.id
        except Exception:  # noqa: BLE001 — archiving must never break the download
            db.rollback()
            blobstore.delete_quiet(backend, _bucket(), key)
            logger.exception("report archive failed")
            return None
        try:
            delete_where(db, ReportArchive.created_at < retention_policy.cutoff_of(db, "report_archive", now))
            keep = [i for (i,) in db.query(ReportArchive.id).filter(ReportArchive.created_by == username)
                    .order_by(ReportArchive.created_at.desc(), ReportArchive.id.desc()).limit(MAX_PER_USER)]
            delete_where(db, (ReportArchive.created_by == username) & ReportArchive.id.notin_(keep))
        except Exception:  # noqa: BLE001 — the copy is saved; trimming is retried by the next save / purge
            db.rollback()
            logger.exception("report archive trim failed")
        return row_id
    finally:
        db.close()


def can_read(row: ReportArchive, user: User, features: Dict[str, bool]) -> bool:
    from .spend.roles import has_role
    if row.kind not in KIND_LABELS:
        return False
    feat = KIND_FEATURE.get(row.kind)
    if feat and features.get(feat) is False:
        return False
    if row.scope == "spend":
        return has_role(user, "viewer")
    # money printed for a Chi phí reader stays with them; the exporter keeps their own copy (rendered with their own rights)
    if _PRICED.match(row.filename) and not has_role(user, "viewer") and (row.area is None or row.created_by != user.username):
        return False
    return _areas_ok(row, user)


def out(row: ReportArchive) -> Dict[str, Any]:
    from .timeutil import to_iso_utc
    return {"id": row.id, "kind": row.kind, "kindLabel": KIND_LABELS.get(row.kind, row.kind), "title": row.title,
            "filename": row.filename, "params": row.params, "sizeBytes": row.size_bytes, "sha256": row.sha256,
            "createdBy": row.created_by, "createdAt": to_iso_utc(row.created_at)}


class ArchiveMiddleware:
    """Pure ASGI middleware: tees the body of an opted-in PDF response, then stores it."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            return await self.app(scope, receive, send)
        headers = {k.decode().lower(): v.decode("latin-1") for k, v in scope.get("headers") or []}
        if headers.get(HEADER) != "1" or kind_of(scope["path"]) is None:
            return await self.app(scope, receive, send)
        state = {"pdf": False, "status": 0, "cd": "", "chunks": [], "size": 0}

        async def tee(message):
            if message["type"] == "http.response.start":
                h = {k.decode().lower(): v.decode("latin-1") for k, v in message.get("headers") or []}
                state.update(status=message["status"], pdf=h.get("content-type", "").startswith("application/pdf"),
                             cd=h.get("content-disposition", ""))
            elif message["type"] == "http.response.body" and state["pdf"] and state["status"] == 200:
                chunk = message.get("body") or b""
                state["size"] += len(chunk)
                if state["size"] <= MAX_BYTES:
                    state["chunks"].append(chunk)
                await send(message)
                if not message.get("more_body"):
                    try:
                        await self._store(scope, state)          # after the user has the file
                    except Exception:  # noqa: BLE001 — never break a finished response
                        logger.exception("report archive failed")
                return
            await send(message)
        await self.app(scope, receive, tee)

    @staticmethod
    async def _store(scope, state):
        from starlette.concurrency import run_in_threadpool
        from starlette.requests import Request

        from .security import COOKIE_NAME, decode_access_token
        if state["size"] > MAX_BYTES:
            return
        cookie = Request(scope).cookies.get(COOKIE_NAME)
        username = decode_access_token(cookie) if cookie else None
        if not username:
            return
        await run_in_threadpool(save, username, scope["path"], scope.get("query_string", b"").decode("latin-1"),
                                state["cd"], b"".join(state["chunks"]))
