"""Chi phí & Hợp đồng — payment instalments of a contract and their document checklist.

Rules (enforced here, never only in the UI):
* instalments and checklist are edited while the instalment is pending (editor);
* "submitted" (documents handed to accounting) only when every required document is ticked;
* "paid" is recorded by an approver; undoing a payment is admin only;
* every id in a path is looked up inside the contract named by the path (no cross-contract access).
"""
import datetime as dt
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, Depends, File, HTTPException, Query, Request, Response, UploadFile
from sqlalchemy import and_, case, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..features import require_feature
from ..models import User
from ..pagination import paginate
from ..scope import split_csv
from ..shared import money
from ..spend import budget_plan, doc_bundles, files, fiscal, payments as payment_ops, service, workflow
from ..shared.errors import bad as _bad
from ..spend.models import (
    CapexProject, Contract, ContractPayment, DocBundle, DocItem, OpexItem, PaymentDocDefault, PaymentDocument, SpendFile, SpendVendor,
)
from ..spend.roles import require_spend

router = APIRouter(prefix="/api/spend", tags=["spend-payments"], dependencies=[Depends(require_feature("spend"))])
MAX_PAYMENTS = 60
MAX_DOCS = 40


def _payment(db: Session, c: Contract, payment_id: int) -> ContractPayment:
    p = db.query(ContractPayment).filter(ContractPayment.id == payment_id, ContractPayment.contract_id == c.id).first()
    if not p:
        raise HTTPException(404, "Không tìm thấy đợt thanh toán của hợp đồng này.")
    return p


def _doc(db: Session, p: ContractPayment, doc_id: int) -> PaymentDocument:
    d = db.query(PaymentDocument).filter(PaymentDocument.id == doc_id, PaymentDocument.payment_id == p.id).first()
    if not d:
        raise HTTPException(404, "Không tìm thấy hồ sơ trong đợt này.")
    return d


def _touch(db: Session, p: ContractPayment, user: User, expected: Any = None) -> None:
    service.bump_version(db, p, expected)
    p.updated_at, p.updated_by = dt.datetime.utcnow(), user.username


def _snapshot(p: ContractPayment) -> Dict[str, Any]:
    return {"seq": p.seq, "title": p.title, "amount": p.amount, "dueDate": p.due_date, "status": p.status,
            "paidAt": p.paid_at, "paidAmount": p.paid_amount}


def _default_docs(db: Session) -> List[Any]:
    return [(d.name, d.required) for d in db.query(PaymentDocDefault).filter_by(active=True).order_by(PaymentDocDefault.sort_order, PaymentDocDefault.id)]


def _apply(db: Session, c: Contract, p: ContractPayment, data: Dict[str, Any]) -> None:
    p.title = service._text(data.get("title"), "nội dung đợt", 255, required=True, field="title")
    pct = data.get("percent")
    if pct in (None, ""):
        p.percent = None
    else:
        try:
            p.percent = Decimal(str(pct)).quantize(Decimal("0.01"))
        except ArithmeticError:
            _bad("Tỷ lệ % không hợp lệ.", "percent")
        if not Decimal(0) <= p.percent <= Decimal(100):
            _bad("Tỷ lệ % phải từ 0 đến 100.", "percent")
    if data.get("amount") not in (None, ""):
        p.amount = service._money(data.get("amount"), "Số tiền đợt", "amount")
    elif p.percent is not None:
        value = payment_ops.contract_value(db, c)
        if not value:
            _bad("Hợp đồng chưa có giá trị tham chiếu (Opex / Capex) để tính theo % — nhập số tiền.", "amount")
        p.amount = money.share(value, p.percent)
        others = db.query(ContractPayment.percent, ContractPayment.amount).filter(ContractPayment.contract_id == c.id,
                                                                                  ContractPayment.id != (p.id or -1)).all()
        if others and all(pc is not None for pc, _ in others) and sum(pc for pc, _ in others) + p.percent == 100:
            p.amount = value - sum(a for _, a in others)     # the instalment that completes 100 % takes the rounding remainder
        if p.amount < 0:
            _bad("Các đợt khác đã vượt giá trị hợp đồng — nhập số tiền hoặc giảm %.", "percent")
    else:
        _bad("Nhập số tiền hoặc tỷ lệ % của đợt.", "amount")
    due = data.get("dueDate")
    p.due_date = service._date(due, "Hạn thanh toán", "dueDate") if due else None
    p.condition = service._text(data.get("condition"), "điều kiện thanh toán", 500)
    p.note = service._text(data.get("note"), "ghi chú", 2000)


# ---------------------------------------------------------------- instalments
@router.get("/contracts/{code}/payments", summary="Danh sách đợt thanh toán của hợp đồng")
def list_payments(code: str, user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    return payment_ops.out(db, service.contract_by_code(db, code))


@router.post("/contracts/{code}/payments", summary="Tạo đợt thanh toán cho hợp đồng")
def create_payment(code: str, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_spend("editor")),
                   db: Session = Depends(get_db, scope="function")):
    c = service.contract_by_code(db, code)
    if db.query(ContractPayment).filter_by(contract_id=c.id).count() >= MAX_PAYMENTS:
        _bad(f"Tối đa {MAX_PAYMENTS} đợt thanh toán.")
    seq = (db.query(func.max(ContractPayment.seq)).filter_by(contract_id=c.id).scalar() or 0) + 1
    p = ContractPayment(contract_id=c.id, seq=seq, status="pending", created_by=user.username, row_version=1)
    _apply(db, c, p, data)
    db.add(p)
    db.flush()
    names = data.get("documents")
    if names is None:      # default checklist from Settings
        rows = _default_docs(db)
    else:
        rows = [(service._text(n.get("name") if isinstance(n, dict) else n, "tên hồ sơ", 255, required=True),
                 bool(n.get("required", True)) if isinstance(n, dict) else True) for n in names[:MAX_DOCS]]
    db.add_all([PaymentDocument(payment_id=p.id, name=n, required=r, sort_order=i) for i, (n, r) in enumerate(rows)])
    service.audit(db, user, request, "spend.payment.create", code=c.code, seq=seq, after=_snapshot(p))
    db.commit()
    return payment_ops.out(db, c)


@router.post("/contracts/{code}/payments/plan", summary="Tạo lịch đợt thanh toán theo mẫu")
def plan_payments(code: str, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_spend("editor")),
                  db: Session = Depends(get_db, scope="function")):
    """One click: `full` (1 đợt 100 %), `split` (parts = % list, sum 100) or `cycle` (one per billing period of the Opex item)."""
    c = service.contract_by_code(db, code)
    if db.query(ContractPayment.id).filter_by(contract_id=c.id).first():
        raise HTTPException(409, "Hợp đồng đã có đợt thanh toán — xoá các đợt hiện có trước khi tạo lịch theo mẫu.")
    value = payment_ops.contract_value(db, c)
    if data.get("value") is not None:
        given = payment_ops.positive_money(data["value"])
        if value and given != value:
            raise HTTPException(409, f"Hợp đồng đã có giá trị {value:,} — sửa giá trị trước.".replace(",", "."))
        if not value:
            value = c.value_amount = given
            c.value_note = "Nhập khi lập lịch đợt thanh toán"
            service.audit(db, user, request, "spend.contract.value", code=c.code, before={"value": None, "note": None},
                          after={"value": c.value_amount, "note": c.value_note})
    if not value:
        _bad("Hợp đồng chưa có giá trị — nhập giá trị hợp đồng để chia đợt.")
    template = data.get("template")
    if template == "full":
        rows = [("Thanh toán 100%", Decimal(100), None, value)]
    elif template == "split":
        parts = data.get("parts")
        if not isinstance(parts, list) or not 2 <= len(parts) <= 12 or any(isinstance(x, bool) or not isinstance(x, int) or x <= 0 for x in parts) \
                or sum(parts) != 100:
            _bad("Chia đợt cần 2–12 phần là số nguyên dương, tổng đúng 100%.")
        rows = [(f"Đợt {k} ({x}%)", Decimal(x), None, a) for k, (x, a) in enumerate(zip(parts, money.split(value, [Decimal(x) for x in parts])), 1)]
    elif template == "cycle":
        o = db.get(OpexItem, c.opex_id) if c.opex_id else None
        months = {"monthly": 1, "quarterly": 3, "yearly": 12}.get(o.billing_cycle) if o else None
        if not months:
            _bad("Lịch theo kỳ chỉ dùng cho hợp đồng gắn khoản Opex thanh toán định kỳ.")
        starts = []
        while (s := budget_plan.add_months(o.start_date, months * len(starts))) <= o.end_date:
            starts.append(s)
            if len(starts) > MAX_PAYMENTS:
                _bad(f"Lịch theo kỳ có hơn {MAX_PAYMENTS} đợt — kiểm tra lại thời hạn khoản Opex.")
        ends = [n - dt.timedelta(days=1) for n in starts[1:]] + [o.end_date]       # periods tile exactly, even for day 29-31
        amounts = money.split(value, [Decimal(1)] * len(starts))
        rows = [(f"Kỳ {s:%d/%m/%Y} – {e:%d/%m/%Y}", None, s, a) for s, e, a in zip(starts, ends, amounts)]
    else:
        _bad("Mẫu lịch phải là full, split hoặc cycle.")
    if any(r[3] <= 0 for r in rows):
        _bad("Giá trị nhỏ hơn số đợt — giảm số đợt hoặc nhập số tiền tay.")
    try:
        docs = _default_docs(db)
        pays = [ContractPayment(contract_id=c.id, seq=seq, status="pending", created_by=user.username, row_version=1, title=title,
                                percent=pct, amount=amount, due_date=due) for seq, (title, pct, due, amount) in enumerate(rows, 1)]
        db.add_all(pays)
        db.flush()
        db.add_all([PaymentDocument(payment_id=p.id, name=n, required=r, sort_order=i) for p in pays for i, (n, r) in enumerate(docs)])
        service.audit(db, user, request, "spend.payment.plan", code=c.code, template=template, count=len(rows), value=value)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Lịch đợt vừa được tạo bởi người khác — tải lại.") from exc
    return payment_ops.out(db, c, value)


@router.put("/contracts/{code}/payments/{payment_id}", summary="Sửa đợt thanh toán")
def update_payment(code: str, payment_id: int, request: Request, data: Dict[str, Any] = Body(...),
                   user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    c = service.contract_by_code(db, code)
    p = _payment(db, c, payment_id)
    if p.status != "pending":
        raise HTTPException(409, "Chỉ sửa được đợt đang chờ hồ sơ — mở lại đợt trước (quyền Duyệt).")
    _touch(db, p, user, data.get("rowVersion") or 0)
    before = _snapshot(p)
    _apply(db, c, p, data)
    service.audit(db, user, request, "spend.payment.update", code=c.code, seq=p.seq, changes=service.diff(before, _snapshot(p)))
    db.commit()
    return payment_ops.out(db, c)


@router.delete("/contracts/{code}/payments/{payment_id}", summary="Xoá đợt thanh toán")
def delete_payment(code: str, payment_id: int, request: Request, user: User = Depends(require_spend("editor")),
                   db: Session = Depends(get_db, scope="function")):
    c = service.contract_by_code(db, code)
    p = _payment(db, c, payment_id)
    if p.status != "pending":
        raise HTTPException(409, "Chỉ xoá được đợt đang chờ hồ sơ.")
    ds = db.query(PaymentDocument).filter_by(payment_id=p.id).all()
    fl = [db.get(SpendFile, d.file_id) for d in ds if d.file_id]
    service.audit(db, user, request, "spend.payment.delete", code=c.code, before=_snapshot(p))
    for d in ds:
        db.delete(d)
    db.flush()
    for f in fl:
        db.delete(f)
    db.delete(p)
    db.commit()
    for f in fl:
        files.remove(f)
    return payment_ops.out(db, c)


# ---------------------------------------------------------------- checklist
@router.post("/contracts/{code}/payments/{payment_id}/documents", summary="Thêm chứng từ vào checklist đợt thanh toán")
def add_document(code: str, payment_id: int, request: Request, data: Dict[str, Any] = Body(...),
                 user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    c = service.contract_by_code(db, code)
    p = _payment(db, c, payment_id)
    if p.status != "pending":
        raise HTTPException(409, "Đợt đã nộp hồ sơ / đã thanh toán — không thêm hồ sơ.")
    if db.query(PaymentDocument).filter_by(payment_id=p.id).count() >= MAX_DOCS:
        _bad(f"Tối đa {MAX_DOCS} hồ sơ cho một đợt.")
    order = (db.query(func.max(PaymentDocument.sort_order)).filter_by(payment_id=p.id).scalar() or 0) + 1
    name = service._text(data.get("name"), "tên hồ sơ", 255, required=True)
    db.add(PaymentDocument(payment_id=p.id, name=name, required=bool(data.get("required", True)), sort_order=order))
    service.audit(db, user, request, "spend.payment.doc_add", code=c.code, seq=p.seq, doc=name)
    db.commit()
    return payment_ops.out(db, c)


@router.put("/contracts/{code}/payments/{payment_id}/documents/{doc_id}", summary="Đánh dấu chứng từ của đợt thanh toán")
def tick_document(code: str, payment_id: int, doc_id: int, request: Request, data: Dict[str, Any] = Body(...),
                  user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    c = service.contract_by_code(db, code)
    p = _payment(db, c, payment_id)
    d = _doc(db, p, doc_id)
    if p.status != "pending":
        raise HTTPException(409, "Đợt đã nộp hồ sơ / đã thanh toán — mở lại đợt để sửa checklist.")
    if "done" in data:
        done = bool(data["done"])
        if done != d.done:
            d.done = done
            d.done_at, d.done_by = (dt.datetime.utcnow(), user.username) if done else (None, None)
            service.audit(db, user, request, "spend.payment.doc_tick", code=c.code, seq=p.seq, doc=d.name, done=done)
    if "note" in data:
        d.note = service._text(data.get("note"), "ghi chú hồ sơ", 500)
    if "required" in data:
        d.required = bool(data["required"])
    db.commit()
    return payment_ops.out(db, c)


@router.delete("/contracts/{code}/payments/{payment_id}/documents/{doc_id}", summary="Xoá chứng từ khỏi checklist đợt thanh toán")
def delete_document(code: str, payment_id: int, doc_id: int, request: Request, user: User = Depends(require_spend("editor")),
                    db: Session = Depends(get_db, scope="function")):
    c = service.contract_by_code(db, code)
    p = _payment(db, c, payment_id)
    d = _doc(db, p, doc_id)
    if p.status != "pending":
        raise HTTPException(409, "Đợt đã nộp hồ sơ / đã thanh toán — không xoá hồ sơ.")
    f = db.get(SpendFile, d.file_id) if d.file_id else None
    service.audit(db, user, request, "spend.payment.doc_delete", code=c.code, seq=p.seq, doc=d.name)
    db.delete(d)
    db.flush()
    if f is not None:
        db.delete(f)
    db.commit()
    if f is not None:
        files.remove(f)
    return payment_ops.out(db, c)


MAX_BULK = 50
MAX_BULK_BYTES = 100 * 1024 * 1024


@router.post("/contracts/{code}/payments/{payment_id}/documents/attach-items", summary="Gắn nhiều tài liệu đã tách vào checklist đợt")
def attach_items(code: str, payment_id: int, request: Request, data: Dict[str, Any] = Body(...),
                 user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    """All-or-nothing: copies split documents (possibly of several bundles) into empty checklist lines. Never ticks `done`."""
    c = service.contract_by_code(db, code)
    p = _payment(db, c, payment_id)
    pairs = data.get("pairs")
    if not isinstance(pairs, list) or not 1 <= len(pairs) <= MAX_BULK:
        _bad(f"Cần 1–{MAX_BULK} cặp tài liệu ↔ dòng hồ sơ.")
    keys = []
    for x in pairs:
        if not isinstance(x, dict) or not isinstance(x.get("bundle"), str) or type(x.get("itemId")) is not int or type(x.get("documentId")) is not int:
            _bad("Mỗi cặp cần bundle, itemId, documentId.")
        keys.append((x["bundle"], x["itemId"], x["documentId"]))
    if len({k[2] for k in keys}) != len(keys) or len({k[:2] for k in keys}) != len(keys):
        _bad("Mỗi tài liệu và mỗi dòng hồ sơ chỉ được chọn một lần.")
    lines = {d.id: d for d in db.query(PaymentDocument).filter(PaymentDocument.payment_id == p.id, PaymentDocument.id.in_({k[2] for k in keys}))}
    items = {(b.code, i.id): i for i, b in db.query(DocItem, DocBundle).join(DocBundle, DocBundle.id == DocItem.bundle_id)
             .filter(DocBundle.code.in_({k[0] for k in keys}), DocItem.id.in_({k[1] for k in keys}), DocItem.superseded_at.is_(None),
                     DocItem.bundle_id.in_(doc_bundles.linked_bundle_ids(db, c, p)))}
    blobs = {f.id: f for f in db.query(SpendFile).filter(SpendFile.id.in_([i.file_id for i in items.values() if i.file_id] or [0]))}
    if sum(f.size_bytes or 0 for f in blobs.values()) > MAX_BULK_BYTES:
        raise HTTPException(413, "Tổng dung lượng vượt 100 MB — gắn làm nhiều lần.")
    plan, used = [], []
    for bundle, item_id, doc_id in keys:
        d, it = lines.get(doc_id), items.get((bundle, item_id))
        if d is None:
            raise HTTPException(404, "Không tìm thấy dòng hồ sơ trong đợt này.")
        if it is None or it.file_id not in blobs:
            raise HTTPException(404 if it is None else 409, "Không tìm thấy tài liệu đã tách (hoặc chưa tách thành file) trong hồ sơ.")
        f = blobs[it.file_id]
        used.append(it)
        plan.append((d, lambda f=f: doc_bundles.read_file(f), f.original_name, {"bundle": bundle, "itemId": item_id}))
    payment_ops.attach_many(db, user, request, c, p, plan, require_empty=True, bundle_ids={it.bundle_id for it in used})
    return payment_ops.out(db, c)


@router.post("/contracts/{code}/payments/{payment_id}/documents/{doc_id}/file", summary="Đính tệp vào chứng từ của đợt thanh toán")
async def attach_document_file(code: str, payment_id: int, doc_id: int, request: Request, file: UploadFile = File(...),
                               user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    c = service.contract_by_code(db, code)
    p = _payment(db, c, payment_id)
    d = _doc(db, p, doc_id)
    payment_ops.attach_bytes(db, user, request, c, p, d, await files.read_upload(file), file.filename)
    return payment_ops.out(db, c)


@router.post("/contracts/{code}/payments/{payment_id}/documents/{doc_id}/ai-read", summary="Đọc hoá đơn bằng AI để điền chứng từ")
def read_document_ai(code: str, payment_id: int, doc_id: int, request: Request,
                     user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    """A9 — AI reads the attached invoice PDF; the comparison with the payment (amount, vendor tax
    code, contract reference) is done here by code. Nothing is changed: the user ticks the document."""
    from .. import ai_advanced, ai_platform
    from ..shared import ai_transport as transport
    c = service.contract_by_code(db, code)
    p = _payment(db, c, payment_id)
    d = _doc(db, p, doc_id)
    row = db.get(SpendFile, d.file_id) if d.file_id else None
    if row is None:
        raise HTTPException(400, "Hồ sơ này chưa có file — tải hoá đơn PDF lên trước.")
    if row.mime != files.PDF:
        raise HTTPException(400, "AI chỉ đọc hoá đơn dạng PDF.")
    pdf = files.read_bytes(row)
    try:
        inv = ai_advanced.read_invoice(db, user, pdf)
    except ai_platform.AiBlocked as exc:
        raise HTTPException(409, str(exc)) from exc
    except transport.AiError as exc:
        raise HTTPException(422, str(exc)) from exc
    vendor = db.get(SpendVendor, c.vendor_id) if c.vendor_id else None
    checks = ai_advanced.invoice_checks(inv, p.amount, vendor.tax_code if vendor else None, [c.code, c.title])
    if not inv["isInvoice"]:
        checks.insert(0, {"key": "kind", "label": "Loại tài liệu", "status": "bad", "invoice": "—", "expected": "Hoá đơn",
                          "note": "AI cho rằng file này không phải hoá đơn."})
    service.audit(db, user, request, "spend.payment.doc_ai_read", code=c.code, seq=p.seq, doc=d.name, sha256=row.sha256,
                  result=[x["status"] for x in checks])
    db.commit()
    return {"invoice": inv, "checks": checks, "ok": all(x["status"] in ("ok", "na") for x in checks)}


# ---------------------------------------------------------------- status
@router.post("/contracts/{code}/payments/{payment_id}/submit", summary="Gửi đợt thanh toán đi duyệt")
def submit_payment(code: str, payment_id: int, request: Request, user: User = Depends(require_spend("editor")),
                   db: Session = Depends(get_db, scope="function")):
    c = service.contract_by_code(db, code)
    p = _payment(db, c, payment_id)
    if p.status != "pending":
        raise HTTPException(409, "Đợt không ở trạng thái chờ hồ sơ.")
    missing = [d.name for d in db.query(PaymentDocument).filter_by(payment_id=p.id, required=True, done=False)]
    if missing:
        raise HTTPException(409, "Còn thiếu hồ sơ bắt buộc: " + "; ".join(missing[:10]))
    p.status, p.submitted_at, p.submitted_by = "submitted", dt.datetime.utcnow(), user.username
    _touch(db, p, user)
    service.audit(db, user, request, "spend.payment.submit", code=c.code, seq=p.seq)
    db.commit()
    return payment_ops.out(db, c)


@router.post("/contracts/{code}/payments/{payment_id}/reopen", summary="Mở lại đợt thanh toán đã gửi")
def reopen_payment(code: str, payment_id: int, request: Request, user: User = Depends(require_spend("approver")),
                   db: Session = Depends(get_db, scope="function")):
    c = service.contract_by_code(db, code)
    p = _payment(db, c, payment_id)
    if p.status != "submitted":
        raise HTTPException(409, "Chỉ mở lại được đợt đã nộp hồ sơ, chưa thanh toán.")
    p.status, p.submitted_at, p.submitted_by = "pending", None, None
    _touch(db, p, user)
    service.audit(db, user, request, "spend.payment.reopen", code=c.code, seq=p.seq)
    db.commit()
    return payment_ops.out(db, c)


@router.post("/contracts/{code}/payments/{payment_id}/paid", summary="Đánh dấu đợt thanh toán đã chi")
def mark_paid(code: str, payment_id: int, request: Request, data: Dict[str, Any] = Body(default={}),
              user: User = Depends(require_spend("approver")), db: Session = Depends(get_db, scope="function")):
    c = service.contract_by_code(db, code)
    p = _payment(db, c, payment_id)
    if data.get("legacy") is True and p.status == "pending":
        payment_ops.mark_paid_legacy(
            db, user, request, c, p, service._date(data["paidAt"], "Ngày thanh toán") if data.get("paidAt") else None,
            service._money(data["paidAmount"], "Số tiền đã trả") if data.get("paidAmount") not in (None, "") else None,
            service._text(data.get("paymentRef"), "số chứng từ", 64))
        db.commit()
        return payment_ops.out(db, c)
    if p.status != "submitted":
        raise HTTPException(409, "Chỉ ghi nhận thanh toán cho đợt đã nộp đủ hồ sơ.")
    p.paid_at = payment_ops.check_paid_at(service._date(data["paidAt"], "Ngày thanh toán")) if data.get("paidAt") else fiscal.today_vn()
    p.paid_amount = service._money(data["paidAmount"], "Số tiền đã trả") if data.get("paidAmount") not in (None, "") else p.amount
    p.payment_ref = service._text(data.get("paymentRef"), "số chứng từ", 64)
    p.status, p.paid_by = "paid", user.username
    _touch(db, p, user)
    service.audit(db, user, request, "spend.payment.paid", code=c.code, seq=p.seq, paidAt=p.paid_at, paidAmount=p.paid_amount,
                  paymentRef=p.payment_ref)
    db.commit()
    return payment_ops.out(db, c)


@router.post("/contracts/{code}/payments/{payment_id}/unpay", summary="Bỏ đánh dấu đã chi của đợt thanh toán")
def undo_paid(code: str, payment_id: int, request: Request, user: User = Depends(require_spend("admin")),
              db: Session = Depends(get_db, scope="function")):
    c = service.contract_by_code(db, code)
    p = _payment(db, c, payment_id)
    if p.status != "paid":
        raise HTTPException(409, "Đợt chưa được ghi nhận thanh toán.")
    before = _snapshot(p)
    p.status, p.paid_at, p.paid_by, p.paid_amount, p.payment_ref = ("submitted" if p.submitted_at else "pending"), None, None, None, None
    _touch(db, p, user)
    service.audit(db, user, request, "spend.payment.unpay", code=c.code, seq=p.seq, before=before)
    db.commit()
    return payment_ops.out(db, c)


# ---------------------------------------------------------------- default checklist (admin)
@router.get("/admin/payment-docs", summary="Danh sách chứng từ mặc định của đợt thanh toán")
def list_defaults(user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    return [{"id": d.id, "name": d.name, "required": d.required, "active": d.active}
            for d in db.query(PaymentDocDefault).order_by(PaymentDocDefault.sort_order, PaymentDocDefault.id)]


@router.put("/admin/payment-docs", summary="Lưu danh sách chứng từ mặc định của đợt thanh toán")
def replace_defaults(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_spend("admin")),
                     db: Session = Depends(get_db, scope="function")):
    items = data.get("items") or []
    if len(items) > MAX_DOCS:
        _bad(f"Tối đa {MAX_DOCS} hồ sơ mặc định.")
    seen, rows = set(), []
    for i, it in enumerate(items):
        name = service._text(it.get("name"), f"tên hồ sơ dòng {i + 1}", 255, required=True)
        if name.lower() in seen:
            _bad(f"Trùng tên hồ sơ: {name}")
        seen.add(name.lower())
        rows.append(PaymentDocDefault(name=name, required=bool(it.get("required", True)), active=bool(it.get("active", True)),
                                      sort_order=i))
    db.query(PaymentDocDefault).delete(synchronize_session=False)
    db.flush()
    db.add_all(rows)
    service.audit(db, user, request, "spend.payment.defaults", count=len(rows))
    db.commit()
    return list_defaults(user, db)


@router.get("/payments", summary="Danh sách đợt thanh toán của mọi hợp đồng")
def all_payments(response: Response, status: str = "open", offset: int = Query(default=0, ge=0),
                 limit: int = Query(default=1000, ge=1, le=5000), contract: Optional[str] = None, opex: Optional[str] = None,
                 capex: Optional[str] = None, user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    """Every instalment of every contract (Hợp đồng & thanh toán → Đợt thanh toán), soonest first.
    status: open (chưa thanh toán) | paid | all. Optional filters (in SQL): contract = CSV of contract codes, opex / capex = one code. Paged (audit API-05): X-Total-Count / X-Has-More headers;
    openTotal is a SQL SUM over the whole filtered set, not only the returned page."""
    if status not in ("open", "paid", "all"):
        _bad("Trạng thái lọc không hợp lệ.")
    q = db.query(ContractPayment, Contract).join(Contract, Contract.id == ContractPayment.contract_id)
    if status == "open":
        q = q.filter(ContractPayment.status.in_(("pending", "submitted")))
    elif status == "paid":
        q = q.filter(ContractPayment.status == "paid")
    if contract is not None:
        q = q.filter(Contract.code.in_(split_csv(contract)))
    if opex:
        q = q.filter(Contract.opex_id.in_(db.query(OpexItem.id).filter(OpexItem.code == opex)))
    if capex:
        q = q.filter(Contract.capex_project_id.in_(db.query(CapexProject.id).filter(CapexProject.code == capex)))
    open_total = int(q.filter(ContractPayment.status != "paid").with_entities(func.coalesce(func.sum(ContractPayment.amount), 0)).scalar() or 0)
    rows = paginate(q.order_by(ContractPayment.due_date.is_(None), ContractPayment.due_date, Contract.code, ContractPayment.seq,
                               ContractPayment.id), response, offset, limit)
    today = fiscal.today_vn()
    vendors = {v.id: service.vendor_label(v) for v in db.query(SpendVendor).filter(SpendVendor.id.in_({c.vendor_id for _, c in rows if c.vendor_id} or {0}))}
    docs: Dict[int, List[PaymentDocument]] = {}
    for d in db.query(PaymentDocument).filter(PaymentDocument.payment_id.in_([p.id for p, _ in rows] or [0])):
        docs.setdefault(d.payment_id, []).append(d)
    contracts = {c.id: c for _, c in rows}
    facts = workflow.contract_facts(db, contracts.values())
    over = payment_ops.schedule_overs(db, contracts.values())
    out = []
    for p, c in rows:
        ds = docs.get(p.id, [])
        f = facts[c.id]
        ok = payment_ops.contract_reached(f)
        out.append({"contractCode": c.code, "contractTitle": c.title, "vendor": vendors.get(c.vendor_id), "seq": p.seq, "id": p.id,
                    "title": p.title, "amount": p.amount, "dueDate": p.due_date.isoformat() if p.due_date else None,
                    "condition": p.condition, "status": p.status, "statusLabel": payment_ops.STATUS_LABELS[p.status],
                    "paidAt": p.paid_at.isoformat() if p.paid_at else None, "paidAmount": p.paid_amount,
                    "docsDone": sum(1 for d in ds if d.done), "docsTotal": len(ds),
                    "requiredMissing": [d.name for d in ds if d.required and not d.done], "reached": ok,
                    "nextStep": None if ok else workflow.contract_step(f)["label"], "scheduleOver": over[c.id], **payment_ops.tone(p, today)})
    return {"items": out, "openTotal": open_total, "global": _global_counts(db, today)}


def _global_counts(db: Session, today: dt.date) -> Dict[str, int]:
    """Counts over every unpaid instalment, independent of the status filter / paging (one aggregate query)."""
    # "overdue" = same rule as `payment_ops.tone` (due_date < today)
    missing_doc = (db.query(PaymentDocument.id).filter(PaymentDocument.payment_id == ContractPayment.id,
                                                       PaymentDocument.required.is_(True), PaymentDocument.done.is_(False)).exists())
    o, over, miss, wait, tot = (db.query(func.count(ContractPayment.id),
                                   func.coalesce(func.sum(case((ContractPayment.due_date < today, 1), else_=0)), 0),
                                   func.coalesce(func.sum(case((and_(ContractPayment.status == "pending", missing_doc, payment_ops.reached_sql()), 1), else_=0)), 0),
                                   func.coalesce(func.sum(case((and_(ContractPayment.status == "pending", ~payment_ops.reached_sql()), 1), else_=0)), 0),
                                   func.coalesce(func.sum(ContractPayment.amount), 0))
                          .join(Contract, Contract.id == ContractPayment.contract_id)
                          .filter(ContractPayment.status.in_(("pending", "submitted"))).one())
    return {"open": int(o), "overdue": int(over), "missingDocs": int(miss), "waitingContract": int(wait), "openTotal": int(tot)}
