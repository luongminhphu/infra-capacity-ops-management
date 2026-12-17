"""Nhập Opex / Capex / Hợp đồng & đợt từ file Excel đang quản lý (docs/design/spend-import.md).

Two steps, both stateless — the file is sent again on commit so what is written is exactly what
was checked:

1. `preview(kind, data)` reads the workbook (shared.xlsx_io: zip-bomb guard, bounded), finds the
   header row by column aliases (Vietnamese / English, accents and case ignored), turns every row
   into the payload the normal create paths take, and reports per row: create / skip (duplicate)
   / error, with warnings.
2. `commit(...)` re-runs the preview and writes the valid rows in ONE transaction through the same
   service functions as the screens (service.create for Opex; the Capex router helpers + reconcile
   for projects), so every rule, code sequence and audit entry is the usual one.

History: an Opex row followed in the file by the next term of the same service (same title and
vendor, starting within 31 days after it ends) is imported as "Đã gia hạn" and linked to its
successor (renewed_from), so renewal chains, the budget plan and plan-vs-actual work on old data.

Kind `contract` (BW-3): each row is one instalment; rows with the same budget code + contract title become one
`draft` contract (a signed one needs its PDF, uploaded later). A row with a paid date is recorded through
`payments.mark_paid_legacy` (one audit entry per instalment, no checklist). Approver role, enforced by the router.
"""
import datetime as dt
import json
import re
import secrets
from collections import defaultdict
from decimal import Decimal
from typing import Any, Dict, Iterable, List, Optional, Tuple

from fastapi import HTTPException, Request
from sqlalchemy import exists, func, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import aliased
from sqlalchemy.orm import Session

from ..models import AuditLog, User
from ..shared.text import norm_text, parse_number, to_int
from ..shared.xlsx_io import XlsxError, read_rows
from . import fiscal, service
from .models import (CLOSED_STATUSES, CapexProject, Contract, ContractPayment, OpexAttachment, OpexItem, SpendCategory, SpendCostCenter, SpendReminderLog,
                     SpendSequence, SpendVendor)
from .settings import SpendSettings

MAX_ROWS = 2000
HEADER_SCAN = 20
CHAIN_GAP_DAYS = 31

# field -> aliases (compared after norm_text). The first alias is the template header.
OPEX_COLUMNS: Dict[str, List[str]] = {
    "code": ["Mã Opex", "ma", "ma opex", "code"],
    "category": ["Loại chi phí", "loai", "loai chi phi", "category", "nhom chi phi"],
    "title": ["Nội dung dịch vụ", "noi dung", "dich vu", "ten dich vu", "title", "service", "description of service"],
    "vendor": ["Nhà cung cấp", "ncc", "nha cung cap", "vendor", "supplier", "doi tac"],
    "contractRef": ["Số hợp đồng", "so hd", "ma hop dong", "hop dong", "contract", "contract no"],
    "poRef": ["Số PO", "po", "ma po", "po number"],
    "startDate": ["Ngày bắt đầu", "bat dau", "tu ngay", "start", "start date", "ngay hieu luc"],
    "endDate": ["Ngày kết thúc", "ket thuc", "den ngay", "het han", "ngay het han", "end", "end date", "expiry"],
    "months": ["Thời hạn (tháng)", "thoi han", "so thang", "term months", "months"],
    "cycle": ["Chu kỳ", "chu ky", "chu ky thanh toan", "billing cycle", "cycle"],
    "amountNet": ["Số tiền trước VAT", "truoc vat", "gia tri truoc vat", "so tien", "thanh tien", "amount", "net"],
    "vatPct": ["VAT (%)", "vat", "thue", "thue suat", "vat rate"],
    "amountGross": ["Số tiền sau VAT", "sau vat", "gia tri sau vat", "tong tien", "gross", "total"],
    "fiscalYear": ["Năm tài chính", "nam tai chinh", "ntc", "nam", "fiscal year", "fy"],
    "costCenter": ["Cost center", "cost center", "trung tam chi phi", "phong ban"],
    "owner": ["Người phụ trách", "phu trach", "nguoi phu trach", "owner"],
    "ownerEmail": ["Email phụ trách", "email", "email phu trach"],
    "status": ["Trạng thái", "trang thai", "status"],
    "stopReason": ["Lý do ngừng", "ly do ngung", "ly do"],
    "serials": ["Serial thiết bị", "serial", "serials", "so serial"],
    "description": ["Ghi chú", "ghi chu", "mo ta", "note", "notes"],
}
CAPEX_COLUMNS: Dict[str, List[str]] = {
    "project": ["Tên dự án", "du an", "ten du an", "project", "project name"],
    "fiscalYear": ["Năm tài chính", "nam tai chinh", "ntc", "nam", "fiscal year", "fy"],
    "goLive": ["Ngày go-live", "go live", "ngay go live", "ngay dua vao su dung", "go live date"],
    "projectStatus": ["Trạng thái dự án", "trang thai du an", "trang thai", "status"],
    "owner": ["Người phụ trách", "phu trach", "nguoi phu trach", "owner"],
    "costCenter": ["Cost center", "cost center", "trung tam chi phi", "phong ban"],
    "category": ["Loại chi phí", "loai", "loai chi phi", "category"],
    "item": ["Hạng mục", "hang muc", "mo ta hang muc", "item", "description", "thiet bi"],
    "vendor": ["Nhà cung cấp", "ncc", "nha cung cap", "vendor", "supplier"],
    "quantity": ["Số lượng", "so luong", "sl", "qty", "quantity"],
    "amountNet": ["Số tiền trước VAT", "truoc vat", "gia tri truoc vat", "thanh tien", "so tien", "amount", "net"],
    "vatPct": ["VAT (%)", "vat", "thue", "thue suat"],
    "amountGross": ["Số tiền sau VAT", "sau vat", "gia tri sau vat", "tong tien", "gross", "total"],
    "startDate": ["Ngày bắt đầu bảo hành", "bat dau bao hanh", "ngay bat dau", "warranty start", "start date"],
    "coverageYears": ["Số năm bảo hành / license", "so nam bao hanh", "nam bao hanh", "bao hanh nam", "coverage years", "warranty years"],
    "renewalPct": ["% gia hạn", "phan tram gia han", "ty le gia han", "renewal pct", "renewal %"],
    "renewalAmount": ["Số tiền gia hạn", "tien gia han", "renewal amount"],
}
CONTRACT_COLUMNS: Dict[str, List[str]] = {
    "line": ["Mã Opex / Capex", "ma opex", "ma capex", "ma dong ngan sach", "opex", "capex", "budget code"],
    "title": ["Tên hợp đồng", "ten hop dong", "hop dong", "contract"],
    "vendor": ["Nhà cung cấp", "ncc", "nha cung cap", "vendor", "supplier"],
    "seq": ["Đợt", "dot", "dot thanh toan", "installment"],
    "amount": ["Số tiền đợt", "so tien dot", "so tien", "amount"],
    "dueDate": ["Hạn thanh toán", "han thanh toan", "due date"],
    "paidAt": ["Ngày trả", "ngay tra", "ngay thanh toan", "paid date"],
    "paidAmount": ["Số tiền đã trả", "so tien da tra", "paid amount"],
    "paymentRef": ["Số UNC", "unc", "so chung tu", "payment ref"],
    "note": ["Ghi chú", "ghi chu", "note", "notes"],
}
EXACT_ONLY = {"contract": ("paidAt", "paidAmount", "amount")}    # "Ngày thanh toán dự kiến" must not read as the paid date
REQUIRED = {"opex": ("category", "title", "vendor", "startDate", "amountNet"), "capex": ("project", "category", "item", "amountNet"),
            "contract": ("line", "title", "amount")}
COLUMNS = {"opex": OPEX_COLUMNS, "capex": CAPEX_COLUMNS, "contract": CONTRACT_COLUMNS}

CYCLES = {"yearly": ["hang nam", "nam", "yearly", "annual", "annually", "12 thang"], "monthly": ["hang thang", "thang", "monthly"],
          "quarterly": ["hang quy", "quy", "quarterly"], "one_time": ["mot lan", "1 lan", "one time", "once", "onetime"]}
OPEX_STATUSES = {"planned": ["du kien", "planned", "ke hoach"], "active": ["dang hieu luc", "hieu luc", "active", "dang dung", "con han"],
                 "renewed": ["da gia han", "renewed", "het han da gia han"], "stopped": ["ngung", "da ngung", "stopped", "huy", "khong gia han"]}
CAPEX_STATUSES = {"draft": ["nhap", "draft", "de xuat"], "approved": ["da duyet", "duyet", "approved"],
                  "in_progress": ["dang trien khai", "trien khai", "in progress"], "closed": ["da dong", "dong", "hoan thanh", "closed", "done"]}


class ImportError_(ValueError):
    pass


# ---------------------------------------------------------------- reading
def _match(value: Any, table: Dict[str, List[str]]) -> Optional[str]:
    v = norm_text(str(value or ""))
    if not v:
        return None
    for key, aliases in table.items():
        if v == key.replace("_", " ") or v in aliases:
            return key
    return None


def _find_header(rows: List[List[Any]], columns: Dict[str, List[str]], exact: Iterable[str] = ()) -> Tuple[int, Dict[str, int]]:
    """Index of the header row and field -> column. Exact alias first, then 'header contains alias' (not for `exact` fields)."""
    best = (-1, {})
    norm_alias = {f: [norm_text(a) for a in al] for f, al in columns.items()}
    for i, row in enumerate(rows[:HEADER_SCAN]):
        cells = [norm_text(str(c)) if c is not None else "" for c in row]
        found: Dict[str, int] = {}
        for f, al in norm_alias.items():
            for j, c in enumerate(cells):
                if c and c in al and j not in found.values():
                    found[f] = j
                    break
        for f, al in norm_alias.items():
            if f in found or f in exact:
                continue
            for j, c in enumerate(cells):
                if c and j not in found.values() and any(len(a) >= 4 and a in c for a in al):
                    found[f] = j
                    break
        if len(found) > len(best[1]):
            best = (i, found)
    return best


def _date(v: Any) -> Optional[dt.date]:
    if v in (None, ""):
        return None
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    s = str(v).strip()
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d.%m.%Y", "%d/%m/%y", "%Y/%m/%d"):
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"ngày “{s[:20]}” không đọc được (dùng dd/mm/yyyy)")


_CURRENCY_WORDS = re.compile(r"\b(vnđ|vnd|đồng|dong|usd)\b|[đ$₫]", re.IGNORECASE)


def _money(v: Any, label: str) -> Optional[int]:
    if v in (None, ""):
        return None
    # "1,5 tỷ" / "12 triệu": the unit word would be dropped (→ 2 đ); only a currency mark may follow the number
    if isinstance(v, str) and re.search(r"[^\W\d_]", _CURRENCY_WORDS.sub("", v)):
        raise ValueError(f"{label} “{v[:20]}” có chữ — nhập số đầy đủ (vd 1.500.000.000), không viết tỷ / triệu")
    d = parse_number(v)
    if d is None or d < 0:
        raise ValueError(f"{label} “{str(v)[:20]}” không phải số tiền")
    return to_int(d)


def _pct(v: Any, label: str) -> Optional[Decimal]:
    if v in (None, ""):
        return None
    d = parse_number(str(v).replace("%", "")) if not isinstance(v, (int, float)) else Decimal(str(v))
    if d is None:
        raise ValueError(f"{label} “{str(v)[:20]}” không hợp lệ")
    if Decimal(0) < d < 1 and isinstance(v, float):
        d = d * 100                       # Excel percent cell: 0.1 = 10 %
    if not Decimal(0) <= d <= Decimal(100):
        raise ValueError(f"{label} phải từ 0 đến 100")
    return d.quantize(Decimal("0.01"))


def _text(v: Any, n: int) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()[:n]


class _Refs:
    """Categories / cost centres / vendors resolved once (by name, code or alias)."""

    def __init__(self, db: Session):
        self.db = db
        self.cats: Dict[str, SpendCategory] = {}
        for c in db.query(SpendCategory).all():
            self.cats[norm_text(c.name)] = c
            self.cats[norm_text(c.code)] = c
        self.ccs: Dict[str, SpendCostCenter] = {}
        for c in db.query(SpendCostCenter).all():
            self.ccs[norm_text(c.code)] = c
            self.ccs[norm_text(c.name)] = c
        self._vendors: Dict[str, Optional[SpendVendor]] = {}

    def category(self, v: Any) -> Optional[SpendCategory]:
        return self.cats.get(norm_text(str(v or "")))

    def cost_center(self, v: Any) -> Optional[SpendCostCenter]:
        return self.ccs.get(norm_text(str(v or "")))

    def vendor(self, name: str) -> Optional[SpendVendor]:
        key = norm_text(name)
        if key not in self._vendors:
            self._vendors[key] = service.find_vendor(self.db, name)
        return self._vendors[key]


def _sheet(data: bytes, kind: str) -> Tuple[str, int, Dict[str, int], List[List[Any]]]:
    columns = COLUMNS[kind]
    try:
        sheets = read_rows(data, max_rows=MAX_ROWS + HEADER_SCAN, max_cols=40)
    except XlsxError as exc:
        raise ImportError_(str(exc)) from None
    best = None
    for title, rows in sheets:
        h, cols = _find_header(rows, columns, EXACT_ONLY.get(kind, ()))
        if h >= 0 and (best is None or len(cols) > len(best[2])):
            best = (title, h, cols, rows)
    need = REQUIRED[kind]
    if best is None or sum(1 for f in need if f in best[2]) < len(need) - 1:
        labels = ", ".join(columns[f][0] for f in need)
        raise ImportError_(f"Không tìm thấy dòng tiêu đề. File cần các cột: {labels} (tải file mẫu để xem).")
    missing = [columns[f][0] for f in need if f not in best[2]]
    if missing:
        raise ImportError_(f"Thiếu cột bắt buộc: {', '.join(missing)}.")
    return best


# ---------------------------------------------------------------- Opex
def _opex_rows(db: Session, data: bytes, cfg: SpendSettings, user: User, today: dt.date) -> Dict[str, Any]:
    title, h, cols, rows = _sheet(data, "opex")
    refs = _Refs(db)
    out: List[Dict[str, Any]] = []
    get = lambda r, f: (r[cols[f]] if f in cols and cols[f] < len(r) else None)  # noqa: E731
    for i, r in enumerate(rows[h + 1:], start=h + 2):
        if not any(c not in (None, "") for c in r):
            continue
        if len(out) >= MAX_ROWS:
            raise ImportError_(f"Tối đa {MAX_ROWS} dòng mỗi lần nhập.")
        row = {"row": i, "errors": [], "warnings": [], "action": "create"}
        try:
            cat = refs.category(get(r, "category"))
            if not cat:
                row["errors"].append(f"Loại chi phí “{_text(get(r, 'category'), 40)}” không có trong danh mục")
            t = _text(get(r, "title"), 255)
            if not t:
                row["errors"].append("Thiếu nội dung dịch vụ")
            vname = _text(get(r, "vendor"), 255)
            start = _date(get(r, "startDate"))
            end = _date(get(r, "endDate"))
            months = to_int(parse_number(get(r, "months"))) if get(r, "months") not in (None, "") else None
            if start is None:
                row["errors"].append("Thiếu ngày bắt đầu")
            elif end is None and months:
                from .budget_plan import add_months
                end = add_months(start, months) - dt.timedelta(days=1)
            elif end is None:
                end = fiscal.term_end(start, 1)
                row["warnings"].append("Không có ngày kết thúc — tính 1 năm")
            if start and end and end < start:
                row["errors"].append("Ngày kết thúc trước ngày bắt đầu")
            cycle = _match(get(r, "cycle"), CYCLES) if get(r, "cycle") not in (None, "") else "yearly"
            if cycle is None:
                row["errors"].append(f"Chu kỳ “{_text(get(r, 'cycle'), 20)}” không rõ (Hằng năm / Hằng quý / Hằng tháng / Một lần)")
            net = _money(get(r, "amountNet"), "Số tiền trước VAT")
            vat = _pct(get(r, "vatPct"), "VAT")
            gross = _money(get(r, "amountGross"), "Số tiền sau VAT")
            if net is None and gross is not None:
                v = vat if vat is not None else Decimal(10)
                net = to_int(Decimal(gross) * 100 / (100 + v))
                row["warnings"].append("Tính số tiền trước VAT từ sau VAT")
            if net is None:
                row["errors"].append("Thiếu số tiền")
            vat = vat if vat is not None else Decimal(10)
            if net is not None and gross is not None and gross < net:
                row["errors"].append("Số tiền sau VAT nhỏ hơn trước VAT")
            fy = to_int(parse_number(get(r, "fiscalYear"))) if get(r, "fiscalYear") not in (None, "") else None
            if fy is not None and not 2000 <= fy <= 2100:
                row["errors"].append("Năm tài chính phải từ 2000 đến 2100")
            cc_raw = get(r, "costCenter")
            cc = refs.cost_center(cc_raw) if cc_raw not in (None, "") else None
            if cc_raw not in (None, "") and cc is None:
                row["warnings"].append(f"Trung tâm chi phí “{_text(cc_raw, 30)}” không có — bỏ trống")
            status_raw = get(r, "status")
            status = _match(status_raw, OPEX_STATUSES) if status_raw not in (None, "") else None
            if status_raw not in (None, "") and status is None:
                row["errors"].append(f"Trạng thái “{_text(status_raw, 20)}” không rõ (Dự kiến / Đang hiệu lực / Đã gia hạn / Ngừng)")
            vendor = refs.vendor(vname) if vname else None
            if vname and vendor is None:
                row["warnings"].append(f"Nhà cung cấp mới “{vname}” sẽ được tạo")
            email = _text(get(r, "ownerEmail"), 255)
            if email and not service.EMAIL_RE.match(email):
                row["warnings"].append("Email phụ trách không hợp lệ — bỏ trống")
                email = ""
            row.update({
                "code": _text(get(r, "code"), 20), "categoryId": cat.id if cat else None, "categoryName": cat.name if cat else None,
                "title": t, "vendorName": vname, "vendorId": vendor.id if vendor else None,
                "contractRef": _text(get(r, "contractRef"), 64) or None, "poRef": _text(get(r, "poRef"), 64) or None,
                "startDate": start, "endDate": end, "billingCycle": cycle, "amountNet": net, "vatPct": vat,
                "amountGross": gross, "fiscalYear": fy, "costCenterId": cc.id if cc else None,
                "ownerName": _text(get(r, "owner"), 128) or (user.display_name or user.username), "ownerEmail": email or None,
                "statusIn": status, "stopReason": _text(get(r, "stopReason"), 500) or None,
                "serials": [s.strip()[:128] for s in str(get(r, "serials") or "").replace(";", ",").replace("\n", ",").split(",") if s.strip()][:50],
                "description": _text(get(r, "description"), 5000) or None,
            })
        except ValueError as exc:
            row["errors"].append(str(exc))
        if row["errors"]:
            row["action"] = "error"
        out.append(row)

    # Duplicates: an existing Opex (same code, or same title + vendor + start), or twice in the file.
    ok = [r for r in out if r["action"] == "create"]
    existing_codes = {c for (c,) in db.query(OpexItem.code)}
    existing = {(norm_text(o.title), o.vendor_id, o.start_date): o.code
                for o in db.query(OpexItem).filter(OpexItem.start_date.in_({r["startDate"] for r in ok} or {today}))}
    seen = {}
    for r in ok:
        key = (norm_text(r["title"]), norm_text(r["vendorName"]), r["startDate"])
        if r["code"] and r["code"] in existing_codes:
            r["action"], r["skipReason"] = "skip", f"Đã có {r['code']}"
        elif (r["vendorId"] or not r["vendorName"]) and (norm_text(r["title"]), r["vendorId"], r["startDate"]) in existing:
            r["action"], r["skipReason"] = "skip", f"Trùng {existing[(norm_text(r['title']), r['vendorId'], r['startDate'])]}"
        elif key in seen:
            r["action"], r["skipReason"] = "skip", f"Trùng dòng {seen[key]} trong file"
        else:
            seen[key] = r["row"]
            nov = existing.get((norm_text(r["title"]), None, r["startDate"]))
            if r["vendorName"] and nov:
                r["warnings"].append(f"Trùng nội dung + ngày bắt đầu với {nov} (chưa có nhà cung cấp) — kiểm tra để không tính hai lần")

    # Renewal chains inside the file; status of each row.
    chains = defaultdict(list)
    for r in out:
        if r["action"] == "create" and r["vendorName"]:      # no vendor = nothing to chain on
            chains[(norm_text(r["title"]), norm_text(r["vendorName"]))].append(r)
    for group in chains.values():
        group.sort(key=lambda r: r["startDate"])
        for prev, nxt in zip(group, group[1:]):
            gap = (nxt["startDate"] - prev["endDate"]).days
            if 0 < gap <= CHAIN_GAP_DAYS + 1:
                prev["successorRow"], nxt["predecessorRow"] = nxt["row"], prev["row"]
    # The first new term of a chain continues an Opex already stored (imported before, or typed in): link it, or both stay
    # "active" and next year's plan renews the contract twice.
    vendor_ids = {r["vendorId"] for g in chains.values() for r in g if r["vendorId"]}
    if vendor_ids:
        succ = aliased(OpexItem)
        stored = defaultdict(list)
        for o in db.query(OpexItem).filter(OpexItem.vendor_id.in_(vendor_ids), OpexItem.status.in_(("planned", "active")),
                                           ~exists().where(succ.renewed_from_id == OpexItem.id)):
            stored[(norm_text(o.title), o.vendor_id)].append(o)
        for group in chains.values():
            first = group[0]
            if first.get("predecessorRow") or not first["vendorId"]:
                continue
            prev = max((o for o in stored.get((norm_text(first["title"]), first["vendorId"]), [])
                        if 0 < (first["startDate"] - o.end_date).days <= CHAIN_GAP_DAYS + 1), key=lambda o: o.end_date, default=None)
            if prev is not None:
                first["predecessorCode"] = prev.code
    for r in out:
        if r["action"] != "create":
            continue
        st = r["statusIn"]
        if st is None:
            if r.get("successorRow"):
                st = "renewed"
            elif r["startDate"] > today:
                st = "planned"
            else:
                st = "active"
                if r["endDate"] < today:
                    r["warnings"].append("Đã hết hạn, không có kỳ tiếp theo trong file — nhập là Đang hiệu lực (hiện Quá hạn để quyết định)")
        if not r["vendorName"] and st != "planned":
            r["errors"].append("Thiếu nhà cung cấp (bắt buộc khi khoản đang hiệu lực / đã gia hạn)")
            r["action"] = "error"
            continue
        if st == "stopped" and not r["stopReason"]:
            r["stopReason"] = "Nhập từ file: đã ngừng"
        if st == "renewed" and not r.get("successorRow"):
            r["warnings"].append("Đánh dấu Đã gia hạn nhưng không thấy kỳ tiếp theo trong file")
        r["status"] = st
    return {"sheet": title, "headerRow": h + 1, "columns": {f: OPEX_COLUMNS[f][0] for f in cols}, "rows": out}


def _opex_commit(db: Session, rows: List[Dict[str, Any]], cfg: SpendSettings, user: User, request: Optional[Request],
                 batch: str) -> List[str]:
    created, by_row = [], {}
    codes = {r["predecessorCode"] for r in rows if r.get("predecessorCode")}
    stored = {o.code: o for o in db.query(OpexItem).filter(OpexItem.code.in_(codes))} if codes else {}
    for r in sorted(rows, key=lambda r: r["startDate"]):
        payload = {"categoryId": r["categoryId"], "title": r["title"], "description": r["description"],
                   "vendorName": r["vendorName"], "vendorId": r["vendorId"], "contractRef": r["contractRef"], "poRef": r["poRef"],
                   "startDate": r["startDate"].isoformat(), "endDate": r["endDate"].isoformat(), "billingCycle": r["billingCycle"],
                   "amountNet": r["amountNet"], "vatPct": r["vatPct"], "amountGross": r["amountGross"], "fiscalYear": r["fiscalYear"],
                   "costCenterId": r["costCenterId"], "ownerName": r["ownerName"], "ownerEmail": r["ownerEmail"],
                   "status": "planned" if r["status"] == "planned" else "active",
                   "assets": [{"serial": s} for s in r["serials"]]}
        o = service.create(db, payload, cfg, user, request, origin="manual")
        o.import_batch = batch
        if r["status"] in CLOSED_STATUSES:
            o.status = r["status"]
            o.stop_reason = r["stopReason"] if r["status"] == "stopped" else None
        pred = by_row.get(r.get("predecessorRow"))
        if pred is not None:
            o.renewed_from_id = pred.id
        elif r.get("predecessorCode") in stored:              # continues an Opex already in the database
            pred = stored[r["predecessorCode"]]
            service.mark_renewed(db, pred, o, user, request)
        if pred is not None and r["status"] != "stopped":
            o.origin = "renewal"
        by_row[r["row"]] = o
        created.append(o.code)
        db.flush()
    return created


# ---------------------------------------------------------------- Capex
def _capex_rows(db: Session, data: bytes, cfg: SpendSettings, user: User, today: dt.date) -> Dict[str, Any]:
    title, h, cols, rows = _sheet(data, "capex")
    refs = _Refs(db)
    get = lambda r, f: (r[cols[f]] if f in cols and cols[f] < len(r) else None)  # noqa: E731
    items: List[Dict[str, Any]] = []
    last_project, last_fy = None, None
    for i, r in enumerate(rows[h + 1:], start=h + 2):
        if not any(c not in (None, "") for c in r):
            continue
        if len(items) >= MAX_ROWS:
            raise ImportError_(f"Tối đa {MAX_ROWS} dòng mỗi lần nhập.")
        row = {"row": i, "errors": [], "warnings": []}
        try:
            own = _text(get(r, "project"), 255)
            pname = own or last_project                               # merged cells: blank = same project as above
            if not pname:
                row["errors"].append("Thiếu tên dự án")
            last_project = pname
            fy_cell = get(r, "fiscalYear")
            fy = to_int(parse_number(fy_cell)) if fy_cell not in (None, "") else (None if own else last_fy)
            if fy is not None and not 2000 <= fy <= 2100:
                row["errors"].append("Năm tài chính phải từ 2000 đến 2100")
            last_fy = fy
            cat = refs.category(get(r, "category"))
            if not cat:
                row["errors"].append(f"Loại chi phí “{_text(get(r, 'category'), 40)}” không có trong danh mục")
            desc = _text(get(r, "item"), 255)
            if not desc:
                row["errors"].append("Thiếu hạng mục")
            vname = _text(get(r, "vendor"), 255)
            net = _money(get(r, "amountNet"), "Số tiền trước VAT")
            vat = _pct(get(r, "vatPct"), "VAT")
            gross = _money(get(r, "amountGross"), "Số tiền sau VAT")
            if net is None and gross is not None:
                net = to_int(Decimal(gross) * 100 / (100 + (vat if vat is not None else Decimal(10))))
            if net is None:
                row["errors"].append("Thiếu số tiền")
            if net is not None and gross is not None and gross < net:          # same checks as the commit (preview = commit)
                row["errors"].append("Số tiền sau VAT nhỏ hơn trước VAT")
            qty = to_int(parse_number(get(r, "quantity"))) if get(r, "quantity") not in (None, "") else 1
            if qty is not None and qty < 1:
                row["errors"].append("Số lượng phải từ 1 trở lên")
            years = to_int(parse_number(get(r, "coverageYears"))) if get(r, "coverageYears") not in (None, "") else 0
            if not 0 <= (years or 0) <= 10:
                row["errors"].append("Số năm bảo hành / license từ 0 đến 10")
            if years and not vname:
                row["errors"].append("Có thời hạn bảo hành / license nên cần nhà cung cấp")
            row.update({
                "project": pname, "fiscalYear": fy,
                "goLive": _date(get(r, "goLive")), "projectStatusRaw": get(r, "projectStatus"),
                "owner": _text(get(r, "owner"), 128) or None, "costCenterRaw": get(r, "costCenter"),
                "categoryId": cat.id if cat else None, "categoryName": cat.name if cat else None, "description": desc,
                "vendorName": vname or None, "quantity": qty or 1, "amountNet": net, "vatPct": vat if vat is not None else Decimal(10),
                "amountGross": gross, "startDate": _date(get(r, "startDate")), "coverageYears": years or 0,
                "renewalPct": _pct(get(r, "renewalPct"), "% gia hạn"), "renewalAmount": _money(get(r, "renewalAmount"), "Số tiền gia hạn"),
            })
            if vname and refs.vendor(vname) is None:
                row["warnings"].append(f"Nhà cung cấp mới “{vname}” sẽ được tạo")
        except ValueError as exc:
            row["errors"].append(str(exc))
        items.append(row)

    # Group into projects (name + fiscal year); project fields come from the first row that has them.
    projects: Dict[Tuple[str, Any], Dict[str, Any]] = {}
    for r in items:
        if not r.get("project"):
            continue
        key = (norm_text(r["project"]), r.get("fiscalYear"))
        p = projects.setdefault(key, {"name": r["project"], "fiscalYear": r.get("fiscalYear"), "goLive": None, "status": None,
                                      "owner": None, "costCenterId": None, "rows": [], "errors": [], "warnings": []})
        p["rows"].append(r)
        for f, src in (("goLive", "goLive"), ("owner", "owner")):
            if p[f] is None and r.get(src):
                p[f] = r[src]
        if p["status"] is None and r.get("projectStatusRaw") not in (None, ""):
            p["status"] = _match(r["projectStatusRaw"], CAPEX_STATUSES)
            if p["status"] is None:
                p["errors"].append(f"Trạng thái dự án “{_text(r['projectStatusRaw'], 20)}” không rõ (Nháp / Đã duyệt / Đang triển khai / Đã đóng)")
        if p["costCenterId"] is None and r.get("costCenterRaw") not in (None, ""):
            cc = refs.cost_center(r["costCenterRaw"])
            if cc:
                p["costCenterId"] = cc.id
            else:
                p["warnings"].append(f"Trung tâm chi phí “{_text(r['costCenterRaw'], 30)}” không có — bỏ trống")
    existing = {(norm_text(n), fy) for n, fy in db.query(CapexProject.name, CapexProject.fiscal_year)}
    out = []
    for p in projects.values():
        p["status"] = p["status"] or "draft"
        fy = p["fiscalYear"] or (fiscal.fiscal_year(p["goLive"], cfg.fiscal_start_month) if p["goLive"] else None)
        if fy is None:
            p["errors"].append("Thiếu năm tài chính hoặc ngày go-live")
        p["fiscalYear"] = fy
        if len(p["rows"]) > 200:
            p["errors"].append("Tối đa 200 hạng mục cho một dự án")
        bad_rows = [r for r in p["rows"] if r["errors"]]
        if bad_rows:
            p["errors"].append(f"{len(bad_rows)} hạng mục lỗi")
        if fy and (norm_text(p["name"]), fy) in existing:
            p["action"], p["skipReason"] = "skip", f"Đã có dự án cùng tên trong FY {fy}"
        else:
            p["action"] = "error" if p["errors"] else "create"
        if p["status"] != "draft" and any(r.get("coverageYears") for r in p["rows"]):
            p["warnings"].append("Dự án không ở trạng thái Nháp: hạng mục có bảo hành / license sẽ sinh Opex gia hạn dự kiến"
                                 " — kiểm tra trùng với Opex đã có")
        p["amountNet"] = sum(r.get("amountNet") or 0 for r in p["rows"])
        out.append(p)
    orphans = [r for r in items if not r.get("project")]
    return {"sheet": title, "headerRow": h + 1, "columns": {f: CAPEX_COLUMNS[f][0] for f in cols}, "projects": out,
            "orphans": orphans}


def _capex_commit(db: Session, projects: List[Dict[str, Any]], cfg: SpendSettings, user: User,
                  request: Optional[Request], batch: str) -> List[str]:
    from ..routers.spend_capex import _apply_items     # same validation as the Capex screen
    from . import capex, codes
    created = []
    for p in projects:
        proj = CapexProject(status=p["status"], created_by=user.username, row_version=1, import_batch=batch, name=p["name"][:255],
                            fiscal_year=p["fiscalYear"], go_live_date=p["goLive"], owner_name=p["owner"],
                            cost_center_id=p["costCenterId"])
        proj.code = codes.next_code(db, "capex", proj.fiscal_year)
        db.add(proj)
        db.flush()
        _apply_items(db, proj, [{
            "categoryId": r["categoryId"], "description": r["description"], "vendorName": r["vendorName"],
            "quantity": r["quantity"], "amountNet": r["amountNet"], "vatPct": r["vatPct"], "amountGross": r["amountGross"],
            "startDate": r["startDate"].isoformat() if r["startDate"] else None, "coverageYears": r["coverageYears"],
            "renewalPct": r["renewalPct"], "renewalAmount": r["renewalAmount"]} for r in p["rows"]], user, request)
        db.flush()
        if proj.status in capex.GENERATING_STATUSES:
            capex.reconcile(db, proj, cfg, user, request)
        service.audit(db, user, request, "spend.capex.create", code=proj.code, name=proj.name, source="import")
        created.append(proj.code)
    return created


# ---------------------------------------------------------------- Contracts & instalments
def _contract_rows(db: Session, data: bytes, cfg: SpendSettings, user: User, today: dt.date) -> Dict[str, Any]:
    title, h, cols, rows = _sheet(data, "contract")
    refs = _Refs(db)
    get = lambda r, f: (r[cols[f]] if f in cols and cols[f] < len(r) else None)  # noqa: E731
    groups: Dict[Tuple[str, str], Dict[str, Any]] = {}
    n = 0
    for i, r in enumerate(rows[h + 1:], start=h + 2):
        if not any(c not in (None, "") for c in r):
            continue
        n += 1
        if n > MAX_ROWS:
            raise ImportError_(f"Tối đa {MAX_ROWS} dòng mỗi lần nhập.")
        code, name = _text(get(r, "line"), 20).upper(), _text(get(r, "title"), 255)
        g = groups.setdefault((code, norm_text(name)), {"row": i, "line": code, "title": name, "vendorName": "",
                                                       "errors": [], "warnings": [], "payments": []})
        vendor = _text(get(r, "vendor"), 255)
        if vendor and g["vendorName"] and norm_text(vendor) != norm_text(g["vendorName"]):
            g["errors"].append(f"Dòng {i}: nhà cung cấp khác các dòng trước của cùng hợp đồng")
        g["vendorName"] = g["vendorName"] or vendor
        try:
            if not name:
                raise ValueError("Thiếu tên hợp đồng")
            amount = _money(get(r, "amount"), "Số tiền đợt")
            if amount is None:
                raise ValueError("Thiếu số tiền đợt")
            if amount <= 0:
                raise ValueError("Số tiền đợt phải lớn hơn 0")
            paid_at, paid_amount = _date(get(r, "paidAt")), _money(get(r, "paidAmount"), "Số tiền đã trả")
            payment_ref = _text(get(r, "paymentRef"), 64) or None
            if paid_at is None and (paid_amount is not None or payment_ref):
                raise ValueError("Thiếu ngày trả")
            if paid_amount is not None and paid_amount != amount:
                g["warnings"].append(f"Dòng {i}: Đã trả khác số tiền đợt")
            if paid_at and (paid_at >= today or paid_at.year < 2000):   # legacy = before the instalment exists in ICO
                raise ValueError("Ngày trả phải từ năm 2000 đến trước hôm nay")
            seq = len(g["payments"]) + 1
            label = _text(get(r, "seq"), 255)
            g["payments"].append({"seq": seq, "title": (f"Đợt {label}" if label.isdigit() else label) or f"Đợt {seq}", "amount": amount,
                                  "dueDate": _date(get(r, "dueDate")), "paidAt": paid_at, "paidAmount": paid_amount,
                                  "paymentRef": payment_ref, "note": _text(get(r, "note"), 5000) or None})
        except ValueError as exc:
            g["errors"].append(f"Dòng {i}: {exc}")
    opex = {o.code: o for o in db.query(OpexItem).filter(OpexItem.code.in_({g["line"] for g in groups.values()}))}
    capex = {p.code: p for p in db.query(CapexProject).filter(CapexProject.code.in_({g["line"] for g in groups.values()}))}
    have: Dict[Tuple[str, int], Dict[str, str]] = defaultdict(dict)       # (opex|capex, id) -> norm title -> contract code
    o_ids, c_ids = {o.id for o in opex.values()}, {p.id for p in capex.values()}
    if o_ids or c_ids:
        for c in db.query(Contract.opex_id, Contract.capex_project_id, Contract.title, Contract.code).filter(
                Contract.opex_id.in_(o_ids or {0}) | Contract.capex_project_id.in_(c_ids or {0})):
            have[("opex", c.opex_id) if c.opex_id else ("capex", c.capex_project_id)][norm_text(c.title)] = c.code
    out = []
    for g in groups.values():
        o, p = opex.get(g["line"]), capex.get(g["line"])
        line = o or p
        if line is None:
            g["errors"].append(f"Mã “{g['line'][:20]}” không có trong Opex / Capex")
        key = (("opex", o.id) if o else ("capex", p.id)) if line else None
        g.update({"opexId": o.id if o else None, "capexProjectId": p.id if p else None, "year": line.fiscal_year if line else None,
                  "vendorId": None})
        if g["vendorName"]:
            v = refs.vendor(g["vendorName"])
            g["vendorId"] = v.id if v else None
        elif o is not None:
            g["vendorId"] = o.vendor_id
            if o.vendor_id is None:
                g["errors"].append(f"Khoản {o.code} chưa có nhà cung cấp — ghi nhà cung cấp cho hợp đồng")
        if g["errors"]:
            g["action"], g["reason"] = "error", "; ".join(g["errors"])
        elif norm_text(g["title"]) in have.get(key, {}):
            g["action"], g["reason"] = "skip", f"Đã có hợp đồng {have[key][norm_text(g['title'])]} cùng tên"
        else:
            g["action"], g["reason"] = "create", "; ".join(g["warnings"])
        out.append(g)
    return {"sheet": title, "headerRow": h + 1, "columns": {f: CONTRACT_COLUMNS[f][0] for f in cols},
            "headers": {f: _text(rows[h][j], 120) for f, j in cols.items() if j < len(rows[h])}, "contracts": out}


def _contract_commit(db: Session, contracts: List[Dict[str, Any]], user: User, request: Optional[Request]) -> List[str]:
    from . import codes, payments
    created = []
    for g in contracts:
        vendor_id = g["vendorId"] or (service.resolve_vendor(db, {"vendorName": g["vendorName"]}, user, request) if g["vendorName"] else None)
        c = Contract(status="draft", current_version_no=0, opex_id=g["opexId"], capex_project_id=g["capexProjectId"], vendor_id=vendor_id,
                     title=g["title"], note="Nhập từ Excel (dữ liệu cũ).", created_by=user.username)
        c.code = codes.next_code(db, "contract", g["year"])
        db.add(c)
        db.flush()
        service.audit(db, user, request, "spend.contract.create", code=c.code, title=c.title, source="import")
        for p in g["payments"]:
            cp = ContractPayment(contract_id=c.id, seq=p["seq"], title=p["title"], amount=p["amount"], due_date=p["dueDate"],
                                 note=p["note"], status="pending", created_by=user.username)
            db.add(cp)
            db.flush()
            if p["paidAt"]:
                payments.mark_paid_legacy(db, user, request, c, cp, p["paidAt"], p["paidAmount"], p["paymentRef"])
        created.append(c.code)
    return created


# ---------------------------------------------------------------- entry points
def preview(db: Session, kind: str, data: bytes, cfg: SpendSettings, user: User, today: Optional[dt.date] = None) -> Dict[str, Any]:
    today = today or fiscal.today_vn()
    if kind == "opex":
        r = _opex_rows(db, data, cfg, user, today)
        rows = r["rows"]
        r["summary"] = {"total": len(rows), "create": sum(1 for x in rows if x["action"] == "create"),
                        "skip": sum(1 for x in rows if x["action"] == "skip"), "error": sum(1 for x in rows if x["action"] == "error"),
                        "renewedLinks": sum(1 for x in rows if x["action"] == "create" and (x.get("predecessorRow") or x.get("predecessorCode"))),
                        "amountGross": sum(service.gross_of(x["amountNet"], x["vatPct"]) if x.get("amountGross") is None else x["amountGross"]
                                           for x in rows if x["action"] == "create")}
        return r
    if kind == "capex":
        r = _capex_rows(db, data, cfg, user, today)
        ps = r["projects"]
        r["summary"] = {"total": len(ps), "create": sum(1 for p in ps if p["action"] == "create"),
                        "skip": sum(1 for p in ps if p["action"] == "skip"), "error": sum(1 for p in ps if p["action"] == "error"),
                        "items": sum(len(p["rows"]) for p in ps if p["action"] == "create"), "orphans": len(r["orphans"])}
        return r
    if kind == "contract":
        r = _contract_rows(db, data, cfg, user, today)
        cs = r["contracts"]
        paid = [p for c in cs if c["action"] == "create" for p in c["payments"] if p["paidAt"]]
        r["summary"] = {"total": len(cs), "create": sum(1 for c in cs if c["action"] == "create"),
                        "skip": sum(1 for c in cs if c["action"] == "skip"), "error": sum(1 for c in cs if c["action"] == "error"),
                        "payments": sum(len(c["payments"]) for c in cs if c["action"] == "create"), "paid": len(paid),
                        "amountPaid": sum(p["amount"] if p["paidAmount"] is None else p["paidAmount"] for p in paid)}
        return r
    raise ImportError_("Loại nhập phải là opex, capex hoặc contract.")


IMPORT_LOCK_KEYS = {"opex": "IMP-OPX", "capex": "IMP-CPX", "contract": "IMP-CT"}


def _claim_import_lock(db: Session, kind: str) -> None:
    """Serialize commits of the same kind on a lock row in spend_sequences (year 0 is never a
    code year). The UPDATE takes a row lock on PostgreSQL (SQLite locks the whole database), so
    a second concurrent "Ghi" waits here until the first commits, and its duplicate check below
    then sees the rows the first one wrote. First use creates the row; if two first uses race,
    the loser's INSERT hits the primary key and the router returns 409 with nothing written."""
    key = IMPORT_LOCK_KEYS.get(kind)
    if key is None:
        return          # preview() rejects unknown kinds
    res = db.execute(update(SpendSequence).where(SpendSequence.kind == key, SpendSequence.year == 0)
                     .values(last_no=SpendSequence.last_no + 1))
    if res.rowcount == 0:
        db.add(SpendSequence(kind=key, year=0, last_no=1))
        db.flush()


def commit(db: Session, kind: str, data: bytes, cfg: SpendSettings, user: User, request: Optional[Request],
           skip_errors: bool) -> Dict[str, Any]:
    _claim_import_lock(db, kind)      # before the duplicate check, so it runs on committed data
    batch = secrets.token_hex(8) if kind in ("opex", "capex") else None
    pv = preview(db, kind, data, cfg, user)
    if pv["summary"]["error"] and not skip_errors:
        raise HTTPException(400, f"Còn {pv['summary']['error']} dòng lỗi — sửa file hoặc chọn “Chỉ nhập dòng hợp lệ”.")
    if kind == "opex":
        good = [r for r in pv["rows"] if r["action"] == "create"]
        # A row whose predecessor is not imported keeps no link.
        rows_ok = {r["row"] for r in good}
        for r in good:
            if r.get("predecessorRow") not in rows_ok:
                r.pop("predecessorRow", None)
        created = _opex_commit(db, good, cfg, user, request, batch)
    elif kind == "contract":
        created = _contract_commit(db, [c for c in pv["contracts"] if c["action"] == "create"], user, request)
    else:
        created = _capex_commit(db, [p for p in pv["projects"] if p["action"] == "create"], cfg, user, request, batch)
    service.audit(db, user, request, f"spend.import.{kind}", created=len(created), codes=created[:200],
                  skipped=pv["summary"]["skip"], errors=pv["summary"]["error"])
    out = {"created": created, "summary": pv["summary"]}
    if batch:
        out["batch"] = batch
    return out


# ---------------------------------------------------------------- Undo (Opex / Capex only)
UNDO_HOURS = 24
# Opex generated by `capex.reconcile` carry no batch of their own: they hang off the project
# (`capex_project_id`) and `capex.delete_project` removes them only while all are still managed.


def _own_batch(db: Session, model, user: User, now: dt.datetime):
    """Rows the caller may still undo — checked on the database, never on what the client says."""
    return db.query(model).filter(model.import_batch.isnot(None), model.created_by == user.username,
                                  model.created_at >= now - dt.timedelta(hours=UNDO_HOURS))


def recent_batches(db: Session, user: User) -> List[Dict[str, Any]]:
    from ..timeutil import to_iso_utc
    out: List[Dict[str, Any]] = []
    for kind, model in (("opex", OpexItem), ("capex", CapexProject)):
        own = _own_batch(db, model, user, dt.datetime.utcnow())
        for batch, count, at in own.with_entities(model.import_batch, func.count(), func.min(model.created_at)).group_by(model.import_batch):
            codes = [c for (c,) in own.filter(model.import_batch == batch).with_entities(model.code).order_by(model.code).limit(3)]
            out.append({"batch": batch, "kind": kind, "at": at, "count": count, "codes": codes})
    out.sort(key=lambda b: b["at"], reverse=True)
    return [{**b, "at": to_iso_utc(b["at"])} for b in out]


def _renew_statuses(db: Session, now: dt.datetime) -> Dict[str, str]:
    """newCode -> status the predecessor had before `spend.opex.renew` closed it (one read for the whole undo)."""
    out: Dict[str, str] = {}
    for (detail,) in (db.query(AuditLog.detail).filter(AuditLog.action == "spend.opex.renew",
                                                       AuditLog.at >= now - dt.timedelta(hours=UNDO_HOURS)).order_by(AuditLog.at)):
        try:
            d = json.loads(detail)
            out[d["newCode"]] = d["status"][0]
        except (ValueError, KeyError, TypeError, IndexError):
            continue
    return out


def undo(db: Session, batch: str, user: User, request: Optional[Request]) -> Tuple[Dict[str, Any], list]:
    """Delete what an import wrote and nobody touched since; keep the rest with the reason.
    Returns ({deleted, kept}, SpendFile rows) — the caller removes the blobs after commit.
    Not undone: vendors created by the import, and the codes it used (never reused)."""
    for kind in ("opex", "capex"):             # fixed order; a commit only ever holds one of them
        _claim_import_lock(db, kind)
    now = dt.datetime.utcnow()
    deleted: List[str] = []
    kept: List[Dict[str, str]] = []
    files: list = []

    def attempt(code: str, work) -> None:
        sp = db.begin_nested()                 # a refused row must not keep its version bump or half a delete
        try:
            got = work()
            sp.commit()
            deleted.append(code)
            files.extend(got or [])
        except (HTTPException, IntegrityError) as exc:
            sp.rollback()
            kept.append({"code": code, "reason": exc.detail if isinstance(exc, HTTPException)
                         else "Còn dữ liệu liên quan — giữ lại."})

    opex = (_own_batch(db, OpexItem, user, now).filter(OpexItem.import_batch == batch)
            .order_by(OpexItem.start_date.desc(), OpexItem.id.desc()).all())       # successors before predecessors
    in_batch = {o.id for o in opex}
    renew_before = (_renew_statuses(db, now) if any(o.renewed_from_id and o.renewed_from_id not in in_batch for o in opex)
                    else {})                   # the audit read is only needed for a predecessor outside the batch
    orphaned: set = set()                      # same-batch predecessors that lose their successor here
    reminded = {i for (i,) in db.query(SpendReminderLog.opex_id)
                .filter(SpendReminderLog.opex_id.in_([o.id for o in opex] or [0]), SpendReminderLog.status.in_(("sent", "pending", "unknown")))}
    for o in opex:
        code = o.code
        if o.id in reminded:
            kept.append({"code": code, "reason": "Đã gửi nhắc hạn — giữ lại."})
            continue

        def work(o=o):
            service.bump_version(db, o, expected=1, message="Đã có người sửa khoản này — giữ lại.")
            pred = db.get(OpexItem, o.renewed_from_id) if o.renewed_from_id else None
            before = renew_before.get(o.code) if pred is not None and pred.import_batch != batch else None
            if db.query(OpexAttachment.opex_id).filter(OpexAttachment.opex_id == o.id).first():
                raise HTTPException(409, "Đã có file đính kèm — giữ lại.")     # uploaded after the import; checked under the row lock
            service.delete_opex(db, o, user, request, keep_doc_links=True)
            if before in ("planned", "active") and pred.status == "renewed":      # the import closed it, give it back
                service.unmark_renewed(db, pred, before, user, request, newCode=code)
            if pred is not None and pred.import_batch == batch:
                orphaned.add(pred.id)
        attempt(code, work)

    # A term the import closed as "renewed" whose successor is gone (kept predecessor, e.g. it has a document link)
    # goes back to what the import would have given it on its own: planned before its start, otherwise active.
    today = dt.date.today()
    succ = aliased(OpexItem)
    for pred in (db.query(OpexItem).filter(OpexItem.id.in_(orphaned or {0}), OpexItem.status == "renewed",
                                           ~exists().where(succ.renewed_from_id == OpexItem.id))
                 .populate_existing().all()):         # a rolled-back attempt leaves a stale row_version in memory
        service.unmark_renewed(db, pred, "planned" if pred.start_date > today else "active", user, request)

    from . import capex
    projects = (_own_batch(db, CapexProject, user, now).filter(CapexProject.import_batch == batch)
                .order_by(CapexProject.id.desc()).all())
    for p in projects:
        def work(p=p):
            service.bump_version(db, p, expected=1, message="Đã có người sửa dự án này — giữ lại.")
            if (db.query(OpexAttachment.opex_id).join(OpexItem, OpexItem.id == OpexAttachment.opex_id)
                    .filter(OpexItem.capex_project_id == p.id).first()):
                raise HTTPException(409, "Opex của dự án đã có file đính kèm — giữ lại.")
            if db.query(OpexItem.id).filter(OpexItem.capex_project_id == p.id, OpexItem.row_version > 1).first():
                raise HTTPException(409, "Khoản Opex sinh ra đã được sửa — giữ lại.")
            capex.delete_project(db, p, user, request, keep_doc_links=True)
        attempt(p.code, work)
    if deleted or kept:
        service.audit(db, user, request, "spend.import.undo", batch=batch, deleted=deleted[:200], kept=kept[:50],
                      source="import-undo")
    return {"deleted": deleted, "kept": kept}, files


def public_preview(pv: Dict[str, Any], kind: str) -> Dict[str, Any]:
    """JSON-safe view (dates as ISO, Decimals as float) — bounded to what the screen shows."""
    def clean(v):
        if isinstance(v, (dt.date, dt.datetime)):
            return v.isoformat()
        if isinstance(v, Decimal):
            return float(v)
        if isinstance(v, dict):
            return {k: clean(x) for k, x in v.items() if k not in ("projectStatusRaw", "costCenterRaw")}
        if isinstance(v, list):
            return [clean(x) for x in v]
        return v
    return clean(pv)
