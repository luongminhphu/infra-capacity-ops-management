"""Fiscal-year and date arithmetic (pure functions, tested in tests/test_spend_fiscal.py).

A fiscal year is named after the calendar year it STARTS in: with start month 4,
01/04/2026 – 31/03/2027 is fiscal year 2026. Start month 1 = calendar year.
"""
import calendar
import datetime as dt
from typing import Any, Dict, List, Optional, Tuple

from ..timeutil import VN_TZ


def fiscal_year(d: dt.date, start_month: int = 1) -> int:
    if not 1 <= start_month <= 12:
        raise ValueError("start_month must be 1..12")
    return d.year if d.month >= start_month else d.year - 1


def fiscal_range(year: int, start_month: int = 1) -> Tuple[dt.date, dt.date]:
    """First and last day of fiscal year `year`."""
    start = dt.date(year, start_month, 1)
    return start, add_years(start, 1) - dt.timedelta(days=1)


def add_months(d: dt.date, months: int) -> dt.date:
    """Same day `months` later, clamped to the end of a shorter month (31/01 + 1 -> 28/02)."""
    m = d.month - 1 + months
    y, m = d.year + m // 12, m % 12 + 1
    return dt.date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def fiscal_quarter(d: dt.date, start_month: int) -> Dict[str, Any]:
    fy = fiscal_year(d, start_month)
    q = ((d.month - start_month) % 12) // 3 + 1
    return {"key": f"{fy}-Q{q}", "label": f"Q{q}/FY {fy}", "fiscalYear": fy, "quarter": q}


def month_span(lo: dt.date, hi: dt.date) -> List[dt.date]:
    """First day of every month from lo's month to hi's month, no gaps."""
    out, d = [], lo.replace(day=1)
    while d <= hi:
        out.append(d)
        d = add_months(d, 1)
    return out


def period_label(d: dt.date, start_month: int, quarterly: bool) -> Tuple[str, str, str]:
    """(key, label, quarterKey) of the month / fiscal quarter holding `d`; quarterKey is always the quarter's."""
    q = fiscal_quarter(d, start_month)
    if quarterly:
        return q["key"], q["label"], q["key"]
    return f"{d:%Y-%m}", f"T{d.month}/{d.year}", q["key"]


def pct_change(old: int, new: int) -> Optional[float]:
    """Change from old to new in percent (1 decimal); None when there is no base."""
    return round((new - old) * 100.0 / old, 1) if old else None


def vn_pct(v: Optional[float]) -> str:
    return f"{v:+.1f}%".replace(".", ",") if v is not None else "—"


def add_years(d: dt.date, years: int) -> dt.date:
    """Same day N years later; 29/02 lands on 28/02 when the target year is not a leap year."""
    y = d.year + years
    if d.month == 2 and d.day == 29 and not calendar.isleap(y):
        return dt.date(y, 2, 28)
    return d.replace(year=y)


def term_end(start: dt.date, years: int) -> dt.date:
    """Last day of a term of `years` years starting on `start` (inclusive). A term starting on
    29/02 runs until 28/02 when the anniversary year is not a leap year (the anniversary is
    then 01/03): 29/02/2028 + 1 year -> 28/02/2029; 29/02/2028 + 4 years -> 28/02/2032."""
    y = start.year + years
    if start.month == 2 and start.day == 29 and not calendar.isleap(y):
        anniversary = dt.date(y, 3, 1)
    else:
        anniversary = start.replace(year=y)
    return anniversary - dt.timedelta(days=1)


def today_vn(now_utc: dt.datetime = None) -> dt.date:
    """Business "today" is the Vietnam calendar day (the server clock runs in UTC)."""
    now_utc = now_utc or dt.datetime.utcnow()
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=dt.timezone.utc)
    return now_utc.astimezone(VN_TZ).date()
