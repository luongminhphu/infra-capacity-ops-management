"""Biên bản kiểm tra trước thay đổi, PDF / Excel (report_prechange.py, excel_prechange.py, routers/prechange.py): same dict as GET /api/prechange."""
import io
import re

import pdfplumber
import pytest
from openpyxl import load_workbook

from app import data_access, report_prechange
from app.excel_prechange import build_xlsx
from test_prechange import HOSTS, NOW, VMS
from test_spend_opex import _login, admin, app_  # noqa: F401  (fixtures)

pytestmark = pytest.mark.slow       # PDF layout tests: skipped on pull requests (backend/pytest.ini)


def _text(body: bytes) -> str:
    with pdfplumber.open(io.BytesIO(body)) as pdf:
        return re.sub(r"\s+", " ", " ".join(p.extract_text() or "" for p in pdf.pages))


def _report(**over):
    d = {"target": {"type": "host", "name": "esxA", "vcenterKey": "vct", "id": "host:vct:esxA", "ciId": None, "typeText": "Host"},
         "from": "2026-12-12T15:00:00+00:00", "to": "2026-12-12T19:00:00+00:00", "dataAt": "2026-12-11T01:00:00+00:00",
         "ownerScopeNote": "Trang này không áp bộ lọc owner.", "limitNote": "Chỉ datastore chính.",
         "vms": [{"vm": "vm<1>", "vcenterKey": "vct", "ip": "10.1.2.3", "host": "esxA", "datastore": "DS1", "powerOn": True, "system": 7,
                 "backup": {"state": "late", "label": "Quá RPO", "lastBackupAt": None, "hoursSince": 30.0, "rpoHours": 26.0}}],
         "systems": [{"id": 7, "code": "SYS-0007", "name": "Core & Co", "ownerEmail": "o@x.vn"}],
         "capacity": {"remainingHosts": 2, "remainingRamGB": 512, "cpuPct": 30.5, "ramPct": 78.1, "droppedHost": None},
         "backup": {"checked": True, "note": None},
         "events": [{"level": "warn", "source": "alarm", "title": "Alarm <b>x</b>", "openedAt": "2026-12-10T00:00:00+00:00"}],
         "windows": [], "noRecipient": {"vms": 0, "systems": 0},
         "recipients": [{"email": "o@x.vn", "name": "Owner", "cc": [], "systems": [{"id": 7, "code": "SYS-0007", "name": "Core & Co"}], "vms": [{"vm": "vm<1>", "ip": "10.1.2.3"}]}],
         "reasons": [{"level": "warn", "text": "1 VM quá RPO", "kind": "backup"}, {"level": "unknown", "text": "Không kiểm được X", "kind": "fresh"}],
         "verdict": {"code": "review", "text": "Cần xem lại"}}
    return {**d, **over}


def test_pdf_and_excel_carry_vm_ip_and_escape():
    d = _report()
    text = _text(report_prechange.build_pdf(d, "Tester"))
    assert "Biên bản kiểm tra trước thay đổi" in text and "vm<1>" in text and "10.1.2.3" in text and "Alarm <b>x</b>" in text
    assert "Cần xem lại" in text and "Người duyệt (CAB)" in text and "Quá RPO" in text
    wb = load_workbook(io.BytesIO(build_xlsx(d)))
    assert wb.sheetnames == ["Tóm tắt", "VM", "Sự cố", "Người nhận"]
    rows = list(wb["VM"].iter_rows(values_only=True))
    head = next(r for r in rows if r and "Tên VM" in r)
    assert head[1] == "IP" and any(r[0] == "vm<1>" and r[1] == "10.1.2.3" and r[6] == "Quá RPO" for r in rows)


def test_empty_sections_render():
    d = _report(vms=[], systems=[], capacity=None, events=[], recipients=[], backup={"checked": False, "note": "Chưa kiểm backup."})
    assert "Biên bản kiểm tra trước thay đổi" in _text(report_prechange.build_pdf(d, "T"))
    assert build_xlsx(d)


def test_endpoints(app_, admin, monkeypatch):  # noqa: F811
    meta = [{"vcenterKey": "vct", "finishedAt": NOW.isoformat() + "Z"}]
    monkeypatch.setattr(data_access, "get_latest_combined", lambda d, keys=None, include_import=True, runs=None: (HOSTS, VMS, meta))
    q = {"t": "host:vct:esxA"}
    assert _login(app_, "viewer1").get("/api/prechange/report.pdf", params=q).status_code == 200
    r = admin.get("/api/prechange/report.pdf", params=q)
    assert r.headers["content-type"] == "application/pdf" and "ICO_Kiem_tra_truoc_thay_doi" in r.headers["content-disposition"]
    text = _text(r.content)
    assert "vm1" in text and "vm2" in text and "esxA" in text
    x = admin.get("/api/prechange/report.xlsx", params=q)
    assert x.status_code == 200 and "spreadsheetml" in x.headers["content-type"]
    assert [r[0] for r in load_workbook(io.BytesIO(x.content))["VM"].iter_rows(min_row=1, values_only=True) if r[0] in ("vm1", "vm2")] == ["vm1", "vm2"]
    assert admin.get("/api/prechange/report.pdf", params={"t": "host:vct:nope"}).status_code == 422
