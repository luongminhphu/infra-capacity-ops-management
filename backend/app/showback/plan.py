"""Kế hoạch tối ưu của một VM (pure, tested): its reclaim proposals and its causes put in the order to carry them out.

  1 a VM off / idle for long: reclaim it whole, nothing else       2 delete old snapshots, consolidate the disks
  3 take away CPU / IOPS / memory / pool limits                     4 one power-off for everything that needs it: vCPU, RAM, CPU hot-add
Each step {key, text, off (the VM must be off), saving?, cost?}: VND per month, left out when there is no money in it or its unit has no
price. What a step saves and what an added vCPU / GB costs are summed apart."""
from typing import Any, Dict, List, Optional


def steps(v: Dict[str, Any], items: List[Dict[str, Any]], causes: List[Dict[str, Any]], prices: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """v: inventory row; items: reclaim.vm_items of this VM; causes: contention/diagnose.causes. None = nothing to do."""
    by, why = {r["kind"]: r for r in items}, {c["key"]: c for c in causes}
    out: List[Dict[str, Any]] = []

    def add(key: str, text: str, off: bool = False, **money: Any) -> None:
        out.append({"key": key, "text": text, "off": off, **{k: int(round(m)) for k, m in money.items() if m}})
    whole = by.get("decommission") or by.get("idle")
    if whole:
        add(whole["kind"], f"Xác nhận với owner rồi thu hồi cả VM ({whole['reason']})", saving=whole["saving"])
    else:
        if "snapshot" in by:
            add("snapshot", f"Xoá snapshot cũ ({by['snapshot']['reason']})", saving=by["snapshot"]["saving"])
        elif "snapshot" in why:
            add("snapshot", why["snapshot"]["action"].rstrip("."))
        if "cpu_limit" in why:
            add("cpu_limit", why["cpu_limit"]["action"].rstrip("."))
        for key in ("pool_cpu", "pool_ram"):
            if key in why:
                add(key, why[key]["action"].rstrip("."))
        if (why.get("iops_limit") or {}).get("limited"):
            add("iops_limit", why["iops_limit"]["action"].rstrip("."))
        if (why.get("ram") or {}).get("limited"):
            add("mem_limit", "Gỡ memory limit")
        vcpu, ram = int(v.get("vcpu") or 0), float(v.get("ramGB") or 0)
        cut, more = by.get("rightsize"), (why.get("few_vcpu") or {}).get("vcpuAfter")
        if cut:
            add("vcpu", f"Giảm {vcpu} → {cut['vcpuAfter']} vCPU", True, saving=cut["saving"])
        elif more:
            add("vcpu", f"Tăng {vcpu} → {more} vCPU, sau khi owner xác nhận", True, cost=(more - vcpu) * float(prices.get("vcpu") or 0))
        cut, more = by.get("rightsize_ram"), (why.get("ram") or {}).get("ramAfter")
        if cut:
            add("ram", f"Giảm RAM {ram:g} → {cut['ramAfter']} GB, sau khi owner xác nhận", True, saving=cut["saving"])
        elif more:
            add("ram", f"Tăng RAM {ram:g} → {more} GB, sau khi owner xác nhận", True, cost=(more - ram) * float(prices.get("ram_gb") or 0))
        if (why.get("numa") or {}).get("strength") == "strong" and "rightsize" not in by:
            add("numa", why["numa"]["step"], True)
    note = f"Chưa xét giảm vCPU: {v['cpuHold']}. Xử lý xong, ICO xét lại sau 7 ngày." if v.get("cpuHold") and not whole else ""
    if not out and not note:
        return None
    return {"steps": out, "saving": sum(s.get("saving", 0) for s in out), "cost": sum(s.get("cost", 0) for s in out), "off": any(s["off"] for s in out), "note": note}
