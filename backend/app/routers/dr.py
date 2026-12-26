"""Khôi phục & DR (ICO v2 G9d): report (Backup module users), restore drills (admin), PDF / Excel."""
from typing import Any, Dict

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import inbox, undo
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


def _was(d: RestoreDrill) -> Dict[str, Any]:
    return {k: getattr(d, k) for k in ("system_id", "drilled_on", "result", "vm", "rto_minutes", "performed_by", "backup_ref", "evidence", "note")}


@router.put("/drills/{did}", summary="Sửa một lần diễn tập khôi phục")
def edit_drill(did: int, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    from ..spend.fiscal import today_vn
    old = db.get(RestoreDrill, did)
    if old is None:
        raise HTTPException(404, "Không có lần diễn tập này.")
    was = _was(old)
    undo.keep(db, "drill", did, [old], op="edit")               # before add_drill, which changes the row in place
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
    undo.keep(db, "drill", did, [d], op="delete")
    db.delete(d)
    return inbox.changed(db, user, "dr.drill.delete", detail, service.page_report)


@router.post("/drills/{did}/restore", summary="Hoàn tác sửa hoặc xoá một lần diễn tập trong 24 giờ")
def restore_drill(did: int, user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    """The record as it was before the last edit / delete, word for word: a pass from before the proof rule comes back too."""
    kept = undo.take(db, "drill", did)
    now = db.get(RestoreDrill, did)
    if now is not None and kept["op"] == "delete":              # the id belongs to another record now
        raise HTTPException(409, undo.GONE)
    was = _was(now) if now is not None else None
    try:
        db.query(RestoreDrill).filter(RestoreDrill.id == did).delete()
        undo.put_back(db, kept["rows"])
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Chưa hoàn tác được: hệ thống của lần diễn tập này đã bị xoá.") from exc
    return inbox.changed(db, user, "dr.drill.restore", {"id": did, "op": kept["op"], "was": was}, service.page_report)


@router.get("/report.xlsx", summary="Tải Excel báo cáo khôi phục và DR")
def report_xlsx(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..excel_dr import build_xlsx
    return attachment(build_xlsx(service.full_report(db, osc)), "ICO_Khoi_phuc_DR.xlsx")


@router.get("/report.pdf", summary="Tải PDF báo cáo khôi phục và DR")
def report_pdf(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..report_dr import build_pdf
    return attachment(build_pdf(service.full_report(db, osc), user.display_name or user.username), "ICO_Khoi_phuc_DR.pdf")
