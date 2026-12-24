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
    if data.get("repeat") or data.get("dryRun"):                 # dryRun must never fall through to a write
        return sla.save_series(db, user, data)
    return {"id": sla.save_window(db, user, data).id}


@router.get("/maintenance/targets", summary="Tìm đối tượng cho cửa sổ bảo trì theo tên hoặc IP")
def window_targets(q: str = Query(min_length=2, max_length=80), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from .. import vm_ip
    from ..cmdb import query
    items = query.list_cis(db, user, None, q, "active", 30, exclude_types=("backup_client", "opex_item"))["items"]
    vm_ip.attach(db, items, vm_key="name", only=lambda r: r["type"] == "vm")
    return {"items": [{k: r.get(k) for k in ("id", "type", "name", "vcenterKey", "ip")} for r in items]}


@router.put("/maintenance/{wid}", summary="Sửa một cửa sổ bảo trì lẻ")
def update_window(wid: int, data: Dict[str, Any] = Body(...), user: User = Depends(require_owner_admin), db: Session = Depends(get_db)):
    return {"id": sla.update_window(db, user, wid, data).id}


@router.delete("/maintenance/{wid}", summary="Xoá cửa sổ bảo trì")
def delete_window(wid: int, series: bool = False, user: User = Depends(require_owner_admin), db: Session = Depends(get_db)):
    if series:
        return {"ok": True, "count": sla.delete_series(db, user, wid)}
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
