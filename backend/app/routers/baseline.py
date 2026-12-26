"""Baseline cấu hình ESXi / cluster / VM (ICO v2 G9a): report (everyone), rules and exceptions (admin), Excel / PDF."""
from typing import Any, Dict

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import inbox
from ..access import require_operate
from ..baseline import service
from ..baseline.models import CfgException
from ..database import get_db
from ..downloads import attachment
from ..models import User
from ..security import get_current_user, require_admin

router = APIRouter(prefix="/api/baseline", tags=["baseline"])


@router.get("", summary="Báo cáo lệch cấu hình so với baseline")
def report(user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return service.report(db)


@router.put("/rules/{rule}", summary="Bật / tắt hoặc đổi tham số một quy tắc baseline")
def save_rule(rule: str, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    reason = str(data.get("reason") or "").strip()[:500]
    # turning a control off hides its findings (ISO evidence): it needs a reason, kept in the audit log
    if data.get("enabled") is False and not reason and any(r["rule"] == rule and r["enabled"] for r in service.rules(db)):
        raise HTTPException(422, "Tắt quy tắc cần lý do.")
    try:
        service.save_rule(db, rule, data, user.username)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return inbox.changed(db, user, "baseline.rule", {"rule": rule, **{k: data.get(k) for k in ("enabled", "level", "param")}, **({"reason": reason} if reason else {})}, service.report)


@router.post("/exceptions", summary="Thêm ngoại lệ cho quy tắc baseline")
def add_exception(data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    from ..spend.fiscal import today_vn
    try:
        e = service.add_exception(db, data, user.username, today_vn())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return inbox.changed(db, user, "baseline.exception.add", {"rule": e.rule, "scope": e.scope, "entity": e.entity, "until": e.until, "reason": e.reason}, service.report)


@router.delete("/exceptions/{eid}", summary="Xoá ngoại lệ của quy tắc baseline")
def delete_exception(eid: int, user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    e = db.get(CfgException, eid)
    if e is None:
        raise HTTPException(404, "Không có ngoại lệ này.")
    detail = {"rule": e.rule, "entity": e.entity}
    db.delete(e)
    return inbox.changed(db, user, "baseline.exception.delete", detail, service.report)


@router.get("/report.xlsx", summary="Tải Excel báo cáo lệch cấu hình")
def report_xlsx(user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..excel_baseline import build_xlsx
    return attachment(build_xlsx(service.report(db)), "ICO_Baseline_cau_hinh.xlsx")


@router.get("/report.pdf", summary="Tải PDF báo cáo lệch cấu hình")
def report_pdf(user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..report_baseline import build_pdf
    return attachment(build_pdf(service.report(db), user.display_name or user.username), "ICO_Baseline_cau_hinh.pdf")
