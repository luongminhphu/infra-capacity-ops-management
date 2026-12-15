"""Rack & điện PDF / Excel: same dict as /api/racks, source of power numbers on every output, readable by a viewer."""
import io

from openpyxl import load_workbook

from app.hardware.models import HwDeviceState
from app.models import DcAsset
from app.racks.text import power_source_text, u_text

from test_racks_api import _asset, clean  # noqa: F401  (fixture)
from test_spend_opex import _login, admin, app_  # noqa: F401,F811  (fixtures)


def test_labels():
    assert power_source_text({"powerSource": "declared"}) == "Khai tay"
    assert power_source_text({"powerSource": "measured", "powerBasis": "peak", "sinceDate": "01/12/2026"}) == "Đo qua OME (đỉnh từ 01/12/2026)"
    assert power_source_text({"powerSource": "measured", "powerBasis": "avg"}) == "Đo qua OME (trung bình)"
    assert power_source_text({"powerSource": "unknown"}) == "Chưa có"
    assert u_text({"uStart": 5, "uHeight": 2}) == "U5–6" and u_text({"uStart": 5, "uHeight": 0}) == "U5" and u_text({}) == "—"


def test_reports_carry_racks_devices_and_missing_ome(app_, admin, clean):
    rid = admin.post("/api/racks", json={"name": "R-RPT", "uCount": 42, "powerKw": 1}).json()["id"]
    a, b = _asset("svr-a", "SNA"), _asset("svr-b", "SNB")
    assert admin.put(f"/api/racks/placement/{a}", json={"rackId": rid, "uStart": 5, "uHeight": 2, "powerW": 500}).status_code == 200
    assert admin.put(f"/api/racks/placement/{b}", json={"rackId": rid, "uStart": 6, "uHeight": 2, "powerW": 300}).status_code == 200   # overlaps U6
    assert admin.post(f"/api/racks/{rid}/items", json={"kind": "patch_panel", "label": "PP-01", "uStart": 10}).status_code == 200
    from app.database import SessionLocal
    with SessionLocal() as db:
        db.add(HwDeviceState(source_key="ome-t", device_id=1, name="ome-only", service_tag="OMEONLY1", model="PowerEdge R760", status="ok"))
        db.commit()
    viewer = _login(app_, "viewer1")
    pdf = viewer.get("/api/racks/report.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    r = viewer.get("/api/racks/report.xlsx")
    assert r.status_code == 200
    wb = load_workbook(io.BytesIO(r.content))
    rack = {row[0]: row for row in wb["Rack"].iter_rows(min_row=1, values_only=True) if row[0]}
    assert rack["R-RPT"][3] == 4 and rack["R-RPT"][7] == 800            # U5-7 (overlap on U6) + patch panel U10 · 500 + 300 W, passive 0 W
    devs = [row for row in wb["Thiết bị"].iter_rows(values_only=True) if row[0] == "R-RPT"]
    by = {x[1]: x for x in devs}
    assert sorted(by) == ["PP-01", "svr-a", "svr-b"] and by["svr-a"][8] == "Khai tay" and by["svr-a"][4] == "Cả thân"
    assert by["PP-01"][2:6] == ("Patch Panel", "U10", "Sau", 1) and by["PP-01"][6] == "—" and by["PP-01"][7] == 0 and by["PP-01"][8] == "Thụ động"
    assert any("chồng" in str(row[1]) for row in wb["Lỗi vị trí"].iter_rows(values_only=True))
    assert any(row[1] == "OMEONLY1" for row in wb["Máy OME chưa có"].iter_rows(values_only=True))


def test_report_escapes_names_and_shows_note(app_, admin, clean):
    from app.database import SessionLocal
    from app.racks import service
    from app.report_racks import render_html
    rid = admin.post("/api/racks", json={"name": "<script>x</script>", "uCount": 42, "powerKw": 1}).json()["id"]
    a, b = _asset("<script>x</script>", "DUPSN01"), _asset("svr-b", "DUPSN01")
    for i, aid in enumerate((a, b)):
        assert admin.put(f"/api/racks/placement/{aid}", json={"rackId": rid, "uStart": 1 + 2 * i, "uHeight": 2, "powerW": 100}).status_code == 200
    import datetime as dt
    with SessionLocal() as db:
        html = render_html(service.report(db, dt.datetime.utcnow()), "<script>x</script>")
    assert "<script>" not in html and "&lt;script&gt;x&lt;/script&gt;" in html
    assert "trùng serial" in html                                       # note printed under the device name


def test_junk_tag_counted_and_removed_asset_linked(app_, admin, clean):
    from app.database import SessionLocal
    gone = _asset("gone", "GONE001")
    with SessionLocal() as db:
        db.get(DcAsset, gone).removed = True
        for n, tag in ((1, ""), (2, "000000"), (3, "GONE001"), (4, "REAL0004")):
            db.add(HwDeviceState(source_key="ome-t", device_id=n, service_tag=tag, name=f"s{n}", model="m", status="ok"))
        db.commit()
    rep = admin.get("/api/racks").json()
    assert rep["omeNoTag"] == 2
    assert {m["serviceTag"]: m["removedAssetId"] for m in rep["omeMissing"]} == {"GONE001": gone, "REAL0004": None}
    assert rep["kpis"]["omeMissing"] == 2 and rep["worst"] == "ok"
