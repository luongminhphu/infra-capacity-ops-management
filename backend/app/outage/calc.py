"""Outage simulation, pure part (no DB, no clock): target -> stopped VMs -> placement -> restore point -> state.

Inputs are plain rows already loaded by the caller (see `simulate`):
  hosts / vms   rows like data_access.get_latest_combined; each VM also carries `system` ({id, name, criticality} | None)
                and `dsKey` (primary datastore ds_key | None = unknown).
  datastores    [{vcenterKey, dsKey, name, freeGB, hostCount, clusters: [cluster names]}]  (like DatastoreState; no `clusters` =
                restore target only when hostCount > 1; hostCount 0 never; hostCount 1 = local, dies with a dead host running a VM on it)
  backing       {(vcenterKey, dsKey): arraySourceKey}
  sites         {site: {"vcenters": [...], "drSite": name | None}}; a vCenter in no site is a site named after itself
  units         {(nbuKey, unitName): {"location": "site"|"array"|"offsite"|None, "site", "array"}}
  images        {clientKey: [{backupTime, kind, cumulative, kbytes, expiresAt, storageUnits, nbuKey, policy, schedule}]}
  targets       [{"type": host|cluster|datastore|array|vcenter|site, vcenterKey?, name?, key?}]  (see parse_target)
Capacity uses the same formula as capacity.build_capacity_model (CPU and RAM vs Policy overcommit maxima).
"""
import datetime as dt
import heapq
import itertools
from bisect import bisect_right
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

from ..backup.client import vm_client_keys
from ..capacity import Policy
from ..dr.rules import parse_rpo, restore_points
from ..shared.levels import worst
from ..shared.money import mul_minor
from ..shared.text import vn_num
from ..timeutil import parse_iso_utc

STATES = ("ha", "restore_local", "restore_dr", "wait_repair", "lost")


def parse_target(s: str) -> Dict[str, Any]:
    """'host:vc:name' / 'cluster:vc:name' / 'datastore:vc:name' (name may contain ':'), 'array:key', 'vcenter:vc', 'site:name'."""
    t, _, rest = s.partition(":")
    if t in ("host", "cluster", "datastore"):
        vc, _, name = rest.partition(":")
        if not vc or not name:
            raise ValueError(f"target needs vCenter and name: {s}")
        return {"type": t, "vcenterKey": vc, "name": name}
    if t == "array":
        return {"type": t, "key": rest}
    if t == "vcenter":
        return {"type": t, "vcenterKey": rest}
    if t == "site":
        return {"type": t, "name": rest}
    raise ValueError(f"unknown target type: {t}")


def target_ident(t: Dict[str, Any]) -> str:
    """The name a user knows a parsed target by."""
    return t.get("name") or t.get("key") or t.get("vcenterKey")


def _vm_id(v):
    return v.get("instanceUuid") or (v["vcenterKey"], v["vm"], v.get("host"))


def _prio(v: Dict[str, Any]):
    s = v.get("system")
    return (0 if s else 1, (s.get("criticality") or 9) if s else 0, v["vm"], v["vcenterKey"], str(v.get("instanceUuid") or ""))


class _Ledger:
    """Shared capacity ledger: per live (vCenter, cluster) cores / RAM / load."""

    def __init__(self, hosts, running, policy):
        self.p = policy
        self.ht = max(1.0, policy.ht_factor or 2.0)
        self.cl: Dict[Tuple[str, str], Dict[str, Any]] = {}
        for h in hosts:
            if not h.get("cluster"):                        # standalone host: no cluster, never a target (capacity.cluster_groups)
                continue
            c = self.cl.setdefault((h["vcenterKey"], h["cluster"]), {"cores": 0, "ram": 0, "vcpu": 0, "gb": 0})
            c["cores"] += h.get("cores") or 0
            c["ram"] += h.get("ramGB") or 0
        for v in running:
            c = self.cl.get((v["vcenterKey"], v.get("cluster")))
            if c:
                c["vcpu"] += v.get("vcpu") or 0
                c["gb"] += v.get("ramGB") or 0

    def fits(self, key, v) -> bool:
        c = self.cl.get(key)
        if not c or c["cores"] <= 0 or c["ram"] <= 0 or self.p.cpu_overcommit_max <= 0 or self.p.ram_overcommit_max <= 0:
            return False
        cpu = (c["vcpu"] + (v.get("vcpu") or 0)) / (c["cores"] * self.ht) / self.p.cpu_overcommit_max * 100
        ram = (c["gb"] + (v.get("ramGB") or 0)) / c["ram"] / self.p.ram_overcommit_max * 100
        return cpu <= 100 and ram <= 100

    def free_ram(self, key) -> float:
        c = self.cl[key]
        return c["ram"] * self.p.ram_overcommit_max - c["gb"]

    def put(self, key, v):
        c = self.cl[key]
        c["vcpu"] += v.get("vcpu") or 0
        c["gb"] += v.get("ramGB") or 0


class Affected(NamedTuple):
    """Result of `affected` (steps 1-2), the input of `place`."""
    dead_hosts: set
    dead_sites: set
    dead_arrays: set
    dead_all: set
    dead_units: list
    live_ds: Dict[Tuple[str, str], float]
    ds_by_cl: Dict[Tuple[str, str], list]
    ds_any: Dict[str, list]
    all_ds: Dict[Tuple[str, str], Dict[str, Any]]
    stopped: list
    data_only: list
    unknown_ds: list
    running: list
    unknown_targets: list
    site_of: Any
    vcs_of: Any
    dead_unit: Any


def affected(hosts, vms, datastores, backing, sites, units, targets) -> Affected:
    """Steps 1-2, pure and without images: dead zone and the VMs it stops. `place` needs the images of the VMs in
    `stopped` whose cause is "datastore", so a caller can read just those between the two calls."""
    site_vcs = {n: list(s.get("vcenters") or []) for n, s in sites.items()}
    vc_site = {vc: n for n, vcs in site_vcs.items() for vc in vcs}
    site_of = lambda vc: vc_site.get(vc, vc)                                          # noqa: E731
    vcs_of = lambda site: site_vcs.get(site, [site])                                  # noqa: E731
    ds_by_name = {(d["vcenterKey"], d["name"]): d["dsKey"] for d in datastores}
    host_keys = {(h["vcenterKey"], h["host"]) for h in hosts}
    cluster_keys = {(h["vcenterKey"], h["cluster"]) for h in hosts}
    known = {"site": set(sites) | {h["vcenterKey"] for h in hosts} | {v["vcenterKey"] for v in vms},
             "vcenter": {h["vcenterKey"] for h in hosts}, "array": set(backing.values())}

    # ---- 1. dead zone (computed after all targets, so the order of targets does not matter)
    dead_hosts, dead_vcs, dead_arrays, dead_ds, target_sites, unknown_targets = set(), set(), set(), set(), set(), []
    for t in targets:
        ty, vc = t["type"], t.get("vcenterKey")
        if ty == "host":
            dead_hosts.add((vc, t["name"]))
            if (vc, t["name"]) not in host_keys:
                unknown_targets.append(t)
        elif ty == "cluster":
            dead_hosts |= {(h["vcenterKey"], h["host"]) for h in hosts if h["vcenterKey"] == vc and h["cluster"] == t["name"]}
            if (vc, t["name"]) not in cluster_keys:
                unknown_targets.append(t)
        elif ty == "datastore":
            key = t.get("key") or ds_by_name.get((vc, t.get("name")))
            if key is None:
                unknown_targets.append(t)
            else:
                dead_ds.add((vc, key))
        else:
            if target_ident(t) not in known[ty]:
                unknown_targets.append(t)
            if ty == "array":
                dead_arrays.add(t["key"])
            elif ty == "vcenter":
                dead_vcs.add(vc)
            elif ty == "site":
                target_sites.add(t["name"])
                dead_vcs |= set(vcs_of(t["name"]))
    # a site is dead when targeted, or when every vCenter in it is dead
    dead_sites = target_sites | {n for n, vcs in site_vcs.items() if vcs and all(vc in dead_vcs for vc in vcs)} \
        | {vc for vc in dead_vcs if vc not in vc_site}
    arr_vcs: Dict[str, set] = {}
    for (vc, _k), arr in backing.items():
        arr_vcs.setdefault(arr, set()).add(vc)
    # an array dies with a site only if every datastore it backs sits in dead sites
    dead_arrays |= {arr for arr, vcs in arr_vcs.items() if all(site_of(vc) in dead_sites for vc in vcs)}
    dead_hosts |= {(h["vcenterKey"], h["host"]) for h in hosts if h["vcenterKey"] in dead_vcs}
    ds_hosts = {(d["vcenterKey"], d["dsKey"]): d.get("hostCount") for d in datastores}
    local_dead = {(v["vcenterKey"], v["dsKey"]) for v in vms
                  if v.get("isPoweredOn") and v.get("dsKey") is not None and ds_hosts.get((v["vcenterKey"], v["dsKey"])) == 1
                  and (v["vcenterKey"], v.get("host")) in dead_hosts}

    def ds_dead(vc, ds) -> bool:
        return (vc, ds) in dead_ds or vc in dead_vcs or backing.get((vc, ds)) in dead_arrays or (vc, ds) in local_dead

    all_ds = {(d["vcenterKey"], d["dsKey"]): d for d in datastores}
    all_ds.update({k: {"vcenterKey": k[0], "dsKey": k[1], "name": k[1], "freeGB": None} for k in backing if k not in all_ds})
    dead_all = {k for k in all_ds if ds_dead(*k)}
    dead_ds_vcs = {k[0] for k in dead_all}
    # restore targets: live datastores with a known free space, indexed by cluster (no cluster list = whole vCenter if shared)
    live_ds: Dict[Tuple[str, str], float] = {}
    ds_by_cl: Dict[Tuple[str, str], list] = {}
    ds_any: Dict[str, list] = {}
    for k, d in all_ds.items():
        hc = d.get("hostCount")
        if k in dead_all or d.get("freeGB") is None or hc == 0:
            continue
        if d.get("clusters"):
            for c in d["clusters"]:
                ds_by_cl.setdefault((k[0], c), []).append(k)
        elif (hc or 0) > 1:
            ds_any.setdefault(k[0], []).append(k)
        else:
            continue
        live_ds[k] = float(d["freeGB"])
    dead_unit = lambda info: bool(info) and ((info.get("location") == "site" and info.get("site") in dead_sites) or  # noqa: E731
                                              (info.get("location") == "array" and info.get("array") in dead_arrays))
    dead_units = sorted(k for k, info in units.items() if dead_unit(info))

    # ---- 2. affected VMs
    stopped, data_only, unknown_ds, running = [], [], [], []
    for v in vms:
        vc, hd = v["vcenterKey"], (v["vcenterKey"], v.get("host")) in dead_hosts
        # a dead vCenter takes all its datastores, so even a VM with unknown datastore needs a restore
        dd = ds_dead(vc, v["dsKey"]) if v.get("dsKey") is not None else vc in dead_vcs
        if not v.get("isPoweredOn"):
            if dd:
                data_only.append(v)
        elif dd:
            stopped.append((v, "datastore"))
        elif hd:
            stopped.append((v, "host"))
        else:
            running.append(v)
            if v.get("dsKey") is None and vc in dead_ds_vcs:
                unknown_ds.append(v)

    return Affected(dead_hosts, dead_sites, dead_arrays, dead_all, dead_units, live_ds, ds_by_cl, ds_any, all_ds, stopped, data_only,
                    unknown_ds, running, unknown_targets, site_of, vcs_of, dead_unit)


def simulate(hosts, vms, datastores, backing, sites, units, images, targets, policy: Policy, at: dt.datetime,
             params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return place(affected(hosts, vms, datastores, backing, sites, units, targets), hosts, vms, sites, units, images, policy, at, params)


def place(aff: Affected, hosts, vms, sites, units, images, policy: Policy, at: dt.datetime, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Steps 3-4: restore points, then one shared placement ledger. Consumes `aff.live_ds` (free GB shrinks as VMs are placed):
    call once per `affected` result."""
    params = params or {}
    at = parse_iso_utc(at)
    (dead_hosts, dead_sites, dead_arrays, dead_all, dead_units, live_ds, ds_by_cl, ds_any, all_ds, stopped, data_only, unknown_ds,
     running, unknown_targets, site_of, vcs_of, dead_unit) = aff

    # ---- 3. restore points (only for VMs that need a restore)
    owners: Dict[str, set] = {}                              # client key -> powered-on VMs; powered-off ones only count when no VM is on
    off_owners: Dict[str, set] = {}
    for v in vms:
        for k in vm_client_keys(v):
            (owners if v.get("isPoweredOn") else off_owners).setdefault(k, set()).add(_vm_id(v))
    for k, o in off_owners.items():
        if k not in owners:
            owners[k] = o

    def alive(im) -> Tuple[bool, bool, int, set]:
        """(copy survives at `at`, location only assumed, 1 when the image names no storage unit, units of unknown place)"""
        su = im.get("storageUnits")
        if not su:
            exp = parse_iso_utc(im.get("expiresAt"))
            return (exp is None or exp > at), True, 1, set()
        sure = assumed = False
        unknown = set()
        for u, exp in su:
            exp = parse_iso_utc(exp)
            if exp is not None and exp <= at:
                continue
            info = units.get((im.get("nbuKey"), u))
            if dead_unit(info):
                continue
            if info and info.get("location") in ("site", "array", "offsite"):
                sure = True
            else:
                assumed = True
                unknown.add((im.get("nbuKey"), u))
        return sure or assumed, not sure, 0, unknown

    def restore_point(v) -> Tuple[Optional[Dict[str, Any]], bool, int, set]:
        """(restore point, client ambiguous, images without storage unit, units of unknown place) — the last two over every image looked at"""
        no_unit, unk = 0, set()
        amb, best = False, None                              # best = (point, images of the client, assumed flags)
        for k in vm_client_keys(v):
            if len(owners.get(k, ())) > 1:
                amb = True
                continue
            ims, flags = [], {}
            for im in images.get(k, []):
                bt = parse_iso_utc(im.get("backupTime"))
                if bt is None or bt > at:                    # taken after the outage moment: not a restore point
                    continue
                ok, ass, nu, us = alive(im)
                no_unit += nu
                unk |= us
                ims.append(dict(im, expired=not ok, backupTime=bt))
                flags[(im.get("policy"), bt)] = ass
            # no chains here (chain_since far ahead): only the chosen point gets its chain below
            pt = next((p for p in restore_points(ims, chain_since=dt.datetime.max)["points"] if p["restorable"]), None)
            if pt and (best is None or pt["at"] > best[0]["at"]):
                best = (pt, ims, flags)
        if best is None:
            return None, amb, no_unit, unk
        pt, ims, flags = best
        full = next(p for p in restore_points(ims, chain_since=pt["at"])["points"]
                    if p["at"] == pt["at"] and p["policy"] == pt["policy"] and p["restorable"])
        return {"at": pt["at"], "readGB": pt["readGB"],
                "assumed": any(flags.get((pt["policy"], c["at"]), False) for c in full["chain"])}, False, no_unit, unk

    # ---- 4. placement, one shared ledger, phases HA -> restore_local -> restore_dr
    ok_hosts = [h for h in hosts if h.get("status") == "connected" and (h["vcenterKey"], h["host"]) not in dead_hosts]
    led = _Ledger(ok_hosts, running, policy)
    cl_ha: Dict[Tuple[str, str], Optional[bool]] = {}
    cl_plat: Dict[Tuple[str, str], str] = {}
    for h in hosts:
        k = (h["vcenterKey"], h["cluster"])
        if cl_ha.get(k) is None:
            cl_ha[k] = h.get("clusterHa")
        if k not in cl_plat or (cl_plat[k] == "vmware" and h.get("platform")):
            cl_plat[k] = h.get("platform") or "vmware"

    def sys_fields(v):
        s = v.get("system") or {}
        return {"system": s.get("name"), "systemId": s.get("id"), "criticality": s.get("criticality")}

    order = [{"vm": v["vm"], "vcenterKey": v["vcenterKey"], "ip": v.get("ipAddress"), "cluster": v.get("cluster"), **sys_fields(v), "state": None,
              "reason": None, "cause": cause, "target": None, "restorePoint": None, "ambiguous": False, "haUnknown": False,
              "noUnitInfo": 0, "unknownUnits": [], "_v": v}
             for v, cause in sorted(stopped, key=lambda x: _prio(x[0]))]

    def place(r, key, ds_name, state, reason):
        led.put(key, r["_v"])
        r.update(state=state, reason=reason, target={"vcenterKey": key[0], "cluster": key[1], "dsName": ds_name})

    # phase 1: HA restart in the VM's own cluster
    for r in order:
        v = r["_v"]
        if r["cause"] != "host":
            continue
        key = (v["vcenterKey"], v.get("cluster"))
        if key not in led.cl:
            r.update(state="wait_repair", reason="không còn host sống trong cluster")
            continue
        ha, note = cl_ha.get(key), ""
        if ha is None:
            ha = (params.get("haUnknown") or ("assume_on" if cl_plat.get(key) == "nutanix" else "assume_off")) == "assume_on"
            r["haUnknown"] = True
            note = " (HA không rõ, theo giả định)"
        if not ha:
            r.update(state="wait_repair", reason="cluster không bật HA" + note)
        elif led.fits(key, v):
            place(r, key, v.get("datastore"), "ha", "HA khởi động lại tự động" + note)
        else:
            r.update(state="wait_repair", reason="không đủ tài nguyên trong cluster" + note)

    def pick(v, site) -> Optional[Tuple[Tuple[str, str], str]]:
        """Cluster with most free RAM that fits the VM (same platform) and has a datastore with room: the first cluster in
        that order that works is the minimum, so later ones are not scanned. Datastore: most free GB, then name."""
        vcs, need = set(vcs_of(site)), v.get("diskUsedGB") or 1
        plat = v.get("platform") or cl_plat.get((v["vcenterKey"], v.get("cluster"))) or "vmware"
        for key in sorted((k for k in led.cl if k[0] in vcs and cl_plat.get(k) == plat), key=lambda k: (-led.free_ram(k), k)):
            if not led.fits(key, v):
                continue
            best = min(((-live_ds[k], all_ds[k]["name"], k) for k in itertools.chain(ds_by_cl.get(key, ()), ds_any.get(key[0], ()))
                        if live_ds[k] >= need), default=None)
            if best:
                live_ds[best[2]] -= need
                return key, best[1]
        return None

    # restore points for datastore-caused outages
    need = [r for r in order if r["cause"] == "datastore"]
    for r in need:
        rp, amb, no_unit, unk = restore_point(r["_v"])
        r.update(ambiguous=amb, noUnitInfo=no_unit, unknownUnits=sorted(unk, key=str))
        if rp is None:
            r.update(state="lost", reason="không còn bản sao lưu khôi phục được" + (" (client mơ hồ)" if amb else ""))
        else:
            r["restorePoint"] = rp
    for phase in ("restore_local", "restore_dr"):
        for r in need:
            if r["state"]:
                continue
            v = r["_v"]
            site = site_of(v["vcenterKey"])
            if phase == "restore_dr":
                site = (sites.get(site) or {}).get("drSite")
                if not site or site in dead_sites:
                    continue
            got = pick(v, site)
            if got:
                place(r, got[0], got[1], phase, "khôi phục trên site " + ("cùng" if phase == "restore_local" else "dự phòng") + f" ({site})")
    for r in need:
        if not r["state"]:
            r.update(state="wait_repair", reason="không có nơi khôi phục đủ tài nguyên / dung lượng")

    for r in order:
        r.pop("_v")
    row = lambda v: {"vm": v["vm"], "vcenterKey": v["vcenterKey"], "ip": v.get("ipAddress"), **sys_fields(v)}   # noqa: E731
    return {
        "vms": order, "dataOnly": [row(v) for v in data_only], "unknownDatastore": [row(v) for v in unknown_ds],
        "deadHosts": sorted(dead_hosts), "deadDatastores": [{"vcenterKey": k[0], "dsKey": k[1], "name": all_ds[k]["name"]}
                                                           for k in sorted(dead_all)],
        "deadArrays": sorted(dead_arrays), "deadUnits": dead_units, "unknownTargets": unknown_targets}


# ---------------------------------------------------------------- assessment (time, data loss, RTO / RPO / SLA, cost)
RESTORE = ("restore_local", "restore_dr")
NO_OWNER = "Chưa có owner"


DEFAULTS = {"haRestartMin": 5, "streams": 4, "repairHours": 72, "rto": "4,8,24,72"}      # one place for the router, run() and summarize()


def _n(x: float) -> str:
    return vn_num(x, 1).removesuffix(",0")


def _band(value: float, target: float) -> str:
    return "ok" if value <= target else "bad" if value <= 2 * target else "crit"


def assumptions(rows) -> Dict[str, int]:
    """What the answer rests on, counted from the flags on `rows` (so it is right for any subset of them)."""
    return {"assumedRestorePoints": sum(bool((r.get("restorePoint") or {}).get("assumed")) for r in rows),
            "imagesNoUnitInfo": sum(r.get("noUnitInfo") or 0 for r in rows),
            "unitsUnknownLocation": len({tuple(u) for r in rows for u in r.get("unknownUnits") or ()}),
            "haUnknown": sum(bool(r.get("haUnknown")) for r in rows), "ambiguousClients": sum(bool(r.get("ambiguous")) for r in rows)}


def _params(p):
    ha_min, mbps = float(p.get("haRestartMin", DEFAULTS["haRestartMin"])), float(p.get("restoreMBps") or 200)
    return ha_min, mbps, max(1, int(p.get("streams", DEFAULTS["streams"]))), float(p.get("repairHours", DEFAULTS["repairHours"])) * 60


def assess_vms(sim: Dict[str, Any], at: dt.datetime, params: Optional[Dict[str, Any]] = None, costs=None) -> List[Dict[str, Any]]:
    """Pure. Per VM: restore queue time, down hours, data loss, cost. Run it on the WHOLE simulation (the restore queue is shared
    by every VM; an owner filter must not shorten it) and filter the rows afterwards.
    params: haRestartMin 5, restoreMBps 200, streams 4, repairHours 72; costs {(vcenterKey, vm): VND / month}."""
    p, costs = params or {}, costs or {}
    at = parse_iso_utc(at)
    ha_min, mbps, streams, repair_min = _params(p)
    pool = [0.0] * streams                                  # restore queue: stream free times, rows already in priority order
    heapq.heapify(pool)
    rows = []
    for r in sim["vms"]:
        r, st, rp, start, loss = dict(r), r["state"], r.get("restorePoint"), 0.0, None
        if st == "ha":
            done, loss = ha_min, 0.0
        elif st == "wait_repair":
            done, loss = repair_min, 0.0
        elif st == "lost":
            done = None
        else:
            start = heapq.heappop(pool)
            end = start + (rp["readGB"] or 0) * 1024 / mbps / 60
            heapq.heappush(pool, end)
            done, loss = end + ha_min, (at - parse_iso_utc(rp["at"])).total_seconds() / 3600
        down = (repair_min if done is None else done) / 60
        c = costs.get((r["vcenterKey"], r["vm"]))
        r.update(startMin=start, doneMin=done, downHours=down, lostData=st == "lost", dataLossHours=loss,
                 cost=mul_minor(c or 0, down, 730), costMissing=c is None)
        rows.append(r)
    return rows


def assess(sim: Dict[str, Any], at: dt.datetime, params: Optional[Dict[str, Any]] = None, costs=None, sla=None,
           drills=None) -> Dict[str, Any]:
    """assess_vms + summarize on the same rows (no filter)."""
    return summarize(assess_vms(sim, at, params, costs), at, params, sla, drills)


def summarize(rows: List[Dict[str, Any]], at: dt.datetime, params: Optional[Dict[str, Any]] = None, sla=None,
              drills=None) -> Dict[str, Any]:
    """Pure. Systems, KPI, timeline and scenario of `rows` (assess_vms rows, possibly filtered). params: haRestartMin, repairHours,
    rto "4,8,24,72" (hours by criticality 1-4), rpo (dr.rules.parse_rpo format); sla {systemId: {target %, usedMin, monthMin}};
    drills {systemId: rtoMinutes}."""
    p, sla, drills = params or {}, sla or {}, drills or {}
    ha_min, _mbps, _streams, repair_min = _params(p)
    rto, rpo = parse_rpo(p.get("rto") or DEFAULTS["rto"]), parse_rpo(p.get("rpo") or "")
    cost_missing = sum(bool(r["costMissing"]) for r in rows)

    groups: Dict[Any, List[Dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault(r["systemId"], []).append(r)
    systems = []
    for sid, g in groups.items():
        crit = g[0]["criticality"] or 3
        out = {"systemId": sid, "system": g[0]["system"] or NO_OWNER, "criticality": g[0]["criticality"], "vms": len(g),
               "recoveryHours": max(r["downHours"] for r in g), "cost": sum(r["cost"] for r in g),
               "dataLossHours": None if any(r["lostData"] for r in g) else max((r["dataLossHours"] or 0 for r in g), default=0), "level": None, "reasons": [], "overRto": False}
        lost = sum(r["lostData"] for r in g)
        lv, why = [], out["reasons"]
        dflt = f" (mặc định mức {crit})" if sid is None else ""
        t = rto[crit]
        lv.append(_band(out["recoveryHours"], t))
        if lv[-1] != "ok":
            out["overRto"] = True
            why.append(f"Vượt RTO: {_n(out['recoveryHours'])} giờ / mục tiêu {_n(t)} giờ{dflt}")
        t = rpo[crit]
        loss_h = max((r["dataLossHours"] or 0 for r in g), default=0)      # of the VMs that do come back
        lv.append(_band(loss_h, t))
        if lv[-1] != "ok":
            why.append(f"Mất dữ liệu {_n(loss_h)} giờ / RPO {_n(t)} giờ{dflt}")
        if lost:
            lv.append("crit")
            why.append(f"VM mất hẳn: {lost}")
        s = sla.get(sid)
        if s and s.get("monthMin"):
            out["slaBreached"] = s["usedMin"] + out["recoveryHours"] * 60 > (100 - s["target"]) / 100 * s["monthMin"]
            if out["slaBreached"]:
                lv.append("crit")
                why.append("Vỡ SLA tháng")
        if any(r["restorePoint"] and r["restorePoint"]["assumed"] for r in g):
            lv.append("warn")
            why.append("Vị trí bản sao lưu chỉ là giả định")
        out["level"] = worst("ok", *lv)
        if sid in drills:
            out["drillRtoMin"] = drills[sid]
        systems.append(out)
    systems.sort(key=lambda x: (x["criticality"] or 9, str(x["system"])))

    counts = {s: 0 for s in STATES}
    for r in rows:
        counts[r["state"]] += 1
    levels = {k: sum(x["level"] == k for x in systems) for k in ("ok", "warn", "bad", "crit")}
    kpi = {"vmStates": counts, "systemLevels": levels, "recoveryHours": max((r["downHours"] for r in rows), default=0),
           "totalCost": sum(r["cost"] for r in rows), "slaBreached": sum(bool(x.get("slaBreached")) for x in systems),
           "lostVms": counts["lost"], "costMissing": cost_missing, "assumptions": assumptions(rows)}
    return {"vms": rows, "systems": systems, "kpi": kpi, "timeline": _timeline(rows, systems, groups),
            "scenario": _scenario(rows, ha_min, repair_min)}


def _timeline(rows, systems, groups) -> List[Dict[str, Any]]:
    """Step chart points {minute, label, running}: running = VMs back so far (lost VMs never). groups = rows by systemId."""
    back = sorted(round(r["doneMin"], 2) for r in rows if r["doneMin"] is not None)
    marks: Dict[float, List[str]] = {0.0: ["Sự cố"]}
    add = lambda m, t: marks.setdefault(round(m, 2), []).append(t)                          # noqa: E731
    for x in systems:
        if x["criticality"] in (1, 2) and x["systemId"] is not None and not any(r["lostData"] for r in groups[x["systemId"]]):
            add(x["recoveryHours"] * 60, f"{x['system']} chạy lại")
    for state, text in (("ha", "HA xong"), ("wait_repair", "Hết thời gian sửa")):
        ms = [r["doneMin"] for r in rows if r["state"] == state]
        if ms:
            add(max(ms), text)
    ms = [r["doneMin"] for r in rows if r["state"] in RESTORE]
    if ms:
        add(max(ms), "Khôi phục xong")
    return [{"minute": m, "label": "; ".join(t), "running": bisect_right(back, m)}
            for m, t in sorted(marks.items())]


def _scenario(rows, ha_min, repair_min, limit: int = 30) -> List[Dict[str, Any]]:
    steps = []
    by = lambda state, key: itertools.groupby(sorted((r for r in rows if r["state"] == state), key=key), key)   # noqa: E731
    cl = lambda r: (r["vcenterKey"], r["cluster"])                                                              # noqa: E731
    for (vc, c), g in by("ha", cl):
        steps.append((0.0, 0, f"HA khởi động lại {len(list(g))} VM trên cụm {c}", c, 0.0, ha_min, ""))
    for st in RESTORE:
        site = "cùng site" if st == "restore_local" else "site dự phòng"
        for sid, g in by(st, lambda r: (r["criticality"] or 9, r["system"] or NO_OWNER)):
            g = list(g)
            who = "VM chưa có owner" if sid[1] == NO_OWNER else f"hệ thống {sid[1]} (mức {sid[0]})"
            steps.append((min(r["startMin"] for r in g), sid[0], f"Khôi phục {who} sang {site} — {len(g)} VM", sid[1],
                          min(r["startMin"] for r in g), max(r["doneMin"] for r in g), "tuần tự theo hàng đợi"))
    for (vc, c), g in by("wait_repair", cl):
        steps.append((0.0, 9, f"Chờ sửa / thay phần cứng: {len(list(g))} VM của cụm {c}", c, 0.0, repair_min, ""))
    lost = sum(r["state"] == "lost" for r in rows)
    if lost:
        steps.append((0.0, 9, f"Không có bản sao lưu: {lost} VM phải dựng lại", "-", 0.0, repair_min, "mất dữ liệu"))
    steps.sort(key=lambda s: s[:3])
    out = [{"step": i, "task": s[2], "target": s[3], "startMin": s[4], "doneMin": s[5], "note": s[6]}
           for i, s in enumerate(steps[:limit], 1)]
    if len(steps) > limit:
        out[-1] = {"step": limit, "task": f"và {len(steps) - limit + 1} nhóm còn lại", "target": "-",
                   "startMin": steps[limit - 1][4], "doneMin": max(s[5] for s in steps[limit - 1:]), "note": ""}
    return out
