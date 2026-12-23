"""Tài sản → Thiết bị Data Center (dc_assets.py).

GET    /api/assets/dc                          — danh sách + tuổi + bảo hành / license ghép theo SN (mọi người dùng;
                                                 chi tiết Opex chỉ cho người có quyền xem Chi phí)
POST   /api/assets/dc/import/preview           — đọc file Excel, không ghi (admin)
POST   /api/assets/dc/import/commit?markMissing — ghi các dòng hợp lệ trong một giao dịch (admin)
POST   /api/assets/dc · PUT /api/assets/dc/{id} — thêm / sửa tay một thiết bị (admin)
POST   /api/assets/dc/receive                  — nhận một lô cùng model theo danh sách serial, gắn dự án Capex nếu có; dryRun = xem trước (admin)
POST   /api/assets/dc/bulk-update              — sửa hàng loạt 10 trường của tối đa 2000 thiết bị; dryRun = xem trước (admin)
POST   /api/assets/dc/decision                 — quyết định Thay thế / Dùng tiếp (admin hoặc Biên tập Chi phí)
DELETE /api/assets/dc/{id}                     — xoá một thiết bị (admin)
GET    /api/assets/dc/kinds                    — loại thiết bị + mẫu mã tài sản (mọi người dùng)
POST · PUT · DELETE /api/assets/dc/kinds[/{code}] — danh mục loại (admin)
POST · PUT · DELETE /api/assets/dc/categories[/{code}] — nhóm thiết bị tự thêm; danh sách trả cùng GET /kinds (admin)
POST   /api/assets/dc/{id}/clear-prev-tag · /clear-prev-tags — xoá mã cũ của một thiết bị / mọi thiết bị (admin)
PUT    /api/assets/dc/asset-code-rule          — lưu mẫu mã tài sản (admin)
POST   /api/assets/dc/asset-code               — sinh mã cho một thiết bị, không ghi (admin)
POST   /api/assets/dc/recode                   — đổi mã toàn bộ: xem trước / áp (admin)
POST   /api/assets/dc/kinds/apply-suggestions  — gán loại theo gợi ý (admin)
GET    /api/assets/dc/linkage · /linkage.xlsx    — liên thông dữ liệu thiết bị: độ phủ + thiết bị thiếu liên kết (mọi người dùng; mã Opex chỉ cho người xem Chi phí)
POST   /api/assets/dc/{id}/apply-measured     — cập nhật SN / model / hãng từ số đo Zabbix, chỉ nhận tên trường (admin)
POST   /api/assets/dc/aged-mail/preview · /aged-mail — nháp email trình cấp trên về các thiết bị đó (.eml, không gửi; mọi người dùng)
GET    /api/assets/dc/aged-report.pdf · .xlsx   — báo cáo thiết bị dùng từ 5 năm + đề xuất (mọi người dùng; mã hợp đồng chỉ ở Excel cho người xem Chi phí)
POST   /api/assets/dc/list.xlsx               — Excel các thiết bị đang lọc trên trang, gửi Audit (mọi người dùng; NCC chỉ cho người xem Chi phí)
GET    /api/assets/dc/catalog.pdf · .xlsx?site= — danh mục thiết bị và tủ rack, có bản vẽ mặt tủ (mọi người dùng; không có mã hợp đồng)
File .xlsx tối đa 10 MB."""
import datetime as dt
import json

from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import dc_assets, dc_profile, dcim_linkage, inbox
from ..config import get_settings
from ..database import get_db
from ..downloads import attachment, stamp
from ..features import get_features, is_on
from ..models import AuditLog, DcAsset, User, utcnow
from ..monitoring.devices import FIELD_LABELS as MEASURED_FIELDS
from ..racks import service as rack_service
from ..racks.models import DcSite
from ..racks.text import site_suffix
from ..scope import OwnerScope, owner_scope_query
from ..security import get_current_user, require_admin
from ..shared import workers
from ..shared.xlsx_io import read_upload
from ..spend import capex, service as spend_service
from ..spend.models import SpendVendor
from ..spend.fiscal import today_vn

router = APIRouter(prefix="/api/assets/dc", tags=["dc-assets"])
MAX_BYTES = 10 * 1024 * 1024
MAX_LIST_ROWS = 5000


def _opex_detail(db: Session, user: User) -> bool:
    from ..services.entities import _spend_ok
    return _spend_ok(user, get_features(db))


def _need_spend(db: Session, user: User) -> None:
    if not _opex_detail(db, user):
        raise HTTPException(403, "Cần quyền Chi phí để gán nhà cung cấp.")


@router.get("", summary="Danh sách thiết bị Data Center")
def list_assets(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = get_settings()
    return dc_assets.listing(db, today_vn(), s.asset_age_limit_months, s.asset_age_warn_months, _opex_detail(db, user))


@router.get("/linkage", summary="Liên thông dữ liệu của thiết bị Data Center")
def linkage(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return dcim_linkage.build(db, today_vn(), _opex_detail(db, user))


@router.get("/linkage.xlsx", summary="Tải Excel liên thông dữ liệu thiết bị Data Center")
def linkage_xlsx(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ..excel_dcim_linkage import build_xlsx
    return attachment(build_xlsx(dcim_linkage.build(db, today_vn(), _opex_detail(db, user))), f"ICO_Lien_thong_thiet_bi_DC_{stamp()}.xlsx")


@router.post("/receive", summary="Nhận thiết bị theo lô (xem trước / tạo)")
def receive(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin), db: Session = Depends(get_db)):
    """All rows or none. `capexCode` = the devices are bought by that Capex project (role new)."""
    common, dry, gen = data.get("common"), data.get("dryRun", True), data.get("genTag", False)
    if not isinstance(dry, bool) or not isinstance(gen, bool):
        raise HTTPException(400, "Tham số dryRun hoặc genTag không hợp lệ.")
    code = str(data.get("capexCode") or "").strip()
    if code and not is_on(get_features(db), "spend"):
        raise HTTPException(403, "Module Chi phí đang tắt, không gắn được dự án Capex.")
    if isinstance(common, dict) and common.get("vendorId") not in (None, ""):
        _need_spend(db, user)
    project = None
    if code:
        project = capex.find_project(db, code, lock=not dry)
        if project is None:
            raise HTTPException(404, f"Không tìm thấy dự án Capex {code}.")
    try:
        p = dc_assets.receive_plan(db, common, data.get("rows"), gen, today_vn())
        if project:
            capex.check_assets(db, project, "new", len(p["rows"]))
        if dry:
            return {**p, "capex": {"code": project.code, "name": project.name} if project else None}
        if p["errors"]:
            i, r = next((i, r) for i, r in enumerate(p["rows"], 1) if r["status"] == "error")
            raise HTTPException(400, f"Dòng {i} ({r['serial'] or 'trống'}): {r['messages'][0]}")
        ids = [a.id for a in dc_assets.receive_apply(db, common, p, user.username)]
        if project:
            capex.add_assets(db, project, "new", ids, user.username)
            spend_service.audit(db, user, request, "spend.capex.assets", code=project.code, role="new", add=ids, remove=[])
        _audit(request, db, user, "dc_assets.receive", {"count": len(ids), "ids": ids, "capexCode": code or None})
        db.commit()
    except dc_assets.ImportError_ as exc:
        db.rollback()
        raise HTTPException(400, str(exc))
    except capex.AssetError as exc:
        db.rollback()
        raise HTTPException(409 if exc.closed else 400, str(exc))
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Thiết bị trùng định danh hoặc vừa được sửa ở phiên khác, xem trước lại.")
    inbox.invalidate()
    return {"created": len(ids), "ids": ids, "capexCode": code or None}


@router.get("/{asset_id}/profile", summary="Hồ sơ 360° của một thiết bị Data Center")
def device_profile(asset_id: int, user: User = Depends(get_current_user), osc: OwnerScope = Depends(owner_scope_query),
                   db: Session = Depends(get_db)):
    return dc_profile.profile(db, user, asset_id, osc, today_vn())


@router.post("/{asset_id}/apply-measured", summary="Cập nhật thiết bị Data Center từ số đo Zabbix")
def apply_measured(asset_id: int, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin),
                   db: Session = Depends(get_db)):
    """Takes field NAMES; the values are re-derived from the Zabbix rows here (never from the body). `expect` = the values the admin saw,
    compared only: a different value now → 409. asset_key stays."""
    a = db.get(DcAsset, asset_id)
    if a is None:
        raise HTTPException(404, "Không tìm thấy thiết bị.")
    names = data.get("fields")
    want = {f for f in names if isinstance(f, str) and f in MEASURED_FIELDS} if isinstance(names, list) else set()
    if not want:
        raise HTTPException(400, "Chọn ít nhất một trường cần cập nhật.")
    expect = data.get("expect") if isinstance(data.get("expect"), dict) else {}
    found = {p["field"]: p for p in dc_profile.measured_proposals(db, a)}
    if any(f not in found or expect.get(f) != found[f]["new"] for f in want):
        raise HTTPException(409, "Số đo đã đổi, tải lại.")
    for f in want:
        setattr(a, f, found[f]["new"])
    if "serial" in want:
        a.serial_key = dc_assets.serial_key(a.serial)
    a.imported_at, a.updated_by = dt.datetime.utcnow(), user.username
    _audit(request, db, user, "dc_assets.apply_measured", {"id": a.id, "fields": {f: [found[f]["old"], found[f]["new"]] for f in sorted(want)}})
    db.commit()
    inbox.invalidate()
    return {"updated": sorted(want)}


def _aged(db: Session, detail: bool) -> Dict[str, Any]:
    s = get_settings()
    return dc_assets.aged_report(db, today_vn(), s.asset_age_limit_months, s.asset_age_warn_months, detail)


@router.get("/aged-report.pdf", summary="Tải PDF thiết bị dùng từ 5 năm")
def aged_pdf(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ..report_dc_aged import build_pdf
    return attachment(build_pdf(_aged(db, False), user.display_name or user.username), f"ICO_Thiet_bi_tren_5_nam_{stamp()}.pdf")


@router.get("/aged-report.xlsx", summary="Tải Excel thiết bị dùng từ 5 năm")
def aged_xlsx(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ..excel_dc_aged import build_xlsx
    return attachment(build_xlsx(_aged(db, _opex_detail(db, user))), f"ICO_Thiet_bi_tren_5_nam_{stamp()}.xlsx")


def _aged_mail(db: Session, data: Dict[str, Any]):
    """(report without contract codes, checked form) of the proposal e-mail."""
    from .. import dc_aged_mail
    try:
        opts = dc_aged_mail.clean(data, today_vn())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    d = _aged(db, False)
    if not d["items"]:
        raise HTTPException(409, "Chưa có thiết bị nào đủ ngưỡng tuổi để trình.")
    return d, opts


@router.post("/aged-mail/preview", summary="Xem trước email trình thay thiết bị dùng từ 5 năm")
def aged_mail_preview(data: Dict[str, Any] = Body(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ..dc_aged_mail import render
    d, opts = _aged_mail(db, data)
    subject, text, body = render(d, opts, user.display_name or user.username)
    return {"to": opts["to"], "cc": opts["cc"], "subject": subject, "text": text, "html": body}


@router.post("/aged-mail", summary="Tải nháp email trình thay thiết bị (.eml)")
def aged_mail(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ..dc_aged_mail import eml
    d, opts = _aged_mail(db, data)
    if not opts["to"]:
        raise HTTPException(400, "Nhập ít nhất một người nhận.")
    out = eml(d, opts, user.display_name or user.username)
    _audit(request, db, user, "dc_assets.aged_mail.download", {"devices": d["kpis"]["devices"]})      # no address, no note
    db.commit()
    return attachment(out, f"Trinh_thay_thiet_bi_{stamp()}.eml")


def _catalog(db: Session, site: Optional[str]) -> Dict[str, Any]:
    s = get_settings()
    try:
        site_id = rack_service.parse_site(db, site)
    except rack_service.RackError as exc:
        raise HTTPException(422, str(exc))
    return dc_assets.catalog(db, utcnow(), s.asset_age_limit_months, s.asset_age_warn_months, site_id)


@router.get("/catalog.pdf", summary="Tải PDF danh mục thiết bị và tủ rack")
def catalog_pdf(site: Optional[str] = Query(None), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ..report_dc_catalog import build_pdf
    d = _catalog(db, site)
    return attachment(build_pdf(d, user.display_name or user.username), f"ICO_Danh_muc_thiet_bi_tu_rack{site_suffix(d)}_{stamp()}.pdf")


@router.get("/catalog.xlsx", summary="Tải Excel danh mục thiết bị và tủ rack")
def catalog_xlsx(site: Optional[str] = Query(None), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ..excel_dc_catalog import build_xlsx
    d = _catalog(db, site)
    return attachment(build_xlsx(d), f"ICO_Danh_muc_thiet_bi_tu_rack{site_suffix(d)}_{stamp()}.xlsx")


@router.post("/list.xlsx", summary="Tải Excel danh sách thiết bị đang lọc")
def list_xlsx(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """`ids` = the devices shown on the page, `filters` = its filter in words. Every value is read again here, never taken from the body."""
    from ..excel_dc_list import build_xlsx
    try:
        ids = set(dc_assets.bulk_ids(data.get("ids"), MAX_LIST_ROWS))
    except dc_assets.ImportError_ as exc:
        raise HTTPException(400, str(exc))
    d = list_assets(user, db)
    d["total"] = len(d["items"])
    d["items"] = [x for x in d["items"] if x["id"] in ids]
    if not d["items"]:
        raise HTTPException(404, "Các thiết bị này không còn trong sổ, tải lại trang.")
    d.update(filters=str(data.get("filters") or "").strip()[:500], by=user.display_name or user.username)
    out = workers.run(build_xlsx, d)
    _audit(request, db, user, "dc_assets.list.download", {"rows": len(d["items"]), "vendor": d["opexDetail"], "filters": d["filters"]})
    db.commit()
    return attachment(out, f"ICO_Danh_sach_thiet_bi_{stamp()}.xlsx")


@router.get("/warranty-check", summary="Đối chiếu bảo hành Dell (OME) với Opex")
def warranty_check(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Dell warranty (OME) ↔ Opex reconciliation (hardware/warranty.py). Opex code / title only for users who may
    see Chi phí; the others get the coverage state and end date."""
    from sqlalchemy import func
    from ..hardware import warranty
    from ..hardware.models import HwSourceState
    keys = [c.key for c in get_settings().hardware()]
    detail = _opex_detail(db, user)
    from ..correlation.rules import WARRANTY_RULE
    from ..correlation.service import ignored_codes
    hidden = ignored_codes(db, WARRANTY_RULE.values())               # "Bỏ qua" on Đối soát dữ liệu hides it here too
    items = [it for it in warranty.reconcile(db, today_vn()) if it["code"] not in hidden] if keys else []
    if not detail:
        for it in items:
            if it["opex"]:
                it["opex"] = {"state": it["opex"]["state"], "end": it["opex"]["end"]}
    at = db.query(func.max(HwSourceState.warranty_at)).filter(HwSourceState.source_key.in_(keys or [""])).scalar()
    return {"configured": bool(keys), "warrantyAt": at.isoformat() + "Z" if at else None, "opexDetail": detail,
            "cases": [{"case": k, "code": v[0], "label": v[1], "level": v[2]} for k, v in warranty.CASES.items()],
            "items": items}


@router.post("/bulk-update", summary="Sửa hàng loạt thiết bị Data Center")
def bulk_update(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin),
                db: Session = Depends(get_db)):
    if isinstance(data.get("fields"), dict) and "vendorId" in data["fields"]:
        _need_spend(db, user)
    mode = data.get("notesMode", "append")
    if mode not in ("append", "replace") or not isinstance(data.get("dryRun", False), bool):
        raise HTTPException(400, "Tham số notesMode hoặc dryRun không hợp lệ.")
    try:
        ids = dc_assets.bulk_ids(data.get("ids"))
        vals = dc_assets.bulk_values(db, data.get("fields"), mode)
        found = {a.id: a for a in db.query(DcAsset).filter(DcAsset.id.in_(ids)).all()}
        diff = dc_assets.bulk_diff(found.values(), vals, mode)
    except dc_assets.ImportError_ as exc:
        raise HTTPException(400, str(exc))
    out = {"unchanged": len(found) - len(diff), "missing": len(ids) - len(found)}
    if data.get("dryRun"):
        return {"changes": diff, **out, "warnings": dc_assets.bulk_warnings(diff, found, today_vn(), get_settings().asset_age_limit_months)}
    if not diff:
        return {"updated": 0, **out}
    dc_assets.bulk_apply(found, diff, user.username)
    new = {dc_assets.BULK_FIELD[c]: v for c, v in vals.items()}
    _audit(request, db, user, "dc_assets.bulk_update",
           {"fields": new, "notesMode": mode, "count": len(diff), "old": {d["id"]: {f: c[0] for f, c in d["changes"].items()} for d in diff}})
    db.commit()
    inbox.invalidate()
    return {"updated": len(diff), **out}


@router.post("/import/preview", summary="Xem trước nhập danh sách thiết bị từ Excel")
async def preview(request: Request, file: UploadFile = File(...), user: User = Depends(require_admin), db: Session = Depends(get_db)):
    data = await read_upload(request, file, MAX_BYTES)

    def _run():
        parsed = dc_assets.parse(data, dc_assets.kinds(db), dc_assets.categories(db))
        return dc_assets.public_plan(parsed, dc_assets.plan(db, parsed, False))
    try:
        return await run_in_threadpool(_run)
    except dc_assets.ImportError_ as exc:
        raise HTTPException(422, str(exc))


@router.post("/import/commit", summary="Nhập danh sách thiết bị từ Excel")
async def commit(request: Request, markMissing: bool = False, file: UploadFile = File(...),
                 user: User = Depends(require_admin), db: Session = Depends(get_db)):
    data = await read_upload(request, file, MAX_BYTES)
    name = (file.filename or "")[:120]

    def _run():
        parsed = dc_assets.parse(data, dc_assets.kinds(db), dc_assets.categories(db))
        p = dc_assets.plan(db, parsed, markMissing)
        try:
            res = dc_assets.apply(db, p, user.username)
            res["errors"] = len(parsed["errors"]) + len(p["conflicts"])
            _audit(request, db, user, "dc_assets.import", {"file": name, **res})
            db.commit()
        except Exception:
            db.rollback()
            raise
        return res
    try:
        res = await run_in_threadpool(_run)
    except dc_assets.ImportError_ as exc:
        raise HTTPException(422, str(exc))
    inbox.invalidate()
    return res


def _save(request: Request, db: Session, user: User, a, data: Dict[str, Any], action: str):
    if "vendorId" in data:
        _need_spend(db, user)
    try:
        a = dc_assets.save_manual(db, a, data, user.username)
        db.flush()
    except dc_assets.ImportError_ as exc:
        db.rollback()
        raise HTTPException(400, str(exc))
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Thiết bị trùng định danh (asset tag hoặc SN + tên) hoặc vừa được sửa ở phiên khác, tải lại rồi thử lại.")
    _audit(request, db, user, action, {"id": a.id, "deviceId": a.device_id, "assetTag": a.asset_tag})
    db.commit()
    inbox.invalidate()
    return {"id": a.id}


TOKEN_HELP = [
    {"token": "{site}", "text": "Mã Site: theo tủ rack, không có thì Site gán cho thiết bị, rồi theo ô Vị trí"},
    {"token": "{group}", "text": "Mã nhóm của loại thiết bị (vd NET, SYS, SEC)"},
    {"token": "{type}", "text": "Mã loại thiết bị (vd SW, SR)"},
    {"token": "{year}", "text": "Năm đưa vào dùng (không có thì năm hiện tại)"},
    {"token": "{now}", "text": "Năm hiện tại"},
    {"token": "{sn1}…{sn10}", "text": "N ký tự cuối của SN (sn4 = 4 ký tự cuối)"},
]
PREVIEW_ROWS = 500


def _audit(request: Request, db: Session, user: User, action: str, detail: Dict[str, Any]) -> None:
    db.add(AuditLog(username=user.username, action=action, client_ip=request.client.host if request.client else None,
                    detail=json.dumps(detail, default=str)))


def _kind_write(request: Request, db: Session, user: User, action: str, code: str, fn):
    try:
        out = fn()
        _audit(request, db, user, action, {"code": code})
        db.commit()
    except dc_assets.KindInUse as exc:
        db.rollback()
        raise HTTPException(409, str(exc))
    except dc_assets.ImportError_ as exc:
        db.rollback()
        raise HTTPException(400, str(exc))
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Danh mục vừa được sửa ở phiên khác, tải lại rồi thử lại.")
    return out


@router.get("/kinds", summary="Loại thiết bị và mẫu mã tài sản")
def list_kinds(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"kinds": dc_assets.kinds(db), "categories": dc_assets.categories(db), "template": dc_assets.get_template(db),
            "sites": [{"id": s.id, "code": s.code, "name": s.name} for s in db.query(DcSite).order_by(DcSite.code)],
            "defaultTemplate": dc_assets.DEFAULT_TEMPLATE, "tokens": TOKEN_HELP}


@router.post("/kinds", summary="Thêm loại thiết bị")
def create_kind(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin),
                db: Session = Depends(get_db)):
    code = str(data.get("code") or "")
    return _kind_write(request, db, user, "dc_assets.kind_create", code.upper(),
                       lambda: dc_assets.kind_dict(dc_assets.save_kind(db, code, data, user.username, True)))


@router.put("/kinds/{code}", summary="Sửa loại thiết bị")
def update_kind(code: str, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin),
                db: Session = Depends(get_db)):
    return _kind_write(request, db, user, "dc_assets.kind_update", code.upper(),
                       lambda: dc_assets.kind_dict(dc_assets.save_kind(db, code, data, user.username, False)))


@router.delete("/kinds/{code}", summary="Xoá loại thiết bị")
def remove_kind(code: str, request: Request, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return _kind_write(request, db, user, "dc_assets.kind_delete", code.upper(),
                       lambda: dc_assets.delete_kind(db, code) or {"ok": True})


@router.post("/categories", summary="Thêm nhóm thiết bị")
def create_category(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin),
                    db: Session = Depends(get_db)):
    code = str(data.get("code") or "")
    return _kind_write(request, db, user, "dc_assets.category_create", code,
                       lambda: dc_assets.save_category(db, code, str(data.get("name") or ""), True))


@router.put("/categories/{code}", summary="Đổi tên nhóm thiết bị")
def update_category(code: str, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin),
                    db: Session = Depends(get_db)):
    return _kind_write(request, db, user, "dc_assets.category_update", code,
                       lambda: dc_assets.save_category(db, code, str(data.get("name") or ""), False))


@router.delete("/categories/{code}", summary="Xoá nhóm thiết bị")
def remove_category(code: str, request: Request, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return _kind_write(request, db, user, "dc_assets.category_delete", code,
                       lambda: dc_assets.delete_category(db, code) or {"ok": True})


def _clear_prev(request: Request, db: Session, user: User, action: str, asset_id=None):
    cleared = dc_assets.clear_prev_tags(db, user.username, asset_id)
    _audit(request, db, user, action, {"count": len(cleared), "cleared": cleared})   # every code: the audit is the only way back
    db.commit()
    inbox.invalidate()
    return {"cleared": len(cleared)}


@router.post("/clear-prev-tags", summary="Xoá mã cũ của mọi thiết bị")
def clear_prev_tags(request: Request, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return _clear_prev(request, db, user, "dc_assets.clear_prev_tags")


@router.post("/{asset_id}/clear-prev-tag", summary="Xoá mã cũ của một thiết bị")
def clear_prev_tag(asset_id: int, request: Request, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    a = db.get(DcAsset, asset_id)
    if not a:
        raise HTTPException(404, "Không có thiết bị này.")
    if not a.asset_tag_prev:
        raise HTTPException(400, "Thiết bị không có mã cũ.")
    return _clear_prev(request, db, user, "dc_assets.clear_prev_tag", asset_id)


@router.put("/asset-code-rule", summary="Lưu mẫu mã tài sản")
def save_code_rule(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin),
                   db: Session = Depends(get_db)):
    raw = str(data.get("template") or "").strip()
    try:
        tpl = dc_assets.validate_template(raw) if raw else ""
    except dc_assets.ImportError_ as exc:
        raise HTTPException(400, str(exc))
    dc_assets.set_template(db, tpl)
    _audit(request, db, user, "dc_assets.code_rule", {"template": tpl or None})
    db.commit()
    return {"template": dc_assets.get_template(db)}


@router.post("/asset-code", summary="Sinh mã tài sản cho một thiết bị (không ghi)")
def make_asset_code(data: Dict[str, Any] = Body(...), user: User = Depends(require_admin), db: Session = Depends(get_db)):
    try:
        return dc_assets.make_code(db, data, today_vn())
    except dc_assets.ImportError_ as exc:
        raise HTTPException(400, str(exc))


@router.post("/recode", summary="Đổi mã tài sản toàn bộ (xem trước / áp dụng)")
def recode_assets(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin),
                  db: Session = Depends(get_db)):
    tpl = dc_assets.get_template(db)
    p = dc_assets.recode_plan(db, tpl, today_vn())
    if data.get("dryRun", True):
        return {"template": tpl, "same": p["same"], "total": len(p["changes"]), "totalSkipped": len(p["skipped"]),
                "changes": p["changes"][:PREVIEW_ROWS], "skipped": p["skipped"][:PREVIEW_ROWS]}
    expect = data.get("expect")
    if isinstance(expect, bool) or expect != len(p["changes"]):
        raise HTTPException(409, "Danh sách đổi mã đã thay đổi từ lúc xem trước, xem lại.")
    n = dc_assets.recode_apply(db, p, user.username)
    _audit(request, db, user, "dc_assets.recode",
           {"template": tpl, "changed": n, "sample": [[c["old"], c["new"]] for c in p["changes"][:50]]})
    db.commit()
    inbox.invalidate()
    return {"changed": n, "skipped": len(p["skipped"])}


@router.post("/kinds/apply-suggestions", summary="Gán loại thiết bị theo gợi ý")
def apply_kind_suggestions(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin),
                           db: Session = Depends(get_db)):
    hits = dc_assets.kind_suggestions(db)
    items = [{"id": a.id, "deviceId": a.device_id, "kind": k} for a, k in hits]
    if data.get("dryRun", True):
        return {"total": len(items), "items": items[:PREVIEW_ROWS]}
    n = dc_assets.apply_kind_suggestions(db, hits, user.username)
    _audit(request, db, user, "dc_assets.kind_apply", {"count": n, "sample": items[:50]})
    db.commit()
    return {"updated": n}


@router.post("/vendors/apply-suggestions", summary="Gán nhà cung cấp theo gợi ý")
def apply_vendor_suggestions(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin),
                             db: Session = Depends(get_db)):
    _need_spend(db, user)
    hits = dc_assets.vendor_suggestions(db, today_vn())
    if data.get("dryRun", True):
        names = dict(db.query(SpendVendor.id, SpendVendor.name).filter(SpendVendor.id.in_({v for _, v in hits[:PREVIEW_ROWS]})))
        items = [{"id": a.id, "deviceId": a.device_id, "vendorId": v, "vendorName": names.get(v)} for a, v in hits[:PREVIEW_ROWS]]
        return {"total": len(hits), "items": items}
    dc_assets.apply_vendor_suggestions(db, hits, user.username)
    _audit(request, db, user, "dc_assets.vendor_apply", {"count": len(hits), "pairs": {a.id: v for a, v in hits}})
    db.commit()
    inbox.invalidate()
    return {"updated": len(hits)}


@router.post("", summary="Thêm thiết bị Data Center")
def create_asset(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin),
                 db: Session = Depends(get_db)):
    return _save(request, db, user, None, data, "dc_assets.create")


@router.put("/{asset_id}", summary="Sửa thiết bị Data Center")
def update_asset(asset_id: int, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin),
                 db: Session = Depends(get_db)):
    a = db.get(DcAsset, asset_id)
    if not a:
        raise HTTPException(404, "Không có thiết bị này.")
    return _save(request, db, user, a, data, "dc_assets.update")


def _decider(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
    """Lifecycle decisions belong to the budget planners too: admin, or a spend editor (Chi phí bật)."""
    from ..security import is_admin
    from ..spend.roles import has_role
    if is_admin(user) or (get_features(db).get("spend") is not False and has_role(user, "editor")):
        return user
    raise HTTPException(403, "Cần quyền quản trị hoặc Biên tập Chi phí.")


@router.post("/decision", summary="Chọn Thay thế / Dùng tiếp cho thiết bị")
def decide(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(_decider), db: Session = Depends(get_db)):
    """Thay thế / Dùng tiếp for some devices: `ids`, or every device of a plan line (`groupOf` = its sourceId,
    `fiscalYear` = the plan's year)."""
    if data.get("groupOf"):
        from ..spend import fiscal, settings as spend_settings
        try:
            year = int(data.get("fiscalYear"))
        except (TypeError, ValueError):
            raise HTTPException(400, "Thiếu năm kế hoạch.")
        _ys, ye = fiscal.fiscal_range(year, spend_settings.load(db).fiscal_start_month)
        assets = dc_assets.group_of(db, int(data["groupOf"]), ye)
    else:
        ids = [int(i) for i in (data.get("ids") or [])][:2000]
        assets = db.query(DcAsset).filter(DcAsset.id.in_(ids or [-1])).all()
    if not assets:
        raise HTTPException(404, "Không có thiết bị nào.")
    try:
        n = dc_assets.set_decision(db, assets, data, user.username)
    except dc_assets.ImportError_ as exc:
        db.rollback()
        raise HTTPException(400, str(exc))
    _audit(request, db, user, "dc_assets.decision",
           {"decision": data.get("decision"), "reason": data.get("reason"), "until": data.get("until"),
            "devices": [a.device_id for a in assets][:50], "count": n})
    db.commit()
    inbox.invalidate()
    return {"updated": n}


@router.delete("/{asset_id}", summary="Xoá thiết bị Data Center")
def delete_asset(asset_id: int, request: Request, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    a = db.get(DcAsset, asset_id)
    if not a:
        raise HTTPException(404, "Không có thiết bị này.")
    from ..spend.models import CapexAsset, CapexProject
    links = db.query(CapexAsset).filter(CapexAsset.asset_id == a.id)       # SQLite demo does not cascade
    codes = sorted({c for (c,) in db.query(CapexProject.code).filter(CapexProject.id.in_(links.with_entities(CapexAsset.project_id)))})
    _audit(request, db, user, "dc_assets.delete", {"deviceId": a.device_id, "assetTag": a.asset_tag, **({"capex": codes} if codes else {})})
    links.delete(synchronize_session=False)
    db.query(DcAsset).filter(DcAsset.parent_id == a.id).update({"parent_id": None})   # SQLite does not enforce ON DELETE SET NULL
    db.delete(a)
    db.commit()
    inbox.invalidate()
    return {"ok": True}
