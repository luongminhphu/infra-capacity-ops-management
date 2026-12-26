"""Pre-change check, pure part (no DB, no clock): who is affected, what capacity is left, and how the reasons add up to a verdict.

Rows are plain dicts already loaded by the caller: hosts / vms like data_access.get_latest_combined but of the target's vCenter only,
`health` = {(vcenterKey, host): {"maintenance": bool, "connection": str}}, `datastores` = {(vcenterKey, name): {"hostCount", "vmCount"}}.
A reason is {level: ok|info|warn|bad|crit|unknown, text, kind}. Capacity reuses capacity.build_capacity_model / get_status_for_pct
with the thresholds of the Capacity page (80 / 100 %), so the numbers match it."""
from typing import Any, Dict, List, Optional, Set, Tuple

from ..capacity import Policy, _finite, build_capacity_model, get_status_for_pct
from ..shared.identity import vm_ident
from ..shared.levels import LEVEL_RANK, LEVEL_TEXT
from ..shared.text import vn_1, vn_num

TYPES = ("host", "cluster", "datastore")
WARN_PCT, HIGH_PCT = 80, 100
# crit events of these sources on the target / its hosts / datastores stop the change (the rest only asks for a second look)
BLOCKING = ("health", "alarm", "hardware", "storage", "datastore", "flex", "backup")
BACKUP_LABEL = {"ok": "Trong RPO", "late": "Quá RPO", "none": "Chưa có bản", "ambiguous": "Không xác định"}
TYPE_TEXT = {"host": "Host", "cluster": "Cluster", "datastore": "Datastore"}
# worst first: the page headline is the first reason, the PDF / Excel list them in the same order
REASON_ORDER = {"crit": 0, "bad": 1, "warn": 2, "unknown": 3, "info": 4, "ok": 5}
VERDICTS = {"stop": "Không nên làm", "review": "Cần xem lại", "ready": "Sẵn sàng"}


def reason(level: str, text: str, kind: str) -> Dict[str, str]:
    return {"level": level, "text": text, "kind": kind}


def _about(it: Dict[str, Any]) -> Dict[str, Any]:
    """What the page links and quotes for a reason that stands for one open incident / event: its own level (which may differ from
    the reason's level = the effect on the decision), title and incident id."""
    out = {"own": it["level"], "title": it["title"]}
    iid = it.get("incidentId") or it.get("id")      # events carry incidentId, incidents their id
    if iid:
        out["incidentId"] = iid
    return out


def target_hosts(target: Dict[str, Any], hosts) -> List[Dict[str, Any]]:
    name, ty = target["name"], target["type"]
    if ty == "host":
        names = set(target.get("names") or [name])    # `names` = several hosts out together (rollout waves)
        return [h for h in hosts if h["host"] in names]
    if ty == "cluster":
        return [h for h in hosts if h.get("cluster") == name]
    return []


def affected_vms(target: Dict[str, Any], hosts, vms, on: Optional[Set[str]] = None) -> List[Dict[str, Any]]:
    """VMs touched by the change. Datastore: the VMs whose main datastore it is + those with data on it (`on` = their instance
    UUIDs, else names; None = the source does not say)."""
    if target["type"] == "datastore":
        return [v for v in vms if v.get("datastore") == target["name"] or vm_ident(v.get("instanceUuid"), v["vm"]) in (on or ())]
    names = {h["host"] for h in target_hosts(target, hosts)}
    return [v for v in vms if v.get("host") in names]


def _usable(h: Dict[str, Any], health) -> bool:
    s = health.get((h["vcenterKey"], h["host"])) or {}
    return s.get("connection", "connected") == "connected" and not s.get("maintenance")


def _pct(x) -> Optional[float]:
    return round(x, 1) if _finite(x) else None


def capacity(target: Dict[str, Any], hosts, vms, health, policy: Policy, moving: List[Dict[str, Any]]) -> Tuple[List[Dict[str, str]], Optional[Dict[str, Any]]]:
    """(reasons, details) of host / cluster targets: what the cluster still has while the target is out. Remaining hosts = hosts of
    the cluster − the target − hosts not connected − hosts in maintenance; a cluster target (patching host after host) also drops
    the biggest remaining host. Load = every powered-on VM of the cluster; `moving` = the powered-on VMs of the target. Datastore
    targets: no capacity check."""
    if target["type"] == "datastore":
        return [], None
    tgt = target_hosts(target, hosts)
    cluster = target["name"] if target["type"] == "cluster" else (tgt[0].get("cluster") if tgt else None)
    peers = [h for h in hosts if (h.get("cluster") == cluster if cluster else h in tgt)]
    out_names = {h["host"] for h in tgt} if target["type"] == "host" else set()

    left = [h for h in peers if h["host"] not in out_names and _usable(h, health)]
    dropped = None
    if target["type"] == "cluster" and left:
        dropped = max(left, key=lambda h: h.get("ramGB") or 0)
        left = [h for h in left if h is not dropped]
    tgt_names = {h["host"] for h in tgt}
    load = [v for v in vms if v.get("isPoweredOn") and (v.get("cluster") == cluster if cluster else v.get("host") in tgt_names)]
    reasons: List[Dict[str, str]] = []
    ha = any(h.get("clusterHa") for h in peers)
    drs = any(h.get("clusterDrs") for h in peers)
    if cluster and not (ha and drs):
        reasons.append(reason("info", "HA hoặc DRS của cluster đang tắt hoặc không rõ: phải vMotion VM bằng tay trước khi bảo trì.", "ha"))
    if not moving:
        return reasons + [reason("ok", "Không có VM bật cần chuyển đi.", "capacity")], {"remainingHosts": len(left), "remainingNames": [h["host"] for h in left]}
    if not left:
        return reasons + [reason("crit", "Không còn host để chuyển VM.", "capacity")], {"remainingHosts": 0, "remainingNames": []}
    model = build_capacity_model(left, load, policy)
    cpu, ram = get_status_for_pct(model["cpuPct"], WARN_PCT, HIGH_PCT)["cls"], get_status_for_pct(model["ramPct"], WARN_PCT, HIGH_PCT)["cls"]
    level = min((cpu, ram), key=lambda c: LEVEL_RANK.get(c, 9))
    ram_gb = sum(h.get("ramGB") or 0 for h in left)
    info = {"remainingHosts": len(left), "remainingNames": [h["host"] for h in left], "remainingRamGB": ram_gb, "cpuPct": _pct(model["cpuPct"]), "ramPct": _pct(model["ramPct"]),
            "droppedHost": dropped["host"] if dropped else None}
    text = (f"Còn {len(left)} host ({vn_1(ram_gb)} GB RAM)" + (f" sau khi trừ host lớn nhất {dropped['host']}" if dropped else "")
            + f": CPU {vn_num(info['cpuPct'], 1)} %, RAM {vn_num(info['ramPct'], 1)} % của ngưỡng overcommit.")
    reasons.append(reason(level if level in ("ok", "warn", "bad", "crit") else "unknown", text, "capacity"))
    biggest = max(moving, key=lambda v: v.get("ramGB") or 0)
    host_max = max(h.get("ramGB") or 0 for h in left)
    if (biggest.get("ramGB") or 0) > host_max:
        reasons.append(reason("bad", f"VM {biggest['vm']} dùng {vn_1(biggest['ramGB'])} GB RAM, lớn hơn host lớn nhất còn lại ({vn_1(host_max)} GB).", "capacity"))
    return reasons, info


def local_datastore(target: Dict[str, Any], hosts, vms, datastores) -> List[Dict[str, str]]:
    """Powered-on VMs on a datastore seen by one host only, when that host is in the target: they must be shut down."""
    names = {h["host"] for h in target_hosts(target, hosts)}
    vc = target["vcenterKey"]
    n = [v for v in vms if v.get("isPoweredOn") and v.get("host") in names
         and (datastores.get((vc, v.get("datastore"))) or {}).get("hostCount") == 1]
    return [reason("warn", f"{len(n)} VM bật nằm trên datastore chỉ một host thấy: phải tắt VM trong lúc bảo trì.", "local_ds")] if n else []


STUCK = {"pci": ("warn", "gắn thiết bị PCI passthrough: phải tắt VM"), "sriov": ("warn", "dùng card mạng SR-IOV: phải tắt VM"),
         "scsiVirtual": ("warn", "dùng SCSI bus sharing kiểu virtual, không vMotion được: phải tắt VM"),
         "scsiPhysical": ("info", "dùng SCSI bus sharing kiểu physical (cluster nhiều VM): chỉ vMotion được khi đủ điều kiện của VMware, chuyển từng node"),
         "vgpu": ("info", "dùng vGPU: phải chuyển bằng tay, host đích cần cùng loại GPU")}
DRS_MODE = {"disabled": "tắt", "manual": "thủ công", "partiallyAutomated": "bán tự động", "fullyAutomated": "tự động"}


def stuck_vms(target: Dict[str, Any], hosts, vms, health, facts: Optional[Dict[Tuple[str, str, str], Dict[str, Any]]]) -> List[Dict[str, str]]:
    """Powered-on VMs of the target that DRS / vMotion will not simply move away, one reason per cause. facts = baseline.service.placement;
    None = a platform whose placement rules ICO does not read. What was not read is "unknown", never "free to move". For a cluster (patched
    host after host) one host is out at a time, so a rule needs one host more than what is left."""
    if target["type"] == "datastore":
        return []
    vc, out_names = target["vcenterKey"], {h["host"] for h in target_hosts(target, hosts)}
    moving = [v for v in vms if v.get("isPoweredOn") and v.get("host") in out_names and not v["vm"].startswith("vCLS-")]    # vSphere stops its own
    if not moving:
        return []
    if facts is None:
        return [reason("info", "ICO không đọc ràng buộc đặt VM (passthrough, luật affinity) trên nền tảng này: kiểm bằng tay.", "stuck")]
    why: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    hit = lambda level, text, v: why.setdefault((level, text), []).append(v)  # noqa: E731
    one = target["type"] == "cluster"
    unread = []
    for v in moving:
        f = facts.get((vc, "vm", v["vm"])) or {}
        if "stuck" not in f:
            unread.append(v)
        for k in f.get("stuck") or []:
            hit(*STUCK[k], v)
        if f.get("drsMode") in ("disabled", "manual", "partiallyAutomated"):
            hit("info", f"có chế độ DRS riêng ({DRS_MODE[f['drsMode']]}): phải chuyển bằng tay", v)
    notes = []
    for cluster in sorted({v.get("cluster") for v in moving if v.get("cluster")}):
        peers = [h for h in hosts if h.get("cluster") == cluster and _usable(h, health)]
        left = {h["host"] for h in peers if one or h["host"] not in out_names}
        here = {v["vm"]: v for v in moving if v.get("cluster") == cluster}
        on = {v["vm"] for v in vms if v.get("isPoweredOn") and v.get("cluster") == cluster}
        f = facts.get((vc, "cluster", cluster)) or {}
        if "rules" not in f:
            if f or any(h.get("clusterDrs") is not None for h in peers):          # a standalone host has no rules
                notes.append(reason("unknown", f"Chưa đọc được luật DRS của cluster {cluster}: chưa kiểm VM nào bị giữ lại.", "stuck"))
            continue
        if f.get("drs") and f.get("drsBehavior") in ("manual", "partiallyAutomated"):
            notes.append(reason("info", f"DRS của cluster {cluster} ở chế độ {DRS_MODE[f['drsBehavior']]}: phải duyệt đề xuất hoặc chuyển VM bằng tay.", "stuck"))
        for r in f["rules"]:
            mine = [here[n] for n in r["vms"] if n in here]
            if not r["on"] or not mine:
                continue
            if r["kind"] == "apart":
                n = len(on & set(r["vms"]))
                if n > len(left) - one:
                    for v in mine:
                        hit("warn", f"thuộc luật tách {r['name']} ({n} VM bật, còn {len(left) - one} host): tạm tắt luật hoặc tắt bớt VM", v)
            elif r["kind"] != "together":
                may = left & set(r["hosts"]) if r["kind"] in ("must", "should") else left - set(r["hosts"])
                if len(may) <= one:
                    for v in mine:
                        if r["kind"] in ("must", "mustNot"):
                            hit("warn", f"bị luật bắt buộc {r['name']} giữ, không còn host nào được phép: sửa luật hoặc tắt VM", v)
                        else:
                            hit("info", f"sẽ tạm chạy trái luật khuyến nghị {r['name']}", v)
    if unread:
        why[("unknown", "chưa đọc được cấu hình (hoặc trùng tên): chưa kiểm được có rời host được không")] = unread
    who = lambda xs: ", ".join(f"{v['vm']} ({v.get('ipAddress') or 'không có IP'})" for v in xs[:5]) + (f" và {len(xs) - 5} VM khác" if len(xs) > 5 else "")  # noqa: E731
    return notes + [reason(level, f"{len(xs)} VM {text}: {who(xs)}.", "stuck") for (level, text), xs in why.items()]


def datastore_unlisted(target: Dict[str, Any], found: int, datastores, unmatched: Optional[int] = None) -> List[Dict[str, str]]:
    """VMs the vCenter counts on the datastore and the list does not have. `unmatched` = VMs known to have data there but missing from
    the inventory (None = the source does not say who has data there, so all of the rest may)."""
    if target["type"] != "datastore":
        return []
    if unmatched:
        return [reason("bad", f"{unmatched} VM có đĩa trên datastore này nhưng không thấy trong kiểm kê: xem trên vCenter trước khi làm.", "datastore_vms")]
    count = (datastores.get((target["vcenterKey"], target["name"])) or {}).get("vmCount")
    if count is None or count <= found:
        return []
    if unmatched == 0:                             # every VM with files here is in the list: the rest only refers to it
        return [reason("info", f"{count - found} VM khác có tham chiếu tới datastore này nhưng không có dữ liệu trên đó (thường là ISO đang gắn).", "datastore_vms")]
    return [reason("bad", f"{count - found} VM khác có đĩa trên datastore này chưa được liệt kê (chỉ thấy datastore chính của VM).", "datastore_vms")]


def backup_reasons(rows: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    """rows: {vm, state: ok|late|none|ambiguous, criticality: 1-4 | None (no system)}. Level 1-2 systems and VMs of no system need a
    backup in RPO (bad); ambiguous or a late / missing backup of level 3-4 → warn."""
    bad = [r for r in rows if r["state"] in ("late", "none") and (r.get("criticality") is None or r["criticality"] <= 2)]
    soft = [r for r in rows if r["state"] in ("late", "none") and r not in bad]
    amb = [r for r in rows if r["state"] == "ambiguous"]
    out = []
    if bad:
        out.append(reason("bad", f"{len(bad)} VM chưa có bản backup trong RPO (mức 1–2 hoặc chưa thuộc hệ thống): {_names(bad)}.", "backup"))
    if soft:
        out.append(reason("warn", f"{len(soft)} VM mức 3–4 quá RPO hoặc chưa có backup: {_names(soft)}.", "backup"))
    if amb:
        out.append(reason("warn", f"{len(amb)} VM dùng chung khoá client backup, không xác định được bản backup: {_names(amb)}.", "backup"))
    return out


def _names(rows, n: int = 5) -> str:
    names = [r["vm"] for r in rows]
    return ", ".join(names[:n]) + (f" và {len(names) - n} VM khác" if len(names) > n else "")


def event_reasons(items: List[Dict[str, Any]], blocking_cis: Set[int], rest_names: Optional[Dict[int, str]] = None,
                  target_cis: Set[int] = frozenset()) -> List[Dict[str, str]]:
    """items: {source, level, title, ciId, rootCiId?}. crit of a BLOCKING source on the blocking set (the target, its hosts / for a
    datastore target the datastore, plus the infrastructure below) → crit (one line each); any crit on a host left to receive the
    VMs or its server (rest_names: ci id → host name) → bad (one line each, does not block); the other bad / crit → one summary
    line, warn → one. The worst event on the target itself (target_cis) that does not block also gets its own line (kind "target",
    listed first at its level); a crit one counts as bad there, so the verdict is the same as before."""
    rest_names = rest_names or {}
    out, bad, warn = [], 0, 0
    own = [it for it in items if it.get("ciId") in target_cis and it["level"] in ("warn", "bad", "crit")
           and not (it["level"] == "crit" and it["source"] in BLOCKING and {it.get("ciId"), it.get("rootCiId")} & blocking_cis)]
    top = min(own, key=lambda it: LEVEL_RANK[it["level"]], default=None)
    if top:
        out.append({**reason("bad" if top["level"] == "crit" else top["level"],
                             f"Đang mở trên chính mục tiêu, mức {LEVEL_TEXT[top['level']]}{' (không chặn thay đổi)' if top['level'] == 'crit' else ''}: {top['title']}.", "target"),
                    **_about(top)})
    for it in items:
        if it is top:
            continue
        ids = {it.get("ciId"), it.get("rootCiId")}
        host = next((rest_names[i] for i in ids if i in rest_names), None)
        if it["level"] == "crit" and it["source"] in BLOCKING and ids & blocking_cis:
            out.append({**reason("crit", f"Sự cố đang mở: {it['title']}.", "incident"), **_about(it)})
        elif it["level"] == "crit" and host and not ids & blocking_cis:
            out.append({**reason("bad", f"Host nhận VM {host} đang có sự cố: {it['title']}.", "incident"), **_about(it)})
        elif it["level"] in ("bad", "crit"):
            bad += 1
        elif it["level"] == "warn":
            warn += 1
    if bad:
        out.append(reason("bad", f"{bad} sự cố / sự kiện mức cảnh báo hoặc vượt ngưỡng đang mở trên mục tiêu hoặc VM bị ảnh hưởng.", "incident"))
    if warn:
        out.append(reason("warn", f"{warn} sự kiện mức theo dõi đang mở trên mục tiêu hoặc VM bị ảnh hưởng.", "incident"))
    return out


def verdict(reasons: List[Dict[str, str]]) -> Dict[str, str]:
    levels = {r["level"] for r in reasons}
    code = "stop" if "crit" in levels else "review" if levels & {"bad", "warn", "unknown"} else "ready"
    return {"code": code, "text": VERDICTS[code]}
