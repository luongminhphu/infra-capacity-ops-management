"""What a report prints about itself. `frame(report_key)` is read by the renderers in the main process (they have no session), so the
register and the logo are cached 60 s per pod; the result is a plain dict that can be passed to a worker process."""
import logging
import re
import threading
import time
from typing import Any, Dict, List, Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import data_access
from ..database import SessionLocal
from .models import ControlledDocument
from .registry import CLASSIFICATIONS, DEFAULT_CLASSIFICATION, DEFAULT_VERSION, DEFAULTS

log = logging.getLogger(__name__)
TTL = 60
CODE_RX = re.compile(r"[A-Z0-9][A-Z0-9./-]{0,39}")
VERSION_RX = re.compile(r"\d{1,3}(\.\d{1,3}){0,2}")
MAX_SIGNERS, MAX_ROLE = 4, 60

_lock = threading.Lock()
_cache: Dict[str, Any] = {"until": 0.0, "docs": None, "logo": None, "gen": 0}


class CodeTaken(ValueError):
    """The code belongs to another document (HTTP 409)."""


def listing(db: Session) -> List[Dict[str, Any]]:
    """Every document: the defaults with the administrator's edits on top, then the ones added by hand."""
    rows = db.query(ControlledDocument).order_by(ControlledDocument.id).all()
    mine = {r.report_key: r for r in rows if r.report_key}
    used = {r.code for r in rows if r.code}
    out = []
    for key, d in DEFAULTS.items():
        r = mine.get(key)
        # an administrator's code wins over the default of another report
        out.append(_out(r) if r else {**_default(key), "code": None if d.code in used else d.code})
    return out + [_out(r) for r in rows if r.report_key not in DEFAULTS]


def _default(key: str) -> Dict[str, Any]:
    d = DEFAULTS[key]
    return {"id": None, "reportKey": key, "title": d.title, "code": d.code, "version": DEFAULT_VERSION, "classification": d.classification,
            "signers": _signers(key), "edited": False}


def _signers(key: Optional[str], stored: Optional[str] = None) -> Optional[List[str]]:
    """Roles that sign the report; [] = no block, None = this document cannot carry one."""
    default = DEFAULTS[key].signers if key in DEFAULTS else None
    if default is None or stored is None:
        return None if default is None else list(default)
    return [s for s in stored.split(" | ") if s]


def _clean_signers(key: str, roles: List[str]) -> Optional[str]:
    """The stored text of the roles; None = the default."""
    if DEFAULTS[key].signers is None:
        raise ValueError("Báo cáo này không có ô ký để sửa.")
    out = [r for r in (" ".join(r.replace("|", " ").split()) for r in roles) if r]
    if len(out) > MAX_SIGNERS or any(len(r) > MAX_ROLE for r in out):
        raise ValueError(f"Ô ký: tối đa {MAX_SIGNERS} vai trò, mỗi vai trò tối đa {MAX_ROLE} ký tự.")
    return None if tuple(out) == DEFAULTS[key].signers else " | ".join(out)


def _out(r: ControlledDocument) -> Dict[str, Any]:
    return {"id": r.id, "reportKey": r.report_key, "title": DEFAULTS[r.report_key].title if r.report_key in DEFAULTS else r.title, "code": r.code, "version": r.version,
            "classification": r.classification, "signers": _signers(r.report_key, r.signers), "edited": True}


def clean_code(v: Any) -> Optional[str]:
    """Upper-case document code or None; the same rule for ICO's reports and the ISO register."""
    code = str(v or "").strip().upper() or None
    if code and not CODE_RX.fullmatch(code):
        raise ValueError("Mã tài liệu gồm chữ không dấu, số, dấu gạch nối, chấm, gạch chéo; tối đa 40 ký tự.")
    return code


def save(db: Session, key: str, code: Optional[str], version: str, classification: str, who: str,
         signers: Optional[List[str]] = None) -> Dict[str, Any]:
    """Write one report's row (the caller commits); a report back at its defaults keeps no row. Returns {"before", "after"}; ValueError = bad value, CodeTaken = used elsewhere.
    `signers` None = keep what is stored."""
    if key not in DEFAULTS:
        raise KeyError(key)
    code = clean_code(code)
    version = (version or "").strip()
    if not VERSION_RX.fullmatch(version):
        raise ValueError("Phiên bản có dạng 0.1 hoặc 1.0.")
    if classification not in CLASSIFICATIONS:
        raise ValueError("Mức phân loại không hợp lệ.")
    docs = listing(db)
    before = next(d for d in docs if d["reportKey"] == key)
    taken = next((d for d in docs if code and d["code"] == code and d["reportKey"] != key), None)
    if taken:
        raise CodeTaken(f"Mã {code} đang dùng cho “{taken['title']}”.")
    from ..iso.models import IsoDocument          # the register of documents outside ICO shares the code space
    other = db.query(IsoDocument.title).filter(IsoDocument.code == code).first() if code else None
    if other:
        raise CodeTaken(f"Mã {code} đang dùng cho “{other.title}” ở ISO 27001 → Tài liệu.")
    row, default = db.query(ControlledDocument).filter_by(report_key=key).first(), DEFAULTS[key]
    roles = _clean_signers(key, signers) if signers is not None else row.signers if row else None
    if (code, version, classification, roles) == (default.code, DEFAULT_VERSION, default.classification, None):
        if row:
            db.delete(row)
        return {"before": before, "after": _default(key)}
    if row is None:
        row = ControlledDocument(report_key=key, title=default.title)
        db.add(row)
    row.code, row.version, row.classification, row.signers, row.updated_by = code, version, classification, roles, who
    try:
        db.flush()
    except IntegrityError:                         # another administrator took the code, or created the row, meanwhile
        db.rollback()
        raise CodeTaken("Có người vừa sửa danh mục mã. Tải lại trang rồi thử lại.")
    return {"before": before, "after": _out(row)}


def invalidate() -> None:
    """After a change of the register or the logo (other pods follow within TTL seconds)."""
    with _lock:
        _cache.update(until=0.0, gen=_cache["gen"] + 1)


def _read() -> Dict[str, Any]:
    with _lock:
        if _cache["until"] > time.monotonic():
            return dict(_cache)
        gen = _cache["gen"]
    got: Dict[str, Any] = {}
    try:                                           # outside the lock: a slow database must not queue every report behind one read
        with SessionLocal() as db:
            got = {"docs": {d["reportKey"]: d for d in listing(db) if d["reportKey"]}, "logo": data_access.logo_data_url(db)}
    except Exception:  # noqa: BLE001 — a report must come out without the register: last known values, else the defaults
        log.warning("document register unreadable, using the last read or the defaults", exc_info=True)
    with _lock:
        if gen == _cache["gen"]:                   # nobody saved a change while we were reading
            _cache.update(got, until=time.monotonic() + TTL)
        return {**_cache, **got}


def frame(key: Optional[str]) -> Dict[str, Any]:
    """Head and foot of one report. `key` None = a data file: a classification, no code."""
    got = _read()
    if key is None:
        return {"numbered": False, "code": None, "version": None, "classification": CLASSIFICATIONS[DEFAULT_CLASSIFICATION], "logo": got["logo"], "signers": []}
    d = (got["docs"] or {}).get(key) or _default(key)
    return {"numbered": True, "code": d["code"], "version": d["version"], "classification": CLASSIFICATIONS[d["classification"]], "logo": got["logo"],
            "signers": d["signers"] or []}
