"""VC-3 virtual disks: what is read from real vim objects, which disks a VMware backup leaves out, and the IOPS limit cause."""
import datetime as dt
import json

import pytest
from pyVmomi import vim

from app.baseline import service as baseline
from app.baseline.models import CfgFactState
from app.contention import diagnose
from app.dr import disks, service
from app.models import BackupJob
from app.vcenter import config_facts
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)
from test_vm_advice import _keys, _run

Disk = vim.vm.device.VirtualDisk
NOW = dt.datetime(2026, 12, 14, 3, 0)


def _dev(label, backing, gb=10, limit=None):
    d = Disk(key=2000, capacityInKB=gb * 1024 ** 2, capacityInBytes=gb * 1024 ** 3, backing=backing, deviceInfo=vim.Description(label=label, summary=""))
    if limit is not None:
        d.storageIOAllocation = vim.StorageResourceManager.IOAllocationInfo(limit=limit)
    return d


def _flat(**kw):
    return Disk.FlatVer2BackingInfo(fileName="[DS1] a/a.vmdk", datastore=vim.Datastore("datastore-11"), **kw)


def _facts(devices):
    vm = {"summary": vim.vm.Summary(config=vim.vm.Summary.ConfigSummary(name="db01"), runtime=vim.vm.RuntimeInfo(powerState="poweredOff"))}
    return config_facts._vm_facts({"vm-1": (None, vm)}, {}, devices)[0]["facts"]


def test_disks_read_from_vim_objects():
    rdm = lambda mode: Disk.RawDiskMappingVer1BackingInfo(fileName="[DS1] a/r.vmdk", compatibilityMode=mode, diskMode="independent_persistent", datastore=vim.Datastore("datastore-11"))  # noqa: E731
    got = _facts({"vm-1": {"config.hardware.device": [
        _dev("Hard disk 1", _flat(diskMode="persistent", thinProvisioned=True), limit=-1),
        _dev("Hard disk 2", _flat(diskMode="independent_persistent", eagerlyScrub=True), 500, 0),
        _dev("Hard disk 3", rdm("physicalMode"), 200), _dev("Hard disk 4", rdm("virtualMode"), limit=500),
        _dev("Hard disk 5", _flat(diskMode="independent_nonpersistent")), vim.vm.device.VirtualCdrom(key=3000)]}})["disks"]
    ds = {"ds": "datastore-11"}
    assert got == [{"name": "Hard disk 1", "gb": 10.0, "type": "thin", **ds},
                   {"name": "Hard disk 2", "gb": 500.0, "type": "eager", **ds, "mode": "independent_persistent"},
                   {"name": "Hard disk 3", "gb": 200.0, "type": "rdmPhysical", **ds, "mode": "independent_persistent"},
                   {"name": "Hard disk 4", "gb": 10.0, "type": "rdmVirtual", **ds, "mode": "independent_persistent", "iopsLimit": 500},
                   {"name": "Hard disk 5", "gb": 10.0, "type": "thick", **ds, "mode": "independent_nonpersistent"}]
    assert [disks.why_left_out(d) for d in got] == [None, "independent", "rdm", "independent", None]
    json.dumps(got)


def test_no_disk_is_not_the_same_as_not_read():
    assert _facts({"vm-1": {"config.hardware.device": []}})["disks"] == []
    assert "disks" not in _facts({"vm-1": {"config.hardware.device": None}}) and "disks" not in _facts({})


@pytest.mark.parametrize("own, shared, want", [
    ([("VMware", "VM")], [], "missed"), ([("VMWARE", "VM")], [], "missed"),
    ([("VMware", "VM"), ("MS-SQL-Server", "SQL")], [], "other"), ([("VMware", "VM")], [("Oracle", "ORA")], "other"),
    ([("VMware", "VM"), ("", "?")], [], "other"),                     # a job of unknown type may be the one that has the disk
    ([("Standard", "FS")], [], "unknown"), ([], [("VMware", "VM")], "unknown"), ([], [], None)])
def test_state(own, shared, want):
    assert disks.state(own, shared) == want


def _job(n, client, kind, status=0, days=1):
    return BackupJob(nbu_key="nbu", job_id=n, category="backup", state="DONE", status=status, client_key=client, client_name=client,
                     policy_type=kind, policy_name=f"P-{kind}", start_time=NOW - dt.timedelta(days=days))


def test_report_states_ip_and_what_is_not_read(db, monkeypatch):  # noqa: F811
    from app import data_access
    gone = [{"name": "Hard disk 1", "gb": 50.0, "type": "thin", "ds": "d"}, {"name": "Hard disk 2", "gb": 500.0, "type": "eager", "ds": "d", "mode": "independent_persistent"}]
    vms = [{"vm": n, "vcenterKey": "vc1", "ipAddress": ip, "guestHostname": None} for n, ip in
           (("a", "10.0.0.1"), ("b", "10.0.0.2"), ("c", "10.0.0.3"), ("d", "10.0.0.4"), ("plain", "10.0.0.5"), ("dark", "10.0.0.6"), ("twin", "10.0.0.7"), ("twin", "10.0.0.8"))]
    monkeypatch.setattr(data_access, "get_latest_combined", lambda *a, **k: ([], vms, None))
    facts = {"a": gone, "b": gone, "c": gone, "d": gone, "plain": gone[:1], "dark": None}
    for name, ds in [*facts.items(), ("twin", gone), ("twin", gone)]:
        db.add(CfgFactState(vcenter_key="vc1", scope="vm", entity=name, facts=json.dumps({} if ds is None else {"disks": ds})))
    db.add_all([_job(1, "a", "VMware"), _job(2, "a", "Standard", status=58), _job(3, "a", "Standard", days=31),         # failed / too old: do not count
                _job(4, "b", "VMware"), _job(5, "10.0.0.2", "MS-SQL-Server"), _job(6, "c", "MS-Windows"), _job(7, "plain", "VMware")])
    db.flush()
    got = disks.report(db, {}, now=NOW)
    assert [(r["vm"], r["ip"], r["state"], r["gb"], [x["name"] for x in r["disks"]]) for r in got["rows"]] == [
        ("a", "10.0.0.1", "missed", 500.0, ["Hard disk 2"]), ("b", "10.0.0.2", "other", 500.0, ["Hard disk 2"]), ("c", "10.0.0.3", "unknown", 500.0, ["Hard disk 2"])]
    assert got["summary"] == {"missed": 1, "other": 1, "unknown": 1, "noJob": 1, "unread": 3}
    assert "1 VM có loại đĩa này nhưng không có job" in got["note"] and "3 VM chưa đọc được đĩa" in got["note"]
    assert disks.for_vm(db, vms[0], gone, vms, NOW)["state"] == "missed" and disks.for_vm(db, vms[4], gone[:1], vms, NOW) is None
    assert baseline.vm_facts(db, "vc1", "twin") == {} and len(baseline.vm_facts(db, "vc1", "a")["disks"]) == 2


def _limit(iops, limits, ms=2.0, **hop):
    row = [{"dsKey": "d", "datastore": "DS1", "iops": iops, "mbps": 1.0, "vmMs": None, "deviceMs": None, "waitMs": None, "queueMs": None, "arrayMs": None, "arrayName": None, "at": None, **hop}]
    ds = [{"name": f"Hard disk {i}", "gb": 10, "type": "thin", "ds": "d", **({"iopsLimit": n} if n else {})} for i, n in enumerate(limits, 1)]
    return next((x for x in _run({"latencyMs": ms}, facts={"disks": ds}, hops=row) if x["key"] == "iops_limit"), None)


def test_iops_limit_near_slow_or_silent():
    assert _limit(449, [500]) is None and _limit(5000, [None]) is None and _limit(None, [500]) is None
    near = _limit(450, [500])                                                     # 90 %
    assert near["strength"] == "possible" and near["limited"] and "Hard disk 1 limit 500 IOPS; VM đang chạy 450 IOPS trên DS1" in near["evidence"]
    assert diagnose.is_short([near])
    slow = _limit(100, [500], ms=25.0)
    assert slow and "limited" not in slow and not diagnose.is_short([slow])        # a limit far from reached: shown, not called a shortage
    assert "chưa đo được IOPS" in _limit(None, [500], ms=25.0)["evidence"]
    assert _limit(100, [500], vmMs=30.0)                                           # NFS: the wait is known per datastore only


def test_iops_limit_two_disks_and_large_commands():
    two = _limit(500, [500, 5000])                                                 # compared with the smallest limit, not with the sum
    assert two["limited"] and "tính chung 2 đĩa nên chưa biết đĩa nào" in two["evidence"]
    big = _limit(20, [500], mbps=14.1)                                             # 14.1 MB/s = 451 commands of 32 KB
    assert big["limited"] and "32 KB" in big["evidence"] and _limit(20, [500], mbps=14.0) is None


def test_iops_limit_does_not_replace_storage():
    row = [{"dsKey": "d", "datastore": "DS1", "iops": 490, "mbps": 8.0, "vmMs": None, "deviceMs": 31.0, "waitMs": 31.0, "queueMs": 0.2, "arrayMs": None, "arrayName": None, "at": "array"}]
    got = _run({"latencyMs": 40.0}, facts={"disks": [{"name": "Hard disk 1", "ds": "d", "iopsLimit": 500}]}, hops=row)
    assert _keys(got) == [("storage", "strong"), ("iops_limit", "possible")]


def test_full_report_carries_the_disks(db):  # noqa: F811
    from app import excel_dr, report_dr
    d = service.full_report(db)
    assert d["disks"]["rows"] == [] and set(d["disks"]["summary"]) == {"missed", "other", "unknown", "noJob", "unread"}
    d["disks"]["rows"] = [{"vm": "<b>x", "ip": "10.0.0.1", "vcenterKey": "vc1", "system": None, "state": "missed", "stateLabel": "L", "note": "N", "policies": ["P (VMware)"], "gb": 5.0,
                           "disks": [{"name": "Hard disk 2", "gb": 5.0, "why": "Independent"}]}]
    html = report_dr.render_html(d, "u")
    assert "&lt;b&gt;x" in html and "Hard disk 2 (Independent)" in html
    import io

    from openpyxl import load_workbook
    ws = load_workbook(io.BytesIO(excel_dr.build_xlsx(d)))["Đĩa không backup"]
    assert any("Hard disk 2" in [c.value for c in row] for row in ws.iter_rows())
