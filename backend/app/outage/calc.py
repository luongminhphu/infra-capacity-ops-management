"""Outage simulation, pure part (no DB, no clock): target -> stopped VMs -> placement -> restore point -> state.

Inputs are plain rows already loaded by the caller (see `simulate`):
  hosts / vms   rows like data_access.get_latest_combined; each VM also carries `system` ({id, name, criticality} | None)
                and `dsKey` (primary datastore ds_key | None = unknown).
  datastores    [{vcenterKey, dsKey, name, freeGB, hostCount, hosts?: [host names]}]  (no `hosts` = whole cluster)
  backing       {(vcenterKey, dsKey): arraySourceKey}
  sites         {site: {"vcenters": [...], "drSite": name | None}}; a vCenter in no site is a site named after itself
  units         {(nbuKey, unitName): {"location": "site"|"array"|"offsite"|None, "site", "array"}}
  images        {clientKey: [{backupTime, kind, cumulative, kbytes, expiresAt, storageUnits, nbuKey, policy, schedule}]}
  targets       [{"type": host|cluster|datastore|array|vcenter|site, vcenterKey?, name?, key?}]  (see parse_target)
Capacity uses the same formula as capacity.build_capacity_model (CPU and RAM vs Policy overcommit maxima).
"""
import datetime as dt
from typing import Any, Dict, Optional, Tuple

from ..backup.client import vm_client_keys
from ..capacity import Policy
from ..dr.rules import restore_points

STATES = ("ha", "restore_local", "restore_dr", "wait_repair", "lost")


def parse_target(s: str) -> Dict[str, Any]:
    """'host:vc:name' / 'cluster:vc:name' / 'datastore:vc:name' (name may contain ':'), 'array:key', 'vcenter:vc', 'site:name'."""
    t, _, rest = s.partition(":")
    if t in ("host", "cluster", "datastore"):
        vc, _, name = rest.partition(":")
        return {"type": t, "vcenterKey": vc, "name": name}
    if t == "array":
        return {"type": t, "key": rest}
    if t == "vcenter":
        return {"type": t, "vcenterKey": rest}
    if t == "site":
        return {"type": t, "name": rest}
    raise ValueError(f"unknown target type: {t}")


def _dt(x) -> Optional[dt.datetime]:
    if isinstance(x, str):
        x = dt.datetime.fromisoformat(x.replace("Z", "+00:00"))
    if x is not None and x.tzinfo:
        x = x.astimezone(dt.timezone.utc).replace(tzinfo=None)
    return x


def _prio(v: Dict[str, Any]):
    s = v.get("system")
    return (0, s.get("criticality") or 9, v["vm"]) if s else (1, 0, v["vm"])


class _Ledger:
    """Shared capacity ledger: per live (vCenter, cluster) cores / RAM / load, and free GB per live datastore."""

    def __init__(self, hosts, running, policy):
        self.p = policy
        self.ht = max(1.0, policy.ht_factor or 2.0)
        self.cl: Dict[Tuple[str, str], Dict[str, Any]] = {}
        for h in hosts:
            c = self.cl.setdefault((h["vcenterKey"], h["cluster"]), {"cores": 0, "ram": 0, "vcpu": 0, "gb": 0, "hosts": set()})
            c["cores"] += h.get("cores") or 0
            c["ram"] += h.get("ramGB") or 0
            c["hosts"].add(h["host"])
        for v in running:
            c = self.cl.get((v["vcenterKey"], v.get("cluster")))
            if c:
                c["vcpu"] += v.get("vcpu") or 0
                c["gb"] += v.get("ramGB") or 0

    def fits(self, key, v) -> bool:
        c = self.cl.get(key)
        if not c or c["cores"] <= 0 or c["ram"] <= 0:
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


def simulate(hosts, vms, datastores, backing, sites, units, images, targets, policy: Policy, at: dt.datetime,
             params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    params = params or {}
    at = _dt(at)
    site_vcs = {n: list(s.get("vcenters") or []) for n, s in sites.items()}
    vc_site = {vc: n for n, vcs in site_vcs.items() for vc in vcs}
    site_of = lambda vc: vc_site.get(vc, vc)                                          # noqa: E731
    vcs_of = lambda site: site_vcs.get(site, [site])                                  # noqa: E731
    ds_by_name = {(d["vcenterKey"], d["name"]): d["dsKey"] for d in datastores}

    # ---- 1. dead zone
    dead_hosts, dead_vcs, dead_sites, dead_arrays, dead_ds = set(), set(), set(), set(), set()
    for t in targets:
        ty, vc = t["type"], t.get("vcenterKey")
        if ty == "host":
            dead_hosts.add((vc, t["name"]))
        elif ty == "cluster":
            dead_hosts |= {(h["vcenterKey"], h["host"]) for h in hosts if h["vcenterKey"] == vc and h["cluster"] == t["name"]}
        elif ty == "datastore":
            dead_ds.add((vc, t.get("key") or ds_by_name.get((vc, t.get("name")))))
        elif ty == "array":
            dead_arrays.add(t["key"])
        elif ty == "vcenter":
            dead_vcs.add(vc)
        elif ty == "site":
            dead_sites.add(t["name"])
            dead_vcs |= set(vcs_of(t["name"]))
            for arr in set(backing.values()):          # array dies with the site only if all datastores it backs sit in it
                if all(k[0] in dead_vcs for k, a in backing.items() if a == arr):
                    dead_arrays.add(arr)
    dead_hosts |= {(h["vcenterKey"], h["host"]) for h in hosts if h["vcenterKey"] in dead_vcs}
    local_dead = {(d["vcenterKey"], d["dsKey"]) for d in datastores
                  if d.get("hostCount") == 1 and any((d["vcenterKey"], n) in dead_hosts for n in d.get("hosts") or [])}

    def ds_dead(vc, ds) -> bool:
        return (vc, ds) in dead_ds or vc in dead_vcs or backing.get((vc, ds)) in dead_arrays or (vc, ds) in local_dead

    all_ds = {(d["vcenterKey"], d["dsKey"]): d for d in datastores}
    all_ds.update({k: {"vcenterKey": k[0], "dsKey": k[1], "name": k[1]} for k in backing if k not in all_ds})
    live_ds = {k: float(d.get("freeGB") or 0) for k, d in all_ds.items() if not ds_dead(*k)}
    dead_unit = lambda info: bool(info) and ((info.get("location") == "site" and info.get("site") in dead_sites) or  # noqa: E731
                                              (info.get("location") == "array" and info.get("array") in dead_arrays))
    dead_units = sorted(k for k, info in units.items() if dead_unit(info))

    # ---- 2. affected VMs
    stopped, data_only, unknown_ds, running = [], [], [], []
    for v in vms:
        vc, hd = v["vcenterKey"], (v["vcenterKey"], v.get("host")) in dead_hosts
        dd = v.get("dsKey") is not None and ds_dead(vc, v["dsKey"])
        if not v.get("isPoweredOn"):
            if dd:
                data_only.append(v)
        elif dd:
            stopped.append((v, "datastore"))
        elif hd:
            stopped.append((v, "host"))
        else:
            running.append(v)
            if v.get("dsKey") is None:
                unknown_ds.append(v)
    if not any(ds_dead(*k) for k in all_ds):
        unknown_ds = []

    # ---- 3. restore points (only for VMs that need a restore)
    owners: Dict[str, set] = {}
    for v in vms:
        for k in vm_client_keys(v):
            owners.setdefault(k, set()).add((v["vcenterKey"], v["vm"]))
    stats = {"assumedRestorePoints": 0, "imagesNoUnitInfo": 0, "unitsUnknownLocation": set(), "haUnknown": 0, "ambiguousClients": 0}

    def alive(im) -> Tuple[bool, bool]:
        """(copy survives at `at`, location only assumed)"""
        su = im.get("storageUnits")
        if not su:
            exp = _dt(im.get("expiresAt"))
            stats["imagesNoUnitInfo"] += 1
            return (exp is None or exp > at), True
        sure = assumed = False
        for u, exp in su:
            exp = _dt(exp)
            if exp is not None and exp <= at:
                continue
            info = units.get((im.get("nbuKey"), u))
            if dead_unit(info):
                continue
            if info and info.get("location") in ("site", "array", "offsite"):
                sure = True
            else:
                assumed = True
                stats["unitsUnknownLocation"].add((im.get("nbuKey"), u))
        return sure or assumed, not sure

    def restore_point(v) -> Tuple[Optional[Dict[str, Any]], bool]:
        amb = False
        best = None
        for k in vm_client_keys(v):
            if len(owners.get(k, ())) > 1:
                amb = True
                continue
            ims, flags = [], {}
            for im in images.get(k, []):
                ok, ass = alive(im)
                ims.append(dict(im, expired=not ok))
                flags[(im.get("policy"), im["backupTime"])] = ass
            for p in restore_points(ims, chain_since=dt.datetime.min)["points"]:
                if p["restorable"]:
                    if best is None or p["at"] > best["at"]:
                        best = {"at": p["at"], "readGB": p["readGB"],
                                "assumed": any(flags.get((p["policy"], c["at"]), False) for c in p["chain"])}
                    break
        if best is None and amb:
            stats["ambiguousClients"] += 1
        return best, amb and best is None

    # ---- 4. placement, one shared ledger, phases HA -> restore_local -> restore_dr
    ok_hosts = [h for h in hosts if h.get("status") == "connected" and (h["vcenterKey"], h["host"]) not in dead_hosts]
    led = _Ledger(ok_hosts, running, policy)
    ha_flag: Dict[Tuple[str, str], Tuple[Optional[bool], Optional[str]]] = {}
    for h in hosts:
        k = (h["vcenterKey"], h["cluster"])
        if ha_flag.get(k, (None,))[0] is None:
            ha_flag[k] = (h.get("clusterHa"), h.get("platform"))

    def sys_fields(v):
        s = v.get("system") or {}
        return {"system": s.get("name"), "criticality": s.get("criticality")}

    out: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for v, cause in sorted(stopped, key=lambda x: _prio(x[0])):
        out[(v["vcenterKey"], v["vm"])] = {
            "vm": v["vm"], "vcenterKey": v["vcenterKey"], "ip": v.get("ipAddress"), **sys_fields(v), "state": None,
            "reason": None, "cause": cause, "target": None, "restorePoint": None, "ambiguous": False, "_v": v}
    order = [out[(v["vcenterKey"], v["vm"])] for v, _c in sorted(stopped, key=lambda x: _prio(x[0]))]

    def place(r, key, ds_name, state, reason):
        led.put(key, r["_v"])
        r.update(state=state, reason=reason, target={"vcenterKey": key[0], "cluster": key[1], "dsName": ds_name})

    # phase 1: HA restart in the VM's own cluster
    for r in order:
        v = r["_v"]
        if r["cause"] != "host":
            continue
        key = (v["vcenterKey"], v.get("cluster"))
        ha, plat = ha_flag.get(key, (None, None))
        note = ""
        if ha is None:
            ha = (params.get("haUnknown") or ("assume_on" if plat == "nutanix" else "assume_off")) == "assume_on"
            stats["haUnknown"] += 1
            note = " (HA không rõ, theo giả định)"
        if not ha:
            r.update(state="wait_repair", reason="cluster không bật HA" + note)
        elif key not in led.cl:
            r.update(state="wait_repair", reason="không còn host sống trong cluster")
        elif led.fits(key, v):
            place(r, key, v.get("datastore"), "ha", "HA khởi động lại tự động" + note)
        else:
            r.update(state="wait_repair", reason="không đủ tài nguyên trong cluster" + note)

    def pick(v, site) -> Optional[Tuple[Tuple[str, str], str]]:
        cands = []
        for key, c in led.cl.items():
            if key[0] not in vcs_of(site) or not led.fits(key, v):
                continue
            dss = [(-free, d["name"], k) for k, free in live_ds.items() if k[0] == key[0] and free >= (v.get("diskUsedGB") or 0)
                   for d in [all_ds[k]] if not d.get("hosts") or c["hosts"] & set(d["hosts"])]
            if dss:
                cands.append((-led.free_ram(key), key, min(dss)))
        if not cands:
            return None
        _, key, (_f, name, dk) = min(cands)
        live_ds[dk] -= v.get("diskUsedGB") or 0
        return key, name

    # restore points for datastore-caused outages
    need = [r for r in order if r["cause"] == "datastore"]
    for r in need:
        rp, amb = restore_point(r["_v"])
        r["ambiguous"] = amb
        if rp is None:
            r.update(state="lost", reason="không còn bản sao lưu khôi phục được" + (" (client mơ hồ)" if amb else ""))
        else:
            r["restorePoint"] = rp
            stats["assumedRestorePoints"] += rp["assumed"]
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
    stats["unitsUnknownLocation"] = len(stats["unitsUnknownLocation"])
    return {
        "vms": order, "dataOnly": [row(v) for v in data_only], "unknownDatastore": [row(v) for v in unknown_ds],
        "deadHosts": sorted(dead_hosts), "deadDatastores": [{"vcenterKey": k[0], "dsKey": k[1], "name": all_ds[k]["name"]}
                                                           for k in sorted(all_ds) if ds_dead(*k)],
        "deadArrays": sorted(dead_arrays), "deadUnits": dead_units, "assumptions": stats}
