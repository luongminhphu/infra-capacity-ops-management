"""Kiểm kê → Thiết bị Data Center → Rack & điện (racks/).

GET    /api/racks                       — rack, U, công suất, mức; máy OME chưa có trong danh sách DC
GET    /api/racks/fit?u=&w=             — đặt thêm máy n U, w W vào rack nào
GET    ... ?site=<id>|none              — chỉ rack của một site (none = chưa gán); gồm /fit, /report.pdf, /report.xlsx
POST   /api/racks · PUT / DELETE /api/racks/{id} — khai rack, kèm khu vực + ô (cageId, gridRow, gridCol) (admin)
POST   /api/racks/sites · PUT / DELETE /api/racks/sites/{id} — khai site DC / DR / HO (admin)
POST   /api/racks/cages · PUT / DELETE /api/racks/cages/{id} — khu vực lồng quây hàng × cột (admin)
PUT    /api/racks/placement/{asset_id}  — đặt / bỏ vị trí, mặt gắn và công suất khai của một thiết bị (admin)
POST   /api/racks/{rack_id}/items · PUT / DELETE /api/racks/items/{id} — thiết bị thụ động (patch panel, ODF, tấm che…) (admin)
GET    /api/racks/report.pdf · report.xlsx — báo cáo Rack & điện"""
import json
from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..downloads import attachment, stamp
from ..models import AuditLog, DcAsset, User, utcnow
from ..racks import service
from ..racks.models import DcCage, DcRack, DcRackItem, DcSite
from ..security import get_current_user, require_admin

router = APIRouter(prefix="/api/racks", tags=["racks"])


def _audit(db: Session, request: Request, user: User, action: str, detail: Dict[str, Any]) -> None:
    db.add(AuditLog(username=user.username, action=action, client_ip=request.client.host if request.client else None,
                    detail=json.dumps(detail)))


def _site(db: Session, site: Optional[str]):
    try:
        return service.parse_site(db, site)
    except service.RackError as exc:
        raise HTTPException(422, str(exc))


def _site_suffix(rep: Dict[str, Any]) -> str:
    s = rep["site"]
    return "" if not s else f"_{s['code']}" if s["code"] else "_chua_gan_site"


@router.get("", summary="Rack: U đã dùng, công suất và mức")
def list_racks(site: Optional[str] = Query(None), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return service.report(db, utcnow(), _site(db, site))


@router.get("/fit", summary="Đặt thêm máy vào rack nào")
def fit(u: int = Query(..., ge=1, le=60), w: int = Query(..., ge=1, le=20000), site: Optional[str] = Query(None),
        user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return service.fit(db, utcnow(), u, w, _site(db, site))


@router.get("/report.pdf", summary="Tải PDF báo cáo Rack & điện")
def report_pdf(site: Optional[str] = Query(None), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ..report_racks import build_pdf
    rep = service.report(db, utcnow(), _site(db, site))
    return attachment(build_pdf(rep, user.display_name or user.username), f"ICO_Rack_dien{_site_suffix(rep)}_{stamp()}.pdf")


@router.get("/report.xlsx", summary="Tải Excel báo cáo Rack & điện")
def report_xlsx(site: Optional[str] = Query(None), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ..excel_racks import build_xlsx
    rep = service.report(db, utcnow(), _site(db, site))
    return attachment(build_xlsx(rep), f"ICO_Rack_dien{_site_suffix(rep)}_{stamp()}.xlsx")


def _get(db: Session, model, obj_id: int, msg: str):
    o = db.get(model, obj_id)
    if not o:
        raise HTTPException(404, msg)
    return o


def _write(request: Request, db: Session, user: User, save, obj, data: Dict[str, Any], action: str, clash: str, extra=None):
    """Shared save path of site / cage / rack: RackError and a lost unique race both answer 422."""
    try:
        obj = save(db, obj, data, user.username)
        db.flush()
    except service.RackError as exc:
        db.rollback()
        raise HTTPException(422, str(exc))
    except IntegrityError:
        db.rollback()
        raise HTTPException(422, clash)
    detail = {"id": obj.id, "name": obj.name, **(extra(obj) if extra else {})}
    _audit(db, request, user, action, detail)
    return obj


@router.post("/sites", summary="Thêm site")
def create_site(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin), db: Session = Depends(get_db)):
    s = _write(request, db, user, service.save_site, None, data, "racks.site.create", "Đã có site cùng mã.")
    db.commit()
    return {"id": s.id}


@router.put("/sites/{site_id}", summary="Sửa site")
def update_site(site_id: int, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin),
                db: Session = Depends(get_db)):
    s = _write(request, db, user, service.save_site, _get(db, DcSite, site_id, "Không có site này."), data, "racks.site.update",
               "Đã có site cùng mã.")
    db.commit()
    return {"id": s.id}


@router.delete("/sites/{site_id}", summary="Xoá site")
def delete_site(site_id: int, request: Request, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    s = _get(db, DcSite, site_id, "Không có site này.")
    try:
        service.delete_site(db, s)
    except service.RackError as exc:
        raise HTTPException(422, str(exc))
    _audit(db, request, user, "racks.site.delete", {"id": s.id, "code": s.code})
    db.commit()
    return {"ok": True}


@router.post("/cages", summary="Thêm khu vực lồng quây")
def create_cage(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin), db: Session = Depends(get_db)):
    c = _write(request, db, user, service.save_cage, None, data, "racks.cage.create", "Đã có khu vực cùng tên.")
    db.commit()
    return {"id": c.id}


@router.put("/cages/{cage_id}", summary="Sửa khu vực lồng quây")
def update_cage(cage_id: int, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin),
                db: Session = Depends(get_db)):
    c = _write(request, db, user, service.save_cage, _get(db, DcCage, cage_id, "Không có khu vực này."), data, "racks.cage.update",
               "Đã có khu vực cùng tên.")
    db.commit()
    return {"id": c.id}


@router.delete("/cages/{cage_id}", summary="Xoá khu vực lồng quây")
def delete_cage(cage_id: int, request: Request, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    c = _get(db, DcCage, cage_id, "Không có khu vực này.")
    _audit(db, request, user, "racks.cage.delete", {"id": c.id, "name": c.name})
    service.delete_cage(db, c)
    db.commit()
    return {"ok": True}


def _save(request: Request, db: Session, user: User, r, data: Dict[str, Any], action: str):
    r = _write(request, db, user, service.save_rack, r, data, action, "Tên tủ hoặc ô vừa bị người khác dùng. Tải lại trang.",
               lambda o: {"cageId": o.cage_id, "gridRow": o.grid_row, "gridCol": o.grid_col})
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
                                              "uHeight": a.u_height, "face": a.face, "powerW": a.power_w})
    db.commit()
    return {"ok": True, "warnings": warnings}


def _item_audit(db: Session, request: Request, user: User, action: str, i: DcRackItem) -> None:
    _audit(db, request, user, action, {"id": i.id, "rackId": i.rack_id, "kind": i.kind, "label": i.label, "uStart": i.u_start,
                                       "uHeight": i.u_height, "face": i.face})


def _save_item(request: Request, db: Session, user: User, item, rack, data: Dict[str, Any], action: str):
    try:
        item, warnings = service.save_item(db, item, rack, data, user.username)
    except service.RackError as exc:
        db.rollback()
        raise HTTPException(422, str(exc))
    _item_audit(db, request, user, action, item)
    db.commit()
    return {"id": item.id, "warnings": warnings}


@router.post("/{rack_id}/items", summary="Thêm thiết bị thụ động vào rack")
def create_item(rack_id: int, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin),
                db: Session = Depends(get_db)):
    return _save_item(request, db, user, None, _get(db, DcRack, rack_id, "Không có rack này."), data, "racks.item.create")


@router.put("/items/{item_id}", summary="Sửa thiết bị thụ động")
def update_item(item_id: int, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin),
                db: Session = Depends(get_db)):
    return _save_item(request, db, user, _get(db, DcRackItem, item_id, "Không có thiết bị thụ động này."), None, data, "racks.item.update")


@router.delete("/items/{item_id}", summary="Xoá thiết bị thụ động")
def delete_item(item_id: int, request: Request, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    i = _get(db, DcRackItem, item_id, "Không có thiết bị thụ động này.")
    _item_audit(db, request, user, "racks.item.delete", i)
    service.delete_item(db, i)
    db.commit()
    return {"ok": True}


@router.put("/{rack_id}", summary="Sửa rack")
def update_rack(rack_id: int, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin),
                db: Session = Depends(get_db)):
    return _save(request, db, user, _get(db, DcRack, rack_id, "Không có rack này."), data, "racks.update")


@router.delete("/{rack_id}", summary="Xoá rack")
def delete_rack(rack_id: int, request: Request, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    r = _get(db, DcRack, rack_id, "Không có rack này.")
    _audit(db, request, user, "racks.delete", {"id": r.id, "name": r.name})
    service.delete_rack(db, r)
    db.commit()
    return {"ok": True}
