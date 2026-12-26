"""Kiểm tra trước thay đổi (prechange/): capacity left while a host / cluster is out, backup states, blocking events, windows, API."""
import datetime as dt
import json
from types import SimpleNamespace as NS

import pytest
from fastapi.testclient import TestClient

from app import data_access, source_status
from app.capacity import Policy
from app.cmdb.models import Ci, CiLink, vc_key
from app.events.models import MaintWindow, OpsEventOpen, OpsIncident
from app.models import DatastoreState, HostHealthState
from app.owners.models import System, SystemMember
from app.prechange import calc, service
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)
from test_spend_opex import _login, admin, app_  # noqa: F401  (fixtures)

NOW = dt.datetime.utcnow().replace(microsecond=0)
POL = Policy()                                     # RAM overcommit max 1.0, CPU 6.0, HT 2.0


def H(name, cluster="C1", ram=256, ha=True, drs=True):
    return {"vcenterKey": "vct", "host": name, "cluster": cluster, "cores": 32, "ramGB": ram, "clusterHa": ha, "clusterDrs": drs}


def V(name, host, ram=100, ds="DS1", on=True):
    return {"vcenterKey": "vct", "vm": name, "host": host, "cluster": "C1", "ramGB": ram, "vcpu": 4, "isPoweredOn": on, "datastore": ds}


HOSTS = [H("esxA"), H("esxB"), H("esxC")]
VMS = [V("vm1", "esxA"), V("vm2", "esxA"), V("vm3", "esxB"), V("vm4", "esxC")]       # 400 GB RAM powered on
HOST_A = {"type": "host", "vcenterKey": "vct", "name": "esxA"}


def cap(target, hosts=HOSTS, vms=VMS, health=None):
    return calc.capacity(target, hosts, vms, health or {}, POL, [v for v in calc.affected_vms(target, hosts, vms) if v.get("isPoweredOn")])


# ---------------------------------------------------------------- pure rules
def test_maintenance_host_is_not_a_place_to_move_to():
    # esxB in maintenance: only esxC (256 GB) is left for 400 GB of VMs → 156,2 % of the RAM limit
    reasons, info = cap(HOST_A, health={("vct", "esxB"): {"maintenance": True, "connection": "connected"}})
    assert info["remainingHosts"] == 1 and info["remainingRamGB"] == 256 and info["ramPct"] == pytest.approx(156.2, abs=0.1)
    assert [r["level"] for r in reasons if r["kind"] == "capacity"] == ["crit"]
    # no maintenance: esxB + esxC = 512 GB → 78,1 %, under the 80 % watch line
    reasons, info = cap(HOST_A)
    assert info["remainingHosts"] == 2 and info["ramPct"] == pytest.approx(78.1, abs=0.1)
    assert [r["level"] for r in reasons if r["kind"] == "capacity"] == ["ok"]
    # a host that lost its connection counts as gone as well
    _r, info = cap(HOST_A, health={("vct", "esxC"): {"maintenance": False, "connection": "disconnected"}})
    assert info["remainingHosts"] == 1


def test_cluster_target_drops_the_biggest_remaining_host():
    hosts = HOSTS + [H("esxD")]
    reasons, info = cap({"type": "cluster", "vcenterKey": "vct", "name": "C1"}, hosts=hosts)
    assert info["remainingHosts"] == 3 and info["remainingRamGB"] == 768 and info["ramPct"] == pytest.approx(52.1, abs=0.1)
    assert info["droppedHost"] == "esxA" and reasons[-1]["level"] == "ok"
    _r, none = cap({"type": "cluster", "vcenterKey": "vct", "name": "C1"}, hosts=[H("esxA")])
    assert none["remainingHosts"] == 0


def test_last_host_and_ha_off():
    reasons, info = cap(HOST_A, hosts=[H("esxA", ha=False)], vms=[V("vm1", "esxA")])
    assert info["remainingHosts"] == 0 and any(r["level"] == "crit" and "Không còn host" in r["text"] for r in reasons)
    base = cap(HOST_A)[0]
    off = cap(HOST_A, hosts=[H("esxA", ha=False), H("esxB", ha=False), H("esxC", ha=False)])[0]
    assert [r["level"] for r in off if r["kind"] == "ha"] == ["info"] and not [r for r in base if r["kind"] == "ha"]
    assert [r for r in off if r["kind"] == "capacity"] == [r for r in base if r["kind"] == "capacity"]       # level unchanged
    assert calc.verdict(off)["code"] == "ready"


def test_vm_bigger_than_any_remaining_host():
    reasons, _ = cap(HOST_A, vms=[V("big", "esxA", ram=300)])
    assert [r for r in reasons if r["level"] == "bad" and "big" in r["text"]]


def test_local_datastore_and_unlisted_vms():
    ds = {("vct", "DS1"): {"hostCount": 1, "vmCount": 5}}
    assert [r["level"] for r in calc.local_datastore(HOST_A, HOSTS, VMS, ds)] == ["warn"]
    assert calc.local_datastore(HOST_A, HOSTS, VMS, {("vct", "DS1"): {"hostCount": 3}}) == []
    t = {"type": "datastore", "vcenterKey": "vct", "name": "DS1"}
    assert [r["level"] for r in calc.datastore_unlisted(t, 4, ds)] == ["bad"]            # 5 on the datastore, 4 found
    assert calc.datastore_unlisted(t, 5, ds) == [] and calc.datastore_unlisted(t, 1, {("vct", "DS1"): {"vmCount": None}}) == []


def test_backup_rules_and_verdict():
    rows = [{"vm": "a", "state": "none", "criticality": 1}, {"vm": "b", "state": "late", "criticality": 4},
            {"vm": "c", "state": "none", "criticality": None}, {"vm": "d", "state": "ambiguous", "criticality": 2},
            {"vm": "e", "state": "ok", "criticality": 1}]
    got = calc.backup_reasons(rows)
    assert [(r["level"], r["text"][:2]) for r in got] == [("bad", "2 "), ("warn", "1 "), ("warn", "1 ")]
    assert calc.verdict([]) ["code"] == "ready" and calc.verdict([calc.reason("unknown", "x", "k")])["code"] == "review"
    assert calc.verdict(got + [calc.reason("crit", "x", "k")])["code"] == "stop"


# ---------------------------------------------------------------- service on a private database
def _ci(db, typ, name, key=None, **attrs):
    c = Ci(type=typ, name=name, source_kind="vcenter", source_key=key or name, attrs=json.dumps({"vcenterKey": "vct", **attrs}), status="active",
           first_seen=NOW, last_seen=NOW)
    db.add(c)
    db.flush()
    return c.id


@pytest.fixture()
def world(db, monkeypatch):  # noqa: F811
    meta = [{"vcenterKey": "vct", "source": "vcenter", "finishedAt": (NOW - dt.timedelta(hours=1)).isoformat() + "Z"}]
    monkeypatch.setattr(data_access, "get_latest_combined", lambda d, keys=None, include_import=True, runs=None: (HOSTS, VMS, meta))
    monkeypatch.setattr(source_status, "configured", lambda: [])
    db.add(DatastoreState(vcenter_key="vct", ds_key="datastore-1", name="DS1", host_count=3, vm_count=4))
    ids = {"cluster": _ci(db, "cluster", "C1", vc_key("vct", "C1"))}
    for h in ("esxA", "esxB", "esxC"):
        ids[h] = _ci(db, "hypervisor_host", h, vc_key("vct", h))
        db.add(CiLink(from_ci=ids[h], to_ci=ids["cluster"], relation="member_of", source="vcenter", confidence="strong", attrs="{}"))
    ids["ds"] = _ci(db, "datastore", "DS1", vc_key("vct", "datastore-1"))
    for v in VMS:
        ids[v["vm"]] = _ci(db, "vm", v["vm"], f"vct:{v['vm']}")
        db.add(CiLink(from_ci=ids[v["vm"]], to_ci=ids["ds"], relation="stored_on", source="vcenter", confidence="strong", attrs="{}"))
        db.add(CiLink(from_ci=ids[v["vm"]], to_ci=ids[v["host"]], relation="hosted_on", source="vcenter", confidence="strong", attrs="{}"))
    db.commit()
    return ids


def run(db, target="host:vct:esxA"):
    return service.report(db, target, now=NOW)


def _placed(db, age=dt.timedelta(0), rules=()):
    from app.baseline.models import CfgFactState
    rows = [("cluster", "C1", {"ha": True, "drs": True, "drsBehavior": "fullyAutomated", "rules": list(rules)})] + [
        ("vm", v["vm"], {"poweredOn": True, "stuck": []}) for v in VMS]
    db.query(CfgFactState).delete()
    db.add_all([CfgFactState(vcenter_key="vct", scope=s, entity=e, cluster="C1", facts=json.dumps(f), captured_at=dt.datetime.utcnow() - age)
                for s, e, f in rows])
    db.commit()


def test_report_says_who_is_stuck_and_when_the_facts_are_old(db, world):
    must = {"key": 1, "name": "license", "kind": "must", "on": True, "vms": ["vm1"], "hosts": ["esxA"], "broken": False}
    _placed(db, rules=[must])
    tied = [r for r in run(db)["reasons"] if r["kind"] == "stuck"]
    assert [(r["level"], r["text"]) for r in tied] == [
        ("warn", "1 VM bị luật bắt buộc license giữ, không còn host nào được phép: sửa luật hoặc tắt VM: vm1 (không có IP).")]
    _placed(db, dt.timedelta(hours=25), [must])
    assert {r["level"] for r in run(db)["reasons"] if r["kind"] == "stuck"} == {"unknown"}


def test_report_shape_and_recipients(db, world):
    s = System(code="SYS-0001", name="Core", name_norm="core", criticality=1, env="prod", status="active", owner_email="o@x.vn")
    s2 = System(code="SYS-0002", name="Web", name_norm="web", criticality=3, env="prod", status="active")
    db.add_all([s, s2])
    db.flush()
    db.add_all([SystemMember(ci_id=world["vm1"], system_id=s.id, source="manual"), SystemMember(ci_id=world["vm2"], system_id=s2.id, source="manual")])
    db.commit()
    assert run(db)["verdict"]["code"] == "review"                        # nothing read about what ties the VMs to their host: not "ready"
    _placed(db)
    r = run(db)
    assert [v["vm"] for v in r["vms"]] == ["vm1", "vm2"] and r["target"]["ciId"] == world["esxA"] and r["dataAt"] is not None
    assert r["noRecipient"] == {"vms": 0, "systems": 1}                  # Web has no owner e-mail
    assert r["ownerScopeNote"] == "Trang này không áp bộ lọc owner." and r["backup"]["checked"] is False
    assert r["verdict"]["code"] == "ready"
    assert run(db, "datastore:vct:DS1")["muteCount"] == {"hosts": 0, "vms": 4}
    assert r["recipients"] == [{"email": "o@x.vn", "name": None, "cc": [], "systems": [{"id": s.id, "code": "SYS-0001", "name": "Core"}],
                                "vms": [r["vms"][0]]}]
    assert r["recipients"][0]["vms"][0]["vm"] == "vm1" and r["recipients"][0]["vms"][0]["ip"] is None


def test_backup_none_and_unreadable_source(db, world, monkeypatch):
    s = System(code="SYS-0001", name="Core", name_norm="core", criticality=1, env="prod", status="active")
    db.add(s)
    db.flush()
    db.add(SystemMember(ci_id=world["vm1"], system_id=s.id, source="manual"))
    db.commit()
    monkeypatch.setattr(source_status, "configured", lambda: [("backup", "netbackup", NS(key="n1"))])
    ok = [{"family": "backup", "state": "ok", "name": "n1"}]
    monkeypatch.setattr(source_status, "status_all", lambda d, now=None, families=None: ok)
    r = run(db)                                                         # no image for vm1 (level 1) and vm2 (no system)
    assert r["backup"]["checked"] is True and {v["vm"]: v["backup"]["state"] for v in r["vms"]} == {"vm1": "none", "vm2": "none"}
    assert r["vms"][0]["backup"]["label"] == "Chưa có bản" and r["vms"][0]["backup"]["lastBackupAt"] is None
    assert any(x["level"] == "bad" and x["kind"] == "backup" for x in r["reasons"]) and r["verdict"]["code"] == "review"
    monkeypatch.setattr(source_status, "status_all", lambda d, now=None, families=None: [{"family": "backup", "state": "error", "name": "n1"}])
    r = run(db)
    assert r["backup"]["checked"] is False and [x["level"] for x in r["reasons"] if x["kind"] == "backup"] == ["unknown"]
    assert r["verdict"]["code"] == "review"


def test_blocking_and_non_blocking_events(db, world):
    db.add(OpsEventOpen(source="config", event_key="k1", ci_id=world["esxA"], level="crit", title="Lệch cấu hình", opened_at=NOW, last_seen=NOW))
    db.commit()
    r = run(db)
    assert [(x["kind"], x["level"]) for x in r["reasons"] if x["kind"] in ("incident", "target")] == [("target", "bad")] and r["verdict"]["code"] == "review"
    db.add(OpsEventOpen(source="hardware", event_key="k2", ci_id=world["esxA"], level="crit", title="PSU hỏng", opened_at=NOW, last_seen=NOW))
    db.commit()
    r = run(db)
    assert r["verdict"]["code"] == "stop" and any(x["level"] == "crit" and "PSU" in x["text"] for x in r["reasons"])
    r = run(db, "host:vct:esxB")                                         # esxA is a host left to receive esxB's VMs: bad, never a stop
    assert r["verdict"]["code"] == "review" and "Host nhận VM esxA đang có sự cố: PSU hỏng." in [x["text"] for x in r["reasons"] if x["kind"] == "incident"]


def test_windows_own_and_overlapping(db, world):
    lo, hi = service.parse_window(None, None, NOW)
    own = MaintWindow(title="Chính nó", scope="ci", scope_id=world["esxA"], starts_at=lo, ends_at=hi)
    db.add(own)
    db.commit()
    r = run(db)
    assert r["ownWindow"]["id"] == own.id and r["windows"] == [] and not [x for x in r["reasons"] if x["kind"] == "window"]
    assert r["muteCount"] == {"hosts": 1, "vms": 2}                      # a window on esxA holds the alerts of the host and its 2 VMs
    db.add(MaintWindow(title="Cluster", scope="ci", scope_id=world["cluster"], starts_at=lo, ends_at=hi))
    db.commit()
    r = run(db)
    assert len(r["windows"]) == 1 and [x["level"] for x in r["reasons"] if x["kind"] == "window"] == ["warn"]
    assert run(db, "cluster:vct:C1")["muteCount"] == {"hosts": 3, "vms": 4}


def test_stale_data_and_unknown_ci(db, monkeypatch):  # noqa: F811
    meta = [{"vcenterKey": "vct", "finishedAt": (NOW - dt.timedelta(hours=30)).isoformat() + "Z"}]
    monkeypatch.setattr(data_access, "get_latest_combined", lambda d, keys=None, include_import=True, runs=None: (HOSTS, VMS, meta))
    monkeypatch.setattr(source_status, "configured", lambda: [])
    r = service.report(db, "host:vct:esxA", now=NOW)
    assert [x["level"] for x in r["reasons"] if x["kind"] == "fresh"] == ["unknown"] * 3 and r["verdict"]["code"] == "review"
    assert any(x["text"].startswith("2 VM chưa có trong sổ CI") for x in r["reasons"])           # vm1, vm2 of esxA


def test_window_parsing():
    lo, hi = service.parse_window(None, None, dt.datetime(2026, 12, 11, 5, 0))
    assert (lo, hi) == (dt.datetime(2026, 12, 12, 15, 0), dt.datetime(2026, 12, 12, 19, 0))   # 12/12 22:00 → 13/12 02:00 Vietnam
    for a, b in (("2026-12-11T10:00:00Z", "2026-12-11T09:00:00Z"), ("2026-12-01T00:00:00Z", "2026-12-20T00:00:00Z"), ("x", None)):
        with pytest.raises(Exception) as e:
            service.parse_window(a, b)
        assert e.value.status_code == 422
    with pytest.raises(Exception) as e:                                    # window already over
        service.parse_window("2026-12-10T10:00:00Z", "2026-12-10T12:00:00Z", dt.datetime(2026, 12, 11, 5, 0))
    assert e.value.status_code == 422 and e.value.detail == "Khung giờ đã qua."


# ---------------------------------------------------------------- API
def test_api(app_, admin, monkeypatch):  # noqa: F811
    meta = [{"vcenterKey": "vct", "finishedAt": NOW.isoformat() + "Z"}]
    monkeypatch.setattr(data_access, "get_latest_combined", lambda d, keys=None, include_import=True, runs=None: (HOSTS, VMS, meta))
    assert TestClient(app_).get("/api/prechange?t=host:vct:esxA").status_code == 401
    r = _login(app_, "viewer1").get("/api/prechange?t=host:vct:esxA")
    assert r.status_code == 200
    body = r.json()
    assert body["verdict"]["code"] in ("ready", "review", "stop") and [v["vm"] for v in body["vms"]] == ["vm1", "vm2"]
    assert body["capacity"]["remainingHosts"] == 2 and body["from"].endswith("+00:00")
    assert admin.get("/api/prechange?t=vcenter:vct").status_code == 422
    assert admin.get("/api/prechange?t=host:vct:nope").status_code == 422
    assert admin.get("/api/prechange?t=host:vct:esxA&from=2026-12-11T10:00:00Z&to=2026-12-11T09:00:00Z").status_code == 422


def test_service_reads_maintenance_from_host_health(db, world):
    db.add(HostHealthState(vcenter_key="vct", host="esxB", cluster="C1", maintenance=True, connection="connected"))
    db.commit()
    r = run(db)
    assert r["capacity"]["remainingHosts"] == 1 and r["verdict"]["code"] == "stop"


# ---------------------------------------------------------------- N1-2c: infrastructure below, remaining hosts, identity of VMs
def _link(db, f, t, rel):
    db.add(CiLink(from_ci=f, to_ci=t, relation=rel, source="vcenter", confidence="strong", attrs="{}"))


def test_hardware_crit_on_server_under_target_host_stops(db, world):
    phys = _ci(db, "physical_server", "TAG1")
    _link(db, world["esxA"], phys, "runs_on")
    db.add(OpsEventOpen(source="hardware", event_key="p1", ci_id=phys, level="crit", title="Máy chủ TAG1 hỏng quạt", opened_at=NOW, last_seen=NOW))
    db.commit()
    r = run(db)
    assert r["verdict"]["code"] == "stop" and any(x["level"] == "crit" and "TAG1" in x["text"] for x in r["reasons"])
    assert run(db, "host:vct:esxB")["verdict"]["code"] == "review"           # not esxB's server; only a bad "receiving host" line


def test_crit_on_remaining_host_or_its_server_is_bad_not_stop(db, world):
    phys = _ci(db, "physical_server", "TAG2")
    _link(db, world["esxB"], phys, "runs_on")
    db.add(OpsEventOpen(source="health", event_key="h1", ci_id=world["esxB"], level="crit", title="esxB mất kết nối", opened_at=NOW, last_seen=NOW))
    db.add(OpsEventOpen(source="hardware", event_key="h2", ci_id=phys, level="crit", title="TAG2 nguồn hỏng", opened_at=NOW, last_seen=NOW))
    db.commit()
    r = run(db)
    lines = [(x["level"], x["text"]) for x in r["reasons"] if x["kind"] == "incident"]
    assert sorted(lines) == [("bad", "Host nhận VM esxB đang có sự cố: TAG2 nguồn hỏng."), ("bad", "Host nhận VM esxB đang có sự cố: esxB mất kết nối.")]
    assert r["verdict"]["code"] == "review"


def test_vcenter_source_crit_on_remaining_host_is_bad_line(db, world):
    db.add(OpsEventOpen(source="vcenter", event_key="v1", ci_id=world["esxB"], level="crit", title="HA: host lỗi", opened_at=NOW, last_seen=NOW))
    db.commit()
    r = run(db)
    assert "Host nhận VM esxB đang có sự cố: HA: host lỗi." in [x["text"] for x in r["reasons"]] and r["verdict"]["code"] == "review"


def test_datastore_crit_blocks_only_datastore_target(db, world):
    db.add(OpsEventOpen(source="datastore", event_key="d1", ci_id=world["ds"], level="crit", title="Datastore usage on disk", opened_at=NOW, last_seen=NOW))
    db.commit()
    r = run(db)                                                          # host maintenance does not touch the VMs' datastore
    assert r["verdict"]["code"] == "review" and not any(x["level"] == "crit" for x in r["reasons"])
    assert any(x["level"] == "bad" and x["kind"] == "incident" for x in r["reasons"])
    assert run(db, "datastore:vct:DS1")["verdict"]["code"] == "stop"


def test_capacity_text_uses_vietnamese_numbers():
    reasons, _ = calc.capacity({"vcenterKey": "vct", "type": "cluster", "name": "C1"}, [H(f"e{i}", ram=640) for i in range(6)],
                               [V("a", "e0", ram=100)], {}, POL, [V("a", "e0", ram=100)])
    assert "(3.200 GB RAM)" in reasons[-1]["text"] and "CPU 0,2 %" in reasons[-1]["text"]


def test_incident_rooted_on_target_host_stops(db, world):
    db.add(OpsIncident(ci_id=world["vm1"], root_ci_id=world["esxA"], group_key="g", source="hardware", title="Host esxA lỗi", status="open",
                       peak_level="crit", opened_at=NOW))
    db.commit()
    r = run(db)
    assert r["verdict"]["code"] == "stop" and any(x["level"] == "crit" and "esxA lỗi" in x["text"] for x in r["reasons"])


def test_same_name_vms_in_one_vcenter_stay_two_cis_and_systems(db, monkeypatch):  # noqa: F811
    vms = [{**V("dup", "esxA"), "instanceUuid": "UUID-1"}, {**V("dup", "esxA"), "instanceUuid": "uuid-2"}]
    meta = [{"vcenterKey": "vct", "finishedAt": NOW.isoformat() + "Z"}]
    monkeypatch.setattr(data_access, "get_latest_combined", lambda d, keys=None, include_import=True, runs=None: (HOSTS, vms, meta))
    monkeypatch.setattr(source_status, "configured", lambda: [])
    c1, c2 = _ci(db, "vm", "dup", "uuid-1"), _ci(db, "vm", "dup", "uuid-2")
    s1 = System(code="SYS-0001", name="A", name_norm="a", criticality=1, env="prod", status="active", owner_email="a@x.vn")
    s2 = System(code="SYS-0002", name="B", name_norm="b", criticality=1, env="prod", status="active", owner_email="b@x.vn")
    db.add_all([s1, s2])
    db.flush()
    db.add_all([SystemMember(ci_id=c1, system_id=s1.id, source="manual"), SystemMember(ci_id=c2, system_id=s2.id, source="manual")])
    db.commit()
    r = service.report(db, "host:vct:esxA", now=NOW)
    assert [(v["ciId"], v["system"]) for v in r["vms"]] == [(c1, s1.id), (c2, s2.id)]
    assert sorted(o["email"] for o in r["recipients"]) == ["a@x.vn", "b@x.vn"]
    assert not any("VM chưa có trong sổ CI" in x["text"] for x in r["reasons"])


def test_backup_off_vms_checked_only_for_datastore_target(db, world, monkeypatch):
    vms = [dict(VMS[0], isPoweredOn=False)] + VMS[1:]
    meta = [{"vcenterKey": "vct", "source": "vcenter", "finishedAt": NOW.isoformat() + "Z"}]
    monkeypatch.setattr(data_access, "get_latest_combined", lambda d, keys=None, include_import=True, runs=None: (HOSTS, vms, meta))
    monkeypatch.setattr(source_status, "configured", lambda: [("backup", "netbackup", NS(key="n1"))])
    monkeypatch.setattr(source_status, "status_all", lambda d, now=None, families=None: [{"family": "backup", "state": "ok", "name": "n1"}])
    r = run(db)
    assert [v["vm"] for v in r["vms"] if v["backup"]] == ["vm2"] and "1 VM tắt không kiểm backup." in [x["text"] for x in r["reasons"]]
    r = run(db, "datastore:vct:DS1")
    assert sorted(v["vm"] for v in r["vms"] if v["backup"]) == ["vm1", "vm2", "vm3", "vm4"] and not [x for x in r["reasons"] if "VM tắt" in x["text"]]


def test_worst_event_on_the_target_gets_its_own_line_without_changing_the_verdict():
    from app.prechange import calc
    ha = {"source": "vcenter", "level": "crit", "title": "HA: host lỗi: esx02", "ciId": 1}
    others = [{"source": "alarm", "level": "warn", "title": "Alarm CPU", "ciId": 1}, {"source": "vcenter", "level": "crit", "title": "VM mất kết nối", "ciId": 2}]
    got = calc.event_reasons([*others, ha], {1}, target_cis={1})
    # the reason's level = effect on the decision; `own` keeps the incident's level so the page never shows two levels for one incident
    assert got[0] == {"level": "bad", "kind": "target", "text": "Đang mở trên chính mục tiêu, mức VƯỢT NGƯỠNG (không chặn thay đổi): HA: host lỗi: esx02.",
                      "own": "crit", "title": "HA: host lỗi: esx02"}
    assert [r["text"][:2] for r in got[1:]] == ["1 ", "1 "]          # one bad / crit left, one warn
    assert calc.verdict(got)["code"] == calc.verdict(calc.event_reasons([*others, ha], {1}))["code"] == "review"
    # a blocking crit keeps its own crit line, not a second one
    disk = {"source": "hardware", "level": "crit", "title": "Ổ đĩa dự báo hỏng", "ciId": 1}
    assert [r["level"] for r in calc.event_reasons([disk], {1}, target_cis={1})] == ["crit"]
