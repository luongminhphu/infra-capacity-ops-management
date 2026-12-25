"""Pure rack maths (no DB): used U, free blocks, overlaps, power vs usable kW, 4 levels, "where can I add a server".

A device is {id, name, rackId, uStart, uHeight, qty, removed, declaredW, currentW, avgW, peakW, sinceAt, measuredAt, ratedW, ...};
extra keys pass through. Power of a device: declared > measured (read <= MEASURE_MAX_AGE ago) > unknown. Measured = peak when the
iDRAC window started <= PEAK_MAX_WINDOW ago, else the average (a years-old peak is not representative). `ratedW` (PSU
nameplate) is only summed for display, never graded (Gate 1 F2)."""
import datetime as dt
import itertools
import math
from typing import Any, Dict, List, Optional, Sequence

from ..shared.levels import LEVEL_RANK, LEVEL_TEXT, worst
from ..timeutil import to_iso_utc, to_vn_str
from .text import DRAW_AS, NO_DATA_TEXT, power_source_text, rack_why, slot_text, u_text

MEASURE_MAX_AGE = dt.timedelta(days=3)
PEAK_MAX_WINDOW = dt.timedelta(days=35)
FIT_MAX_PCT = 90.0
STRANDED_MIN_W = 500          # free watts below this are not worth calling "stranded"
STRANDED_MAX_W_FOR_U = 300    # free U with less watts than this left are "stranded U"
BTU_PER_W = 3.412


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


def powered(d: Dict[str, Any]) -> bool:
    """A device, or a passive item with declared W. A passive item without W uses no power: 0 W, never a missing number."""
    return not d.get("passive") or bool(d.get("declaredW"))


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


def feed_kw(breaker_a: float, volts: float, phases: int, derate_pct: float) -> float:
    """Usable kW of one power branch: single phase V x A, three phase sqrt(3) x V x A, derated (continuous-load rule)."""
    va = (math.sqrt(3) if phases == 3 else 1) * volts * breaker_a
    return round(va * derate_pct / 100 / 1000, 3)


def rack_kw(kws: Sequence[float], mode: str) -> float:
    """Usable kW of a rack from its branches: 2n = the weaker branch, shared = the sum."""
    return min(kws) if mode == "2n" else round(sum(kws), 3)


def _feed_state(feeds: List[Dict[str, Any]], mode: str, active: List[Dict[str, Any]], missing: int, warn: int) -> Dict[str, Any]:
    """Worst-case load per branch. 2n: a branch carries its own devices + the A+B ones (the other branch is lost);
    shared: A+B devices are split half-half. Unknown / orphan feed letters are counted, never hidden (C-32)."""
    names = [f["name"] for f in feeds]
    kws = {f["name"]: feed_kw(f["breakerA"], f["volts"], f["phases"], f["deratePct"]) for f in feeds}
    only, ab, unknown, single = dict.fromkeys(names, 0), 0, 0, []
    for d in active:
        want = d.get("feed")
        unknown += want is None
        tg = set(names) if want in (None, "AB") else {want} & set(names)
        if not tg:
            tg = set(names)
            d["feedNote"] = f"Nhánh {want} không có trong tủ: tính vào {'+'.join(names)}"
        w = d["powerW"] or 0
        if len(tg) > 1:
            ab += w
        else:
            only[next(iter(tg))] += w
            if want is not None:
                single.append(d["name"])

    def pct(load: float, kw: float) -> Optional[float]:
        return None if missing or not kw else load / (kw * 1000) * 100

    out, raw = [], []
    for n in names:
        load = only[n] + (ab if mode == "2n" else ab / 2)
        p = pct(load, kws[n])
        raw.append(p)
        out.append({"name": n, "kw": kws[n], "loadW": round(load), "pct": None if p is None else round(p, 1),
                    "level": None if p is None else level(p, warn)})
    red = None
    if mode == "2n" and len(names) == 2:
        loss, lraw = {}, []
        for dead, alive in ((names[0], names[1]), (names[1], names[0])):
            load = only[alive] + ab
            p = pct(load, kws[alive])
            lraw.append(p)
            loss[dead] = {"loadW": round(load), "kwLeft": kws[alive], "pct": None if p is None else round(p, 1)}
        status = "insufficient" if None in lraw else "overload" if any(p >= 100 for p in lraw) else "ok"
        red = {"status": status, "singleFeed": single, "loss": loss}
    return {"out": out, "kw": rack_kw(list(kws.values()), mode), "redundancy": red,
            "unknown": unknown, "raw": raw}


def _reservation_view(res: Sequence[Dict[str, Any]], today: Optional[dt.date], u_count: int,
                      occupied: Dict[int, List[Dict[str, Any]]]) -> Dict[str, Any]:
    """Reservations never enter by_u / errors / usedU (C-30); they only shrink what is left for fit / stranded."""
    out, held = [], set()
    w = kg = 0
    for r in res:
        active = today is None or r.get("until") is None or r["until"] >= today
        s = r.get("uStart") or 1                            # uHeight 0 = power-only hold, no U
        us = range(max(s, 1), min(s + r["uHeight"] - 1, u_count) + 1)
        clash = any(faces_clash(r.get("face"), d.get("face")) for u in us for d in occupied.get(u, ()) if d.get("kind") != "blank")
        out.append({**r, "active": active, "overlapsDevice": clash, "uText": slot_text({**r, "hold": True})})
        if active:
            held.update(us)
            w += r.get("powerW") or 0
            kg += r.get("weightKg") or 0
    return {"list": out, "held": held, "w": w, "kg": kg}


def analyze_rack(rack: Dict[str, Any], devices: List[Dict[str, Any]], now: dt.datetime,
                 reservations: Sequence[Dict[str, Any]] = (), today: Optional[dt.date] = None) -> Dict[str, Any]:
    """rack = {id, name, location, uCount, powerKw, warnPct, [feeds, feedMode, maxKg], ...}; devices = the ones with this rackId.
    `today` is the VN date from the caller (reservation expiry); None = every reservation is still active."""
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
        p = device_power(d, now) if powered(d) else _PASSIVE_POWER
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
    res = _reservation_view(reservations, today, u_count, by_u)
    free_after = _blocks(set(taken) | res["held"], u_count)

    active = [d for d in out_devices if powered(d)]
    known = [d["powerW"] for d in out_devices if d["powerW"] is not None]
    missing = len(out_devices) - len(known)
    total_w = sum(known)
    feeds = rack.get("feeds") or []
    fs = _feed_state(feeds, rack.get("feedMode") or "2n", active, missing, warn) if feeds else None
    kw = fs["kw"] if fs else rack.get("powerKw")
    pct_p = p_level = None
    if not kw:
        status = "none"
    elif missing:
        status = "insufficient"
    else:
        status = "ok"
        pct_p = total_w / (kw * 1000) * 100
        p_level = level(pct_p, warn)
        if fs:
            pct_p = max(fs["raw"])
            p_level = worst(*(f["level"] for f in fs["out"]))
    weights = [d.get("weightKg") for d in out_devices if not d.get("passive") or d.get("weightKg") is not None]
    kg = sum(w for w in weights if w is not None)
    missing_kg = weights.count(None)
    max_kg = rack.get("maxKg")
    pct_kg = kg / max_kg * 100 if max_kg and not missing_kg else None
    kg_level = None if pct_kg is None else "crit" if pct_kg >= 100 else "bad" if pct_kg >= 90 else "ok"   # no watch band
    free_w = stranded_w = stranded_u = None
    largest_after = max((b["size"] for b in free_after), default=0)
    if status == "ok":
        free_w = _free_w(fs, rack.get("feedMode") or "2n", kw, total_w, res["w"])
        stranded_w = free_w if largest_after == 0 and free_w >= STRANDED_MIN_W else 0
        free_u = sum(b["size"] for b in free_after)
        stranded_u = free_u if free_w < STRANDED_MAX_W_FOR_U and free_u >= 2 else 0
    lv = worst(u_level, p_level or "ok", kg_level or "ok")
    # D6: green on what was measured is not "safe" when a limit cannot be checked; `level` itself stays on the 4 levels
    gap = []
    if lv == "ok":
        if status == "none":
            gap.append("chưa khai kW")
        elif status == "insufficient":
            gap.append(f"{missing} thiết bị chưa rõ công suất")
        if max_kg and missing_kg:
            gap.append(f"thiếu kg của {missing_kg} thiết bị")
    why = [rack_why(errors, [(n, p) for n, one, p in (("U", u_level, pct_u), ("công suất", p_level, pct_p), ("tải trọng", kg_level, pct_kg))
                            if one == lv != "ok"]), ", ".join(gap)]
    return {**rack, "hw": hw_summary(out_devices), "powerKw": kw, "usedU": used, "usedUFront": front, "usedURear": rear, "pctU": round(pct_u, 1), "uLevel": u_level,
            "freeBlocks": free, "largestFree": max((b["size"] for b in free), default=0), "errors": errors, "needsSplit": needs_split,
            "devices": out_devices, "totalW": total_w, "missingPower": missing, "powerStatus": status,
            "pctPower": None if pct_p is None else round(pct_p, 1), "powerLevel": p_level,
            "ratedSum": sum(d.get("ratedW") or 0 for d in out_devices),
            "feedsOut": fs["out"] if fs else [], "redundancy": fs["redundancy"] if fs else None,
            "feedUnknown": fs["unknown"] if fs else 0,
            "btuH": round(total_w * BTU_PER_W), "btuMissing": missing,
            "weightKg": kg, "missingWeight": missing_kg, "maxKg": max_kg,
            "pctKg": None if pct_kg is None else round(pct_kg, 1), "kgLevel": kg_level,
            "reservations": res["list"], "reservedU": len(res["held"]), "reservedW": res["w"], "reservedKg": res["kg"],
            "freeBlocksAfter": free_after, "largestFreeAfter": largest_after,
            "freeW": free_w, "strandedW": stranded_w, "strandedU": stranded_u,
            "level": lv, "gap": ", ".join(gap), "why": "; ".join(filter(None, why)),
            "levelText": NO_DATA_TEXT if gap else LEVEL_TEXT[lv], "levelTone": "na" if gap else lv}


def hw_summary(devices: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """DX-3: Dell OME faults of the counted devices of one rack, kept apart from the U / power level: the bad / crit ones only
    (firmware behind the baseline is only THEO DÕI and would drown them), worst first."""
    faults = sorted(({"uid": d["uid"], "name": d["name"], "uText": d["uText"], "level": d["hw"]["level"], "reasons": d["hw"]["reasons"]}
                     for d in devices if d.get("hw") and d["hw"]["level"] in ("bad", "crit")), key=lambda f: (LEVEL_RANK[f["level"]], f["name"]))
    return {"faults": faults}


def _free_w(fs: Optional[Dict[str, Any]], mode: str, kw: float, total_w: int, reserved_w: int) -> int:
    """W of one more A+B device the rack still takes under FIT_MAX_PCT, after reservations (also A+B). With feeds it is the
    tightest branch, worst case: 2n puts the whole A+B load on each branch, shared half of it (Gate 2 F1 / F2)."""
    if not fs:
        return round(kw * 1000 * FIT_MAX_PCT / 100 - total_w - reserved_w)
    share = 0.5 if mode == "shared" and len(fs["out"]) > 1 else 1   # one branch takes the whole new device (Gate 2 F1)
    return round(min((f["kw"] * 1000 * FIT_MAX_PCT / 100 - f["loadW"]) / share for f in fs["out"]) - reserved_w)


def analyze(racks: List[Dict[str, Any]], devices: List[Dict[str, Any]], now: dt.datetime,
            reservations: Optional[List[Dict[str, Any]]] = None, today: Optional[dt.date] = None) -> List[Dict[str, Any]]:
    by_rack: Dict[Optional[int], List[Dict[str, Any]]] = {}
    for d in devices:
        by_rack.setdefault(d["rackId"], []).append(d)
    res_by: Dict[Optional[int], List[Dict[str, Any]]] = {}
    for r in reservations or ():
        res_by.setdefault(r["rackId"], []).append(r)
    return [analyze_rack(r, by_rack.get(r["id"], []), now, res_by.get(r["id"], ()), today) for r in racks]


def _reject_reason(r: Dict[str, Any], w: int, kg: Optional[float]) -> Optional[str]:
    """Why a rack with enough U still cannot take the new server (power is already known to be graded)."""
    # freeW is per branch, worst case (2n: a lost branch hands its A+B load over), so it also covers A/B redundancy
    if r["freeW"] <= w:
        return "Vượt điện"
    if r.get("maxKg") and not r["missingWeight"] and kg is not None and r["weightKg"] + r["reservedKg"] + kg >= r["maxKg"]:
        return "Quá tải sàn"
    return None


def fit(results: List[Dict[str, Any]], u_needed: int, w_needed: int, kg_needed: Optional[float] = None) -> Dict[str, List[Dict[str, Any]]]:
    """Racks that take u_needed free U in a row (after active reservations) and stay under FIT_MAX_PCT power; racks with room but
    without power data (no kW, or a device of unknown power) are listed apart — never counted as fitting (Gate 1 F3); racks with
    position errors go to fixFirst; racks with room that fail on power / A-B redundancy / floor load go to rejected."""
    ok, unknown, fix, rejected = [], [], [], []
    for r in results:
        largest = r["largestFreeAfter"]
        if largest < u_needed:
            continue
        item = {"rackId": r["id"], "name": r["name"], "location": r.get("location"), "siteCode": r.get("siteCode"), "largestFree": largest}
        if r["errors"]:                       # position errors make the free space untrustworthy: fix them first
            fix.append({**item, "errors": [error_text(e) for e in r["errors"]]})
            continue
        if r["powerStatus"] != "ok":
            unknown.append({**item, "reason": "Chưa khai kW dùng được" if r["powerStatus"] == "none"
                            else f"{r['missingPower']} thiết bị chưa rõ công suất"})
            continue
        why = _reject_reason(r, w_needed, kg_needed)
        if why:
            rejected.append({"rackId": r["id"], "name": r["name"], "siteCode": r.get("siteCode"), "reason": why})
            continue
        note = (f"Chưa kiểm tải sàn: thiếu kg của {r['missingWeight']} thiết bị"
                if kg_needed is not None and r.get("maxKg") and r["missingWeight"] else None)   # Gate 2 F7: fits, but kg was not checked
        ok.append({**item, "headroomW": r["freeW"] - w_needed, **({"note": note} if note else {})})
    ok.sort(key=lambda x: -x["headroomW"])
    return {"fit": ok, "unknownPower": unknown, "fixFirst": fix, "rejected": rejected}


def elevation(rack: Dict[str, Any], face: str) -> Dict[str, Any]:
    """Drawing data of one face: rows from the top U down; a block sits on its highest U with `span` rows, the U below it are
    `covered`. Whatever cannot be drawn (overlap, no position) goes to `extra` as text; 0 U items and power-only holds are
    not errors and go to `noU`."""
    u_count = rack["uCount"]
    shown = [d for d in rack["devices"] if not d.get("passive")] + [d for d in rack["devices"] if d.get("passive")]
    shown += [{**r, "uid": f"r{r['id']}", "name": f"Giữ chỗ: {r.get('project') or r.get('holder') or ''}".strip(), "reservation": True}
              for r in rack.get("reservations", ()) if r["active"]]
    rows = {u: {"u": u, "block": None, "covered": False} for u in range(u_count, 0, -1)}
    extra, no_u, taken = [], [], set()
    for d in shown:
        s, h = d.get("uStart"), d.get("uHeight")
        if h is not None and h <= 0:
            no_u.append(d["name"] + (" (chỉ giữ điện)" if d.get("reservation") else ""))
        elif s is None or h is None:
            extra.append(f"{d['name']}: chưa có vị trí")
        elif _face(d) in (face, "full"):
            lo, hi = max(s, 1), min(s + h - 1, u_count)
            us = set(range(lo, hi + 1))
            if not us:
                extra.append(f"{d['name']}: ngoài rack")
            elif us & taken:
                extra.append(f"{d['name']}: chồng U{lo}–{hi}" if hi > lo else f"{d['name']}: chồng U{lo}")
            else:
                taken |= us
                kind = ("reservation" if d.get("reservation") else "body" if _face(d) == "full" and face == "rear"
                        else ("blank" if d["kind"] == "blank" else "passive") if d.get("passive") and d["kind"] not in DRAW_AS else "device")
                rows[hi]["block"] = {"uid": d["uid"], "name": d["name"], "kind": kind, "span": hi - lo + 1}
                for u in range(lo, hi):
                    rows[u]["covered"] = True
    return {"rows": list(rows.values()), "extra": extra, "noU": no_u}
