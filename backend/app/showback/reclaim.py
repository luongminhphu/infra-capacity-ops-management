"""Thu hồi tài nguyên có giá trị tiền: what each capacity finding / old snapshot costs per month at showback prices.

  decommission  VM tắt lâu (vm_off)         — the whole VM cost (disk + backup keep being paid while it is off)
  idle          VM bật nhưng rảnh (vm_idle)  — the whole VM cost
  rightsize     thừa vCPU (vm_overprovision) — vCPU above ceil(vCPU × usage % / ngưỡng %), at least 2, × giá vCPU
  rightsize_ram thừa RAM (Zabbix, trong HĐH)  — RAM above rightsize_ram(), × giá RAM (D-GD6: one trusted host, ≥ 28 days)
  snapshot      snapshot cũ hơn 7 ngày        — size GB × giá disk

Numbers: capacity.build_compliance_findings (the same codes as Capacity → Phát hiện) and showback.report (the same cost as
Chi phí theo hệ thống). Money in whole VND per month."""
import datetime as dt
import math
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from ..shared.text import vn_num

SNAPSHOT_DAYS = 7
KIND_LABELS = {"decommission": "Thu hồi VM tắt lâu", "idle": "Thu hồi VM không dùng", "rightsize": "Giảm vCPU thừa",
               "rightsize_ram": "Giảm RAM thừa", "snapshot": "Xoá snapshot cũ"}


def rightsize_vcpu(vcpu: int, usage_pct: float, threshold_pct: float) -> int:
    """vCPU that keeps usage under the threshold: ceil(vcpu × usage / threshold), never below 2 nor above today."""
    if threshold_pct <= 0:
        return vcpu
    return max(2, min(vcpu, math.ceil(vcpu * usage_pct / threshold_pct)))


RAM_TARGET_PCT = 80      # peak after the cut stays under this
RAM_FLOOR_GB = 4
RAM_MIN_CUT_GB = 2
RAM_MIN_DAYS = 28
RAM_TOTAL_TOLERANCE = 0.10   # Zabbix vm.memory.size[total] vs vCenter ramGB: a larger gap = wrong match / ballooning


def rightsize_ram(ram_gb: float, peak_pct: float) -> int:
    """GB that keeps the 30-day peak under RAM_TARGET_PCT: max(floor, ceil(RAM × peak / target), half of today), never above today."""
    ram = int(math.ceil(ram_gb))
    return min(ram, max(RAM_FLOOR_GB, math.ceil(ram_gb * peak_pct / RAM_TARGET_PCT), math.ceil(ram_gb / 2)))


def ram_candidate(v: Dict[str, Any], mem: Optional[Dict[str, Any]]) -> Optional[int]:
    """RAM after the cut, or None when D-GD6 says no (VM off, no trusted single host, short trend, total mismatch, small cut)."""
    ram = float(v.get("ramGB") or 0)
    if not v.get("isPoweredOn") or not mem or ram <= 0 or mem.get("peakPct") is None or (mem.get("trendDays") or 0) < RAM_MIN_DAYS:
        return None
    total = mem.get("totalGB")
    if not total or abs(total - ram) > ram * RAM_TOTAL_TOLERANCE:
        return None
    after = rightsize_ram(ram, float(mem["peakPct"]))
    return after if ram - after >= RAM_MIN_CUT_GB else None


def pick(findings: List[Dict[str, Any]], raw: Dict[Any, Dict[str, Any]], threshold: float) -> List[Any]:
    """(kind, finding, vcpuAfter) one per VM: a VM reclaimed whole (off / idle) is not also listed for vCPU."""
    out, seen = [], set()
    for want in (("vm_off", "vm_idle"), ("vm_overprovision",)):
        for f in findings:
            key = (f.get("vcenterKey") or "", f.get("entity"))
            if f["type"] not in want or key in seen:
                continue
            kind = {"vm_off": "decommission", "vm_idle": "idle", "vm_overprovision": "rightsize"}[f["type"]]
            after = None
            if kind == "rightsize":
                v = raw.get(key) or {}
                vcpu = int(v.get("vcpu") or 0)
                after = rightsize_vcpu(vcpu, float(v.get("cpuUsagePctRaw") or 0), threshold)
                if after >= vcpu:
                    continue
            seen.add(key)
            out.append((kind, f, after))
    return out


def report(db: Session, osc=None, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    from .. import capacity, data_access
    from ..config import get_settings
    from ..models import VmSnapshotState
    from . import service as showback
    now = now or dt.datetime.utcnow()
    sb = showback.report(db, osc=osc, with_basis=False)
    cost = {(v.get("vcenterKey") or "", v["vm"]): v for v in sb["vms"]}
    prices = sb["prices"]
    hosts, vms, _ = data_access.get_latest_combined(db, None)
    policy = data_access.get_effective_policy(db, get_settings())
    findings = capacity.build_compliance_findings(hosts, vms, policy)
    raw = {(x.get("vcenterKey") or "", x.get("vm")): x for x in vms}
    threshold = 100 / policy.cpu_overcommit_max if policy.cpu_overcommit_max > 0 else 15.0   # same as capacity.py / core.js
    rows: List[Dict[str, Any]] = []
    for kind, f, after in pick(findings, raw, threshold):
        v = cost.get((f.get("vcenterKey") or "", f.get("entity")))
        if v is None:                                        # owner filter: VMs outside the scope are not in showback
            continue
        saving = v["cost"]["total"]
        if kind == "rightsize":
            saving = int(round((int(v.get("vcpu") or 0) - after) * float(prices.get("vcpu") or 0)))
            if saving <= 0:
                continue
        rows.append({"kind": kind, "kindLabel": KIND_LABELS[kind], "code": f["code"], "vm": v["vm"], "ip": v.get("ip"),
                     "vcenterKey": v.get("vcenterKey"), "system": v.get("system"), "reason": f.get("metric"),
                     "vcpu": v.get("vcpu"), "vcpuAfter": after, "saving": saving})
    from ..monitoring.service import vm_metrics
    whole = {(r["vcenterKey"] or "", r["vm"]) for r in rows if r["kind"] in ("decommission", "idle")}
    for key, m in vm_metrics(db).items():
        v, x = cost.get(key), raw.get(key)
        after = ram_candidate(x, m["memory"]) if v is not None and x is not None and key not in whole else None
        if after is None:
            continue
        ram = float(x["ramGB"])
        saving = int(round((ram - after) * float(prices.get("ram_gb") or 0)))
        if saving <= 0:
            continue
        rows.append({"kind": "rightsize_ram", "kindLabel": KIND_LABELS["rightsize_ram"], "code": None, "vm": v["vm"], "ip": v.get("ip"),
                     "vcenterKey": v.get("vcenterKey"), "system": v.get("system"),
                     "reason": f"RAM {vn_num(ram, 0)} GB, đỉnh 30 ngày {vn_num(m['memory']['peakPct'], 1)} % (Zabbix, không tính cache) "
                               f"→ {after} GB; cần tắt VM, owner xác nhận",
                     "vcpu": None, "vcpuAfter": None, "saving": saving})
    disk_price = float(((prices.get("disk_gb") or {}).get("")) or 0)
    for s in db.query(VmSnapshotState).filter(VmSnapshotState.oldest_at < now - dt.timedelta(days=SNAPSHOT_DAYS),
                                              VmSnapshotState.size_gb > 0):
        key = (s.vcenter_key, s.vm)
        if key not in cost:                                  # owner filter: not a VM of the selected systems
            continue
        v = cost[key]
        rows.append({"kind": "snapshot", "kindLabel": KIND_LABELS["snapshot"], "code": None, "vm": s.vm, "ip": v.get("ip"),
                     "vcenterKey": s.vcenter_key, "system": v.get("system"),
                     "reason": f"{s.snapshot_count} snapshot, cũ nhất {(now - s.oldest_at).days} ngày, {vn_num(s.size_gb or 0, 1)} GB",
                     "vcpu": None, "vcpuAfter": None, "saving": int(round((s.size_gb or 0) * disk_price))})
    rows.sort(key=lambda r: (-r["saving"], r["vm"]))
    by_kind = {k: {"label": lbl, "count": sum(1 for r in rows if r["kind"] == k), "saving": sum(r["saving"] for r in rows if r["kind"] == k)}
               for k, lbl in KIND_LABELS.items()}
    by_sys: Dict[Any, Dict[str, Any]] = {}
    for r in rows:
        s = r["system"] or {}
        g = by_sys.setdefault(s.get("id"), {"system": f"{s['code']} — {s['name']}" if s else "Chưa gán hệ thống",
                                            "owner": s.get("ownerEmail"), "systemId": s.get("id"), "count": 0, "saving": 0})
        g["count"] += 1
        g["saving"] += r["saving"]
    priced = any(float(prices.get(k) or 0) for k in ("vcpu", "ram_gb")) or disk_price > 0
    return {"year": sb["year"], "items": rows, "byKind": by_kind, "pricesMissing": not priced,
            "bySystem": sorted(by_sys.values(), key=lambda g: -g["saving"]),
            "total": {"count": len(rows), "saving": sum(r["saving"] for r in rows)}}
