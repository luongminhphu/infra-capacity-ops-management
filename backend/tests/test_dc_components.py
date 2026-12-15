"""RD-7: Data Center devices with one level of parent (chassis -> controller / shelf)."""
import datetime as dt

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.cmdb import builder
from app.database import Base, SessionLocal
from app.models import DcAsset
from app.racks import importer, service

from test_config_backup_restore import PASS, _empty, _post
from test_dc_assets import _book, _upload
from test_racks_api import clean  # noqa: F401  (fixture)
from test_spend_opex import admin, app_  # noqa: F401,F811  (fixtures)


def _mk(admin, name, serial, parent=None, slot=None, **extra):
    body = {"category": "storage", "deviceId": name, "serial": serial, **extra}
    if parent is not None:
        body.update(parentId=parent, slot=slot)
    r = admin.post("/api/assets/dc", json=body)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _row(i):
    db = SessionLocal()
    a = db.get(DcAsset, i)
    out = (a.parent_id, a.slot) if a else None
    db.close()
    return out


def test_save_manual_rules(app_, admin, clean):  # noqa: F811
    chassis = _mk(admin, "stor-1", "CH1")
    ctl = _mk(admin, "stor-1-a", "CTLA", chassis, "Controller A")
    assert _row(ctl) == (chassis, "Controller A")

    def put(i, **kw):
        return admin.put(f"/api/assets/dc/{i}", json={"category": "storage", "deviceId": f"d{i}", "serial": f"S{i}", **kw})

    other = _mk(admin, "stor-2", "CH2")
    gone = _mk(admin, "stor-old", "OLD", removed=True)
    for body, msg in ((dict(parentId=ctl), "một tầng"),            # parent already has a parent
                      (dict(parentId=gone), "thanh lý"),
                      (dict(parentId=99999), "Không có thiết bị cha"),
                      (dict(parentId="abc"), "không hợp lệ")):
        r = put(other, **body)
        assert r.status_code == 400 and msg in r.json()["detail"], (body, r.text)
    r = put(ctl, parentId=ctl)
    assert r.status_code == 400 and "chính nó" in r.json()["detail"]
    r = put(chassis, parentId=other)                               # chassis has a child: cannot get a parent
    assert r.status_code == 400 and "đang có thành phần" in r.json()["detail"]
    assert put(ctl).status_code == 200 and _row(ctl) == (chassis, "Controller A")      # missing keys keep the link
    assert put(ctl, slot="x" * 40).status_code == 200 and _row(ctl) == (chassis, "x" * 32)
    assert put(ctl, parentId=None, slot="").status_code == 200 and _row(ctl) == (None, None)


def test_delete_parent_detaches_children(app_, admin, clean):  # noqa: F811
    chassis = _mk(admin, "stor-1", "CH1")
    kid = _mk(admin, "stor-1-a", "CTLA", chassis, "Controller A")
    assert admin.delete(f"/api/assets/dc/{chassis}").status_code == 200
    assert _row(kid) == (None, "Controller A")


def test_import_update_keeps_and_carry_moves_parent_and_children(app_, admin, clean):  # noqa: F811
    assert _upload(admin, "/api/assets/dc/import/commit", _book()).status_code == 200
    db = SessionLocal()
    ids = {a.device_id: a.id for a in db.query(DcAsset)}
    db.close()
    parent, kid = ids["svr124"], ids["svr126"]
    for i, kw in ((parent, dict(deviceId="svr124", serial="4806WY3", assetTag="HSC-SVR-124-2023")),
                  (kid, dict(deviceId="svr126", serial="71FHKZ3", assetTag="HSC-SVR-126-2023", parentId=parent, slot="Controller A"))):
        assert admin.put(f"/api/assets/dc/{i}", json={"category": "server", **kw}).status_code == 200
    r = _upload(admin, "/api/assets/dc/import/commit", _book(acq_old=dt.datetime(2019, 12, 1))).json()   # plain update elsewhere
    assert r["new"] == 0 and _row(kid) == (parent, "Controller A")
    db = SessionLocal()                                                  # both rows come back under new keys
    for i, k in ((parent, "tag:OLD-1"), (kid, "tag:OLD-2")):
        a = db.get(DcAsset, i)
        a.asset_key, a.asset_tag, a.sheet = k, k[4:], "DC-Server"   # the device carried another tag before
    db.commit()
    db.close()
    assert _upload(admin, "/api/assets/dc/import/preview", _book()).json()["counts"]["carryPlacement"] == 2
    _upload(admin, "/api/assets/dc/import/commit", _book())
    db = SessionLocal()
    new_p = db.query(DcAsset).filter_by(asset_key="tag:HSC-SVR-124-2023").one()
    new_k = db.query(DcAsset).filter_by(asset_key="tag:HSC-SVR-126-2023").one()
    assert (new_k.parent_id, new_k.slot, new_p.parent_id) == (new_p.id, "Controller A", None)
    assert _row(parent) == (None, None) and _row(kid) == (None, None)
    db.close()


def test_put_keeps_link_to_decommissioned_parent_and_rejects_bool(app_, admin, clean):  # noqa: F811
    chassis = _mk(admin, "stor-1", "CH1")
    ctl = _mk(admin, "stor-1-a", "CTLA", chassis, "Controller A")
    admin.put(f"/api/assets/dc/{chassis}", json={"category": "storage", "deviceId": "stor-1", "serial": "CH1", "removed": True})
    r = admin.put(f"/api/assets/dc/{ctl}", json={"category": "storage", "deviceId": "stor-1-a", "serial": "CTLA",
                                                 "notes": "x", "parentId": chassis, "slot": "Controller A"})
    assert r.status_code == 200 and _row(ctl) == (chassis, "Controller A")     # unchanged parent: allowed though decommissioned
    other = _mk(admin, "stor-2", "CH2")
    for bad in (True, 1.0, "9" * 5000, 2 ** 40):
        r = admin.put(f"/api/assets/dc/{other}", json={"category": "storage", "deviceId": "stor-2", "serial": "CH2", "parentId": bad})
        assert r.status_code == 400 and "không hợp lệ" in r.json()["detail"]


def test_carry_only_parent_with_mark_missing(app_, admin, clean):  # noqa: F811
    assert _upload(admin, "/api/assets/dc/import/commit", _book()).status_code == 200
    db = SessionLocal()
    parent = db.query(DcAsset).filter_by(device_id="svr124").one().id
    db.close()
    kid = _mk(admin, "ctl-a", "CTLA", parent, "Controller A")          # typed by hand: no sheet
    db = SessionLocal()
    a = db.get(DcAsset, parent)
    a.asset_key, a.asset_tag = "tag:OLD-1", "OLD-1"
    db.commit()
    db.close()
    r = _upload(admin, "/api/assets/dc/import/commit", _book(), markMissing="true").json()
    assert r["removed"] == 1
    db = SessionLocal()
    new_p = db.query(DcAsset).filter_by(asset_key="tag:HSC-SVR-124-2023").one()
    assert db.get(DcAsset, parent).removed and new_p.id != parent
    db.close()
    assert _row(kid) == (new_p.id, "Controller A")


def test_group_of_skips_components(app_, admin, clean):  # noqa: F811
    from app import dc_assets
    old = "01/01/2015"
    chassis = _mk(admin, "stor-1", "CH1", acquiredOn=old, business="SAN")
    _mk(admin, "stor-1-a", "CTLA", chassis, "Controller A", acquiredOn=old, business="SAN")
    db = SessionLocal()
    assert [a.device_id for a in dc_assets.group_of(db, chassis, dt.date(2026, 12, 31))] == ["stor-1"]
    db.close()


def _seed_family(admin):
    """R1: chassis (U1-2) with 2 controllers (no rack), a placed shelf, a loose shelf, a child of a decommissioned parent."""
    rid = admin.post("/api/racks", json={"name": "R1", "uCount": 42, "powerKw": 8}).json()["id"]
    chassis = _mk(admin, "stor-1", "CH1")
    a = _mk(admin, "stor-1-a", "CTLA", chassis, "Controller A")
    b = _mk(admin, "stor-1-b", "CTLB", chassis, "Controller B")
    shelf = _mk(admin, "shelf-1", "SH1", chassis)
    _mk(admin, "shelf-2", "SH2", chassis)                          # no slot, no rack: a device still to be placed
    dead = _mk(admin, "stor-old", "OLD")
    _mk(admin, "stor-old-a", "OLDA", dead, "Controller A")
    admin.put(f"/api/assets/dc/{dead}", json={"category": "storage", "deviceId": "stor-old", "serial": "OLD", "removed": True})
    for i, u in ((chassis, 1), (shelf, 3)):
        assert admin.put(f"/api/racks/placement/{i}", json={"rackId": rid, "uStart": u, "uHeight": 2}).status_code == 200
    return chassis, a, b, shelf


def test_report_notes_and_unplaced(app_, admin, clean):  # noqa: F811
    chassis, a, b, shelf = _seed_family(admin)
    rep = admin.get("/api/racks").json()
    notes = {d["name"]: d.get("note") for d in rep["racks"][0]["devices"]}
    assert notes == {"stor-1": "Thành phần: Controller A · SN CTLA, Controller B · SN CTLB", "shelf-1": "Thuộc stor-1"}
    assert rep["unplaced"] == {"storage": 2}      # shelf-2 + the child of a decommissioned parent; controllers A / B are not counted
    db = SessionLocal()
    assert [x.device_id for x in importer._unplaced(db)] == ["shelf-2", "stor-old-a"]
    db.close()


def test_listing_component_flag_and_totals(app_, admin, clean):  # noqa: F811
    chassis, a, b, shelf = _seed_family(admin)
    data = admin.get("/api/assets/dc").json()
    by = {x["deviceId"]: x for x in data["items"]}
    assert [by[n]["component"] for n in ("stor-1", "stor-1-a", "stor-1-b", "shelf-1", "shelf-2", "stor-old-a")] == [False, True, True, False, False, False]
    assert (by["stor-1-a"]["parentId"], by["stor-1-a"]["slot"]) == (chassis, "Controller A")
    assert (by["stor-1-a"]["level"], by["stor-1-a"]["levelText"], by["stor-1-a"]["noData"]) == ("ok", "Thành phần", False)
    assert data["summary"]["total"] == 4 and data["summary"]["removed"] == 1       # stor-1, shelf-1, shelf-2, stor-old-a | stor-old


@pytest.fixture()
def mem():
    eng = create_engine("sqlite://")
    event.listen(eng, "connect", lambda c, _r: c.execute("PRAGMA foreign_keys=ON"))
    Base.metadata.create_all(eng)
    s = sessionmaker(bind=eng)()
    yield s
    s.close()
    eng.dispose()


def test_builder_member_of_and_inherited_records(mem, monkeypatch):
    from app.shared.identity import norm_serial
    mk = lambda key, name, sn, **kw: DcAsset(**{"asset_key": key, "category": "storage", "device_id": name, "serial": sn,  # noqa: E731
                                                "serial_key": norm_serial(sn), "qty": 1, "removed": False, **kw})
    chassis = mk("t:ch", "stor-1", "CH1")
    gone = mk("t:old", "stor-old", "OLD", removed=True)
    mem.add_all([chassis, gone])
    mem.flush()
    mem.add_all([mk("t:a", "stor-1-a", "ARRAY1", parent_id=chassis.id, slot="Controller A"),
                 mk("t:b", "stor-1-b", "CTLB", parent_id=chassis.id, slot="Controller B"),
                 mk("t:x", "orphan", "CTLX", parent_id=gone.id, slot="Controller A")])
    mem.commit()
    g = builder.Graph()
    arr = g.ci("storage_array", "pure", "pure-1/a", "arr", {})
    g.key(arr, "serial", "ARRAY1")
    builder._dc_assets(mem, g)
    link = {(a[2], b[2], rel): v for (a, b, rel), v in g.links.items()}
    assert link[("t:a", "t:ch", "member_of")]["attrs"] == {"slot": "Controller A"}
    assert link[("t:a", "t:ch", "member_of")]["confidence"] == "strong"
    assert ("t:b", "t:ch", "member_of") in link and not any(k[0] == "t:x" for k in link)   # parent decommissioned: no link
    srv = mk("t:srv", "blade-enc", "ENC1", category="other")
    mem.add(srv)
    mem.flush()
    mem.add(mk("t:bl", "blade-1", "BLADE1", category="server", parent_id=srv.id, slot="Bay 1"))
    mem.commit()
    g = builder.Graph()
    arr = g.ci("storage_array", "pure", "pure-1/a", "arr", {})
    g.key(arr, "serial", "ARRAY1")
    builder._dc_assets(mem, g)
    link = {(a[2], b[2], rel): v for (a, b, rel), v in g.links.items()}
    assert not any(k[0] == "t:srv" and k[2] == "records" for k in link)      # D46b: only a storage array is inherited
    assert ("t:ch", "pure-1/a", "records") in link and link[("t:ch", "pure-1/a", "records")]["attrs"]["matchedBy"] == "component serial"


def test_seed_demo_has_storage_family(app_, admin, clean):  # noqa: F811
    db = SessionLocal()
    service.seed_demo(db)
    db.commit()
    rep = service.report(db, dt.datetime(2026, 12, 15), None)
    r3 = next(r for r in rep["racks"] if r["name"] == "DEMO-R03")
    notes = {d["name"]: d.get("note") for d in r3["devices"]}
    assert notes["demo-stor-01"] == "Thành phần: Controller A · SN DEMOCTLA, Controller B · SN DEMOCTLB"
    assert notes["demo-shelf-01"] == "Thuộc demo-stor-01"
    assert rep["unplaced"].get("storage") is None                    # controllers are components, not unplaced
    db.close()


def test_config_backup_round_trip_parent_with_higher_id(app_, admin, clean):  # noqa: F811
    from app.config_backup import export
    _empty()
    s = SessionLocal()
    kid = DcAsset(asset_key="rt:kid", category="storage", device_id="kid", serial="K", serial_key="K", qty=1, removed=False, slot="Controller A")
    s.add(kid)
    s.flush()
    parent = DcAsset(asset_key="rt:parent", category="storage", device_id="parent", serial="P", serial_key="P", qty=1, removed=False)
    s.add(parent)
    s.flush()
    kid.parent_id = parent.id                                        # the parent row comes after the child in the file
    s.commit()
    assert kid.id < parent.id
    data = export.build(s, PASS)
    s.close()
    _empty()
    assert _post(admin, "restore", data).status_code == 200
    s = SessionLocal()
    k, p = s.query(DcAsset).filter_by(asset_key="rt:kid").one(), s.query(DcAsset).filter_by(asset_key="rt:parent").one()
    assert (k.parent_id, k.slot) == (p.id, "Controller A")
    s.close()
    _empty()
