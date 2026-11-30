"""Vendor quotes (Giải pháp & báo giá S1): store a quote read by bom.parse, let the reviewer fix category / quantities /
cost class, check the arithmetic, and hand one source of numbers to the page, the Excel (excel_bom) and the PDF summary."""
import datetime as dt
import json
import re
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy import case, func
from sqlalchemy.orm import Session

from .. import bom
from ..shared.money import from_minor, to_minor
from .models import CURRENCIES, VendorQuote, VendorQuoteConfig, VendorQuoteLine

VENDOR_BY_LAYOUT = {"dell_configurator": "Dell", "cisco_ccw": "Cisco", "hpe_iris": "HPE", "hpe": "HPE"}
STATE_LABELS = {"read": "Chờ kiểm tra", "checked": "Đã kiểm tra"}


class QuoteError(ValueError):
    """A request the quote cannot take; the message is safe to show."""


class QuoteConflict(QuoteError):
    """The quote changed since the caller read it (row_version)."""


def _vendor_guess(parsed: Dict[str, Any]) -> Optional[str]:
    if parsed.get("layout") in VENDOR_BY_LAYOUT:
        return VENDOR_BY_LAYOUT[parsed["layout"]]
    text = " ".join(c["title"] for c in parsed.get("configs") or [])
    for name, rx in (("Dell", r"poweredge|powerstore|powervault|\bdell\b"), ("Cisco", r"catalyst|nexus|\bmds\b|\bucs\b|cisco"),
                     ("Fortinet", r"fortigate"), ("Lenovo", r"thinksystem"), ("Huawei", r"huawei|oceanstor")):
        if re.search(rx, text, re.IGNORECASE):
            return name
    return None


def create(db: Session, parsed: Dict[str, Any], *, file_name: str, user: str) -> VendorQuote:
    """A quote as read by bom.parse (dict) → stored rows. Commit is the caller's."""
    cur = parsed.get("currency") if parsed.get("currency") in CURRENCIES else "USD"
    stem = re.sub(r"\.xlsx$", "", file_name or "", flags=re.IGNORECASE)
    q = VendorQuote(title=(parsed.get("projectName") or stem or "Báo giá hãng")[:200], vendor=_vendor_guess(parsed), currency=cur,
                    layout=str(parsed.get("layout") or "")[:30] or None, file_name=(file_name or "")[:200] or None,
                    sheet=str(parsed.get("sheet") or "")[:60] or None, warnings=json.dumps(parsed.get("warnings") or [], ensure_ascii=False),
                    stated_total_minor=to_minor(parsed.get("statedTotal"), cur),
                    created_by=user, updated_by=user)
    db.add(q)
    db.flush()
    for k, c in enumerate(parsed.get("configs") or []):
        cfg = VendorQuoteConfig(quote_id=q.id, seq=k, title=str(c["title"])[:200] or "Cấu hình", category=c["category"],
                                qty=max(1, int(c.get("qty") or 1)), qty_mode=c["qtyMode"], price_basis=c["priceBasis"],
                                summary=json.dumps(c.get("summary") or [], ensure_ascii=False))
        db.add(cfg)
        db.flush()
        db.add_all(VendorQuoteLine(config_id=cfg.id, seq=n, pn=(it.get("pn") or "")[:80] or None, description=str(it.get("desc") or "")[:1000],
                                   module=(it.get("module") or "")[:120] or None, unit=(it.get("unit") or "")[:20] or None,
                                   qty=_dec(it.get("qty")), list_minor=to_minor(it.get("listPrice"), cur),
                                   price_minor=to_minor(it.get("price"), cur), total_minor=to_minor(it.get("total"), cur),
                                   cost_class=it.get("costClass") or "hw", term_months=it.get("termMonths"),
                                   is_model=bool(it.get("isModel")), empty=bool(it.get("empty")))
                   for n, it in enumerate(c.get("items") or []))
    return q


def _dec(v: Any) -> Optional[Decimal]:
    return None if v is None else Decimal(str(v))


def _num(d: Optional[Decimal]) -> Optional[float]:
    return None if d is None else (int(d) if d == int(d) else float(d))


def _load(db: Session, q: VendorQuote) -> List[tuple]:
    """[(config, [lines])] in order — two queries, whatever the size."""
    cfgs = db.query(VendorQuoteConfig).filter_by(quote_id=q.id).order_by(VendorQuoteConfig.seq).all()
    lines: Dict[int, List[VendorQuoteLine]] = {c.id: [] for c in cfgs}
    for ln in (db.query(VendorQuoteLine).filter(VendorQuoteLine.config_id.in_(list(lines))).order_by(VendorQuoteLine.seq).all() if cfgs else []):
        lines[ln.config_id].append(ln)
    return [(c, lines[c.id]) for c in cfgs]


def _mult(c: VendorQuoteConfig) -> int:
    """Line amounts of a per-unit configuration (Dell configurator) are for ONE unit."""
    return c.qty if c.price_basis == "per_unit" else 1


def findings(q: VendorQuote, cfgs: List[tuple], total_minor: int) -> List[Dict[str, Any]]:
    """What the reviewer should look at before confirming: the reader's warnings, the lines against the vendor's own total,
    lines without a price, SL × đơn giá ≠ thành tiền."""
    out = [{"code": "READ", "label": "Lưu ý khi đọc", "message": w} for w in json.loads(q.warnings or "[]")]
    slack = 1000 if q.currency == "VND" else 1                       # minor units: 1.000 đ / 1 cent, as quotes.check()
    if q.stated_total_minor is not None and abs(q.stated_total_minor - total_minor) > slack:
        out.append({"code": "TOTAL", "label": "Lệch tổng hãng ghi",
                    "message": f"Cộng các dòng {_fmt(total_minor, q.currency)} ≠ tổng hãng ghi {_fmt(q.stated_total_minor, q.currency)} "
                               f"(lệch {_fmt(abs(q.stated_total_minor - total_minor), q.currency)})."})
    for c, lines in cfgs:
        missing = [ln for ln in lines if ln.total_minor is None and ln.price_minor is None and not ln.empty]
        if missing:
            out.append({"code": "PRICE", "label": "Thiếu giá", "configId": c.id,
                        "message": f"{c.title}: {len(missing)} dòng không có giá ({', '.join((ln.pn or ln.description)[:40] for ln in missing[:3])}"
                                   f"{'…' if len(missing) > 3 else ''})."})
        for ln in lines:
            if ln.qty is not None and ln.price_minor is not None and ln.total_minor is not None:
                gap = abs(ln.qty * ln.price_minor - ln.total_minor)
                if gap > slack:
                    out.append({"code": "LINE", "label": "Sai SL × đơn giá", "configId": c.id, "lineId": ln.id,
                                "message": f"{ln.pn or ln.description[:60]}: {_num(ln.qty)} × {_fmt(ln.price_minor, q.currency)} ≠ "
                                           f"{_fmt(ln.total_minor, q.currency)}."})
    return out


def _fmt(minor: int, cur: str) -> str:
    return bom.money_text(Decimal(str(from_minor(minor, cur))))


def totals(cfgs: List[tuple]) -> Dict[str, int]:
    """Minor units: whole quote and per cost class (TCO input), per-unit configurations × units."""
    by: Dict[str, int] = {k: 0 for k, _ in bom.COST_CLASSES}
    for c, lines in cfgs:
        for ln in lines:
            by[ln.cost_class] += (ln.total_minor or 0) * _mult(c)
    return {"total": sum(by.values()), **by}


def out(db: Session, q: VendorQuote) -> Dict[str, Any]:
    cfgs = _load(db, q)
    cur = q.currency
    t = totals(cfgs)
    return {"id": q.id, "title": q.title, "vendor": q.vendor, "distributor": q.distributor, "quoteNo": q.quote_no,
           "quoteDate": q.quote_date.isoformat() if q.quote_date else None, "validUntil": q.valid_until.isoformat() if q.valid_until else None,
           "currency": cur, "layout": q.layout, "layoutLabel": bom.LAYOUT_LABELS.get(q.layout or "", q.layout), "fileName": q.file_name,
           "note": q.note, "state": q.state, "stateLabel": STATE_LABELS[q.state], "checkedBy": q.checked_by,
           "checkedAt": q.checked_at.isoformat() + "Z" if q.checked_at else None, "rowVersion": q.row_version,
           "createdBy": q.created_by, "updatedAt": q.updated_at.isoformat() + "Z",
           "total": from_minor(t["total"], cur), "byClass": [{"key": k, "label": lbl, "amount": from_minor(t[k], cur)}
                                                              for k, lbl in bom.COST_CLASSES if t[k]],
           "statedTotal": from_minor(q.stated_total_minor, cur),
           "findings": findings(q, cfgs, t["total"]), "configs": [_config_out(c, lines, cur) for c, lines in cfgs],
           "categories": [{"key": k, "label": lbl} for k, lbl in bom.CATEGORIES],               # the review selects
           "costClasses": [{"key": k, "label": lbl} for k, lbl in bom.COST_CLASSES]}


def _config_out(c: VendorQuoteConfig, lines: List[VendorQuoteLine], cur: str) -> Dict[str, Any]:
    """Same shape as bom.config_out, so excel_bom and the BOM page code read it unchanged."""
    m = lambda v: from_minor(v, cur)  # noqa: E731
    return {"id": c.id, "title": c.title, "category": c.category, "qty": c.qty, "qtyMode": c.qty_mode, "priceBasis": c.price_basis,
            "summary": json.loads(c.summary or "[]"), "total": m(sum(ln.total_minor or 0 for ln in lines) * _mult(c)),
            "items": [{"id": ln.id, "pn": ln.pn or "", "desc": ln.description, "module": ln.module or "", "unit": ln.unit or "",
                       "qty": _num(ln.qty), "listPrice": m(ln.list_minor), "price": m(ln.price_minor),
                       "total": m(ln.total_minor), "discountPct": bom.discount_pct(_dec(m(ln.list_minor)), _dec(m(ln.price_minor))),
                       "costClass": ln.cost_class, "termMonths": ln.term_months, "isModel": ln.is_model, "empty": ln.empty} for ln in lines]}


def listing(db: Session) -> List[Dict[str, Any]]:
    """Every quote with its total (one grouped query) — newest first."""
    amount = func.coalesce(func.sum(VendorQuoteLine.total_minor * case((VendorQuoteConfig.price_basis == "per_unit", VendorQuoteConfig.qty),
                                                                       else_=1)), 0)
    sums = dict(db.query(VendorQuoteConfig.quote_id, amount).join(VendorQuoteLine, VendorQuoteLine.config_id == VendorQuoteConfig.id)
                .group_by(VendorQuoteConfig.quote_id).all())
    ncfg = dict(db.query(VendorQuoteConfig.quote_id, func.count(VendorQuoteConfig.id)).group_by(VendorQuoteConfig.quote_id).all())
    return [{"id": q.id, "title": q.title, "vendor": q.vendor, "distributor": q.distributor, "quoteNo": q.quote_no,
             "quoteDate": q.quote_date.isoformat() if q.quote_date else None, "validUntil": q.valid_until.isoformat() if q.valid_until else None,
             "currency": q.currency, "state": q.state, "stateLabel": STATE_LABELS[q.state], "configs": ncfg.get(q.id, 0),
             "total": from_minor(int(sums.get(q.id) or 0), q.currency), "createdBy": q.created_by, "updatedAt": q.updated_at.isoformat() + "Z"}
            for q in db.query(VendorQuote).order_by(VendorQuote.updated_at.desc(), VendorQuote.id.desc()).all()]


HEADER = {"title": 200, "vendor": 60, "distributor": 120, "quoteNo": 64, "note": 1000}
COLUMN = {"quoteNo": "quote_no"}


def _date(v: Any, label: str) -> Optional[dt.date]:
    if v in (None, ""):
        return None
    try:
        return dt.date.fromisoformat(str(v)[:10])
    except ValueError:
        raise QuoteError(f"{label} không đúng định dạng ngày.") from None


def update(db: Session, q: VendorQuote, data: Dict[str, Any], user: str) -> None:
    """Header fields, configuration title / category / quantity / quantity mode, line cost class / term. Any change puts the
    quote back to "Chờ kiểm tra". Summaries are recomputed from the stored lines when the category or quantities change."""
    if data.get("rowVersion") != q.row_version:
        raise QuoteConflict("Báo giá vừa được người khác sửa — tải lại rồi sửa tiếp.")
    for key, n in HEADER.items():
        if key in data:
            v = str(data[key] or "").strip()[:n]
            if key == "title" and not v:
                raise QuoteError("Cần tên báo giá.")
            setattr(q, COLUMN.get(key, key), v or None)
    if "quoteDate" in data:
        q.quote_date = _date(data["quoteDate"], "Ngày báo giá")
    if "validUntil" in data:
        q.valid_until = _date(data["validUntil"], "Hiệu lực đến")
    if "currency" in data:
        if data["currency"] not in CURRENCIES:
            raise QuoteError("Tiền tệ chỉ nhận USD hoặc VND.")
        if data["currency"] != q.currency:
            raise QuoteError("Không đổi được tiền tệ của báo giá đã đọc — tải lại file nếu file ghi sai.")
    cfgs = _load(db, q)
    by_id = {c.id: (c, lines) for c, lines in cfgs}
    for e in data.get("configs") or []:
        if not isinstance(e, dict) or e.get("id") not in by_id:
            continue
        c, lines = by_id[e["id"]]
        before = (c.category, c.qty, c.qty_mode)
        if "title" in e:
            c.title = str(e["title"] or "").strip()[:200] or c.title
        if e.get("category") in bom.CATEGORY_LABELS:
            c.category = e["category"]
        if "qty" in e:
            try:
                c.qty = max(1, min(100000, int(e["qty"])))
            except (TypeError, ValueError):
                raise QuoteError("Số lượng cấu hình phải là số nguyên.") from None
        if e.get("qtyMode") in ("per_unit", "total"):
            c.qty_mode = e["qtyMode"]
        lmap = {ln.id: ln for ln in lines}
        for le in e.get("items") or []:
            ln = lmap.get(le.get("id")) if isinstance(le, dict) else None
            if ln is None:
                continue
            if le.get("costClass") in bom.COST_CLASS_LABELS:
                ln.cost_class = le["costClass"]
            if "termMonths" in le:
                t = le["termMonths"]
                if t in (None, ""):
                    ln.term_months = None
                elif isinstance(t, int) and not isinstance(t, bool) and 1 <= t <= 120:
                    ln.term_months = t
                else:
                    raise QuoteError("Số tháng hỗ trợ / license từ 1 đến 120.")
        if (c.category, c.qty, c.qty_mode) != before:
            c.summary = json.dumps(bom.resummarise(_config_out(c, lines, q.currency)), ensure_ascii=False)
    q.state, q.checked_by, q.checked_at = "read", None, None
    q.row_version += 1
    q.updated_by, q.updated_at = user, dt.datetime.utcnow()


def confirm(q: VendorQuote, row_version: Any, user: str) -> None:
    if row_version != q.row_version:
        raise QuoteConflict("Báo giá vừa được người khác sửa — tải lại rồi xác nhận.")
    q.state, q.checked_by, q.checked_at = "checked", user, dt.datetime.utcnow()
    q.row_version += 1


def excel_input(o: Dict[str, Any], user: str) -> Dict[str, Any]:
    """out() → excel_bom.build_bom_xlsx data: the standard BOM Excel with the quote header."""
    d = lambda iso: dt.date.fromisoformat(iso).strftime("%d/%m/%Y") if iso else None  # noqa: E731
    return {"project": {"name": o["title"], "preparedBy": user, "currency": o["currency"], "note": o.get("note") or "", "hideEmpty": True},
            "quote": {"vendor": o["vendor"], "distributor": o["distributor"], "quoteNo": o["quoteNo"],
                      "quoteDate": d(o["quoteDate"]), "validUntil": d(o["validUntil"])},
            "configs": o["configs"]}


def seed_demo(db: Session) -> None:
    """DEMO: one checked quote with a 4 × PowerEdge server configuration (2 × 16 core, 512 GB) in USD, only while no quote exists."""
    if db.query(VendorQuote.id).first():
        return
    item = lambda pn, desc, price, cls="hw", **kw: {"pn": pn, "desc": desc, "qty": 1, "price": price, "total": price, "costClass": cls, **kw}  # noqa: E731
    parsed = {"projectName": "DEMO Dell PowerEdge R770 mở rộng", "layout": "dell_configurator", "currency": "USD",
              "configs": [{"title": "PowerEdge R770 (2 × 16C, 512 GB)", "category": "server", "qty": 4, "qtyMode": "per_unit", "priceBasis": "per_unit",
                           "summary": [["Model", "PowerEdge R770"], ["Số lượng", "4"], ["CPU", "2 × Intel Xeon Gold 6526Y 2.8G, 16C/32T"],
                                       ["RAM", "512 GB (16 × 32GB RDIMM)"]],
                           "items": [item("R770-BASE", "PowerEdge R770 chassis", 6500, isModel=True),
                                     item("CPU-6526Y", "2 × Intel Xeon Gold 6526Y 2.8G, 16C/32T", 5200),
                                     item("MEM-32G", "16 × 32GB RDIMM", 3600),
                                     item("PS-5Y", "ProSupport Plus 5 năm", 1700, "support", termMonths=60),
                                     item("VMW-VVF", "VMware vSphere Foundation subscription", 900, "subscription", termMonths=36)]}]}
    q = create(db, parsed, file_name="demo-dell-r770.xlsx", user="demo")
    q.state, q.checked_by, q.checked_at, q.quote_no = "checked", "demo", dt.datetime.utcnow(), "DEMO-R770"
