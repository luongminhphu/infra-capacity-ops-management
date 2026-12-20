"""DX-2: Hồ sơ thiết bị 360° — what a Data Center device carries, from the CI registry only."""
import datetime as dt
from types import SimpleNamespace as NS

import pytest
from fastapi import HTTPException

from app import dc_profile, vm_ip
from app.cmdb.models import Ci, CiLink
from app.database import SessionLocal
from app.events.models import OpsEventOpen, OpsIncident
from app.hardware import service as hw
from app.models import DcAsset, User
from app.owners import service as owners_service
from app.owners.models import System, SystemMember
from app.scope import OwnerScope
from app.security import hash_password
from app.spend.models import OpexAsset, OpexItem, SpendCategory, SpendVendor
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)
from test_spend_opex import PW, _login, admin, app_  # noqa: F401  (fixtures)

T0 = dt.datetime(2026, 12, 1, 8, 0, 0)
TODAY = dt.date(2026, 12, 20)
VIEWER = User(username="v", spend_role="viewer")
NOBODY = User(username="n", spend_role="none")


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setattr(dc_profile, "get_settings", lambda: NS(netbackups=lambda: [NS(key="nbu")]))
    monkeypatch.setattr(vm_ip, "index", lambda _db: {("vct", "vm-a"): "10.0.0.1", ("vct", "vm-b"): "10.0.0.2"})
    owners_service._scope_cache.clear()


def _ci(db, type_, name, key=None, **attrs):
    import json
    c = Ci(type=type_, name=name, source_kind="vcenter", source_key=key or name, attrs=json.dumps(attrs), first_seen=T0, last_seen=T0)
    db.add(c)
    db.flush()
    return c


def _link(db, a, b, rel, conf="strong"):
    db.add(CiLink(from_ci=a.id, to_ci=b.id, relation=rel, source="t", confidence=conf, attrs="{}", first_seen=T0, last_seen=T0))


def _asset(db, key, serial, category="server", **kw):
    a = DcAsset(asset_key=key, category=category, device_id=key, serial=serial, serial_key=serial, **kw)
    db.add(a)
    db.flush()
    return a, _ci(db, "dc_asset", key)


def _world(db):
    """Server SN1: 1 host, 3 VMs (a: on, backup, SYS-A, b: on, c: off)."""
    a, dca = _asset(db, "tag:S1", "SN1")
    ps = _ci(db, "physical_server", "SN1")
    host = _ci(db, "hypervisor_host", "esx01", "vct:esx01", vcenterKey="vct", cluster="PRD")
    _link(db, dca, ps, "records")
    _link(db, host, ps, "runs_on")
    vms = {n: _ci(db, "vm", n, f"u-{n}", vcenterKey="vct", powerOn=on) for n, on in (("vm-a", True), ("vm-b", True), ("vm-c", False))}
    for v in vms.values():
        _link(db, v, host, "hosted_on")
    client = _ci(db, "backup_client", "VM-A.corp")
    _link(db, vms["vm-a"], client, "protected_by", "weak")
    sys_a = System(code="SYS-A", name="Hệ thống A", name_norm="he thong a", owner_email="a@corp.example", criticality=1, env="prod")
    db.add(sys_a)
    db.flush()
    db.add(SystemMember(ci_id=vms["vm-a"].id, system_id=sys_a.id, source="manual"))
    db.commit()
    return a, ps, host, vms, sys_a


def test_server_profile_matches_topology(db):  # noqa: F811
    a, ps, host, vms, sys_a = _world(db)
    p = dc_profile.profile(db, VIEWER, a.id, None, TODAY)
    assert [(t["type"], t["name"]) for t in p["targets"]] == [("physical_server", "SN1")] and p["via"] == "self" and p["reason"] is None
    assert p["counts"] == {"hypervisor_host": 1, "vm": 3, "backup_client": 1}
    assert p["kpi"] == {"vms": 3, "vmsOn": 2, "systems": 1, "noBackupOn": 1}
    top = hw.topology(db, ["SN1"])["SN1"]
    assert (len(p["hosts"]), p["vmTotal"]) == (len(top["hosts"]), len(top["vms"])) == (1, 3)
    assert p["hosts"][0]["cluster"] == "PRD" and p["hosts"][0]["weak"] is False
    rows = {v["name"]: v for v in p["vmRows"]}
    assert [v["name"] for v in p["vmRows"]] == ["vm-a", "vm-b", "vm-c"]                       # on first, then by name
    assert (rows["vm-a"]["ip"], rows["vm-a"]["backup"], rows["vm-a"]["host"], rows["vm-a"]["system"]["code"]) == \
        ("10.0.0.1", True, "esx01", "SYS-A")
    assert (rows["vm-b"]["backup"], rows["vm-b"]["system"], rows["vm-c"]["ip"]) == (False, None, None)
    assert p["systems"] == [{"id": sys_a.id, "code": "SYS-A", "name": "Hệ thống A", "criticality": 1, "ownerEmail": "a@corp.example", "vms": 1}]
    assert p["hardware"] is None and p["hiddenVms"] == 0 and p["ownerScope"] == ""


def test_no_netbackup_means_backup_unknown(db, monkeypatch):  # noqa: F811
    a, *_ = _world(db)
    monkeypatch.setattr(dc_profile, "get_settings", lambda: NS(netbackups=lambda: []))
    p = dc_profile.profile(db, VIEWER, a.id, None, TODAY)
    assert p["kpi"]["noBackupOn"] is None and p["backupTracked"] is False
    assert {v["backup"] for v in p["vmRows"]} == {None}


def test_open_events_and_incident_rooted_at_host(db):  # noqa: F811
    a, ps, host, vms, _ = _world(db)
    db.add(OpsEventOpen(source="health", event_key="k1", ci_id=host.id, level="bad", title="PSU lỗi", opened_at=T0, last_seen=T0))
    db.add(OpsIncident(ci_id=None, root_ci_id=host.id, group_key="g", source="health", title="Sự cố host", status="open", peak_level="crit",
                       opened_at=T0))
    db.add(OpsEventOpen(source="health", event_key="other", ci_id=999999, level="crit", title="không liên quan", opened_at=T0, last_seen=T0))
    db.commit()
    e = dc_profile.profile(db, VIEWER, a.id, None, TODAY)["events"]
    assert (e["eventTotal"], e["incidentTotal"]) == (1, 1)
    assert (e["events"][0]["title"], e["events"][0]["ciName"], e["events"][0]["sourceLabel"]) == ("PSU lỗi", "esx01", "Cảm biến host")
    assert e["incidents"][0]["title"] == "Sự cố host"


def test_opex_per_year_share_and_roles(db):  # noqa: F811
    a, *_ = _world(db)
    cat = SpendCategory(code="DXP-HW", name="Bảo hành", grp="hw_warranty")
    ven = SpendVendor(name="Dell DXP", name_norm="dell dxp")
    db.add_all([cat, ven])
    db.flush()

    def item(code, start, end, gross, status, serials):
        o = OpexItem(code=code, fiscal_year=2026, category_id=cat.id, title=code, vendor_id=ven.id, start_date=start, end_date=end,
                     billing_cycle="yearly", amount_net=1, amount_gross=gross, owner_name="A", status=status, created_by="t")
        db.add(o)
        db.flush()
        db.add_all([OpexAsset(opex_id=o.id, serial=s) for s in serials])
    item("OPX-1", dt.date(2026, 1, 1), dt.date(2028, 12, 31), 1_096_000, "active", ["SN1", "sn-2"])     # 1096 days, 2 devices
    item("OPX-2", dt.date(2026, 1, 1), dt.date(2026, 12, 31), 365_000, "planned", ["SN1"])
    item("OPX-3", dt.date(2024, 1, 1), dt.date(2026, 12, 31), 2_192_000, "renewed", ["SN1"])          # renewed, old term still runs
    item("OPX-4", dt.date(2026, 12, 1), dt.date(2026, 12, 30), 300_000, "active", ["SN1"])             # 30 days: not scaled up
    db.commit()
    m = dc_profile.profile(db, VIEWER, a.id, None, TODAY)["money"]
    by = {x["code"]: x for x in m["items"]}
    assert (by["OPX-1"]["perYear"], by["OPX-1"]["devices"], by["OPX-1"]["share"], by["OPX-1"]["counted"]) == (365_000, 2, 182_500, True)
    assert (by["OPX-2"]["perYear"], by["OPX-2"]["share"], by["OPX-2"]["counted"]) == (365_000, 365_000, False)
    assert (by["OPX-3"]["perYear"], by["OPX-3"]["counted"]) == (730_000, True)                 # 2,192,000 × 365 / 1096
    assert (by["OPX-4"]["perYear"], by["OPX-4"]["counted"]) == (300_000, True)
    assert m["totals"] == {"hw_warranty": 1_212_500, "license": 0, "other": 0} and m["total"] == 1_212_500
    p = dc_profile.profile(db, NOBODY, a.id, None, TODAY)
    assert p["money"] is None and p["opexCount"] == 4


def test_owner_filter_keeps_only_scoped_vms(db):  # noqa: F811
    a, _ps, _h, _v, sys_a = _world(db)
    p = dc_profile.profile(db, VIEWER, a.id, OwnerScope.from_query(systems=str(sys_a.id)), TODAY)
    assert [v["name"] for v in p["vmRows"]] == ["vm-a"] and p["hiddenVms"] == 2
    assert p["kpi"] == {"vms": 1, "vmsOn": 1, "systems": 1, "noBackupOn": 0}
    assert p["counts"] == {"hypervisor_host": 1, "vm": 1, "backup_client": 1} and p["ownerScope"].startswith("Đang lọc theo owner")


def test_storage_array_reaches_every_vm_behind_300_volumes(db):  # noqa: F811
    a, dca = _asset(db, "tag:ST1", "ARR1", category="storage")
    arr = _ci(db, "storage_array", "FA-01")
    _link(db, dca, arr, "records")
    vols = [_ci(db, "storage_volume", f"vol{i}", f"vol{i}") for i in range(305)]
    for v in vols:
        _link(db, v, arr, "on")
    ds = _ci(db, "datastore", "DS1", vcenterKey="vct")
    _link(db, ds, vols[-1], "backed_by")
    for n in ("vm-a", "vm-b", "vm-c"):
        _link(db, _ci(db, "vm", n, f"u-{n}", vcenterKey="vct", powerOn=n != "vm-c"), ds, "stored_on")
    db.commit()
    p = dc_profile.profile(db, VIEWER, a.id, None, TODAY)
    assert p["counts"] == {"storage_volume": 305, "datastore": 1, "vm": 3} and p["vmTotal"] == 3 and p["truncated"] is False
    assert [v["ip"] for v in p["vmRows"]][:2] == ["10.0.0.1", "10.0.0.2"]


def test_component_follows_parent_and_reasons(db):  # noqa: F811
    parent, _ps, *_ = _world(db)
    kid, _ = _asset(db, "tag:K1", "KID1", parent_id=parent.id)
    p = dc_profile.profile(db, VIEWER, kid.id, None, TODAY)
    assert p["via"] == "parent" and p["kpi"]["vms"] == 3 and p["targets"][0]["name"] == "SN1"
    gone, _ = _asset(db, "tag:G1", "GONE", removed=True)
    nogrp, _ = _asset(db, "tag:N1", "NET1", category="network")
    fresh = DcAsset(asset_key="tag:F1", category="server", device_id="f", serial="F1", serial_key="F1")
    lone, _ = _asset(db, "tag:L1", "LONE")
    db.add(fresh)
    db.commit()
    reasons = {x.id: dc_profile.profile(db, VIEWER, x.id, None, TODAY) for x in (gone, nogrp, fresh, lone)}
    assert "thanh lý" in reasons[gone.id]["reason"] and reasons[gone.id]["vmTotal"] == 0
    assert "không ghép" in reasons[nogrp.id]["reason"]
    assert "chưa có trong sổ CI" in reasons[fresh.id]["reason"]
    assert "Chưa ghép" in reasons[lone.id]["reason"]
    with pytest.raises(HTTPException) as e:
        dc_profile.profile(db, VIEWER, 987654, None, TODAY)
    assert e.value.status_code == 404


def test_route_access(app_, admin):  # noqa: F811
    s = SessionLocal()
    s.add(User(username="own-dx2", password_hash=hash_password(PW), email="own-dx2", access_scope="owner"))
    s.commit()
    s.close()
    try:
        assert admin.get("/api/assets/dc/987654/profile").status_code == 404
        assert _login(app_, "own-dx2").get("/api/assets/dc/1/profile").status_code == 403
        viewer = _login(app_, "viewer1")
        s = SessionLocal()
        a = DcAsset(asset_key="tag:RT", category="network", device_id="sw", serial="RT1", serial_key="RT1")
        s.add(a)
        s.commit()
        aid = a.id
        s.close()
        r = viewer.get(f"/api/assets/dc/{aid}/profile")
        assert r.status_code == 200 and r.json()["vmTotal"] == 0 and r.json()["reason"]
    finally:
        s = SessionLocal()
        s.query(DcAsset).filter(DcAsset.asset_key == "tag:RT").delete()
        s.query(User).filter(User.username == "own-dx2").delete()
        s.commit()
        s.close()
