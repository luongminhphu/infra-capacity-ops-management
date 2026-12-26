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
    ([40.0, 0.1], {"latencyMs": 1.0}, 1, "unclear", "lúc lấy số, mảng không chậm"),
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


# ---- LK-2: the diagram ----

def _row(out, vm, ds):
    return next(r for r in out["rows"] if (r["vm"], r["datastore"]) == (vm, ds))


def test_map_draws_slow_vms_with_the_hops_that_may_explain_them(db, world):  # noqa: F811
    got = chain.path_map(db, world, world, now=NOW)
    assert [(r["vm"], r["datastore"], r["at"], r["hot"]) for r in got["rows"]] == [("app", "DS1", "array", ["array"])]       # DS2 answers fast: not drawn
    r = got["rows"][0]
    assert (r["queueMs"], r["deviceMs"], r["arrayMs"], r["vmCount"], r["ip"], r["volume"]["name"]) == (0.3, 31.5, 26.0, 9, "10.1.0.1", "prod-01")
    assert r["action"] == "Chậm tại mảng: kiểm tra tải của volume và của mảng."
    assert (got["slow"], got["vms"], got["measured"], got["level"], got["counts"], got["stale"], got["hidden"]) == (1, 1, 1, "warn", {"array": 1}, 0, 0)
    assert [(a["name"], a["slow"]) for a in got["arrays"]] == [("FA-01", 1), ("NA-01", 0)]
    # one VM opened from its card: every datastore, on both arrays
    whole = chain.path_map(db, world[:1], world, everything=True, now=NOW)
    assert {(r["datastore"], r["volume"]["array"], tuple(r["hot"])) for r in whole["rows"]} == {("DS1", "FA-01", ("array",)), ("DS2", "NA-01", ())}


def test_map_of_an_array_counts_what_its_vm_list_counts(db, world):  # noqa: F811
    db.add(ContentionState(vcenter_key="vc1", kind="vm", name="web", latency_ms=60.0, captured_at=NOW))
    db.commit()
    for key in ("fa1", "na1"):
        got = chain.path_map(db, world, world, array=key, now=NOW)
        assert {r["vm"] for r in got["rows"]} == {v["vm"] for v in chain.affected(db, key)["vms"] if v["slow"]}
        assert got["slow"] == chain.affected(db, key)["slow"] == next(a["slow"] for a in chain.path_map(db, world, world, now=NOW)["arrays"] if a["key"] == key)
    assert chain.path_map(db, world, world, array="na1", now=NOW)["rows"][0]["at"] == "unmeasured"       # web on NFS; its DS2 is not blamed
    assert chain.path_map(db, world, world, array="nope") is None


def test_map_marks_nothing_when_every_lun_answers_fast(db, world):  # noqa: F811
    host = db.query(ContentionState).filter_by(kind="host").one()
    host.luns = json.dumps({"624a9370aa": [3.0, 0.3], "600a0980cc": [2.0, 0.1]})
    db.commit()
    got = chain.path_map(db, world, world, now=NOW + dt.timedelta(hours=7))
    assert [(r["at"], r["hot"]) for r in got["rows"]] == [("clear", []), ("clear", [])]            # still drawn: the VM is slow
    assert (got["counts"], got["stale"]) == ({"clear": 1}, 1)


def test_map_marks_the_queue_and_the_array_together_and_keeps_vcenters_apart(db, world):  # noqa: F811
    db.query(ContentionState).filter_by(kind="host").one().luns = json.dumps({"624a9370aa": [31.5, 4.0]})
    other = {**world[0], "vcenterKey": "vc2"}
    ds = _ds("d1", "DS1", [PURE])
    ds.vcenter_key = "vc2"
    db.add_all([ds, VmDatastoreState(vcenter_key="vc2", vm="app", instance_uuid="u-app", ds_key="d1", used_gb=1),
                ContentionState(vcenter_key="vc2", kind="vm", name="app", latency_ms=25.0, captured_at=NOW)])
    db.commit()
    got = chain.path_map(db, [*world, other], [*world, other], array="fa1", now=NOW)
    assert [(r["vcenterKey"], r["dsKey"], r["at"], r["hot"]) for r in got["rows"]] == [("vc1", "d1", "array", ["host", "array"]), ("vc2", "d1", "unmeasured", [])]


def test_vms_of_one_name_have_no_figure_whatever_the_filter(db, world):  # noqa: F811
    twin = {**world[0], "instanceUuid": "u-app2"}
    world.append(twin)                                            # the inventory list itself
    for only in (world, [twin], world[:1]):
        assert chain.path_map(db, only, world, now=NOW)["slow"] == 0
    assert chain.affected(db, "fa1")["slow"] == chain.path_map(db, world, world, array="fa1", now=NOW)["slow"] == 0


def test_map_shows_the_qos_wait_and_never_another_extents_figure(db, world):  # noqa: F811
    vol = db.query(StorageVolumeState).filter_by(name="prod-01").one()
    vol.latency_ms, vol.qos_ms = 1.0, 30.0
    db.query(StorageVolumeState).filter_by(name="prod-02").one().latency_ms = 0.5
    db.query(ContentionState).filter_by(kind="host").one().luns = json.dumps({"624a9370aa": [31.5, 0.3], "6000c500cc": [44.0, 0.1]})
    db.query(DatastoreState).filter_by(ds_key="d3").one().backing = json.dumps({"naa": [PURE2, "naa.6000c500cc"]})
    db.add(ContentionState(vcenter_key="vc1", kind="vm", name="big", latency_ms=44.0, captured_at=NOW))
    db.commit()
    got = chain.path_map(db, world, world, now=NOW)
    assert (_row(got, "app", "DS1")["at"], _row(got, "app", "DS1")["qosMs"]) == ("qos", 30.0)
    big = _row(got, "big", "DS3")                                 # the slow extent is on no array: prod-02's 0,5 ms is not its figure
    assert (big["at"], big["deviceMs"], big["arrayMs"], big["volume"]["name"]) == ("unclear", 44.0, None, "prod-02")


def test_path_route_scope_and_owner_rights(db, world, monkeypatch):  # noqa: F811
    from fastapi import HTTPException

    from app.routers.infra import storage_path
    from app.scope import OwnerScope
    monkeypatch.setattr(chain, "STALE_H", 10 ** 6)
    rights = {"owners": True}
    monkeypatch.setattr("app.access.can_open", lambda user, area: rights.get(area, False))
    nobody = OwnerScope(systems=["999999"])
    call = lambda osc=None, **kw: storage_path(**{"vcenter": "all", "array": None, "vm": None, "vc": None, "system": None, **kw}, osc=osc or OwnerScope(), user=None, db=db)  # noqa: E731
    assert call()["vms"] == 1 and call(vcenter="vc9")["vms"] == 0
    assert call(nobody)["vms"] == 0
    assert call(nobody, array="fa1")["vms"] == call(nobody, vm="app", vc="vc1")["vms"] == 1                                 # shared: whole, whatever the filter
    assert call(vm="app", vc="vc2")["vms"] == 0
    with pytest.raises(HTTPException) as e:
        call(array="nope")
    assert e.value.status_code == 404
    from app.cmdb.models import Ci
    from app.owners.models import System, SystemMember
    db.add_all([Ci(id=70, type="vm", source_kind="vcenter", source_key="vc1:u-web", name="web", attrs='{"vcenterKey": "vc1"}', status="active"),
                System(id=7, code="S7", name="Web", name_norm="web")])
    db.flush()
    db.add(SystemMember(system_id=7, ci_id=70, source="manual"))
    db.commit()
    got = call(nobody, system=7, vcenter="vc9")                     # the whole system, slow or not, whatever the page filters
    assert {(r["vm"], r["datastore"]) for r in got["rows"]} == {("web", "DS2"), ("web", "NFS1")} and got["slow"] == 0
    rights["owners"] = False
    got = call()
    assert got["systems"] is False and got["rows"][0]["system"] is None
    with pytest.raises(HTTPException) as e:
        call(system=1)
    assert e.value.status_code == 403


@pytest.mark.parametrize("hop,words", [
    (None, "Kiểm tra tải của mảng"),
    ({"at": "esxi", "deviceMs": 6.0, "waitMs": 6.0, "queueMs": 24.5, "arrayMs": 0.5}, "queue depth"),
    ({"at": "path", "deviceMs": 40.0, "waitMs": 40.0, "queueMs": 0.1, "arrayMs": 1.0}, "mảng xử lý không chậm"),
    ({"at": "unclear", "deviceMs": 40.0, "waitMs": 40.0, "queueMs": 0.1, "arrayMs": None}, "Mảng hoặc đường SAN"),
    ({"at": "clear", "deviceMs": 6.0, "waitMs": 6.0, "queueMs": 0.1, "arrayMs": 1.0}, "chưa tách được đoạn chậm"),
])
def test_storage_actions(hop, words):
    from app.contention.diagnose import storage_actions
    assert words in storage_actions(hop) and storage_actions(hop).endswith(".") and ".." not in storage_actions(hop)
