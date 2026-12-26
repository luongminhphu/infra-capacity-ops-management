"""VM → datastore → array volume, both ways, with the latency measured at each hop (LK-1). Reads only what the syncs stored.

`locate` says WHERE a datastore is slow at this reading, not why: the host's figure (vcenter/perf.py: device and queue time of a LUN, averaged
over 15 minutes and over every VM of the host) next to what the array measured on the volume. A figure that is missing, or taken too far from the
other one, gives no verdict. SAN switches are not read: "path" needs the array's own measure of the transfer time (Pure)."""
import datetime as dt
import json
from collections import Counter, defaultdict
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from sqlalchemy import or_
from sqlalchemy.orm import Session

from .. import data_access, infra, metrics, retention_policy, vm_ip
from ..config import get_settings
from ..contention.models import ContentionState
from ..contention.rules import LATENCY, QUEUE_MS
from ..models import DatastoreState, DsTopVm, StorageVolumeState, VmDatastoreState
from ..shared.identity import norm_naa
from ..shared.text import vn_num
from ..timeutil import iso_z
from ..vcenter.perf import LOAD_COVER, vm_key
from . import parent_name
from .collector import volume_entity

SLOW_MS = LATENCY[0]
SHARE = 0.5                       # of the device time seen by the host: that hop explains it
FEW = 500                         # VMs up to which the state tables are read by name, not whole
MAX_GAP_MIN = 15                  # the host's window: an array sample further away speaks of another moment
LABELS = {"esxi": "Hàng đợi ESXi", "path": "Giữa host và mảng", "qos": "Mảng giới hạn QoS", "array": "Tại mảng", "unclear": "Chưa kết luận",
          "unmeasured": "Chưa đủ số đo", "clear": "Datastore không chậm"}
# a VM is named as the first load to look at only when (ICO's own thresholds): the share is of what was measured
MIN_SHARE, MIN_IOPS, MIN_MBPS = 0.3, 500, 50          # and LOAD_COVER of the VMs are measured
VM_PART = 2 / 3                   # of the array's own IOPS: below it, most of the load does not come from the VMs measured
MOMENTS = 5
Key = Tuple[str, str]             # (vCenter, vm_key)


def _ms(v: float) -> str:
    return f"{vn_num(v, 1)} ms"


def locate(lun: Optional[List[float]], vol: Optional[Dict[str, Any]], gap_min: Optional[float], vm_ms: Optional[float] = None) -> Dict[str, str]:
    """lun = [device ms, queue ms] at the VM's host; vol = the array's figures of the volume behind it; gap_min = minutes between the two.
    vm_ms = what the VM itself waits, for a datastore that is no LUN (NFS): used when there is no lun."""
    def at(key: str, text: str) -> Dict[str, str]:
        return {"at": key, "label": LABELS[key], "text": text}
    if lun is None and vm_ms is None:
        return at("unmeasured", "Host không trả số đo theo LUN (NFS, vVol hoặc LUN ít tải) nên chưa chỉ ra được đoạn chậm.")
    device, queue = lun or (vm_ms, 0.0)
    wait = f" Lệnh còn chờ {_ms(queue)} trong hàng đợi của host." if queue >= QUEUE_MS else ""
    if device < SLOW_MS:
        if wait:
            return at("esxi", f"Lệnh chờ {_ms(queue)} trong hàng đợi của host; thiết bị trả lời {_ms(device)}.")
        return at("clear", f"Thiết bị trả lời {_ms(device)}, tính trung bình mọi VM trên host." if lun else f"VM chờ {_ms(device)} ở datastore này.")
    seen, way = f"{'Host' if lun else 'VM'} thấy {_ms(device)}", (vol or {}).get("way", "")
    lat, san, qos = (vol or {}).get("latencyMs"), (vol or {}).get("sanMs"), (vol or {}).get("qosMs")
    if lat is None:
        return at("unclear", f"{seen}, {'mảng' if lun else 'phía storage'} không có số đo của volume này.{wait}")
    if gap_min is None or gap_min > MAX_GAP_MIN:
        return at("unclear", f"{seen}, mảng đo {_ms(lat)}{way} nhưng hai lần đo cách nhau quá {MAX_GAP_MIN} phút.{wait}")
    if (qos or 0) >= device * SHARE:
        return at("qos", f"{seen}, trong đó {_ms(qos)} do mảng giới hạn QoS của volume.{wait}")
    if lat >= device * SHARE:
        return at("array", f"{seen}, mảng tự đo {_ms(lat)}{way}.{wait}")
    if (san or 0) >= device * SHARE:
        return at("path", f"{seen}, mảng xử lý {_ms(lat)} nhưng truyền giữa host và mảng mất {_ms(san)}.{wait}")
    return at("unclear", f"{seen}, mảng đo {_ms(lat)}{way}: lúc lấy số, mảng không chậm. Chậm ở giữa host và mảng, hoặc đợt chậm đã qua.{wait}")


def _volume(v: StorageVolumeState, arrays: Dict[str, Any]) -> Dict[str, Any]:
    return {"array": arrays[v.source_key].name, "sourceKey": v.source_key, "container": v.container, "name": v.name, "kind": v.kind, "parent": parent_name(v.name) if v.kind == "lun" else None,
            "latencyMs": v.latency_ms, "latencyReadMs": v.latency_read_ms, "latencyWriteMs": v.latency_write_ms, "sanMs": v.san_ms, "iops": v.iops, "mbps": v.mbps, "readAt": iso_z(v.captured_at)}


def _hop(ds: DatastoreState, luns: Dict[str, List[float]], measured: Optional[dt.datetime], corr) -> Tuple[Dict[str, Any], Optional[StorageVolumeState], Optional[Dict[str, Any]], bool]:
    """One datastore as a host sees it (the same for every VM of that host), the volume it is judged with and its figures, is it a LUN. The verdict is that of its
    slowest measured extent."""
    by_naa, _by_nfs, _ips, arrays = corr
    vols, unmatched = infra._matches(ds.backing, *corr[:3])
    naas = json.loads(ds.backing or "{}").get("naa") or []
    naa = max((n for n in naas if norm_naa(n) in luns), key=lambda n: sum(luns[norm_naa(n)]), default=None)
    lun = luns[norm_naa(naa)] if naa else None
    vol = max(by_naa.get(naa, ()), key=lambda v: v.latency_ms or 0, default=None) if naa else None if naas else next(iter(vols), None)          # stretched: the slower copy
    gap = _gap(vol, measured)
    figures = {"latencyMs": vol.latency_ms, "sanMs": vol.san_ms, "qosMs": vol.qos_ms} if vol is not None else None
    if vol is not None and not naas:                              # against what a VM waits, its slower way too (vcenter/perf.py pair_load)
        figures["latencyMs"], figures["way"] = max(((ms, way) for ms, way in ((vol.latency_ms, ""), (vol.latency_read_ms, " khi đọc"), (vol.latency_write_ms, " khi ghi"))
                                                    if ms is not None), key=lambda x: x[0], default=(None, ""))
    hop = {"dsKey": ds.ds_key, "datastore": ds.name, "vmCount": ds.vm_count or 0, "unmatched": unmatched,
            "volumes": [{**_volume(v, arrays), "judged": vol is not None and v.id == vol.id} for v in vols],
            "deviceMs": lun[0] if lun else None, "queueMs": lun[1] if lun else None, "measuredAt": iso_z(measured) if lun else None,
            "arrayMs": figures and figures["latencyMs"], "arrayName": arrays[vol.source_key].name if vol is not None else None,
            "qosMs": figures and figures["qosMs"],
            **locate(lun, figures, gap)}
    return hop, vol, figures, bool(naas)


def hops(db: Session, vms: Iterable[Dict[str, Any]], corr=None, inventory: Optional[List[Dict[str, Any]]] = None,
         now: Optional[dt.datetime] = None) -> Dict[Key, List[Dict[str, Any]]]:
    """Inventory rows → {(vCenter, vm_key): [hop], slowest first}. One query per table, whatever the number of VMs. A VM whose vCenter gives no
    per-datastore usage (Nutanix, an older sync) has the one datastore of its row, with usedGB None. inventory (rows of every VM): also `pusher`, the VM
    whose load to look at first where the array is the slow hop."""
    vms = [v for v in vms if v]
    if not vms:
        return {}
    vcs, names = {v.get("vcenterKey") or "" for v in vms}, {v["vm"] for v in vms}
    few = len(names) <= FEW
    M = VmDatastoreState
    links: Dict[Key, List[tuple]] = defaultdict(list)
    for vc, uuid, vm, *link in db.query(M.vcenter_key, M.instance_uuid, M.vm, M.ds_key, M.used_gb, M.iops, M.mbps, M.latency_ms, M.captured_at).filter(
            M.vcenter_key.in_(vcs), *([M.vm.in_(names)] if few else [])):
        links[(vc, vm_key({"instanceUuid": uuid, "vm": vm}))].append(tuple(link))
    q = db.query(DatastoreState).filter(DatastoreState.vcenter_key.in_(vcs))
    if few:
        q = q.filter(or_(DatastoreState.ds_key.in_({link[0] for found in links.values() for link in found}), DatastoreState.name.in_({v.get("datastore") for v in vms} - {None})))
    dss = q.all()
    by_key, by_name = {(d.vcenter_key, d.ds_key): d for d in dss}, {(d.vcenter_key, d.name): d for d in dss}
    luns = {(s.vcenter_key, s.name): (json.loads(s.luns), s.captured_at) for s in db.query(ContentionState).filter(
        ContentionState.kind == "host", ContentionState.vcenter_key.in_(vcs), ContentionState.luns.isnot(None),
        ContentionState.name.in_({v.get("host") for v in vms} - {None}))}
    corr = corr or infra._correlation(db)
    seen: Dict[tuple, tuple] = {}                                 # (vCenter, host, datastore) → _hop
    out: Dict[Key, List[Dict[str, Any]]] = {}
    for v in vms:
        vc, host = v.get("vcenterKey") or "", v.get("host")
        rows = []
        for d, gb, iops, mbps, ms, read in [(by_key.get((vc, k)), *got) for k, *got in links.get((vc, vm_key(v)), ())] or [
                (by_name.get((vc, v.get("datastore"))), *[None] * 5)]:
            if d is None:
                continue
            at = (vc, host, d.ds_key)
            if at not in seen:
                seen[at] = _hop(d, *luns.get((vc, host), ({}, None)), corr)
            hop, vol, figures, is_lun = seen[at]
            row = {**hop, "usedGB": gb, "iops": iops, "mbps": mbps, "vmMs": None, "waitMs": hop["deviceMs"], "pusher": None}
            if not is_lun and ms is not None:                     # NFS: no figure per LUN, but the VM's own wait is known
                row.update(vmMs=ms, waitMs=ms, measuredAt=iso_z(read), **locate(None, figures, _gap(vol, read), ms))
            rows.append(row)
        out[(vc, vm_key(v))] = sorted(rows, key=lambda h: (-(h["waitMs"] or 0) - (h["queueMs"] or 0), h["datastore"]))
    if inventory is not None:
        _name_pushers(db, out, corr, inventory, now)
    return out


def _gap(vol: Optional[StorageVolumeState], measured: Optional[dt.datetime]) -> Optional[float]:
    return abs((vol.captured_at - measured).total_seconds()) / 60 if vol is not None and measured else None


def _loads(db: Session, groups: Dict[Any, List[DatastoreState]], inventory: List[Dict[str, Any]], now: Optional[dt.datetime] = None) -> Dict[Any, Dict[str, Any]]:
    """Datastores that share a volume → what their VMs do on it together: {"vms": {key: (IOPS, MB/s)}, iops, mbps, measured / on (powered-on VMs), at,
    top}. A VM read long before the others (its vCenter stopped syncing) or on one of its datastores only is not measured, not zero."""
    now = now or dt.datetime.utcnow()
    M = VmDatastoreState
    by_ds: Dict[Key, List[tuple]] = defaultdict(list)
    for vc, ds, uuid, vm, *figures in db.query(M.vcenter_key, M.ds_key, M.instance_uuid, M.vm, M.iops, M.mbps, M.captured_at).filter(
            M.ds_key.in_({d.ds_key for dss in groups.values() for d in dss} or {""})):
        by_ds[(vc, ds)].append(((vc, vm_key({"instanceUuid": uuid, "vm": vm})), *figures))
    known = {vc for (vc,) in db.query(M.vcenter_key).distinct()}
    powered = {((v.get("vcenterKey") or ""), vm_key(v)): v for v in inventory if v.get("isPoweredOn")}
    out = {}
    for g, dss in groups.items():
        rows = [r for d in dss for r in by_ds.get((d.vcenter_key, d.ds_key), ()) if r[0] in powered]
        newest = max((at for _, iops, _, at in rows if iops is not None), default=None)
        since = max(newest - dt.timedelta(minutes=MAX_GAP_MIN), now - dt.timedelta(minutes=2 * get_settings().poll_minutes)) if newest else now
        vms: Dict[Key, Tuple[float, float]] = {}
        blind: Set[Key] = set()
        for key, iops, mbps, at in rows:
            if iops is None or at < since:
                blind.add(key)
            else:
                was = vms.get(key, (0.0, 0.0))
                vms[key] = (was[0] + iops, was[1] + (mbps or 0))
        vms = {k: x for k, x in vms.items() if k not in blind}
        total = [round(sum(x[i] for x in vms.values()), 1) for i in (0, 1)]
        on = len({r[0] for r in rows}) + sum(d.vm_count or 0 for d in dss if d.vcenter_key not in known)          # a source without names: all of its VMs
        one_extent = all(len(json.loads(d.backing or "{}").get("naa") or []) <= 1 for d in dss)          # else which volume a command went to is unknown
        out[g] = {"vms": vms, "iops": total[0] if vms else None, "mbps": total[1] if vms else None, "measured": len(vms), "on": on, "at": newest if vms else None,
                  "top": _top(vms, total, powered) if one_extent and on >= 2 and len(vms) >= LOAD_COVER * on else None}
    return out


def _top(vms: Dict[Key, Tuple[float, float]], total: List[float], powered: Dict[Key, Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """The VM with the largest share of the IOPS or of the MB/s, when the load and the share are worth naming."""
    best = max(((x[i] / total[i], unit, k) for i, (unit, floor) in enumerate((("IOPS", MIN_IOPS), ("MB/s", MIN_MBPS))) if total[i] >= floor
                for k, x in vms.items()), default=None)
    if best is None or best[0] < MIN_SHARE:
        return None
    share, unit, key = best
    v = powered[key]
    return {"key": key, "vm": v["vm"], "vcenterKey": key[0], "ip": v.get("ipAddress"), "text": f"chiếm {vn_num(share * 100, 0)} % {unit} đo được của các VM trên "}


def _name_pushers(db: Session, path: Dict[Key, List[Dict[str, Any]]], corr, inventory: List[Dict[str, Any]],
                  now: Optional[dt.datetime] = None) -> None:
    """hop["pusher"] = the VM to look at first, where the array is the slow hop and the VMs measured make up most of what the array itself counts."""
    todo = [(key, h) for key, hs in path.items() for h in hs if h["at"] in ("array", "qos")]
    if not todo:
        return
    of = {(d.vcenter_key, d.ds_key): (d, {v.id for v in infra._matches(d.backing, *corr[:3])[0]}) for d in db.query(DatastoreState)}
    groups = {}
    for at in {(vc, h["dsKey"]) for (vc, _), h in todo}:
        groups[at] = [d for d, ids in of.values() if ids & of[at][1]]
    loads = _loads(db, groups, inventory, now)
    for key, h in todo:
        load = loads[(key[0], h["dsKey"])]
        top = load["top"]
        copies = [x["iops"] for x in h["volumes"]]                  # stretched over two arrays: each counts its part of the commands
        if top and None not in copies and load["iops"] >= VM_PART * sum(copies) > 0:
            h["pusher"] = (f"Tải của chính VM này trước: {top['text']}volume" if top["key"] == key
                           else f"Xem trước tải của VM {top['vm']}{' (' + top['ip'] + ')' if top['ip'] else ''}: {top['text']}volume")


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


def _on_volume(db: Session, corr, source_key: str, container: Optional[str], volume: Optional[str]) -> Tuple[List[StorageVolumeState], Dict[Key, DatastoreState]]:
    """(the volumes asked for: all of the array's, or one with the LUNs inside it; the datastores on them)."""
    vols = [v for v in db.query(StorageVolumeState).filter(StorageVolumeState.source_key == source_key)
            if volume is None or ((v.container or "") == (container or "") and volume in (v.name, parent_name(v.name) if v.kind == "lun" else None))]
    ids = {v.id for v in vols}
    return vols, {(d.vcenter_key, d.ds_key): d for d in db.query(DatastoreState) if any(m.id in ids for m in infra._matches(d.backing, *corr[:3])[0])}


def volume_history(db: Session, source_key: str, container: Optional[str], volume: str, days: int, now: Optional[dt.datetime] = None) -> Optional[Dict[str, Any]]:
    """What the array measured on one volume over the last days, and the VMs that loaded its datastores most when it was slowest. None = no such volume."""
    now = now or dt.datetime.utcnow()
    since = now - dt.timedelta(days=days)
    corr = infra._correlation(db)
    vols, ds = _on_volume(db, corr, source_key, container, volume)
    own = next((v for v in vols if v.name == volume), None)
    if own is None or source_key not in corr[3]:
        return None
    entity = volume_entity(source_key, own.container, own.name, own.naa, own.nfs_path)
    # one tier for the three figures, never the daily one: who was on top is known per sync, and a day has no "at that time"
    period = "raw" if days <= metrics.raw_days(retention_policy.values(db)) else "hour"
    got = {k: metrics.series(db, "volume", [entity], k, since, now, period)[entity] for k in ("iops", "mbps", "latencyMs")}
    by_at = {k: dict(points) for k, points in got.items()}
    picked: List[dt.datetime] = []
    for at, _ms_ in sorted(got["latencyMs"], key=lambda p: -p[1]):          # one line per slow spell, not five samples of the same one
        if all(abs(at - x) >= dt.timedelta(hours=1) for x in picked):
            picked.append(at)
        if len(picked) == MOMENTS:
            break
    moments = []
    for at in picked:
        bucket = period == "hour" and at == at.replace(minute=0, second=0, microsecond=0)          # an hourly average starts at its hour; a raw point is near its sync
        lo, hi = (at, at + dt.timedelta(hours=1)) if bucket else (at - dt.timedelta(minutes=MAX_GAP_MIN), at + dt.timedelta(minutes=MAX_GAP_MIN))
        did: Dict[tuple, List[float]] = defaultdict(lambda: [0.0, 0.0])                 # (vCenter, VM, sync) → on all of its datastores here
        for t in db.query(DsTopVm).filter(DsTopVm.ds_key.in_({k for _, k in ds} or {""}), DsTopVm.at >= lo, DsTopVm.at < hi):
            if (t.vcenter_key, t.ds_key) in ds:
                x = did[(t.vcenter_key, t.vm, t.at)]
                x[0], x[1] = x[0] + t.iops, x[1] + (t.mbps or 0)
        best: Dict[Key, Dict[str, Any]] = {}
        for (vc, vm, _), (iops, mbps) in sorted(did.items(), key=lambda kv: kv[1]):      # its busiest sync comes last
            best[(vc, vm)] = {"vm": vm, "vcenterKey": vc, "iops": round(iops, 1), "mbps": round(mbps, 1)}
        moments.append({"at": iso_z(at), **{k: by_at[k].get(at) for k in got}, "vms": sorted(best.values(), key=lambda x: (-x["iops"], x["vm"]))[:3]})
    vm_ip.attach(db, [x for m in moments for x in m["vms"]])
    return {"array": corr[3][source_key].name, "volume": own.name, **{k: [[iso_z(t), round(v, 2)] for t, v in points] for k, points in got.items()}, "moments": moments}


def affected(db: Session, source_key: str, container: Optional[str] = None, volume: Optional[str] = None,
             with_systems: bool = True, now: Optional[dt.datetime] = None) -> Optional[Dict[str, Any]]:
    """The VMs whose data is on one array, or on one of its volumes (a FlexVol: also on the LUNs inside it), slowest first. None = no such array /
    volume. Not filtered by owner: a volume is shared. slow = VMs with a slow disk that this array may explain: their datastore here is not one
    the host measures as fast. unnamed = VMs counted on these datastores by a source that does not say which ones (Proxmox)."""
    from ..owners.service import systems_of_rows
    corr = infra._correlation(db)
    arrays = corr[3]
    if source_key not in arrays:
        return None
    vols, ds = _on_volume(db, corr, source_key, container, volume)
    if volume is not None and not vols:
        return None
    on = {(r.vcenter_key, vm_key({"instanceUuid": r.instance_uuid, "vm": r.vm})) for r in db.query(VmDatastoreState).filter(
        VmDatastoreState.ds_key.in_({k for _, k in ds} or {""})) if (r.vcenter_key, r.ds_key) in ds}
    known = {vc for (vc,) in db.query(VmDatastoreState.vcenter_key).distinct()}
    names = {(vc, d.name): d.vm_count or 0 for (vc, _), d in ds.items() if vc not in known}
    inventory = data_access.get_latest_combined(db, None)[1]
    vms = [v for v in inventory if ((vc := v.get("vcenterKey") or ""), vm_key(v)) in on or (vc, v.get("datastore")) in names]
    path = hops(db, vms, corr)
    lat = _latency(db, vms, inventory)
    load = _loads(db, {0: list(ds.values())}, inventory, now)[0]
    rows = [{"vm": v["vm"], "vcenterKey": v.get("vcenterKey") or ""} for v in vms]
    owners = [s for _, s in systems_of_rows(db, rows)] if with_systems else [{}] * len(rows)
    for r, v, s in zip(rows, vms, owners):
        vc = r["vcenterKey"]
        mine = [h for h in path[(vc, vm_key(v))] if (vc, h["dsKey"]) in ds]
        ms = lat[(vc, vm_key(v))][0]
        did = load["vms"].get((vc, vm_key(v)))
        for i, k in enumerate(("iops", "mbps")):
            r[k] = round(did[i], 1) if did else None
            r[f"{k}Pct"] = round(did[i] / load[k] * 100, 1) if did and load[k] else None
        r.update(_vm_facts(v, ms, s), slow=bool(_suspects(ms, mine)), datastores=[{k: h[k] for k in ("datastore", "usedGB", "label")} for h in mine])
    rows.sort(key=lambda r: (not r["slow"], -(r["latencyMs"] or 0), r["vm"]))
    own = next((v for v in vols if v.name == volume), None)
    return {"array": arrays[source_key].name, "volume": own and {**_volume(own, arrays), "copies": len(corr[0].get(own.naa, ())) if own.naa else 1}, "load": {**{k: load[k] for k in ("iops", "mbps", "measured", "on")}, "at": iso_z(load["at"]),
                                                     "top": load["top"] and {**{k: load["top"][k] for k in ("vm", "vcenterKey", "ip")}, "text": load["top"]["text"] + ("volume" if volume is not None else "mảng")}}, "vms": rows, "unnamed": max(0, sum(names.values()) - sum(((v.get("vcenterKey") or ""), v.get("datastore")) in names for v in vms)),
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
    path = hops(db, shown, corr, inventory, now)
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
            rows.append({**r, **{k: h[k] for k in ("dsKey", "datastore", "vmCount", "at", "text", "queueMs", "deviceMs", "arrayMs", "qosMs", "vmMs", "waitMs", "iops", "mbps", "measuredAt")},
                         "arrayMs": h["arrayMs"] if h["waitMs"] is not None or vol is None else vol["latencyMs"],       # the host may not say which LUN; the array still does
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
