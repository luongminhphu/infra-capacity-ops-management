"""Backup → Flex Appliance (N0b-2a): read-only over the database (flex/service.py). Any signed-in user of the full app; the
Owner filter only narrows the failed jobs shown next to an issue."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..features import require_feature
from ..flex import service
from ..models import User
from ..scope import OwnerScope, owner_scope_query
from ..security import get_current_user
from ..timeutil import iso_tree

router = APIRouter(prefix="/api/flex", tags=["backup"], dependencies=[Depends(require_feature("backup"))])


@router.get("", summary="Flex Appliance — phần cứng, dung lượng, nhận định")
def flex_report(source: Optional[str] = Query(default=None, max_length=64), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return iso_tree(service.report(db, source))


@router.get("/report.pdf", summary="Tải PDF báo cáo Flex Appliance")
def flex_pdf(source: Optional[str] = Query(default=None, max_length=64), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..downloads import attachment, stamp
    from ..report_flex import build_pdf
    return attachment(build_pdf(iso_tree(service.report(db, source)), user.display_name or user.username), f"ICO_Flex_Appliance_{stamp()}.pdf")


@router.get("/report.xlsx", summary="Tải Excel báo cáo Flex Appliance")
def flex_xlsx(source: Optional[str] = Query(default=None, max_length=64), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..downloads import attachment, stamp
    from ..excel_flex import build_xlsx
    return attachment(build_xlsx(iso_tree(service.report(db, source))), f"ICO_Flex_Appliance_{stamp()}.xlsx")


@router.get("/issues/{issue_id}", summary="Chi tiết một vấn đề của Flex Appliance")
def flex_issue(issue_id: str, source: str = Query(max_length=64), osc: OwnerScope = Depends(owner_scope_query),
               user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    out = service.issue(db, source, issue_id[:32], osc)
    if out is None:
        raise HTTPException(404, "Không tìm thấy vấn đề này")
    return iso_tree(out)
