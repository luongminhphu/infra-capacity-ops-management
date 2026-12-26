"""Khôi phục & DR (ICO v2 G9d): report (Backup module users), restore drills (admin), PDF / Excel."""
from typing import Any, Dict

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import inbox
from ..access import require_operate
from ..database import get_db
from ..downloads import attachment
from ..dr import service
from ..dr.models import RestoreDrill
from ..features import require_feature
from ..models import User
from ..scope import OwnerScope, owner_scope_query
from ..security import get_current_user
from ..shared.fastjson import FastJSON
from ..timeutil import iso_tree

router = APIRouter(prefix="/api/dr", tags=["dr"], dependencies=[Depends(require_feature("backup"))])


@router.get("", summary="Báo cáo khôi phục và DR: RPO, diễn tập, VCSA, WORM")
def report(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return FastJSON(service.page_report(db, osc=osc))


@router.get("/clients/{key}", summary="Điểm khôi phục và baseline của một client backup")
def client(key: str, osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """Restore points of one backup client + the baseline of a what-if (its real Full size and change rate, its policies)."""
    res = service.client_detail(db, key[:255], osc)
    if osc.active and res["vm"] is None:
        raise HTTPException(404, "Client không thuộc hệ thống / owner đang chọn.")
    return iso_tree(res)


@router.post("/simulate", summary="Mô phỏng điểm khôi phục và dung lượng theo policy")
def simulate_policies(data: Dict[str, Any] = Body(...), user: User = Depends(get_current_user)):
    """What-if: restore points + storage of one VM under up to 3 policies (pure, nothing stored)."""
    from ..dr import simulate
    try:
        return iso_tree(simulate.compare(data))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/drills", summary="Ghi một lần diễn tập khôi phục")
def add_drill(data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    from ..spend.fiscal import today_vn
    try:
        d = service.add_drill(db, data, user.username, today_vn())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    out = inbox.changed(db, user, "dr.drill.add", {"system": d.system_id, "on": d.drilled_on, "result": d.result}, service.page_report)
    return {**out, "addedId": d.id}


@router.put("/drills/{did}", summary="Sửa một lần diễn tập khôi phục")
def edit_drill(did: int, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    from ..spend.fiscal import today_vn
    old = db.get(RestoreDrill, did)
    if old is None:
        raise HTTPException(404, "Không có lần diễn tập này.")
    was = {k: getattr(old, k) for k in ("system_id", "drilled_on", "result", "vm", "rto_minutes", "performed_by", "backup_ref", "evidence", "note")}
    try:
        d = service.add_drill(db, data, user.username, today_vn(), old)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return inbox.changed(db, user, "dr.drill.edit", {"id": did, "was": was, "on": d.drilled_on, "result": d.result, "vm": d.vm, "rto": d.rto_minutes}, service.page_report)


@router.delete("/drills/{did}", summary="Xoá một lần diễn tập khôi phục")
def delete_drill(did: int, user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    d = db.get(RestoreDrill, did)
    if d is None:
        raise HTTPException(404, "Không có lần diễn tập này.")
    detail = {"system": d.system_id, "on": d.drilled_on}
    db.delete(d)
    return inbox.changed(db, user, "dr.drill.delete", detail, service.page_report)


@router.get("/report.xlsx", summary="Tải Excel báo cáo khôi phục và DR")
def report_xlsx(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..excel_dr import build_xlsx
    return attachment(build_xlsx(service.report(db, osc=osc)), "ICO_Khoi_phuc_DR.xlsx")


@router.get("/report.pdf", summary="Tải PDF báo cáo khôi phục và DR")
def report_pdf(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..report_dr import build_pdf
    return attachment(build_pdf(service.report(db, osc=osc), user.display_name or user.username), "ICO_Khoi_phuc_DR.pdf")
