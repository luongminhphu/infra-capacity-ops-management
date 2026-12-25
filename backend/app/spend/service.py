"""Opex business rules: validation, money, derived status, state commands, audit.

Status is changed only through commands (confirm / renew / stop / reactivate), never by the
generic update — see docs/design/spend-module.md §1.2.
"""
import datetime as dt
import json
import re
import unicodedata
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Dict, Iterable, List, Optional

from fastapi import HTTPException, Request
from sqlalchemy import update
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import set_committed_value

from sqlalchemy.exc import IntegrityError
from ..security import client_ip
from ..models import AuditLog, User
from ..timeutil import to_iso_utc
from . import codes, fiscal, renewals, vat
from ..shared.errors import bad as _bad
from .models import (
    BILLING_CYCLES, Contract, DocLink, OpexAsset, OpexAttachment, OpexItem, OpexPeriod, ProposalOpex, QuoteRequest,
    SpendCategory, SpendCostCenter, SpendFile, SpendReminderLog, SpendVatRate, SpendVendor,
)
from .settings import SpendSettings

STATUS_LABELS = {"planned": "Dự kiến", "active": "Đang hiệu lực", "expiring": "Sắp hết hạn", "overdue": "Quá hạn",
                 "renewed": "Đã gia hạn", "stopped": "Ngừng"}
CYCLE_LABELS = {"one_time": "Một lần", "monthly": "Hằng tháng", "quarterly": "Hằng quý", "yearly": "Hằng năm"}
ORIGIN_LABELS = {"manual": "Nhập tay", "capex": "Sinh từ Capex", "renewal": "Gia hạn"}
STALE_MESSAGE = "Dữ liệu đã được người khác sửa, tải lại rồi thử lại."
EMAIL_RE = re.compile(r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")

DEFAULT_CATEGORIES = [
    ("HW_SERVER", "Bảo hành máy chủ", "hw_warranty", 15),
    ("HW_STORAGE", "Bảo hành storage", "hw_warranty", 15),
    ("HW_NETWORK", "Bảo hành thiết bị mạng", "hw_warranty", 15),
    ("LIC_FIREWALL", "License firewall", "license", 20),
    ("LIC_VMWARE", "License VMware", "license", 20),
    ("LIC_BACKUP", "License backup", "license", 20),
    ("DC_MAINT", "Bảo trì DC", "dc_maintenance", None),
    ("OUTSOURCED", "Dịch vụ thuê ngoài", "outsourced", None),
    ("OTHER", "Khác", "other", None),
]


DEFAULT_PAYMENT_DOCS = [
    ("Đề nghị thanh toán", True), ("Hóa đơn GTGT", True), ("Biên bản nghiệm thu / bàn giao", True),
    ("Bảo lãnh tạm ứng / thực hiện hợp đồng", False), ("Phiếu xuất kho, CO / CQ", False),
]


def ensure_defaults(db: Session) -> None:
    """Seed the category list, the payment document checklist and the renovation cost groups once (empty tables only —
    admins edit them afterwards)."""
    from .models import PaymentDocDefault
    if db.query(SpendCategory.id).first() is None:
        for i, (code, name, grp, pct) in enumerate(DEFAULT_CATEGORIES):
            db.add(SpendCategory(code=code, name=name, grp=grp, renewal_pct=pct, sort_order=i))
        db.commit()
    if db.query(PaymentDocDefault.id).first() is None:
        for i, (name, required) in enumerate(DEFAULT_PAYMENT_DOCS):
            db.add(PaymentDocDefault(name=name, required=required, sort_order=i))
        db.commit()
    from .models import RenovationCostGroup
    from .renovation import DEFAULT_GROUPS
    if db.query(RenovationCostGroup.id).first() is None:
        for ws, groups in DEFAULT_GROUPS.items():
            for i, (name, aliases) in enumerate(groups):
                db.add(RenovationCostGroup(workstream=ws, name=name, aliases="\n".join(aliases), seq=i))
        db.commit()


# ---------------------------------------------------------------- helpers
def audit(db: Session, user: User, request: Optional[Request], action: str, **detail) -> None:
    """Written in the caller's transaction: the audit row commits with the change or not at all."""
    db.add(AuditLog(username=user.username, action=action,
                    client_ip=client_ip(request),
                    detail=json.dumps(detail, default=str, ensure_ascii=False)))


def commit_or_409(db: Session, conflict: str = "Dữ liệu vừa bị thay đổi bởi thao tác khác — tải lại và thử lại.") -> None:
    """Commit; a concurrent change (unique / FK violation) rolls back and answers 409 `conflict`."""
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, conflict) from exc


def contract_by_code(db: Session, code: str) -> Contract:
    c = db.query(Contract).filter(Contract.code == code).first()
    if not c:
        raise HTTPException(404, f"Không tìm thấy hợp đồng {code}.")
    return c


def norm_name(name: str) -> str:
    s = unicodedata.normalize("NFD", name or "").replace("đ", "d").replace("Đ", "D")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"\s+", " ", s).strip()


def gross_of(net: int, vat_pct: Decimal) -> int:
    return int((Decimal(net) * (Decimal(100) + Decimal(vat_pct)) / Decimal(100)).quantize(Decimal(1), ROUND_HALF_UP))


def net_of(gross: Any, vat_pct: Any) -> int:
    """Inverse of gross_of: an after-VAT amount back to net whole đồng (HALF_UP)."""
    return int((Decimal(gross) * 100 / (100 + Decimal(vat_pct))).quantize(Decimal(1), ROUND_HALF_UP))


def money_vn(v: Optional[int]) -> str:
    return "—" if v is None else f"{v:,}".replace(",", ".") + " đ"


def date_vn(d: Optional[dt.date]) -> str:
    return d.strftime("%d/%m/%Y") if d else "—"


def expiry_tone(days_left: int, cfg: SpendSettings) -> str:
    """Level of an active item by days to its end date: the one rule behind every "sắp hết hạn" pill."""
    if days_left < 0:
        return "crit"                        # VƯỢT NGƯỠNG
    if days_left <= min(cfg.reminder_days):
        return "bad"                         # CẢNH BÁO
    return "warn" if days_left <= max(cfg.reminder_days) else "ok"   # THEO DÕI / AN TOÀN


def not_started(item: OpexItem, today: dt.date) -> bool:
    return item.status == "active" and item.start_date > today


def status_label(item: OpexItem, today: dt.date, key: Optional[str] = None) -> str:
    """The one label of web, PDF, Excel, proposal and search (D6): an active line before its start date does not cover anything yet."""
    if not_started(item, today):
        return f"Chưa bắt đầu · từ {date_vn(item.start_date)}"
    return STATUS_LABELS.get(key or item.status, key or item.status)


def derived_status(item: OpexItem, today: dt.date, cfg: SpendSettings) -> Dict[str, Any]:
    """Display status (5 labels) and the HSC tone. "Sắp hết hạn" / "Quá hạn" are computed,
    never stored: a stored copy would be wrong the first day the job does not run."""
    days_left = (item.end_date - today).days
    status = item.status
    if item.status == "active":
        if days_left < 0:
            status = "overdue"
        elif days_left <= max(cfg.reminder_days):
            status = "expiring"
    tone = {"planned": "na", "renewed": "ok", "stopped": "na"}[item.status] if item.status != "active" else expiry_tone(days_left, cfg)
    return {"displayStatus": status, "displayLabel": status_label(item, today, status), "tone": tone, "daysLeft": days_left,
            "notStarted": not_started(item, today)}


class Lookups:
    """Small reference tables loaded once per request (no per-row queries)."""

    def __init__(self, db: Session):
        self.categories = {c.id: c for c in db.query(SpendCategory).all()}
        self.vendors = {v.id: v for v in db.query(SpendVendor).all()}
        self.cost_centers = {c.id: c for c in db.query(SpendCostCenter).all()}


def renewal_end(item: OpexItem, start: Optional[dt.date] = None) -> dt.date:
    """End of the next term: month / year terms stay on the calendar (01/01–31/12 → 31/12 next year, also across a leap
    year; 29/02 by fiscal.term_end); other terms keep their length in days — budget_plan._next_term."""
    from .budget_plan import _next_term
    start = start or item.end_date + dt.timedelta(days=1)
    return _next_term(item.start_date, item.end_date, start - dt.timedelta(days=1))[1]


def period_dict(r: OpexPeriod) -> Dict[str, Any]:
    return {"start": r.start_date, "end": r.end_date, "net": r.amount_net, "vat_pct": Decimal(r.vat_pct),
            "vat": r.amount_vat, "gross": r.amount_gross, "fy": r.fiscal_year}


def period_view(seq: int, p: Dict[str, Any], fiscal_start_month: int) -> Dict[str, Any]:
    """`fy` of a stored period wins over the one computed from today's fiscal start month."""
    return {"seq": seq, "startDate": p["start"].isoformat(), "endDate": p["end"].isoformat(),
            "fiscalYear": p.get("fy") or fiscal.fiscal_year(p["start"], fiscal_start_month), "amountNet": p["net"],
            "vatPct": float(p["vat_pct"]), "amountVat": p["vat"], "amountGross": p["gross"]}


def vat_calendar(db: Session) -> List[Any]:
    return [(r.from_date, Decimal(r.vat_pct)) for r in db.query(SpendVatRate).order_by(SpendVatRate.from_date)]


def serialize(item: OpexItem, lk: Lookups, today: dt.date, cfg: SpendSettings, codes_by_id: Dict[int, str] = None,
              successor: Optional[str] = None, periods: Optional[List[OpexPeriod]] = None) -> Dict[str, Any]:
    """`periods` (detail only — the list does not load them) adds the VAT periods and the `periodsMismatch` flag."""
    cat, ven, cc = lk.categories.get(item.category_id), lk.vendors.get(item.vendor_id), lk.cost_centers.get(item.cost_center_id)
    out = {
        "id": item.id, "code": item.code, "fiscalYear": item.fiscal_year,
        "categoryId": item.category_id, "categoryName": cat.name if cat else None,
        "title": item.title, "description": item.description,
        "vendorId": item.vendor_id, "vendorName": ven.name if ven else None,
        "contractRef": item.contract_ref, "poRef": item.po_ref,
        "startDate": item.start_date.isoformat(), "endDate": item.end_date.isoformat(),
        "renewEndDate": renewal_end(item).isoformat() if item.status == "active" else None,     # prefill of the renew form
        "billingCycle": item.billing_cycle, "billingCycleLabel": CYCLE_LABELS.get(item.billing_cycle),
        "amountNet": item.amount_net, "vatPct": float(item.vat_pct), "amountGross": item.amount_gross,
        "costCenterId": item.cost_center_id, "costCenterName": f"{cc.code} — {cc.name}" if cc else None,
        "ownerName": item.owner_name, "ownerEmail": item.owner_email,
        "status": item.status, "stopReason": item.stop_reason,
        "origin": item.origin, "originLabel": ORIGIN_LABELS.get(item.origin),
        "capexProjectId": item.capex_project_id, "confirmedAt": to_iso_utc(item.confirmed_at), "confirmedBy": item.confirmed_by,
        "renewedFromCode": (codes_by_id or {}).get(item.renewed_from_id) if item.renewed_from_id else None,
        "renewedToCode": successor,
        "rowVersion": item.row_version,
        "createdAt": to_iso_utc(item.created_at), "createdBy": item.created_by,
        "updatedAt": to_iso_utc(item.updated_at), "updatedBy": item.updated_by,
    }
    if periods is not None:
        ps = [period_dict(r) for r in periods]
        out["periods"] = [period_view(i, p, cfg.fiscal_start_month) for i, p in enumerate(ps, 1)]
        out["periodsMismatch"] = bool(ps) and vat.totals(ps)[:2] != (item.amount_net, item.amount_gross)
    out.update(derived_status(item, today, cfg))
    return out


# ---------------------------------------------------------------- input validation
MAX_ASSETS = 500                       # devices listed on one Opex


def _date(v: Any, label: str, field: Optional[str] = None) -> dt.date:
    try:
        return dt.date.fromisoformat(str(v))
    except (TypeError, ValueError):
        _bad(f"{label} không hợp lệ (định dạng YYYY-MM-DD).", field)


def _day(v: Any, label: str, field: Optional[str] = None) -> dt.date:
    """A date of a VAT period / rate / suggestion: years 2000–2100 (the bounds of a fiscal year)."""
    d = _date(v, label, field)
    if not 2000 <= d.year <= 2100:
        _bad(f"{label} phải trong năm 2000–2100.", field)
    return d


def _pct(v: Any, label: str, field: Optional[str] = None) -> Decimal:
    """A VAT rate 0–100 with two decimals."""
    try:
        d = Decimal(str(v)).quantize(Decimal("0.01"))
        ok = Decimal(0) <= d <= Decimal(100)
    except ArithmeticError:         # also NaN, which fails the comparison
        _bad(f"{label} không hợp lệ.", field)
    if not ok:
        _bad(f"{label} phải từ 0 đến 100%.", field)
    return d


def suggest_periods(db: Session, start: dt.date, end: dt.date, net: int, cfg: SpendSettings, default: Decimal) -> List[Dict[str, Any]]:
    """vat.suggest with the stored rate schedule, its limits as a 400 on `periods`."""
    try:
        return vat.suggest(start, end, net, cfg.fiscal_start_month, vat_calendar(db), default)
    except ValueError as exc:
        _bad(str(exc), "periods")


def past_date(v: Any, label: str, field: Optional[str] = None) -> dt.date:
    """Date of a past event typed by hand (legacy entry): from 2000 up to today VN."""
    from .fiscal import today_vn
    d = _date(v, label, field)
    if d.year < 2000 or d > today_vn():
        _bad(f"{label} phải từ năm 2000 đến hôm nay.", field)
    return d


def _money(v: Any, label: str, field: Optional[str] = None) -> int:
    if isinstance(v, bool) or not isinstance(v, (int, float, str)):
        _bad(f"{label} phải là số tiền (đồng).", field)
    try:
        d = Decimal(str(v))
    except ArithmeticError:
        _bad(f"{label} phải là số tiền (đồng).", field)
    if d != d.to_integral_value() or d < 0 or d > Decimal("999999999999999"):
        _bad(f"{label} phải là số nguyên đồng, không âm.", field)
    return int(d)


def _text(v: Any, label: str, max_len: int, required: bool = False, field: Optional[str] = None) -> Optional[str]:
    s = str(v).strip() if v is not None else ""
    if required and not s:
        _bad(f"Thiếu {label}.", field)
    if len(s) > max_len:
        _bad(f"{label} dài tối đa {max_len} ký tự.", field)
    return s or None


def vendor_label(v: Optional[SpendVendor]) -> str:
    """Name used in comparison / evaluation documents and tờ trình: the short name when set."""
    if v is None:
        return "—"
    return (v.short_name or "").strip() or v.name


def find_vendor(db: Session, name: str) -> Optional[SpendVendor]:
    """Vendor whose name, short name or one of its aliases matches `name` (case / accents / spaces ignored)."""
    key = norm_name(name)
    if not key:
        return None
    v = db.query(SpendVendor).filter_by(name_norm=key).first()
    if v:
        return v
    for cand in db.query(SpendVendor).filter(SpendVendor.short_name.isnot(None) | SpendVendor.aliases.isnot(None)):
        if cand.short_name and norm_name(cand.short_name) == key:
            return cand
    for cand in db.query(SpendVendor).filter(SpendVendor.aliases.isnot(None)):
        if key in {norm_name(a) for a in re.split(r"[\n;]+", cand.aliases or "") if a.strip()}:
            return cand
    return None


def resolve_vendor(db: Session, data: Dict[str, Any], user: User, request: Optional[Request],
                   required: bool = True) -> Optional[int]:
    """vendorId, or vendorName (an unknown name creates the vendor — same normalised name reuses it).
    `required=False`: neither given -> None (a planned item may have no vendor yet)."""
    if not required and not data.get("vendorId") and not str(data.get("vendorName") or "").strip():
        return None
    if data.get("vendorId"):
        v = db.get(SpendVendor, int(data["vendorId"]))
        if not v:
            _bad("Nhà cung cấp không tồn tại.", "vendorId")
        return v.id
    name = _text(data.get("vendorName"), "nhà cung cấp", 255, required=True, field="vendorName")
    key = norm_name(name)
    v = find_vendor(db, name)
    if not v:
        v = SpendVendor(name=name, name_norm=key)
        db.add(v)
        db.flush()
        audit(db, user, request, "spend.vendor.create", vendor=name)
    return v.id


def checked_category(db: Session, v: Any) -> int:
    try:
        cat = db.get(SpendCategory, int(v or 0))
    except (TypeError, ValueError):
        cat = None
    if not cat:
        _bad("Chọn loại chi phí.", "categoryId")
    return cat.id


def checked_cost_center(db: Session, v: Any) -> Optional[int]:
    if not v:
        return None
    try:
        cc = db.get(SpendCostCenter, int(v))
    except (TypeError, ValueError):
        cc = None
    if not cc:
        _bad("Trung tâm chi phí không tồn tại.", "costCenterId")
    return cc.id


def checked_owner_name(v: Any) -> str:
    return _text(v, "người phụ trách", 128, required=True, field="ownerName")


def checked_owner_email(v: Any) -> Optional[str]:
    email = _text(v, "email người phụ trách", 255, field="ownerEmail")
    if email and not EMAIL_RE.match(email):
        _bad("Email người phụ trách không hợp lệ.", "ownerEmail")
    return email


def _periods_in(data: Dict[str, Any]) -> Optional[List[Dict[str, Any]]]:
    """`periods` of the payload as vat.py dicts; None = key absent (keep the stored periods)."""
    raw = data.get("periods")
    if raw is None:
        return None
    if not isinstance(raw, list) or len(raw) > vat.MAX_PERIODS:
        _bad(f"Kỳ VAT phải là danh sách tối đa {vat.MAX_PERIODS} kỳ.", "periods")
    out = []
    for i, p in enumerate(raw, 1):
        if not isinstance(p, dict):
            _bad(f"Kỳ {i} không hợp lệ.", "periods")
        net = _money(p.get("amountNet"), f"Kỳ {i}: số tiền trước VAT", "periods")
        pct = _pct(p.get("vatPct", data.get("vatPct", 10)), f"Kỳ {i}: thuế suất", "periods")
        given = p.get("amountVat")
        tax = _money(given, f"Kỳ {i}: tiền VAT", "periods") if given not in (None, "") else vat.vat_of(net, pct)
        start, end = _day(p.get("startDate"), f"Kỳ {i}: ngày bắt đầu", "periods"), _day(p.get("endDate"), f"Kỳ {i}: ngày kết thúc", "periods")
        out.append({"start": start, "end": end, "net": net, "vat_pct": pct, "vat": tax, "gross": net + tax})
    return out


def apply_fields(db: Session, item: OpexItem, data: Dict[str, Any], cfg: SpendSettings, user: User,
                 request: Optional[Request], creating: bool) -> Optional[List[Dict[str, Any]]]:
    """Validate `data` onto `item`. Returns the VAT periods to store (`[]` = delete them) or None to keep the stored
    ones; the caller passes it to `replace_periods` once the item has an id. An item with periods takes its money
    from them: amountNet / vatPct / amountGross of the body are ignored."""
    item.category_id = checked_category(db, data.get("categoryId"))
    item.title = _text(data.get("title"), "nội dung dịch vụ", 255, required=True, field="title")
    item.description = _text(data.get("description"), "mô tả", 5000, field="description")
    status = (data.get("status") or "active") if creating else item.status
    if creating and status not in ("planned", "active"):
        _bad("Khoản mới chỉ có thể là Dự kiến hoặc Đang hiệu lực.")
    if creating or "vendorId" in data or "vendorName" in data:     # editing: a body without the vendor keeps it
        item.vendor_id = resolve_vendor(db, data, user, request, required=(status == "active"))
    if creating or "contractRef" in data:     # the edit form omits the box once a contract is attached: keep the old value
        item.contract_ref = _text(data.get("contractRef"), "mã hợp đồng", 64, field="contractRef")
    item.po_ref = _text(data.get("poRef"), "mã PO", 64, field="poRef")
    old_start = None if creating else item.start_date
    item.start_date = _date(data.get("startDate"), "Ngày bắt đầu", "startDate")
    item.end_date = _date(data.get("endDate"), "Ngày kết thúc", "endDate")
    if item.end_date < item.start_date:
        _bad("Ngày kết thúc phải sau ngày bắt đầu.", "endDate")
    cycle = data.get("billingCycle") or "yearly"
    if cycle not in BILLING_CYCLES:
        _bad("Chu kỳ không hợp lệ.", "billingCycle")
    item.billing_cycle = cycle
    fy = data.get("fiscalYear")
    if old_start and old_start != item.start_date and fy not in (None, "") and str(fy) == str(fiscal.fiscal_year(old_start, cfg.fiscal_start_month)):
        fy = None   # the year was the one derived from the old start date, not a manual choice: derive it again
    item.fiscal_year = int(fy) if fy not in (None, "") else fiscal.fiscal_year(item.start_date, cfg.fiscal_start_month)
    if not 2000 <= item.fiscal_year <= 2100:
        _bad("Năm tài chính không hợp lệ.", "fiscalYear")
    periods = _periods_in(data)
    stored = periods is None and item.id is not None
    active = [period_dict(r) for r in db.query(OpexPeriod).filter_by(opex_id=item.id).order_by(OpexPeriod.seq)] if stored else periods
    if active:
        problem = vat.check(active, item.start_date, item.end_date, cfg.fiscal_start_month)
        if problem:
            _bad("Ngày của khoản không còn khớp các kỳ VAT — sửa kỳ." if stored else problem, "periods")
        item.amount_net, item.amount_gross, item.vat_pct = vat.totals(active)
    else:
        item.amount_net = _money(data.get("amountNet"), "Số tiền trước VAT", "amountNet")
        item.vat_pct = _pct(data.get("vatPct", 10), "VAT", "vatPct")
        gross = data.get("amountGross")
        item.amount_gross = _money(gross, "Số tiền sau VAT", "amountGross") if gross not in (None, "") else gross_of(item.amount_net, item.vat_pct)
        if item.amount_gross < item.amount_net:
            _bad("Số tiền sau VAT không được nhỏ hơn trước VAT.", "amountGross")
    item.cost_center_id = checked_cost_center(db, data.get("costCenterId"))
    item.owner_name = checked_owner_name(data.get("ownerName"))
    item.owner_email = checked_owner_email(data.get("ownerEmail"))
    if creating:
        item.status = status
    return periods


def replace_periods(db: Session, item: OpexItem, periods: Optional[List[Dict[str, Any]]], cfg: SpendSettings) -> None:
    if periods is None:
        return
    db.query(OpexPeriod).filter(OpexPeriod.opex_id == item.id).delete(synchronize_session=False)
    db.add_all([OpexPeriod(opex_id=item.id, seq=i, start_date=p["start"], end_date=p["end"],
                           fiscal_year=fiscal.fiscal_year(p["start"], cfg.fiscal_start_month), amount_net=p["net"],
                           vat_pct=p["vat_pct"], amount_vat=p["vat"], amount_gross=p["gross"])
                for i, p in enumerate(sorted(periods, key=lambda p: p["start"]), 1)])


def replace_assets(db: Session, item: OpexItem, assets: Optional[Iterable[Dict[str, Any]]]) -> None:
    if assets is None:
        return
    assets = list(assets)
    if len(assets) > MAX_ASSETS:
        _bad(f"Tối đa {MAX_ASSETS} thiết bị cho một khoản.")
    db.query(OpexAsset).filter(OpexAsset.opex_id == item.id).delete(synchronize_session=False)
    for a in assets:
        serial = _text(a.get("serial"), "serial", 128, required=True)
        db.add(OpexAsset(opex_id=item.id, serial=serial, description=_text(a.get("description"), "mô tả thiết bị", 255),
                         vcenter_key=_text(a.get("vcenterKey"), "vCenter", 64), host_name=_text(a.get("hostName"), "host", 255)))


def snapshot(item: OpexItem, db: Optional[Session] = None) -> Dict[str, Any]:
    """Fields compared in the audit trail (money, dates, status, links); with `db` also the VAT periods
    (one query — left out in the Capex loops, whose items have none)."""
    periods = [[r.start_date, r.end_date, r.amount_net, str(r.vat_pct), r.amount_vat] for r in
               db.query(OpexPeriod).filter_by(opex_id=item.id).order_by(OpexPeriod.seq)] if db and item.id else None
    return {**({"periods": periods} if db else {}), "fiscalYear": item.fiscal_year, "amountNet": item.amount_net, "vatPct": str(item.vat_pct),
            "amountGross": item.amount_gross, "startDate": item.start_date, "endDate": item.end_date,
            "status": item.status, "vendorId": item.vendor_id, "categoryId": item.category_id,
            "title": item.title, "ownerName": item.owner_name, "ownerEmail": item.owner_email,
            "costCenterId": item.cost_center_id}


def diff(before: Dict[str, Any], after: Dict[str, Any]) -> Dict[str, List[Any]]:
    return {k: [before.get(k), after.get(k)] for k in after if before.get(k) != after.get(k)}


def create(db: Session, data: Dict[str, Any], cfg: SpendSettings, user: User, request: Optional[Request],
           origin: str = "manual") -> OpexItem:
    item = OpexItem(origin=origin, created_by=user.username, row_version=1)
    periods = apply_fields(db, item, data, cfg, user, request, creating=True)
    item.code = codes.next_code(db, "opex", item.fiscal_year)
    db.add(item)
    db.flush()
    replace_assets(db, item, data.get("assets"))
    replace_periods(db, item, periods, cfg)
    db.flush()
    audit(db, user, request, "spend.opex.create", code=item.code, after=snapshot(item, db))
    return item


def renew(db: Session, item: OpexItem, data: Dict[str, Any], cfg: SpendSettings, user: User,
          request: Optional[Request]) -> OpexItem:
    """Mark `item` renewed and create its successor. Reminders stop because only active
    items are reminded; renewing twice hits the UNIQUE renewed_from_id."""
    if item.status != "active":
        raise HTTPException(409, "Chỉ khoản đang hiệu lực mới gia hạn được.")
    if db.query(OpexItem.id).filter(OpexItem.renewed_from_id == item.id).first():
        raise HTTPException(409, "Khoản này đã được gia hạn.")
    start = _date(data["startDate"], "Ngày bắt đầu", "startDate") if data.get("startDate") else item.end_date + dt.timedelta(days=1)
    end = _date(data["endDate"], "Ngày kết thúc", "endDate") if data.get("endDate") else renewal_end(item, start)
    for k, label in (("amountNet", "số tiền trước VAT"), ("vatPct", "VAT (%)")):
        if k in data and data[k] in (None, ""):          # an emptied box is not "keep the old price"; leaving the key out is
            _bad(f"Thiếu {label}.", k)
    base = {
        "categoryId": item.category_id, "title": item.title, "description": item.description, "vendorId": item.vendor_id,
        "contractRef": item.contract_ref, "poRef": item.po_ref, "billingCycle": item.billing_cycle,
        "amountNet": item.amount_net, "vatPct": item.vat_pct, "costCenterId": item.cost_center_id,
        "ownerName": item.owner_name, "ownerEmail": item.owner_email,
        "amountGross": item.amount_gross,     # a hand-typed after-VAT amount (mixed VAT) is kept unless net / VAT change
    }
    fields = {k: data[k] for k in ("title", "contractRef", "poRef", "amountNet", "vatPct", "amountGross", "fiscalYear", "ownerName")
              if data.get(k) not in (None, "")}
    payload = {**base, **fields, "startDate": start.isoformat(), "endDate": end.isoformat(),
               "status": data.get("status") or "active"}
    if ("amountNet" in fields or "vatPct" in fields) and "amountGross" not in fields:
        payload.pop("amountGross", None)
    prior = db.query(OpexPeriod).filter_by(opex_id=item.id).order_by(OpexPeriod.seq.desc()).first()
    if prior:       # a VAT-period item renews by the rate schedule of the new term, not by the old average rate
        net = _money(fields["amountNet"], "Số tiền trước VAT", "amountNet") if "amountNet" in fields else item.amount_net
        ps = suggest_periods(db, start, end, net, cfg, Decimal(prior.vat_pct))
        payload.update(amountNet=net, periods=[period_view(i, p, cfg.fiscal_start_month) for i, p in enumerate(ps, 1)])
        payload.pop("vatPct"), payload.pop("amountGross", None)
    new = create(db, payload, cfg, user, request, origin="renewal")
    db.add_all([OpexAsset(opex_id=new.id, serial=a.serial, description=a.description, vcenter_key=a.vcenter_key,
                          host_name=a.host_name) for a in db.query(OpexAsset).filter_by(opex_id=item.id)])
    mark_renewed(db, item, new, user, request)
    return new


def mark_renewed(db: Session, item: OpexItem, new: OpexItem, user: User, request: Optional[Request]) -> None:
    """`new` continues `item` (Gia hạn, or a term imported from Excel): link it, close `item` as renewed (when still
    planned / active), audit."""
    new.renewed_from_id = item.id
    before = item.status
    if before in ("planned", "active"):
        bump_version(db, item)                 # SCH-01: conditional UPDATE, not `+= 1`
        item.status = "renewed"
        item.updated_at, item.updated_by = dt.datetime.utcnow(), user.username
    audit(db, user, request, "spend.opex.renew", code=item.code, newCode=new.code, status=[before, item.status])


def ensure_vendor_for_active(db: Session, item: OpexItem, user: User, request: Optional[Request]) -> None:
    """An item without a vendor may become active only when exactly one vendor appears on its contracts."""
    if item.vendor_id is not None:
        return
    ids = {v for (v,) in db.query(Contract.vendor_id).filter(Contract.opex_id == item.id, Contract.vendor_id.isnot(None))}
    if len(ids) != 1:
        raise HTTPException(409, "Chọn nhà cung cấp cho khoản trước khi chuyển sang Đang hiệu lực.")
    item.vendor_id = ids.pop()
    audit(db, user, request, "spend.opex.vendor_from_contract", code=item.code, vendorId=item.vendor_id)


def unmark_renewed(db: Session, pred: OpexItem, status: str, user: User, request: Optional[Request], **detail) -> None:
    """Give `pred` back its pre-renewal `status` (undo of `mark_renewed`), audit."""
    if status == "active":
        ensure_vendor_for_active(db, pred, user, request)
    bump_version(db, pred)
    pred.status = status
    pred.updated_at, pred.updated_by = dt.datetime.utcnow(), user.username
    audit(db, user, request, "spend.opex.renew.undo", code=pred.code, status=["renewed", status], **detail)


TRANSITIONS = {
    "confirm": ({"planned"}, "active"),
    "stop": ({"planned", "active"}, "stopped"),
    "reactivate": ({"stopped"}, "active"),
}


def bump_version(db: Session, obj: Any, expected: Any = None, message: str = STALE_MESSAGE) -> None:
    """Optimistic lock enforced by the database, not by a Python comparison:
    UPDATE <table> SET row_version = expected + 1 WHERE id = :id AND row_version = :expected.
    0 rows -> someone else changed the row since `expected` was read -> 409 (the caller's
    transaction is rolled back with the session). On PostgreSQL the UPDATE also takes the row
    lock, so a concurrent writer waits for this transaction and then sees 0 rows.

    `expected` is the client's rowVersion; None means "the version this request loaded".
    Callers must not also do `obj.row_version += 1`."""
    try:
        exp = obj.row_version if expected is None else int(expected)
    except (TypeError, ValueError, OverflowError):
        raise HTTPException(400, "rowVersion không hợp lệ.")
    model = type(obj)
    res = db.execute(update(model).where(model.id == obj.id, model.row_version == exp)
                     .values(row_version=exp + 1).execution_options(synchronize_session=False))
    if res.rowcount != 1:
        raise HTTPException(409, message)
    set_committed_value(obj, "row_version", exp + 1)


def transition(db: Session, item: OpexItem, command: str, user: User, request: Optional[Request],
               reason: Optional[str] = None) -> None:
    allowed, target = TRANSITIONS[command]
    if item.status not in allowed:
        raise HTTPException(409, f"Không thể thực hiện thao tác này khi khoản đang ở trạng thái “{STATUS_LABELS[item.status]}”.")
    before = item.status
    if command == "reactivate" and item.vendor_id is None:
        target = "planned"                    # only a planned item can lack a vendor: give that state back
    elif target == "active":
        ensure_vendor_for_active(db, item, user, request)
    item.status = target
    if command == "confirm":
        item.confirmed_at, item.confirmed_by = dt.datetime.utcnow(), user.username
    if command == "stop":
        item.stop_reason = _text(reason, "lý do ngừng", 500, required=True)
    if command == "reactivate":
        item.stop_reason = None
    bump_version(db, item)
    item.updated_at, item.updated_by = dt.datetime.utcnow(), user.username
    audit(db, user, request, f"spend.opex.{command}", code=item.code, status=[before, target], reason=reason)


def attachments(db: Session, item: OpexItem) -> List[Dict[str, Any]]:
    rows = (db.query(SpendFile).join(OpexAttachment, OpexAttachment.file_id == SpendFile.id)
            .filter(OpexAttachment.opex_id == item.id).order_by(SpendFile.uploaded_at).all())
    return [file_out(f) for f in rows]


def file_out(f: SpendFile) -> Dict[str, Any]:
    return {"id": f.id, "name": f.original_name, "sizeBytes": f.size_bytes, "mime": f.mime,
            "uploadedBy": f.uploaded_by, "uploadedAt": to_iso_utc(f.uploaded_at), "purged": f.purged_at is not None}


def delete_opex_children(db: Session, ids: List[int]) -> None:
    """Bulk-delete the attachment links, assets, VAT periods and reminder log of Opex `ids` (explicit: SQLite, used by tests and dev,
    does not enforce ON DELETE CASCADE by default)."""
    for model in (OpexAttachment, OpexAsset, OpexPeriod, SpendReminderLog):
        db.query(model).filter(model.opex_id.in_(ids)).delete(synchronize_session=False)
    renewals.forget(db, "opex", [str(i) for i in ids])


def delete_opex(db: Session, item: OpexItem, user: User, request: Optional[Request],
                keep_doc_links: bool = False) -> List[SpendFile]:
    """Guard + delete one Opex and its children in the caller's transaction (no commit).
    Returns the SpendFile rows; the caller removes the blobs after commit."""
    if db.query(OpexItem.id).filter(OpexItem.renewed_from_id == item.id).first():
        raise HTTPException(409, "Khoản đã có khoản gia hạn kế nhiệm — không xoá được, hãy chuyển sang Ngừng.")
    if db.query(ProposalOpex.opex_id).filter(ProposalOpex.opex_id == item.id).first():
        raise HTTPException(409, "Khoản đã có tờ trình gắn vào — không xoá được, hãy chuyển sang Ngừng.")
    if db.query(Contract.id).filter(Contract.opex_id == item.id).first():
        raise HTTPException(409, "Khoản đã có hợp đồng gắn vào — không xoá được, hãy chuyển sang Ngừng.")
    if db.query(QuoteRequest.id).filter(QuoteRequest.opex_id == item.id).first():
        raise HTTPException(409, "Khoản đã có gói báo giá gắn vào — không xoá được, hãy chuyển sang Ngừng.")
    doc_links = db.query(DocLink).filter(DocLink.opex_id == item.id)
    if keep_doc_links and doc_links.first():
        raise HTTPException(409, "Khoản đã có hồ sơ chứng từ liên kết — giữ lại.")
    file_rows = (db.query(SpendFile).join(OpexAttachment, OpexAttachment.file_id == SpendFile.id)
                 .filter(OpexAttachment.opex_id == item.id).all())
    audit(db, user, request, "spend.opex.delete", code=item.code, before=snapshot(item, db),
          files=[{"name": f.original_name, "sha256": f.sha256} for f in file_rows])
    doc_links.delete(synchronize_session=False)
    delete_opex_children(db, [item.id])
    for f in file_rows:
        db.delete(f)
    db.flush()
    db.delete(item)
    return file_rows


# ---------------------------------------------------------------- VAT rate schedule
MAX_VAT_RATES = 50


def vat_rates_out(db: Session) -> List[Dict[str, Any]]:
    return [{"fromDate": r.from_date.isoformat(), "vatPct": float(r.vat_pct), "basis": r.basis}
            for r in db.query(SpendVatRate).order_by(SpendVatRate.from_date)]


def save_vat_rates(db: Session, rows: Any, user: User) -> List[Dict[str, Any]]:
    """Replace the whole schedule (admin of the module). Returns the previous rows for the audit."""
    if not isinstance(rows, list) or len(rows) > MAX_VAT_RATES:
        _bad(f"Lịch thuế suất là danh sách tối đa {MAX_VAT_RATES} dòng.", "rates")
    parsed, seen = [], set()
    for i, r in enumerate(rows, 1):
        if not isinstance(r, dict):
            _bad(f"Dòng {i} không hợp lệ.", "rates")
        d = _day(r.get("fromDate"), f"Dòng {i}: ngày áp dụng", "rates")
        if d in seen:
            _bad(f"Dòng {i}: ngày áp dụng bị trùng.", "rates")
        seen.add(d)
        pct = _pct(r.get("vatPct"), f"Dòng {i}: thuế suất", "rates")
        parsed.append((d, pct, _text(r.get("basis"), f"dòng {i}: căn cứ", 255, field="rates")))
    before = vat_rates_out(db)
    db.query(SpendVatRate).delete(synchronize_session=False)
    now = dt.datetime.utcnow()
    db.add_all([SpendVatRate(from_date=d, vat_pct=p, basis=b, updated_at=now, updated_by=user.username) for d, p, b in parsed])
    return before
