"""Vận hành → Sự cố & thay đổi → Cửa sổ bảo trì / SLA hệ thống (events/sla.py).
Read: any user of the full app (SLA follows the owner filter). Windows: admin or owner admin (require_owner_admin)."""
from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..events import sla
from ..models import User
from ..scope import OwnerScope, owner_scope_query
from ..security import get_current_user
from .owners import require_owner_admin

router = APIRouter(prefix="/api", tags=["sla"])


@router.get("/maintenance", summary="Danh sách cửa sổ bảo trì")
def list_windows(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ..owners.service import can_manage
    return {"items": sla.list_windows(db), "canManage": can_manage(user)}


@router.post("/maintenance", summary="Tạo cửa sổ bảo trì")
def create_window(data: Dict[str, Any] = Body(...), user: User = Depends(require_owner_admin), db: Session = Depends(get_db)):
    w = sla.save_window(db, user, data)
    return {"id": w.id}


@router.delete("/maintenance/{wid}", summary="Xoá cửa sổ bảo trì")
def delete_window(wid: int, user: User = Depends(require_owner_admin), db: Session = Depends(get_db)):
    sla.delete_window(db, user, wid)
    return {"ok": True}


@router.get("/sla", summary="SLA các hệ thống theo tháng")
def sla_report(month: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}$"), osc: OwnerScope = Depends(owner_scope_query),
               user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    out = sla.report(db, month, sla.scope_system_ids(db, osc))
    out["ownerScope"] = osc.describe(db) if osc.active else ""
    return out


@router.get("/kpi", summary="KPI điều hành 12 tháng")
def kpi_history(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """KPI điều hành 12 tháng (kpi.py): tỷ lệ ghi mỗi ngày + MTTA / MTTR + % hệ thống đạt SLA theo tháng."""
    from .. import kpi
    return kpi.history(db, osc)
