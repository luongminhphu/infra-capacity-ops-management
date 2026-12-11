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
    monkeypatch.setattr(service, "_backup_reason", lambda _db, _st: None)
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
    assert comp(row, "ssh")["state"] == "measured" and any("quá 2 ngày" in n for n in row["notes"])
    db.query(CfgFactState).update({"captured_at": NOW - dt.timedelta(days=3)})
    db.commit()
    assert comp(service.report(db, now=NOW)["systems"][0], "ssh")["state"] == "unmeasured"


def test_backup_source_down_is_unmeasured_not_zero(db, world, monkeypatch):  # noqa: F811
    monkeypatch.setattr(service, "_backup_reason", lambda _db, _st: "Nguồn NetBackup nbu lỗi hoặc dữ liệu cũ")
    row = service.report(db, now=NOW)["systems"][0]
    assert [comp(row, k)["state"] for k in ("rpo", "worm")] == ["unmeasured", "unmeasured"]
    assert comp(row, "drill")["state"] == "measured"                                    # criticality 1, never drilled → 0, not skipped


def test_entity_unknown_and_summary(db, world):  # noqa: F811
    rep = service.report(db, now=NOW)
    assert rep["summary"] == {"systems": 1, "ready": 0, "attention": 0, "noData": 1}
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
