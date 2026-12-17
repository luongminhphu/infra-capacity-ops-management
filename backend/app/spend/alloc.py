"""Fiscal-year shares of Opex items (NS-3): the budget of a year counts the service period that falls in it.

- An item with VAT periods: the sum of its periods of that year (a period never crosses a fiscal year, vat.check).
- An item without periods: split by days over the fiscal years it spans (owner decision 17/12/2026), net and gross
  each split with the remainder on the last year, so every share adds up to the item.
- A hand-set fiscal year (differs from the year of the start date): the whole item in that year.
"""
import datetime as dt
from collections import defaultdict
from decimal import Decimal
from typing import Dict, Iterable, List, Sequence, Tuple

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from ..shared.money import split
from . import fiscal
from .models import OpexItem, OpexPeriod

Share = Tuple[int, int]          # (net, gross)


def pinned(start: dt.date, fiscal_year: int, fiscal_start_month: int) -> bool:
    """The fiscal year was set by hand: it is not the year of the start date."""
    return fiscal_year != fiscal.fiscal_year(start, fiscal_start_month)


def shares(start: dt.date, end: dt.date, fiscal_year: int, net: int, gross: int, periods: Sequence[Dict],
           fiscal_start_month: int) -> Dict[int, Share]:
    """{fiscal year: (net, gross)} of one item. `periods` are vat.py / service.period_dict dicts (key `fy` optional)."""
    if periods:
        out: Dict[int, List[int]] = defaultdict(lambda: [0, 0])
        for p in periods:
            fy = p.get("fy") or fiscal.fiscal_year(p["start"], fiscal_start_month)
            out[fy][0] += p["net"]
            out[fy][1] += p["gross"]
        return {fy: (v[0], v[1]) for fy, v in sorted(out.items())}
    if end < start or pinned(start, fiscal_year, fiscal_start_month):
        return {fiscal_year: (net, gross)}
    years, days = [], []
    for fy in range(fiscal.fiscal_year(start, fiscal_start_month), fiscal.fiscal_year(end, fiscal_start_month) + 1):
        ys, ye = fiscal.fiscal_range(fy, fiscal_start_month)
        years.append(fy)
        days.append(Decimal((min(end, ye) - max(start, ys)).days + 1))
    return dict(zip(years, zip(split(net, days), split(gross, days))))


def item_shares(item: OpexItem, periods: Sequence[Dict], fiscal_start_month: int) -> Dict[int, Share]:
    return shares(item.start_date, item.end_date, item.fiscal_year, item.amount_net, item.amount_gross, periods, fiscal_start_month)


def _in_years(years: Iterable[int], fiscal_start_month: int):
    ys = list(years)
    lo, hi = fiscal.fiscal_range(min(ys), fiscal_start_month)[0], fiscal.fiscal_range(max(ys), fiscal_start_month)[1]
    return or_(and_(OpexItem.start_date <= hi, OpexItem.end_date >= lo), OpexItem.fiscal_year.in_(ys))


def year_amounts(db: Session, years: Iterable[int], statuses: Sequence[str], fiscal_start_month: int,
                 query=None) -> List[Tuple[OpexItem, Dict[int, Share]]]:
    """Items of `statuses` with a share in one of `years`, each with ALL its shares (callers keep the years they need;
    execution spreads payments over every year of the item). `query` = an OpexItem query with extra filters."""
    years = list(years)
    if not years:
        return []
    cond = _in_years(years, fiscal_start_month)
    items = (query if query is not None else db.query(OpexItem)).filter(OpexItem.status.in_(statuses), cond).all()
    if not items:
        return []
    from .service import period_dict
    by_item: Dict[int, List[Dict]] = defaultdict(list)
    for r in (db.query(OpexPeriod).join(OpexItem, OpexItem.id == OpexPeriod.opex_id)
              .filter(OpexItem.status.in_(statuses), cond).order_by(OpexPeriod.opex_id, OpexPeriod.seq)):
        by_item[r.opex_id].append(period_dict(r))
    wanted = set(years)
    out = []
    for it in items:
        sh = item_shares(it, by_item.get(it.id, []), fiscal_start_month)
        if wanted & sh.keys():
            out.append((it, sh))
    return out
