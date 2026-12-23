"""Danh mục thiết bị và tủ rack: counts agree with the device list and the 5-year report, site rule, PDF fill, Excel safety."""
import datetime as dt
import io

import pdfplumber
import pytest
from openpyxl import load_workbook

from app import dc_assets
from app.database import SessionLocal
from app.models import DcAsset, utcnow
from app.racks import calc
from app.report_dc_catalog import MAX_DRAWN, build_pdf, mini_rows, render_html
from pdf_fill import page_fill

from test_racks_api import _asset, clean  # noqa: F401,F811  (fixture)
from test_spend_opex import admin, app_  # noqa: F401,F811  (fixtures)

LIMIT, WARN = 60, 54


def _add(admin, name, months=None, rack=None, u=None, **cols):
    aid = _asset(name, f"SN-{name}")
    with SessionLocal() as db:
        a = db.get(DcAsset, aid)
        if months is not None:
            a.acquired_on = dc_assets.add_months(dt.date.today(), -months) - dt.timedelta(days=2)
        for k, v in cols.items():
            setattr(a, k, v)
        db.commit()
    if rack:
        r = admin.put(f"/api/racks/placement/{aid}", json={"rackId": rack, "uStart": u, "uHeight": 2, "powerW": 300})
        assert r.status_code == 200, r.text
    return aid


@pytest.fixture
def fleet(app_, admin, clean):  # noqa: F811
    s1 = admin.post("/api/racks/sites", json={"code": "DC", "name": "Data Center"}).json()["id"]
    s2 = admin.post("/api/racks/sites", json={"code": "DR", "name": "Disaster"}).json()["id"]
    r1 = admin.post("/api/racks", json={"name": "RK-DC", "powerKw": 5, "siteId": s1}).json()["id"]
    r0 = admin.post("/api/racks", json={"name": "RK-NONE", "powerKw": 5}).json()["id"]
    _add(admin, "srv-old", 70, r1, 1, category="server", brand="Dell", model="R640")
    _add(admin, "fw-01", 10, r1, 5, category="network", kind="FW", site_id=s2)       # rack site wins over the device's own
    _add(admin, "lb-none", 61, r0, 1, category="network", kind="LB", site_id=s1)     # in a rack without a site
    _add(admin, "san-lot", 80, category="storage", site_id=s2, qty=4)
    _add(admin, "=cmd()", None, category="other", brand=None, model=None)
    _add(admin, "gone", 90, category="server", removed=True)
    return s1, s2


def _cat(site=None):
    with SessionLocal() as db:
        return dc_assets.catalog(db, utcnow(), LIMIT, WARN, site)


def _names(d):
    return {x["name"] for x in d["items"]}


def test_counts_match_the_list_and_the_aged_report(fleet):
    d = _cat()
    with SessionLocal() as db:
        lst = dc_assets.listing(db, d["today"], LIMIT, WARN, False)["summary"]
        aged = dc_assets.aged_report(db, d["today"], LIMIT, WARN, False)["kpis"]
    k = d["kpis"]
    assert k["devices"] == lst["total"] == 8 and k["ge5"] == aged["devices"] == 6 and k["unknownAge"] == lst["unknown"] == 1
    assert d["level"] == lst["level"] and k["racks"] == 2 and k["unplaced"] == 5
    by = {t["type"]: t for t in d["types"]}
    assert {t: v["devices"] for t, v in by.items()} == {"server": 1, "storage": 4, "lb": 1, "firewall": 1, "other": 1}
    assert by["server"]["u"] == 2 and by["server"]["powerW"] == 300 and by["storage"]["missingPower"] == 4
    assert by["storage"]["powerW"] == 0 and sum(t["u"] for t in d["types"]) == sum(r["usedU"] for r in d["racks"])      # U as the racks count it
    for t in d["types"]:
        assert sum(t[c] for c in dc_assets.COVER_TEXT) == t["devices"]                # every device has exactly one warranty state


def test_sites_and_none_add_up_to_everything(fleet):
    s1, s2 = fleet
    dc, dr, none = _cat(s1), _cat(s2), _cat("none")
    assert _names(dc) == {"srv-old", "fw-01"} and _names(dr) == {"san-lot"} and _names(none) == {"lb-none", "=cmd()"}
    assert [r["name"] for r in dc["racks"]] == ["RK-DC"] and not dr["racks"] and [r["name"] for r in none["racks"]] == ["RK-NONE"]
    assert sum(x["kpis"]["devices"] for x in (dc, dr, none)) == _cat()["kpis"]["devices"]
    assert dc["noSite"] == dr["noSite"] == 2 and none["noSite"] == 0 and _cat()["noSite"] == 0
    assert {x["siteCode"] for x in none["items"]} == {None} and {x["siteCode"] for x in dc["items"]} == {"DC"}      # the site of the rack wins
    assert "2 thiết bị chưa xác định site" in render_html(dc, "x")


def test_nocover_is_not_expired(fleet, admin):  # noqa: F811
    with SessionLocal() as db:
        db.query(DcAsset).filter(DcAsset.device_id == "srv-old").update({"decision": "nocover", "decision_reason": "good"})
        db.commit()
    x = next(x for x in _cat()["items"] if x["name"] == "srv-old")
    assert x["cover"] == "nocover" and _cat()["kpis"]["nocover"] == 1 and _cat()["kpis"]["expired"] == 0


def test_routes_pdf_excel_and_contract_codes(fleet, admin):  # noqa: F811
    s1, _ = fleet
    pdf = admin.get("/api/assets/dc/catalog.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    with pdfplumber.open(io.BytesIO(pdf.content)) as f:
        text = "\n".join(p.extract_text() for p in f.pages)
    for want in ("Danh mục thiết bị và tủ rack", "3.1. RK-DC", "3.2. RK-NONE", "4. Danh mục thiết bị", "Load Balancer", "Số lượng 4", "=cmd()"):
        assert want in text, want
    assert "_DC_" in admin.get(f"/api/assets/dc/catalog.pdf?site={s1}").headers["content-disposition"]
    assert admin.get("/api/assets/dc/catalog.xlsx?site=99999").status_code == 422
    for x in _cat()["items"]:
        assert set(x["hw"]) == {"state", "endDate"} and "vendorId" not in x       # never an Opex code / vendor in the report

    wb = load_workbook(io.BytesIO(admin.get("/api/assets/dc/catalog.xlsx").content))
    assert wb.sheetnames == ["Tổng quan", "Danh mục thiết bị", "Tủ rack", "Mặt tủ"]
    assert len(wb["Tổng quan"]._images) == 5
    ws = wb["Danh mục thiết bị"]
    head = [c.value for c in ws[4]]
    rows = {r[2].value: dict(zip(head, r)) for r in ws.iter_rows(min_row=5) if r[2].value}
    assert len(rows) == 5 and rows["=cmd()"]["Thiết bị"].data_type == "s" and rows["=cmd()"]["Tủ"].value == "Chưa đặt tủ"
    assert rows["srv-old"]["Vị trí U"].value == "U1–2" and isinstance(rows["srv-old"]["Đưa vào dùng"].value, dt.datetime)
    face = wb["Mặt tủ"]
    cells = {c.value: c.coordinate for r in face.iter_rows() for c in r if c.value}
    assert "srv-old\nR640" in cells and any(str(m) == "B46:B47" for m in face.merged_cells.ranges)      # U2–1 of 42: rows 46–47


def test_empty_catalogue(app_, admin, clean):  # noqa: F811
    d = _cat()
    assert d["kpis"]["devices"] == 0 and d["types"] == []
    assert "Chưa có thiết bị" in render_html(d, "x")
    assert admin.get("/api/assets/dc/catalog.xlsx").status_code == 200 and admin.get("/api/assets/dc/catalog.pdf").status_code == 200


def test_names_are_escaped(fleet, admin):  # noqa: F811
    rid = admin.post("/api/racks", json={"name": "<script>x</script>", "uCount": 10}).json()["id"]
    _add(admin, "<img src=x>", 5, rid, 1, brand="<b>", model='"><svg>', business_function="<i>x</i>")
    html = render_html(_cat(), "<u>me</u>")
    for bad in ("<script>", "<img", "<i>x", "<u>me", '"><svg>'):
        assert bad not in html, bad


def test_mini_rows_hold_every_rack():
    for n in range(0, 60):
        for types in (1, 4, 7):
            pages = mini_rows(n, types, 42)
            assert sum(k for p in pages for _, k in p) >= n and all(sum(h for h, _ in p) <= 258.1 for p in pages)
            assert all(h > 40 for p in pages for h, _ in p)


def _big(n_racks, n_devices, u=42):
    now = dt.datetime(2026, 12, 23)
    kinds = ("server", "storage", "network", "router", "lb", "firewall", "other")
    devs = [{"id": i, "uid": f"a{i}", "name": f"dev-{i}", "rackId": i % n_racks + 1, "face": "full", "uStart": 1 + 4 * (i // n_racks % 9), "uHeight": 2, "qty": 1,
             "removed": False, "brand": "B", "model": "M", "declaredW": 200, "weightKg": 10, "draw": kinds[i % 7]} for i in range(n_devices)]
    racks = calc.analyze([{"id": i + 1, "name": f"R{i}", "location": None, "place": "DC", "uCount": u, "powerKw": 5, "warnPct": 80, "maxKg": 800}
                          for i in range(n_racks)], devs, now)
    items = [{**d, "placed": True, "rackName": "R", "uText": "U1", "siteCode": "DC", "location": None, "serial": f"S{d['id']}", "assetTag": "T", "business": "App",
              "acquiredOn": "2022-01-01", "ageText": "4 năm", "hw": {"state": "active", "endDate": "2028-01-01"}, "cover": "active", "noData": False,
              "level": "ok"} for d in devs]
    types = [{"type": t, "label": t, "devices": sum(d["draw"] == t for d in devs), "u": 1, "powerW": 1, "missingPower": 0, "avgMonths": 40, "ge5": 0,
              "active": 1, "expired": 0, "none": 0, "planned": 0, "nocover": 0} for t in kinds]
    kpis = {"devices": n_devices, "racks": n_racks, "freeU": 1, "partnerText": "", "ge5": 0, "unplaced": 0, "unknownAge": 0, "expired": 0, "none": 0}
    return {"today": now.date(), "limitMonths": 60, "site": None, "racks": racks, "items": items, "types": types, "level": "ok", "noSite": 0, "kpis": kpis}


@pytest.mark.slow
@pytest.mark.parametrize("n_racks", [1, 3, 5, 7, MAX_DRAWN, MAX_DRAWN + 1])
def test_pages_are_full(n_racks):
    d = _big(n_racks, max(9, n_racks * 4))
    fills = page_fill(build_pdf(d, "x"))
    assert all(f >= 0.85 for f in fills[:-1]), [round(f, 2) for f in fills]
    drawn = n_racks if n_racks <= MAX_DRAWN else 0
    assert len(fills) >= 2 + drawn
    assert ("Bản vẽ mặt tủ”" in render_html(d, "x")) is not bool(drawn)
