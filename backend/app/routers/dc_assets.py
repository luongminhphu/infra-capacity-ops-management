"""Tài sản → Thiết bị Data Center (dc_assets.py).

GET    /api/assets/dc                          — danh sách + tuổi + bảo hành / license ghép theo SN (mọi người dùng;
                                                 chi tiết Opex chỉ cho người có quyền xem Chi phí)
POST   /api/assets/dc/import/preview           — đọc file Excel, không ghi (admin)
POST   /api/assets/dc/import/commit?markMissing — ghi các dòng hợp lệ trong một giao dịch (admin)
POST   /api/assets/dc · PUT /api/assets/dc/{id} — thêm / sửa tay một thiết bị (admin)
POST   /api/assets/dc/receive                  — nhận một lô cùng model theo danh sách serial, gắn dự án Capex nếu có; dryRun = xem trước (admin)
POST   /api/assets/dc/lookup                   — dán một serial / một dòng Excel → ô điền sẵn cho form Thêm thiết bị, không ghi (admin)
POST   /api/assets/dc/bulk-update              — sửa hàng loạt 10 trường của tối đa 2000 thiết bị; dryRun = xem trước (admin)
POST   /api/assets/dc/decision                 — quyết định Thay thế / Dùng tiếp (admin hoặc Biên tập Chi phí)
DELETE /api/assets/dc/{id} · POST /{id}/restore — xoá một thiết bị, hoàn tác xoá trong 24 giờ (admin)
GET    /api/assets/dc/kinds                    — loại thiết bị + mẫu mã tài sản (mọi người dùng)
POST · PUT · DELETE /api/assets/dc/kinds[/{code}] — danh mục loại (admin)
POST · PUT · DELETE /api/assets/dc/categories[/{code}] — nhóm thiết bị tự thêm; danh sách trả cùng GET /kinds (admin)
POST   /api/assets/dc/{id}/clear-prev-tag · /clear-prev-tags — xoá mã cũ của một thiết bị / mọi thiết bị (admin)
PUT    /api/assets/dc/asset-code-rule          — lưu mẫu mã tài sản (admin)
POST   /api/assets/dc/asset-code               — sinh mã cho một thiết bị, không ghi (admin)
POST   /api/assets/dc/recode                   — đổi mã toàn bộ: xem trước / áp (admin)
GET    /api/assets/dc/suggestions              — đề xuất điền ô của sổ thiết bị (admin)
POST   /api/assets/dc/suggestions/apply · /undo · /dismiss — ghi theo lô (dryRun), hoàn tác trong 24 giờ, bỏ qua (admin)
GET    /api/assets/dc/linkage · /linkage.xlsx    — liên thông dữ liệu thiết bị: độ phủ + thiết bị thiếu liên kết (mọi người dùng; mã Opex chỉ cho người xem Chi phí)
POST   /api/assets/dc/{id}/apply-measured     — cập nhật SN / model / hãng từ số đo Zabbix, chỉ nhận tên trường (admin)
POST   /api/assets/dc/aged-mail/preview · /aged-mail — nháp email trình cấp trên về các thiết bị đó (.eml, không gửi; mọi người dùng)
GET    /api/assets/dc/aged-report.pdf · .xlsx   — báo cáo thiết bị dùng từ 5 năm + đề xuất (mọi người dùng; mã hợp đồng chỉ ở Excel cho người xem Chi phí)
POST   /api/assets/dc/list.xlsx               — Excel các thiết bị đang lọc trên trang, gửi Audit (mọi người dùng; NCC chỉ cho người xem Chi phí)
POST   /api/assets/dc/inventory-form.pdf · .xlsx — biên bản kiểm kê các thiết bị đang lọc, để điền tay và ký ba bên (mọi người dùng)
GET    /api/assets/dc/catalog.pdf · .xlsx?site= — danh mục thiết bị và tủ rack, có bản vẽ mặt tủ (mọi người dùng; không có mã hợp đồng)
File .xlsx tối đa 10 MB."""
import datetime as dt
import json

from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import dc_assets, dc_lookup, dc_profile, dc_suggest, dcim_linkage, inbox, undo
from ..access import can, require_operate
from ..config import get_settings
from ..database import get_db
from ..documents.service import frame
from ..downloads import attachment, stamp
from ..evidence import service as evidence
from ..features import get_features, is_on
from ..models import AuditLog, DcAsset, User, utcnow
from ..owners.models import OwnerProposal
from ..monitoring.devices import FIELD_LABELS as MEASURED_FIELDS
from ..racks import service as rack_service
from ..racks.models import DcSite
from ..racks.text import site_suffix
from ..scope import OwnerScope, owner_scope_query
from ..security import get_current_user, client_ip
from ..shared import workers
from ..shared.fastjson import FastJSON
from ..shared.xlsx_io import read_upload
from ..spend import capex, service as spend_service
from ..spend.fiscal import today_vn
from ..spend.roles import has_role
from ..timeutil import to_iso_utc

router = APIRouter(prefix="/api/assets/dc", tags=["dc-assets"])
MAX_BYTES = 10 * 1024 * 1024
MAX_LIST_ROWS = 5000
SUGGEST_MAX = 500
APPLY_ACTION, UNDO_ACTION = "dc_assets.suggest_apply", "dc_assets.suggest_undo"


def _opex_detail(db: Session, user: User) -> bool:
    from ..services.entities import _spend_ok
    return _spend_ok(user, get_features(db))


def _need_spend(db: Session, user: User) -> None:
    if not _opex_detail(db, user):
        raise HTTPException(403, "Cần quyền Chi phí để gán nhà cung cấp.")


def _listing(db: Session, user: User) -> Dict[str, Any]:
    s = get_settings()
    return dc_assets.listing(db, today_vn(), s.asset_age_limit_months, s.asset_age_warn_months, _opex_detail(db, user))


@router.get("", summary="Danh sách thiết bị Data Center")
def list_assets(user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return FastJSON(_listing(db, user))


@router.get("/linkage", summary="Liên thông dữ liệu của thiết bị Data Center")
def linkage(user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return FastJSON(dcim_linkage.build(db, today_vn(), _opex_detail(db, user)))


@router.get("/linkage.xlsx", summary="Tải Excel liên thông dữ liệu thiết bị Data Center")
def linkage_xlsx(user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..excel_dcim_linkage import build_xlsx
    return attachment(build_xlsx(dcim_linkage.build(db, today_vn(), _opex_detail(db, user))), f"ICO_Lien_thong_thiet_bi_DC_{stamp()}.xlsx")


def _suggestions(db: Session, user: User):
    return dc_suggest.build(db, today_vn(), _opex_detail(db, user))


def _suggest_items(data: Dict[str, Any], keys, one_per_cell: bool = True) -> list:
    """[(id, field, *values)] of the body: 1..500 entries, strict types."""
    raw = data.get("items")
    if not isinstance(raw, list) or not 1 <= len(raw) <= SUGGEST_MAX:
        raise HTTPException(400, f"Chọn từ 1 đến {SUGGEST_MAX} đề xuất.")
    out = []
    for x in raw:
        if (not isinstance(x, dict) or type(x.get("id")) is not int or x.get("field") not in dc_suggest.FIELDS
                or any(k not in x or not (x[k] is None or type(x[k]) in (str, int)) for k in keys)):
            raise HTTPException(400, "Danh sách đề xuất có giá trị không hợp lệ.")
        out.append((x["id"], x["field"], *(x[k] for k in keys)))
    if one_per_cell and len({i[:2] for i in out}) != len(out):
        raise HTTPException(400, "Mỗi ô chỉ chọn một giá trị.")
    return out


def _changed(db: Session, cells) -> HTTPException:
    """409 naming the first cells whose value or suggestion is no longer the one sent: [(id, field)]."""
    names = dict(db.query(DcAsset.id, DcAsset.device_id).filter(DcAsset.id.in_({i for i, _ in cells})))
    first = "; ".join(f"{names.get(i) or f'#{i}'} ({dc_suggest.FIELDS[f]})" for i, f in cells[:5])
    return HTTPException(409, f"Dữ liệu đã đổi từ lúc tải: {first}{f' và {len(cells) - 5} ô khác' if len(cells) > 5 else ''}.")


def _locked(db: Session, ids) -> Dict[int, DcAsset]:
    q = db.query(DcAsset).filter(DcAsset.id.in_(set(ids))).order_by(DcAsset.id).with_for_update().populate_existing()
    return {a.id: a for a in q}


def _commit_cells(db: Session, request: Request, user: User, changes, action: str, detail: Dict[str, Any]) -> int:
    """dc_suggest.write + one audit row in the same transaction; returns the audit id."""
    try:
        dc_suggest.write(db, changes, user.username)
        row = _audit(request, db, user, action, detail)
        db.flush()
        run_id = row.id
        db.commit()
    except dc_assets.ImportError_ as exc:
        db.rollback()
        raise HTTPException(409, str(exc))
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Dữ liệu vừa được sửa ở phiên khác, tải lại rồi thử lại.")
    inbox.invalidate()
    return run_id


@router.get("/suggestions", summary="Đề xuất điền dữ liệu thiết bị Data Center")
def list_suggestions(user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    since = utcnow() - undo.WINDOW
    logs = db.query(AuditLog).filter(AuditLog.action.in_((APPLY_ACTION, UNDO_ACTION)), AuditLog.at >= since).order_by(AuditLog.id.desc()).all()
    undone = {json.loads(r.detail)["runId"] for r in logs if r.action == UNDO_ACTION}
    runs = [{"id": r.id, "at": to_iso_utc(r.at), "user": r.username, "count": len(json.loads(r.detail)["items"]), "undone": r.id in undone}
            for r in [r for r in logs if r.action == APPLY_ACTION][:10]]
    return FastJSON({"items": _suggestions(db, user), "runs": runs,
                     "ownerProposals": db.query(OwnerProposal).filter(OwnerProposal.status == "open").count()})


@router.post("/suggestions/apply", summary="Ghi các đề xuất đã chọn vào sổ thiết bị (xem trước / ghi)")
def apply_suggestions(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate),
                      db: Session = Depends(get_db, scope="function")):
    """All cells or none: every (id, field, old, new) must still be what the server derives now."""
    dry = data.get("dryRun", True)
    if not isinstance(dry, bool):
        raise HTTPException(400, "Tham số dryRun không hợp lệ.")
    items = _suggest_items(data, ("old", "new"))
    if any(f == "vendorId" for _, f, _, _ in items):
        _need_spend(db, user)
    now = {(r["id"], r["field"], r["old"], r["new"]) for r in _suggestions(db, user) if not r["dismissed"]}
    stale = [i[:2] for i in items if i not in now]
    if stale:
        raise _changed(db, stale)
    q = db.query(DcAsset).filter(DcAsset.id.in_({i[0] for i in items}))
    found = {a.id: a for a in q} if dry else _locked(db, (i[0] for i in items))
    moved = [(i, f) for i, f, old, _ in items if i not in found or dc_suggest.current(found[i], f) != old]
    if moved:
        raise _changed(db, moved)
    if dry:
        diff: Dict[int, Dict[str, Any]] = {}
        for i, f, old, new in items:
            a = found[i]
            if f == "acquiredOn":
                old, new = (dt.date.fromisoformat(v) if v else None for v in (old, new))
            d = diff.setdefault(i, {"id": i, "deviceId": a.device_id, "removed": bool(a.removed), "changes": {}})
            d["changes"][f] = [old, new]
        warnings = dc_assets.bulk_warnings(list(diff.values()), found, today_vn(), get_settings().asset_age_limit_months)
        try:                                            # same checks as the write (duplicate SN), nothing kept
            dc_suggest.write(db, [(found[i], f, new) for i, f, _, new in items], user.username)
        except dc_assets.ImportError_ as exc:
            raise HTTPException(409, str(exc))
        finally:
            db.rollback()
        return {"count": len(items), "devices": len(diff), "warnings": warnings}
    run_id = _commit_cells(db, request, user, [(found[i], f, new) for i, f, _, new in items], APPLY_ACTION,
                           {"items": [list(i) for i in items]})
    return {"updated": len(items), "runId": run_id}


@router.post("/suggestions/undo", summary="Hoàn tác một lần ghi đề xuất trong 24 giờ")
def undo_suggestions(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate),
                     db: Session = Depends(get_db, scope="function")):
    """Restores only the cells that still hold the written value. The run's audit row is locked, so a run is undone once."""
    run_id = data.get("runId")
    if type(run_id) is not int:
        raise HTTPException(400, "Tham số runId không hợp lệ.")
    run = db.query(AuditLog).filter(AuditLog.id == run_id, AuditLog.action == APPLY_ACTION).with_for_update().first()
    if run is None:
        raise HTTPException(404, "Không có lần ghi này.")
    if run.at < utcnow() - undo.WINDOW:
        raise HTTPException(409, "Đã quá 24 giờ, không hoàn tác được.")
    logs = [(i, act, json.loads(d)) for i, act, d in db.query(AuditLog.id, AuditLog.action, AuditLog.detail).filter(
        AuditLog.action.in_((APPLY_ACTION, UNDO_ACTION)), AuditLog.id > run_id)]
    undone = {d["runId"] for _, act, d in logs if act == UNDO_ACTION}
    if run_id in undone:
        raise HTTPException(409, "Lần ghi này đã hoàn tác.")
    items = json.loads(run.detail)["items"]
    if any(f == "vendorId" for _, f, _, _ in items):
        _need_spend(db, user)
    later = {tuple(c[:2]) for i, act, d in logs if act == APPLY_ACTION and i not in undone for c in d["items"]}    # those cells belong to a newer run
    found = _locked(db, (i[0] for i in items))
    back = [(i, f, old) for i, f, old, new in items
            if (i, f) not in later and i in found and not found[i].removed and dc_suggest.current(found[i], f) == new]
    _commit_cells(db, request, user, [(found[i], f, old) for i, f, old in back], UNDO_ACTION,
                  {"runId": run_id, "items": [list(x) for x in back]})
    return {"restored": len(back), "kept": len(items) - len(back)}


@router.post("/suggestions/dismiss", summary="Bỏ qua hoặc đưa lại đề xuất")
def dismiss_suggestions(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate),
                        db: Session = Depends(get_db, scope="function")):
    restore = data.get("restore", False)
    if not isinstance(restore, bool):
        raise HTTPException(400, "Tham số restore không hợp lệ.")
    items = _suggest_items(data, ("new",), one_per_cell=False)          # both values of a conflict may be dismissed at once
    proposed: Dict[tuple, list] = {}
    for r in _suggestions(db, user):
        proposed.setdefault((r["id"], r["field"]), []).append(r["new"])
    stale = [(i, f) for i, f, new in items if new not in proposed.get((i, f), [])]
    if stale:
        raise _changed(db, stale)
    spend = _opex_detail(db, user)
    chosen: Dict[int, list] = {}
    for i, f, new in items:
        chosen.setdefault(i, []).append((f, new))
    for aid, a in _locked(db, chosen).items():
        kept = dc_suggest.dismissed_of(a)
        for f, new in chosen[aid]:
            kept[f] = [v for v in kept.get(f, []) if v != new] + ([] if restore else [new])
        # keep only values still proposed (supplier values cannot be judged without the Chi phí role)
        kept = {f: [v for v in vs if (f == "vendorId" and not spend) or v in proposed.get((aid, f), [])] for f, vs in kept.items()}
        kept = {f: vs for f, vs in kept.items() if vs}
        a.suggest_dismissed = json.dumps(kept, ensure_ascii=False) if kept else None
    _audit(request, db, user, "dc_assets.suggest_dismiss", {"restore": restore, "items": [list(i) for i in items]})
    db.commit()
    return {"updated": len(items)}


@router.post("/receive", summary="Nhận thiết bị theo lô (xem trước / tạo)")
def receive(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    """All rows or none. `capexCode` = the devices are bought by that Capex project (role new)."""
    common, dry, gen = data.get("common"), data.get("dryRun", True), data.get("genTag", False)
    if not isinstance(dry, bool) or not isinstance(gen, bool):
        raise HTTPException(400, "Tham số dryRun hoặc genTag không hợp lệ.")
    code = str(data.get("capexCode") or "").strip()
    if code and not is_on(get_features(db), "spend"):
        raise HTTPException(403, "Module Chi phí đang tắt, không gắn được dự án Capex.")
    if code and not has_role(user, "editor"):
        raise HTTPException(403, "Cần quyền Biên tập Chi phí để gắn thiết bị vào dự án Capex.")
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
                   db: Session = Depends(get_db, scope="function")):
    return dc_profile.profile(db, user, asset_id, osc, today_vn())


@router.post("/{asset_id}/apply-measured", summary="Cập nhật thiết bị Data Center từ số đo Zabbix")
def apply_measured(asset_id: int, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate),
                   db: Session = Depends(get_db, scope="function")):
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
    _commit_cells(db, request, user, [(a, f, found[f]["new"]) for f in sorted(want)], "dc_assets.apply_measured",
                  {"id": a.id, "fields": {f: [found[f]["old"], found[f]["new"]] for f in sorted(want)}})
    return {"updated": sorted(want)}


def _aged(db: Session, detail: bool) -> Dict[str, Any]:
    s = get_settings()
    return dc_assets.aged_report(db, today_vn(), s.asset_age_limit_months, s.asset_age_warn_months, detail)


@router.get("/aged-report.pdf", summary="Tải PDF thiết bị dùng từ 5 năm")
def aged_pdf(user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..report_dc_aged import build_pdf
    return attachment(build_pdf(_aged(db, False), user.display_name or user.username), f"ICO_Thiet_bi_tren_5_nam_{stamp()}.pdf")


@router.get("/aged-report.xlsx", summary="Tải Excel thiết bị dùng từ 5 năm")
def aged_xlsx(user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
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
def aged_mail_preview(data: Dict[str, Any] = Body(...), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..dc_aged_mail import render
    d, opts = _aged_mail(db, data)
    subject, text, body = render(d, opts, user.display_name or user.username)
    return {"to": opts["to"], "cc": opts["cc"], "subject": subject, "text": text, "html": body}


@router.post("/aged-mail", summary="Tải nháp email trình thay thiết bị (.eml)")
def aged_mail(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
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
def catalog_pdf(site: Optional[str] = Query(None), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..report_dc_catalog import build_pdf
    d = _catalog(db, site)
    return attachment(build_pdf(d, user.display_name or user.username), f"ICO_Danh_muc_thiet_bi_tu_rack{site_suffix(d)}_{stamp()}.pdf")


@router.get("/catalog.xlsx", summary="Tải Excel danh mục thiết bị và tủ rack")
def catalog_xlsx(site: Optional[str] = Query(None), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..excel_dc_catalog import build_xlsx
    d = _catalog(db, site)
    return attachment(build_xlsx(d), f"ICO_Danh_muc_thiet_bi_tu_rack{site_suffix(d)}_{stamp()}.xlsx")


@router.post("/list.xlsx", summary="Tải Excel danh sách thiết bị đang lọc")
def list_xlsx(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """`ids` = the devices shown on the page, `filters` = its filter in words. Every value is read again here, never taken from the body."""
    from ..excel_dc_list import build_xlsx
    try:
        ids = set(dc_assets.bulk_ids(data.get("ids"), MAX_LIST_ROWS))
    except dc_assets.ImportError_ as exc:
        raise HTTPException(400, str(exc))
    d = _listing(db, user)
    d["total"] = len(d["items"])
    d["items"] = [x for x in d["items"] if x["id"] in ids]
    if not d["items"]:
        raise HTTPException(404, "Các thiết bị này không còn trong sổ, tải lại trang.")
    d.update(filters=str(data.get("filters") or "").strip()[:500], by=user.display_name or user.username)
    out = workers.run(build_xlsx, d, frame(None))
    _audit(request, db, user, "dc_assets.list.download", {"rows": len(d["items"]), "vendor": d["opexDetail"], "filters": d["filters"]})
    db.commit()
    return attachment(out, f"ICO_Danh_sach_thiet_bi_{stamp()}.xlsx")


def _inventory_form(request: Request, db: Session, user: User, data: Dict[str, Any], fmt: str, make):
    """`make(form, frame)` -> the file."""
    from ..report_dc_inventory import build
    try:
        ids = set(dc_assets.bulk_ids(data.get("ids"), MAX_LIST_ROWS))
        date = dt.date.fromisoformat(str(data["date"])) if data.get("date") else None
    except dc_assets.ImportError_ as exc:
        raise HTTPException(400, str(exc))
    except ValueError:
        raise HTTPException(400, "Ngày kiểm kê không hợp lệ.")
    reg = _listing(db, user)
    if ids - {x["id"] for x in reg["items"]}:                  # the parties sign for this list: never drop a line in silence
        raise HTTPException(409, "Danh sách thiết bị đã đổi, tải lại trang rồi xuất lại.")
    text = lambda k, n: " ".join(str(data.get(k) or "").split())[:n]  # noqa: E731
    d = build(reg, ids, text("filters", 500), text("period", 120), date, user.display_name or user.username)
    if not d["rows"]:
        raise HTTPException(400, "Không có thiết bị đang dùng nào để kiểm kê.")
    out = make(d, frame("dc-inventory"))
    _audit(request, db, user, "dc_assets.inventory_form.download", {"rows": d["rows"], "qty": d["qty"], "format": fmt, "filters": d["filters"]})
    db.commit()
    return attachment(out, f"Bien_ban_kiem_ke_DC_{stamp()}.{fmt}")


@router.post("/inventory-form.pdf", summary="Tải PDF biên bản kiểm kê tài sản Data Center")
def inventory_form_pdf(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """`ids` = the devices shown on the page, `filters` = its filter in words, `period` / `date` = the inventory round. Lines are read again here."""
    from ..report_dc_inventory import build_pdf
    return _inventory_form(request, db, user, data, "pdf", build_pdf)


@router.post("/inventory-form.xlsx", summary="Tải Excel biên bản kiểm kê tài sản Data Center")
def inventory_form_xlsx(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..excel_dc_inventory import build_xlsx
    return _inventory_form(request, db, user, data, "xlsx", lambda d, doc: workers.run(build_xlsx, d, doc))


@router.get("/warranty-check", summary="Đối chiếu bảo hành Dell (OME) với Opex")
def warranty_check(user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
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
def bulk_update(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate),
                db: Session = Depends(get_db, scope="function")):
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
    return {"updated": len(diff), "changes": diff, **out}


@router.post("/import/preview", summary="Xem trước nhập danh sách thiết bị từ Excel")
async def preview(request: Request, file: UploadFile = File(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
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
                 user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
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


def _audit(request: Request, db: Session, user: User, action: str, detail: Dict[str, Any]) -> AuditLog:
    row = AuditLog(username=user.username, action=action, client_ip=client_ip(request),
                   detail=json.dumps(detail, default=str))
    db.add(row)
    return row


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
def list_kinds(user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return {"kinds": dc_assets.kinds(db), "categories": dc_assets.categories(db), "template": dc_assets.get_template(db),
            "sites": [{"id": s.id, "code": s.code, "name": s.name} for s in db.query(DcSite).order_by(DcSite.code)],
            "defaultTemplate": dc_assets.DEFAULT_TEMPLATE, "tokens": TOKEN_HELP}


@router.post("/kinds", summary="Thêm loại thiết bị")
def create_kind(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate),
                db: Session = Depends(get_db, scope="function")):
    code = str(data.get("code") or "")
    return _kind_write(request, db, user, "dc_assets.kind_create", code.upper(),
                       lambda: dc_assets.kind_dict(dc_assets.save_kind(db, code, data, user.username, True)))


@router.put("/kinds/{code}", summary="Sửa loại thiết bị")
def update_kind(code: str, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate),
                db: Session = Depends(get_db, scope="function")):
    return _kind_write(request, db, user, "dc_assets.kind_update", code.upper(),
                       lambda: dc_assets.kind_dict(dc_assets.save_kind(db, code, data, user.username, False)))


@router.delete("/kinds/{code}", summary="Xoá loại thiết bị")
def remove_kind(code: str, request: Request, user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    return _kind_write(request, db, user, "dc_assets.kind_delete", code.upper(),
                       lambda: dc_assets.delete_kind(db, code) or {"ok": True})


@router.post("/categories", summary="Thêm nhóm thiết bị")
def create_category(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate),
                    db: Session = Depends(get_db, scope="function")):
    code = str(data.get("code") or "")
    return _kind_write(request, db, user, "dc_assets.category_create", code,
                       lambda: dc_assets.save_category(db, code, str(data.get("name") or ""), True))


@router.put("/categories/{code}", summary="Đổi tên nhóm thiết bị")
def update_category(code: str, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate),
                    db: Session = Depends(get_db, scope="function")):
    return _kind_write(request, db, user, "dc_assets.category_update", code,
                       lambda: dc_assets.save_category(db, code, str(data.get("name") or ""), False))


@router.delete("/categories/{code}", summary="Xoá nhóm thiết bị")
def remove_category(code: str, request: Request, user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    return _kind_write(request, db, user, "dc_assets.category_delete", code,
                       lambda: dc_assets.delete_category(db, code) or {"ok": True})


def _clear_prev(request: Request, db: Session, user: User, action: str, asset_id=None):
    cleared = dc_assets.clear_prev_tags(db, user.username, asset_id)
    _audit(request, db, user, action, {"count": len(cleared), "cleared": cleared})   # every code: the audit is the only way back
    db.commit()
    inbox.invalidate()
    return {"cleared": len(cleared)}


@router.post("/clear-prev-tags", summary="Xoá mã cũ của mọi thiết bị")
def clear_prev_tags(request: Request, user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    return _clear_prev(request, db, user, "dc_assets.clear_prev_tags")


@router.post("/{asset_id}/clear-prev-tag", summary="Xoá mã cũ của một thiết bị")
def clear_prev_tag(asset_id: int, request: Request, user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    a = db.get(DcAsset, asset_id)
    if not a:
        raise HTTPException(404, "Không có thiết bị này.")
    if not a.asset_tag_prev:
        raise HTTPException(400, "Thiết bị không có mã cũ.")
    return _clear_prev(request, db, user, "dc_assets.clear_prev_tag", asset_id)


@router.put("/asset-code-rule", summary="Lưu mẫu mã tài sản")
def save_code_rule(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate),
                   db: Session = Depends(get_db, scope="function")):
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
def make_asset_code(data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    try:
        return dc_assets.make_code(db, data, today_vn())
    except dc_assets.ImportError_ as exc:
        raise HTTPException(400, str(exc))


@router.post("/lookup", summary="Tra serial hoặc dòng Excel để điền form thiết bị (không ghi)")
def lookup_paste(data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    try:
        return dc_lookup.lookup(db, data.get("text"), data.get("columns"), _opex_detail(db, user), today_vn())
    except dc_assets.ImportError_ as exc:
        raise HTTPException(400, str(exc))


@router.post("/recode", summary="Đổi mã tài sản toàn bộ (xem trước / áp dụng)")
def recode_assets(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate),
                  db: Session = Depends(get_db, scope="function")):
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


@router.post("", summary="Thêm thiết bị Data Center")
def create_asset(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate),
                 db: Session = Depends(get_db, scope="function")):
    return _save(request, db, user, None, data, "dc_assets.create")


@router.put("/{asset_id}", summary="Sửa thiết bị Data Center")
def update_asset(asset_id: int, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate),
                 db: Session = Depends(get_db, scope="function")):
    a = db.get(DcAsset, asset_id)
    if not a:
        raise HTTPException(404, "Không có thiết bị này.")
    return _save(request, db, user, a, data, "dc_assets.update")


def _decider(user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")) -> User:
    """Lifecycle decisions belong to the budget planners too: "Thao tác" on Data Center, or a spend editor (Chi phí bật)."""
    if can(user, "dcim", "edit") or (get_features(db).get("spend") is not False and has_role(user, "editor")):
        return user
    raise HTTPException(403, "Cần quyền Thao tác ở phần Trung tâm dữ liệu hoặc Biên tập Chi phí.")


@router.post("/decision", summary="Chọn Thay thế / Dùng tiếp cho thiết bị")
def decide(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(_decider), db: Session = Depends(get_db, scope="function")):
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
    # the record on wiping data can be replaced: keep what it was
    old = {a.device_id: [a.wipe_method, str(a.wiped_on or ""), a.wipe_ref] for a in assets if a.wipe_method}
    try:
        n = dc_assets.set_decision(db, assets, data, user.username)
    except dc_assets.ImportError_ as exc:
        db.rollback()
        raise HTTPException(400, str(exc))
    _audit(request, db, user, "dc_assets.decision",
           {"decision": data.get("decision"), "reason": data.get("reason"), "until": data.get("until"),
            **{k: str(data[k])[:255] for k in ("wipeMethod", "wipedOn", "wipeRef") if data.get(k)},
            **({"wipeBefore": dict(list(old.items())[:50])} if old else {}),
            "devices": [a.device_id for a in assets][:50], "count": n})
    db.commit()
    inbox.invalidate()
    evidence.invalidate()                   # A.7.14 counts the wipe record
    return {"updated": n}


@router.delete("/{asset_id}", summary="Xoá thiết bị Data Center")
def delete_asset(asset_id: int, request: Request, user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    a = db.get(DcAsset, asset_id)
    if not a:
        raise HTTPException(404, "Không có thiết bị này.")
    from ..spend.models import CapexAsset, CapexProject
    links = db.query(CapexAsset).filter(CapexAsset.asset_id == a.id)       # SQLite demo does not cascade
    codes = sorted({c for (c,) in db.query(CapexProject.code).filter(CapexProject.id.in_(links.with_entities(CapexAsset.project_id)))})
    _audit(request, db, user, "dc_assets.delete", {"deviceId": a.device_id, "assetTag": a.asset_tag, **({"capex": codes} if codes else {})})
    kids = db.query(DcAsset).filter(DcAsset.parent_id == a.id)
    undo.keep(db, "dc_asset", a.id, [a, *links], children=[i for (i,) in kids.with_entities(DcAsset.id)])
    links.delete(synchronize_session=False)
    kids.update({"parent_id": None})   # SQLite does not enforce ON DELETE SET NULL
    db.delete(a)
    db.commit()
    inbox.invalidate()
    return {"ok": True}


@router.post("/{asset_id}/restore", summary="Hoàn tác xoá thiết bị Data Center trong 24 giờ")
def restore_asset(asset_id: int, request: Request, user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    """Puts the deleted device back as it was (same id, once): rack position, decision, notes, Capex links whose project still
    exists, inner components that got no other parent meanwhile. A position taken meanwhile shows as a rack error, as any clash does."""
    from ..spend.models import CapexProject
    try:
        kept = undo.take(db, "dc_asset", asset_id)
        live = {i for (i,) in db.query(CapexProject.id).filter(CapexProject.id.in_([r["project_id"] for t, r in kept["rows"] if t == "capex_asset"]))}
        undo.put_back(db, [[t, r] for t, r in kept["rows"] if t != "capex_asset" or r["project_id"] in live])
        a = db.get(DcAsset, asset_id)
        if not a.rack_id:                                     # the rack is gone: unplaced, as delete_rack leaves it
            a.u_start = a.u_height = a.face = a.feed = None
        parent = db.get(DcAsset, a.parent_id) if a.parent_id else None
        if parent and parent.parent_id:                       # one level only: the parent became a component meanwhile
            a.parent_id = parent = None
        if not parent:
            busy = {p for (p,) in db.query(DcAsset.parent_id).filter(DcAsset.parent_id.in_(kept["children"]))}
            db.query(DcAsset).filter(DcAsset.id.in_(set(kept["children"]) - busy), DcAsset.parent_id.is_(None)).update(
                {"parent_id": asset_id}, synchronize_session=False)
        _audit(request, db, user, "dc_assets.restore", {"deviceId": a.device_id, "assetTag": a.asset_tag})
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Không khôi phục được: đã có thiết bị cùng asset tag hoặc serial.") from exc
    inbox.invalidate()
    return {"ok": True, "id": asset_id}
