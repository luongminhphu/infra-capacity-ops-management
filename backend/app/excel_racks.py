"""Excel "Rack & điện" — racks, devices with the source of each power number, position errors, OME servers missing from the DC
list; same numbers as racks.service.report (web page and PDF)."""
from typing import Any, Dict

from openpyxl import Workbook

from .excel_style import _sheet_title, _widths, _write_rows, to_bytes
from .racks.text import FACE_TEXT, NOT_IN_SITE, POWER_STATUS_TEXT, SITE_NOTE, kind_text, site_text
from .shared.levels import LEVEL_TEXT


def build_xlsx(d: Dict[str, Any]) -> bytes:
    racks, k = d["racks"], d["kpis"]
    wb = Workbook()
    ws = wb.active
    ws.title = "Rack"
    cut = d["site"] is not None                   # cut to one site: OME numbers are organisation-wide
    sub = f"{k['racks']} rack · {k['freeU']} U trống · " + (f"{site_text(d)} · {SITE_NOTE}" if cut else f"{k['omeMissing']} máy OME chưa có trong danh sách DC")
    row = _sheet_title(ws, "Rack & điện", sub, 12)
    _write_rows(ws, row, ["Rack", "Vị trí", "Số U", "U dùng", "% U", "Khối trống lớn nhất (U)", "kW dùng được", "Tổng công suất (W)",
                          "% công suất", "Công suất", "Định mức PSU (W, tham khảo)", "Mức"],
                [[r["name"], r["place"], r["uCount"], r["usedU"], r["pctU"], r["largestFree"], r["powerKw"], r["totalW"], r["pctPower"],
                  POWER_STATUS_TEXT[r["powerStatus"]] + (f" (thiếu {r['missingPower']})" if r["powerStatus"] == "insufficient" else ""),
                  r["ratedSum"], LEVEL_TEXT[r["level"]]] for r in racks])
    _widths(ws, {"A": 18, "B": 22, "C": 8, "D": 8, "E": 8, "F": 14, "G": 12, "H": 14, "I": 11, "J": 26, "K": 16, "L": 14})
    wd = wb.create_sheet("Thiết bị")
    r2 = _sheet_title(wd, "Thiết bị theo rack", "Nguồn số: Khai tay > Đo qua OME (đỉnh nếu cửa sổ ≤ 35 ngày, ngoài ra trung bình) > Chưa có; thiết bị thụ động 0 W", 12)
    _write_rows(wd, r2, ["Rack", "Thiết bị", "Loại", "U", "Mặt", "Cao (U)", "Công suất (W)", "Nguồn số", "Hiện tại (W)", "Trung bình (W)", "Đỉnh (W)", "Ghi chú"],
                [[r["name"], x["name"], kind_text(x), x["uText"], FACE_TEXT[x["face"]], x.get("uHeight"), x["powerW"], x["powerSourceText"], x.get("currentW"),
                  x.get("avgW"), x.get("peakW"), x.get("note")] for r in racks for x in sorted(r["devices"], key=lambda x: x.get("uStart") or 0)])
    _widths(wd, {"A": 18, "B": 28, "C": 14, "D": 10, "E": 9, "F": 8, "G": 13, "H": 34, "I": 12, "J": 14, "K": 10, "L": 34})
    we = wb.create_sheet("Lỗi vị trí")
    r3 = _sheet_title(we, "Lỗi vị trí", "Chồng U, vượt rack, thiết bị chưa có U", 2)
    _write_rows(we, r3, ["Rack", "Lỗi"], [[r["name"], e["text"]] for r in racks for e in r["errors"]])
    _widths(we, {"A": 18, "B": 60})
    wm = wb.create_sheet("Máy OME chưa có")
    r4 = _sheet_title(wm, "Máy OME chưa có trong danh sách thiết bị DC", "Ghép theo service tag", 5)
    _write_rows(wm, r4, ["Máy", "Service tag", "Model", "iDRAC", "Nguồn OME"],
                [[m["name"], m["serviceTag"], m["model"], m["idracIp"], m["sourceKey"]] for m in d["omeMissing"] or []] or ([[NOT_IN_SITE]] if cut else []))
    _widths(wm, {"A": 28, "B": 14, "C": 22, "D": 16, "E": 18})
    return to_bytes(wb)
