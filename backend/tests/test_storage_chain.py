"""LK-1: VM → datastore → volume both ways, and where the slow hop is (storage/chain.py)."""
import datetime as dt
import json

import pytest

from app.contention.models import ContentionState
from app.models import DatastoreState, StorageArrayState, StorageVolumeState, VmDatastoreState
from app.storage import chain
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)

NOW = dt.datetime(2026, 12, 25, 9, 0)
PURE, PURE2, LUN = "naa.624a9370aa", "naa.624a9370bb", "naa.600a0980cc"


@pytest.mark.parametrize("lun,vol,gap,at,words", [
    (None, None, None, "unmeasured", "NFS"),
    ([6.0, 24.5], {"latencyMs": 0.5}, 1, "esxi", "24,5 ms"),
    ([19.9, 1.9], None, None, "clear", "mọi VM trên host"),
    ([20.0, 0.1], None, None, "unclear", "không có số đo"),
    ([40.0, 0.1], {"latencyMs": 30.0}, 16, "unclear", "quá 15 phút"),
    ([40.0, 0.1], {"latencyMs": 20.0}, 15, "array", "mảng tự đo 20,0 ms"),
    ([40.0, 5.0], {"latencyMs": 30.0}, 1, "array", "còn chờ 5,0 ms trong hàng đợi"),
    ([40.0, 0.1], {"latencyMs": 1.0, "qosMs": 30.0, "sanMs": 1.0}, 1, "qos", "giới hạn QoS"),
    ([40.0, 0.1], {"latencyMs": 1.0, "qosMs": 0.0, "sanMs": 25.0}, 1, "path", "mất 25,0 ms"),
    ([40.0, 0.1], {"latencyMs": 1.0, "sanMs": 0.2}, 1, "unclear", "đợt chậm đã qua"),
    ([40.0, 0.1], {"latencyMs": 1.0}, 1, "unclear", "lúc đọc, mảng không chậm"),
])
def test_locate(lun, vol, gap, at, words):
    got = chain.locate(lun, vol, gap)
    assert got["at"] == at and words in got["text"] and got["label"] == chain.LABELS[at]


def _ds(key, name, naa=(), nfs=None):
    return DatastoreState(vcenter_key="vc1", ds_key=key, name=name, capacity_gb=100, free_gb=50, vm_count=9,
                          backing=json.dumps({"naa": list(naa), "nfsHost": "10.0.0.5" if nfs else None, "nfsPath": nfs}))


def _vol(src, name, naa=None, **kw):
    return StorageVolumeState(source_key=src, name=name, naa=naa, size_gb=100, used_gb=50, **{"kind": "volume", "captured_at": NOW, **kw})


@pytest.fixture
def world(db, monkeypatch):  # noqa: F811
    """app: DS1 (Pure, slow at the array) + DS2 (LUN inside FlexVol fv1); web: DS2 + NFS; big: DS3 on two extents, one on no array."""
    monkeypatch.setattr("app.infra._configured", lambda: None)
    vms = [{"vm": n, "vcenterKey": "vc1", "instanceUuid": f"u-{n}", "host": "esx1", "datastore": ds, "ipAddress": f"10.1.0.{i}", "isPoweredOn": True}
           for i, (n, ds) in enumerate((("app", "DS2"), ("web", "DS2"), ("big", "DS3")), 1)]
    monkeypatch.setattr("app.data_access.get_latest_combined", lambda *a, **k: ([], vms, None))
    db.add_all([
        StorageArrayState(source_key="fa1", vendor="pure", name="FA-01", last_ok_at=NOW),
        StorageArrayState(source_key="na1", vendor="netapp", name="NA-01", last_ok_at=NOW, nfs_endpoints=json.dumps([{"svm": "svm", "ip": "10.0.0.5"}])),
        _vol("fa1", "prod-01", PURE, latency_read_ms=27.0, latency_write_ms=1.0, latency_ms=26.0, san_ms=0.3), _vol("fa1", "prod-02", PURE2),
        _vol("na1", "/vol/fv1/lun0", LUN, kind="lun", container="svm", latency_read_ms=1.2, latency_ms=1.2), _vol("na1", "fv1", container="svm"),
        _vol("na1", "nfs1", container="svm", nfs_path="/nfs1"), _vol("na1", "cifs", container="svm"),
        _ds("d1", "DS1", [PURE]), _ds("d2", "DS2", [LUN]), _ds("d3", "DS3", [PURE2, "naa.5000local"]), _ds("d4", "NFS1", nfs="/nfs1"),
        *(VmDatastoreState(vcenter_key="vc1", vm=n, instance_uuid=f"u-{n}", ds_key=k, used_gb=gb)
          for n, k, gb in (("app", "d1", 40), ("app", "d2", 10), ("web", "d2", 5), ("web", "d4", 7), ("big", "d3", 9))),
        ContentionState(vcenter_key="vc1", kind="host", name="esx1", captured_at=NOW + dt.timedelta(minutes=2),
                        luns=json.dumps({"624a9370aa": [31.5, 0.3], "600a0980cc": [2.0, 0.1]})),
        ContentionState(vcenter_key="vc1", kind="vm", name="app", latency_ms=33.0, captured_at=NOW),
    ])
    db.commit()
    return vms


def test_vm_to_every_volume(db, world):  # noqa: F811
    got = chain.hops(db, world)
    app = got[("vc1", "u-app")]
    assert [(h["datastore"], h["usedGB"], h["at"], [(v["array"], v["name"], v["parent"]) for v in h["volumes"]]) for h in app] == [
        ("DS1", 40, "array", [("FA-01", "prod-01", None)]), ("DS2", 10, "clear", [("NA-01", "/vol/fv1/lun0", "fv1")])]
    assert (app[0]["arrayMs"], app[0]["deviceMs"]) == (26.0, 31.5)
    web = {h["datastore"]: h for h in got[("vc1", "u-web")]}
    assert web["NFS1"]["at"] == "unmeasured" and web["NFS1"]["volumes"][0]["name"] == "nfs1"
    big = got[("vc1", "u-big")][0]
    assert big["unmatched"] == 1 and [v["name"] for v in big["volumes"]] == ["prod-02"]


def test_volume_and_array_to_vms(db, world):  # noqa: F811
    vms = lambda *a: [r["vm"] for r in chain.affected(db, *a)["vms"]]  # noqa: E731
    assert vms("fa1", "", "prod-01") == ["app"] and vms("fa1") == ["app", "big"]
    assert vms("na1", "svm", "/vol/fv1/lun0") == vms("na1", "svm", "fv1") == ["app", "web"]          # the FlexVol carries its LUN
    assert vms("na1", "svm", "nfs1") == ["web"] and vms("na1", "svm", "cifs") == []
    assert chain.affected(db, "na1", "other", "nfs1") is None and chain.affected(db, "gone") is None
    got = chain.affected(db, "fa1")
    assert chain.affected(db, "na1")["slow"] == 0                    # app is slow, but on the other array: its LUN here answers fast
    assert got["slow"] == 1 and got["unnamed"] == 0 and got["vms"][0]["ip"] == "10.1.0.1" and [d["datastore"] for d in got["vms"][0]["datastores"]] == ["DS1"]


def test_source_without_usage_keeps_its_one_datastore(db, world):  # noqa: F811
    db.query(VmDatastoreState).delete()
    assert [(h["datastore"], h["usedGB"]) for h in chain.hops(db, world)[("vc1", "u-app")]] == [("DS2", None)]
    got = chain.affected(db, "na1")
    assert [r["vm"] for r in got["vms"]] == ["app", "web"] and got["unnamed"] == 9 + 9 - 2            # DS2 + NFS1 count 9 each
