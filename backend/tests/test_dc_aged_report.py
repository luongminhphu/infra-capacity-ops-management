"""Báo cáo thiết bị dùng từ 5 năm: recommend() mọi nhánh, aged_report lọc + đếm theo qty, PDF / Excel route."""
import datetime as dt
import io

from openpyxl import load_workbook

from app import dc_assets
from app.database import SessionLocal
from app.models import DcAsset
from app.spend import fiscal

from test_dc_assets import _book, _upload, clean  # noqa: F401  (fixture)
from test_spend_opex import _cat_id, _login, admin, app_, editor  # noqa: F401  (fixtures)

D = dt.date
TODAY = D(2026, 12, 18)


def _item(hw="none", end=None, dec=None, reason="budget", until=None, kept=False, kept_until=None, dell=None):
    d = {"decision": dec, "reasonLabel": dc_assets.DECISION_REASONS.get(reason, ""), "until": until} if dec else None
    return {"hw": {"state": hw, "endDate": end}, "decision": d, "kept": kept, "keptUntil": kept_until, "dellEnd": dell}


def _rec(**kw):
    r = dc_assets.recommend(_item(**kw), TODAY)
    return r["priority"], r["priorityText"], r["text"]


def test_recommend_every_branch():
    assert _rec(dec="nocover", kept=True, kept_until="2027-06-30") == (
        "review", "Xem lại khi đến hạn", "Dùng tiếp, không mua bảo hành đến 06/2027 — vượt ngân sách; xem lại khi đến hạn")
    assert _rec(dec="extend", kept=True, hw="active", end="2027-03-31", reason="good")[2] == "Dùng tiếp — thiết bị còn tốt; xem lại khi đến hạn"
    assert _rec(dec="extend", kept=True, hw="expired", end="2026-01-31", kept_until="2027-12-31") == (
        "must", "Bắt buộc", "Dùng tiếp đến 12/2027 — cần mua / gia hạn bảo hành phần cứng")
    assert _rec(dec="extend", kept=True, hw="planned", end="2028-12-31")[::2] == ("must", "Dùng tiếp — bảo hành mới chưa bắt đầu")
    assert _rec(dec="replace", hw="active", end="2027-03-31") == ("should", "Nên có", "Thay thế (đã quyết định); còn bảo hành đến 31/03/2027")
    assert _rec(dec="replace", hw="none")[::2] == ("must", "Thay thế (đã quyết định); chưa ghép hợp đồng bảo hành")
    assert _rec(dec="extend", until="2026-06-30", hw="expired", end="2025-12-31") == (
        "must", "Bắt buộc", "Quá hạn xem lại từ 30/06/2026 — quyết định lại; hết bảo hành từ 31/12/2025")
    assert _rec(hw="active", end="2027-03-31")[::2] == ("should", "Lên kế hoạch thay thế trước khi hết bảo hành 31/03/2027, hoặc quyết định dùng tiếp")
    assert _rec(hw="expired", end="2026-01-31")[::2] == ("must", "Thay thế, đưa vào Kế hoạch năm sau (hết bảo hành từ 31/01/2026)")
    assert _rec(hw="none")[::2] == ("must", "Ghép hợp đồng bảo hành hoặc thay thế")
    assert _rec(hw="planned", end="2027-12-31")[::2] == ("must", "Bảo hành mới chưa bắt đầu — lên kế hoạch thay thế")
    # Dell still covers a device that has no Opex warranty: a note, priority unchanged
    assert _rec(hw="none", dell="2027-02-01")[::2] == ("must", "Ghép hợp đồng bảo hành hoặc thay thế. Dell còn bảo hành đến 01/02/2027, chưa ghép Opex")
    assert "Dell" not in _rec(hw="none", dell="2026-01-01")[2] and "Dell" not in _rec(hw="active", end="2027-03-31", dell="2027-02-01")[2]


def test_aged_report_filters_and_counts_by_quantity(app_, admin, clean):
    _upload(admin, "/api/assets/dc/import/commit", _book())
    db = SessionLocal()
    try:
        db.query(DcAsset).filter_by(device_id="svr85").update({"qty": 3})        # 7 years old, 3 devices on one row
        db.query(DcAsset).filter_by(device_id="svr124").update({"acquired_on": None})   # no start date
        db.commit()
        today = fiscal.today_vn()
        lst = dc_assets.listing(db, today, 60, 48, False)
        d = dc_assets.aged_report(db, today, 60, 48, False)
    finally:
        db.close()
    names = {x["deviceId"] for x in d["items"]}
    assert "svr56" not in names and "svr124" not in names       # disposed / no date
    assert {"svr85", "svr99", "SAN3-A300-01", "SAN3-A300-02", "LB_IN_01"} <= names
    assert d["kpis"]["devices"] == lst["summary"]["ge5"] and d["kpis"]["rows"] == len(d["items"])
    assert d["unknown"] == lst["summary"]["unknown"] == 1                                 # svr124
    assert d["kpis"]["must"] + d["kpis"]["should"] + d["kpis"]["review"] == d["kpis"]["devices"]
    assert sum(c["devices"] for c in d["byCategory"]) == d["kpis"]["devices"]
    assert all(r["recommend"]["priority"] == "must" for r in d["items"])                  # nothing covered in this fixture
    assert d["items"][0]["ageMonths"] >= d["items"][-1]["ageMonths"]
    assert all(not r["opex"] and "code" not in r["hw"] for r in d["items"])


def test_routes_pdf_excel_and_contract_codes(app_, admin, editor, clean):
    _upload(admin, "/api/assets/dc/import/commit", _book())
    today = fiscal.today_vn()
    assert editor.post("/api/spend/opex", json={
        "categoryId": _cat_id("HW_SERVER"), "title": "Bảo hành HPE DL360", "vendorName": "HPE", "billingCycle": "yearly",
        "startDate": (today - dt.timedelta(days=30)).isoformat(), "endDate": (today + dt.timedelta(days=300)).isoformat(),
        "amountNet": 50_000_000, "vatPct": 10, "ownerName": "A", "assets": [{"serial": "SGH943XT7P"}]}).status_code == 200
    r = admin.get("/api/assets/dc/aged-report.pdf")
    assert r.status_code == 200 and r.content.startswith(b"%PDF") and ".pdf" in r.headers["content-disposition"]
    r = admin.get("/api/assets/dc/aged-report.xlsx")
    assert r.status_code == 200

    def sheet(resp):
        ws = load_workbook(io.BytesIO(resp.content))["Thiết bị ≥ 5 năm"]
        head = [c.value for c in ws[4]]
        return head, [[c.value for c in row] for row in ws.iter_rows(min_row=5)]
    head, rows = sheet(r)
    n = len(rows)
    assert n == 5 and "Đề xuất" in head and "Hợp đồng HW" in head
    svr85 = next(x for x in rows if x[head.index("Thiết bị")] == "svr85")
    assert svr85[head.index("Hợp đồng HW")].startswith("OPX-") and svr85[head.index("Ưu tiên")] == "Nên có"
    assert isinstance(svr85[head.index("Đưa vào dùng")], dt.datetime)
    nobody = _login(app_, "nobody1")
    head2, rows2 = sheet(nobody.get("/api/assets/dc/aged-report.xlsx"))
    assert len(rows2) == n and "Hợp đồng HW" not in head2
    assert nobody.get("/api/assets/dc/aged-report.pdf").status_code == 200
