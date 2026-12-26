"""Staged upgrade plan, pure part (no DB, no clock: `today` / `now` are passed in).

Rows are dicts like data_access.get_latest_combined (host: host, vcenterKey, cluster, ramGB, serial, esxiVersion, esxiBuild,
clusterHa, clusterDrs; vm: vm, host, isPoweredOn, ramGB, cluster). `health` / `datastores` / `policy` as in prechange.calc.
A reason is {level, text, kind, key, ...}; `key` identifies it so a later look can tell which reasons are new (new_reasons)."""
import datetime as dt
import re
from typing import Any, Dict, List, Optional, Tuple

from ..capacity import Policy
from ..lifecycle.rules import build_no, eogs_level, in_line, match_eogs, open_vmsa, vmsa_level
from ..prechange import calc as pc
from ..shared.text import vn_num
from ..timeutil import to_vn_str, vn_to_utc
from ..vcenter.vlcm import BAD as VLCM_BAD

MAX_NIGHTS = 400
Key = Tuple[Any, str]


def fw_key(f: Dict[str, Any]) -> Tuple[Any, Any, Any]:
    return (f.get("sourceKey"), f.get("deviceId"), f.get("component"))


def fw_reason_key(f: Dict[str, Any]) -> str:
    return "fw:" + "|".join(str(x) for x in fw_key(f))


def _vlcm_build(version: Any) -> Optional[int]:
    """Build number of a vLCM base image version like 8.0.3-24022510 (digits after the last "." or "-")."""
    m = re.search(r"[.-](\d{5,})$", str(version or ""))
    return int(m.group(1)) if m else None


VLCM_PARTS = (("image", "image"), ("hsp", "HSP"))   # target["vlcm"] field, label


def vlcm_keys(t: Optional[Dict[str, Any]]) -> List[str]:
    """Reason keys a saved target["vlcm"] covers."""
    return [f"vlcm:{p}:{t[p]}" for p, _ in VLCM_PARTS if (t or {}).get(p)]


def _vlcm_reasons(host: Dict[str, Any], scope: str, v: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], Dict[str, Any], bool]:
    """(reasons, target parts {image, hsp}, stale) from the last vLCM compliance scan of the host. NON_COMPLIANT only: INCOMPATIBLE /
    UNAVAILABLE are notes, not work. `stale`: an image drift was dropped because the host build moved since the scan."""
    if v.get("status") != "NON_COMPLIANT":
        return [], {}, False
    when = f" (kiểm lúc {to_vn_str(v['scanTime'], '%d/%m/%Y')})" if v.get("scanTime") else ""
    out, tgt, stale = [], {}, False
    bad = lambda k: v.get(k) == "NON_COMPLIANT"  # noqa: E731
    if scope in ("esxi", "both") and (bad("baseStatus") or bad("addonStatus") or (v.get("compBad") or 0) > 0):
        scanned, now = _vlcm_build(v.get("baseCur")), build_no(host.get("esxiBuild"))
        if scanned is not None and now is not None and scanned != now:   # build moved since the scan: the result is stale
            stale = True
        else:
            text = f"Lệch image vLCM: ESXi {v.get('baseCur') or '—'} → {v.get('baseTgt') or '—'}"
            if bad("addonStatus"):
                text += f"; add-on {v.get('addonCur') or '—'} → {v.get('addonTgt') or '—'}"
            if (v.get("compBad") or 0) > 0:
                text += f"; {v['compBad']} thành phần"
            tgt["image"] = v.get("baseTgt") or "—"
            out.append({"kind": "vlcm", "level": "warn", "key": f"vlcm:image:{tgt['image']}", "text": text + when})
    if scope in ("firmware", "both") and v.get("hspTgt") and bad("hspStatus"):
        tgt["hsp"] = v["hspTgt"]
        out.append({"kind": "vlcm", "level": "warn", "key": f"vlcm:hsp:{tgt['hsp']}",
                    "text": f"Gói hỗ trợ phần cứng (HSP) {v.get('hspCur') or '—'} → {v['hspTgt']}{when}"})
    return out, tgt, stale


def target_text(t: Dict[str, Any]) -> str:
    """One line for a saved target: web detail, PDF and Excel."""
    esxi = t.get("esxi")
    parts = [f"ESXi {esxi.get('line') or '?'}" + (f" build {esxi['build']}" if esxi.get("build") else "")] if esxi else []
    vl = [f"{label} {t['vlcm'][p]}" for p, label in VLCM_PARTS if (t.get("vlcm") or {}).get(p)]
    return "; ".join(parts + [f"{f['component']} → {f['target']}" for f in t.get("firmware") or []] + (["vLCM: " + ", ".join(vl)] if vl else []))


def host_needs(host: Dict[str, Any], scope: str, vmsa: List[Dict[str, Any]], eogs: List[Dict[str, Any]], fw_rows: List[Dict[str, Any]],
               today: dt.date, target_line: Optional[str] = None, vlcm: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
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
                reasons.append({"kind": "firmware", "level": "warn", "key": fw_reason_key(f),
                                "text": f"{f.get('component')} {f.get('version')} → baseline {f.get('baselineVersion')}"})
    target: Dict[str, Any] = {"esxi": esxi, "firmware": firmware}
    vl, tgt, stale = _vlcm_reasons(host, scope, vlcm) if vlcm else ([], {}, False)
    if vl:
        reasons += vl
        target["vlcm"] = {**tgt, "commit": vlcm.get("commit")}
    return {"reasons": reasons, "target": target, "vlcmStale": stale}


def group_key(host: Dict[str, Any]) -> Tuple[Any, str]:
    return (host.get("vcenterKey"), host["cluster"] if host.get("cluster") else "host:" + host["host"])


def _order_key(h: Dict[str, Any], impact: Dict[Key, Dict[str, Any]]):
    i = impact.get((h.get("vcenterKey"), h["host"])) or {}
    crit = i.get("crit")
    return (-(crit if crit is not None else 99), i.get("vms") or 0, h["host"])


def order_hosts(hosts: List[Dict[str, Any]], impact: Dict[Key, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Least impact first: higher criticality number (= less important) first, no system first of all, then fewer powered-on VMs, then name."""
    return sorted(hosts, key=lambda h: _order_key(h, impact))


def group_id(host: Dict[str, Any]) -> str:
    vc, name = group_key(host)
    return f"{vc}|{name}"


def _fits(target, hosts, vms, health, policy: Policy) -> List[Dict[str, str]]:
    tgt = {h["host"] for h in pc.target_hosts(target, hosts)}
    moving = [v for v in vms if v.get("isPoweredOn") and v.get("host") in tgt]
    return pc.capacity(target, hosts, vms, health, policy, moving)[0]


def safe_parallel(group_hosts: List[Dict[str, Any]], hosts, vms, health, policy: Policy, vsan: bool, datastores) -> Tuple[int, List[Dict[str, str]]]:
    """`hosts` / `vms` = the group's vCenter only. Largest k (1 <= k <= n - 1) such that the k biggest-RAM hosts out together leave the cluster without a bad / crit capacity
    reason. Forced to 1 for vSAN, HA / DRS not on, or VMs living on a host-local datastore."""
    n = len(group_hosts)
    if n <= 1:
        return 1, []
    vc = group_hosts[0].get("vcenterKey")
    names = [h["host"] for h in group_hosts]
    why = []
    if vsan:
        why.append("Cluster dùng vSAN: nâng cấp từng host một.")
    if any(h.get("clusterHa") is not True or h.get("clusterDrs") is not True for h in group_hosts):
        why.append("HA hoặc DRS của cluster đang tắt hoặc không rõ: nâng cấp từng host một.")
    if pc.local_datastore({"type": "host", "vcenterKey": vc, "name": names[0], "names": names}, hosts, vms, datastores):
        why.append("Có VM bật nằm trên datastore chỉ một host thấy: nâng cấp từng host một.")
    if why:
        return 1, [pc.reason("info", t, "parallel") for t in why]
    by_ram = [h["host"] for h in sorted(group_hosts, key=lambda h: -(h.get("ramGB") or 0))]
    for k in range(n - 1, 0, -1):
        rs = _fits({"type": "host", "vcenterKey": vc, "name": by_ram[0], "names": by_ram[:k]}, hosts, vms, health, policy)
        if not any(r["kind"] == "capacity" and r["level"] in ("bad", "crit") for r in rs):
            return k, []
    return 1, [pc.reason("bad", "Không giữ được sức chứa khi bảo trì 1 host.", "parallel")]


def _hm(s: str) -> int:
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def schedule(groups: List[Tuple[Any, List[Dict[str, Any]], int]], params: Dict[str, Any],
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
            base = vn_to_utc(day, start // 60, start % 60)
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


def wave_capacity(group_hosts: List[Dict[str, Any]], hosts, vms, health, policy: Policy, facts=None) -> List[Dict[str, str]]:
    """Capacity reasons of the hosts of one group out together, and the VMs that will not move away (same definitions as the pre-change
    check; `facts` = baseline.service.placement); `hosts` / `vms` = that vCenter only."""
    vc, name = group_key(group_hosts[0])
    label = name[5:] if name.startswith("host:") else name
    if name.startswith("host:"):
        return [pc.reason("warn", f"Host đơn lẻ {label}: VM phải tắt hoặc chuyển tay.", "capacity")]
    names = [h["host"] for h in group_hosts]
    target = {"type": "host", "vcenterKey": vc, "name": names[0], "names": names}
    return [{**r, "text": f"Cluster {label}: {r['text']}"}
            for r in _fits(target, hosts, vms, health, policy) + (pc.stuck_vms(target, hosts, vms, health, facts) if facts is not None else [])]


def _vlcm_parts(item: Dict[str, Any], vl: Dict[str, Any], now: Optional[Dict[str, Any]]) -> List[Tuple[str, str]]:
    """Like firmware: still lagging in the last scan → pending; reached but scanned before the start → unconfirmed."""
    parts = [p for p, _ in VLCM_PARTS if vl.get(p)]
    if now is None or now.get("status") == "UNAVAILABLE" or now.get("scanTime") is None:
        return [("unconfirmed", "Chưa xác nhận vLCM: ICO chưa có kết quả kiểm tra của host — xem ghi chú vLCM")] * len(parts)
    started = item.get("startsAt")
    newer = vl.get("commit") and now.get("commit") and vl["commit"] != now["commit"]
    out = []
    for p in parts:
        if p == "hsp":
            label = "Gói hỗ trợ phần cứng (HSP)"
            ok = now.get("hspStatus") == "COMPLIANT" or (now.get("hspStatus") is None and not now.get("hspTgt"))
        else:
            label = "Image vLCM"
            ok = now.get("baseStatus") not in VLCM_BAD and now.get("addonStatus") not in VLCM_BAD and not (now.get("compBad") or 0)
        if not ok:
            out.append(("pending", f"{label} còn lệch" + (" (image đã đổi sau khi lập kế hoạch)" if newer else "")))
        elif started is not None and now["scanTime"] < started:
            out.append(("unconfirmed", "Chưa xác nhận vLCM: kết quả kiểm tra cũ hơn giờ bắt đầu — chạy Check compliance trên cluster sau khi xong, "
                                       "ICO đọc lại trong tối đa 6 giờ"))
        else:
            out.append(("done", f"{label} đạt"))
    return out


def item_status(item: Dict[str, Any], host_now: Optional[Dict[str, Any]], fw_now: List[Dict[str, Any]], fw_source_ok: bool,
                vlcm_now: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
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
    rows = {fw_key(f): f for f in fw_now}
    for t in tgt.get("firmware") or []:
        f, name = rows.get(fw_key(t)), t.get("component")
        started, at = item.get("startsAt"), (f or {}).get("capturedAt")
        if not fw_source_ok or f is None or f.get("compliance") is None or started is None or at is None:
            parts.append(("unconfirmed", f"Chưa xác nhận {name}: thiếu dữ liệu firmware hiện tại"))
        elif f.get("compliance") == "upgrade" or f.get("version") == t.get("from"):
            parts.append(("pending", f"{name} vẫn ở {f.get('version')}"))
        elif f["compliance"] in ("ok", "downgrade") and at > started:
            parts.append(("done", f"{name} đã lên {f.get('version')}"))
        else:
            parts.append(("unconfirmed", f"Chưa xác nhận {name}: số đo firmware cũ hơn giờ bắt đầu"))
    parts += _vlcm_parts(item, tgt["vlcm"], vlcm_now) if tgt.get("vlcm") else []
    state = "pending" if any(s == "pending" for s, _ in parts) else "unconfirmed" if any(s == "unconfirmed" for s, _ in parts) else "done"
    return {"state": state, "reasons": [t for s, t in parts if s != "done"]}


def new_reasons(item_target: Dict[str, Any], needs_now: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Current reasons (host_needs output) the saved target does not cover: a VMSA fixed above the target build (or no ESXi
    target), an EoGS line when there is no ESXi target, a firmware component not in the target list."""
    es = (item_target or {}).get("esxi")
    keys = {fw_reason_key(t) for t in (item_target or {}).get("firmware") or []} | set(vlcm_keys((item_target or {}).get("vlcm")))
    out = []
    for r in needs_now["reasons"]:
        if r["kind"] == "vmsa":
            covered = es is not None and es.get("build") is not None and r["fixedBuild"] <= es["build"]
        elif r["kind"] == "eogs":
            covered = es is not None
        else:   # firmware, vlcm
            covered = r["key"] in keys
        if not covered:
            out.append(r)
    return out
