"""Showback arithmetic (pure, tested with fixed VMs). Money is integer VND; every component is rounded ROUND_HALF_UP once.

vm:     {vm, vcenterKey, cluster, system ({id, code, name, department} | None), poweredOn, vcpu, ramGB, diskGB (allocated),
         tier (storage array key | ""), backupGB (front-end GB when protected, else None), windows (bool)}
prices: {"vcpu": int, "ram_gb": int, "disk_gb": {tier: int, "": int}, "backup_gb": int, "win_vm": int} — VND / unit / month
A powered-off VM pays only its disk (and backup): CPU, RAM and the Windows licence follow running VMs."""
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Dict, List

NO_SYSTEM, NO_DEPARTMENT = "Chưa gán hệ thống", "Chưa có phòng ban"
PARTS = ("cpu", "ram", "disk", "backup", "license")
PART_NAMES = {"cpu": "vCPU", "ram": "RAM", "disk": "disk", "backup": "backup", "license": "license Windows"}
NO_PRICE = "Chưa có đơn giá"
COLUMNS = (("cpu", "ram"), ("disk", "backup"), ("license",))      # CPU + RAM · Disk + backup · License


def missing_parts(prices: Dict[str, Any]) -> List[str]:
    """Cost parts with no unit price: nothing above 0 and nothing saved (a saved 0 is a decision, not a gap)."""
    disk = prices.get("disk_gb") or {}
    have = {"cpu": ("vcpu", prices.get("vcpu")), "ram": ("ram_gb", prices.get("ram_gb")), "disk": ("disk_gb|", any(disk.values())),
            "backup": ("backup_gb", prices.get("backup_gb")), "license": ("win_vm", prices.get("win_vm"))}
    saved = set(prices.get("saved") or [])
    return [p for p in PARTS if not have[p][1] and have[p][0] not in saved and not (p == "disk" and any(k.startswith("disk_gb|") for k in saved))]


def missing_note(missing: List[str]) -> str:
    return f"chưa gồm {', '.join(PART_NAMES[p] for p in missing)}" if missing else ""


def _money(qty: Any, price: int) -> int:
    return int((Decimal(str(qty or 0)) * Decimal(price or 0)).quantize(Decimal(1), ROUND_HALF_UP))


def vm_cost(v: Dict[str, Any], prices: Dict[str, Any]) -> Dict[str, int]:
    on = bool(v.get("poweredOn"))
    disk = prices.get("disk_gb") or {}
    c = {"cpu": _money(v.get("vcpu"), prices.get("vcpu", 0)) if on else 0,
         "ram": _money(v.get("ramGB"), prices.get("ram_gb", 0)) if on else 0,
         "disk": _money(v.get("diskGB"), disk.get(v.get("tier") or "", disk.get("", 0))),
         "backup": _money(v.get("backupGB"), prices.get("backup_gb", 0)) if v.get("backupGB") else 0,
         "license": int(prices.get("win_vm", 0)) if on and v.get("windows") else 0}
    c["total"] = sum(c[p] for p in PARTS)
    return c


def _group(rows: List[Dict[str, Any]], key, label) -> List[Dict[str, Any]]:
    acc: Dict[Any, Dict[str, Any]] = {}
    for r in rows:
        k = key(r)
        g = acc.setdefault(k, {"key": k, "label": label(r), "vms": 0, "vcpu": 0.0, "ramGB": 0.0, "diskGB": 0.0, **{p: 0 for p in PARTS}, "total": 0})
        g["vms"] += 1
        for f in ("vcpu", "ramGB", "diskGB"):
            g[f] += r.get(f) or 0
        for p in PARTS + ("total",):
            g[p] += r["cost"][p]
    out = sorted(acc.values(), key=lambda g: (-g["total"], str(g["label"])))
    for g in out:
        for f in ("vcpu", "ramGB", "diskGB"):
            g[f] = round(g[f], 1)
    return out


def system_label(r: Dict[str, Any], none: Any = NO_SYSTEM) -> Any:
    """"MÃ — Tên" of the system of a VM row."""
    return f"{r['system']['code']} — {r['system']['name']}" if r.get("system") else none


def showback(vms: List[Dict[str, Any]], prices: Dict[str, Any]) -> Dict[str, Any]:
    rows = [{**v, "cost": vm_cost(v, prices)} for v in vms]
    total = {p: sum(r["cost"][p] for r in rows) for p in PARTS + ("total",)}
    return {"vms": sorted(rows, key=lambda r: (-r["cost"]["total"], r["vm"])),
            "bySystem": _group(rows, lambda r: r["system"]["id"] if r.get("system") else None, system_label),
            "byDepartment": _group(rows, lambda r: (r.get("system") or {}).get("department") or NO_DEPARTMENT,
                                   lambda r: (r.get("system") or {}).get("department") or NO_DEPARTMENT),
            "byCluster": _group(rows, lambda r: (r.get("vcenterKey"), r.get("cluster")), lambda r: f"{r.get('cluster') or '—'} · {r.get('vcenterKey') or ''}"),
            "totals": {**total, "vms": len(rows)}}


def suggest(monthly_cost: int, used: Dict[str, float], weights: Dict[str, float]) -> Dict[str, Any]:
    """Suggested unit prices: the monthly infrastructure cost split by weight over the allocated vCPU / RAM GB / disk GB."""
    out = {}
    for item, unit in (("vcpu", "vcpu"), ("ram_gb", "ramGB"), ("disk_gb", "diskGB")):
        q = used.get(unit) or 0
        out[item] = int((Decimal(monthly_cost) * Decimal(str(weights[item])) / Decimal(str(q))).quantize(Decimal(1), ROUND_HALF_UP)) if q else None
    return out
