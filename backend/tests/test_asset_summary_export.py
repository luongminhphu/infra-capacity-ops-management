"""Tổng hợp tài sản: JSON / PDF / Excel from one licensing.summary.build(); closed to owner-scope accounts."""
import io

from openpyxl import load_workbook

from app.database import SessionLocal
from app.models import AppSetting
from test_spend_opex import _login, admin, app_  # noqa: F401  (fixtures)

SHEETS = ["Nhu cầu license", "Phần cứng", "HĐH guest", "Endpoint", "VM thiếu Sophos", "Phần mềm"]


def test_summary_routes(app_, admin):  # noqa: F811
    j = admin.get("/api/licensing/summary")
    assert j.status_code == 200 and j.json()["licenseOn"] is True
    pdf = admin.get("/api/licensing/summary.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    x = admin.get("/api/licensing/summary.xlsx")
    assert x.status_code == 200 and load_workbook(io.BytesIO(x.content)).sheetnames == SHEETS
    assert _login(app_, "viewer1").get("/api/licensing/summary").status_code == 200


def test_summary_closed_to_owner_scope(app_, admin):  # noqa: F811
    from app.models import User

    def scope(v):
        db = SessionLocal()
        db.query(User).filter_by(username="viewer1").update({"access_scope": v})
        db.commit()
        db.close()
    scope("owner")
    try:
        c = _login(app_, "viewer1")
        for ext in ("", ".pdf", ".xlsx"):
            assert c.get(f"/api/licensing/summary{ext}").status_code == 403
    finally:
        scope("full")


def test_license_off_hides_entitlement(app_, admin):  # noqa: F811
    from app.report_asset_summary import render_html
    db = SessionLocal()
    db.add(AppSetting(key="feature.license", value="false"))
    db.commit()
    db.close()
    try:
        d = admin.get("/api/licensing/summary").json()
        assert d["licenseOn"] is False and all(r["entitled"] is None for r in d["licenses"])
        assert "Đang có" not in render_html(d, "t")
        assert admin.get("/api/licensing/summary.pdf").status_code == 200
    finally:
        db = SessionLocal()
        db.query(AppSetting).filter_by(key="feature.license").delete()
        db.commit()
        db.close()
