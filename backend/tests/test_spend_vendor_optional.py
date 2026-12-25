"""NS-1: an Opex item may be planned without a vendor; the vendor is required once it is active / has a contract."""
import datetime as dt

import pytest
from sqlalchemy.exc import IntegrityError

from app import dc_assets
from app.database import SessionLocal
from app.routers import spend_proposals
from app.spend import report, service
from app.spend.models import Contract, OpexItem, SpendVendor
from app.spend.settings import SpendSettings

from test_spend_import import OPEX_FILE, Y, _post, _xlsx
from test_spend_opex import _cat_id, _login, _opex, admin, app_, editor  # noqa: F401  (fixtures)


def _nov(**kw):
    return {k: v for k, v in _opex(**kw).items() if k != "vendorName"}


def _vendor(db, name):
    v = SpendVendor(name=name, name_norm=name.lower(), active=True)
    db.add(v)
    db.flush()
    return v.id


def _planned(c, **kw):
    r = c.post("/api/spend/opex", json=_nov(**{"status": "planned", "assets": [], **kw}))
    assert r.status_code == 200, r.text
    return r.json()


def test_create_planned_without_vendor_active_needs_one(app_, editor):
    o = _planned(editor)
    assert o["vendorId"] is None and o["status"] == "planned"
    r = editor.post("/api/spend/opex", json=_nov(assets=[]))
    assert r.status_code == 400 and "nhà cung cấp" in r.text
    r = editor.post("/api/spend/opex", json=_nov(status="planned", vendorName="  ", assets=[]))
    assert r.status_code == 200 and r.json()["vendorId"] is None


def test_confirm_takes_the_single_contract_vendor(app_, admin):
    none, one, two = _planned(admin, title="A"), _planned(admin, title="B"), _planned(admin, title="C")
    assert admin.post(f"/api/spend/opex/{none['code']}/confirm").status_code == 409
    db = SessionLocal()
    v1, v2 = _vendor(db, "NCC Một"), _vendor(db, "NCC Hai")
    db.add_all([Contract(code="HD-1", title="h", opex_id=one["id"], vendor_id=v1, status="draft", created_by="t"),
                Contract(code="HD-2", title="h", opex_id=two["id"], vendor_id=v1, status="draft", created_by="t"),
                Contract(code="HD-3", title="h", opex_id=two["id"], vendor_id=v2, status="draft", created_by="t")])
    db.commit()
    db.close()
    r = admin.post(f"/api/spend/opex/{one['code']}/confirm")
    assert r.status_code == 200 and r.json()["vendorId"] == v1 and r.json()["status"] == "active"
    assert admin.post(f"/api/spend/opex/{two['code']}/confirm").status_code == 409


def test_reactivate_without_vendor_returns_to_planned(app_, admin):
    o = _planned(admin)
    assert admin.post(f"/api/spend/opex/{o['code']}/stop", json={"reason": "Dừng"}).status_code == 200
    r = admin.post(f"/api/spend/opex/{o['code']}/reactivate")
    assert r.status_code == 200 and r.json()["status"] == "planned" and r.json()["vendorId"] is None


def test_edit_without_vendor_key_keeps_vendor(app_, admin):
    o = _planned(admin)
    body = {k: o[k] for k in ("categoryId", "title", "startDate", "endDate", "amountNet", "ownerName")}
    r = admin.put(f"/api/spend/opex/{o['code']}", json={**body, "vendorName": "NCC Giữ", "rowVersion": o["rowVersion"]})
    assert r.status_code == 200 and r.json()["vendorName"] == "NCC Giữ"
    r2 = admin.put(f"/api/spend/opex/{o['code']}", json={**body, "rowVersion": r.json()["rowVersion"]})
    assert r2.status_code == 200 and r2.json()["vendorName"] == "NCC Giữ"
    r3 = admin.put(f"/api/spend/opex/{o['code']}", json={**body, "vendorName": "", "rowVersion": r2.json()["rowVersion"]})
    assert r3.status_code == 200 and r3.json()["vendorId"] is None


def test_contract_on_opex_needs_a_vendor_and_does_not_write_it_back(app_, admin):
    o = _planned(admin)
    body = {"title": "HD thuê", "opexCode": o["code"]}
    r = admin.post("/api/spend/contracts", json=body)
    assert r.status_code == 400 and "nhà cung cấp" in r.text
    r = admin.post("/api/spend/contracts", json={**body, "vendorName": "Dell Việt Nam"})
    assert r.status_code == 200 and r.json()["vendorName"] == "Dell Việt Nam"
    assert admin.get(f"/api/spend/opex/{o['code']}").json()["vendorId"] is None


def test_apply_plan_creates_planned_opex_for_a_line_without_vendor(app_, admin):
    from app.spend import fiscal
    y = fiscal.fiscal_year(fiscal.today_vn(), 1) + 3
    ed, ap = _login(app_, "editor1"), _login(app_, "approver1")
    pid = ed.post("/api/spend/plans", json={"fiscalYear": y}).json()["id"]
    ed.post(f"/api/spend/plans/{pid}/lines", json={"kind": "opex", "title": "Dịch vụ chưa chọn NCC", "categoryId": _cat_id("OUTSOURCED"),
                                                   "baseNet": 10_000_000, "startDate": f"{y}-01-01"})
    assert ed.post(f"/api/spend/plans/{pid}/submit").json()["status"] == "submitted"
    assert ap.post(f"/api/spend/plans/{pid}/approve").json()["status"] == "approved"
    out = ap.post(f"/api/spend/plans/{pid}/apply").json()["applied"]
    assert out["skipped"] == [] and len(out["created"]) == 1
    db = SessionLocal()
    o = db.query(OpexItem).filter_by(code=out["created"][0]).one()
    assert (o.status, o.vendor_id, o.amount_net) == ("planned", None, 10_000_000)
    db.close()


def test_import_planned_without_vendor_ok_active_error_new_vendor_not_duplicate(app_, admin):
    head = OPEX_FILE[0]
    row = lambda title, vendor, start, status=None: [1, "Bảo hành máy chủ", title, vendor, start, f"31/12/{Y + 1}", 10_000_000, 10,  # noqa: E731
                                                     None, status, None, None]
    # one stored item without a vendor, same title + start as the "ABC" row below
    stored = _planned(admin, title="Dịch vụ X", startDate=f"{Y + 1}-01-01", endDate=f"{Y + 1}-12-31")
    rows = [head,
            row("Dịch vụ A", None, f"01/01/{Y + 1}", "Dự kiến"),
            row("Dịch vụ B", None, f"01/01/{Y}", "Đang hiệu lực"),
            row("Dịch vụ X", "ABC", f"01/01/{Y + 1}", "Dự kiến"),
            row("Dịch vụ X", None, f"01/01/{Y + 1}", "Dự kiến")]
    pv = _post(admin, "/api/spend/import/preview?kind=opex", _xlsx(rows)).json()
    by = {r["row"]: r for r in pv["rows"]}
    assert by[4]["action"] == "create" and by[4]["status"] == "planned"
    assert by[5]["action"] == "error" and "Thiếu nhà cung cấp" in by[5]["errors"][0]
    assert by[6]["action"] == "create"                                   # new vendor: not a duplicate of the vendor-less item
    assert by[7]["action"] == "skip" and stored["code"] in by[7]["skipReason"]


def test_dc_assets_links_planned_item_without_vendor(app_, admin):
    _planned(admin, assets=[{"serial": "SN-NOV-1"}])
    db = SessionLocal()
    try:
        links = dc_assets.opex_links(db, [dc_assets.serial_key("SN-NOV-1")])
    finally:
        db.close()
    (item,) = links[dc_assets.serial_key("SN-NOV-1")]
    assert item["vendor"] == "—" and item["status"] == "planned"


def test_report_and_proposal_show_a_dash_for_no_vendor(app_, admin):
    o = _planned(admin, startDate="2026-01-01", endDate="2026-12-31", amountNet=100_000_000)
    cfg, today = SpendSettings(fiscal_start_month=1), dt.date(2026, 11, 14)
    db = SessionLocal()
    try:
        assert report.build_budget_report(db, report.parse_filters({}, cfg, today), cfg, today)["vendorsOther"]["unassigned"] == 110_000_000
        row = next(r for r in report._rows(db, report.parse_filters({}, cfg, today), service.Lookups(db), cfg.fiscal_start_month, today) if r.get("code") == o["code"])
        assert row["vendor"] == "—" and row["vendorId"] is None
        payload = {"khoan_opex": [{"ma": o["code"], "noi_dung": "x", "nha_cung_cap": None, "hieu_luc_tu": dt.date(2026, 1, 1),
                                   "hieu_luc_den": dt.date(2026, 12, 31), "truoc_vat": 1, "sau_vat": 1}],
                   "tong_truoc_vat": 1, "tong_sau_vat": 1}
        cells = [c for r in spend_proposals._data_table(payload) for c in r]
        assert "None" not in cells and "—" in cells
    finally:
        db.close()


def test_database_refuses_an_active_item_without_vendor(app_, admin):
    o = _planned(admin)
    db = SessionLocal()
    try:
        db.get(OpexItem, o["id"]).status = "active"
        with pytest.raises(IntegrityError):
            db.flush()
    finally:
        db.rollback()
        db.close()
