"""Contention levels (pure, tested). One row = latest figures of one VM / host + consecutive polls with balloon / swap.

  CPU ready      ≥ 5 % THEO DÕI · ≥ 10 % CẢNH BÁO
  co-stop        ≥ 3 % THEO DÕI · ≥ 6 % CẢNH BÁO
  balloon / swap > 0 for ≥ 3 consecutive syncs → THEO DÕI (swap: CẢNH BÁO)
  disk latency   ≥ 20 ms THEO DÕI · ≥ 50 ms CẢNH BÁO
A cluster where ≥ 20 % of its measured VMs are at THEO DÕI or worse is a cluster finding at CẢNH BÁO."""
from typing import Any, Dict, List, Optional, Tuple
from ..shared.levels import LEVEL_RANK
from ..shared.text import percentile

READY = (5.0, 10.0)
COSTOP = (3.0, 6.0)
LATENCY = (20.0, 50.0)
QUEUE_MS = 2.0                    # a threshold ICO chose: time a command waits in the host before it reaches the device
LIMITED = (1.0, 5.0)        # % of time held back by a CPU limit: possible, strong (no level)
SUSTAINED = 3
DROP = 0.1          # % of packets, for the diagnosis only (no level): ICO's own threshold, Broadcom publishes none
CLUSTER_SHARE = 0.20


def _two(v: Optional[float], t: Tuple[float, float]) -> Optional[str]:
    if v is None:
        return None
    return "bad" if v >= t[1] else "warn" if v >= t[0] else None


def _vn(v: float) -> str:
    return f"{v:g}".replace(".", ",")


def assess(r: Dict[str, Any]) -> Tuple[str, List[str]]:
    """(level, reasons) of one row."""
    found = []
    for key, t, label, unit in (("readyPct", READY, "CPU ready", "%"), ("costopPct", COSTOP, "co-stop", "%"),
                                ("latencyMs", LATENCY, "độ trễ disk", " ms")):
        lv = _two(r.get(key), t)
        if lv:
            found.append((lv, f"{label} {_vn(r[key])}{unit}"))
    if (r.get("balloonMB") or 0) > 0 and r.get("balloonPolls", 0) >= SUSTAINED:
        found.append(("warn", f"balloon {_vn(r['balloonMB'])} MB ({r['balloonPolls']} lần liên tiếp)"))
    if (r.get("swappedMB") or 0) > 0 and r.get("swapPolls", 0) >= SUSTAINED:
        found.append(("bad", f"swap {_vn(r['swappedMB'])} MB ({r['swapPolls']} lần liên tiếp)"))
    if not found:
        return "ok", []
    found.sort(key=lambda x: LEVEL_RANK[x[0]])
    return found[0][0], [t for _, t in found]


def clusters(vms: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Cluster findings from the assessed VM rows (each with "level")."""
    per: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for v in vms:
        per.setdefault((v["vcenterKey"], v.get("cluster") or ""), []).append(v)
    out = []
    for (vc, cl), rows in per.items():
        hot = [r for r in rows if r["level"] != "ok"]
        share = len(hot) / len(rows)
        out.append({"vcenterKey": vc, "cluster": cl, "vms": len(rows), "hot": len(hot), "sharePct": round(share * 100, 1),
                    "level": "bad" if rows and share >= CLUSTER_SHARE else "ok",
                    "readyAvg": round(sum(r.get("readyPct") or 0 for r in rows) / len(rows), 2)})
    out.sort(key=lambda c: (LEVEL_RANK[c["level"]], -c["sharePct"], c["cluster"]))
    return out


def cluster_figures(vms: List[Dict[str, Any]]) -> Dict[str, Dict[str, float]]:
    """{cluster: {readyP95, costopP95, contendedPct}} from perf VM rows (powered-on VMs only). contendedPct = share of
    the VMs with CPU ready ≥ the READY warn threshold; a metric with no readings is left out."""
    per: Dict[str, List[Dict[str, Any]]] = {}
    for v in vms:
        if v.get("cluster"):
            per.setdefault(v["cluster"], []).append(v)
    out: Dict[str, Dict[str, float]] = {}
    for cl, rows in per.items():
        ready = [r["readyPct"] for r in rows if r.get("readyPct") is not None]
        costop = [r["costopPct"] for r in rows if r.get("costopPct") is not None]
        f = {"readyP95": percentile(ready, 95), "costopP95": percentile(costop, 95),
             "contendedPct": round(sum(1 for x in ready if x >= READY[0]) * 100 / len(ready), 2) if ready else None}
        out[cl] = {k: v for k, v in f.items() if v is not None}
    return out
