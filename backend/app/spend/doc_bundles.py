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
from sqlalchemy import update  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from ..models import User  # noqa: E402
from ..shared import blobstore, pdf_sandbox  # noqa: E402
from ..shared.blobstore import BlobError  # noqa: E402
from . import codes, files, fiscal, service  # noqa: E402
from . import settings as spend_settings  # noqa: E402
from .models import (  # noqa: E402
    DOC_CONFIDENCE, DOC_LINK_COLS, CapexProject, Contract, ContractPayment, DocBundle, DocItem, DocLink, RenovationProject, SpendFile,
)

logger = logging.getLogger("vco.spend.docs")
THUMB_SIZES = {"s": 160, "l": 900}
STALE_ANALYZING = dt.timedelta(minutes=15)
EDITABLE = ("uploaded", "review", "split")
LINK_KINDS = dict(zip(("project", "contract", "payment", "capex"), DOC_LINK_COLS))
MAX_SERIALS = 50


def thumb_key(sha: str, page: int, size: int) -> str:
    return f"thumbs/{sha}/{page}-{size}"


def status_of(b: DocBundle) -> str:
    """A bundle stuck in `analyzing` for over 15 minutes counts as failed (the thread died with its pod)."""
    if b.status == "analyzing" and (b.analyzing_at is None or dt.datetime.utcnow() - b.analyzing_at > STALE_ANALYZING):
        return "failed"
    return b.status


def get(db: Session, code: str) -> DocBundle:
    b = db.query(DocBundle).filter(DocBundle.code == code).first()
    if not b:
        raise HTTPException(404, f"Không tìm thấy hồ sơ chứng từ {code}.")
    return b


def _touch(db: Session, b: DocBundle, user: User, expected: Any = None) -> None:
    service.bump_version(db, b, expected)
    b.updated_at, b.updated_by = dt.datetime.utcnow(), user.username


# ---------------------------------------------------------------- create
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
        raise HTTPException(422, str(exc)) from exc
    row, tmp, final = files.store(db, data, filename, user.username, allowed=(files.PDF,))
    written: List[str] = []
    try:
        for n, page in enumerate(thumbs, 1):
            for size, img in zip(THUMB_SIZES.values(), page):
                key = thumb_key(row.sha256, n, size)
                blobstore.store(row.blob_backend).put(files._bucket(), key, img, "image/jpeg")
                written.append(key)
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
        _drop_thumbs(row.blob_backend, written)
        raise
    return b


def _drop_thumbs(backend: str, keys) -> None:
    for k in keys:
        try:
            blobstore.store(backend).delete(files._bucket(), k)
        except BlobError:
            logger.warning("thumbnail delete failed", exc_info=True)


def thumb(db: Session, b: DocBundle, page: int, size: int) -> bytes:
    if not 1 <= page <= b.page_count:
        raise HTTPException(404, "Không có trang này.")
    row = db.get(SpendFile, b.file_id)
    try:
        return blobstore.store(row.blob_backend or "fs").get(files._bucket(), thumb_key(row.sha256, page, size))
    except BlobError as exc:
        raise HTTPException(404, "Ảnh thu nhỏ không còn trong kho.") from exc


# ---------------------------------------------------------------- items
def _row(d: Any, page_count: int) -> Dict[str, Any]:
    """One validated item from the client (or AI): DB column values + the page range used by `validate_segments`."""
    if not isinstance(d, dict):
        raise HTTPException(400, "Dòng tài liệu không hợp lệ.")
    cat = d.get("category")
    if cat not in CATEGORIES:
        raise HTTPException(400, f"Loại tài liệu không hợp lệ: {cat}")
    try:
        a, b = int(d["pageFrom"]), int(d["pageTo"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(400, "Thiếu khoảng trang của tài liệu.") from None
    serials = d.get("serials") or []
    if not isinstance(serials, list) or len(serials) > MAX_SERIALS:
        raise HTTPException(400, f"Số serial phải là danh sách tối đa {MAX_SERIALS} mục.")
    amount = d.get("amount")
    conf, src = d.get("confidence"), d.get("source")
    return {
        "pageFrom": a, "pageTo": b, "category": cat,
        "title": service._text(d.get("title"), "tiêu đề tài liệu", 255),
        "doc_number": service._text(d.get("docNumber"), "số tài liệu", 100),
        "issued_on": service._date(d["issuedOn"], "Ngày tài liệu") if d.get("issuedOn") else None,
        "vendor_name": service._text(d.get("vendor"), "nhà cung cấp", 255),
        "amount": None if amount in (None, "") else service._money(amount, "Số tiền"),
        "serials": json.dumps([service._text(x, "serial", 64, required=True) for x in serials], ensure_ascii=False) if serials else None,
        "confidence": conf if conf in DOC_CONFIDENCE else "manual", "source": "ai" if src == "ai" else "manual",
    }


def replace_items(db: Session, b: DocBundle, rows: List[Dict[str, Any]], user: User) -> None:
    errors = validate_segments(rows, b.page_count)
    if errors:
        raise HTTPException(422, "; ".join(errors))
    db.query(DocItem).filter(DocItem.bundle_id == b.id).delete(synchronize_session=False)
    db.flush()
    for seq, r in enumerate(sorted(rows, key=lambda r: r["pageFrom"]), 1):
        db.add(DocItem(bundle_id=b.id, seq=seq, page_from=r["pageFrom"], page_to=r["pageTo"], created_by=user.username,
                       **{k: v for k, v in r.items() if k not in ("pageFrom", "pageTo")}))
    db.flush()


def save_items(db: Session, user: User, request, b: DocBundle, items: Any, expected: Any = None) -> None:
    if status_of(b) not in EDITABLE:
        raise HTTPException(409, "Hồ sơ đang phân tích hoặc lỗi — chưa sửa được tài liệu.")
    if not isinstance(items, list) or not 1 <= len(items) <= b.page_count:
        raise HTTPException(400, "Danh sách tài liệu không hợp lệ.")
    _touch(db, b, user, expected)
    replace_items(db, b, [_row(d, b.page_count) for d in items], user)
    b.status = "review"       # a split bundle no longer matches its files until it is split again
    service.audit(db, user, request, "spend.docs.items", code=b.code, count=len(items))
    db.commit()


# ---------------------------------------------------------------- analyze (background thread)
def claim_analysis(db: Session, b: DocBundle, user: User, request) -> None:
    """uploaded | review | failed (or analyzing for over 15 minutes) -> analyzing, by one conditional UPDATE: of two
    concurrent requests only one gets rowcount 1."""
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


def _fallback(n: int) -> List[Dict[str, Any]]:
    return [{"pageFrom": 1, "pageTo": n, "category": "other", "confidence": "low", "source": "ai"}]


def run_analysis(bundle_id: int, username: str) -> Optional[Dict[str, int]]:
    """Thread body: ask doc_ai for the segments (AI off / failed -> one `other` segment to split by hand), keep manual
    items and replace only the AI ones. Returns counters for job_runs, None on failure."""
    from ..database import SessionLocal
    from . import doc_ai
    with SessionLocal() as db:
        b = db.get(DocBundle, bundle_id)
        try:
            user = db.query(User).filter_by(username=username).first()
            segs, note = _fallback(b.page_count), "AI chưa bật cho Hồ sơ chứng từ — chia tay các tài liệu."
            if doc_ai.enabled(db):
                segs, note = doc_ai.analyze(db, user, files.read_bytes(db.get(SpendFile, b.file_id)), b.page_count)
            kept = [_row(_item_dict(i), b.page_count) for i in db.query(DocItem).filter_by(bundle_id=b.id, source="manual")]
            try:
                fresh = [_row(s, b.page_count) for s in segs]
                fresh = [r for r in fresh if not any(k["pageFrom"] <= r["pageTo"] and r["pageFrom"] <= k["pageTo"] for k in kept)]
                bad = not kept and validate_segments(fresh, b.page_count)
            except HTTPException:
                bad = True
            if bad:
                fresh, note = [_row(s, b.page_count) for s in _fallback(b.page_count)], "AI trả về phân đoạn không hợp lệ — chia tay các tài liệu."
            db.query(DocItem).filter_by(bundle_id=b.id).delete(synchronize_session=False)
            db.flush()
            for seq, r in enumerate(sorted(kept + fresh, key=lambda r: r["pageFrom"]), 1):
                db.add(DocItem(bundle_id=b.id, seq=seq, page_from=r["pageFrom"], page_to=r["pageTo"], created_by=username,
                               **{k: v for k, v in r.items() if k not in ("pageFrom", "pageTo")}))
            b.status, b.analyze_note, b.analyzing_at = "review", (note or "")[:500] or None, None
            db.commit()
            return {"pages": b.page_count, "segments": len(fresh)}
        except Exception:  # noqa: BLE001 — recorded in job_runs; the user sees "failed" and retries
            logger.exception("doc_split analysis failed for bundle %s", bundle_id)
            db.rollback()
            db.query(DocBundle).filter_by(id=bundle_id).update({"status": "failed", "analyzing_at": None,
                                                                "analyze_note": "Phân tích không thành công — thử lại hoặc chia tay."})
            db.commit()
            return None


def _item_dict(i: DocItem) -> Dict[str, Any]:
    return {"pageFrom": i.page_from, "pageTo": i.page_to, "category": i.category, "title": i.title, "docNumber": i.doc_number,
            "issuedOn": i.issued_on.isoformat() if i.issued_on else None, "vendor": i.vendor_name, "amount": i.amount,
            "serials": json.loads(i.serials) if i.serials else [], "confidence": i.confidence, "source": i.source}


# ---------------------------------------------------------------- split
def split(db: Session, user: User, request, b: DocBundle, expected: Any = None) -> int:
    """Cut every item out of the original into its own PDF. Splitting again stores new files and points the items at
    them; the old child files stay in `spend_files` (history). Returns the number of files."""
    if status_of(b) not in EDITABLE:
        raise HTTPException(409, "Hồ sơ đang phân tích hoặc lỗi — chưa tách được.")
    items = db.query(DocItem).filter_by(bundle_id=b.id).order_by(DocItem.seq).all()
    errors = validate_segments([{"pageFrom": i.page_from, "pageTo": i.page_to} for i in items], b.page_count)
    if errors:
        raise HTTPException(422, "; ".join(errors))
    orig = files.read_bytes(db.get(SpendFile, b.file_id))
    try:
        parts = pdf_sandbox.split(orig, [(i.page_from, i.page_to) for i in items])
    except pdf_sandbox.PdfSandboxError as exc:
        raise HTTPException(422, str(exc)) from exc
    if sum(map(len, parts)) > 3 * len(orig) + 1024 * 1024:     # a split should never be much bigger than its source
        raise HTTPException(422, "Các file sau khi tách lớn bất thường — kiểm tra file gốc.")
    handles = []
    try:
        _touch(db, b, user, expected)
        for item, data in zip(items, parts):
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
def _set_links(db: Session, b: DocBundle, links: Any, user: User) -> None:
    if not isinstance(links, list) or len(links) > 50:
        raise HTTPException(400, "Danh sách liên kết không hợp lệ.")
    models = {"project": RenovationProject, "contract": Contract, "payment": ContractPayment, "capex": CapexProject}
    wanted = {}
    for ln in links:
        kind, tid = (ln.get("kind"), ln.get("id")) if isinstance(ln, dict) else (None, None)
        if kind not in LINK_KINDS or isinstance(tid, bool) or not isinstance(tid, int):
            raise HTTPException(400, "Liên kết phải có kind (project / contract / payment / capex) và id.")
        if db.get(models[kind], tid) is None:
            raise HTTPException(404, f"Không tìm thấy đối tượng liên kết ({kind} #{tid}).")
        wanted[(kind, tid)] = None
    db.query(DocLink).filter(DocLink.bundle_id == b.id).delete(synchronize_session=False)
    db.flush()
    db.add_all(DocLink(bundle_id=b.id, created_by=user.username, **{LINK_KINDS[k]: i}) for k, i in wanted)


def save_links(db: Session, user: User, request, b: DocBundle, links: Any, expected: Any = None) -> None:
    _touch(db, b, user, expected)
    _set_links(db, b, links, user)
    service.audit(db, user, request, "spend.docs.links", code=b.code, links=links)
    db.commit()


def link_labels(db: Session, bundle_ids: List[int]) -> Dict[int, List[Dict[str, Any]]]:
    """{bundle id: [{kind, id, code, label}]} — one query per kind, not per link."""
    out: Dict[int, List[Dict[str, Any]]] = {i: [] for i in bundle_ids}
    if not bundle_ids:
        return out
    rows = db.query(DocLink).filter(DocLink.bundle_id.in_(bundle_ids)).order_by(DocLink.id).all()
    names: Dict[tuple, tuple] = {}
    for kind, model, col in (("project", RenovationProject, "project_id"), ("contract", Contract, "contract_id"),
                             ("capex", CapexProject, "capex_project_id")):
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
    items = db.query(DocItem).filter_by(bundle_id=b.id).order_by(DocItem.seq).all()
    fl = {f.id: f for f in db.query(SpendFile).filter(SpendFile.id.in_([i.file_id for i in items if i.file_id] + [b.file_id]))}
    return {**base, "file": service.file_out(fl[b.file_id]), "links": link_labels(db, [b.id])[b.id],
            "items": [{"id": i.id, "seq": i.seq, "category": i.category, "categoryLabel": CATEGORIES[i.category],
                       "pageFrom": i.page_from, "pageTo": i.page_to, "title": i.title, "docNumber": i.doc_number,
                       "issuedOn": i.issued_on.isoformat() if i.issued_on else None, "vendor": i.vendor_name, "amount": i.amount,
                       "serials": json.loads(i.serials) if i.serials else [], "confidence": i.confidence, "source": i.source,
                       "file": service.file_out(fl[i.file_id]) if i.file_id in fl else None} for i in items]}
