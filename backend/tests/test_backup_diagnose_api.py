"""N0a-3: /api/backup/diagnose* — page data, PDF / Excel, Owner filter, AI deep dive (off by default, masked)."""
import datetime as dt
import io
import json
from types import SimpleNamespace as NS

import pytest
from openpyxl import load_workbook

from app import ai_platform, report_backup_diagnose
from app.backup import service
from app.database import SessionLocal, ensure_schema
from app.models import AiCache, AiRun, BackupJob, BackupStorageSnapshot, BackupSyncRun, BackupTryLog, User
from app.outage.models import OutageStorageUnit
from app.security import hash_password
from app.spend import ai as transport
from app.spend.fiscal import today_vn
from app.spend.models import SpendAiConfig
from app.timeutil import vn_to_utc

from test_ai_platform import KEY, _fake
from test_spend_opex import PW, _login, admin, app_  # noqa: F401  (fixtures)

NBU = "dgapi"
DAY = today_vn() - dt.timedelta(days=1)
SECRET = "stu-secret-01"
VOLUME = "vol-secret-02"
MODELS = (BackupTryLog, BackupJob, BackupStorageSnapshot, BackupSyncRun, OutageStorageUnit)


def _wipe(db):
    for m in MODELS:
        db.query(m).filter(m.nbu_key == NBU).delete()
    db.query(User).filter(User.username == "own.dg@corp.example").delete()
    db.commit()


@pytest.fixture()
def seeded(app_):  # noqa: F811
    ensure_schema()
    db = SessionLocal()
    _wipe(db)
    for m in (AiRun, AiCache, SpendAiConfig):
        db.query(m).delete()
    run = BackupSyncRun(nbu_key=NBU, status="ok", started_at=vn_to_utc(DAY, 1), pool_count=1)
    db.add(run)
    db.flush()
    db.add(BackupStorageSnapshot(run_id=run.id, nbu_key=NBU, name="dp-secret", total_bytes=100.0, used_bytes=10.0, high_water_pct=95.0, state="UP",
                                 volumes_json=json.dumps([{"name": VOLUME, "state": "DOWN"}]), captured_at=vn_to_utc(DAY, 1, 4)))
    db.add(OutageStorageUnit(nbu_key=NBU, name=SECRET, disk_pool="dp-secret"))
    for i in range(1, 9):
        db.add(BackupJob(nbu_key=NBU, job_id=i, category="backup", policy_name="pol-x", schedule_name="Full", client_name=f"vm{i}", client_key=f"vm{i}",
                         status=129, start_time=vn_to_utc(DAY, 0, 50), end_time=vn_to_utc(DAY, 1, i), storage_unit=SECRET, media_server="ms1"))
    db.add(BackupTryLog(nbu_key=NBU, job_id=8, try_no=1, status=129, ended_at=vn_to_utc(DAY, 1, 8), lines=f"01:08:00 ERROR write to {SECRET} failed"))
    db.commit()
    db.close()
    ai_platform._names_cache.update(names=None)
    yield
    db = SessionLocal()
    _wipe(db)
    db.close()


def _get(c, path="", **q):
    return c.get(f"/api/backup/diagnose{path}", params={"server": NBU, "day": DAY.isoformat(), **q})


def test_get_report_and_day_limits(seeded, admin):
    r = _get(admin)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["day"] == DAY.isoformat() and out["totals"]["failed"] == 8 and len(out["diagnoses"]) == 1
    assert out["diagnoses"][0]["jobs"] == 8 and all("ip" in s for s in out["diagnoses"][0]["sampleJobs"])
    assert _get(admin, day=(today_vn() + dt.timedelta(days=1)).isoformat()).status_code == 422
    assert _get(admin, day=(today_vn() - dt.timedelta(days=31)).isoformat()).status_code == 422
    assert admin.get("/api/backup/diagnose", params={"server": NBU}).status_code == 200            # day defaults to today (VN)


def test_pdf_and_xlsx(seeded, admin):
    pdf = _get(admin, "/report.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    x = _get(admin, "/report.xlsx")
    assert x.status_code == 200
    wb = load_workbook(io.BytesIO(x.content))
    assert wb.sheetnames == ["Chẩn đoán", "Bằng chứng", "14 ngày", "Job lỗi"]
    assert sum(1 for r in wb["Job lỗi"].iter_rows(values_only=True) if r[0] and str(r[0]).startswith("BKD")) == 8


def test_pdf_escapes_trylog_html():
    d = {"day": "2026-12-09", "headline": "h", "totals": {"leafJobs": 1, "failed": 1, "failedClients": 1}, "history": [{"day": "2026-12-09", "leafJobs": 1, "failed": 1, "failedClients": 1, "byGroup": {"client": 1}}], "scattered": {"jobs": 0, "byGroup": [], "sampleJobs": []},
         "diagnoses": [{"id": "BKD-1", "level": "bad", "cause": "c <b>x</b>", "groupLabel": "g", "scope": "s", "confidence": "matched", "jobs": 1, "clients": 1,
                        "baseline": 0, "codes": [], "action": "a", "timeline": [], "sampleJobs": [],
                        "evidence": [{"kind": "trylog", "text": "ERROR <script>alert(1)</script>", "measuredAt": None, "confidence": "matched"}]}]}
    html = report_backup_diagnose.render_html(d, "u")
    assert "<script>" not in html and "&lt;script&gt;" in html and "<b>x</b>" not in html


def test_owner_filter_keeps_only_diagnoses_with_own_clients(seeded, monkeypatch):
    vms = [{"vm": "vm1", "ipAddress": "10.0.0.1", "vcenterKey": "vc"}]
    own = NS(active=True, filter_vms=lambda db, v: v, describe=lambda db: "Hệ thống A")
    db = SessionLocal()
    try:
        monkeypatch.setattr(service, "_vms", lambda db_: vms)
        out = service.diagnose_report(db, [NBU], DAY, now=vn_to_utc(DAY, 12), osc=own)
        d = out["diagnoses"][0]
        assert d["jobs"] == 8 and d["ownerJobs"] == 1 and d["ownerClients"] == 1 and out["ownerScope"] == "Hệ thống A"
        assert [(s["client"], s["own"]) for s in d["sampleJobs"]][:2] == [("vm1", True), ("vm8", False)] and len(d["sampleJobs"]) == 8
        assert out["totals"]["failed"] == 8 and out["scopeNote"]
        monkeypatch.setattr(service, "_vms", lambda db_: [{"vm": "other", "vcenterKey": "vc"}])
        assert service.diagnose_report(db, [NBU], DAY, now=vn_to_utc(DAY, 12), osc=own)["diagnoses"] == []
    finally:
        db.close()


def test_owner_access_scope_gets_403(seeded, app_):  # noqa: F811
    db = SessionLocal()
    db.add(User(username="own.dg@corp.example", password_hash=hash_password(PW), email="own.dg@corp.example", access_scope="owner"))
    db.commit()
    db.close()
    c = _login(app_, "own.dg@corp.example")
    assert _get(c).status_code == 403 and _get(c, "/report.pdf").status_code == 403
    assert c.post(f"/api/backup/diagnose/BKD-X/ai?server={NBU}").status_code == 403


def _enable(admin, **kw):
    r = admin.put("/api/admin/ai", json={"provider": "anthropic", "apiKey": KEY, "allowExternal": True, **kw})
    assert r.status_code == 200, r.text


def test_ai_off_by_default_then_masked_and_validated(seeded, admin, monkeypatch):
    assert ai_platform.TASKS["backup_diagnose"][2] is False
    diag_id = _get(admin).json()["diagnoses"][0]["id"]
    url = f"/api/backup/diagnose/{diag_id}/ai?server={NBU}&day={DAY.isoformat()}"
    seen = []
    answer = {"summary": "Pool đầy.", "likelyCauses": [{"cause": "Đầy pool", "why": "ERROR", "confidence": "bogus"}, {"cause": "", "why": "x", "confidence": "low"}],
              "checks": [f"c{i}" for i in range(12)], "fix": ["f"] * 9, "unknowns": ["u"]}
    monkeypatch.setattr(transport, "JSON_CALL", _fake(answer, seen))
    _enable(admin)
    r = admin.post(url)
    assert r.status_code == 409 and "Chẩn đoán sâu lỗi backup" in r.json()["detail"] and seen == []      # task default off
    _enable(admin, tasks={"backup_diagnose": True})
    r = admin.post(url)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["summary"] == "Pool đầy." and [c["confidence"] for c in out["likelyCauses"]] == ["low"] and len(out["checks"]) == 8 and len(out["fix"]) == 6
    sent = seen[-1]["text"]
    facts = json.loads(sent.split("\n", 1)[1])
    assert SECRET not in sent and VOLUME not in sent and "dp-secret" not in sent and "<host:" in sent and set(facts) >= {"cause", "level", "confidence", "codes", "evidence", "sampleJobs"}
    assert admin.post(f"/api/backup/diagnose/BKD-NONE/ai?server={NBU}&day={DAY.isoformat()}").status_code == 404


def test_policy_names_are_masked_only_for_backup_diagnose(seeded):
    db = SessionLocal()
    try:
        db.add(BackupJob(nbu_key=NBU, job_id=99, category="backup", policy_name="Windows", storage_unit=SECRET, client_name="vm9", client_key="vm9"))
        db.commit()
        ai_platform._names_cache.update(names=None)
        text = json.dumps(ai_platform.masker_for(db).mask({"os": "Windows Server 2022", "policy": "Windows", "stu": SECRET}))
        assert "Windows Server 2022" in text and SECRET in text                    # the default masker no longer knows policies / storage units
        assert SECRET not in json.dumps(ai_platform.masker_for(db, [SECRET]).mask({"stu": SECRET}))
    finally:
        ai_platform._names_cache.update(names=None)
        db.close()
