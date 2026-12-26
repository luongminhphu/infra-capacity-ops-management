"""Hồ sơ hệ thống (owners/profile.py): VMs + IP, placement, status per module from ops_event_open on the VMs and what they
run on, VMs without backup, incidents and findings — one shared view for the dialog, the owner portal and Hỏi ICO."""
import datetime as dt

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.cmdb.models import Ci, CiLink
from app.correlation.models import IpBinding, XcheckFinding
from app.database import Base
from app.events.models import OpsEventOpen, OpsIncident
from app.owners import profile
from app.owners.models import System, SystemMember
from test_spend_opex import admin, app_  # noqa: F401  (fixtures)

T0 = dt.datetime(2026, 11, 20, 8, 0)


@pytest.fixture()
def db(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 'sp.db'}")
    Base.metadata.create_all(eng)
    s = sessionmaker(bind=eng)()
    yield s
    s.close()
    eng.dispose()


def _ci(db, typ, name, **attrs):
    import json
    c = Ci(type=typ, name=name, source_kind="vcenter", source_key=f"{typ}:{name}", attrs=json.dumps(attrs), first_seen=T0, last_seen=T0,
           status="active")
    db.add(c)
    db.flush()
    return c.id


def test_profile_of_a_system(db, monkeypatch):
    from types import SimpleNamespace as NS
    monkeypatch.setattr("app.endpoint.service.get_settings", lambda: NS(endpoint=lambda: [NS(key="sp")]))
    s = System(code="SYS-0001", name="Core Banking", name_norm="core banking", criticality=1, env="prod", status="active")
    db.add(s)
    db.flush()
    srv = _ci(db, "physical_server", "7FHKZ53")
    host = _ci(db, "hypervisor_host", "esx01")
    ds = _ci(db, "datastore", "DS-01")
    vm1 = _ci(db, "vm", "core-app-01", powerOn=True, vcpu=8, ramGB=32, sophos={"health": "good"})
    vm2 = _ci(db, "vm", "core-db-01", powerOn=True, vcpu=16, ramGB=128)
    vm3 = _ci(db, "vm", "core-old", powerOn=False)
    client = _ci(db, "backup_client", "core-app-01")
    from app.endpoint.models import EpVmMatch
    db.add(EpVmMatch(source_key="sp", endpoint_id="e1", ci_id=vm1, state="matched", score=100, candidates="[]", computed_at=T0))   # agent → vm1
    db.add_all([SystemMember(ci_id=v, system_id=s.id, source="manual") for v in (vm1, vm2, vm3)])
    db.add_all([CiLink(from_ci=v, to_ci=host, relation="hosted_on", source="vcenter", confidence="strong", attrs="{}") for v in (vm1, vm2)]
               + [CiLink(from_ci=host, to_ci=srv, relation="runs_on", source="vcenter", confidence="strong", attrs="{}"),
                  CiLink(from_ci=vm1, to_ci=ds, relation="stored_on", source="vcenter", confidence="strong", attrs="{}"),
                  CiLink(from_ci=vm1, to_ci=client, relation="protected_by", source="netbackup", confidence="weak", attrs="{}")])
    db.add_all([IpBinding(ip="10.1.2.3", scope="default", ci_id=vm1, role="guest", source="virtualization", source_key="vc1",
                          ref="u1", first_seen=T0, last_seen=T0),
                OpsEventOpen(source="hardware", event_key="hw|1", ci_id=srv, level="crit", title="PSU 2 hỏng"),
                OpsEventOpen(source="capacity", event_key="cap|1", ci_id=vm2, level="warn", title="RAM VM thừa"),
                OpsIncident(ci_id=srv, root_ci_id=srv, group_key=f"ci:{srv}", source="hardware", title="PSU 2 hỏng", status="open",
                            peak_level="crit", opened_at=T0, event_count=1),
                XcheckFinding(code="X02-AAAAA", rule="X02", subject_kind="ci", subject=f"SYS-0001|{srv}", ci_id=srv, level="warn", title="Dồn một máy",
                              detail="[]", state="open", first_seen=T0, last_seen=T0),
                XcheckFinding(code="S07-BBBBB", rule="S07", subject_kind="serial", subject="y", ci_id=srv, level="warn",
                              title="Opex OPX-1 ghi host khác", detail="[]", role_hint="spend", state="open", first_seen=T0, last_seen=T0)])
    db.commit()
    assert [f["code"] for f in profile.build(db, s.id, True)["findings"]] == ["S07-BBBBB", "X02-AAAAA"]
    p = profile.build(db, s.id, False)                                     # no Chi phí role: Opex finding hidden
    assert [f["code"] for f in p["findings"]] == ["X02-AAAAA"]
    assert p["level"] == "crit"
    assert p["counts"] == {"vms": 3, "on": 2, "noBackup": 1, "sophos": 1, "incidents": 1, "findings": 1}
    assert [(f["key"], f["level"], f["count"]) for f in p["facets"]] == [
        ("hardware", "crit", 1), ("coverage-backup", "bad", 1), ("capacity", "warn", 1)]
    assert p["placement"]["server"] == [{"name": "7FHKZ53", "vms": 2}] and p["placement"]["datastore"] == [{"name": "DS-01", "vms": 1}]
    app = next(v for v in p["vms"] if v["name"] == "core-app-01")
    assert (app["ip"], app["host"], app["server"], app["backup"]) == ("10.1.2.3", "esx01", "7FHKZ53", True)
    assert [v["name"] for v in p["vms"]][-1] == "core-old"                   # powered-off VMs last


def test_overview_sums_systems_without_per_system_queries(db):
    ids = []
    for n in (1, 2):
        s = System(code=f"SYS-{n}", name=f"S{n}", name_norm=f"s{n}", criticality=2, env="prod", status="active")
        db.add(s)
        db.flush()
        ids.append(s.id)
    a1, a2, off = (_ci(db, "vm", "ov-a1", powerOn=True), _ci(db, "vm", "ov-a2", powerOn=True), _ci(db, "vm", "ov-off", powerOn=False))
    b1 = _ci(db, "vm", "ov-b1", powerOn=True)
    client = _ci(db, "backup_client", "ov-b1")
    db.add_all([SystemMember(ci_id=a1, system_id=ids[0], source="manual"), SystemMember(ci_id=a2, system_id=ids[0], source="manual"),
                SystemMember(ci_id=off, system_id=ids[0], source="manual"), SystemMember(ci_id=b1, system_id=ids[1], source="manual"),
                CiLink(from_ci=b1, to_ci=client, relation="protected_by", source="netbackup", confidence="weak", attrs="{}"),
                IpBinding(ip="10.9.9.1", scope="default", ci_id=a1, role="guest", source="virtualization", source_key="vc1",
                          ref="u1", first_seen=T0, last_seen=T0),
                OpsIncident(ci_id=a2, root_ci_id=a2, group_key="ci:x", source="capacity", title="t", status="open",
                            peak_level="warn", opened_at=T0, event_count=1)])
    db.commit()
    o = profile.overview(db, ids)
    assert (o["systems"], o["vms"], o["on"], o["noBackup"], o["incidents"], o["level"]) == (2, 4, 3, 2, 1, "bad")
    assert o["noBackupSample"] == [{"name": "ov-a1", "ip": "10.9.9.1"}, {"name": "ov-a2", "ip": None}]
    assert profile.overview(db, [])["level"] == "ok"


def test_empty_system_profile(db):
    s = System(code="SYS-0002", name="Trống", name_norm="trong", criticality=3, env="prod", status="active")
    db.add(s)
    db.commit()
    assert profile.build(db, s.id, False)["level"] == "ok"


def test_profile_api(admin):
    sid = admin.post("/api/systems", json={"name": "Hồ sơ test", "criticality": 3, "env": "prod"}).json()["id"]
    try:
        r = admin.get(f"/api/systems/{sid}/profile").json()
        assert r["counts"]["vms"] == 0 and r["level"] == "ok"
        assert admin.get(f"/api/owner/systems/{sid}/profile").status_code == 200
        assert admin.get("/api/owner/systems/999999/profile").status_code == 404
        assert admin.get("/api/systems/999999/profile").status_code == 404
    finally:
        admin.delete(f"/api/systems/{sid}")
