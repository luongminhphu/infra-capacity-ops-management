"""Đợt E2: serial index + IP history — idempotent rebuild, IP moving between VMs, source down keeps bindings,
serial alias, component → server CI, demo IP conflict visible in the IP lookup."""
import datetime as dt
from types import SimpleNamespace as NS

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.correlation import index, service
from app.correlation.models import IpBinding
from app.database import Base
from app.models import User

T0 = dt.datetime(2026, 11, 1, 8, 0, 0)
ADMIN = User(username="admin", access_scope="full")


@pytest.fixture()
def db(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 'xc.db'}")
    event.listen(eng, "connect", lambda c, _r: c.execute("PRAGMA foreign_keys=ON"))
    Base.metadata.create_all(eng)
    s = sessionmaker(bind=eng)()
    yield s
    s.close()
    eng.dispose()


def _ctx(at, ok=(("virtualization", "vc1"),)):
    c = index.Ctx(now=at)
    c.ok = set(ok)
    return c


def _row(ref, ci, ip="10.0.0.5"):
    return {"ip": ip, "role": "guest", "source": "virtualization", "source_key": "vc1", "ref": ref, "ci_id": ci, "label": ref}


def _open(db):
    return sorted((b.ref, b.ended_at) for b in db.query(IpBinding))


def test_ip_moves_from_vm_a_to_vm_b_after_grace(db, monkeypatch):
    monkeypatch.setattr(index, "grace_minutes", lambda: 120)            # 2 × poll of 60 minutes
    h = dt.timedelta(hours=1)
    for i, rows in enumerate([[_row("A", 1)], [_row("A", 1)], [_row("B", 2)], [_row("B", 2)], [_row("B", 2)]]):
        index._write_bindings(db, _ctx(T0 + i * h), rows)
        db.commit()
        if i == 2:
            assert _open(db) == [("A", None), ("B", None)]             # inside the grace window: both held
        if i == 3:
            assert _open(db) == [("A", None), ("B", None)]             # 120 minutes since A was last seen: not yet
    assert _open(db) == [("A", T0 + h), ("B", None)]                   # ended at A's last sighting (round 2)
    out = service.ip_lookup(db, ADMIN, "10.0.0.5")
    assert [x["ref"] for x in out["holders"]] == ["B"] and len(out["history"]) == 2
    at_a = service.ip_lookup(db, ADMIN, "10.0.0.5", T0 + dt.timedelta(minutes=30))
    assert [x["ref"] for x in at_a["holders"]] == ["A"]


def test_source_down_never_ends_its_bindings(db, monkeypatch):
    monkeypatch.setattr(index, "grace_minutes", lambda: 120)
    index._write_bindings(db, _ctx(T0), [_row("A", 1)])
    db.commit()
    for i in range(1, 7):                                             # vCenter in error for 6 rounds
        index._write_bindings(db, _ctx(T0 + dt.timedelta(hours=i), ok=()), [])
        db.commit()
    assert _open(db) == [("A", None)]


def test_rebuild_twice_writes_nothing_new(db, monkeypatch):
    monkeypatch.setattr(index, "grace_minutes", lambda: 120)
    rows = [_row("A", 1), _row("B", 2, "10.0.0.6")]
    assert index._write_bindings(db, _ctx(T0), rows) == {"bindingsOpened": 2, "bindingsEnded": 0}
    db.commit()
    assert index._write_bindings(db, _ctx(T0 + dt.timedelta(minutes=10)), rows) == {"bindingsOpened": 0, "bindingsEnded": 0}
    serials = [index._row("7FHKZ53", "device", "asset", "DC", "dc_asset", "A1", "srv1", "R750", None)]
    assert index._write_serials(db, _ctx(T0), serials) == {"serialsNew": 1, "serialsUpdated": 0}
    db.commit()
    assert index._write_serials(db, _ctx(T0 + dt.timedelta(minutes=10)), serials) == {"serialsNew": 0, "serialsUpdated": 0}


def test_alias_and_component_ci():
    c = _ctx(T0, ok=(("hardware", "ome1"),))
    c.aliases = {"ABC123": "7FHKZ53"}
    c.serial_ci = {"7FHKZ53": 42}
    c.dc = [NS(serial_key="ABC123", serial="abc-123", asset_key="DC-1", device_id="srv1", model="R750", category="server",
               brand="Dell", removed=False, acquired_on=None, asset_tag=None, location="DC1", sheet="DC")]
    c.ome = [NS(service_tag="7FHKZ53", source_key="ome1", device_id=10074, name="idrac-7fhkz53", model="PowerEdge R750",
                status="ok", idrac_ip="10.30.10.11", captured_at=T0),
             NS(service_tag="", source_key="ome1", device_id=10075, name="whitebox", model="?", status="ok", idrac_ip=None,
                captured_at=T0)]
    c.disks = [NS(serial="WBN0ABCD", source_key="ome1", device_id=10074, slot="0:1:1", model="SSD", predictive_failure=True)]
    rows, junk = index.serial_rows(c)
    by_ref = {r["ref_type"]: r for r in rows}
    assert by_ref["dc_asset"]["serial_key"] == "7FHKZ53"                # alias applied before matching
    assert by_ref["ome_disk"]["ci_id"] == 42 and by_ref["ome_disk"]["scope"] == "component"
    assert by_ref["ome_disk"]["attrs"]["predictive"] is True
    assert [j["ref"] for j in junk] == ["10075"]                        # OME device without a service tag (S08)
    ips = index.ip_rows(c)
    assert [(r["ip"], r["role"], r["ci_id"]) for r in ips] == [("10.30.10.11", "idrac", 42)]


def test_demo_ip_conflict_is_visible(db, monkeypatch):
    from app.cmdb import builder
    from app.collectors import scheduler
    from app.config import VCenterConfig, get_settings
    from app import infra
    real = get_settings()
    run = scheduler.sync_vcenter(db, VCenterConfig("vc1", "vc1", "demo", 443, "u", "p", False, demo=True), real)
    assert run.status == "ok"
    fake = NS(vcenters=lambda: [NS(key="vc1", platform="vmware")], netbackups=lambda: [], storages=lambda: [],
              hardware=lambda: [], endpoint=lambda: [], monitoring=lambda: [], itsm=lambda: [], std_agents=lambda: [], cmdb_retire_days=7, metrics_raw_days=real.metrics_raw_days,
              poll_minutes=60)
    for mod in (builder, infra, index):
        monkeypatch.setattr(mod, "get_settings", lambda: fake)
    monkeypatch.setattr(index.source_status, "status_all",
                        lambda _db, _now=None: [{"family": "virtualization", "key": "vc1", "state": "ok"}])
    builder.build_all(db)
    ctx, counts = index.build(db)
    assert counts["bindingsOpened"] > 100 and counts["bindingsEnded"] == 0
    again = index.build(db)[1]
    assert again["bindingsOpened"] == 0 and again["serialsNew"] == 0
    from app.vcenter import demo_generator
    _h, vms = demo_generator.collect_inventory(VCenterConfig("vc1", "vc1", "demo", 443, "u", "p", False, demo=True))
    first_on = [v for v in vms if v["isPoweredOn"]][0]
    out = service.ip_lookup(db, ADMIN, first_on["ipAddress"])
    assert out["conflict"] is True and len({h["ci"]["id"] for h in out["holders"]}) == 2
    hosts_mgmt = db.query(IpBinding).filter(IpBinding.role == "mgmt").count()
    assert hosts_mgmt == len(_h)


def test_demo_engine_run_has_findings_and_inbox(db, monkeypatch):
    from app import inbox, infra
    from app.cmdb import builder
    from app.collectors import scheduler
    from app.config import VCenterConfig, get_settings
    from app.correlation import engine
    from app.correlation.models import XcheckFinding
    from app.models import DcAsset
    real = get_settings()
    scheduler.sync_vcenter(db, VCenterConfig("vc1", "vc1", "demo", 443, "u", "p", False, demo=True), real)
    db.add(DcAsset(asset_key="DC-X", category="server", device_id="old-srv", serial="ZZZ9999", serial_key="ZZZ9999", removed=True))
    db.commit()
    fake = NS(vcenters=lambda: [NS(key="vc1", platform="vmware")], netbackups=lambda: [], storages=lambda: [],
              hardware=lambda: [], endpoint=lambda: [], monitoring=lambda: [], itsm=lambda: [], std_agents=lambda: [], cmdb_retire_days=7, metrics_raw_days=real.metrics_raw_days, poll_minutes=60)
    for mod in (builder, infra, index, engine):
        monkeypatch.setattr(mod, "get_settings", lambda: fake)
    monkeypatch.setattr(index.source_status, "status_all",
                        lambda _db, _now=None: [{"family": "virtualization", "key": "vc1", "state": "ok"}])
    builder.build_all(db)
    out = engine.run(db)
    rules_seen = {r for (r,) in db.query(XcheckFinding.rule).filter(XcheckFinding.state == "open")}
    assert {"I01", "S01", "X03"} <= rules_seen, rules_seen            # demo: IP clash, hosts not in the sheet, no owners
    assert out["new"] == len(rules_seen and db.query(XcheckFinding).all())
    again = engine.run(db)
    assert again["new"] == 0 and again["resolved"] == 0
    items = inbox.xcheck_items(db)
    assert items and all(i["source"] == "xcheck" and i["level"] != "info" for i in items)
    assert any(i["query"] == "rule=I01" for i in items)


def test_device_card_blocks_and_search_hits(db):
    from app.cmdb.models import Ci, CiKey
    from app.correlation.models import SerialIndex, XcheckFinding
    from app.services.entities import _xcheck_hits
    srv = Ci(type="physical_server", name="7FHKZ53", source_kind="hardware", source_key="7FHKZ53", attrs="{}",
             first_seen=T0, last_seen=T0, status="active")
    db.add(srv)
    db.flush()
    db.add_all([CiKey(ci_id=srv.id, kind="serial", value_norm="7FHKZ53"), CiKey(ci_id=srv.id, kind="idrac_ip", value_norm="10.30.10.11"),
                SerialIndex(serial_key="7FHKZ53", scope="device", family="hardware", source_key="ome1", ref_type="ome_device",
                            ref_id="ome1:1", ci_id=srv.id, label="idrac-7fhkz53", model="PowerEdge R750", attrs="{}", first_seen=T0, last_seen=T0),
                SerialIndex(serial_key="7FHKZ53", scope="device", family="finance", source_key="opex", ref_type="opex_asset",
                            ref_id="OPX-1:7FHKZ53", label="OPX-2026-0001", attrs="{}", first_seen=T0, last_seen=T0),
                SerialIndex(serial_key="WBN0ABCD", scope="component", family="hardware", source_key="ome1", ref_type="ome_disk",
                            ref_id="ome1:1:0", ci_id=srv.id, label="Ổ 0:1:1", attrs='{"predictive": true}', first_seen=T0, last_seen=T0),
                IpBinding(ip="10.30.10.11", scope="default", ci_id=srv.id, role="idrac", source="hardware", source_key="ome1",
                          ref="ome1:1", label="idrac-7fhkz53", first_seen=T0, last_seen=T0),
                XcheckFinding(code="S14-AAAAA", rule="S14", subject_kind="serial", subject="WBN0ABCD", ci_id=srv.id, level="crit",
                              title="Ổ dự báo hỏng", detail="[]", state="open", first_seen=T0, last_seen=T0),
                XcheckFinding(code="S10-BBBBB", rule="S10", subject_kind="serial", subject="7FHKZ53", level="warn", role_hint="spend",
                              title="Có bảo hành Dell, không có Opex", detail="[]", state="open", first_seen=T0, last_seen=T0)])
    db.commit()
    x = service.device(db, srv.id, "7FHKZ53", [], spend_ok=False)
    assert [s["familyLabel"] for s in x["seenBy"]] == ["Dell OME"]                      # Opex hidden without a spend role
    assert [f["code"] for f in x["findings"]] == ["S14-AAAAA"]
    assert x["components"][0]["predictive"] is True and x["ips"][0]["roleLabel"] == "iDRAC"
    assert {k["kind"]: k["strong"] for k in x["keys"]} == {"idrac_ip": False, "serial": True}
    full = service.device(db, srv.id, "7FHKZ53", [], spend_ok=True)
    assert len(full["seenBy"]) == 2 and [f["code"] for f in full["findings"]] == ["S14-AAAAA", "S10-BBBBB"]
    hits = _xcheck_hits(db, "10.30.10.11", "103010 11")
    assert hits[0]["type"] == "ip" and "iDRAC" in hits[0]["sub"] and hits[0]["page"] == "assets-ip"
    part = _xcheck_hits(db, "wbn0ab", "WBN0AB")
    assert part == [{"type": "server", "label": "WBN0ABCD · Ổ 0:1:1", "sub": "Linh kiện của máy chủ 7FHKZ53",
                     "entity": {"type": "server", "name": "7FHKZ53", "vcenterKey": ""}}]


def test_xcheck_items_become_events_and_timeline_shows_ip_history(db):
    from app.cmdb.models import Ci
    from app.events import service as events
    from app.inbox import item
    srv = Ci(type="physical_server", name="7FHKZ53", source_kind="hardware", source_key="7FHKZ53", attrs="{}",
             first_seen=T0, last_seen=T0, status="active")
    db.add(srv)
    db.flush()
    db.add_all([IpBinding(ip="10.30.10.11", scope="default", ci_id=srv.id, role="idrac", source="hardware", source_key="ome1",
                          ref="ome1:1", label="idrac-a", first_seen=T0, last_seen=T0 + dt.timedelta(days=2),
                          ended_at=T0 + dt.timedelta(days=2)),
                IpBinding(ip="10.30.10.12", scope="default", ci_id=srv.id, role="idrac", source="hardware", source_key="ome1",
                          ref="ome1:1", label="idrac-a", first_seen=T0 + dt.timedelta(days=3), last_seen=T0 + dt.timedelta(days=3))])
    db.commit()
    it = item("xcheck", "crit", "xc|S14-AAAAA", "S14-AAAAA · Ổ dự báo hỏng", ci={"type": "physical_server", "key": "7FHKZ53"})
    cur = events.current_from_items(db, [it])
    assert cur["xcheck"]["xc|S14-AAAAA"][:2] == ("crit", srv.id)              # same CI as the OME item: one incident (G6)
    events.record_transitions(db, cur)
    db.commit()
    tl = events.ci_timeline(db, srv.id)
    assert [(e["transition"], e["title"].split(" · ")[0]) for e in tl] == [          # newest first: the event is from today
        ("open", "S14-AAAAA"), ("ip_on", "IP 10.30.10.12"), ("ip_off", "IP 10.30.10.11"), ("ip_on", "IP 10.30.10.11")]
