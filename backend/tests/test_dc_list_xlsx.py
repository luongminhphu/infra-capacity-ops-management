"""Excel "Danh sách thiết bị" sent to Audit: rows of the page, totals, status rules as written in its Giải thích sheet, nothing internal inside."""
import datetime as dt
import io

import pytest
from openpyxl import load_workbook

from app import dc_assets
from app.database import SessionLocal
from app.models import AuditLog, DcAsset
from app.spend.models import SpendCategory, SpendVendor

from test_dc_catalog import _add
from test_racks_api import clean  # noqa: F401,F811  (fixture)
from test_spend_opex import _login, admin, app_  # noqa: F401,F811  (fixtures)

URL = "/api/assets/dc/list.xlsx"
NEXT = dt.date.today() + dt.timedelta(days=300)
PAST = dt.date.today() - dt.timedelta(days=30)


def _warranty(admin, serial, end, start=None):
    with SessionLocal() as db:
        cid = db.query(SpendCategory.id).filter(SpendCategory.grp == "hw_warranty").first()[0]
    r = admin.post("/api/spend/opex", json={"categoryId": cid, "title": "HD-MAT", "vendorName": "NCC-MAT", "billingCycle": "yearly", "ownerName": "A",
                   "startDate": (start or end - dt.timedelta(days=360)).isoformat(), "endDate": end.isoformat(), "amountNet": 1000, "vatPct": 10, "assets": [{"serial": serial}]})
    assert r.status_code == 200, r.text


@pytest.fixture
def fleet(app_, admin, clean):  # noqa: F811
    ids = {n: _add(admin, n, m, category=c, serial_key=dc_assets.serial_key(f"SN-{n}"), **kw) for n, m, c, kw in (
        ("old-none", 70, "server", {"qty": 3}), ("old-active", 70, "server", {}), ("old-extend", 70, "storage", {"decision": "extend", "decision_reason": "budget",
         "decision_note": "GHI-CHU-MAT", "decision_until": NEXT}), ("overdue", 70, "server", {"decision": "extend", "decision_reason": "good", "decision_until": PAST}), ("near", 50, "network", {}), ("new", 5, "network", {}), ("new-expired", 5, "network", {}),
        ("nodate", None, "server", {}), ("nocover", 80, "server", {"decision": "nocover", "decision_reason": "good"}),
        ("gone", 90, "server", {"removed": True, "disposed_on": PAST, "exit_kind": "dispose"}), ("=cmd()", 1, "other", {"location": None}))}
    for n, end in (("old-active", NEXT), ("old-extend", NEXT), ("overdue", NEXT), ("new-expired", PAST), ("nocover", PAST), ("nodate", PAST)):
        _warranty(admin, f"SN-{n}", end)
    return ids


def _get(admin, ids, filters=""):
    r = admin.post(URL, json={"ids": ids, "filters": filters})
    assert r.status_code == 200, r.text
    return load_workbook(io.BytesIO(r.content))


def _table(ws):
    head = next(r for r in range(1, 9) if ws.cell(r, 1).value == "STT")
    names = [c.value for c in ws[head]]
    return names, {row[2].value: dict(zip(names, row)) for row in ws.iter_rows(min_row=head + 1) if row[0].value}


def test_status_follows_the_written_rules(fleet, admin):  # noqa: F811
    wb = _get(admin, list(fleet.values()))
    _, rows = _table(wb["Danh sách thiết bị"])
    got = {n: rows[n]["Trạng thái"].value for n in fleet}
    assert got == {"old-none": "VƯỢT NGƯỠNG", "old-active": "CẢNH BÁO", "old-extend": "THEO DÕI", "overdue": "CẢNH BÁO", "near": "THEO DÕI", "new-expired": "THEO DÕI", "new": "AN TOÀN",
                   "nocover": "AN TOÀN", "=cmd()": "AN TOÀN", "nodate": "Chưa đủ dữ liệu", "gone": "Đã thanh lý"}
    assert rows["nocover"]["Bảo hành phần cứng"].value == "Không mua bảo hành" and rows["new-expired"]["Bảo hành phần cứng"].value == "Đã hết hạn"
    assert isinstance(rows["new"]["Đưa vào dùng"].value, dt.datetime) and rows["gone"]["Tuổi (năm)"].value is None
    assert rows["=cmd()"]["Thiết bị"].data_type == "s"
    assert rows["old-extend"]["Quyết định vòng đời"].value == f"Dùng tiếp, gia hạn Opex · Vượt ngân sách · xem lại {NEXT:%d/%m/%Y}"
    assert rows["overdue"]["Quyết định vòng đời"].value == f"Dùng tiếp, gia hạn Opex · Thiết bị còn tốt · quá hạn xem lại từ {PAST:%d/%m/%Y}"
    legend = {r[1].value for r in wb["Giải thích"].iter_rows(min_row=5)}
    assert set(got.values()) | set(dc_assets.COVER_TEXT.values()) <= legend


def test_totals_add_up_and_match_the_catalogue(fleet, admin):  # noqa: F811
    ws = _get(admin, list(fleet.values()), "Tìm: =x")["Tổng quan"]
    cells = {r[0].value: [c.value for c in r] for r in ws.iter_rows()}
    total = cells["Tổng"]
    assert total[1] == 12 and sum(total[2:6]) == 12 and sum(total[6:11]) == 12            # qty 3 counted, "gone" left out
    from app.models import utcnow
    with SessionLocal() as db:
        k = dc_assets.catalog(db, utcnow(), 60, 48)["kpis"]
    assert (total[1], total[4], total[6], total[7], total[8], total[10]) == (k["devices"], k["ge5"], k["active"], k["expired"], k["none"], k["nocover"])
    assert sum(v for r in ws.iter_rows() for v in [r[3].value] if r[0].value in ("VƯỢT NGƯỠNG", "CẢNH BÁO", "THEO DÕI", "AN TOÀN", "Chưa đủ dữ liệu")) == 12
    assert cells["Bộ lọc"][1] == "Tìm: =x" and cells["Số dòng"][1] == "11 trên 11 dòng của sổ thiết bị"


def test_only_the_asked_rows_and_nothing_internal(fleet, admin):  # noqa: F811
    wb = _get(admin, [fleet["old-extend"], fleet["new"], fleet["new"], 999999])
    names, rows = _table(wb["Danh sách thiết bị"])
    assert set(rows) == {"old-extend", "new"} and "Nhà cung cấp" in names
    assert "2 trên 11" in wb["Tổng quan"]["B5"].value
    text = " ".join(str(c.value) for ws in wb for r in ws.iter_rows() for c in r)
    assert "GHI-CHU-MAT" not in text and "HD-MAT" not in text and "OPX" not in text.upper()
    with SessionLocal() as db:
        log = db.query(AuditLog).filter(AuditLog.action == "dc_assets.list.download").order_by(AuditLog.id.desc()).first()
        assert '"rows": 2' in log.detail


def test_supplier_needs_spend_access(fleet, app_, admin):  # noqa: F811
    with SessionLocal() as db:
        db.get(DcAsset, fleet["new"]).vendor_id = db.query(SpendVendor.id).filter(SpendVendor.name == "NCC-MAT").scalar()
        db.commit()
    texts = [" ".join(str(c.value) for ws in _get(who, [fleet["new"]]) for r in ws.iter_rows() for c in r) for who in (admin, _login(app_, "nobody1"))]
    assert "NCC-MAT" in texts[0] and "NCC-MAT" not in texts[1] and "Nhà cung cấp" not in texts[1]


@pytest.mark.parametrize("ids, code", [(None, 400), ([], 400), ("1", 400), ([True], 400), (["x"], 400), (list(range(1, 5002)), 400), ([999999], 404)])
def test_bad_ids(fleet, admin, ids, code):  # noqa: F811
    assert admin.post(URL, json={"ids": ids}).status_code == code


def test_component_is_listed_but_not_counted(fleet, admin):  # noqa: F811
    with SessionLocal() as db:
        db.get(DcAsset, fleet["new"]).parent_id = fleet["old-active"]
        db.get(DcAsset, fleet["new"]).slot = "Controller A"
        db.commit()
    wb = _get(admin, [fleet["new"], fleet["old-active"]])
    row = _table(wb["Danh sách thiết bị"])[1]["new"]
    assert [row[h].value for h in ("Trạng thái", "Tuổi (năm)", "Bảo hành phần cứng", "Bảo hành đến")] == ["Thành phần", None, "Theo thiết bị cha", None]
    assert next(r[1].value for r in wb["Tổng quan"].iter_rows() if r[0].value == "Tổng") == 1
