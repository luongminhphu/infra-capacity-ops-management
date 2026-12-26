"""Gói bằng chứng ISO 27001 (ICO v2 G10d) — role-matrix area "audit". The .zip holds the summary PDF, every control's PDF / Excel,
manifest.json and SHA256SUMS.txt; the summary PDF (hashes inside) goes to Kho báo cáo."""
import json

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..downloads import attachment
from ..evidence import service
from ..models import AuditLog, User
from ..security import get_current_user

router = APIRouter(prefix="/api/evidence", tags=["evidence"])
PDF_PATH = "/api/evidence/iso27001.pdf"


def _build(db: Session, period: str, user: User):
    from ..report_evidence import build_pdf
    name = user.display_name or user.username
    try:
        d = service.build(db, period, name)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    return d, build_pdf(d, name)


@router.get("/overview", name="overview", summary="Tổng quan biện pháp ISO 27001 theo kỳ")
def evidence_overview(period: str = Query(..., max_length=7), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    try:
        return service.overview(db, period, user.display_name or user.username)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None


@router.get("/iso27001.zip", summary="Tải gói bằng chứng ISO 27001 (.zip) theo kỳ")
def evidence_zip(period: str = Query(..., max_length=7), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from .. import report_archive
    d, summary = _build(db, period, user)
    data = service.pack(d, summary)
    db.add(AuditLog(username=user.username, action="evidence.iso27001", detail=json.dumps({"period": d["period"], "files": len(d["files"]) + 1})))
    db.commit()
    # Kho báo cáo keeps the summary PDF (it lists every file's SHA-256); the archive stores the PDF's own hash.
    report_archive.save(user.username, PDF_PATH, f"period={d['period']}", f'attachment; filename="{service.filename(d["period"], "pdf")}"', summary)
    return attachment(data, service.filename(d["period"], "zip"))


@router.get("/period-report.pdf", summary="Tải PDF báo cáo kỳ ISO 27001 cho lãnh đạo xem xét")
def period_report(period: str = Query(..., max_length=7), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from .. import report_iso
    name = user.display_name or user.username
    try:
        return attachment(report_iso.build_pdf(report_iso.build(db, period, name), name), f"ICO_Bao_cao_ISO27001_{period.strip()}.pdf")
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None


@router.get("/iso27001.pdf", summary="Tải PDF tổng hợp bằng chứng ISO 27001 theo kỳ")
def evidence_pdf(period: str = Query(..., max_length=7), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    d, summary = _build(db, period, user)
    return attachment(summary, service.filename(d["period"], "pdf"))
