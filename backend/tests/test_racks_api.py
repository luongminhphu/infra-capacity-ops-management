"""/api/racks: CRUD (admin), placement checks, report with OME servers missing from the DC list, Excel carry-over."""

import datetime as dt

import pytest

from app.database import SessionLocal
from app.hardware.models import HwDeviceState, HwPartState, HwPowerState
from app.models import DcAsset
from app.racks.models import DcRack

from test_dc_assets import _book, _upload
from test_spend_opex import _login, admin, app_  # noqa: F401,F811  (fixtures)


@pytest.fixture()
def clean():
    def wipe():
        db = SessionLocal()
        db.query(DcAsset).delete()
        db.query(DcRack).delete()
        db.query(HwPowerState).delete()
        db.query(HwPartState).delete()
        db.query(HwDeviceState).delete()
        db.commit()
        db.close()
    wipe()
    yield
    wipe()


def _asset(name, serial, qty=1):
    db = SessionLocal()
    a = DcAsset(asset_key=f"t:{name}", category="server", device_id=name, serial=serial, serial_key=serial, qty=qty, removed=False)
    db.add(a)
    db.commit()
    i = a.id
    db.close()
    return i


def test_rack_crud_admin_only_and_delete_frees_devices(app_, admin, clean):
    viewer = _login(app_, "viewer1")
    assert viewer.post("/api/racks", json={"name": "R1"}).status_code == 403
    assert viewer.get("/api/racks").status_code == 200
    rid = admin.post("/api/racks", json={"name": "R1", "uCount": 42, "powerKw": 8}).json()["id"]
    assert admin.post("/api/racks", json={"name": "R1"}).status_code == 422
    assert admin.put(f"/api/racks/{rid}", json={"name": "R1", "uCount": 61}).status_code == 422
    assert admin.put(f"/api/racks/{rid}", json={"name": "R1", "uCount": 40, "warnPct": 70}).status_code == 200
    aid = _asset("svr1", "SN1")
    assert admin.put(f"/api/racks/placement/{aid}", json={"rackId": rid, "uStart": 1, "uHeight": 2, "powerW": 500}).status_code == 200
    assert admin.delete(f"/api/racks/{rid}").status_code == 200
    db = SessionLocal()
    a = db.get(DcAsset, aid)
    assert a.rack_id is None and a.u_start is None and a.power_w == 500
    db.close()


def test_placement_checks_and_report(app_, admin, clean):
    rid = admin.post("/api/racks", json={"name": "R1", "uCount": 42, "powerKw": 8}).json()["id"]
    a1, a2, big = _asset("a1", "SN1"), _asset("a2", "SN2"), _asset("big", "SN3", qty=2)
    put = lambda i, **b: admin.put(f"/api/racks/placement/{i}", json={"rackId": rid, **b})  # noqa: E731
    assert put(a1, uStart=41, uHeight=3).status_code == 422                      # past the rack
    assert put(big, uStart=1, uHeight=1).status_code == 422                      # qty > 1
    assert admin.put(f"/api/racks/placement/{a1}", json={"rackId": 999, "uStart": 1, "uHeight": 1}).status_code == 422
    r = put(a1, uStart=5, uHeight=2, powerW=600)
    assert r.status_code == 200 and r.json()["warnings"] == []
    r = put(a2, uStart=6, uHeight=1, powerW=400)
    assert r.status_code == 200 and "Chồng U" in r.json()["warnings"][0]
    rep = admin.get("/api/racks").json()["racks"][0]
    assert rep["level"] == "crit" and rep["totalW"] == 1000 and rep["usedU"] == 2
    assert rep["errors"][0]["u"] == 6
    out = admin.get("/api/racks/fit", params={"u": 2, "w": 500}).json()
    assert [x["name"] for x in out["fit"]] == ["R1"]
    assert admin.get("/api/racks/fit", params={"u": 0, "w": 5}).status_code == 422
    assert admin.put(f"/api/racks/placement/{a1}", json={"rackId": None}).status_code == 200      # clear
    assert admin.get("/api/racks").json()["unplaced"]["server"] == 2                              # a1 + big


def test_report_joins_ome_power_and_lists_missing_servers(app_, admin, clean):
    rid = admin.post("/api/racks", json={"name": "R1", "uCount": 42, "powerKw": 2}).json()["id"]
    aid = _asset("svr9", "AAA0009")
    admin.put(f"/api/racks/placement/{aid}", json={"rackId": rid, "uStart": 1, "uHeight": 1, "powerW": 100})
    db = SessionLocal()
    for n, tag in ((1, "aaa-0009"), (2, "BBB0002")):
        db.add(HwDeviceState(source_key="ome-t", device_id=n, service_tag=tag, name=f"srv{n}", model="PowerEdge R750",
                             status="ok", power_state="on", idrac_ip="10.0.0.%d" % n))
    db.add(HwPowerState(source_key="ome-t", device_id=1, max_w=420, avg_w=300, measured_at=dt.datetime.utcnow()))
    db.add(HwPartState(source_key="ome-t", device_id=1, kind="psu", name="PSU1", detail="1400 W", status="ok"))
    db.add(HwPartState(source_key="ome-t", device_id=1, kind="psu", name="PSU2", detail="750 W", status="ok"))
    db.commit()
    db.close()
    rep = admin.get("/api/racks").json()
    d = rep["racks"][0]["devices"][0]
    assert d["powerW"] == 420 and d["powerSource"] == "measured" and d["ratedW"] == 1400   # measured beats declared 100 W
    assert [m["serviceTag"] for m in rep["omeMissing"]] == ["BBB0002"] and rep["omeMissing"][0]["idracIp"] == "10.0.0.2"


def test_reimport_carries_placement_to_renamed_row(app_, admin, clean):
    assert _upload(admin, "/api/assets/dc/import/commit", _book()).status_code == 200
    rid = admin.post("/api/racks", json={"name": "R1"}).json()["id"]
    db = SessionLocal()
    old = db.query(DcAsset).filter(DcAsset.serial_key == "4806WY3").one()
    oid = old.id
    db.close()
    assert admin.put(f"/api/assets/dc/{oid}", json={"category": "server", "deviceId": "svr124", "serial": "4806WY3",
                                                    "assetTag": "HSC-SVR-124-2023"}).status_code == 200
    assert admin.put(f"/api/racks/placement/{oid}", json={"rackId": rid, "uStart": 3, "uHeight": 2, "powerW": 700}).status_code == 200
    # the same SN comes back under a new asset tag: a new row, the old one is missing from the list
    db = SessionLocal()
    db.get(DcAsset, oid).asset_key = "tag:OLD-TAG"
    db.get(DcAsset, oid).sheet = "DC-Server"
    db.commit()
    db.close()
    pv = _upload(admin, "/api/assets/dc/import/preview", _book()).json()
    assert pv["counts"]["carryPlacement"] == 1
    _upload(admin, "/api/assets/dc/import/commit", _book())
    db = SessionLocal()
    new = db.query(DcAsset).filter(DcAsset.asset_key == "tag:HSC-SVR-124-2023").one()
    assert (new.rack_id, new.u_start, new.u_height, new.power_w) == (rid, 3, 2, 700)
    old = db.get(DcAsset, oid)
    assert old.rack_id is None and old.u_start is None and old.power_w is None
    db.close()


def test_seed_demo_has_overlap_and_hot_rack(app_, admin, clean):
    from app.racks import service
    db = SessionLocal()
    service.seed_demo(db)
    db.commit()
    service.seed_demo(db)                                                    # second call: racks exist, nothing added
    db.close()
    by = {r["name"]: r for r in admin.get("/api/racks").json()["racks"]}
    assert set(by) == {"DEMO-R01", "DEMO-R02", "DEMO-R03"}
    assert by["DEMO-R03"]["level"] == "crit" and by["DEMO-R02"]["pctPower"] == 95.8 and by["DEMO-R02"]["level"] == "bad"
