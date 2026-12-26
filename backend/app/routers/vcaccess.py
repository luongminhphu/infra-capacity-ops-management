"""Quyền quản trị vCenter (N4): who holds privileged permissions on each vCenter, and the admin's confirmation. Admin only."""
import json
from typing import List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from ..downloads import attachment, stamp
from ..models import AuditLog, User
from ..security import require_admin, get_current_user
from ..vcaccess import service

router = APIRouter(prefix="/api/vcaccess", tags=["vcaccess"])


class ConfirmItem(BaseModel):
    id: int
    grantHash: str = Field(..., max_length=64)


class ConfirmBody(BaseModel):
    items: List[ConfirmItem] = Field(..., min_length=1, max_length=500)
    note: str = Field("", max_length=500)


@router.get("", summary="Quyền quản trị trên các vCenter và phát hiện V01–V04")
def report(vcenter: Optional[str] = None, user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return service.report(db, vcenter=vcenter)


@router.post("/confirm", summary="Xác nhận các quyền đã rà soát")
def confirm(body: ConfirmBody, user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    out = service.confirm(db, [(i.id, i.grantHash) for i in body.items], user.username, body.note)
    db.add(AuditLog(username=user.username, action="vcaccess.confirm", detail=json.dumps(out, ensure_ascii=False)))
    db.commit()
    return out


@router.get("/report.pdf", summary="Tải PDF quyền quản trị vCenter")
def report_pdf(vcenter: Optional[str] = None, user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..report_vcaccess import build_pdf
    return attachment(build_pdf(service.report(db, vcenter=vcenter), user.display_name or user.username), f"ICO_Quyen_quan_tri_vCenter_{stamp()}.pdf")


@router.get("/report.xlsx", summary="Tải Excel quyền quản trị vCenter")
def report_xlsx(vcenter: Optional[str] = None, user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..excel_vcaccess import build_xlsx
    return attachment(build_xlsx(service.report(db, vcenter=vcenter)), f"ICO_Quyen_quan_tri_vCenter_{stamp()}.xlsx")
