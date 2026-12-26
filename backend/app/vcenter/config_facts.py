"""Configuration facts of hosts, clusters and VMs for the baseline (ICO v2 G9a) — read in the inventory session, read-only.

PropertyCollector reads only, in batches (retrieve_refs); the one per-host call is HostAdvancedOptionManager.QueryOptions
("Syslog.global.logHost"), a read. A fact that cannot be read is left out (the rule is then "not applicable", never a deviation).
Row shapes (demo_generator.collect_config returns the same):
  hosts:    {host, cluster, facts: {sshRunning, sshPolicy, shellRunning, shellPolicy, lockdown, ntpServers[], ntpRunning, syslogHost,
             build, version, numaCores (cores of one NUMA node)}}
  clusters: {cluster, facts: {ha, admissionControl, drs, drsBehavior, rules[], haReserve}} (facts {} = its configuration was not readable)
  vms:      {vm, cluster, facts: {poweredOn, toolsStatus, hwVersion (int), needsConsolidation, disks[], and of powered-on VMs isos[], cpuHotAdd,
             cpuLimitMhz, memLimitMB (a limit only when one is set), stuck[], pools[], haOff (cluster with HA on), drsMode (unlike its cluster)}}
  disks[]:  {name, gb, type (thin / thick / eager / rdmPhysical / rdmVirtual / other), ds (datastore moId), mode (unless "persistent"), iopsLimit (when set)}; no key = not read
  rules[]:  {key, name, kind, on, vms[], hosts[]} and of an enabled binding rule broken (None = a host is out of service, not judged), where {host: [VM]},
             crowded (more VMs than hosts). kind: apart / together (VM–VM), must / mustNot / should / shouldNot (VM–host)
  haReserve:{cpuPct, ramPct, hostCpuPct, hostRamPct}: HA capacity set by hand as a percentage, and the share of the largest host
  stuck[]:  what ties a VM to its host: pci, vgpu, sriov, scsiVirtual, scsiPhysical
  pools[]:  {name, cpuLimitMhz, cpuUsedMhz, memLimitMB, memUsedMB}: the pools with a limit above the VM ([] = read, none; the hidden root pool,
             whose limit is the size of the cluster, is left out)
The NUMA, limit, hot-add and disk facts feed the diagnosis (contention/diagnose.py) and dr/disks.py, not the baseline rules.
"""
import logging
import re
import socket
from typing import Any, Dict, List, Optional, Tuple

from pyVmomi import vim

from .client import _moid, _safe_attr
from .extras import retrieve_refs

logger = logging.getLogger(__name__)

HOST_PATHS = ["config.service.service", "config.lockdownMode", "config.dateTimeInfo.ntpConfig.server", "configManager.advancedOption",
              "hardware.numaInfo.numNodes"]
VM_DEVICE_PATH = "config.hardware.device"
VM_PATHS = [VM_DEVICE_PATH, "config.cpuAllocation", "config.memoryAllocation", "config.cpuHotAddEnabled"]
POOL_PATHS = ["name", "parent", "config.cpuAllocation", "config.memoryAllocation", "summary.quickStats"]
Device = vim.vm.device
SERVICES = {"TSM-SSH": "ssh", "TSM": "shell"}
_VMX = re.compile(r"vmx-(\d+)")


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


def _cluster_facts(compute, hosts, where, names, host_info) -> List[Dict[str, Any]]:
    out = []
    for _, (obj, props) in compute.items():
        if not isinstance(obj, vim.ClusterComputeResource):
            continue                   # a standalone host has no HA / DRS to check
        cfg, facts = props.get("configurationEx"), {}
        if cfg is not None:
            das, drs = _safe_attr(cfg, "dasConfig"), _safe_attr(cfg, "drsConfig")
            mine = {moid: p for moid, (_, p) in hosts.items() if _moid(p.get("parent")) == _moid(obj)}
            facts = {"ha": bool(_safe_attr(das, "enabled")), "admissionControl": bool(_safe_attr(das, "admissionControlEnabled")),
                     "drs": bool(_safe_attr(drs, "enabled")), "drsBehavior": str(_safe_attr(drs, "defaultVmBehavior") or "") or None,
                     "rules": _rules(cfg, mine, where, names, host_info)}
            reserve = _ha_reserve(das, mine)
            if reserve:
                facts["haReserve"] = reserve
        out.append({"cluster": props.get("name") or _moid(obj), "facts": facts})
    return out


def _in_service(runtime) -> bool:
    return (_safe_attr(runtime, "connectionState") == "connected" and str(_safe_attr(runtime, "powerState") or "") != "standBy"
            and not _safe_attr(runtime, "inMaintenanceMode") and not _safe_attr(runtime, "inQuarantineMode"))


def _rules(cfg, hosts: Dict[str, Dict[str, Any]], where: Dict[str, str], names: Dict[str, str], host_info) -> List[Dict[str, Any]]:
    """DRS rules of one cluster. where: powered-on VM moId → host moId; names: VM moId → name. A rule is judged on the placement of this same
    read, and only while every host of the cluster is connected and out of maintenance: before that a VM may be anywhere on purpose (DPM standby and Proactive HA quarantine too)."""
    vm_groups, host_groups = {}, {}
    for g in _safe_attr(cfg, "group") or []:
        if isinstance(g, vim.cluster.VmGroup):
            vm_groups[g.name] = [_moid(x) for x in g.vm or []]
        elif isinstance(g, vim.cluster.HostGroup):
            host_groups[g.name] = [_moid(x) for x in g.host or []]
    steady = all(_in_service(_safe_attr(p.get("summary"), "runtime")) for p in hosts.values())
    host_name = lambda m: host_info.get(m, (m,))[0]  # noqa: E731
    out = []
    for r in _safe_attr(cfg, "rule") or []:
        group: List[str] = []
        if isinstance(r, vim.cluster.AntiAffinityRuleSpec) or isinstance(r, vim.cluster.AffinityRuleSpec):
            kind, vms = "apart" if isinstance(r, vim.cluster.AntiAffinityRuleSpec) else "together", [_moid(x) for x in r.vm or []]
        elif isinstance(r, vim.cluster.VmHostRuleInfo):
            away = bool(r.antiAffineHostGroupName)
            kind = ("mustNot" if away else "must") if r.mandatory else ("shouldNot" if away else "should")
            vms, group = vm_groups.get(r.vmGroupName) or [], host_groups.get(r.antiAffineHostGroupName or r.affineHostGroupName) or []
        else:
            continue                    # VM restart order (DependencyRuleInfo) places nothing
        row = {"key": r.key, "name": str(r.name or "")[:200], "kind": kind, "on": bool(r.enabled), "vms": sorted(names.get(m, m) for m in vms),
               "hosts": sorted(host_name(m) for m in group)}
        if kind.startswith(("must", "should")) and not group:
            continue                    # its host group is empty or gone: nothing to hold the VMs to
        if row["on"] and kind in ("apart", "together", "must", "mustNot"):
            on: Dict[str, List[str]] = {}
            for m in vms:
                if m in where:
                    on.setdefault(where[m], []).append(names.get(m, m))
            wrong = {"apart": lambda h: len(on[h]) > 1, "together": lambda h: len(on) > 1, "must": lambda h: h not in group,
                     "mustNot": lambda h: h in group}[kind]
            bad = {host_name(h): sorted(on[h]) for h in on if wrong(h)}
            row["broken"] = bool(bad) if steady else None
            if steady and bad:
                row["where"], row["crowded"] = bad, kind == "apart" and sum(map(len, on.values())) > len(hosts)
        out.append(row)
    return out


def _ha_reserve(das, hosts: Dict[str, Dict[str, Any]]) -> Optional[Dict[str, float]]:
    """None: admission control is off, sizes itself, or keeps capacity another way (slots, failover hosts); or a host has no size."""
    p = _safe_attr(das, "admissionControlPolicy")
    if (not _safe_attr(das, "admissionControlEnabled") or not isinstance(p, vim.cluster.FailoverResourcesAdmissionControlPolicy)
            or p.autoComputePercentages or len(hosts) < 2):
        return None
    hw = [_safe_attr(h.get("summary"), "hardware") for h in hosts.values()]
    cpu, ram = [(_safe_attr(x, "numCpuCores") or 0) * (_safe_attr(x, "cpuMhz") or 0) for x in hw], [_safe_attr(x, "memorySize") or 0 for x in hw]
    if not all(cpu) or not all(ram):
        return None
    return {"cpuPct": p.cpuFailoverResourcesPercent, "ramPct": p.memoryFailoverResourcesPercent,
            "hostCpuPct": round(max(cpu) * 100 / sum(cpu), 1), "hostRamPct": round(max(ram) * 100 / sum(ram), 1)}


def _vm_overrides(compute, hosts, where: Dict[str, str]) -> Dict[str, Dict[str, Any]]:
    """Powered-on VM moId → {haOff, drsMode}: its own HA / DRS settings on top of the defaults of its cluster."""
    out: Dict[str, Dict[str, Any]] = {}
    for moid, (obj, props) in compute.items():
        cfg = props.get("configurationEx")
        if cfg is None or not isinstance(obj, vim.ClusterComputeResource):
            continue
        das, drs = _safe_attr(cfg, "dasConfig"), _safe_attr(cfg, "drsConfig")
        ha = {_moid(x.key): str(_safe_attr(x, "dasSettings", "restartPriority") or x.restartPriority or "") for x in _safe_attr(cfg, "dasVmConfig") or []}
        mode = {_moid(x.key): "disabled" if x.enabled is False else str(x.behavior or "") for x in _safe_attr(cfg, "drsVmConfig") or []}
        default_ha, default_drs = str(_safe_attr(das, "defaultVmSettings", "restartPriority") or ""), str(_safe_attr(drs, "defaultVmBehavior") or "")
        for vm, host in where.items():
            if _moid(hosts.get(host, (None, {}))[1].get("parent")) != moid:
                continue
            f = out[vm] = {}
            if _safe_attr(das, "enabled"):
                own = ha.get(vm) or ""
                f["haOff"] = (default_ha if own in ("", "clusterRestartPriority") else own) == "disabled"
            if _safe_attr(drs, "enabled") and _safe_attr(drs, "enableVmBehaviorOverrides") is not False and mode.get(vm) not in (None, "", default_drs):
                f["drsMode"] = mode[vm]
    return out


def _pools(content, pools) -> Dict[str, List[Dict[str, Any]]]:
    """Pool / vApp moId → the pools with a limit from it up to the root, itself included. A pool with a parent that was not read is left out."""
    try:
        got = retrieve_refs(content, [o for o, _ in (pools or {}).values()], vim.ResourcePool, POOL_PATHS)
    except (socket.timeout, TimeoutError, ConnectionError, OSError):
        raise
    except Exception:  # noqa: BLE001 — optional facts: no "pools" key, "not read"
        logger.warning("Could not read resource pool limits", exc_info=True)
        return {}
    out: Dict[str, List[Dict[str, Any]]] = {}
    for moid in got:
        chain, at = [], moid
        while at is not None:
            p = got.get(at) or {}
            if "parent" not in p or not isinstance(p["parent"], vim.ManagedEntity):
                chain = None
                break
            if not isinstance(p["parent"], vim.ResourcePool):
                break                   # the root pool of the cluster: its limit is only the size of the cluster
            if p.get("config.cpuAllocation") is None or p.get("config.memoryAllocation") is None:
                chain = None
                break
            row = {"name": str(p.get("name") or at)[:255]}
            for limit, used, path, stat in (("cpuLimitMhz", "cpuUsedMhz", "config.cpuAllocation", "overallCpuUsage"),
                                            ("memLimitMB", "memUsedMB", "config.memoryAllocation", "hostMemoryUsage")):
                n = _safe_attr(p[path], "limit")
                if n is not None and n >= 0:          # -1 = no limit
                    row[limit], row[used] = int(n), _safe_attr(p.get("summary.quickStats"), stat)
            if len(row) > 1:
                chain.append({k: v for k, v in row.items() if v is not None})
            at = _moid(p["parent"])
        if chain is not None:
            out[moid] = chain
    logger.info("Read %d resource pools, %d VMs' pools carry a limit", len(got), sum(1 for x in out.values() if x))
    return out


def _stuck(hardware) -> List[str]:
    found = set()
    for d in hardware:
        if isinstance(d, Device.VirtualPCIPassthrough):
            found.add("vgpu" if isinstance(_safe_attr(d, "backing"), Device.VirtualPCIPassthrough.VmiopBackingInfo) else "pci")
        elif isinstance(d, Device.VirtualSriovEthernetCard):
            found.add("sriov")
        elif isinstance(d, Device.VirtualSCSIController) and str(d.sharedBus or "") in ("virtualSharing", "physicalSharing"):
            found.add("scsiVirtual" if d.sharedBus == "virtualSharing" else "scsiPhysical")
    return sorted(found)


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


def _vm_facts(vms, host_info, devices, policy=None, overrides=None, pools=None) -> List[Dict[str, Any]]:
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
            if moid in on:
                f["stuck"] = _stuck(hardware)
        if moid in on:
            f.update((overrides or {}).get(moid) or {})
            f["pools"] = (pools or {}).get(_moid(props.get("resourcePool")))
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


def read(content, hosts, compute, vms, host_info: Dict[str, Tuple[str, str]], devices: Dict[str, Dict[str, Any]], policy=None,
         pools=None) -> Dict[str, List[Dict[str, Any]]]:
    runtime = {moid: _safe_attr(p.get("summary"), "runtime") for moid, (_, p) in vms.items()}
    where = {moid: _moid(_safe_attr(r, "host")) for moid, r in runtime.items() if str(_safe_attr(r, "powerState") or "") == "poweredOn" and _safe_attr(r, "host")}
    names = {moid: _safe_attr(p.get("summary"), "config", "name") or p.get("name") or moid for moid, (_, p) in vms.items()}
    return {"hosts": _host_facts(content, hosts, host_info), "clusters": _cluster_facts(compute, hosts, where, names, host_info),
            "vms": _vm_facts(vms, host_info, devices, policy, _vm_overrides(compute, hosts, where), _pools(content, pools))}
