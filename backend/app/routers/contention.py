"""Hiệu suất VM (ICO v2 G9c, VP-2): latest CPU ready / co-stop / balloon / swap / disk latency per VM / host with the causes and
groups of each VM (contention/advice.py), cluster findings, history of one VM / host from metrics.py. Read-only API (every signed-in user)."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..contention import advice, service
from ..database import get_db
from ..downloads import attachment
from ..models import User
from ..scope import OwnerScope, owner_scope_query
from ..security import get_current_user
from ..shared.fastjson import FastJSON

router = APIRouter(prefix="/api/contention", tags=["contention"])


@router.get("", summary="Hiệu suất VM: số đo nghẽn, nguyên nhân và đề xuất")
def report(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return FastJSON(advice.report(db, osc))


@router.get("/plan.pdf", summary="Tải PDF kế hoạch tối ưu VM")
def plan_pdf(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..report_vm_plan import build_pdf
    return attachment(build_pdf(advice.plan_report(db, osc), user.display_name or user.username), "ICO_Ke_hoach_toi_uu_VM.pdf")


@router.get("/plan.xlsx", summary="Tải Excel kế hoạch tối ưu VM")
def plan_xlsx(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..excel_vm_plan import build_xlsx
    return attachment(build_xlsx(advice.plan_report(db, osc)), "ICO_Ke_hoach_toi_uu_VM.xlsx")


@router.get("/summary", summary="Số VM và host đang nghẽn, mức chung")
def summary(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return service.report(db, osc)["summary"]


@router.get("/history", summary="Lịch sử số đo nghẽn của một VM hoặc host")
def history(kind: str = Query(pattern="^(vm|host)$"), name: str = Query(min_length=1, max_length=255),
            vc: str = Query(default="", max_length=64), days: int = Query(default=7, ge=1, le=90),
            user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return service.history(db, kind, name, vc, days)


@router.get("/heatmap", summary="Bản đồ nhiệt nghẽn tài nguyên theo cluster")
def heatmap(metric: str = Query(default="readyP95", pattern="^(readyP95|costopP95|contendedPct)$"), days: int = Query(default=7, ge=1, le=90),
            osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return service.heatmap(db, metric, days, osc)
