"""Vận hành → Sự cố (ICO v2 G5): incidents from the event store, their timeline, ack / assign / resolve (and their undo), MTTA / MTTR."""
from typing import Any, Dict, Optional, Tuple

from fastapi import APIRouter, Body, Depends, HTTPException, Path, Query, Request
from sqlalchemy.orm import Session

from ..access import require_operate
from ..database import get_db
from ..downloads import attachment
from ..events import assist, service
from ..models import User
from ..scope import OwnerScope, owner_scope_query
from ..security import get_current_user, client_ip
from ..shared.fastjson import FastJSON

router = APIRouter(prefix="/api/incidents", tags=["incidents"])


@router.get("", summary="Danh sách sự cố theo trạng thái, mức và nguồn")
def incidents(status: Optional[str] = Query(default=None, pattern="^(active|open|acked|resolved)$"),
              level: Optional[str] = Query(default=None, pattern="^(warn|bad|crit)$"),
              source: Optional[str] = Query(default=None, max_length=32), days: Optional[int] = Query(default=None, ge=1, le=400),
              osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    out = service.list_incidents(db, status, level, source, days, osc)
    for i in out["items"]:
        i["sig"] = assist.list_sig(i["title"], (i["ci"] or {}).get("name"))      # the page folds the rows with the same problem
    return out


@router.get("/stats", summary="Thống kê sự cố, MTTA và MTTR theo tháng")
def incident_stats(months: int = Query(default=6, ge=1, le=13), osc: OwnerScope = Depends(owner_scope_query),
                   user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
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


@router.get("/report.pdf", summary="Tải PDF báo cáo sự cố và SLA theo tháng")
def report_pdf(month: Optional[str] = Query(default=None), osc: OwnerScope = Depends(owner_scope_query),
               user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """Sự cố & SLA of a month (default: last month); follows the owner filter."""
    from ..report_incidents import build_pdf
    d, m = _report(month, osc, db)
    return attachment(build_pdf(d, user.display_name or user.username), f"ICO_Su_co_SLA_{m}.pdf")


@router.get("/report.xlsx", summary="Tải Excel báo cáo sự cố theo tháng")
def report_xlsx(month: Optional[str] = Query(default=None), osc: OwnerScope = Depends(owner_scope_query),
                user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..excel_incidents import build_xlsx
    d, m = _report(month, osc, db)
    return attachment(build_xlsx(d), f"ICO_Su_co_SLA_{m}.xlsx")


@router.get("/{iid}", summary="Chi tiết một sự cố")
def incident(iid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return service.incident_detail(db, iid)


@router.get("/{iid}/assist", summary="Nguyên nhân khả dĩ và sự cố tương tự của một sự cố")
def incident_assist(iid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """Probable causes ranked by rules, with their evidence, and how similar incidents were handled (events/assist.py)."""
    from ..events import assist
    return assist.assist(db, iid)


@router.post("/{iid}/assist/ai", summary="AI tóm tắt nguyên nhân khả dĩ của sự cố (mặc định tắt)")
def incident_assist_ai(iid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from .. import ai_platform
    from ..events import assist
    from ..shared import ai_transport
    try:
        return assist.ai_summary(db, user, iid)
    except ai_platform.AiBlocked as exc:
        raise HTTPException(409, str(exc)) from exc
    except ai_transport.AiError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/{iid}/assignees", summary="Danh sách người có thể nhận xử lý sự cố")
def incident_assignees(iid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """People this incident can be given to (name only — no email, role or login details). Not a user directory."""
    return service.assignees(db, iid)


@router.post("/bulk/ack", summary="Nhận nhiều sự cố đang mở trong một lần")
def bulk_ack(request: Request, data: Dict[str, Any] = Body(default={}), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    """{ids: [1–200]} → {acked: [ids picked up by this call], skipped: n (not open any more, hidden or unknown)}."""
    return service.bulk_ack(db, user, data.get("ids"), client_ip(request))


@router.post("/{iid}/security", summary="Đánh dấu sự cố an toàn thông tin, ghi nguyên nhân gốc và bài học")
def security_review(iid: int, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    from ..evidence.service import invalidate
    if not isinstance(data.get("security"), bool):
        raise HTTPException(422, "Chọn có hoặc không phải sự cố an toàn thông tin.")
    text = lambda k: data[k] if isinstance(data.get(k), str) else ""      # noqa: E731
    out = service.security_review(db, user, iid, data["security"], text("rootCause"), text("lessons"), client_ip(request))
    invalidate()
    return out


@router.post("/{iid}/{action}", summary="Nhận, giao, ghi phiếu, ghi chú, đóng hoặc hoàn tác sự cố")
def incident_action(iid: int, request: Request, action: str = Path(pattern="^(ack|unack|assign|ticket|note|resolve|reopen)$"),
                    data: Dict[str, Any] = Body(default={}), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    """ack / unack / reopen / assign {assignee} / ticket {note} / note {note} / resolve {note?} — audit_log records who did it."""
    text = lambda k: str(data[k]) if isinstance(data.get(k), (str, int)) else None      # noqa: E731
    return service.act(db, user, iid, action, assignee=text("assignee"), note=text("note"),
                       ip=client_ip(request))


changes_router = APIRouter(prefix="/api/changes", tags=["changes"])


@changes_router.get("", summary="Nhật ký thay đổi từ sự kiện vCenter và so sánh snapshot")
def change_log(kind: Optional[str] = Query(default=None, max_length=32), user_name: Optional[str] = Query(default=None, alias="user", max_length=255),
               q: Optional[str] = Query(default=None, max_length=255), days: int = Query(default=7, ge=1, le=400),
               ci: Optional[int] = Query(default=None, ge=1), osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """Nhật ký thay đổi (G6): vCenter events (who, what, when) + snapshot changes no event explains."""
    from ..events import changes
    return FastJSON(changes.listing(db, kind, user_name, days, q, osc, ci=ci))


@changes_router.get("/stats", summary="Tỷ lệ thay đổi dẫn tới sự cố theo tháng")
def change_failure(months: int = Query(default=12, ge=1, le=13), osc: OwnerScope = Depends(owner_scope_query),
                   user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """Thay đổi → sự cố: share of changes followed by an incident on the same object within 24 h."""
    from ..events import changes
    return changes.failure_stats(db, months, osc)


@changes_router.get("/{change_id}", summary="Chi tiết một thay đổi: sự cố sau đó và thay đổi lân cận")
def change_detail(change_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..events import changes
    r = changes.detail(db, change_id)
    if r is None:
        raise HTTPException(404, "Không tìm thấy thay đổi.")
    return r
