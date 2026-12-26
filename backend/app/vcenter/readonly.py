"""Read-only lock on the vCenter SOAP connection (VC-2).

Every SDK call ICO makes on `/sdk` goes through one method of the connection object: `stub.InvokeMethod`, property reads of
managed objects included (pyVmomi sends them as `Fetch`), and every object decoded from an answer keeps that same stub. `lock(si)`
replaces it with a check against the lists below, before anything is serialized or sent: a call that is not listed never leaves ICO,
even when the account holds write privileges. The lists are written out here on purpose, not derived from the readers: a reader
that wants something new has to change this file, in view of a reviewer.

`/pbm/sdk` (vcenter/spbm.py) and the REST clients (appliance.py, vlcm.py) carry their own lock.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List

from pyVmomi import vim, vmodl

logger = logging.getLogger(__name__)

_PC = vmodl.query.PropertyCollector
# method calls: (managed object class, SOAP name)
METHODS = (
    (vim.ServiceInstance, "RetrieveServiceContent"),
    (vim.SessionManager, "Logout"),
    (vim.view.ViewManager, "CreateContainerView"),
    (vim.view.ContainerView, "DestroyView"),              # frees the view ICO opened; not an inventory object
    (_PC, "RetrievePropertiesEx"),                        # its specs are checked against PATHS
    (_PC, "ContinueRetrievePropertiesEx"),
    (vim.option.OptionManager, "QueryOptions"),
    (vim.event.EventManager, "QueryEvents"),
    (vim.PerformanceManager, "QueryPerf"),
    (vim.host.NetworkSystem, "QueryNetworkHint"),
    (vim.AuthorizationManager, "RetrieveAllPermissions"),
    (vim.AuthorizationManager, "HasPrivilegeOnEntities"),
    (vim.LicenseAssignmentManager, "QueryAssignedLicenses"),
    (vim.host.DatastoreBrowser, "SearchDatastoreSubFolders_Task"),
)
# vCenter's own settings (mail server, database) are an OptionManager too: only the options named here may be asked
OPTIONS = frozenset({"Syslog.global.logHost"})
# properties read straight off an object (`Fetch`)
FETCH = (
    (vim.ServiceInstance, "content"),
    (vim.Folder, "triggeredAlarmState"),
    (vim.SessionManager, "currentSession"),
    (vim.AuthorizationManager, "roleList"),
    (vim.AuthorizationManager, "privilegeList"),
    (vim.LicenseManager, "licenses"),
    (vim.LicenseManager, "licenseAssignmentManager"),
    (vim.PerformanceManager, "perfCounter"),
    (vim.CustomFieldsManager, "field"),
)
# property paths asked from the PropertyCollector, by the type named in the request. Never the whole `config` of a VM or a host:
# it carries extraConfig (guestinfo.*), vApp properties and firewall rules, which may hold passwords.
PATHS: Dict[type, frozenset] = {
    vim.HostSystem: frozenset({
        "name", "summary", "parent", "runtime.healthSystemRuntime", "config.network.vnic", "config.virtualNicManagerInfo.netConfig",
        "config.service.service", "config.lockdownMode", "config.dateTimeInfo.ntpConfig.server", "configManager.advancedOption",
        "hardware.numaInfo.numNodes", "config.network.vswitch", "config.network.portgroup", "config.network.pnic",
        "config.network.proxySwitch", "configManager.networkSystem",
        "config.storageDevice.multipathInfo", "config.storageDevice.scsiLun"}),
    vim.ComputeResource: frozenset({"name", "configurationEx"}),
    vim.VirtualMachine: frozenset({
        "name", "summary", "datastore", "guest.guestFamily", "snapshot", "parent", "resourcePool", "customValue", "guest.net",
        "storage.perDatastoreUsage", "config.hardware.device", "config.cpuAllocation", "config.memoryAllocation",
        "config.cpuHotAddEnabled", "layoutEx", "layoutEx.file", "summary.config.vmPathName", "runtime.connectionState",
        "runtime.powerState"}),
    vim.Datastore: frozenset({"name", "summary", "host", "info", "vm", "browser"}),
    vim.Folder: frozenset({"name", "parent"}),
    vim.ResourcePool: frozenset({"name", "parent", "config.cpuAllocation", "config.memoryAllocation", "summary.quickStats"}),
    vim.ManagedEntity: frozenset({"name", "parent"}),
    vim.DistributedVirtualSwitch: frozenset({"name", "uuid", "summary.productInfo"}),
    vim.dvs.DistributedVirtualPortgroup: frozenset({"name", "key", "config"}),
    vim.alarm.Alarm: frozenset({"info.name"}),
    vim.Task: frozenset({"info"}),
}


class ReadOnlyViolation(RuntimeError):
    """A call outside the lists. Not an OSError (PermissionError is one): the readers take those for a lost connection."""


def _denied(mo: Any, info: Any, args: Any) -> str:
    """'' when the call is allowed, else what was refused (names only, never a value)."""
    kind, name = getattr(mo, "_wsdlName", type(mo).__name__), info.wsdlName
    if name == "Fetch":
        prop = str(args[0])
        return "" if any(isinstance(mo, c) and prop == p for c, p in FETCH) else f"{kind}.{prop}"
    if not any(isinstance(mo, c) and name == m for c, m in METHODS):
        return f"{kind}.{name}"
    if name == "QueryOptions" and args[0] not in OPTIONS:
        return f"{kind}.{name}({args[0] or '*'})"
    if name == "RetrievePropertiesEx":
        for prop_spec in (p for spec in args[0] for p in spec.propSet):
            what = getattr(prop_spec.type, "_wsdlName", str(prop_spec.type))
            if prop_spec.all or not prop_spec.pathSet:
                return f"{what}.*"
            extra = [p for p in prop_spec.pathSet if p not in PATHS.get(prop_spec.type, ())]
            if extra:
                return f"{what}.{extra[0]}"
    return ""


def lock(si: Any) -> Any:
    """Put the lock on a logged-in connection. Raises when it cannot be put on: no lock, no connection."""
    stub = si._stub
    send, blocked = stub.InvokeMethod, []

    def invoke(mo, info, args, outerStub=None):
        what = _denied(mo, info, args)
        if what:
            if what not in blocked:
                blocked.append(what)      # once per connection: some reads run host by host
                logger.error("vCenter call blocked by the read-only lock: %s", what)
            raise ReadOnlyViolation(f"Khoá chỉ đọc của ICO đã chặn lệnh {what}")
        return send(mo, info, args, outerStub)

    stub.InvokeMethod, stub.icoBlocked = invoke, blocked
    return si


def blocked(si: Any) -> List[str]:
    """What the lock refused on this connection."""
    return list(getattr(getattr(si, "_stub", None), "icoBlocked", ()))
