"""VN: virtual switches, port groups, VLANs and physical NICs read from vCenter, stored per source, shown around an IP and by VLAN."""
import datetime as dt
import json
import socket
from types import SimpleNamespace as NS

import pytest
from pyVmomi import vim, vmodl

from app.cmdb import builder
from app.correlation import net, service
from app.correlation.models import NetIface, VnetPortgroup, VnetSwitch
from app.ipam.models import IpamNetwork, IpamSourceState, IpamVlan
from app.models import User
from app.vcenter import network
from test_cmdb import _ci, _seed, _settings, db  # noqa: F401  (fixture)

T0 = dt.datetime(2026, 11, 1, 8, 0, 0)
ADMIN = User(username="admin", access_scope="full")
V = vim.dvs.VmwareDistributedVirtualSwitch
PG = vim.dvs.DistributedVirtualPortgroup


def test_vlan_of_a_port_group():
    assert network.access_vlan(0) == ("none", None, "")
    assert network.access_vlan(120) == ("access", 120, "120")
    assert network.access_vlan(4095) == ("trunk", None, "0-4094")
    assert network.dvs_vlan(V.VlanIdSpec(vlanId=30)) == ("access", 30, "30")
    assert network.dvs_vlan(V.TrunkVlanSpec(vlanId=[vim.NumericRange(start=10, end=10), vim.NumericRange(start=20, end=30)])) == ("trunk", None, "10,20-30")
    many = [vim.NumericRange(start=n, end=n) for n in range(1000, 1140, 2)]
    assert network.in_ranges(network.dvs_vlan(V.TrunkVlanSpec(vlanId=many))[2], 1138)          # 349 characters, none cut off
    assert network.dvs_vlan(V.PvlanSpec(pvlanId=101)) == ("pvlan", 101, "101")
    assert network.dvs_vlan(None) == ("unknown", None, "")
    assert [network.in_ranges("10,20-30", v) for v in (10, 11, 20, 30, 31)] == [True, False, True, True, False]
    assert not network.in_ranges("", 1) and not network.in_ranges(None, 1)


def _pnic(n, mbps):
    return vim.host.PhysicalNic(key=f"key-vmnic{n}", device=f"vmnic{n}", pci="", mac=f"AA:BB:CC:00:00:0{n}", driver="nmlx5",
                                linkSpeed=vim.host.PhysicalNic.LinkSpeedDuplex(speedMb=mbps, duplex=True) if mbps else None)


def _std(name, vlan, switch="vSwitch0"):
    pol = vim.host.NetworkPolicy(security=vim.host.NetworkPolicy.SecurityPolicy(allowPromiscuous=True, macChanges=False, forgedTransmits=False),
                                 nicTeaming=vim.host.NetworkPolicy.NicTeamingPolicy(nicOrder=vim.host.NetworkPolicy.NicOrderPolicy(activeNic=["vmnic0"], standbyNic=["vmnic1"])))
    return vim.host.PortGroup(spec=vim.host.PortGroup.Specification(name=name, vlanId=vlan, vswitchName=switch, policy=pol), computedPolicy=pol, vswitch="")


def _card(key, mac, backing, connected=True):
    return vim.vm.device.VirtualVmxnet3(key=key, macAddress=mac, backing=backing, deviceInfo=vim.Description(label=f"Network adapter {key - 3999}", summary=""),
                                        connectable=vim.vm.device.VirtualDevice.ConnectInfo(connected=connected, startConnected=True, allowGuestControl=True))


def _on_dvs(key):
    return vim.vm.device.VirtualEthernetCard.DistributedVirtualPortBackingInfo(port=vim.dvs.PortConnection(switchUuid="u-dvs", portgroupKey=key))


def _on_std(name):
    return vim.vm.device.VirtualEthernetCard.NetworkBackingInfo(deviceName=name)


class _System:
    def __init__(self, hints):
        self.hints, self.calls = hints, 0

    def QueryNetworkHint(self):
        self.calls += 1
        if isinstance(self.hints, Exception):
            raise self.hints
        return self.hints


def _read(monkeypatch, systems, devices=None):
    """Two hosts: the same standard port group name carries VLAN 20 on esx01 and VLAN 21 on esx02; one distributed switch."""
    vnic = lambda dev, **kw: vim.host.VirtualNic(device=dev, key=dev, portgroup="", spec=vim.host.VirtualNic.Specification(**kw))      # noqa: E731
    props = {}
    for i, system in enumerate(systems):
        props[f"host-{i}"] = {
            "config.network.pnic": [_pnic(0, 25000), _pnic(1, 0), _pnic(2, 10000), _pnic(3, 0)],
            "config.network.vswitch": [vim.host.VirtualSwitch(name="vSwitch0", key="s0", numPorts=8, numPortsAvailable=1, mtu=1500, pnic=["key-vmnic0", "key-vmnic1"],
                                                              spec=vim.host.VirtualSwitch.Specification(numPorts=8))],
            "config.network.proxySwitch": [vim.host.HostProxySwitch(dvsUuid="u-dvs", dvsName="dvs-prod", key="p", numPorts=8, numPortsAvailable=1, mtu=9000, pnic=["key-vmnic2"],
                                                                    spec=vim.host.HostProxySwitch.Specification())],
            "config.network.portgroup": [_std("Management Network", 0), _std("App", 20 + i)],
            "config.network.vnic": [vnic("vmk0", portgroup="Management Network"),
                                    vnic("vmk1", distributedVirtualPort=vim.dvs.PortConnection(switchUuid="u-dvs", portgroupKey="dvpg-1"))],
            "configManager.networkSystem": system}
    dvs = vim.DistributedVirtualSwitch("dvs-1")
    port = lambda vlan: V.VmwarePortConfigPolicy(vlan=vlan, securityPolicy=V.SecurityPolicy(inherited=False, forgedTransmits=vim.BoolPolicy(inherited=False, value=True)))      # noqa: E731
    group = lambda key, name, **kw: {"name": name, "key": key, "config": PG.ConfigInfo(key=key, name=name, distributedVirtualSwitch=dvs, **kw)}      # noqa: E731
    tables = {
        vim.DistributedVirtualSwitch: {"dvs-1": (dvs, {"name": "dvs-prod", "uuid": "u-dvs", "summary.productInfo": vim.dvs.ProductSpec(version="8.0.0")})},
        PG: {k: (None, p) for k, p in (
            ("a", group("dvpg-1", "PG-100", defaultPortConfig=port(V.VlanIdSpec(vlanId=100)))),
            ("b", group("dvpg-2", "PG-NSX", backingType="nsx", defaultPortConfig=port(V.VlanIdSpec(vlanId=0)))),
            ("c", group("dvpg-up", "dvs-prod-uplinks", uplink=True, defaultPortConfig=port(V.TrunkVlanSpec(vlanId=[vim.NumericRange(start=0, end=4094)])))))}}
    monkeypatch.setattr(network, "retrieve_refs", lambda *a: props)
    monkeypatch.setattr(network, "_retrieve", lambda content, t, paths: tables[t])
    summary = NS(runtime=NS(connectionState="connected"))
    hosts = {k: (None, {"summary": summary, "config.network.vnic": p.pop("config.network.vnic")}) for k, p in props.items()}
    names = {"host-0": ("esx01", "C"), "host-1": ("esx02", "C")}
    host_rows = [{"host": names[k][0], "vnics": [{"nic": "vmk0", "mac": None, "ip": "10.0.0.1", "roles": []}, {"nic": "vmk1", "mac": None, "ip": "10.0.0.2", "roles": []}]} for k in hosts]
    vm_rows = [{"vm": "on", "host": "esx02", "nics": [{"nic": "bond0", "mac": "00:50:56:00:00:01", "ips": ["10.1.0.5"], "key": -1},
                                                      {"nic": "PG-100", "mac": "00:50:56:99:99:99", "ips": ["10.1.0.6"], "key": 4001}]},
               {"vm": "off", "host": "esx01", "nics": []}]
    devices = devices if devices is not None else {
        "vm-1": {"config.hardware.device": [_card(4000, "00:50:56:00:00:01", _on_std("App")), _card(4001, "00:50:56:00:00:02", _on_dvs("dvpg-1")),
                                            _card(4002, "00:50:56:00:00:03", _on_dvs("dvpg-gone")), vim.vm.device.VirtualCdrom(key=3000)]},
        "vm-2": {"config.hardware.device": [_card(4000, "00:50:56:00:00:04", _on_std("App"), connected=False)]}}
    return network.read(None, hosts, names, {"vm-1": (None, {}), "vm-2": (None, {})}, devices, host_rows, vm_rows), host_rows, vm_rows


def _hint(n, **kw):
    return vim.host.PhysicalNic.NetworkHint(device=f"vmnic{n}", **kw)


def test_read_switches_port_groups_and_cards(monkeypatch):
    cdp = _hint(0, connectedSwitchPort=vim.host.PhysicalNic.CdpInfo(devId="SW-A(FDO1)", portId="Eth1/7", systemName="x" * 10_000))
    lldp = _hint(2, lldpInfo=vim.host.PhysicalNic.LldpInfo(chassisId="00:11", portId="Eth1/8", timeToLive=9,
                                                         parameter=[vmodl.KeyAnyValue(key="System Name", value="SW-B")] ))
    d, hosts, vms = _read(monkeypatch, [_System([cdp, lldp]), _System(RuntimeError("no"))])
    one = [s for s in d["switches"] if s["host"] == "esx01"]
    assert [(s["kind"], s["name"], s["mtu"], s["version"], [(u["device"], u["mbps"]) for u in s["uplinks"]]) for s in one] == [
        ("std", "vSwitch0", 1500, None, [("vmnic0", 25000), ("vmnic1", 0)]), ("dvs", "dvs-prod", 9000, "8.0.0", [("vmnic2", 10000)]),
        ("none", "", None, None, [("vmnic3", 0)])]
    up = one[0]["uplinks"][0]
    assert up["neighbor"] == "x" * 128 and (up["neighborPort"], up["proto"]) == ("Eth1/7", "CDP")
    assert [one[1]["uplinks"][0][k] for k in ("neighbor", "neighborPort", "proto")] == ["SW-B", "Eth1/8", "LLDP"]
    assert [s["hinted"] for s in d["switches"]] == [True] * 3 + [False] * 3            # the second host refused the hint, its switches are still there

    pgs = {(p["host"], p["name"]): p for p in d["portgroups"]}
    assert ("", "dvs-prod-uplinks") not in pgs                                      # a trunk of every VLAN that carries no VM
    assert (pgs[("esx01", "App")]["vlanId"], pgs[("esx02", "App")]["vlanId"]) == (20, 21)
    assert pgs[("esx01", "App")]["promiscuous"] and pgs[("esx01", "App")]["active"] == ["vmnic0"] and pgs[("esx01", "App")]["standby"] == ["vmnic1"]
    assert (pgs[("", "PG-100")]["switch"], pgs[("", "PG-100")]["vlanId"], pgs[("", "PG-100")]["forged"]) == ("dvs-prod", 100, True)
    assert pgs[("", "PG-NSX")]["vlanType"] == "nsx"

    assert [(n["portgroup"], n["vswitch"], n["vlan"]) for n in hosts[0]["vnics"]] == [("Management Network", "vSwitch0", ""), ("PG-100", "dvs-prod", "100")]
    on, off = vms[0]["nics"], vms[1]["nics"]
    # the bond is matched by MAC, the card whose MAC was changed in the guest by its device key; the VLAN is that of the VM's host
    assert [(n["nic"], n["ips"], n["portgroup"], n["vlanId"]) for n in on] == [
        ("bond0", ["10.1.0.5"], "App", 21), ("PG-100", ["10.1.0.6"], "PG-100", 100), ("Network adapter 3", [], None, None)]
    assert [(n["nic"], n["ips"], n["vlanId"], n["connected"]) for n in off] == [("Network adapter 1", [], 20, False)]


def test_a_hanging_host_ends_the_hints_not_the_read(monkeypatch):
    systems = [_System(socket.timeout("t")), _System(socket.timeout("t"))]
    d, _, _ = _read(monkeypatch, systems)
    assert sum(s.calls for s in systems) == 1 and len(d["switches"]) == 6


def test_devices_not_read_is_an_error(monkeypatch):
    with pytest.raises(RuntimeError):
        _read(monkeypatch, [_System([])], devices={})


# ---------------------------------------------------------------- stored state
def _switch(host, port, hinted=True):
    return {"host": host, "kind": "dvs", "name": "dvs-prod", "mtu": 9000, "version": "8.0.0", "hinted": hinted,
            "uplinks": [{"device": "vmnic2", "mac": None, "mbps": 25000, "neighbor": port and "SW-B", "neighborPort": port, "proto": port and "LLDP"}]}


def _pg(name, kind, vid, text, host="", **kw):
    return {"kind": "std" if host else "dvs", "host": host, "name": name, "switch": "vSwitch0" if host else "dvs-prod", "vlanType": kind, "vlanId": vid, "vlan": text,
            "promiscuous": False, "macChanges": None, "forged": None, "active": [], "standby": [], **kw}


def _vm(name, uuid, *nics):
    return {"vm": name, "instanceUuid": uuid, "nics": [dict(zip(("nic", "mac", "ips", "portgroup", "vswitch", "vlanType", "vlanId", "vlan", "connected"), n)) for n in nics]}


VM_A = _vm("vm-a", "u-1", ("PG-120", "00:50:56:00:00:01", ["10.0.0.1"], "PG-120", "dvs-prod", "access", 120, "120", True),
           ("Network adapter 2", "00:50:56:00:00:02", [], "PG-TRUNK", "dvs-prod", "trunk", None, "100-199", True))
VM_B = _vm("vm-b", "u-2", ("Network adapter 1", "00:50:56:00:00:03", [], "PG-120", "dvs-prod", "access", 120, "120", False))
HOST = {"host": "esx01.corp.local", "vnics": [{"nic": "vmk0", "mac": None, "ip": "10.0.0.50", "roles": ["management"], "portgroup": "Mgmt", "vswitch": "vSwitch0", "vlanType": "access", "vlanId": 10, "vlan": "10"}]}


def _store(s, network_data, vms=(VM_A, VM_B), at=T0):
    rows = net.from_inventory([HOST], vms)
    net.store(s, "vcenter", "vct", net.keep_cards(s, "vct", rows, vms) if network_data is None else rows, at)
    if network_data is not None:
        net.store_network(s, "vct", network_data, at)
    s.commit()


GOOD = {"switches": [_switch("esx01.corp.local", "Eth1/8")],
        "portgroups": [_pg("PG-120", "access", 120, "120"), _pg("PG-TRUNK", "trunk", None, "100-199", promiscuous=True), _pg("PG-OTHER", "trunk", None, "200-299"),
                       _pg("App", "access", 120, "120", "esx01.corp.local"), _pg("App", "access", 121, "121", "esx02.corp.local")]}


@pytest.fixture()
def inv(db, monkeypatch):  # noqa: F811
    _settings(monkeypatch)
    _seed(db)
    builder.build_all(db, now=T0)
    monkeypatch.setattr(service, "get_settings", lambda: NS(ipam=lambda: [NS(key="ip-t")]))
    db.add_all([IpamSourceState(source_key="ip-t", name="GestióIP", last_ok_at=T0), IpamVlan(source_key="ip-t", number=120, name="SRV-PRD"),
                IpamNetwork(source_key="ip-t", cidr="10.0.0.0/24", descr="Server PRD", vlan="VLAN 130"), IpamNetwork(source_key="ip-t", cidr="10.9.0.0/24", vlan="120")])
    _store(db, GOOD)
    return db


def test_network_of_a_vm_and_of_a_host(inv):
    r = service.ci_network(inv, ADMIN, _ci(inv, "vm", "vm-a").id)
    assert [(x["ip"], x["portgroup"], x["vlanId"], x["vlan"], x["vlanDiffers"]) for x in r["rows"]] == [
        (None, "PG-TRUNK", None, "100-199", False), ("10.0.0.1", "PG-120", 120, "120", True)]      # the IPAM says 130
    assert [(s["name"], s["uplinks"][0]["neighborPort"]) for s in r["switches"]] == [("dvs-prod", "Eth1/8")]
    off = service.ci_network(inv, ADMIN, _ci(inv, "vm", "vm-b").id)
    assert [(x["ip"], x["portgroup"], x["connected"]) for x in off["rows"]] == [(None, "PG-120", False)]      # no IP, still listed
    host = service.ci_network(inv, ADMIN, _ci(inv, "hypervisor_host", "esx01.corp.local").id)
    assert [(x["nic"], x["vlanId"]) for x in host["rows"]] == [("vmk0", 10)] and len(host["switches"]) == 1


def test_vlan_lookup(inv):
    r = service.vlan_lookup(inv, ADMIN, 120)
    assert r["name"] == "SRV-PRD" and [n["cidr"] for n in r["networks"]] == ["10.9.0.0/24"]
    assert {(p["name"], p["vlanType"], p["hosts"], p["cards"], p["promiscuous"]) for p in r["portgroups"]} == {
        ("PG-120", "access", 0, 2, False), ("App", "access", 1, 0, False), ("PG-TRUNK", "trunk", 0, 1, True)}
    assert r["total"] == 3 and [(c["name"], c["ip"], c["ci"]["id"]) for c in r["cards"]] == [
        ("vm-a", "10.0.0.1", _ci(inv, "vm", "vm-a").id), ("vm-b", None, _ci(inv, "vm", "vm-b").id), ("vm-a", None, _ci(inv, "vm", "vm-a").id)]
    empty = service.vlan_lookup(inv, ADMIN, 999)
    assert empty["portgroups"] == [] and empty["cards"] == [] and empty["total"] == 0


def test_a_failed_read_keeps_the_previous_network(inv):
    plain = [_vm("vm-a", "u-1", ("PG-120", "00:50:56:00:00:01", ["10.0.0.7"])), _vm("vm-b", "u-2")]
    _store(inv, None, plain)
    assert inv.query(VnetPortgroup).count() == 5 and inv.query(VnetSwitch).count() == 1
    got = {(n.owner_name, n.ip): (n.portgroup, n.vlan_id, n.connected) for n in inv.query(NetIface).filter(NetIface.owner_kind == "vm")}
    assert got == {("vm-a", "10.0.0.7"): ("PG-120", 120, True), ("vm-a", None): ("PG-TRUNK", None, True), ("vm-b", None): ("PG-120", 120, False)}
    _store(inv, None, plain[:1])                                      # a VM that left the inventory does not come back
    assert {n.owner_name for n in inv.query(NetIface).filter(NetIface.owner_kind == "vm")} == {"vm-a"}
    _store(inv, {**GOOD, "switches": [_switch("esx01.corp.local", None, hinted=False)]})
    up = lambda: json.loads(inv.query(VnetSwitch).one().uplinks)[0]      # noqa: E731
    assert up()["neighborPort"] == "Eth1/8"                             # CDP / LLDP not read this round
    _store(inv, {**GOOD, "switches": [_switch("esx01.corp.local", None, hinted=False)]}, at=T0 + dt.timedelta(hours=25))
    assert up()["neighborPort"] is None                                # not told for a day: the cable may have moved
    _store(inv, GOOD)
    _store(inv, {**GOOD, "switches": [_switch("esx01.corp.local", None)]})
    assert up()["neighborPort"] is None                                # read, and the switch announces nothing any more
    net.store_network(inv, "vct", {}, T0)
    assert inv.query(VnetPortgroup).count() == 0


def test_an_unplugged_card_does_not_take_part_in_agent_matching(inv):
    vms = [{"vcenterKey": "vct", "vm": n, "instanceUuid": u, "isPoweredOn": p, "ipAddress": None} for n, u, p in (("vm-a", "u-1", True), ("vm-b", "u-2", False))]
    got = builder._vm_inputs(inv, vms, {("vct", "vm-a"): "A", ("vct", "vm-b"): "B"})
    assert got["A"]["macs"] and got["B"]["macs"] == []


def test_demo_has_the_shape_of_a_real_read():
    from app.config import VCenterConfig
    from app.vcenter import demo_generator as demo
    cfg = VCenterConfig(key="vc1", name="Demo", host="", port=443, username="", password="", verify_ssl=False, demo=True)
    hosts, vms = demo.collect_inventory(cfg)
    d = demo.collect_extras(cfg, hosts, vms)["network"]
    assert set(d["switches"][0]) == set(_switch("h", None)) and set(d["portgroups"][0]) == set(_pg("a", "access", 1, "1"))
    assert all(n["portgroup"] for v in vms for n in v["nics"]) and {n["vlanId"] for v in vms for n in v["nics"]} >= {100, 110, None}
