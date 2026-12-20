"""DX-3: Dell OME health on the rack faces — same level rule as the Phần cứng page, worst per tag, 7-day alert count, rack
summary kept apart from the U / power level, faults = bad / crit only, duplicate serial counted once, demo R01 shows a fault."""
import datetime as dt

import pytest

from app.database import SessionLocal
from app.hardware import service as hw_service
from app.hardware.models import HwAlert, HwComponentHealth, HwDiskState, HwFirmwareState, HwDeviceState, HwPartState, HwSourceState
from app.racks import calc
from app.racks.models import DcRack

from test_racks_api import _asset, clean  # noqa: F401  (fixture)
from test_spend_opex import admin, app_  # noqa: F401,F811  (fixtures)

EXTRA = (HwAlert, HwComponentHealth, HwDiskState, HwFirmwareState, HwSourceState)


@pytest.fixture()
def ome(monkeypatch, clean):  # noqa: F811
    monkeypatch.setattr(hw_service, "_keys", lambda: ["ome-t"])
    db = SessionLocal()
    now = dt.datetime.utcnow()
    for i, tag in enumerate(("PSU0001", "DSK0002", "FWB0003", "GONE004", "OKAY005"), 1):
        db.add(HwDeviceState(source_key="ome-t", device_id=i, service_tag=tag, name=f"srv{i}", model="R750",
                             status="crit" if tag == "GONE004" else "ok", power_state="on"))
    db.add(HwDeviceState(source_key="ome-off", device_id=9, service_tag="OKAY005", name="old", model="R750", status="crit", power_state="on"))
    db.add(HwPartState(source_key="ome-t", device_id=1, kind="psu", name="PSU2", status="bad"))
    db.add(HwDiskState(source_key="ome-t", device_id=2, slot="Disk 0", status="ok", predictive_failure=True))
    db.add(HwFirmwareState(source_key="ome-t", device_id=3, component="BIOS", compliance="upgrade"))
    db.add_all([HwAlert(source_key="ome-t", alert_id=1, device_id=1, severity="warn", at=now - dt.timedelta(days=1)),
                HwAlert(source_key="ome-t", alert_id=2, device_id=None, service_tag="PSU0001", severity="crit", at=now - dt.timedelta(days=2)),
                HwAlert(source_key="ome-t", alert_id=3, device_id=1, severity="crit", at=now - dt.timedelta(days=10)),
                HwAlert(source_key="ome-t", alert_id=4, device_id=1, severity="info", at=now)])
    db.add(HwSourceState(source_key="ome-t", name="t", captured_at=now - dt.timedelta(hours=1)))
    db.commit()
    db.close()
    yield
    db = SessionLocal()
    for m in EXTRA:
        db.query(m).delete()
    db.commit()
    db.close()


def test_rack_faces_carry_the_hardware_page_level(app_, admin, ome):  # noqa: F811
    rid = admin.post("/api/racks", json={"name": "R1", "uCount": 42, "powerKw": 8}).json()["id"]
    for u, (name, tag) in enumerate((("psu", "PSU0001"), ("dsk", "DSK0002"), ("fw", "FWB0003"), ("ok", "OKAY005"),
                                     ("dup", "PSU0001"), ("plain", "NOOME01")), 1):
        aid = _asset(name, tag)
        assert admin.put(f"/api/racks/placement/{aid}", json={"rackId": rid, "uStart": u * 2, "uHeight": 1, "powerW": 100}).status_code == 200
    gone = _asset("gone", "GONE004")
    admin.put(f"/api/racks/placement/{gone}", json={"rackId": rid, "uStart": 30, "uHeight": 1, "powerW": 100})
    db = SessionLocal()
    from app.models import DcAsset
    db.get(DcAsset, gone).removed = True
    db.commit()
    page = {i["serviceTag"]: i["level"] for i in hw_service.listing(db, dt.date.today())["items"]}
    db.close()
    rep = admin.get("/api/racks").json()
    r = rep["racks"][0]
    hw = {d["name"]: d.get("hw") for d in r["devices"]}
    assert {n: hw[n]["level"] for n in ("psu", "dsk", "fw")} == {"psu": page["PSU0001"], "dsk": page["DSK0002"], "fw": page["FWB0003"]}
    assert (hw["psu"]["level"], hw["dsk"]["level"], hw["fw"]["level"], hw["ok"]["level"]) == ("bad", "crit", "warn", "ok")
    assert hw["ok"]["sourceKey"] == "ome-t"                                  # an unconfigured source never counts
    assert hw["dup"] is None and hw["plain"] is None and "gone" not in hw    # second row of a serial / no OME / decommissioned
    assert hw["psu"]["alerts"] == 2 and hw["psu"]["reasons"] == ["Bộ nguồn PSU2 lỗi"] and hw["psu"]["deviceId"] == 1
    assert [(f["name"], f["level"]) for f in r["hw"]["faults"]] == [("dsk", "crit"), ("psu", "bad")]
    assert r["level"] == "ok"                                                # U / power level untouched
    assert rep["kpis"]["hwFaults"] == 2 and rep["hwWorst"] == "crit" and rep["hwAt"].endswith("Z")


def test_hw_summary_counts_bad_and_crit_only():
    devs = [{"uid": "a1", "name": "x", "uText": "U1", "hw": {"level": "warn", "reasons": []}},
            {"uid": "a2", "name": "y", "uText": "U2", "hw": None}]
    assert calc.hw_summary(devs) == calc.hw_summary([]) == {"faults": []}


def test_demo_rack_shows_a_faulty_server(app_, admin, clean):  # noqa: F811
    from test_hardware_g4c import HW_MODELS
    from app import sources
    from app.collectors import scheduler
    from app.config import get_settings
    from app.models import DataSource
    from app.racks import service
    db = SessionLocal()
    for m in HW_MODELS:
        db.query(m).delete()
    db.query(DataSource).filter(DataSource.kind == "ome").delete(synchronize_session=False)
    db.commit()
    assert admin.post("/api/admin/sources", json={"kind": "ome", "key": "ome-demo", "name": "OME demo", "host": "", "demo": True}).status_code == 200
    sources.invalidate_cache()
    scheduler.sync_hardware_sources(get_settings())
    service.seed_demo(db)
    db.commit()
    try:
        r1 = next(r for r in admin.get("/api/racks").json()["racks"] if r["name"] == "DEMO-R01")
        assert r1["hw"]["faults"]
    finally:
        for m in HW_MODELS:
            db.query(m).delete()
        db.query(DcRack).delete()
        db.query(DataSource).filter(DataSource.kind == "ome").delete(synchronize_session=False)
        db.commit()
        sources.invalidate_cache()
        db.close()
