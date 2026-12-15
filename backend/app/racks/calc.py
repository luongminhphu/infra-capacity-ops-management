"""Pure rack maths (no DB): used U, free blocks, overlaps, power vs usable kW, 4 levels, "where can I add a server".

A device is {id, name, rackId, uStart, uHeight, qty, removed, declaredW, currentW, avgW, peakW, sinceAt, measuredAt, ratedW, ...};
extra keys pass through. Power of a device: declared > measured (read <= MEASURE_MAX_AGE ago) > unknown. Measured = peak when the
iDRAC window started <= PEAK_MAX_WINDOW ago, else the average (a years-old peak is not representative). `ratedW` (PSU
nameplate) is only summed for display, never graded (Gate 1 F2)."""
import datetime as dt
import itertools
from typing import Any, Dict, List, Optional

from ..shared.levels import worst
from ..timeutil import to_iso_utc, to_vn_str
from .text import power_source_text, u_text

MEASURE_MAX_AGE = dt.timedelta(days=3)
PEAK_MAX_WINDOW = dt.timedelta(days=35)
FIT_MAX_PCT = 90.0


def level(pct: float, warn_pct: int) -> str:
    if pct >= 100:
        return "crit"
    if pct >= 90:
        return "bad"
    return "warn" if pct >= warn_pct else "ok"


def device_power(d: Dict[str, Any], now: dt.datetime) -> Dict[str, Any]:
    since = d.get("sinceAt")
    out = {"powerW": None, "powerSource": "unknown", "powerBasis": None, "sinceAt": to_iso_utc(since),
           "sinceDate": to_vn_str(since, "%d/%m/%Y") if since else None}
    if d.get("declaredW") is not None:
        return {**out, "powerW": d["declaredW"], "powerSource": "declared"}
    at, peak, avg = d.get("measuredAt"), d.get("peakW"), d.get("avgW")
    if at is None or now - at > MEASURE_MAX_AGE:
        return out
    if peak is not None and (avg is None or (since is not None and now - since <= PEAK_MAX_WINDOW)):
        return {**out, "powerW": peak, "powerSource": "measured", "powerBasis": "peak"}
    if avg is not None:
        return {**out, "powerW": avg, "powerSource": "measured", "powerBasis": "avg"}
    return out


_PASSIVE_POWER = {"powerW": 0, "powerSource": "passive", "powerBasis": None, "sinceAt": None, "sinceDate": None}


def _face(d: Dict[str, Any]) -> str:
    return d.get("face") or "full"


def faces_clash(a: Optional[str], b: Optional[str]) -> bool:
    """Two items on the same U clash unless one is front and the other rear (None = full body)."""
    a, b = a or "full", b or "full"
    return "full" in (a, b) or a == b


def _order(d: Dict[str, Any]) -> tuple:
    """Pair order in an overlap message: devices by id first, then passive items by item id."""
    return (bool(d.get("passive")), d["itemId"] if d.get("passive") else d["id"])


def _blocks(occupied: set, u_count: int) -> List[Dict[str, int]]:
    out, start = [], None
    for u in range(1, u_count + 2):
        free = u <= u_count and u not in occupied
        if free and start is None:
            start = u
        elif not free and start is not None:
            out.append({"from": start, "to": u - 1, "size": u - start})
            start = None
    return out


def _runs(us: List[int]) -> List[tuple]:
    out = [[us[0], us[0]]]
    for u in us[1:]:
        if u == out[-1][1] + 1:
            out[-1][1] = u
        else:
            out.append([u, u])
    return [tuple(r) for r in out]


def error_text(e: Dict[str, Any]) -> str:
    return {"missing": "{device}: chưa có vị trí U", "outside": "{device}: vượt rack (U{u})",
            "overlap": "{device} chồng U{u}"}[e["kind"]].format(**e)


def analyze_rack(rack: Dict[str, Any], devices: List[Dict[str, Any]], now: dt.datetime) -> Dict[str, Any]:
    """rack = {id, name, location, uCount, powerKw, warnPct, ...}; devices = the ones with this rackId."""
    u_count, warn = rack["uCount"], rack["warnPct"]
    counted = [d for d in devices if not d.get("removed") and d.get("qty", 1) == 1]
    needs_split = [{"id": d["id"], "name": d["name"], "qty": d["qty"]}
                   for d in devices if not d.get("removed") and d.get("qty", 1) != 1]
    errors: List[Dict[str, Any]] = []
    by_u: Dict[int, List[Dict[str, Any]]] = {}
    out_devices = []
    for d in counted:
        s, h = d.get("uStart"), d.get("uHeight")
        uid = d["uid"] = d.get("uid") or f"a{d['id']}"
        if s is None or h is None:
            errors.append({"kind": "missing", "deviceId": uid, "device": d["name"], "u": None})
        elif h > 0:
            if s < 1 or s + h - 1 > u_count:
                errors.append({"kind": "outside", "deviceId": uid, "device": d["name"], "u": f"{s}–{s + h - 1}"})
            for u in range(max(s, 1), min(s + h - 1, u_count) + 1):
                by_u.setdefault(u, []).append(d)
        p = _PASSIVE_POWER if d.get("passive") else device_power(d, now)
        out_devices.append({**d, **p, "uText": u_text(d), "powerSourceText": power_source_text(p)})
    pairs: Dict[tuple, List[int]] = {}
    for u in sorted(by_u):
        for x, y in itertools.combinations(sorted(by_u[u], key=_order), 2):
            if faces_clash(x.get("face"), y.get("face")):
                pairs.setdefault((x["uid"], y["uid"], x["name"], y["name"]), []).append(u)
    for (i, j, nx, ny), us in pairs.items():
        for lo, hi in _runs(us):
            errors.append({"kind": "overlap", "u": f"{lo}–{hi}" if hi > lo else str(lo), "device": f"{nx} và {ny}", "deviceIds": [i, j]})
    for e in errors:
        e["text"] = error_text(e)
    # a blank panel is drawn and can clash, but it is free space (nothing is racked there)
    taken = {u: ds for u, all_ in by_u.items() if (ds := [d for d in all_ if d.get("kind") != "blank"])}
    front = sum(1 for ds in taken.values() if any(_face(d) != "rear" for d in ds))
    rear = sum(1 for ds in taken.values() if any(_face(d) != "front" for d in ds))
    free = _blocks(set(taken), u_count)
    used = len(taken)
    pct_u = used / u_count * 100
    u_level = "crit" if errors else level(pct_u, warn)

    known = [d["powerW"] for d in out_devices if d["powerW"] is not None]
    missing = len(out_devices) - len(known)
    total_w = sum(known)
    kw = rack.get("powerKw")
    pct_p = p_level = None
    if not kw:
        status = "none"
    elif missing:
        status = "insufficient"
    else:
        status = "ok"
        pct_p = total_w / (kw * 1000) * 100
        p_level = level(pct_p, warn)
    return {**rack, "usedU": used, "usedUFront": front, "usedURear": rear, "pctU": round(pct_u, 1), "uLevel": u_level, "freeBlocks": free,
            "largestFree": max((b["size"] for b in free), default=0), "errors": errors, "needsSplit": needs_split,
            "devices": out_devices, "totalW": total_w, "missingPower": missing, "powerStatus": status,
            "pctPower": None if pct_p is None else round(pct_p, 1), "powerLevel": p_level,
            "ratedSum": sum(d.get("ratedW") or 0 for d in out_devices),
            "level": worst(u_level, p_level or "ok")}


def analyze(racks: List[Dict[str, Any]], devices: List[Dict[str, Any]], now: dt.datetime) -> List[Dict[str, Any]]:
    by_rack: Dict[Optional[int], List[Dict[str, Any]]] = {}
    for d in devices:
        by_rack.setdefault(d["rackId"], []).append(d)
    return [analyze_rack(r, by_rack.get(r["id"], []), now) for r in racks]


def fit(results: List[Dict[str, Any]], u_needed: int, w_needed: int) -> Dict[str, List[Dict[str, Any]]]:
    """Racks that take u_needed free U in a row and stay under FIT_MAX_PCT power; racks with room but without
    power data (no kW, or a device of unknown power) are listed apart — never counted as fitting (Gate 1 F3); racks with
    position errors go to fixFirst."""
    ok, unknown, fix = [], [], []
    for r in results:
        if r["largestFree"] < u_needed:
            continue
        item = {"rackId": r["id"], "name": r["name"], "location": r.get("location"), "siteCode": r.get("siteCode"), "largestFree": r["largestFree"]}
        if r["errors"]:                       # position errors make the free space untrustworthy: fix them first
            fix.append({**item, "errors": [error_text(e) for e in r["errors"]]})
            continue
        if r["powerStatus"] != "ok":
            unknown.append({**item, "reason": "Chưa khai kW dùng được" if r["powerStatus"] == "none"
                            else f"{r['missingPower']} thiết bị chưa rõ công suất"})
            continue
        cap = r["powerKw"] * 1000
        if (r["totalW"] + w_needed) / cap * 100 < FIT_MAX_PCT:
            ok.append({**item, "headroomW": round(cap - r["totalW"] - w_needed)})
    ok.sort(key=lambda x: -x["headroomW"])
    return {"fit": ok, "unknownPower": unknown, "fixFirst": fix}
