"""VL-1: Ctrl + K ranks VMs (exact IP / name / hostname first), finds secondary NIC IPs and carries preview data;
vm_card adds ips, infra (server / datastore / volume) and agents."""
import json

import pytest

from test_spend_opex import _login, app_  # noqa: F401  (fixtures)

VMS = [
    {"vm": "vm-a", "cluster": "PRD", "host": "esx01", "vcpu": 4, "ramGB": 8, "isPoweredOn": True, "ipAddress": "10.1.2.3",
     "vcenterKey": "vcz", "instanceUuid": "uuid-a", "guestFullName": "Ubuntu", "datastore": "zq-ds01"},
    {"vm": "vm-b", "cluster": "PRD", "host": "esx01", "isPoweredOn": True, "ipAddress": "10.1.2.30", "vcenterKey": "vcz", "instanceUuid": "uuid-b"},
    {"vm": "vm-c", "cluster": "PRD", "host": "esx01", "isPoweredOn": True, "ipAddress": "192.168.0.5", "vcenterKey": "vcz", "instanceUuid": "uuid-c",
     "datastore": "zq-ds09"},
    {"vm": "vm-d", "cluster": "PRD", "host": "esx01", "isPoweredOn": True, "ipAddress": "10.9.9.9", "vcenterKey": "vcz", "instanceUuid": "uuid-d"},
    {"vm": "vm-e", "cluster": "PRD", "host": "esx01", "isPoweredOn": True, "ipAddress": "10.9.9.10", "vcenterKey": "vcz", "instanceUuid": "uuid-e"},
    {"vm": "vm-f", "cluster": "PRD", "host": "esx01", "isPoweredOn": True, "ipAddress": "10.7.7.7", "vcenterKey": "vcz", "instanceUuid": "uuid-f",
     "guestHostname": "app01.corp.local"},
    {"vm": "vm-g", "cluster": "PRD", "host": "esx01", "isPoweredOn": True, "ipAddress": "172.17.0.5", "vcenterKey": "vcz", "instanceUuid": "uuid-g"},
]
HOSTS = [{"host": "esx01", "cluster": "PRD", "vcenterKey": "vcz", "serial": "SNZQ001", "model": "R750"}]
NICS = {"uuid-c": ["172.16.5.9", "172.17.0.1"], "uuid-e": ["10.9.9.9"]}


@pytest.fixture(autouse=True)
def _data(app_, monkeypatch):
    from app import data_access
    from app.correlation.models import NetIface
    from app.database import SessionLocal
    from app.services import entities
    entities._cache.clear()
    monkeypatch.setattr(data_access, "get_latest_combined", lambda db, keys=None, include_import=True: (HOSTS, VMS, []))
    with SessionLocal() as db:
        db.add_all([NetIface(source_kind="vcenter", source_key="vcz", owner_kind="vm", owner_ref=u, role="guest", ip=ip)
                    for u, ips in NICS.items() for ip in ips])
        db.commit()
    yield
    with SessionLocal() as db:
        db.query(NetIface).filter(NetIface.source_key == "vcz").delete()
        db.commit()
    entities._cache.clear()


def _vm_hits(c, q):
    items = c.get(f"/api/search?q={q}").json()["items"]
    return items, [i for i in items if i["type"] == "vm"]


def test_exact_primary_ip_beats_prefix(app_):
    _, vms = _vm_hits(_login(app_, "viewer1"), "10.1.2.3")
    assert [(i["label"], i["matched"]) for i in vms] == [("vm-a", "ip"), ("vm-b", "ip")]
    assert vms[0]["sub"] == "VM · PRD · 10.1.2.3"


def test_secondary_ip_found_and_noise_dropped(app_):
    _, vms = _vm_hits(_login(app_, "viewer1"), "172.16.5.9")
    assert [(i["label"], i["matched"], i["matchedValue"]) for i in vms] == [("vm-c", "ip2", "172.16.5.9")]
    assert vms[0]["vm"]["ips"] == ["192.168.0.5", "172.16.5.9"] and vms[0]["vm"]["ipMore"] == 0   # 172.17.0.1 = docker noise


def test_primary_ip_above_clone_with_same_secondary(app_):
    _, vms = _vm_hits(_login(app_, "viewer1"), "10.9.9.9")
    assert [(i["label"], i["matched"]) for i in vms] == [("vm-d", "ip"), ("vm-e", "ip2")]


def test_hostname_match_and_preview(app_):
    _, vms = _vm_hits(_login(app_, "viewer1"), "app01")
    assert [(i["label"], i["matched"]) for i in vms] == [("vm-f", "hostname")]
    assert vms[0]["vm"]["guestHostname"] == "app01.corp.local" and vms[0]["vm"]["host"] == "esx01"
    _, a = _vm_hits(_login(app_, "viewer1"), "vm-a")
    assert a[0]["vm"]["os"] == "Ubuntu" and a[0]["vm"]["vcpu"] == 4


def test_full_ip_nobody_holds_puts_tra_ip_first(app_):
    items, vms = _vm_hits(_login(app_, "viewer1"), "10.200.0.1")
    assert vms == [] and items[0]["type"] == "ip"


def test_full_ip_with_prefix_match_only_puts_tra_ip_first(app_):
    items, vms = _vm_hits(_login(app_, "viewer1"), "10.9.9.1")     # vm-e 10.9.9.10 only starts with it
    assert items[0]["type"] == "ip" and [i["label"] for i in vms] == ["vm-e"]


def test_noise_primary_ip_not_searchable(app_):
    _, vms = _vm_hits(_login(app_, "viewer1"), "172.17.0.5")
    assert vms == []


def test_powered_on_first_and_cut_after_ranking(app_, monkeypatch):
    from app import data_access
    from app.services import entities
    many = [{"vm": f"web{i:02d}", "cluster": "PRD", "isPoweredOn": True, "vcenterKey": "vcz"} for i in range(10)]
    many += [{"vm": "web", "cluster": "PRD", "isPoweredOn": False, "vcenterKey": "vcz"},      # exact name, last in the snapshot
             {"vm": "aweb", "cluster": "PRD", "isPoweredOn": True, "vcenterKey": "vcz"}]     # contains only
    monkeypatch.setattr(data_access, "get_latest_combined", lambda db, keys=None, include_import=True: (HOSTS, many, []))
    entities._cache.clear()
    _, vms = _vm_hits(_login(app_, "viewer1"), "web")
    labels = [i["label"] for i in vms]
    assert labels[0] == "web" and len(labels) == 8 and "aweb" not in labels
    _, vms = _vm_hits(_login(app_, "viewer1"), "web0")
    assert [i["label"] for i in vms][:2] == ["web00", "web01"]


def test_partial_ip_stays_vm_only(app_):
    items, vms = _vm_hits(_login(app_, "viewer1"), "10.1.2")
    assert [i["type"] for i in items] == ["vm", "vm"] and len(vms) == 2


def test_vm_card_without_ci(app_):
    d = _login(app_, "viewer1").get("/api/entities/vm?name=vm-c&vcenter=vcz").json()
    assert d["ips"] == ["192.168.0.5", "172.16.5.9"]
    # no CI yet: the snapshot's datastore name still shows
    assert d["infra"] == {"server": None, "datastore": {"name": "zq-ds09", "others": [], "storage": None}} and d["agents"] is None


def test_vm_card_infra_chain(app_, monkeypatch):
    from app.cmdb.models import Ci, CiLink
    from app.database import SessionLocal
    from app.std_agents import compliance
    # no agent source configured (other tests may leave one in the shared DB) → no agent block
    monkeypatch.setattr(compliance, "agent_sources", lambda db, now, statuses=None: {a["code"]: {"configured": False, "ok": True} for a in compliance.AGENTS})
    with SessionLocal() as db:
        vm = Ci(type="vm", name="vm-a", source_kind="vcenter", source_key="vcz:uuid-a", status="active", attrs=json.dumps({"vcenterKey": "vcz"}))
        ds = Ci(type="datastore", name="zq-ds01", source_kind="vcenter", source_key="vcz:ds01", status="active", attrs=json.dumps({"vcenterKey": "vcz"}))
        vol = Ci(type="storage_volume", name="zq-vol1", source_kind="storage", source_key="zqvol1", status="active")
        arr = Ci(type="storage_array", name="zq-arr", source_kind="storage", source_key="zqarr", status="active", attrs=json.dumps({"vendor": "Pure"}))
        ds2 = Ci(type="datastore", name="zq-aa-iso", source_kind="vcenter", source_key="vcz:ds02", status="active")
        srv = Ci(type="physical_server", name="SNZQ001", source_kind="hardware", source_key="SNZQ001", status="active", attrs=json.dumps({"model": "R750"}))
        db.add_all([vm, ds, ds2, vol, arr, srv])
        db.flush()
        db.add_all([CiLink(from_ci=vm.id, to_ci=ds.id, relation="stored_on", confidence="strong", source="test"),
                    CiLink(from_ci=vm.id, to_ci=ds2.id, relation="stored_on", confidence="strong", source="test"),
                    CiLink(from_ci=ds.id, to_ci=vol.id, relation="backed_by", confidence="strong", source="test"),
                    CiLink(from_ci=vol.id, to_ci=arr.id, relation="on", confidence="strong", source="test")])
        db.commit()
        ids = [x.id for x in (vm, ds, ds2, vol, arr, srv)]
    try:
        d = _login(app_, "viewer1").get("/api/entities/vm?name=vm-a&vcenter=vcz").json()
        assert d["infra"]["server"]["serial"] == "SNZQ001" and d["infra"]["server"]["model"] == "R750"
        ds_ = d["infra"]["datastore"]
        assert (ds_["name"], ds_["others"]) == ("zq-ds01", ["zq-aa-iso"])        # the snapshot's datastore, not the first by name
        assert ds_["storage"]["volume"] == "zq-vol1" and ds_["storage"]["array"] == "zq-arr" and ds_["storage"]["vendor"] == "Pure"
        assert d["agents"] is None
    finally:
        with SessionLocal() as db:
            db.query(Ci).filter(Ci.id.in_(ids)).delete(synchronize_session=False)
            db.commit()


def test_vm_card_agent_cells(app_, monkeypatch):
    import datetime as dt
    from app.cmdb.models import Ci
    from app.database import SessionLocal
    from app.std_agents import compliance
    srcs = {a["code"]: {"configured": a["code"] == "sophos", "ok": True} for a in compliance.AGENTS}
    monkeypatch.setattr(compliance, "agent_sources", lambda db, now, statuses=None: srcs)
    old = dt.datetime(2020, 1, 1)
    with SessionLocal() as db:
        on = Ci(type="vm", name="vm-a", source_kind="vcenter", source_key="vcz:uuid-a", status="active", first_seen=old,
                attrs=json.dumps({"vcenterKey": "vcz", "powerOn": True}))
        off = Ci(type="vm", name="vm-b", source_kind="vcenter", source_key="vcz:uuid-b", status="active", first_seen=old,
                 attrs=json.dumps({"vcenterKey": "vcz", "powerOn": False}))
        db.add_all([on, off])
        db.commit()
        ids = [on.id, off.id]
    try:
        c = _login(app_, "viewer1")
        a = c.get("/api/entities/vm?name=vm-a&vcenter=vcz").json()["agents"]
        assert [x["code"] for x in a["cols"]] == ["sophos"] and a["cells"]["sophos"]["state"] == "missing"
        b = c.get("/api/entities/vm?name=vm-b&vcenter=vcz").json()["agents"]
        assert b["cells"] is None and b["note"]
    finally:
        with SessionLocal() as db:
            db.query(Ci).filter(Ci.id.in_(ids)).delete(synchronize_session=False)
            db.commit()
