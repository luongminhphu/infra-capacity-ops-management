"""vcenter/dsfiles.py: strict fake vCenter (any call outside the whitelist raises), timeout, faults, blocked, demo, config flag."""
import datetime as dt
from types import SimpleNamespace as NS

import pytest
from pyVmomi import vim, vmodl

from app import sources
from app.config import VCenterConfig
from app.vcenter import dsfiles

ALLOWED = {"SearchDatastoreSubFolders_Task"}


class Ref:
    def __init__(self, moid):
        self._moId = moid


class Browser:
    def __init__(self, calls):
        self.calls = calls

    def SearchDatastoreSubFolders_Task(self, datastorePath, searchSpec):
        self.calls.append((datastorePath, searchSpec))
        return Ref("task-1")

    def __getattr__(self, name):                       # CancelTask, SearchDatastore_Task, WaitForTask... → forbidden
        raise AssertionError(f"forbidden call: {name}")


def _file(path, size=1, mod=None):
    return vim.host.DatastoreBrowser.FileInfo(path=path, fileSize=size, modification=mod)


def _vm(path, state="connected", ds=("datastore-1",), power="poweredOn"):
    return (Ref("vm-" + path), {"summary.config.vmPathName": path, "runtime.connectionState": state, "runtime.powerState": power,
                                "datastore": [Ref(d) for d in ds]})


@pytest.fixture()
def fake(monkeypatch):
    """Returns a dict the test fills: info (Task info sequence), vms {moid: (ref, props)}, layout {moid: [names]}, calls."""
    st = {"calls": [], "infos": [], "vms": {}, "layout": {}, "sleeps": 0, "now": 0.0}
    monkeypatch.setattr(dsfiles, "_connect", lambda cfg, timeout=None: NS(RetrieveContent=lambda: "content", _stub=None))
    monkeypatch.setattr(dsfiles, "Disconnect", lambda si: st.setdefault("disconnected", True))
    monkeypatch.setattr(dsfiles.time, "monotonic", lambda: st["now"])

    def sleep(s):
        st["sleeps"] += 1
        st["now"] += s
    monkeypatch.setattr(dsfiles.time, "sleep", sleep)

    def retrieve(content, vim_type, paths):
        if vim_type is vim.VirtualMachine:
            return dict(st["vms"])
        assert vim_type is vim.Datastore
        return {"datastore-1": (Ref("datastore-1"), {"name": "ds1", "vm": [Ref(m) for m in st.get("ds_vms", [])]}),
                "datastore-2": (Ref("datastore-2"), {"name": "ds2"})}
    monkeypatch.setattr(dsfiles, "_retrieve", retrieve)

    def refs(content, objs, vim_type, paths):
        if vim_type is vim.Task:
            info = st["infos"].pop(0) if len(st["infos"]) > 1 else st["infos"][0]
            return {"task-1": {"info": info}}
        if vim_type is vim.Datastore:
            return {"datastore-1": {"name": "ds1", "browser": Browser(st["calls"])}}
        st.setdefault("layout_reads", []).extend(o._moId for o in objs)
        return {o._moId: {"layoutEx.file": [NS(name=n) for n in st["layout"].get(o._moId, [])],
                          "config.hardware.device": st.get("devices", {}).get(o._moId, [])} for o in objs}
    monkeypatch.setattr(dsfiles, "retrieve_refs", refs)
    return st


CFG = VCenterConfig("vc1", "vc", "h", 443, "u", "p", False)


def test_scan_success_contract(fake):
    when = dt.datetime(2026, 10, 1, 8, 30, tzinfo=dt.timezone(dt.timedelta(hours=7)))
    result = [vim.host.DatastoreBrowser.SearchResults(folderPath="[ds1] a/", file=[
        _file("a.vmx", 3000, when), _file("a-flat.vmdk", 2 ** 30),
        vim.host.DatastoreBrowser.FolderInfo(path="sub")])]
    fake["infos"] = [NS(state="success", error=None, result=result)]
    vm = _vm("[ds1] a/a.vmx")
    fake["vms"] = {vm[0]._moId: vm}
    fake["layout"] = {vm[0]._moId: ["[ds1] a/a.vmx", "[ds1] a/a-flat.vmdk"]}
    r = dsfiles.scan(CFG, "datastore-1", 300)
    assert r["files"] == [{"folder": "[ds1] a/", "name": "a.vmx", "sizeBytes": 3000, "modified": "2026-10-01T01:30:00Z"},
                          {"folder": "[ds1] a/", "name": "a-flat.vmdk", "sizeBytes": 2 ** 30, "modified": None}]
    assert r["used"] == ["[ds1] a/a-flat.vmdk", "[ds1] a/a.vmx"] and r["vmxDirs"] == ["[ds1] a/"] and r["blocked"] is None
    assert [c[0] for c in fake["calls"]] == ["[ds1]"] and fake["disconnected"]


def test_scan_timeout_creates_one_task_and_cancels_nothing(fake):
    fake["infos"] = [NS(state="running", error=None, result=None)]
    with pytest.raises(dsfiles.DsScanTimeout):
        dsfiles.scan(CFG, "datastore-1", 30)
    assert len(fake["calls"]) == 1 and fake["sleeps"] >= 2 and fake["disconnected"]


@pytest.mark.parametrize("fault,exc", [(vim.fault.NoPermission(), dsfiles.DsScanNoPermission),
                                       (vmodl.fault.ManagedObjectNotFound(), dsfiles.DsScanError)])
def test_task_error_maps_to_exception(fake, fault, exc):
    fake["infos"] = [NS(state="running", error=None, result=None), NS(state="error", error=NS(fault=fault), result=None)]
    with pytest.raises(exc) as e:
        dsfiles.scan(CFG, "datastore-1", 300)
    assert type(e.value) is exc or exc is dsfiles.DsScanError
    assert not isinstance(e.value, dsfiles.DsScanTimeout)


_DS, _HOST = vim.Datastore("datastore-1"), vim.HostSystem("host-9")
_MISSING = vim.fault.NoPermission.EntityPrivileges


@pytest.mark.parametrize("fault,text", [
    (vim.fault.NoPermission(privilegeId="Datastore.Browse", object=_DS), "Datastore.Browse tại datastore này"),
    (vim.fault.NoPermission(privilegeId="System.Read", object=_HOST), "System.Read tại HostSystem host-9"),
    (vim.fault.NoPermission(privilegeId="x", object=_DS, missingPrivileges=[
        _MISSING(entity=_HOST, privilegeIds=["A.b", "C.d"]), _MISSING(entity=_DS, privilegeIds=["Datastore.Browse"])]),
     "A.b, C.d tại HostSystem host-9; Datastore.Browse tại datastore này"),
    (vim.fault.NoPermission(), "(vCenter không nêu tên quyền)")])
@pytest.mark.parametrize("at_start", [True, False])
def test_refusal_names_what_vcenter_named(fake, monkeypatch, fault, text, at_start):
    if at_start:
        def refuse(self, datastorePath, searchSpec):
            raise fault
        monkeypatch.setattr(Browser, "SearchDatastoreSubFolders_Task", refuse)
    fake["infos"] = [NS(state="error", error=NS(fault=fault), result=None)]
    with pytest.raises(dsfiles.DsScanNoPermission) as e:
        dsfiles.scan(CFG, "datastore-1", 300)
    assert str(e.value) == text


def test_lost_session_is_not_a_missing_right(fake):
    fake["infos"] = [NS(state="error", error=NS(fault=vim.fault.NotAuthenticated(privilegeId="System.View")), result=None)]
    with pytest.raises(dsfiles.DsScanError) as e:
        dsfiles.scan(CFG, "datastore-1", 300)
    assert type(e.value) is dsfiles.DsScanError and "NotAuthenticated" in str(e.value)


def _ok(fake):
    fake["infos"] = [NS(state="success", error=None, result=[])]


def test_blocked_disconnected_vm_without_datastore(fake):
    _ok(fake)
    vm = _vm("[] /vmfs/volumes/x/a.vmx", state="disconnected", ds=())
    fake["vms"] = {vm[0]._moId: vm}
    assert dsfiles.scan(CFG, "datastore-1", 300)["blocked"]


def test_blocked_empty_layout_on_scanned_datastore(fake):
    _ok(fake)
    vm = _vm("[ds1] a/a.vmx")
    fake["vms"] = {vm[0]._moId: vm}
    assert dsfiles.scan(CFG, "datastore-1", 300)["blocked"]


def test_vm_on_other_datastore_is_not_layout_read(fake):
    _ok(fake)
    mine, other = _vm("[ds1] a/a.vmx"), _vm("[ds2] b/b.vmx", ds=("datastore-2",))
    fake["vms"] = {mine[0]._moId: mine, other[0]._moId: other}
    fake["layout"] = {mine[0]._moId: ["[ds1] a/a.vmx"]}
    r = dsfiles.scan(CFG, "datastore-1", 300)
    assert r["blocked"] is None and fake["layout_reads"] == [mine[0]._moId]
    assert "[ds2] b/b.vmx" in r["used"] and "[ds2] b/" in r["vmxDirs"]
    assert r["runningDirs"] == ["[ds1] a/", "[ds2] b/"]
    fake["vms"] = {m: (ref, {**p, "runtime.powerState": "poweredOff"}) for m, (ref, p) in fake["vms"].items()}
    assert dsfiles.scan(CFG, "datastore-1", 300)["runningDirs"] == []


def test_demo_scan_has_orphan_story_and_read_used_matches():
    cfg = VCenterConfig("vc1", "vc", "h", 443, "u", "", False, demo=True)
    r = dsfiles.scan(cfg, "datastore-1000", 10)
    used, dirs = set(r["used"]), set(r["vmxDirs"])
    by_dir = {}
    for f in r["files"]:
        by_dir.setdefault(f["folder"], []).append(f)
        assert f["modified"].endswith("Z")
    key = lambda f: f["folder"] + f["name"]  # noqa: E731
    stray = [f for f in r["files"] if f["name"] in ("old-disk_1.vmdk", "old-disk_1-flat.vmdk")]
    assert len(stray) == 2 and all(key(f) not in used and f["folder"] in dirs for f in stray)
    assert any(f["name"].endswith("-000002-sesparse.vmdk") and key(f) not in used for f in r["files"])
    retired = next(d for d in by_dir if d.endswith("retired-app01/"))
    assert retired not in dirs and not any(key(f) in used for f in by_dir[retired])
    assert any(d.endswith("copy-in-progress/") for d in by_dir)
    assert any(d.endswith(".sdd.sf/") for d in by_dir) and any(d.endswith(".vSphere-HA/") for d in by_dir)
    old = next(d for d in by_dir if d.endswith("vm-old-running/"))
    assert any(f["name"].endswith(".vswp") for f in by_dir[old]) and old not in dirs
    assert r["blocked"] is None
    assert dsfiles.read_used(cfg, ["datastore-1000"])["datastore-1000"]["used"] == r["used"]


def test_ds_scan_flag_env_and_sources(monkeypatch):
    from app.config import get_settings
    monkeypatch.setenv("VCENTER_1_HOST", "vc.example")
    monkeypatch.setenv("VCENTER_1_DATASTORE_SCAN", "true")
    assert get_settings().env_vcenters()[0].ds_scan is True
    monkeypatch.delenv("VCENTER_1_DATASTORE_SCAN")
    assert get_settings().env_vcenters()[0].ds_scan is False
    row = lambda kind, opts: NS(kind=kind, key="k", name="n", host="h", port=443, username="u", password_enc=None, api_key_enc=None,  # noqa: E731
                                verify_ssl=False, demo=True, ca_pem="", options=opts)
    assert sources.to_config(row("vcenter", '{"datastoreScan": true}')).ds_scan is True
    assert sources.to_config(row("proxmox", '{"datastoreScan": true}')).ds_scan is False


def test_datastore_scan_option_roundtrip_via_api():
    from fastapi.testclient import TestClient
    from app.database import SessionLocal
    from app.main import app
    from app.models import DataSource
    base = {"key": "vc-dsscan", "name": "VC", "host": "vcsa.example", "port": 443, "username": "u", "password": "p"}
    with TestClient(app) as c:
        assert c.post("/api/auth/login", json={"username": "admin", "password": "Admin12345!"}).status_code == 200
        try:
            on = c.post("/api/admin/sources", json={"kind": "vcenter", **base, "datastoreScan": True}).json()
            assert on["datastoreScan"] is True
            off = c.put(f"/api/admin/sources/{on['id']}", json={"kind": "vcenter", **base, "password": "", "datastoreScan": False}).json()
            assert off["datastoreScan"] is False
            pve = c.post("/api/admin/sources", json={"kind": "proxmox", **{**base, "key": "pve-dsscan", "username": "ico@pve!m"},
                                                      "datastoreScan": True}).json()
            assert pve["datastoreScan"] is False
        finally:
            with SessionLocal() as db:
                db.query(DataSource).filter(DataSource.key.in_(["vc-dsscan", "pve-dsscan"])).delete(synchronize_session=False)
                db.commit()
            sources.invalidate_cache()


def test_blocked_when_datastore_lists_a_vm_the_session_cannot_read(fake):
    _ok(fake)
    vm = _vm("[ds1] a/a.vmx")
    fake["vms"] = {vm[0]._moId: vm}
    fake["layout"] = {vm[0]._moId: ["[ds1] a/a.vmx"]}
    fake["ds_vms"] = [vm[0]._moId]
    assert dsfiles.scan(CFG, "datastore-1", 300)["blocked"] is None
    fake["ds_vms"] = [vm[0]._moId, "vm-hidden"]        # e.g. a VM folder without Read for the ICO account
    assert "không thấy hết VM" in dsfiles.scan(CFG, "datastore-1", 300)["blocked"]


def _disk(*chain):
    backing = None
    for name in reversed(chain):
        backing = vim.vm.device.VirtualDisk.FlatVer2BackingInfo(fileName=name, parent=backing)
    return vim.vm.device.VirtualDisk(backing=backing)


def _one_vm(fake, layout, devices, path="[ds1] a/a.vmx"):
    _ok(fake)
    vm = _vm(path)
    fake.update(vms={vm[0]._moId: vm}, layout={vm[0]._moId: layout}, devices={vm[0]._moId: devices})
    return dsfiles.scan(CFG, "datastore-1", 300)


def test_attached_disk_missing_in_layout_is_in_use(fake):
    iso = vim.vm.device.VirtualCdrom(backing=vim.vm.device.VirtualCdrom.IsoBackingInfo(fileName="[gone] x.iso"))
    r = _one_vm(fake, ["[ds1] a/a.vmx"], [_disk("[ds1] data/d.vmdk"), iso])
    assert r["blocked"] is None and "[ds1] data/d.vmdk" in r["used"] and not any("x.iso" in u for u in r["used"])


def test_renamed_or_lost_datastore_protects_the_same_path(fake):
    r = _one_vm(fake, ["[old] a/a.vmx", "[old] a/a.vmdk", "[] /vmfs/volumes/5f-uuid/a/b.vmdk"], [_disk("[old] a/a.vmdk")], "[old] a/a.vmx")
    assert r["blocked"] is None and {"[ds1] a/a.vmx", "[ds1] a/a.vmdk", "[ds1] a/b.vmdk"} <= set(r["used"])
    assert "[ds1] a/" in r["vmxDirs"] and r["runningDirs"] == ["[old] a/"]        # mapped path protects, never relaxes the rules


def test_stale_layout_of_a_vm_on_a_snapshot_blocks(fake):
    chain = _disk("[ds1] a/a-000002.vmdk", "[ds1] a/a.vmdk")
    assert "[ds1] a/a.vmx" in _one_vm(fake, ["[ds1] a/a.vmx", "[ds1] a/a.vmdk"], [chain])["blocked"]    # a-000001 of another branch may exist
    r = _one_vm(fake, ["[ds1] a/a.vmx", "[ds1] a/a.vmdk", "[ds1] a/a-000001.vmdk", "[ds1] a/a-000002.vmdk"], [chain])
    assert r["blocked"] is None
    assert _one_vm(fake, ["[ds1] a/a.vmx"], None)["blocked"]             # devices not readable


def test_demo_stray_disk_found_in_every_registered_folder():
    from app.dsfiles.rules import classify
    from app.vcenter import demo_generator as dg
    cfg = VCenterConfig("vc1", "vc", "h", 443, "u", "", False, demo=True)
    now = dt.datetime.now(dt.timezone.utc)
    old = (now - dt.timedelta(days=90)).isoformat()
    total = 0
    for key, (name, vms) in dg._demo_ds_vms(cfg).items():
        s = dsfiles.scan(cfg, key, 10)
        own = {f["folder"] + f["name"] for f in s["files"]} & set(s["used"])
        s["files"] += [{"folder": f"[{name}] {v['vm']}/", "name": n, "sizeBytes": b, "modified": old}
                       for v in vms for n, b in (("zz.vmdk", 600), ("zz-flat.vmdk", 50 * 1024 ** 3))]
        paths = {f["path"] for f in classify(s, now)["findings"]}
        assert {f"[{name}] {v['vm']}/zz.vmdk" for v in vms} <= paths and not paths & own
        total += len(vms)
    assert total > 50
