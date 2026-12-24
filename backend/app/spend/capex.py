"""Capex projects and the planned Opex they generate (docs/design/spend-module.md §2.2).

`plan_item` is pure: given an item, its project and the settings it returns the renewal the
item will need, or the reason there is none. `reconcile` applies the plan to the database:

* a generated Opex is "managed" while it is planned, unconfirmed and untouched by hand
  (amount_mode = 'auto') — only managed rows follow Capex edits;
* confirmed or hand-edited rows are never overwritten; the detail view shows the difference;
* an item removed / without coverage loses its managed Opex; an unmanaged one is kept and
  unlinked from the item (still linked to the project).

Generation only happens once the project left 'draft': a draft is a proposal and must not
inflate next year's budget. Drafts still show the preview.
"""
import datetime as dt
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from collections import defaultdict
from typing import Any, Dict, Iterable, List, Optional, Tuple

from fastapi import HTTPException, Request
from sqlalchemy.orm import Session

from ..models import DcAsset, User
from ..racks.models import DcRack
from . import codes, fiscal, service
from .models import (
    CapexAsset, CapexItem, CapexProject, Contract, DocLink, OpexItem, Proposal, ProposalOpex, QuoteRequest, RenovationProject, SpendCategory,
)
from ..shared.errors import bad as _bad
from .settings import SpendSettings

GENERATING_STATUSES = ("approved", "in_progress", "closed")
PROJECT_STATUSES = ("draft", "approved", "in_progress", "closed")
PROJECT_LABELS = {"draft": "Nháp", "approved": "Đã duyệt", "in_progress": "Đang triển khai", "closed": "Đã đóng"}
# (from, to) -> minimum spend role
PROJECT_TRANSITIONS = {
    ("draft", "approved"): "approver",
    ("approved", "draft"): "approver",
    ("approved", "in_progress"): "editor",
    ("in_progress", "closed"): "editor",
    ("closed", "in_progress"): "approver",
}


@dataclass
class Planned:
    start_date: dt.date
    end_date: dt.date
    fiscal_year: int
    amount_net: int
    vat_pct: Decimal
    amount_gross: int
    pct: Optional[Decimal]          # None when the amount was typed on the item


def renewal_pct(item: CapexItem, category: Optional[SpendCategory]) -> Optional[Decimal]:
    if item.renewal_pct is not None:
        return Decimal(item.renewal_pct)
    if category is not None and category.renewal_pct is not None:
        return Decimal(category.renewal_pct)
    return None


def plan_item(item: CapexItem, project: CapexProject, category: Optional[SpendCategory],
              cfg: SpendSettings) -> Tuple[Optional[Planned], Optional[str]]:
    """(renewal, None) or (None, reason in Vietnamese)."""
    years = item.coverage_years or 0
    if years <= 0:
        return None, "Không có bảo hành / license / support đi kèm"
    base = item.start_date or project.go_live_date
    if base is None:
        return None, "Thiếu ngày bắt đầu (nhập ở hạng mục hoặc ngày go-live của dự án)"
    if item.renewal_amount is not None:
        net, pct = int(item.renewal_amount), None
    else:
        pct = renewal_pct(item, category)
        if pct is None:
            return None, "Loại chi phí không có % gia hạn — nhập % hoặc số tiền gia hạn cho hạng mục"
        net = int((Decimal(item.amount_net) * pct / Decimal(100)).quantize(Decimal(1), ROUND_HALF_UP))
    # Renewal starts the day after the included coverage ends; it covers one year.
    start = fiscal.term_end(base, years) + dt.timedelta(days=1)
    end = fiscal.term_end(start, 1)
    vat = Decimal(item.vat_pct if item.vat_pct is not None else 10)
    return Planned(start_date=start, end_date=end, fiscal_year=fiscal.fiscal_year(start, cfg.fiscal_start_month),
                   amount_net=net, vat_pct=vat, amount_gross=service.gross_of(net, vat), pct=pct), None


def is_managed(o: OpexItem) -> bool:
    return o.origin == "capex" and o.status == "planned" and o.confirmed_at is None and o.amount_mode == "auto"


def _title(item: CapexItem) -> str:
    return f"Gia hạn: {item.description}"[:255]


def _apply_plan(o: OpexItem, item: CapexItem, project: CapexProject, p: Planned) -> None:
    o.title = _title(item)
    o.category_id, o.vendor_id = item.category_id, item.vendor_id
    o.start_date, o.end_date, o.fiscal_year = p.start_date, p.end_date, p.fiscal_year
    o.amount_net, o.vat_pct, o.amount_gross = p.amount_net, p.vat_pct, p.amount_gross
    o.cost_center_id = project.cost_center_id
    o.owner_name = project.owner_name or o.owner_name or project.created_by


def _plan_fields(o: OpexItem) -> Dict[str, object]:
    return {"startDate": o.start_date, "endDate": o.end_date, "fiscalYear": o.fiscal_year,
            "amountNet": o.amount_net, "amountGross": o.amount_gross}


def _delete_opex(db: Session, o: OpexItem) -> None:
    service.delete_opex_children(db, [o.id])
    db.delete(o)


def delete_project(db: Session, p: CapexProject, user: User, request: Optional[Request],
                   keep_doc_links: bool = False) -> None:
    """Guard + delete a Capex project with its items and generated Opex (no commit)."""
    opex = db.query(OpexItem).filter(OpexItem.capex_project_id == p.id).all()
    opex_ids = [o.id for o in opex] or [0]
    if (db.query(Proposal.id).filter(Proposal.capex_project_id == p.id).first()
            or db.query(ProposalOpex.opex_id).filter(ProposalOpex.opex_id.in_(opex_ids)).first()):
        raise HTTPException(409, "Dự án (hoặc Opex của dự án) đã có tờ trình — không xoá được, hãy đóng dự án.")
    if db.query(Contract.id).filter((Contract.capex_project_id == p.id) | (Contract.opex_id.in_(opex_ids))).first():
        raise HTTPException(409, "Dự án (hoặc Opex của dự án) đã có hợp đồng — không xoá được, hãy đóng dự án.")
    if db.query(QuoteRequest.id).filter((QuoteRequest.capex_project_id == p.id)
                                        | (QuoteRequest.opex_id.in_(opex_ids))).first():
        raise HTTPException(409, "Dự án (hoặc Opex của dự án) đã có gói báo giá — không xoá được, hãy đóng dự án.")
    if db.query(RenovationProject.id).filter(RenovationProject.capex_project_id == p.id).first():
        raise HTTPException(409, "Dự án đã gắn với dự án cải tạo — không xoá được, hãy đóng dự án.")
    unmanaged = [o.code for o in opex if not is_managed(o)]
    if unmanaged:
        raise HTTPException(409, f"Dự án có Opex đã xác nhận / đã sửa ({', '.join(unmanaged[:5])}) — không xoá được, hãy đóng dự án.")
    links = db.query(DocLink).filter((DocLink.capex_project_id == p.id) | (DocLink.opex_id.in_(opex_ids)))
    if keep_doc_links and links.first():
        raise HTTPException(409, "Dự án đã có hồ sơ chứng từ liên kết — giữ lại.")
    links.delete(synchronize_session=False)
    db.query(CapexAsset).filter(CapexAsset.project_id == p.id).delete(synchronize_session=False)   # SQLite demo does not cascade
    service.delete_opex_children(db, [o.id for o in opex])
    for o in opex:
        db.delete(o)
    db.flush()
    db.query(CapexItem).filter(CapexItem.project_id == p.id).delete(synchronize_session=False)
    service.audit(db, user, request, "spend.capex.delete", code=p.code, name=p.name, removedOpex=[o.code for o in opex])
    db.delete(p)


def reconcile(db: Session, project: CapexProject, cfg: SpendSettings, user: User,
              request: Optional[Request]) -> Dict[str, List[str]]:
    """Bring the generated Opex of `project` in line with its items. Runs in the caller's
    transaction and is idempotent: a second call with no change does nothing."""
    out = {"created": [], "updated": [], "removed": [], "kept": []}
    items = db.query(CapexItem).filter(CapexItem.project_id == project.id).all()
    cats = {c.id: c for c in db.query(SpendCategory).all()}
    existing = db.query(OpexItem).filter(OpexItem.capex_project_id == project.id, OpexItem.origin == "capex").all()
    by_item = {o.capex_item_id: o for o in existing if o.capex_item_id is not None}
    generating = project.status in GENERATING_STATUSES
    item_ids = set()
    for item in items:
        item_ids.add(item.id)
        plan, _reason = plan_item(item, project, cats.get(item.category_id), cfg) if generating else (None, "draft")
        o = by_item.get(item.id)
        if plan is None or item.vendor_id is None:
            if o is not None:
                _drop(db, o, out, user, request, project)
            continue
        if o is None:
            o = OpexItem(origin="capex", status="planned", amount_mode="auto", billing_cycle="yearly",
                         capex_project_id=project.id, capex_item_id=item.id, created_by=user.username, row_version=1)
            _apply_plan(o, item, project, plan)
            o.code = codes.next_code(db, "opex", plan.fiscal_year)
            db.add(o)
            db.flush()
            out["created"].append(o.code)
            service.audit(db, user, request, "spend.opex.create", code=o.code, capex=project.code, after=service.snapshot(o))
        elif is_managed(o):
            before = _plan_fields(o)
            snap = service.snapshot(o)
            _apply_plan(o, item, project, plan)
            if _plan_fields(o) != before or service.snapshot(o) != snap:
                service.bump_version(db, o)
                o.updated_at, o.updated_by = dt.datetime.utcnow(), user.username
                out["updated"].append(o.code)
                service.audit(db, user, request, "spend.opex.update", code=o.code, capex=project.code,
                              changes=service.diff(snap, service.snapshot(o)))
        else:
            out["kept"].append(o.code)
    for o in existing:
        if o.capex_item_id is not None and o.capex_item_id not in item_ids:
            _drop(db, o, out, user, request, project)
    return out


def _drop(db: Session, o: OpexItem, out, user: User, request, project: CapexProject) -> None:
    has_contract = (db.query(Contract.id).filter(Contract.opex_id == o.id).first() is not None
                    or db.query(ProposalOpex.opex_id).filter(ProposalOpex.opex_id == o.id).first() is not None
                    or db.query(QuoteRequest.id).filter(QuoteRequest.opex_id == o.id).first() is not None)
    if is_managed(o) and not has_contract:
        out["removed"].append(o.code)
        service.audit(db, user, request, "spend.opex.delete", code=o.code, capex=project.code, before=service.snapshot(o),
                      reason="Hạng mục Capex bị xoá hoặc không còn sinh gia hạn")
        _delete_opex(db, o)
    else:
        o.capex_item_id = None           # keep the confirmed / edited item, still tied to the project
        out["kept"].append(o.code)


MAX_ITEMS = 200        # items of one project


def as_id(v: Any) -> int:
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def _pct(v: Any, label: str, field: Optional[str] = None) -> Optional[Decimal]:
    if v in (None, ""):
        return None
    try:
        d = Decimal(str(v))
    except ArithmeticError:
        _bad(f"{label} phải là số.", field)
    if not Decimal(0) <= d <= Decimal(100):
        _bad(f"{label} phải từ 0 đến 100.", field)
    return d.quantize(Decimal("0.01"))


def apply_item(db: Session, it: CapexItem, d: Dict[str, Any], user: User, request: Request, idx: int) -> None:
    n = f"Hạng mục {idx + 1}: "
    at = f"items.{idx}."           # field key of an item box: items.<row>.<data-i key>
    cat = db.get(SpendCategory, as_id(d.get("categoryId")))
    if not cat:
        _bad(n + "chọn loại chi phí.", at + "categoryId")
    it.category_id = cat.id
    it.description = service._text(d.get("description"), n + "mô tả", 255, required=True, field=at + "description")
    if d.get("vendorId") or d.get("vendorName"):
        it.vendor_id = service.resolve_vendor(db, d, user, request)
    else:
        it.vendor_id = None
    try:
        it.quantity = int(d.get("quantity") or 1)
    except (TypeError, ValueError):
        _bad(n + "số lượng phải là số nguyên.", at + "quantity")
    if it.quantity <= 0:
        _bad(n + "số lượng phải lớn hơn 0.", at + "quantity")
    it.amount_net = service._money(d.get("amountNet"), n + "số tiền trước VAT", at + "amountNet")
    it.vat_pct = _pct(d.get("vatPct", 10), n + "VAT", at + "vatPct") or Decimal("0.00")
    gross = d.get("amountGross")
    it.amount_gross = service._money(gross, n + "số tiền sau VAT", at + "amountGross") if gross not in (None, "") else service.gross_of(it.amount_net, it.vat_pct)
    if it.amount_gross < it.amount_net:
        _bad(n + "số tiền sau VAT không được nhỏ hơn trước VAT.", at + "amountGross")
    sd = d.get("startDate")
    it.start_date = service._date(sd, n + "ngày bắt đầu bảo hành", at + "startDate") if sd else None
    try:
        it.coverage_years = int(d.get("coverageYears") or 0)
    except (TypeError, ValueError):
        _bad(n + "số năm bảo hành phải là số nguyên.", at + "coverageYears")
    if not 0 <= it.coverage_years <= 10:
        _bad(n + "số năm bảo hành / license từ 0 đến 10.", at + "coverageYears")
    it.renewal_pct = _pct(d.get("renewalPct"), n + "% gia hạn", at + "renewalPct")
    ra = d.get("renewalAmount")
    it.renewal_amount = service._money(ra, n + "số tiền gia hạn", at + "renewalAmount") if ra not in (None, "") else None
    it.sort_order = idx
    if it.coverage_years > 0 and it.vendor_id is None:
        _bad(n + "có thời hạn bảo hành / license nên cần nhà cung cấp (để sinh Opex gia hạn).")
    it.updated_at = dt.datetime.utcnow()


def apply_items(db: Session, p: CapexProject, rows: Optional[List[Dict[str, Any]]], user: User,
                 request: Request) -> Dict[str, List[str]]:
    """Create / update / delete items. Opex generated by a deleted item is handled first:
    managed rows are removed, confirmed / edited rows are kept and unlinked from the item."""
    removed = {"created": [], "updated": [], "removed": [], "kept": []}
    if rows is None:
        return removed
    if len(rows) > MAX_ITEMS:
        _bad(f"Tối đa {MAX_ITEMS} hạng mục cho một dự án.")
    current = {i.id: i for i in db.query(CapexItem).filter(CapexItem.project_id == p.id)}
    keep = set()
    for idx, d in enumerate(rows):
        iid = d.get("id")
        if iid:
            it = current.get(as_id(iid))
            if it is None:
                _bad(f"Hạng mục {idx + 1} không thuộc dự án này.")
        else:
            it = CapexItem(project_id=p.id)
        apply_item(db, it, d, user, request, idx)     # fields first: vendor lookups autoflush the session
        db.add(it)
        db.flush()
        keep.add(it.id)
    for iid, it in current.items():
        if iid not in keep:
            for o in db.query(OpexItem).filter(OpexItem.capex_item_id == iid).all():
                _drop(db, o, removed, user, request, p)
            db.flush()
            db.delete(it)
    return removed


def item_view(item: CapexItem, project: CapexProject, cats: Dict[int, SpendCategory], cfg: SpendSettings,
              opex: Optional[OpexItem], vendors: Dict[int, object]) -> Dict[str, object]:
    plan, reason = plan_item(item, project, cats.get(item.category_id), cfg)
    if plan is not None and item.vendor_id is None:
        plan, reason = None, "Thiếu nhà cung cấp"
    cat = cats.get(item.category_id)
    ven = vendors.get(item.vendor_id)
    view = {
        "id": item.id, "categoryId": item.category_id, "categoryName": cat.name if cat else None,
        "description": item.description, "vendorId": item.vendor_id, "vendorName": getattr(ven, "name", None),
        "quantity": item.quantity, "amountNet": item.amount_net, "vatPct": float(item.vat_pct), "amountGross": item.amount_gross,
        "startDate": item.start_date.isoformat() if item.start_date else None, "coverageYears": item.coverage_years,
        "renewalPct": float(item.renewal_pct) if item.renewal_pct is not None else None,
        "renewalAmount": item.renewal_amount, "sortOrder": item.sort_order,
        "effectivePct": float(plan.pct) if plan and plan.pct is not None else None,
        "plan": None if plan is None else {
            "startDate": plan.start_date.isoformat(), "endDate": plan.end_date.isoformat(), "fiscalYear": plan.fiscal_year,
            "amountNet": plan.amount_net, "amountGross": plan.amount_gross},
        "noPlanReason": reason, "opex": None,
    }
    if opex is not None:
        state = "managed" if is_managed(opex) else ("confirmed" if opex.confirmed_at else "edited")
        differs = plan is not None and (opex.start_date != plan.start_date or opex.amount_net != plan.amount_net
                                        or opex.fiscal_year != plan.fiscal_year)
        view["opex"] = {"code": opex.code, "status": opex.status, "state": state, "fiscalYear": opex.fiscal_year,
                        "startDate": opex.start_date.isoformat(), "amountNet": opex.amount_net,
                        "amountGross": opex.amount_gross, "differsFromPlan": bool(differs and state != "managed")}
    return view


# ---------------------------------------------------------------- DX-6: devices a project replaces / buys
MAX_ASSETS = 200       # devices per role of one project


class AssetError(ValueError):
    """A device link the project cannot take; `closed` = because the project is closed."""

    def __init__(self, msg: str, closed: bool = False):
        super().__init__(msg)
        self.closed = closed


def find_project(db: Session, code: str, lock: bool = False) -> Optional[CapexProject]:
    """`lock` = hold the project row until commit, so two writers cannot both pass the device limit."""
    q = db.query(CapexProject).filter(CapexProject.code == code)
    return (q.with_for_update() if lock else q).first()


def check_assets(db: Session, p: CapexProject, role: str, adding: int) -> None:
    """The project is open and has room for `adding` more devices of that role."""
    if p.status == "closed":
        raise AssetError("Dự án đã đóng — mở lại (quyền Duyệt) để sửa.", closed=True)
    if db.query(CapexAsset).filter(CapexAsset.project_id == p.id, CapexAsset.role == role).count() + adding > MAX_ASSETS:
        raise AssetError(f"Tối đa {MAX_ASSETS} thiết bị cho mỗi vai.")


def add_assets(db: Session, p: CapexProject, role: str, ids: List[int], username: str) -> None:
    """Link devices not yet linked to the project."""
    check_assets(db, p, role, len(ids))
    db.add_all(CapexAsset(project_id=p.id, asset_id=i, role=role, created_by=username) for i in ids)


def _asset_row(a: DcAsset, rack: Optional[str], today: dt.date) -> Dict[str, Any]:
    from ..dc_assets import age_text, months_between
    from ..racks.text import slot_text
    months = months_between(a.acquired_on, today) if a.acquired_on else None
    return {"id": a.id, "deviceId": a.device_id, "model": a.model, "serial": a.serial, "removed": bool(a.removed),
            "rackId": a.rack_id if rack else None,
            "rackText": f"{rack} · {slot_text({'uStart': a.u_start, 'uHeight': a.u_height, 'face': a.face})}" if rack else None,
            "ageMonths": months, "ageText": age_text(months) if months is not None else None}


def _asset_query(db: Session):
    return (db.query(CapexAsset.project_id, CapexAsset.role, DcAsset, DcRack.name)
            .join(DcAsset, DcAsset.id == CapexAsset.asset_id).outerjoin(DcRack, DcRack.id == DcAsset.rack_id)
            .order_by(CapexAsset.id))


def capex_assets(db: Session, project_ids: Iterable[int]) -> Dict[int, Dict[str, List[Dict[str, Any]]]]:
    """{project id: {"replaced": [...], "new": [...]}} in one query (join the rack name)."""
    ids = list(project_ids)
    out: Dict[int, Dict[str, List[Dict[str, Any]]]] = {i: {"replaced": [], "new": []} for i in ids}
    if not ids:
        return out
    today = fiscal.today_vn()
    for pid, role, a, rack in _asset_query(db).filter(CapexAsset.project_id.in_(ids)):
        out[pid][role].append(_asset_row(a, rack, today))
    return out


def replacements(db: Session, asset_ids: Optional[Iterable[int]] = None) -> Dict[int, Dict[str, List[Dict[str, Any]]]]:
    """{device id: {"replacedBy": [new devices], "replaces": [old devices]}} as {id, deviceId}, read through the projects
    (no project code). `asset_ids` limits the read to the projects of those devices; None = every project (the device list)."""
    q = (db.query(CapexAsset.project_id, CapexAsset.role, DcAsset.id, DcAsset.device_id)
         .join(DcAsset, DcAsset.id == CapexAsset.asset_id).order_by(CapexAsset.id))
    if asset_ids is not None:
        mine = db.query(CapexAsset.project_id).filter(CapexAsset.asset_id.in_(list(asset_ids) or [-1]))
        q = q.filter(CapexAsset.project_id.in_(mine))
    by_project: Dict[int, Dict[str, Dict[int, Dict[str, Any]]]] = defaultdict(lambda: {"replaced": {}, "new": {}})
    for pid, role, i, name in q:
        by_project[pid][role][i] = {"id": i, "deviceId": name}
    pairs: Dict[int, Dict[str, Dict[int, Dict[str, Any]]]] = defaultdict(lambda: {"replacedBy": {}, "replaces": {}})
    for g in by_project.values():
        for old in g["replaced"].values():
            for new in g["new"].values():
                pairs[old["id"]]["replacedBy"].setdefault(new["id"], new)
                pairs[new["id"]]["replaces"].setdefault(old["id"], old)
    return {i: {k: list(v.values()) for k, v in d.items()} for i, d in pairs.items()}


def assets_brief(db: Session, project_id: Optional[int]) -> Optional[Dict[str, List[Dict[str, Any]]]]:
    """Device ids / names / models of a project for quote and proposal screens (no rack, age or serial)."""
    if project_id is None:
        return None
    g = capex_assets(db, [project_id])[project_id]
    return {r: [{k: a[k] for k in ("id", "deviceId", "model")} for a in g[r]] for r in g}
