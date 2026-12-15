"""RD-3: device type library (/api/racks/types), suggestions, ratedW from a type, u_hint."""
import pytest

from app.database import SessionLocal
from app.hardware.models import HwDeviceState, HwPartState
from app.models import DcAsset
from app.racks import text
from app.racks.models import DcDeviceType

from test_racks_api import clean as _clean  # noqa: F401  (fixture)
from test_spend_opex import _login, admin, app_  # noqa: F401,F811  (fixtures)


@pytest.mark.parametrize("model,u", [("PowerEdge R660", 1), ("R7525", 2), ("R740xd", 2), ("PowerEdge R6615", 1), ("poweredge r760", 2),
                                     ("MX740c", None), ("FC630", None), ("M640", None), ("C6420", None), ("XR7620", None),
                                     ("PowerEdge R940", None), ("", None)])
def test_u_hint(model, u):
    assert text.u_hint(model) == u


@pytest.fixture()
def clean(_clean):
    def wipe():
        db = SessionLocal()
        db.query(DcDeviceType).delete()
        db.commit()
        db.close()
    wipe()
    yield
    wipe()


def _asset(name, serial, model, brand="Dell", rack_id=None, removed=False):
    db = SessionLocal()
    db.add(DcAsset(asset_key=f"t:{name}", category="server", device_id=name, serial=serial, serial_key=serial, qty=1, removed=removed,
                   model=model, brand=brand, rack_id=rack_id, u_start=1 if rack_id else None, u_height=2 if rack_id else None))
    db.commit()
    db.close()


def test_type_crud_and_duplicates(app_, admin, clean):  # noqa: F811
    viewer = _login(app_, "viewer1")
    body = {"brand": "Dell", "model": "PowerEdge  R760", "uHeight": 2, "ratedW": 1400, "weightKg": "28,55"}
    assert viewer.post("/api/racks/types", json=body).status_code == 403
    assert viewer.get("/api/racks/types").status_code == 200
    tid = admin.post("/api/racks/types", json=body).json()["id"]
    assert admin.post("/api/racks/types", json={"model": "poweredge r760"}).status_code == 422
    assert admin.post("/api/racks/types", json={"model": "  "}).status_code == 422
    assert admin.post("/api/racks/types", json={"model": "X", "uHeight": 21}).status_code == 422
    t = admin.get("/api/racks/types").json()["types"][0]
    assert (t["uHeight"], t["face"], t["ratedW"], t["weightKg"], t["assets"]) == (2, "full", 1400, 28.6, 0)
    other = admin.post("/api/racks/types", json={"model": "Switch 9300"}).json()["id"]
    assert admin.put(f"/api/racks/types/{other}", json={"model": "poweredge r760"}).status_code == 422
    assert admin.put(f"/api/racks/types/{tid}", json={"ratedW": 1100}).status_code == 200
    t = admin.get("/api/racks/types").json()["types"][0]
    assert t["model"] == "PowerEdge  R760" and t["ratedW"] == 1100 and t["weightKg"] == 28.6
    assert viewer.delete(f"/api/racks/types/{tid}").status_code == 403
    assert admin.delete(f"/api/racks/types/{tid}").status_code == 200
    assert admin.delete(f"/api/racks/types/{tid}").status_code == 404


def test_assets_count_and_suggestions(app_, admin, clean):  # noqa: F811
    _asset("a", "S1", "PowerEdge R760")
    _asset("b", "S2", "poweredge  r760")
    _asset("c", "S3", "PowerEdge R660")
    _asset("d", "S4", "PowerEdge R660", removed=True)
    _asset("e", "S5", "Nexus 9300")
    db = SessionLocal()
    db.add(HwDeviceState(source_key="ome", device_id=1, name="a", service_tag="S3", status="ok"))
    db.flush()
    db.add(HwPartState(source_key="ome", device_id=1, kind="psu", name="PSU1", status="ok", detail="1400 W"))
    db.commit()
    db.close()
    admin.post("/api/racks/types", json={"model": "PowerEdge R760", "uHeight": 2})
    out = admin.get("/api/racks/types").json()
    assert out["types"][0]["assets"] == 2
    sg = {s["modelKey"]: s for s in out["suggestions"]}
    assert set(sg) == {"poweredge r660", "nexus 9300"}
    assert (sg["poweredge r660"]["assets"], sg["poweredge r660"]["uHint"], sg["poweredge r660"]["ratedW"], sg["poweredge r660"]["brand"]) == (1, 1, 1400, "Dell")
    assert sg["nexus 9300"]["uHint"] is None and sg["nexus 9300"]["ratedW"] is None


def test_rated_w_from_type_ome_wins(app_, admin, clean):  # noqa: F811
    rid = admin.post("/api/racks", json={"name": "R1"}).json()["id"]
    _asset("a", "S1", "PowerEdge R760")
    _asset("b", "S2", "Other 1")
    db = SessionLocal()
    ids = {a.device_id: a.id for a in db.query(DcAsset)}
    db.add(HwDeviceState(source_key="ome", device_id=1, name="b", service_tag="S2", status="ok"))
    db.flush()
    db.add(HwPartState(source_key="ome", device_id=1, kind="psu", name="PSU1", status="ok", detail="800 W"))
    db.commit()
    db.close()
    for n in ("a", "b"):
        assert admin.put(f"/api/racks/placement/{ids[n]}", json={"rackId": rid, "uStart": 1 if n == "a" else 3, "uHeight": 2}).status_code == 200
    rows = lambda: {d["name"]: d for d in admin.get("/api/racks").json()["racks"][0]["devices"]}  # noqa: E731
    assert (rows()["a"].get("ratedW"), rows()["a"]["ratedSource"]) == (None, None)
    admin.post("/api/racks/types", json={"model": "poweredge r760", "ratedW": 1400})
    admin.post("/api/racks/types", json={"model": "other 1", "ratedW": 2000})
    r = rows()
    assert (r["a"]["ratedW"], r["a"]["ratedSource"]) == (1400, "type")
    assert (r["b"]["ratedW"], r["b"]["ratedSource"]) == (800, "ome")
