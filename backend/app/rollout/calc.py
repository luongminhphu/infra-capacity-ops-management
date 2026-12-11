"""Staged upgrade plan, pure part (no DB, no clock: `today` / `now` are passed in).

Rows are dicts like data_access.get_latest_combined (host: host, vcenterKey, cluster, ramGB, serial, esxiVersion, esxiBuild,
clusterHa, clusterDrs; vm: vm, host, isPoweredOn, ramGB, cluster). `health` / `datastores` / `policy` as in prechange.calc.
A reason is {level, text, kind, key, ...}; `key` identifies it so a later look can tell which reasons are new (new_reasons)."""
import datetime as dt
from typing import Any, Dict, List, Optional, Tuple

from ..capacity import Policy
from ..lifecycle.rules import build_no, eogs_level, in_line, match_eogs, open_vmsa, vmsa_level
from ..prechange import calc as pc
from ..shared.text import vn_num

SCOPES = ("esxi", "firmware", "both")
MAX_NIGHTS = 400
Key = Tuple[Any, str]


def _fw_key(f: Dict[str, Any]) -> Tuple[Any, Any, Any]:
    return (f.get("sourceKey"), f.get("deviceId"), f.get("component"))


def host_needs(host: Dict[str, Any], scope: str, vmsa: List[Dict[str, Any]], eogs: List[Dict[str, Any]], fw_rows: List[Dict[str, Any]],
               today: dt.date, target_line: Optional[str] = None) -> Dict[str, Any]:
    """Why a host needs work and what it should reach. Empty `reasons` = leave the host out.
    ESXi target = {line, build}. Open VMSA only: current line, highest fixedBuild of the open VMSA. EoGS bad / crit (line out of
    support): `target_line` with the highest fixedBuild of any VMSA for it (None when none); with `target_line` None the line is None,
    which item_status can only report as unconfirmed."""
    reasons: List[Dict[str, Any]] = []
    esxi = None
    firmware: List[Dict[str, Any]] = []
    if scope in ("esxi", "both"):
        p = {"product": "esxi", "version": host.get("esxiVersion"), "build": host.get("esxiBuild")}
        opened = open_vmsa(p, vmsa)
        for a in opened:
            reasons.append({"kind": "vmsa", "level": vmsa_level(a["cvss"]), "key": f"vmsa:{a['vmsa']}", "fixedBuild": a["fixedBuild"],
                            "text": f"{a['vmsa']} (CVSS {vn_num(a['cvss'], 1)}) — vá tới build {a['fixedBuild']}"})
        e = match_eogs(p, eogs)
        lv = eogs_level(e["eogs"], today) if e else "ok"
        out_of_support = lv in ("bad", "crit")
        if out_of_support:
            when = e["eogs"].strftime("%d/%m/%Y")
            reasons.append({"kind": "eogs", "level": lv, "key": f"eogs:{e['version']}",
                            "text": f"ESXi {e['version']} " + (f"hết hỗ trợ {when}" if lv == "crit" else f"sắp hết hỗ trợ {when}")})
            fixed = [a["fixedBuild"] for a in vmsa if a["product"] == "esxi" and target_line and in_line(a["version"], target_line)]
            esxi = {"line": target_line, "build": max(fixed) if fixed else None}
        elif opened:
            esxi = {"line": max((a["version"] for a in opened), key=len), "build": max(a["fixedBuild"] for a in opened)}
    if scope in ("firmware", "both"):
        for f in fw_rows:
            if f.get("compliance") == "upgrade":
                firmware.append({"sourceKey": f.get("sourceKey"), "deviceId": f.get("deviceId"), "component": f.get("component"),
                                 "from": f.get("version"), "target": f.get("baselineVersion")})
                reasons.append({"kind": "firmware", "level": "warn", "key": "fw:" + "|".join(str(x) for x in _fw_key(f)),
                                "text": f"{f.get('component')} {f.get('version')} → baseline {f.get('baselineVersion')}"})
    return {"reasons": reasons, "target": {"esxi": esxi, "firmware": firmware}}


def group_key(host: Dict[str, Any]) -> Tuple[Any, str]:
    return (host.get("vcenterKey"), host["cluster"] if host.get("cluster") else "host:" + host["host"])


def _order_key(h: Dict[str, Any], impact: Dict[Key, Dict[str, Any]]):
    i = impact.get((h.get("vcenterKey"), h["host"])) or {}
    crit = i.get("crit")
    return (-(crit if crit is not None else 99), i.get("vms") or 0, h["host"])


def order_hosts(hosts: List[Dict[str, Any]], impact: Dict[Key, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Least impact first: higher criticality number (= less important) first, no system first of all, then fewer powered-on VMs, then name."""
    return sorted(hosts, key=lambda h: _order_key(h, impact))


def _scoped(vc, hosts, vms):
    return [h for h in hosts if h.get("vcenterKey") == vc], [v for v in vms if v.get("vcenterKey", vc) == vc]


def _fits(target, hosts, vms, health, policy: Policy) -> List[Dict[str, str]]:
    tgt = {h["host"] for h in pc.target_hosts(target, hosts)}
    moving = [v for v in vms if v.get("isPoweredOn") and v.get("host") in tgt]
    return pc.capacity(target, hosts, vms, health, policy, moving)[0]


def safe_parallel(group_hosts: List[Dict[str, Any]], hosts, vms, health, policy: Policy, vsan: bool, datastores) -> Tuple[int, List[Dict[str, str]]]:
    """Largest k (1 <= k <= n - 1) such that the k biggest-RAM hosts out together leave the cluster without a bad / crit capacity
    reason. Forced to 1 for vSAN, HA / DRS not on, or VMs living on a host-local datastore."""
    n = len(group_hosts)
    if n <= 1:
        return 1, []
    vc = group_hosts[0].get("vcenterKey")
    hs, vs = _scoped(vc, hosts, vms)
    names = [h["host"] for h in group_hosts]
    why = []
    if vsan:
        why.append("Cluster dùng vSAN: nâng cấp từng host một.")
    if any(h.get("clusterHa") is not True or h.get("clusterDrs") is not True for h in group_hosts):
        why.append("HA hoặc DRS của cluster đang tắt hoặc không rõ: nâng cấp từng host một.")
    if pc.local_datastore({"type": "host", "vcenterKey": vc, "name": names[0], "names": names}, hs, vs, datastores):
        why.append("Có VM bật nằm trên datastore chỉ một host thấy: nâng cấp từng host một.")
    if why:
        return 1, [pc.reason("info", t, "parallel") for t in why]
    by_ram = [h["host"] for h in sorted(group_hosts, key=lambda h: -(h.get("ramGB") or 0))]
    for k in range(n - 1, 0, -1):
        rs = _fits({"type": "host", "vcenterKey": vc, "name": by_ram[0], "names": by_ram[:k]}, hs, vs, health, policy)
        if not any(r["kind"] == "capacity" and r["level"] in ("bad", "crit") for r in rs):
            return k, []
    return 1, [pc.reason("bad", "Không giữ được sức chứa khi bảo trì 1 host.", "parallel")]


def _hm(s: str) -> int:
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def schedule(groups: List[Tuple[Any, List[Dict[str, Any]], int]], params: Dict[str, Any], tz_offset_hours: int = 7,
             impact: Optional[Dict[Key, Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """groups: (key, ordered hosts, parallel). Each valid night (weekday of the night's start date, VN time) every group gets at most
    parallel x floor(night length / minutesPerHost) hosts in order, the whole night at most maxPerNight. With `pilot`, the first
    night holds one host only: the first host of the group whose first host has the least impact (`impact` as in order_hosts).
    Hosts of a group fill lanes slot by slot (slot j starts at start + j x minutes). Times are naive UTC."""
    start, end, mins = _hm(params["startTime"]), _hm(params["endTime"]), int(params["minutesPerHost"])
    if start == end:
        raise ValueError("Giờ bắt đầu và giờ kết thúc không được trùng nhau.")
    if not params.get("weekdays"):
        raise ValueError("Chọn ít nhất một thứ trong tuần.")
    length = (end - start) % 1440
    if mins <= 0 or mins > length:
        raise ValueError(f"Thời gian mỗi host ({mins} phút) phải nằm trong độ dài đêm bảo trì ({length} phút).")
    per_slot, max_night = length // mins, int(params.get("maxPerNight") or 4)
    queues = [(k, list(hs), max(1, int(par))) for k, hs, par in groups if hs]
    pilot_group = min(range(len(queues)), key=lambda i: _order_key(queues[i][1][0], impact or {})) if queues and params.get("pilot") else None
    out: List[Dict[str, Any]] = []
    day, wave, nights = params["startDate"], 0, 0
    while any(q[1] for q in queues):
        nights += 1
        if nights > MAX_NIGHTS:
            raise ValueError("Không xếp hết host trong 400 đêm: tăng số host mỗi đêm hoặc thêm thứ trong tuần.")
        if day.weekday() in params["weekdays"]:
            wave += 1
            left = max_night
            base = dt.datetime.combine(day, dt.time()) + dt.timedelta(minutes=start) - dt.timedelta(hours=tz_offset_hours)
            for gi, (key, hs, par) in enumerate(queues):
                cap = min(par * per_slot, left, len(hs))
                if wave == 1 and pilot_group is not None:
                    cap = min(cap, 1) if gi == pilot_group else 0
                for i, h in enumerate(hs[:cap]):
                    s = base + dt.timedelta(minutes=(i // par) * mins)
                    out.append({"group": key, "host": h, "wave": wave, "night": day, "startsAt": s, "endsAt": s + dt.timedelta(minutes=mins)})
                del hs[:cap]
                left -= cap
        day += dt.timedelta(days=1)
    return out


def wave_capacity(wave_hosts_by_group: Dict[Tuple[Any, str], List[Dict[str, Any]]], hosts, vms, health, policy: Policy) -> List[Dict[str, str]]:
    """Capacity reasons of one wave: per group, its hosts out together (same definition as the pre-change check)."""
    out: List[Dict[str, str]] = []
    for (vc, name), hs in wave_hosts_by_group.items():
        label = name[5:] if name.startswith("host:") else name
        if name.startswith("host:"):
            out.append(pc.reason("warn", f"Host đơn lẻ {label}: VM phải tắt hoặc chuyển tay.", "capacity"))
            continue
        names = [h["host"] for h in hs]
        cs, vs = _scoped(vc, hosts, vms)
        for r in _fits({"type": "host", "vcenterKey": vc, "name": names[0], "names": names}, cs, vs, health, policy):
            out.append({**r, "text": f"Cluster {label}: {r['text']}"})
    return out


def item_status(item: Dict[str, Any], host_now: Optional[Dict[str, Any]], fw_now: List[Dict[str, Any]], fw_source_ok: bool) -> Dict[str, Any]:
    """Derived progress: done / pending / unconfirmed (never guessed from missing data). Any pending part → pending; else any
    unconfirmed part → unconfirmed; else done."""
    tgt = item.get("target") or {}
    parts: List[Tuple[str, str]] = []
    es = tgt.get("esxi")
    if es:
        b = build_no(host_now.get("esxiBuild")) if host_now else None
        if host_now is None or not es.get("line"):
            parts.append(("unconfirmed", "Chưa xác nhận ESXi: " + ("host không còn trong lần đồng bộ" if host_now is None else "chưa chọn dòng đích")))
        elif not in_line(host_now.get("esxiVersion"), es["line"]):
            parts.append(("pending", f"ESXi {host_now.get('esxiVersion')} chưa thuộc dòng {es['line']}"))
        elif es.get("build") is not None and b is None:
            parts.append(("unconfirmed", "Không đọc được build ESXi hiện tại"))
        elif es.get("build") is not None and b < es["build"]:
            parts.append(("pending", f"Build {b} thấp hơn build đích {es['build']}"))
        else:
            parts.append(("done", "ESXi đạt đích"))
    rows = {_fw_key(f): f for f in fw_now}
    for t in tgt.get("firmware") or []:
        f, name = rows.get(_fw_key(t)), t.get("component")
        started, at = item.get("startsAt"), (f or {}).get("capturedAt")
        if not fw_source_ok or f is None or f.get("compliance") is None or started is None or at is None:
            parts.append(("unconfirmed", f"Chưa xác nhận {name}: thiếu dữ liệu firmware hiện tại"))
        elif f.get("compliance") == "upgrade" or f.get("version") == t.get("from"):
            parts.append(("pending", f"{name} vẫn ở {f.get('version')}"))
        elif f["compliance"] in ("ok", "downgrade") and at > started:
            parts.append(("done", f"{name} đã lên {f.get('version')}"))
        else:
            parts.append(("unconfirmed", f"Chưa xác nhận {name}: số đo firmware cũ hơn giờ bắt đầu"))
    state = "pending" if any(s == "pending" for s, _ in parts) else "unconfirmed" if any(s == "unconfirmed" for s, _ in parts) else "done"
    return {"state": state, "reasons": [t for s, t in parts if s != "done"]}


def new_reasons(item_target: Dict[str, Any], needs_now: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Current reasons (host_needs output) the saved target does not cover: a VMSA fixed above the target build (or no ESXi
    target), an EoGS line when there is no ESXi target, a firmware component not in the target list."""
    es = (item_target or {}).get("esxi")
    fw = {_fw_key(t) for t in (item_target or {}).get("firmware") or []}
    fw_keys = {"fw:" + "|".join(str(x) for x in k) for k in fw}
    out = []
    for r in needs_now["reasons"]:
        if r["kind"] == "vmsa":
            covered = es is not None and es.get("build") is not None and r["fixedBuild"] <= es["build"]
        elif r["kind"] == "eogs":
            covered = es is not None
        else:
            covered = r["key"] in fw_keys
        if not covered:
            out.append(r)
    return out
