"""Excel "Rack & điện" — racks, devices with the source of each power number, position errors, OME servers missing from the DC
list; same numbers as racks.service.report (web page and PDF)."""
from typing import Any, Dict

from openpyxl import Workbook
from openpyxl.utils import get_column_letter

from .documents.service import frame
from .excel_style import _sheet_title, _widths, _write_rows, to_bytes
from .racks.text import (FACE_TEXT, NOT_IN_SITE, POWER_STATUS_TEXT, SITE_NOTE, area_summary, btu_text, date_text, feed_text, feeds_text, floor_cell_text,
                         floor_grids, held_rows, hold_u_text, kind_text, kg_text, miss_text, redundancy_text, site_text)


def build_xlsx(d: Dict[str, Any]) -> bytes:
    racks, k = d["racks"], d["kpis"]
    wb = Workbook()
    ws = wb.active
    ws.title = "Rack"
    cut = d["site"] is not None                   # cut to one site: OME numbers are organisation-wide
    sub = f"{k['racks']} rack · {k['freeU']} U trống · " + (f"{site_text(d)} · {SITE_NOTE}" if cut else f"{k['omeMissing']} máy OME chưa có trong danh sách DC")
    row = _sheet_title(ws, "Rack & điện", sub, 17)
    _write_rows(ws, row, ["Rack", "Vị trí", "Số U", "U dùng", "% U", "Khối trống lớn nhất (U)", "kW dùng được", "Tổng công suất (W)",
                          "% công suất", "Công suất", "Định mức PSU (W, tham khảo)", "Mức", "Nhánh điện (% tải)", "Dự phòng A/B", "BTU/h", "kg", "Lý do"],
                [[r["name"], r["place"], r["uCount"], r["usedU"], r["pctU"], r["largestFree"], r["powerKw"], r["totalW"], r["pctPower"],
                  POWER_STATUS_TEXT[r["powerStatus"]] + (f" (thiếu {r['missingPower']})" if r["powerStatus"] == "insufficient" else ""),
                  r["ratedSum"], r["levelText"], feeds_text(r) or None, redundancy_text(r), btu_text(r), kg_text(r), r["why"] or None] for r in racks])
    _widths(ws, {"A": 18, "B": 22, "C": 8, "D": 8, "E": 8, "F": 14, "G": 12, "H": 14, "I": 11, "J": 26, "K": 16, "L": 18, "M": 24, "N": 22, "O": 10, "P": 10, "Q": 32})
    wd = wb.create_sheet("Thiết bị")
    r2 = _sheet_title(wd, "Thiết bị theo rack", "Nguồn số: Khai tay > Đo qua OME (đỉnh nếu cửa sổ ≤ 35 ngày, ngoài ra trung bình) > Chưa có; thiết bị thụ động không khai công suất tính 0 W", 13)
    _write_rows(wd, r2, ["Rack", "Thiết bị", "Loại", "U", "Mặt", "Cao (U)", "Nhánh", "Công suất (W)", "Nguồn số", "Hiện tại (W)", "Trung bình (W)", "Đỉnh (W)", "Ghi chú"],
                [[r["name"], x["name"], kind_text(x), x["uText"], FACE_TEXT[x["face"]], x.get("uHeight"), feed_text(x), x["powerW"], x["powerSourceText"], x.get("currentW"),
                  x.get("avgW"), x.get("peakW"), "; ".join(filter(None, [x.get("note"), x.get("feedNote")])) or None] for r in racks for x in sorted(r["devices"], key=lambda x: x.get("uStart") or 0)])
    _widths(wd, {"A": 18, "B": 28, "C": 14, "D": 10, "E": 9, "F": 8, "G": 8, "H": 13, "I": 34, "J": 12, "K": 14, "L": 10, "M": 34})
    we = wb.create_sheet("Lỗi vị trí")
    r3 = _sheet_title(we, "Lỗi vị trí", "Chồng U, vượt rack, thiết bị chưa có U", 2)
    _write_rows(we, r3, ["Rack", "Lỗi"], [[r["name"], e["text"]] for r in racks for e in r["errors"]])
    _widths(we, {"A": 18, "B": 60})
    wm = wb.create_sheet("Máy OME chưa có")
    r4 = _sheet_title(wm, "Máy OME chưa có trong danh sách thiết bị DC", "Ghép theo service tag", 5)
    _write_rows(wm, r4, ["Máy", "Service tag", "Model", "iDRAC", "Nguồn OME"],
                [[m["name"], m["serviceTag"], m["model"], m["idracIp"], m["sourceKey"]] for m in d["omeMissing"] or []] or ([[NOT_IN_SITE]] if cut else []))
    _widths(wm, {"A": 28, "B": 14, "C": 22, "D": 16, "E": 18})
    wa = wb.create_sheet("Tổng hợp khu vực")
    r5 = _sheet_title(wa, "Tổng hợp theo khu vực", "Rack không thuộc khu vực nào gom vào dòng Chưa xếp khu vực", 8)
    _write_rows(wa, r5, ["Khu vực", "Số rack", "U dùng", "U tổng", "kW tải", "kW dùng được", "BTU/h", "kg", "Điện kẹt (W)", "Chỗ giữ"],
                [[a["label"], a["racks"], a["usedU"], a["uCount"], round(a["kw"], 2), round(a["kwUsable"], 2), miss_text(str(a["btuH"]), a["btuMissing"]), miss_text(str(round(a["kg"])), a["kgMissing"]), a["strandedW"], a["held"]]
                 for a in area_summary(d)])
    _widths(wa, {"A": 28, "B": 10, "C": 10, "D": 10, "E": 10, "F": 14, "G": 10, "H": 10, "I": 14, "J": 10})
    wf = wb.create_sheet("Sơ đồ mặt sàn")
    r6 = _sheet_title(wf, "Sơ đồ mặt sàn", "Ô = tên rack · mức · % U · % kW", 16)
    for g in floor_grids(d):
        for st in g["strips"]:
            wf.cell(row=r6, column=1, value=g["title"] + (f" — cột {st['cols'][0]}–{st['cols'][-1]}" if len(g["strips"]) > 1 else ""))
            _write_rows(wf, r6 + 1, ["Hàng"] + [f"Cột {c}" for c in st["cols"]],
                        [[row] + [floor_cell_text(r) if r else None for r in cells] for row, cells in st["rows"]], wrap_cols=tuple(range(2, 17)))
            for i in range(len(st["rows"])):
                wf.row_dimensions[r6 + 2 + i].height = 48
            r6 += len(st["rows"]) + 3
    _widths(wf, {"A": 8, **{get_column_letter(2 + i): 20 for i in range(15)}})
    wr = wb.create_sheet("Chỗ giữ")
    r7 = _sheet_title(wr, "Chỗ giữ", "U, điện và kg đã giữ cho dự án; hết hạn thì không tính", 10)
    _write_rows(wr, r7, ["Rack", "U", "Mặt", "Công suất (W)", "kg", "Dự án", "Người giữ", "Hạn", "Còn hạn", "Chồng thiết bị"],
                [[r["name"], hold_u_text(h), FACE_TEXT.get(h["face"], h["face"]),
                  h["powerW"], h["weightKg"], h["project"], h["holder"], date_text(h["until"]), "Còn hạn" if h["active"] else "Hết hạn",
                  "Có" if h["overlapsDevice"] else "Không"] for r, h in held_rows(d)])
    _widths(wr, {"A": 18, "B": 12, "C": 9, "D": 13, "E": 8, "F": 28, "G": 18, "H": 12, "I": 10, "J": 14})
    return to_bytes(wb, frame("racks"))
