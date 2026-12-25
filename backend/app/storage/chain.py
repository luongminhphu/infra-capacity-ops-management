"""VM → datastore → array volume, both ways, with the latency measured at each hop (LK-1). Reads only what the syncs stored.

`locate` says WHERE a datastore is slow at this reading, not why: the host's figure (vcenter/perf.py: device and queue time of a LUN, averaged
over 15 minutes and over every VM of the host) next to what the array measured on the volume. A figure that is missing, or taken too far from the
other one, gives no verdict. SAN switches are not read: "path" needs the array's own measure of the transfer time (Pure)."""
import datetime as dt
import json
from collections import Counter, defaultdict
from typing import Any, Dict, Iterable, List, Optional, Tuple

from sqlalchemy import or_
from sqlalchemy.orm import Session

from .. import infra
from ..contention.models import ContentionState
from ..contention.rules import LATENCY, QUEUE_MS
from ..models import DatastoreState, StorageVolumeState, VmDatastoreState
from ..shared.identity import norm_naa
from ..shared.text import vn_num
from ..timeutil import iso_z
from ..vcenter.perf import vm_key
from . import parent_name

SLOW_MS = LATENCY[0]
SHARE = 0.5                       # of the device time seen by the host: that hop explains it
FEW = 500                         # VMs up to which the state tables are read by name, not whole
MAX_GAP_MIN = 15                  # the host's window: an array sample further away speaks of another moment
LABELS = {"esxi": "Hàng đợi ESXi", "path": "Giữa host và mảng", "qos": "Mảng giới hạn QoS", "array": "Tại mảng", "unclear": "Chưa kết luận",
          "unmeasured": "Chưa đủ số đo", "clear": "LUN không chậm"}
Key = Tuple[str, str]             # (vCenter, vm_key)


def _ms(v: float) -> str:
    return f"{vn_num(v, 1)} ms"


def locate(lun: Optional[List[float]], vol: Optional[Dict[str, Any]], gap_min: Optional[float]) -> Dict[str, str]:
    """lun = [device ms, queue ms] at the VM's host; vol = the array's figures of the volume behind it; gap_min = minutes between the two."""
    def at(key: str, text: str) -> Dict[str, str]:
        return {"at": key, "label": LABELS[key], "text": text}
    if lun is None:
        return at("unmeasured", "Host không trả số đo theo LUN (NFS, vVol hoặc LUN ít tải) nên chưa chỉ ra được đoạn chậm.")
    device, queue = lun
    wait = f" Lệnh còn chờ {_ms(queue)} trong hàng đợi của host." if queue >= QUEUE_MS else ""
    if device < SLOW_MS:
        if wait:
            return at("esxi", f"Lệnh chờ {_ms(queue)} trong hàng đợi của host; thiết bị trả lời {_ms(device)}.")
        return at("clear", f"Thiết bị trả lời {_ms(device)}, tính trung bình mọi VM trên host.")
    seen = f"Host thấy {_ms(device)}"
    lat, san, qos = (vol or {}).get("latencyMs"), (vol or {}).get("sanMs"), (vol or {}).get("qosMs")
    if lat is None:
        return at("unclear", f"{seen}, mảng không có số đo của volume này.{wait}")
    if gap_min is None or gap_min > MAX_GAP_MIN:
        return at("unclear", f"{seen}, mảng đo {_ms(lat)} nhưng hai lần đo cách nhau quá {MAX_GAP_MIN} phút.{wait}")
    if (qos or 0) >= device * SHARE:
        return at("qos", f"{seen}, trong đó {_ms(qos)} do mảng giới hạn QoS của volume.{wait}")
    if lat >= device * SHARE:
        return at("array", f"{seen}, mảng tự đo {_ms(lat)}.{wait}")
    if (san or 0) >= device * SHARE:
        return at("path", f"{seen}, mảng xử lý {_ms(lat)} nhưng truyền giữa host và mảng mất {_ms(san)}.{wait}")
    return at("unclear", f"{seen}, mảng đo {_ms(lat)}: lúc đọc, mảng không chậm. Chậm ở giữa host và mảng, hoặc đợt chậm đã qua.{wait}")


def _volume(v: StorageVolumeState, arrays: Dict[str, Any]) -> Dict[str, Any]:
    return {"array": arrays[v.source_key].name, "sourceKey": v.source_key, "container": v.container, "name": v.name, "kind": v.kind, "parent": parent_name(v.name) if v.kind == "lun" else None,
            "latencyMs": v.latency_ms, "latencyReadMs": v.latency_read_ms, "latencyWriteMs": v.latency_write_ms, "sanMs": v.san_ms, "iops": v.iops, "readAt": iso_z(v.captured_at)}


def _hop(ds: DatastoreState, luns: Dict[str, List[float]], measured: Optional[dt.datetime], corr) -> Dict[str, Any]:
    """One datastore as a host sees it (the same for every VM of that host). The verdict is that of its slowest measured extent."""
    by_naa, _by_nfs, _ips, arrays = corr
    vols, unmatched = infra._matches(ds.backing, *corr[:3])
    naa = max((n for n in json.loads(ds.backing or "{}").get("naa") or [] if norm_naa(n) in luns), key=lambda n: sum(luns[norm_naa(n)]), default=None)
    lun = luns[norm_naa(naa)] if naa else None
    vol = max(by_naa.get(naa, ()), key=lambda v: v.latency_ms or 0, default=None) if naa else None          # stretched: the slower copy
    gap = abs((vol.captured_at - measured).total_seconds()) / 60 if vol is not None and measured else None
    figures = {"latencyMs": vol.latency_ms, "sanMs": vol.san_ms, "qosMs": vol.qos_ms} if vol is not None else None
    return {"dsKey": ds.ds_key, "datastore": ds.name, "vmCount": ds.vm_count or 0, "unmatched": unmatched,
            "volumes": [{**_volume(v, arrays), "judged": vol is not None and v.id == vol.id} for v in vols],
            "deviceMs": lun[0] if lun else None, "queueMs": lun[1] if lun else None, "measuredAt": iso_z(measured) if lun else None,
            "arrayMs": vol.latency_ms if vol is not None else None, "arrayName": arrays[vol.source_key].name if vol is not None else None,
            "qosMs": figures and figures["qosMs"],
            **locate(lun, figures, gap)}


def hops(db: Session, vms: Iterable[Dict[str, Any]], corr=None) -> Dict[Key, List[Dict[str, Any]]]:
    """Inventory rows → {(vCenter, vm_key): [hop], slowest first}. One query per table, whatever the number of VMs. A VM whose vCenter gives no
    per-datastore usage (Nutanix, an older sync) has the one datastore of its row, with usedGB None."""
    vms = [v for v in vms if v]
    if not vms:
        return {}
    vcs, names = {v.get("vcenterKey") or "" for v in vms}, {v["vm"] for v in vms}
    few = len(names) <= FEW
    links: Dict[Key, List[Tuple[str, Optional[float]]]] = defaultdict(list)
    for vc, uuid, vm, key, gb in db.query(VmDatastoreState.vcenter_key, VmDatastoreState.instance_uuid, VmDatastoreState.vm, VmDatastoreState.ds_key,
                                          VmDatastoreState.used_gb).filter(VmDatastoreState.vcenter_key.in_(vcs), *([VmDatastoreState.vm.in_(names)] if few else [])):
        links[(vc, vm_key({"instanceUuid": uuid, "vm": vm}))].append((key, gb))
    q = db.query(DatastoreState).filter(DatastoreState.vcenter_key.in_(vcs))
    if few:
        q = q.filter(or_(DatastoreState.ds_key.in_({k for found in links.values() for k, _ in found}), DatastoreState.name.in_({v.get("datastore") for v in vms} - {None})))
    dss = q.all()
    by_key, by_name = {(d.vcenter_key, d.ds_key): d for d in dss}, {(d.vcenter_key, d.name): d for d in dss}
    luns = {(s.vcenter_key, s.name): (json.loads(s.luns), s.captured_at) for s in db.query(ContentionState).filter(
        ContentionState.kind == "host", ContentionState.vcenter_key.in_(vcs), ContentionState.luns.isnot(None),
        ContentionState.name.in_({v.get("host") for v in vms} - {None}))}
    corr = corr or infra._correlation(db)
    seen: Dict[tuple, Dict[str, Any]] = {}                        # (vCenter, host, datastore) → hop
    out: Dict[Key, List[Dict[str, Any]]] = {}
    for v in vms:
        vc, host = v.get("vcenterKey") or "", v.get("host")
        rows = []
        for d, gb in [(by_key.get((vc, k)), gb) for k, gb in links.get((vc, vm_key(v)), ())] or [(by_name.get((vc, v.get("datastore"))), None)]:
            if d is None:
                continue
            at = (vc, host, d.ds_key)
            if at not in seen:
                seen[at] = _hop(d, *luns.get((vc, host), ({}, None)), corr)
            rows.append({**seen[at], "usedGB": gb})
        out[(vc, vm_key(v))] = sorted(rows, key=lambda h: (-(h["deviceMs"] or 0) - (h["queueMs"] or 0), h["datastore"]))
    return out


def _latency(db: Session, vms: List[Dict[str, Any]], inventory: List[Dict[str, Any]]) -> Dict[Key, Tuple[Optional[float], Optional[dt.datetime]]]:
    """(vCenter, vm_key) → (disk latency, read at). Kept by name at the source: two VMs of one name in a vCenter have no
    figure, also when only one of them is in the list given."""
    twice = Counter((v.get("vcenterKey") or "", v["vm"]) for v in inventory)
    lat = {(vc, name): (ms, at) for vc, name, ms, at in db.query(ContentionState.vcenter_key, ContentionState.name, ContentionState.latency_ms, ContentionState.captured_at).filter(
        ContentionState.kind == "vm", ContentionState.vcenter_key.in_({v.get("vcenterKey") or "" for v in vms} or {""}))}
    return {(vc, vm_key(v)): lat.get((vc, v["vm"]), (None, None)) if twice[(vc, v["vm"])] <= 1 else (None, None) for v in vms for vc in [v.get("vcenterKey") or ""]}


def _vm_facts(v: Dict[str, Any], ms: Optional[float], system: Dict[str, Any]) -> Dict[str, Any]:
    return {"ip": v.get("ipAddress"), "host": v.get("host"), "powerOn": bool(v.get("isPoweredOn")), "latencyMs": ms, "systemId": system.get("id"),
            "system": system.get("name"), "criticality": system.get("criticality"), "criticalityLabel": system.get("criticalityLabel")}


def _suspects(ms: Optional[float], hops_: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The hops that may explain a VM's slow disk: every one the host does not measure as fast."""
    return [h for h in hops_ if h["at"] != "clear"] if (ms or 0) >= SLOW_MS else []


def hot(hop: Dict[str, Any]) -> List[str]:
    """The segments of the diagram to mark: host (VM → datastore), path (datastore → volume), array (volume → array)."""
    seg = {"path": "path", "array": "array", "qos": "array"}.get(hop["at"])
    return (["host"] if (hop["queueMs"] or 0) >= QUEUE_MS else []) + ([seg] if seg else [])


def affected(db: Session, source_key: str, container: Optional[str] = None, volume: Optional[str] = None,
             with_systems: bool = True) -> Optional[Dict[str, Any]]:
    """The VMs whose data is on one array, or on one of its volumes (a FlexVol: also on the LUNs inside it), slowest first. None = no such array /
    volume. Not filtered by owner: a volume is shared. slow = VMs with a slow disk that this array may explain: their datastore here is not one
    the host measures as fast. unnamed = VMs counted on these datastores by a source that does not say which ones (Proxmox)."""
    from .. import data_access
    from ..owners.service import systems_of_rows
    corr = infra._correlation(db)
    arrays = corr[3]
    if source_key not in arrays:
        return None
    q = db.query(StorageVolumeState).filter(StorageVolumeState.source_key == source_key)
    vols = [v for v in q if volume is None or ((v.container or "") == (container or "") and volume in (v.name, parent_name(v.name) if v.kind == "lun" else None))]
    if volume is not None and not vols:
        return None
    ids = {v.id for v in vols}
    ds = {(d.vcenter_key, d.ds_key): d for d in db.query(DatastoreState) if any(m.id in ids for m in infra._matches(d.backing, *corr[:3])[0])}
    on = {(r.vcenter_key, vm_key({"instanceUuid": r.instance_uuid, "vm": r.vm})) for r in db.query(VmDatastoreState).filter(
        VmDatastoreState.ds_key.in_({k for _, k in ds} or {""})) if (r.vcenter_key, r.ds_key) in ds}
    known = {vc for (vc,) in db.query(VmDatastoreState.vcenter_key).distinct()}
    names = {(vc, d.name): d.vm_count or 0 for (vc, _), d in ds.items() if vc not in known}
    inventory = data_access.get_latest_combined(db, None)[1]
    vms = [v for v in inventory if ((vc := v.get("vcenterKey") or ""), vm_key(v)) in on or (vc, v.get("datastore")) in names]
    path = hops(db, vms, corr)
    lat = _latency(db, vms, inventory)
    rows = [{"vm": v["vm"], "vcenterKey": v.get("vcenterKey") or ""} for v in vms]
    owners = [s for _, s in systems_of_rows(db, rows)] if with_systems else [{}] * len(rows)
    for r, v, s in zip(rows, vms, owners):
        vc = r["vcenterKey"]
        mine = [h for h in path[(vc, vm_key(v))] if (vc, h["dsKey"]) in ds]
        ms = lat[(vc, vm_key(v))][0]
        r.update(_vm_facts(v, ms, s), slow=bool(_suspects(ms, mine)), datastores=[{k: h[k] for k in ("datastore", "usedGB", "label")} for h in mine])
    rows.sort(key=lambda r: (not r["slow"], -(r["latencyMs"] or 0), r["vm"]))
    return {"array": arrays[source_key].name, "vms": rows, "unnamed": max(0, sum(names.values()) - sum(((v.get("vcenterKey") or ""), v.get("datastore")) in names for v in vms)),
            "systems": len({r["systemId"] for r in rows if r["systemId"]}) if with_systems else None, "slow": sum(r["slow"] for r in rows)}


MAX_VMS = 40                      # drawn at once, slowest first; the counts cover all
STALE_H = 6


def path_map(db: Session, vms: List[Dict[str, Any]], inventory: List[Dict[str, Any]], array: Optional[str] = None, everything: bool = False, with_systems: bool = True,
             now: Optional[dt.datetime] = None) -> Optional[Dict[str, Any]]:
    """The diagram system → VM → datastore → volume → array: one row per (VM, datastore) of vms, rows of the whole inventory. Default: the VMs with a slow
    disk, with the hops that may explain it (all of them when the host measures every one as fast). array: only the VMs `affected` counts as
    slow there; None = no such array. everything: also the VMs and hops that answer fast (one VM, one system)."""
    from ..contention.diagnose import storage_actions
    from ..owners.service import systems_of_rows
    now = now or dt.datetime.utcnow()
    corr = infra._correlation(db)
    if array is not None and array not in corr[3]:
        return None
    lat = _latency(db, vms, inventory)
    read = [ms for ms, _ in lat.values() if ms is not None]
    slow = [v for v in vms if (lat[(v.get("vcenterKey") or "", vm_key(v))][0] or 0) >= SLOW_MS]
    shown = vms if everything else slow
    path = hops(db, shown, corr)
    picked = []
    counts: Counter = Counter()
    on: Counter = Counter()                                     # array → slow VMs it may explain, as `affected` counts them
    for v in shown:
        key = (v.get("vcenterKey") or "", vm_key(v))
        ms, at = lat[key]
        may = _suspects(ms, path[key])
        if array is not None:
            may = [h for h in may if any(x["sourceKey"] == array for x in h["volumes"])]
            if not may:
                continue
        mine = path[key] if everything else may or path[key]
        picked.append((v, ms, at, mine))
        on.update({x["sourceKey"] for h in may for x in h["volumes"]})
        counts.update({h["at"] for h in mine})
    picked.sort(key=lambda x: (-(x[1] or 0), x[0]["vm"]))
    names = [{"vm": v["vm"], "vcenterKey": v.get("vcenterKey") or ""} for v, *_ in picked[:MAX_VMS]]
    owners = [s for _, s in systems_of_rows(db, names)] if with_systems else [{}] * len(names)
    rows = []
    for (v, ms, _at, mine), r, s in zip(picked, names, owners):
        r.update(_vm_facts(v, ms, s), vmKey=vm_key(v), slow=(ms or 0) >= SLOW_MS)
        for h in mine:
            vol = next((x for x in h["volumes"] if x["judged"]), None) or next((x for x in h["volumes"] if x["sourceKey"] == array), None) or next(iter(h["volumes"]), None)
            rows.append({**r, **{k: h[k] for k in ("dsKey", "datastore", "vmCount", "at", "text", "queueMs", "deviceMs", "arrayMs", "qosMs", "measuredAt")},
                         "arrayMs": h["arrayMs"] if h["deviceMs"] is not None or vol is None else vol["latencyMs"],       # the host may not say which LUN; the array still does
                         "volume": vol, "moreVolumes": max(0, len(h["volumes"]) - 1), "hot": hot(h), "action": storage_actions(h)})
    # one array, then one volume, is one block of the diagram: the block with the most slow VMs first
    keys = [lambda r: (r["volume"] or {}).get("sourceKey") or "", lambda r: tuple((r["volume"] or {}).get(k) or "" for k in ("sourceKey", "container", "name")),
            lambda r: (r["vcenterKey"], r["dsKey"])]
    size: List[Dict[Any, int]] = [defaultdict(int) for _ in keys]
    for r in rows:
        for n, k in zip(size, keys):
            n[k(r)] += r["slow"]
    rows.sort(key=lambda r: (*(x for n, k in zip(size, keys) for x in (-n[k(r)], k(r))), r["criticality"] or 9, r["systemId"] or 0, -(r["latencyMs"] or 0), r["vm"]))
    arrays = infra.storage_arrays(db, now, corr[3])
    old = now - dt.timedelta(hours=STALE_H)
    worst = max((ms for _, ms, _, _ in picked if ms), default=0)
    return {"rows": rows, "total": len(vms), "measured": len(read), "level": "bad" if worst >= LATENCY[1] else "warn" if worst >= SLOW_MS else "ok",
            "slow": sum((ms or 0) >= SLOW_MS for _, ms, _, _ in picked), "vms": len(picked), "hidden": max(0, len(picked) - MAX_VMS), "counts": dict(counts), "labels": LABELS,
            "stale": sum(at is not None and at < old for _, _, at, _ in picked), "systems": with_systems, "noPath": sum(not mine for *_, mine in picked),
            "arrays": [{"key": a["sourceKey"], "name": a["name"], "slow": on[a["sourceKey"]], "level": a["level"], "reasons": a["reasons"]} for a in arrays]}
