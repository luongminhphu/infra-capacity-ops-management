"""Plain-text labels of rack data shared by the PDF and the Excel (the web page has its own HTML version)."""
from typing import Any, Dict

POWER_STATUS_TEXT = {"ok": "Đủ dữ liệu", "insufficient": "Chưa đủ dữ liệu", "none": "Chưa khai kW"}


def power_source_text(d: Dict[str, Any]) -> str:
    src = d.get("powerSource")
    if src == "declared":
        return "Khai tay"
    if src == "measured":
        if d.get("powerBasis") == "peak":
            since = d.get("sinceDate")
            return f"Đo qua OME (đỉnh từ {since})" if since else "Đo qua OME (đỉnh)"
        return "Đo qua OME (trung bình)"
    return "Chưa có"


def u_text(d: Dict[str, Any]) -> str:
    s, h = d.get("uStart"), d.get("uHeight")
    if s is None or h is None:
        return "—"
    return f"U{s}" if h <= 1 else f"U{s}–{s + h - 1}"


def kpis(data: Dict[str, Any]) -> Dict[str, int]:
    racks = data["racks"]
    return {"racks": len(racks), "freeU": sum(r["uCount"] - r["usedU"] for r in racks),
            "high": sum(1 for r in racks if r["level"] != "ok"), "unplaced": sum(data["unplaced"].values()),
            "omeMissing": len(data["omeMissing"])}
