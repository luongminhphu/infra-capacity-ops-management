"""NS-3: proposal VAT text (D-NS3-7) and the configuration backup with / without VAT periods (D-NS3-8)."""
import datetime as dt
import json

from app.config_backup import export
from app.database import SessionLocal
from app.routers import spend_proposals
from app.spend.models import OpexItem, OpexPeriod, Proposal, ProposalOpex, ProposalTemplate, SpendFile, SpendVatRate

from test_config_backup_restore import PASS, _empty, _post, _rebuild, admin, src  # noqa: F401  (fixtures + helpers)
from test_spend_opex import _opex, app_, editor  # noqa: F401  (fixtures)

P1 = {"startDate": "2026-09-03", "endDate": "2026-12-31", "amountNet": 422_989_000, "vatPct": 8}
P2 = {"startDate": "2027-01-01", "endDate": "2027-09-02", "amountNet": 852_971_000, "vatPct": 10}


def test_proposal_vat_text_periods_and_plain(app_, editor):
    two = editor.post("/api/spend/opex", json=_opex(title="Hai kỳ", amountNet=1, startDate="2026-09-03", endDate="2027-09-02",
                                                    periods=[P1, P2])).json()
    one = editor.post("/api/spend/opex", json=_opex(title="Một kỳ")).json()
    db = SessionLocal()
    f = SpendFile(storage_key="ns3a", sha256="1" * 64, size_bytes=1, mime="application/pdf", original_name="a.pdf", uploaded_by="t")
    db.add(f)
    db.flush()
    t = ProposalTemplate(kind="A", name="A", file_id=f.id, outline_json="{}", uploaded_by="t")
    db.add(t)
    db.flush()
    p = Proposal(code="TT-NS3", kind="A", template_id=t.id, subject="s", status="draft", created_by="t")
    db.add(p)
    db.flush()
    db.add_all([ProposalOpex(proposal_id=p.id, opex_id=two["id"]), ProposalOpex(proposal_id=p.id, opex_id=one["id"])])
    db.commit()
    out = {o["ma"]: o for o in spend_proposals._payload(db, db.get(Proposal, p.id))["khoan_opex"]}
    db.close()
    assert out[two["code"]]["vat_text"] == "8 % · 10 %" and out[two["code"]]["vat_pct"] is None
    assert out[one["code"]]["vat_text"] == "10 %" and out[one["code"]]["vat_pct"] == 10.0


def _add_periods():
    s = SessionLocal()
    o = s.query(OpexItem).filter_by(code="OPX-B3-1").one()
    s.add_all([OpexPeriod(opex_id=o.id, seq=1, start_date=dt.date(2026, 1, 1), end_date=dt.date(2026, 6, 30), fiscal_year=2026,
                          amount_net=400, vat_pct=8, amount_vat=32, amount_gross=432),
               OpexPeriod(opex_id=o.id, seq=2, start_date=dt.date(2026, 7, 1), end_date=dt.date(2026, 12, 31), fiscal_year=2026,
                          amount_net=600, vat_pct=10, amount_vat=60, amount_gross=660)])
    s.add(SpendVatRate(from_date=dt.date(2026, 1, 1), vat_pct=8))
    s.commit()
    s.close()


def _periods():
    s = SessionLocal()
    rows = [(r.seq, str(r.start_date), r.amount_net, float(r.vat_pct), r.amount_gross) for r in s.query(OpexPeriod).order_by(OpexPeriod.seq)]
    rates = [(str(r.from_date), float(r.vat_pct)) for r in s.query(SpendVatRate)]
    s.close()
    return rows, rates


def test_backup_round_trip_keeps_periods(admin, src):  # noqa: F811
    _add_periods()
    s = SessionLocal()
    data = export.build(s, PASS)
    s.close()
    before = _periods()
    assert len(before[0]) == 2 and before[1]
    _empty()
    assert _periods() == ([], [])
    assert _post(admin, "restore", data).status_code == 200
    assert _periods() == before
    _empty()                                  # no spend_vat_rates / opex_periods rows left for other files


def test_old_backup_without_period_tables_restores(admin, src):  # noqa: F811
    import io
    import zipfile
    z = zipfile.ZipFile(io.BytesIO(src))
    m = json.loads(z.read("manifest.json"))
    assert {"opex_periods", "spend_vat_rates"} <= {t["name"] for t in m["tables"]}
    m["tables"] = [t for t in m["tables"] if t["name"] not in ("opex_periods", "spend_vat_rates")]
    old = _rebuild(src, manifest={"tables": m["tables"]}, drop=["tables/opex_periods.json", "tables/spend_vat_rates.json"])
    _empty()
    r = _post(admin, "restore", old)
    assert r.status_code == 200, r.text
    s = SessionLocal()
    assert s.query(OpexItem).filter(OpexItem.code.in_(["OPX-B3-1", "OPX-B3-2"])).count() == 2
    s.close()
    assert _periods() == ([], [])


def test_fiscal_year_follows_a_moved_start_date_unless_set_by_hand(app_, editor):
    o = editor.post("/api/spend/opex", json=_opex(title="Dời ngày", startDate="2026-03-01", endDate="2026-12-31")).json()
    assert o["fiscalYear"] == 2026
    body = {**_opex(title="Dời ngày", startDate="2027-02-01", endDate="2027-12-31"), "fiscalYear": 2026, "rowVersion": o["rowVersion"]}
    o = editor.put(f"/api/spend/opex/{o['code']}", json=body).json()
    assert o["fiscalYear"] == 2027                        # 2026 was the year of the old start date
    body = {**_opex(title="Dời ngày", startDate="2027-05-01", endDate="2027-12-31"), "fiscalYear": 2029, "rowVersion": o["rowVersion"]}
    assert editor.put(f"/api/spend/opex/{o['code']}", json=body).json()["fiscalYear"] == 2029   # chosen by hand
