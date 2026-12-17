"""NS-3: fiscal-year shares of Opex items (spend/alloc.py)."""
import datetime as dt
from decimal import Decimal

from app.spend import alloc, vat

D = dt.date


def test_periods_give_the_vendor_figures_per_year():
    ps = [{"start": D(2026, 9, 3), "end": D(2026, 12, 31), "net": 422_989_000, "vat_pct": Decimal(8), "vat": 33_839_120, "gross": 456_828_120},
          {"start": D(2027, 1, 1), "end": D(2027, 9, 2), "net": 852_971_000, "vat_pct": Decimal(10), "vat": 85_297_100, "gross": 938_268_100}]
    got = alloc.shares(D(2026, 9, 3), D(2027, 9, 2), 2026, 1_275_960_000, 1_395_096_220, ps, 1)
    assert got == {2026: (422_989_000, 456_828_120), 2027: (852_971_000, 938_268_100)}


def test_no_periods_split_by_days_and_add_up():
    # 01/07/2026–30/06/2027: 184 days in 2026, 181 in 2027
    got = alloc.shares(D(2026, 7, 1), D(2027, 6, 30), 2026, 100_000_000, 110_000_000, [], 1)
    assert got == {2026: (50_410_959, 55_452_055), 2027: (49_589_041, 54_547_945)}
    assert sum(n for n, _ in got.values()) == 100_000_000 and sum(g for _, g in got.values()) == 110_000_000


def test_day_split_differs_from_split_periods_on_purpose():
    # Splitting gross by days is not the same as splitting net and taxing each period (Tách): both add up to the item.
    by_days = alloc.shares(D(2026, 9, 3), D(2027, 9, 2), 2026, 1_275_960_000, 1_395_096_220, [], 1)
    ps = vat.suggest(D(2026, 9, 3), D(2027, 9, 2), 1_275_960_000, 1, [(D(2025, 7, 1), Decimal(8)), (D(2027, 1, 1), Decimal(10))], Decimal(10))
    by_periods = alloc.shares(D(2026, 9, 3), D(2027, 9, 2), 2026, 0, 0, ps, 1)
    assert by_days[2026][0] == by_periods[2026][0] == 419_493_699
    assert by_days[2026][1] != by_periods[2026][1]


def test_hand_set_fiscal_year_keeps_the_whole_item():
    assert alloc.shares(D(2026, 7, 1), D(2027, 6, 30), 2027, 100, 110, [], 1) == {2027: (100, 110)}
    assert alloc.pinned(D(2026, 7, 1), 2027, 1) and not alloc.pinned(D(2026, 7, 1), 2026, 1)


def test_fiscal_year_starting_in_april():
    # FY 2026 = 01/04/2026–31/03/2027: a calendar-year item spans FY 2025 (90 days) and FY 2026 (275 days)
    got = alloc.shares(D(2026, 1, 1), D(2026, 12, 31), 2025, 365_000, 365_000, [], 4)
    assert got == {2025: (90_000, 90_000), 2026: (275_000, 275_000)}


def test_one_year_item_is_one_share():
    assert alloc.shares(D(2027, 1, 1), D(2027, 12, 31), 2027, 5, 6, [], 1) == {2027: (5, 6)}
