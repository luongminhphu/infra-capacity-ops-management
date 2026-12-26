"""Configuration facts of hosts, clusters and VMs for the baseline (ICO v2 G9a) — read in the inventory session, read-only.

PropertyCollector reads only, in batches (retrieve_refs); the one per-host call is HostAdvancedOptionManager.QueryOptions
("Syslog.global.logHost"), a read. A fact that cannot be read is left out (the rule is then "not applicable", never a deviation).
Row shapes (demo_generator.collect_config returns the same):
  hosts:    {host, cluster, facts: {sshRunning, sshPolicy, shellRunning, shellPolicy, lockdown, ntpServers[], ntpRunning, syslogHost,
             build, version, numaCores (cores of one NUMA node)}}
  clusters: {cluster, facts: {ha, admissionControl, drs, drsBehavior}}
  vms:      {vm, cluster, facts: {poweredOn, toolsStatus, hwVersion (int), needsConsolidation, disks[], and of powered-on VMs isos[], cpuHotAdd,
             cpuLimitMhz, memLimitMB (a limit only when one is set)}}
  disks[]:  {name, gb, type (DISK_TYPES), ds (datastore moId), mode (unless "persistent"), iopsLimit (when set)}; no key = not read
The NUMA, limit, hot-add and disk facts feed the diagnosis (contention/diagnose.py) and dr/disks.py, not the baseline rules.
"""
import logging
import re
from typing import Any, Dict, List, Tuple

from pyVmomi import vim

from .client import _moid, _safe_attr
from .extras import retrieve_refs

logger = logging.getLogger(__name__)

HOST_PATHS = ["config.service.service", "config.lockdownMode", "config.dateTimeInfo.ntpConfig.server", "configManager.advancedOption",
              "hardware.numaInfo.numNodes"]
VM_DEVICE_PATH = "config.hardware.device"
VM_PATHS = [VM_DEVICE_PATH, "config.cpuAllocation", "config.memoryAllocation", "config.cpuHotAddEnabled"]
SERVICES = {"TSM-SSH": "ssh", "TSM": "shell"}
_VMX = re.compile(r"vmx-(\d+)")
DISK_TYPES = ("thin", "thick", "eager", "rdmPhysical", "rdmVirtual", "other")


def _syslog(opt_mgr) -> Any:
    """Syslog.global.logHost of one host ('' = not set); None when it cannot be read."""
    try:
        vals = opt_mgr.QueryOptions("Syslog.global.logHost") if opt_mgr is not None else None
    except Exception:  # noqa: BLE001 — not readable with this account / old host: rule not applicable
        return None
    return str(_safe_attr(vals[0], "value") or "") if vals else ""


def _host_facts(content, hosts, host_info) -> List[Dict[str, Any]]:
    props = retrieve_refs(content, [o for o, _ in hosts.values()], vim.HostSystem, HOST_PATHS)
    out = []
    for moid, (_, base) in hosts.items():
        p = props.get(moid, {})
        f: Dict[str, Any] = {}
        services = p.get("config.service.service")
        if services is not None:
            for s in services:
                name = SERVICES.get(_safe_attr(s, "key"))
                if name:
                    f[f"{name}Running"], f[f"{name}Policy"] = bool(_safe_attr(s, "running")), _safe_attr(s, "policy")
            ntpd = next((s for s in services if _safe_attr(s, "key") == "ntpd"), None)
            if ntpd is not None:
                f["ntpRunning"] = bool(_safe_attr(ntpd, "running"))
        if "config.lockdownMode" in p:
            f["lockdown"] = str(p["config.lockdownMode"]) if p["config.lockdownMode"] is not None else None
        if "config.dateTimeInfo.ntpConfig.server" in p:
            f["ntpServers"] = [str(x) for x in (p["config.dateTimeInfo.ntpConfig.server"] or [])]
        f["syslogHost"] = _syslog(p.get("configManager.advancedOption"))
        nodes, cores = p.get("hardware.numaInfo.numNodes"), _safe_attr(base.get("summary"), "hardware", "numCpuCores")
        if nodes and cores:
            f["numaCores"] = int(cores) // int(nodes)
        product = _safe_attr(base.get("summary"), "config", "product")
        f["build"], f["version"] = _safe_attr(product, "build"), _safe_attr(product, "version")
        name, cluster = host_info.get(moid, (base.get("name") or moid, "UNKNOWN"))
        out.append({"host": name, "cluster": cluster, "facts": {k: v for k, v in f.items() if v is not None or k == "lockdown"}})
    return out


def _cluster_facts(compute) -> List[Dict[str, Any]]:
    out = []
    for _, (obj, props) in compute.items():
        if not isinstance(obj, vim.ClusterComputeResource):
            continue                   # a standalone host has no HA / DRS to check
        cfg = props.get("configurationEx")
        das, drs = _safe_attr(cfg, "dasConfig"), _safe_attr(cfg, "drsConfig")
        out.append({"cluster": props.get("name") or _moid(obj),
                    "facts": {"ha": bool(_safe_attr(das, "enabled")), "admissionControl": bool(_safe_attr(das, "admissionControlEnabled")),
                              "drs": bool(_safe_attr(drs, "enabled")), "drsBehavior": str(_safe_attr(drs, "defaultVmBehavior") or "") or None}})
    return out


def vm_devices(content, vms) -> Dict[str, Dict[str, Any]]:
    """VM moId → {path: value} of VM_PATHS, one batched read shared by these facts and the network cards (network.py). Empty when it failed."""
    try:
        return retrieve_refs(content, [obj for obj, _ in vms.values()], vim.VirtualMachine, VM_PATHS)
    except Exception:  # noqa: BLE001 — optional facts
        logger.warning("Could not read VM devices, limits and hot-add", exc_info=True)
        return {}


def _disk(d) -> Dict[str, Any]:
    b = _safe_attr(d, "backing")
    if isinstance(b, vim.vm.device.VirtualDisk.RawDiskMappingVer1BackingInfo):
        kind = "rdmPhysical" if _safe_attr(b, "compatibilityMode") == "physicalMode" else "rdmVirtual"
    elif isinstance(b, vim.vm.device.VirtualDisk.FlatVer2BackingInfo):
        kind = "thin" if _safe_attr(b, "thinProvisioned") else "eager" if _safe_attr(b, "eagerlyScrub") else "thick"
    else:
        kind = "other"
    size = _safe_attr(d, "capacityInBytes") or (_safe_attr(d, "capacityInKB") or 0) * 1024
    mode, limit = str(_safe_attr(b, "diskMode") or "persistent"), _safe_attr(d, "storageIOAllocation", "limit")
    out = {"name": str(_safe_attr(d, "deviceInfo", "label") or f"Disk {_safe_attr(d, 'key')}")[:80], "gb": round(size / 1024 ** 3, 1), "type": kind,
           "ds": _moid(_safe_attr(b, "datastore")), "mode": mode if mode != "persistent" else None,
           "iopsLimit": int(limit) if limit is not None and limit > 0 else None}           # -1 = no limit
    return {k: v for k, v in out.items() if v is not None}


def _vm_facts(vms, host_info, devices, policy=None) -> List[Dict[str, Any]]:
    on = {moid for moid, (_, props) in vms.items()
          if str(_safe_attr(props.get("summary"), "runtime", "powerState") or "") == "poweredOn"}
    out = []
    for moid, (_, props) in vms.items():
        s = props.get("summary")
        f: Dict[str, Any] = {"poweredOn": moid in on, "toolsStatus": _safe_attr(s, "guest", "toolsVersionStatus2"),
                             "needsConsolidation": bool(_safe_attr(s, "runtime", "consolidationNeeded")) or None}
        m = _VMX.match(str(_safe_attr(s, "config", "hwVersion") or ""))
        if m:
            f["hwVersion"] = int(m.group(1))
        hardware = devices.get(moid, {}).get(VM_DEVICE_PATH)
        if hardware is not None:
            f["disks"] = [_disk(d) for d in hardware if isinstance(d, vim.vm.device.VirtualDisk)]
        if moid in on and moid in devices:
            f["isos"] = [str(_safe_attr(d, "backing", "fileName") or "ISO")[:200] for d in hardware or []
                         if isinstance(d, vim.vm.device.VirtualCdrom) and isinstance(_safe_attr(d, "backing"), vim.vm.device.VirtualCdrom.IsoBackingInfo)
                         and _safe_attr(d, "connectable", "connected")]
            f["cpuHotAdd"] = devices[moid].get("config.cpuHotAddEnabled")
            for key, path in (("cpuLimitMhz", "config.cpuAllocation"), ("memLimitMB", "config.memoryAllocation")):
                limit = _safe_attr(devices[moid].get(path), "limit")
                if limit is not None and limit >= 0:      # -1 = no limit
                    f[key] = int(limit)
        f.update((policy or {}).get(moid) or {})
        _host, cluster = host_info.get(_moid(_safe_attr(s, "runtime", "host")), (None, "UNKNOWN"))
        out.append({"vm": _safe_attr(s, "config", "name") or props.get("name") or moid, "cluster": cluster,
                    "facts": {k: v for k, v in f.items() if v is not None}})
    return out


def read(content, hosts, compute, vms, host_info: Dict[str, Tuple[str, str]], devices: Dict[str, Dict[str, Any]], policy=None) -> Dict[str, List[Dict[str, Any]]]:
    return {"hosts": _host_facts(content, hosts, host_info), "clusters": _cluster_facts(compute),
            "vms": _vm_facts(vms, host_info, devices, policy)}
