"""Sẵn sàng chống ransomware theo hệ thống (ransomware/service.py): read-only, every user of the full app (owner filter by query)."""
from typing import Any

from fastapi import APIRouter, Depends, Path
from sqlalchemy.orm import Session

from ..database import get_db
from ..downloads import attachment, stamp
from ..models import User
from ..ransomware import service
from ..scope import OwnerScope, owner_scope_query
from ..security import get_current_user
from ..shared.fastjson import FastJSON

router = APIRouter(prefix="/api/ransomware", tags=["ransomware"])


@router.get("", summary="Điểm sẵn sàng chống ransomware theo hệ thống")
def report(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")) -> Any:
    return FastJSON(service.report(db, osc))


@router.get("/systems/{system_id}", summary="Chi tiết sẵn sàng ransomware của một hệ thống")
def one(system_id: int = Path(ge=1), osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user),
        db: Session = Depends(get_db, scope="function")) -> Any:
    return FastJSON(service.entity(db, system_id, osc))


@router.get("/report.pdf", summary="Tải PDF sẵn sàng chống ransomware")
def report_pdf(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..report_ransomware import build_pdf
    return attachment(build_pdf(service.report(db, osc), user.display_name or user.username), f"ICO_San_sang_ransomware_{stamp()}.pdf")


@router.get("/report.xlsx", summary="Tải Excel sẵn sàng chống ransomware")
def report_xlsx(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..excel_ransomware import build_xlsx
    return attachment(build_xlsx(service.report(db, osc)), f"ICO_San_sang_ransomware_{stamp()}.xlsx")
