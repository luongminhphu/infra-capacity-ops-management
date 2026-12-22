"""Excel "Danh mục thiết bị và tủ rack": Tổng quan · Danh mục thiết bị · Tủ rack · Mặt tủ. Same dict as the PDF (dc_assets.catalog), no Opex
contract code. Rack faces are drawn with merged cells from racks.calc.elevation, one block of columns per rack."""
import datetime as dt
from typing import Any, Dict, List, Optional

from openpyxl import Workbook
from openpyxl.drawing.image import Image
from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, TwoCellAnchor
from openpyxl.formatting.rule import DataBarRule
from openpyxl.styles import Alignment, Border, Side
from openpyxl.utils import get_column_letter as col

from .dc_assets import COVER_TEXT, age_text
from .excel_style import (CRIT, CRIT_BG, INK, LINE, MUTED, NAVY, OK, OK_BG, SERIES, SURFACE, SURFACE2, WARN, WARN_BG, _fill, _font,
                          _print_setup, _section, _sheet_title, _tile, _widths, _write_rows, ext_cell, to_bytes, xl_text)
from .pdf_kit import vn
from .racks import calc, draw
from .racks.text import redundancy_text, site_text
from .shared.levels import LEVEL_TEXT

_LEVEL = {LEVEL_TEXT["ok"]: (OK, OK_BG), LEVEL_TEXT["warn"]: (WARN, WARN_BG), LEVEL_TEXT["bad"]: (CRIT, CRIT_BG), LEVEL_TEXT["crit"]: (CRIT, CRIT_BG)}
_HAIR = Side(style="hair", color=LINE)
_FRAME = Side(style="medium", color=INK)
_COLOR = {t: c.lstrip("#") for t, (_, c) in draw.TYPES.items()}
_EMU = 9525                                        # EMU of one pixel


def _tint(rgb: str) -> str:
    """The type colour mixed with 80 % white: a cell background that INK text stays readable on."""
    return "".join(f"{round(int(rgb[i:i + 2], 16) * 0.2 + 255 * 0.8):02X}" for i in (0, 2, 4))


def _d(iso: Optional[str]) -> Optional[dt.date]:
    return dt.date.fromisoformat(iso) if iso else None


def _pct(v: Optional[float]) -> Optional[float]:
    return None if v is None else v / 100


def _grid(ws, first: int, last: int, n: int, height: float = 19) -> None:
    """Row look of the tables: hairline under each row, numbers and dates centred, level words coloured."""
    for r in range(first, last + 1):
        ws.row_dimensions[r].height = height
        for c in range(1, n + 1):
            x = ws.cell(r, c)
            num = isinstance(x.value, (int, float, dt.date))
            x.border = Border(bottom=_HAIR)
            x.alignment = Alignment(vertical="center", horizontal="center" if num else "left", indent=0 if num else 1)
            if x.value in _LEVEL:
                fg, bg = _LEVEL[x.value]
                x.font, x.fill = _font(10, True, fg), _fill(bg)


def _bar(ws, c: int, first: int, last: int, top: float) -> None:
    ws.conditional_formatting.add(f"{col(c)}{first}:{col(c)}{last}", DataBarRule("num", 0, "num", max(top, 0.01), color="FF" + SERIES[6]))


def _overview(ws, d: Dict[str, Any], limit: str) -> None:
    k, types = d["kpis"], d["types"]
    ws.title = "Tổng quan"
    _widths(ws, dict(zip("ABCDEFGHIJ", (5, 22, 12, 12, 16, 15, 14, 14, 14, 14))))
    sub = f"{site_text(d) or 'Tất cả site'} · {d['today']:%d/%m/%Y}"
    if d["noSite"]:
        sub += f" · {vn(d['noSite'])} thiết bị chưa xác định site không nằm trong báo cáo này"
    _sheet_title(ws, "Danh mục thiết bị và tủ rack", sub, 10)
    for c, span, label, value, note, color in (
            (1, 2, "Thiết bị", k["devices"], f"{len(types)} loại, {vn(k['unplaced'])} chưa đặt tủ", NAVY),
            (3, 2, "Tủ rack", k["racks"], f"còn {vn(k['freeU'])} U trống", NAVY),
            (5, 2, f"Dùng từ {limit}", k["ge5"], f"{vn(k['unknownAge'])} thiết bị chưa có ngày dùng", WARN if k["ge5"] else OK),
            (7, 2, "Hết bảo hành", k["expired"], "hết hợp đồng bảo hành phần cứng", CRIT if k["expired"] else OK),
            (9, 2, "Chưa ghép hợp đồng", k["none"], "chưa có hợp đồng bảo hành trong Opex", WARN if k["none"] else OK)):
        _tile(ws, 4, c, span, label, vn(value), note, color)
    for r, h in ((3, 10), (4, 18), (5, 28), (6, 18), (7, 14)):       # fixed heights: an auto-sized row would shift the type icons below
        ws.row_dimensions[r].height = h
    r = _section(ws, 8, "Cơ cấu theo loại", 10)
    last = _write_rows(ws, r, ["", "Loại thiết bị", "Số lượng", "U chiếm", "Công suất (W)", "Thiếu số W", "Tuổi TB (năm)", f"Từ {limit}", "Hết bảo hành",
                               "Còn bảo hành"],
                       [["", t["label"], t["devices"], t["u"], t["powerW"], t["missingPower"], None if t["avgMonths"] is None else t["avgMonths"] / 12,
                         t["ge5"], t["expired"], t["active"]] for t in types], {5: "#,##0", 7: "0.0"})
    _grid(ws, r + 1, last, 10, 24)
    for i, t in enumerate(types):
        img = Image(str(draw.IMG / f"ic-{t['type']}.png"))
        img.width = img.height = 22
        at = AnchorMarker(col=0, colOff=8 * _EMU, row=r + i, rowOff=5 * _EMU)
        img.anchor = TwoCellAnchor(editAs="oneCell", _from=at, to=AnchorMarker(col=0, colOff=30 * _EMU, row=r + i, rowOff=27 * _EMU))
        ws.add_image(img)
    if types:
        _bar(ws, 3, r + 1, last, max(t["devices"] for t in types))
    ws.cell(last + 2, 1, "Tuổi và bảo hành đánh giá như trang Thiết bị. Mức của tủ rack tính theo U, điện và tải trọng.").font = _font(9, False, MUTED)
    _print_setup(ws)


def _devices(ws, d: Dict[str, Any]) -> None:
    label = {t["type"]: t["label"] for t in d["types"]}
    head = ["STT", "Loại", "Thiết bị", "Hãng", "Model", "Serial", "Mã tài sản", "Số lượng", "Site", "Tủ", "Vị trí U", "Cao (U)", "Công suất (W)", "Hệ thống",
            "Môi trường", "Vị trí ghi trong sổ", "Đưa vào dùng", "Tuổi (năm)", "Bảo hành", "Bảo hành đến", "Đánh giá", "Lý do"]
    r = _sheet_title(ws, "Danh mục thiết bị", f"{vn(d['kpis']['devices'])} thiết bị · dòng số lượng trên 1 cần tách dòng để vẽ lên tủ", len(head))
    rows = [[i, x["kindName"] or label[x["draw"]], x["name"], x["brand"], x["model"], x["serial"], x["assetTag"], x["qty"], x["siteCode"],
             x["rackName"] if x["placed"] else "Chưa đặt tủ", x["uText"] if x["placed"] else None, x["uHeight"], x["powerW"], x["business"], x["env"], x["location"],
             _d(x["acquiredOn"]), None if x["ageMonths"] is None else x["ageMonths"] / 12, COVER_TEXT[x["cover"]], _d(x["hw"]["endDate"]),
             "Thiếu ngày dùng" if x["noData"] else LEVEL_TEXT[x["level"]], "; ".join(x["reasons"])] for i, x in enumerate(d["items"], 1)]
    last = _write_rows(ws, r, head, rows, {13: "#,##0", 17: "dd/mm/yyyy", 18: "0.0", 20: "dd/mm/yyyy"})
    _grid(ws, r + 1, last, len(head))
    for i, x in enumerate(d["items"], r + 1):
        ws.cell(i, 3).font = _font(10, True)
        if x["cover"] == "expired":
            ws.cell(i, 19).font = ws.cell(i, 20).font = _font(10, True, CRIT)
    _widths(ws, {col(i): w for i, w in enumerate((6, 18, 24, 14, 26, 19, 19, 10, 9, 16, 11, 9, 14, 24, 13, 20, 14, 11, 21, 14, 16, 60), 1)})
    ws.freeze_panes = f"D{r + 1}"
    ws.auto_filter.ref = f"A{r}:{col(len(head))}{max(last, r)}"
    _print_setup(ws)
    ws.print_title_rows = f"{r}:{r}"


def _racks(ws, d: Dict[str, Any]) -> None:
    head = ["Tủ", "Vị trí", "U dùng", "U tổng", "% U", "U trống liền lớn nhất", "Công suất (kW)", "kW dùng được", "% công suất", "Thiếu số W", "Tải trọng (kg)",
            "Tải tối đa (kg)", "Thiếu số kg", "BTU/h", "Dự phòng A/B", "Mức", "Lỗi vị trí"]
    r = _sheet_title(ws, "Tủ rack", "Mức tính theo U, điện và tải trọng, như trang Sơ đồ & tủ", len(head))
    rows = [[x["name"], x["place"], x["usedU"], x["uCount"], _pct(x["pctU"]), x["largestFree"], x["totalW"] / 1000, x["powerKw"], _pct(x["pctPower"]),
             x["missingPower"], x["weightKg"], x["maxKg"], x["missingWeight"], x["btuH"], redundancy_text(x), LEVEL_TEXT[x["level"]],
             "; ".join(e["text"] for e in x["errors"])] for x in d["racks"]]
    last = _write_rows(ws, r, head, rows, {5: "0%", 7: "0.00", 8: "0.0", 9: "0%", 11: "#,##0", 12: "#,##0", 14: "#,##0"})
    _grid(ws, r + 1, last, len(head))
    if rows:
        _bar(ws, 5, r + 1, last, 1)
        _bar(ws, 9, r + 1, last, 1)
    _widths(ws, {col(i): w for i, w in enumerate((20, 34, 9, 9, 11, 14, 14, 12, 13, 11, 13, 13, 11, 11, 26, 16, 50), 1)})
    ws.freeze_panes = f"B{r + 1}"
    ws.auto_filter.ref = f"A{r}:{col(len(head))}{max(last, r)}"
    _print_setup(ws)


def _face(ws, c: int, el: Dict[str, Any], by: Dict[str, Dict[str, Any]], top: int) -> None:
    """One face in column `c`: a merged cell per device, coloured by type; free U keep a hairline."""
    for i, row in enumerate(el["rows"]):
        y, b = top + i, row["block"]
        if not b:
            if not row["covered"]:
                ws.cell(y, c).border = Border(bottom=_HAIR, right=_FRAME)
            continue
        x, last = by.get(b["uid"]), y + b["span"] - 1
        device = b["kind"] == "device"
        bg, fg = ((_tint(_COLOR[x["draw"]]), INK) if device else ("FFFFFF", NAVY) if x is None else (SURFACE2, MUTED) if b["kind"] == "body" else (SURFACE, MUTED))
        text = b["name"] + ((("\n" if b["span"] > 1 else "  ·  ") + x["model"]) if device and x["model"] else "")
        for q in range(y, last + 1):
            z = ws.cell(q, c)
            z.fill = _fill(bg)
            z.border = Border(left=Side(style="thick", color=_COLOR[x["draw"]]) if device else None, right=_FRAME,
                              bottom=Side(style="thin", color=LINE) if q == last else None)
        z = ext_cell(ws, y, c, text)
        z.font = _font(9, device, fg, italic=x is None)
        z.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)
        if last > y:
            ws.merge_cells(start_row=y, end_row=last, start_column=c, end_column=c)


def _elevations(ws, racks: List[Dict[str, Any]]) -> None:
    _sheet_title(ws, "Bản vẽ mặt tủ", "Mặt trước và mặt sau, U1 ở dưới; mỗi ô gộp là một thiết bị, màu theo loại", max(3, len(racks) * 4 - 1))
    head = 5
    for k, r in enumerate(racks):
        c = k * 4 + 1
        _widths(ws, {col(c): 5, col(c + 1): 32, col(c + 2): 32, col(c + 3): 3})
        ws.merge_cells(start_row=4, end_row=4, start_column=c, end_column=c + 2)
        ext_cell(ws, 4, c, f"{r['name']}  ·  {vn(r['usedU'])} / {vn(r['uCount'])} U  ·  {vn(r['totalW'] / 1000, 2)} kW").font = _font(12, True, NAVY)
        for j, t in enumerate(("U", "Mặt trước", "Mặt sau")):
            x = ws.cell(head, c + j, t)
            x.font, x.fill, x.alignment = _font(10, True, "FFFFFF"), _fill(INK), Alignment(horizontal="center", vertical="center")
        els = [calc.elevation(r, f) for f in ("front", "rear")]
        by = {d["uid"]: d for d in r["devices"]}
        for i, row in enumerate(els[0]["rows"]):
            ws.row_dimensions[head + 1 + i].height = 17
            x = ws.cell(head + 1 + i, c, row["u"])
            x.font, x.fill, x.alignment = _font(9, False, "FFFFFF"), _fill(INK), Alignment(horizontal="center", vertical="center")
        for j, el in enumerate(els):
            _face(ws, c + 1 + j, el, by, head + 1)
        foot = head + 1 + r["uCount"]
        for j in range(3):
            ws.cell(foot, c + j).border = Border(top=_FRAME)
        notes = [("Không chiếm U: ", ", ".join(dict.fromkeys(els[0]["noU"] + els[1]["noU"]))), ("Chưa vẽ được: ", "; ".join(dict.fromkeys(els[0]["extra"] + els[1]["extra"])))]
        for j, (what, text) in enumerate(n for n in notes if n[1]):
            ws.cell(foot + 1 + j, c + 1, xl_text(what + text)).font = _font(9, False, MUTED)
    ws.freeze_panes = "A6"
    _print_setup(ws)


def build_xlsx(d: Dict[str, Any]) -> bytes:
    wb = Workbook()
    _overview(wb.active, d, age_text(d["limitMonths"]))
    _devices(wb.create_sheet("Danh mục thiết bị"), d)
    _racks(wb.create_sheet("Tủ rack"), d)
    _elevations(wb.create_sheet("Mặt tủ"), d["racks"])
    return to_bytes(wb)
