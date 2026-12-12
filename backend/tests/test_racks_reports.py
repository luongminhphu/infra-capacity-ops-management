"""Rack & điện PDF / Excel: same dict as /api/racks, source of power numbers on every output, readable by a viewer."""
import io

from openpyxl import load_workbook

from app.hardware.models import HwDeviceState
from app.racks.text import power_source_text, u_text

from test_racks_api import _asset, clean  # noqa: F401  (fixture)
from test_spend_opex import _login, admin, app_  # noqa: F401,F811  (fixtures)


def test_labels():
    assert power_source_text({"powerSource": "declared"}) == "Khai tay"
    assert power_source_text({"powerSource": "measured", "powerBasis": "peak", "sinceAt": "2026-12-01T00:00:00+00:00"}) == "Đo qua OME (đỉnh từ 01/12/2026)"
    assert power_source_text({"powerSource": "measured", "powerBasis": "avg"}) == "Đo qua OME (trung bình)"
    assert power_source_text({"powerSource": "unknown"}) == "Chưa có"
    assert u_text({"uStart": 5, "uHeight": 2}) == "U5–6" and u_text({"uStart": 5, "uHeight": 0}) == "U5" and u_text({}) == "—"


def test_reports_carry_racks_devices_and_missing_ome(app_, admin, clean):
    rid = admin.post("/api/racks", json={"name": "R-RPT", "uCount": 42, "powerKw": 1}).json()["id"]
    a, b = _asset("svr-a", "SNA"), _asset("svr-b", "SNB")
    assert admin.put(f"/api/racks/placement/{a}", json={"rackId": rid, "uStart": 5, "uHeight": 2, "powerW": 500}).status_code == 200
    assert admin.put(f"/api/racks/placement/{b}", json={"rackId": rid, "uStart": 6, "uHeight": 2, "powerW": 300}).status_code == 200   # overlaps U6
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
    assert rack["R-RPT"][3] == 3 and rack["R-RPT"][7] == 800            # U5-7 used (overlap on U6) · 500 + 300 W
    devs = [row for row in wb["Thiết bị"].iter_rows(values_only=True) if row[0] == "R-RPT"]
    assert sorted(x[1] for x in devs) == ["svr-a", "svr-b"] and {x[6] for x in devs} == {"Khai tay"}
    assert any("chồng" in str(row[1]) for row in wb["Lỗi vị trí"].iter_rows(values_only=True))
    assert any(row[1] == "OMEONLY1" for row in wb["Máy OME chưa có"].iter_rows(values_only=True))
