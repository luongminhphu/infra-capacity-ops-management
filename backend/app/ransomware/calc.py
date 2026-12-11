"""Ransomware readiness score of one system (pure, tested).

Two groups (weights sum 100): Khôi phục = worm 25 + rpo 20 + drill 15, Chống lây = sophos 20 + patch 10 + ssh 10.
A component input is {"state": "na", "reason"} (dropped, weights rescaled inside the group), {"state": "unmeasured", "reason"}
(no data: never rescaled, never raises the score) or {"state": "measured", "passed", "total", "items"} with p = passed / total.
Group score = 100 × Σ w·p / Σ w; a group with an unmeasured component, with nothing left after `na`, or with < MIN_MEASURED of its
FULL weight measured (so `na` cannot shrink the denominator) has no score.
Overall = same formula over all components; level = worse of the group levels; any group without a score → no overall score."""
from typing import Any, Dict, List, Optional

from ..healthscore.calc import level_of
from ..shared.levels import worst

GROUPS = (("recover", "Khôi phục", (("worm", "Backup bất biến (WORM)", 25), ("rpo", "Đạt RPO", 20), ("drill", "Diễn tập khôi phục", 15))),
          ("prevent", "Chống lây", (("sophos", "Sophos khoẻ", 20), ("patch", "Agent vá (PMP)", 10), ("ssh", "SSH / Shell tắt trên host", 10))))
MIN_MEASURED = 0.6
NO_OBJECTS = "Không có đối tượng để đo"


def na(reason: str) -> Dict[str, Any]:
    return {"state": "na", "reason": reason}


def unmeasured(reason: str) -> Dict[str, Any]:
    return {"state": "unmeasured", "reason": reason}


def measured(passed: float, total: float, items: Optional[List[Any]] = None) -> Dict[str, Any]:
    return {"state": "measured", "passed": passed, "total": total, "items": items or []}


def covered(passed: float, total: int, excluded: int, items: List[Any], what: str) -> Dict[str, Any]:
    """Measured component, unless the objects left out for missing data are too many (total / (total + excluded) < MIN_MEASURED)."""
    if total + excluded and total / (total + excluded) < MIN_MEASURED:
        return unmeasured(f"Chỉ đo được {total} / {total + excluded} {what}")
    return measured(passed, total, items)


def drill_component(credit: Optional[float]) -> Dict[str, Any]:
    """credit from dr.rules.drill_credit: None → not applicable."""
    return na("Mức quan trọng 3+ chưa diễn tập") if credit is None else measured(credit, 1)


def _norm(c: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    c = c or unmeasured("Chưa có dữ liệu")
    if c.get("state") == "measured" and not c.get("total"):
        return unmeasured(NO_OBJECTS)
    return c


def score(components: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    comps, groups, miss = [], [], []
    for gkey, glabel, defs in GROUPS:
        rows = []
        for key, label, w in defs:
            c = _norm(components.get(key))
            p = c["passed"] / c["total"] if c["state"] == "measured" else None
            rows.append({"key": key, "label": label, "group": gkey, "weight": w, "state": c["state"], "p": p,
                         "points": None if p is None else p * w, "items": c.get("items") or [],
                         **({"reason": c["reason"]} if c.get("reason") else {})})
        live = [r for r in rows if r["state"] != "na"]
        total_w = sum(r["weight"] for r in live)
        done = [r for r in live if r["state"] == "measured"]
        done_w = sum(r["weight"] for r in done)
        s = None
        if total_w and len(done) == len(live) and done_w / sum(w for _k, _l, w in defs) >= MIN_MEASURED:
            s = round(100 * sum(r["points"] for r in done) / done_w, 1)
        groups.append({"key": gkey, "label": glabel, "score": s, "level": None if s is None else level_of(s),
                       "measuredWeight": done_w, "weight": total_w})
        miss += [{"key": r["key"], "label": r["label"], "reason": r.get("reason")} for r in live if r["state"] == "unmeasured"]
        comps += rows
    live = [r for r in comps if r["state"] != "na"]
    done = [r for r in live if r["state"] == "measured"]
    out, lvl = None, None
    if groups and all(g["score"] is not None for g in groups):
        out = round(100 * sum(r["p"] * r["weight"] for r in done) / sum(r["weight"] for r in done), 1)
        lvl = worst(*(g["level"] for g in groups))
    for r in comps:                                   # rounded for display only, after every sum
        r["points"] = None if r["points"] is None else round(r["points"], 2)
        r["p"] = None if r["p"] is None else round(r["p"], 4)
    return {"groups": groups, "components": comps, "score": out, "level": lvl,
            "coverage": {"measured": len(done), "applicable": len(live)}, "unmeasured": miss}
