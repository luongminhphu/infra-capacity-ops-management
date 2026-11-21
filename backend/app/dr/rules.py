"""Khôi phục & DR levels (pure, tested).

  VCSA:      health red → VƯỢT NGƯỠNG, yellow / orange → THEO DÕI; no enabled schedule, last job failed or no success for
             > 7 days → CẢNH BÁO; not readable → không xác định (shown, not alerted)
  images:    newest restorable image per client = newest with an unexpired copy; immutable when one unexpired copy is on a
             WORM storage unit
  systems:   criticality 1–2 without an immutable copy for every protected VM → CẢNH BÁO; criticality 1–2 never drilled or
             last drill > 365 days → CẢNH BÁO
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


def newest_restorable(images: List[Dict[str, Any]], worm_units: set, now: dt.datetime) -> Dict[str, Dict[str, Any]]:
    """{clientKey: {client, policy, lastBackupAt, expiresAt, copies, immutable}} from catalog images."""
    out: Dict[str, Dict[str, Any]] = {}
    immutable: Dict[str, bool] = {}
    for im in sorted(images, key=lambda i: i["backupTime"], reverse=True):
        live = [c for c in im["copies"] if c.get("expiration") is None or c["expiration"] > now]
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


def drill(criticality: int, last: Optional[dt.date], today: dt.date) -> Dict[str, Any]:
    if criticality not in CRITICAL:
        return {"level": "ok", "reason": None}
    if last is None:
        return {"level": "bad", "reason": "hệ thống mức 1–2 chưa diễn tập khôi phục"}
    days = (today - last).days
    if days > DRILL_DAYS:
        return {"level": "bad", "reason": f"diễn tập gần nhất cách đây {days} ngày (> 12 tháng)"}
    return {"level": "ok", "reason": None}


def immutable(criticality: int, protected: int, immutable_n: int) -> Dict[str, Any]:
    if criticality not in CRITICAL or protected == 0 or immutable_n >= protected:
        return {"level": "ok", "reason": None}
    return {"level": "bad", "reason": f"{protected - immutable_n}/{protected} VM có backup nhưng không có bản trên storage immutable (WORM)"}
