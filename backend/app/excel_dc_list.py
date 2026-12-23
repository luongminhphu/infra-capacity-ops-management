"""Excel of the filtered "Danh sách thiết bị": Tổng quan · Danh sách thiết bị · Giải thích. Made to be sent out (Audit, risk): no Opex contract,
no free-text decision note; the supplier only when `listing` was built with opex_detail. Input: `dc_assets.listing` cut to the rows of
the page + total (devices in the register), filters, by. Totals are by quantity, like dc_assets.catalog."""
from typing import Any, Dict, List

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border
from openpyxl.utils import get_column_letter as col

from .dc_assets import COVER_TEXT, EXIT_DONE, HW_STATE_TEXT, KEEP_DECISIONS, age_text, cover_of
from .excel_style import (CRIT, MUTED, NAVY, OK, SURFACE2, WARN, _fill, _fit_heights, _font, _grid, _print_setup, _section, _sheet_title, _tile,
                          _widths, _write_rows, ext_cell, iso_date as _d, thin, to_bytes)
from .pdf_kit import vn
from .shared.levels import LEVEL_TEXT

NO_DATA, BY_PARENT = "Chưa đủ dữ liệu", "Theo thiết bị cha"
MISSING = (("Serial", "serial"), ("Mã tài sản", "assetTag"), ("Ngày đưa vào dùng", "acquiredOn"), ("Model", "model"), ("Vị trí", "location", "rackText"),
           ("Loại thiết bị", "kindName"))


def _status(x: Dict[str, Any]) -> str:
    return NO_DATA if x["noData"] and not x["removed"] else x["levelText"]


def _decision(x: Dict[str, Any]):
    """Decision, reason and review date (said when it has passed). The free-text note stays inside ICO; an exit has its own date column."""
    d = x["decision"]
    if not d:
        return None
    due = f"{_d(d['until']):%d/%m/%Y}" if d["until"] and d["decision"] in KEEP_DECISIONS else ""
    return " · ".join(filter(None, [d["label"], d["reasonLabel"], due and (f"xem lại {due}" if x["kept"] else f"quá hạn xem lại từ {due}")]))


def _head(ws, r: int, n: int, centered) -> None:
    """Header cells line up with the body: centred over numbers / dates, indented over text."""
    for c in range(1, n + 1):
        ws.cell(r, c).alignment = Alignment(horizontal="center" if c in centered else "left", vertical="center", wrap_text=True, indent=0 if c in centered else 1)


def _overview(ws, d: Dict[str, Any], live: List[Dict[str, Any]]) -> None:
    q = lambda xs: sum(x["qty"] or 1 for x in xs)  # noqa: E731
    limit, n = age_text(d["limitMonths"]), 11
    ws.title = "Tổng quan"
    _widths(ws, {col(i): 13.5 for i in range(1, n + 1)})
    _sheet_title(ws, "Danh sách thiết bị Data Center", f"Số liệu tính đến {_d(d['today']):%d/%m/%Y}", n)
    r = 4
    for k, v in (("Bộ lọc", d["filters"] or "Không lọc"), ("Số dòng", f"{vn(len(d['items']))} trên {vn(d['total'])} dòng của sổ thiết bị"), ("Người xuất", d["by"]), ("Nguồn", "ICO, sổ thiết bị Data Center")):
        ws.cell(r, 1, k).font = _font(10, True, MUTED)
        ws.merge_cells(start_row=r, end_row=r, start_column=2, end_column=n)
        ext_cell(ws, r, 2, v).font = _font(10)
        ws.cell(r, 2).alignment = Alignment(vertical="center", wrap_text=True)
        r += 1
    _fit_heights(ws, 4, r - 1, {2: 125})
    hw = lambda s: q(x for x in live if cover_of(x) == s)  # noqa: E731
    ge5, out = q(x for x in live if x["ageBucket"] == "ge5"), [x for x in d["items"] if x["removed"]]
    r += 1
    for c, span, label, v, note, color in ((1, 2, "Đang dùng", q(live), "tính theo số lượng", NAVY), (3, 2, f"Dùng từ {limit}", ge5, "đến ngưỡng xem xét thay thế", WARN if ge5 else OK),
                                     (5, 2, "Còn bảo hành", hw("active"), "hợp đồng phần cứng còn hiệu lực", OK),
                                     (7, 2, "Hết bảo hành", hw("expired"), "hợp đồng phần cứng đã hết hạn", CRIT if hw("expired") else OK),
                                     (9, 3, "Thanh lý, luân chuyển", q(out) or None, "không tính vào các số còn lại" if out else "file này không có dòng nào", NAVY)):
        _tile(ws, r, c, span, label, vn(v), note, color)
    ws.row_dimensions[r].height, ws.row_dimensions[r + 1].height, ws.row_dimensions[r + 2].height = 18, 28, 18

    r = _section(ws, r + 4, "Theo nhóm thiết bị", n)
    line = lambda g, xs: [g, q(xs), *(q(x for x in xs if x["ageBucket"] == b) for b in ("le3", "3to5", "ge5", "unknown")),  # noqa: E731
                          *(q(x for x in xs if cover_of(x) == s) for s in ("active", "expired", "none", "planned", "nocover"))]
    last = _write_rows(ws, r, ["Nhóm", "Số lượng", "Đến 3 năm", f"3 đến {limit}", f"Từ {limit}", "Chưa có ngày", "Còn bảo hành", "Hết bảo hành", "Chưa ghép hợp đồng", "Chưa bắt đầu", COVER_TEXT["nocover"]],
                       [line(g, [x for x in live if x["categoryLabel"] == g]) for g in dict.fromkeys(x["categoryLabel"] for x in live)] + [line("Tổng", live)])
    _grid(ws, r + 1, last, n)
    _head(ws, r, n, range(2, n + 1))
    for c in range(1, n + 1):
        x = ws.cell(last, c)
        x.font, x.fill, x.border = _font(10, True), _fill(SURFACE2), Border(top=thin)

    r = _section(ws, last + 2, "Theo trạng thái", 4)
    _section(ws, last + 2, "Dòng còn thiếu thông tin (thiết bị đang dùng)", 5, 6)
    order = [*LEVEL_TEXT.values(), NO_DATA]
    for i, s in enumerate(order):
        ws.cell(r + i, 1, s).font = _font(10)
        ws.cell(r + i, 4, q(x for x in live if _status(x) == s)).font = _font(10)
        ws.merge_cells(start_row=r + i, end_row=r + i, start_column=1, end_column=2)
    _grid(ws, r, r + len(order) - 1, 4)
    for i, (label, *keys) in enumerate(MISSING):
        miss = sum(not any(x[k] for k in keys) for x in live)
        ws.cell(r + i, 6, label).font = _font(10)
        ws.cell(r + i, 10, miss).font = _font(10, bool(miss), WARN if miss else MUTED)
    _grid(ws, r, r + len(MISSING) - 1, 10, start=6)
    _print_setup(ws)


def _devices(ws, d: Dict[str, Any]) -> None:
    # (title, width, value, number format)
    cols = [("STT", 6, None, None), ("Mã tài sản", 18, "assetTag", None), ("Thiết bị", 24, lambda x: x["deviceId"] or x["assetTag"] or x["serial"] or f"#{x['id']}", None), ("Nhóm", 14, "categoryLabel", None),
            ("Loại thiết bị", 17, "kindName", None), ("Hãng", 15, "brand", None), ("Model", 24, "model", None), ("Serial", 19, "serial", None), ("Số lượng", 10, lambda x: x["qty"] or 1, None),
            ("Chức năng", 24, "business", None), ("Môi trường", 11, "env", None), ("Site", 8, "siteCode", None), ("Vị trí", 18, "location", None), ("Tủ rack", 20, "rackText", None),
            ("Đưa vào dùng", 12, lambda x: _d(x["acquiredOn"]), "dd/mm/yyyy"), ("Tuổi (năm)", 9, lambda x: None if x["ageMonths"] is None or x["removed"] or x["component"] else x["ageMonths"] / 12, "0.0"),
            ("Bảo hành phần cứng", 19, lambda x: BY_PARENT if x["component"] else COVER_TEXT[cover_of(x)], None), ("Bảo hành đến", 12, lambda x: None if x["component"] else _d(x["hw"]["endDate"]), "dd/mm/yyyy"),
            ("License / firmware", 19, lambda x: BY_PARENT if x["component"] else HW_STATE_TEXT[x["license"]["state"]], None), ("License đến", 12, lambda x: None if x["component"] else _d(x["license"]["endDate"]), "dd/mm/yyyy"),
            ("Trạng thái", 18, _status, None), ("Lý do", 44, lambda x: "; ".join(x["reasons"]) or None, None), ("Quyết định vòng đời", 34, _decision, None),
            ("Ngày thanh lý, luân chuyển", 14, lambda x: _d(x["disposedOn"]), "dd/mm/yyyy"), ("Mã cũ", 16, "assetTagPrev", None)]
    if d["opexDetail"]:
        cols.insert(6, ("Nhà cung cấp", 20, "vendorName", None))
    head = [c[0] for c in cols]
    at = {h: i for i, h in enumerate(head, 1)}
    r = _sheet_title(ws, "Danh sách thiết bị", f"{vn(len(d['items']))} dòng · số liệu tính đến {_d(d['today']):%d/%m/%Y}", len(head))
    rows = [[i, *((c[2](x) if callable(c[2]) else x[c[2]]) for c in cols[1:])] for i, x in enumerate(d["items"], 1)]
    last = _write_rows(ws, r, head, rows, {i: c[3] for i, c in enumerate(cols, 1) if c[3]})
    wrap = {at[h]: cols[at[h] - 1][1] for h in ("Thiết bị", "Model", "Chức năng", "Vị trí", "Tủ rack", "Lý do", "Quyết định vòng đời")}
    _grid(ws, r + 1, last, len(head), wrap=tuple(wrap))
    _head(ws, r, len(head), [i for i, c in enumerate(cols, 1) if c[3] or c[0] in ("STT", "Số lượng")])
    bold, crit, muted = _font(10, True), _font(10, True, CRIT), _font(10, False, MUTED)
    for i, x in enumerate(d["items"], r + 1):
        ws.cell(i, at["Thiết bị"]).font = bold
        for state, a, b in ((cover_of(x), "Bảo hành phần cứng", "Bảo hành đến"), (x["license"]["state"], "License / firmware", "License đến")):
            if state == "expired" and not x["removed"] and not x["component"]:
                ws.cell(i, at[a]).font = ws.cell(i, at[b]).font = crit
        if x["removed"]:
            for c in range(1, len(head) + 1):
                ws.cell(i, c).font = muted
    _fit_heights(ws, r + 1, last, {c: w - 3 for c, w in wrap.items()})
    _widths(ws, {col(i): c[1] for i, c in enumerate(cols, 1)})
    ws.freeze_panes = f"D{r + 1}"
    ws.auto_filter.ref = f"A{r}:{col(len(head))}{max(last, r)}"
    _print_setup(ws)
    ws.page_setup.fitToWidth = 2                        # 25 columns on one A4 width would print at ~4.5 pt
    ws.print_title_rows, ws.print_title_cols = f"{r}:{r}", "A:C"


def _legend(ws, d: Dict[str, Any]) -> None:
    """The rules of dc_assets.evaluate / coverage in words (tests/test_dc_list_xlsx.py checks the cases)."""
    limit, warn = age_text(d["limitMonths"]), age_text(d["warnMonths"])
    rows = [("Trạng thái", LEVEL_TEXT["crit"], f"Dùng từ {limit} và không có hợp đồng bảo hành phần cứng đang hiệu lực (đã hết hạn, chưa ghép hoặc chưa bắt đầu)."),
            ("Trạng thái", LEVEL_TEXT["bad"], f"Dùng từ {limit}, còn bảo hành phần cứng, chưa quyết định dùng tiếp hoặc quyết định đã quá ngày xem lại."),
            ("Trạng thái", LEVEL_TEXT["warn"], f"Dùng từ {warn}; hoặc chưa đủ {limit} mà đã hết bảo hành phần cứng; hoặc đã hết license; hoặc đã quyết định dùng tiếp và còn bảo hành."),
            ("Trạng thái", LEVEL_TEXT["ok"], "Không thuộc các trường hợp trên, hoặc đã quyết định dùng tiếp không mua bảo hành và chưa đến ngày xem lại."),
            ("Trạng thái", NO_DATA, "Thiếu ngày đưa vào dùng nên chưa đánh giá được, kể cả khi bảo hành phần cứng đã hết."),
            ("Trạng thái", EXIT_DONE["dispose"], "Không còn dùng. Không đánh giá, chỉ tính vào ô Thanh lý, luân chuyển ở sheet Tổng quan."),
            ("Trạng thái", EXIT_DONE["transfer"], "Đã chuyển khỏi Data Center này sang HN. Tính như thiết bị đã thanh lý."),
            ("Trạng thái", "Thành phần", "Nằm trong thiết bị khác, tuổi và bảo hành theo thiết bị cha. Không tính vào sheet Tổng quan."),
            ("Bảo hành, license", HW_STATE_TEXT["active"], "Có hợp đồng ghi serial của thiết bị và hợp đồng đang trong thời hạn."),
            ("Bảo hành, license", HW_STATE_TEXT["expired"], "Hợp đồng ghi serial này đã hết thời hạn hoặc đã dừng trước hạn."),
            ("Bảo hành, license", HW_STATE_TEXT["none"], "Chưa có hợp đồng nào ghi serial này. Chưa kết luận được là thiết bị không có bảo hành."),
            ("Bảo hành, license", HW_STATE_TEXT["planned"], "Đã có hợp đồng nhưng chưa đến ngày bắt đầu."),
            ("Bảo hành, license", COVER_TEXT["nocover"], "Đã quyết định dùng tiếp mà không mua bảo hành, chưa đến ngày xem lại."),
            ("Cách tính", "Tuổi (năm)", "Từ ngày đưa vào dùng đến ngày của số liệu. Để trống với thiết bị đã thanh lý, luân chuyển."),
            ("Cách tính", "Số ở sheet Tổng quan", "Cộng theo cột Số lượng. Riêng bảng Dòng còn thiếu thông tin đếm theo dòng.")]
    r = _sheet_title(ws, "Giải thích", "Cách tính các cột trong file này", 3)
    last = _write_rows(ws, r, ["Mục", "Giá trị", "Ý nghĩa"], [list(x) for x in rows])
    _grid(ws, r + 1, last, 3, wrap=(3,))
    _head(ws, r, 3, ())
    _fit_heights(ws, r + 1, last, {3: 100})
    _widths(ws, {"A": 18, "B": 30, "C": 100})
    _print_setup(ws)


def build_xlsx(d: Dict[str, Any]) -> bytes:
    wb = Workbook()
    _overview(wb.active, d, [x for x in d["items"] if not x["removed"] and not x["component"]])
    _devices(wb.create_sheet("Danh sách thiết bị"), d)
    _legend(wb.create_sheet("Giải thích"), d)
    for ws in wb:
        ws.oddFooter.left.text, ws.oddFooter.right.text = "ICO · &A", "Trang &P / &N"
    return to_bytes(wb)
