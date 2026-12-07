"""Unit prices from verified Chi phí quotations: VND conversion + statistics shared by the price-history endpoint,
and `price_for` (exact model match, same unit, recent) used by the procurement dossier.

A1 (checked in `quotes.py` header mapping): `QuotationLine.unit_price` is the printed "Đơn giá" column, which the parser keeps apart
from the VAT column ("Đơn giá trước thuế GTGT" is never read as VAT) — treated as BEFORE VAT. Quote-level discounts are summary
rows (`discount`), not in the line, so `price_for` prices are before any quotation-level discount."""
import datetime as dt
import re
import statistics
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from ..shared.text import norm_text
from . import quotes as qm
from .models import Quotation, QuotationLine, QuoteRequest, SpendVendor
from .service import vendor_label


def fx(q: Quotation) -> Decimal:
    return Decimal(1) if (q.currency or "VND") == "VND" else Decimal(q.fx_rate or 0)


def quote_total_vnd(q: Quotation) -> Optional[int]:
    """Total the vendor printed (after VAT), in VND."""
    if q.stated_total is None:
        return None
    return qm.to_int(Decimal(q.stated_total) * fx(q)) if q.currency != "VND" else q.stated_total


def line_total(l: QuotationLine) -> Optional[Decimal]:
    """Thành tiền × số bộ, in the quotation currency."""
    d = lambda v: None if v is None else Decimal(v)  # noqa: E731
    return qm.line_total(qm.Line(l.line_type, l.description, qty=d(l.qty), unit_price=d(l.unit_price),
                                 amount=d(l.amount), sets=d(l.sets)))


def subtotal_vnd(q: Quotation, lines: List[QuotationLine]) -> Optional[int]:
    """Quotation subtotal before VAT in VND (Σ item lines × fx); None without item lines. The one figure the quote page and projects show."""
    items = [l for l in lines if l.line_type == "item"]
    if not items:
        return None
    return qm.to_int(sum((line_total(l) or Decimal(0) for l in items), Decimal(0)) * fx(q))


def line_vnd(l: QuotationLine, q: Quotation) -> Dict[str, Optional[int]]:
    rate, amount = fx(q), line_total(l)
    return {"unitPriceVnd": qm.to_int(Decimal(l.unit_price) * rate) if l.unit_price is not None else None,
            "amountVnd": qm.to_int(Decimal(amount) * rate) if amount is not None else None}


def quote_date(q: Quotation) -> Optional[dt.date]:
    return q.quote_date or (q.verified_at.date() if q.verified_at else None)


def half_up(v: Any) -> int:
    return int(Decimal(v).quantize(Decimal(1), ROUND_HALF_UP))


def year_stats(points: List[tuple]) -> List[Dict[str, Any]]:
    """[(model, year, vnd)] -> per model, per year count / min / median / max."""
    by: Dict[str, Dict[int, List[int]]] = {}
    for model, year, price in points:
        by.setdefault((model or "").strip().upper() or "—", {}).setdefault(year, []).append(price)
    return [{"model": m, "years": [{"year": y, "count": len(v), "min": min(v), "median": half_up(statistics.median(v)), "max": max(v)}
                                   for y, v in sorted(ys.items())]} for m, ys in sorted(by.items())]


def _key(s: Optional[str]) -> str:
    return norm_text(s or "").replace(" ", "")


def price_for(db: Session, model: str, unit: Optional[str] = None, months: int = 18,
              today: Optional[dt.date] = None) -> Optional[Dict[str, Any]]:
    """Latest / median VND unit price of exactly this model (case, spaces and punctuation ignored) over verified quotations
    dated within `months`. `reference` = fewer than 2 data points or mixed units. None when nothing matches.
    Order is deterministic: newest date, then the quotation its package selected, then lowest price, then line id."""
    key = _key(model)
    if not key:
        return None
    today = today or dt.date.today()
    cutoff = today - dt.timedelta(days=round(months * 30.4375))
    # Narrow in SQL on the first alphanumeric run (loose), then compare the normalised key exactly in Python.
    m = re.search(r"[A-Za-z0-9]+", model or "")
    if not m:
        return None
    head = m.group(0)
    rows = (db.query(QuotationLine, Quotation).join(Quotation, Quotation.id == QuotationLine.quotation_id)
            .filter(Quotation.state == "verified", QuotationLine.line_type == "item", QuotationLine.model.ilike(f"%{head}%"))
            .all())
    vendors = {v.id: v for v in db.query(SpendVendor).filter(SpendVendor.id.in_({q.vendor_id for _, q in rows} or {0}))}
    reqs = {r.id: r for r in db.query(QuoteRequest).filter(QuoteRequest.id.in_({q.request_id for _, q in rows} or {0}))}
    pts = []
    for l, q in rows:
        when = quote_date(q)
        price = line_vnd(l, q)["unitPriceVnd"]
        if (_key(l.model) != key or (unit and _key(l.unit) != _key(unit)) or not when or when < cutoff or when > today
                or not price or price <= 0):
            continue
        req = reqs.get(q.request_id)
        pts.append({"vendor": vendor_label(vendors.get(q.vendor_id)), "date": when.isoformat(), "unitPriceVnd": price,
                    "quoteCode": req.code if req else None, "_chosen": bool(req and req.selected_quotation_id == q.id),
                    "_unit": _key(l.unit), "_id": l.id})
    if not pts:
        return None
    pts.sort(key=lambda p: (p["date"], p["_chosen"], -p["unitPriceVnd"], -p["_id"]), reverse=True)
    units = {p["_unit"] for p in pts}
    for p in pts:
        for k in ("_chosen", "_unit", "_id"):
            del p[k]
    return {"latestVnd": pts[0]["unitPriceVnd"], "medianVnd": half_up(statistics.median(p["unitPriceVnd"] for p in pts)),
            "n": len(pts), "reference": len(pts) < 2 or len(units) > 1, "sources": pts}
