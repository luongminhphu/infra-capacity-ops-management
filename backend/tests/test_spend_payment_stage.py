"""D10 / D12: a pending instalment counts as "missing documents" only when its contract reached the payment step."""
import datetime as dt

from app.spend import payments as pay
from app.spend.models import ContractPayment, PaymentDocument

from test_spend_workflow import _contract, _new_opex, db, app_, editor  # noqa: F401  (fixtures)

PAST = dt.date.today() - dt.timedelta(days=10)


def _missing(db, c, seq):
    p = db.query(ContractPayment).filter_by(contract_id=c.id, seq=seq).one()
    p.due_date = PAST
    db.add(PaymentDocument(payment_id=p.id, name="Hoá đơn", required=True, done=False, sort_order=1))
    db.flush()


def test_reached_python():
    assert not pay.reached("draft", ["pending"])
    assert pay.reached("draft", ["paid", "pending"])
    assert pay.reached("final", ["submitted", "pending"])
    assert pay.reached("signed", ["pending"])
    assert not pay.reached("negotiating", [])


def test_missing_docs_counts_only_reached_contracts(editor, db):
    _, oid = _new_opex(editor)
    a = _contract(db, "HD-A", "draft", payments=[(100, "pending")], opex_id=oid)
    b = _contract(db, "HD-B", "draft", payments=[(200, "paid"), (300, "pending")], opex_id=oid)
    c = _contract(db, "HD-C", "signed", payments=[(400, "pending")], opex_id=oid)
    d = _contract(db, "HD-D", "final", versions=1, payments=[(500, "submitted"), (600, "pending")], opex_id=oid)
    _missing(db, a, 1)
    _missing(db, b, 2)
    _missing(db, c, 1)
    _missing(db, d, 2)
    db.commit()

    r = editor.get("/api/spend/payments?status=open").json()
    assert r["global"] == {"open": 5, "overdue": 4, "missingDocs": 3, "waitingContract": 1, "openTotal": 100 + 300 + 400 + 500 + 600}
    rows = {(i["contractCode"], i["seq"]): i for i in r["items"]}
    assert rows[("HD-A", 1)]["reached"] is False and rows[("HD-A", 1)]["nextStep"]
    assert rows[("HD-A", 1)]["tone"] == "crit"
    for k in (("HD-B", 2), ("HD-C", 1), ("HD-D", 2)):
        assert rows[k]["reached"] is True and rows[k]["nextStep"] is None
    # per-contract list agrees
    assert editor.get("/api/spend/contracts/HD-A/payments").json()["items"][0]["reached"] is False
    assert editor.get("/api/spend/contracts/HD-B/payments").json()["items"][1]["reached"] is True


def test_schedule_over_value(editor, db):
    """Budget 1.100.000.000 (no VAT) is the value of a contract without its own: instalments above it are reported everywhere."""
    _, oid = _new_opex(editor)
    _contract(db, "HD-OVER", "signed", payments=[(800_000_000, "pending"), (400_000_000, "pending")], opex_id=oid)
    _contract(db, "HD-FIT", "signed", payments=[(300_000_000, "pending")], opex_id=oid)
    db.commit()

    assert pay.schedule_over(1_100_000_000, 1_200_000_000) == 100_000_000
    assert pay.schedule_over(1_100_000_000, 900) == 0 and pay.schedule_over(None, 900) == 0
    rows = {c["code"]: c for c in editor.get("/api/spend/contracts").json()}
    assert rows["HD-OVER"]["scheduleOver"] == 100_000_000 and rows["HD-FIT"]["scheduleOver"] == 0
    assert editor.get("/api/spend/contracts/HD-OVER/payments").json()["scheduleOver"] == 100_000_000
    items = editor.get("/api/spend/payments?status=open").json()["items"]
    assert {i["contractCode"]: i["scheduleOver"] for i in items} == {"HD-OVER": 100_000_000, "HD-FIT": 0}
    assert editor.get("/api/spend/contracts/steps").json()["scheduleOver"] == 1


def test_expiry_tone_levels():
    """One rule for every "sắp hết hạn" pill (reminders 90 / 30): quá hạn crit, ≤ 30 bad, ≤ 90 warn, else ok."""
    from types import SimpleNamespace
    from app.spend.service import expiry_tone
    cfg = SimpleNamespace(reminder_days=[90, 30])
    assert [expiry_tone(d, cfg) for d in (-1, 0, 30, 31, 90, 91)] == ["crit", "bad", "bad", "warn", "warn", "ok"]
