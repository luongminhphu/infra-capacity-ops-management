"""Rules X12 / X13 / X14: port groups, uplinks and vmkernel MTU that differ between the hosts of a cluster."""
import datetime as dt
import json

import pytest
from pyVmomi import vim

from app import inbox
from app.correlation import engine, net
from app.correlation.models import NetIface, VnetSwitch, XcheckFinding
from app.models import HostHealthState
from app.vcenter.client import host_vnics
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)
from test_vc_network import _pg

NOW = dt.datetime(2026, 12, 15, 2, 0)
HOSTS = ["esx1", "esx2", "esx3", "esx4"]
TEAM = {"active": ["vmnic0"], "standby": ["vmnic1"]}


def _sw(host, *mbps, kind="std", name="vSwitch0"):
    return {"host": host, "kind": kind, "name": name, "mtu": 1500, "version": None, "hinted": True,
            "uplinks": [{"device": f"vmnic{i}", "mac": None, "mbps": m, "neighbor": None, "neighborPort": None, "proto": None} for i, m in enumerate(mbps)]}


def _vm(name, host, pg="App", switch="vSwitch0", on=True, connected=True, cluster="c1"):
    return {"vm": name, "instanceUuid": f"u-{name}", "host": host, "cluster": cluster, "vcenterKey": "vct", "isPoweredOn": on, "ipAddress": "10.0.0.7",
            "nics": [{"nic": "n1", "mac": "00:50:56:00:00:01", "ips": ["10.0.0.7"], "portgroup": pg, "vswitch": switch, "connected": connected}]}


def _vmk(nic, mtu, *roles):
    return {"nic": nic, "mac": None, "ip": "10.9.0.1", "mtu": mtu, "roles": list(roles)}


class Fleet:
    def __init__(self, db):  # noqa: F811
        self.db, self.at = db, NOW
        self.hosts = [{"host": h, "cluster": "c1", "vcenterKey": "vct", "vnics": [_vmk("vmk0", 1500, "management")]} for h in HOSTS]
        self.vms = [_vm("app1", "esx1")]
        self.switches = {h: [_sw(h, 25000, 25000)] for h in HOSTS}
        self.pgs = {h: [_pg("App", "access", 20, "20", h, **TEAM)] for h in HOSTS}
        self.dvs = []

    def sync(self, minutes=60, network=True):
        self.at += dt.timedelta(minutes=minutes)
        net.store(self.db, "vcenter", "vct", net.from_inventory(self.hosts, self.vms), self.at)
        if network:
            net.store_network(self.db, "vct", {"switches": json.loads(json.dumps(sum(self.switches.values(), []))), "portgroups": sum(self.pgs.values(), []) + self.dvs}, self.at)
        self.db.commit()
        engine.run(self.db, self.at)
        return self

    def state(self, host, **kw):
        row = self.db.query(HostHealthState).filter_by(host=host).one()
        for k, v in kw.items():
            setattr(row, k, v)
        self.db.commit()

    def open(self, rid):
        return {f.subject[4:]: (f.level, f.title) for f in self.db.query(XcheckFinding).filter(XcheckFinding.rule == rid, XcheckFinding.state == "open")}

    def detail(self, rid):
        return " ".join(f.detail for f in self.db.query(XcheckFinding).filter(XcheckFinding.rule == rid, XcheckFinding.state == "open"))


@pytest.fixture
def fleet(db, monkeypatch):  # noqa: F811
    f = Fleet(db)
    monkeypatch.setattr("app.source_status.status_all", lambda *a: [{"family": "virtualization", "key": "vct", "state": "ok"}])
    monkeypatch.setattr("app.data_access.get_latest_combined", lambda *a, **k: (f.hosts, f.vms, None))
    db.add_all([HostHealthState(vcenter_key="vct", host=h) for h in HOSTS])
    db.commit()
    engine.save_config(db, {r: {"on": True} for r in ("X12", "X13", "X14")})      # X09 / X10 stay off
    return f


def test_a_uniform_cluster_is_silent_and_the_rules_are_off_by_default(db, fleet):  # noqa: F811
    fleet.sync()
    assert not fleet.open("X12") and not fleet.open("X13") and not fleet.open("X14")
    from app.correlation.rules import RULES
    assert not any(RULES[r].on for r in ("X12", "X13", "X14"))


def test_x12_missing_port_group(fleet):
    fleet.pgs["esx4"] = []
    assert fleet.sync().open("X12") == {"esx4|missing": ("warn", "esx4: thiếu 1 port group mà VM của cluster đang dùng (App)")}
    assert "1 VM đang bật dùng: app1 (10.0.0.7)" in fleet.detail("X12")
    fleet.pgs["esx4"] = [_pg("App", "access", 20, "20", "esx4", **TEAM)]
    assert not fleet.sync().open("X12")


@pytest.mark.parametrize("vm", [_vm("a", "esx1", on=False), _vm("a", "esx1", connected=False), _vm("a", "esx1", switch=None), _vm("a", "esx1", switch="other")])
def test_x12_only_port_groups_in_use(fleet, vm):
    fleet.vms, fleet.pgs["esx4"] = [vm], []
    assert not fleet.sync().open("X12")


def test_x12_missing_on_many_hosts_is_meant_to_be(fleet):
    fleet.pgs["esx3"] = fleet.pgs["esx4"] = []
    assert not fleet.sync().open("X12")


def test_x12_host_not_on_the_distributed_switch(fleet):
    fleet.vms, fleet.dvs = [_vm("d1", "esx1", "PG-100", "dvs-prod")], [_pg("PG-100", "access", 100, "100")]
    for h in HOSTS[:3]:
        fleet.switches[h].append(_sw(h, 1, 1, kind="dvs", name="dvs-prod"))
    assert list(fleet.sync().open("X12")) == ["esx4|missing"] and "host không nối vào dvs-prod" in fleet.detail("X12")


def test_x12_vlan(fleet):
    fleet.pgs["esx2"] = [_pg("App", "access", 21, "21", "esx2", **TEAM)]
    fleet.pgs["esx3"] = [_pg("App", "unknown", None, "", "esx3", **TEAM)]
    assert fleet.sync().open("X12") == {"esx2|vlan": ("warn", "esx2: 1 port group khác VLAN với các host cùng cluster (App: 21, nơi khác 20)")}


def test_x12_vlan_tie_follows_the_running_vms(fleet):
    fleet.vms = [_vm("app1", "esx4")]
    for h in HOSTS[:2]:
        fleet.pgs[h] = [_pg("App", "none", None, "", h, **TEAM)]
    assert set(fleet.sync().open("X12")) == {"esx1|vlan", "esx2|vlan"} and "App: không gắn VLAN, nơi khác 20" in fleet.open("X12")["esx1|vlan"][1]


def test_hosts_without_a_cluster_are_not_compared(fleet):
    for h in fleet.hosts:
        h["cluster"] = "UNKNOWN"
    fleet.pgs["esx4"], fleet.hosts[1]["vnics"] = [], [_vmk("vmk0", 9000, "management")]
    fleet.sync()
    assert not fleet.open("X12") and not fleet.open("X14")


def test_maintenance_and_unread_hosts_keep_their_findings(fleet):
    fleet.pgs["esx4"] = []
    fleet.sync()
    fleet.state("esx1", maintenance=True)                 # still counts as a host that has the port group
    assert "esx4|missing" in fleet.sync().open("X12")
    fleet.state("esx4", maintenance=True)
    fleet.pgs["esx4"] = [_pg("App", "access", 20, "20", "esx4", **TEAM)]
    assert "esx4|missing" in fleet.sync().open("X12")      # not judged: kept
    fleet.state("esx4", maintenance=False)
    fleet.db.query(HostHealthState).update({"maintenance": False})
    assert "esx4|missing" in fleet.sync(25 * 60, network=False).open("X12")      # network read a day ago: kept
    assert not fleet.sync().open("X12")


def test_x13_a_link_lost_needs_two_reads(fleet):
    fleet.sync()
    fleet.switches["esx2"] = [_sw("esx2", 25000, 0)]       # no VM on esx2 itself, but the cluster uses vSwitch0
    assert not fleet.sync().open("X13")
    got = fleet.sync().open("X13")
    assert got == {"esx2|lost": ("bad", "esx2: mất link, VM còn tối đa một uplink (vSwitch0: 1/2 card có link)")}
    assert "có link: vmnic0 · mất link: vmnic1" in fleet.detail("X13")
    items = [i for i in inbox.xcheck_items(fleet.db) if "X13" in i["title"]]
    assert len(items) == 1 and items[0]["level"] == "bad" and "esx2" in items[0]["title"]
    fleet.switches["esx2"] = [_sw("esx2", 25000, 25000)]
    assert not fleet.sync().open("X13")


def test_x13_a_link_never_seen_up_and_a_single_nic_are_only_watched(fleet):
    fleet.switches["esx1"], fleet.switches["esx2"] = [_sw("esx1", 25000, 0)], [_sw("esx2", 25000)]
    fleet.sync()
    assert {k: v[0] for k, v in fleet.sync().open("X13").items()} == {"esx1|single": "warn", "esx2|single": "warn"}


def test_x13_team_of_the_port_group_and_switches_without_vm(fleet):
    fleet.switches["esx1"] = [_sw("esx1", 25000, 25000, 25000), _sw("esx1", 25000, name="vSwitch1")]      # vSwitch1: no VM uses it
    fleet.pgs["esx1"] = [_pg("App", "access", 20, "20", "esx1", active=["vmnic2"], standby=[])]
    fleet.pgs["esx2"] = [_pg("App", "access", 20, "20", "esx2", active=[], standby=[])]                      # order not told: every NIC counts
    assert set(fleet.sync().open("X13")) == {"esx1|single"} and "vSwitch0: 1/1 card" in fleet.open("X13")["esx1|single"][1]


def test_x13_internal_switch_and_nics_not_read(fleet):
    fleet.sync()
    fleet.switches["esx2"] = [_sw("esx2", 25000)]
    assert "esx2|single" in fleet.sync().open("X13")
    fleet.switches["esx2"] = [_sw("esx2")]                 # no physical NIC on the whole host: not read, kept
    assert "esx2|single" in fleet.sync().open("X13")
    fleet.switches["esx2"].append(_sw("esx2", 1, name="vSwitch9"))      # NICs read: vSwitch0 is internal
    assert not fleet.sync().open("X13")


def test_x13_a_host_absent_for_a_round_is_still_lost(fleet):
    fleet.sync()
    fleet.switches["esx2"] = [_sw("esx2", 25000, 0)]
    fleet.sync().sync()
    down, pgs = fleet.switches.pop("esx2"), fleet.pgs.pop("esx2")
    assert "esx2|lost" in fleet.sync().open("X13") and not fleet.open("X12")
    fleet.switches["esx2"], fleet.pgs["esx2"] = down, pgs
    assert set(fleet.sync().open("X13")) == {"esx2|lost"}
    del fleet.switches["esx2"]
    fleet.sync(25 * 60)
    assert not fleet.db.query(VnetSwitch).filter_by(host="esx2").count()            # a day without an answer


def test_x13_counts_the_worst_port_group(fleet):
    fleet.vms.append(_vm("b1", "esx1", "Web"))
    for h in HOSTS:
        fleet.pgs[h].append(_pg("Web", "access", 30, "30", h, **TEAM))
    fleet.pgs["esx1"] = [_pg(n, "access", v, str(v), "esx1", active=[nic], standby=[]) for n, v, nic in (("App", 20, "vmnic0"), ("Web", 30, "vmnic1"))]
    assert "(vSwitch0: 1/1 card có link)" in fleet.sync().open("X13")["esx1|single"][1]


def test_x14_two_mtu_for_one_service_everywhere_is_uniform(fleet):
    for h in fleet.hosts:
        h["vnics"] = [_vmk("vmk0", 1500, "management", "vmotion"), _vmk("vmk1", 9000, "vmotion")]
    assert not fleet.sync().open("X14")


def test_a_network_never_read_pauses_the_rule(fleet):
    fleet.sync(network=False)
    assert {"X12", "X13"} <= set(engine.run(fleet.db, fleet.at)["paused"]) and "X14" not in engine.run(fleet.db, fleet.at)["paused"]


def test_x14_same_service_only(fleet):
    for i, h in enumerate(fleet.hosts):
        h["vnics"] = [_vmk("vmk0", 1500, "management"), _vmk("vmk1", 9000, "vmotion"), _vmk("vmk2", 9000 if i else 1500)]      # vmk2: no service
    fleet.hosts[2]["vnics"] = [_vmk("vmk0", 1500, "management", "vmotion"), _vmk("vmk3", 9000, "vmotion")]
    assert fleet.sync().open("X14") == {"esx3|mtu": ("warn", "esx3: MTU vmkernel lệch các host cùng cluster (vMotion vmk0 1500, nơi khác 9000)")}
    fleet.hosts[2]["vnics"] = [_vmk("vmk0", None, "management", "vmotion")]      # written by a pod of the previous version
    assert "esx3|mtu" in fleet.sync().open("X14")
    fleet.hosts[2]["vnics"] = [_vmk("vmk0", 1500, "management"), _vmk("vmk1", 9000, "vmotion")]
    assert not fleet.sync().open("X14")


def test_vmkernel_mtu_and_services_from_vcenter(db):  # noqa: F811
    kinds = ["management", "vmotion", "vsan", "vSphereProvisioning", "faultToleranceLogging", "vSphereReplication", "vSphereReplicationNFC", "vsanWitness"]
    nic = vim.host.VirtualNic(device="vmk0", key="key-vim.host.VirtualNic-vmk0", portgroup="",
                              spec=vim.host.VirtualNic.Specification(mtu=9000, ip=vim.host.IpConfig(ipAddress="10.0.0.1")))
    cfg = [vim.host.VirtualNicManager.NetConfig(nicType=k, multiSelectAllowed=True, selectedVnic=[f"{k}.key-vim.host.VirtualNic-vmk0"]) for k in kinds]
    rows = net.from_inventory([{"host": "esx1", "vnics": host_vnics([nic], cfg)}], [])
    net.store(db, "vcenter", "vct", rows, NOW)
    db.commit()
    n = db.query(NetIface).one()
    assert n.mtu == 9000 and set(n.services.split(",")) == {"mgmt", "vmotion", "vsan", "prov", "ft"} and len(n.services) <= 64


def test_demo_shows_the_three_rules(db, monkeypatch):  # noqa: F811
    from app.config import VCenterConfig
    from app.vcenter import demo_generator as demo
    cfg = VCenterConfig(key="vct", name="Demo", host="", port=443, username="", password="", verify_ssl=False, demo=True)
    hosts, vms = demo.collect_inventory(cfg)
    data = demo.collect_extras(cfg, hosts, vms)["network"]
    f = Fleet(db)
    f.hosts, f.vms = [{**h, "vcenterKey": "vct"} for h in hosts], [{**v, "vcenterKey": "vct"} for v in vms]
    f.switches, f.pgs = {"all": data["switches"]}, {"all": data["portgroups"]}
    monkeypatch.setattr("app.source_status.status_all", lambda *a: [{"family": "virtualization", "key": "vct", "state": "ok"}])
    monkeypatch.setattr("app.data_access.get_latest_combined", lambda *a, **k: (f.hosts, f.vms, None))
    db.add_all([HostHealthState(vcenter_key="vct", host=h["host"]) for h in hosts])
    db.commit()
    engine.save_config(db, {r: {"on": True} for r in ("X12", "X13", "X14")})
    f.sync()
    names = [h["host"] for h in hosts]
    assert list(f.open("X12")) == [f"{names[2]}|missing"] and list(f.open("X13")) == [f"{names[0]}|single"] and list(f.open("X14")) == [f"{names[1]}|mtu"]
