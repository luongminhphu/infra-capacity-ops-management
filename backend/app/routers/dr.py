"""Khôi phục & DR (ICO v2 G9d): report (Backup module users), restore drills (admin), PDF / Excel."""
import json
from typing import Any, Dict

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..downloads import attachment
from ..dr import service
from ..dr.models import RestoreDrill
from ..features import require_feature
from ..models import AuditLog, User
from ..security import get_current_user, require_admin

router = APIRouter(prefix="/api/dr", tags=["dr"], dependencies=[Depends(require_feature("backup"))])


def _changed(db: Session, user: User, action: str, detail: Dict[str, Any]) -> Dict[str, Any]:
    from .. import inbox
    db.add(AuditLog(username=user.username, action=action, detail=json.dumps(detail, ensure_ascii=False, default=str)))
    db.commit()
    inbox.invalidate()
    return service.report(db)


@router.get("")
def report(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return service.report(db)


@router.post("/drills")
def add_drill(data: Dict[str, Any] = Body(...), user: User = Depends(require_admin), db: Session = Depends(get_db)):
    from ..spend.fiscal import today_vn
    try:
        d = service.add_drill(db, data, user.username, today_vn())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return _changed(db, user, "dr.drill.add", {"system": d.system_id, "on": d.drilled_on, "result": d.result})


@router.delete("/drills/{did}")
def delete_drill(did: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    d = db.get(RestoreDrill, did)
    if d is None:
        raise HTTPException(404, "Không có lần diễn tập này.")
    detail = {"system": d.system_id, "on": d.drilled_on}
    db.delete(d)
    return _changed(db, user, "dr.drill.delete", detail)


@router.get("/report.xlsx")
def report_xlsx(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ..excel_dr import build_xlsx
    return attachment(build_xlsx(service.report(db)), "ICO_Khoi_phuc_DR.xlsx")


@router.get("/report.pdf")
def report_pdf(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ..report_dr import build_pdf
    return attachment(build_pdf(service.report(db), user.display_name or user.username), "ICO_Khoi_phuc_DR.pdf")
