"""One root for many slow VMs: the resource pool whose limit holds them, or the host that lost paths to their LUNs. Pure; the causes come from
diagnose.py. Volumes, hosts and clusters have their own findings (storage/chain.slow_volumes, contention/rules.clusters)."""
from collections import defaultdict
from typing import Any, Dict, List, Tuple

from ..shared.text import vn_num
from ..timeutil import parse_iso_utc, to_vn_str
from .diagnose import CHECK_PATHS, POOL_LIMITS, pool_share, slowest

MIN_VMS, MIN_SHARE = 3, 20               # VMs with the cause, and their % of the measured VMs under the same pool
KINDS = {"pool_cpu": (*POOL_LIMITS["cpu"], "CPU"), "pool_ram": (*POOL_LIMITS["ram"], "memory")}
Key = Tuple[str, str]


def pools(vms: Dict[Key, Dict[str, Any]], facts: Dict[Key, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """vms: measured VMs {(vCenter, name): {"cluster", "causes"}}; facts: {(vCenter, name): VM facts}. The root is the pool the VM's own
    cause names (the fullest one above it); a pool has no id in the facts, so its limit tells two of one name apart."""
    under, hit, used_of = defaultdict(set), defaultdict(set), {}
    for k, v in vms.items():
        found = {c["key"] for c in v["causes"]}
        for kind, (limit, used, _unit, _word) in KINDS.items():
            above = [(pool_share(p, limit, used), p["name"], p) for p in (facts.get(k) or {}).get("pools") or [] if limit in p]
            keys = {name: (k[0], v.get("cluster") or "", kind, name, p[limit]) for _s, name, p in above}
            for key in keys.values():
                under[key].add(k)
            if above and kind in found:
                _s, name, p = max(above, key=lambda x: x[:2])
                hit[keys[name]].add(k)
                used_of[keys[name]] = p.get(used)
    out = []
    for key, slow in hit.items():
        vc, cluster, kind, name, limit = key
        n, total = len(slow), len(under[key])
        if n < MIN_VMS or n * 100 < MIN_SHARE * total:
            continue
        _l, _u, unit, word = KINDS[kind]
        out.append({"kind": kind, "vcenterKey": vc, "cluster": cluster, "name": name, "count": n, "vms": sorted(v for _vc, v in slow),
                    "title": f"{n} VM cùng bị một resource pool giữ lại",
                    "text": f"{n} / {total} VM đo được trong resource pool {name} bị {word} limit của pool giữ lại; pool đang dùng "
                            f"{vn_num(used_of[key], 0)} / {vn_num(limit, 0)} {unit}.",
                    "action": f"Nâng {word} limit của pool hoặc chuyển bớt VM khỏi pool, không xử lý từng VM."})
    return out


def paths(vms: Dict[Key, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """vms: {(vCenter, name): {"cluster", "host", "causes", "hops"}}. A VM counts when its slowest datastore is one its host lost paths to and neither
    the array nor its QoS explains the wait. No share is asked for: the wait is measured on that LUN of that host. A datastore as slow on a host
    that is not known to have lost paths is slow for another reason; with more than half of the paths left, they are not worth blaming."""
    waits, elsewhere = [], set()
    for k, v in vms.items():
        hop = slowest(v["hops"])
        if hop and any(c["key"] == "storage" for c in v["causes"]) and hop["at"] in ("esxi", "path", "unclear"):
            p = hop["paths"]
            if p and p["dead"]:
                if p["confirmed"] and p["up"] * 2 <= p["total"]:
                    waits.append((k, v, hop))
            else:
                elsewhere.add((k[0], hop["dsKey"]))
    by_host = defaultdict(list)
    for k, v, hop in waits:
        if (k[0], hop["dsKey"]) not in elsewhere:
            by_host[(k[0], v["cluster"] or "", v["host"])].append((k[1], hop))
    out = []
    for (vc, cluster, host), got in by_host.items():
        if len(got) >= MIN_VMS:
            left = sorted({(h["datastore"], f"còn {h['paths']['up']}/{h['paths']['total']} đường") for _vm, h in got})
            out.append({"kind": "paths", "vcenterKey": vc, "cluster": cluster, "name": host, "count": len(got), "vms": sorted(vm for vm, _h in got),
                        "title": f"{len(got)} VM chờ disk trên một host đang mất đường tới LUN",
                        "text": f"{len(got)} VM trên host {host} chờ disk ở datastore mà host đang mất đường tới: "
                                + ", ".join(f"{ds} ({n})" for ds, n in left)
                                + f"; đường đọc lúc {to_vn_str(parse_iso_utc(got[0][1]['paths']['readAt']), '%H:%M %d/%m')}.",
                        "action": f"Có thể do mất đường. {CHECK_PATHS}."})
    return out


def find(vms: Dict[Key, Dict[str, Any]], facts: Dict[Key, Dict[str, Any]]) -> List[Dict[str, Any]]:
    return sorted(pools(vms, facts) + paths(vms), key=lambda r: (-r["count"], r["name"]))
