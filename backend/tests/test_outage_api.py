"""Mô phỏng sự cố, API (outage/service.py + routers/outage.py): rights, validation, a cluster / datastore / vCenter outage with numbers,
owner filter (totals = rows), restoreMBps from FULL jobs, `at` clamp, site / storage-unit configuration."""
import datetime as dt
from types import SimpleNamespace as NS

import pytest
from fastapi.testclient import TestClient

from app import data_access, infra
from app.database import SessionLocal
from app.dr.models import BackupImage
from app.models import BackupJob, DatastoreState
from app.outage import service
from app.outage.models import OutageSite, OutageSiteMember, OutageStorageUnit
from app.showback.models import UnitPrice
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)
from test_owner_access import HOSTS, VMS, owners  # noqa: F401  (fixtures: two owners, their systems and VMs)
from test_spend_opex import _login, admin, app_  # noqa: F401  (fixtures)

LATEST = dt.datetime.utcnow().replace(microsecond=0) - dt.timedelta(hours=1)
H = HOSTS + [{"host": "esx-p2", "cluster": "PRD", "cores": 32, "ramGB": 512, "vcenterKey": "vc-acc", "status": "connected", "clusterHa": True}]
V = [{**v, "ipAddress": f"10.1.0.{i}"} for i, v in enumerate(VMS, 1)]


@pytest.fixture()
def world(app_, owners, monkeypatch):  # noqa: F811
    hosts = [{"status": "connected", "clusterHa": True, **h} for h in H]
    meta = [{"vcenterKey": "vc-acc", "source": "vcenter", "finishedAt": LATEST.isoformat() + "Z"}]
    monkeypatch.setattr(data_access, "get_latest_combined", lambda db, keys=None, include_import=True, runs=None: (hosts, V, meta))
    monkeypatch.setattr(service, "_vcenter_cfg", lambda: {"vc-acc": NS(name="Acc", platform="vmware"), "vc-dr": NS(name="DR", platform="proxmox")})
    s = SessionLocal()
    for k, n, free in (("datastore-1", "DS1", 1000), ("datastore-2", "DS2", 5000)):
        s.add(DatastoreState(vcenter_key="vc-acc", ds_key=k, name=n, free_gb=free, host_count=3, clusters='["PRD"]'))
    s.commit()
    s.close()
    yield
    s = SessionLocal()
    for m in (BackupJob, BackupImage, DatastoreState, OutageStorageUnit, OutageSiteMember, UnitPrice):
        s.query(m).delete()
    s.query(OutageSite).update({OutageSite.dr_site: None})
    s.query(OutageSite).delete()
    s.commit()
    s.close()


def get(c, **q):
    t = q.pop("t")
    return c.get("/api/outage", params={"t": t, **q})


# ---------------------------------------------------------------- rights and validation
def test_rights(world, app_, admin, owners):  # noqa: F811
    assert TestClient(app_).get("/api/outage?t=vcenter:vc-acc").status_code == 401
    assert _login(app_, "owner.a@corp.example").get("/api/outage?t=vcenter:vc-acc").status_code == 403
    assert _login(app_, "owner.a@corp.example").get("/api/outage/targets").status_code == 403
    v = _login(app_, "viewer1")
    assert v.get("/api/outage?t=vcenter:vc-acc").status_code == 200
    assert v.get("/api/outage/config").status_code == 403
    assert v.put("/api/outage/sites", json={"sites": []}).status_code == 403
    assert v.put("/api/outage/storage-units/1", json={"location": None}).status_code == 403


def test_bad_targets(world, admin):
    assert admin.get("/api/outage").status_code == 422                               # nothing chosen
    assert admin.get("/api/outage?t=bogus:x").status_code == 422
    assert admin.get("/api/outage?t=host:vc-acc").status_code == 422                 # host needs vCenter and name
    r = admin.get("/api/outage?t=host:vc-acc:nope&t=cluster:vc-acc:PRD")
    assert r.status_code == 422 and "nope" in r.json()["detail"]
    assert admin.get("/api/outage?t=vcenter:vc-acc&at=not-a-date").status_code == 422
    assert admin.get("/api/outage?t=vcenter:vc-acc&streams=0").status_code == 422


# ---------------------------------------------------------------- simulation
def test_cluster_down(world, admin):
    r = get(admin, t="host:vc-acc:esx-p1").json()                                   # esx-p2 survives: 3 VMs restart by HA
    assert {x["vm"]: x["state"] for x in r["vms"]} == {"acc-a1": "ha", "acc-a2": "ha", "acc-b1": "ha"}
    assert all(x["ip"].startswith("10.1.0.") for x in r["vms"])
    for k in ("kpi", "systems", "timeline", "scenario", "coverage", "params", "assumptions", "dataAt"):
        assert k in r
    assert r["kpi"]["vmStates"]["ha"] == 3 and r["params"]["restoreMBps"] == 200 and r["params"]["restoreMBpsSource"] == "mặc định"
    assert r["coverage"] == {"poweredOnVms": 6, "withSystem": 4, "withBackup": 0}
    c = get(admin, t="cluster:vc-acc:PRD").json()                                   # both hosts dead: nowhere to restart
    assert c["kpi"]["vmStates"]["wait_repair"] == 3 and c["kpi"]["recoveryHours"] == 72


def test_datastore_down_restores_only_vms_with_a_backup(world, admin):
    s = SessionLocal()
    t = dt.datetime.utcnow() - dt.timedelta(days=1)
    s.add(BackupImage(nbu_key="nbu", backup_id="b1", client_key="acc-a1", client="acc-a1", policy="p", kind="FULL", backup_time=t,
                      expires_at=dt.datetime.utcnow() + dt.timedelta(days=30), kbytes=50 * 1024 * 1024, storage_units='[["stu-1", null]]'))
    s.commit()
    s.close()
    r = get(admin, t="datastore:vc-acc:DS1").json()
    st = {x["vm"]: x["state"] for x in r["vms"]}
    assert st["acc-a1"] == "restore_local" and st["acc-a2"] == "lost"
    a1 = next(x for x in r["vms"] if x["vm"] == "acc-a1")
    # 50 GB at 200 MB/s = 256 s = 4,27 min, plus 5 min start-up
    assert a1["downHours"] == pytest.approx((50 * 1024 / 200 / 60 + 5) / 60)
    assert r["deadDatastores"][0]["name"] == "DS1"
    assert r["kpi"]["lostVms"] == 5 and r["kpi"]["assumptions"]["assumedRestorePoints"] == 1       # unit stu-1 has no declared place


def test_owner_filter_recomputes_everything(world, admin, owners):  # noqa: F811
    full = get(admin, t="vcenter:vc-acc").json()
    assert any(s["systemId"] is None for s in full["systems"])                       # "Chưa có owner" when not filtered
    part = get(admin, t="vcenter:vc-acc", systems=str(owners["A"])).json()
    assert sorted(x["vm"] for x in part["vms"]) == ["acc-a1", "acc-a2"]
    assert [s["systemId"] for s in part["systems"]] == [owners["A"]]
    assert part["ownerScope"].startswith("Đang lọc theo owner")
    assert sum(part["kpi"]["vmStates"].values()) == len(part["vms"]) == sum(s["vms"] for s in part["systems"]) == 2
    assert part["kpi"]["totalCost"] == sum(x["cost"] for x in part["vms"]) == sum(s["cost"] for s in part["systems"])
    assert part["kpi"]["totalCost"] < full["kpi"]["totalCost"] or full["kpi"]["totalCost"] == 0
    assert part["coverage"]["poweredOnVms"] == 2 and part["coverage"]["withSystem"] == 2


def test_at_is_clamped(world, admin):
    future = get(admin, t="vcenter:vc-acc", at="2999-01-01T00:00:00Z").json()
    assert dt.datetime.fromisoformat(future["at"].replace("Z", "+00:00")).replace(tzinfo=None) <= dt.datetime.utcnow() + dt.timedelta(seconds=2)
    past = get(admin, t="vcenter:vc-acc", at="2020-01-01T00:00:00Z").json()
    assert past["at"] == past["dataAt"] == LATEST.isoformat() + "+00:00"
    assert get(admin, t="vcenter:vc-acc").json()["at"] == past["at"]                 # default = latest sync


def test_restore_speed_from_full_jobs(db):  # noqa: F811
    GB = 1024 * 1024

    def job(i, gb, mbps, kind="Full Backup", status=0):
        db.add(BackupJob(nbu_key="n", job_id=i, category="backup", status=status, schedule_type=kind, kbytes=gb * GB,
                         elapsed_sec=gb * 1024 / mbps, start_time=dt.datetime(2026, 11, i)))
    assert service.restore_mbps(db) == (200.0, "mặc định")
    job(1, 20, 100)
    job(2, 20, 300)
    job(3, 20, 500)
    job(4, 5, 900)                                                                   # under 10 GB: ignored
    job(5, 20, 900, kind="Differential Incremental Backup")                          # not FULL: ignored
    job(6, 20, 900, status=71)                                                       # failed: ignored
    db.commit()
    assert service.restore_mbps(db) == (300.0, "suy từ job FULL")
    db.query(BackupJob).delete()
    job(1, 20, 5000)
    db.commit()
    assert service.restore_mbps(db)[0] == 1000.0                                      # clamped
    db.query(BackupJob).delete()
    job(1, 20, 5)
    db.commit()
    assert service.restore_mbps(db)[0] == 20.0


def test_explicit_restore_speed(world, admin):
    p = get(admin, t="vcenter:vc-acc", restoreMBps=400).json()["params"]
    assert (p["restoreMBps"], p["restoreMBpsSource"]) == (400, "nhập tay")


# ---------------------------------------------------------------- targets
def test_targets(world, admin, owners):  # noqa: F811
    from app.outage.calc import parse_target
    items = admin.get("/api/outage/targets").json()["items"]
    ids = {i["id"] for i in items}
    assert {"site:vc-acc", "vcenter:vc-acc", "cluster:vc-acc:PRD", "host:vc-acc:esx-p1", "datastore:vc-acc:DS1"} <= ids
    assert all(parse_target(i)["type"] == i.split(":")[0] for i in ids)
    mine = {i["id"] for i in admin.get(f"/api/outage/targets?systems={owners['C']}").json()["items"]}   # system C runs on UAT only
    assert "cluster:vc-acc:UAT" in mine and "cluster:vc-acc:PRD" not in mine and "host:vc-acc:esx-u1" in mine


# ---------------------------------------------------------------- configuration
def test_sites_config(world, admin):
    sites = {"sites": [{"name": "DC", "drSite": "DR", "vcenters": ["vc-acc"]}, {"name": "DR", "vcenters": ["vc-dr"]}]}
    r = admin.put("/api/outage/sites", json=sites)
    assert r.status_code == 200
    assert any("khác nền tảng" in w for w in r.json()["warnings"])                   # DR is Proxmox, DC is VMware
    cfg = admin.get("/api/outage/config").json()
    assert {s["name"]: (s["drSite"], s["vcenters"]) for s in cfg["sites"]} == {"DC": ("DR", ["vc-acc"]), "DR": (None, ["vc-dr"])}
    assert {v["key"]: v["site"] for v in cfg["vcenters"]} == {"vc-acc": "DC", "vc-dr": "DR"}
    ids = {i["id"] for i in admin.get("/api/outage/targets").json()["items"]}
    assert {"site:DC", "site:DR"} <= ids and "site:vc-acc" not in ids
    bad = [{"sites": [{"name": "DC", "drSite": "DC", "vcenters": []}]},                       # DR of itself
           {"sites": [{"name": "DC", "vcenters": ["vc-nope"]}]},                              # no such vCenter
           {"sites": [{"name": "x" * 65, "vcenters": []}]},
           {"sites": [{"name": "", "vcenters": []}]},
           {"sites": [{"name": "A", "vcenters": ["vc-acc"]}, {"name": "B", "vcenters": ["vc-acc"]}]},
           {"sites": [{"name": "A", "drSite": "Z", "vcenters": []}]},
           {"sites": [{"name": "A", "vcenters": []}, {"name": "A", "vcenters": []}]},
           {"sites": "x"}]
    for b in bad:
        assert admin.put("/api/outage/sites", json=b).status_code == 422, b
    assert len(admin.get("/api/outage/config").json()["sites"]) == 2                  # nothing changed by the refused ones
    assert admin.put("/api/outage/sites", json={"sites": []}).json()["sites"] == []


def test_storage_unit_location(world, admin):
    s = SessionLocal()
    u = OutageStorageUnit(nbu_key="nbu", name="stu-1")
    s.add(u)
    s.commit()
    uid = u.id
    s.close()
    put = lambda **b: admin.put(f"/api/outage/storage-units/{uid}", json=b)           # noqa: E731
    assert put(location="site", site="nowhere").status_code == 422
    assert put(location="array").status_code == 422
    assert put(location="moon").status_code == 422
    assert admin.put("/api/outage/storage-units/999999", json={"location": None}).status_code == 404
    unit = lambda r: next(x for x in r.json()["units"] if x["id"] == uid)             # noqa: E731
    r = put(location="site", site="vc-acc")                                           # a vCenter without a declared site is a site
    assert (unit(r)["location"], unit(r)["site"], unit(r)["updatedBy"]) == ("site", "vc-acc", "admin")
    r = put(location="array", site="vc-acc", arraySourceKey="pure-1")
    assert (unit(r)["location"], unit(r)["site"], unit(r)["arraySourceKey"]) == ("array", None, "pure-1")
    r = put(location="offsite")
    assert (unit(r)["site"], unit(r)["arraySourceKey"]) == (None, None)
    assert unit(put(location=None))["location"] is None


def test_datastore_keys_helper(world):
    s = SessionLocal()
    try:
        assert infra.datastore_keys(s) == {("vc-acc", "DS1"): "datastore-1", ("vc-acc", "DS2"): "datastore-2"}
    finally:
        s.close()


# ---------------------------------------------------------------- Gate 2 fixes (T-46b)
def test_owner_filter_keeps_vm_times_and_assumptions(world, admin, owners):  # noqa: F811
    s = SessionLocal()
    t = dt.datetime.utcnow() - dt.timedelta(days=1)
    for c in ("acc-a1", "acc-b1"):
        s.add(BackupImage(nbu_key="nbu", backup_id=c, client_key=c, client=c, policy="p", kind="FULL", backup_time=t,
                          expires_at=dt.datetime.utcnow() + dt.timedelta(days=30), kbytes=50 * 1024 * 1024, storage_units='[["stu-1", null]]'))
    s.commit()
    s.close()
    q = dict(t="datastore:vc-acc:DS1", streams=1)
    full = get(admin, **q).json()
    part = get(admin, systems=str(owners["A"]), **q).json()
    by = {x["vm"]: x for x in full["vms"]}
    assert part["vms"] and all(x["downHours"] == by[x["vm"]]["downHours"] and x["doneMin"] == by[x["vm"]]["doneMin"] for x in part["vms"])
    fa, pa = full["kpi"]["assumptions"], part["kpi"]["assumptions"]
    assert all(pa[k] <= fa[k] for k in fa) and pa["assumedRestorePoints"] == sum(
        bool(x["restorePoint"] and x["restorePoint"]["assumed"]) for x in part["vms"])
    assert part["scope"] == "incident" and part["deadDatastores"] == full["deadDatastores"]


def test_units_follow_renamed_and_merged_sites(world, admin):
    s = SessionLocal()
    s.add_all([OutageStorageUnit(nbu_key="n", name="by-vc", location="site", site="vc-acc"),
               OutageStorageUnit(nbu_key="n", name="old", location="site", site="Old"),
               OutageStorageUnit(nbu_key="n", name="by-name", location="site", site="DC")])
    s.commit()
    try:
        vcs = {"vc-acc", "vc-dr"}
        site_of = lambda sites: {k[1]: (v["location"], v["site"]) for k, v in service._units(s, sites, vcs).items()}   # noqa: E731
        assert site_of({}) == {"by-vc": ("site", "vc-acc"), "old": (None, None), "by-name": (None, None)}       # Old / DC no longer exist
        got = site_of({"DC": {"vcenters": ["vc-acc"]}})
        assert got["by-vc"] == ("site", "DC") and got["by-name"] == ("site", "DC") and got["old"] == (None, None)
    finally:
        s.close()
    r = admin.put("/api/outage/sites", json={"sites": [{"name": "DC", "vcenters": ["vc-acc"]}]})
    assert [w for w in r.json()["warnings"] if "Old" in w] and not [w for w in r.json()["warnings"] if "by-vc" in w or "by-name" in w]


def test_unknown_site_vcenter_array_and_bad_input(world, admin):
    for t, name in (("site:nowhere", "nowhere"), ("vcenter:vc-none", "vc-none"), ("array:zzz", "zzz")):
        r = admin.get("/api/outage", params={"t": t})
        assert r.status_code == 422 and "Không có trong dữ liệu" in r.json()["detail"] and name in r.json()["detail"]
    assert get(admin, t="site:vc-acc").status_code == 200
    assert admin.get("/api/outage", params={"t": "vcenter:vc-acc", "at": "9999-12-31T23:59:59-05:00"}).status_code == 422
    r = admin.get("/api/outage", params={"t": "host:vc-acc:" + "x" * 400})
    assert r.status_code == 422 and len(r.json()["detail"]) < 300 and "Mục tiêu không hợp lệ" in r.json()["detail"]
    assert "Mục tiêu không hợp lệ" in admin.get("/api/outage?t=bogus:x").json()["detail"]
    for b in ({"sites": ["x"]}, {"sites": [{"name": "A", "vcenters": "vc-acc"}]}, {"sites": [{"name": "A", "vcenters": [1]}]},
              {"sites": [None]}):
        assert admin.put("/api/outage/sites", json=b).status_code == 422, b


def test_stale_vcenter_warning(world, admin, monkeypatch):
    hosts = [{"status": "connected", "clusterHa": True, **h} for h in H]
    meta = [{"vcenterKey": "vc-acc", "finishedAt": LATEST.isoformat() + "Z"},
            {"vcenterKey": "vc-old", "finishedAt": (LATEST - dt.timedelta(hours=30)).isoformat() + "Z"}]
    monkeypatch.setattr(data_access, "get_latest_combined", lambda db, keys=None, include_import=True, runs=None: (hosts, V, meta))
    r = get(admin, t="vcenter:vc-acc").json()
    assert r["warnings"] == ["Dữ liệu vCenter vc-old cũ hơn 24 giờ."] and r["dataOldestAt"] < r["dataAt"]
    assert get(admin, t="vcenter:vc-acc").json()["dataAt"].startswith(LATEST.isoformat()[:19])
