"""Vì sao VM chậm (pure, tested): the measured figures and configuration of one VM → its causes, the surest first.

  causes(c) → [{key, label, strength: strong | possible, evidence, action, link?, vcpuAfter?, ramAfter?, limited?, step?}]
c = {row: contention row of the VM, level included · vm: inventory row · facts, hostFacts: vcenter/config_facts.py · host: contention row of
its host · lun: [device ms, kernel ms] of its main datastore seen from that host · snapshot: {days, count, sizeGB} · mem: Zabbix memory
or None when it cannot be trusted for this VM · hotDays, readyP95 (contention/usage.py, metrics) · cut: vCPU after the proposal of Dọn rác hệ thống · cuts:
[{vm, vcpu, vcpuAfter}] of the others on the same host · changes: [{at, label, user}]}; any part may be missing.
A figure that is None was not measured: it never proves a cause nor rules one out — unmeasured(c) names it."""
import math
from typing import Any, Dict, List, Optional

from ..capacity import RIGHT_CPU_MIN_DAYS, RIGHT_CPU_MIN_VCPU, RIGHT_CPU_TARGET
from ..shared.text import vn_num
from ..showback.reclaim import RAM_TARGET_PCT, SNAPSHOT_DAYS
from . import rules as R

LABELS = {"cpu_limit": "CPU limit giữ lại", "too_many_vcpu": "Quá nhiều vCPU", "host_cpu": "Chờ CPU của host", "few_vcpu": "Thiếu vCPU",
          "ram": "Thiếu RAM", "pool_cpu": "CPU limit của resource pool", "pool_ram": "Memory limit của resource pool", "storage": "Storage chậm", "iops_limit": "IOPS limit trên đĩa", "snapshot": "Snapshot", "net_drop": "Mạng rớt gói",
          "numa": "Vượt một NUMA node", "change": "Vừa có thay đổi"}
HOST_CPU_HIGH = 80.0
HOT_DAYS = 5
GUEST_RAM_HIGH = 90.0
VNUMA_MIN_VCPU = 8          # above it ESXi builds a virtual NUMA topology, unless CPU hot-add is on (hardware version < 20)
LIMIT_NEAR = 0.9            # IOPS this close to the limit of a disk, CPU / RAM this close to the limit of a pool: the limit is what holds the VM
IO_UNIT = 32                # MB/s × 32 = commands of 32 KB: ESXi counts a larger command as several against the limit (Broadcom KB 385258)
RECLAIM = "owners/reclaim"


def more_vcpu(vcpu: int, busy: Optional[float]) -> Optional[int]:
    """vCPU that bring the usual busiest half-hour back under RIGHT_CPU_TARGET: an even count, at most double; None = enough today."""
    n = math.ceil(vcpu * (busy or 0) / RIGHT_CPU_TARGET)
    n = min(n + n % 2, vcpu * 2)
    return n if n > vcpu else None


def more_ram(ram_gb: float, peak_pct: float) -> int:
    return math.ceil(ram_gb * peak_pct / RAM_TARGET_PCT)


def unmeasured(c: Dict[str, Any]) -> List[str]:
    row, host = c.get("row") or {}, c.get("host") or {}
    parts = [("CPU ready", row.get("readyPct")), ("co-stop", row.get("costopPct")), ("mức bị CPU limit giữ lại", row.get("limitedPct")),
             ("balloon", row.get("balloonMB")), ("swap", row.get("swappedMB")), ("độ trễ disk", row.get("latencyMs")),
             ("gói mạng rớt", row.get("dropPct")), ("CPU của host", host.get("cpuPct"))]
    return [label for label, v in parts if v is None]


POOL_LIMITS = {"cpu": ("cpuLimitMhz", "cpuUsedMhz", "MHz"), "ram": ("memLimitMB", "memUsedMB", "MB")}


def pool_share(p: Dict[str, Any], limit: str, used: str) -> float:
    return (p.get(used) or 0) / max(p[limit], 1)


def _pools(facts: Dict[str, Any], kind: str) -> Any:
    """([(share of its limit in use, name, text)] of the pools above the VM with a limit of this kind, the fullest first), None = not read."""
    if facts.get("pools") is None:
        return None
    limit, used, unit = POOL_LIMITS[kind]
    rows = [(pool_share(p, limit, used), p["name"], f"{p['name']} " + (f"đang dùng {vn_num(p[used], 0)} / {vn_num(p[limit], 0)} {unit}" if p.get(used) is not None
             else f"limit {vn_num(p[limit], 0)} {unit}, chưa đọc được mức dùng")) for p in facts["pools"] if limit in p]
    return sorted(rows, reverse=True)


def _pool_hint(pools: Any) -> str:
    """What to look at when a limit holds the VM, it has none itself and no pool above it is full."""
    if pools is None:
        return "VM không đặt limit: kiểm tra CPU limit của resource pool hoặc vApp chứa VM."
    if not pools:
        return "VM và resource pool chứa nó đều không đặt CPU limit: limit có thể vừa được gỡ, xem lại ở lần đọc sau."
    return f"Kiểm tra CPU limit của resource pool {'; '.join(t for _, _, t in pools)}. vSphere chia limit cho từng host nên pool chưa đầy vẫn có thể giữ VM."


def _cpu(c: Dict[str, Any], out) -> None:
    row, vm, facts, host = c.get("row") or {}, c.get("vm") or {}, c.get("facts") or {}, c.get("host") or {}
    ready, costop, held = row.get("readyPct") or 0.0, row.get("costopPct") or 0.0, row.get("limitedPct")
    limit, vcpu, cpu_days = facts.get("cpuLimitMhz"), int(vm.get("vcpu") or row.get("vcpu") or 0), vm.get("cpuDays")
    pools = _pools(facts, "cpu")
    full = bool(pools) and pools[0][0] >= LIMIT_NEAR
    if (held or 0) >= R.LIMITED[0] and full:
        out("pool_cpu", held >= R.LIMITED[1] and limit is None, f"Bị limit giữ lại {vn_num(held, 1)} % thời gian; resource pool {pools[0][2]}",
            f"Nâng CPU limit của resource pool {pools[0][1]} hoặc chuyển bớt VM khỏi pool.", limited=True)
    if (held or 0) >= R.LIMITED[0] and (limit is not None or not full):
        out("cpu_limit", held >= R.LIMITED[1], f"Bị limit giữ lại {vn_num(held, 1)} % thời gian"
            + (f", limit của VM {vn_num(limit, 0)} MHz" if limit is not None else ""),
            "Gỡ hoặc nâng CPU limit của VM." if limit is not None else _pool_hint(pools))
    elif held is None and limit is not None:
        out("cpu_limit", False, f"VM đặt CPU limit {vn_num(limit, 0)} MHz, vCenter không trả số đo mức bị giữ lại",
            "Gỡ CPU limit nếu không có lý do giữ.")
    cut = c.get("cut")
    hold = vm.get("cpuHold")
    split = costop >= R.COSTOP[0] and vcpu >= RIGHT_CPU_MIN_VCPU and (cut or hold or cpu_days is None or cpu_days < RIGHT_CPU_MIN_DAYS)
    if split:
        out("too_many_vcpu", bool(cut), f"Co-stop {vn_num(costop, 1)} % với {vcpu} vCPU"
            + (f"; lúc bận nhất dùng {vn_num(vm['cpuBusyPct'], 0)} %" if cut else f"; số đo CPU chưa dùng được: {hold}" if hold else f"; mới đo CPU {cpu_days or 0} / {RIGHT_CPU_MIN_DAYS} ngày"),
            f"Giảm {vcpu} → {cut} vCPU, cần tắt VM." if cut else "Xử lý nguyên nhân đó trước, đo lại rồi mới giảm vCPU." if hold else
            "Chờ đủ ngày đo CPU rồi mới quyết định giảm vCPU.",
            link=RECLAIM if cut else None)
    real = max(0.0, ready - (held or 0.0))
    if real >= R.READY[0] or (costop >= R.COSTOP[0] and not split):
        cpu = host.get("cpuPct")
        waits = " và ".join(filter(None, (f"CPU ready {vn_num(real, 1)} %" + (" (đã trừ phần do limit)" if held else " (chưa tách được phần do limit)" if held is None else "") if real >= R.READY[0] else "",
                                          f"co-stop {vn_num(costop, 1)} %" if costop >= R.COSTOP[0] and not split else "")))
        cuts = ", ".join(f"{x['vm']}{' (' + x['ip'] + ')' if x.get('ip') else ''} {x['vcpu']} → {x['vcpuAfter']}" for x in c.get("cuts") or [])
        out("host_cpu", cpu is not None and cpu >= HOST_CPU_HIGH and held is not None,
            f"{waits}; CPU host " + (f"{vn_num(cpu, 0)} %" if cpu is not None else "không đo được"),
            ("Kiểm tra CPU của host, shares / limit của resource pool và vCPU thừa trên host" if cpu is None else
             "Chuyển VM sang host rảnh hơn hoặc giảm vCPU thừa trên host" if cpu >= HOST_CPU_HIGH else
             "CPU host chưa cao: kiểm tra shares / limit của resource pool và vCPU thừa trên host") + (f": {cuts}." if cuts else "."))
    p95 = c.get("readyP95")
    if ((c.get("hotDays") or 0) >= HOT_DAYS and (cpu_days or 0) >= RIGHT_CPU_MIN_DAYS and p95 is not None and p95 < R.READY[0]
            and held is not None and held < R.LIMITED[0]):
        after = more_vcpu(vcpu, vm.get("cpuBusyPct"))
        if after:
            node = (c.get("hostFacts") or {}).get("numaCores")
            out("few_vcpu", False, f"{c['hotDays']} ngày trong 30 ngày có từ hai khung 30 phút CPU từ 80 % trở lên, lúc bận nhất {vn_num(vm['cpuBusyPct'], 0)} %",
                f"Tăng {vcpu} → {after} vCPU sau khi owner xác nhận ứng dụng cần thêm"
                + (f"; lưu ý một NUMA node của host có {node} core." if node and after > node else "."), vcpuAfter=after)


def _memory(c: Dict[str, Any], out) -> None:
    row, vm, mem = c.get("row") or {}, c.get("vm") or {}, c.get("mem") or {}
    limit, ram, peak = (c.get("facts") or {}).get("memLimitMB"), float(vm.get("ramGB") or 0), mem.get("peakPct")
    limited = limit is not None and limit < ram * 1024
    squeezed = [f"{name} {vn_num(row[key], 0)} MB ({row[polls]} lần đồng bộ liên tiếp)" for name, key, polls in
                (("balloon", "balloonMB", "balloonPolls"), ("swap", "swappedMB", "swapPolls")) if (row.get(key) or 0) > 0 and (row.get(polls) or 0) >= R.SUSTAINED]
    pools = _pools(c.get("facts") or {}, "ram")
    if squeezed and pools and pools[0][0] >= LIMIT_NEAR:
        plenty = (c.get("host") or {}).get("balloonMB") == 0           # the host itself is not short of RAM
        out("pool_ram", plenty, f"{'; '.join(squeezed)}; resource pool {pools[0][2]}",
            f"Nâng memory limit của resource pool {pools[0][1]} hoặc chuyển bớt VM khỏi pool.", limited=True)
        squeezed = []
    evidence, actions, after = list(squeezed), [], None
    if limited:
        evidence.append(f"memory limit {vn_num(limit / 1024, 1)} GB, thấp hơn RAM cấp {vn_num(ram, 0)} GB")
        actions.append("gỡ memory limit")
    elif squeezed:
        actions.append("chuyển VM sang host còn RAM hoặc giảm RAM thừa trên host")
    if ram and peak is not None and peak >= GUEST_RAM_HIGH:
        after = more_ram(ram, peak)
        evidence.append(f"RAM trong HĐH đỉnh 30 ngày {vn_num(peak, 0)} %")
        actions.append(f"tăng RAM {vn_num(ram, 0)} → {after} GB sau khi owner xác nhận (cache của database cũng tính vào số này)")
    if evidence:
        text = "; ".join(actions)
        out("ram", bool(squeezed), "; ".join(evidence), text[0].upper() + text[1:] + ".", ramAfter=after, limited=limited or None)


CHECK_PATHS = "Kiểm tra HBA, cáp, cổng switch và cổng mảng của host này"


def storage_actions(hop: Optional[Dict[str, Any]]) -> str:
    """What to check first for one datastore of a VM with a slow disk (a hop of storage/chain.py; None = no figure per LUN)."""
    device = hop and hop["waitMs"]
    cable = CHECK_PATHS if ((hop or {}).get("paths") or {}).get("dead") else None
    if device is None:
        return "Kiểm tra tải của mảng, đường SAN / NFS và hàng đợi của host." + (f" {cable}." if cable else "")
    acts = [cable] if cable else []
    if (hop["queueMs"] or 0) >= R.QUEUE_MS:
        acts.append("Lệnh chờ trong host: kiểm tra queue depth, số VM trên LUN và số đường đi")
    if device >= R.LATENCY[0]:
        acts.append({"array": "Chậm tại mảng: kiểm tra tải của volume và của mảng",
                     "qos": "Mảng đang giới hạn QoS của volume: xem lại hạn mức QoS",
                     "path": "Chậm giữa host và mảng: kiểm tra cổng và đường kết nối, mảng xử lý không chậm",
                     **({"unclear": "Chưa tách được mảng hay đường kết nối: đọc lại số đo của mảng khi VM đang chậm, xem cả cổng và đường nối"} if hop["arrayMs"] is not None else {}),
                     }.get(hop["at"], "Mảng hoặc đường SAN trả lời chậm: kiểm tra tải của mảng, cổng và switch SAN" if hop["deviceMs"] is not None
                           else "Storage trả lời chậm: kiểm tra tải của storage và đường mạng từ host tới đó"))
    if hop.get("pusher"):
        acts.append(hop["pusher"])
    return ". ".join(acts or [("Các LUN đo được của VM không chậm khi tính trung bình cả host" if hop["deviceMs"] is not None else "Các datastore đo được của VM không chậm")
                              + ": chưa tách được đoạn chậm, xem lại ở lần đo sau"]) + "."


def slowest(hops: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    return next((h for h in hops if h["waitMs"] is not None), None)          # storage/chain.py sorts the slowest first


def _storage(c: Dict[str, Any], out) -> None:
    ms, hops = (c.get("row") or {}).get("latencyMs"), c.get("hops") or []
    if ms is None or ms < R.LATENCY[0]:
        return
    hop = slowest(hops)
    evidence = f"Độ trễ disk {vn_num(ms, 1)} ms"
    if hop is None:
        evidence += "; không có số đo theo LUN nên chưa tách được host hay mảng"
    else:
        wait = vn_num(hop["waitMs"], 1)
        evidence += (f"; trên {hop['datastore']} VM chờ {wait} ms" if hop["deviceMs"] is None
                     else f"; LUN của {hop['datastore']}: thiết bị {wait} ms, hàng đợi host {vn_num(hop['queueMs'], 1)} ms")
        if hop["arrayMs"] is not None and hop["waitMs"] >= R.LATENCY[0]:
            evidence += f"; mảng {hop['arrayName']} đo {vn_num(hop['arrayMs'], 1)} ms"
    out("storage", True, evidence, storage_actions(hop))


def _iops_limit(c: Dict[str, Any], out) -> None:
    """IOPS limits of the disks against what the VM does on their datastore (there is no figure per disk).
    shortcut: never "strong" — whether disk.maxTotalLatency holds the time a limit keeps a command waiting is not verified; raise it once seen on a real vCenter."""
    slow = ((c.get("row") or {}).get("latencyMs") or 0) >= R.LATENCY[0]
    hops = {h.get("dsKey"): h for h in c.get("hops") or []}
    on: Dict[Optional[str], List[Dict[str, Any]]] = {}
    for d in (c.get("facts") or {}).get("disks") or []:
        on.setdefault(d.get("ds"), []).append(d)
    parts, held = [], False
    for ds, disks in on.items():
        limited = [d for d in disks if d.get("iopsLimit")]
        hop = hops.get(ds) or {}
        if not limited:
            continue
        least, iops = min(d["iopsLimit"] for d in limited), hop.get("iops")
        near = iops is not None and iops >= LIMIT_NEAR * least
        large = not near and (hop.get("mbps") or 0) * IO_UNIT >= LIMIT_NEAR * least
        if not (near or large) and (iops is not None or not slow):        # measured and far from the limit: not the reason, however slow the VM is
            continue
        held = held or near or large
        text = ", ".join(f"{d['name']} limit {vn_num(d['iopsLimit'], 0)} IOPS" for d in limited)
        text += f"; VM đang chạy {vn_num(iops, 0)} IOPS trên {hop['datastore']}" if iops is not None else "; chưa đo được IOPS của VM trên datastore này"
        if large:
            text += f", {vn_num(hop['mbps'], 0)} MB/s (lệnh lớn hơn 32 KB bị tính thành nhiều lần)"
        if len(disks) > 1 and (near or large):
            text += f", tính chung {len(disks)} đĩa nên chưa biết đĩa nào chạm limit"
        parts.append(text)
    if parts:
        out("iops_limit", False, "; ".join(parts), "Gỡ hoặc nâng IOPS limit của đĩa nếu không có lý do giữ" + (", trước khi tìm lỗi ở storage." if slow and held else "."), limited=held or None)


def causes(c: Dict[str, Any]) -> List[Dict[str, Any]]:
    found: List[Dict[str, Any]] = []

    def out(key: str, strong: bool, evidence: str, action: str, **extra: Any) -> None:
        found.append({"key": key, "label": LABELS[key], "strength": "strong" if strong else "possible", "evidence": evidence, "action": action,
                      **{k: v for k, v in extra.items() if v is not None}})
    row, vm, facts = c.get("row") or {}, c.get("vm") or {}, c.get("facts") or {}
    slow, vcpu = row.get("level", "ok") != "ok", int(vm.get("vcpu") or 0)
    _cpu(c, out)
    _memory(c, out)
    _storage(c, out)
    _iops_limit(c, out)
    if (row.get("dropPolls") or 0) >= R.SUSTAINED and (row.get("dropPct") or 0) >= R.DROP:
        out("net_drop", True, f"{vn_num(row['dropPct'], 2)} % gói mạng bị rớt ({row['dropPolls']} lần đồng bộ liên tiếp)",
            "Kiểm tra driver vmxnet3, ring buffer trong HĐH và uplink của host.")
    node = (c.get("hostFacts") or {}).get("numaCores")
    if node and vcpu > node:
        blind = bool(facts.get("cpuHotAdd")) and (facts.get("hwVersion") or 99) < 20 and vcpu > VNUMA_MIN_VCPU
        if blind or slow:
            step = ("Tắt CPU hot-add" if blind else "Xem lại số vCPU") + f" hoặc đưa VM về tối đa {node} vCPU"
            out("numa", blind, f"{vcpu} vCPU, một NUMA node của host có {node} core" + ("; CPU hot-add đang bật nên HĐH không thấy NUMA" if blind else ""),
                step + ", cần tắt VM.", step=step)
    if slow:
        snap = c.get("snapshot") or {}
        old = (snap.get("days") or 0) > SNAPSHOT_DAYS
        if old or facts.get("needsConsolidation"):
            out("snapshot", False, "; ".join(filter(None, (f"{snap['count']} snapshot, cũ nhất {snap['days']} ngày, {vn_num(snap.get('sizeGB') or 0, 1)} GB" if old else "",
                                                           "vCenter báo disk cần gộp" if facts.get("needsConsolidation") else ""))),
                "Xoá snapshot không còn cần" + (" và gộp disk (Consolidate) ngoài giờ." if facts.get("needsConsolidation") else "."),
                link=RECLAIM if old else None)
        if c.get("changes"):
            out("change", False, "; ".join(f"{x['at']} {x['label']}" + (f" ({x['user']})" if x.get("user") else "") for x in c["changes"]),
                "Đối chiếu thay đổi này với lúc VM bắt đầu chậm.")
    found.sort(key=lambda x: x["strength"] != "strong")
    return found


def is_short(found: List[Dict[str, Any]]) -> bool:
    """Thiếu tài nguyên: more vCPU / RAM is proposed, or a limit keeps the VM below what it was given."""
    return any(x["key"] == "cpu_limit" or x.get("vcpuAfter") or x.get("ramAfter") or x.get("limited") for x in found)
