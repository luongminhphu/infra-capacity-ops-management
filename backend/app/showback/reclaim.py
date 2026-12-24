"""Dọn rác hệ thống: what each capacity finding / old snapshot costs per month at showback prices, plus empty datastores.

  decommission  VM tắt lâu (vm_off)         — the whole VM cost (disk + backup keep being paid while it is off)
  idle          VM bật nhưng rảnh (vm_idle)  — the whole VM cost
  rightsize     thừa vCPU (vm_overprovision) — vCPU above capacity.right_vcpu (30 days of measured CPU) × giá vCPU
  rightsize_ram thừa RAM (Zabbix, trong HĐH)  — RAM above rightsize_ram(), × giá RAM (D-GD6: one trusted host, ≥ 28 days)
  snapshot      snapshot cũ hơn 7 ngày        — size GB × giá disk
  empty_datastore datastore không còn VM      — no money (a LUN is only saved when given back to the array): GB only, a candidate
  orphan_vmdk / orphan_snapshot / unregistered_vm — files found by the datastore scan (dsfiles, R2): GB only, a candidate
  idle_license  vSphere key with nothing assigned (vclicense, R3): no money, a candidate

Numbers: capacity.build_compliance_findings (the same codes as Capacity → Phát hiện) and showback.report (the same cost as
Chi phí theo hệ thống). Money in whole VND per month."""
import datetime as dt
import math
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from .. import capacity
from ..dsfiles import service as dsfiles
from ..dsfiles.models import KINDS as FILE_KINDS
from ..shared.identity import SCANNABLE_DS_TYPES, datastore_backing_key
from ..shared.text import vn_num

SNAPSHOT_DAYS = 7
OBJECTS = {**dict.fromkeys(FILE_KINDS, "file"), "empty_datastore": "datastore", "idle_license": "license"}
KIND_LABELS = {"decommission": "Thu hồi VM tắt lâu", "idle": "Thu hồi VM không dùng", "rightsize": "Giảm vCPU thừa",
               "rightsize_ram": "Giảm RAM thừa", "snapshot": "Xoá snapshot cũ", "empty_datastore": "Datastore không còn VM",
               "orphan_vmdk": "VMDK mồ côi", "orphan_snapshot": "Delta snapshot sót", "unregistered_vm": "Thư mục VM chưa đăng ký",
               "idle_license": "License vSphere chưa dùng"}


RAM_TARGET_PCT = 80      # peak after the cut stays under this
RAM_FLOOR_GB = 4
RAM_MIN_CUT_GB = 2
RAM_MIN_DAYS = 28
RAM_TOTAL_TOLERANCE = 0.10   # Zabbix vm.memory.size[total] vs vCenter ramGB: a larger gap = wrong match / ballooning


def rightsize_ram(ram_gb: float, peak_pct: float) -> int:
    """GB that keeps the 30-day peak under RAM_TARGET_PCT: max(floor, ceil(RAM × peak / target), half of today), never above today."""
    ram = int(math.ceil(ram_gb))
    return min(ram, max(RAM_FLOOR_GB, math.ceil(ram_gb * peak_pct / RAM_TARGET_PCT), math.ceil(ram_gb / 2)))


def trusted_mem(v: Dict[str, Any], mem: Optional[Dict[str, Any]]) -> bool:
    """The Zabbix memory figures describe this VM (D-GD6): it is on, one trusted host, ≥ 28 days of trend, same total RAM."""
    ram = float(v.get("ramGB") or 0)
    if not v.get("isPoweredOn") or not mem or ram <= 0 or mem.get("peakPct") is None or (mem.get("trendDays") or 0) < RAM_MIN_DAYS:
        return False
    return bool(mem.get("totalGB")) and abs(mem["totalGB"] - ram) <= ram * RAM_TOTAL_TOLERANCE


def ram_candidate(v: Dict[str, Any], mem: Optional[Dict[str, Any]]) -> Optional[int]:
    """RAM after the cut, or None when D-GD6 says no (VM off, no trusted single host, short trend, total mismatch, small cut)."""
    if not trusted_mem(v, mem):
        return None
    ram = float(v["ramGB"])
    after = rightsize_ram(ram, float(mem["peakPct"]))
    return after if ram - after >= RAM_MIN_CUT_GB else None


def pick(findings: List[Dict[str, Any]]) -> List[Any]:
    """(kind, finding, vcpuAfter) one per VM: a VM reclaimed whole (off / idle) is not also listed for vCPU."""
    out, seen = [], set()
    for want in (("vm_off", "vm_idle"), ("vm_overprovision",)):
        for f in findings:
            key = (f.get("vcenterKey") or "", f.get("entity"))
            if f["type"] not in want or key in seen:
                continue
            kind = {"vm_off": "decommission", "vm_idle": "idle", "vm_overprovision": "rightsize"}[f["type"]]
            seen.add(key)
            out.append((kind, f, f.get("vcpuAfter")))
    return out


def rightsizing(findings: List[Dict[str, Any]], vms: Dict[Any, Dict[str, Any]], mem: Dict[Any, Any]) -> Any:
    """(pick(findings), {VM key: RAM after the cut}); a VM reclaimed whole is not also listed for RAM. Keys = (vCenter, VM name).
    The one source of every cut proposal: Dọn rác hệ thống and Hiệu suất VM."""
    picked = pick(findings)
    whole = {(f.get("vcenterKey") or "", f.get("entity")) for kind, f, _ in picked if kind != "rightsize"}
    ram = {k: ram_candidate(vms[k], m) for k, m in mem.items() if k in vms and k not in whole}
    return picked, {k: after for k, after in ram.items() if after is not None}


def empty_datastores(states: List[Any]) -> List[Dict[str, Any]]:
    """One row per storage backing whose every copy (one per vCenter that mounts it) has no VM: VMware VMFS / NFS, shared
    (≥ 2 hosts: a host-local boot / scratch datastore is skipped), accessible, not in maintenance. A candidate only: a
    replica target, content library or ISO store has no registered VM either."""
    groups: Dict[Any, List[Any]] = {}
    for d in states:
        groups.setdefault(datastore_backing_key(d) or ("ds", d.vcenter_key, d.ds_key), []).append(d)
    out = []
    for g in groups.values():
        if not all((d.ds_type or "").lower() in SCANNABLE_DS_TYPES and not d.vm_count and d.accessible
                   and (d.maintenance or "normal") == "normal" and (d.host_count or 0) >= 2 for d in g):
            continue
        d = min(g, key=lambda x: (x.vcenter_key, x.name))
        used = max(0.0, (d.capacity_gb or 0) - (d.free_gb or 0))
        n_vc = len({x.vcenter_key for x in g})
        where = f" (thấy ở {n_vc} vCenter)" if n_vc > 1 else ""
        out.append({"kind": "empty_datastore", "kindLabel": KIND_LABELS["empty_datastore"], "object": OBJECTS["empty_datastore"], "code": None,
                    "vm": d.name, "ip": None, "vcenterKey": d.vcenter_key, "dsKey": d.ds_key, "system": None,
                    "reason": f"{d.ds_type}, 0 VM, {d.host_count} host mount{where}; đã dùng {vn_num(used, 1)} / {vn_num(d.capacity_gb or 0, 1)} GB "
                              "— ứng viên: có thể là đích replica, content library, ISO; kiểm trước khi gỡ",
                    "vcpu": None, "vcpuAfter": None, "saving": 0})
    return out


def file_rows(found: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Reclaim rows for dsfiles.service.rows(): no money, no VM, so no IP and no system."""
    from ..timeutil import parse_iso_to_vn_str as day
    return [{"kind": f["kind"], "kindLabel": KIND_LABELS[f["kind"]], "object": OBJECTS[f["kind"]], "code": None, "vm": f["path"], "ip": None,
             "vcenterKey": f["vcenterKey"], "dsKey": f["dsKey"], "system": None, "sizeGb": f["sizeGb"],
             "reason": f"{vn_num(f['sizeGb'], 1)} GB tối đa, {vn_num(f['files'], 0)} file, sửa lần cuối {day(f['modifiedAt'], '%d/%m/%Y')}, "
                       f"thấy {f['seenCount']} lượt quét (gần nhất {day(f['lastSeen'], '%d/%m/%Y')}) — ứng viên, kiểm trước khi xoá",
             "vcpu": None, "vcpuAfter": None, "saving": 0} for f in found if f["kind"] in FILE_KINDS]


def license_rows(idle: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Reclaim rows for vclicense.service.idle(): a key has no VM, no IP, no system and no price here."""
    from ..timeutil import parse_iso_to_vn_str as day
    out = []
    for k in idle:
        qty = " ".join(filter(None, (vn_num(k["total"], 0) if k["total"] > 0 else "không giới hạn", k["costUnit"])))
        until = f"hết hạn {day(k['expiresAt'], '%d/%m/%Y')}" if k.get("expiresAt") else "vĩnh viễn"
        out.append({"kind": "idle_license", "kindLabel": KIND_LABELS["idle_license"], "object": OBJECTS["idle_license"], "code": None,
                    "vm": f"{k['name']} …{k.get('keyTail') or '—'}", "ip": None, "vcenterKey": ", ".join(k["vcenters"]), "system": None,
                    "reason": f"{qty}, {until}. Ứng viên — kiểm trước khi gỡ", "vcpu": None, "vcpuAfter": None, "saving": 0})
    return out


def cpu_history(vms: List[Dict[str, Any]], scope) -> Dict[str, int]:
    """Running VMs of ≥ 4 vCPU not judged yet: still collecting days, or never measured (no counters from their source)."""
    big = [v for v in vms if v.get("isPoweredOn") and (v.get("vcpu") or 0) >= capacity.RIGHT_CPU_MIN_VCPU and ((v.get("vcenterKey") or ""), v.get("vm")) in scope]
    return {"minDays": capacity.RIGHT_CPU_MIN_DAYS, "missing": sum(1 for v in big if v.get("cpuDays") is None),
            "collecting": sum(map(capacity.cpu_collecting, big))}


def report(db: Session, osc=None, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    from .. import data_access, features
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
    from ..monitoring.service import vm_metrics
    mem = {k: m["memory"] for k, m in vm_metrics(db).items()}
    picked, ram_after = rightsizing(findings, raw, mem)
    rows: List[Dict[str, Any]] = []
    for kind, f, after in picked:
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
                     "vcpu": v.get("vcpu"), "vcpuAfter": after, "saving": saving,
                     **({"savingDisk": v["cost"]["disk"], "savingBackup": v["cost"]["backup"]} if kind != "rightsize" else {})})
    for key, after in ram_after.items():
        v = cost.get(key)
        if v is None:
            continue
        ram = float(raw[key]["ramGB"])
        saving = int(round((ram - after) * float(prices.get("ram_gb") or 0)))
        if saving <= 0:
            continue
        rows.append({"kind": "rightsize_ram", "kindLabel": KIND_LABELS["rightsize_ram"], "code": None, "vm": v["vm"], "ip": v.get("ip"),
                     "vcenterKey": v.get("vcenterKey"), "system": v.get("system"),
                     "reason": f"RAM {vn_num(ram, 0)} GB, đỉnh 30 ngày {vn_num(mem[key]['peakPct'], 1)} % (Zabbix, không tính cache) "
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
    by_sys: Dict[Any, Dict[str, Any]] = {}
    for r in rows:
        s = r["system"] or {}
        g = by_sys.setdefault(s.get("id"), {"system": f"{s['code']} — {s['name']}" if s else "Chưa gán hệ thống",
                                            "owner": s.get("ownerEmail"), "systemId": s.get("id"), "count": 0, "saving": 0})
        g["count"] += 1
        g["saving"] += r["saving"]
    scan = None
    license_on = features.is_on(features.get_features(db), "license")
    if osc is None or not osc.active:                        # a datastore / file has no owner: hidden under the owner filter, not in bySystem
        from ..models import DatastoreState
        cfgs = get_settings().vmware_vcenters()              # Proxmox "nfs" storages carry no VM count
        keys = [c.key for c in cfgs]
        rows += empty_datastores(db.query(DatastoreState).filter(DatastoreState.vcenter_key.in_(keys)).all())
        rows += file_rows(dsfiles.rows(db, [c.key for c in cfgs if c.ds_scan], now))
        scan = dsfiles.status(db, cfgs, now)
        if license_on:
            from ..vclicense import service as vclicense
            rows += license_rows(vclicense.idle(db, now))
    rows.sort(key=lambda r: (-r["saving"], -(r.get("sizeGb") or 0), r["vm"]))   # unpriced files: largest first
    if not license_on:      # module off: no idle_license tile / filter that would read "0"
        kinds = {k: v for k, v in KIND_LABELS.items() if k != "idle_license"}
    else:
        kinds = KIND_LABELS
    by_kind = {k: {"label": lbl, "count": sum(1 for r in rows if r["kind"] == k), "saving": sum(r["saving"] for r in rows if r["kind"] == k)}
               for k, lbl in kinds.items()}
    for k, g in by_kind.items():
        g["object"] = OBJECTS.get(k)
        if g["object"] == "file":
            g["sizeGb"] = sum(r["sizeGb"] for r in rows if r["kind"] == k)
    priced = any(float(prices.get(k) or 0) for k in ("vcpu", "ram_gb")) or disk_price > 0
    return {"year": sb["year"], "items": rows, "byKind": by_kind, "pricesMissing": not priced,
            "bySystem": sorted(by_sys.values(), key=lambda g: -g["saving"]), "scan": scan, "cpuHistory": cpu_history(vms, cost),
            "total": {"count": len(rows), "saving": sum(r["saving"] for r in rows)}}
