"""LK-4a: every datastore of a VM and every volume of a datastore in the CI registry, and who reads which of them."""
import datetime as dt
import json
from types import SimpleNamespace as NS

import pytest

from app.cmdb import builder, impact
from app.cmdb.models import Ci, CiLink, primary_links, settled_datastores
from app.events import service as events, sla
from app.events.models import MaintWindow, OpsEventOpen, OpsIncident
from app.models import DatastoreState, HostSnapshot, SnapshotRun, StorageArrayState, StorageVolumeState, VmDatastoreState, VmSnapshot
from app.owners.models import System, SystemMember
from test_cmdb import T0, _ci, _settings, db  # noqa: F401  (fixture)

H = dt.timedelta(hours=1)
END = T0 + 26 * H
MAIN = {"vm-a": "DS1", "vm-b": "DS1", "vm-c": "DUP", "vm-d": "NFS1"}


def _ds(name, key, naa=(), nfs=None):
    return DatastoreState(vcenter_key="vct", ds_key=key, name=name, ds_type="VMFS", vm_count=0,
                          backing=json.dumps({"naa": list(naa), "nfsHost": nfs and nfs[0], "nfsPath": nfs and nfs[1]}))


def _on(vm, key):
    return VmDatastoreState(vcenter_key="vct", vm=vm, instance_uuid=f"U-{vm}", ds_key=key, used_gb=1)


@pytest.fixture()
def reg(db, monkeypatch):  # noqa: F811
    """vm-a: DS1 (main), DS2 for 26 h, DS3 for 1 h. vm-b: DS1. vm-c: one of two datastores called DUP. vm-d: NFS1 (main), DS2.
    DS2 = two extents, LUNs of one FlexVol; the rest on Pure."""
    _settings(monkeypatch, arrays=("pure-t", "ntap-t"), nbus=())
    run = SnapshotRun(vcenter_key="vct", source="live", status="ok", started_at=T0, finished_at=T0)
    db.add(run)
    db.flush()
    db.add_all([VmSnapshot(run_id=run.id, vcenter_key="vct", cluster="PRD", host="esx01", vm=n, instance_uuid=f"u-{n}", is_powered_on=True,
                           datastore=ds, vcpu=2, ram_gb=8) for n, ds in MAIN.items()])
    db.add(HostSnapshot(run_id=run.id, vcenter_key="vct", cluster="PRD", host="esx01", cores=32))
    db.add_all([_ds("DS1", "d1", ["naa.1"]), _ds("DS2", "d2", ["naa.2", "naa.22"]), _ds("DS3", "d3", ["naa.3"]), _ds("DUP", "d5"), _ds("DUP", "d6"),
                _ds("NFS1", "d7", nfs=("10.9.9.9", "/nfs1"))])
    db.add_all([StorageArrayState(source_key=k, vendor=v, name=n, captured_at=T0, last_ok_at=T0, nfs_endpoints=e) for k, v, n, e in (
        ("pure-t", "pure", "FA-01", "[]"), ("ntap-t", "netapp", "ONTAP-01", '[{"ip": "10.9.9.9", "svm": "svm1"}]'))])
    db.add_all([StorageVolumeState(source_key=s, container=c, name=n, kind=k, naa=naa, nfs_path=p) for s, c, n, k, naa, p in (
        ("pure-t", None, "vol1", "volume", "naa.1", None), ("pure-t", None, "vol3", "volume", "naa.3", None),
        ("ntap-t", "svm1", "/vol/fv2/lun1", "lun", "naa.2", None), ("ntap-t", "svm1", "/vol/fv2/lun2", "lun", "naa.22", None),
        ("ntap-t", "svm1", "fv2", "volume", None, None), ("ntap-t", "svm1", "nfs1", "volume", None, "/nfs1"))])
    db.add_all([_on("vm-a", "d1"), _on("vm-a", "d2"), _on("vm-b", "d1"), _on("vm-c", "d5"), _on("vm-d", "d7"), _on("vm-d", "d2"), _on("gone", "d2")])
    db.commit()
    builder.build_all(db, now=T0)
    db.add_all([_on("vm-a", "d3"), VmDatastoreState(vcenter_key="vct", vm="vm-b", instance_uuid="U-vm-b", ds_key="d3")])     # vm-b: an ISO, no figure
    db.commit()
    builder.build_all(db, now=T0 + 25 * H)
    out = {n: _ci(db, t, n).id for t, n in (*(("vm", v) for v in MAIN), ("datastore", "DS1"), ("datastore", "DS2"), ("datastore", "DS3"), ("datastore", "NFS1"),
                                            ("storage_volume", "vol1"), ("storage_volume", "fv2"), ("storage_volume", "/vol/fv2/lun1"),
                                            ("storage_volume", "/vol/fv2/lun2"), ("storage_array", "FA-01"), ("storage_array", "ONTAP-01"),
                                            ("hypervisor_host", "esx01"), ("cluster", "PRD"))}
    db.add_all([System(id=1, code="SYS-1", name="Core", name_norm="core", criticality=1, env="prod", status="active"),
                System(id=2, code="SYS-2", name="Web", name_norm="web", criticality=3, env="prod", status="active")])
    db.flush()
    db.add_all([SystemMember(ci_id=out[v], system_id=s, source="manual") for v, s in (("vm-a", 1), ("vm-b", 1), ("vm-c", 2), ("vm-d", 2))])
    db.commit()
    return db, out


def _to(db, ci, rel="stored_on", *where):
    names = dict(db.query(Ci.id, Ci.name))
    return {names[x.to_ci]: (x.confidence, json.loads(x.attrs).get("secondary", False)) for x in
            db.query(CiLink).filter(CiLink.from_ci == ci, CiLink.relation == rel, *where)}


def test_links_of_vms_datastores_and_luns(reg):
    db, i = reg  # noqa: F811
    assert _to(db, i["vm-a"]) == {"DS1": ("strong", False), "DS2": ("strong", True), "DS3": ("weak", True)}
    assert _to(db, i["vm-b"]) == {"DS1": ("strong", False)}
    assert _to(db, i["vm-c"]) == {"DUP": ("strong", True)}                         # the name alone could not tell which one
    assert _to(db, i["vm-a"], "stored_on", primary_links()) == {"DS1": ("strong", False)}
    assert set(_to(db, i["vm-a"], "stored_on", settled_datastores())) == {"DS1", "DS2"}
    assert _to(db, i["DS2"], "backed_by") == {"/vol/fv2/lun1": ("strong", False), "/vol/fv2/lun2": ("strong", True)}
    assert _to(db, i["/vol/fv2/lun1"], "on") == {"ONTAP-01": ("strong", False), "fv2": ("strong", True)}
    assert _to(db, i["NFS1"], "backed_by") == {"nfs1": ("strong", False)}                     # by the array's IP, not the path alone
    before = db.query(CiLink.id, CiLink.confidence, CiLink.attrs, CiLink.last_seen).order_by(CiLink.id).all()
    builder.build_all(db, now=T0 + 25 * H)                                         # same input: nothing rewritten
    assert db.query(CiLink.id, CiLink.confidence, CiLink.attrs, CiLink.last_seen).order_by(CiLink.id).all() == before


def test_a_disk_gone_for_one_round_starts_over(reg):
    db, i = reg  # noqa: F811
    db.query(VmDatastoreState).filter_by(vm="vm-a", ds_key="d2").delete()
    db.commit()
    builder.build_all(db, now=T0 + 26 * H)
    assert "DS2" not in _to(db, i["vm-a"])
    db.add(_on("vm-a", "d2"))
    db.commit()
    builder.build_all(db, now=T0 + 27 * H)
    assert _to(db, i["vm-a"])["DS2"] == ("weak", True)
    builder.build_all(db, now=T0 + 50 * H)
    assert _to(db, i["vm-a"])["DS2"][0] == "weak"
    builder.build_all(db, now=T0 + 51 * H)
    assert _to(db, i["vm-a"])["DS2"][0] == "strong"


def test_impact_reaches_every_vm_with_data_there(reg):
    db, i = reg  # noqa: F811
    below = impact.reach(db, [i["ONTAP-01"]])[0]
    assert {v: below[i[v]][1] for v in ("vm-a", "vm-d")} == {"vm-a": False, "vm-d": False} and i["vm-b"] not in below
    assert impact.reach(db, [i["fv2"]])[0].keys() >= {i["DS2"], i["vm-a"], i["vm-d"]}
    assert impact.reach(db, [i["DS3"]])[0][i["vm-a"]] == (1, True)                 # a day not reached yet: kept, marked


def _crit(db, ci, title, at=T0):
    inc = OpsIncident(title=title, ci_id=ci, root_ci_id=ci, source="datastore", group_key=title, status="open", peak_level="crit", opened_at=at)
    db.add(inc)
    db.flush()
    db.add(OpsEventOpen(source="datastore", event_key=title, ci_id=ci, level="crit", title=title, opened_at=at, last_seen=at, incident_id=inc.id))
    db.commit()
    return inc


def _figures(db):
    from app.healthscore import service as score
    from app.owners import profile
    rel = profile.related_cis(db)
    d = sla._load(db, T0 - 10 * H, END, None)
    rep = score.report(db)
    return {"rel": rel, "sla": sla._rows(d, T0 - 10 * H, END), "score": (rep["clusters"], rep["systems"]),
            "one": [score.entity(db, system=1), score.entity(db, system=2), score.entity(db, ci=_ci(db, "cluster", "PRD").id)],
            "profile": [{k: v for k, v in profile.build(db, s, False).items() if k != "sla"} for s in (1, 2)]}


def test_sla_health_score_and_profile_do_not_move(reg, monkeypatch):
    db, i = reg  # noqa: F811
    monkeypatch.setattr("app.healthscore.service.available", lambda db: {"capacity", "incident", "infra", "backup", "config", "lifecycle", "hardware"})
    for ds in ("DS1", "DS2", "DS3", "NFS1"):
        _crit(db, i[ds], f"{ds} đầy")
    db.add_all([MaintWindow(title="w", scope="ci", scope_id=i[ds], starts_at=T0 + n * H, ends_at=T0 + (n + 1) * H, created_by="t")
                for n, ds in enumerate(("DS1", "DS2", "FA-01"), 1)])
    db.commit()
    now = _figures(db)
    db.query(CiLink).filter(~primary_links()).delete(synchronize_session=False)    # the registry as it was before LK-4a
    db.commit()
    assert now == _figures(db)
    assert now["rel"][1] == {i["vm-a"], i["vm-b"], i["DS1"], i["esx01"]} and [r["incidents"] for r in now["sla"]] == [1, 1]
    assert {r["code"]: r["maintenanceMinutes"] for r in now["sla"]} == {"SYS-1": 60, "SYS-2": 0}                           # DS1 only: neither DS2 nor the array
    assert [d["name"] for d in now["profile"][0]["placement"]["datastore"]] == ["DS1"]


def test_maintenance_window_covers_storage_not_the_vms(reg):
    db, i = reg  # noqa: F811
    keys = {"array": i["ONTAP-01"], "lun": i["/vol/fv2/lun2"], "ds": i["DS2"], "nfs": i["NFS1"], "vm-a": i["vm-a"], "vm-d": i["vm-d"], "DS1": i["DS1"]}
    covered = lambda ci: {k for k, v in keys.items() if v in sla.ci_cover(db, {ci})[ci]}  # noqa: E731
    assert covered(i["ONTAP-01"]) == {"array", "lun", "ds", "nfs"}
    assert covered(i["fv2"]) == {"lun", "ds"}
    assert covered(i["DS2"]) == {"ds"}                                             # nobody's main datastore
    assert covered(i["DS1"]) == {"DS1", "vm-a"}
    db.add(MaintWindow(title="w", scope="ci", scope_id=i["ONTAP-01"], starts_at=T0, ends_at=T0 + H, created_by="t"))
    db.commit()
    items = [{"key": k, "ci": {"type": t, "key": key}} for k, t, key in (
        ("array", "storage_array", "ntap-t"), ("ds", "datastore", "vct:d2"), ("backup", "vm", "u-vm-a"))]
    resolve = events.CiResolver(db)
    assert all(resolve(x["ci"]) for x in items)
    assert sla.muted_alert_keys(db, items, T0 + H / 2) == {"array", "ds"}


def test_owner_filter_and_incident_grouping(reg, monkeypatch):
    db, i = reg  # noqa: F811
    monkeypatch.setattr("app.owners.service.scope_systems", lambda d, o, *c: d.query(*c).filter(System.id == 1))
    assert events.scope_ci_ids(db, NS(active=True)) == {i["vm-a"], i["vm-b"], i["DS1"], i["DS2"], i["esx01"]}
    a, b = _crit(db, i["DS1"], "DS1"), _crit(db, i["DS2"], "DS2")
    c = events._Correlator(db, T0, {}, {a.id: a, b.id: b}, [i["vm-a"]], {}, {})
    assert c.join(i["vm-a"], T0) is a and db.query(OpsIncident).count() == 2       # vm-a sits on both: they stay two incidents


def test_assist_keeps_the_other_datastores_and_moves_the_main_one(reg):
    from app.cmdb.impact import DependencyGraph
    from app.events import assist
    db, i = reg  # noqa: F811
    run = SnapshotRun(vcenter_key="vct", source="live", status="ok", started_at=T0 + 2 * H, finished_at=T0 + 2 * H)
    db.add(run)
    db.flush()
    db.add(VmSnapshot(run_id=run.id, vcenter_key="vct", cluster="PRD", host="esx01", vm="vm-a", instance_uuid="u-vm-a", datastore="NFS1"))
    db.commit()
    deps = DependencyGraph(db, settled_datastores())
    assert deps.up[i["vm-a"]].keys() == {i["esx01"], i["DS1"], i["DS2"]}           # DS3 is not a day old
    assist._place_at(db, deps, db.get(Ci, i["vm-a"]), T0 + 3 * H, dt.timedelta(0))
    assert deps.up[i["vm-a"]].keys() == {i["esx01"], i["NFS1"], i["DS2"]}


def test_cards_list_every_volume_and_datastore(reg):
    from app.services import entities
    db, i = reg  # noqa: F811
    st = entities._ds_storage(db, db.get(Ci, i["DS2"]))
    assert (st["volume"], st["array"], [(o["volume"], o["array"]) for o in st["others"]]) == ("/vol/fv2/lun1", "ONTAP-01", [("/vol/fv2/lun2", "ONTAP-01")])
    assert entities._ds_storage(db, db.get(Ci, i["NFS1"]))["others"] == []


def test_prechange_on_a_datastore_takes_every_vm_with_data(reg, monkeypatch):
    from app import data_access
    from app.prechange import service
    db, i = reg  # noqa: F811
    vms = [{"vcenterKey": "vct", "vm": n, "instanceUuid": f"u-{n}", "host": "esx01", "cluster": "PRD", "isPoweredOn": True, "ramGB": 8, "vcpu": 2, "datastore": d}
           for n, d in MAIN.items()]
    hosts = [{"vcenterKey": "vct", "host": "esx01", "cluster": "PRD", "ramGB": 512, "cores": 32}]
    monkeypatch.setattr(data_access, "get_latest_combined", lambda d, keys=None, include_import=True, runs=None: (hosts, vms, []))
    db.query(DatastoreState).filter_by(ds_key="d2").update({"vm_count": 5})
    _crit(db, i["DS1"], "DS1 đầy")                                                 # main datastore of vm-a, not the target
    r = service.report(db, "datastore:vct:DS2", now=T0)
    assert [v["vm"] for v in r["vms"]] == ["vm-a", "vm-d"]
    assert [v["datastore"] for v in r["vms"]] == ["DS2 (chính: DS1)", "DS2 (chính: NFS1)"]
    unlisted = lambda r: [(x["level"], x["text"][:9]) for x in r["reasons"] if x["kind"] == "datastore_vms"]  # noqa: E731
    assert unlisted(r) == [("bad", "1 VM có đ")]                                    # "gone" has data there, not in the inventory
    db.query(VmDatastoreState).filter_by(vm="gone").delete()
    db.commit()
    assert unlisted(service.report(db, "datastore:vct:DS2", now=T0)) == [("info", "3 VM khác")]
    assert not [x for x in r["reasons"] if x["level"] == "crit"]                   # DS1's problem does not block a change on DS2
