"""VC-4 cluster rules, HA and resource pools: what is read from real vim objects, and who is told about it."""
import datetime as dt
import json

import pytest
from pyVmomi import vim

from app.baseline import rules as R, service as baseline
from app.baseline.models import CfgFactState
from app.capacity import Policy
from app.prechange import calc as pc
from app.rollout import calc as rc
from app.shared.levels import LEVEL_RANK
from app.timeutil import to_iso_utc
from app.vcenter import config_facts as F
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)
from test_correlation_rules import _graph, ctx, run
from test_vm_advice import _keys, _run

C, Dev = vim.cluster, vim.vm.device
NOW = dt.datetime(2026, 12, 14, 3, 0)
CLUSTER = vim.ClusterComputeResource("domain-c1")
VM = lambda i: vim.VirtualMachine(f"vm-{i}")  # noqa: E731
HOST = lambda i: vim.HostSystem(f"host-{i}")  # noqa: E731
NAMES = {f"vm-{i}": f"app{i}" for i in range(1, 6)}
HOST_INFO = {f"host-{i}": (f"esx{i}", "PRD") for i in range(1, 5)}


def _host(i, cores=32, gb=512, maintenance=False):
    hw = vim.host.Summary.HardwareSummary(numCpuCores=cores, cpuMhz=2500, memorySize=gb * 1024 ** 3)
    rt = vim.host.RuntimeInfo(connectionState="connected", inMaintenanceMode=maintenance)
    return HOST(i), {"parent": CLUSTER, "summary": vim.host.Summary(hardware=hw, runtime=rt)}


def _hosts(*rows):
    return {f"host-{i}": h for i, h in enumerate(rows, 1)}


def _cluster(cfg):
    return {"domain-c1": (CLUSTER, {"name": "PRD", "configurationEx": cfg})}


def _facts(cfg, where, hosts=None):
    return F._cluster_facts(_cluster(cfg), hosts or _hosts(_host(1), _host(2)), where, NAMES, HOST_INFO)[0]["facts"]


def _cfg(rules=(), groups=(), das=None, drs=None, **kw):
    return C.ConfigInfoEx(dasConfig=das or C.DasConfigInfo(enabled=True), drsConfig=drs or C.DrsConfigInfo(enabled=True, defaultVmBehavior="fullyAutomated"),
                          rule=list(rules), group=list(groups), **kw)


GROUPS = [C.VmGroup(name="lic-vm", vm=[VM(3)]), C.HostGroup(name="lic-host", host=[HOST(1)])]


def _vm_host(key, mandatory, away=False):
    kw = {"antiAffineHostGroupName" if away else "affineHostGroupName": "lic-host"}
    return C.VmHostRuleInfo(key=key, name=f"r{key}", enabled=True, vmGroupName="lic-vm", mandatory=mandatory, **kw)


def test_rules_are_judged_on_where_the_vms_run():
    rules = [C.AntiAffinityRuleSpec(key=1, name="tach", enabled=True, vm=[VM(1), VM(2), VM(4)]),
             C.AffinityRuleSpec(key=2, name="chung", enabled=True, vm=[VM(1), VM(3)]),
             _vm_host(3, True), _vm_host(4, True, away=True), _vm_host(5, False),
             C.AntiAffinityRuleSpec(key=6, name="tat", enabled=False, vm=[VM(1), VM(2)]),
             C.DependencyRuleInfo(key=7, name="thu tu", enabled=True, vmGroup="a", dependsOnVmGroup="b")]
    where = {"vm-1": "host-1", "vm-2": "host-1", "vm-3": "host-2"}                       # vm-4 is off
    got = {r["name"]: r for r in _facts(_cfg(rules, GROUPS), where)["rules"]}
    assert {n: (r["kind"], r.get("broken")) for n, r in got.items()} == {
        "tach": ("apart", True), "chung": ("together", True), "r3": ("must", True), "r4": ("mustNot", False), "r5": ("should", None), "tat": ("apart", None)}
    assert got["tach"]["where"] == {"esx1": ["app1", "app2"]} and got["tach"]["crowded"] is False and got["tach"]["vms"] == ["app1", "app2", "app4"]
    assert got["r3"]["where"] == {"esx2": ["app3"]} and got["r3"]["hosts"] == ["esx1"]
    assert "broken" not in got["r5"] and "broken" not in got["tat"]                      # a "should" rule may be broken; a disabled one says nothing
    more = _facts(_cfg(rules[:1]), {"vm-1": "host-1", "vm-2": "host-1", "vm-4": "host-2"})["rules"][0]
    assert more["broken"] and more["crowded"]                                             # three VMs, two hosts: DRS cannot do it
    json.dumps(got)


def test_rule_is_not_judged_while_a_host_is_out():
    rule = C.AntiAffinityRuleSpec(key=1, name="tach", enabled=True, vm=[VM(1), VM(2)])
    f = _facts(_cfg([rule]), {"vm-1": "host-1", "vm-2": "host-1"}, _hosts(_host(1), _host(2, maintenance=True)))
    assert f["rules"][0]["broken"] is None and "where" not in f["rules"][0]
    spare = _host(2)
    spare[1]["summary"].runtime.powerState = "standBy"                                    # DPM put it to sleep: DRS packed the VMs on purpose
    assert _facts(_cfg([rule]), {"vm-1": "host-1", "vm-2": "host-1"}, _hosts(_host(1), spare))["rules"][0]["broken"] is None


def test_host_rule_without_its_host_group_holds_nobody():
    assert _facts(_cfg([_vm_host(3, True)], GROUPS[:1]), {"vm-3": "host-2"})["rules"] == []


def test_unreadable_cluster_is_not_ha_off():
    got = F._cluster_facts(_cluster(None), {}, {}, NAMES, HOST_INFO)
    assert got == [{"cluster": "PRD", "facts": {}}]
    assert R._ha({}, None)[0] is None and R._reserve({}, None)[0] is None


def _das(auto=None, cpu=25, ram=25, control=True):
    return C.DasConfigInfo(enabled=True, admissionControlEnabled=control, admissionControlPolicy=C.FailoverResourcesAdmissionControlPolicy(
        cpuFailoverResourcesPercent=cpu, memoryFailoverResourcesPercent=ram, autoComputePercentages=auto))


@pytest.mark.parametrize("das, want", [
    (_das(), {"cpuPct": 25, "ramPct": 25, "hostCpuPct": 50.0, "hostRamPct": 60.0}), (_das(auto=True), None), (_das(control=False), None),
    (C.DasConfigInfo(enabled=True, admissionControlEnabled=True, admissionControlPolicy=C.FailoverLevelAdmissionControlPolicy(failoverLevel=1)), None)])
def test_ha_reserve(das, want):
    assert F._ha_reserve(das, {"a": _host(1, gb=768)[1], "b": _host(2, gb=512)[1]}) == want
    assert F._ha_reserve(das, {"a": _host(1)[1]}) is None                                   # one host: nothing to fail over to


def test_ha_reserve_rule_rounds_in_favour_of_the_cluster():
    third = {"haReserve": {"cpuPct": 33, "ramPct": 33, "hostCpuPct": 33.3, "hostRamPct": 33.3}}
    assert R._reserve(third, None) == (True, "")
    third["haReserve"]["ramPct"] = 32
    assert R._reserve(third, None) == (False, "RAM giữ 32 %, host lớn nhất chiếm 33,3 %")


def test_vm_overrides():
    das = C.DasConfigInfo(enabled=True, defaultVmSettings=C.DasVmSettings(restartPriority="medium"))
    cfg = _cfg(das=das, dasVmConfig=[C.DasVmConfigInfo(key=VM(1), dasSettings=C.DasVmSettings(restartPriority="disabled")),
                                     C.DasVmConfigInfo(key=VM(2), dasSettings=C.DasVmSettings(restartPriority="clusterRestartPriority"))],
               drsVmConfig=[C.DrsVmConfigInfo(key=VM(2), enabled=True, behavior="fullyAutomated"), C.DrsVmConfigInfo(key=VM(3), enabled=False)])
    where = {"vm-1": "host-1", "vm-2": "host-1", "vm-3": "host-2"}
    assert F._vm_overrides(_cluster(cfg), _hosts(_host(1), _host(2)), where) == {
        "vm-1": {"haOff": True}, "vm-2": {"haOff": False}, "vm-3": {"haOff": False, "drsMode": "disabled"}}
    cfg.dasConfig.defaultVmSettings.restartPriority = "disabled"                          # the default of the cluster counts
    assert F._vm_overrides(_cluster(cfg), _hosts(_host(1), _host(2)), where)["vm-2"]["haOff"] is True
    cfg.dasConfig.enabled = cfg.drsConfig.enableVmBehaviorOverrides = False
    assert F._vm_overrides(_cluster(cfg), _hosts(_host(1), _host(2)), where)["vm-3"] == {}


def test_devices_that_tie_a_vm_to_its_host():
    P = Dev.VirtualPCIPassthrough
    devices = [P(key=1, backing=P.VmiopBackingInfo(vgpu="grid")), P(key=2, backing=P.DynamicBackingInfo(deviceName="x")), Dev.VirtualSriovEthernetCard(key=3),
               Dev.ParaVirtualSCSIController(key=4, busNumber=0, sharedBus="physicalSharing"), Dev.VirtualLsiLogicController(key=5, busNumber=1, sharedBus="virtualSharing")]
    assert F._stuck(devices) == ["pci", "scsiPhysical", "scsiVirtual", "sriov", "vgpu"]
    assert F._stuck([Dev.ParaVirtualSCSIController(key=4, busNumber=0, sharedBus="noSharing"), Dev.VirtualE1000(key=6)]) == []


def _alloc(limit):
    return vim.ResourceAllocationInfo(limit=limit)


def test_pools_with_a_limit_without_the_root(monkeypatch):
    pool = lambda i: vim.ResourcePool(f"resgroup-{i}")  # noqa: E731
    stats = vim.ResourcePool.Summary.QuickStats(overallCpuUsage=9500, hostMemoryUsage=2048)
    row = lambda name, parent, cpu=-1, ram=-1: {"name": name, "parent": parent, "config.cpuAllocation": _alloc(cpu), "config.memoryAllocation": _alloc(ram),  # noqa: E731
                                                "summary.quickStats": stats}
    got = {"resgroup-1": row("Resources", CLUSTER, 80000, 900000), "resgroup-2": row("Prod", pool(1), cpu=10000), "resgroup-3": row("App", pool(2), ram=4096),
           "resgroup-4": row("Free", pool(1)), "resgroup-5": row("Orphan", pool(99))}
    monkeypatch.setattr(F, "retrieve_refs", lambda *_a: got)
    prod = {"name": "Prod", "cpuLimitMhz": 10000, "cpuUsedMhz": 9500}
    assert F._pools(None, {}) == {"resgroup-1": [], "resgroup-2": [prod], "resgroup-3": [{"name": "App", "memLimitMB": 4096, "memUsedMB": 2048}, prod],
                                  "resgroup-4": []}                                       # Orphan: its parent was not read
    monkeypatch.setattr(F, "retrieve_refs", lambda *_a: (_ for _ in ()).throw(vim.fault.NoPermission()))
    assert F._pools(None, {}) == {}


# ---------------------------------------------------------------- kept between two reads
def _store(db, clusters, now):  # noqa: F811
    baseline.store(db, "vc1", {"config": {"hosts": [], "clusters": clusters, "vms": []}}, now)
    db.commit()
    r = db.query(CfgFactState).one()
    return json.loads(r.facts), r.captured_at


def test_since_and_the_last_good_read_are_kept(db):  # noqa: F811
    def read(broken, **kw):
        return [{"cluster": "PRD", "facts": {"ha": True, "rules": [{"key": 1, "name": "r", "kind": "apart", "on": True, "vms": [], "hosts": [], "broken": broken, **kw}]}}]
    at = lambda h: NOW + dt.timedelta(hours=h)  # noqa: E731
    rule = lambda clusters, h: _store(db, clusters, at(h))[0]["rules"][0]  # noqa: E731
    bad = {"where": {"esx1": ["a", "b"]}, "crowded": False}
    assert rule(read(True, **bad), 0)["since"] == to_iso_utc(at(0))
    assert rule(read(True, **bad), 1)["since"] == to_iso_utc(at(0))
    held = rule(read(None), 2)                                                            # a host is out: the last verdict stands
    assert held["broken"] is True and held["since"] == to_iso_utc(at(0)) and held["where"] == bad["where"]
    assert "since" not in rule(read(False), 3) and rule(read(True, **bad), 4)["since"] == to_iso_utc(at(4))
    facts, seen = _store(db, [{"cluster": "PRD", "facts": {}}], at(5))       # not readable: the old facts with their age
    assert facts["ha"] is True and seen == at(4)
    facts, seen = _store(db, [{"cluster": "PRD", "facts": {}}], at(4 + 49))
    assert facts == {} and seen == at(53)


def test_by_name_leaves_out_twins_and_old_facts(db):  # noqa: F811
    row = lambda name, h=0: CfgFactState(vcenter_key="vc1", scope="vm", entity=name, facts='{"stuck": []}', captured_at=NOW - dt.timedelta(hours=h))  # noqa: E731
    db.add_all([row("a"), row("twin"), row("twin"), row("old", 25)])
    db.commit()
    assert set(baseline.by_name(db, ["vc1"], ("vm",))) == {("vc1", "vm", "a"), ("vc1", "vm", "old")}
    assert set(baseline.placement(db, ["vc1"], NOW)) == {("vc1", "vm", "a")}


# ---------------------------------------------------------------- why a VM is slow
def _pool(**kw):
    return {"pools": [{"name": "RP-Web", **kw}]}


def test_full_cpu_pool_is_named():
    full = _pool(cpuLimitMhz=20000, cpuUsedMhz=18500)
    got = _run({"readyPct": 12.0, "limitedPct": 6.0}, facts=full, host={"cpuPct": 50.0})
    assert _keys(got)[0] == ("pool_cpu", "strong") and "cpu_limit" not in dict(_keys(got))
    assert got[0]["evidence"] == "Bị limit giữ lại 6,0 % thời gian; resource pool RP-Web đang dùng 18.500 / 20.000 MHz" and "RP-Web" in got[0]["action"]
    both = dict(_keys(_run({"readyPct": 12.0, "limitedPct": 6.0}, facts={**full, "cpuLimitMhz": 2000}, host={"cpuPct": 50.0})))
    assert both["pool_cpu"] == "possible" and both["cpu_limit"] == "strong"                # its own limit is there too
    idle = _run({"readyPct": 12.0, "limitedPct": 6.0}, facts=_pool(cpuLimitMhz=20000, cpuUsedMhz=9000), host={"cpuPct": 50.0})
    assert "pool_cpu" not in dict(_keys(idle)) and "RP-Web đang dùng 9.000 / 20.000 MHz" in next(x for x in idle if x["key"] == "cpu_limit")["action"]
    none = _run({"readyPct": 12.0, "limitedPct": 6.0}, facts={"pools": []}, host={"cpuPct": 50.0})
    assert "đều không đặt CPU limit" in next(x for x in none if x["key"] == "cpu_limit")["action"]


def test_full_memory_pool_is_blamed_only_when_the_host_has_room():
    marks = {"balloonMB": 512.0, "balloonPolls": 3}
    full = _pool(memLimitMB=1000, memUsedMB=950)
    assert dict(_keys(_run(marks, facts=full, host={"balloonMB": 0.0})))["pool_ram"] == "strong"
    assert dict(_keys(_run(marks, facts=full, host={"balloonMB": 100.0})))["pool_ram"] == "possible"
    got = _keys(_run(marks, facts=_pool(memLimitMB=1000, memUsedMB=400), host={"balloonMB": 0.0}))
    assert "pool_ram" not in dict(got) and "ram" in dict(got)


# ---------------------------------------------------------------- before a change
def H(name, drs=True):
    return {"vcenterKey": "vct", "host": name, "cluster": "C1", "cores": 64, "ramGB": 1024, "clusterHa": True, "clusterDrs": drs}


def V(name, host, on=True):
    return {"vcenterKey": "vct", "vm": name, "host": host, "cluster": "C1", "ramGB": 8, "vcpu": 2, "isPoweredOn": on, "ipAddress": "10.0.0.1"}


def _placed(vms, rules=(), drs="fullyAutomated", **own):
    facts = {("vct", "vm", v["vm"]): {"stuck": [], **own.get(v["vm"], {})} for v in vms}
    return {**facts, ("vct", "cluster", "C1"): {"drs": True, "drsBehavior": drs, "rules": list(rules)}}


def _rule(kind, vms, hosts=(), on=True):
    return {"key": 1, "name": "R1", "kind": kind, "on": on, "vms": list(vms), "hosts": list(hosts)}


def _one(name="h1", names=None):
    return {"type": "host", "vcenterKey": "vct", "name": name, **({"names": names} if names else {})}


def _tied(target, hosts, vms, facts, health=None):
    return [(r["level"], r["text"]) for r in pc.stuck_vms(target, hosts, vms, health or {}, facts)]


HS = [H(f"h{i}") for i in range(1, 5)]


def test_nothing_ties_the_vms():
    vms = [V("a", "h1"), V("vCLS-1", "h1"), V("off", "h1", on=False)]
    assert _tied(_one(), HS, vms, _placed(vms[:1])) == []
    assert _tied({"type": "datastore", "vcenterKey": "vct", "name": "d"}, HS, vms, {}) == []


def test_devices_and_drs_mode():
    vms = [V("a", "h1"), V("b", "h1"), V("c", "h1")]
    got = _tied(_one(), HS, vms, _placed(vms, a={"stuck": ["pci"]}, b={"stuck": ["scsiPhysical"]}, c={"drsMode": "manual"}))
    assert [x[0] for x in got] == ["warn", "info", "info"] and "a (10.0.0.1)" in got[0][1] and "thủ công" in got[2][1]
    assert [x[0] for x in _tied(_one(), HS, vms, _placed(vms, drs="partiallyAutomated"))] == ["info"]
    unread = _tied(_one(), HS, vms, {})
    assert [x[0] for x in unread] == ["unknown", "unknown"]
    assert [x[0] for x in _tied(_one(), HS, vms, None)] == ["info"]                       # Proxmox / Nutanix


def test_apart_rule_in_a_wave_counts_every_host_that_is_out():
    vms = [V("a", "h1"), V("b", "h2"), V("c", "h3")]
    facts = _placed(vms, [_rule("apart", "abc")])
    assert _tied(_one(), HS, vms, facts) == []                                            # three VMs, three hosts left
    wave = _tied(_one(names=["h1", "h2"]), HS, vms, facts)                                # three VMs, two hosts left
    assert len(wave) == 1 and wave[0][0] == "warn" and "3 VM bật, còn 2 host" in wave[0][1]
    assert _tied({"type": "cluster", "vcenterKey": "vct", "name": "C1"}, HS, vms, facts) == []
    assert _tied({"type": "cluster", "vcenterKey": "vct", "name": "C1"}, HS[:3], vms, facts)[0][0] == "warn"
    assert _tied(_one(names=["h1", "h2"]), HS, vms, _placed(vms, [_rule("apart", "abc", on=False)])) == []
    reasons = rc.wave_capacity(HS[:2], HS, vms, {}, Policy(), facts)
    assert any("luật tách R1" in r["text"] and r["text"].startswith("Cluster ") for r in reasons)
    assert not any(r["kind"] == "stuck" for r in rc.wave_capacity(HS[:2], HS, vms, {}, Policy()))


def test_host_rules():
    vms = [V("a", "h1")]
    must = lambda *hosts, kind="must": _placed(vms, [_rule(kind, "a", hosts)])  # noqa: E731
    assert _tied(_one(), HS, vms, must("h1", "h2")) == []
    assert _tied(_one(), HS, vms, must("h1", "h2"), {("vct", "h2"): {"maintenance": True}})[0][0] == "warn"
    assert _tied(_one(), HS, vms, must("h2", "h3", "h4", kind="mustNot"))[0][0] == "warn"
    assert _tied(_one(), HS, vms, must("h1", kind="should"))[0][0] == "info"
    whole = {"type": "cluster", "vcenterKey": "vct", "name": "C1"}
    assert _tied(whole, HS, vms, must("h1"))[0][0] == "warn" and _tied(whole, HS, vms, must("h1", "h2")) == []
    assert all(r["level"] in LEVEL_RANK or r["level"] in ("info", "unknown") for r in pc.stuck_vms(_one(), HS, vms, {}, must("h1")))


# ---------------------------------------------------------------- cross checks
def _clusters(at=None, **facts):
    from test_correlation_rules import NOW as now
    rule = {"key": 7, "name": "tach-db", "kind": "apart", "on": True, "vms": ["ci11", "ci12"], "hosts": [], "broken": True,
            "since": to_iso_utc(now - dt.timedelta(hours=1)), "where": {"esx1": ["ci11", "ci12"]}, "crowded": False}
    return [{"vcenterKey": "vc1", "cluster": "PRD", "at": at or now, "facts": {"drs": True, "drsBehavior": "fullyAutomated", "rules": [rule], **facts}}]


def test_x08_broken_rule_after_half_an_hour():
    from test_correlation_rules import NOW as now
    c = ctx(clusters=_clusters(), vms=[{"vcenterKey": "vc1", "vm": "ci11", "ipAddress": "10.1.1.1"}])
    f = run("X08", c)
    assert [(x.level, x.subject) for x in f] == [("info", "vc1|PRD|7")] and f[0].detail[0]["value"] == "ci11 (10.1.1.1), ci12 (không có IP)"
    assert "đang tắt" in run("X08", ctx(clusters=_clusters(drs=False)))[0].title
    assert "không tự chuyển" in run("X08", ctx(clusters=_clusters(drsBehavior="manual")))[0].title
    c.clusters[0]["facts"]["rules"][0]["since"] = to_iso_utc(now - dt.timedelta(minutes=20))
    assert run("X08", c) == []
    assert run("X08", ctx(clusters=_clusters(now - dt.timedelta(hours=25)))) is None and run("X08", ctx()) is None
    lost = _clusters() + [{"vcenterKey": "vc1", "cluster": "DEV", "at": now, "facts": {}}]
    assert run("X08", ctx(clusters=lost)) is None                                         # one cluster not read: open findings stay


def test_x11_only_important_systems_and_x02_evidence():
    links, cis = _graph()
    for i in (11, 12, 13, 14):
        cis[i]["attrs"].update({"vcenterKey": "vc1", "cluster": "PRD"})
    s = {"code": "SYS-0001", "name": "Core", "criticality": 1, "hasOwner": True}
    c = ctx(links=links, cis=cis, systems={11: s, 12: s, 13: s, 14: {**s, "code": "SYS-0002", "criticality": 3}}, clusters=_clusters(),
            ha_off={("vc1", "ci11"), ("vc1", "ci14")})
    assert [(x.subject, x.level, x.ci_id) for x in run("X11", c)] == [("SYS-0001", "info", 11)]
    assert run("X02", c)[0].detail[-1] == {"source": "vCenter", "field": "luật tách VM", "value": "tach-db"}
    c.clusters[0]["facts"]["rules"][0]["on"] = False
    assert run("X02", c)[0].detail[-1]["value"] == "tach-db (đang tắt)"
    c.clusters[0]["facts"]["rules"] = []
    assert run("X02", c)[0].detail[-1]["value"] == "chưa có"
    assert run("X11", ctx(links=links, cis=cis, systems=c.systems)) is None
