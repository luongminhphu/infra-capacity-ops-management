"""Pure rack maths (no DB): used U, free blocks, overlaps, power vs usable kW, 4 levels, "where can I add a server".

A device is {id, name, rackId, uStart, uHeight, qty, removed, measuredW, measuredAt, declaredW, ratedW, ...};
extra keys pass through. Power of a device: measured (<= MEASURE_MAX_AGE) > declared > unknown. `ratedW`
(PSU nameplate) is only summed for display, never graded (Gate 1 F2)."""
import datetime as dt
from typing import Any, Dict, List, Optional

from ..shared.levels import worst

MEASURE_MAX_AGE = dt.timedelta(days=3)
FIT_MAX_PCT = 90.0


def level(pct: float, warn_pct: int) -> str:
    if pct >= 100:
        return "crit"
    if pct >= 90:
        return "bad"
    return "warn" if pct >= warn_pct else "ok"


def device_power(d: Dict[str, Any], now: dt.datetime) -> Dict[str, Any]:
    at, w = d.get("measuredAt"), d.get("measuredW")
    if w is not None and at is not None and now - at <= MEASURE_MAX_AGE:
        return {"powerW": w, "powerSource": "measured"}
    if d.get("declaredW") is not None:
        return {"powerW": d["declaredW"], "powerSource": "declared"}
    return {"powerW": None, "powerSource": "unknown"}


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
        if s is None or h is None:
            errors.append({"kind": "missing", "deviceId": d["id"], "device": d["name"], "u": None})
        elif h > 0:
            if s < 1 or s + h - 1 > u_count:
                errors.append({"kind": "outside", "deviceId": d["id"], "device": d["name"], "u": f"{s}–{s + h - 1}"})
            for u in range(max(s, 1), min(s + h - 1, u_count) + 1):
                by_u.setdefault(u, []).append(d)
        out_devices.append({**d, **device_power(d, now)})
    for u in sorted(by_u):
        if len(by_u[u]) > 1:
            errors.append({"kind": "overlap", "u": u, "device": " / ".join(x["name"] for x in by_u[u]),
                           "deviceIds": [x["id"] for x in by_u[u]]})
    free = _blocks(set(by_u), u_count)
    used = len(by_u)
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
    return {**rack, "usedU": used, "pctU": round(pct_u, 1), "uLevel": u_level, "freeBlocks": free,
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
    power data (no kW, or a device of unknown power) are listed apart — never counted as fitting (Gate 1 F3)."""
    ok, unknown = [], []
    for r in results:
        if r["largestFree"] < u_needed:
            continue
        item = {"rackId": r["id"], "name": r["name"], "location": r.get("location"), "largestFree": r["largestFree"]}
        if r["powerStatus"] != "ok":
            unknown.append({**item, "reason": "Chưa khai kW dùng được" if r["powerStatus"] == "none"
                            else f"{r['missingPower']} thiết bị chưa rõ công suất"})
            continue
        cap = r["powerKw"] * 1000
        if (r["totalW"] + w_needed) / cap * 100 < FIT_MAX_PCT:
            ok.append({**item, "headroomW": round(cap - r["totalW"] - w_needed)})
    ok.sort(key=lambda x: -x["headroomW"])
    return {"fit": ok, "unknownPower": unknown}
