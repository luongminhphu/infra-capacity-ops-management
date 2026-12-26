"""Operational state read in the same vCenter session as the inventory (Giai đoạn 1): datastore
capacity, VM snapshots, triggered alarms, host hardware health. Read-only: PropertyCollector reads only.

Row shapes (camelCase, like the inventory rows) — demo_generator.collect_extras returns the same:
  datastores: {key, name, type, capacityGB, freeGB, uncommittedGB, accessible, maintenance, clusters[], hostCount, vmCount,
               naa[], nfsHost, nfsPath, hosts {on: [host], off: {host: {why}}}}
  vmDatastores: {vm, instanceUuid, key (datastore moId), usedGB (None = not measured)}
  snapshots:  {vm, instanceUuid, cluster, host, count, oldestAt, newestAt, sizeGB, items[{name, createdAt, description, quiesced}]}
  alarms:     {key, entityType, entity, cluster, alarm, status ('red'|'yellow'), at, acknowledged,
               entityMoid, vimType ('HostSystem'…)} — with vcenterUuid (about.instanceUuid): vSphere Client deep link
  health:     {host, cluster, overallStatus, connection, maintenance, issues[{kind, name, state, reading}]}
"""
import datetime as dt
import logging
import re
from typing import Any, Dict, Iterable, List, Optional

from pyVmomi import vim, vmodl
from .client import _moid, _safe_attr

logger = logging.getLogger(__name__)

GB = 1024 ** 3
SNAPSHOT_FILE = re.compile(r"-\d{6}(-delta|-sesparse)?\.vmdk$|\.vmsn$|\.vmem$", re.I)
ENTITY_TYPES = {vim.HostSystem: "host", vim.VirtualMachine: "vm", vim.Datastore: "datastore",
                vim.ClusterComputeResource: "cluster", vim.ComputeResource: "cluster"}


VIM_TYPE = {"host": "HostSystem", "vm": "VirtualMachine", "datastore": "Datastore", "cluster": "ClusterComputeResource"}


def _utc(t) -> Optional[str]:
    if t is None:
        return None
    if getattr(t, "tzinfo", None) is not None:
        t = t.astimezone(dt.timezone.utc).replace(tzinfo=None)
    return t.replace(microsecond=0).isoformat() + "Z"


def retrieve_refs(content, refs: List[Any], vim_type, paths: List[str]) -> Dict[str, Dict[str, Any]]:
    """PropertyCollector read of explicit objects (alarm names, layoutEx of VMs with snapshots)."""
    if not refs:
        return {}
    pc = vmodl.query.PropertyCollector
    spec = pc.FilterSpec(objectSet=[pc.ObjectSpec(obj=r, skip=False) for r in refs],
                         propSet=[pc.PropertySpec(type=vim_type, pathSet=paths, all=False)])
    out: Dict[str, Dict[str, Any]] = {}
    result = content.propertyCollector.RetrievePropertiesEx([spec], pc.RetrieveOptions(maxObjects=1000))
    while result:
        for oc in result.objects:
            out[oc.obj._moId] = {p.name: p.val for p in (oc.propSet or [])}
        if not result.token:
            break
        result = content.propertyCollector.ContinueRetrievePropertiesEx(result.token)
    return out


def _walk(nodes, depth=0) -> Iterable[Dict[str, Any]]:
    for n in nodes or []:
        yield {"name": _safe_attr(n, "name") or "", "createdAt": _utc(_safe_attr(n, "createTime")),
               "description": (_safe_attr(n, "description") or "")[:500], "quiesced": bool(_safe_attr(n, "quiesced")), "depth": depth}
        yield from _walk(_safe_attr(n, "childSnapshotList"), depth + 1)


def snapshot_size_gb(layout) -> Optional[float]:
    """Approximate disk used by snapshots: delta / sesparse disks, memory and state files (layoutEx)."""
    files = _safe_attr(layout, "file") or []
    if not files:
        return None
    total = sum((_safe_attr(f, "size") or 0) for f in files
                if _safe_attr(f, "type") in ("snapshotData", "snapshotMemory") or SNAPSHOT_FILE.search(_safe_attr(f, "name") or ""))
    return round(total / GB, 2)


def vm_datastores(vms) -> List[Dict[str, Any]]:
    """One row per VM and datastore holding its files (storage.perDatastoreUsage committed > 0: an ISO mount only is not a hop).
    Property missing / nothing committed → the vm.datastore refs, usedGB None."""
    out = []
    for moid, (_, props) in vms.items():
        cfgd = _safe_attr(props.get("summary"), "config")
        used = [(_moid(_safe_attr(u, "datastore")), (_safe_attr(u, "committed") or 0)) for u in props.get("storage.perDatastoreUsage") or []]
        hops = [(k, round(c / GB, 2)) for k, c in used if k and c > 0] or [(k, None) for r in props.get("datastore") or [] if (k := _moid(r))]
        name = _safe_attr(cfgd, "name") or props.get("name") or moid
        out += [{"vm": name, "instanceUuid": _safe_attr(cfgd, "instanceUuid"), "key": k, "usedGB": gb} for k, gb in hops]
    return out


def datastore_hosts(mounts, host_info: Dict[str, tuple]) -> Dict[str, Any]:
    """Who can use a datastore: `on`, and `off` with why — a broken mount, or a host of the same cluster with no mount at all."""
    on, off, mounted_on = set(), {}, set()
    for m in mounts:
        moid = _moid(_safe_attr(m, "key"))
        if moid not in host_info:
            continue
        mounted_on.add(moid)
        name = host_info[moid][0]
        if _safe_attr(m, "mountInfo", "mounted") is False:
            off[name] = {"why": "unmounted"}
        elif _safe_attr(m, "mountInfo", "accessible") is False:
            off[name] = {"why": str(_safe_attr(m, "mountInfo", "inaccessibleReason") or "inaccessible")}
        else:
            on.add(name)
    if len(mounts) > 1:          # a datastore of one host is local: the neighbours are not missing it
        shared = {c for n, c in host_info.values() if n in on} - {None, "UNKNOWN"}
        off.update({n: {"why": "notMounted"} for moid, (n, c) in host_info.items() if c in shared and moid not in mounted_on})
    return {"on": sorted(on), "off": off}


def build_extras(content, hosts, compute, vms, datastores, host_info: Dict[str, tuple]) -> Dict[str, List[Dict[str, Any]]]:
    """host_info: host moId -> (host name, cluster name), from build_rows."""
    # ---- datastores
    ds_vms: Dict[str, int] = {}
    for _, (_, props) in vms.items():
        for ref in props.get("datastore") or []:
            ds_vms[_moid(ref)] = ds_vms.get(_moid(ref), 0) + 1
    ds_rows = []
    for moid, (_, props) in datastores.items():
        s = props.get("summary")
        mounts = props.get("host") or []
        clusters = sorted({host_info.get(_moid(_safe_attr(m, "key")), (None, None))[1] for m in mounts} - {None, "UNKNOWN"})
        cap = (_safe_attr(s, "capacity") or 0) / GB
        info = props.get("info")
        naa = sorted({_safe_attr(e, "diskName") for e in (_safe_attr(info, "vmfs", "extent") or []) if _safe_attr(e, "diskName")})
        ds_rows.append({
            "key": moid, "name": props.get("name") or _safe_attr(s, "name") or moid, "type": _safe_attr(s, "type") or "",
            "capacityGB": round(cap, 2), "freeGB": round((_safe_attr(s, "freeSpace") or 0) / GB, 2),
            "uncommittedGB": round((_safe_attr(s, "uncommitted") or 0) / GB, 2),
            "accessible": bool(_safe_attr(s, "accessible", default=True)), "maintenance": _safe_attr(s, "maintenanceMode") or "normal",
            "clusters": clusters, "hostCount": len(mounts), "vmCount": ds_vms.get(moid, 0), "hosts": datastore_hosts(mounts, host_info),
            # storage correlation keys (storage/correlate.py): VMFS extents' NAA, or the NFS export
            "naa": [n.lower() for n in naa], "nfsHost": _safe_attr(info, "nas", "remoteHost"), "nfsPath": _safe_attr(info, "nas", "remotePath"),
        })
    # ---- VM snapshots (+ size from layoutEx, read only for the VMs that have snapshots)
    with_snap = [(moid, obj, props) for moid, (obj, props) in vms.items() if _safe_attr(props.get("snapshot"), "rootSnapshotList")]
    layouts: Dict[str, Dict[str, Any]] = {}
    if with_snap:
        try:
            layouts = retrieve_refs(content, [o for _, o, _ in with_snap], vim.VirtualMachine, ["layoutEx"])
        except Exception:  # noqa: BLE001 — sizes are optional; ages are what matters
            logger.warning("Could not read layoutEx for snapshot sizes", exc_info=True)
    snap_rows = []
    for moid, _, props in with_snap:
        summary = props.get("summary")
        items = list(_walk(_safe_attr(props.get("snapshot"), "rootSnapshotList")))
        times = sorted(i["createdAt"] for i in items if i["createdAt"])
        host_name, cluster = host_info.get(_moid(_safe_attr(summary, "runtime", "host")), (None, "UNKNOWN"))
        snap_rows.append({
            "vm": _safe_attr(summary, "config", "name") or props.get("name") or moid,
            "instanceUuid": _safe_attr(summary, "config", "instanceUuid"), "cluster": cluster, "host": host_name,
            "count": len(items), "oldestAt": times[0] if times else None, "newestAt": times[-1] if times else None,
            "sizeGB": snapshot_size_gb(layouts.get(moid, {}).get("layoutEx")), "items": items[:50],
        })
    # ---- host health
    health_rows = []
    for moid, (_, props) in hosts.items():
        s = props.get("summary")
        hs = props.get("runtime.healthSystemRuntime")
        issues = []
        for sensor in _safe_attr(hs, "systemHealthInfo", "numericSensorInfo") or []:
            state = (_safe_attr(sensor, "healthState", "key") or "").lower()
            if state in ("yellow", "red"):
                issues.append({"kind": _safe_attr(sensor, "sensorType") or "sensor", "name": (_safe_attr(sensor, "name") or "")[:200],
                               "state": state, "reading": _safe_attr(sensor, "currentReading")})
        hw = _safe_attr(hs, "hardwareStatusInfo")
        for group, kind in (("memoryStatusInfo", "memory"), ("cpuStatusInfo", "cpu"), ("storageStatusInfo", "storage")):
            for st in _safe_attr(hw, group) or []:
                state = (_safe_attr(st, "status", "key") or "").lower()
                if state in ("yellow", "red"):
                    issues.append({"kind": kind, "name": (_safe_attr(st, "name") or "")[:200], "state": state, "reading": None})
        name, cluster = host_info.get(moid, (props.get("name") or moid, "UNKNOWN"))
        health_rows.append({
            "host": name, "cluster": cluster, "overallStatus": str(_safe_attr(s, "overallStatus") or "gray"),
            "connection": str(_safe_attr(s, "runtime", "connectionState") or "connected"),
            "maintenance": bool(_safe_attr(s, "runtime", "inMaintenanceMode")), "issues": issues[:100],
        })
    # ---- triggered alarms (whole inventory, from the root folder)
    alarm_rows = []
    try:
        states = list(content.rootFolder.triggeredAlarmState or [])
    except Exception:  # noqa: BLE001
        logger.warning("Could not read triggered alarms", exc_info=True)
        states = None
    names: Dict[str, Dict[str, Any]] = {}
    alarm_refs = {_moid(_safe_attr(a, "alarm")): _safe_attr(a, "alarm") for a in states or [] if _safe_attr(a, "alarm") is not None}
    if alarm_refs:
        try:
            names = retrieve_refs(content, list(alarm_refs.values()), vim.alarm.Alarm, ["info.name"])
        except Exception:  # noqa: BLE001
            logger.warning("Could not read alarm names", exc_info=True)
    lookup = {**{k: ("host", v[1].get("name")) for k, v in hosts.items()},
              **{k: ("vm", _safe_attr(v[1].get("summary"), "config", "name") or v[1].get("name")) for k, v in vms.items()},
              **{k: ("datastore", v[1].get("name")) for k, v in datastores.items()},
              **{k: ("cluster", v[1].get("name")) for k, v in compute.items()}}
    vm_cluster = {k: host_info.get(_moid(_safe_attr(v[1].get("summary"), "runtime", "host")), (None, None))[1] for k, v in vms.items()}
    for a in states or []:
        status = str(_safe_attr(a, "overallStatus") or "").lower()
        if status not in ("red", "yellow"):
            continue
        ent = _safe_attr(a, "entity")
        eid = _moid(ent)
        etype, ename = lookup.get(eid, (next((v for k, v in ENTITY_TYPES.items() if isinstance(ent, k)), "other"), eid))
        cluster = host_info.get(eid, (None, None))[1] if etype == "host" else vm_cluster.get(eid) if etype == "vm" else (ename if etype == "cluster" else None)
        aid = _moid(_safe_attr(a, "alarm"))
        alarm_rows.append({
            "key": _safe_attr(a, "key") or f"{aid}.{eid}", "entityType": etype, "entity": ename or eid, "cluster": cluster,
            "alarm": (names.get(aid, {}).get("info.name") or aid or "Alarm")[:255], "status": status,
            "at": _utc(_safe_attr(a, "time")), "acknowledged": bool(_safe_attr(a, "acknowledged")),
            "entityMoid": eid, "vimType": getattr(ent, "_wsdlName", None) or VIM_TYPE.get(etype),
        })
    return {"datastores": ds_rows, "snapshots": snap_rows, "alarms": None if states is None else alarm_rows, "health": health_rows,
            "vmDatastores": vm_datastores(vms),
            "vcenterUuid": _safe_attr(content, "about", "instanceUuid")}
