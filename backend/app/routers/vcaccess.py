"""Quyền quản trị vCenter (N4): who holds privileged permissions on each vCenter, and the admin's confirmation. Admin only."""
import json
from typing import List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AuditLog, User
from ..security import require_admin
from ..vcaccess import service

router = APIRouter(prefix="/api/vcaccess", tags=["vcaccess"])


class ConfirmBody(BaseModel):
    ids: List[int] = Field(..., min_length=1, max_length=500)
    note: str = Field("", max_length=500)


@router.get("", summary="Quyền quản trị trên các vCenter và phát hiện V01–V04")
def report(vcenter: Optional[str] = None, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return service.report(db, vcenter=vcenter)


@router.post("/confirm", summary="Xác nhận các quyền đã rà soát")
def confirm(body: ConfirmBody, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    n = service.confirm(db, body.ids, user.username, body.note)
    db.add(AuditLog(username=user.username, action="vcaccess.confirm", detail=json.dumps({"count": n}, ensure_ascii=False)))
    db.commit()
    return {"confirmed": n}
