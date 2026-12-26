"""Báo cáo vận hành tháng (ICO v2 G10b): PDF of a month (any signed-in user, archived via exports.py) and the settings /
run of the monthly e-mail (admin)."""
import json
from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..downloads import attachment
from ..models import AuditLog, User
from ..monthly import service, weekly
from ..security import get_current_user, require_admin

router = APIRouter(prefix="/api/monthly-report", tags=["monthly-report"])


@router.get("/report.pdf", summary="Tải PDF báo cáo tháng")
def report_pdf(month: Optional[str] = Query(None), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..report_monthly import build_pdf
    from ..spend.fiscal import today_vn
    try:
        m = service.parse_month(month) if month else service.previous_month(today_vn())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    return attachment(build_pdf(service.build(db, m), user.display_name or user.username), service.filename(m))


@router.get("/settings", summary="Đọc cài đặt báo cáo tháng")
def get_settings_(user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    return service.config_out(db)


@router.put("/settings", summary="Lưu cài đặt báo cáo tháng")
def put_settings(data: Dict[str, Any] = Body(...), user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    try:
        row = service.save_config(db, data, user.username)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    db.add(AuditLog(username=user.username, action="monthly_report.settings",
                    detail=json.dumps({"enabled": row.enabled, "dryRun": row.dry_run, "recipients": row.recipients, "holidays": row.holidays,
                                         "weeklyEnabled": row.weekly_enabled, "weeklyDryRun": row.weekly_dry_run}, ensure_ascii=False)))
    db.commit()
    return service.config_out(db)


@router.post("/run", summary="Dựng và gửi báo cáo tháng trước ngay")
def run_now(user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    """Build / queue last month's report now (outside the first working day); still one e-mail per recipient per month."""
    if not service.config(db).enabled:
        raise HTTPException(400, "Báo cáo tháng đang tắt — bật rồi lưu trước.")
    try:
        res = service.tick(db, force=True)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    db.add(AuditLog(username=user.username, action="monthly_report.run", detail=json.dumps(res or {}, ensure_ascii=False)))
    db.commit()
    return {"result": res, **service.config_out(db)}


@router.post("/run-weekly", summary="Gửi bản tin tuần trước ngay")
def run_weekly_now(user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    """Queue / send last week's digest now (outside the due day); still one e-mail per recipient per week. A dry run only queues."""
    c = service.config(db)
    if not c.weekly_enabled:
        raise HTTPException(400, "Bản tin tuần đang tắt — bật bản tin tuần và lưu trước.")
    try:
        res = weekly.tick_weekly(db, force=True)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    db.add(AuditLog(username=user.username, action="monthly_report.run_weekly", detail=json.dumps(res or {}, ensure_ascii=False)))
    db.commit()
    return {"result": res, **service.config_out(db)}


@router.get("/weekly/preview", summary="Xem trước bản tin tuần, không gửi")
def weekly_preview(user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    """Last week's digest as it would be mailed (subject + HTML for a sandboxed iframe); sends nothing."""
    from ..spend.fiscal import today_vn
    m = weekly.render(weekly.build_week(db, today_vn()))
    return {"subject": m["subject"], "html": m["html"]}
