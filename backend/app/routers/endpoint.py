"""Sức khoẻ hạ tầng → Bảo vệ endpoint (Sophos Central, đợt E7): coverage, agent health, alerts; PDF / Excel.
Read-only over the database; any user of the full app; the owner filter keeps the VMs of the selected systems."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..downloads import attachment
from ..endpoint import service
from ..models import User
from ..scope import OwnerScope, owner_scope_query
from ..security import get_current_user

router = APIRouter(prefix="/api/endpoint", tags=["endpoint"])


def _data(db: Session, osc: OwnerScope):
    out = service.report(db, osc)
    out["ownerScope"] = osc.describe(db) if osc.active else ""
    return out


@router.get("")
def endpoint_report(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _data(db, osc)


@router.get("/report.pdf")
def report_pdf(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ..report_endpoint import build_pdf
    return attachment(build_pdf(_data(db, osc), user.display_name or user.username), "ICO_Bao_ve_endpoint.pdf")


@router.get("/report.xlsx")
def report_xlsx(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ..excel_endpoint import build_xlsx
    return attachment(build_xlsx(_data(db, osc)), "ICO_Bao_ve_endpoint.xlsx")
