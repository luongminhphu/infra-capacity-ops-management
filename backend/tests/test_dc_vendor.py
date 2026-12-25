"""DX-9: supplier (spend_vendors) of a DC device — suggestion from live Opex, form / bulk / apply, import carry, vendor profile."""
import datetime as dt
import json

import pytest

from app import dc_assets
from app.database import SessionLocal
from app.models import AuditLog, DcAsset
from app.racks.models import DcRack
from app.spend.models import OpexAsset, OpexItem, SpendCategory, SpendVendor

from test_spend_opex import _login, admin, app_  # noqa: F401  (fixtures)

TODAY = dt.date(2026, 6, 15)
S = "/api/assets/dc/suggestions"
NAMES = ("Dell VN", "Cisco VN", "Lic Co")


def L(grp="hw_warranty", vid=1, status="active", start=dt.date(2026, 1, 1), end=dt.date(2026, 12, 31)):
    return {"grp": grp, "vendorId": vid, "status": status, "start": start, "end": end}


# ---- pure rules
def test_suggest_rules():
    assert dc_assets.suggest_vendor([L(vid=7)], TODAY) == 7
    assert dc_assets.suggest_vendor([L(vid=7), L(vid=8)], TODAY) is None                    # two vendors: ambiguous
    assert dc_assets.suggest_vendor([L(vid=7), L(vid=7)], TODAY) == 7
    assert dc_assets.suggest_vendor([L(status="planned")], TODAY) is None
    assert dc_assets.suggest_vendor([L(status="stopped")], TODAY) is None
    assert dc_assets.suggest_vendor([L(status="renewed", vid=5)], TODAY) == 5                # old term still running
    assert dc_assets.suggest_vendor([L(status="renewed", vid=5), L(grp="license", vid=9)], TODAY) == 5
    assert dc_assets.suggest_vendor([L(status="renewed", vid=5, end=dt.date(2026, 6, 14)), L(vid=6, start=dt.date(2026, 6, 15))], TODAY) == 6
    assert dc_assets.suggest_vendor([L(end=dt.date(2026, 6, 14))], TODAY) is None           # expired
    assert dc_assets.suggest_vendor([L(start=dt.date(2026, 6, 16))], TODAY) is None         # not started
    assert dc_assets.suggest_vendor([L(grp="license", vid=9)], TODAY) == 9                  # licence only
    assert dc_assets.suggest_vendor([L(grp="license", vid=9), L(vid=7)], TODAY) == 7        # warranty first
    assert dc_assets.suggest_vendor([L(grp="license", vid=9), L(vid=7), L(vid=8)], TODAY) is None
    assert dc_assets.suggest_vendor([L(vid=None)], TODAY) is None
    assert dc_assets.suggest_vendor([], TODAY) is None
    assert dc_assets.active_vendor_ids([L(vid=7), L(grp="license", vid=9), L(vid=3, status="planned")], TODAY) == {7, 9}


# ---- DB fixture
@pytest.fixture()
def world(app_):  # noqa: F811
    db = SessionLocal()

    def wipe():
        db.rollback()
        db.query(AuditLog).filter(AuditLog.action.like("dc_assets.%")).delete(synchronize_session=False)
        mine = db.query(OpexItem).filter(OpexItem.code.like("OPX-T-%"))
        db.query(OpexAsset).filter(OpexAsset.opex_id.in_(mine.with_entities(OpexItem.id).scalar_subquery())).delete(synchronize_session=False)
        mine.delete(synchronize_session=False)
        db.query(DcAsset).update({DcAsset.parent_id: None})
        db.query(DcAsset).delete()
        db.query(DcRack).filter_by(name="T-RK-V1").delete()
        db.query(SpendVendor).filter(SpendVendor.name.in_(NAMES)).delete(synchronize_session=False)
        db.commit()
    wipe()
    v = {n: SpendVendor(name=n, name_norm=n.lower()) for n in NAMES}
    db.add_all(v.values())
    cats = {g: db.query(SpendCategory).filter_by(grp=g).first() or SpendCategory(code=f"T-{g}", name=g, grp=g)
            for g in ("hw_warranty", "license")}
    db.add_all(c for c in cats.values() if c.id is None)
    db.commit()
    n = [0]

    def opex(vendor, serials, grp="hw_warranty", status="active", end=dt.date(2099, 1, 1)):
        n[0] += 1
        o = OpexItem(code=f"OPX-T-{n[0]}", fiscal_year=2026, category_id=cats[grp].id, title="t", vendor_id=v[vendor].id,
                     start_date=dt.date(2020, 1, 1), end_date=end, billing_cycle="yearly", amount_net=1, amount_gross=1,
                     owner_name="A", status=status, created_by="t")
        db.add(o)
        db.flush()
        db.add_all(OpexAsset(opex_id=o.id, serial=s) for s in serials)

    def dev(serial, **kw):
        a = DcAsset(**{"asset_key": f"sn:server:{serial}:{serial}", "category": "server", "device_id": serial.lower(),
                       "serial": serial, "serial_key": serial.upper(), **kw})
        db.add(a)
        db.flush()
        return a
    yield {"db": db, "v": v, "opex": opex, "dev": dev}
    wipe()
    db.close()


def _vendor_rows(client):
    return [i for i in client.get(S).json()["items"] if i["field"] == "vendorId"]


def _ids(db):
    return {a.device_id: a.id for a in db.query(DcAsset)}


def test_suggestions_and_apply(world, admin):
    db, v, opex, dev = world["db"], world["v"], world["opex"], world["dev"]
    dev("A1"); dev("A2"); dev("A3"); dev("A4"); dev("A5"); dev("A6"); dev("A7")
    rem = dev("A8", removed=True)
    parent = dev("P1")
    comp = dev("C1", parent_id=parent.id, slot="Ctrl A")
    dev("H1", vendor_id=v["Lic Co"].id)
    opex("Dell VN", ["A1", "A8", "C1", "H1"])
    opex("Dell VN", ["A2"]); opex("Cisco VN", ["A2"])                    # two vendors → none
    opex("Dell VN", ["A3"], status="planned")
    opex("Dell VN", ["A4"], status="stopped")
    opex("Dell VN", ["A5"], end=dt.date(2020, 6, 1))
    opex("Lic Co", ["A6"], grp="license")
    db.commit()                                                          # A7: no Opex
    got = {a.device_id: vid for a, vid in dc_assets.vendor_suggestions(db, TODAY)}
    assert got == {"a1": v["Dell VN"].id, "a6": v["Lic Co"].id}          # not a8 (removed), c1 (component), h1 (has vendor)
    ids = _ids(db)
    items = _vendor_rows(admin)
    assert {i["deviceId"] for i in items} == {"a1", "a6"} and {i["newText"] for i in items} == {"Dell VN", "Lic Co"}
    body = {"items": [{k: i[k] for k in ("id", "field", "old", "new")} for i in items]}
    assert admin.post(f"{S}/apply", json=body).json()["count"] == 2        # dry run by default
    db.expire_all()
    assert db.get(DcAsset, ids["a1"]).vendor_id is None                  # dry run wrote nothing
    assert admin.post(f"{S}/apply", json={**body, "dryRun": False}).json()["updated"] == 2
    db.expire_all()
    assert db.get(DcAsset, ids["a1"]).vendor_id == v["Dell VN"].id and db.get(DcAsset, ids["a1"]).updated_by == "admin"
    assert db.get(DcAsset, ids["a6"]).vendor_id == v["Lic Co"].id and db.get(DcAsset, ids["h1"]).vendor_id == v["Lic Co"].id
    assert db.get(DcAsset, rem.id).vendor_id is None and db.get(DcAsset, comp.id).vendor_id is None
    d = json.loads(db.query(AuditLog).filter_by(action="dc_assets.suggest_apply").one().detail)
    assert sorted(d["items"]) == sorted([[ids["a1"], "vendorId", None, v["Dell VN"].id], [ids["a6"], "vendorId", None, v["Lic Co"].id]])
    assert _vendor_rows(admin) == []                                     # never overwrites
    assert admin.post(f"{S}/apply", json={**body, "dryRun": False}).status_code == 409


def test_save_validation_and_keep(world, admin):
    db, v, dev = world["db"], world["v"], world["dev"]
    a = dev("S1")
    db.commit()
    url = f"/api/assets/dc/{a.id}"
    base = {"category": "server", "deviceId": "s1", "serial": "S1"}
    assert admin.put(url, json={**base, "vendorId": 999999}).status_code == 400
    assert admin.put(url, json={**base, "vendorId": True}).status_code == 400
    r = admin.put(url, json={**base, "vendorId": str(v["Cisco VN"].id)})
    assert r.status_code == 200
    db.expire_all()
    assert db.get(DcAsset, a.id).vendor_id == v["Cisco VN"].id
    assert admin.put(url, json={**base, "env": "PROD"}).status_code == 200      # key missing: kept
    db.expire_all()
    assert db.get(DcAsset, a.id).vendor_id == v["Cisco VN"].id
    assert admin.put(url, json={**base, "vendorId": ""}).status_code == 200
    db.expire_all()
    assert db.get(DcAsset, a.id).vendor_id is None
    r = admin.post("/api/assets/dc", json={**base, "deviceId": "s9", "serial": "S9", "vendorId": v["Dell VN"].id})
    assert r.status_code == 200
    db.expire_all()
    assert db.get(DcAsset, r.json()["id"]).vendor_id == v["Dell VN"].id


def test_bulk_vendor(world, admin):
    db, v, dev = world["db"], world["v"], world["dev"]
    a, b = dev("B1"), dev("B2", vendor_id=world["v"]["Lic Co"].id)
    db.commit()
    url = "/api/assets/dc/bulk-update"
    ids = [a.id, b.id]
    assert admin.post(url, json={"ids": ids, "fields": {"vendorId": 999999}, "dryRun": True}).status_code == 400
    r = admin.post(url, json={"ids": ids, "fields": {"vendorId": v["Dell VN"].id}, "dryRun": False})
    assert [c["changes"]["vendorId"][0] for c in r.json()["changes"]] == [None, v["Lic Co"].id] and r.json()["updated"] == 2
    db.expire_all()
    assert {db.get(DcAsset, i).vendor_id for i in ids} == {v["Dell VN"].id}
    r = admin.post(url, json={"ids": ids, "fields": {"vendorId": ""}, "dryRun": False})
    assert r.json()["updated"] == 2
    db.expire_all()
    assert {db.get(DcAsset, i).vendor_id for i in ids} == {None}


def test_spend_off_blocks_writes(world, admin):
    db, v, dev = world["db"], world["v"], world["dev"]
    a = dev("O1")
    db.commit()
    assert admin.put("/api/settings/features", json={"features": {"spend": False}}).status_code == 200
    try:
        body = {"category": "server", "deviceId": "o1", "serial": "O1"}
        assert admin.put(f"/api/assets/dc/{a.id}", json={**body, "vendorId": v["Dell VN"].id}).status_code == 403
        assert admin.put(f"/api/assets/dc/{a.id}", json={**body, "env": "UAT"}).status_code == 200      # no key: fine
        assert admin.post("/api/assets/dc/bulk-update", json={"ids": [a.id], "fields": {"vendorId": 1}}).status_code == 403
        item = {"id": a.id, "field": "vendorId", "old": None, "new": v["Dell VN"].id}
        assert admin.post(f"{S}/apply", json={"items": [item]}).status_code == 403
        it = admin.get("/api/assets/dc").json()["items"][0]
        assert "vendorName" not in it and "suggestedVendor" not in it
    finally:
        admin.put("/api/settings/features", json={"features": {"spend": True}})


def test_listing_detail_and_mismatch(world, app_, admin):  # noqa: F811
    db, v, opex, dev = world["db"], world["v"], world["opex"], world["dev"]
    dev("L1")                                                            # no vendor, live Dell warranty → suggestion
    dev("L2", vendor_id=v["Lic Co"].id)                                  # vendor differs from the live contract → mismatch
    dev("L3", vendor_id=v["Dell VN"].id)                                 # same → none
    dev("L4", vendor_id=v["Lic Co"].id)                                  # no live contract → none
    opex("Dell VN", ["L1", "L2", "L3"])
    db.commit()
    by = {i["deviceId"]: i for i in admin.get("/api/assets/dc").json()["items"]}
    assert by["l1"]["suggestedVendor"] == {"id": v["Dell VN"].id, "name": "Dell VN"} and by["l1"]["vendorName"] is None
    assert (by["l2"]["vendorName"], by["l2"]["vendorMismatch"], by["l2"]["suggestedVendor"]) == ("Lic Co", "Dell VN", None)
    assert by["l3"]["vendorMismatch"] is None and by["l4"]["vendorMismatch"] is None
    nobody = _login(app_, "nobody1").get("/api/assets/dc").json()["items"]
    assert nobody and all("vendorName" not in i and "vendorId" not in i and "vendorMismatch" not in i for i in nobody)
    assert "Dell VN" not in json.dumps(nobody)


def test_reimport_rename_keeps_vendor(world):
    db, v, dev = world["db"], world["v"], world["dev"]
    old = dev("R1", vendor_id=v["Dell VN"].id, sheet="S", device_id="old-name")
    db.commit()
    parsed = {"rows": [{"sheet": "S", "row": 2, "category": "server", "business": "", "bizType": "", "env": "", "deviceId": "new-name",
                        "brand": "", "model": "", "serial": "R1", "serialKey": "R1", "assetTag": "", "acquiredOn": None,
                        "location": "", "qty": 1, "removed": False, "notes": "", "key": "sn:server:R1:new-name", "kind": None}],
              "errors": [], "sheets": [{"category": "server"}]}
    p = dc_assets.plan(db, parsed, True)
    assert [(r["deviceId"], o.id) for r, o in p["carry"]] == [("new-name", old.id)]
    dc_assets.apply(db, p, "t")
    db.commit()
    db.expire_all()
    new = db.query(DcAsset).filter_by(asset_key="sn:server:R1:new-name").one()
    assert new.vendor_id == v["Dell VN"].id and db.get(DcAsset, old.id).vendor_id is None


def test_vendor_profile_devices(world, admin):
    db, v, dev = world["db"], world["v"], world["dev"]
    vid = v["Dell VN"].id
    dev("D2", vendor_id=vid)
    rack = DcRack(name="T-RK-V1")
    db.add(rack)
    db.flush()
    dev("D1", vendor_id=vid, model="R750", rack_id=rack.id)
    dev("D3", vendor_id=vid, removed=True)
    parent = dev("DP")
    dev("DC", vendor_id=vid, parent_id=parent.id, slot="Ctrl A")
    dev("DX", vendor_id=v["Cisco VN"].id)
    db.commit()
    p = admin.get(f"/api/spend/vendor-profiles/{vid}").json()
    assert p["deviceCount"] == 2 and [d["deviceId"] for d in p["devices"]] == ["d1", "d2"]
    assert set(p["devices"][0]) == {"id", "deviceId", "model", "serial", "assetTag", "rackName"} and p["devices"][0]["model"] == "R750"
    assert [d["rackName"] for d in p["devices"]] == ["T-RK-V1", None]
    rows = {r["id"]: r for r in admin.get("/api/spend/vendor-profiles").json()}
    assert rows[vid]["devices"] == 2 and rows[v["Cisco VN"].id]["devices"] == 1 and rows[v["Lic Co"].id]["devices"] == 0
