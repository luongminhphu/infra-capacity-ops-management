"""Báo cáo vận hành tháng (ICO v2 G10b): PDF of a month (any signed-in user, archived via exports.py) and the settings /
run of the monthly e-mail (admin)."""
import json
from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..downloads import attachment
from ..models import AuditLog, User
from ..monthly import service
from ..security import get_current_user, require_admin

router = APIRouter(prefix="/api/monthly-report", tags=["monthly-report"])


@router.get("/report.pdf")
def report_pdf(month: Optional[str] = Query(None), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ..report_monthly import build_pdf
    from ..spend.fiscal import today_vn
    try:
        m = service.parse_month(month) if month else service.previous_month(today_vn())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    return attachment(build_pdf(service.build(db, m), user.display_name or user.username), service.filename(m))


@router.get("/settings")
def get_settings_(user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return service.config_out(db)


@router.put("/settings")
def put_settings(data: Dict[str, Any] = Body(...), user: User = Depends(require_admin), db: Session = Depends(get_db)):
    try:
        row = service.save_config(db, data, user.username)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    db.add(AuditLog(username=user.username, action="monthly_report.settings",
                    detail=json.dumps({"enabled": row.enabled, "dryRun": row.dry_run, "recipients": row.recipients, "holidays": row.holidays}, ensure_ascii=False)))
    db.commit()
    return service.config_out(db)


@router.post("/run")
def run_now(user: User = Depends(require_admin), db: Session = Depends(get_db)):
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
