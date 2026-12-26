"""One root for many slow VMs: the resource pool whose limit holds them. Pure; the causes come from diagnose.py."""
from collections import defaultdict
from typing import Any, Dict, List, Tuple

from ..shared.text import vn_num
from .diagnose import LIMIT_NEAR

MIN_VMS, MIN_SHARE = 3, 20               # VMs with the cause, and their % of the measured VMs under the same pool
KINDS = {"pool_cpu": ("cpuLimitMhz", "cpuUsedMhz", "CPU", "MHz"), "pool_ram": ("memLimitMB", "memUsedMB", "memory", "MB")}
Key = Tuple[str, str]


def pools(vms: Dict[Key, Dict[str, Any]], facts: Dict[Key, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """vms: measured VMs {(vCenter, name): {"cluster", "causes"}}; facts: {(vCenter, name): VM facts}. The root is the pool the VM's own
    cause names (the fullest one above it); a pool has no id in the facts, so its limit tells two of one name apart."""
    under, hit, used_of = defaultdict(set), defaultdict(set), {}
    for k, v in vms.items():
        found = {c["key"] for c in v["causes"]}
        for kind, (limit, used, _word, _unit) in KINDS.items():
            above = [((p.get(used) or 0) / max(p[limit], 1), p["name"], p) for p in (facts.get(k) or {}).get("pools") or [] if limit in p]
            keys = {name: (k[0], v.get("cluster") or "", kind, name, p[limit]) for _s, name, p in above}
            for key in keys.values():
                under[key].add(k)
            if above and kind in found:
                share, name, p = max(above, key=lambda x: x[:2])
                if share >= LIMIT_NEAR:
                    hit[keys[name]].add(k)
                    used_of[keys[name]] = p.get(used)
    out = []
    for key, slow in hit.items():
        vc, cluster, kind, name, limit = key
        n, total = len(slow), len(under[key])
        if n < MIN_VMS or n * 100 < MIN_SHARE * total:
            continue
        _l, _u, word, unit = KINDS[kind]
        out.append({"kind": kind, "vcenterKey": vc, "cluster": cluster, "name": name, "count": n, "total": total, "vms": sorted(v for _vc, v in slow),
                    "text": f"{n} / {total} VM đo được trong resource pool {name} bị {word} limit của pool giữ lại; pool đang dùng "
                            f"{vn_num(used_of[key], 0)} / {vn_num(limit, 0)} {unit}.",
                    "action": f"Nâng {word} limit của pool hoặc chuyển bớt VM khỏi pool, không xử lý từng VM."})
    return sorted(out, key=lambda r: (-r["count"], r["name"]))
