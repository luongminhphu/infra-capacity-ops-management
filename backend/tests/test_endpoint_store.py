"""Endpoint <-> VM match stored by the CI build (ep_vm_match), manual pins, the page numbers and the pin API."""
import datetime as dt
from types import SimpleNamespace as NS

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.cmdb import builder
from app.cmdb.models import Ci
from app.correlation import index
from app.correlation.models import NetIface
from app.database import Base
from app.endpoint import service
from app.endpoint.models import EpEndpoint, EpVmMatch, EpVmPin
from test_cmdb import _run
from test_spend_opex import ADMIN, _login, app_  # noqa: F401  (fixture)

T0 = dt.datetime(2026, 11, 1, 8, 0, 0)
MAC = {u: f"00:50:56:00:00:{i:02x}" for i, u in enumerate(["u-1", "u-2", "u-3", "u-4", "u-5"], 1)}
VMS = [("vm-a", "u-1", "esx01", "10.0.0.1", None), ("vm-b", "u-2", "esx01", "10.0.0.2", None), ("vm-c", "u-3", "esx01", "10.0.0.3", None),
       ("vm-d", "u-4", "esx01", "10.0.0.4", None), ("vm-e", "u-5", "esx01", "10.0.0.5", None)]


@pytest.fixture()
def db(tmp_path, monkeypatch):
    eng = create_engine(f"sqlite:///{tmp_path / 'ep.db'}")
    Base.metadata.create_all(eng)
    fake = NS(vcenters=lambda: [NS(key="vct", platform="vmware")], netbackups=lambda: [], storages=lambda: [], hardware=lambda: [],
              endpoint=lambda: [NS(key="sp")], monitoring=lambda: [], itsm=lambda: [], std_agents=lambda: [], cmdb_retire_days=7, metrics_raw_days=30)
    for mod in (builder, service, index):
        monkeypatch.setattr(mod, "get_settings", lambda: fake)
    from app.std_agents import compliance
    monkeypatch.setattr(compliance, "agent_sources", lambda _db, _now, _st=None: {a["code"]: {"configured": a["code"] == "sophos", "ok": True}
                                                                  for a in compliance.AGENTS})    # source_status reads the real settings
    from app import vm_ip
    vm_ip.invalidate()                                  # process-wide 60 s cache may hold another test's DB
    s = sessionmaker(bind=eng)()
    _run(s, T0, VMS)
    from app.models import VmSnapshot
    s.query(VmSnapshot).update({"guest_full_name": "Microsoft Windows Server 2019"})     # a server VM (not an appliance) carries Sophos
    s.commit()
    eps = [("e1", "vm-a", "server", [MAC["u-1"]], ["10.0.0.1"]),
           ("e2", "worker-x", "server", ["02:42:ac:11:00:02", MAC["u-2"]], ["172.17.0.1"]),    # docker noise + real MAC
           ("e3", "twin", "server", [MAC["u-4"], MAC["u-5"]], []),                             # MACs of two VMs
           ("e4", "pc-1", "computer", [], []),
           ("e5", "vm-a", "server", [], [])]                                                   # second agent on vm-a
    for eid, host, typ, macs, ips in eps:
        s.add(EpEndpoint(source_key="sp", endpoint_id=eid, hostname=host, type=typ, health="good", products="[]", first_seen=T0,
                         last_seen_at=T0 + dt.timedelta(minutes=int(eid[1:]))))
        s.add_all([NetIface(source_kind="sophos", source_key="sp", owner_kind="endpoint", owner_ref=eid, role="guest", mac=m, captured_at=T0)
                   for m in macs] + [NetIface(source_kind="sophos", source_key="sp", owner_kind="endpoint", owner_ref=eid, role="guest",
                                              ip=i, captured_at=T0) for i in ips])
    s.add_all([NetIface(source_kind="vcenter", source_key="vct", owner_kind="vm", owner_ref=u, role="guest", mac=m, captured_at=T0)
               for u, m in MAC.items()])
    s.commit()
    yield s
    s.close()
    eng.dispose()


def states(db):
    return {r.endpoint_id: (r.state, r.ci_id) for r in db.query(EpVmMatch)}


def test_build_stores_matches_and_feeds_the_page(db):
    builder.build_all(db, T0)
    st = states(db)
    assert {k: v[0] for k, v in st.items()} == {"e1": "matched", "e2": "matched", "e3": "ambiguous", "e4": "workstation", "e5": "matched"}
    ci = {c.name: c.id for c in db.query(Ci).filter_by(type="vm")}
    assert (st["e1"][1], st["e2"][1], st["e5"][1], st["e3"][1]) == (ci["vm-a"], ci["vm-b"], ci["vm-a"], None)
    row = db.query(EpVmMatch).filter_by(endpoint_id="e2").one()
    assert row.matched_by == "mac" and row.confidence == "high"                      # the shared docker IP / MAC identify nobody
    # the correlation context reads the table, not attrs.sophos
    assert index.load(db, T0).endpoint_ci == {"e1": ci["vm-a"], "e2": ci["vm-b"], "e5": ci["vm-a"]}
    r = service.report(db, None, T0)
    assert r["matchSummary"] == {"matched": 3, "pinned": 0, "ambiguous": 1, "none": 0, "workstation": 1, "pending": 0}
    assert r["kpi"]["vmsProtected"] == 2                                              # two agents on vm-a count once
    by = {e["endpointId"]: e for e in r["endpoints"]}
    assert by["e3"]["match"]["state"] == "ambiguous" and len(by["e3"]["match"]["candidates"]) == 2
    assert by["e1"]["vm"]["ip"] == "10.0.0.1" and "trùng agent" in by["e5"]["match"]["reason"]
    assert "diagnostics" in r


def test_owner_scope_hides_diagnostics_and_other_endpoints(db, monkeypatch):
    builder.build_all(db, T0)
    vm_a = db.query(Ci).filter_by(type="vm", name="vm-a").one().id
    monkeypatch.setattr("app.correlation.service.scope_ci_ids", lambda _db, _osc: {vm_a})
    r = service.report(db, object(), T0)
    assert sorted(e["endpointId"] for e in r["endpoints"]) == ["e1", "e5"] and "diagnostics" not in r and r["pinsOrphan"] == []


def test_attrs_sophos_keeps_the_newest_agent(db):
    builder.build_all(db, T0)
    a = next(c for c in db.query(Ci).filter_by(name="vm-a", type="vm"))
    import json
    s = json.loads(a.attrs)["sophos"]
    assert s["endpointId"] == "e5" and s["matchedBy"] == ["hostname"] and s["confidence"] == "medium"   # e5 seen after e1


def test_pin_shows_at_once_survives_the_build_and_unpins(db):
    builder.build_all(db, T0)
    vm_c = db.query(Ci).filter_by(type="vm", name="vm-c").one()
    db.add(EpVmPin(source_key="sp", endpoint_id="e3", vcenter_key="vct", vm_name="vm-c", created_by="admin"))
    db.commit()
    e3 = lambda: next(e for e in service.report(db, None, T0)["endpoints"] if e["endpointId"] == "e3")   # noqa: E731
    assert e3()["match"]["state"] == "pinned" and e3()["vm"]["id"] == vm_c.id and e3()["match"]["pinnedBy"] == "admin"
    builder.build_all(db, T0)
    assert states(db)["e3"] == ("pinned", vm_c.id)
    db.query(EpVmPin).delete()
    db.commit()
    assert e3()["match"]["state"] == "pending" and e3()["vm"] is None                 # row is stale until the next build
    builder.build_all(db, T0)
    assert states(db)["e3"][0] == "ambiguous"


def test_pin_for_a_missing_endpoint_is_listed(db):
    db.add(EpVmPin(source_key="sp", endpoint_id="gone", vcenter_key="vct", vm_name="vm-c", created_by="admin"))
    db.commit()
    r = service.report(db, None, T0)
    assert [p["endpointId"] for p in r["pinsOrphan"]] == ["gone"]


def test_pin_api_admin_only(app_, monkeypatch):
    from app.database import SessionLocal
    from app.endpoint import service as svc
    monkeypatch.setattr(svc, "get_settings", lambda: NS(endpoint=lambda: [NS(key="sp-api")]))
    s = SessionLocal()
    s.add(EpEndpoint(source_key="sp-api", endpoint_id="api-e1", hostname="h", type="server", health="good", products="[]", first_seen=T0))
    s.add(Ci(type="vm", source_kind="vcenter", source_key="api-vm", name="api-vm", status="active", attrs='{"vcenterKey": "vcx"}',
             first_seen=T0, last_seen=T0))
    s.commit()
    s.close()
    body = {"sourceKey": "sp-api", "endpointId": "api-e1", "vcenterKey": "vcx", "vm": "api-vm", "reason": "test"}
    try:
        admin, viewer = _login(app_, ADMIN["username"], ADMIN["password"]), _login(app_, "viewer1")
        assert viewer.post("/api/endpoint/pins", json=body).status_code == 403
        assert viewer.delete("/api/endpoint/pins/sp-api/api-e1").status_code == 403
        assert admin.post("/api/endpoint/pins", json={**body, "vm": "nope"}).status_code == 422
        assert admin.post("/api/endpoint/pins", json={**body, "endpointId": "zzz"}).status_code == 404
        assert admin.post("/api/endpoint/pins", json=body).json() == {"ok": True, "pendingRebuild": True}
        e = next(x for x in viewer.get("/api/endpoint").json()["endpoints"] if x["endpointId"] == "api-e1")
        assert e["match"]["state"] == "pinned" and e["vm"]["name"] == "api-vm"
        assert [c["vm"] for c in viewer.get("/api/endpoint/vm-candidates?q=api-v").json()] == ["api-vm"]
        assert admin.delete("/api/endpoint/pins/sp-api/api-e1").status_code == 200
        assert admin.delete("/api/endpoint/pins/sp-api/api-e1").status_code == 404
    finally:
        s = SessionLocal()
        s.query(EpVmPin).delete()
        s.query(EpEndpoint).filter_by(source_key="sp-api").delete()
        s.query(Ci).filter_by(source_key="api-vm").delete()
        s.commit()
        s.close()


def test_all_pending_shows_no_coverage_and_a_note(db):
    r = service.report(db, None, T0)                                    # nothing built yet
    assert r["matchSummary"]["pending"] == 5 and r["kpi"]["coveragePct"] is None and "Chưa dựng lại" in r["note"]


def test_zero_vms_still_writes_the_table(db):
    from app.models import VmSnapshot
    db.query(VmSnapshot).delete()
    db.commit()
    builder.build_all(db, T0)
    assert {r.state for r in db.query(EpVmMatch)} == {"none", "workstation"}


def test_pin_resolution_prefers_the_row_ci_for_an_old_pin(db):
    builder.build_all(db, T0)
    db.add(EpVmPin(source_key="sp", endpoint_id="e3", vcenter_key="vct", vm_name="vm-c", created_by="a", created_at=T0 - dt.timedelta(days=1)))
    db.commit()
    builder.build_all(db, T0 + dt.timedelta(hours=1))                  # row now pinned, computed after the pin
    vm_c = db.query(Ci).filter_by(type="vm", name="vm-c").one()
    db.query(Ci).filter_by(id=vm_c.id).update({"name": "renamed"})     # name lookup would fail; the row's CI still resolves
    db.commit()
    e3 = next(e for e in service.report(db, None, T0)["endpoints"] if e["endpointId"] == "e3")
    assert e3["match"]["state"] == "pinned" and e3["vm"]["id"] == vm_c.id


def test_report_counts_demo_alerts_without_limit(db):
    from app.endpoint import demo_generator
    from app.endpoint.models import EpAlert
    builder.build_all(db, T0)
    demo = demo_generator.collect(NS(key="sp"), vms=[])["alerts"]
    for a, ep in zip(demo, ("e1", "e2", "e3")):
        db.add(EpAlert(source_key="sp", alert_id=a["alertId"], raised_at=T0 - dt.timedelta(hours=1), severity=a["severity"], category=a["category"],
                       type=a["type"], description=a["description"], endpoint_id=ep, hostname=ep, captured_at=T0))
    db.commit()
    r = service.report(db, None, T0)
    k = r["kpi"]
    assert (k["alertsActive"], k["alertsHigh"], k["alerts30d"], k["vmsServers"]) == (1, 3, 3, 3)       # vm-a, vm-b protected + vm-c missing (D14: the compliance column, not the P01 rows)
    assert [(x["level"], x["blocked"]) for x in r["alerts"]] == [("crit", False), ("warn", True), ("warn", True)]
    rows = {e["endpointId"]: e for e in r["endpoints"]}      # one severity per agent: the unhandled threat (e1) wins over its health
    assert (rows["e1"]["level"], rows["e1"]["reason"]) == ("crit", "chưa xử lý: mã độc")
    assert rows["e2"]["level"] != "crit" and "reason" not in rows["e2"]                  # blocked: history, not a level


def test_threat_reason_names_what_sophos_filed():
    a = lambda cat, t: NS(category=cat, type=t)  # noqa: E731
    live, done = "Event::Endpoint::Threat::Detected", "Event::Endpoint::Threat::CleanedUp"
    assert service.threat_reason([a("malware", live), a("malware", done)], 1) == "chưa xử lý: mã độc"
    assert service.threat_reason([a("policy", live)], 0) == "chưa xử lý: cảnh báo mức cao"
    assert service.threat_reason([a("malware", done)] * 2, 2) == "đã chặn 2 cảnh báo mức cao trong 7 ngày"


def test_build_prepares_the_vm_list_once(db, monkeypatch):
    from app.endpoint import match as ep_match
    calls = []
    real = ep_match.prepare_vms
    monkeypatch.setattr(ep_match, "prepare_vms", lambda *a, **k: calls.append(1) or real(*a, **k))
    builder.build_all(db, T0)
    assert len(calls) == 1 and states(db)["e1"][0] == "matched"
