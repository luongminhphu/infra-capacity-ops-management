"""Chi phí hạ tầng theo hệ thống (showback, ICO v2 G9e): report (every signed-in user), unit prices (Chi phí admin), PDF / Excel."""
import json
from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..downloads import attachment
from ..features import require_feature
from ..models import AuditLog, User
from ..scope import OwnerScope, owner_scope_query
from ..security import get_current_user
from ..showback import service
from ..spend.roles import require_spend

router = APIRouter(prefix="/api/showback", tags=["showback"])
YEAR = Query(default=None, ge=2000, le=2100)


@router.get("", summary="Báo cáo chi phí showback theo hệ thống và phòng ban")
def report(year: Optional[int] = YEAR, osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    return service.report(db, year, osc=osc)


@router.put("/prices/{year}", dependencies=[Depends(require_feature("spend"))], summary="Lưu đơn giá showback của một năm tài chính")
def save_prices(year: int, data: Dict[str, Any] = Body(...), user: User = Depends(require_spend("admin")), db: Session = Depends(get_db)):
    """VND per unit per month of a fiscal year; replaces every price of that year."""
    try:
        service.save_prices(db, year, data, user.username)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    db.add(AuditLog(username=user.username, action="showback.prices", detail=json.dumps({"year": year, **data}, ensure_ascii=False, default=str)))
    db.commit()
    return service.report(db, year)


@router.get("/report.xlsx", summary="Tải Excel báo cáo showback")
def report_xlsx(year: Optional[int] = YEAR, osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    from ..excel_showback import build_xlsx
    d = service.report(db, year, osc=osc)
    return attachment(build_xlsx(d), f"ICO_Showback_{d['year']}.xlsx")


@router.get("/report.pdf", summary="Tải PDF báo cáo showback")
def report_pdf(year: Optional[int] = YEAR, osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user),
               db: Session = Depends(get_db)):
    from ..report_showback import build_pdf
    d = service.report(db, year, osc=osc)
    return attachment(build_pdf(d, user.display_name or user.username), f"ICO_Showback_{d['year']}.pdf")


@router.get("/reclaim", summary="Dọn rác hệ thống: đề xuất thu hồi và tiền tiết kiệm")
def reclaim(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Dọn rác hệ thống: VM tắt lâu / không dùng / thừa vCPU / RAM / snapshot cũ / datastore không còn VM, mỗi dòng có tiền tiết kiệm mỗi tháng (showback/reclaim.py)."""
    from ..showback import reclaim as rc
    return rc.report(db, osc)


@router.get("/reclaim.xlsx", summary="Tải Excel dọn rác hệ thống")
def reclaim_xlsx(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ..excel_reclaim import build_xlsx
    from ..showback import reclaim as rc
    return attachment(build_xlsx(rc.report(db, osc)), "ICO_Don_rac_he_thong.xlsx")
