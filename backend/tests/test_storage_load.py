"""LK-3: which VM loads a volume (storage/chain.py `_loads`), the NFS verdict per VM, and the history of a volume."""
import datetime as dt
import json

from app import infra, metrics, orphans
from app.contention import diagnose
from app.contention.models import ContentionState
from app.models import DatastoreState, DsTopVm, MetricPoint, MetricRollup, StorageVolumeState, VmDatastoreState
from app.storage import StorageConfig, chain, collector
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)
from test_storage_chain import NOW, PURE, _ds, world  # noqa: F401


def _load(db, vm, ds, iops, mbps=0.0, ms=None, at=NOW, vc="vc1"):
    r = db.query(VmDatastoreState).filter_by(vcenter_key=vc, vm=vm, ds_key=ds).first()
    if r is None:
        r = VmDatastoreState(vcenter_key=vc, vm=vm, instance_uuid=f"u-{vm}", ds_key=ds)
        db.add(r)
    r.iops, r.mbps, r.latency_ms, r.captured_at = iops, mbps, ms, at
    db.commit()


def _aff(db, *a):
    got = chain.affected(db, *a, now=NOW)
    return got, {r["vm"]: r for r in got["vms"]}


def test_two_shares_never_mixed(db, world):  # noqa: F811
    _load(db, "app", "d2", 300, 10)
    _load(db, "web", "d2", 100, 90)
    got, vms = _aff(db, "na1", "svm", "/vol/fv1/lun0")
    assert [(vms[n]["iopsPct"], vms[n]["mbpsPct"]) for n in ("app", "web")] == [(75.0, 10.0), (25.0, 90.0)]
    assert (got["load"]["iops"], got["load"]["mbps"], got["load"]["measured"], got["load"]["on"]) == (400, 100, 2, 2)
    assert (got["load"]["top"]["vm"], got["load"]["top"]["ip"], got["load"]["top"]["text"]) == ("web", "10.1.0.2", "chiếm 90 % MB/s đo được của các VM trên volume")
    _load(db, "web", "d2", 100, 30)                                       # 40 MB/s and 400 IOPS in all: too little to name anyone
    assert _aff(db, "na1", "svm", "/vol/fv1/lun0")[0]["load"]["top"] is None


def test_nobody_is_named_without_enough_vms_measured(db, world):  # noqa: F811
    _load(db, "app", "d2", 6000)
    assert _aff(db, "na1", "svm", "fv1")[0]["load"]["top"] is None                    # 1 of 2 measured
    _load(db, "web", "d2", 10)
    assert _aff(db, "na1", "svm", "fv1")[0]["load"]["top"]["vm"] == "app"
    world[1]["isPoweredOn"] = False                                                   # alone on the volume: nothing to compare
    assert (_aff(db, "na1", "svm", "fv1")[0]["load"]["on"], _aff(db, "na1", "svm", "fv1")[0]["load"]["top"]) == (1, None)
    _load(db, "big", "d3", 9000)
    _load(db, "app", "d3", 100)
    assert _aff(db, "fa1", "", "prod-02")[0]["load"]["top"] is None                   # two extents: which volume took the commands is unknown


def test_shared_volume_adds_vcenters_and_a_stopped_one_is_not_measured(db, world):  # noqa: F811
    other = _ds("d9", "DS2-B", [json.loads(db.query(DatastoreState).filter_by(ds_key="d2").one().backing)["naa"][0]])
    other.vcenter_key = "vc2"
    db.add(other)
    world.append({**world[0], "vm": "far", "vcenterKey": "vc2", "instanceUuid": "u-far", "datastore": "DS2-B"})
    for vm, ds, vc, n in (("app", "d2", "vc1", 1000), ("web", "d2", "vc1", 1000), ("far", "d9", "vc2", 6000)):
        _load(db, vm, ds, n, vc=vc)
    got, vms = _aff(db, "na1", "svm", "/vol/fv1/lun0")
    assert got["load"]["iops"] == 8000 and vms["far"]["iopsPct"] == 75.0 and got["load"]["top"]["vm"] == "far"
    _load(db, "far", "d9", 6000, vc="vc2", at=NOW - dt.timedelta(hours=6))
    got, vms = _aff(db, "na1", "svm", "/vol/fv1/lun0")
    assert (got["load"]["iops"], got["load"]["measured"], got["load"]["on"], vms["far"]["iops"], got["load"]["top"]) == (2000, 2, 3, None, None)
    _load(db, "app", "d2", 1000, at=NOW - dt.timedelta(hours=9))
    _load(db, "web", "d2", 1000, at=NOW - dt.timedelta(hours=9))
    assert _aff(db, "na1", "svm", "/vol/fv1/lun0")[0]["load"]["iops"] is None         # everything old: no figure rather than an old one


def _pusher(db, world, vm):
    path = chain.hops(db, world, inventory=world, now=NOW)
    return next(h for h in path[("vc1", f"u-{vm}")] if h["datastore"] == "DS1")


def test_the_loading_vm_is_named_in_what_to_do(db, world):  # noqa: F811
    db.add(VmDatastoreState(vcenter_key="vc1", vm="web", instance_uuid="u-web", ds_key="d1", captured_at=NOW))
    db.query(StorageVolumeState).filter_by(name="prod-01").one().iops = 6000
    _load(db, "app", "d1", 500)
    _load(db, "web", "d1", 4500)
    h = _pusher(db, world, "app")
    assert h["at"] == "array" and h["pusher"] == "Xem trước tải của VM web (10.1.0.2): chiếm 90 % IOPS đo được của các VM trên volume"
    assert diagnose.storage_actions(h) == f"Chậm tại mảng: kiểm tra tải của volume và của mảng. {h['pusher']}."
    row = next(r for r in chain.path_map(db, world, world, now=NOW)["rows"] if r["vm"] == "app")
    assert row["action"].endswith(f"{h['pusher']}.") and (row["iops"], row["mbps"]) == (500, 0)
    assert _pusher(db, world, "web")["pusher"].startswith("Tải của chính VM này trước: chiếm 90 %")
    db.query(StorageVolumeState).filter_by(name="prod-01").one().iops = 10000        # the VMs are half of what the array counts
    assert _pusher(db, world, "app")["pusher"] is None
    assert _aff(db, "fa1", "", "prod-01")[0]["load"]["top"]["vm"] == "web"            # still shown next to the array's figure
    first = db.query(StorageVolumeState).filter_by(name="prod-01").one()
    first.iops = 4000
    db.add(StorageVolumeState(source_key="na1", container="pod", name="prod-01", kind="volume", naa=first.naa, iops=4000, latency_ms=1.0, captured_at=NOW))      # stretched:
    db.commit()
    assert _pusher(db, world, "app")["pusher"] is None                                # 5,000 of the VMs against 8,000 of the two arrays
    assert _aff(db, "fa1", "", "prod-01")[0]["volume"]["copies"] == 2
    db.query(StorageVolumeState).filter_by(container="pod").delete()
    db.query(ContentionState).filter_by(kind="host").one().luns = json.dumps({"624a9370aa": [3.0, 9.0]})
    db.query(StorageVolumeState).filter_by(name="prod-01").one().iops = 5000
    assert _pusher(db, world, "app")["at"] == "esxi" and _pusher(db, world, "app")["pusher"] is None       # queued in the host: not the array's load


def test_nfs_is_judged_by_what_each_vm_waits(db, world):  # noqa: F811
    db.query(VmDatastoreState).filter_by(vm="web", ds_key="d2").delete()
    _load(db, "web", "d4", 100, ms=30.0)
    _load(db, "app", "d4", 100, ms=2.0)
    vol = db.query(StorageVolumeState).filter_by(name="nfs1").one()
    vol.latency_ms = 25.0
    db.add(ContentionState(vcenter_key="vc1", kind="vm", name="web", latency_ms=30.0, captured_at=NOW))
    db.commit()

    def nfs(vm):
        return next(h for h in chain.hops(db, world, now=NOW)[("vc1", f"u-{vm}")] if h["datastore"] == "NFS1")
    assert (nfs("web")["at"], nfs("web")["vmMs"], nfs("web")["deviceMs"], nfs("web")["queueMs"]) == ("array", 30.0, None, None)
    assert nfs("web")["text"] == "VM thấy 30,0 ms, mảng tự đo 25,0 ms." and chain.hot(nfs("web")) == ["array"]
    assert nfs("app")["at"] == "clear" and nfs("app")["label"] == "Datastore không chậm"
    assert chain.affected(db, "na1", now=NOW)["slow"] == 1 == chain.path_map(db, world, world, array="na1", now=NOW)["slow"]      # app waits elsewhere
    found = diagnose.causes({"row": {"latencyMs": 30.0, "level": "warn"}, "hops": [nfs("web")]})[0]
    assert found["evidence"] == "Độ trễ disk 30,0 ms; trên NFS1 VM chờ 30,0 ms; mảng NA-01 đo 25,0 ms" and "tải của volume" in found["action"]
    vol.latency_ms, vol.latency_write_ms = 5.0, 27.0                                   # slow writes behind fast reads: both sides by their slower way
    db.commit()
    assert (nfs("web")["at"], nfs("web")["arrayMs"], nfs("web")["text"]) == ("array", 27.0, "VM thấy 30,0 ms, mảng tự đo 27,0 ms khi ghi.")
    vol.latency_ms = vol.latency_write_ms = 1.0
    db.commit()
    assert nfs("web")["at"] == "unclear" and nfs("web")["text"].startswith("VM thấy 30,0 ms, mảng đo 1,0 ms")
    _load(db, "web", "d4", None)
    assert nfs("web")["at"] == "unmeasured" and nfs("web")["arrayMs"] == 1.0


def _extras(rows, load):
    return {"datastores": [], "vmDatastores": [{"vm": v, "instanceUuid": u, "key": k, "usedGB": 1} for v, u, k in rows], "perf": load and {"load": load, "loadWhole": ["ds1"]}}


def test_store_joins_load_and_keeps_the_top_five(db):  # noqa: F811
    rows = [(f"v{i}", f"u{i}", "ds1") for i in range(8)] + [("twin", None, "ds1"), ("twin", None, "ds1")]
    load = [{"key": f"u{i}", "ds": "ds1", "iops": n, "mbps": mb, "latencyMs": 1.5} for i, (n, mb) in enumerate(
        ((500, 0), (200, 0), (100, 0), (90, 0), (60, 1), (49, 0), (1, 99), (0, 0)))] + [{"key": "name:twin", "ds": "ds1", "iops": 9999, "mbps": 0, "latencyMs": None}]
    infra.store(db, "vc1", _extras(rows, load), NOW)
    got = {r.vm: (r.iops, r.latency_ms) for r in db.query(VmDatastoreState)}
    assert got["v0"] == (500, 1.5) and got["v7"] == (0, 1.5) and got["twin"] == (None, None)
    assert sorted(r.vm for r in db.query(DsTopVm)) == ["v0", "v1", "v2", "v3", "v6"]            # v6 by MB/s, v4 is the sixth, v5 under 5 %
    infra.store(db, "vc1", _extras(rows, None), NOW + dt.timedelta(hours=1))
    assert {r.iops for r in db.query(VmDatastoreState)} == {None} and db.query(DsTopVm).count() == 5      # not read this time: no old figure
    infra.store(db, "vc1", _extras(rows, load), NOW + dt.timedelta(minutes=5))
    assert db.query(DsTopVm).count() == 5                                                       # 5 minutes later: the same 15-minute averages
    part = _extras(rows, load)
    part["perf"]["loadWhole"] = []
    infra.store(db, "vc1", part, NOW + dt.timedelta(hours=2))
    assert db.query(DsTopVm).count() == 5 and db.query(VmDatastoreState).filter_by(vm="v0").one().iops == 500      # partly read: nobody on top
    metrics.purge_metrics(db, NOW + dt.timedelta(days=46))
    assert db.query(DsTopVm).count() == 0


def _array(db, name, at, ms, iops=1000.0):
    vols = [{"name": name, "container": "", "naa": PURE, "iops": iops, "mbps": 40.0, "latencyMs": ms}, {"name": "sql-phys", "iops": 5.0, "latencyMs": 1.0}]
    collector.store(db, StorageConfig("fa1", "FA-01", "pure", ""), {"array": {"name": "FA-01"}, "volumes": vols}, at)
    db.commit()


def test_history_survives_a_rename_and_says_who_was_on_top(db, monkeypatch):  # noqa: F811
    monkeypatch.setattr("app.infra._configured", lambda: None)
    db.add(_ds("d1", "DS1", [PURE]))
    for i, (name, ms) in enumerate((("old", 2.0), ("old", 30.0), ("old", 28.0), ("new", 3.0))):
        at = NOW - dt.timedelta(hours=3) + dt.timedelta(minutes=15 * i, seconds=7)
        db.add_all([DsTopVm(vcenter_key="vc1", ds_key="d1", at=at + dt.timedelta(minutes=2), vm=v, iops=n * (i + 1), mbps=1.0) for v, n in (("a", 100), ("b", 300))])
        _array(db, name, at, ms)
    db.add(DsTopVm(vcenter_key="vc2", ds_key="d1", at=NOW - dt.timedelta(hours=3), vm="other", iops=9e9))        # same datastore id, another vCenter
    db.commit()
    assert {e for (e,) in db.query(MetricPoint.entity).filter_by(kind="volume")} == {f"fa1:{PURE[4:]}"}       # nothing for the volume VMware does not use
    got = chain.volume_history(db, "fa1", "", "new", 1, NOW)
    assert [v for _, v in got["latencyMs"]] == [2.0, 30.0, 28.0, 3.0] and len(got["iops"]) == len(got["mbps"]) == 4
    assert [(m["latencyMs"], m["iops"]) for m in got["moments"]] == [(30.0, 1000.0)]                          # 28 ms: the same slow spell
    assert [(v["vm"], v["iops"]) for v in got["moments"][0]["vms"]] == [("b", 600), ("a", 200)]
    # 30 days on a young install: the daily average reaches back furthest, but "who was on top" needs the hour
    midnight = NOW.replace(hour=0, minute=0, second=0, microsecond=0)
    for period, start, ms in (("day", midnight - dt.timedelta(days=2), 9.0), ("hour", midnight - dt.timedelta(hours=2), 50.0)):
        db.add(MetricRollup(kind="volume", entity=f"fa1:{PURE[4:]}", metric="latencyMs", period=period, start=start, sum=ms, count=1, min=ms, max=ms, last=ms))
    db.add_all([DsTopVm(vcenter_key="vc1", ds_key=k, at=midnight - dt.timedelta(minutes=70), vm="night", iops=500, mbps=2.0) for k in ("d1",)])
    db.commit()
    first = chain.volume_history(db, "fa1", "", "new", 30, NOW)["moments"][0]
    assert (first["latencyMs"], [v["vm"] for v in first["vms"]]) == (50.0, ["night"])
    assert chain.volume_history(db, "fa1", "", "old", 1, NOW) is None and chain.volume_history(db, "zz", "", "new", 1, NOW) is None


def test_history_covers_the_flexvol_of_a_lun_and_goes_with_its_source(db):  # noqa: F811
    db.add(_ds("d2", "DS2", ["naa.600a0980cc"]))
    vols = [{"name": "/vol/fv1/lun0", "container": "svm", "kind": "lun", "naa": "naa.600a0980cc", "iops": 9.0}, {"name": "fv1", "container": "svm", "iops": 11.0},
            {"name": "fv1", "container": "other", "iops": 12.0}]
    collector.store(db, StorageConfig("na_1", "NA", "netapp", ""), {"array": {}, "volumes": vols}, NOW)
    db.commit()
    metrics.record(db, "volume", [("naX1:z", "iops", 1.0)], NOW)                       # "_" is a wildcard in LIKE
    db.commit()
    assert {(p.entity, p.value) for p in db.query(MetricPoint).filter_by(kind="volume")} == {("na_1:600a0980cc", 9.0), ("na_1:svm:fv1", 11.0), ("naX1:z", 1.0)}
    orphans.purge(db, "storage", "na_1")
    assert [e for (e,) in db.query(MetricPoint.entity).filter_by(kind="volume")] == ["naX1:z"]
    long = collector.volume_entity("s", "c", "x" * 400, None, None)
    assert len(long) == 255 and long != collector.volume_entity("s", "c", "x" * 401, None, None)
