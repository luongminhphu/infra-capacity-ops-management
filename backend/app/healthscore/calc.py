"""Health score (pure, tested with fixed events).

Components and weights (sum 100). A component whose sources are not configured / switched off is dropped and the others are
rescaled to 100 — the result says which ones were dropped.
  capacity   20  capacity, datastore, snapshot, storage
  contention 15  contention (G9c)
  config     10  config (G9a)
  lifecycle  15  lifecycle: EoGS / VMSA / certificates (G9b)
  backup     20  backup, dr (G9d)
  hardware   10  health, hardware, alarm (host / server health, G4)
  incidents  10  open incidents (G5)
Deduction of a component = its weight × min(1, Σ factor) with factor crit 0,6 · bad 0,35 · warn 0,1 per open event.
Score = 100 − Σ deductions (one decimal); level ≥ 85 AN TOÀN, ≥ 70 THEO DÕI, ≥ 50 CẢNH BÁO, else VƯỢT NGƯỠNG."""
from typing import Any, Dict, Iterable, List

COMPONENTS = (("capacity", "Capacity & storage", 20, ("capacity", "datastore", "snapshot", "storage")),
              ("contention", "Nghẽn tài nguyên", 15, ("contention",)),
              ("config", "Lệch cấu hình", 10, ("config",)),
              ("lifecycle", "Vòng đời & bảo mật", 15, ("lifecycle",)),
              ("backup", "Backup & DR", 20, ("backup", "dr")),
              ("hardware", "Phần cứng & alarm", 10, ("health", "hardware", "alarm")),
              ("incidents", "Sự cố đang mở", 10, ("incident",)))
FACTOR = {"crit": 0.6, "bad": 0.35, "warn": 0.1}
SOURCE_COMPONENT = {s: key for key, _l, _w, srcs in COMPONENTS for s in srcs}


def level_of(score: float) -> str:
    return "ok" if score >= 85 else "warn" if score >= 70 else "bad" if score >= 50 else "crit"


def score(events: Iterable[Dict[str, Any]], available: Iterable[str]) -> Dict[str, Any]:
    """events: {source, level, title, key?} of one cluster / system; available: component keys in use."""
    avail = [c for c in COMPONENTS if c[0] in set(available)]
    total_w = sum(w for _k, _l, w, _s in avail) or 1
    by: Dict[str, List[Dict[str, Any]]] = {k: [] for k, *_ in avail}
    for e in events:
        k = SOURCE_COMPONENT.get(e.get("source"))
        if k in by and e.get("level") in FACTOR:
            by[k].append(e)
    comps, deducted = [], 0.0
    for key, label, w, _srcs in avail:
        weight = w * 100.0 / total_w
        issues = sorted(by[key], key=lambda e: (-FACTOR[e["level"]], e.get("title") or ""))
        d = weight * min(1.0, sum(FACTOR[e["level"]] for e in issues))
        deducted += d
        comps.append({"key": key, "label": label, "weight": round(weight, 1), "deduction": round(d, 1), "issues": issues})
    s = round(max(0.0, 100.0 - deducted), 1)
    return {"score": s, "level": level_of(s), "components": comps,
            "dropped": [{"key": k, "label": lb} for k, lb, _w, _s in COMPONENTS if k not in set(available)]}
