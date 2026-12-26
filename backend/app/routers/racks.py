"""Kiểm kê → Thiết bị Data Center → Rack & điện (racks/).

GET    /api/racks                       — rack, U, công suất, mức; máy OME chưa có trong danh sách DC
GET    /api/racks/fit?u=&w=&kg=           — đặt thêm máy n U, w W vào rack nào
GET    /api/racks/overlay                 — lớp phủ sơ đồ phòng: tuổi, bảo hành, sự cố, owner theo rack
GET    ... ?site=<id>|none              — chỉ rack của một site (none = chưa gán); gồm /fit, /report.pdf, /report.xlsx
POST   /api/racks · PUT / DELETE /api/racks/{id} — khai rack, kèm khu vực + ô (cageId, gridRow, gridCol) (admin);
                                          POST nhận cloneFrom / cloneItems = nhân bản tủ (nhánh điện + thiết bị thụ động)
POST   /api/racks/sites · PUT / DELETE /api/racks/sites/{id} — khai site DC / DR / HO (admin)
POST   /api/racks/cages · PUT / DELETE /api/racks/cages/{id} — khu vực lồng quây hàng × cột (admin)
PUT    /api/racks/placement/{asset_id}  — đặt / bỏ vị trí, mặt gắn, nhánh điện và công suất khai của một thiết bị (admin)
POST   /api/racks/{rack_id}/reservations · PUT / DELETE /api/racks/reservations/{id} — giữ chỗ U / điện / kg cho dự án (admin)
POST   /api/racks/{rack_id}/check         — kiểm kê tủ: so mã đã quét với sơ đồ; save = ghi kết quả lần kiểm kê (admin)
GET    /api/racks/types · POST / PUT / DELETE /api/racks/types/{id} — thư viện mẫu thiết bị + model chưa có mẫu (ghi: admin)
POST   /api/racks/{rack_id}/items · PUT / DELETE /api/racks/items/{id} — thiết bị thụ động (patch panel, ODF, tấm che…) (admin)
GET    /api/racks/import/template.xlsx · POST /import/preview|commit — nhập vị trí thiết bị từ Excel, xem trước rồi ghi (admin)
GET    /api/racks/report.pdf · report.xlsx — báo cáo Rack & điện
GET    /api/racks/elevation.pdf?site=&rack= — bản vẽ mặt tủ trước / sau, mỗi rack một trang"""
import json
from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..access import prune, require_operate
from ..database import get_db
from ..downloads import attachment, stamp
from ..config import get_settings
from ..models import AuditLog, DcAsset, User, utcnow
from ..racks import check, importer, overlay, service
from ..racks.models import DcCage, DcDeviceType, DcRack, DcRackItem, DcReservation, DcSite
from ..racks.text import site_suffix, site_text
from ..security import get_current_user, client_ip
from ..shared.fastjson import FastJSON
from ..shared.xlsx_io import read_upload
from ..spend.fiscal import today_vn

router = APIRouter(prefix="/api/racks", tags=["racks"])


def _audit(db: Session, request: Request, user: User, action: str, detail: Dict[str, Any]) -> None:
    db.add(AuditLog(username=user.username, action=action, client_ip=client_ip(request),
                    detail=json.dumps(detail)))


def _site(db: Session, site: Optional[str]):
    try:
        return service.parse_site(db, site)
    except service.RackError as exc:
        raise HTTPException(422, str(exc))


@router.get("", summary="Rack: U đã dùng, công suất và mức")
def list_racks(site: Optional[str] = Query(None), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return FastJSON(service.report(db, utcnow(), _site(db, site)))


@router.get("/overlay", summary="Lớp phủ sơ đồ phòng: tuổi, bảo hành, sự cố, owner theo tủ")
def rack_overlay(site: Optional[str] = Query(None), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    s = get_settings()
    out = overlay.build(db, today_vn(), _site(db, site), s.asset_age_limit_months, s.asset_age_warn_months)
    for lenses in out["racks"].values():
        prune(user, lenses, {"incidents": "incidents", "owner": "owners"})
    return out


@router.get("/fit", summary="Đặt thêm máy vào rack nào")
def fit(u: int = Query(..., ge=1, le=60), w: int = Query(..., ge=1, le=20000), kg: Optional[float] = Query(None, ge=0, le=5000),
        site: Optional[str] = Query(None), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return service.fit(db, utcnow(), u, w, _site(db, site), kg)


@router.get("/report.pdf", summary="Tải PDF báo cáo Rack & điện")
def report_pdf(site: Optional[str] = Query(None), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..report_racks import build_pdf
    rep = service.report(db, utcnow(), _site(db, site))
    return attachment(build_pdf(rep, user.display_name or user.username), f"ICO_Rack_dien{site_suffix(rep)}_{stamp()}.pdf")


@router.get("/report.xlsx", summary="Tải Excel báo cáo Rack & điện")
def report_xlsx(site: Optional[str] = Query(None), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..excel_racks import build_xlsx
    rep = service.report(db, utcnow(), _site(db, site))
    return attachment(build_xlsx(rep), f"ICO_Rack_dien{site_suffix(rep)}_{stamp()}.xlsx")


@router.get("/elevation.pdf", summary="Tải PDF bản vẽ mặt tủ")
def elevation_pdf(site: Optional[str] = Query(None), rack: Optional[int] = Query(None), user: User = Depends(get_current_user),
                  db: Session = Depends(get_db, scope="function")):
    from ..report_rack_elevation import build
    rep = service.report(db, utcnow(), _site(db, site))
    if rack is not None and not any(r["id"] == rack for r in rep["racks"]):
        raise HTTPException(404, "Không có rack này.")
    return attachment(build(rep, site_text(rep), rack), f"ICO_Ban_ve_mat_tu{site_suffix(rep)}_{stamp()}.pdf")


def _get(db: Session, model, obj_id: int, msg: str):
    o = db.get(model, obj_id)
    if not o:
        raise HTTPException(404, msg)
    return o


def _write(request: Request, db: Session, user: User, save, obj, data: Dict[str, Any], action: str, clash: str, extra=None,
           name_of=lambda o: o.name):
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
    detail = {"id": obj.id, "name": name_of(obj), **(extra(obj) if extra else {})}
    _audit(db, request, user, action, detail)
    return obj


@router.post("/sites", summary="Thêm site")
def create_site(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    s = _write(request, db, user, service.save_site, None, data, "racks.site.create", "Đã có site cùng mã.")
    db.commit()
    return {"id": s.id}


@router.put("/sites/{site_id}", summary="Sửa site")
def update_site(site_id: int, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate),
                db: Session = Depends(get_db, scope="function")):
    s = _write(request, db, user, service.save_site, _get(db, DcSite, site_id, "Không có site này."), data, "racks.site.update",
               "Đã có site cùng mã.")
    db.commit()
    return {"id": s.id}


@router.delete("/sites/{site_id}", summary="Xoá site")
def delete_site(site_id: int, request: Request, user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    s = _get(db, DcSite, site_id, "Không có site này.")
    try:
        service.delete_site(db, s)
    except service.RackError as exc:
        raise HTTPException(422, str(exc))
    _audit(db, request, user, "racks.site.delete", {"id": s.id, "code": s.code})
    db.commit()
    return {"ok": True}


@router.post("/cages", summary="Thêm khu vực lồng quây")
def create_cage(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    c = _write(request, db, user, service.save_cage, None, data, "racks.cage.create", "Đã có khu vực cùng tên.")
    db.commit()
    return {"id": c.id}


@router.put("/cages/{cage_id}", summary="Sửa khu vực lồng quây")
def update_cage(cage_id: int, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate),
                db: Session = Depends(get_db, scope="function")):
    c = _write(request, db, user, service.save_cage, _get(db, DcCage, cage_id, "Không có khu vực này."), data, "racks.cage.update",
               "Đã có khu vực cùng tên.")
    db.commit()
    return {"id": c.id}


@router.delete("/cages/{cage_id}", summary="Xoá khu vực lồng quây")
def delete_cage(cage_id: int, request: Request, user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    c = _get(db, DcCage, cage_id, "Không có khu vực này.")
    _audit(db, request, user, "racks.cage.delete", {"id": c.id, "name": c.name})
    service.delete_cage(db, c)
    db.commit()
    return {"ok": True}


@router.get("/types", summary="Mẫu thiết bị và model chưa có mẫu")
def list_types(user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return service.types(db)


_TYPE_CLASH = "Đã có mẫu cho model này."


def _model(t: DcDeviceType) -> str:
    return t.model


@router.post("/types", summary="Thêm mẫu thiết bị")
def create_type(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    t = _write(request, db, user, service.save_type, None, data, "racks.type.create", _TYPE_CLASH,
               name_of=_model)
    db.commit()
    return {"id": t.id}


@router.put("/types/{type_id}", summary="Sửa mẫu thiết bị")
def update_type(type_id: int, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate),
                db: Session = Depends(get_db, scope="function")):
    t = _write(request, db, user, service.save_type, _get(db, DcDeviceType, type_id, "Không có mẫu này."), data, "racks.type.update",
               _TYPE_CLASH, name_of=_model)
    db.commit()
    return {"id": t.id}


@router.delete("/types/{type_id}", summary="Xoá mẫu thiết bị")
def delete_type(type_id: int, request: Request, user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    t = _get(db, DcDeviceType, type_id, "Không có mẫu này.")
    _audit(db, request, user, "racks.type.delete", {"id": t.id, "model": t.model})
    service.delete_type(db, t)
    db.commit()
    return {"ok": True}


@router.get("/import/template.xlsx", summary="Tải Excel mẫu nhập vị trí thiết bị")
def import_template(user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    return attachment(importer.template(db), f"ICO_mau_vi_tri_thiet_bi_{stamp()}.xlsx")


async def _import(request: Request, file: UploadFile, allow_move: bool, user: User, db: Session, commit: bool):
    data = await read_upload(request, file, 5 * 1024 * 1024)
    name = (file.filename or "")[:120]

    def _run():
        try:
            res = importer.run(db, importer.parse(data), user.username, allow_move)
            if commit:
                done = [[x["deviceId"], x["rack"], x["uText"], x["fromText"]] for x in res["rows"]
                        if x["status"] in ("place", "move")]   # who moved where, not only counts (Gate 2 F4)
                _audit(db, request, user, "racks.import", {"file": name, **res["counts"], "rows": done})
                db.commit()
            else:
                db.rollback()            # the result is already built: nothing of the preview stays
            return res
        except Exception:
            db.rollback()
            raise
    try:
        return await run_in_threadpool(_run)
    except importer.ImportError_ as exc:
        raise HTTPException(422, str(exc))


@router.post("/import/preview", summary="Xem trước nhập vị trí thiết bị từ Excel")
async def import_preview(request: Request, allowMove: bool = False, file: UploadFile = File(...), user: User = Depends(require_operate),
                         db: Session = Depends(get_db, scope="function")):
    return await _import(request, file, allowMove, user, db, False)


@router.post("/import/commit", summary="Nhập vị trí thiết bị từ Excel")
async def import_commit(request: Request, allowMove: bool = False, file: UploadFile = File(...), user: User = Depends(require_operate),
                        db: Session = Depends(get_db, scope="function")):
    return await _import(request, file, allowMove, user, db, True)


def _save(request: Request, db: Session, user: User, r, data: Dict[str, Any], action: str, clone=None):
    """`clone` = (source rack id, items to copy), written in the same transaction."""
    more = {"clonedFrom": clone[0], "copiedItems": len(clone[1])} if clone else {}
    r = _write(request, db, user, service.save_rack, r, data, action, "Tên tủ hoặc ô vừa bị người khác dùng. Tải lại trang.",
               lambda o: {"cageId": o.cage_id, "gridRow": o.grid_row, "gridCol": o.grid_col, **more})
    if clone:
        service.copy_items(db, clone[1], r.id, user.username)
    warnings = service.overflow_warnings(db, r)
    db.commit()
    return {"id": r.id, "warnings": warnings}


@router.post("", summary="Thêm rack")
def create_rack(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate),
                db: Session = Depends(get_db, scope="function")):
    """`cloneFrom` (rack id) + `cloneItems` (default true): also copy that rack's passive items, in the same transaction."""
    src, with_items = data.get("cloneFrom"), data.get("cloneItems", True)
    if src is not None and type(src) is not int:           # bool is an int subclass: not an id
        raise HTTPException(422, "cloneFrom phải là số nguyên.")
    if type(with_items) is not bool:
        raise HTTPException(422, "cloneItems phải là true hoặc false.")
    if src is not None:
        _get(db, DcRack, src, "Không có rack gốc để nhân bản.")
    items = service.passive_items(db, src) if src is not None and with_items else []
    out = _save(request, db, user, None, data, "racks.create", None if src is None else (src, items))
    return {**out, "copiedItems": len(items)}


@router.put("/placement/{asset_id}", summary="Đặt thiết bị vào rack")
def place(asset_id: int, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate),
          db: Session = Depends(get_db, scope="function")):
    a = db.get(DcAsset, asset_id)
    if not a:
        raise HTTPException(404, "Không có thiết bị này.")
    try:
        warnings = service.place(db, a, data, user.username, client_ip(request))
    except service.RackError as exc:
        db.rollback()
        raise HTTPException(422, str(exc))
    db.commit()
    return {"ok": True, "warnings": warnings}


def _item_audit(db: Session, request: Request, user: User, action: str, i: DcRackItem) -> None:
    _audit(db, request, user, action, {"id": i.id, "rackId": i.rack_id, "kind": i.kind, "label": i.label, "partner": i.partner, "uStart": i.u_start,
                                       "uHeight": i.u_height, "face": i.face, "powerW": i.power_w, "feed": i.feed})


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
def create_item(rack_id: int, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate),
                db: Session = Depends(get_db, scope="function")):
    return _save_item(request, db, user, None, _get(db, DcRack, rack_id, "Không có rack này."), data, "racks.item.create")


@router.put("/items/{item_id}", summary="Sửa thiết bị thụ động")
def update_item(item_id: int, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate),
                db: Session = Depends(get_db, scope="function")):
    return _save_item(request, db, user, _get(db, DcRackItem, item_id, "Không có thiết bị thụ động này."), None, data, "racks.item.update")


@router.delete("/items/{item_id}", summary="Xoá thiết bị thụ động")
def delete_item(item_id: int, request: Request, user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    i = _get(db, DcRackItem, item_id, "Không có thiết bị thụ động này.")
    _item_audit(db, request, user, "racks.item.delete", i)
    service.delete_item(db, i)
    db.commit()
    return {"ok": True}


def _save_reservation(request: Request, db: Session, user: User, res, rack, data: Dict[str, Any], action: str):
    try:
        res, warnings = service.save_reservation(db, res, rack, data, user.username)
    except service.RackError as exc:
        db.rollback()
        raise HTTPException(422, str(exc))
    _audit(db, request, user, action, {"id": res.id, "rackId": res.rack_id, "project": res.project, "uStart": res.u_start,
                                       "uHeight": res.u_height, "until": res.until.isoformat()})
    db.commit()
    return {"id": res.id, "warnings": warnings}


@router.post("/{rack_id}/reservations", summary="Giữ chỗ trong rack cho dự án")
def create_reservation(rack_id: int, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate),
                       db: Session = Depends(get_db, scope="function")):
    return _save_reservation(request, db, user, None, _get(db, DcRack, rack_id, "Không có rack này."), data, "racks.reservation.create")


@router.put("/reservations/{res_id}", summary="Sửa chỗ giữ")
def update_reservation(res_id: int, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate),
                       db: Session = Depends(get_db, scope="function")):
    return _save_reservation(request, db, user, _get(db, DcReservation, res_id, "Không có chỗ giữ này."), None, data,
                             "racks.reservation.update")


@router.delete("/reservations/{res_id}", summary="Xoá chỗ giữ")
def delete_reservation(res_id: int, request: Request, user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    res = _get(db, DcReservation, res_id, "Không có chỗ giữ này.")
    _audit(db, request, user, "racks.reservation.delete", {"id": res.id, "rackId": res.rack_id, "project": res.project})
    service.delete_reservation(db, res)
    db.commit()
    return {"ok": True}


@router.post("/{rack_id}/check", summary="Kiểm kê tủ: so mã đã quét với sơ đồ")
def check_rack(rack_id: int, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate),
               db: Session = Depends(get_db, scope="function")):
    r = _get(db, DcRack, rack_id, "Không có rack này.")
    args = (db, r, data.get("codes", []), data.get("ticked", []))
    try:
        if not data.get("save"):
            return check.compare(*args)
        out = check.save(*args, user.username, client_ip(request))
    except service.RackError as exc:
        raise HTTPException(422, str(exc))
    db.commit()
    return out


@router.put("/{rack_id}", summary="Sửa rack")
def update_rack(rack_id: int, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate),
                db: Session = Depends(get_db, scope="function")):
    return _save(request, db, user, _get(db, DcRack, rack_id, "Không có rack này."), data, "racks.update")


@router.delete("/{rack_id}", summary="Xoá rack")
def delete_rack(rack_id: int, request: Request, user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    r = _get(db, DcRack, rack_id, "Không có rack này.")
    _audit(db, request, user, "racks.delete", {"id": r.id, "name": r.name})
    service.delete_rack(db, r, user.username, client_ip(request))
    db.commit()
    return {"ok": True}
