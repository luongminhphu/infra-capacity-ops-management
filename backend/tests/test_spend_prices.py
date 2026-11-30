"""spend/prices.price_for: exact model match, unit, 18-month window, verified only, USD x fx. Price-history regression is
test_spend_quotes_v3.py::test_price_history_by_model_and_year."""
import datetime as dt
from decimal import Decimal

import pytest

from app.database import SessionLocal
from app.spend import prices
from app.spend.models import Quotation, QuotationLine, QuoteRequest, SpendVendor

from test_spend_opex import app_  # noqa: F401  (fixture: wipes spend tables)

TODAY = dt.date(2026, 11, 30)


def _quote(db, n, vendor, when, lines, cur="VND", fx=None, state="verified"):
    v = db.query(SpendVendor).filter_by(name=vendor).first() or SpendVendor(name=vendor, name_norm=vendor.lower())
    db.add(v)
    r = QuoteRequest(code=f"BG-2026-{n:03d}", title=f"Gói {n}", workstream="other", status="draft", created_by="t")
    db.add(r)
    db.flush()
    q = Quotation(request_id=r.id, vendor_id=v.id, quote_date=when, currency=cur, fx_rate=fx, state=state, created_by="t",
                  verified_at=dt.datetime(2026, 11, 1) if state == "verified" else None)
    db.add(q)
    db.flush()
    for i, (desc, model, unit, price) in enumerate(lines, 1):
        db.add(QuotationLine(quotation_id=q.id, seq=i, line_type="item", description=desc, model=model, unit=unit,
                             qty=1, unit_price=price, amount=price))


@pytest.mark.usefixtures("app_")
def test_price_for_exact_model_window_unit_verified():
    db = SessionLocal()
    try:
        _quote(db, 1, "A", dt.date(2026, 3, 1), [("Dell R750", "PowerEdge R750", "bộ", 100_000_000),
                                                 ("Rail kit for R750", "Rail kit", "bộ", 1_000_000)])
        _quote(db, 2, "B", dt.date(2026, 9, 1), [("Dell R750", "poweredge r750", "bộ", 120_000_000),
                                                 ("Dell R750xs", "PowerEdge R750xs", "bộ", 50_000_000)])
        _quote(db, 3, "C", dt.date(2026, 10, 1), [("Dell R750", "PowerEdge R750", "bộ", 4_000)], cur="USD", fx=Decimal("26000"))
        _quote(db, 4, "D", dt.date(2025, 4, 1), [("old", "PowerEdge R750", "bộ", 1)])          # 19 months before
        _quote(db, 5, "E", dt.date(2026, 10, 15), [("unverified", "PowerEdge R750", "bộ", 1)], state="pending")
        _quote(db, 6, "F", dt.date(2026, 10, 20), [("other unit", "PowerEdge R750", "cái", 1)])
        db.commit()

        p = prices.price_for(db, "PowerEdge R750", "bộ", today=TODAY)
        assert p["n"] == 3 and p["reference"] is False
        assert p["latestVnd"] == 104_000_000                      # 4.000 USD x 26.000, dated 2026-10-01
        assert p["medianVnd"] == 104_000_000                      # {100M, 104M, 120M}
        assert [s["vendor"] for s in p["sources"]] == ["C", "B", "A"]
        assert p["sources"][0]["quoteCode"] == "BG-2026-003"
        assert prices.price_for(db, "Power Edge R750", "bộ", today=TODAY)["n"] == 3        # spaces ignored
        assert prices.price_for(db, "PowerEdge R750", today=TODAY)["n"] == 4               # no unit filter: "cái" counts
        assert prices.price_for(db, "R750", today=TODAY) is None                            # not a substring match
        one = prices.price_for(db, "PowerEdge R750xs", "bộ", today=TODAY)
        assert one["n"] == 1 and one["reference"] is True and one["latestVnd"] == one["medianVnd"] == 50_000_000
        assert prices.price_for(db, "Rail kit for R750", today=TODAY) is None               # description is not a model
        assert prices.price_for(db, "", today=TODAY) is None
    finally:
        db.close()


@pytest.mark.usefixtures("app_")
def test_price_for_deterministic_ties_units_and_edges():
    db = SessionLocal()
    try:
        d = dt.date(2026, 10, 1)
        for n, vendor, price in ((1, "A", 90_000_000), (2, "B", 80_000_000), (3, "C", 85_000_000)):      # same day, three vendors
            _quote(db, n, vendor, d, [("x", "PowerEdge R640", "bộ", price)])
        db.commit()
        first = prices.price_for(db, "PowerEdge R640", "bộ", today=TODAY)
        assert [s["vendor"] for s in first["sources"]] == ["B", "C", "A"]                                # lowest price first on a tie
        assert first["latestVnd"] == 80_000_000 and first == prices.price_for(db, "PowerEdge R640", "bộ", today=TODAY)
        r = db.query(QuoteRequest).filter_by(code="BG-2026-003").one()                                    # package picked C
        r.status, r.selected_quotation_id = "selected", db.query(Quotation).filter_by(request_id=r.id).one().id
        db.commit()
        assert [s["vendor"] for s in prices.price_for(db, "PowerEdge R640", "bộ", today=TODAY)["sources"]][0] == "C"
        _quote(db, 4, "D", d, [("y", "N3048", "bộ", 10_000_000)])
        _quote(db, 5, "E", d, [("y", "N3048", "cái", 10_000_000)])
        db.commit()
        assert prices.price_for(db, "N3048", today=TODAY)["reference"] is True                           # two units mixed
        assert prices.price_for(db, "N3048", "bộ", today=TODAY)["reference"] is True                     # one sample
        assert prices.price_for(db, "---", today=TODAY) is None                                          # no alphanumeric run: no crash
        _quote(db, 6, "F", d, [("z", "M1", "bộ", 1)])
        _quote(db, 7, "G", d, [("z", "M1", "bộ", 2)])
        db.commit()
        assert prices.price_for(db, "M1", "bộ", today=TODAY)["medianVnd"] == 2                           # (1 + 2) / 2 = 1,5 -> 2 half-up
    finally:
        db.close()
