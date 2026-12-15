"""Plain-text labels of rack data shared by the PDF and the Excel (the web page has its own HTML version)."""
from typing import Any, Dict

FACES = ("front", "rear", "full")
FACE_TEXT = {"front": "Trước", "rear": "Sau", "full": "Cả thân"}
KIND_TEXT = {"patch_panel": "Patch Panel", "odf": "ODF", "cable_mgmt": "Quản lý cáp", "blank": "Tấm che", "shelf": "Khay", "other": "Khác"}
DEFAULT_FACE = {"patch_panel": "rear", "odf": "rear", "cable_mgmt": "rear", "blank": "front", "shelf": "full", "other": "full"}



def kind_text(d: Dict[str, Any]) -> str:
    """Type column of a device row: the passive item's kind, else the DC list category."""
    return KIND_TEXT.get(d["kind"], d["kind"]) if d.get("passive") else d.get("category") or ""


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
    if src == "passive":
        return "Thụ động"
    return "Chưa có"


def u_text(d: Dict[str, Any]) -> str:
    s, h = d.get("uStart"), d.get("uHeight")
    if s is None or h is None:
        return "—"
    return f"U{s}" if h <= 1 else f"U{s}–{s + h - 1}"


NOT_IN_SITE = "Không thuộc site nào — xem báo cáo Tất cả"
SITE_NOTE = "Máy OME chưa có trong DC và thiết bị chưa đặt rack không tính theo site — xem báo cáo Tất cả"


def site_text(d: Dict[str, Any]) -> str:
    """Cover line of a report cut to one site (empty for the full report)."""
    s = d.get("site")
    return f"Site: {s['code']} — {s['name']}" if s and s["code"] else f"Site: {s['name']}" if s else ""


def place_text(r: Dict[str, Any]) -> str:
    """Where a rack stands: site · cage · row · column, else the free-text location."""
    if r.get("cageId"):
        return " · ".join(filter(None, [r.get("siteCode"), r.get("cageName"), f"Hàng {r['gridRow']} · Cột {r['gridCol']}"]))
    return " · ".join(filter(None, [r.get("siteCode"), r.get("location")])) or "—"


def kpis(data: Dict[str, Any]) -> Dict[str, Any]:
    racks = data["racks"]
    # unplaced / omeMissing describe the whole organisation: None when the report is cut to one site
    return {"racks": len(racks), "freeU": sum(r["uCount"] - r["usedU"] for r in racks),
            "high": sum(1 for r in racks if r["level"] != "ok"),
            "unplaced": None if data["unplaced"] is None else sum(data["unplaced"].values()),
            "omeMissing": None if data["omeMissing"] is None else len(data["omeMissing"])}
