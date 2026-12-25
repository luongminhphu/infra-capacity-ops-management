"""Khôi phục & DR levels (pure, tested).

  VCSA:      health red → VƯỢT NGƯỠNG, yellow / orange → THEO DÕI; no enabled schedule, last job failed or no success for
             > 7 days → CẢNH BÁO; not readable → không xác định (shown, not alerted)
  images:    newest restorable image per client = newest with an unexpired copy; immutable when one unexpired copy is on a
             WORM storage unit
  systems:   criticality 1–2 without an immutable copy for every protected VM → CẢNH BÁO; criticality 1–2 never drilled or
             last drill > 365 days or failed → CẢNH BÁO; last drill passed only in part → THEO DÕI
  RPO:       hours per criticality "24,24,48,168" (Cài đặt → Backup); a VM of no system keeps the global target"""
import datetime as dt
from typing import Any, Dict, List, Optional

VCSA_MAX_AGE = dt.timedelta(days=7)
DRILL_DAYS = 365
CRITICAL = (1, 2)
RANK = {"crit": 0, "bad": 1, "warn": 2, "ok": 3, "na": 4}


def worst(levels: List[str]) -> str:
    return min(levels, key=lambda lv: RANK[lv]) if levels else "ok"


def parse_rpo(text: str) -> Dict[int, float]:
    """"24,24,48,168" → {1: 24, 2: 24, 3: 48, 4: 168}; missing / bad parts fall back to the default."""
    default = (24.0, 24.0, 48.0, 168.0)
    parts = [p.strip().replace(",", ".") for p in str(text or "").split(",")]
    out = {}
    for i in range(4):
        try:
            v = float(parts[i])
            out[i + 1] = v if 1 <= v <= 24 * 90 else default[i]
        except (IndexError, ValueError):
            out[i + 1] = default[i]
    return out


def vcsa(state: Dict[str, Any], now: dt.datetime) -> Dict[str, Any]:
    if state.get("error"):
        return {"level": "na", "reasons": [state["error"]]}
    lv, why = [], []
    for k, v in (state.get("health") or {}).items():
        if v == "red":
            lv.append("crit")
            why.append(f"{k}: đỏ")
        elif v in ("yellow", "orange"):
            lv.append("warn")
            why.append(f"{k}: {'vàng' if v == 'yellow' else 'cam'}")
    if not state.get("schedules"):
        lv.append("bad")
        why.append("chưa có lịch backup VCSA")
    else:
        if state.get("lastJobStatus") and state["lastJobStatus"] != "SUCCEEDED":
            lv.append("bad")
            why.append(f"lần backup gần nhất lỗi{': ' + state['lastJobMessage'] if state.get('lastJobMessage') else ''}")
        ok = state.get("lastSuccessAt")
        if ok is None or now - ok > VCSA_MAX_AGE:
            lv.append("bad")
            why.append("không có bản backup VCSA thành công trong 7 ngày")
    return {"level": worst(lv), "reasons": why}


def live_copies(im: Dict[str, Any], now: dt.datetime) -> List[Dict[str, Any]]:
    """Copies of a catalog image still restorable at `now` (no expiration = kept)."""
    return [c for c in im.get("copies") or [] if c.get("expiration") is None or c["expiration"] > now]


def newest_restorable(images: List[Dict[str, Any]], worm_units: set, now: dt.datetime) -> Dict[str, Dict[str, Any]]:
    """{clientKey: {client, policy, lastBackupAt, expiresAt, copies, immutable}} from catalog images."""
    out: Dict[str, Dict[str, Any]] = {}
    immutable: Dict[str, bool] = {}
    for im in sorted(images, key=lambda i: i["backupTime"], reverse=True):
        live = live_copies(im, now)
        if not live or not im.get("clientKey"):
            continue
        k = im["clientKey"]
        immutable[k] = immutable.get(k, False) or any(c.get("storageUnit") in worm_units for c in live)
        if k not in out:
            out[k] = {"client": im["client"], "policy": im.get("policy"), "lastBackupAt": im["backupTime"],
                      "expiresAt": max((c["expiration"] for c in live if c.get("expiration")), default=None), "copies": len(live)}
    for k, v in out.items():
        v["immutable"] = immutable[k]
    return out


def drill(criticality: int, last: Optional[dt.date], today: dt.date, result: str = "ok") -> Dict[str, Any]:
    if criticality not in CRITICAL:
        return {"level": "ok", "reason": None}
    if last is None:
        return {"level": "bad", "reason": "hệ thống mức 1–2 chưa diễn tập khôi phục"}
    days = (today - last).days
    if days > DRILL_DAYS:
        return {"level": "bad", "reason": f"diễn tập gần nhất cách đây {days} ngày (> 12 tháng)"}
    if result == "failed":
        return {"level": "bad", "reason": "lần diễn tập gần nhất không đạt"}
    if result == "partial":
        return {"level": "warn", "reason": "lần diễn tập gần nhất chỉ đạt một phần"}
    return {"level": "ok", "reason": None}


def drill_credit(criticality: int, last: Optional[dt.date], result: Optional[str], today: dt.date) -> Optional[float]:
    """Credit of the last drill for scoring: inside DRILL_DAYS ok 1 / partial 0.5 / else 0; none or too old → 0 for
    criticality 1–2, None (not applicable) otherwise."""
    if last is not None and (today - last).days <= DRILL_DAYS:
        return {"ok": 1.0, "partial": 0.5}.get(result or "", 0.0)
    return 0.0 if criticality in CRITICAL else None


def drill_due(criticality: int, last: Optional[dt.date], today: dt.date, result: str = "ok") -> Optional[dt.date]:
    """Date the next drill is due (criticality 1–2 only): never drilled → today (already late), else last + DRILL_DAYS;
    a failed drill is due again from its own day. `drill()` of a passed one is bad exactly when this is before today."""
    if criticality not in CRITICAL:
        return None
    if last is None:
        return today
    return last if result == "failed" else last + dt.timedelta(days=DRILL_DAYS)


def immutable(criticality: int, protected: int, immutable_n: int) -> Dict[str, Any]:
    if criticality not in CRITICAL or protected == 0 or immutable_n >= protected:
        return {"level": "ok", "reason": None}
    return {"level": "bad", "reason": f"{protected - immutable_n}/{protected} VM có backup nhưng không có bản trên storage immutable (WORM)"}


# ---------------------------------------------------------------- restore points of one client (backup_image rows)
def _gb(kb: Optional[float]) -> float:
    return round((kb or 0) / 1024 ** 2, 2)


def restore_points(images: List[Dict[str, Any]], chain_since: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """Restore points of one client from its catalog images (pure, one pass per policy). Each image is a point; restoring
    it needs a chain inside its policy: back through differential incrementals, a cumulative one jumps to the FULL before
    it, a FULL ends the chain. No FULL left → not restorable. An `expired` image (simulation only: the catalog lists live
    images) is no point itself and breaks every chain that needs it. The list of images of each chain is returned only
    for points from `chain_since` on (the page shows the chains of the last weeks).
    images: {backupTime, kind FULL|INCR|OTHER, cumulative, kbytes, policy, schedule, expiresAt, expired}."""
    by_policy: Dict[Any, List[Dict[str, Any]]] = {}
    for im in sorted(images, key=lambda x: x["backupTime"]):
        by_policy.setdefault(im.get("policy"), []).append(im)
    points = []
    for seq in by_policy.values():
        link: List[Optional[int]] = []                       # previous image of the chain, None = chain starts here
        cnt, read, ok = [], [], []
        prev_full = prev = None
        for i, im in enumerate(seq):
            gb = _gb(im.get("kbytes"))
            b = (prev_full if im.get("cumulative") else prev) if im["kind"] == "INCR" else None
            link.append(b)
            cnt.append(1 + (cnt[b] if b is not None else 0))
            read.append(round(gb + (read[b] if b is not None else 0), 2))
            ok.append(not im.get("expired") and (im["kind"] == "FULL" or (b is not None and ok[b])))
            if im["kind"] == "FULL":
                prev_full = i
            if im["kind"] in ("FULL", "INCR"):
                prev = i
            if im.get("expired"):
                continue
            p = {"at": im["backupTime"], "policy": im.get("policy"), "schedule": im.get("schedule"), "kind": im["kind"],
                 "cumulative": bool(im.get("cumulative")), "sizeGB": gb, "expiresAt": im.get("expiresAt"),
                 "restorable": ok[i], "images": cnt[i], "readGB": read[i]}
            if chain_since is None or im["backupTime"] >= chain_since:
                chain, j = [], i
                while j is not None:
                    c = seq[j]
                    chain.append({"at": c["backupTime"], "kind": c["kind"], "schedule": c.get("schedule"), "sizeGB": _gb(c.get("kbytes"))})
                    j = link[j]
                p["chain"] = chain[::-1]
            points.append(p)
    points.sort(key=lambda p: p["at"], reverse=True)
    fulls = [p for p in points if p["kind"] == "FULL"]
    incrs = [p for p in points if p["kind"] == "INCR"]
    return {"points": points, "summary": {
        "points": len(points), "restorable": sum(1 for p in points if p["restorable"]),
        "fulls": len(fulls), "incrementals": len(incrs),
        "newest": points[0]["at"] if points else None, "oldest": points[-1]["at"] if points else None,
        "storedGB": round(sum(p["sizeGB"] for p in points), 2),
        "lastFullGB": fulls[0]["sizeGB"] if fulls else None,
        "avgIncrGB": round(sum(p["sizeGB"] for p in incrs) / len(incrs), 2) if incrs else None,
        "maxReadGB": max((p["readGB"] for p in points if p["restorable"]), default=None)}}
