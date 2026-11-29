import datetime as dt

from app.capacity import Policy, evaluate_ha_headroom
from app.outage.calc import parse_target, simulate

AT = dt.datetime(2026, 11, 29, 12, 0)
POL = Policy()


def host(name, vc="vc1", cl="c1", cores=32, ram=512, **kw):
    return {"host": name, "cluster": cl, "vcenterKey": vc, "cores": cores, "ramGB": ram, "status": "connected",
            "clusterHa": True, "platform": "vmware", **kw}


def vm(name, h, vcpu=4, ram=16, vc="vc1", cl="c1", ds="ds1", on=True, crit=None, disk=100, **kw):
    return {"vm": name, "vcenterKey": vc, "cluster": cl, "host": h, "isPoweredOn": on, "vcpu": vcpu, "ramGB": ram,
            "diskUsedGB": disk, "datastore": ds, "dsKey": ds, "ipAddress": "10.0.0." + name[-1:],
            "system": {"id": 1, "name": "S", "criticality": crit} if crit else None, **kw}


def ds(key, free=1000, vc="vc1", hosts=None, count=3):
    return {"vcenterKey": vc, "dsKey": key, "name": key, "freeGB": free, "hostCount": count, "hosts": hosts}


def run(hosts, vms, targets, datastores=None, **kw):
    kw.setdefault("backing", {})
    kw.setdefault("sites", {})
    kw.setdefault("units", {})
    kw.setdefault("images", {})
    return simulate(hosts, vms, datastores if datastores is not None else [ds("ds1"), ds("ds2")], targets=targets,
                    policy=POL, at=AT, **kw)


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
    assert states(res) == {"a1": "ha"} and res["assumptions"]["haUnknown"] == 1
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
    res = run(H3, [vm("a1", "h1", ds="loc")], T_H1, datastores=[ds("loc", hosts=["h1"], count=1), ds("ds2")])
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
        assert res["vms"][0]["restorePoint"]["assumed"] is True and res["assumptions"]["imagesNoUnitInfo"] == 1


def test_ambiguous_client_is_lost():
    hs = H3 + [host("x1", vc="vc2", cl="q")]
    vms = [vm("web1", "h1", ipAddress=None), vm("web1", "x1", vc="vc2", cl="q", ipAddress=None)]
    vms[0]["ipAddress"] = vms[1]["ipAddress"] = None
    t = [{"type": "datastore", "vcenterKey": "vc1", "name": "ds1"}]
    res = run(hs, vms, t, images={"web1": [full(dt.datetime(2026, 11, 28))]}, datastores=[ds("ds1"), ds("ds2"), ds("ds1", vc="vc2")])
    r = res["vms"][0]
    assert (r["state"], r["ambiguous"]) == ("lost", True) and len(res["vms"]) == 1


def test_data_only_and_unknown_datastore():
    vms = [vm("a1", "h2", ds="ds1", on=False), vm("a2", "h2", ds=None), vm("a3", "h2", ds="ds2")]
    vms[1]["dsKey"] = None
    res = run(H3, vms, [{"type": "datastore", "vcenterKey": "vc1", "name": "ds1"}])
    assert [r["vm"] for r in res["dataOnly"]] == ["a1"] and [r["vm"] for r in res["unknownDatastore"]] == ["a2"]
    assert res["vms"] == []
