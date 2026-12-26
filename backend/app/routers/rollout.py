"""Kế hoạch nâng cấp theo đợt (rollout/service.py): view = any user of the full app; every write = admin."""
from typing import Any, Dict

from fastapi import APIRouter, Body, Depends
from sqlalchemy.orm import Session

from ..access import require_operate
from ..database import get_db
from ..downloads import attachment
from ..models import User
from ..rollout import service
from ..security import get_current_user

router = APIRouter(prefix="/api/rollout", tags=["rollout"])


@router.get("", summary="Danh sách kế hoạch nâng cấp và tiến độ")
def list_plans(user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")) -> Dict[str, Any]:
    return service.listing(db)


@router.post("/preview", summary="Xem trước kế hoạch nâng cấp theo đợt (không lưu)")
def preview(data: Dict[str, Any] = Body(...), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")) -> Dict[str, Any]:
    return service.preview(db, data.get("scope"), data.get("params"))


@router.post("", summary="Lưu kế hoạch nâng cấp theo đợt")
def create_plan(data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")) -> Dict[str, Any]:
    return service.create(db, user, data.get("title"), data.get("scope"), data.get("params"))


@router.get("/{plan_id}", summary="Chi tiết kế hoạch nâng cấp, tiến độ và runbook")
def plan_detail(plan_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")) -> Dict[str, Any]:
    return service.detail(db, plan_id)


@router.post("/{plan_id}/close", summary="Đóng kế hoạch nâng cấp")
def close_plan(plan_id: int, user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")) -> Dict[str, Any]:
    service.close(db, user, plan_id)
    return {"ok": True}


@router.delete("/{plan_id}", summary="Xoá kế hoạch nâng cấp")
def delete_plan(plan_id: int, user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")) -> Dict[str, Any]:
    service.delete(db, user, plan_id)
    return {"ok": True}


@router.post("/items/{item_id}/mark", summary="Đánh dấu host: đã lên kế hoạch, bỏ qua hoặc lỗi")
def mark_item(item_id: int, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")) -> Dict[str, Any]:
    service.mark(db, user, item_id, data.get("state"), data.get("note"))
    return {"ok": True}


@router.post("/{plan_id}/waves/{wave}/maintenance", summary="Mở cửa sổ bảo trì cho các host của một đợt")
def open_wave_windows(plan_id: int, wave: int, user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")) -> Dict[str, Any]:
    return service.open_windows(db, user, plan_id, wave)


@router.get("/{plan_id}/report.pdf", summary="Tải PDF kế hoạch nâng cấp theo đợt")
def report_pdf(plan_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..report_rollout import build_pdf
    return attachment(build_pdf(service.detail(db, plan_id, with_note=False), user.display_name or user.username), f"ICO_Ke_hoach_nang_cap_{plan_id}.pdf")


@router.get("/{plan_id}/report.xlsx", summary="Tải Excel kế hoạch nâng cấp theo đợt")
def report_xlsx(plan_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..excel_rollout import build_xlsx
    return attachment(build_xlsx(service.detail(db, plan_id, with_note=False)), f"ICO_Ke_hoach_nang_cap_{plan_id}.xlsx")
