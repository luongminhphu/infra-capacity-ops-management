"""NS-2: VAT periods of an Opex item and the VAT rate schedule through the API."""
from app.database import SessionLocal
import pytest

from app.spend.models import OpexPeriod, SpendVatRate

from test_spend_opex import _opex, admin, app_, editor  # noqa: F401  (fixtures)

P1 = {"startDate": "2026-09-03", "endDate": "2026-12-31", "amountNet": 422_989_000, "vatPct": 8}
P2 = {"startDate": "2027-01-01", "endDate": "2027-09-02", "amountNet": 852_971_000, "vatPct": 10}


@pytest.fixture(autouse=True)
def _no_rates(app_):
    def clear():
        db = SessionLocal()
        db.query(SpendVatRate).delete()
        db.commit()
        db.close()
    clear()
    yield
    clear()


DATES = {"startDate": "2026-09-03", "endDate": "2027-09-02"}


def _pure(ed, **kw):
    r = ed.post("/api/spend/opex", json=_opex(title="PureStorage", amountNet=1, **DATES, periods=[P1, P2], **kw))
    assert r.status_code == 200, r.text
    return r.json()


def _put(ed, o, **kw):
    body = {**_opex(title="PureStorage", **DATES), "rowVersion": o["rowVersion"], **kw}
    return ed.put(f"/api/spend/opex/{o['code']}", json=body)


def test_create_with_two_periods_sums_them(editor):
    o = _pure(editor)
    assert (o["amountNet"], o["amountGross"], o["periodsMismatch"]) == (1_275_960_000, 1_395_096_220, False)
    assert [(p["seq"], p["fiscalYear"], p["amountVat"], p["amountGross"]) for p in o["periods"]] == \
        [(1, 2026, 33_839_120, 456_828_120), (2, 2027, 85_297_100, 938_268_100)]
    assert o["vatPct"] == 9.34


def test_put_without_periods_keeps_the_period_totals_and_empty_list_clears_them(editor):
    o = _pure(editor)
    r = _put(editor, o, amountNet=5, vatPct=5, amountGross=6).json()
    assert (r["amountNet"], r["amountGross"], len(r["periods"])) == (1_275_960_000, 1_395_096_220, 2)
    r = _put(editor, r, periods=[], amountNet=100_000_000, vatPct=10).json()
    assert (r["periods"], r["amountNet"], r["amountGross"]) == ([], 100_000_000, 110_000_000)


def test_bad_periods_and_dates_are_refused(editor):
    o = _pure(editor)
    assert _put(editor, o, endDate="2027-09-30").status_code == 400                       # item dates drift from the periods
    assert _put(editor, o, periods=[{**P1, "endDate": "2026-12-30"}, P2]).status_code == 400   # gap
    one = {**P1, "endDate": "2027-09-02", "amountNet": 1_000_000}
    assert _put(editor, o, periods=[one]).status_code == 400                              # crosses a fiscal year
    assert _put(editor, o, periods=[{**P1, "amountVat": P1["amountNet"] + 1}, P2]).status_code == 400
    assert _put(editor, o).status_code == 200                                             # rejected calls changed nothing


def test_vat_rates_admin_only_and_suggest(app_, admin, editor):
    rates = [{"fromDate": "2025-07-01", "vatPct": 8, "basis": "x" * 200}, {"fromDate": "2027-01-01", "vatPct": 10}]
    assert editor.put("/api/spend/vat-rates", json={"rates": rates}).status_code == 403
    assert admin.put("/api/spend/vat-rates", json={"rates": rates}).status_code == 200
    assert admin.put("/api/spend/vat-rates", json={"rates": [rates[0], rates[0]]}).status_code == 400
    assert admin.put("/api/spend/vat-rates", json={"rates": [{**rates[0], "basis": "x" * 256}]}).status_code == 400
    assert [r["fromDate"] for r in editor.get("/api/spend/vat-rates").json()["rates"]] == ["2025-07-01", "2027-01-01"]
    six = [{"fromDate": f"{2020 + i}-01-01", "vatPct": 8 + i % 3, "basis": "y" * 200} for i in range(6)]
    assert admin.put("/api/spend/vat-rates", json={"rates": six}).status_code == 200
    assert len(editor.get("/api/spend/vat-rates").json()["rates"]) == 6
    assert admin.put("/api/spend/vat-rates", json={"rates": rates}).status_code == 200
    r = editor.post("/api/spend/opex/periods/suggest", json={**DATES, "amountNet": 1_275_960_000, "vatPct": 10}).json()
    assert [(p["startDate"], p["amountNet"], p["vatPct"]) for p in r["periods"]] == \
        [("2026-09-03", 419_493_699, 8.0), ("2027-01-01", 856_466_301, 10.0)]
    assert editor.post("/api/spend/opex/periods/suggest", json={**DATES, "endDate": "2101-01-01", "amountNet": 1}).status_code == 400


def test_renew_follows_the_schedule_or_the_last_rate(admin, editor):
    o = _pure(editor)
    new = editor.post(f"/api/spend/opex/{o['code']}/renew", json={}).json()
    assert [p["vatPct"] for p in new["periods"]] == [10.0, 10.0]                     # empty schedule: last period's rate, not 9.34
    assert new["vatPct"] == 10.0 and new["amountNet"] == o["amountNet"]
    o2 = _pure(editor)
    admin.put("/api/spend/vat-rates", json={"rates": [{"fromDate": "2028-01-01", "vatPct": 12}]})
    new2 = editor.post(f"/api/spend/opex/{o2['code']}/renew", json={}).json()
    assert [p["vatPct"] for p in new2["periods"]] == [10.0, 12.0]                    # default before the first entry


def test_delete_removes_periods_and_plan_line_uses_exact_gross(admin, editor):
    o = _pure(editor)
    plan = editor.post("/api/spend/plans", json={"fiscalYear": 2026}).json()
    line = next(l for l in plan["lines"] if l["sourceCode"] == o["code"])
    # NS-3: the plan of 2026 counts the 2026 period only (456.828.120), the exact gross of that period
    assert (line["source"], line["amountGross"]) == ("committed", 456_828_120)
    db = SessionLocal()
    assert db.query(OpexPeriod).count() == 2
    db.close()
    assert admin.delete(f"/api/spend/opex/{o['code']}").status_code == 200
    db = SessionLocal()
    assert db.query(OpexPeriod).count() == 0
    db.close()


def test_stored_fiscal_year_survives_a_fiscal_start_change(admin, editor):
    o = _pure(editor)
    assert admin.put("/api/spend/settings", json={"fiscalStartMonth": 10}).status_code == 200
    try:
        r = editor.get(f"/api/spend/opex/{o['code']}").json()
        assert [p["fiscalYear"] for p in r["periods"]] == [2026, 2027]       # the stored column, not recomputed
    finally:
        admin.put("/api/spend/settings", json={"fiscalStartMonth": 1})


def test_bad_input_gives_vietnamese_400_not_500(editor):
    s = "/api/spend/opex/periods/suggest"
    r = editor.post(s, json={**DATES, "endDate": "2026-01-01", "amountNet": 1})
    assert (r.status_code, r.json()["detail"]) == (400, "Ngày kết thúc trước ngày bắt đầu.")
    assert editor.post(s, json={**DATES, "amountNet": 1, "vatPct": "NaN"}).status_code == 400
    early = {**P1, "startDate": "1999-12-01", "endDate": "1999-12-31"}
    r = editor.post("/api/spend/opex", json=_opex(title="x", startDate="1999-12-01", endDate="1999-12-31", fiscalYear=2026, periods=[early]))
    assert r.status_code == 400
