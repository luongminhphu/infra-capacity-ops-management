"""Chi phí & Hợp đồng — Kế hoạch ngân sách năm sau (docs/design/spend-budget-plan.md).

Roles: Xem reads; Biên tập creates / edits a draft and submits it; Duyệt approves, returns,
applies and revises. Every change is written to audit_log in the same transaction."""
import datetime as dt
import json
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import downloads, undo
from ..database import get_db
from ..features import require_feature
from ..models import User
from ..shared import xlsx_io
from ..spend import aop_import, budget_plan as bp, fiscal, service, settings as spend_settings
from ..spend.models import PLAN_PRIORITIES, BudgetPlan, BudgetPlanLine, SpendCategory, SpendCostCenter, SpendVendor
from ..spend.roles import has_role, require_spend
from ..timeutil import to_iso_utc
from .spend_import import _write

router = APIRouter(prefix="/api/spend/plans", tags=["spend-plans"], dependencies=[Depends(require_feature("spend"))])


def _plan(db: Session, plan_id: int) -> BudgetPlan:
    p = db.get(BudgetPlan, plan_id)
    if not p:
        raise HTTPException(404, "Không tìm thấy kế hoạch.")
    return p


def _draft(p: BudgetPlan) -> None:
    if p.status != "draft":
        raise HTTPException(409, f"Kế hoạch đang ở trạng thái “{bp.STATUS_LABELS[p.status]}” — chỉ sửa được bản nháp.")


STALE = "Kế hoạch vừa được người khác thay đổi — tải lại rồi thử lại."


def _check_version(p: BudgetPlan, data: Dict[str, Any]) -> None:
    """Early, friendly check; the real guard is the conditional UPDATE in _touch."""
    rv = data.get("rowVersion")
    if rv is not None and int(rv) != p.row_version:
        raise HTTPException(409, STALE)


def _touch(db: Session, p: BudgetPlan, user: User, expected: Any = None) -> None:
    service.bump_version(db, p, expected, STALE)
    p.updated_at, p.updated_by = dt.datetime.utcnow(), user.username


def _pct(v: Any, label: str) -> Decimal:
    try:
        d = Decimal(str(v))
    except (InvalidOperation, ValueError):
        raise HTTPException(400, f"{label} không hợp lệ.")
    if not Decimal(0) <= d <= Decimal(100):
        raise HTTPException(400, f"{label} phải từ 0 đến 100%.")
    return d.quantize(Decimal("0.01"))


def _lines(db: Session, p: BudgetPlan) -> List[BudgetPlanLine]:
    return (db.query(BudgetPlanLine).filter(BudgetPlanLine.plan_id == p.id)
            .order_by(BudgetPlanLine.sort_order, BudgetPlanLine.id).limit(bp.MAX_LINES).all())


def _plan_out(p: BudgetPlan) -> Dict[str, Any]:
    return {"id": p.id, "fiscalYear": p.fiscal_year, "version": p.version, "label": bp.plan_label(p), "name": p.name,
            "status": p.status, "statusLabel": bp.STATUS_LABELS[p.status], "upliftPct": float(p.uplift_pct),
            "budgetCap": p.budget_cap, "notes": p.notes, "rowVersion": p.row_version,
            "createdAt": to_iso_utc(p.created_at), "createdBy": p.created_by, "updatedAt": to_iso_utc(p.updated_at),
            "updatedBy": p.updated_by, "submittedAt": to_iso_utc(p.submitted_at), "submittedBy": p.submitted_by,
            "approvedAt": to_iso_utc(p.approved_at), "approvedBy": p.approved_by}


def _line_out(l: BudgetPlanLine, lk: service.Lookups, plan: BudgetPlan) -> Dict[str, Any]:
    cat, ven, cc = lk.categories.get(l.category_id), lk.vendors.get(l.vendor_id), lk.cost_centers.get(l.cost_center_id)
    eff = l.uplift_pct if l.uplift_pct is not None else (plan.uplift_pct if l.source == "renewal" else 0)
    return {"id": l.id, "source": l.source, "sourceLabel": bp.SOURCE_LABELS.get(l.source, l.source),
            "userLine": l.source in bp.USER_SOURCES, "sourceCode": l.source_code, "sourceId": l.source_id,
            "kind": l.kind, "categoryId": l.category_id, "categoryName": cat.name if cat else None,
            "vendorId": l.vendor_id, "vendorName": ven.name if ven else None,
            "costCenterId": l.cost_center_id, "costCenterName": f"{cc.code} — {cc.name}" if cc else None,
            "title": l.title, "startDate": l.start_date.isoformat() if l.start_date else None, "terms": l.terms,
            "baseNet": l.base_net, "upliftPct": float(l.uplift_pct) if l.uplift_pct is not None else None,
            "effectiveUpliftPct": float(eff), "amountMode": l.amount_mode, "amountNet": l.amount_net,
            "vatPct": float(l.vat_pct), "amountGross": l.amount_gross, "priority": l.priority,
            "priorityLabel": bp.PRIORITY_LABELS[l.priority], "included": l.included, "note": l.note, "stale": l.stale,
            "appliedCode": l.applied_code, "l8Code": l.l8_code, "fadGroup": l.fad_group, "fadOrder": l.fad_order, "detail": l.detail, "updatedAt": to_iso_utc(l.updated_at), "updatedBy": l.updated_by}


def _detail(db: Session, p: BudgetPlan, user: User) -> Dict[str, Any]:
    cfg = spend_settings.load(db)
    lines = _lines(db, p)
    lk = service.Lookups(db)
    out = {**_plan_out(p), "lines": [_line_out(l, lk, p) for l in lines], "summary": bp.summary(db, p, lines, cfg),
           "fiscalRange": [d.isoformat() for d in fiscal.fiscal_range(p.fiscal_year, cfg.fiscal_start_month)],
           "can": {"edit": p.status == "draft" and has_role(user, "editor"),
                   "submit": p.status == "draft" and has_role(user, "editor"),
                   "approve": p.status == "submitted" and has_role(user, "approver"),
                   "return": p.status == "submitted" and has_role(user, "approver"),
                   "apply": p.status == "approved" and has_role(user, "approver"),
                   "revise": p.status == "approved" and has_role(user, "editor")}}
    if p.status in ("approved", "superseded"):
        out["actuals"] = bp.actuals(db, p, lines, cfg.fiscal_start_month)
    return out


# ---------------------------------------------------------------- plans
@router.get("", summary="Danh sách kế hoạch ngân sách các năm")
def list_plans(user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    cfg = spend_settings.load(db)
    cur = fiscal.fiscal_year(fiscal.today_vn(), cfg.fiscal_start_month)
    plans = db.query(BudgetPlan).order_by(BudgetPlan.fiscal_year.desc(), BudgetPlan.version.desc()).limit(200).all()
    totals = {}
    for pid, inc, gross in db.query(BudgetPlanLine.plan_id, BudgetPlanLine.included, BudgetPlanLine.amount_gross).filter(
            BudgetPlanLine.plan_id.in_([p.id for p in plans] or [-1])):
        t = totals.setdefault(pid, {"total": 0, "count": 0})
        if inc:
            t["total"] += gross
            t["count"] += 1
    return {"currentFiscalYear": cur, "nextFiscalYear": cur + 1,
            "items": [{**_plan_out(p), **totals.get(p.id, {"total": 0, "count": 0})} for p in plans]}


@router.post("", summary="Tạo kế hoạch ngân sách năm sau")
def create_plan(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_spend("editor")),
                db: Session = Depends(get_db, scope="function")):
    cfg = spend_settings.load(db)
    cur = fiscal.fiscal_year(fiscal.today_vn(), cfg.fiscal_start_month)
    try:
        year = int(data.get("fiscalYear") or cur + 1)
    except (TypeError, ValueError):
        raise HTTPException(400, "Năm tài chính không hợp lệ.")
    if not cur - 1 <= year <= cur + 5:
        raise HTTPException(400, f"Lập kế hoạch cho FY {cur - 1} đến {cur + 5}.")
    if db.query(BudgetPlan.id).filter(BudgetPlan.fiscal_year == year, BudgetPlan.status.in_(("draft", "submitted"))).first():
        raise HTTPException(409, f"FY {year} đã có kế hoạch đang soạn / chờ duyệt — mở bản đó để tiếp tục.")
    if db.query(BudgetPlan.id).filter(BudgetPlan.fiscal_year == year, BudgetPlan.status == "approved").first():
        raise HTTPException(409, f"FY {year} đã có kế hoạch được duyệt — dùng “Sửa đổi” để lập bản mới từ bản đó.")
    version = (db.query(BudgetPlan.version).filter(BudgetPlan.fiscal_year == year).order_by(BudgetPlan.version.desc()).limit(1).scalar() or 0) + 1
    p = BudgetPlan(fiscal_year=year, version=version, status="draft", created_by=user.username, row_version=1,
                   name=service._text(data.get("name"), "tên kế hoạch", 255) or f"Kế hoạch ngân sách IT FY {year}",
                   uplift_pct=_pct(data.get("upliftPct", 5), "% tăng giá gia hạn"),
                   budget_cap=service._money(data["budgetCap"], "Trần ngân sách") if data.get("budgetCap") not in (None, "") else None,
                   notes=service._text(data.get("notes"), "ghi chú", 5000))
    db.add(p)
    db.flush()
    stats = bp.refresh(db, p, cfg, user)
    service.audit(db, user, request, "spend.plan.create", plan=bp.plan_label(p), lines=stats)
    service.commit_or_409(db)
    return _detail(db, p, user)


@router.get("/{plan_id}", summary="Chi tiết kế hoạch ngân sách")
def get_plan(plan_id: int, user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    return _detail(db, _plan(db, plan_id), user)


@router.put("/{plan_id}", summary="Cập nhật kế hoạch ngân sách nháp")
def update_plan(plan_id: int, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_spend("editor")),
                db: Session = Depends(get_db, scope="function")):
    p = _plan(db, plan_id)
    _draft(p)
    _check_version(p, data)
    before = {"upliftPct": str(p.uplift_pct), "budgetCap": p.budget_cap, "name": p.name}
    if "name" in data:
        p.name = service._text(data.get("name"), "tên kế hoạch", 255, required=True)
    if "notes" in data:
        p.notes = service._text(data.get("notes"), "ghi chú", 5000)
    if "budgetCap" in data:
        p.budget_cap = service._money(data["budgetCap"], "Trần ngân sách") if data["budgetCap"] not in (None, "") else None
    if "upliftPct" in data:
        p.uplift_pct = _pct(data["upliftPct"], "% tăng giá gia hạn")
        for l in _lines(db, p):
            bp.line_amounts(l, p)
    _touch(db, p, user)
    service.audit(db, user, request, "spend.plan.update", plan=bp.plan_label(p),
                  changes=service.diff(before, {"upliftPct": str(p.uplift_pct), "budgetCap": p.budget_cap, "name": p.name}))
    service.commit_or_409(db)
    return _detail(db, p, user)


@router.post("/{plan_id}/refresh", summary="Làm mới các dòng gợi ý của kế hoạch nháp")
def refresh_plan(plan_id: int, request: Request, user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    p = _plan(db, plan_id)
    _draft(p)
    stats = bp.refresh(db, p, spend_settings.load(db), user)
    _touch(db, p, user)
    service.audit(db, user, request, "spend.plan.refresh", plan=bp.plan_label(p), lines=stats)
    service.commit_or_409(db)
    return {**_detail(db, p, user), "refreshed": stats}


@router.delete("/{plan_id}", summary="Xoá kế hoạch ngân sách nháp")
def delete_plan(plan_id: int, request: Request, user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    p = _plan(db, plan_id)
    _draft(p)
    service.audit(db, user, request, "spend.plan.delete", plan=bp.plan_label(p))
    undo.keep(db, "plan", p.id, [p, *db.query(BudgetPlanLine).filter(BudgetPlanLine.plan_id == p.id).order_by(BudgetPlanLine.id)])
    db.query(BudgetPlanLine).filter(BudgetPlanLine.plan_id == p.id).delete(synchronize_session=False)
    db.delete(p)
    service.commit_or_409(db)
    return {"ok": True}


@router.post("/{plan_id}/restore", summary="Hoàn tác xoá kế hoạch nháp trong 24 giờ")
def restore_plan(plan_id: int, request: Request, user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    """Puts the deleted draft and its lines back as they were (same id), once."""
    conflict = "Không khôi phục được: năm này đã có bản kế hoạch cùng số, hoặc danh mục của kế hoạch đã bị xoá."
    try:
        undo.put_back(db, undo.take(db, "plan", plan_id)["rows"])
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, conflict) from exc
    p = _plan(db, plan_id)
    service.audit(db, user, request, "spend.plan.restore", plan=bp.plan_label(p))
    service.commit_or_409(db, conflict)
    return _detail(db, p, user)


# ---------------------------------------------------------------- lines
def _apply_line(db: Session, l: BudgetPlanLine, p: BudgetPlan, data: Dict[str, Any], creating: bool) -> None:
    bp.clear_base_changed(l)      # an edit = the user reviewed the line
    if creating or l.source in bp.USER_SOURCES:
        if "kind" in data or creating:
            if data.get("kind") not in ("opex", "capex"):
                raise HTTPException(400, "Loại dòng phải là Opex hoặc Capex.")
            l.kind = data["kind"]
        if "title" in data or creating:
            l.title = service._text(data.get("title"), "nội dung", 255, required=True)
        if "categoryId" in data or creating:
            if not db.get(SpendCategory, int(data.get("categoryId") or 0)):
                raise HTTPException(400, "Chọn loại chi phí.")
            l.category_id = int(data["categoryId"])
        if "baseNet" in data:
            l.base_net = service._money(data["baseNet"], "Số tiền trước VAT")
    if "vendorId" in data:
        vid = data.get("vendorId")
        if vid and not db.get(SpendVendor, int(vid)):
            raise HTTPException(400, "Nhà cung cấp không tồn tại.")
        l.vendor_id = int(vid) if vid else None
    if "costCenterId" in data:
        cc = data.get("costCenterId")
        if cc and not db.get(SpendCostCenter, int(cc)):
            raise HTTPException(400, "Trung tâm chi phí không tồn tại.")
        l.cost_center_id = int(cc) if cc else None
    if "startDate" in data:
        l.start_date = service._date(data["startDate"], "Ngày bắt đầu") if data["startDate"] else None
        if l.start_date:
            ys, ye = fiscal.fiscal_range(p.fiscal_year, spend_settings.load(db).fiscal_start_month)
            if not ys <= l.start_date <= ye:
                raise HTTPException(400, f"Ngày bắt đầu phải nằm trong FY {p.fiscal_year}.")
    if "vatPct" in data:
        l.vat_pct = _pct(data["vatPct"], "VAT")
    if "upliftPct" in data:
        l.uplift_pct = _pct(data["upliftPct"], "% tăng giá") if data["upliftPct"] not in (None, "") else None
    if "priority" in data:
        if data["priority"] not in PLAN_PRIORITIES:
            raise HTTPException(400, "Mức ưu tiên không hợp lệ.")
        l.priority = data["priority"]
    if "included" in data:
        l.included = bool(data["included"])
    if "note" in data:
        l.note = service._text(data.get("note"), "ghi chú", 1000)
    if "amountNet" in data:
        if data["amountNet"] in (None, ""):
            l.amount_mode = "auto"                      # back to base × (1 + uplift)
        else:
            l.amount_mode, l.amount_net = "manual", service._money(data["amountNet"], "Số tiền kế hoạch")
    bp.line_amounts(l, p)


@router.post("/{plan_id}/lines", summary="Thêm dòng vào kế hoạch ngân sách")
def add_line(plan_id: int, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_spend("editor")),
             db: Session = Depends(get_db, scope="function")):
    p = _plan(db, plan_id)
    _draft(p)
    if db.query(BudgetPlanLine.id).filter(BudgetPlanLine.plan_id == p.id).count() >= bp.MAX_LINES:
        raise HTTPException(400, f"Tối đa {bp.MAX_LINES} dòng.")
    order = (db.query(BudgetPlanLine.sort_order).filter(BudgetPlanLine.plan_id == p.id)
             .order_by(BudgetPlanLine.sort_order.desc()).limit(1).scalar() or 0) + 1
    l = BudgetPlanLine(plan_id=p.id, source="new", amount_mode="auto", priority="should", included=True, base_net=0,
                       terms=1, vat_pct=Decimal(10), sort_order=order, updated_at=dt.datetime.utcnow(), updated_by=user.username)
    _apply_line(db, l, p, data, creating=True)
    db.add(l)
    _touch(db, p, user)
    db.flush()
    service.audit(db, user, request, "spend.plan.line.add", plan=bp.plan_label(p), line=l.id, title=l.title, amountGross=l.amount_gross)
    service.commit_or_409(db)
    return _detail(db, p, user)


@router.put("/{plan_id}/lines/{line_id}", summary="Sửa một dòng của kế hoạch ngân sách")
def update_line(plan_id: int, line_id: int, request: Request, data: Dict[str, Any] = Body(...),
                user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    p = _plan(db, plan_id)
    _draft(p)
    l = db.get(BudgetPlanLine, line_id)
    if not l or l.plan_id != p.id:
        raise HTTPException(404, "Không tìm thấy dòng.")
    before = {"amountGross": l.amount_gross, "included": l.included, "priority": l.priority, "note": l.note}
    _apply_line(db, l, p, data, creating=False)
    l.updated_at, l.updated_by = dt.datetime.utcnow(), user.username
    _touch(db, p, user)
    service.audit(db, user, request, "spend.plan.line.update", plan=bp.plan_label(p), line=l.id, title=l.title,
                  changes=service.diff(before, {"amountGross": l.amount_gross, "included": l.included, "priority": l.priority, "note": l.note}))
    service.commit_or_409(db)
    return _detail(db, p, user)


@router.delete("/{plan_id}/lines/{line_id}", summary="Xoá một dòng của kế hoạch ngân sách")
def delete_line(plan_id: int, line_id: int, request: Request, user: User = Depends(require_spend("editor")),
                db: Session = Depends(get_db, scope="function")):
    p = _plan(db, plan_id)
    _draft(p)
    l = db.get(BudgetPlanLine, line_id)
    if not l or l.plan_id != p.id:
        raise HTTPException(404, "Không tìm thấy dòng.")
    if l.source not in bp.USER_SOURCES and not l.stale:
        raise HTTPException(409, "Dòng gợi ý từ dữ liệu không xoá được — bỏ chọn khỏi kế hoạch thay vì xoá.")
    service.audit(db, user, request, "spend.plan.line.delete", plan=bp.plan_label(p), line=l.id, title=l.title, amountGross=l.amount_gross)
    db.delete(l)
    _touch(db, p, user)
    service.commit_or_409(db)
    return _detail(db, p, user)


# ---------------------------------------------------------------- import of the FAD AOP file (NS-4)
@router.post("/{plan_id}/import-fad/preview", summary="Xem trước nhập file AOP của FAD vào kế hoạch nháp")
async def import_fad_preview(plan_id: int, request: Request, file: UploadFile = File(...), unit: Optional[int] = Form(None),
                             user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    data = await xlsx_io.read_upload(request, file)

    def work():
        p = _plan(db, plan_id)
        _draft(p)
        return aop_import.preview(db, p, data, spend_settings.load(db), unit)
    return await run_in_threadpool(work)


@router.post("/{plan_id}/import-fad/commit", summary="Nhập file AOP của FAD vào kế hoạch nháp")
async def import_fad_commit(plan_id: int, request: Request, file: UploadFile = File(...), choices: str = Form(...),
                            user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    data = await xlsx_io.read_upload(request, file)
    try:
        ch = json.loads(choices)
    except ValueError:
        ch = None
    if not isinstance(ch, dict) or ch.get("rowVersion") is None:
        raise HTTPException(400, "Lựa chọn nhập không hợp lệ.")

    def work():
        p = _plan(db, plan_id)
        _draft(p)
        _touch(db, p, user, ch["rowVersion"])
        stats = aop_import.commit(db, p, data, spend_settings.load(db), user, request, ch)
        db.flush()
        return {**_detail(db, p, user), "imported": stats}
    return await _write(db, work, "Dữ liệu vừa bị thay đổi bởi thao tác khác — tải lại và thử lại.")


# ---------------------------------------------------------------- procurement dossier
@router.get("/{plan_id}/dossier", summary="Hồ sơ mua sắm của kế hoạch (dữ liệu JSON)")
def plan_dossier(plan_id: int, user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    from ..procurement import dossier
    return dossier.build(db, _plan(db, plan_id))


@router.get("/{plan_id}/dossier.pdf", summary="Tải PDF hồ sơ mua sắm của kế hoạch")
def dossier_pdf(plan_id: int, user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    from .. import report_procurement
    from ..procurement import dossier
    p = _plan(db, plan_id)
    return downloads.attachment(report_procurement.build_pdf(dossier.build(db, p), user.username), f"to-trinh-mua-sam-{p.fiscal_year}-v{p.version}.pdf")


@router.get("/{plan_id}/dossier.docx", summary="Tải Word tờ trình hồ sơ mua sắm của kế hoạch")
def dossier_docx(plan_id: int, template: str = "A", user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    from ..procurement import memo
    if template not in ("A", "B"):
        raise HTTPException(400, "template phải là A hoặc B.")
    p = _plan(db, plan_id)
    return downloads.attachment(memo.build_docx(db, p, template), f"To_trinh_mua_sam_{p.fiscal_year}_v{p.version}.docx")


@router.get("/{plan_id}/dossier-bom.xlsx", summary="Tải Excel BOM hồ sơ mua sắm của kế hoạch")
def dossier_xlsx(plan_id: int, user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    from .. import excel_procurement
    from ..procurement import dossier
    p = _plan(db, plan_id)
    return downloads.attachment(excel_procurement.build_xlsx(dossier.build(db, p), user.username), f"ho-so-mua-sam-{p.fiscal_year}-v{p.version}.xlsx")


@router.post("/{plan_id}/lines/{line_id}/use-price", summary="Dùng giá gợi ý cho một dòng của kế hoạch")
def use_price(plan_id: int, line_id: int, request: Request, data: Optional[Dict[str, Any]] = Body(None),
              user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    """Copy the suggested price of a line (dossier) into it: manual amount + where it came from in the note. Draft plans only.
    `expectedAmountNet` (the amount the user saw) must still equal the suggestion, else 409 (the dossier moved under them)."""
    from ..procurement import dossier
    p = _plan(db, plan_id)
    _draft(p)
    l = db.get(BudgetPlanLine, line_id)
    if not l or l.plan_id != p.id:
        raise HTTPException(404, "Không tìm thấy dòng.")
    if not l.included:
        raise HTTPException(409, "Dòng không nằm trong kế hoạch.")
    price = next((x["price"] for it in dossier.build(db, p)["items"] for x in it["lines"] if x["id"] == l.id), None)
    if not dossier.usable(price):
        raise HTTPException(409, f"{dossier.QUOTE_NEEDED} — dòng này chưa có giá đầy đủ để dùng.")
    expected = (data or {}).get("expectedAmountNet")
    if expected is not None and expected != price["amountNet"]:
        raise HTTPException(409, "Giá gợi ý đã thay đổi so với lúc bạn xem — tải lại hồ sơ rồi chọn lại.")
    before = {"amountGross": l.amount_gross, "included": l.included, "priority": l.priority, "note": l.note}
    # replace the earlier "Giá theo …" sentence instead of appending another one
    kept = [x for x in (l.note or "").split(". ") if x and not x.startswith("Giá theo")]
    note = ". ".join([*kept, price["noteText"]])
    _apply_line(db, l, p, {"amountNet": price["amountNet"], "note": note[:1000]}, creating=False)
    l.updated_at, l.updated_by = dt.datetime.utcnow(), user.username
    _touch(db, p, user)
    service.audit(db, user, request, "spend.plan.line.use-price", plan=bp.plan_label(p), line=l.id, title=l.title,
                  changes=service.diff(before, {"amountGross": l.amount_gross, "included": l.included, "priority": l.priority, "note": l.note}))
    service.commit_or_409(db)
    return _detail(db, p, user)


# ---------------------------------------------------------------- export
@router.get("/{plan_id}/export.xlsx", summary="Tải Excel kế hoạch ngân sách")
def export_plan(plan_id: int, user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    from ..excel_budget_plan import build_plan_xlsx
    p = _plan(db, plan_id)
    data = build_plan_xlsx(_detail(db, p, user))
    return Response(content=data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="ke-hoach-ngan-sach-{p.fiscal_year}-v{p.version}.xlsx"',
                             "Cache-Control": "no-store"})


# ---------------------------------------------------------------- workflow (declared last: /{plan_id}/{command} must not shadow /lines, /refresh)
MOVES = {  # command -> (from, to, minimum role)
    "submit": ("draft", "submitted", "editor"),
    "return": ("submitted", "draft", "approver"),
    "approve": ("submitted", "approved", "approver"),
}


@router.post("/{plan_id}/{command}", summary="Chuyển trạng thái kế hoạch: trình, duyệt, áp dụng, sửa đổi")
def move_plan(plan_id: int, command: str, request: Request, data: Dict[str, Any] = Body(default={}),
              user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    p = _plan(db, plan_id)
    cfg = spend_settings.load(db)
    if command == "apply":
        if not has_role(user, "approver"):
            raise HTTPException(403, "Cần quyền “Duyệt” trong module Chi phí & Hợp đồng.")
        if p.status != "approved":
            raise HTTPException(409, "Chỉ áp dụng được kế hoạch đã duyệt.")
        # Claim the plan BEFORE creating anything: a double click / second approver sending the
        # same rowVersion gets 0 rows here (on PostgreSQL it waits for the first to commit) -> 409.
        _touch(db, p, user, (data or {}).get("rowVersion"))
        out = bp.apply(db, p, cfg, user, request)
        service.commit_or_409(db)
        return {**_detail(db, p, user), "applied": out}
    if command == "revise":
        if p.status != "approved":
            raise HTTPException(409, "Chỉ sửa đổi được kế hoạch đã duyệt.")
        if db.query(BudgetPlan.id).filter(BudgetPlan.fiscal_year == p.fiscal_year, BudgetPlan.status.in_(("draft", "submitted"))).first():
            raise HTTPException(409, "Đã có bản sửa đổi đang soạn cho năm này.")
        version = (db.query(BudgetPlan.version).filter(BudgetPlan.fiscal_year == p.fiscal_year)
                   .order_by(BudgetPlan.version.desc()).limit(1).scalar() or 0) + 1
        n = BudgetPlan(fiscal_year=p.fiscal_year, version=version, status="draft", name=p.name, uplift_pct=p.uplift_pct,
                       budget_cap=p.budget_cap, notes=p.notes, revised_from_id=p.id, created_by=user.username, row_version=1)
        db.add(n)
        db.flush()
        cols = ("source", "source_id", "source_code", "kind", "category_id", "vendor_id", "cost_center_id", "title", "start_date",
                "terms", "base_net", "uplift_pct", "amount_mode", "amount_net", "vat_pct", "amount_gross", "priority", "included",
                "note", "stale", "applied_code", "sort_order", "detail", "plan_assets", "l8_code", "fad_group", "fad_order")
        for l in _lines(db, p):
            db.add(BudgetPlanLine(plan_id=n.id, updated_at=dt.datetime.utcnow(), updated_by=user.username,
                                  **{c: getattr(l, c) for c in cols}))
        service.audit(db, user, request, "spend.plan.revise", plan=bp.plan_label(p), newPlan=bp.plan_label(n))
        service.commit_or_409(db)
        return _detail(db, n, user)
    if command not in MOVES:
        raise HTTPException(404, "Thao tác không hợp lệ.")
    src, dst, role = MOVES[command]
    if not has_role(user, role):
        raise HTTPException(403, f"Cần quyền “{'Duyệt' if role == 'approver' else 'Biên tập'}” trong module Chi phí & Hợp đồng.")
    if p.status != src:
        raise HTTPException(409, f"Không thể thực hiện khi kế hoạch đang “{bp.STATUS_LABELS[p.status]}”.")
    _check_version(p, data or {})
    now = dt.datetime.utcnow()
    if command == "submit":
        if not db.query(BudgetPlanLine.id).filter(BudgetPlanLine.plan_id == p.id, BudgetPlanLine.included.is_(True)).first():
            raise HTTPException(400, "Kế hoạch chưa có dòng nào được đưa vào.")
        p.submitted_at, p.submitted_by = now, user.username
    if command == "approve":
        for old in db.query(BudgetPlan).filter(BudgetPlan.fiscal_year == p.fiscal_year, BudgetPlan.status == "approved",
                                               BudgetPlan.id != p.id):
            old.status = "superseded"
            service.bump_version(db, old, None, STALE)
        p.approved_at, p.approved_by = now, user.username
    p.status = dst
    _touch(db, p, user)
    service.audit(db, user, request, f"spend.plan.{command}", plan=bp.plan_label(p), status=[src, dst],
                  reason=service._text((data or {}).get("reason"), "lý do", 500))
    service.commit_or_409(db)
    return _detail(db, p, user)
