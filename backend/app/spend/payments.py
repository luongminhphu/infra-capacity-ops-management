"""Chi phí & Hợp đồng — shared payment operations (router and Excel importer call the same code)."""
import datetime as dt
from typing import Optional

from fastapi import HTTPException, Request
from sqlalchemy.orm import Session

from ..models import User
from . import fiscal, service
from .models import Contract, ContractPayment


def mark_paid_legacy(db: Session, user: User, request: Optional[Request], contract: Contract, payment: ContractPayment,
                     paid_at: Optional[dt.date], paid_amount: Optional[int], payment_ref: Optional[str]) -> None:
    """Record a payment made before ICO was used: straight from `pending`, no checklist, `submitted_at` stays NULL.
    Writes in the caller's transaction (no commit); the audit row carries the legacy flag."""
    if payment.status != "pending":
        raise HTTPException(409, "Chỉ nhập dữ liệu cũ cho đợt đang chờ hồ sơ.")
    if paid_at is None:
        raise HTTPException(400, "Nhập ngày thanh toán cho đợt đã trả.")
    if paid_at.year < 2000 or paid_at > fiscal.today_vn():
        raise HTTPException(400, "Ngày thanh toán phải từ năm 2000 đến hôm nay.")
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
