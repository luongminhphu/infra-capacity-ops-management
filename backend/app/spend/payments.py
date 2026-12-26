"""Chi phí & Hợp đồng — shared payment operations (router and Excel importer call the same code)."""
import datetime as dt
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple, Union

from fastapi import HTTPException, Request
from sqlalchemy import exists, func
from sqlalchemy.orm import Session, aliased

from ..models import User
from ..timeutil import to_iso_utc
from . import doc_bundles, execution, files, fiscal, service
from ..shared.errors import FieldError
from .models import Contract, ContractPayment, PaymentDocument, SpendFile

STATUS_LABELS = {"pending": "Chờ hồ sơ", "submitted": "Đã nộp hồ sơ", "paid": "Đã thanh toán"}
DUE_SOON_DAYS = 30


def check_paid_at(day: dt.date) -> dt.date:
    if day.year < 2000 or day > fiscal.today_vn():
        raise HTTPException(400, "Ngày thanh toán phải từ năm 2000 đến hôm nay.")
    return day


def mark_paid_legacy(db: Session, user: User, request: Optional[Request], contract: Contract, payment: ContractPayment,
                     paid_at: Optional[dt.date], paid_amount: Optional[int], payment_ref: Optional[str]) -> None:
    """Record a payment made before ICO was used: straight from `pending`, no checklist, `submitted_at` stays NULL.
    Writes in the caller's transaction (no commit); the audit row carries the legacy flag."""
    if payment.status != "pending":
        raise HTTPException(409, "Chỉ nhập dữ liệu cũ cho đợt đang chờ hồ sơ.")
    if paid_at is None:
        raise HTTPException(400, "Nhập ngày thanh toán cho đợt đã trả.")
    check_paid_at(paid_at)
    created = fiscal.today_vn(payment.created_at) if payment.created_at else fiscal.today_vn()
    if paid_at >= created:     # legacy = paid before the instalment existed in ICO; a live one goes through the checklist
        raise HTTPException(400, f"Ngày thanh toán phải trước ngày tạo đợt ({created:%d/%m/%Y}). Đợt mới trả thì nộp hồ sơ rồi ghi nhận như thường.")
    payment.paid_at, payment.paid_by, payment.status = paid_at, user.username, "paid"
    payment.paid_amount = payment.amount if paid_amount is None else paid_amount
    payment.payment_ref = payment_ref
    service.bump_version(db, payment)
    payment.updated_at, payment.updated_by = dt.datetime.utcnow(), user.username
    service.audit(db, user, request, "spend.payment.paid_legacy", code=contract.code, seq=payment.seq, paidAt=paid_at,
                  paidAmount=payment.paid_amount, paymentRef=payment_ref)


def positive_money(v: Any) -> int:
    n = service._money(v, "Giá trị hợp đồng", "value")
    if n == 0:
        raise FieldError("Giá trị hợp đồng phải lớn hơn 0.", "value")
    return n


def budget_key(c: Contract) -> Tuple[str, int]:
    """Budget line of a contract: its Opex item, else its Capex project (key of `execution.budgets`)."""
    return ("opex", c.opex_id) if c.opex_id else ("capex", c.capex_project_id)


def contract_value_info(c: Contract, budget: Optional[int], link: Dict[str, Any]) -> Tuple[Optional[int], bool, Optional[str]]:
    """(value after VAT, overridden, source text): the contract's own value, else the live budget of its Opex item / Capex project
    (`budget`, from `execution.budgets`; `link` = `_links` entry). 0 counts as unset."""
    if c.value_amount:
        return c.value_amount, True, c.value_note
    return budget, False, f"Theo ngân sách {'khoản Opex' if link['linkKind'] == 'opex' else 'dự án Capex'} {link['linkCode']}"


def contract_value(db: Session, c: Contract) -> Optional[int]:
    """Value of one contract (see `contract_value_info`); reads the budget only when the contract has no value of its own."""
    if c.value_amount:
        return c.value_amount
    return execution.budgets(db, [c.opex_id] if c.opex_id else (), [] if c.opex_id else [c.capex_project_id]).get(budget_key(c))


def schedule_over(value: Optional[int], scheduled: int) -> int:
    """How much the instalments exceed the contract value (0 when within it or no value to compare with)."""
    return max(0, scheduled - value) if value else 0


def schedule_overs(db: Session, rows: Iterable[Contract]) -> Dict[int, int]:
    """{contract id: schedule_over} for several contracts with two queries (schedule sums, budgets of their lines)."""
    rows = list(rows)
    money = execution.by_contract(db, [c.id for c in rows])
    budget = execution.budgets(db, {c.opex_id for c in rows if c.opex_id}, {c.capex_project_id for c in rows if c.capex_project_id})
    return {c.id: schedule_over(c.value_amount or budget.get(budget_key(c)), money[c.id]["scheduled"]) for c in rows}


def overdue_by_contract(db: Session, ids: List[int]) -> Dict[int, Tuple[int, int]]:
    """{contract id: (instalments past due and unpaid, their total)}; same rule as `tone` (due_date < today)."""
    rows = db.query(ContractPayment.contract_id, func.count(ContractPayment.id), func.sum(ContractPayment.amount)).filter(
        ContractPayment.contract_id.in_(ids), ContractPayment.status != "paid", ContractPayment.due_date < fiscal.today_vn()
    ).group_by(ContractPayment.contract_id)
    return {cid: (n, int(total or 0)) for cid, n, total in rows}


def reached(contract_status: str, payment_statuses: Iterable[str]) -> bool:
    """Contract reached the payment step: signed, or already has a submitted / paid instalment. Keep in sync with `reached_sql`."""
    return contract_status == "signed" or any(s in ("submitted", "paid") for s in payment_statuses)


def contract_reached(c: Dict[str, Any]) -> bool:
    """`reached` for a contract fact dict {status, payments: [{status}]} (workflow facts)."""
    return reached(c["status"], (p["status"] for p in c["payments"]))


def reached_sql():
    """SQL twin of `reached` over ContractPayment + Contract (the query must join both). Keep in sync with `reached`."""
    other = aliased(ContractPayment)
    return (Contract.status == "signed") | exists().where(other.contract_id == ContractPayment.contract_id,
                                                          other.status.in_(("submitted", "paid")))


def tone(p: ContractPayment, today: dt.date) -> Dict[str, Any]:
    if p.status == "paid":
        return {"tone": "ok", "dueLabel": "Đã thanh toán"}
    if p.due_date is None:
        return {"tone": "na", "dueLabel": p.condition or "Chưa có hạn"}
    days = (p.due_date - today).days
    if days < 0:
        return {"tone": "crit", "dueLabel": f"Quá hạn {-days} ngày", "daysLeft": days}
    if days <= DUE_SOON_DAYS:
        return {"tone": "warn", "dueLabel": f"Còn {days} ngày", "daysLeft": days}
    return {"tone": "na", "dueLabel": f"Còn {days} ngày", "daysLeft": days}


def out(db: Session, c: Contract, value: Optional[int] = None) -> Dict[str, Any]:
    """Instalments of a contract with their checklist (`value` = contract value when the caller already has it)."""
    today = fiscal.today_vn()
    payments = db.query(ContractPayment).filter_by(contract_id=c.id).order_by(ContractPayment.seq).all()
    docs: Dict[int, List[PaymentDocument]] = {}
    for d in (db.query(PaymentDocument).filter(PaymentDocument.payment_id.in_([p.id for p in payments]))
              .order_by(PaymentDocument.sort_order, PaymentDocument.id) if payments else []):
        docs.setdefault(d.payment_id, []).append(d)
    fl = {f.id: f for f in db.query(SpendFile).filter(SpendFile.id.in_([d.file_id for ds in docs.values() for d in ds if d.file_id]))}
    if value is None:
        value = contract_value(db, c)
    planned = sum(p.amount for p in payments)
    paid = sum((p.paid_amount if p.paid_amount is not None else p.amount) for p in payments if p.status == "paid")
    items = []
    is_reached = reached(c.status, (p.status for p in payments))
    for p in payments:
        ds = docs.get(p.id, [])
        req = [d for d in ds if d.required]
        items.append({
            "id": p.id, "seq": p.seq, "title": p.title, "amount": p.amount,
            "percent": float(p.percent) if p.percent is not None else None,
            "dueDate": p.due_date.isoformat() if p.due_date else None, "condition": p.condition,
            "status": p.status, "statusLabel": STATUS_LABELS[p.status], **tone(p, today),
            "submittedAt": to_iso_utc(p.submitted_at), "submittedBy": p.submitted_by,
            "paidAt": p.paid_at.isoformat() if p.paid_at else None, "paidBy": p.paid_by, "paidAmount": p.paid_amount,
            "paymentRef": p.payment_ref, "note": p.note, "rowVersion": p.row_version,
            "docsDone": sum(1 for d in ds if d.done), "docsTotal": len(ds),
            "requiredMissing": [d.name for d in req if not d.done], "reached": is_reached,
            "documents": [{"id": d.id, "name": d.name, "required": d.required, "done": d.done, "doneAt": to_iso_utc(d.done_at),
                           "doneBy": d.done_by, "note": d.note,
                           "file": service.file_out(fl[d.file_id]) if d.file_id in fl else None} for d in ds],
        })
    return {
        "contractCode": c.code, "contractValue": value, "valueOverridden": bool(c.value_amount), "plannedTotal": planned, "paidTotal": paid,
        "remaining": planned - paid, "differenceFromValue": (planned - value) if value is not None else None,
        "scheduleOver": schedule_over(value, planned),
        "overdue": sum(1 for i in items if i["tone"] == "crit"), "items": items,
    }


Entry = Tuple[PaymentDocument, Union[bytes, Callable[[], bytes]], Optional[str], Dict[str, Any]]


def attach_many(db: Session, user: User, request: Request, c: Contract, p: ContractPayment, entries: List[Entry],
                require_empty: bool = False, bundle_ids: Iterable[int] = ()) -> None:
    """Store each `(line, data, filename, audit_extra)` as the checklist file of its line (replaces the old one) in ONE
    commit: any error rolls back and discards every stored object. Pending instalments only, audited per line,
    old objects deleted after the commit. Shared with the document bundles (copies of split documents).
    The instalment and the lines are locked and re-read first, so a concurrent submit / attach cannot be overwritten
    (`require_empty`: bulk lines). `bundle_ids` = bundles the split documents came from: each gets a link to the contract in
    the same commit (`doc_bundles.autolink_contract`). `data` may be a callable: the bytes are read only after the lock and every check passed."""
    # NO KEY UPDATE: still exclusive for writers, but a concurrent DocLink insert (FK key-share) does not deadlock with autolink
    p = db.query(ContractPayment).filter_by(id=p.id).with_for_update(key_share=True).populate_existing().one()
    if p.status != "pending":
        raise HTTPException(409, "Đợt đã nộp hồ sơ / đã thanh toán — mở lại đợt để thay file hồ sơ.")
    db.query(PaymentDocument).filter(PaymentDocument.id.in_([d.id for d, *_ in entries])).populate_existing().with_for_update().all()
    if require_empty:
        for d, *_ in entries:
            if d.file_id:
                raise HTTPException(409, f"Dòng “{d.name}” đã có file — xoá file cũ trước khi gắn.")
    blobs = [data() if callable(data) else data for _, data, _, _ in entries]
    stored: List[Tuple[Any, Any]] = []
    olds: List[SpendFile] = []
    try:
        for (d, _, filename, extra), data in zip(entries, blobs):
            row, tmp, final = files.store(db, data, filename, user.username)
            stored.append((tmp, final))
            old = db.get(SpendFile, d.file_id) if d.file_id else None
            d.file_id = row.id
            db.flush()
            if old is not None:
                db.delete(old)
                olds.append(old)
            service.audit(db, user, request, "spend.payment.doc_file", code=c.code, seq=p.seq, doc=d.name, file=row.original_name,
                          sha256=row.sha256, **extra)
        doc_bundles.autolink_contract(db, user, request, c, p, bundle_ids)
        db.commit()
        for tmp, final in stored:
            files.finalize(tmp, final)
    except Exception:
        db.rollback()
        for tmp, _ in stored:
            files.discard(tmp)
        raise
    for old in olds:
        files.remove(old)


def attach_bytes(db: Session, user: User, request: Request, c: Contract, p: ContractPayment, d: PaymentDocument, data: bytes,
                 filename: Optional[str], bundle_ids: Iterable[int] = (), **audit_extra: Any) -> None:
    attach_many(db, user, request, c, p, [(d, data, filename, audit_extra)], bundle_ids=bundle_ids)
