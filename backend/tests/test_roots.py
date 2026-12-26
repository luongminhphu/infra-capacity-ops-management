"""TV-1: one resource pool behind many slow VMs (contention/roots)."""
import json

from app import data_access
from app.contention import advice, roots
from app.contention.models import ContentionState
from app.models import DatastoreState, HostPathState, StorageVolumeState, VmDatastoreState
from app.scope import OwnerScope
from tests.test_vm_advice import db, demo  # noqa: F401


def vm(cause=None, cluster="C"):
    return {"cluster": cluster, "causes": [{"key": cause}] if cause else []}


def pool(name="web", used=9_500, limit=10_000):
    return {"name": name, "cpuLimitMhz": limit, "cpuUsedMhz": used}


def world(slow, total, pools=None):
    keys = [("vc", f"v{i}") for i in range(total)]
    return {k: vm("pool_cpu" if i < slow else None) for i, k in enumerate(keys)}, {k: {"pools": pools or [pool()]} for k in keys}


def test_three_vms_and_a_fifth_of_the_pool():
    r, = roots.pools(*world(3, 15))
    assert (r["kind"], r["name"], r["cluster"], r["count"], r["vms"]) == ("pool_cpu", "web", "C", 3, ["v0", "v1", "v2"])
    assert "3 / 15 VM" in r["text"] and "9.500 / 10.000 MHz" in r["text"]
    assert roots.pools(*world(3, 16)) == [] and roots.pools(*world(2, 4)) == []


def test_the_pool_the_vm_names_is_the_root():
    r, = roots.pools(*world(4, 5, [pool("parent", 50_000, 100_000), pool("child")]))
    assert r["name"] == "child"
    vms, facts = world(4, 4)
    for i, k in enumerate(vms):                              # two pools of one name, told apart by their limit
        facts[k] = {"pools": [pool(limit=10_000 if i < 2 else 10_100)]}
    assert roots.pools(vms, facts) == []


def test_not_read_or_another_cause_is_no_root():
    vms, facts = world(4, 4)
    assert roots.pools(vms, {}) == [] and roots.pools({k: vm("host_cpu") for k in vms}, facts) == []
    assert roots.pools({k: vm("pool_ram") for k in vms}, facts) == []


def waiting(host="esx1", ds="DS1", at="unclear", **path):
    return {"cluster": "C", "host": host, "causes": [{"key": "storage"}],
            "hops": [{"waitMs": 30.0, "at": at, "dsKey": ds, "datastore": ds, "paths": {"up": 2, "total": 4, "dead": 2, "confirmed": True, "readAt": "2026-12-26T03:00:00Z", **path}}]}


def test_a_host_that_lost_paths_is_the_root():
    vms = {("vc", f"v{i}"): waiting(ds=f"DS{i % 2 + 1}") for i in range(3)}
    r, = roots.paths(vms)
    assert (r["kind"], r["name"], r["cluster"], r["vms"]) == ("paths", "esx1", "C", ["v0", "v1", "v2"])
    assert "3 VM trên host esx1" in r["text"] and "DS1 (còn 2/4 đường), DS2 (còn 2/4 đường)" in r["text"] and "đọc lúc 10:00 26/12" in r["text"] and "HBA" in r["action"]
    healthy = {("vc", "far"): waiting("esx2", up=4, dead=0)}         # DS1 is as slow where no path is lost: v0 and v2 no longer count
    assert roots.paths({**vms, **healthy}) == [] and roots.paths({**vms, ("vc", "far"): waiting("esx2", "DS9", up=4, dead=0)}) == [r]


def test_paths_are_not_blamed_without_grounds():
    def three(**kw):
        return {("vc", f"v{i}"): waiting(**kw) for i in range(3)}
    assert len(roots.paths(three())) == 1
    assert all(roots.paths(three(**kw)) == [] for kw in ({"at": "array"}, {"at": "qos"}, {"at": "clear"}, {"confirmed": False}, {"dead": 0}, {"up": 3, "dead": 1}))
    unread = {("vc", "far"): {**waiting("esx2"), "hops": [{**waiting()["hops"][0], "paths": None}]}}         # as slow on a host whose paths were not read
    assert roots.paths({**three(), **unread}) == []
    assert roots.paths(dict(list(three().items())[:2])) == []
    assert roots.paths({k: {**v, "causes": [{"key": "host_cpu"}]} for k, v in three().items()}) == []
    assert roots.paths({k: {**v, "hops": []} for k, v in three().items()}) == []


def test_demo_has_a_root_and_the_owner_filter_hides_it(demo):  # noqa: F811
    r, = advice.report(demo)["roots"]
    assert (r["kind"], r["name"], r["count"]) == ("pool_cpu", "RP-Web", 3) and advice.cluster_roots(demo, r["vcenterKey"], r["cluster"])[0] == [r]
    assert advice.report(demo, OwnerScope(owners=["a@b.vn"]))["roots"] == [] and advice.cluster_roots(demo, r["vcenterKey"], "no-such")[0] == []


def test_lost_paths_reach_the_page(demo):  # noqa: F811
    """From the stored rows (paths, LUN latency, VM datastores) to the root, without a double."""
    _r, vms, _m = data_access.get_latest_combined(demo, None)
    lost = {(p.vcenter_key, p.host) for p in demo.query(HostPathState) if '"dead": 2' in p.luns}
    on = {v["vm"]: v for v in vms if (v["vcenterKey"], v["host"]) in lost and v["isPoweredOn"]}
    assert len(on) >= 3
    demo.query(StorageVolumeState).delete()                              # no figure of the array: nothing else explains the wait
    for s in demo.query(ContentionState).filter(ContentionState.name.in_(on)):
        s.latency_ms = 30.0
    for s in demo.query(ContentionState).filter_by(kind="host"):
        if (s.vcenter_key, s.name) in lost:
            s.luns = json.dumps({k: [30.0, 0.1] for k in json.loads(s.luns)})
    ds = demo.query(DatastoreState).filter_by(vcenter_key="vc1", name="DS-PROD-CLUSTER-A-02").one()          # its LUN has one path of four left
    demo.query(VmDatastoreState).filter(VmDatastoreState.vm.in_(on)).delete()
    demo.add_all([VmDatastoreState(vcenter_key="vc1", vm=n, instance_uuid=v["instanceUuid"], ds_key=ds.ds_key, used_gb=10.0, captured_at=ds.captured_at) for n, v in on.items()])
    demo.commit()
    r = next(r for r in advice.report(demo)["roots"] if r["kind"] == "paths")
    assert (r["vcenterKey"], r["name"]) in lost and set(r["vms"]) == set(on) and "DS-PROD-CLUSTER-A-02 (còn 1/4 đường)" in r["text"]
    assert r in advice.cluster_roots(demo, "vc1", "PROD-CLUSTER-A")[0]
    far = next(v for v in vms if v["cluster"] == "PROD-CLUSTER-B" and v["isPoweredOn"])          # as slow from another cluster: neither place blames the paths
    demo.query(ContentionState).filter_by(vcenter_key="vc1", name=far["vm"]).one().latency_ms = 30.0
    host = demo.query(ContentionState).filter_by(vcenter_key="vc1", name=far["host"]).one()
    host.luns = json.dumps({lun: [30.0, 0.1] for s in demo.query(ContentionState).filter(ContentionState.name.in_([h for _vc, h in lost])) for lun in json.loads(s.luns)})
    demo.query(VmDatastoreState).filter_by(vm=far["vm"]).update({"ds_key": ds.ds_key})
    demo.commit()
    for got in (advice.report(demo)["roots"], advice.cluster_roots(demo, "vc1", "PROD-CLUSTER-A")[0]):
        assert "paths" not in [x["kind"] for x in got]
