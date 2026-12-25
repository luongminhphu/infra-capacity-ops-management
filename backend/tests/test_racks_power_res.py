"""RD-4 / RD-5 storage + API: power branches (A / B), device feed, reservations, fit with kg, Inbox, rack delete, additive schema."""
import datetime as dt

import pytest
from sqlalchemy import create_engine, inspect, text

from app.database import SessionLocal
from app.models import DcAsset, utcnow
from app.racks.models import DcRack, DcRackFeed, DcRackItem, DcReservation
from app.timeutil import to_vn_date

from test_racks_api import _asset, clean as _clean  # noqa: F401
from test_spend_opex import _login, admin, app_  # noqa: F401,F811  (fixtures)

F32 = {"name": "A", "breakerA": 32, "volts": 230, "phases": 1}


@pytest.fixture()
def clean(_clean):  # noqa: F811
    def wipe():
        db = SessionLocal()
        db.query(DcReservation).delete()
        db.query(DcRackFeed).delete()
        db.commit()
        db.close()
    wipe()
    yield
    wipe()


def _rack(admin, **kw):
    r = admin.post("/api/racks", json={"name": "R1", "uCount": 42, **kw})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _get(admin, name="R1"):
    return {r["name"]: r for r in admin.get("/api/racks").json()["racks"]}[name]


def _day(n):
    return (to_vn_date(utcnow()) + dt.timedelta(days=n)).isoformat()


def test_feeds_upsert_validation_and_effective_kw(app_, admin, clean):
    rid = _rack(admin, powerKw=1, feeds=[F32, {**F32, "name": "B", "breakerA": 16}], maxKg=900)
    r = _get(admin)
    assert r["powerKw"] == 2.944 and r["feedMode"] == "2n" and r["maxKg"] == 900      # 2N: the weaker branch
    assert [(f["name"], f["breakerA"], f["deratePct"]) for f in r["feeds"]] == [("A", 32, 80), ("B", 16, 80)]
    assert [f["kw"] for f in r["feedsOut"]] == [5.888, 2.944]
    db = SessionLocal()
    before = {f.name: f.id for f in db.query(DcRackFeed)}
    assert db.get(DcRack, rid).power_kw == 2.944                                       # old pods read the effective kW
    db.close()
    # a body without `feeds` keeps them; same names keep their rows; a missing name is deleted
    assert admin.put(f"/api/racks/{rid}", json={"notes": "x"}).status_code == 200
    assert len(_get(admin)["feeds"]) == 2
    assert admin.put(f"/api/racks/{rid}", json={"feeds": [{**F32, "breakerA": 40}], "feedMode": "shared"}).status_code == 200
    r = _get(admin)
    assert [f["breakerA"] for f in r["feeds"]] == [40] and r["powerKw"] == 7.36
    db = SessionLocal()
    assert {f.name: f.id for f in db.query(DcRackFeed)} == {"A": before["A"]}
    db.close()
    # mode change without `feeds` recomputes the stored kW from the kept branches (simplify: calc.rack_kw)
    assert admin.put(f"/api/racks/{rid}", json={"feeds": [{**F32, "breakerA": 40}, {**F32, "name": "B"}], "feedMode": "2n"}).status_code == 200
    assert _get(admin)["powerKw"] == 5.888
    assert admin.put(f"/api/racks/{rid}", json={"feedMode": "shared"}).status_code == 200
    db = SessionLocal()
    assert db.get(DcRack, rid).power_kw == 13.248                                      # 7.36 + 5.888
    db.close()
    assert admin.put(f"/api/racks/{rid}", json={"feeds": [{**F32, "breakerA": 40}], "feedMode": "shared"}).status_code == 200
    put = lambda feeds: admin.put(f"/api/racks/{rid}", json={"feeds": feeds}).status_code  # noqa: E731
    assert put([F32, F32]) == 422                                                      # duplicate name
    assert put([{**F32, "name": "C"}]) == 422
    assert put([{**F32, "phases": 3}]) == 422                                          # 3-phase needs line voltage
    assert put([{**F32, "phases": 3, "volts": None}]) == 200                           # defaults to 400 V
    assert _get(admin)["feeds"][0]["volts"] == 400
    assert put([F32, {**F32, "name": "B"}, {**F32, "name": "A"}]) == 422               # > 2
    assert put([{**F32, "breakerA": 0}]) == 422 and put([{**F32, "deratePct": 40}]) == 422
    assert admin.put(f"/api/racks/{rid}", json={"maxKg": 6000}).status_code == 422
    assert put([]) == 200 and _get(admin)["feeds"] == []


def test_report_redundancy_btu_weight_and_place_feed(app_, admin, clean):
    rid = _rack(admin, feeds=[F32, {**F32, "name": "B", "breakerA": 8}], maxKg=100)
    a1, a2 = _asset("a1", "SN1"), _asset("a2", "SN2")
    db = SessionLocal()
    for i in (a1, a2):
        db.get(DcAsset, i).model = "M1"
    db.commit()
    db.close()
    assert admin.post("/api/racks/types", json={"model": "M1", "weightKg": 20}).status_code == 200
    put = lambda i, **b: admin.put(f"/api/racks/placement/{i}", json={"rackId": rid, "uHeight": 1, **b})  # noqa: E731
    assert put(a1, uStart=1, powerW=1000, feed="AB").status_code == 200
    assert put(a2, uStart=2, powerW=500, feed="A").status_code == 200
    assert put(a2, uStart=2, powerW=500, feed="X").status_code == 422
    r = _get(admin)
    d = {x["name"]: x for x in r["devices"]}
    assert (d["a1"]["feed"], d["a2"]["feed"], d["a1"]["weightKg"]) == ("AB", "A", 20.0)
    assert r["btuH"] == 5118 and r["weightKg"] == 40 and r["pctKg"] == 40.0
    assert [f["name"] for f in r["feedsOut"]] == ["A", "B"] and r["redundancy"]["status"] == "ok"
    # no key = keep the branch while the device stays in the rack; "" clears; leaving the rack clears
    assert admin.put(f"/api/racks/placement/{a2}", json={"rackId": rid, "uStart": 3, "uHeight": 1}).status_code == 200
    assert {x["name"]: x["feed"] for x in _get(admin)["devices"]}["a2"] == "A"
    assert put(a2, uStart=3, feed="").status_code == 200
    assert {x["name"]: x["feed"] for x in _get(admin)["devices"]}["a2"] is None
    assert put(a2, uStart=3, feed="B").status_code == 200
    assert admin.put(f"/api/racks/placement/{a2}", json={"rackId": None}).status_code == 200
    db = SessionLocal()
    assert db.get(DcAsset, a2).feed is None
    db.close()


def test_reservations_crud_clash_expiry_kpi_and_fit(app_, admin, clean):
    viewer = _login(app_, "viewer1")
    rid = _rack(admin, powerKw=5, maxKg=100)
    body = {"uStart": 10, "uHeight": 2, "powerW": 800, "weightKg": 40, "project": "Core", "until": _day(30)}
    assert viewer.post(f"/api/racks/{rid}/reservations", json=body).status_code == 403
    assert admin.post("/api/racks/999/reservations", json=body).status_code == 404
    for bad in ({"project": ""}, {"until": ""}, {"until": "x"}, {"uStart": 42}, {"face": "up"}, {"uStart": None}):
        assert admin.post(f"/api/racks/{rid}/reservations", json={**body, **bad}).status_code == 422, bad
    r = admin.post(f"/api/racks/{rid}/reservations", json=body)
    assert r.status_code == 200 and r.json()["warnings"] == []
    res_id = r.json()["id"]
    assert admin.post(f"/api/racks/{rid}/reservations", json={**body, "uStart": 11, "project": "B"}).status_code == 422   # clash
    assert admin.post(f"/api/racks/{rid}/reservations", json={**body, "uStart": 11, "face": "rear"}).status_code == 422    # full vs rear
    assert admin.post(f"/api/racks/{rid}/reservations", json={**body, "uStart": None, "uHeight": 0}).status_code == 200      # power only
    # a device on the held U is only a warning
    a1 = _asset("a1", "SN1")
    w = admin.put(f"/api/racks/placement/{a1}", json={"rackId": rid, "uStart": 10, "uHeight": 1, "powerW": 1000})
    assert w.status_code == 200
    r1 = _get(admin)
    assert r1["reservedU"] == 2 and r1["reservedW"] == 1600 and r1["usedU"] == 1 and r1["errors"] == []
    assert next(x for x in r1["reservations"] if x["id"] == res_id)["overlapsDevice"] is True
    assert sorted(x["uText"] for x in r1["reservations"]) == ["Chỉ giữ điện", "U10–11 · Cả thân"]
    assert (r1["strandedW"], r1["strandedU"]) == (0, 0)
    # fit: 5 kW rack, 1000 + 1600 held; 90 % = 4500; 1000 W more still fits, 2000 W does not
    fit = lambda **q: admin.get("/api/racks/fit", params={"u": 1, **q}).json()  # noqa: E731
    assert [x["name"] for x in fit(w=1000)["fit"]] == ["R1"]
    assert fit(w=2000)["rejected"] == [{"rackId": rid, "name": "R1", "siteCode": None, "reason": "Vượt điện"}]
    assert fit(w=100, kg=70)["rejected"] == []                  # device weight unknown: floor load not graded
    # edit, KPI, expiry
    assert admin.put(f"/api/racks/reservations/{res_id}", json={"until": _day(5)}).status_code == 200
    k = admin.get("/api/racks").json()["kpis"]
    assert (k["reservations"], k["expiring"]) == (2, 1)
    assert (k["usedU"], k["totalU"], k["totalW"], k["btuH"], k["powerMissing"]) == (1, r1["uCount"], 1000, r1["btuH"], 0)   # DX-1 Tổng quan
    assert admin.put(f"/api/racks/reservations/{res_id}", json={"until": _day(-1)}).status_code == 200
    r2 = _get(admin)
    assert r2["reservedU"] == 0 and r2["reservedW"] == 800        # the 800 W power-only hold is still valid
    assert next(x for x in r2["reservations"] if x["id"] == res_id)["active"] is False
    k = admin.get("/api/racks").json()["kpis"]
    assert (k["reservations"], k["expiring"]) == (1, 1)
    assert admin.put(f"/api/racks/reservations/{res_id}", json={"uStart": 10, "uHeight": 2, "until": _day(9)}).status_code == 200
    assert viewer.delete(f"/api/racks/reservations/{res_id}").status_code == 403
    assert admin.delete(f"/api/racks/reservations/{res_id}").status_code == 200
    assert admin.delete(f"/api/racks/reservations/{res_id}").status_code == 404


def test_fit_floor_load_with_known_weights(app_, admin, clean):
    rid = _rack(admin, powerKw=10, maxKg=100)
    assert admin.post(f"/api/racks/{rid}/reservations", json={"uStart": 1, "uHeight": 1, "project": "P", "weightKg": 50, "until": _day(3)}).status_code == 200
    f = lambda kg: admin.get("/api/racks/fit", params={"u": 1, "w": 100, "kg": kg}).json()  # noqa: E731
    assert len(f(40)["fit"]) == 1 and [x["reason"] for x in f(50)["rejected"]] == ["Quá tải sàn"]


def test_inbox_item_for_expiring_reservations(app_, admin, clean):
    from app import inbox
    rid = _rack(admin)
    db = SessionLocal()
    today = to_vn_date(utcnow())
    assert not [i for i in inbox.asset_items(db, today) if i["page"] == "assets-racks"]
    db.close()
    for n, d in ((1, 30), (2, 6), (3, 0)):
        assert admin.post(f"/api/racks/{rid}/reservations", json={"uStart": n, "uHeight": 1, "project": f"P{n}", "until": _day(d)}).status_code == 200
    db = SessionLocal()
    db.query(DcReservation).filter_by(project="P3").one().until = today - dt.timedelta(days=2)      # overdue by now: a new hold may not start in the past
    db.commit()
    got = [i for i in inbox.asset_items(db, today) if i["page"] == "assets-racks"]
    db.close()
    assert len(got) == 1 and got[0]["level"] == "warn" and "2 chỗ giữ trong rack" in got[0]["title"]
    assert "P2" in got[0]["detail"] and "P3" in got[0]["detail"] and "P1" not in got[0]["detail"]


def test_delete_rack_removes_feeds_reservations_and_device_feed(app_, admin, clean):
    rid = _rack(admin, feeds=[F32])
    assert admin.post(f"/api/racks/{rid}/reservations", json={"uStart": 1, "uHeight": 1, "project": "P", "until": _day(9)}).status_code == 200
    a = _asset("a1", "SN1")
    assert admin.put(f"/api/racks/placement/{a}", json={"rackId": rid, "uStart": 5, "uHeight": 1, "feed": "A"}).status_code == 200
    assert admin.delete(f"/api/racks/{rid}").status_code == 200
    db = SessionLocal()
    assert db.query(DcRackFeed).count() == 0 and db.query(DcReservation).count() == 0
    assert db.get(DcAsset, a).feed is None and db.query(DcRackItem).count() == 0
    db.close()


def test_demo_seed_has_branches_and_a_reservation(app_, admin, clean):
    from app.racks import service
    db = SessionLocal()
    service.seed_demo(db)
    db.commit()
    db.close()
    r1, r2 = _get(admin, "DEMO-R01"), _get(admin, "DEMO-R02")
    assert (len(r1["feeds"]), r1["maxKg"], r1["powerKw"], len(r2["feeds"])) == (2, 900, 5.888, 1)
    assert [(x["project"], x["uHeight"], x["powerW"], x["weightKg"], x["active"]) for x in r1["reservations"]] == [("Mở rộng core banking", 2, 800, 40, True)]


def test_import_feed_column(app_, admin, clean):
    from app.racks import importer
    rid = _rack(admin, name="IMP", feeds=[F32, {**F32, "name": "B"}])
    a = _asset("imp1", "SNIMP")
    assert importer.HEAD[-1] == "Nhánh"
    row = {"row": 2, "id": str(a), "name": "", "serial": "", "tag": "", "model": "", "site": "", "rack": "IMP", "u": "3", "h": "1",
           "face": "", "w": "", "feed": "A+B"}
    db = SessionLocal()
    res = importer.run(db, [row, {**row, "row": 3, "feed": "Z"}], "t", False)
    db.rollback()
    db.close()
    assert [x["status"] for x in res["rows"]] == ["error", "error"]       # twice the same device in one file
    db = SessionLocal()
    res = importer.run(db, [row], "t", False)
    assert res["rows"][0]["status"] == "place", res["rows"][0]["reason"]
    assert db.get(DcAsset, a).feed == "AB" and db.get(DcAsset, a).rack_id == rid
    db.rollback()
    res = importer.run(db, [{**row, "feed": "Z"}], "t", False)
    assert res["rows"][0]["reason"] == "Nhánh phải là A, B hoặc A+B."
    db.rollback()
    db.close()


def test_additive_columns_added_to_old_tables(tmp_path, monkeypatch):
    from app import database
    eng = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE dc_rack (id INTEGER PRIMARY KEY, name VARCHAR(64) NOT NULL)"))
        c.execute(text("CREATE TABLE dc_assets (id INTEGER PRIMARY KEY, asset_key VARCHAR(255) NOT NULL)"))
        c.execute(text("CREATE TABLE dc_rack_item (id INTEGER PRIMARY KEY, kind VARCHAR(16) NOT NULL)"))
        c.execute(text("INSERT INTO dc_rack (id, name) VALUES (1, 'old')"))
    monkeypatch.setattr(database, "engine", eng)
    database.ensure_schema()
    insp = inspect(eng)
    assert {"feed_mode", "max_kg"} <= {c["name"] for c in insp.get_columns("dc_rack")}
    assert "feed" in {c["name"] for c in insp.get_columns("dc_assets")}
    assert {"power_w", "feed", "weight_kg"} <= {c["name"] for c in insp.get_columns("dc_rack_item")}
    with eng.begin() as c:
        assert c.execute(text("SELECT feed_mode FROM dc_rack")).scalar() == "2n"
    assert {"dc_rack_feed", "dc_reservation"} <= set(insp.get_table_names())


def test_new_hold_may_not_end_in_the_past_but_an_old_one_can_still_be_edited(admin, clean):
    rid = _rack(admin)
    url, body = f"/api/racks/{rid}/reservations", {"project": "P", "uStart": 5, "uHeight": 2}
    r = admin.post(url, json={**body, "until": _day(-1)})
    assert r.status_code == 422 and r.json()["detail"] == "Hạn giữ chỗ phải từ hôm nay."
    assert admin.post(url, json={**body, "until": _day(0)}).status_code == 200
