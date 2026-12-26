"""ICO v2 G10d: ISO 27001 evidence pack — period parsing, every control has its folder (no data → stated, not dropped),
manifest / SHA256SUMS match the zipped bytes, a failing module keeps its section, admin only."""
import datetime as dt
import hashlib
import io
import json
import zipfile

import pytest
from openpyxl import load_workbook

from app.evidence import service
from app.report_evidence import render_html
from test_access import app_, by_role  # noqa: F401  (fixtures)
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)


CODES = ["A.5.9", "A.5.15", "A.5.18", "A.5.22", "A.5.24 – A.5.27", "A.5.28", "A.5.30", "A.5.33", "A.5.36", "A.5.37", "A.7.8", "A.7.11", "A.7.13", "A.7.14",
         "A.8.2", "A.8.6", "A.8.7", "A.8.8", "A.8.9", "A.8.13", "A.8.14", "A.8.15", "A.8.16", "A.8.17", "A.8.32"]
TODAY = dt.date(2026, 11, 21)


def _clear():
    service._cache.clear()
    service._failed.clear()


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
    assert list(by) == CODES
    assert [c["folder"] for c in d["controls"]] == [c.replace(" – ", "-") for c in CODES]
    assert by["A.8.32"]["empty"] is False and by["A.8.32"]["facts"][0] == ["Thay đổi ghi nhận trên vCenter", 1]
    assert by["A.5.24 – A.5.27"]["files"][0]["path"] == "A.5.24-A.5.27/Su_co_ATTT.xlsx" and by["A.5.24 – A.5.27"]["error"] is None
    assert by["A.8.8"]["error"] and [f["path"] for f in by["A.8.8"]["files"]] == ["A.8.8/KHONG_CO_DU_LIEU.txt"]
    assert by["A.8.8"]["state"] == "error" and by["A.8.32"]["state"] == "have"
    assert by["A.5.18"]["empty"] and by["A.5.18"]["files"][0]["path"] == "A.5.18/KHONG_CO_DU_LIEU.txt"
    assert all(c["files"] for c in d["controls"])                                       # no control dropped
    html = render_html(d, "admin")
    assert "Không có dữ liệu trong kỳ" in html and "Không lập được phần này" in html and "sha256sum -c SHA256SUMS.txt" in html
    z = zipfile.ZipFile(io.BytesIO(service.pack(d, b"%PDF-summary")))
    names = set(z.namelist())
    assert {"00_Tong_hop.pdf", "manifest.json", "SHA256SUMS.txt", "A.8.32/Nhat_ky_thay_doi.xlsx", "A.5.24-A.5.27/Su_co_ATTT.xlsx"} <= names
    man = json.loads(z.read("manifest.json"))
    assert man["period"] == "2026-Q3" and len(man["controls"]) == 25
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
    name, pdf = out["files"]()[0]
    assert name == "Backup_30_ngay.pdf"
    with pdfplumber.open(io.BytesIO(pdf)) as p:
        text = "\n".join(page.extract_text() or "" for page in p.pages)
    assert "Khôi phục & DR" in text and "He thong thanh toan" in text and "Chưa đọc được dữ liệu khôi phục" not in text


def _book(files, path):
    wb = load_workbook(io.BytesIO(files[path]))
    return " | ".join(str(c.value) for ws in wb for row in ws.iter_rows() for c in row if c.value is not None)


def _seed(db):  # noqa: F811
    from app.models import DcAsset, User
    from app.spend.models import OpexItem, SpendCategory, SpendNotifyChannel, SpendVendor
    vendor = SpendVendor(name="NCC Alpha", name_norm="ncc alpha")
    cat = SpendCategory(code="HW", name="Phần cứng", grp="hw_warranty")
    db.add_all([vendor, cat])
    db.flush()
    for code, end in (("OPX-9001", dt.date(2027, 1, 15)), ("OPX-9002", dt.date(2027, 9, 30)), ("OPX-9003", dt.date(2026, 6, 30))):
        db.add(OpexItem(code=code, fiscal_year=2026, category_id=cat.id, title="Hop dong bi mat", vendor_id=vendor.id,
                        start_date=dt.date(2026, 1, 1), end_date=end, billing_cycle="yearly", amount_net=123456789,
                        amount_gross=135802468, owner_name="A", status="active", origin="manual", created_by="t"))
    db.add(SpendNotifyChannel(kind="discord", name="Kenh van hanh", enabled=True, ops_alerts=True,
                              webhook_enc="https://discord.com/api/webhooks/1/SECRET", created_by="t"))
    db.add_all([DcAsset(asset_key=f"k{i}", category="server", serial=f"SN{i}", removed=True, disposed_on=on, exit_kind=kind)
                for i, (on, kind) in enumerate([(dt.date(2026, 8, 1), "dispose"), (dt.date(2026, 9, 30), "transfer"),
                                                (dt.date(2026, 10, 1), "dispose")])])
    db.add(User(username="kt.a@hsc.example", password_hash="HASHVALUE", app_role="auditor"))
    db.commit()


def test_overview_matches_pack_without_building_files_and_new_files_hide_secrets(db, monkeypatch):  # noqa: F811
    _seed(db)
    _clear()
    d = service.build(db, "2026-Q3", "admin", today=TODAY)

    def boom(*_a, **_k):
        raise AssertionError("overview built a file")
    import importlib
    for mod in ("dr", "vcaccess", "annual", "lifecycle", "baseline", "incidents", "review", "endpoint", "ransomware", "agents",
                "asset_summary", "dc_catalog", "racks", "hardware"):
        monkeypatch.setattr(importlib.import_module(f"app.excel_{mod}"), "build_xlsx", boom)
    for mod, fn in (("report_dr", "build_pdf"), ("report_vcaccess", "build_pdf"), ("report_lifecycle", "build_pdf"),
                    ("report_baseline", "build_pdf"), ("report_backup", "build_backup_pdf"), ("report_endpoint", "build_pdf"),
                    ("report_review", "build_pdf"), ("report_pdf", "build_report_pdf"), ("evidence.controls", "_xlsx")):
        monkeypatch.setattr(importlib.import_module(f"app.{mod}"), fn, boom)
    o = service.overview(db, "2026-Q3", "admin", today=TODAY)
    rows = {r["code"]: r for r in o["rows"]}
    assert len(o["rows"]) == 28 and o["counts"]["error"] == 0 and o["counts"]["out"] == 3
    assert rows["A.5.28"]["state"] == rows["A.5.37"]["state"] == "gap"            # no log line, no document in the period
    for c in d["controls"]:
        r = rows[c["control"]]
        assert (r["facts"], r["state"], r["missing"]) == (c["facts"], c["state"], c["missing"])
    assert rows["A.5.22"]["facts"] == [["Nhà cung cấp có dịch vụ còn hiệu lực", 1], ["Mục dịch vụ còn hiệu lực", 2],
                                       ["Hết hạn trong 90 ngày", 1]]
    assert rows["A.7.14"]["facts"] == [["Thiết bị rời Data Center trong kỳ", 2], ["Trong đó thanh lý", 1], ["Thanh lý đã ghi xoá dữ liệu", 0]]
    assert rows["A.7.14"]["missing"] == "1 thiết bị thanh lý chưa ghi việc xoá dữ liệu"
    assert rows["A.8.16"]["state"] == "have"

    vendors = _book(d["files"], "A.5.22/Nha_cung_cap.xlsx")
    assert "NCC Alpha" in vendors and not any(x in vendors for x in ("123456789", "135802468", "OPX-90", "bi mat"))
    mon = _book(d["files"], "A.8.16/Giam_sat_canh_bao.xlsx")
    assert "Kenh van hanh" in mon and "SECRET" not in mon and "discord.com" not in mon
    acc = _book(d["files"], "A.5.15/Phan_quyen_ICO.xlsx")
    assert "kt.a" in acc and "@" not in acc and "HASHVALUE" not in acc
    left = _book(d["files"], "A.7.14/Thiet_bi_roi_DC.xlsx")
    assert "SN0" in left and "SN1" in left and "SN2" not in left


def test_ha_headroom_counts_clusters_and_retention_and_future_period(db, monkeypatch):  # noqa: F811
    host = lambda cl, n: {"vcenterKey": "vc1", "cluster": cl, "host": n, "cores": 32, "ramGB": 512}  # noqa: E731
    monkeypatch.setattr("app.data_access.get_latest_combined",
                        lambda *_a, **_k: ([host("C1", "a"), host("C1", "b"), host("C2", "c")], [], []))
    r = service._run(service.Ctx(db, "2026-Q3", "admin", TODAY), "A.8.14")
    assert r["facts"] == [["Cluster", 2], ["Chịu được mất một host", 1], ["Không chịu được", 1]]
    assert r["state"] == "gap" and r["missing"] == "1 cluster không chịu được mất một host"
    old = service._run(service.Ctx(db, "2024", "admin", TODAY), "A.8.32")
    assert "Chỉ còn dữ liệu từ 21/10/2025 (thời hạn lưu)" in old["missing"]
    for folder in ("A.5.33", "A.8.15"):                     # report archive 400 days, audit log 365 days
        assert "Chỉ còn dữ liệu từ" in service._run(service.Ctx(db, "2024", "admin", TODAY), folder)["missing"]
    with pytest.raises(ValueError):
        service.Ctx(db, "2027", "admin", TODAY)


def test_overview_cached_and_errors_cached_briefly(db, monkeypatch):  # noqa: F811
    _clear()
    calls = []
    real = service.compute
    monkeypatch.setattr(service, "compute", lambda c: calls.append(1) or real(c))
    a, b = (service.overview(db, "2026-Q3", "u", today=TODAY) for _ in range(2))
    assert a is b and len(calls) == 1
    _clear()
    monkeypatch.setattr("app.lifecycle.service.report", lambda *_a, **_k: 1 / 0)
    for _ in range(2):
        assert service.overview(db, "2026-Q3", "u", today=TODAY)["counts"]["error"] == 1
    assert len(calls) == 2 and service._failed.ttl == 60 and service._cache.get(("2026-Q3", TODAY)) is None


def test_overview_route_needs_audit(by_role):  # noqa: F811
    _clear()
    assert by_role("engineer").get("/api/evidence/overview?period=2026-Q3").status_code == 403
    ok = by_role("auditor").get("/api/evidence/overview?period=2026-Q3")
    assert ok.status_code == 200 and len(ok.json()["rows"]) == 28
    assert by_role("auditor").get("/api/evidence/overview?period=2099").status_code == 400
    assert by_role("auditor").get("/api/evidence/overview?period=x").status_code == 400


def test_agent_file_keeps_no_email(db, monkeypatch):  # noqa: F811
    seen = {}
    row = {"name": "app01", "ip": "10.0.0.1", "ownerName": None, "ownerEmail": "o@hsc.example",
           "cells": {"sophos": {"state": "exempt", "detail": {"reason": "x", "by": "kt.a@hsc.example"}}, "elastic": {"state": "ok", "detail": None}}}
    monkeypatch.setattr("app.std_agents.compliance.build", lambda *_a, **_k: {
        "rows": [row], "stats": [{"configured": True}], "total": {"vms": 1, "full": 1, "pct": 100}})
    monkeypatch.setattr("app.excel_agents.build_xlsx", lambda d: seen.update(d) or b"x")
    service._run(service.Ctx(db, "2026-Q3", "admin", TODAY), "A.5.36")["files"]()
    assert "@" not in json.dumps(seen["rows"], ensure_ascii=False) and seen["rows"][0]["cells"]["sophos"]["detail"]["by"] == "kt.a"
