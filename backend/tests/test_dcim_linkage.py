"""DX-5: Liên thông dữ liệu thiết bị DC — links of each ledger device with the other sources, numbers from the DB only."""
import datetime as dt
import io
import json
from types import SimpleNamespace as NS

import pytest
from openpyxl import load_workbook

from app import dc_assets, dcim_linkage, source_status
from app.cmdb.models import Ci, CiLink
from app.correlation.models import SerialAlias, SerialIndex, XcheckFinding
from app.database import SessionLocal
from app.hardware.models import HwWarranty
from app.ipam.models import IpamHost
from app.models import AppSetting, DcAsset, User
from app.owners.models import System, SystemMember
from app.racks import overlay
from app.racks.models import DcRack
from app.security import hash_password
from app.shared.identity import norm_serial
from app.spend.models import OpexAsset, OpexItem, SpendCategory, SpendVendor
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)
from test_spend_opex import PW, _login, admin, app_  # noqa: F401  (fixtures)

T0 = dt.datetime(2026, 12, 1, 8, 0, 0)
TODAY = dt.date(2026, 12, 20)
ENV = {"hardware": True}
SOURCES = [{"family": f, "familyLabel": f, "state": "ok"} for f in ("virtualization", "hardware", "storage")]


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    ENV["hardware"] = True
    monkeypatch.setattr(dcim_linkage, "get_settings", lambda: NS(hardware=lambda: [NS(key="ome")] if ENV["hardware"] else [],
                                                                 asset_age_limit_months=60, asset_age_warn_months=48))
    monkeypatch.setattr(source_status, "status_all", lambda *_a, **_k: SOURCES)


def _ci(db, type_, name, status="active"):
    c = Ci(type=type_, name=name, source_kind="vcenter", source_key=name, attrs="{}", status=status, first_seen=T0, last_seen=T0)
    db.add(c)
    db.flush()
    return c


def _link(db, a, b, rel):
    db.add(CiLink(from_ci=a.id, to_ci=b.id, relation=rel, source="t", confidence="strong", attrs="{}", first_seen=T0, last_seen=T0))


def _asset(db, key, serial, category="server", brand=None, rack=None, qty=1, records=None, **kw):
    a = DcAsset(asset_key=key, category=category, device_id=key, serial=serial, serial_key=norm_serial(serial) or None, brand=brand, qty=qty,
                rack_id=rack.id if rack else None, **kw)
    db.add(a)
    db.flush()
    dc = _ci(db, "dc_asset", key)
    if records is not None:
        _link(db, dc, records, "records")
    return a


def _si(db, serial, ref_type, family, ci=None, label=None, model=None, ref_id=None):
    db.add(SerialIndex(serial_key=serial, scope="device", family=family, ref_type=ref_type, ref_id=ref_id or f"{ref_type}-{serial}", ci_id=ci.id if ci else None,
                       label=label, model=model, attrs="{}", first_seen=T0, last_seen=T0))


def _finding(db, rule, subject, state="open", title="t", code=None):
    db.add(XcheckFinding(code=code or f"{rule}-{subject}"[:16], rule=rule, subject_kind="serial", subject=subject, level="warn", title=title, state=state,
                         first_seen=T0, last_seen=T0))


def _warranty(db, tag, end=dt.date(2027, 12, 31)):
    db.add(HwWarranty(source_key="ome", service_tag=tag, end_date=end))


def _system_vm(db, host, name="vm-1"):
    vm = _ci(db, "vm", name)
    _link(db, vm, host, "hosted_on")
    s = System(code="SYS-1", name="Lõi", name_norm="loi", owner_email="a@corp.example", criticality=1, env="prod")
    db.add(s)
    db.flush()
    db.add(SystemMember(ci_id=vm.id, system_id=s.id, source="manual"))
    return vm


def _world(db):
    """5 rows: DELL1 (all links), HPE1 (OME n/a, complete), ARR (array + controller child, no rack, no warranty),
    NOSN (qty 1, no serial), LOT (qty 3, no serial, no rack). Plus a decommissioned device and an inner component that never count."""
    rack = DcRack(name="R1", u_count=42)
    db.add(rack)
    db.flush()
    ps, host, arr_ci = _ci(db, "physical_server", "DELL1"), _ci(db, "hypervisor_host", "esx-dell"), _ci(db, "storage_array", "ARR-CI")
    _link(db, host, ps, "runs_on")
    _system_vm(db, host)
    _asset(db, "dell1", "DELL1", brand="Dell Inc.", rack=rack, records=ps)
    _asset(db, "hpe1", "HPE1", brand="HPE", rack=rack)
    arr = _asset(db, "arr", "ARR-PARENT", category="storage", brand="Pure")
    _asset(db, "ctrl", "CTRL1", category="storage", parent_id=arr.id, slot="ct0")
    _asset(db, "nosn", None, brand="Dell")
    _asset(db, "lot", None, category="network", qty=3)
    _asset(db, "gone", "GONE1", removed=True, rack=rack)
    _si(db, "DELL1", "host", "virtualization", ps)
    _si(db, "DELL1", "ome_device", "hardware", ps)
    _si(db, "HPE1", "host", "virtualization")
    _si(db, "CTRL1", "storage_controller", "storage", arr_ci)
    _warranty(db, "DELL1")
    _warranty(db, "HPE1")
    db.commit()


def _by_name(d):
    return {r["name"]: r for r in d["rows"]}


def test_world_numbers(db):  # noqa: F811
    _world(db)
    d = dcim_linkage.build(db, TODAY, False)
    assert (d["total"], d["complete"]) == (5, 2)
    assert d["columns"] == ["rack", "running", "ome", "warranty", "owner"]          # no IPAM serial column: hidden
    assert any("IPAM" in n for n in d["notes"])
    cov = {c["key"]: (c["applicable"], c["yes"]) for c in d["coverage"]}
    assert cov == {"rack": (5, 2), "running": (4, 3), "ome": (2, 1), "warranty": (4, 2), "owner": (1, 1)}
    assert [(t["key"], t["missing"]) for t in d["topMissing"]] == [("rack", 3), ("warranty", 2)]
    rows = _by_name(d)
    assert set(rows) == {"arr", "nosn", "lot"}                                       # decommissioned + component never count
    arr, nosn, lot = rows["arr"], rows["nosn"], rows["lot"]
    assert arr["links"]["running"] == "yes" and arr["suggestions"] == ["Đặt vào tủ", "Không còn bảo hành"]       # controller serial of the child
    assert nosn["missingSerial"] and nosn["suggestions"][0] == "Bổ sung serial" and nosn["links"]["running"] == "no"
    assert nosn["links"]["ome"] == "no" and nosn["suggestions"][-2:] == ["Chưa thấy trong OME", "Không còn bảo hành"]   # Dell server, one unit, no serial
    assert not lot["missingSerial"] and lot["links"]["warranty"] == "na" and lot["links"]["rack"] == "no"


def test_hpe_has_no_ome_and_no_ome_source(db):  # noqa: F811
    _world(db)
    d = dcim_linkage.build(db, TODAY, False)
    assert next(c for c in d["coverage"] if c["key"] == "ome")["applicable"] == 2            # DELL1 + NOSN (a Dell without serial); HPE1 is not Dell
    ENV["hardware"] = False
    d = dcim_linkage.build(db, TODAY, False)
    assert next(c for c in d["coverage"] if c["key"] == "ome") == {"key": "ome", "label": "Dell OME", "applicable": 0, "yes": 0, "pct": None}


def test_alias_serial_gives_ome_and_owner(db):  # noqa: F811
    ps, host = _ci(db, "physical_server", "NEW1"), _ci(db, "hypervisor_host", "esx-new")
    _link(db, host, ps, "runs_on")
    _system_vm(db, host)
    _asset(db, "dell-a", "OLDSN1", brand="Dell")                       # no records link: only the alias reaches the sources
    db.add(SerialAlias(alias_key="OLDSN1", canonical_key="NEWSN1", reason="typo"))
    _si(db, "NEWSN1", "ome_device", "hardware", ps)
    _si(db, "NEWSN1", "host", "virtualization", ps)
    db.commit()
    row = dcim_linkage.build(db, TODAY, False)["rows"][0]
    assert row["links"]["ome"] == "yes" and row["links"]["running"] == "yes"
    assert row["links"]["owner"] == "yes" and row["owner"]["vms"] == 1 and row["owner"]["vmsWithSystem"] == 1 and row["owner"]["systems"] == ["SYS-1"]


def test_changed_serial_uses_the_new_key_only(db):  # noqa: F811
    _asset(db, "moved", "NEWK1", brand="Dell")
    _si(db, "OLDK1", "dc_asset", "asset")                              # stale ledger row of the old serial
    _si(db, "NEWK1", "host", "virtualization")
    _asset(db, "kept", "OLDK2", brand="Dell")
    _asset(db, "kept2", "NEWK2", brand="Dell")
    _si(db, "OLDK2", "host", "virtualization")                         # the source still reports the old serial
    db.commit()
    rows = {r["name"]: r for r in dcim_linkage.build(db, TODAY, False)["rows"]}
    assert rows["moved"]["links"]["running"] == "yes"
    assert rows["kept2"]["links"]["running"] == "no"
    assert rows["kept"]["links"]["running"] == "yes"


def test_warranty_yes_equals_listing_hw_active(db):  # noqa: F811
    cat = SpendCategory(code="DX5-HW", name="Bảo hành", grp="hw_warranty")
    ven = SpendVendor(name="Dell DX5", name_norm="dell dx5")
    db.add_all([cat, ven])
    db.flush()

    def opex(code, start, end, status, serial):
        o = OpexItem(code=code, fiscal_year=2026, category_id=cat.id, title=code, vendor_id=ven.id, start_date=start, end_date=end,
                     billing_cycle="yearly", amount_net=1, amount_gross=1, owner_name="A", status=status, created_by="t")
        db.add(o)
        db.flush()
        db.add(OpexAsset(opex_id=o.id, serial=serial))
    for n in ("A1", "B1", "C1", "D1"):
        _asset(db, n.lower(), n)
    _asset(db, "kept", "K1", decision="nocover", decision_until=dt.date(2027, 6, 1))
    opex("OPX-A", dt.date(2026, 1, 1), dt.date(2027, 12, 31), "active", "A1")
    opex("OPX-B", dt.date(2025, 1, 1), dt.date(2025, 12, 31), "active", "B1")           # expired
    opex("OPX-C", dt.date(2026, 6, 1), dt.date(2026, 11, 1), "stopped", "C1")           # stopped
    db.commit()
    d = dcim_linkage.build(db, TODAY, False)
    hw_active = dc_assets.listing(db, TODAY, 60, 48, False)["summary"]["hwActive"]
    warranty = next(c for c in d["coverage"] if c["key"] == "warranty")
    assert hw_active == warranty["yes"] == 1
    assert warranty["applicable"] == 4                                                   # the kept-without-warranty device is not applicable
    assert _by_name(d)["kept"]["links"]["warranty"] == "na"


def test_opex_only_for_spend_viewers_and_never_in_complete(db):  # noqa: F811
    _world(db)
    cat, ven = SpendCategory(code="DX5-HW2", name="Bảo hành", grp="hw_warranty"), SpendVendor(name="Pure DX5", name_norm="pure dx5")
    db.add_all([cat, ven])
    db.flush()
    o = OpexItem(code="OPX-ARR", fiscal_year=2026, category_id=cat.id, vendor_id=ven.id, title="t", start_date=dt.date(2026, 1, 1), end_date=dt.date(2027, 12, 31),
                 billing_cycle="yearly", amount_net=1, amount_gross=1, owner_name="A", status="active", created_by="t")
    db.add(o)
    db.flush()
    db.add(OpexAsset(opex_id=o.id, serial="ARR-PARENT"))
    db.commit()
    plain, rich = dcim_linkage.build(db, TODAY, False), dcim_linkage.build(db, TODAY, True)
    assert "opex" not in json.dumps(plain).lower()
    assert (plain["total"], plain["complete"], plain["topMissing"]) == (rich["total"], rich["complete"], rich["topMissing"])
    assert rich["columns"][-1] == "opex" and _by_name(rich)["arr"]["opexCode"] == "OPX-ARR" and _by_name(rich)["arr"]["links"]["opex"] == "yes"
    assert _by_name(rich)["nosn"]["links"]["opex"] == "no"
    extra = [r for r in rich["rows"] if r["name"] not in {x["name"] for x in plain["rows"]}]
    assert {x["name"] for x in plain["rows"]} <= {r["name"] for r in rich["rows"]}      # Chi phí viewers also see rows missing only Opex
    assert extra and all(r["links"]["opex"] == "no" and not any(v == "no" for k, v in r["links"].items() if k != "opex") for r in extra)


def test_ipam_column_needs_a_serial_column(db):  # noqa: F811
    _world(db)
    _si(db, "DELL1", "ipam_host", "ipam")
    db.add(IpamHost(source_key="ip", ip="10.0.0.1", serial="DELL1"))
    db.commit()
    d = dcim_linkage.build(db, TODAY, False)
    assert "ipam" in d["columns"] and not any("IPAM" in n for n in d["notes"])
    rows = _by_name(d)
    assert next(c for c in d["coverage"] if c["key"] == "ipam")["yes"] == 1
    assert "hpe1" in rows and rows["hpe1"]["links"]["ipam"] == "no" and rows["lot"]["links"]["ipam"] == "na"
    assert (d["total"], d["complete"]) == (5, 1)


def test_findings_suggestions_s02_ignored_and_s01(db):  # noqa: F811
    _world(db)
    _finding(db, "S04", "CTRL1", title="Lệch model", code="S04-AAA")
    _finding(db, "S03", "CTRL1", title="Đã thanh lý", code="S03-AAA")
    _finding(db, "S02", "HPE1", state="ignored")
    _finding(db, "S01", "DELL1", code="S01-DELL")                         # already in the ledger
    _finding(db, "S01", "NEWX1", code="S01-X1")
    _finding(db, "S01", "CTLX1", code="S01-CTL")
    _si(db, "NEWX1", "host", "virtualization", label="esx-x", model="PowerEdge R650")
    _si(db, "CTLX1", "storage_controller", "storage", label="ct1", model="FA-C")
    db.commit()
    d = dcim_linkage.build(db, TODAY, False)
    assert _by_name(d)["arr"]["suggestions"] == ["S03-AAA: Đã thanh lý", "S04-AAA: Lệch model", "Đặt vào tủ", "Không còn bảo hành"]
    assert [(u["serial"], u["name"], u["model"], u["hint"]) for u in d["unregistered"]] == [
        ("CTLX1", "ct1", "FA-C", "Thêm làm thành phần của mảng"), ("NEWX1", "esx-x", "PowerEdge R650", "Thêm vào danh mục thiết bị")]
    assert d["s01Enabled"]
    db.add(AppSetting(key="xcheck.rule.S01", value=json.dumps({"on": False})))
    db.commit()
    d = dcim_linkage.build(db, TODAY, False)
    assert d["s01Enabled"] is False and d["unregistered"] == [] and any("S01" in n for n in d["notes"])
    # a lone server whose "not running" finding was ignored is not asked to be seen
    _asset(db, "idle", "IDLE1")
    _finding(db, "S02", "IDLE1", state="ignored")
    db.commit()
    assert _by_name(dcim_linkage.build(db, TODAY, False))["idle"]["links"]["running"] == "na"


def test_running_needs_a_declared_source_of_that_kind(db, monkeypatch):  # noqa: F811
    _world(db)
    monkeypatch.setattr(source_status, "status_all", lambda *_a, **_k: SOURCES[:2])      # no storage source declared
    d = dcim_linkage.build(db, TODAY, False)
    storage = [r for r in dcim_linkage._rows(db, {}) if r["a"].category == "storage"]
    assert storage and all(_by_name(d).get(r["a"].device_id, {"links": {"running": "na"}})["links"]["running"] == "na" for r in storage)


def test_truncation_and_source_errors(db, monkeypatch):  # noqa: F811
    _world(db)
    monkeypatch.setattr(overlay, "MAX_NODES", 0)
    monkeypatch.setattr(source_status, "status_all", lambda *_a, **_k: [{"family": "hardware", "state": "error", "familyLabel": "Dell OME"}, {"family": "virtualization", "state": "ok", "familyLabel": "Ảo hoá"}])
    d = dcim_linkage.build(db, TODAY, False)
    assert d["truncated"] and next(c for c in d["coverage"] if c["key"] == "owner")["applicable"] == 0
    assert d["rows"][0]["owner"]["state"] == "unknown" and d["sourceErrors"] == ["Dell OME"]
    assert any("Dell OME" in n for n in d["notes"])


def test_api_permissions_and_excel(app_, admin):  # noqa: F811
    s = SessionLocal()
    s.add(User(username="own1", password_hash=hash_password(PW), email="own1", access_scope="owner"))
    s.commit()
    s.close()
    try:
        own = _login(app_, "own1")
        assert own.get("/api/assets/dc/linkage").status_code == 403 and own.get("/api/assets/dc/linkage.xlsx").status_code == 403
        r = _login(app_, "nobody1").get("/api/assets/dc/linkage")
        assert r.status_code == 200 and "coverage" in r.json() and "opex" not in r.json()["columns"]
        x = admin.get("/api/assets/dc/linkage.xlsx")
        assert x.status_code == 200
        assert load_workbook(io.BytesIO(x.content)).sheetnames == ["Độ phủ", "Thiếu liên kết", "Chưa có trong danh mục"]
    finally:
        s = SessionLocal()
        s.query(User).filter_by(username="own1").delete()
        s.commit()
        s.close()
