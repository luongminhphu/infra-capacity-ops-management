"""Standard host configuration for next year's plan (procurement D2): one server configuration of a checked vendor quote is
copied into the year parameters (sockets / cores / RAM / unit price of ONE host). annual.build / planning.forecast read plain params."""
import datetime as dt
import json
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from ..shared.money import exponent
from ..solution import service as quotes
from ..solution.cases import host_profile_of
from ..solution.models import VendorQuote, VendorQuoteConfig, VendorQuoteLine

NOT_HOST_PRICE = ("sw", "subscription")      # license lines are priced apart (license_unit of the plan), not in the host price


class Invalid(ValueError):
    """Vietnamese message for the user (422)."""


def _one_host(db: Session, config_id: int):
    c = db.get(VendorQuoteConfig, config_id)
    q = db.get(VendorQuote, c.quote_id) if c else None
    if not c or not q:
        raise Invalid("Cấu hình không còn trong báo giá.")
    if q.state != "checked":
        raise Invalid("Báo giá chưa được kiểm tra — xác nhận báo giá trước khi dùng làm cấu hình chuẩn.")
    if c.category != "server":
        raise Invalid("Chỉ chọn được cấu hình máy chủ.")
    prof = host_profile_of(json.loads(c.summary or "[]"))
    if not all(prof.values()):
        raise Invalid("Cấu hình thiếu số socket, core hoặc RAM trong báo giá — sửa ở Báo giá hãng rồi chọn lại.")
    lines = db.query(VendorQuoteLine).filter_by(config_id=c.id).all()
    return c, q, prof, lines


def _unit(c: VendorQuoteConfig, lines: List[VendorQuoteLine], cur: str) -> Dict[str, Decimal]:
    """Major units of ONE machine, same arithmetic as service.totals (× _mult) then ÷ qty: host price vs. license lines."""
    host = lic = 0
    for ln in lines:
        amount = (ln.total_minor or 0) * quotes._mult(c)
        if ln.cost_class in NOT_HOST_PRICE:
            lic += amount
        else:
            host += amount
    scale = Decimal(c.qty) * Decimal(10) ** exponent(cur)
    return {"host": Decimal(host) / scale, "license": Decimal(lic) / scale}


def standard_profile(db: Session, config_id: int, fx_rate: Any) -> Dict[str, Any]:
    c, q, prof, lines = _one_host(db, config_id)
    unit = _unit(c, lines, q.currency)
    price, lic = unit["host"], unit["license"]
    rate: Optional[Decimal] = None
    if q.currency == "USD":
        try:
            rate = Decimal(str(fx_rate))
        except (ArithmeticError, ValueError):
            rate = Decimal(0)
        if not rate > 0:
            raise Invalid("Báo giá bằng USD — nhập tỷ giá USD / VND lớn hơn 0.")
        price, lic = price * rate, lic * rate
    vnd = lambda d: int(d.quantize(Decimal(1), ROUND_HALF_UP))  # noqa: E731
    return {**prof, "unitPrice": vnd(price), "licenseExcluded": vnd(lic), "standardConfigId": c.id, "fxRate": float(rate) if rate else None,
            "fxDate": dt.datetime.utcnow().date().isoformat() if rate else None, "configTitle": c.title,
            "quoteCode": q.quote_no or f"#{q.id}", "quoteTitle": q.title, "currency": q.currency}


def apply(params: Dict[str, Any], std: Dict[str, Any]) -> Dict[str, Any]:
    """The year params with the standard host copied in (clean_inputs keeps `standardConfig` on the next form save)."""
    return {**params, "sockets": std["sockets"], "coresPerSocket": std["coresPerSocket"], "ramGB": std["ramGB"], "unitPrice": std["unitPrice"],
            "standardConfig": {"id": std["standardConfigId"], "fxRate": std["fxRate"], "fxDate": std["fxDate"], "title": std["configTitle"],
                               "quoteCode": std["quoteCode"], "unitPrice": std["unitPrice"]}}


def status(db: Session, std: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Is the copied standard still what the source quote says? ok / changed (price or size moved) / missing (deleted, unchecked, edited out)."""
    if not std:
        return {"state": "none"}
    try:
        now = standard_profile(db, std["id"], std.get("fxRate"))
    except Invalid as exc:
        return {"state": "missing", "message": str(exc)}
    return {"state": "ok" if now["unitPrice"] == std.get("unitPrice") else "changed", "unitPriceNow": now["unitPrice"]}


def options(db: Session) -> List[Dict[str, Any]]:
    """Server configurations of checked quotes that can be a standard host (every one has sockets / cores / RAM)."""
    rows = []
    for q in db.query(VendorQuote).filter_by(state="checked").order_by(VendorQuote.id.desc()).all():
        for c, lines in quotes._load(db, q):
            if c.category != "server":
                continue
            prof = host_profile_of(json.loads(c.summary or "[]"))
            if all(prof.values()):
                rows.append({"configId": c.id, "title": c.title, "vendor": q.vendor, "quoteCode": q.quote_no or f"#{q.id}", "quoteTitle": q.title,
                             "currency": q.currency, **prof, "unitPriceQuote": float(_unit(c, lines, q.currency)["host"])})
    return rows
