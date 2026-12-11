"""N3-2: ransomware readiness service + API — denominators, unmeasured sources, owner filter, 404."""
import datetime as dt
import json

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import data_access
from app.baseline.models import CfgFactState
from app.cmdb.models import Ci
from app.dr.models import BackupImageState
from app.owners.models import System, SystemMember
from app.ransomware import service
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)
from test_owner_access import owners  # noqa: F401  (fixture: two owners, systems A / B / C)
from test_spend_opex import _login, admin, app_  # noqa: F401  (fixtures)

NOW = dt.datetime.utcnow().replace(microsecond=0)


def H(name):
    return {"vcenterKey": "vct", "host": name, "cluster": "C1", "platform": "vmware"}


def V(name, host, on=True):
    return {"vcenterKey": "vct", "vm": name, "host": host, "isPoweredOn": on, "ipAddress": f"10.0.0.{len(name)}{name[-1]}"}


VMS = [V("vm1", "esxA"), V("vm2", "esxA"), V("vm3", "esxB"), V("vm4", "esxB", on=False)]


def _image(db, client, immutable, hours=2):
    db.add(BackupImageState(nbu_key="nbu", client_key=client, client=client, last_backup_at=NOW - dt.timedelta(hours=hours), immutable=immutable))


def _fact(db, host, ssh_on):
    db.add(CfgFactState(vcenter_key="vct", scope="host", entity=host, cluster="C1", captured_at=NOW,
                        facts=json.dumps({"sshRunning": ssh_on, "sshPolicy": "off", "shellRunning": False, "shellPolicy": "off"})))


@pytest.fixture()
def world(db, monkeypatch):  # noqa: F811
    monkeypatch.setattr(data_access, "get_latest_combined", lambda d, keys=None, include_import=True, runs=None: ([H("esxA"), H("esxB")], VMS, []))
    monkeypatch.setattr("app.dr.service.backup_unusable", lambda *_a, **_k: None)
    s = System(code="SYS-0001", name="Core", name_norm="core", criticality=1, env="prod")
    db.add(s)
    db.flush()
    for v in VMS:
        ci = Ci(type="vm", name=v["vm"], source_kind="vcenter", source_key=f"vct:{v['vm']}", status="active", first_seen=NOW, last_seen=NOW,
                attrs=json.dumps({"vcenterKey": "vct", "powerOn": v["isPoweredOn"]}))
        db.add(ci)
        db.flush()
        db.add(SystemMember(ci_id=ci.id, system_id=s.id, source="manual"))
    _image(db, "vm1", True)
    _image(db, "vm3", False)                         # backed up, not immutable; vm2 has no backup at all
    _fact(db, "esxA", False)
    _fact(db, "esxB", True)                          # SSH running on esxB
    db.commit()
    return s


def comp(row, key):
    return next(c for c in row["components"] if c["key"] == key)


def test_denominators_and_unmeasured_sources(db, world):  # noqa: F811
    row = service.report(db, now=NOW)["systems"][0]
    assert (row["vms"], row["notInInventory"], row["ambiguous"]) == (3, 0, 0)         # vm4 is off
    rpo, worm, ssh = comp(row, "rpo"), comp(row, "worm"), comp(row, "ssh")
    assert (rpo["state"], worm["state"]) == ("measured", "measured")
    assert (len(rpo["items"]), len(worm["items"])) == (1, 2)                           # vm2 counts in both denominators
    assert round(rpo["p"], 4) == round(2 / 3, 4) and round(worm["p"], 4) == round(1 / 3, 4)
    assert (ssh["state"], round(ssh["p"], 2), [i["host"] for i in ssh["items"]]) == ("measured", 0.5, ["esxB"])   # 2 distinct hosts
    assert {i["vm"]: bool(i["ip"]) for i in rpo["items"] + worm["items"]} == {"vm2": True, "vm3": True}
    sophos = comp(row, "sophos")
    assert sophos["state"] == "unmeasured" and "Sophos" in sophos["reason"]
    prevent = next(g for g in row["groups"] if g["key"] == "prevent")
    assert prevent["score"] is None and row["score"] is None and row["level"] is None
    assert row["coverage"]["measured"] == 4          # worm rpo drill ssh; sophos + patch unmeasured


def test_ssh_exception_and_stale_facts(db, world):  # noqa: F811
    from app.baseline.models import CfgException
    db.add_all([CfgException(rule="esxi_ssh", scope="host", vcenter_key="vct", entity="esxB", reason="vendor", until=dt.date.today() + dt.timedelta(days=30))])
    db.commit()
    row = service.report(db, now=NOW)["systems"][0]
    assert comp(row, "ssh")["p"] == 1.0 and row["sshExceptions"] == 1
    db.query(CfgFactState).filter_by(entity="esxA").update({"captured_at": NOW - dt.timedelta(days=3)})
    db.commit()
    row = service.report(db, now=NOW)["systems"][0]
    assert comp(row, "ssh")["state"] == "unmeasured" and comp(row, "ssh")["reason"].startswith("Chỉ đo được 1 / 2")   # 50 % < 60 %
    assert any("quá 2 ngày" in n for n in row["notes"])
    db.query(CfgFactState).update({"captured_at": NOW - dt.timedelta(days=3)})
    db.commit()
    assert comp(service.report(db, now=NOW)["systems"][0], "ssh")["state"] == "unmeasured"


def test_backup_source_down_is_unmeasured_not_zero(db, world, monkeypatch):  # noqa: F811
    monkeypatch.setattr("app.dr.service.backup_unusable", lambda *_a, **_k: ("error", "Nguồn NetBackup nbu lỗi hoặc dữ liệu cũ"))
    row = service.report(db, now=NOW)["systems"][0]
    assert [comp(row, k)["state"] for k in ("rpo", "worm")] == ["unmeasured", "unmeasured"]
    assert comp(row, "drill")["state"] == "measured"                                    # criticality 1, never drilled → 0, not skipped


def test_entity_unknown_and_summary(db, world):  # noqa: F811
    rep = service.report(db, now=NOW)
    assert rep["summary"] == {"systems": 1, "ready": 0, "attention": 0, "noData": 1, "noVms": 0}
    assert service.entity(db, world.id, now=NOW)["code"] == "SYS-0001"
    with pytest.raises(HTTPException) as e:
        service.entity(db, 9999, now=NOW)
    assert e.value.status_code == 404


# ---------------------------------------------------------------- API
def test_api_endpoints(app_, admin):  # noqa: F811
    assert TestClient(app_).get("/api/ransomware").status_code == 401
    r = _login(app_, "viewer1").get("/api/ransomware")
    assert r.status_code == 200 and set(r.json()) >= {"systems", "summary", "sources", "notes", "ownerScope"}
    assert admin.get("/api/ransomware/systems/987654").status_code == 404


def test_owner_portal_user_is_refused_and_owner_filter_applies(app_, owners, admin):  # noqa: F811
    assert _login(app_, "owner.a@corp.example").get("/api/ransomware").status_code == 403
    codes = lambda r: [s["code"] for s in r.json()["systems"]]  # noqa: E731
    assert {"SYS-9001", "SYS-9002", "SYS-9003"} <= set(codes(admin.get("/api/ransomware")))
    assert codes(admin.get(f"/api/ransomware?systems={owners['A']}")) == ["SYS-9001"]
    assert admin.get(f"/api/ransomware/systems/{owners['B']}?systems={owners['A']}").status_code == 404
    assert admin.get(f"/api/ransomware/systems/{owners['A']}").json()["code"] == "SYS-9001"


# ---------------------------------------------------------------- Gate 2 fixes
def _nbu(state="ok"):
    return [{"family": "backup", "key": "nbu", "name": "nbu", "state": state}]


def test_backup_unusable_real_path(db):  # noqa: F811
    from app.dr.service import backup_unusable as bu
    from app.models import AppSetting
    assert bu(db, NOW, [])[0] == "nosource"
    assert bu(db, NOW, _nbu("error"))[0] == "error"
    assert bu(db, NOW, _nbu()) is None                                                                       # catalog age is not checked by default
    assert bu(db, NOW, _nbu(), check_catalog=True) == ("stale", "Catalog NetBackup chưa đọc được hoặc đã cũ")   # no catalog row
    db.add(BackupImageState(nbu_key="nbu", client_key="c", client="c", last_backup_at=NOW, captured_at=NOW - dt.timedelta(days=3)))
    db.commit()
    assert bu(db, NOW, _nbu(), check_catalog=True)[0] == "stale"
    db.query(BackupImageState).update({"captured_at": NOW - dt.timedelta(hours=5)})
    db.commit()
    assert bu(db, NOW, _nbu(), check_catalog=True) is None
    db.add(AppSetting(key="feature.backup", value="false"))
    db.commit()
    assert bu(db, NOW, _nbu())[0] == "off"


def test_ssh_rules_disabled_is_na(db, world):  # noqa: F811
    from app.baseline.models import CfgRule
    db.add_all([CfgRule(rule="esxi_ssh", enabled=False, level="bad"), CfgRule(rule="esxi_shell", enabled=False, level="bad")])
    db.commit()
    ssh = comp(service.report(db, now=NOW)["systems"][0], "ssh")
    assert ssh == {**ssh, "state": "na", "reason": "Quy tắc SSH / Shell đang tắt ở Lệch cấu hình"}


def test_unknown_agents_below_coverage_is_unmeasured(db, world, monkeypatch):  # noqa: F811
    from app.std_agents import compliance
    ok = {"configured": True, "ok": True}
    monkeypatch.setattr(compliance, "agent_sources", lambda _db, _now, _st=None: {"sophos": ok, "pmp": {"configured": False, "ok": False}})
    # vm1 carries a Sophos agent, vm2 / vm3 are unknown (match unclear): 1 measured of 3 < 60 %
    for ci in db.query(Ci).filter(Ci.type == "vm"):
        a = json.loads(ci.attrs)
        a["powerOn"] = ci.name != "vm4"
        if ci.name == "vm1":
            a["agents"] = {"sophos": {"status": "online", "lastCheckin": NOW.isoformat()}}
        elif ci.name != "vm4":
            a["agentsUnknown"] = ["sophos"]
        ci.attrs = json.dumps(a)
    db.commit()
    row = service.report(db, now=NOW)["systems"][0]
    sophos = comp(row, "sophos")
    assert sophos["state"] == "unmeasured" and sophos["reason"] == "Chỉ đo được 1 / 3 VM ghép được agent"
    # 2 measured of 3 = 67 % → measured
    db.query(Ci).filter_by(name="vm2").update({"attrs": json.dumps({"vcenterKey": "vct", "powerOn": True, "agents": {"sophos": {"status": "online", "lastCheckin": NOW.isoformat()}}})})
    db.commit()
    assert comp(service.report(db, now=NOW)["systems"][0], "sophos")["state"] == "measured"


def test_ambiguous_and_excluded_hosts_share_the_coverage_rule():
    from app.ransomware import calc
    assert calc.covered(9, 9, 1, [], "x")["state"] == "measured"
    assert calc.covered(1, 1, 9, [], "x") == calc.unmeasured("Chỉ đo được 1 / 10 x")


def test_system_without_powered_on_vm_is_novms_not_nodata(db, world, monkeypatch):  # noqa: F811
    db.query(Ci).update({"attrs": json.dumps({"vcenterKey": "vct", "powerOn": False})})
    monk = [dict(v, isPoweredOn=False) for v in VMS]
    monkeypatch.setattr(data_access, "get_latest_combined", lambda d, keys=None, include_import=True, runs=None: ([H("esxA"), H("esxB")], monk, []))
    db.commit()
    rep = service.report(db, now=NOW)
    assert rep["systems"][0]["noVms"] is True
    assert (rep["summary"]["noVms"], rep["summary"]["noData"]) == (1, 0)


def test_demo_sync_and_build_all_match_every_vm(db, monkeypatch):  # noqa: F811
    from app.cmdb import builder
    from app.collectors import scheduler
    from app.config import VCenterConfig, get_settings
    from app.dr import service as dr
    from test_cmdb import _settings
    keys = ["dv00", "dv01"]
    for k in keys:
        assert scheduler.sync_vcenter(db, VCenterConfig(k, k, "demo", 443, "u", "p", False, demo=True), get_settings()).status == "ok"
    _settings(monkeypatch, vcs=keys, nbus=(), arrays=())
    builder.build_all(db)
    monkeypatch.setattr("app.vm_ip.attach", lambda _db, rows, **_k: rows)
    dr.seed_demo(db)
    db.commit()
    monkeypatch.setattr("app.dr.service.backup_unusable", lambda *_a, **_k: None)
    rep = service.report(db)
    assert rep["systems"] and all(r["notInInventory"] == 0 for r in rep["systems"])
    assert all(next(c for c in r["components"] if c["key"] == "ssh")["state"] == "measured" for r in rep["systems"])


# ---------------------------------------------------------------- N3-4 exports
def test_report_exports_and_owner_scope(app_, owners, admin):  # noqa: F811
    import io
    from openpyxl import load_workbook
    pdf = admin.get("/api/ransomware/report.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    r = admin.get("/api/ransomware/report.xlsx")
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Hệ thống", "Chưa đạt", "Ghi chú"]
    n = len(admin.get("/api/ransomware").json()["systems"])
    assert n >= 3 and sum(1 for row in wb["Hệ thống"].iter_rows(min_row=1, values_only=True) if row[0] and str(row[0]).startswith("SYS-")) == n
    assert any("Độ phủ" in str(c.value) for row in wb["Hệ thống"].iter_rows() for c in row) and any("Đo được" in str(c.value) for row in wb["Hệ thống"].iter_rows() for c in row)
    assert _login(app_, "owner.a@corp.example").get("/api/ransomware/report.pdf").status_code == 403
    assert _login(app_, "owner.a@corp.example").get("/api/ransomware/report.xlsx").status_code == 403


def test_evidence_a87_carries_ransomware_xlsx(db, world):  # noqa: F811
    import datetime as dt2
    from app.evidence import service as ev
    d = ev.build(db, "2026", "admin", today=dt2.date(2026, 12, 11))
    c = next(x for x in d["controls"] if x["control"] == "A.8.7")
    assert "A.8.7/Ransomware_san_sang.xlsx" in [f["path"] for f in c["files"]]
