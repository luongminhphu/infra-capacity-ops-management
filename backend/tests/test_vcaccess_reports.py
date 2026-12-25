"""N4-3: vCenter access PDF / Excel / evidence control — the same dict as the page, admin only."""
import io

from openpyxl import load_workbook

from test_vcaccess_api import KEYS, admin, app_, synced  # noqa: F401  (fixtures)
from test_spend_opex import _login


def test_xlsx_sheets_and_content(synced, admin):  # noqa: F811
    r = admin.get("/api/vcaccess/report.xlsx")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Quyền", "Phát hiện", "Tài khoản hệ thống", "vCenter", "Ghi chú"]
    d = admin.get("/api/vcaccess").json()
    assert wb["Quyền"].max_row == 4 + len(d["grants"])                      # title band (2) + gap + header + rows
    assert wb["vCenter"].max_row == 4 + len(KEYS)
    notes = [c.value for row in wb["Ghi chú"].iter_rows(min_row=5) for c in row]
    assert d["note"] in notes


def test_pdf_has_note_and_kpi(synced, admin):  # noqa: F811
    import pdfplumber
    r = admin.get("/api/vcaccess/report.pdf")
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    text = " ".join(p.extract_text() or "" for p in pdfplumber.open(io.BytesIO(r.content)).pages)
    assert "Quyền cần rà soát" in text and "Không gồm Global Permission" in text


def test_reports_admin_only(synced, app_):  # noqa: F811
    for ext in ("pdf", "xlsx"):
        assert _login(app_, "viewer1").get(f"/api/vcaccess/report.{ext}").status_code == 403


def test_evidence_control_a82(synced):  # noqa: F811
    from app.evidence import controls
    c = controls.Ctx(synced, "2026", "admin", __import__("datetime").date(2026, 12, 12))
    r = controls.a82(c)
    assert r["empty"] is False and [n for n, _ in r["files"]()] == ["Quyen_quan_tri_vCenter.pdf", "Quyen_quan_tri_vCenter.xlsx"]
    assert dict(r["facts"])["vCenter có dữ liệu quyền"] == len(KEYS)
