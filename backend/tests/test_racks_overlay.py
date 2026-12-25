"""DX-4: Sơ đồ phòng overlay — per-rack age / warranty / incident / owner numbers from the same sources as the other pages."""
import datetime as dt
import json


from app import dc_assets
from app.cmdb import impact
from app.cmdb.models import Ci, CiLink
from app.database import SessionLocal
from app.events.models import OpsEventOpen, OpsIncident
from app.models import DcAsset, User
from app.owners.models import System, SystemMember
from app.racks import overlay
from app.racks.models import DcRack, DcSite
from app.security import hash_password
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)
from test_spend_opex import PW, _login, admin, app_  # noqa: F401  (fixtures)

T0 = dt.datetime(2026, 12, 1, 8, 0, 0)
TODAY = dt.date(2026, 12, 20)
LIMIT, WARN = 60, 48


def _ci(db, type_, name, key=None, status="active", **attrs):
    c = Ci(type=type_, name=name, source_kind="vcenter", source_key=key or name, attrs=json.dumps(attrs), status=status, first_seen=T0, last_seen=T0)
    db.add(c)
    db.flush()
    return c


def _link(db, a, b, rel, conf="strong"):
    db.add(CiLink(from_ci=a.id, to_ci=b.id, relation=rel, source="t", confidence=conf, attrs="{}", first_seen=T0, last_seen=T0))


def _asset(db, key, rack, category="server", acquired=None, records=None, **kw):
    a = DcAsset(asset_key=key, category=category, device_id=key, serial=key.upper(), serial_key=key.upper(), rack_id=rack.id if rack else None,
                u_start=1 if rack else None, u_height=1 if rack else None, acquired_on=acquired, **kw)
    db.add(a)
    db.flush()
    dc = _ci(db, "dc_asset", key)
    if records is not None:
        _link(db, dc, records, "records")
    return a, dc


def _world(db):
    """Rack A: SN-old (6 years, no warranty), SN-new (2 years, nocover kept), chassis with a blade component (rack None).
    Rack B: storage array. vm-a (SYS-1, criticality 1) runs on SN-old's host and is stored on the array; vm-b is in a retired system;
    vm-c is on the blade's host and in no system. SN-old's host carries one incident of 3 events; an event sits on vm-c only."""
    ra, rb = DcRack(name="A", u_count=42), DcRack(name="B", u_count=42)
    db.add_all([ra, rb])
    db.flush()
    ps_old, ps_new, ps_blade = (_ci(db, "physical_server", n) for n in ("SN-OLD", "SN-NEW", "SN-BLADE"))
    arr = _ci(db, "storage_array", "FA-01")
    old, _ = _asset(db, "sn-old", ra, acquired=dt.date(2020, 12, 1), records=ps_old)
    new, _ = _asset(db, "sn-new", ra, acquired=dt.date(2024, 12, 1), records=ps_new, decision="nocover", decision_until=dt.date(2027, 6, 1))
    chassis, _ = _asset(db, "chassis", ra, acquired=dt.date(2025, 12, 1))
    blade, _ = _asset(db, "sn-blade", None, parent_id=chassis.id, slot="Blade 1", records=ps_blade)
    arr_a, _ = _asset(db, "array", rb, category="storage", acquired=dt.date(2025, 6, 1), records=arr)
    h_old, h_blade = _ci(db, "hypervisor_host", "esx-old"), _ci(db, "hypervisor_host", "esx-blade")
    _link(db, h_old, ps_old, "runs_on")
    _link(db, h_blade, ps_blade, "runs_on")
    vms = {n: _ci(db, "vm", n, f"u-{n}") for n in ("vm-a", "vm-b", "vm-c")}
    for n, h in (("vm-a", h_old), ("vm-b", h_old), ("vm-c", h_blade)):
        _link(db, vms[n], h, "hosted_on")
    _link(db, vms["vm-a"], arr, "stored_on")
    s1 = System(code="SYS-1", name="Lõi", name_norm="loi", owner_email="a@corp.example", criticality=1, env="prod")
    sr = System(code="SYS-R", name="Cũ", name_norm="cu", owner_email="a@corp.example", criticality=1, env="prod", status="retired")
    db.add_all([s1, sr])
    db.flush()
    db.add_all([SystemMember(ci_id=vms["vm-a"].id, system_id=s1.id, source="manual"), SystemMember(ci_id=vms["vm-b"].id, system_id=sr.id, source="manual")])
    inc = OpsIncident(ci_id=None, root_ci_id=h_old.id, group_key="g", source="health", title="Sự cố host", status="open", peak_level="crit", opened_at=T0)
    db.add(inc)
    db.flush()
    for i, lv in enumerate(("bad", "crit", "warn")):
        db.add(OpsEventOpen(source="health", event_key=f"k{i}", ci_id=h_old.id, level=lv, title=f"e{i}", opened_at=T0, last_seen=T0, incident_id=inc.id))
    db.add(OpsEventOpen(source="health", event_key="vm", ci_id=vms["vm-c"].id, level="crit", title="chỉ VM", opened_at=T0, last_seen=T0))
    db.commit()
    return ra, rb, {"old": old, "arr": arr_a}


def test_age_and_warranty_match_assets_page(db):  # noqa: F811
    ra, rb, _ = _world(db)
    r = overlay.build(db, TODAY, None, LIMIT, WARN)["racks"]
    assert r[ra.id]["age"] == {"level": "crit", "maxMonths": 72, "maxAgeText": "6 năm", "over": 1, "noDate": 0, "n": 3}
    assert r[ra.id]["warranty"] == {"level": "crit", "expired": 0, "none": 2, "planned": 0, "active": 0, "n": 2}     # SN-NEW kept without warranty: not counted
    assert r[rb.id]["warranty"] == {"level": None, "expired": 0, "none": 1, "planned": 0, "active": 0, "n": 1}      # young array, no contract: unknown, not "ok"
    page = {i["deviceId"]: i["level"] for i in dc_assets.listing(db, TODAY, LIMIT, WARN, False)["items"]}
    assert page["sn-old"] == "crit" and page["sn-new"] == "ok"                                                       # same verdict as /api/assets/dc
    assert r[rb.id]["age"] == {"level": "ok", "maxMonths": 18, "maxAgeText": "1 năm 6 tháng", "over": 0, "noDate": 0, "n": 1}


def test_incidents_dedupe_and_vm_only_event_is_left_out(db):  # noqa: F811
    ra, rb, _ = _world(db)
    r = overlay.build(db, TODAY, None, LIMIT, WARN)["racks"]
    assert r[ra.id]["incidents"] == {"level": "crit", "count": 1, "incidents": 1, "events": 0}     # 3 events inside one incident = 1; vm-c's event is no root
    assert r[rb.id]["incidents"] == {"level": None, "count": 0, "incidents": 0, "events": 0}       # array's VM chain has no host event of its own


def test_owner_counts_both_racks_retired_system_and_component(db):  # noqa: F811
    ra, rb, _ = _world(db)
    r = overlay.build(db, TODAY, None, LIMIT, WARN)["racks"]
    assert r[ra.id]["owner"] == {"systemsServer": 1, "systemsStorage": 0, "systems": 1, "weakSystems": 0, "vms": 3,
                                 "top": [{"code": "SYS-1", "name": "Lõi", "criticality": 1, "criticalityLabel": "1 — Rất quan trọng"}]}    # vm-c comes from the blade component, SYS-R is retired
    assert r[rb.id]["owner"]["systemsServer"] == 0 and r[rb.id]["owner"]["systemsStorage"] == 1    # vm-a is counted in both racks
    assert r[rb.id]["owner"]["vms"] == 1


def test_weak_link_is_counted_apart_and_empty_rack_is_empty(db):  # noqa: F811
    ra, rb, _ = _world(db)
    empty = DcRack(name="C", u_count=42)
    db.add(empty)
    db.query(CiLink).filter(CiLink.relation == "stored_on").update({"confidence": "weak"})
    db.commit()
    r = overlay.build(db, TODAY, None, LIMIT, WARN)["racks"]
    assert r[rb.id]["owner"]["weakSystems"] == 1 and r[ra.id]["owner"]["weakSystems"] == 0
    assert r[empty.id] == {"age": {"level": None, "maxMonths": None, "maxAgeText": "—", "over": 0, "noDate": 0, "n": 0},
                           "warranty": {"level": "ok", "expired": 0, "none": 0, "planned": 0, "active": 0, "n": 0},
                           "incidents": {"level": None, "count": 0, "incidents": 0, "events": 0},
                           "owner": {"systemsServer": 0, "systemsStorage": 0, "systems": 0, "top": [], "vms": 0, "weakSystems": 0}}


def test_site_filter_and_truncation(db, monkeypatch):  # noqa: F811
    ra, rb, _ = _world(db)
    site = DcSite(code="DC1", name="DC1")
    db.add(site)
    db.flush()
    rb.site_id = site.id
    db.commit()
    assert set(overlay.build(db, TODAY, site.id, LIMIT, WARN)["racks"]) == {rb.id}
    assert set(overlay.build(db, TODAY, "none", LIMIT, WARN)["racks"]) == {ra.id}
    monkeypatch.setattr(overlay, "MAX_NODES", 1)
    assert overlay.build(db, TODAY, None, LIMIT, WARN)["truncated"] is True


def test_reach_grouped_keeps_every_label_and_skips_backup_links(db):  # noqa: F811
    top, mid, leaf, client = (_ci(db, "vm", n) for n in ("top", "mid", "leaf", "client"))
    _link(db, mid, top, "hosted_on")
    _link(db, leaf, mid, "hosted_on", "weak")
    _link(db, top, client, "protected_by")
    db.commit()
    got, trunc = impact.reach_grouped(db, {top.id: {"x", "y"}, mid.id: {"y"}}, skip=("protected_by",))
    assert trunc is False and client.id not in got
    assert got[mid.id] == {"x": False, "y": False} and got[leaf.id] == {"x": True, "y": True}


def test_overlay_api_permissions(app_, admin):  # noqa: F811
    s = SessionLocal()
    s.add(User(username="own1", password_hash=hash_password(PW), email="own1", access_scope="owner"))
    s.add(DcRack(name="ZZ-OVL", u_count=42))
    s.commit()
    rid = s.query(DcRack.id).filter_by(name="ZZ-OVL").scalar()
    s.close()
    try:
        assert _login(app_, "own1").get("/api/racks/overlay").status_code == 403
        r = _login(app_, "viewer1").get("/api/racks/overlay")
        assert r.status_code == 200 and r.json()["racks"][str(rid)]["age"]["n"] == 0
        assert admin.get("/api/racks/overlay?site=none").status_code == 200
        assert admin.get("/api/racks/overlay?site=99999").status_code == 422
    finally:
        s = SessionLocal()
        s.query(DcRack).filter_by(id=rid).delete()
        s.query(User).filter_by(username="own1").delete()
        s.commit()
        s.close()


def test_no_start_date_gives_no_age_verdict_and_placed_component_stays_in_its_rack(db):  # noqa: F811
    rc, rd = DcRack(name="C", u_count=42), DcRack(name="D", u_count=42)
    db.add_all([rc, rd])
    db.flush()
    shelf_ci = _ci(db, "storage_array", "SHELF-1")
    chassis, _ = _asset(db, "chassis-c", rc)                                     # no acquired date
    _asset(db, "shelf", rd, parent_id=chassis.id, slot="Shelf 1", records=shelf_ci)   # a component placed in rack D
    db.commit()
    r = overlay.build(db, TODAY, None, LIMIT, WARN)["racks"]
    assert r[rc.id]["age"] == {"level": None, "maxMonths": None, "maxAgeText": "—", "over": 0, "noDate": 1, "n": 1}     # not AN TOÀN (MASTER: no date = no verdict)
    db.add(OpsEventOpen(source="health", event_key="s", ci_id=shelf_ci.id, level="bad", title="shelf", opened_at=T0, last_seen=T0))
    db.commit()
    r = overlay.build(db, TODAY, None, LIMIT, WARN)["racks"]
    assert r[rd.id]["incidents"]["count"] == 1 and r[rc.id]["incidents"]["count"] == 0
