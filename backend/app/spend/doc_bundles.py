"""Hồ sơ chứng từ — pure parts: document categories, page-range check, merging of AI batches (no DB, no PDF)."""
from .models import DOC_CATEGORIES

CATEGORIES = dict(zip(DOC_CATEGORIES, (
    "Đề nghị thanh toán", "Hợp đồng", "Phụ lục hợp đồng", "Hóa đơn", "Phiếu bảo hành", "Warranty (hãng)",
    "CO", "CQ", "Biên bản bàn giao", "Chứng nhận dịch vụ / nghiệm thu", "Báo giá", "Khác")))


def validate_segments(segments, page_count: int) -> list[str]:
    """Vietnamese errors for segments [{pageFrom, pageTo}] that do not cover 1..page_count exactly once."""
    errors, expected = [], 1
    for s in sorted(segments, key=lambda s: (s["pageFrom"], s["pageTo"])):
        a, b = s["pageFrom"], s["pageTo"]
        if a < 1 or b < a or b > page_count:
            errors.append(f"Trang {a}-{b} nằm ngoài phạm vi 1-{page_count}")
            continue
        if a < expected:
            errors.append(f"Trang {a}-{min(b, expected - 1)} bị chồng giữa hai tài liệu")
        elif a > expected:
            errors.append(f"Trang {expected}-{a - 1} chưa thuộc tài liệu nào")
        expected = max(expected, b + 1)
    if expected <= page_count and not any(e.startswith("Trang") and "nằm ngoài" in e for e in errors):
        errors.append(f"Trang {expected}-{page_count} chưa thuộc tài liệu nào")
    return errors


def merge_batches(batches) -> list[dict]:
    """Join per-batch AI segments into one list. `batches` = [(first_page, segments)], segments with batch-relative
    pageFrom / pageTo (1-based) and optional continuesPrevious; consecutive batches share one or more overlap pages.
    A segment is glued to the previous batch's last segment only when it starts on the overlap, has
    continuesPrevious or the same docNumber, and the category matches; a segment wholly inside the overlap is dropped
    when it just repeats the previous last segment."""
    out: list[dict] = []
    for first, segs in batches:
        for i, s in enumerate(segs):
            seg = {**s, "pageFrom": s["pageFrom"] + first - 1, "pageTo": s["pageTo"] + first - 1}
            prev = out[-1] if out else None
            if prev is not None and i == 0:
                same_num = bool(seg.get("docNumber")) and seg.get("docNumber") == prev.get("docNumber")
                if seg["pageFrom"] <= prev["pageTo"]:        # starts on the overlap page(s)
                    if seg["category"] == prev["category"] and (seg.get("continuesPrevious") or same_num):
                        prev["pageTo"] = max(prev["pageTo"], seg["pageTo"])
                        continue
                    seg["pageFrom"] = prev["pageTo"] + 1       # different document: the overlap page belongs to prev
                    if seg["pageFrom"] > seg["pageTo"]:
                        continue
                elif seg.get("continuesPrevious") and seg["category"] == prev["category"]:
                    prev["pageTo"] = seg["pageTo"]
                    continue
            out.append(seg)
    return out


# ================================================================ DB part (router calls these)
import datetime as dt  # noqa: E402
import json  # noqa: E402
import logging  # noqa: E402
from typing import Any, Dict, List, Optional  # noqa: E402

from fastapi import HTTPException  # noqa: E402
from sqlalchemy import or_, update  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from ..models import User  # noqa: E402
from ..shared import blobstore, pdf_sandbox  # noqa: E402
from ..shared.blobstore import BlobError, BlobNotFound, safe_error  # noqa: E402
from ..shared.identity import norm_serial  # noqa: E402
from ..shared.text import parse_number  # noqa: E402
from . import codes, files, fiscal, service  # noqa: E402
from . import settings as spend_settings  # noqa: E402
from .models import (  # noqa: E402
    DOC_CONFIDENCE, DOC_LINK_COLS, CapexProject, Contract, ContractPayment, DocBundle, DocItem, DocLink, OpexItem, RenovationProject, SpendFile,
)

logger = logging.getLogger("vco.spend.docs")
THUMB_SIZES = {"s": 160, "l": 900}
STALE_ANALYZING = dt.timedelta(minutes=15)
EDITABLE = ("uploaded", "review", "split", "failed")
LINK_KINDS = dict(zip(("project", "contract", "payment", "capex", "opex"), DOC_LINK_COLS))
MAX_SERIALS = 50


def thumb_key(storage_key: str, page: int, size: int) -> str:
    """Per scan file (SpendFile.storage_key is unique per upload), so two bundles never share or delete each other's images."""
    return f"thumbs/{storage_key}/{page}-{size}"


def read_file(row: SpendFile) -> bytes:
    try:
        return files.read_bytes(row)
    except BlobError as exc:
        raise HTTPException(404 if isinstance(exc, BlobNotFound) else 503, safe_error(exc)) from exc


def status_of(b: DocBundle) -> str:
    """A bundle stuck in `analyzing` for over 15 minutes counts as failed (the thread died with its pod)."""
    if b.status == "analyzing" and (b.analyzing_at is None or dt.datetime.utcnow() - b.analyzing_at > STALE_ANALYZING):
        return "failed"
    return b.status


def match_lines(category: str, lines) -> list:
    """Checklist lines still without a file whose name matches the category label (a hint, never automatic)."""
    label = service.norm_name(CATEGORIES[category])
    return [d for d in lines if not d.file_id and (label in service.norm_name(d.name) or service.norm_name(d.name) in label)]


def get(db: Session, code: str) -> DocBundle:
    b = db.query(DocBundle).filter(DocBundle.code == code).first()
    if not b:
        raise HTTPException(404, f"Không tìm thấy hồ sơ chứng từ {code}.")
    return b


def _touch(db: Session, b: DocBundle, user: User, expected: Any = None) -> None:
    service.bump_version(db, b, expected)
    b.updated_at, b.updated_by = dt.datetime.utcnow(), user.username


def _active(db: Session, b: DocBundle):
    return db.query(DocItem).filter(DocItem.bundle_id == b.id, DocItem.superseded_at.is_(None))


# ---------------------------------------------------------------- create
def _put_thumbs(row: SpendFile, thumbs) -> List[str]:
    keys: List[str] = []
    try:
        for n, page in enumerate(thumbs, 1):
            for size, img in zip(THUMB_SIZES.values(), page):
                key = thumb_key(row.storage_key, n, size)
                blobstore.store(row.blob_backend or "fs").put(files._bucket(), key, img, "image/jpeg")
                keys.append(key)
    except BlobError:
        drop_thumbs(row.blob_backend or "fs", keys)
        raise
    return keys


def create(db: Session, user: User, request, data: bytes, filename: Optional[str], title: Optional[str],
           links: Optional[list]) -> DocBundle:
    """Store the scan, render both thumbnail sizes once (child process) and add the bundle as `uploaded`."""
    try:
        files.detect_type(data, (files.PDF,))
    except files.FileRejected as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    try:
        thumbs = pdf_sandbox.render_thumbs(data, tuple(THUMB_SIZES.values()))
    except pdf_sandbox.PdfSandboxError as exc:
        raise HTTPException(422, f"{exc} Mở file bằng trình đọc PDF rồi lưu lại thành file mới.") from exc
    row, tmp, final = files.store(db, data, filename, user.username, allowed=(files.PDF,))
    written: List[str] = []
    try:
        written = _put_thumbs(row, thumbs)
        cfg = spend_settings.load(db)
        b = DocBundle(code=codes.next_code(db, "doc_bundle", fiscal.fiscal_year(fiscal.today_vn(), cfg.fiscal_start_month)),
                      title=service._text(title, "tiêu đề", 255) or files.clean_name(filename, files.PDF)[:-4][:255] or "Hồ sơ chứng từ",
                      file_id=row.id, page_count=len(thumbs), status="uploaded", row_version=1, created_by=user.username)
        db.add(b)
        db.flush()
        if links:
            _set_links(db, b, links, user)
        service.audit(db, user, request, "spend.docs.create", code=b.code, pages=b.page_count, sha256=row.sha256)
        db.commit()
        files.finalize(tmp, final)
    except Exception:
        db.rollback()
        files.discard(tmp)
        drop_thumbs(row.blob_backend or "fs", written)
        raise
    return b


def drop_thumbs(backend: str, keys) -> None:
    for k in keys:
        for b in files.backends_of(backend):
            blobstore.delete_quiet(b, files._bucket(), k)


def thumb(db: Session, b: DocBundle, page: int, size: int) -> bytes:
    """The stored image; when the blob is gone (volume restored without thumbnails) render them again from the scan."""
    if not 1 <= page <= b.page_count:
        raise HTTPException(404, "Không có trang này.")
    row = db.get(SpendFile, b.file_id)
    key = thumb_key(row.storage_key, page, size)
    try:
        return blobstore.store(row.blob_backend or "fs").get(files._bucket(), key)
    except BlobNotFound:
        pass
    except BlobError as exc:
        raise HTTPException(503, safe_error(exc)) from exc
    try:
        thumbs = pdf_sandbox.render_thumbs(read_file(row), tuple(THUMB_SIZES.values()))
        _put_thumbs(row, thumbs)
    except pdf_sandbox.PdfSandboxError as exc:
        raise HTTPException(422, str(exc)) from exc
    except BlobError as exc:
        raise HTTPException(503, safe_error(exc)) from exc
    return thumbs[page - 1][list(THUMB_SIZES.values()).index(size)]


# ---------------------------------------------------------------- items
def item_fields(d: Any, max_serials: int = MAX_SERIALS) -> Dict[str, Any]:
    """The DB column values of one document typed by a person (or read by AI), validated — shared by bundle items and project documents."""
    if not isinstance(d, dict):
        raise HTTPException(400, "Dòng tài liệu không hợp lệ.")
    cat = d.get("category")
    if cat not in CATEGORIES:
        raise HTTPException(400, f"Loại tài liệu không hợp lệ: {cat}")
    serials = d.get("serials") or []
    if isinstance(serials, list):       # one entry per norm_serial key, first spelling kept, before the count limit
        if any(x is not None and not isinstance(x, (str, int)) for x in serials):
            raise HTTPException(400, "Serial phải là chuỗi.")
        seen: Dict[str, str] = {}
        for x in (str(x).strip() for x in serials if x is not None):
            if x:
                seen.setdefault(norm_serial(x) or x, x)
        serials = list(seen.values())
    if not isinstance(serials, list) or len(serials) > max_serials:
        raise HTTPException(400, f"Số serial phải là danh sách tối đa {max_serials} mục.")
    amount = d.get("amount")
    if isinstance(amount, str) and (num := parse_number(amount)) is not None:      # vi-VN "412.000.000" / "1.234,5"
        amount = str(num)
    conf, src = d.get("confidence"), d.get("source")
    return {
        "category": cat,
        "title": service._text(d.get("title"), "tiêu đề tài liệu", 255),
        "doc_number": service._text(d.get("docNumber"), "số tài liệu", 100),
        "issued_on": service._date(d["issuedOn"], "Ngày tài liệu") if d.get("issuedOn") else None,
        "vendor_name": service._text(d.get("vendor"), "nhà cung cấp", 255),
        "amount": None if amount in (None, "") else service._money(amount, "Số tiền"),
        "serials": json.dumps([service._text(x, "serial", 64, required=True) for x in serials], ensure_ascii=False) if serials else None,
        "confidence": conf if conf in DOC_CONFIDENCE else "manual", "source": "ai" if src == "ai" else "manual",
    }


def _row(d: Any, page_count: int) -> Dict[str, Any]:
    """One validated item from the client (or AI): DB column values + the page range used by `validate_segments`."""
    fields = item_fields(d)
    try:
        a, b = int(d["pageFrom"]), int(d["pageTo"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(400, "Thiếu khoảng trang của tài liệu.") from None
    return {"pageFrom": a, "pageTo": b, **fields}


def replace_items(db: Session, b: DocBundle, rows: List[Dict[str, Any]], user: User) -> None:
    """Make `rows` the current items. A split item whose pages + category are unchanged keeps its file; any other split
    item is marked superseded (its file stays as history); items that were never split are deleted."""
    errors = validate_segments(rows, b.page_count)
    if errors:
        raise HTTPException(422, "; ".join(errors))
    old = _active(db, b).all()
    keep = {(i.page_from, i.page_to, i.category): i for i in old if i.file_id}
    wanted = {(r["pageFrom"], r["pageTo"], r["category"]) for r in rows}
    now = dt.datetime.utcnow()
    for i in old:
        if not i.file_id:
            db.delete(i)
        elif (i.page_from, i.page_to, i.category) not in wanted:
            i.superseded_at = now
            keep.pop((i.page_from, i.page_to, i.category))
    for i in keep.values():
        i.seq = -i.id                       # free the seq numbers before they are reassigned
    db.flush()
    for seq, r in enumerate(sorted(rows, key=lambda r: r["pageFrom"]), 1):
        cols = {k: v for k, v in r.items() if k not in ("pageFrom", "pageTo")}
        it = keep.get((r["pageFrom"], r["pageTo"], r["category"]))
        if it is not None:
            it.seq = seq
            for k, v in cols.items():
                setattr(it, k, v)
        else:
            db.add(DocItem(bundle_id=b.id, seq=seq, page_from=r["pageFrom"], page_to=r["pageTo"], created_by=user.username, **cols))
    db.flush()


def save_items(db: Session, user: User, request, b: DocBundle, items: Any, expected: Any = None) -> None:
    if status_of(b) not in EDITABLE:
        raise HTTPException(409, "Hồ sơ đang phân tích — chưa sửa được tài liệu.")
    if not isinstance(items, list) or not 1 <= len(items) <= b.page_count:
        raise HTTPException(400, "Danh sách tài liệu không hợp lệ.")
    _touch(db, b, user, expected)
    replace_items(db, b, [_row(d, b.page_count) for d in items], user)
    b.status = "review"       # a split bundle no longer matches its files until it is split again
    service.audit(db, user, request, "spend.docs.items", code=b.code, count=len(items))
    db.commit()


# ---------------------------------------------------------------- analyze (background thread)
def claim_analysis(db: Session, b: DocBundle, user: User, request) -> dt.datetime:
    """uploaded | review | failed (or analyzing for over 15 minutes) -> analyzing, by one conditional UPDATE: of two
    concurrent requests only one gets rowcount 1. Returns the token (`analyzing_at`) the thread must present to write."""
    now = dt.datetime.utcnow()
    res = db.execute(update(DocBundle).where(
        DocBundle.id == b.id,
        (DocBundle.status.in_(("uploaded", "review", "failed")))
        | ((DocBundle.status == "analyzing") & ((DocBundle.analyzing_at.is_(None)) | (DocBundle.analyzing_at < now - STALE_ANALYZING)))
    ).values(status="analyzing", analyzing_at=now, row_version=DocBundle.row_version + 1, updated_at=now, updated_by=user.username))
    if res.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Hồ sơ đang được phân tích hoặc đã tách — không phân tích lại được.")
    service.audit(db, user, request, "spend.docs.analyze", code=b.code)
    db.commit()
    return now


def cancel_analysis(db: Session, b: DocBundle, user: User, request) -> None:
    """analyzing -> review, items kept; the running thread no longer matches the token and drops its result."""
    now = dt.datetime.utcnow()
    res = db.execute(update(DocBundle).where(DocBundle.id == b.id, DocBundle.status == "analyzing").values(
        status="review", analyzing_at=None, analyze_note="Đã huỷ phân tích.", row_version=DocBundle.row_version + 1,
        updated_at=now, updated_by=user.username))
    if res.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Hồ sơ không đang được phân tích.")
    service.audit(db, user, request, "spend.docs.analyze_cancel", code=b.code)
    db.commit()


def _finish(db: Session, bundle_id: int, token: dt.datetime, status: str, note: Optional[str]) -> bool:
    """Write the end state only while this thread still owns the analysis (status analyzing AND same token)."""
    res = db.execute(update(DocBundle).where(
        DocBundle.id == bundle_id, DocBundle.status == "analyzing", DocBundle.analyzing_at == token,
    ).values(status=status, analyzing_at=None, analyze_note=(note or "")[:500] or None,
             row_version=DocBundle.row_version + 1, updated_at=dt.datetime.utcnow()))
    return res.rowcount == 1


def _fallback(n: int) -> List[Dict[str, Any]]:
    return [{"pageFrom": 1, "pageTo": n, "category": "other", "confidence": "low", "source": "ai"}]


_AI_OPTIONAL = ("title", "docNumber", "issuedOn", "vendor", "amount", "serials")


def _ai_row(s: Any, n: int) -> Optional[Dict[str, Any]]:
    """An AI segment with the fields that fail validation dropped one by one; None when pages / category are unusable."""
    if not isinstance(s, dict):
        return None
    base = {**{k: s.get(k) for k in ("pageFrom", "pageTo", "category", "confidence")}, "source": "ai"}
    try:
        row = _row(base, n)
    except HTTPException:
        return None
    if not 1 <= row["pageFrom"] <= row["pageTo"] <= n:
        return None
    good = {}
    for k in _AI_OPTIONAL:
        try:
            _row({**base, k: s.get(k)}, n)
            good[k] = s.get(k)
        except HTTPException:
            pass
    return _row({**base, **good}, n)


def _subtract(a: int, b: int, occupied) -> List[tuple]:
    pieces = [(a, b)]
    for oa, ob in occupied:
        nxt = []
        for x, y in pieces:
            if ob < x or oa > y:
                nxt.append((x, y))
                continue
            if x < oa:
                nxt.append((x, oa - 1))
            if ob < y:
                nxt.append((ob + 1, y))
        pieces = nxt
    return pieces


def fit_ai_rows(fresh: List[Dict[str, Any]], kept: List[Dict[str, Any]], n: int) -> tuple:
    """AI rows cut around the manual items (and around each other, earlier wins); pages nobody covers become an `other` row.
    Returns (rows, adjusted) — `adjusted` when anything was cut or filled."""
    occupied = sorted((k["pageFrom"], k["pageTo"]) for k in kept)
    out, adjusted = [], False
    for r in sorted(fresh, key=lambda r: (r["pageFrom"], r["pageTo"])):
        pieces = _subtract(r["pageFrom"], r["pageTo"], occupied)
        adjusted = adjusted or pieces != [(r["pageFrom"], r["pageTo"])]
        for a, b in pieces:
            out.append({**r, "pageFrom": a, "pageTo": b})
            occupied.append((a, b))
    pos = 1
    for a, b in sorted(occupied):
        if a > pos:
            out.append(_row({**_fallback(n)[0], "pageFrom": pos, "pageTo": a - 1}, n))
            adjusted = True
        pos = max(pos, b + 1)
    if pos <= n:
        out.append(_row({**_fallback(n)[0], "pageFrom": pos, "pageTo": n}, n))
        adjusted = True
    return out, adjusted


def run_analysis(bundle_id: int, username: str, token: dt.datetime) -> Optional[Dict[str, int]]:
    """Thread body: ask doc_ai for the segments (AI off / failed -> one `other` segment to split by hand), keep manual
    items and replace only the AI ones. Every write needs `token` (see `_finish`): a cancelled or superseded run writes
    nothing. Returns counters for job_runs, None on failure."""
    from ..database import SessionLocal
    from . import doc_ai
    with SessionLocal() as db:
        try:
            b = db.get(DocBundle, bundle_id)
            user = db.query(User).filter_by(username=username).first()
            ai_on = bool(doc_ai.enabled(db))
            segs, note = _fallback(b.page_count), "AI chưa bật cho Hồ sơ chứng từ — chia tay các tài liệu."
            if ai_on:
                segs, note = doc_ai.analyze(db, user, files.read_bytes(db.get(SpendFile, b.file_id)), b.page_count)
            kept = [_row(_item_dict(i), b.page_count) for i in _active(db, b).filter(DocItem.source == "manual")]
            fresh = [r for r in (_ai_row(s, b.page_count) for s in segs) if r]
            if not fresh:
                fresh, note = _fallback_rows(b.page_count), "AI trả về phân đoạn không hợp lệ — chia tay các tài liệu."
            fresh, adjusted = fit_ai_rows(fresh, kept, b.page_count)
            if adjusted and ai_on:
                note = f"{note or ''} Một số trang AI chưa phủ hết hoặc trùng bản sửa tay — kiểm tra lại.".strip()
            if not _finish(db, bundle_id, token, "review", note):
                db.rollback()
                return None
            replace_items(db, b, kept + fresh, user)
            db.commit()
            return {"pages": b.page_count, "segments": len(fresh)}
        except Exception:  # noqa: BLE001 — recorded in job_runs; the user sees "failed" and retries
            logger.exception("doc_split analysis failed for bundle %s", bundle_id)
            db.rollback()
            _finish(db, bundle_id, token, "failed", "Phân tích không thành công — thử lại hoặc chia tay.")
            db.commit()
            return None


def _fallback_rows(n: int) -> List[Dict[str, Any]]:
    return [_row(s, n) for s in _fallback(n)]


def _item_dict(i: DocItem) -> Dict[str, Any]:
    return {"pageFrom": i.page_from, "pageTo": i.page_to, "category": i.category, "title": i.title, "docNumber": i.doc_number,
            "issuedOn": i.issued_on.isoformat() if i.issued_on else None, "vendor": i.vendor_name, "amount": i.amount,
            "serials": json.loads(i.serials) if i.serials else [], "confidence": i.confidence, "source": i.source}


# ---------------------------------------------------------------- split
def split(db: Session, user: User, request, b: DocBundle, expected: Any = None) -> int:
    """Cut every item that has no file yet out of the original into its own PDF. Items whose pages + category did not
    change keep their file (see `replace_items`); replaced ones stay as history. Returns the number of NEW files."""
    if status_of(b) not in EDITABLE:
        raise HTTPException(409, "Hồ sơ đang phân tích — chưa tách được.")
    items = _active(db, b).order_by(DocItem.seq).all()
    errors = validate_segments([{"pageFrom": i.page_from, "pageTo": i.page_to} for i in items], b.page_count)
    if errors:
        raise HTTPException(422, "; ".join(errors))
    todo, parts = [i for i in items if not i.file_id], []
    if todo:
        orig = read_file(db.get(SpendFile, b.file_id))
        try:
            parts = pdf_sandbox.split(orig, [(i.page_from, i.page_to) for i in todo])
        except pdf_sandbox.PdfSandboxError as exc:
            raise HTTPException(422, str(exc)) from exc
        if sum(map(len, parts)) > 3 * len(orig) + 1024 * 1024:     # a split should never be much bigger than its source
            raise HTTPException(422, "Các file sau khi tách lớn bất thường — kiểm tra file gốc.")
    handles = []
    try:
        _touch(db, b, user, expected)
        for item, data in zip(todo, parts):
            row, tmp, final = files.store(db, data, f"{b.code}-{item.seq:02d}-{item.category}.pdf", user.username, allowed=(files.PDF,))
            handles.append((tmp, final))
            item.file_id = row.id
        b.status, b.split_at = "split", dt.datetime.utcnow()
        service.audit(db, user, request, "spend.docs.split", code=b.code, files=len(parts))
        db.commit()
        for tmp, final in handles:
            files.finalize(tmp, final)
    except Exception:
        db.rollback()
        for tmp, _ in handles:
            files.discard(tmp)
        raise
    return len(parts)


# ---------------------------------------------------------------- links
def _set_links(db: Session, b: DocBundle, links: Any, user: User) -> list:
    if not isinstance(links, list) or len(links) > 50:
        raise HTTPException(400, "Danh sách liên kết không hợp lệ.")
    models = {"project": RenovationProject, "contract": Contract, "payment": ContractPayment, "capex": CapexProject, "opex": OpexItem}
    wanted = {}
    for ln in links:
        kind, tid = (ln.get("kind"), ln.get("id")) if isinstance(ln, dict) else (None, None)
        if kind not in LINK_KINDS or isinstance(tid, bool) or not isinstance(tid, int):
            raise HTTPException(400, "Liên kết phải có kind (project / contract / payment / capex / opex) và id.")
        if db.get(models[kind], tid) is None:
            raise HTTPException(404, f"Không tìm thấy đối tượng liên kết ({kind} #{tid}).")
        wanted[(kind, tid)] = None
    db.query(DocLink).filter(DocLink.bundle_id == b.id).delete(synchronize_session=False)
    db.flush()
    db.add_all(DocLink(bundle_id=b.id, created_by=user.username, **{LINK_KINDS[k]: i}) for k, i in wanted)
    return [{"kind": k, "id": i} for k, i in wanted]


def rename(db: Session, user: User, request, b: DocBundle, title: Any, expected: Any = None) -> None:
    """Any status: the title is not part of the split files or of the analysis result."""
    new = service._text(title, "tiêu đề hồ sơ", 255, required=True)
    _touch(db, b, user, expected)
    old, b.title = b.title, new
    service.audit(db, user, request, "spend.docs.rename", code=b.code, before=old, after=new)
    db.commit()


def save_links(db: Session, user: User, request, b: DocBundle, links: Any, expected: Any = None) -> None:
    _touch(db, b, user, expected)
    normalized = _set_links(db, b, links, user)
    service.audit(db, user, request, "spend.docs.links", code=b.code, links=normalized)
    db.commit()


def autolink_contract(db: Session, user: User, request, c: Contract, p: ContractPayment, bundle_ids) -> None:
    """Add (never replace) a link bundle -> contract for bundles not yet linked to the contract (a link to the instalment alone does
    not show on the contract). Writes in the
    caller's transaction (no commit): bundles are locked first, so the existing-link check is race-free. Each new link bumps
    the bundle's row_version, so an open link editor gets 409."""
    ids = sorted({i for i in bundle_ids if i})
    if not ids:
        return
    bundles = db.query(DocBundle).filter(DocBundle.id.in_(ids)).order_by(DocBundle.id).populate_existing().with_for_update().all()
    have = {i for (i,) in db.query(DocLink.bundle_id).filter(DocLink.bundle_id.in_(ids), DocLink.contract_id == c.id)}
    for b in bundles:
        if b.id in have:
            continue
        db.add(DocLink(bundle_id=b.id, contract_id=c.id, created_by=user.username))
        _touch(db, b, user)
        service.audit(db, user, request, "spend.docs.links", code=b.code, links=[{"kind": "contract", "id": c.id}], auto=True)


def link_labels(db: Session, bundle_ids: List[int]) -> Dict[int, List[Dict[str, Any]]]:
    """{bundle id: [{kind, id, code, label}]} — one query per kind, not per link."""
    out: Dict[int, List[Dict[str, Any]]] = {i: [] for i in bundle_ids}
    if not bundle_ids:
        return out
    rows = db.query(DocLink).filter(DocLink.bundle_id.in_(bundle_ids)).order_by(DocLink.id).all()
    names: Dict[tuple, tuple] = {}
    for kind, model, col in (("project", RenovationProject, "project_id"), ("contract", Contract, "contract_id"),
                             ("capex", CapexProject, "capex_project_id"), ("opex", OpexItem, "opex_id")):
        ids = {getattr(r, col) for r in rows if getattr(r, col)}
        for o in (db.query(model).filter(model.id.in_(ids)) if ids else []):
            names[(kind, o.id)] = (o.code, getattr(o, "title", None) or getattr(o, "name", None))
    pids = {r.payment_id for r in rows if r.payment_id}
    for p, c in (db.query(ContractPayment, Contract).join(Contract, Contract.id == ContractPayment.contract_id)
                 .filter(ContractPayment.id.in_(pids)) if pids else []):
        names[("payment", p.id)] = (c.code, f"{c.code} · đợt {p.seq} — {p.title}")
    for r in rows:
        kind = next(k for k, col in LINK_KINDS.items() if getattr(r, col))
        tid = getattr(r, LINK_KINDS[kind])
        code, label = names.get((kind, tid), (None, None))
        out[r.bundle_id].append({"kind": kind, "id": tid, "code": code, "label": label})
    return out


# ---------------------------------------------------------------- output
def out(db: Session, b: DocBundle, detail: bool = True) -> Dict[str, Any]:
    st = status_of(b)
    base = {"code": b.code, "title": b.title, "status": st, "pageCount": b.page_count, "analyzeNote": b.analyze_note,
            "splitAt": service.to_iso_utc(b.split_at), "createdBy": b.created_by, "createdAt": service.to_iso_utc(b.created_at),
            "rowVersion": b.row_version}
    if not detail:
        return base
    items = _active(db, b).order_by(DocItem.seq).all()
    hist = db.query(DocItem).filter(DocItem.bundle_id == b.id, DocItem.superseded_at.isnot(None)).order_by(DocItem.superseded_at.desc(), DocItem.id.desc()).all()
    fl = {f.id: f for f in db.query(SpendFile).filter(SpendFile.id.in_([i.file_id for i in items + hist if i.file_id] + [b.file_id]))}

    def one(i: DocItem) -> Dict[str, Any]:
        return {"id": i.id, "seq": i.seq, "category": i.category, "categoryLabel": CATEGORIES[i.category],
                "pageFrom": i.page_from, "pageTo": i.page_to, "title": i.title, "docNumber": i.doc_number,
                "issuedOn": i.issued_on.isoformat() if i.issued_on else None, "vendor": i.vendor_name, "amount": i.amount,
                "serials": json.loads(i.serials) if i.serials else [], "confidence": i.confidence, "source": i.source,
                "file": service.file_out(fl[i.file_id]) if i.file_id in fl else None}
    return {**base, "file": service.file_out(fl[b.file_id]), "links": link_labels(db, [b.id])[b.id], "items": [one(i) for i in items],
            "history": [{**one(i), "supersededAt": service.to_iso_utc(i.superseded_at)} for i in hist]}


def linked_bundle_ids(db: Session, c: Contract, p: ContractPayment):
    """Subquery of the bundles linked to the instalment, its contract, or the contract's Opex / Capex: the only bundles whose
    split documents may go into this instalment's checklist (suggestion and bulk attach use the same scope)."""
    conds = [DocLink.payment_id == p.id, DocLink.contract_id == c.id]
    if c.opex_id:
        conds.append(DocLink.opex_id == c.opex_id)
    if c.capex_project_id:
        conds.append(DocLink.capex_project_id == c.capex_project_id)
    return db.query(DocLink.bundle_id).filter(or_(*conds))
