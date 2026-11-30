"""Procurement M-03: procurement/dossier.build (one source of numbers) + "Dùng giá này" (use-price)."""
import datetime as dt
import json
from decimal import Decimal

from sqlalchemy import event

from app.itsm import standard_config as sc
from app.itsm.models import ItsmYearPlan
from app.models import AppSetting, DcAsset
from app.procurement import dossier
from app.spend import budget_plan as bp, fiscal
from app.spend.models import BudgetPlan, BudgetPlanLine, OpexAsset, OpexItem, SpendCategory, SpendVendor
from test_itsm_standard_config import _quote
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)
from test_spend_budget_plan import _seed, _year
from test_spend_opex import admin, app_, _login  # noqa: F401  (fixtures)
from test_spend_prices import _quote as _vendor_quote

TODAY = dt.date(2026, 11, 30)
YEAR = 2027
CAP_NODES, UNIT = 3, 312_000_000          # USD 10.000 + 2.000 support per host × 26.000 (subscription 900 apart)


def _plan(db, year=YEAR, status="draft"):
    p = BudgetPlan(fiscal_year=year, version=1, status=status, name="KH", uplift_pct=Decimal(5), created_by="t", row_version=1)
    db.add(p)
    db.flush()
    return p


def _line(db, plan, cat, source, sid, code, title, base, kind="capex", **kw):
    ys = fiscal.fiscal_range(plan.fiscal_year, 1)[0]
    l = BudgetPlanLine(plan_id=plan.id, source=source, source_id=sid, source_code=code, kind=kind, category_id=cat.id, title=title,
                       terms=1, base_net=base, amount_mode="auto", vat_pct=Decimal(10), priority="must", included=True,
                       sort_order=sid or 0, start_date=ys, updated_at=dt.datetime.utcnow(), updated_by="t", **kw)
    bp.line_amounts(l, plan)
    db.add(l)
    db.flush()
    return l


def _snap(std, nodes=CAP_NODES):
    return {"year": YEAR, "nodes": nodes, "amount": nodes * UNIT, "title": f"Mở rộng hạ tầng ảo hoá {YEAR}", "detail": "3 host 2×16C",
            "clusters": {"PROD": nodes}, "standardConfig": std,
            "profile": {k: std[k] for k in sc.PROFILE_KEYS} if std else {},
            "clusterPct": {"PROD": {"cpuPct": 62.5, "ramPct": 70.0, "cpuPctAfter": 41.7, "ramPctAfter": 46.7}},
            "license": {"vmwareCores": 192, "vmwareAmount": 192_000_000, "windowsCores": None, "windowsAmount": None, "amount": 192_000_000}}


def _year_plan(db, year, snap):
    db.query(ItsmYearPlan).filter_by(year=year).delete()   # the shared app DB may already hold this year from another test
    db.add(ItsmYearPlan(year=year, params="{}", projects="[]", pushed=json.dumps(snap)))
    db.flush()


def _world(db, year=YEAR):
    cat = db.query(SpendCategory).filter_by(code="HW_SERVER").first() or SpendCategory(code="HW_SERVER", name="Máy chủ", grp="other")
    wcat = db.query(SpendCategory).filter_by(code="HW_WARR").first() or SpendCategory(code="HW_WARR", name="Bảo hành", grp="hw_warranty")
    wcat.grp = "hw_warranty"
    ven = SpendVendor(name="Dell", name_norm="dell")
    db.add_all([cat, wcat, ven])
    db.flush()
    cid = _quote(db)
    std = sc.apply({}, sc.standard_profile(db, cid, 26000))["standardConfig"]
    _year_plan(db, year, _snap(std))
    p = _plan(db, year)
    lines = {"capacity": _line(db, p, cat, "capacity", year, f"{CAP_NODES} host", "Mở rộng ảo hoá", CAP_NODES * UNIT, detail="3 host mới"),
             "license": _line(db, p, cat, "license", year, "192 core", "License host mới", 192_000_000),
             "lifecycle": _line(db, p, cat, "lifecycle", year, "4 đối tượng", "Nâng cấp ESXi", 0)}
    for i, bf in enumerate(("ERP", "CRM")):             # two replace groups, same model, 100.000.000 / unit quoted
        a = DcAsset(asset_key=f"tag:T{i}", category="server" if i == 0 else "network", business_function=bf, device_id=f"esx{i}", brand="Dell",
                    model="PowerEdge R750", serial=f"SN{i}", serial_key=f"SN{i}", acquired_on=dt.date(2019, 1, 1))
        db.add(a)
        db.flush()
        lines[f"replace{i}"] = _line(db, p, cat, "replace", a.id, "1 thiết bị", f"Thay thế R750 — {bf}", 0, detail="Dùng từ 5 năm",
                                  plan_assets=json.dumps([{"serial": f"SN{i}"}]))
    _vendor_quote(db, 1, "Dell VN", dt.date(2026, 9, 1), [("R750", "PowerEdge R750", "bộ", 100_000_000)])
    op = OpexItem(code="OPX-1", fiscal_year=2026, category_id=wcat.id, title="BH", vendor_id=ven.id, start_date=dt.date(2026, 1, 1),
                  end_date=dt.date(2026, 12, 31), billing_cycle="yearly", amount_net=20_000_000, amount_gross=22_000_000, owner_name="A",
                  status="active", created_by="t")
    db.add(op)
    db.flush()
    db.add_all([OpexAsset(opex_id=op.id, serial="WT-1"), OpexAsset(opex_id=op.id, serial="WT-2")])
    lines["warranty"] = _line(db, p, wcat, "warranty", YEAR, "2 máy chủ", "Gia hạn bảo hành Dell", 0, kind="opex",
                              plan_assets=json.dumps([{"serial": "WT-1"}, {"serial": "WT-2"}]))
    db.commit()
    return p, lines, cid


def _items(d):
    return {i["key"]: i for i in d["items"]}


def test_five_groups_with_why_price_bom_and_totals(db):  # noqa: F811
    p, lines, _ = _world(db)
    d = dossier.build(db, p, today=TODAY)
    assert d["plan"]["code"] == f"KH-{YEAR}-v1" and d["plan"]["status"] == "draft" and d["plan"]["fiscalYear"] == YEAR
    assert [i["key"] for i in d["items"]] == ["capacity", "replace", "warranty", "lifecycle", "license"]
    it = _items(d)
    assert d["totals"]["total"] == sum(l.amount_gross for l in lines.values())            # totals = budget_plan.summary, not recomputed
    cap = it["capacity"]
    assert cap["warnings"] == [] and cap["price"]["amountNet"] == CAP_NODES * UNIT and cap["priceNote"] is None
    assert any(c["name"] == "PROD" and c["hostsAdded"] == 3 and c["cpuPctAfter"] == 41.7 for c in cap["clusters"])
    bom = cap["bom"]
    assert (bom["hosts"], bom["hostPerUnitVnd"], bom["hostTotalVnd"]) == (3, UNIT, 3 * UNIT) and bom["hostTotalVnd"] == lines["capacity"].amount_net
    assert [(x["costClass"], x["inHostPrice"]) for x in bom["lines"]] == [("hw", True), ("support", True), ("subscription", False)]
    assert bom["lines"][0]["totalVnd"] == 3 * 10000 * 26000 and bom["licenseTotalVnd"] == 3 * 900 * 26000
    rep = it["replace"]          # G1: server at the standard unit price (complete); other devices at the OLD model's quote (reference)
    assert [l["price"]["amountNet"] for l in rep["lines"]] == [UNIT, 100_000_000]
    assert [l["price"]["reference"] for l in rep["lines"]] == [False, True] and [l["priceNote"] for l in rep["lines"]] == [None, "Cần báo giá"]
    assert rep["lines"][0]["price"]["noteText"] == "Giá theo cấu hình chuẩn R770, báo giá Q-1"
    assert "BG-2026-001 2026-09-01, Dell VN" in rep["lines"][1]["price"]["noteText"] and "chưa trừ chiết khấu" in rep["lines"][1]["price"]["noteText"]
    assert rep["price"] is None and rep["priceNote"] == "Cần báo giá"
    assert rep["why"].count("Dùng từ 5 năm") == 1                                            # shared sentence once, not per line
    assert rep["lines"][0]["devices"][0]["age"] == "8 năm" and rep["lines"][0]["devices"][0]["serial"] == "SN0"
    w = it["warranty"]                                                                     # Opex 20.000.000 over 2 devices
    assert w["price"]["amountNet"] == 20_000_000 and [x["paidUnitVnd"] for x in w["lines"][0]["devices"]] == [10_000_000, 10_000_000]
    assert it["lifecycle"]["price"] is None and it["lifecycle"]["priceNote"] == "Cần báo giá"     # no price known
    assert any("VMware: 192 core × 1.000.000 đ" in x for x in it["license"]["why"])


def test_warranty_without_paid_opex_needs_a_quote(db):  # noqa: F811
    p, lines, _ = _world(db)
    lines["warranty"].plan_assets = json.dumps([{"serial": "WT-1"}, {"serial": "NEW-9"}])
    db.commit()
    w = _items(dossier.build(db, p, today=TODAY))["warranty"]
    assert w["price"] is None and w["priceNote"] == "Cần báo giá"
    assert w["lines"][0]["price"]["amountNet"] == 10_000_000 and w["lines"][0]["price"]["complete"] is False       # partial, not usable


def test_host_count_drift_after_push_approve_push_again(db):  # Q1
    p, lines, _ = _world(db)
    yp = db.query(ItsmYearPlan).one()
    snap = json.loads(yp.pushed)
    assert _items(dossier.build(db, p, today=TODAY))["capacity"]["warnings"] == []
    p.status = "approved"                                                                  # approved with 3 host ...
    yp.pushed = json.dumps({**snap, "nodes": 4, "amount": 4 * UNIT})                       # ... then Nhu cầu hạ tầng pushes 4
    db.commit()
    cap = _items(dossier.build(db, p, today=TODAY))["capacity"]
    assert len(cap["warnings"]) == 1 and "4 host" in cap["warnings"][0] and "3 host" in cap["warnings"][0]
    assert cap["bom"]["hosts"] == 3 and cap["price"]["amountNet"] == 3 * UNIT              # the approved line's own numbers
    assert not cap["clusters"]                              # no cluster story from the newer push


def test_hand_edited_line_and_changed_source_quote_warn(db):  # noqa: F811
    p, lines, cid = _world(db)
    lines["capacity"].amount_mode, lines["capacity"].amount_net = "manual", 900_000_000
    db.commit()
    cap = _items(dossier.build(db, p, today=TODAY))["capacity"]
    assert len(cap["warnings"]) == 1 and "936.000.000" in cap["warnings"][0] and "900.000.000" in cap["warnings"][0]
    line = db.query(sc.VendorQuoteLine).filter_by(config_id=cid, pn="hw").one()
    line.total_minor += 100_00
    db.commit()
    cap = _items(dossier.build(db, p, today=TODAY))["capacity"]
    assert any("đã đổi" in w for w in cap["warnings"])
    db.query(sc.VendorQuoteLine).delete()
    db.query(sc.VendorQuoteConfig).delete()
    db.query(sc.VendorQuote).delete()
    db.commit()
    cap = _items(dossier.build(db, p, today=TODAY))["capacity"]
    assert cap["bom"] is None and cap["price"] is None and any("không còn" in w for w in cap["warnings"])


def test_year_mapping_with_fiscal_start_month_4(db):  # Q2
    db.add(AppSetting(key="spend.fiscal_start_month", value="4"))
    p, lines, _ = _world(db)
    decoy = _snap(None, nodes=9)
    _year_plan(db, YEAR + 1, decoy)                                  # FY 2027 = 01/04/2027 - 31/03/2028 still reads year plan 2027
    db.commit()
    cap = _items(dossier.build(db, p, today=TODAY))["capacity"]
    assert cap["warnings"] == [] and cap["bom"]["hosts"] == 3 and any(c["name"] == "PROD" for c in cap["clusters"])
    assert fiscal.fiscal_range(YEAR, 4) == (dt.date(2027, 4, 1), dt.date(2028, 3, 31))


def test_query_count_does_not_grow_with_lines(db):  # noqa: F811
    p, lines, _ = _world(db)
    cat = db.query(SpendCategory).filter_by(code="HW_SERVER").one()
    for i in range(2, 6):
        a = DcAsset(asset_key=f"tag:T{i}", category="server", business_function=f"BF{i}", device_id=f"esx{i}", brand="Dell", model="PowerEdge R750",
                    serial=f"SN{i}", serial_key=f"SN{i}", acquired_on=dt.date(2019, 1, 1))
        db.add(a)
        db.flush()
        _line(db, p, cat, "replace", a.id, "1 thiết bị", f"Thay thế R750 — BF{i}", 0)
    db.commit()

    def count(plan):
        n = []
        listener = lambda *a: n.append(1)  # noqa: E731
        event.listen(db.get_bind(), "before_cursor_execute", listener)
        try:
            dossier.build(db, plan, today=TODAY)
        finally:
            event.remove(db.get_bind(), "before_cursor_execute", listener)
        return len(n)

    big = count(p)
    for l in db.query(BudgetPlanLine).filter(BudgetPlanLine.plan_id == p.id, BudgetPlanLine.source == "replace", BudgetPlanLine.title.like("%BF%")):
        db.delete(l)
    db.commit()
    assert big == count(p) and big < 40                                  # 6 replace lines vs 2: same number of statements


# ---------------------------------------------------------------- routes
def _fake_build(price):
    def build(db, plan, today=None):
        ls = db.query(BudgetPlanLine).filter(BudgetPlanLine.plan_id == plan.id, BudgetPlanLine.source == "renewal").all()
        return {"items": [{"lines": [{"id": l.id, "price": price} for l in ls]}]}
    return build


def test_use_price_writes_manual_amount_and_note_and_survives_refresh(app_, admin, monkeypatch):  # noqa: F811
    y = _year()
    _seed(admin, y)
    plan = admin.post("/api/spend/plans", json={"fiscalYear": y, "upliftPct": 5}).json()
    line = next(l for l in plan["lines"] if l["source"] == "renewal")
    price = {"amountNet": 77_000_000, "complete": True, "noteText": "Giá theo BG-2026-001 2026-09-01, Dell VN"}
    monkeypatch.setattr(dossier, "build", _fake_build(price))
    url = f"/api/spend/plans/{plan['id']}/lines/{line['id']}/use-price"
    viewer, ed = _login(app_, "viewer1"), _login(app_, "editor1")
    assert viewer.post(url).status_code == 403
    assert viewer.get(f"/api/spend/plans/{plan['id']}/dossier").status_code == 200       # viewer may read (build is faked)
    r = ed.post(url)
    assert r.status_code == 200, r.text
    got = next(l for l in r.json()["lines"] if l["id"] == line["id"])
    assert (got["amountMode"], got["amountNet"], got["amountGross"]) == ("manual", 77_000_000, 84_700_000)
    assert got["note"] == "Giá theo BG-2026-001 2026-09-01, Dell VN"
    again = next(l for l in ed.post(url).json()["lines"] if l["id"] == line["id"])
    assert again["note"] == got["note"]                                                          # source text not appended twice
    ref = ed.post(f"/api/spend/plans/{plan['id']}/refresh").json()
    kept = next(l for l in ref["lines"] if l["id"] == line["id"])
    assert (kept["amountMode"], kept["amountNet"], kept["note"]) == ("manual", 77_000_000, got["note"])
    monkeypatch.setattr(dossier, "build", _fake_build(None))
    assert ed.post(url).status_code == 409                                                       # "Cần báo giá": nothing to use
    monkeypatch.setattr(dossier, "build", _fake_build({**price, "complete": False}))
    assert ed.post(url).status_code == 409
    s = SessionLocalFor()
    s.query(BudgetPlan).filter_by(id=plan["id"]).update({"status": "approved"})
    s.commit()
    s.close()
    monkeypatch.setattr(dossier, "build", _fake_build(price))
    assert ed.post(url).status_code == 409                                                       # draft only


def SessionLocalFor():
    from app.database import SessionLocal
    return SessionLocal()


# ---------------------------------------------------------------- Gate 2 fixes (M-03b)
def _dev(model, qty=1, cat="network"):
    from types import SimpleNamespace
    return SimpleNamespace(category=cat, brand="Dell", model=model, qty=qty)


def test_g1_replace_price_per_model_and_servers_at_standard_unit(db):  # noqa: F811
    _vendor_quote(db, 1, "Dell VN", dt.date(2026, 9, 1), [("R640", "R640", "bộ", 40_000_000)])
    db.commit()
    group = [_dev("R640", 6), _dev("N3048", 4)]
    p = dossier._replace_price(db, group, None, {}, TODAY)
    assert p["complete"] is False and p["amountNet"] == 6 * 40_000_000 and p["priced"] == 6          # N3048 has no quote
    assert dossier.usable(p) is False
    _vendor_quote(db, 2, "Cisco VN", dt.date(2026, 10, 1), [("N3048", "N3048", "bộ", 25_000_000)])
    db.commit()
    p = dossier._replace_price(db, group, None, {}, TODAY)
    assert (p["complete"], p["reference"], p["amountNet"], p["n"]) == (True, True, 6 * 40_000_000 + 4 * 25_000_000, 10)
    assert dossier.usable(p) is False and "chưa trừ chiết khấu" in p["noteText"] and "cần báo giá thay thế" in p["noteText"]
    std = {"unitPrice": UNIT, "title": "R770", "quoteCode": "Q-1"}
    s = dossier._replace_price(db, [_dev("R640", 6, "server")], std, {}, TODAY)                       # servers: unitPrice x n
    assert (s["amountNet"], s["complete"], s["reference"]) == (6 * UNIT, True, False) and dossier.usable(s)


def test_g2_hand_edited_host_profile_warns_and_has_no_bom(db):  # noqa: F811
    p, lines, _ = _world(db)
    yp = db.query(ItsmYearPlan).one()
    snap = json.loads(yp.pushed)
    snap["profile"] = {**snap["profile"], "coresPerSocket": 32}                                  # 2 x 32C after applying 2 x 16C
    yp.pushed = json.dumps(snap)
    db.commit()
    cap = _items(dossier.build(db, p, today=TODAY))["capacity"]
    assert cap["bom"] is None and cap["price"] is None and len(cap["warnings"]) == 1 and "sửa tay" in cap["warnings"][0]


def test_g3_extend_uses_frozen_devices_and_is_never_priced(db):  # noqa: F811
    p, lines, _ = _world(db)
    cat = db.query(SpendCategory).filter_by(code="HW_SERVER").one()
    a = DcAsset(asset_key="tag:X1", category="server", business_function="ERP", device_id="old1", brand="Dell", model="PowerEdge R750",
                serial="XS1", serial_key="XS1", acquired_on=dt.date(2019, 1, 1))
    db.add(a)
    db.flush()
    _line(db, p, cat, "extend", a.id, "1 thiết bị", "Gia hạn bảo hành dùng tiếp", 0, kind="opex", plan_assets=json.dumps([{"serial": "XS1"}, {"serial": "ZZ"}]))
    db.commit()
    rep = _items(dossier.build(db, p, today=TODAY))["replace"]
    ext = next(l for l in rep["lines"] if l["source"] == "extend")
    assert ext["price"] is None and ext["priceNote"] == "Cần báo giá"
    assert [(d["serial"], d.get("deviceId")) for d in ext["devices"]] == [("XS1", "old1"), ("ZZ", None)]


def test_g4_warranty_price_scaled_to_12_months_and_sums_exactly(db):  # noqa: F811
    p, lines, _ = _world(db)
    wcat = db.query(SpendCategory).filter_by(code="HW_WARR").one()
    ven = db.query(SpendVendor).filter_by(name="Dell").one()
    sers = [f"M{i}" for i in range(10)]
    op = OpexItem(code="OPX-3Y", fiscal_year=2026, category_id=wcat.id, title="BH 3 năm", vendor_id=ven.id, start_date=dt.date(2026, 1, 1),
                  end_date=dt.date(2028, 12, 31), billing_cycle="yearly", amount_net=300_000_000, amount_gross=330_000_000, owner_name="A",
                  status="active", created_by="t")
    db.add(op)
    db.flush()
    db.add_all(OpexAsset(opex_id=op.id, serial=s) for s in sers)
    lines["warranty"].plan_assets = json.dumps([{"serial": s} for s in sers])
    db.commit()
    w = _items(dossier.build(db, p, today=TODAY))["warranty"]
    assert [d["paidUnitVnd"] for d in w["lines"][0]["devices"]] == [10_000_000] * 10             # 300M / 36 months x 12 / 10 devices
    pr = w["lines"][0]["price"]
    assert pr["amountNet"] == 100_000_000 and pr["complete"] and "36 tháng, quy về 12 tháng" in pr["noteText"]
    op.amount_net, op.amount_gross = 300_000_005, 330_000_005                                    # 100.000.002 a year: remainder to the last device
    db.commit()
    paid = dossier._paid_warranty(db, sers)
    assert sum(v["unitVnd"] for v in paid.values()) == 100_000_002 and (paid["M0"]["unitVnd"], paid["M9"]["unitVnd"]) == (10_000_000, 10_000_002)


def _app_world():
    from app.database import SessionLocal
    s = SessionLocal()
    p, lines, _ = _world(s)
    ids = (p.id, {k: l.id for k, l in lines.items()})
    s.close()
    return ids


def _cleanup():
    from app.database import SessionLocal
    from app.solution.models import VendorQuote, VendorQuoteConfig, VendorQuoteLine
    s = SessionLocal()
    for m in (VendorQuoteLine, VendorQuoteConfig, VendorQuote, DcAsset, ItsmYearPlan):
        s.query(m).delete()
    s.commit()
    s.close()


def test_g9_real_build_use_price_capacity_and_warranty_and_dossier_route(app_, admin):  # noqa: F811
    pid, ids = _app_world()
    try:
        ed, nobody = _login(app_, "editor1"), _login(app_, "nobody1")
        assert nobody.get(f"/api/spend/plans/{pid}/dossier").status_code == 403
        d = _login(app_, "viewer1").get(f"/api/spend/plans/{pid}/dossier")
        assert d.status_code == 200 and [i["key"] for i in d.json()["items"]][0] == "capacity"
        url = lambda k: f"/api/spend/plans/{pid}/lines/{ids[k]}/use-price"  # noqa: E731
        assert ed.post(url("capacity"), json={"expectedAmountNet": 1}).status_code == 409          # the user saw another amount
        r = ed.post(url("capacity"), json={"expectedAmountNet": CAP_NODES * UNIT})
        assert r.status_code == 200, r.text
        cap = next(l for l in r.json()["lines"] if l["id"] == ids["capacity"])
        assert (cap["amountMode"], cap["amountNet"]) == ("manual", CAP_NODES * UNIT) and "cấu hình chuẩn R770" in cap["note"]
        w = ed.post(url("warranty"), json={"expectedAmountNet": 20_000_000})
        assert w.status_code == 200, w.text
        got = next(l for l in w.json()["lines"] if l["id"] == ids["warranty"])
        assert got["amountNet"] == 20_000_000
        note = got["note"]
        again = next(l for l in ed.post(url("warranty"), json={"expectedAmountNet": 20_000_000}).json()["lines"] if l["id"] == ids["warranty"])
        assert again["note"] == note                                                                # not longer on a second call
        assert ed.post(url("replace1")).status_code == 409                                          # old-model price: not usable
        from app.database import SessionLocal
        s = SessionLocal()
        s.get(BudgetPlanLine, ids["license"]).included = False
        s.commit()
        s.close()
        x = ed.post(url("license"))
        assert x.status_code == 409 and "không nằm trong kế hoạch" in x.json()["detail"]
    finally:
        _cleanup()


def test_g9_note_replaces_previous_price_sentence(app_, admin, monkeypatch):  # noqa: F811
    y = _year()
    _seed(admin, y)
    plan = admin.post("/api/spend/plans", json={"fiscalYear": y, "upliftPct": 5}).json()
    line = next(l for l in plan["lines"] if l["source"] == "renewal")
    ed = _login(app_, "editor1")
    url = f"/api/spend/plans/{plan['id']}/lines/{line['id']}/use-price"
    monkeypatch.setattr(dossier, "build", _fake_build({"amountNet": 1_000_000, "complete": True, "noteText": "Giá theo BG-1, A"}))
    ed.put(f"/api/spend/plans/{plan['id']}/lines/{line['id']}", json={"note": "Ghi chú riêng. Giá theo BG-0, cũ"})
    r = ed.post(url)
    assert next(l for l in r.json()["lines"] if l["id"] == line["id"])["note"].endswith("Giá theo BG-1, A")
    got = next(l for l in r.json()["lines"] if l["id"] == line["id"])["note"]
    assert "BG-0" not in got and got.count("Giá theo") == 1


def test_h1_h2_totals_split_and_replace_devices_survive_submit(db):  # noqa: F811
    p, lines, _ = _world(db)
    cat = db.query(SpendCategory).filter_by(code="HW_SERVER").one()
    old = _line(db, p, cat, "replace", 999, "1 thiết bị", "Thay thế dòng cũ", 0)           # saved before plan_assets existed
    ren = _line(db, p, cat, "renewal", 998, "OPX-9", "Gia hạn Opex", 15_000_000_000, kind="opex")
    p.status = "submitted"                                                                    # no draft: devices come from the plan line
    db.commit()
    d = dossier.build(db, p, today=TODAY)
    t = d["totals"]
    assert t["itemsGross"] == sum(i["amountGross"] for i in d["items"]) and t["itemsNet"] == sum(i["amountNet"] for i in d["items"])
    assert (t["outsideNet"], t["outsideGross"]) == (ren.amount_net, ren.amount_gross) and ren.amount_net >= 15_000_000_000
    assert t["itemsGross"] + t["outsideGross"] == t["total"] and t["itemsCount"] == t["count"] - 1
    rep = _items(d)["replace"]
    assert rep["lines"][0]["devices"][0]["serial"] == "SN0" and rep["lines"][0]["devices"][0]["age"] == "8 năm" and rep["lines"][0]["price"]
    assert any("Thay thế dòng cũ" in w and "danh sách thiết bị" in w for w in rep["warnings"]) and old.id


def test_h3_excel_keeps_commas_of_the_data(db):  # noqa: F811
    import io
    from openpyxl import load_workbook
    from app import excel_procurement
    p, lines, _ = _world(db)
    lines["replace0"].title = "Thay thế A, B (1,5 TB)"
    db.commit()
    wb = load_workbook(io.BytesIO(excel_procurement.build_xlsx(dossier.build(db, p, today=TODAY), "t")))
    cells = [c.value for row in wb["Dự toán"].iter_rows() for c in row]
    assert "Thay thế A, B (1,5 TB)" in cells and any(isinstance(c, str) and c.startswith("Gợi ý 312.000.000 đ") for c in cells)
