"""Kế hoạch ngân sách năm sau: projection arithmetic (pure) and the plan workflow through the API."""
import datetime as dt
import io
from decimal import Decimal

from openpyxl import load_workbook

from app.database import SessionLocal
from app.spend import fiscal
from app.spend.budget_plan import renewal_terms, uplifted
from app.spend.models import OpexItem
from app.models import AuditLog

from test_spend_opex import _cat_id, _login, admin, app_, editor  # noqa: F401  (fixtures)

D = dt.date


# ---------------------------------------------------------------- pure
def test_renewal_terms_overlapping_the_year():
    # NS-3: terms that merely overlap the year count (they used to be only the ones starting inside it)
    y0, y1 = D(2027, 1, 1), D(2027, 12, 31)
    # yearly term ending mid-year -> the renewal 01/07/2027 (one term, half in 2027)
    assert renewal_terms(D(2026, 7, 1), D(2027, 6, 30), y0, y1) == [(D(2027, 7, 1), D(2028, 6, 30))]
    # yearly term already ended in 2026 and not renewed: its next term started in 2026 and still covers half of 2027
    assert renewal_terms(D(2025, 7, 1), D(2026, 6, 30), y0, y1) == [(D(2026, 7, 1), D(2027, 6, 30)), (D(2027, 7, 1), D(2028, 6, 30))]
    # quarter-long term -> four renewals in 2027
    assert renewal_terms(D(2026, 10, 1), D(2026, 12, 31), y0, y1) == [
        (D(2027, 1, 1), D(2027, 3, 31)), (D(2027, 4, 1), D(2027, 6, 30)), (D(2027, 7, 1), D(2027, 9, 30)), (D(2027, 10, 1), D(2027, 12, 31))]
    # month term starting on the 1st stays on month ends
    assert renewal_terms(D(2026, 12, 1), D(2026, 12, 31), y0, D(2027, 3, 31)) == [
        (D(2027, 1, 1), D(2027, 1, 31)), (D(2027, 2, 1), D(2027, 2, 28)), (D(2027, 3, 1), D(2027, 3, 31))]
    # 30-day term (not whole months) keeps its length in days
    assert renewal_terms(D(2026, 12, 2), D(2026, 12, 31), y0, D(2027, 3, 1)) == [
        (D(2027, 1, 1), D(2027, 1, 30)), (D(2027, 1, 31), D(2027, 3, 1))]
    # 3-year term ending after the year: nothing to plan
    assert renewal_terms(D(2026, 1, 1), D(2028, 12, 31), y0, y1) == []
    # 29/02 term: renewed on 01/03 when the year is not a leap year
    assert renewal_terms(D(2024, 2, 29), D(2025, 2, 28), D(2025, 1, 1), D(2025, 12, 31)) == [(D(2025, 3, 1), D(2026, 2, 28))]
    # fiscal year from April
    assert renewal_terms(D(2026, 4, 1), D(2027, 3, 31), D(2027, 4, 1), D(2028, 3, 31)) == [(D(2027, 4, 1), D(2028, 3, 31))]


def test_uplift_rounding():
    assert uplifted(120_000_000, Decimal("5")) == 126_000_000
    assert uplifted(33_333_333, Decimal("7.5")) == 35_833_333        # 35 833 332.975 -> half up
    assert uplifted(3, Decimal("50")) == 5                            # 4.5 -> 5
    assert uplifted(0, Decimal("10")) == 0


# ---------------------------------------------------------------- API
def _year():
    return fiscal.fiscal_year(fiscal.today_vn(), 1) + 1


def _seed(c, y):
    """Opex / Capex of the current year and of year y (start month 1)."""
    b = y - 1
    o = lambda **kw: c.post("/api/spend/opex", json={  # noqa: E731
        "categoryId": _cat_id(), "vendorName": "Dell Việt Nam", "billingCycle": "yearly", "vatPct": 10,
        "ownerName": "Nguyễn Văn A", **kw}).json()
    a = o(title="Bảo hành Dell R750", startDate=f"{b}-07-01", endDate=f"{y}-06-30", amountNet=120_000_000)
    q = o(title="Giám sát NOC theo quý", startDate=f"{b}-10-01", endDate=f"{b}-12-31", amountNet=30_000_000, billingCycle="quarterly")
    o(title="Khảo sát một lần", startDate=f"{b}-03-01", endDate=f"{b}-03-31", amountNet=10_000_000, billingCycle="one_time")
    d = o(title="License firewall năm sau", startDate=f"{y}-02-01", endDate=f"{y + 1}-01-31", amountNet=50_000_000,
          status="planned", categoryId=_cat_id("LIC_FIREWALL"))
    e = o(title="Dịch vụ đã ngừng", startDate=f"{b}-05-01", endDate=f"{y}-04-30", amountNet=80_000_000)
    assert c.post(f"/api/spend/opex/{e['code']}/stop", json={"reason": "Chuyển nhà cung cấp"}).status_code == 200
    p = c.post("/api/spend/capex", json={"name": "Mở rộng storage", "fiscalYear": y, "ownerName": "Trần B", "items": [
        {"categoryId": _cat_id("HW_STORAGE"), "description": "Thêm 2 shelf", "vendorName": "NetApp", "amountNet": 1_000_000_000,
         "vatPct": 10, "coverageYears": 0}]}).json()
    return a, q, d, p


def test_plan_lines_totals_cap_and_edits(app_, admin):
    y = _year()
    a, q, d, cpx = _seed(admin, y)
    viewer, ed = _login(app_, "viewer1"), _login(app_, "editor1")
    assert viewer.post("/api/spend/plans", json={"fiscalYear": y}).status_code == 403
    plan = ed.post("/api/spend/plans", json={"fiscalYear": y, "upliftPct": 5, "budgetCap": 1_500_000_000}).json()
    assert ed.post("/api/spend/plans", json={"fiscalYear": y}).status_code == 409        # one draft per year
    # NS-3: accrual — the Dell contract (01/07 b – 30/06 y) is half committed (181 / 365 days) and half renewal
    # (01/07 y – 30/06 y+1: 184 of 366 days inside y), the firewall license only its 334 days of y.
    lines = {(l["title"], l["source"]): l for l in plan["lines"]}
    assert set(lines) == {("Bảo hành Dell R750", "committed"), ("Bảo hành Dell R750", "renewal"), ("Giám sát NOC theo quý", "renewal"),
                          ("License firewall năm sau", "committed"), ("Mở rộng storage", "capex")}
    c = lines[("Bảo hành Dell R750", "committed")]
    assert (c["startDate"], c["baseNet"], c["amountGross"], c["vatPct"]) == (f"{y}-01-01", 59_506_849, 65_457_534, 10.0)
    r = lines[("Bảo hành Dell R750", "renewal")]
    assert (r["startDate"], r["terms"], r["baseNet"], r["amountNet"], r["amountGross"]) == \
        (f"{y}-07-01", 1, 60_327_869, 63_344_262, 69_678_688)
    n = lines[("Giám sát NOC theo quý", "renewal")]
    assert (n["terms"], n["baseNet"], n["amountNet"], n["startDate"]) == (4, 120_000_000, 126_000_000, f"{y}-01-01")
    f = lines[("License firewall năm sau", "committed")]
    assert (f["amountNet"], f["amountGross"]) == (45_753_425, 50_328_767)
    s = lines[("Mở rộng storage", "capex")]
    assert (s["source"], s["kind"], s["amountGross"], s["sourceCode"]) == ("capex", "capex", 1_100_000_000, cpx["code"])

    # A new initiative, priority "Nên có"
    plan = ed.post(f"/api/spend/plans/{plan['id']}/lines", json={"kind": "opex", "title": "Dịch vụ SOC 24/7",
                   "categoryId": _cat_id("OUTSOURCED"), "baseNet": 200_000_000, "startDate": f"{y}-04-01"}).json()
    sm = plan["summary"]
    assert sm["total"] == 65_457_534 + 69_678_688 + 138_600_000 + 50_328_767 + 1_100_000_000 + 220_000_000 == 1_644_064_989
    # baseline = the part of each item inside y-1: Dell 184 / 365 days of 132 M, NOC 33 M, one-off 11 M
    assert sm["baseline"] == {"fiscalYear": y - 1, "opex": 66_542_466 + 33_000_000 + 11_000_000, "capex": 0, "total": 110_542_466}
    # quarter of the first start: Dell committed + NOC + firewall 01/02 + storage (no date -> Q1) | SOC 01/04 | Dell renewal 01/07
    assert sm["byQuarter"] == [65_457_534 + 138_600_000 + 50_328_767 + 1_100_000_000, 220_000_000, 69_678_688, 0]
    new_id = next(l["id"] for l in plan["lines"] if l["source"] == "new")
    assert sm["overCap"] == 144_064_989 and sm["cutLineIds"] == [new_id]          # "Nên có" is above the cut line
    assert sm["renewalUplift"] == (63_344_262 - 60_327_869) + 6_000_000

    # Edits: line uplift, a typed amount, leaving a line out needs a reason
    rid, nid, fid = r["id"], n["id"], f["id"]
    plan = ed.put(f"/api/spend/plans/{plan['id']}/lines/{rid}", json={"upliftPct": 10}).json()
    assert next(l for l in plan["lines"] if l["id"] == rid)["amountNet"] == 66_360_656
    plan = ed.put(f"/api/spend/plans/{plan['id']}/lines/{nid}", json={"amountNet": 100_000_000}).json()
    assert next(l for l in plan["lines"] if l["id"] == nid)["amountMode"] == "manual"
    plan = ed.put(f"/api/spend/plans/{plan['id']}/lines/{fid}", json={"included": False}).json()         # no reason needed (owner 17/12)
    assert plan["summary"]["excludedTotal"] == 50_328_768        # gross recomputed from net x VAT on an edit (the exact sum is kept only by refresh)
    # Plan uplift change follows on auto lines only
    plan = ed.put(f"/api/spend/plans/{plan['id']}", json={"upliftPct": 8, "rowVersion": plan["rowVersion"]}).json()
    by = {l["id"]: l for l in plan["lines"]}
    assert by[rid]["amountNet"] == 66_360_656 and by[nid]["amountNet"] == 100_000_000
    assert ed.put(f"/api/spend/plans/{plan['id']}", json={"upliftPct": 9, "rowVersion": 1}).status_code == 409
    assert ed.delete(f"/api/spend/plans/{plan['id']}/lines/{rid}").status_code == 409    # suggested lines are left out, not deleted

    # Refresh keeps edits; the renewal done early adds a committed line, the renewal line of the old item goes stale
    renewed = admin.post(f"/api/spend/opex/{a['code']}/renew", json={"amountNet": 129_000_000}).json()
    plan = ed.post(f"/api/spend/plans/{plan['id']}/refresh").json()
    by = {l["id"]: l for l in plan["lines"]}
    assert by[rid]["stale"] is True and by[nid]["amountNet"] == 100_000_000 and by[fid]["included"] is False
    com = next(l for l in plan["lines"] if l["sourceCode"] == renewed["code"])
    assert (com["source"], com["amountNet"]) == ("committed", 64_852_459)       # 184 of 366 days of the 129 M term
    assert ed.delete(f"/api/spend/plans/{plan['id']}/lines/{rid}").status_code == 200     # stale lines can go


def test_workflow_apply_actuals_and_revision(app_, admin):
    y = _year()
    a, q, d, cpx = _seed(admin, y)
    ed, ap, viewer = _login(app_, "editor1"), _login(app_, "approver1"), _login(app_, "viewer1")
    plan = ed.post("/api/spend/plans", json={"fiscalYear": y}).json()
    pid = plan["id"]
    vendor = admin.get("/api/spend/meta").json()["vendors"][0]["id"]
    plan = ed.post(f"/api/spend/plans/{pid}/lines", json={"kind": "opex", "title": "Dịch vụ SOC 24/7", "categoryId": _cat_id("OUTSOURCED"),
                                                          "baseNet": 200_000_000, "vendorId": vendor, "startDate": f"{y}-04-01"}).json()
    plan = ed.post(f"/api/spend/plans/{pid}/lines", json={"kind": "capex", "title": "Thay core switch", "categoryId": _cat_id("HW_NETWORK"),
                                                          "baseNet": 900_000_000}).json()
    assert ed.post(f"/api/spend/plans/{pid}/submit").json()["status"] == "submitted"
    assert ed.put(f"/api/spend/plans/{pid}", json={"upliftPct": 7}).status_code == 409      # locked while submitted
    assert ed.post(f"/api/spend/plans/{pid}/approve").status_code == 403
    inbox = ap.get("/api/inbox?fresh=true").json()["items"]
    assert any("chờ duyệt" in i["title"] and i["page"] == "spend-plan" for i in inbox)
    plan = ap.post(f"/api/spend/plans/{pid}/approve").json()
    assert plan["status"] == "approved" and plan["approvedBy"] == "approver1"
    assert ed.post(f"/api/spend/plans/{pid}/apply").status_code == 403
    _db = SessionLocal()
    mark = _db.query(AuditLog.id).order_by(AuditLog.id.desc()).limit(1).scalar() or 0
    _db.close()
    out = ap.post(f"/api/spend/plans/{pid}/apply").json()
    assert len(out["applied"]["created"]) == 2 and ap.post(f"/api/spend/plans/{pid}/apply").json()["applied"]["created"] == []
    opx = next(c for c in out["applied"]["created"] if c.startswith("OPX"))
    db = SessionLocal()
    o = db.query(OpexItem).filter_by(code=opx).one()
    assert (o.status, o.fiscal_year, o.amount_net, o.start_date) == ("planned", y, 200_000_000, D(y, 4, 1))
    # AuditLog survives the per-test wipe and codes restart: count only rows logged by this apply
    assert db.query(AuditLog).filter(AuditLog.id > mark, AuditLog.action == "spend.plan.apply", AuditLog.detail.contains(opx)).count() == 1
    db.close()

    # Actuals: the renewal done later counts against its line; an Opex outside the plan is listed
    admin.post(f"/api/spend/opex/{a['code']}/renew", json={"amountNet": 130_000_000})
    admin.post("/api/spend/opex", json={"categoryId": _cat_id(), "vendorName": "HPE", "title": "Hỗ trợ khẩn cấp", "billingCycle": "yearly",
                                        "startDate": f"{y}-05-01", "endDate": f"{y + 1}-04-30", "amountNet": 40_000_000, "vatPct": 10,
                                        "ownerName": "A"})
    plan = viewer.get(f"/api/spend/plans/{pid}").json()
    act = plan["actuals"]
    rline = next(l for l in plan["lines"] if l["title"] == "Bảo hành Dell R750" and l["source"] == "renewal")
    got = act["lines"][str(rline["id"])]
    # the renewal counts the part of its successor inside y (143 M gross, 184 / 366 days), the old item stays with its committed line
    assert (got["actual"], got["variance"]) == (71_890_710, 71_890_710 - 69_678_688)
    cline = next(l for l in plan["lines"] if l["title"] == "Bảo hành Dell R750" and l["source"] == "committed")
    assert act["lines"][str(cline["id"])]["actual"] == 65_457_534
    assert [u["title"] for u in act["unplanned"]] == ["Hỗ trợ khẩn cấp"] and act["unplannedTotal"] == 29_453_552

    # Excel
    r = viewer.get(f"/api/spend/plans/{pid}/export.xlsx")
    assert r.status_code == 200
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Tổng hợp", "Chi tiết", "Theo loại", "Thực hiện"]

    assert ed.post("/api/spend/plans", json={"fiscalYear": y}).status_code == 409     # approved year: revise, not a new plan
    # Revision: v2 copies the lines; approving it supersedes v1
    v2 = ed.post(f"/api/spend/plans/{pid}/revise").json()
    assert (v2["version"], v2["status"], len(v2["lines"])) == (2, "draft", len(plan["lines"]))
    ed.post(f"/api/spend/plans/{v2['id']}/submit")
    ap.post(f"/api/spend/plans/{v2['id']}/approve")
    assert viewer.get(f"/api/spend/plans/{pid}").json()["status"] == "superseded"
    assert [p["version"] for p in viewer.get("/api/spend/plans").json()["items"]] == [2, 1]


def test_line_assets_frozen_list_wins_over_recompute():
    """warranty / extend lines use the devices frozen at refresh; lines saved before that column recompute them."""
    from types import SimpleNamespace
    from app.spend.budget_plan import _line_assets
    ys, ye = D(2031, 1, 1), D(2031, 12, 31)
    frozen = '[{"serial": "AAA1", "description": "x"}]'
    db = SessionLocal()
    try:
        assert _line_assets(db, SimpleNamespace(source="warranty", plan_assets=frozen, source_id=None), ys, ye) == [{"serial": "AAA1", "description": "x"}]
        assert _line_assets(db, SimpleNamespace(source="extend", plan_assets="[]", source_id=7), ys, ye) == []
        assert _line_assets(db, SimpleNamespace(source="extend", plan_assets=None, source_id=None), ys, ye) == []
        assert _line_assets(db, SimpleNamespace(source="warranty", plan_assets=None, source_id=None), ys, ye) == []   # no OME source
        assert _line_assets(db, SimpleNamespace(source="new", plan_assets=None, source_id=None), ys, ye) == []
    finally:
        db.close()


def test_apply_skips_a_line_over_the_opex_device_limit(app_, admin):
    """A warranty / extend line frozen with more devices than one Opex can list (spend.service.MAX_ASSETS = 500) is skipped
    with its reason; the other lines of the approved plan are still created (no 400 that rolls the whole apply back)."""
    import json
    from app.spend import service
    from app.spend.models import BudgetPlan, BudgetPlanLine, OpexAsset, SpendVendor
    y = fiscal.fiscal_year(fiscal.today_vn(), 1) + 4               # far year (limit is + 5): no other test plans it
    ed, ap = _login(app_, "editor1"), _login(app_, "approver1")
    db = SessionLocal()
    v = SpendVendor(name="Dell Limit Test", name_norm="dell limit test", active=True)
    db.add(v)
    db.commit()
    plan = ed.post("/api/spend/plans", json={"fiscalYear": y}).json()
    pid, vendor = plan["id"], v.id
    created = []
    try:
        for title in ("Gia hạn bảo hành 501 máy", "Dịch vụ giám sát"):
            plan = ed.post(f"/api/spend/plans/{pid}/lines", json={"kind": "opex", "title": title, "categoryId": _cat_id(),
                                                                  "baseNet": 10_000_000, "vendorId": vendor, "startDate": f"{y}-01-01"}).json()
        big = db.query(BudgetPlanLine).filter_by(plan_id=pid, title="Gia hạn bảo hành 501 máy").one()
        big.plan_assets = json.dumps([{"serial": f"SN{i:04d}", "description": "x"} for i in range(service.MAX_ASSETS + 1)])
        db.commit()
        assert ed.post(f"/api/spend/plans/{pid}/submit").json()["status"] == "submitted"
        assert ap.post(f"/api/spend/plans/{pid}/approve").json()["status"] == "approved"
        out = ap.post(f"/api/spend/plans/{pid}/apply").json()["applied"]
        created = [c for c in out["created"] if c.startswith("OPX")]
        assert out["skipped"] == ["Gia hạn bảo hành 501 máy: 501 thiết bị, vượt 500 của một khoản — tách dòng"]
        assert len(created) == 1
        o = db.query(OpexItem).filter_by(code=created[0]).one()
        assert o.title == "Dịch vụ giám sát" and db.query(OpexAsset).filter_by(opex_id=o.id).count() == 0
        db.expire_all()
        assert db.query(BudgetPlanLine).filter_by(plan_id=pid, title="Gia hạn bảo hành 501 máy").one().applied_code is None
    finally:
        for code in created:
            db.query(OpexItem).filter_by(code=code).delete(synchronize_session=False)
        db.query(BudgetPlanLine).filter_by(plan_id=pid).delete(synchronize_session=False)
        db.query(BudgetPlan).filter_by(id=pid).delete(synchronize_session=False)
        db.query(SpendVendor).filter_by(id=vendor).delete(synchronize_session=False)
        db.commit()
        db.close()


def test_push_annual_plan_creates_capacity_and_license_lines(app_, admin, monkeypatch):
    """One call refreshes both lines of the draft plan; the existing renewal line stays; a second push updates in place."""
    from app.itsm import annual
    y = _year()
    _seed(admin, y)
    plan = admin.post("/api/spend/plans", json={"fiscalYear": y}).json()
    before = {l["sourceCode"]: l["amountNet"] for l in admin.get(f"/api/spend/plans/{plan['id']}").json()["lines"] if l["source"] == "renewal"}
    assert before

    def canned(price):
        def fake(db, year, now=None):
            lic = {"vmwareCores": 64, "vmwareAmount": 64 * price, "windowsCores": None, "windowsAmount": None, "amount": 64 * price}
            t = {k: 0 for k in ("netVcpu", "netRamGB", "usedVcpu", "usedRamGB", "organicVcpu", "organicRamGB", "knownVcpu", "knownRamGB",
                                "reclaimVcpu", "reclaimRamGB")}
            fc = {"totals": {**t, "nodes": 2, "amount": 800_000_000}, "node": {"name": "2×16 core", "sockets": 2, "coresPerSocket": 16, "ramGB": 512, "unitPrice": 400_000_000},
                  "useFactor": False, "targetPct": 80.0, "clusters": [{"name": "PRD", "nodes": 2, "cpuPct": 70.0, "ramPct": 75.0, "cpuPctAfter": 60.0, "ramPctAfter": 65.0}], "license": lic}
            return {"planYear": y, "forecast": fc, "inputs": {"params": {"vmwarePricePerCore": price, "windowsPricePerCore": None}}}
        return fake

    monkeypatch.setattr(annual, "build", canned(1_000_000))
    r = admin.post(f"/api/itsm/annual/{y}/budget")
    assert r.status_code == 200, r.text
    lines = {l["source"]: l for l in admin.get(f"/api/spend/plans/{plan['id']}").json()["lines"] if l["source"] in ("capacity", "license")}
    assert lines["capacity"]["baseNet"] == 800_000_000
    assert (lines["license"]["baseNet"], lines["license"]["title"], lines["license"]["categoryName"]) == (64_000_000, f"License cho host mới {y}", "License VMware")
    assert lines["license"]["sourceLabel"] == "License host mới"
    after = {l["sourceCode"]: l["amountNet"] for l in admin.get(f"/api/spend/plans/{plan['id']}").json()["lines"] if l["source"] == "renewal"}
    assert after == before
    monkeypatch.setattr(annual, "build", canned(1_500_000))
    assert admin.post(f"/api/itsm/annual/{y}/budget").status_code == 200
    again = [l for l in admin.get(f"/api/spend/plans/{plan['id']}").json()["lines"] if l["source"] == "license"]
    assert [l["baseNet"] for l in again] == [96_000_000]
    from app.itsm.models import ItsmYearPlan       # the frozen result would add lines to every later plan of that year
    s = SessionLocal()
    s.query(ItsmYearPlan).delete()
    s.commit()
    s.close()


# ---------------------------------------------------------------- summary: like-for-like deltas
def _sum(monkeypatch, base_opex, base_capex, lines):
    from types import SimpleNamespace as NS
    from app.spend import budget_plan as bp
    from app.spend.settings import SpendSettings
    kc = {"opex": {1: base_opex}, "capex": {1: base_capex}}
    monkeypatch.setattr(bp, "baseline", lambda db, y, fsm: {
        "fiscalYear": y, "opex": base_opex, "capex": base_capex, "total": base_opex + base_capex,
        "byCategory": {1: base_opex + base_capex}, "byKindCategory": kc})
    ls = [NS(id=i, included=inc, kind=k, amount_gross=a, amount_net=a, base_net=a, source="new", priority="must",
             start_date=None, category_id=1, stale=False, sort_order=i) for i, (k, a, inc) in enumerate(lines, 1)]
    db = SessionLocal()
    try:
        return bp.summary(db, NS(fiscal_year=2027, budget_cap=None), ls, SpendSettings())
    finally:
        db.close()


def test_summary_opex_only_plan_ignores_capex_baseline(app_, monkeypatch):
    s = _sum(monkeypatch, 1_000_000, 9_000_000, [("opex", 1_100_000, True)])
    assert s["deltaOpexPct"] == 10.0
    assert s["deltaCapexPct"] is None
    assert s["deltaPct"] == -89.0                       # legacy total, unchanged
    assert [(c["baseline"], c["plan"], c["deltaPct"]) for c in s["byCategory"]] == [(1_000_000, 1_100_000, 10.0)]


def test_summary_with_capex_line_compares_both_kinds(app_, monkeypatch):
    s = _sum(monkeypatch, 1_000_000, 9_000_000, [("opex", 900_000, True), ("capex", 4_500_000, True)])
    assert s["deltaOpexPct"] == -10.0 and s["deltaCapexPct"] == -50.0
    assert [(c["baseline"], c["plan"], c["deltaPct"]) for c in s["byCategory"]] == [(10_000_000, 5_400_000, -46.0)]


def test_summary_zero_or_excluded_capex_is_not_compared(app_, monkeypatch):
    for capex_line in (("capex", 0, True), ("capex", 4_500_000, False)):
        s = _sum(monkeypatch, 1_000_000, 9_000_000, [("opex", 1_000_000, True), capex_line])
        assert s["capexPlanned"] == 0 and s["deltaCapexPct"] is None
        assert [(c["baseline"], c["plan"], c["deltaPct"]) for c in s["byCategory"]] == [(1_000_000, 1_000_000, 0.0)]


def test_summary_zero_baseline_gives_no_percentage(app_, monkeypatch):
    s = _sum(monkeypatch, 0, 0, [("opex", 500_000, True), ("capex", 700_000, True)])
    assert s["deltaOpexPct"] is None and s["deltaCapexPct"] is None and s["deltaPct"] is None
    assert s["byCategory"][0]["deltaPct"] is None


def test_deleted_draft_comes_back_as_it_was(app_, admin):
    y = _year()
    _seed(admin, y)
    ed, viewer = _login(app_, "editor1"), _login(app_, "viewer1")
    plan = ed.post("/api/spend/plans", json={"fiscalYear": y, "upliftPct": 5, "budgetCap": 1_500_000_000}).json()
    pid = plan["id"]
    plan = ed.post(f"/api/spend/plans/{pid}/lines", json={"kind": "opex", "title": "Dịch vụ SOC 24/7", "categoryId": _cat_id("OUTSOURCED"),
                                                          "baseNet": 200_000_000, "startDate": f"{y}-04-01"}).json()
    ed.put(f"/api/spend/plans/{pid}/lines/{plan['lines'][0]['id']}", json={"included": False})
    before = ed.get(f"/api/spend/plans/{pid}").json()
    assert ed.delete(f"/api/spend/plans/{pid}").status_code == 200 and ed.get(f"/api/spend/plans/{pid}").status_code == 404
    assert viewer.post(f"/api/spend/plans/{pid}/restore").status_code == 403
    r = ed.post(f"/api/spend/plans/{pid}/restore")
    assert r.status_code == 200 and r.json() == before
    assert ed.post(f"/api/spend/plans/{pid}/restore").status_code == 409                    # once
    # another draft of the year took the place: refused, that draft stays
    ed.delete(f"/api/spend/plans/{pid}")
    new = ed.post("/api/spend/plans", json={"fiscalYear": y}).json()
    assert ed.post(f"/api/spend/plans/{pid}/restore").status_code == 409
    assert ed.get(f"/api/spend/plans/{new['id']}").json()["upliftPct"] == new["upliftPct"]
