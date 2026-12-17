"""VAT periods of an Opex item (NS-2, pure functions, tested in tests/test_spend_vat.py).

A period is a dict {start, end (dt.date, inclusive), net (int VND), vat_pct (Decimal), vat (int), gross (int)}.
An item's periods cover its [start, end] without gap or overlap, and no period crosses a fiscal-year boundary,
so the budget of a year is the sum of the periods of that year (NS-3). Amounts printed by the vendor win over
`suggest`: it is only the starting point of the form.
"""
import datetime as dt
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..shared.money import mul_minor
from . import fiscal

MAX_PERIODS = 24
DAY = dt.timedelta(days=1)


def vat_of(net: int, vat_pct: Decimal) -> int:
    """VAT amount rounded half-up to the dong (the module's rounding, as `service.gross_of`)."""
    return mul_minor(net, vat_pct, 100)


def rate_on(calendar: Sequence[Tuple[dt.date, Decimal]], d: dt.date, default: Decimal) -> Decimal:
    """Rate in force on `d`: the last calendar entry starting on or before `d`; `default` before the first one."""
    rate = Decimal(default)
    for since, pct in sorted(calendar):
        if since > d:
            break
        rate = Decimal(pct)
    return rate


def suggest(start: dt.date, end: dt.date, net: int, fiscal_start_month: int,
            calendar: Sequence[Tuple[dt.date, Decimal]], default: Decimal) -> List[Dict]:
    """Periods of [start, end] cut at fiscal-year starts and at rate changes, `net` shared by days
    (the remainder of the integer division goes to the last period so the sum is exact)."""
    if end < start:
        raise ValueError("Ngày kết thúc trước ngày bắt đầu.")
    cuts = {fiscal.fiscal_range(y, fiscal_start_month)[0] for y in range(start.year, end.year + 2)}
    cuts |= {since for since, _ in calendar}
    bounds = sorted(c for c in cuts if start < c <= end)
    if len(bounds) >= MAX_PERIODS:
        raise ValueError(f"Quá {MAX_PERIODS} kỳ VAT — rút ngắn thời hạn hoặc bớt mốc thuế suất.")
    spans, lo = [], start
    for c in bounds + [end + DAY]:
        spans.append((lo, c - DAY))
        lo = c
    total_days = (end - start).days + 1
    out, given = [], 0
    for i, (lo, hi) in enumerate(spans):
        days = (hi - lo).days + 1
        part = net - given if i == len(spans) - 1 else mul_minor(net, days, total_days)
        given += part
        pct = rate_on(calendar, lo, default)
        vat = vat_of(part, pct)
        out.append({"start": lo, "end": hi, "net": part, "vat_pct": pct, "vat": vat, "gross": part + vat})
    return out


def check(periods: Sequence[Dict], start: dt.date, end: dt.date, fiscal_start_month: int) -> Optional[str]:
    """Problem of `periods` against the item's dates, in Vietnamese; None when they are valid."""
    if not periods:
        return None
    if len(periods) > MAX_PERIODS:
        return f"Tối đa {MAX_PERIODS} kỳ cho một khoản."
    ps = sorted(periods, key=lambda p: p["start"])
    if ps[0]["start"] != start or ps[-1]["end"] != end:
        return "Các kỳ phải bắt đầu đúng ngày bắt đầu và kết thúc đúng ngày kết thúc của khoản."
    for i, p in enumerate(ps, 1):
        if p["end"] < p["start"]:
            return f"Kỳ {i}: ngày kết thúc trước ngày bắt đầu."
        if fiscal.fiscal_year(p["start"], fiscal_start_month) != fiscal.fiscal_year(p["end"], fiscal_start_month):
            return f"Kỳ {i} vắt qua hai năm tài chính — tách tại ranh giới năm."
        if not Decimal(0) <= Decimal(p["vat_pct"]) <= Decimal(100):
            return f"Kỳ {i}: thuế suất phải từ 0 đến 100%."
        if p["net"] < 0 or not 0 <= p["vat"] <= p["net"]:
            return f"Kỳ {i}: tiền VAT phải từ 0 đến số tiền trước VAT."
        if i > 1 and p["start"] != ps[i - 2]["end"] + DAY:
            return f"Kỳ {i} không nối liền kỳ trước (hở hoặc chồng ngày)."
    return None


def avg_pct(net: int, gross: int, default: Any) -> Decimal:
    """Average VAT % (2 decimals) of net -> gross, display only; zero net: `default`."""
    return (Decimal(gross - net) * 100 / net).quantize(Decimal("0.01"), ROUND_HALF_UP) if net else Decimal(default)


def totals(periods: Sequence[Dict]) -> Tuple[int, int, Decimal]:
    """(net, gross, average VAT %) of the periods; the average (2 decimals) is display only,
    never used to recompute money. Zero net: the first period's rate."""
    net = sum(p["net"] for p in periods)
    vat = sum(p["vat"] for p in periods)
    return net, net + vat, avg_pct(net, net + vat, periods[0]["vat_pct"])
