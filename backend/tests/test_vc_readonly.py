"""VC-2: the read-only lock on the vCenter connection, on a real pyVmomi stub (only the HTTP side is replaced)."""
import datetime as dt
import json
import pathlib
import re
import socket
from types import SimpleNamespace as NS

import pytest
from pyVmomi import SoapStubAdapter, vim, vmodl

import app.vcenter.client as vc
from app.config import VCenterConfig
from app.vcaccess import service as vcaccess
from app.vcenter import dsfiles, perf, readonly
from test_sync import _inventory

CFG = VCenterConfig("vc-ro", "VC", "h", 443, "u", "p", False)
PC = vmodl.query.PropertyCollector


class Server:
    """What a vCenter answers, one level under the lock: it notes every call that would have left ICO."""

    def __init__(self, monkeypatch):
        self.calls, self.paths, self.fail = set(), set(), {}
        self.inv = _inventory()
        self.stub = SoapStubAdapter(host="h", port=443)
        monkeypatch.setattr(SoapStubAdapter, "InvokeMethod", lambda _s, mo, info, args, outer=None: self.answer(mo, info, args))
        self._fill()
        monkeypatch.setattr(vc, "SmartConnect", lambda **kw: vim.ServiceInstance("ServiceInstance", self.stub))

    def _mo(self, cls, moid="m"):
        return cls(moid, self.stub)

    def _fill(self):
        mo = self._mo
        for rows in self.inv.values():
            for o, _p in rows:
                o._stub = self.stub
        for _o, p in self.inv[vim.HostSystem]:
            p.update({"configManager.networkSystem": mo(vim.host.NetworkSystem), "configManager.advancedOption": mo(vim.option.OptionManager)})
        vm, p = self.inv[vim.VirtualMachine][0]
        ds = self.inv[vim.Datastore][0][0]
        p.update({"snapshot": NS(rootSnapshotList=[NS(name="s", createTime=dt.datetime(2026, 1, 1))]), "layoutEx": NS(file=[], snapshot=[]),
                  "storage.perDatastoreUsage": [NS(datastore=ds, committed=1)], "summary.config.vmPathName": "[DS-PROD-01] app01/app01.vmx",
                  "runtime.connectionState": "connected", "runtime.powerState": "poweredOn", "config.hardware.device": []})
        self.inv[vim.Datastore][0][1].update({"browser": mo(vim.host.DatastoreBrowser), "info": NS(url="ds:///vmfs/volumes/u1/"), "vm": [vm]})
        alarm = mo(vim.alarm.Alarm, "alarm-1")
        self.inv[vim.alarm.Alarm] = [(alarm, {"info.name": "Host lost"})]
        self.inv[vim.Task] = [(mo(vim.Task, "task-1"), {"info": NS(state="success", result=[])})]
        self.inv[vim.ManagedEntity] = [(vim.Folder("group-d1", self.stub), {"name": "Datacenters"}), (vm, {"name": "app01"})]
        self.root = vim.Folder("group-d1", self.stub)
        self.content = NS(
            rootFolder=self.root, propertyCollector=mo(PC), viewManager=mo(vim.view.ViewManager), sessionManager=mo(vim.SessionManager),
            authorizationManager=mo(vim.AuthorizationManager), licenseManager=mo(vim.LicenseManager), perfManager=mo(vim.PerformanceManager),
            customFieldsManager=mo(vim.CustomFieldsManager), eventManager=mo(vim.event.EventManager),
            about=NS(instanceUuid="uuid-vc", version="8.0.3", build="1", fullName="VMware vCenter Server 8.0.3"))
        self.fetch = {
            "content": self.content, "triggeredAlarmState": [NS(alarm=alarm, entity=vm, overallStatus="red", key="k", time=None, acknowledged=False)],
            "currentSession": NS(key="s", userName="ico"), "roleList": [NS(roleId=1, name="r", privilege=["VirtualMachine.X"])],
            "privilegeList": [NS(privId="VirtualMachine.X")], "licenses": [], "licenseAssignmentManager": mo(vim.LicenseAssignmentManager), "field": [],
            "perfCounter": [NS(key=i, groupInfo=NS(key=g), nameInfo=NS(key=n), rollupType=r) for i, (g, n, r) in enumerate(
                c.split(".") for c in (*perf.COUNTERS, *perf.LUN_COUNTERS, *perf.DS_COUNTERS))]}

    def answer(self, mo, info, args):
        name = info.wsdlName
        key = args[0] if name == "Fetch" else name
        self.calls.add((type(mo), key))
        if key in self.fail:
            raise self.fail[key]
        if name == "Fetch":
            return self.fetch[args[0]]
        if name == "RetrievePropertiesEx":
            spec = args[0][0].propSet[0]
            self.paths |= {(spec.type, p) for p in spec.pathSet}
            objs = [NS(obj=o, propSet=[NS(name=p, val=props[p]) for p in spec.pathSet if p in props]) for o, props in self.inv.get(spec.type, [])]
            self.rest = objs[1:]
            return NS(objects=objs[:1], token="more" if self.rest else None)
        if name == "ContinueRetrievePropertiesEx":
            return NS(objects=self.rest, token=None)
        if name == "HasPrivilegeOnEntities":
            return [NS(privAvailability=[NS(privId="System.View", isGranted=True)]) for _ in args[0]]
        return {"RetrieveServiceContent": self.content, "CreateContainerView": self._mo(vim.view.ContainerView, "view"),
                "RetrieveAllPermissions": [NS(principal="p", group=False, roleId=1, propagate=True, entity=self.inv[vim.VirtualMachine][0][0])],
                "SearchDatastoreSubFolders_Task": self.inv[vim.Task][0][0]}.get(name, [])


@pytest.fixture()
def server(monkeypatch):
    return Server(monkeypatch)


def test_every_reader_passes_and_the_lists_hold_nothing_unused(server):
    vc.test_connection(CFG)
    hosts, vms, extra = vc.collect_inventory_full(CFG)
    dsfiles.scan(CFG, "datastore-5", 5)
    assert len(hosts) == 3 and len(vms) == 1 and extra["blocked"] == [] and extra["alarms"][0]["alarm"] == "Host lost"
    assert [k for k in vcaccess.PARTS if extra[k] is None] == []
    assert server.calls == set(readonly.METHODS) | set(readonly.FETCH)
    assert server.paths == {(t, p) for t, ps in readonly.PATHS.items() for p in ps}


def _write_calls(si):
    s = si._stub
    vm, host = vim.VirtualMachine("vm-1", s), vim.HostSystem("host-1", s)
    pc, view = PC("pc", s), vim.view.ViewManager("v", s)
    spec = lambda t, **kw: [PC.FilterSpec(objectSet=[PC.ObjectSpec(obj=vm)], propSet=[PC.PropertySpec(type=t, **kw)])]  # noqa: E731
    read = lambda t, **kw: pc.RetrievePropertiesEx(spec(t, **kw), PC.RetrieveOptions())  # noqa: E731
    return {
        "VirtualMachine.PowerOffVM_Task": vm.PowerOff,
        "VirtualMachine.ReconfigVM_Task": lambda: vm.Reconfigure(vim.vm.ConfigSpec()),
        "VirtualMachine.Destroy_Task": vm.Destroy,
        "VirtualMachine.CreateSnapshot_Task": lambda: vm.CreateSnapshot("a", "b", False, False),
        "VirtualMachine.RefreshStorageInfo": vm.RefreshStorageInfo,
        "HostSystem.EnterMaintenanceMode_Task": lambda: host.EnterMaintenanceMode(0),
        "OptionManager.UpdateOptions": lambda: vim.option.OptionManager("o", s).UpdateOptions([vim.option.OptionValue(key="k", value="v")]),
        "OptionManager.QueryOptions(mail.smtp.password)": lambda: vim.option.OptionManager("o", s).QueryOptions("mail.smtp.password"),
        "OptionManager.QueryOptions(*)": vim.option.OptionManager("o", s).QueryOptions,
        "Task.CancelTask": vim.Task("task-1", s).Cancel,
        "HostDatastoreBrowser.SearchDatastore_Task": lambda: vim.host.DatastoreBrowser("b", s).Search("[x]"),
        "PropertyCollector.CreateFilter": lambda: pc.CreateFilter(spec(vim.HostSystem, pathSet=["name"])[0], False),
        "ViewManager.CreateListView": lambda: view.CreateListView([]),
        "SessionManager.TerminateSession": lambda: vim.SessionManager("s", s).TerminateSession(["x"]),
        "VirtualMachine.config": lambda: vm.config,
        "HostSystem.name": lambda: host.name,
        "VirtualMachine.*": lambda: read(vim.VirtualMachine, all=True),
        "VirtualMachine.config.extraConfig": lambda: read(vim.VirtualMachine, pathSet=["name", "config.extraConfig"]),
        "HostSystem.config": lambda: read(vim.HostSystem, pathSet=["config"]),
        "HostSystem.config.storageDevice": lambda: read(vim.HostSystem, pathSet=["config.storageDevice"]),
        "HostSystem.config.storageDevice.hostBusAdapter": lambda: read(vim.HostSystem, pathSet=["config.storageDevice.hostBusAdapter"]),
        "ManagedEntity.summary": lambda: read(vim.ManagedEntity, pathSet=["summary"]),
        "Network.name": lambda: read(vim.Network, pathSet=["name"]),
    }


def test_anything_else_never_leaves_ico(server):
    si = vc._connect(CFG)
    calls = _write_calls(si)
    for what, call in calls.items():
        with pytest.raises(readonly.ReadOnlyViolation, match=re.escape(what)):
            call()
    assert server.calls == set() and readonly.blocked(si) == list(calls)


def test_a_blocked_optional_reader_keeps_the_inventory_and_is_reported(server, monkeypatch):
    monkeypatch.setattr(readonly, "METHODS", tuple(m for m in readonly.METHODS if m[1] not in ("QueryPerf", "RetrieveAllPermissions")))
    monkeypatch.setattr(readonly, "FETCH", tuple(f for f in readonly.FETCH if f[1] != "triggeredAlarmState"))
    hosts, _vms, extra = vc.collect_inventory_full(CFG)
    assert len(hosts) == 3 and extra["perf"] is extra["permissions"] is extra["alarms"] is None
    assert extra["blocked"] == ["Folder.triggeredAlarmState", "AuthorizationManager.RetrieveAllPermissions", "PerformanceManager.QueryPerf"]
    got = json.loads(vcaccess._reads(extra))
    assert got["blocked"] == extra["blocked"] and got["failed"][:3] == ["cảnh báo vCenter", "phân quyền", "số đo hiệu suất"]


def test_a_dead_link_is_still_a_connection_error(server):
    server.fail["QueryPerf"] = socket.timeout("t")
    with pytest.raises(vc.VCenterConnectionError, match="không phản hồi"):
        vc.collect_inventory_full(CFG)


def test_no_lock_no_connection(monkeypatch):
    out = []
    monkeypatch.setattr(vc, "SmartConnect", lambda **kw: NS())
    monkeypatch.setattr(vc, "Disconnect", out.append)
    with pytest.raises(vc.VCenterConnectionError, match="khoá chỉ đọc"):
        vc._connect(CFG)
    assert len(out) == 1


def test_a_blocked_inventory_read_says_so(server, monkeypatch):
    from app.collectors.scheduler import public_error
    monkeypatch.setitem(readonly.PATHS, vim.HostSystem, frozenset({"name"}))
    with pytest.raises(readonly.ReadOnlyViolation) as e:
        vc.collect_inventory_full(CFG)
    assert public_error(e.value) == "Khoá chỉ đọc của ICO đã chặn lệnh HostSystem.summary"


def test_connections_are_opened_in_two_places_only():
    app = pathlib.Path(vc.__file__).parents[1]
    found = {p.relative_to(app).as_posix() for p in app.rglob("*.py")
             if re.search(r"\b(SmartConnect\w*|(Soap|Smart)StubAdapter)\(|\bSoapStubAdapter\)", p.read_text("utf-8"))}
    assert found == {"vcenter/client.py", "vcenter/spbm.py"}


def test_alarms_that_could_not_be_read_stay():
    from app import infra
    from app.database import SessionLocal, ensure_schema
    from app.models import VcAlarmState
    ensure_schema()
    db = SessionLocal()
    count = lambda: db.query(VcAlarmState).filter_by(vcenter_key="vc-ro").count()  # noqa: E731
    try:
        infra.store(db, "vc-ro", {"datastores": [], "alarms": [{"key": "a", "alarm": "Host lost", "status": "red"}]})
        infra.store(db, "vc-ro", {"datastores": [], "alarms": None})
        assert count() == 1
        infra.store(db, "vc-ro", {"datastores": [], "alarms": []})
        assert count() == 0
    finally:
        db.rollback()
        db.close()
