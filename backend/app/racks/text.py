"""Plain-text labels of rack data shared by the PDF and the Excel (the web page has its own HTML version)."""
import datetime as dt
import re
from typing import Any, Dict, Optional


FACES = ("front", "rear", "full")
FEED_NAMES = ("A", "B")
FEED_MODES = ("2n", "shared")
FEED_CHOICES = ("A", "B", "AB")
FACE_TEXT = {"front": "Trước", "rear": "Sau", "full": "Cả thân"}
KIND_TEXT = {"patch_panel": "Patch Panel", "odf": "ODF", "cable_mgmt": "Quản lý cáp", "blank": "Tấm che", "shelf": "Khay", "pdu": "PDU",
             "disk_shelf": "Diskshelf", "partner": "Thiết bị đối tác", "other": "Khác"}
DEFAULT_FACE = {"patch_panel": "rear", "odf": "rear", "cable_mgmt": "rear", "blank": "front", "shelf": "full", "pdu": "rear", "disk_shelf": "full", "partner": "full", "other": "full"}
DRAW_AS = {"disk_shelf": "storage", "partner": "other"}                 # passive kinds drawn as a device type


_U_HINT = ((re.compile(r"\bR6\d{2,3}", re.I), 1), (re.compile(r"\bR7\d{2,3}", re.I), 2))


def u_hint(model: str) -> Optional[int]:
    """Dell PowerEdge rack naming: R6xx = 1U, R7xx = 2U; anything else (blades, modular, XR, C-series) has no safe guess."""
    return next((u for rx, u in _U_HINT if rx.search(model or "")), None)


def kind_text(d: Dict[str, Any]) -> str:
    """Type column of a device row: the passive item's kind, else the DC list category."""
    return KIND_TEXT.get(d["kind"], d["kind"]) if d.get("passive") else d.get("categoryLabel") or d.get("category") or ""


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


NO_DATA_TEXT = "Chưa đủ dữ liệu"


def rack_why(errors: list, measures: list) -> str:
    """Why a rack is not green: its position errors first, else the measure(s) [(name, %)] that set its level."""
    if errors:
        e = errors[0]
        first = f"2 thiết bị chồng U{e['u']}" if e["kind"] == "overlap" else e["text"]
        return first + (f" và {len(errors) - 1} lỗi vị trí khác" if len(errors) > 1 else "")
    from .. import pdf_kit
    return ", ".join(f"{name} {pdf_kit.vn(pct, 1)} %" for name, pct in measures)


def overall(d: Dict[str, Any]) -> tuple:
    """(tone, word) of the whole report: the worst rack, but never "AN TOÀN" while a rack lacks data (D6)."""
    from ..shared.levels import LEVEL_TEXT
    if d["worst"] == "ok" and any(r["gap"] for r in d["racks"]):
        return "na", NO_DATA_TEXT
    return d["worst"], LEVEL_TEXT[d["worst"]]


def level_mark(r: Dict[str, Any]) -> str:
    """PDF pill of a rack: the same label as the web page (levelText / levelTone of calc.analyze_rack)."""
    from .. import pdf_kit
    return pdf_kit.status_pill({"text": r["levelText"], "cls": r["levelTone"]})


def miss_text(value: str, missing: int) -> str:
    """"1.706 (thiếu 2)": a sum that leaves out `missing` devices must say so (Gate 2 F5)."""
    return f"{value} (thiếu {missing})" if missing else value


def btu_text(r: Dict[str, Any]) -> str:
    from .. import pdf_kit
    return miss_text(pdf_kit.vn(r["btuH"]), r["btuMissing"])


def kg_text(r: Dict[str, Any]) -> str:
    from .. import pdf_kit
    return miss_text(pdf_kit.vn(r["weightKg"], 0), r["missingWeight"])


def feed_text(d: Dict[str, Any]) -> str:
    """Branch of a device row: A / B / A+B, "—" when not declared."""
    return {"A": "A", "B": "B", "AB": "A+B"}.get(d.get("feed") or "", "—")


def date_text(v: Any) -> str:
    """dd/mm/yyyy of a date (the report dict) or its ISO string (the same dict after JSON)."""
    from .. import pdf_kit
    return pdf_kit.short_date(v and str(v))


def hold_u_text(h: Dict[str, Any]) -> str:
    return u_text(h) if h["uHeight"] else "Chỉ giữ điện"


def slot_text(d: Dict[str, Any]) -> str:
    """U range · face of a placed device or a hold, as the web shows it (Giữ chỗ, Thiết bị); a power-only hold has no U."""
    if d.get("hold") and not d.get("uHeight"):
        return hold_u_text(d)
    return f"{u_text(d)} · {FACE_TEXT.get(d.get('face') or 'full', '—')}"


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


def site_suffix(d: Dict[str, Any]) -> str:
    """File name part of a report cut to one site."""
    s = d["site"]
    return "" if not s else f"_{s['code']}" if s["code"] else "_chua_gan_site"


def place_text(r: Dict[str, Any]) -> str:
    """Where a rack stands: site · cage · row · column, else the free-text location."""
    if r.get("cageId"):
        return " · ".join(filter(None, [r.get("siteCode"), r.get("cageName"), f"Hàng {r['gridRow']} · Cột {r['gridCol']}"]))
    return " · ".join(filter(None, [r.get("siteCode"), r.get("location")])) or "—"


EXPIRING_DAYS = 7                                  # a hold ending within this many days is "expiring" (KPI + Inbox)


def kpis(data: Dict[str, Any]) -> Dict[str, Any]:
    racks = data["racks"]
    held = [h for r in racks for h in r["reservations"]]
    soon = data["today"] + dt.timedelta(days=EXPIRING_DAYS)
    partners = [x for r in racks for x in r["devices"] if x.get("kind") == "partner"]
    # unplaced / omeMissing describe the whole organisation: None when the report is cut to one site
    return {"racks": len(racks), "freeU": sum(r["uCount"] - r["usedU"] for r in racks),
            "usedU": sum(r["usedU"] for r in racks), "totalU": sum(r["uCount"] for r in racks),
            "totalW": sum(r["totalW"] for r in racks), "btuH": sum(r["btuH"] for r in racks),
            "powerMissing": sum(r["missingPower"] for r in racks),
            "high": sum(1 for r in racks if r["level"] != "ok"),
            "unplaced": None if data["unplaced"] is None else sum(data["unplaced"].values()),
            "omeMissing": None if data["omeMissing"] is None else len(data["omeMissing"]),
            "strandedW": sum(r["strandedW"] or 0 for r in racks), "strandedU": sum(r["strandedU"] or 0 for r in racks),
            "hwFaults": sum(len(r["hw"]["faults"]) for r in racks),
            "partners": len(partners), "partnerU": sum(x["uHeight"] for x in partners), "partnerW": sum(x["powerW"] for x in partners),
            "partnerNoPower": sum(x["declaredW"] is None for x in partners),
            "reservations": sum(h["active"] for h in held), "expiring": sum(h["until"] <= soon for h in held)}


def partner_text(k: Dict[str, Any]) -> str:
    """Third-party share of the rack numbers (empty when there is none): these devices are not in the HSC device list."""
    from .. import pdf_kit
    vn = pdf_kit.vn
    return f"Số theo tủ gồm {vn(k['partners'])} thiết bị đối tác ({vn(k['partnerU'])} U, {vn(k['partnerW'])} W), không có trong danh mục thiết bị." if k["partners"] else ""


UNASSIGNED_AREA = "Chưa xếp khu vực"
FLOOR_STRIP_COLS = 15                              # a wider area is cut into strips of this many columns (one table each)
REDUNDANCY_TEXT = {"ok": "Đủ dự phòng", "overload": "Mất một nhánh sẽ quá tải", "insufficient": "Chưa đủ dữ liệu"}


def feeds_text(r: Dict[str, Any]) -> str:
    """"A 45,0 % · B 52,3 %" of the power branches (empty when the rack has none)."""
    from .. import pdf_kit
    return " · ".join(f"{f['name']} " + (f"{pdf_kit.vn(f['pct'], 1)} %" if f["pct"] is not None else "—") for f in r["feedsOut"])


def redundancy_text(r: Dict[str, Any]) -> str:
    red = r.get("redundancy")
    if not red:
        return "—"
    notes = [f"{r['feedUnknown']} thiết bị chưa khai nhánh"] if r["feedUnknown"] else []
    notes += [f"{len(red['singleFeed'])} thiết bị chỉ một nhánh"] if red["singleFeed"] else []
    return REDUNDANCY_TEXT[red["status"]] + (f" ({'; '.join(notes)})" if notes else "")   # C-32: never a bare "ok"


def area_summary(data: Dict[str, Any]) -> list:
    """One row per area (cage), racks outside any cage last: counts and sums of the already computed rack numbers."""
    cages = {c["id"]: c for c in data["cages"]}
    groups: Dict[Any, list] = {}
    for r in data["racks"]:
        groups.setdefault(r["cageId"] if r["cageId"] in cages else None, []).append(r)
    out = []
    for key in sorted(groups, key=lambda k: (k is None, cages[k]["siteCode"] + cages[k]["name"] if k else "")):
        rs = groups[key]
        c = cages.get(key)
        out.append({"label": f"{c['siteCode']} · {c['name']}" if c else UNASSIGNED_AREA, "racks": len(rs),
                    "usedU": sum(r["usedU"] for r in rs), "uCount": sum(r["uCount"] for r in rs),
                    "kw": sum(r["totalW"] for r in rs) / 1000, "kwUsable": sum(r["powerKw"] or 0 for r in rs),
                    "btuH": sum(r["btuH"] for r in rs), "kg": sum(r["weightKg"] for r in rs),
                    "btuMissing": sum(r["btuMissing"] for r in rs), "kgMissing": sum(r["missingWeight"] for r in rs),
                    "strandedW": sum(r["strandedW"] or 0 for r in rs), "held": sum(h["active"] for r in rs for h in r["reservations"])})
    return out


def floor_grids(data: Dict[str, Any]) -> list:
    """Floor plan per area: [{title, strips: [{cols: [c…], rows: [(row, [rack|None per col])]}]}], strips ≤ FLOOR_STRIP_COLS columns."""
    by_cell = {(r["cageId"], r["gridRow"], r["gridCol"]): r for r in data["racks"] if r["cageId"]}
    out = []
    for c in data["cages"]:
        cols = list(range(1, c["cols"] + 1))
        strips = [{"cols": cs, "rows": [(row, [by_cell.get((c["id"], row, col)) for col in cs]) for row in range(1, c["rows"] + 1)]}
                  for cs in (cols[i:i + FLOOR_STRIP_COLS] for i in range(0, len(cols), FLOOR_STRIP_COLS))]
        out.append({"title": f"{c['siteCode']} · {c['name']}" + (f" ({c['room']})" if c.get("room") else ""), "strips": strips})
    return out


def floor_cell_text(r: Dict[str, Any]) -> str:
    """Plain text of one floor cell: name, level, U %, kW % (— when the power is not measurable)."""
    from .. import pdf_kit
    kw = f"{pdf_kit.vn(r['pctPower'], 0)} %" if r["pctPower"] is not None else "—"
    return f"{r['name']}\n{r['levelText']}\nU {pdf_kit.vn(r['pctU'], 0)} % · kW {kw}"


def held_rows(data: Dict[str, Any]) -> list:
    return [(r, h) for r in data["racks"] for h in r["reservations"]]
