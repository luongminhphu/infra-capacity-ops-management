import datetime as dt
import time

from app.capacity import Policy, evaluate_ha_headroom
from app.outage.calc import assumptions, parse_target, simulate

AT = dt.datetime(2026, 11, 29, 12, 0)
POL = Policy()


def host(name, vc="vc1", cl="c1", cores=32, ram=512, **kw):
    return {"host": name, "cluster": cl, "vcenterKey": vc, "cores": cores, "ramGB": ram, "status": "connected",
            "clusterHa": True, "platform": "vmware", **kw}


def vm(name, h, vcpu=4, ram=16, vc="vc1", cl="c1", ds="ds1", on=True, crit=None, disk=100, **kw):
    return {"vm": name, "vcenterKey": vc, "cluster": cl, "host": h, "isPoweredOn": on, "vcpu": vcpu, "ramGB": ram,
            "diskUsedGB": disk, "datastore": ds, "dsKey": ds, "ipAddress": "10.0.0." + name[-1:],
            "system": {"id": 1, "name": "S", "criticality": crit} if crit else None, **kw}


def ds(key, free=1000, vc="vc1", clusters=None, count=3):
    return {"vcenterKey": vc, "dsKey": key, "name": key, "freeGB": free, "hostCount": count, "clusters": clusters}


def run(hosts, vms, targets, datastores=None, **kw):
    kw.setdefault("backing", {})
    kw.setdefault("sites", {})
    kw.setdefault("units", {})
    kw.setdefault("images", {})
    policy = kw.pop("policy", POL)
    return simulate(hosts, vms, datastores if datastores is not None else [ds("ds1"), ds("ds2")], targets=targets,
                    policy=policy, at=AT, **kw)


def states(res):
    return {r["vm"]: r["state"] for r in res["vms"]}


H3 = [host("h1"), host("h2"), host("h3")]
T_H1 = [{"type": "host", "vcenterKey": "vc1", "name": "h1"}]


def full(t, policy="p"):
    return {"backupTime": t, "kind": "FULL", "cumulative": False, "kbytes": 10 * 1024 ** 2, "expiresAt": None,
            "storageUnits": None, "nbuKey": "n", "policy": policy, "schedule": "f"}


def test_parse_target():
    assert parse_target("datastore:vc1:ds:with:colon") == {"type": "datastore", "vcenterKey": "vc1", "name": "ds:with:colon"}
    assert parse_target("array:pure1") == {"type": "array", "key": "pure1"}
    assert parse_target("site:DC") == {"type": "site", "name": "DC"}


def test_ha_all_fit_and_priority_when_full():
    # survivors: 2 hosts x 32 cores x 2 HT x 6 = 768 vCPU cap. 3 VMs x 200 vCPU on h1
    vms = [vm("a1", "h1", vcpu=200, ram=10), vm("a2", "h1", vcpu=200, ram=10), vm("a3", "h1", vcpu=200, ram=10)]
    assert set(states(run(H3, vms, T_H1)).values()) == {"ha"}
    # h2 load 300 of 768: room for one 400-vCPU VM: criticality 1 wins, 4 waits
    vms = [vm("b0", "h2", vcpu=300, ram=10), vm("b1", "h1", vcpu=400, ram=10, crit=4), vm("b2", "h1", vcpu=400, ram=10, crit=1)]
    res = run(H3, vms, T_H1)
    assert states(res) == {"b2": "ha", "b1": "wait_repair"}
    assert res["vms"][1]["reason"].startswith("không đủ tài nguyên")


def test_matches_evaluate_ha_headroom():
    for n_vcpu, survives in ((300, True), (1600, False)):
        vms = [vm("a1", "h1", vcpu=n_vcpu, ram=100), vm("a2", "h2", vcpu=100, ram=100)]
        ev = evaluate_ha_headroom(H3, vms, POL)[0]
        assert ev["survives"] is survives
        got = set(states(run(H3, vms, T_H1)).values())
        assert (got == {"ha"}) is survives


def test_whole_cluster_dead_waits_repair():
    vms = [vm("a1", "h1"), vm("a2", "h2")]
    res = run(H3, vms, [{"type": "cluster", "vcenterKey": "vc1", "name": "c1"}])
    assert states(res) == {"a1": "wait_repair", "a2": "wait_repair"}


def test_not_connected_host_gives_no_capacity():
    hs = [host("h1"), host("h2", status="disconnected")]
    res = run(hs, [vm("a1", "h1")], T_H1)
    assert states(res) == {"a1": "wait_repair"}


def test_ha_none_nutanix_assumes_on():
    hs = [host("h1", clusterHa=None, platform="nutanix", vc="n1"), host("h2", clusterHa=None, platform="nutanix", vc="n1")]
    v = vm("a1", "h1", vc="n1", ds="d")
    res = run(hs, [v], [{"type": "host", "vcenterKey": "n1", "name": "h1"}], datastores=[ds("d", vc="n1")])
    assert states(res) == {"a1": "ha"} and assumptions(res["vms"])["haUnknown"] == 1
    hs2 = [dict(h, platform="vmware", vcenterKey="n1") for h in hs]
    res = run(hs2, [v], [{"type": "host", "vcenterKey": "n1", "name": "h1"}], datastores=[ds("d", vc="n1")])
    assert states(res) == {"a1": "wait_repair"}


def test_datastore_dead_restore_local_and_space():
    imgs = {"a1": [full(dt.datetime(2026, 11, 28))]}
    t = [{"type": "datastore", "vcenterKey": "vc1", "name": "ds1"}]
    res = run(H3, [vm("a1", "h1", disk=100)], t, images=imgs)
    r = res["vms"][0]
    assert r["state"] == "restore_local" and r["target"] == {"vcenterKey": "vc1", "cluster": "c1", "dsName": "ds2"}
    assert r["restorePoint"] == {"at": dt.datetime(2026, 11, 28), "readGB": 10.0, "assumed": True}
    res = run(H3, [vm("a1", "h1", disk=100)], t, images=imgs, datastores=[ds("ds1"), ds("ds2", free=50)])
    assert states(res) == {"a1": "wait_repair"}
    res = run(H3, [vm("a1", "h1", disk=100)], t)
    assert states(res) == {"a1": "lost"}


def test_array_dead_kills_its_datastores():
    res = run(H3, [vm("a1", "h1", ds="ds1"), vm("a2", "h2", ds="ds2")],
              [{"type": "array", "key": "pure1"}], backing={("vc1", "ds1"): "pure1", ("vc1", "ds2"): "pure1"})
    assert [d["dsKey"] for d in res["deadDatastores"]] == ["ds1", "ds2"] and res["deadArrays"] == ["pure1"]


def test_local_datastore_of_dead_host_dies():
    res = run(H3, [vm("a1", "h1", ds="loc")], T_H1, datastores=[ds("loc", count=1), ds("ds2")])
    assert res["deadDatastores"] == [{"vcenterKey": "vc1", "dsKey": "loc", "name": "loc"}]
    assert states(res) == {"a1": "lost"}


def dc_dr(extra_dr_vms=0, dr_cores=32):
    hs = [host("h1", vc="dc1", cl="x"), host("h2", vc="dc2", cl="y"), host("d1", vc="dr", cl="z", cores=dr_cores, ram=512)]
    dss = [ds("a", vc="dc1"), ds("b", vc="dc2"), ds("r", vc="dr", free=500)]
    sites = {"DC": {"vcenters": ["dc1", "dc2"], "drSite": "DR"}, "DR": {"vcenters": ["dr"], "drSite": None}}
    vms = [vm("v1", "h1", vc="dc1", cl="x", ds="a", crit=1, disk=300), vm("v2", "h2", vc="dc2", cl="y", ds="b", crit=2, disk=300)]
    imgs = {"v1": [full(dt.datetime(2026, 11, 28))], "v2": [full(dt.datetime(2026, 11, 28))]}
    return hs, vms, dss, sites, imgs


def test_site_dead_restore_dr_and_capacity():
    hs, vms, dss, sites, imgs = dc_dr()
    t = [{"type": "site", "name": "DC"}]
    res = run(hs, vms, t, datastores=dss, sites=sites, images=imgs, backing={("dc1", "a"): "pure", ("dc2", "b"): "pure"})
    assert states(res) == {"v1": "restore_dr", "v2": "wait_repair"}      # DR datastore has 500 GB: only one 300 GB VM
    assert res["deadArrays"] == ["pure"] and res["vms"][0]["target"]["cluster"] == "z"
    res = run(hs, vms, t + [{"type": "site", "name": "DR"}], datastores=dss, sites=sites, images=imgs)
    assert "restore_dr" not in states(res).values()


def test_array_not_dead_with_site_if_it_backs_other_vcenter():
    hs, vms, dss, sites, imgs = dc_dr()
    res = run(hs, vms, [{"type": "site", "name": "DC"}], datastores=dss, sites=sites, images=imgs,
              backing={("dc1", "a"): "pure", ("dr", "r"): "pure"})
    assert res["deadArrays"] == []


def test_units_and_chain():
    t = [{"type": "datastore", "vcenterKey": "vc1", "name": "ds1"}, {"type": "site", "name": "DC"}]
    sites = {"DC": {"vcenters": ["vc1"], "drSite": "DR"}, "DR": {"vcenters": ["vc9"], "drSite": None}}
    hs = H3 + [host("d1", vc="vc9", cl="z")]
    dss = [ds("ds1"), ds("r", vc="vc9")]
    units = {("n", "dcu"): {"location": "site", "site": "DC"}, ("n", "off"): {"location": "offsite"}}
    both = dict(full(dt.datetime(2026, 11, 28)), storageUnits=[["dcu", None], ["off", None]])
    only_dc = dict(full(dt.datetime(2026, 11, 28)), storageUnits=[["dcu", None]])
    args = dict(datastores=dss, sites=sites, units=units)
    res = run(hs, [vm("a1", "h1")], t, images={"a1": [both]}, **args)
    assert res["vms"][0]["state"] == "restore_dr" and res["vms"][0]["restorePoint"]["assumed"] is False
    assert res["deadUnits"] == [("n", "dcu")]
    assert states(run(hs, [vm("a1", "h1")], t, images={"a1": [only_dc]}, **args)) == {"a1": "lost"}
    # incr alive but its full gone -> falls back to the older full, or lost
    old = dict(full(dt.datetime(2026, 11, 20)), storageUnits=[["off", None]])
    new_full = dict(full(dt.datetime(2026, 11, 27)), storageUnits=[["dcu", None]])
    inc = dict(full(dt.datetime(2026, 11, 28)), kind="INCR", kbytes=1024 ** 2, storageUnits=[["off", None]])
    res = run(hs, [vm("a1", "h1")], t, images={"a1": [old, new_full, inc]}, **args)
    assert res["vms"][0]["restorePoint"]["at"] == dt.datetime(2026, 11, 20)
    assert states(run(hs, [vm("a1", "h1")], t, images={"a1": [new_full, inc]}, **args)) == {"a1": "lost"}


def test_unit_expiry_and_empty_units_assumed():
    t = [{"type": "datastore", "vcenterKey": "vc1", "name": "ds1"}]
    expired = dict(full(dt.datetime(2026, 11, 28)), storageUnits=[["u", "2026-11-29T00:00:00"]])
    assert states(run(H3, [vm("a1", "h1")], t, images={"a1": [expired]})) == {"a1": "lost"}
    for su in (None, []):
        res = run(H3, [vm("a1", "h1")], t, images={"a1": [dict(full(dt.datetime(2026, 11, 28)), storageUnits=su)]})
        assert res["vms"][0]["restorePoint"]["assumed"] is True and assumptions(res["vms"])["imagesNoUnitInfo"] == 1


def test_ambiguous_client_is_lost():
    hs = H3 + [host("x1", vc="vc2", cl="q")]
    vms = [vm("web1", "h1", ipAddress=None), vm("web1", "x1", vc="vc2", cl="q", ipAddress=None)]
    vms[0]["ipAddress"] = vms[1]["ipAddress"] = None
    t = [{"type": "datastore", "vcenterKey": "vc1", "name": "ds1"}]
    res = run(hs, vms, t, images={"web1": [full(dt.datetime(2026, 11, 28))]}, datastores=[ds("ds1"), ds("ds2"), ds("ds1", vc="vc2")])
    r = res["vms"][0]
    assert (r["state"], r["ambiguous"]) == ("lost", True) and len(res["vms"]) == 1


def _amb_run(on2):
    hs = H3 + [host("x1", vc="vc2", cl="q")]
    vms = [vm("web1", "h1", ipAddress=None), vm("web1", "x1", vc="vc2", cl="q", on=on2, ipAddress=None)]
    t = [{"type": "datastore", "vcenterKey": "vc1", "name": "ds1"}]
    return run(hs, vms, t, images={"web1": [full(dt.datetime(2026, 11, 28))]}, datastores=[ds("ds1"), ds("ds2"), ds("ds1", vc="vc2")])


def test_powered_off_same_name_vm_is_not_ambiguous():
    r = _amb_run(False)["vms"][0]
    assert r["ambiguous"] is False and r["state"] != "lost"


def test_two_powered_on_same_name_vms_are_ambiguous():
    r = _amb_run(True)["vms"][0]
    assert (r["state"], r["ambiguous"]) == ("lost", True)


def test_data_only_and_unknown_datastore():
    vms = [vm("a1", "h2", ds="ds1", on=False), vm("a2", "h2", ds=None), vm("a3", "h2", ds="ds2")]
    vms[1]["dsKey"] = None
    res = run(H3, vms, [{"type": "datastore", "vcenterKey": "vc1", "name": "ds1"}])
    assert [r["vm"] for r in res["dataOnly"]] == ["a1"] and [r["vm"] for r in res["unknownDatastore"]] == ["a2"]
    assert res["vms"] == []


T_DS1 = [{"type": "datastore", "vcenterKey": "vc1", "name": "ds1"}]
IMG = {"a1": [full(dt.datetime(2026, 11, 28))]}


def test_same_name_vms_same_vcenter_do_not_collide():
    vms = [vm("a1", "h1", instanceUuid="u2"), vm("a1", "h1", instanceUuid="u1")]
    assert states(run(H3, vms, T_H1)) == {"a1": "ha"} and len(run(H3, vms, T_H1)["vms"]) == 2
    res = run(H3, vms, T_DS1, images=IMG)                     # same client key, two different VMs -> ambiguous
    assert [(r["state"], r["ambiguous"]) for r in res["vms"]] == [("lost", True)] * 2 and assumptions(res["vms"])["ambiguousClients"] == 2


def test_local_datastore_needs_clusters_or_shared():
    t = T_DS1
    for dss, st in (([ds("ds1"), ds("ds2", count=1)], "wait_repair"),            # local, cluster unknown
                    ([ds("ds1"), ds("ds2", count=1, clusters=["c1"])], "restore_local"),
                    ([ds("ds1"), ds("ds2", count=0, clusters=["c1"])], "wait_repair"),    # no host sees it
                    ([ds("ds1"), ds("ds2", clusters=["c9"])], "wait_repair")):             # other cluster only
        assert states(run(H3, [vm("a1", "h1")], t, images=IMG, datastores=dss)) == {"a1": st}


def test_dead_vcenter_vm_with_unknown_datastore_is_restored():
    hs, vms, dss, sites, imgs = dc_dr()
    vms[0]["dsKey"] = None
    res = run(hs, vms, [{"type": "vcenter", "vcenterKey": "dc1"}, {"type": "vcenter", "vcenterKey": "dc2"}],
              datastores=dss, sites=sites, images=imgs)
    assert states(res) == {"v1": "restore_dr", "v2": "wait_repair"} and res["unknownDatastore"] == []
    # a vCenter without any dead datastore: its unknown-datastore VM is not flagged; with one dead datastore it is
    res = run(hs, vms, [{"type": "vcenter", "vcenterKey": "dc2"}], datastores=dss, sites=sites, images=imgs)
    assert res["unknownDatastore"] == [] and states(res) == {"v2": "restore_local"}
    res = run(hs, vms, [{"type": "datastore", "vcenterKey": "dc1", "name": "a"}], datastores=dss, sites=sites, images=imgs)
    assert [r["vm"] for r in res["unknownDatastore"]] == ["v1"] and res["vms"] == []


def test_site_dead_through_vcenter_targets_any_order():
    hs, vms, dss, sites, imgs = dc_dr()
    back = {("dc1", "a"): "pure", ("dc2", "b"): "pure"}
    ts = [{"type": "vcenter", "vcenterKey": "dc1"}, {"type": "vcenter", "vcenterKey": "dc2"}]
    a = run(hs, vms, ts, datastores=dss, sites=sites, images=imgs, backing=back)
    b = run(hs, vms, ts[::-1], datastores=dss, sites=sites, images=imgs, backing=back)
    assert a == b and a["deadArrays"] == ["pure"] and states(a) == {"v1": "restore_dr", "v2": "wait_repair"}
    ts2 = [{"type": "host", "vcenterKey": "dc1", "name": "h1"}, {"type": "site", "name": "DC"}]
    assert run(hs, vms, ts2, datastores=dss, sites=sites, images=imgs) == run(hs, vms, ts2[::-1], datastores=dss, sites=sites, images=imgs)
    one = run(hs, vms, ts[:1], datastores=dss, sites=sites, images=imgs, backing=back)
    assert one["deadArrays"] == []                                # site DC still half alive


def test_image_after_outage_moment_ignored():
    future = full(AT + dt.timedelta(days=1))
    res = run(H3, [vm("a1", "h1")], T_DS1, images={"a1": [full(dt.datetime(2026, 11, 28)), future]})
    assert res["vms"][0]["restorePoint"]["at"] == dt.datetime(2026, 11, 28)
    assert states(run(H3, [vm("a1", "h1")], T_DS1, images={"a1": [future]})) == {"a1": "lost"}
    iso = dict(full("2026-11-28T00:00:00Z"))                      # string backupTime is normalised like expiresAt
    assert run(H3, [vm("a1", "h1")], T_DS1, images={"a1": [iso]})["vms"][0]["restorePoint"]["at"] == dt.datetime(2026, 11, 28)


def test_ha_parity_ram_bound_ht1_and_powered_off_vm():
    pol = Policy(cpu_overcommit_max=6.0, ram_overcommit_max=1.0, ht_factor=1.0)     # survivors: 64 cores x 6 = 384 vCPU, 1024 GB
    for ram2, survives in ((400, True), (500, False)):
        vms = [vm("a1", "h1", vcpu=100, ram=600), vm("a2", "h2", vcpu=100, ram=ram2),
               vm("a3", "h3", vcpu=500, ram=5000, on=False)]                       # powered off: counts nowhere
        ev = evaluate_ha_headroom(H3, vms, pol)[0]
        assert ev["survives"] is survives and ev["largestHost"] == "h1"
        assert (set(states(run(H3, vms, T_H1, policy=pol)).values()) == {"ha"}) is survives


def test_ha_uses_room_restore_would_need():
    hs = [host("h1"), host("h2")]
    ha = vm("a1", "h1", vcpu=2, ram=400, ds="ds2", crit=1)
    rs = vm("a2", "h2", vcpu=2, ram=200, ds="ds1")
    t = T_H1 + T_DS1
    res = run(hs, [ha, rs], t, images={"a2": [full(dt.datetime(2026, 11, 28))]})   # 512 GB RAM: 400 + 200 does not fit
    assert states(res) == {"a1": "ha", "a2": "wait_repair"}
    res = run(hs, [dict(ha, ramGB=300), rs], t, images={"a2": [full(dt.datetime(2026, 11, 28))]})
    assert states(res) == {"a1": "ha", "a2": "restore_local"}


def test_restore_never_crosses_platform():
    hs = [host("h1"), host("n1", vc="vc2", cl="nx", platform="nutanix")]
    sites = {"S": {"vcenters": ["vc1", "vc2"], "drSite": None}}
    dss = [ds("ds1"), ds("x", vc="vc2")]
    assert states(run(hs, [vm("a1", "h1")], T_DS1, images=IMG, datastores=dss, sites=sites)) == {"a1": "wait_repair"}
    hs[1]["platform"] = "vmware"
    res = run(hs, [vm("a1", "h1")], T_DS1, images=IMG, datastores=dss, sites=sites)
    assert res["vms"][0]["target"] == {"vcenterKey": "vc2", "cluster": "nx", "dsName": "x"}


def test_edges_overcommit_zero_disk_zero_unknown_target_standalone():
    assert states(run(H3, [vm("a1", "h1")], T_H1, policy=Policy(cpu_overcommit_max=0))) == {"a1": "wait_repair"}
    assert states(run(H3, [vm("a1", "h1")], T_H1, policy=Policy(ram_overcommit_max=0))) == {"a1": "wait_repair"}
    for free, st in ((0.5, "wait_repair"), (1, "restore_local")):                  # unknown / zero disk still needs 1 GB
        res = run(H3, [vm("a1", "h1", disk=0)], T_DS1, images=IMG, datastores=[ds("ds1"), ds("ds2", free=free)])
        assert states(res) == {"a1": st}
    res = run(H3, [vm("a1", "h1")], [{"type": "datastore", "vcenterKey": "vc1", "name": "nope"}])
    assert res["unknownTargets"] == [{"type": "datastore", "vcenterKey": "vc1", "name": "nope"}] and res["deadDatastores"] == []
    assert states(run([host("h1", cl=None)], [vm("a1", "h1", cl=None)], T_DS1, images=IMG)) == {"a1": "wait_repair"}   # standalone host
    assert run(H3, [], [{"type": "host", "vcenterKey": "vc1", "name": "h1"}])["unknownTargets"] == []


def test_performance_3000_vms_dr_10_clusters_x_100_datastores():
    hs = [host(f"s{c}-{i}", vc="a", cl=f"s{c}") for c in range(10) for i in range(5)]
    hs += [host(f"r{c}-{i}", vc="d", cl=f"r{c}", cores=1000, ram=100000) for c in range(10) for i in range(5)]
    dss = [ds(f"s{c}", vc="a", clusters=[f"s{c}"]) for c in range(10)]
    dss += [ds(f"d{c}-{i}", vc="d", free=100000, clusters=[f"r{c}"]) for c in range(10) for i in range(100)]
    vms, imgs = [], {}
    base = dt.datetime(2026, 11, 1)
    for i in range(3000):
        n = f"v{i:04d}"
        vms.append(vm(n, f"s{i % 10}-0", vc="a", cl=f"s{i % 10}", ds=f"s{i % 10}", disk=10, ipAddress=f"10.1.{i // 250}.{i % 250}"))
        imgs[n] = [dict(full(base + dt.timedelta(days=d)), kind="FULL" if d == 0 else "INCR", kbytes=1024 ** 2) for d in range(28)]
        imgs[n] += [dict(full(base + dt.timedelta(days=d, hours=1)), kind="INCR", kbytes=1024 ** 2) for d in range(2)]
    sites = {"A": {"vcenters": ["a"], "drSite": "D"}, "D": {"vcenters": ["d"], "drSite": None}}
    t0 = time.perf_counter()
    res = run(hs, vms, [{"type": "site", "name": "A"}], datastores=dss, sites=sites, images=imgs)
    took = time.perf_counter() - t0
    print(f"outage simulate 3000 VMs: {took:.2f}s")
    assert len(res["vms"]) == 3000 and set(states(res).values()) == {"restore_dr"}
    assert took < 3


# ---------------------------------------------------------------- assess
from app.outage.calc import assess  # noqa: E402


def _row(name, state, sid=1, crit=1, rp=None, vc="vc1", cl="c1", sysname="S"):
    return {"vm": name, "vcenterKey": vc, "cluster": cl, "state": state, "system": sysname if sid else None, "systemId": sid,
            "criticality": crit if sid else None, "restorePoint": rp}


def _sim(rows):
    return {"vms": rows, "assumptions": {"x": 1}}


def _rp(hours, gb=100, assumed=False):
    return {"at": AT - dt.timedelta(hours=hours), "readGB": gb, "assumed": assumed}


def test_assess_restore_queue_ha_and_repair():
    rows = [_row(f"r{i}", "restore_local", rp=_rp(2)) for i in range(4)] + [_row("h", "ha"), _row("w", "wait_repair"), _row("l", "lost")]
    a = assess(_sim(rows), AT, {"restoreMBps": 200, "streams": 2})
    done = {r["vm"]: r["doneMin"] for r in a["vms"]}
    assert [round(done[f"r{i}"], 1) for i in range(4)] == [13.5, 13.5, 22.1, 22.1]      # 8.53 + 5, 17.07 + 5
    assert done["h"] == 5 and a["vms"][4]["dataLossHours"] == 0 and a["vms"][4]["lostData"] is False
    assert done["w"] == 72 * 60 and done["l"] is None
    lost = a["vms"][6]
    assert lost["lostData"] and lost["downHours"] == 72
    assert round(a["vms"][0]["dataLossHours"], 1) == 2.0
    # a lost VM has no number: its system must not read "0 hours of data lost"
    [lost_sys] = assess(_sim([_row("h", "ha"), _row("l", "lost")]), AT)["systems"]
    assert lost_sys["dataLossHours"] is None and "VM mất hẳn: 1" in lost_sys["reasons"]


def test_assess_rto_rpo_sla_single_level():
    def lv(rows, **kw):
        return assess(_sim(rows), AT, {"restoreMBps": 1e9, "haRestartMin": 0, **kw.pop("p", {})}, **kw)["systems"][0]
    ok = lv([_row("a", "ha")])                                      # 5 min vs RTO 4 h
    assert ok["level"] == "ok" and ok["reasons"] == []
    bad = lv([_row("a", "ha")], p={"haRestartMin": 6 * 60})         # 6 h vs 4 h
    assert bad["level"] == "bad" and bad["reasons"] == ["Vượt RTO: 6 giờ / mục tiêu 4 giờ"]
    crit = lv([_row("a", "ha")], p={"haRestartMin": 9.5 * 60})
    assert crit["level"] == "crit" and crit["reasons"] == ["Vượt RTO: 9,5 giờ / mục tiêu 4 giờ"]
    rpo_bad = lv([_row("a", "restore_dr", rp=_rp(30, 0))])         # 30 h vs 24 h
    assert rpo_bad["level"] == "bad" and rpo_bad["reasons"] == ["Mất dữ liệu 30 giờ / RPO 24 giờ"]
    assert lv([_row("a", "restore_dr", rp=_rp(50, 0))])["level"] == "crit"
    assert lv([_row("a", "restore_dr", rp=_rp(1, 0, assumed=True))])["level"] == "warn"
    s = {1: {"target": 99.9, "usedMin": 0, "monthMin": 43800}}      # budget 43.8 min
    assert lv([_row("a", "ha")], p={"haRestartMin": 30}, sla=s)["level"] == "ok"
    br = lv([_row("a", "ha")], p={"haRestartMin": 50}, sla=s)
    assert br["slaBreached"] and br["level"] == "crit" and "Vỡ SLA tháng" in br["reasons"]
    s[1]["usedMin"] = 20
    assert lv([_row("a", "ha")], p={"haRestartMin": 30}, sla=s)["slaBreached"]
    m = lv([_row("a", "ha"), _row("b", "lost")], drills={1: 90})
    assert m["level"] == "crit" and "VM mất hẳn: 1" in m["reasons"] and m["drillRtoMin"] == 90


def test_assess_cost_and_unowned():
    rows = [_row("a", "ha"), _row("n", "ha", sid=None), _row("c", "ha")]
    a = assess(_sim(rows), AT, {"haRestartMin": 600}, costs={("vc1", "a"): 7_300_000, ("vc1", "n"): 730})
    assert [r["cost"] for r in a["vms"]] == [100_000, 10, 0]        # 10 h of 730 h
    assert a["kpi"]["totalCost"] == 100_010 and a["kpi"]["costMissing"] == 1
    un = next(x for x in a["systems"] if x["systemId"] is None)
    assert un["system"] == "Chưa có owner" and un["level"] == "ok" and un["reasons"] == [] and not un["overRto"]
    assert a["kpi"]["systemLevels"]["crit"] == 1 and a["kpi"]["vmStates"]["ha"] == 3


def test_unowned_group_uses_default_level_3_rto():
    a = assess(_sim([_row("n", "wait_repair", sid=None)]), AT)          # down 72 h vs RTO 24 h of level 3
    un = a["systems"][0]
    assert un["level"] == "crit" and un["overRto"] is True
    assert un["reasons"][0] == "Vượt RTO: 72 giờ / mục tiêu 24 giờ (mặc định mức 3)"
    assert a["kpi"]["systemLevels"]["crit"] == 1


def test_assess_timeline_and_scenario():
    rows = [_row("a", "ha"), _row("b", "restore_dr", rp=_rp(1)), _row("w", "wait_repair"), _row("l", "lost", sid=2, crit=3)]
    a = assess(_sim(rows), AT, {"streams": 1})
    tl = a["timeline"]
    assert tl[0] == {"minute": 0.0, "label": "Sự cố", "running": 0}
    assert [t["running"] for t in tl] == sorted(t["running"] for t in tl) and tl[-1]["running"] == 3
    assert tl[-1]["minute"] == 72 * 60 and a["kpi"]["recoveryHours"] == 72
    assert [s["step"] for s in a["scenario"]] == [1, 2, 3, 4]
    assert a["scenario"][0]["task"] == "HA khởi động lại 1 VM trên cụm c1"
    many = [_row(f"v{i}", "restore_local", sid=i + 1, crit=3, rp=_rp(1, 1), sysname=f"S{i}") for i in range(40)]
    sc = assess(_sim(many), AT)["scenario"]
    assert len(sc) == 30 and sc[-1]["task"] == "và 11 nhóm còn lại"


# ---------------------------------------------------------------- assess_vms / summarize (owner filter must not shorten the queue)
def test_filtered_summary_keeps_per_vm_times_and_assumptions():
    from app.outage.calc import assess_vms, summarize
    rows = [{**_row(f"r{i}", "restore_local", sid=1 + i % 2, rp=_rp(2, assumed=i == 0)), "noUnitInfo": int(i == 0),
             "unknownUnits": [["n", "stu-a"]] if i == 0 else []} for i in range(4)]
    rows.append({**_row("h", "ha", sid=2), "haUnknown": True})
    full = assess_vms(_sim(rows), AT, {"restoreMBps": 200, "streams": 1})
    mine = [r for r in full if r["systemId"] == 2]                                   # r1, r3, h: the queue was shared with system 1
    assert [round(r["doneMin"], 1) for r in mine] == [22.1, 39.1, 5.0]               # 2 x 8,53 + 5 / 4 x 8,53 + 5 / HA 5
    a_full, a_mine = summarize(full, AT)["kpi"]["assumptions"], summarize(mine, AT)["kpi"]["assumptions"]
    assert a_full == {"assumedRestorePoints": 1, "imagesNoUnitInfo": 1, "unitsUnknownLocation": 1, "haUnknown": 1, "ambiguousClients": 0}
    assert a_mine == {"assumedRestorePoints": 0, "imagesNoUnitInfo": 0, "unitsUnknownLocation": 0, "haUnknown": 1, "ambiguousClients": 0}
    assert summarize(mine, AT)["kpi"]["vmStates"]["restore_local"] == 2
