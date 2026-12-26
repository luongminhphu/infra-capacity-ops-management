"""LK-1 collection: VM → datastore rows, volume performance (Pure / ONTAP), every volume behind a datastore, FlexVol parent,
VM counts without double counting, demo data for both vendors."""
import datetime as dt
import json
import urllib.error
from types import SimpleNamespace as NS

import pytest

from app import infra
from app.config import VCenterConfig
from app.contention import service as contention
from app.contention.models import ContentionState
from app.database import SessionLocal
from app.models import DatastoreState, StorageArrayState, StorageVolumeState, VmDatastoreState
from app.shared.identity import norm_naa
from app.storage import StorageConfig, StorageError, http, netapp, parent_name, pure
from app.vcenter import demo_generator, extras
from test_spend_opex import app_  # noqa: F401  (fixture)

GB = 1024 ** 3
NOW = dt.datetime(2026, 11, 17, 3, 0)


def _vm(name, refs, usage=None):
    props = {"name": name, "summary": NS(config=NS(name=name, instanceUuid=f"u-{name}")), "datastore": [NS(_moId=r) for r in refs]}
    if usage is not None:
        props["storage.perDatastoreUsage"] = [NS(datastore=NS(_moId=k), committed=c) for k, c in usage]
    return NS(), props


def test_vm_datastores_drops_iso_and_falls_back():
    rows = extras.vm_datastores({"1": _vm("a", ["ds-iso", "ds-1", "ds-2"], [("ds-iso", 0), ("ds-1", 40 * GB), ("ds-2", GB // 2)]),
                                 "2": _vm("b", ["ds-1", "ds-2"]),                          # property not reported
                                 "3": _vm("c", ["ds-1"], [("ds-1", 0)])})                  # nothing committed
    assert [(r["vm"], r["key"], r["usedGB"]) for r in rows] == [("a", "ds-1", 40.0), ("a", "ds-2", 0.5), ("b", "ds-1", None),
                                                                ("b", "ds-2", None), ("c", "ds-1", None)]
    assert rows[0]["instanceUuid"] == "u-a"


@pytest.fixture()
def db(app_, monkeypatch):
    monkeypatch.setattr(infra, "_configured", lambda: None)
    s = SessionLocal()
    models = (DatastoreState, VmDatastoreState, StorageArrayState, StorageVolumeState, ContentionState)

    def wipe():
        for m in models:
            s.query(m).delete()
        s.commit()
    wipe()
    yield s
    wipe()
    s.close()


def test_store_keeps_rows_when_not_reported(db):
    row = {"vm": "a", "instanceUuid": "u-a", "key": "ds-1", "usedGB": 5.0}
    infra.store(db, "v1", {"datastores": [], "vmDatastores": [row]}, NOW)
    infra.store(db, "v1", {"datastores": []}, NOW)
    infra.store(db, "v1", {"datastores": [], "vmDatastores": None}, NOW)
    assert [(r.vm, r.ds_key, r.used_gb) for r in db.query(VmDatastoreState)] == [("a", "ds-1", 5.0)]
    infra.store(db, "v1", {"datastores": [], "vmDatastores": []}, NOW)
    assert db.query(VmDatastoreState).count() == 0


def _array(db, key, vendor="pure"):
    db.add(StorageArrayState(source_key=key, vendor=vendor, name=key))


def _vol(db, key, name, naa=None, kind="volume", used=10.0, size=100.0):
    db.add(StorageVolumeState(source_key=key, name=name, container="", kind=kind, naa=naa, size_gb=size, used_gb=used))


def _ds(db, key, name, naa, vm_count=9, vc="v1"):
    db.add(DatastoreState(vcenter_key=vc, ds_key=key, name=name, capacity_gb=100, free_gb=50, vm_count=vm_count,
                          backing=json.dumps({"naa": naa})))


def test_multi_extent_two_arrays_flexvol_and_vm_count(db):
    for key in ("a1", "a2"):
        _array(db, key)
    _vol(db, "a2", "stretched-2", "naa.1")
    _vol(db, "a1", "stretched-1", "naa.1")
    _vol(db, "a1", "/vol/fv/lun0", "naa.2", kind="lun")
    _vol(db, "a1", "/vol/fv/lun1", "naa.3", kind="lun")
    _vol(db, "a1", "fv", used=96.0)
    _ds(db, "ds-1", "multi", ["naa.1", "naa.2", "naa.9"])
    _ds(db, "ds-2", "second", ["naa.3"])
    _ds(db, "ds-3", "old-vc", ["naa.3"], vm_count=4, vc="v2")             # a vCenter without rows
    for vm, ds in (("x", "ds-1"), ("x", "ds-2"), ("y", "ds-2")):
        db.add(VmDatastoreState(vcenter_key="v1", vm=vm, instance_uuid=f"u-{vm}", ds_key=ds))
    db.commit()
    by_naa, by_nfs, ips, _ = infra._correlation(db)
    vols, unmatched, _how = infra._matches(json.dumps({"naa": ["naa.1", "naa.2", "naa.9"]}), by_naa, by_nfs, ips)
    assert [v.name for v in vols] == ["stretched-1", "stretched-2", "/vol/fv/lun0"] and unmatched == 1
    out = {v["name"]: v for v in infra.storage(db, NOW)["volumes"]}
    assert out["stretched-1"]["stretched"] and out["stretched-2"]["stretched"] and not out["fv"]["stretched"]
    assert [d["dsKey"] for d in out["stretched-2"]["datastores"]] == ["ds-1"] and out["stretched-2"]["vmCount"] == 1
    assert out["/vol/fv/lun0"]["parent"] == {"name": "fv", "usedPct": 96.0} and out["stretched-1"]["parent"] is None
    assert sorted(d["dsKey"] for d in out["fv"]["datastores"]) == ["ds-1", "ds-2", "ds-3"]
    assert out["fv"]["vmCount"] == 2 + 4                                   # x (on two datastores) + y, plus v2's ds.vm_count
    assert out["/vol/fv/lun1"]["datastores"][0]["vmCount"] == 2            # ds-2: x, y
    assert parent_name("/vol/fv/lun0") == "fv" and parent_name("/vol/fv") is None and parent_name("vmfs-01") is None


def test_pure_volume_perf():
    p = {"name": "v", "reads_per_sec": 100, "writes_per_sec": 50, "usec_per_read_op": 400, "service_usec_per_read_op": 300,
         "queue_usec_per_read_op": 700, "usec_per_write_op": 2000, "service_usec_per_write_op": 900, "san_usec_per_read_op": 24000,
         "san_usec_per_write_op": 100, "qos_rate_limit_usec_per_read_op": 0, "qos_rate_limit_usec_per_write_op": 500,
         "read_bytes_per_sec": 3 * 1024 ** 2, "write_bytes_per_sec": 1024 ** 2}
    assert pure.volume_perf(p) == {"latencyReadMs": 1.0, "latencyWriteMs": 2.0, "sanMs": 16.03, "qosMs": 0.17, "iops": 150, "mbps": 4.0, "latencyMs": 1.33}
    idle_reads = pure.volume_perf({**p, "reads_per_sec": 0})
    assert idle_reads["latencyReadMs"] is None and idle_reads["sanMs"] == 0.1 and idle_reads["latencyWriteMs"] == 2.0
    idle = pure.volume_perf({**p, "reads_per_sec": 0.3, "writes_per_sec": 0.2})
    assert (idle["iops"], idle["latencyReadMs"], idle["latencyWriteMs"], idle["sanMs"], idle["qosMs"]) == (0.5, None, None, None, None)
    # 2 slow writes among 5,000 fast reads: the average the host sees is fast
    few = pure.volume_perf({"reads_per_sec": 5000, "writes_per_sec": 2, "usec_per_read_op": 500, "usec_per_write_op": 12000})
    assert (few["latencyMs"], few["latencyWriteMs"], few["sanMs"]) == (0.5, 12.0, None)
    assert pure.volume_perf({"name": "v"})["iops"] is None                  # not reported is not 0
    vols = [{"name": "v", "serial": "AB"}, {"name": "w", "serial": "CD"}]
    out = pure.parse([], [], [], [], [], vols, [p])["volumes"]
    assert out[0]["sanMs"] == 16.03 and "sanMs" not in out[1]


METRIC = {"status": "ok", "latency": {"read": 26400, "write": 900}, "iops": {"read": 300, "write": 0, "total": 300}, "throughput": {"total": 5 * 1024 ** 2}}


def test_ontap_metric():
    m = netapp.volume_perf(METRIC)
    assert (m["latencyReadMs"], m["latencyWriteMs"], m["iops"], m["latencyMs"], m["mbps"]) == (26.4, None, 300, 26.4, 5.0)
    assert netapp.volume_perf({**METRIC, "status": "partial_no_response"}) == {}
    assert netapp.volume_perf({**METRIC, "iops": {"read": 0.4, "write": 0, "total": 0.4}})["latencyReadMs"] is None


@pytest.mark.parametrize("status", [400, 500, 403])
def test_ontap_retries_without_metric_unless_refused_access(status):
    calls = []

    class C:
        def records(self, path, params):
            calls.append(params["fields"])
            if "metric" in params["fields"]:
                raise StorageError("x", status=status)
            return [{"name": "v"}]
    if status != 403:
        assert netapp._with_metric(C(), "/api/storage/luns", {"fields": "name"}) == [{"name": "v"}]
        assert calls == ["name,metric", "name"]
    else:
        with pytest.raises(StorageError):
            netapp._with_metric(C(), "/api/storage/luns", {"fields": "name"})


@pytest.mark.parametrize("cause, reads", [(urllib.error.URLError("refused"), 1), (TimeoutError("timed out"), 2)])
def test_ontap_unreachable_is_not_read_twice(monkeypatch, cause, reads):
    """Through the real client: no connection = one read; an answer that never came may be the metric field's fault = read without it."""
    calls = []

    def _open(self, req, path):
        calls.append(req.full_url)
        raise cause
    monkeypatch.setattr(http.JsonClient, "_open", _open)
    c = netapp.OntapClient(StorageConfig("n1", "N", "netapp", "ontap.local", username="u", password="p"))
    with pytest.raises(StorageError):
        netapp._with_metric(c, "/api/storage/luns", {"fields": "name"})
    assert len(calls) == reads and "metric" in calls[0] and "metric" not in "".join(calls[1:])


def test_demo_both_vendors(db, monkeypatch):
    from app.storage import collector, demo_generator as arrays
    cfg = VCenterConfig("vc1", "VC", "demo", 443, "u", "p", False, demo=True)
    hosts, vms = demo_generator.collect_inventory(cfg)
    ex = demo_generator.collect_extras(cfg, hosts, vms)
    rows = ex["vmDatastores"]
    per_vm, per_ds = {}, {}
    for r in rows:
        per_vm.setdefault(r["vm"], []).append(r["key"])
        per_ds[r["key"]] = per_ds.get(r["key"], 0) + 1
    assert all(v["datastoreCount"] == len(per_vm[v["vm"]]) for v in vms)
    assert all(d["vmCount"] == per_ds.get(d["key"], 0) for d in ex["datastores"])
    two = [k for k in per_vm.values() if len(k) == 2]
    assert len(vms) / 14 < len(two) < len(vms) / 4
    naa = {d["key"]: (d["naa"] or [""])[0][:12] for d in ex["datastores"]}
    assert any({naa[a], naa[b]} == {"naa.624a9370", "naa.600a0980"} for a, b in two)
    assert demo_generator.collect_extras(VCenterConfig("px", "P", "demo", 443, "u", "p", False, demo=True, platform="proxmox"), hosts, vms)["vmDatastores"] is None
    infra.store(db, "vc1", ex, NOW)
    contention.store(db, "vc1", ex, NOW)
    db.commit()                                     # the demo arrays read both in their own session
    for key, vendor in (("p1", "pure"), ("n1", "netapp")):
        sc = StorageConfig(key, key, vendor, "", demo=True)
        collector.store(db, sc, arrays.collect(sc, [key]), NOW)
    db.commit()
    st = infra.storage(db, NOW)
    slow = {n for h in ex["perf"]["hosts"] for n, ms in h["luns"].items() if ms[0] >= 20}
    luns = [v for v in st["volumes"] if norm_naa(v["naa"]) in slow]
    assert luns and all(v["latencyReadMs"] == 26.4 for v in luns)
    assert all(v["latencyReadMs"] < 5 and v["iops"] >= 200 for v in st["volumes"] if norm_naa(v["naa"]) not in slow)
    netapp_luns = [v for v in st["volumes"] if v["kind"] == "lun"]
    assert netapp_luns and all(v["parent"] and 0 < v["parent"]["usedPct"] < v["usedPct"] for v in netapp_luns)
    from app.storage import chain
    monkeypatch.setattr("app.data_access.get_latest_combined", lambda *a, **k: ([], [{**v, "vcenterKey": "vc1"} for v in vms], None))
    backed = [v for v in st["volumes"] if v["datastores"]]
    assert {v["sourceKey"] for v in backed} == {"p1", "n1"}
    assert all(len(chain.affected(db, v["sourceKey"], v["container"], v["name"])["vms"]) == v["vmCount"] for v in backed)      # button = list


def test_demo_second_slow_pure_lun_is_between_host_and_array():
    from app.storage import demo_generator as arrays
    slow = ["600a0980aa", "624a9370bb"]
    a = arrays._volume_perf("netapp", {"name": "n", "naa": "naa.600a0980aa"}, slow)
    p = arrays._volume_perf("pure", {"name": "p", "naa": "naa.624a9370bb"}, slow)
    assert (a["latencyReadMs"], p["sanMs"]) == (26.4, 24.0) and p["latencyReadMs"] < 2
