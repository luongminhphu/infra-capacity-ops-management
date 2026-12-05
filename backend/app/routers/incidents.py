"""Vận hành → Sự cố (ICO v2 G5): incidents from the event store, their timeline, ack / assign / resolve, MTTA / MTTR."""
from typing import Any, Dict, Optional, Tuple

from fastapi import APIRouter, Body, Depends, HTTPException, Path, Query, Request
from sqlalchemy.orm import Session

from ..database import get_db
from ..downloads import attachment
from ..events import service
from ..models import User
from ..scope import OwnerScope, owner_scope_query
from ..security import get_current_user

router = APIRouter(prefix="/api/incidents", tags=["incidents"])


@router.get("")
def incidents(status: Optional[str] = Query(default=None, pattern="^(active|open|acked|resolved)$"),
              level: Optional[str] = Query(default=None, pattern="^(warn|bad|crit)$"),
              source: Optional[str] = Query(default=None, max_length=32), days: Optional[int] = Query(default=None, ge=1, le=400),
              osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return service.list_incidents(db, status, level, source, days, osc)


@router.get("/stats")
def incident_stats(months: int = Query(default=6, ge=1, le=13), osc: OwnerScope = Depends(owner_scope_query),
                   user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return service.stats(db, months, osc)


def _report(month: Optional[str], osc: OwnerScope, db: Session) -> Tuple[Dict[str, Any], str]:
    from ..events import report
    from ..monthly import service as monthly
    from ..spend.fiscal import today_vn
    try:
        m = monthly.parse_month(month) if month else monthly.previous_month(today_vn())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    if m > today_vn().strftime("%Y-%m"):
        raise HTTPException(400, "Không có báo cáo cho tháng chưa đến.")
    start, end = monthly.window(m)
    return report.build(db, start, end, monthly.label(m), osc, month=m), m


@router.get("/report.pdf")
def report_pdf(month: Optional[str] = Query(default=None), osc: OwnerScope = Depends(owner_scope_query),
               user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Sự cố & SLA of a month (default: last month); follows the owner filter."""
    from ..report_incidents import build_pdf
    d, m = _report(month, osc, db)
    return attachment(build_pdf(d, user.display_name or user.username), f"ICO_Su_co_SLA_{m}.pdf")


@router.get("/report.xlsx")
def report_xlsx(month: Optional[str] = Query(default=None), osc: OwnerScope = Depends(owner_scope_query),
                user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ..excel_incidents import build_xlsx
    d, m = _report(month, osc, db)
    return attachment(build_xlsx(d), f"ICO_Su_co_SLA_{m}.xlsx")


@router.get("/{iid}")
def incident(iid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return service.incident_detail(db, iid)


@router.get("/{iid}/assignees")
def incident_assignees(iid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """People this incident can be given to (name only — no email, role or login details). Not a user directory."""
    return service.assignees(db, iid)


@router.post("/{iid}/{action}")
def incident_action(iid: int, request: Request, action: str = Path(pattern="^(ack|assign|ticket|resolve)$"),
                    data: Dict[str, Any] = Body(default={}), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """ack / assign {assignee} / ticket {note} / resolve {note?} — audit_log records who did it."""
    text = lambda k: str(data[k]) if isinstance(data.get(k), (str, int)) else None      # noqa: E731
    return service.act(db, user, iid, action, assignee=text("assignee"), note=text("note"),
                       ip=request.client.host if request.client else None)


changes_router = APIRouter(prefix="/api/changes", tags=["changes"])


@changes_router.get("")
def change_log(kind: Optional[str] = Query(default=None, max_length=32), user_name: Optional[str] = Query(default=None, alias="user", max_length=255),
               q: Optional[str] = Query(default=None, max_length=255), days: int = Query(default=7, ge=1, le=400),
               ci: Optional[int] = Query(default=None, ge=1), osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Nhật ký thay đổi (G6): vCenter events (who, what, when) + snapshot changes no event explains."""
    from ..events import changes
    return changes.listing(db, kind, user_name, days, q, osc, ci=ci)


@changes_router.get("/stats")
def change_failure(months: int = Query(default=12, ge=1, le=13), osc: OwnerScope = Depends(owner_scope_query),
                   user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Thay đổi → sự cố: share of changes followed by an incident on the same object within 24 h."""
    from ..events import changes
    return changes.failure_stats(db, months, osc)
