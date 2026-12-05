"""Dự án IT (kind = it) on renovation_projects: scale, money from Capex / manual, comparison between IT projects."""
import datetime as dt

import pytest

from app.database import SessionLocal
from app.spend import renovation as rv
from app.spend.models import (
    CapexItem, CapexProject, Contract, ContractPayment, Quotation, QuotationLine, QuoteRequest, SpendVendor,
)

from test_spend_opex import _cat_id, _login, admin, app_, editor  # noqa: F401  (fixtures)


# ---------------------------------------------------------------- pure logic
def test_parse_scale_rules():
    assert rv.parse_scale([{"name": " host ", "value": 12}, {"name": "TB", "value": 2.5}]) == [
        {"name": "host", "value": 12}, {"name": "TB", "value": 2.5}]
    assert rv.parse_scale(None) == []
    for bad in ([{"name": "host", "value": -1}], [{"name": "", "value": 1}], [{"name": "x" * 41, "value": 1}],
                [{"name": "Host", "value": 1}, {"name": "host", "value": 2}], [{"name": "a", "value": "5"}],
                [{"name": f"m{i}", "value": 1} for i in range(21)], "host"):
        with pytest.raises(ValueError):
            rv.parse_scale(bad)


def test_unit_is_roundup():
    assert rv._unit(100, 7) == 15 and rv._unit(100, 0) is None and rv._unit(None, 5) is None
    assert rv._unit(100, 2.5) == 40


def _it(pid, name, scale, estimate=None, awarded=None, actual=None, tags=None, closed=True):
    return {"id": pid, "closed": closed, "code": f"DAIT-2026-{pid:04d}", "name": name, "tags": tags,
            "scale": [{"name": n, "value": v} for n, v in scale],
            "money": {"estimate": estimate, "awarded": awarded, "actual": actual}}


def test_compare_it_numbers():
    cur = _it(1, "Hiện tại", [("Host", 10), ("TB", 100)], actual=600_000_000, estimate=1)       # actual wins
    a = _it(2, "A", [("host", 20), ("tb", 200)], actual=800_000_000, estimate=1_000_000_000, tags="10G")
    b = _it(3, "B", [("HOST", 5)], awarded=300_000_000)
    c = _it(4, "C", [("user", 50)], actual=999)                                                 # no common metric
    out = rv.compare_it(cur, [a, b, c, cur])
    assert [p["code"] for p in out["peers"]] == ["DAIT-2026-0002", "DAIT-2026-0003"]
    host, tb = out["metrics"]
    assert (host["unit"], host["median"], host["deviationPct"], host["exceeds"]) == (60_000_000, 50_000_000, 20.0, True)
    assert [p["unit"] for p in host["peers"]] == [40_000_000, 60_000_000]
    assert (tb["unit"], tb["median"], tb["deviationPct"]) == (6_000_000, 4_000_000, 50.0)       # A: 800M / 200 = 4M
    # An open project ignores a partial actual: awarded -> estimate.
    assert rv.compare_it(_it(1, "Mở", [("Host", 10)], actual=1, awarded=500, closed=False), [])["total"] == 500
    assert rv.compare_it(_it(1, "Mở", [("Host", 10)], actual=1, estimate=900, closed=False), [])["kind"] == "estimate"
    # Same tags only: A has "10G", current has none -> nothing left.
    assert rv.compare_it(cur, [a, b], tags=True)["peers"] == [rv.compare_it(cur, [b])["peers"][0]]
    assert rv.compare_it(_it(9, "Z", [("host", 1)], estimate=50), [a, b])["metrics"][0]["deviationPct"] is not None


def test_compare_it_similar_scale():
    M = 600_000_000
    cur = _it(1, "Hiện tại", [("host", 10), ("TB", 0), ("user", 500)], actual=M)
    a = _it(2, "A", [("host", 12), ("tb", 50)], actual=M)
    out = rv.compare_it(cur, [a], similar=True)
    assert [m["name"] for m in out["metrics"]] == ["host"] and out["similar"] is True and out["band"] == 0.5
    m = out["metrics"][0]["peers"][0]
    assert (m["value"], m["kind"], m["unit"]) == (12, "actual", 50_000_000)
    # Bounds: 5 and 15 stay, 4.9 and 15.1 go.
    peers = [_it(i, f"P{i}", [("host", v)], actual=M) for i, v in ((2, 5), (3, 15), (4, 4.9), (5, 15.1))]
    out = rv.compare_it(_it(1, "C", [("host", 10)], actual=M), peers, similar=True)
    host = out["metrics"][0]
    assert [p["code"] for p in host["peers"]] == ["DAIT-2026-0002", "DAIT-2026-0003"] and host["excludedBySize"] == 2
    assert out["excludedBySizeTotal"] == 2 and len(out["peers"]) == 4 and out["compared"] == 2
    # Per metric: host kept, user dropped; all rows lost -> metrics empty, total says why.
    cur = _it(1, "C", [("host", 10), ("user", 500)], actual=M)
    out = rv.compare_it(cur, [_it(2, "A", [("host", 11), ("user", 2000)], actual=M)], similar=True)
    assert [m["name"] for m in out["metrics"]] == ["host"] and out["excludedBySizeTotal"] == 0
    out = rv.compare_it(cur, [_it(2, "A", [("host", 100)], actual=M)], similar=True)
    assert out["metrics"] == [] and out["excludedBySizeTotal"] == 1 and out["compared"] == 0


def test_compare_it_bad_peer_value():
    cur = _it(1, "C", [("host", 10)], actual=100)
    bad = _it(2, "A", [("host", None)], actual=100)
    for flag in (False, True):
        out = rv.compare_it(cur, [bad], similar=flag)
        assert out["metrics"] == [] or out["metrics"][0]["peers"][0]["unit"] is None
    assert rv.compare_it(cur, [bad], similar=True)["excludedBySizeTotal"] == 1


def test_compare_it_tags_excluded_and_exceeds_needs_two():
    cur = _it(1, "C", [("host", 10)], actual=200, tags="x")
    a, b = _it(2, "A", [("host", 10)], actual=100, tags="y"), _it(3, "B", [("host", 10)], actual=100, tags="x")
    out = rv.compare_it(cur, [a, b, _it(4, "N", [("user", 1)], actual=1)], tags=True)
    assert out["excludedByTags"] == 1 and rv.compare_it(cur, [a, b])["excludedByTags"] == 0
    assert out["metrics"][0]["deviationPct"] == 100.0 and out["metrics"][0]["exceeds"] is None       # one peer
    assert rv.compare_it(cur, [a, b])["metrics"][0]["exceeds"] is True                              # two peers


# ---------------------------------------------------------------- API
def _make(c, **kw):
    body = {"kind": "it", "name": "Nâng cấp VMware", "year": 2026, **kw}
    return c.post("/api/spend/renovations", json=body)


def test_create_it_project_manual_and_validation(admin, editor):
    r = _make(editor, scale=[{"name": "host", "value": 12}], manualEstimate=500_000_000, manualActual=450_000_000)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["code"].startswith("DAIT-2026-") and d["kind"] == "it" and d["floor"] is None
    assert d["scale"] == [{"name": "host", "value": 12}]
    assert d["money"] == {"estimate": 500_000_000, "awarded": None, "actual": 450_000_000, "source": "manual", "vatMixed": False,
                          "awardedPartial": False, "awardedMissing": []}
    assert d["compare"]["metrics"] == []
    for body in ({"scale": [{"name": "host", "value": -3}]}, {"manualEstimate": -1}, {"manualActual": 1.5}, {"kind": "x"}):
        assert _make(editor, **body).status_code == 422, body
    # kind can't change after creation
    up = editor.put(f"/api/spend/renovations/{d['code']}", json={"kind": "renovation", "name": "x", "year": 2026,
                                                                 "floor": "FL1", "rowVersion": d["rowVersion"]})
    assert up.status_code == 422
    up = editor.put(f"/api/spend/renovations/{d['code']}", json={"name": "Đổi tên", "year": 2026, "manualEstimate": 7,
                                                                 "rowVersion": d["rowVersion"]})
    assert up.status_code == 200 and up.json()["money"]["estimate"] == 7 and up.json()["scale"] == []
    # Renovation-only endpoints answer 409 for an IT project.
    code = d["code"]
    assert editor.put(f"/api/spend/renovations/{code}/costs", json={"costs": []}).status_code == 409
    assert editor.post(f"/api/spend/renovations/{code}/pull-quotes").status_code == 409
    assert editor.get(f"/api/spend/renovations/{code}/quote-mapping").status_code == 409
    assert editor.put(f"/api/spend/renovations/{code}/line-group", json={}).status_code == 409


def test_renovation_never_sees_it_projects(app_, admin, editor):
    ren = editor.post("/api/spend/renovations", json={"name": "FL9", "floor": "FL9", "year": 2026, "nodes": 10}).json()
    assert ren["kind"] == "renovation" and ren["code"].startswith("CTVP-")
    it = _make(editor, manualActual=1_000).json()
    approver = _login(app_, "approver1")
    assert approver.post(f"/api/spend/renovations/{it['code']}/close").status_code == 200       # closed IT = history-like
    assert approver.post(f"/api/spend/renovations/{ren['code']}/close").status_code == 409     # no costs to close
    assert {p["kind"] for p in editor.get("/api/spend/renovations").json()} == {"renovation", "it"}
    assert [p["code"] for p in editor.get("/api/spend/renovations?kind=renovation").json()] == [ren["code"]]
    assert [p["code"] for p in editor.get("/api/spend/renovations?kind=it").json()] == [it["code"]]
    assert editor.get("/api/spend/renovations?kind=zzz").status_code == 422
    assert editor.get(f"/api/spend/renovations/{ren['code']}").json()["historyAvailable"] == []
    for pdf in ("export.pdf", "export.xlsx"):
        assert editor.get(f"/api/spend/renovations/{it['code']}/{pdf}").status_code == 200


def test_it_money_from_capex_contract_and_quotes(app_, admin, editor):
    db = SessionLocal()
    try:
        cpx = CapexProject(code="CPX-2026-0001", fiscal_year=2026, name="Mở rộng cụm", created_by="t")
        db.add(cpx)
        db.flush()
        for desc, net in (("Host", 100_000_000), ("Switch", 50_000_000)):
            db.add(CapexItem(project_id=cpx.id, category_id=_cat_id(), description=desc, amount_net=net,
                             amount_gross=net * 11 // 10))
        ct = Contract(code="HD-2026-0001", title="HĐ", capex_project_id=cpx.id, created_by="t")
        db.add(ct)
        db.flush()
        db.add(ContractPayment(contract_id=ct.id, seq=1, title="Đợt 1", amount=60_000_000, paid_amount=55_000_000,
                               status="paid", paid_at=dt.date(2026, 5, 1), created_by="t"))
        db.add(ContractPayment(contract_id=ct.id, seq=2, title="Đợt 2", amount=40_000_000, status="pending", created_by="t"))
        v = SpendVendor(name="NCC A", name_norm="ncc a")
        db.add(v)
        db.flush()
        qr = QuoteRequest(code="BG-2026-0001", title="Gói", workstream="other", capex_project_id=cpx.id, created_by="t")
        db.add(qr)
        db.flush()
        q = Quotation(request_id=qr.id, vendor_id=v.id, stated_subtotal=120_000_000, created_by="t")
        db.add(q)
        db.flush()
       
        for seq, (qty, price) in enumerate(((2, 2_000), (2, 500)), 1):
            db.add(QuotationLine(quotation_id=q.id, seq=seq, line_type="item", description=f"d{seq}", qty=qty, unit_price=price,
                                 amount=qty * price))
        q.currency, q.fx_rate = "USD", 24_000
        qr.selected_quotation_id, qr.status = q.id, "selected"
        db.commit()
    finally:
        db.close()
    r = _make(editor, capexCode="CPX-2026-0001", manualEstimate=5, scale=[{"name": "host", "value": 4}])
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["money"] == {"estimate": 150_000_000, "awarded": 120_000_000, "actual": 55_000_000, "source": "capex", "vatMixed": True,
                          "awardedPartial": False, "awardedMissing": []}
    assert d["manualEstimate"] is None                       # the Capex is the source, the typed number is dropped
    assert d["capex"]["code"] == "CPX-2026-0001"
    listed = editor.get("/api/spend/renovations?kind=it").json()
    assert listed[0]["money"]["actual"] == 55_000_000
    # A second IT project to compare with: 4 hosts at 120M awarded = 30M each (project still open).
    other = _make(editor, name="Dự án khác", scale=[{"name": "Host", "value": 5}], manualAwarded=100_000_000).json()
    cmp_ = editor.get(f"/api/spend/renovations/{d['code']}").json()["compare"]
    m = cmp_["metrics"][0]
    assert (m["unit"], m["median"], m["deviationPct"]) == (30_000_000, 20_000_000, 50.0)
    assert cmp_["peers"][0]["code"] == other["code"]


def test_it_capex_clash_manual_finite_and_partial(app_, admin, editor):
    db = SessionLocal()
    try:
        cpx = CapexProject(code="CPX-2026-0002", fiscal_year=2026, name="X", created_by="t")
        db.add(cpx)
        db.flush()
        v = SpendVendor(name="NCC B", name_norm="ncc b")
        db.add(v)
        db.flush()
        for i, (cur, fx) in enumerate((("USD", None), ("VND", None)), 1):    # USD without fx: skipped; VND: 3 x 1 tr
            qr = QuoteRequest(code=f"BG-2026-010{i}", title="G", workstream="other", capex_project_id=cpx.id, created_by="t")
            db.add(qr)
            db.flush()
            q = Quotation(request_id=qr.id, vendor_id=v.id, currency=cur, fx_rate=fx, created_by="t")
            db.add(q)
            db.flush()
            db.add(QuotationLine(quotation_id=q.id, seq=1, line_type="item", description="d", qty=3, unit_price=1_000_000, amount=3_000_000))
            qr.selected_quotation_id, qr.status = q.id, "selected"
        db.commit()
    finally:
        db.close()
    d = _make(editor, capexCode="CPX-2026-0002").json()
    assert (d["money"]["awarded"], d["money"]["awardedPartial"], d["money"]["awardedMissing"]) == (3_000_000, True, ["BG-2026-0101"])
    r = _make(editor, name="Trùng", capexCode="CPX-2026-0002")
    assert r.status_code == 409 and d["code"] in r.text
    for bad in ("NaN", "Infinity"):                       # not valid JSON, but Python's parser accepts it
        r = editor.post("/api/spend/renovations", content=f'{{"kind":"it","name":"N","year":2026,"manualEstimate":{bad}}}',
                        headers={"Content-Type": "application/json"})
        assert r.status_code == 422, r.text


def test_similar_flag_in_api(admin, editor):
    code = _make(editor, scale=[{"name": "host", "value": 12}], manualEstimate=500_000_000).json()["code"]
    assert editor.get(f"/api/spend/renovations/{code}?similar=true").json()["compare"]["similar"] is True
    assert editor.get(f"/api/spend/renovations/{code}").json()["compare"]["similar"] is False
