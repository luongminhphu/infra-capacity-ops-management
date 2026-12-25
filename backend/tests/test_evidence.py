"""ICO v2 G10d: ISO 27001 evidence pack — period parsing, every control has its folder (no data → stated, not dropped),
manifest / SHA256SUMS match the zipped bytes, a failing module keeps its section, admin only."""
import datetime as dt
import hashlib
import io
import json
import zipfile

import pytest

from app.evidence import service
from app.report_evidence import render_html
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)


def test_parse_period():
    assert service.parse_period("2026-Q3") == ("Quý 3/2026", dt.date(2026, 7, 1), dt.date(2026, 10, 1))
    assert service.parse_period("2026-Q4") == ("Quý 4/2026", dt.date(2026, 10, 1), dt.date(2027, 1, 1))
    assert service.parse_period("2026") == ("Năm 2026", dt.date(2026, 1, 1), dt.date(2027, 1, 1))
    for bad in ("2026-Q5", "26", "2026-03", ""):
        with pytest.raises(ValueError):
            service.parse_period(bad)


def test_pack_every_control_hashes_match_and_failures_kept(db, monkeypatch):  # noqa: F811
    from app.events.models import ChangeLog
    monkeypatch.setattr("app.vm_ip.attach", lambda _db, rows, **_k: rows)
    db.add_all([ChangeLog(at=dt.datetime(2026, 8, 3, 2), vcenter_key="vc1", vc_event_id=1, kind="vm_reconfigured", user_name="VSPHERE\\a",
                          object_type="vm", object_name="app01", message="Đổi cấu hình"),
                ChangeLog(at=dt.datetime(2026, 10, 2, 2), vcenter_key="vc1", vc_event_id=2, kind="vm_created", object_type="vm",
                          object_name="app02", message="Tạo VM")])                       # outside Q3
    db.commit()
    monkeypatch.setattr("app.lifecycle.service.report", lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("boom")))
    d = service.build(db, "2026-Q3", "admin", today=dt.date(2026, 11, 21))
    by = {c["control"]: c for c in d["controls"]}
    assert list(by) == ["A.5.24 – A.5.27", "A.5.30", "A.8.2", "A.8.6", "A.8.7", "A.8.8", "A.8.9", "A.8.13", "A.8.32", "A.5.9 / A.5.18"]
    assert by["A.8.32"]["empty"] is False and by["A.8.32"]["facts"][0] == ["Thay đổi ghi nhận trên vCenter", 1]
    assert by["A.5.24 – A.5.27"]["files"][0]["path"] == "A.5.24-A.5.27/Su_co_ATTT.xlsx" and by["A.5.24 – A.5.27"]["error"] is None
    assert by["A.8.8"]["error"] and [f["path"] for f in by["A.8.8"]["files"]] == ["A.8.8/KHONG_CO_DU_LIEU.txt"]
    assert by["A.5.9 / A.5.18"]["empty"] and by["A.5.9 / A.5.18"]["files"][0]["path"].endswith("KHONG_CO_DU_LIEU.txt")
    assert all(c["files"] for c in d["controls"])                                       # no control dropped
    html = render_html(d, "admin")
    assert "Không có dữ liệu trong kỳ" in html and "Không lập được phần này" in html and "sha256sum -c SHA256SUMS.txt" in html
    z = zipfile.ZipFile(io.BytesIO(service.pack(d, b"%PDF-summary")))
    names = set(z.namelist())
    assert {"00_Tong_hop.pdf", "manifest.json", "SHA256SUMS.txt", "A.8.32/Nhat_ky_thay_doi.xlsx", "A.5.24-A.5.27/Su_co_ATTT.xlsx"} <= names
    man = json.loads(z.read("manifest.json"))
    assert man["period"] == "2026-Q3" and len(man["controls"]) == 10
    assert {f["path"] for f in man["files"]} == names - {"manifest.json", "SHA256SUMS.txt"}
    for f in man["files"]:
        assert hashlib.sha256(z.read(f["path"])).hexdigest() == f["sha256"] and len(z.read(f["path"])) == f["bytes"]
    sums = dict(reversed(line.split("  ", 1)) for line in z.read("SHA256SUMS.txt").decode().splitlines())
    assert sums == {f["path"]: f["sha256"] for f in man["files"]}


def test_report_center_entries_need_the_audit_area():
    from app import exports, report_archive
    e = {x["id"]: x for x in exports.EXPORTS}
    assert e["evidence-zip"]["area"] == e["evidence-pdf"]["area"] == "audit" and e["evidence-pdf"]["archive"]
    assert report_archive.kind_of("/api/evidence/iso27001.pdf") == ("compliance", "admin")


def test_a813_backup_pdf_carries_the_real_dr_section(db, monkeypatch):  # noqa: F811
    """B-C14: the ISO backup PDF is the Technical view with the DR data the control already read, never "Chưa đọc được dữ liệu khôi phục"."""
    import pdfplumber
    from test_backup_report import _demo_rep, _sys

    dr = {"systems": [{**_sys(1, name="He thong thanh toan"), "code": "HT1", "lastDrill": None,
                       "vmRows": [{"vm": "app01", "ip": "10.0.0.1", "hoursSince": 5.0, "lastBackupAt": "2026-11-20T01:00:00Z", "copies": 1,
                                   "immutable": True}]}],
          "vcsa": [], "summary": {"catalogClients": 3, "noImmutable": 0}}
    monkeypatch.setattr("app.backup.service.build_summary", lambda *_a, **_k: _demo_rep(20))
    monkeypatch.setattr(service.Ctx, "dr", lambda self: dr)
    out = service.a813(service.Ctx(db, "2026-Q3", "admin", dt.date(2026, 11, 21)))
    name, pdf = out["files"][0]
    assert name == "Backup_30_ngay.pdf"
    with pdfplumber.open(io.BytesIO(pdf)) as p:
        text = "\n".join(page.extract_text() or "" for page in p.pages)
    assert "Khôi phục & DR" in text and "He thong thanh toan" in text and "Chưa đọc được dữ liệu khôi phục" not in text
