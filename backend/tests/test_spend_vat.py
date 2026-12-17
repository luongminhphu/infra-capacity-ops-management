"""NS-2: VAT periods (pure). Figures of the PureStorage X20 quotation, 03/09/2026 – 02/09/2027."""
import datetime as dt
from decimal import Decimal as Dec

import pytest

from app.spend import vat

D = dt.date
CAL = [(D(2025, 7, 1), Dec(8)), (D(2027, 1, 1), Dec(10))]


def _p(start, end, net, pct, v=None):
    v = vat.vat_of(net, Dec(pct)) if v is None else v
    return {"start": start, "end": end, "net": net, "vat_pct": Dec(pct), "vat": v, "gross": net + v}


def test_vendor_figures_typed_by_hand():
    ps = [_p(D(2026, 9, 3), D(2026, 12, 31), 422_989_000, 8), _p(D(2027, 1, 1), D(2027, 9, 2), 852_971_000, 10)]
    assert [p["vat"] for p in ps] == [33_839_120, 85_297_100]
    assert [p["gross"] for p in ps] == [456_828_120, 938_268_100]
    net, gross, avg = vat.totals(ps)
    assert (net, gross) == (1_275_960_000, 1_395_096_220)
    assert avg == Dec("9.34")                 # display only
    assert vat.check(ps, D(2026, 9, 3), D(2027, 9, 2), 1) is None
    # the old single-rate figure, 8.459.780 đ too much
    assert vat.vat_of(1_275_960_000, Dec(10)) + 1_275_960_000 - gross == 8_459_780


def test_suggest_cuts_at_fiscal_year_and_rate_change_and_shares_by_days():
    ps = vat.suggest(D(2026, 9, 3), D(2027, 9, 2), 1_275_960_000, 1, CAL, Dec(10))
    assert [(p["start"], p["end"]) for p in ps] == [(D(2026, 9, 3), D(2026, 12, 31)), (D(2027, 1, 1), D(2027, 9, 2))]
    assert [p["net"] for p in ps] == [419_493_699, 856_466_301]        # 120 / 365 days, remainder on the last
    assert [p["vat_pct"] for p in ps] == [Dec(8), Dec(10)]
    assert [p["vat"] for p in ps] == [33_559_496, 85_646_630]
    assert vat.check(ps, D(2026, 9, 3), D(2027, 9, 2), 1) is None


def test_suggest_fiscal_year_starting_in_april_and_empty_calendar():
    ps = vat.suggest(D(2026, 1, 1), D(2026, 12, 31), 365_000, 4, [], Dec("8.5"))
    assert [(p["start"], p["end"], p["net"]) for p in ps] == [(D(2026, 1, 1), D(2026, 3, 31), 90_000),
                                                               (D(2026, 4, 1), D(2026, 12, 31), 275_000)]
    assert {p["vat_pct"] for p in ps} == {Dec("8.5")}
    one = vat.suggest(D(2026, 2, 1), D(2026, 2, 28), 100, 1, CAL, Dec(10))
    assert len(one) == 1 and one[0]["vat_pct"] == Dec(8) and one[0]["gross"] == 108


def test_rate_on():
    assert vat.rate_on(CAL, D(2025, 6, 30), Dec(10)) == Dec(10)
    assert vat.rate_on(CAL, D(2025, 7, 1), Dec(10)) == Dec(8)
    assert vat.rate_on(CAL, D(2027, 1, 1), Dec(10)) == Dec(10)


@pytest.mark.parametrize("ps, msg", [
    ([_p(D(2026, 9, 3), D(2026, 12, 30), 1, 8), _p(D(2027, 1, 1), D(2027, 9, 2), 1, 10)], "không nối liền"),
    ([_p(D(2026, 9, 3), D(2027, 1, 1), 1, 8), _p(D(2027, 1, 1), D(2027, 9, 2), 1, 10)], "vắt qua"),
    ([_p(D(2026, 9, 4), D(2026, 12, 31), 1, 8), _p(D(2027, 1, 1), D(2027, 9, 2), 1, 10)], "đúng ngày bắt đầu"),
    ([_p(D(2026, 9, 3), D(2026, 12, 31), 100, 8, 101), _p(D(2027, 1, 1), D(2027, 9, 2), 1, 10)], "tiền VAT"),
])
def test_check_refuses_gap_overlap_crossing_and_bad_vat(ps, msg):
    assert msg in vat.check(ps, D(2026, 9, 3), D(2027, 9, 2), 1)


def test_suggest_limits():
    with pytest.raises(ValueError):
        vat.suggest(D(2000, 1, 1), D(2100, 1, 1), 1, 1, [], Dec(10))
    with pytest.raises(ValueError):
        vat.suggest(D(2026, 2, 1), D(2026, 1, 1), 1, 1, [], Dec(10))
