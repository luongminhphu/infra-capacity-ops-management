"""Kiểm kê → Thiết bị Data Center → Rack & điện (racks/).

GET    /api/racks                       — rack, U, công suất, mức; máy OME chưa có trong danh sách DC
GET    /api/racks/fit?u=&w=             — đặt thêm máy n U, w W vào rack nào
POST   /api/racks · PUT / DELETE /api/racks/{id} — khai rack (admin)
PUT    /api/racks/placement/{asset_id}  — đặt / bỏ vị trí và công suất khai của một thiết bị (admin)
GET    /api/racks/report.pdf · report.xlsx — báo cáo Rack & điện"""
import datetime as dt
import json
from typing import Any, Dict

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from ..database import get_db
from ..downloads import attachment
from ..models import AuditLog, DcAsset, User
from ..racks import service
from ..racks.models import DcRack
from ..security import get_current_user, require_admin

router = APIRouter(prefix="/api/racks", tags=["racks"])


def _audit(db: Session, request: Request, user: User, action: str, detail: Dict[str, Any]) -> None:
    db.add(AuditLog(username=user.username, action=action, client_ip=request.client.host if request.client else None,
                    detail=json.dumps(detail)))


def _now() -> dt.datetime:
    return dt.datetime.utcnow()


@router.get("", summary="Rack: U đã dùng, công suất và mức")
def list_racks(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return service.report(db, _now())


@router.get("/fit", summary="Đặt thêm máy vào rack nào")
def fit(u: int = Query(..., ge=1, le=60), w: int = Query(..., ge=1, le=20000), user: User = Depends(get_current_user),
        db: Session = Depends(get_db)):
    return service.fit(db, _now(), u, w)


@router.get("/report.pdf", summary="Tải PDF báo cáo Rack & điện")
def report_pdf(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ..report_racks import build_pdf
    return attachment(build_pdf(service.report(db, _now()), user.display_name or user.username), "ICO_Rack_dien.pdf")


@router.get("/report.xlsx", summary="Tải Excel báo cáo Rack & điện")
def report_xlsx(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ..excel_racks import build_xlsx
    return attachment(build_xlsx(service.report(db, _now())), "ICO_Rack_dien.xlsx")


def _rack(db: Session, rack_id: int) -> DcRack:
    r = db.get(DcRack, rack_id)
    if not r:
        raise HTTPException(404, "Không có rack này.")
    return r


def _save(request: Request, db: Session, user: User, r, data: Dict[str, Any], action: str):
    try:
        r = service.save_rack(db, r, data, user.username)
        db.flush()
    except service.RackError as exc:
        db.rollback()
        raise HTTPException(422, str(exc))
    _audit(db, request, user, action, {"id": r.id, "name": r.name})
    warnings = service.overflow_warnings(db, r)
    db.commit()
    return {"id": r.id, "warnings": warnings}


@router.post("", summary="Thêm rack")
def create_rack(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin),
                db: Session = Depends(get_db)):
    return _save(request, db, user, None, data, "racks.create")


@router.put("/placement/{asset_id}", summary="Đặt thiết bị vào rack")
def place(asset_id: int, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin),
          db: Session = Depends(get_db)):
    a = db.get(DcAsset, asset_id)
    if not a:
        raise HTTPException(404, "Không có thiết bị này.")
    try:
        warnings = service.place(db, a, data, user.username)
    except service.RackError as exc:
        db.rollback()
        raise HTTPException(422, str(exc))
    _audit(db, request, user, "racks.place", {"id": a.id, "deviceId": a.device_id, "rackId": a.rack_id, "uStart": a.u_start,
                                              "uHeight": a.u_height, "powerW": a.power_w})
    db.commit()
    return {"ok": True, "warnings": warnings}


@router.put("/{rack_id}", summary="Sửa rack")
def update_rack(rack_id: int, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin),
                db: Session = Depends(get_db)):
    return _save(request, db, user, _rack(db, rack_id), data, "racks.update")


@router.delete("/{rack_id}", summary="Xoá rack")
def delete_rack(rack_id: int, request: Request, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    r = _rack(db, rack_id)
    _audit(db, request, user, "racks.delete", {"id": r.id, "name": r.name})
    service.delete_rack(db, r)
    db.commit()
    return {"ok": True}
