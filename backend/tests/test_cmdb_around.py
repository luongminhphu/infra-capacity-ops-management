"""IP360: what surrounds a CI (GET /api/ci/{id}/around) from any centre, complete totals past the cap, areas a reader lacks,
its network + IPAM entries, and the IP answer (findings, IPAM, a client named by its IP is no conflict)."""
import datetime as dt
import json

import pytest
from sqlalchemy import event

from app.cmdb import around, builder
from app.cmdb.models import Ci, CiLink
from app.config import get_settings
from app.correlation import service
from app.correlation.models import IpBinding, NetIface, XcheckFinding
from app.ipam.models import IpamHost, IpamNetwork, IpamSourceState, IpamVlan
from app.models import User
from app.owners.models import System, SystemMember
from app.vm_ip import invalidate
from test_cmdb import _ci, _seed, _settings, db  # noqa: F401  (fixture)

T0 = dt.datetime(2026, 11, 1, 8, 0, 0)
ADMIN = User(username="admin", access_scope="full")


@pytest.fixture()
def inv(db, monkeypatch):  # noqa: F811
    _settings(monkeypatch)
    _seed(db)
    builder.build_all(db, now=T0)
    invalidate()
    yield db
    invalidate()


def _see(db, ci, user=ADMIN):  # noqa: F811
    """around() as names: {branch: [(chain names, weakly matched names, vms)]}"""
    r = around.around(db, user, ci.id)
    name = {i: n["name"] for i, n in r["nodes"].items()}
    return r, {b: [(tuple(name[i] for i in p["ids"]), [name[i] for i in p["weak"]], p.get("vms")) for p in r[b]["paths"]]
               for b in ("vms", "clusters", "hardware", "storage", "backup") if r[b]}


HW1 = ("esx01.corp.local", "7XK2Q93", "esx01")
SAN = ("DS1", "vol-ds1", "FA-01")


def test_vm_centre(inv):
    r, b = _see(inv, _ci(inv, "vm", "vm-a"))
    assert r["vms"] is None and r["ci"]["ip"] == "10.0.0.1" and r["ci"]["vcenterKey"] == "vct"
    assert b == {"clusters": [], "hardware": [(HW1, [], None)], "storage": [(SAN, [], None)],
                 "backup": [(("VM-A.corp.local",), ["VM-A.corp.local"], None)]}      # a client is matched by short name
    server = next(n for n in r["nodes"].values() if n["type"] == "physical_server")
    assert server["name"] == "7XK2Q93" and server["model"] == "PowerEdge R750" and server["state"] == "ok"
    asset = next(n for n in r["nodes"].values() if n["type"] == "dc_asset")
    assert "rack" not in asset
    assert r["systems"] == {"items": [], "total": 0, "unassigned": 1, "vms": 1}


def test_every_other_centre(inv):
    two = [(("vm-a",), [], None), (("vm-b",), [], None)]
    three = two + [(("vm-c",), [], None)]
    client = [(("VM-A.corp.local",), ["VM-A.corp.local"], None)]
    _r, host = _see(inv, _ci(inv, "hypervisor_host", "esx01.corp.local"))
    assert host == {"vms": two, "clusters": [(("PRD",), [], None)], "hardware": [(HW1[1:], [], None)], "storage": [(SAN, [], 2)], "backup": client}
    for t, n in (("physical_server", "7XK2Q93"), ("dc_asset", "esx01")):
        _r, x = _see(inv, _ci(inv, t, n))
        assert x["vms"] == two and x["storage"] == [(SAN, [], 2)] and x["clusters"] == ([(("PRD",), [], None)])
        assert x["hardware"] == [((HW1[0], HW1[2]) if t == "physical_server" else HW1[:2], [], 2)]
    _r, clu = _see(inv, _ci(inv, "cluster", "PRD"))
    assert clu["vms"] == three and clu["hardware"] == [(HW1, [], 2), (("esx02.corp.local",), [], 1)] and clu["storage"] == [(SAN, [], 3)]
    for t, n, left in (("datastore", "DS1", SAN[1:]), ("storage_volume", "vol-ds1", ("DS1", "FA-01")), ("storage_array", "FA-01", SAN[:2])):
        _r, x = _see(inv, _ci(inv, t, n))
        assert x["vms"] == three and [p[0] for p in x["storage"]] == [left] and [p[2] for p in x["hardware"]] == [2, 1]
    _r, cl = _see(inv, _ci(inv, "backup_client", "VM-A.corp.local"))
    assert [p[0] for p in cl["vms"]] == [("vm-a",)] and cl["hardware"] == [(HW1, [], 1)] and cl["backup"] == []


def _add_vms(db, n):  # noqa: F811
    host, ds = _ci(db, "hypervisor_host", "esx02.corp.local"), _ci(db, "datastore", "DS1")
    new = [Ci(type="vm", name=f"big-{i:03}", source_kind="vcenter", source_key=f"vct:big-{i}", attrs='{"vcenterKey": "vct"}', first_seen=T0, last_seen=T0)
           for i in range(n)]
    db.add_all(new)
    db.flush()
    for v in new:
        for to, rel in ((host, "hosted_on"), (ds, "stored_on")):
            db.add(CiLink(from_ci=v.id, to_ci=to.id, relation=rel, source="t", confidence="strong", attrs="{}", first_seen=T0, last_seen=T0))
    db.commit()
    return new


def test_totals_stay_complete_past_the_cap_and_queries_do_not_follow_the_vms(inv):
    array = _ci(inv, "storage_array", "FA-01").id
    n = []
    event.listen(inv.get_bind(), "before_cursor_execute", lambda *a: n.append(1))

    def count():
        inv.expire_all()
        n.clear()
        r = around.around(inv, ADMIN, array)
        return r, len(n)
    count()                                          # warms the caches
    _r, few = count()
    new = _add_vms(inv, 247)
    s = System(code="SYS-9901", name="Core", name_norm="core", owner_email="a@corp.example", criticality=1)
    inv.add(s)
    inv.flush()
    inv.add_all([SystemMember(ci_id=v.id, system_id=s.id, source="manual") for v in new])      # most of them sorted after the first 200
    inv.commit()
    r, many = count()
    assert r["vms"]["total"] == 250 and len(r["vms"]["paths"]) == around.MAX_SHOWN == 200
    assert r["systems"]["unassigned"] == 3 and r["systems"]["vms"] == 250
    assert [(x["code"], x["vms"], x["ownerEmail"]) for x in r["systems"]["items"]] == [("SYS-9901", 247, "a@corp.example")]
    assert many <= few + 2


def test_a_retired_or_hidden_neighbour_is_left_out_and_a_weak_link_is_marked(inv):
    _ci(inv, "storage_volume", "vol-ds1").status = "retired"
    link = inv.query(CiLink).filter_by(relation="runs_on").one()
    link.confidence = "weak"
    inv.commit()
    _r, b = _see(inv, _ci(inv, "vm", "vm-a"))
    assert b["storage"] == [(("DS1",), [], None)] and b["hardware"] == [(HW1, ["7XK2Q93"], None)]


def test_a_link_by_name_is_marked_next_to_any_centre(inv):
    inv.query(CiLink).filter(CiLink.relation.in_(("runs_on", "stored_on", "protected_by", "backed_by"))).update({"confidence": "weak"}, synchronize_session=False)
    inv.commit()
    _r, host = _see(inv, _ci(inv, "hypervisor_host", "esx01.corp.local"))
    assert host["hardware"] == [(HW1[1:], ["7XK2Q93"], None)] and [p[1] for p in host["vms"]] == [[], []]      # hosted_on is explicit
    _r, server = _see(inv, _ci(inv, "physical_server", "7XK2Q93"))
    assert server["hardware"] == [((HW1[0], HW1[2]), ["esx01.corp.local"], 2)]
    _r, ds = _see(inv, _ci(inv, "datastore", "DS1"))
    assert [p[1] for p in ds["vms"]] == [["vm-a"], ["vm-b"], ["vm-c"]] and ds["storage"] == [(SAN[1:], ["vol-ds1"], None)]
    _r, vm = _see(inv, _ci(inv, "vm", "vm-a"))
    assert vm["backup"] == [(("VM-A.corp.local",), ["VM-A.corp.local"], None)] and vm["storage"] == [(SAN, ["DS1", "vol-ds1"], None)]


def test_a_retired_centre_has_nothing_around_it(inv):
    host = _ci(inv, "hypervisor_host", "esx01.corp.local")
    host.status = "retired"
    inv.commit()
    r, b = _see(inv, host)
    assert r["ci"]["status"] == "retired" and not any(b.values()) and r["systems"]["vms"] == 0


def _reader(monkeypatch, *areas):
    """A user who may view only `areas`."""
    from app import access
    monkeypatch.setattr(access, "level", lambda u, a: "view" if a in areas else "none")
    return User(username="r", access_scope="full", app_role="viewer")


def test_a_reader_gets_no_branch_of_a_closed_area(inv, monkeypatch):
    from fastapi import HTTPException
    user = _reader(monkeypatch, "inventory")
    r, _b = _see(inv, _ci(inv, "vm", "vm-a"), user)
    assert r["systems"] is None and r["backup"] is None and r["network"] is not None
    assert "backup_client" not in {n["type"] for n in r["nodes"].values()}
    with pytest.raises(HTTPException) as e:
        around.around(inv, user, _ci(inv, "backup_client", "VM-A.corp.local").id)
    assert e.value.status_code == 404
    assert around.around(inv, _reader(monkeypatch, "capacity"), _ci(inv, "cluster", "PRD").id)["network"] is None


@pytest.fixture()
def net(inv, monkeypatch):
    from types import SimpleNamespace as NS
    real = get_settings()
    monkeypatch.setattr(service, "get_settings", lambda: NS(ipam=lambda: [NS(key="ip-t")], metrics_raw_days=real.metrics_raw_days))
    a = _ci(inv, "vm", "vm-a")
    inv.add_all([
        IpBinding(ip="10.0.0.1", role="guest", ci_id=a.id, source="virtualization", source_key="vct", ref="u-1", first_seen=T0, last_seen=T0),
        IpBinding(ip="10.0.0.1", role="backup", ci_id=_ci(inv, "backup_client", "VM-A.corp.local").id, source="backup", source_key="nbu-t",
                  ref="10.0.0.1", first_seen=T0, last_seen=T0),
        IpBinding(ip="10.0.0.9", role="guest", ci_id=a.id, source="endpoint", source_key="sophos", ref="e1", first_seen=T0, last_seen=T0),
        NetIface(source_kind="vcenter", source_key="vct", owner_kind="vm", owner_ref="u-1", role="guest", nic="NIC 1", ip="10.0.0.1", mac="00:50:56:00:00:01"),
        NetIface(source_kind="vcenter", source_key="vct", owner_kind="vm", owner_ref="u-1", role="guest", nic="NIC 2", ip=None, mac="00:50:56:00:00:02"),
        NetIface(source_kind="vcenter", source_key="vc-other", owner_kind="vm", owner_ref="u-1", role="guest", nic="NIC 9", ip="10.0.0.77"),
        IpamSourceState(source_key="ip-t", name="GestióIP", last_ok_at=T0),
        IpamNetwork(source_key="ip-t", cidr="10.0.0.0/8", descr="Toàn bộ", rootnet=True),
        IpamNetwork(source_key="ip-t", cidr="10.0.0.0/24", descr="Server PRD", site="DC1", vlan="120"),
        IpamVlan(source_key="ip-t", number=120, name="SRV-PRD"),
        IpamHost(source_key="ip-t", ip="10.0.0.1", hostname="old-name", custom=json.dumps({"Owner": "Phòng CNTT", "Password": "secret-x", "Zone": "DMZ"})),
        XcheckFinding(code="I01-X1", rule="I01", subject_kind="ip", subject="10.0.0.1", level="bad", title="IP trùng", detail="[]", state="open", first_seen=T0, last_seen=T0),
        XcheckFinding(code="I01-X2", rule="I01", subject_kind="ip", subject="10.0.0.10", level="bad", title="IP khác", detail="[]", state="open", first_seen=T0, last_seen=T0),
    ])
    inv.commit()
    return inv


def test_network_of_a_vm_with_its_ipam_entries(net, monkeypatch):
    vm = _ci(net, "vm", "vm-a").id
    r = service.ci_network(net, ADMIN, vm)
    assert [(x["ip"], x["nic"], x["source"]) for x in r["rows"]] == [
        ("10.0.0.1", "NIC 1", "virtualization"), (None, "NIC 2", "virtualization"), ("10.0.0.9", None, "endpoint")]
    first = r["rows"][0]["ipam"]
    assert first["network"] == {"cidr": "10.0.0.0/24", "descr": "Server PRD", "site": "DC1", "vlan": "120", "vlanName": "SRV-PRD"}
    assert first["entry"]["hostname"] == "old-name" and first["entry"]["custom"] == {"Owner": "Phòng CNTT", "Zone": "DMZ"}      # never "Password"
    assert r["rows"][2]["ipam"]["entry"] is None and r["rows"][2]["ipam"]["network"]["vlan"] == "120"
    assert r["ipamState"]["configured"] and r["ipamState"]["readAt"]
    low = service.ci_network(net, _reader(monkeypatch, "inventory"), vm)
    assert [x["ip"] for x in low["rows"]] == ["10.0.0.1", None] and low["rows"][0]["ipam"]["entry"]["custom"] == {"Zone": "DMZ"}


def test_ip_answer(net, monkeypatch):
    r = service.ip_lookup(net, ADMIN, "10.0.0.1")
    assert {h["role"] for h in r["holders"]} == {"guest", "backup"} and r["conflict"] is False
    assert [f["code"] for f in r["findings"]] == ["I01-X1"] and r["ipam"]["entry"]["hostname"] == "old-name"
    free = service.ip_lookup(net, ADMIN, "10.0.0.200")
    assert free["holders"] == [] and free["ipam"]["entry"] is None and free["ipam"]["network"]["cidr"] == "10.0.0.0/24"
    assert service.ip_lookup(net, ADMIN, "192.0.2.1")["ipam"] is None
    low = _reader(monkeypatch, "inventory")
    assert {h["role"] for h in service.ip_lookup(net, low, "10.0.0.1")["holders"]} == {"guest"}
    hidden = service.ip_lookup(net, low, "10.0.0.9")      # only Sophos reports it: not shown, and not called free
    assert hidden["holders"] == [] and hidden["closed"] is True and free["closed"] is False
    assert [x["role"] for x in service.cidr_lookup(net, low, "10.0.0.0/30")["rows"]] == ["guest"]
