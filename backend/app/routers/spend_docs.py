"""Hồ sơ chứng từ — one scanned PDF split into documents, linked to projects / contracts / payments / Capex.

viewer reads and downloads, editor uploads / analyzes / edits / splits / links / attaches, admin deletes.
The checklist of a payment receives a COPY of a split document, confirmed by the user line by line (never automatically)."""
import contextvars
import json
import threading
from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from .. import jobruns
from ..database import get_db
from ..downloads import attachment
from ..features import require_feature
from ..models import User
from ..pagination import paginate
from ..shared.text import like_pattern
from ..spend import doc_bundles as svc, files, service
from ..spend.models import Contract, ContractPayment, DocBundle, DocItem, DocLink, PaymentDocument, SpendFile
from ..spend.roles import require_spend
from . import spend_payments

router = APIRouter(prefix="/api/doc-bundles", tags=["spend-docs"], dependencies=[Depends(require_feature("spend"))])


def _start(fn, *args) -> None:
    """Background thread in a copy of the request context (job_runs rows carry its request id). Tests replace it."""
    threading.Thread(target=contextvars.copy_context().run, args=(fn, *args), name="doc-split", daemon=True).start()


def _analyze_job(bundle_id: int, username: str, token) -> None:
    jobruns._timed("doc_split", svc.run_analysis, (bundle_id, username, token), "error")   # not leader-only: runs in the web pod


@router.post("", summary="Tải lên hồ sơ chứng từ PDF")
async def create_bundle(request: Request, file: UploadFile = File(...), title: Optional[str] = Form(None), links: Optional[str] = Form(None),
                        user: User = Depends(require_spend("editor")), db: Session = Depends(get_db)):
    try:
        parsed = json.loads(links) if links else None
    except ValueError:
        raise HTTPException(400, "Liên kết không phải JSON hợp lệ.") from None
    data = await files.read_upload(file)
    b = await run_in_threadpool(svc.create, db, user, request, data, file.filename, title, parsed)   # PDF child process: keep the event loop free
    return svc.out(db, b)


@router.get("", summary="Danh sách hồ sơ chứng từ")
def list_bundles(response: Response, q: str = Query("", max_length=80), project_id: Optional[int] = None, contract_id: Optional[int] = None,
                 payment_id: Optional[int] = None, capex_project_id: Optional[int] = None, opex_id: Optional[int] = None, offset: int = Query(0, ge=0),
                 limit: int = Query(200, ge=1, le=1000), user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db)):
    query = db.query(DocBundle)
    for col, val in (("project_id", project_id), ("contract_id", contract_id), ("payment_id", payment_id), ("capex_project_id", capex_project_id), ("opex_id", opex_id)):
        if val is not None:
            query = query.filter(DocBundle.id.in_(db.query(DocLink.bundle_id).filter(getattr(DocLink, col) == val)))
    if q.strip():
        like = like_pattern(q.strip())
        query = query.filter(DocBundle.code.ilike(like, escape="\\") | DocBundle.title.ilike(like, escape="\\"))
    rows = paginate(query.order_by(DocBundle.id.desc()), response, offset, limit)
    counts = dict(db.query(DocItem.bundle_id, func.count(DocItem.id)).filter(DocItem.bundle_id.in_([b.id for b in rows] or [0]), DocItem.superseded_at.is_(None))
                  .group_by(DocItem.bundle_id).all())
    links = svc.link_labels(db, [b.id for b in rows])
    return {"items": [{**svc.out(db, b, detail=False), "itemCount": counts.get(b.id, 0), "links": links[b.id]} for b in rows]}


def _payment_items(db: Session, payment_id: int):
    """(payment, checklist lines, query of (item, bundle)) for the split documents linked to the payment, its contract, or the contract's Opex / Capex."""
    p = db.get(ContractPayment, payment_id)
    if p is None:
        raise HTTPException(404, "Không tìm thấy đợt thanh toán.")
    c = db.get(Contract, p.contract_id)
    conds = [DocLink.payment_id == p.id, DocLink.contract_id == p.contract_id]
    if c.opex_id:
        conds.append(DocLink.opex_id == c.opex_id)
    if c.capex_project_id:
        conds.append(DocLink.capex_project_id == c.capex_project_id)
    lines = db.query(PaymentDocument).filter_by(payment_id=p.id).order_by(PaymentDocument.sort_order, PaymentDocument.id).all()
    rows = (db.query(DocItem, DocBundle).join(DocBundle, DocBundle.id == DocItem.bundle_id)
            .filter(DocItem.bundle_id.in_(db.query(DocLink.bundle_id).filter(or_(*conds))), DocItem.superseded_at.is_(None), DocItem.file_id.isnot(None)))
    return p, lines, rows


def _line_out(d: PaymentDocument) -> Dict[str, Any]:
    return {"id": d.id, "name": d.name, "required": d.required, "hasFile": bool(d.file_id)}


@router.get("/for-payment/{payment_id}", summary="Hồ sơ chứng từ gắn với một đợt thanh toán")
def for_payment(payment_id: int, user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db)):
    """Split documents of bundles linked to the payment, its contract, or the contract's Opex / Capex — to pick into the checklist."""
    p, lines, q = _payment_items(db, payment_id)
    rows = q.order_by(DocBundle.id.desc(), DocItem.seq).all()
    names = dict(db.query(SpendFile.id, SpendFile.original_name).filter(SpendFile.id.in_([i.file_id for i, _ in rows] or [0])).all())
    return {"payment": {"id": p.id, "seq": p.seq, "status": p.status},
            "lines": [_line_out(d) for d in lines],
            "items": [{"bundleCode": b.code, "bundleTitle": b.title, "itemId": i.id, "title": i.title, "category": i.category,
                       "categoryLabel": svc.CATEGORIES[i.category], "pageFrom": i.page_from, "pageTo": i.page_to, "fileName": names.get(i.file_id),
                       "matchDocumentIds": [d.id for d in svc.match_lines(i.category, lines)]} for i, b in rows]}


@router.get("/payment-plan/{payment_id}", summary="Gợi ý ghép tài liệu đã tách vào checklist một đợt")
def payment_plan(payment_id: int, user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db)):
    """One-to-one hint for the whole checklist: each document takes the first still-empty matching line not taken before it."""
    p, lines, q = _payment_items(db, payment_id)
    rows = q.order_by(DocBundle.id, DocItem.seq).all()
    names = dict(db.query(SpendFile.id, SpendFile.original_name).filter(SpendFile.id.in_([i.file_id for i, _ in rows] or [0])).all())
    sibling = db.query(ContractPayment.id).filter_by(contract_id=p.contract_id)
    used = {h for (h,) in db.query(SpendFile.sha256).join(PaymentDocument, PaymentDocument.file_id == SpendFile.id)
            .filter(PaymentDocument.payment_id.in_(sibling))}       # already in a checklist of any instalment of the contract
    sha = dict(db.query(SpendFile.id, SpendFile.sha256).filter(SpendFile.id.in_([i.file_id for i, _ in rows] or [0])).all())
    free, pairs, unmatched, attached = list(lines), [], [], []
    for i, b in rows:
        base = {"bundle": b.code, "itemId": i.id, "title": i.title, "categoryLabel": svc.CATEGORIES[i.category]}
        if sha.get(i.file_id) in used:
            attached.append({"bundle": b.code, "itemId": i.id, "title": i.title})
            continue
        line = next(iter(svc.match_lines(i.category, free)), None)
        if line is None:
            unmatched.append({**base, "fileName": names.get(i.file_id)})
            continue
        free.remove(line)
        pairs.append({**base, "documentId": line.id, "documentName": line.name})
    return {"payment": {"id": p.id, "seq": p.seq, "status": p.status, "title": p.title}, "pairs": pairs, "unmatched": unmatched, "attached": attached,
            "filled": [d.name for d in lines if d.file_id]}


@router.get("/{code}", summary="Chi tiết một hồ sơ chứng từ")
def bundle_detail(code: str, user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db)):
    from ..spend import doc_ai
    return {**svc.out(db, svc.get(db, code)), "aiEnabled": bool(doc_ai.enabled(db))}


@router.get("/{code}/pages/{n}.png", summary="Ảnh thu nhỏ một trang của hồ sơ chứng từ")
def page_image(code: str, n: int, size: str = Query("s", pattern="^[sl]$"), user: User = Depends(require_spend("viewer")),
               db: Session = Depends(get_db)):
    """JPEG thumbnail rendered once after the upload (path keeps `.png` for the page contract)."""
    img = svc.thumb(db, svc.get(db, code), n, svc.THUMB_SIZES[size])
    return Response(img, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400, immutable"})


@router.get("/{code}/original", summary="Tải PDF gốc của hồ sơ chứng từ")
def download_original(code: str, user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db)):
    row = db.get(SpendFile, svc.get(db, code).file_id)
    return attachment(svc.read_file(row), row.original_name, row.mime)


@router.get("/{code}/items/{item_id}/file", summary="Tải PDF của một tài liệu tách từ hồ sơ")
def download_item(code: str, item_id: int, user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db)):
    row = _item_file(db, svc.get(db, code), item_id)
    return attachment(svc.read_file(row), row.original_name, row.mime)


def _item_file(db: Session, b: DocBundle, item_id: int) -> SpendFile:
    it = db.query(DocItem).filter_by(id=item_id, bundle_id=b.id).first()
    if not it:
        raise HTTPException(404, "Không tìm thấy tài liệu trong hồ sơ này.")
    row = db.get(SpendFile, it.file_id) if it.file_id else None
    if row is None:
        raise HTTPException(409, "Tài liệu này chưa được tách thành file.")
    return row


@router.post("/{code}/analyze", status_code=202, summary="Chạy AI tách hồ sơ thành từng tài liệu")
def analyze(code: str, request: Request, user: User = Depends(require_spend("editor")), db: Session = Depends(get_db)):
    b = svc.get(db, code)
    token = svc.claim_analysis(db, b, user, request)
    try:
        _start(_analyze_job, b.id, user.username, token)
    except Exception:
        db.query(DocBundle).filter_by(id=b.id, analyzing_at=token).update({"status": "failed", "analyzing_at": None})
        db.commit()
        raise
    return {"code": b.code, "status": "analyzing"}


@router.post("/{code}/analyze/cancel", summary="Huỷ phân tích AI của hồ sơ")
def cancel_analyze(code: str, request: Request, user: User = Depends(require_spend("editor")), db: Session = Depends(get_db)):
    """Stop waiting for a running analysis: back to review with the current items; the thread's result is dropped."""
    b = svc.get(db, code)
    svc.cancel_analysis(db, b, user, request)
    return svc.out(db, b)


@router.put("/{code}/items", summary="Lưu danh sách tài liệu đã tách của hồ sơ")
def put_items(code: str, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_spend("editor")),
              db: Session = Depends(get_db)):
    b = svc.get(db, code)
    svc.save_items(db, user, request, b, data.get("items"), data.get("rowVersion"))
    return svc.out(db, b)


@router.post("/{code}/split", summary="Tách hồ sơ thành các tệp theo đoạn trang")
def split(code: str, request: Request, data: Dict[str, Any] = Body(default={}), user: User = Depends(require_spend("editor")),
          db: Session = Depends(get_db)):
    b = svc.get(db, code)
    n = svc.split(db, user, request, b, data.get("rowVersion"))
    o = svc.out(db, b)
    return {**o, "files": len(o["items"]), "created": n}


@router.put("/{code}/title", summary="Đổi tiêu đề hồ sơ chứng từ")
def put_title(code: str, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_spend("editor")),
              db: Session = Depends(get_db)):
    b = svc.get(db, code)
    svc.rename(db, user, request, b, data.get("title"), data.get("rowVersion"))
    return svc.out(db, b)


@router.put("/{code}/links", summary="Lưu liên kết hồ sơ tới dự án, hợp đồng, đợt thanh toán")
def put_links(code: str, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_spend("editor")),
              db: Session = Depends(get_db)):
    b = svc.get(db, code)
    svc.save_links(db, user, request, b, data.get("links"), data.get("rowVersion"))
    return svc.out(db, b)


@router.delete("/{code}", summary="Xoá hồ sơ chứng từ")
def delete_bundle(code: str, request: Request, user: User = Depends(require_spend("admin")), db: Session = Depends(get_db)):
    """Removes the bundle, its documents, links, thumbnails and files. Copies already in a payment checklist stay."""
    b = svc.get(db, code)
    items = db.query(DocItem).filter_by(bundle_id=b.id).all()          # current + superseded (history)
    orig = db.get(SpendFile, b.file_id)
    children = db.query(SpendFile).filter(SpendFile.id.in_([i.file_id for i in items if i.file_id] or [0])).all()
    service.audit(db, user, request, "spend.docs.delete", code=b.code, pages=b.page_count, items=len(items))
    db.query(DocLink).filter_by(bundle_id=b.id).delete(synchronize_session=False)
    db.query(DocItem).filter_by(bundle_id=b.id).delete(synchronize_session=False)
    db.delete(b)
    db.flush()
    for f in (orig, *children):
        db.delete(f)
    db.commit()
    for f in (orig, *children):
        files.remove(f)
    svc.drop_thumbs(orig.blob_backend or "fs", [svc.thumb_key(orig.storage_key, n, s) for n in range(1, b.page_count + 1) for s in svc.THUMB_SIZES.values()])
    return {"deleted": code}


# ---------------------------------------------------------------- payment checklist (copy + confirm)
@router.get("/{code}/payment-suggest", summary="Gợi ý tài liệu của hồ sơ cho checklist đợt thanh toán")
def payment_suggest(code: str, payment_id: int = Query(...), user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db)):
    """Which split document could go to which checklist line of the payment — by category name only, a hint."""
    b = svc.get(db, code)
    p = db.get(ContractPayment, payment_id)
    if p is None:
        raise HTTPException(404, "Không tìm thấy đợt thanh toán.")
    lines = db.query(PaymentDocument).filter_by(payment_id=p.id).order_by(PaymentDocument.sort_order, PaymentDocument.id).all()
    out = []
    for it in db.query(DocItem).filter(DocItem.bundle_id == b.id, DocItem.superseded_at.is_(None), DocItem.file_id.isnot(None)).order_by(DocItem.seq):
        match = next(iter(svc.match_lines(it.category, lines)), None)
        out.append({"itemId": it.id, "title": it.title, "category": it.category, "categoryLabel": svc.CATEGORIES[it.category],
                    "documentId": match.id if match else None, "documentName": match.name if match else None})
    return {"payment": {"id": p.id, "seq": p.seq, "status": p.status, "title": p.title},
            "lines": [_line_out(d) for d in lines], "suggestions": out}


@router.post("/{code}/attach-to-payment", summary="Đính tài liệu của hồ sơ vào checklist đợt thanh toán")
def attach_to_payment(code: str, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_spend("editor")),
                      db: Session = Depends(get_db)):
    """Copy the bytes of a split document into a checklist line (same rules as uploading there: pending instalment only)."""
    b = svc.get(db, code)
    row = _item_file(db, b, data.get("itemId") if isinstance(data.get("itemId"), int) else -1)
    d = db.get(PaymentDocument, data.get("documentId") if isinstance(data.get("documentId"), int) else -1)
    p = db.get(ContractPayment, d.payment_id) if d else None
    if d is None or p is None:
        raise HTTPException(404, "Không tìm thấy dòng hồ sơ của đợt thanh toán.")
    c = db.get(Contract, p.contract_id)
    spend_payments.attach_bytes(db, user, request, c, p, d, svc.read_file(row), row.original_name, bundle=b.code, itemId=data["itemId"])
    return spend_payments._out(db, c)
