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
FX_MIN, FX_MAX = 1000, 100000                # USD / VND sanity range
PROFILE_KEYS = ("sockets", "coresPerSocket", "ramGB", "unitPrice")
LIMITS = {"sockets": (1, 8), "coresPerSocket": (1, 256), "ramGB": (16, 65536), "unitPrice": (0, 10 ** 13)}   # = annual.clean_inputs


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


def _per_machine(c: VendorQuoteConfig, ln: VendorQuoteLine, cur: str) -> Decimal:
    """Major units of ONE machine for a line: same arithmetic as service.totals (× _mult) then ÷ qty."""
    return Decimal((ln.total_minor or 0) * quotes._mult(c)) / (Decimal(c.qty) * Decimal(10) ** exponent(cur))


def _unit(c: VendorQuoteConfig, lines: List[VendorQuoteLine], cur: str) -> Dict[str, Decimal]:
    """Host price vs. license lines of ONE machine, quote currency."""
    out = {"host": Decimal(0), "license": Decimal(0)}
    for ln in lines:
        out["license" if ln.cost_class in NOT_HOST_PRICE else "host"] += _per_machine(c, ln, cur)
    return out


def standard_profile(db: Session, config_id: int, fx_rate: Any) -> Dict[str, Any]:
    c, q, prof, lines = _one_host(db, config_id)
    unit = _unit(c, lines, q.currency)
    price, lic = unit["host"], unit["license"]
    rate: Optional[Decimal] = None
    if q.currency == "USD":
        try:
            rate = Decimal(str(fx_rate))
            ok = FX_MIN <= rate <= FX_MAX          # NaN raises InvalidOperation (an ArithmeticError), inf fails the range
        except (ArithmeticError, ValueError):
            ok = False
        if not ok:
            raise Invalid(f"Báo giá bằng USD — nhập tỷ giá USD / VND từ {FX_MIN:,} đến {FX_MAX:,}.".replace(",", "."))
        price, lic = price * rate, lic * rate
    vnd = lambda d: int(d.quantize(Decimal(1), ROUND_HALF_UP))  # noqa: E731
    out = {**prof, "unitPrice": vnd(price), "licenseExcluded": vnd(lic), "standardConfigId": c.id, "fxRate": float(rate) if rate else None,
           "fxDate": dt.datetime.utcnow().date().isoformat() if rate else None, "configTitle": c.title,
           "quoteCode": q.quote_no or f"#{q.id}", "quoteTitle": q.title, "currency": q.currency}
    for k, (lo, hi) in LIMITS.items():
        if not lo <= out[k] <= hi:
            raise Invalid("Cấu hình vượt giới hạn của tham số kế hoạch (socket 1–8, core 1–256, RAM 16–65.536 GB, đơn giá ≤ 10^13).")
    return out


def bom(db: Session, std: Dict[str, Any], hosts: int) -> Optional[Dict[str, Any]]:
    """Lines of the standard configuration × hosts, in VND (the single place that splits host / license price and rounds, so
    hostTotalVnd == unitPrice × hosts). None when the configuration is gone."""
    c = db.get(VendorQuoteConfig, std["id"])
    q = db.get(VendorQuote, c.quote_id) if c else None
    if not c or not q:
        return None
    rate = Decimal(str(std["fxRate"])) if q.currency == "USD" and std.get("fxRate") else Decimal(1)
    vnd = lambda d: int(d.quantize(Decimal(1), ROUND_HALF_UP))  # noqa: E731
    rows, host, lic = [], Decimal(0), Decimal(0)
    for ln in db.query(VendorQuoteLine).filter_by(config_id=c.id).order_by(VendorQuoteLine.seq):
        per = _per_machine(c, ln, q.currency)
        in_host = ln.cost_class not in NOT_HOST_PRICE
        host, lic = (host + per, lic) if in_host else (host, lic + per)
        rows.append({"pn": ln.pn or "", "desc": ln.description, "costClass": ln.cost_class, "inHostPrice": in_host,
                     "qty": float(ln.qty) if ln.qty is not None else None, "perHost": float(per), "total": float(per * hosts),
                     "perHostVnd": vnd(per * rate), "totalVnd": vnd(per * rate * hosts)})
    per_host_vnd = vnd(host * rate)
    return {"configId": c.id, "title": c.title, "quoteCode": q.quote_no or f"#{q.id}", "currency": q.currency,
            "fxRate": float(rate) if q.currency == "USD" else None, "fxDate": std.get("fxDate"), "hosts": hosts, "lines": rows,
            "hostPerUnit": float(host), "licensePerUnit": float(lic), "hostPerUnitVnd": per_host_vnd,
            "hostTotalVnd": per_host_vnd * hosts, "licenseTotalVnd": vnd(lic * rate) * hosts}


def apply(params: Dict[str, Any], std: Dict[str, Any]) -> Dict[str, Any]:
    """The year params with the standard host copied in (clean_inputs keeps `standardConfig` on the next form save)."""
    return {**params, **{k: std[k] for k in PROFILE_KEYS},
            "standardConfig": {"id": std["standardConfigId"], "fxRate": std["fxRate"], "fxDate": std["fxDate"], "title": std["configTitle"],
                               "quoteCode": std["quoteCode"], **{k: std[k] for k in PROFILE_KEYS}}}


def status(db: Session, std: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Is the copied standard still what the source quote says? ok / changed (price or size moved) / missing (deleted, unchecked, edited out)."""
    if not std:
        return {"state": "none"}
    try:
        now = standard_profile(db, std["id"], std.get("fxRate"))
    except Invalid as exc:
        return {"state": "missing", "message": str(exc)}
    same = all(now[k] == std.get(k) for k in PROFILE_KEYS)
    return {"state": "ok" if same else "changed", "unitPriceNow": now["unitPrice"]}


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
