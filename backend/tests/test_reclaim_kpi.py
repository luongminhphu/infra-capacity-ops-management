"""Dọn rác hệ thống (showback/reclaim.py), SPOF rules X04 / X05, KPI 12 tháng (kpi.py)."""
import datetime as dt
import json
from types import SimpleNamespace

from app.capacity import right_vcpu
from app.correlation import index, rules
from app.showback.reclaim import cpu_history, empty_datastores, pick, ram_candidate, rightsize_ram
from test_spend_opex import _login, admin, app_  # noqa: F401  (fixtures)

NOW = dt.datetime(2026, 11, 27, 8, 0)


def _load(vcpu, busy, peak, days=20, on=True):
    return {"isPoweredOn": on, "vcpu": vcpu, "cpuBusyPct": busy, "cpuPeakPct": peak, "cpuDays": days}


def test_right_vcpu():
    assert right_vcpu(_load(16, 12.0, 20.0)) == 8          # ceil(16 × 12 / 70) = 3, never below half
    assert right_vcpu(_load(16, 40.0, 50.0)) == 10         # ceil(9,14) = 10
    assert right_vcpu(_load(16, 45.0, 50.0)) == 12         # ceil(10,3) = 11 → even
    assert right_vcpu(_load(16, 12.0, 70.0)) == 12         # month-end peak: ceil(11,2)
    assert right_vcpu(_load(8, 60.0, 65.0)) is None        # ceil(6,86) = 7 → 8
    assert right_vcpu(_load(4, 1.0, 2.0)) == 2 and right_vcpu(_load(2, 1.0, 2.0)) is None
    assert right_vcpu(_load(5, 1.0, 2.0)) is None          # 3 → 4: a cut of 1 is noise
    assert right_vcpu(_load(16, 5.0, 9.0, days=13)) is None and right_vcpu(_load(16, None, None, None)) is None
    assert right_vcpu(_load(16, 5.0, 9.0, on=False)) is None


def test_cpu_history_counts_vms_not_judged():
    vms = [{"vcenterKey": "vc", "vm": n, **r} for n, r in (("a", _load(8, 1, 2, 3)), ("b", _load(8, None, None, None)), ("c", _load(8, 1, 2, 14)),
                                                           ("d", _load(2, None, None, None)), ("e", _load(8, 1, 2, 0)))]
    assert cpu_history(vms, {("vc", n) for n in "abcd"}) == {"minDays": 14, "missing": 1, "collecting": 1}


def test_rightsize_ram():
    assert rightsize_ram(32, 30.0) == 16                   # ceil(32 × 30 / 80) = 12 but never below half (16)
    assert rightsize_ram(32, 50.0) == 20                   # ceil(20)
    assert rightsize_ram(8, 10.0) == 4                     # floor 4 GB
    assert rightsize_ram(16, 90.0) == 16                   # never above today


def test_ram_candidate_gates():
    mem = {"peakPct": 30.0, "trendDays": 29, "totalGB": 31.4}
    on = {"isPoweredOn": True, "ramGB": 32}
    assert ram_candidate(on, mem) == 16
    assert ram_candidate({**on, "isPoweredOn": False}, mem) is None
    assert ram_candidate(on, None) is None                             # no single trusted host
    assert ram_candidate(on, {**mem, "trendDays": 20}) is None         # < 28 days
    assert ram_candidate(on, {**mem, "totalGB": 24.0}) is None         # Zabbix total off by > 10 %
    assert ram_candidate({"isPoweredOn": True, "ramGB": 6}, {**mem, "totalGB": 6.0}) == 4      # cut of exactly 2 GB
    assert ram_candidate({"isPoweredOn": True, "ramGB": 5}, {**mem, "totalGB": 5.0}) is None   # 5 → 4: cut < 2 GB


def _ds(vc, key, vms=0, ds_type="VMFS", hosts=4, naa="naa.624A9370aa", nfs=None, accessible=True, maintenance="normal"):
    return SimpleNamespace(vcenter_key=vc, ds_key=key, name=f"DS-{key}", ds_type=ds_type, capacity_gb=2048.0, free_gb=2046.4,
                           accessible=accessible, maintenance=maintenance, host_count=hosts,
                           vm_count=vms, backing=json.dumps({"naa": [naa] if naa else [], "nfsPath": nfs}))


def test_empty_datastores():
    got = empty_datastores([_ds("vc", "a")])
    assert [(r["vm"], r["saving"], r["kind"]) for r in got] == [("DS-a", 0, "empty_datastore")]
    assert "đã dùng 1,6 / 2.048,0 GB" in got[0]["reason"]
    # same LUN on a second vCenter (NAA case / prefix differ): one row; a VM there → not a candidate
    both = empty_datastores([_ds("vc", "a"), _ds("vc2", "b", naa="naa.624a9370AA")])
    assert len(both) == 1 and "thấy ở 2 vCenter" in both[0]["reason"]
    assert empty_datastores([_ds("vc", "a"), _ds("vc2", "b", vms=3, naa="624a9370aa")]) == []
    # NFS export by path across vCenters (IP vs FQDN mount): one VM anywhere keeps it
    assert empty_datastores([_ds("vc", "n", ds_type="NFS", naa=None, nfs="/vol/iso/"),
                             _ds("vc2", "m", ds_type="NFS41", naa=None, nfs="/vol/iso", vms=1)]) == []
    for skip in (_ds("vc", "a", vms=1), _ds("vc", "a", hosts=1), _ds("vc", "a", ds_type="vsan"), _ds("vc", "a", ds_type="dir"),
                 _ds("vc", "a", ds_type="nutanix"), _ds("vc", "a", accessible=False), _ds("vc", "a", maintenance="inMaintenance")):
        assert empty_datastores([skip]) == []


def _ctx(**kw):

    c = index.Ctx(now=NOW)
    c.fam_ok = {"virtualization": True}
    for k, v in kw.items():
        setattr(c, k, v)
    return c


def _run(rid, c):
    return rules.RULES[rid].fn(c, dict(rules.RULES[rid].params))


def test_pick_right_size_and_one_row_per_vm():
    fs = [{"type": "vm_overprovision", "entity": "a", "vcenterKey": "vc", "vcpuAfter": 6},
          {"type": "vm_overprovision", "entity": "b", "vcenterKey": "vc", "vcpuAfter": 4}, {"type": "vm_idle", "entity": "b", "vcenterKey": "vc"}]
    got = pick(fs)
    assert [(k, f["entity"], a) for k, f, a in got] == [("idle", "b", None), ("rightsize", "a", 6)]


def test_x04_whole_system_on_one_datastore():
    sys1 = {"code": "SYS-0001", "name": "Core", "criticality": 1, "hasOwner": True}
    sys2 = {"code": "SYS-0002", "name": "Web", "criticality": 3, "hasOwner": True}
    cis = {i: {"name": f"ci{i}", "attrs": {"powerOn": True}} for i in (1, 2, 3, 4, 50, 51)}
    links = [(1, 50, "stored_on", "strong"), (2, 50, "stored_on", "strong"),          # Core: both VMs on DS 50
             (3, 50, "stored_on", "strong"), (4, 51, "stored_on", "strong")]          # Web: spread
    f = _run("X04", _ctx(cis=cis, links=links, systems={1: sys1, 2: sys1, 3: sys2, 4: sys2}))
    assert [(x.subject, x.level, x.ci_id) for x in f] == [("SYS-0001|50", "bad", 50)]
    x04 = lambda *more: [x.subject for x in _run("X04", _ctx(cis=cis, links=[*links, *more], systems={1: sys1, 2: sys1, 3: sys2, 4: sys2}))]  # noqa: E731
    assert x04((1, 51, "stored_on", "strong")) == ["SYS-0001|50"]                          # {50, 51} and {50}: 50 still stops both
    assert x04((4, 50, "stored_on", "strong")) == ["SYS-0001|50", "SYS-0002|50"]
    assert x04((1, 51, "stored_on", "strong"), (2, 51, "stored_on", "strong")) == ["SYS-0001|50"]    # two shared datastores: one finding
    assert x04((4, 50, "stored_on", "weak")) == ["SYS-0001|50"]                            # not there for a day yet


def test_x05_critical_system_with_one_vm():
    cis = {1: {"name": "core-01", "attrs": {"powerOn": True}}, 2: {"name": "core-02", "attrs": {"powerOn": False}},
           3: {"name": "web-01", "attrs": {"powerOn": True}}}
    systems = {1: {"code": "SYS-0001", "name": "Core", "criticality": 2, "hasOwner": True},
               2: {"code": "SYS-0001", "name": "Core", "criticality": 2, "hasOwner": True},
               3: {"code": "SYS-0003", "name": "Web", "criticality": 3, "hasOwner": True}}       # mức 3: no finding
    assert [(x.subject, x.ci_id) for x in _run("X05", _ctx(cis=cis, systems=systems))] == [("SYS-0001", 1)]


def test_reclaim_and_kpi_api(app_, admin, monkeypatch):
    from app import kpi
    from app.database import SessionLocal
    from app.dsfiles.models import DsFileFinding, DsScanState
    from app.models import DatastoreState, MetricPoint
    now = dt.datetime.utcnow()
    with SessionLocal() as db:
        for i, (path, seen, ago) in enumerate((("[DS-SPARE] a/x.vmdk", 2, 1), ("[DS-SPARE] a/once.vmdk", 1, 1), ("[DS-SPARE] a/old.vmdk", 3, 400))):
            db.add(DsFileFinding(vcenter_key="vc-x", ds_key="datastore-9", path=path, path_key=f"k{i}", kind="orphan_vmdk", size_gb=12.5, files=2,
                                 modified_at=now - dt.timedelta(days=30), first_seen=now - dt.timedelta(days=9),
                                 last_seen=now - dt.timedelta(hours=ago), seen_count=seen))
        db.add(DsScanState(vcenter_key="vc-x", ds_key="datastore-9", ds_name="DS-SPARE", scanned_at=now, finished_at=now, status="ok", file_count=5,
                           verified_at=now))
        db.add(DatastoreState(vcenter_key="vc-x", ds_key="datastore-9", name="DS-SPARE", ds_type="VMFS", capacity_gb=100, free_gb=90,
                              host_count=2, vm_count=0, backing='{"naa": ["naa.1"]}'))
        db.commit()
    from app.config import Settings
    monkeypatch.setattr(Settings, "vmware_vcenters", lambda self: [SimpleNamespace(key="vc-x", name="VC X", ds_scan=True)])   # a Proxmox / removed source is not listed
    r = admin.get("/api/showback/reclaim")
    assert r.status_code == 200 and set(r.json()["byKind"]) == {"decommission", "idle", "rightsize", "rightsize_ram", "snapshot", "empty_datastore",
                                                                     "orphan_vmdk", "orphan_snapshot", "unregistered_vm", "idle_license"}
    assert all("systemId" in g for g in r.json()["bySystem"])             # the page links each group to #/systems?id=
    ds = [x for x in r.json()["items"] if x["kind"] == "empty_datastore" and x["vcenterKey"] == "vc-x"]
    assert [(x["vm"], x["saving"], x["ip"]) for x in ds] == [("DS-SPARE", 0, None)]      # no money, not in bySystem
    files = [x for x in r.json()["items"] if x.get("object") == "file"]       # seen 2 and fresh only (seen 1 / 400 h-old are out)
    assert [(x["vm"], x["saving"], x["ip"], x["system"]) for x in files] == [("[DS-SPARE] a/x.vmdk", 0, None, None)]
    assert "12,5 GB tối đa, 2 file" in files[0]["reason"] and "thấy 2 lượt quét" in files[0]["reason"]
    assert r.json()["byKind"]["orphan_vmdk"]["sizeGb"] == 12.5
    assert r.json()["scan"][0]["key"] == "vc-x" and r.json()["scan"][0]["ok"] == 1
    assert sum(g["count"] for g in r.json()["bySystem"]) == len(r.json()["items"]) - len(ds) - len(files)
    from app.scope import OwnerScope
    from app.showback import reclaim
    with SessionLocal() as db:       # the same file rows exist, but an owner filter hides infrastructure rows
        d = reclaim.report(db, osc=OwnerScope.from_query(owners="nobody@x.vn"))
    assert not [x for x in d["items"] if x.get("object")] and d["scan"] is None
    x = admin.get("/api/showback/reclaim.xlsx")
    import io
    from openpyxl import load_workbook
    assert x.status_code == 200 and load_workbook(io.BytesIO(x.content)).sheetnames == ["Đề xuất", "Theo hệ thống", "Bớt host", "Chưa xét giảm vCPU", "Đã dọn"]
    with SessionLocal() as db:
        db.query(MetricPoint).filter(MetricPoint.kind == "kpi").delete()
        db.query(DatastoreState).filter(DatastoreState.vcenter_key == "vc-x").delete()
        db.query(DsFileFinding).filter(DsFileFinding.vcenter_key == "vc-x").delete()
        db.query(DsScanState).filter(DsScanState.vcenter_key == "vc-x").delete()
        db.commit()
    assert kpi.maybe_record()["points"] >= 2                             # xcheckOpen + incidentsOpen at least
    with SessionLocal() as db:                                           # no showback prices: no "0 đ" point recorded
        assert not db.query(MetricPoint).filter(MetricPoint.kind == "kpi", MetricPoint.metric == "reclaimSaving").count()
    assert kpi.maybe_record() is None                                    # once per Vietnam day
    h = _login(app_, "viewer1").get("/api/kpi").json()
    assert len(h["months"]) == 12 and len(h["mttrMin"]) == 12 and len(h["slaOnTargetPct"]) == 12
    assert h["series"]["xcheckOpen"][-1] is not None                     # today's point lands in the current month
    with SessionLocal() as db:
        db.query(MetricPoint).filter(MetricPoint.kind == "kpi").delete()
        db.commit()


def test_idle_license_row(app_, monkeypatch):
    from app.database import SessionLocal
    from app.scope import OwnerScope
    from app.showback import reclaim
    from app.vclicense import service as vcl
    from app.vclicense.models import VcLicenseAssign, VcLicenseState
    from app.config import Settings
    monkeypatch.setattr(Settings, "vmware_vcenters", lambda self: [SimpleNamespace(key="vc-x", name="VC X", ds_scan=False)])
    lic = {"keyId": "esx.x:ZQ9X7", "keyTail": "ZQ9X7", "name": "vSphere Ent Plus", "editionKey": "esx.x", "costUnit": "cpuPackage",
           "total": 64, "used": 0, "expiresAt": None, "eval": False}
    with SessionLocal() as db:
        vcl.store(db, "vc-x", {"licenses": {"licenses": [lic], "assignments": []}})
        db.commit()
        d = reclaim.report(db)
        row = [r for r in d["items"] if r["kind"] == "idle_license"]
        assert [(r["vm"], r["object"], r["saving"], r["ip"], r["system"], r["vcenterKey"]) for r in row] == \
            [("vSphere Ent Plus …ZQ9X7", "license", 0, None, None, "vc-x")]
        assert row[0]["reason"] == "64 cpuPackage, vĩnh viễn. Ứng viên — kiểm trước khi gỡ"
        assert d["byKind"]["idle_license"]["object"] == "license" and d["byKind"]["idle_license"]["count"] == 1
        assert not [r for r in reclaim.report(db, osc=OwnerScope.from_query(owners="nobody@x.vn"))["items"] if r["kind"] == "idle_license"]
        monkeypatch.setattr("app.features.is_on", lambda f, k: False)
        assert not [r for r in reclaim.report(db)["items"] if r["kind"] == "idle_license"]
        assert "idle_license" not in reclaim.report(db)["byKind"]      # module off: no tile reading "0"
        for m in (VcLicenseAssign, VcLicenseState):
            db.query(m).delete()
        db.commit()


def test_demo_has_a_spare_datastore():
    from app.config import VCenterConfig
    from app.vcenter import demo_generator
    cfg = VCenterConfig("vc1", "vc1", "demo", 443, "", "", False, demo=True)
    hosts, vms = demo_generator.collect_inventory(cfg)
    spare = [d for d in demo_generator.collect_extras(cfg, hosts, vms)["datastores"] if d["vmCount"] == 0]
    assert [(d["name"].endswith("-SPARE"), d["hostCount"] >= 2) for d in spare] == [(True, True)]
