"""/api/racks: CRUD (admin), placement checks, report with OME servers missing from the DC list, Excel carry-over."""

import datetime as dt
import io

import pytest
from openpyxl import load_workbook

from app.database import SessionLocal
from app.hardware.models import HwDeviceState, HwPartState, HwPowerState
from app.models import DcAsset
from app.racks.models import DcCage, DcRack, DcRackItem, DcSite

from test_dc_assets import _book, _upload
from test_spend_opex import _login, admin, app_  # noqa: F401,F811  (fixtures)


@pytest.fixture()
def clean():
    def wipe():
        db = SessionLocal()
        db.query(DcAsset).delete()
        db.query(DcRackItem).delete()
        db.query(DcRack).delete()
        db.query(DcCage).delete()
        db.query(DcSite).delete()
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
    it = next(x for x in viewer.get("/api/assets/dc").json()["items"] if x["id"] == aid)      # DX-1: Thiết bị shows the rack slot
    assert (it["rackId"], it["rackName"], it["uStart"], it["uHeight"], it["face"], it["powerW"]) == (rid, "R1", 1, 2, None, 500)
    assert it["rackText"] == "R1 · U1–2 · Cả thân"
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
    assert rep["errors"][0]["u"] == "6"
    out = admin.get("/api/racks/fit", params={"u": 2, "w": 500}).json()
    assert out["fit"] == [] and [x["name"] for x in out["fixFirst"]] == ["R1"]          # overlapping rack: fix it first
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
    db.add(HwPowerState(source_key="ome-t", device_id=1, max_w=420, avg_w=300, current_w=310, measured_at=dt.datetime.utcnow(),
                        since_at=dt.datetime.utcnow() - dt.timedelta(days=30)))
    db.add(HwPartState(source_key="ome-t", device_id=1, kind="psu", name="PSU1", detail="1400 W", status="ok"))
    db.add(HwPartState(source_key="ome-t", device_id=1, kind="psu", name="PSU2", detail="750 W", status="ok"))
    db.commit()
    db.close()
    rep = admin.get("/api/racks").json()
    d = rep["racks"][0]["devices"][0]
    assert d["powerW"] == 100 and d["powerSource"] == "declared" and d["ratedW"] == 1400 and d["peakW"] == 420   # declared beats measured
    assert admin.put(f"/api/racks/placement/{aid}", json={"rackId": rid, "uStart": 1, "uHeight": 1, "powerW": None}).status_code == 200
    d = admin.get("/api/racks").json()["racks"][0]["devices"][0]
    assert d["powerW"] == 420 and d["powerSource"] == "measured" and d["powerBasis"] == "peak"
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
    assert admin.put(f"/api/racks/placement/{oid}", json={"rackId": rid, "uStart": 3, "uHeight": 2, "powerW": 700, "face": "rear"}).status_code == 200
    # the same SN comes back under a new asset tag: a new row, the old one is missing from the list
    db = SessionLocal()
    db.get(DcAsset, oid).asset_key = "tag:OLD-TAG"
    db.get(DcAsset, oid).asset_tag = "OLD-TAG"
    db.get(DcAsset, oid).sheet = "DC-Server"
    db.commit()
    db.close()
    pv = _upload(admin, "/api/assets/dc/import/preview", _book()).json()
    assert pv["counts"]["carryPlacement"] == 1
    _upload(admin, "/api/assets/dc/import/commit", _book())
    db = SessionLocal()
    new = db.query(DcAsset).filter(DcAsset.asset_key == "tag:HSC-SVR-124-2023").one()
    assert (new.rack_id, new.u_start, new.u_height, new.power_w, new.face) == (rid, 3, 2, 700, "rear")
    old = db.get(DcAsset, oid)
    assert old.rack_id is None and old.u_start is None and old.power_w is None and old.face is None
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
    assert by["DEMO-R03"]["level"] == "crit" and by["DEMO-R02"]["pctPower"] == 97.7 and by["DEMO-R02"]["level"] == "bad"   # one 32 A branch = 5,888 kW
    assert [e["text"] for e in by["DEMO-R03"]["errors"]] == ["demo-app-a và demo-app-b chồng U11"]               # the one fault seeded on purpose


def test_place_keeps_declared_power_without_key_and_clears_on_null(app_, admin, clean):
    rid = admin.post("/api/racks", json={"name": "R1"}).json()["id"]
    aid = _asset("a1", "SN1")
    put = lambda **b: admin.put(f"/api/racks/placement/{aid}", json=b)  # noqa: E731
    put(rackId=rid, uStart=1, uHeight=1, powerW=500)
    put(rackId=rid, uStart=2, uHeight=1)                                       # no powerW key: kept
    put(rackId=None)                                                           # unplace: kept
    db = SessionLocal()
    assert db.get(DcAsset, aid).power_w == 500
    db.close()
    put(rackId=None, powerW=None)
    db = SessionLocal()
    assert db.get(DcAsset, aid).power_w is None
    db.close()


def test_duplicate_serial_counts_measurement_once(app_, admin, clean):
    rid = admin.post("/api/racks", json={"name": "R1", "powerKw": 10}).json()["id"]
    a1, a2 = _asset("x1", "DUP0001"), _asset("x2", "DUP0001")
    for i, u in ((a1, 1), (a2, 3)):
        admin.put(f"/api/racks/placement/{i}", json={"rackId": rid, "uStart": u, "uHeight": 2})
    db = SessionLocal()
    db.add(HwDeviceState(source_key="ome-t", device_id=1, service_tag="DUP0001", name="s", model="m", status="ok", power_state="on"))
    db.add(HwPowerState(source_key="ome-t", device_id=1, max_w=450, avg_w=400, measured_at=dt.datetime.utcnow(),
                        since_at=dt.datetime.utcnow() - dt.timedelta(days=2)))
    db.commit()
    db.close()
    rk = admin.get("/api/racks").json()["racks"][0]
    assert rk["totalW"] == 450 and rk["missingPower"] == 1
    assert rk["devices"][1]["note"] == "trùng serial — số đo đã tính ở x1"


def test_put_keeps_missing_keys_and_warns_when_shrunk(app_, admin, clean):
    rid = admin.post("/api/racks", json={"name": "R1", "uCount": 42, "powerKw": 8, "warnPct": 70}).json()["id"]
    aid = _asset("a1", "SN1")
    admin.put(f"/api/racks/placement/{aid}", json={"rackId": rid, "uStart": 30, "uHeight": 4})
    r = admin.put(f"/api/racks/{rid}", json={"uCount": 20})
    assert r.status_code == 200 and "U cuối là 33" in r.json()["warnings"][0]
    db = SessionLocal()
    rk = db.get(DcRack, rid)
    assert (rk.name, rk.power_kw, rk.warn_pct, rk.u_count) == ("R1", 8, 70, 20)
    db.close()


def test_omeMissing_ignores_removed_rows_and_seed_runs_once(app_, admin, clean):
    from app.racks import service
    aid = _asset("gone", "GONE001")
    db = SessionLocal()
    db.get(DcAsset, aid).removed = True
    db.add(HwDeviceState(source_key="ome-t", device_id=1, service_tag="GONE001", name="s", model="m", status="ok", power_state="on"))
    db.commit()
    db.close()
    assert [m["serviceTag"] for m in admin.get("/api/racks").json()["omeMissing"]] == ["GONE001"]
    db = SessionLocal()
    service.seed_demo(db)                                                    # a real (non demo:) device is listed: no seed
    assert db.query(DcRack).count() == 0
    db.query(DcAsset).delete()
    db.commit()
    service.seed_demo(db)
    db.commit()
    assert db.query(DcRack).count() == 3
    db.query(DcRack).delete()
    db.commit()
    service.seed_demo(db)                                                    # racks deleted, demo devices remain: no seed, no error
    db.commit()
    assert db.query(DcRack).count() == 0
    db.close()


# ---- sites, cages and grid cells (RD-1) ----

def _site(admin, code, name="S"):
    return admin.post("/api/racks/sites", json={"code": code, "name": name}).json()["id"]


def _cage(admin, site, name="C1", **kw):
    r = admin.post("/api/racks/cages", json={"siteId": site, "name": name, **kw})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _rack_row(rid):
    db = SessionLocal()
    r = db.get(DcRack, rid)
    out = (r.site_id, r.cage_id, r.grid_row, r.grid_col)
    db.close()
    return out


def test_site_crud_and_guards(app_, admin, clean):
    viewer = _login(app_, "viewer1")
    assert viewer.post("/api/racks/sites", json={"code": "DC", "name": "x"}).status_code == 403
    sid = _site(admin, " dc ", "Data Center")
    assert admin.post("/api/racks/sites", json={"code": "DC", "name": "again"}).status_code == 422
    assert admin.post("/api/racks/sites", json={"code": "bad code", "name": "x"}).status_code == 422
    assert admin.put(f"/api/racks/sites/{sid}", json={"name": "DC 1"}).status_code == 200
    assert [(s["code"], s["name"]) for s in admin.get("/api/racks").json()["sites"]] == [("DC", "DC 1")]
    assert admin.put("/api/racks/sites/9999", json={}).status_code == 404
    cid = _cage(admin, sid)
    r = admin.delete(f"/api/racks/sites/{sid}")
    assert r.status_code == 422 and "1 khu vực / 0 tủ" in r.json()["detail"]
    admin.delete(f"/api/racks/cages/{cid}")
    rid = admin.post("/api/racks", json={"name": "R1", "siteId": sid}).json()["id"]
    assert "0 khu vực / 1 tủ" in admin.delete(f"/api/racks/sites/{sid}").json()["detail"]
    admin.delete(f"/api/racks/{rid}")
    assert admin.delete(f"/api/racks/sites/{sid}").status_code == 200


def test_cage_crud_cells_and_resize(app_, admin, clean):
    viewer = _login(app_, "viewer1")
    sid = _site(admin, "DC")
    assert viewer.post("/api/racks/cages", json={"siteId": sid, "name": "C"}).status_code == 403
    cid = _cage(admin, sid, "C1", room="P1", rows=3, cols=2)
    assert admin.post("/api/racks/cages", json={"siteId": sid, "name": "C1"}).status_code == 422          # same name, same site
    assert admin.post("/api/racks/cages", json={"siteId": sid, "name": "C2", "rows": 21}).status_code == 422
    assert admin.post("/api/racks/cages", json={"siteId": 999, "name": "C3"}).status_code == 422
    c2 = _cage(admin, sid, "C2", rows=1, cols=1)
    b1 = admin.post("/api/racks", json={"name": "B1", "cageId": cid, "gridRow": 1, "gridCol": 1}).json()["id"]
    b2 = admin.post("/api/racks", json={"name": "B2"}).json()["id"]
    assert _rack_row(b1) == (sid, cid, 1, 1)
    put = lambda i, **b: admin.put(f"/api/racks/{i}", json=b)  # noqa: E731
    assert put(b2, cageId=cid, gridRow=1, gridCol=1).status_code == 422                        # cell taken
    assert put(b2, cageId=cid, gridRow=4, gridCol=1).status_code == 422                        # outside the grid
    assert put(b2, cageId=cid, gridRow=1, gridCol=3).status_code == 422
    assert put(b2, cageId=999, gridRow=1, gridCol=1).status_code == 422                        # no such cage
    assert put(b2, cageId=cid, gridRow=3, gridCol=2).status_code == 200                        # place
    assert put(b2, notes="x").status_code == 200 and _rack_row(b2) == (sid, cid, 3, 2)         # key missing: cell kept
    assert put(b2, cageId=cid, gridRow=2, gridCol=2).status_code == 200                        # move cell
    assert put(b2, cageId=c2, gridRow=1, gridCol=1).status_code == 200                         # move cage
    assert put(b2, cageId=cid, gridRow=3, gridCol=2).status_code == 200
    rep = admin.get("/api/racks").json()
    assert {r["name"]: (r["cageId"], r["gridRow"], r["gridCol"]) for r in rep["racks"]} == {"B1": (cid, 1, 1), "B2": (cid, 3, 2)}
    assert {c["name"]: c["placed"] for c in rep["cages"]} == {"C1": 2, "C2": 0}
    r = admin.put(f"/api/racks/cages/{cid}", json={"rows": 2})                                 # B2 sits in row 3
    assert r.status_code == 422 and "B2 (Hàng 3 · Cột 2)" in r.json()["detail"] and "B1" not in r.json()["detail"]
    db = SessionLocal()
    assert db.get(DcCage, cid).rows == 3
    db.close()
    assert put(b2, cageId=None).status_code == 200 and _rack_row(b2) == (sid, None, None, None)
    assert admin.put(f"/api/racks/cages/{cid}", json={"rows": 2}).status_code == 200            # nothing outside now
    assert put(b1, cageId=cid, gridRow=1, gridCol=None).status_code == 422
    assert admin.delete(f"/api/racks/cages/{cid}").status_code == 200
    assert _rack_row(b1) == (sid, None, None, None)
    assert admin.delete(f"/api/racks/cages/{cid}").status_code == 404


def test_site_follows_cage_and_filters(app_, admin, clean):
    dc, dr = _site(admin, "DC"), _site(admin, "DR")
    cdr = _cage(admin, dr, "C1", rows=2, cols=2)
    b = admin.post("/api/racks", json={"name": "B1", "siteId": dc}).json()["id"]
    assert admin.post("/api/racks", json={"name": "B1", "siteId": dr}).status_code == 200            # same name, other site
    assert admin.post("/api/racks", json={"name": "B1", "siteId": dr}).status_code == 422            # same site
    assert admin.post("/api/racks", json={"name": "B1", "siteId": 999}).status_code == 422
    assert admin.put(f"/api/racks/{b}", json={"cageId": cdr, "gridRow": 1, "gridCol": 1}).status_code == 422   # B1 exists in DR
    assert admin.put(f"/api/racks/{b}", json={"name": "B9"}).status_code == 200
    assert admin.put(f"/api/racks/{b}", json={"cageId": cdr, "gridRow": 1, "gridCol": 1, "siteId": dc}).status_code == 422
    assert admin.put(f"/api/racks/{b}", json={"cageId": cdr, "gridRow": 1, "gridCol": 1}).status_code == 200
    assert _rack_row(b)[0] == dr
    assert admin.put(f"/api/racks/{b}", json={"siteId": None}).status_code == 422                  # in a cage: site follows the cage
    # the cage moves to DC: its racks follow
    assert admin.put(f"/api/racks/cages/{cdr}", json={"siteId": dc}).status_code == 200
    assert _rack_row(b)[0] == dc
    db = SessionLocal()
    assert not db.query(DcRack).join(DcCage, DcRack.cage_id == DcCage.id).filter(DcRack.site_id != DcCage.site_id).count()
    db.close()
    admin.post("/api/racks", json={"name": "LOOSE"})
    names = lambda **q: sorted(r["name"] for r in admin.get("/api/racks", params=q).json()["racks"])  # noqa: E731
    assert names() == ["B1", "B9", "LOOSE"]
    assert names(site=dc) == ["B9"] and names(site=dr) == ["B1"] and names(site="none") == ["LOOSE"]
    for bad in ("abc", "999", "²", "99999999999"):
        assert admin.get("/api/racks", params={"site": bad}).status_code == 422
    cut = admin.get("/api/racks", params={"site": dc}).json()
    assert cut["omeMissing"] is None and cut["unplaced"] is None and cut["site"]["code"] == "DC"
    assert [c["name"] for c in cut["cages"]] == ["C1"] and admin.get("/api/racks", params={"site": dr}).json()["cages"] == []
    assert admin.get("/api/racks", params={"site": "none"}).json()["site"]["name"] == "Chưa gán site"
    assert admin.get("/api/racks").json()["omeMissing"] == [] and [s["racks"] for s in admin.get("/api/racks").json()["sites"]] == [1, 1]
    fit = admin.get("/api/racks/fit", params={"u": 1, "w": 1, "site": dr}).json()
    assert [x["name"] for x in fit["unknownPower"]] == ["B1"] and fit["unknownPower"][0]["siteCode"] == "DR" and not fit["fit"]
    for ext in ("pdf", "xlsx"):
        r = admin.get(f"/api/racks/report.{ext}", params={"site": dr})
        assert r.status_code == 200 and "_DR_" in r.headers["content-disposition"]
        assert admin.get(f"/api/racks/report.{ext}", params={"site": "none"}).status_code == 200
    from app.excel_racks import build_xlsx
    from app.report_racks import render_html
    html = render_html(cut, "u")
    assert "Không thuộc site nào" in html and "Site: DC" in html and "không tính theo site" in html
    from io import BytesIO
    from openpyxl import load_workbook
    wb = load_workbook(BytesIO(build_xlsx(cut)))
    assert any("Không thuộc site nào" in str(c.value) for ws in wb for row in ws.iter_rows() for c in row)


def test_site_filter_keeps_serial_dedup_of_all_racks(app_, admin, clean):
    dc, dr = _site(admin, "DC"), _site(admin, "DR")
    r1 = admin.post("/api/racks", json={"name": "A", "siteId": dc, "powerKw": 10}).json()["id"]
    r2 = admin.post("/api/racks", json={"name": "B", "siteId": dr, "powerKw": 10}).json()["id"]
    a1, a2 = _asset("x1", "DUP0001"), _asset("x2", "DUP0001")                  # a1 has the smaller id: it keeps the reading
    admin.put(f"/api/racks/placement/{a1}", json={"rackId": r1, "uStart": 1, "uHeight": 1})
    admin.put(f"/api/racks/placement/{a2}", json={"rackId": r2, "uStart": 1, "uHeight": 1})
    db = SessionLocal()
    db.add(HwDeviceState(source_key="ome-t", device_id=1, service_tag="DUP0001", name="s", model="m", status="ok", power_state="on"))
    db.add(HwPowerState(source_key="ome-t", device_id=1, max_w=450, avg_w=400, measured_at=dt.datetime.utcnow(),
                        since_at=dt.datetime.utcnow() - dt.timedelta(days=2)))
    db.commit()
    db.close()
    tw = lambda **q: {r["name"]: r["totalW"] for r in admin.get("/api/racks", params=q).json()["racks"]}  # noqa: E731
    assert tw()["B"] == 0 and tw(site=dr) == {"B": 0} and tw(site=dc) == {"A": 450}


def test_seed_demo_has_sites_and_cage(app_, admin, clean):
    from app.racks import service
    db = SessionLocal()
    service.seed_demo(db)
    db.commit()
    db.close()
    rep = admin.get("/api/racks").json()
    assert [(s["code"], s["racks"]) for s in rep["sites"]] == [("DC", 2), ("DR", 1)]
    assert [(c["name"], c["rows"], c["cols"], c["placed"]) for c in rep["cages"]] == [("DEMO-CAGE-1", 2, 4, 2)]
    assert {r["name"]: (r["siteCode"], r["gridRow"], r["gridCol"]) for r in rep["racks"]}["DEMO-R03"] == ("DR", None, None)
    from app.racks.text import place_text
    assert {r["name"]: place_text(r) for r in rep["racks"]} == {
        "DEMO-R01": "DC · DEMO-CAGE-1 · Hàng 1 · Cột 1", "DEMO-R02": "DC · DEMO-CAGE-1 · Hàng 1 · Cột 2", "DEMO-R03": "DR · Phòng máy DEMO"}
    from app.report_racks import render_html
    assert "DEMO-CAGE-1 · Hàng 1 · Cột 2" in render_html(rep, "u")


def test_slot_unique_index_is_restored_and_enforced(app_, clean):
    from sqlalchemy import inspect, text
    from sqlalchemy.exc import IntegrityError
    from app.database import engine, ensure_schema
    ensure_schema()
    with engine.begin() as conn:
        conn.execute(text("DROP INDEX IF EXISTS uq_dc_rack_slot"))
    ensure_schema()
    assert "uq_dc_rack_slot" in {i["name"] for i in inspect(engine).get_indexes("dc_rack")}
    db = SessionLocal()
    s = DcSite(code="T", name="t")
    db.add(s)
    db.flush()
    c = DcCage(site_id=s.id, name="c", rows=1, cols=1)
    db.add(c)
    db.flush()
    db.add(DcRack(name="a", site_id=s.id, cage_id=c.id, grid_row=1, grid_col=1))
    db.flush()
    db.add(DcRack(name="b", site_id=s.id, cage_id=c.id, grid_row=1, grid_col=1))
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()
    db.close()


def test_racks_without_site_still_have_unique_names(app_, clean):
    from sqlalchemy.exc import IntegrityError
    db = SessionLocal()
    db.add(DcRack(name="dup"))
    db.flush()
    db.add(DcRack(name="dup"))
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()
    db.close()


def test_seed_demo_skipped_when_a_site_exists(app_, admin, clean):
    from app.racks import service
    _site(admin, "DC")
    db = SessionLocal()
    service.seed_demo(db)
    db.commit()
    assert not db.query(DcRack).count()
    db.close()


def test_passive_items_crud_faces_and_warnings(app_, admin, clean):
    rid = admin.post("/api/racks", json={"name": "R1", "uCount": 42}).json()["id"]
    assert _login(app_, "viewer1").post(f"/api/racks/{rid}/items", json={"kind": "odf", "uStart": 1}).status_code == 403
    post = lambda **b: admin.post(f"/api/racks/{rid}/items", json=b)  # noqa: E731
    assert post(kind="router", uStart=1).status_code == 422                       # unknown kind
    assert post(kind=[], uStart=1).status_code == 422                             # not a string
    assert post(kind="odf", uStart=1, face="side").status_code == 422            # unknown face
    assert post(kind="odf", uStart=43).status_code == 422                         # past the rack
    assert post(kind="odf", uStart=41, uHeight=3).status_code == 422
    assert post(kind="odf", uStart=1, uHeight=11).status_code == 422
    sw = _asset("sw1", "SN1")
    assert admin.put(f"/api/racks/placement/{sw}", json={"rackId": rid, "uStart": 10, "uHeight": 1, "face": "front"}).json()["warnings"] == []
    r = post(kind="patch_panel", uStart=10, label="PP <b>")                       # default face rear: no clash with a front device
    assert r.status_code == 200 and r.json()["warnings"] == []
    iid = r.json()["id"]
    assert admin.put(f"/api/racks/items/{iid}", json={"face": "full"}).json()["warnings"] == ["Chồng U với sw1 (U10–10)."]
    assert admin.put(f"/api/racks/items/{iid}", json={"face": "rear"}).json()["warnings"] == []
    assert admin.put(f"/api/racks/placement/{sw}", json={"rackId": rid, "uStart": 10, "uHeight": 1, "face": "full"}).json()["warnings"] == ["Chồng U với PP <b> (U10–10)."]
    assert admin.put(f"/api/racks/placement/{sw}", json={"rackId": rid, "uStart": 10, "uHeight": 1}).status_code == 200   # key missing: keeps full
    db = SessionLocal()
    assert db.get(DcAsset, sw).face is None and db.get(DcRackItem, iid).u_height == 1       # stored: full = NULL; PUT kept the rest
    db.close()
    assert admin.put(f"/api/racks/items/{iid}", json={"uStart": 50}).status_code == 422
    assert admin.put("/api/racks/items/9999", json={}).status_code == 404
    devs = {d["uid"]: d for d in admin.get("/api/racks").json()["racks"][0]["devices"]}
    assert set(devs) == {f"a{sw}", f"i{iid}"} and "id" not in devs[f"i{iid}"] and devs[f"i{iid}"]["powerSource"] == "passive"
    assert admin.put(f"/api/racks/placement/{sw}", json={"rackId": rid, "uStart": 1, "uHeight": 1, "face": "rear"}).status_code == 200
    assert admin.put(f"/api/racks/placement/{sw}", json={"rackId": None}).status_code == 200
    db = SessionLocal()
    assert db.get(DcAsset, sw).face is None                                      # leaving the rack drops the face
    db.close()
    assert admin.delete(f"/api/racks/items/{iid}").status_code == 200
    assert admin.delete(f"/api/racks/items/{iid}").status_code == 404
    post(kind="blank", uStart=3)
    assert admin.delete(f"/api/racks/{rid}").status_code == 200
    db = SessionLocal()
    assert db.query(DcRackItem).count() == 0                                     # deleting the rack deletes its items
    db.close()


def test_ids_collide_across_tables_but_uids_do_not(app_, admin, clean):
    rid = admin.post("/api/racks", json={"name": "R1"}).json()["id"]
    aid = _asset("x", "SN9")
    db = SessionLocal()
    db.add(DcRackItem(id=aid, rack_id=rid, kind="odf", u_start=2, u_height=1, face="rear"))
    db.commit()
    db.close()
    admin.put(f"/api/racks/placement/{aid}", json={"rackId": rid, "uStart": 2, "uHeight": 1})
    rep = admin.get("/api/racks").json()["racks"][0]
    assert sorted(d["uid"] for d in rep["devices"]) == sorted([f"a{aid}", f"i{aid}"])
    assert rep["errors"][0]["deviceIds"] == [f"a{aid}", f"i{aid}"]


def test_seed_demo_has_passive_items_without_overlap(app_, admin, clean):
    from app.racks import service
    db = SessionLocal()
    service.seed_demo(db)
    db.commit()
    db.close()
    r1 = {r["name"]: r for r in admin.get("/api/racks").json()["racks"]}["DEMO-R01"]
    assert r1["errors"] == []
    assert {d["kind"] for d in r1["devices"] if d.get("passive")} == {"odf", "patch_panel", "cable_mgmt", "blank", "pdu", "disk_shelf"}
    assert [d["face"] for d in r1["devices"] if d["name"] == "demo-sw-core"] == ["front"]


def test_fleet_level_matches_the_thiet_bi_verdict():
    """DX-1 Gate 2 F2: one level for Thiết bị and Trung tâm dữ liệu → Tổng quan."""
    from app.dc_assets import fleet_level
    base = {"crit": 0, "ge5": 0, "warn": 0, "noData": 0, "live": 10}
    assert fleet_level(base) == "ok"
    assert fleet_level({**base, "warn": 2}) == "warn"
    assert fleet_level({**base, "ge5": 1}) == "bad"
    assert fleet_level({**base, "ge5": 1, "crit": 1}) == "crit"
    assert fleet_level({**base, "noData": 6}) == "warn"           # most devices without a start date: not "safe"
    assert fleet_level({**base, "noData": 5}) == "ok"
    assert fleet_level({**base, "ge5": 1, "noData": 6}) == "bad"


def test_passive_item_power_is_optional_for_every_kind(app_, admin, clean):
    rid = admin.post("/api/racks", json={"name": "R1", "uCount": 42, "powerKw": 5}).json()["id"]
    post = lambda **b: admin.post(f"/api/racks/{rid}/items", json=b)  # noqa: E731
    rack = lambda: admin.get("/api/racks").json()["racks"][0]  # noqa: E731
    iid = post(kind="other", uStart=27, uHeight=2, label="SHELF-01", notes="n").json()["id"]
    put = lambda **b: admin.put(f"/api/racks/items/{iid}", json=b)  # noqa: E731
    assert (rack()["totalW"], rack()["powerStatus"], rack()["missingPower"]) == (0, "ok", 0)
    for bad in ({"powerW": -1}, {"powerW": "x"}, {"feed": "C"}, {"powerW": 1, "feed": ["A"]}, {"weightKg": -2}):
        assert put(**bad).status_code == 422
    assert put(kind="disk_shelf").status_code == 200 and rack()["totalW"] == 0         # W may stay empty
    assert put(powerW="450", feed="A", weightKg="45").status_code == 200
    d = rack()["devices"]
    assert [(x["itemId"], x["name"], x["uStart"], x["uHeight"], x["notes"], x["powerW"], x["feed"], x["weightKg"], x["draw"]) for x in d] == [
        (iid, "SHELF-01", 27, 2, "n", 450, "A", 45, "storage")]
    assert put(label="S2", kind="patch_panel").status_code == 200 and rack()["totalW"] == 450     # missing keys (an old tab) keep W
    assert put(powerW="").status_code == 200                                         # cleared: 0 W, the branch stays as information
    x = rack()
    assert (x["totalW"], x["devices"][0]["feed"], x["devices"][0]["powerSourceText"]) == (0, "A", "Thụ động")
    assert post(kind="pdu", uStart=1).status_code == 200
    p = next(x for x in rack()["devices"] if x["kind"] == "pdu")
    assert (p["name"], p["face"], p["uHeight"], p["powerW"]) == ("Nguồn", "rear", 1, 0)


def test_partner_device_counts_in_the_rack_but_not_in_the_hsc_list(app_, admin, clean):
    from app import excel_dc_catalog, report_dc_catalog
    from app.dc_assets import catalog
    from app.models import utcnow
    from app.racks.service import report
    from app.report_racks import render_html
    rid = admin.post("/api/racks", json={"name": "R1", "uCount": 42, "feeds": [{"name": "A", "breakerA": 32}]}).json()["id"]
    aid = _asset("svr1", "SN1")
    admin.put(f"/api/racks/placement/{aid}", json={"rackId": rid, "uStart": 1, "uHeight": 1, "powerW": 100})
    db = SessionLocal()
    cat = lambda: catalog(db, utcnow(), 60, 54)  # noqa: E731
    before = cat()
    post = lambda **b: admin.post(f"/api/racks/{rid}/items", json={"kind": "partner", "uStart": 10, "uHeight": 2, **b})  # noqa: E731
    assert post().status_code == 422 and post(partner="  ").status_code == 422
    iid = post(partner="VNPT <b>", label="router-01", powerW="600", feed="A").json()["id"]
    rep = admin.get("/api/racks").json()
    r, k = rep["racks"][0], rep["kpis"]
    assert (r["usedU"], r["totalW"], r["feedsOut"][0]["loadW"], r["btuH"], r["missingPower"]) == (3, 700, 700, 2388, 0)
    assert (k["partners"], k["partnerU"], k["partnerW"], k["partnerNoPower"]) == (1, 2, 600, 0)
    d = next(x for x in r["devices"] if x.get("passive"))
    assert (d["name"], d["partner"], d["face"], d["draw"]) == ("router-01 · VNPT <b>", "VNPT <b>", "full", "other")
    after = cat()
    assert (after["items"], after["types"], after["kpis"]["devices"]) == (before["items"], before["types"], 1)
    assert before["kpis"]["freeU"] - after["kpis"]["freeU"] == 2 and not before["kpis"]["partnerText"]
    note = "Số theo tủ gồm 1 thiết bị đối tác (2 U, 600 W), không có trong danh mục thiết bị."
    html = report_dc_catalog.render_html(after, "t")
    assert note in html and "VNPT &lt;b&gt;" in html and "VNPT <b>" not in html
    wb = load_workbook(io.BytesIO(excel_dc_catalog.build_xlsx(after)))
    assert any(note in str(c.value) for row in wb["Tủ rack"].iter_rows(max_row=4) for c in row)
    html = render_html(report(db, utcnow()), "t")
    assert "Thiết bị đối tác" in html and "VNPT &lt;b&gt;" in html and "VNPT <b>" not in html
    db.close()
    put = lambda **b: admin.put(f"/api/racks/items/{iid}", json=b)  # noqa: E731
    assert put(powerW="").status_code == 200                                          # not written: 0 W, counted as such
    k = admin.get("/api/racks").json()["kpis"]
    assert (k["partnerW"], k["partnerNoPower"], k["powerMissing"]) == (0, 1, 0)
    assert put(powerW="0").status_code == 200 and admin.get("/api/racks").json()["kpis"]["partnerNoPower"] == 0
    assert "Thiết bị đối tác" in put(kind="patch_panel").json()["warnings"][0]        # an old tab without this kind
    assert put(partner="FPT").status_code == 200 and put(kind="partner").status_code == 200      # not taken for another kind, the stored one stays
    d = next(x for x in admin.get("/api/racks").json()["racks"][0]["devices"] if x.get("passive"))
    assert d["partner"] == "VNPT <b>"
