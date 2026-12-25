"""Excel of "Biên bản kiểm kê tài sản Data Center": one sheet to fill in on a computer, print on A4 and sign. Same lines as the PDF
(report_dc_inventory.build). No fit-to-page: Excel then ignores the manual page break that keeps the signature block whole."""
from typing import Any, Dict, Optional

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Side
from openpyxl.utils import get_column_letter as col
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.pagebreak import Break

from .excel_style import FAINT, MUTED, NAVY, SURFACE2, _fill, _fit_heights, _font, _print_setup, _widths, ext_cell, logo_image, to_bytes
from .report_dc_inventory import (COLS, EXTRA_COLS, EXTRA_ROWS, EXTRA_TITLE, ISO_NOTE, OWNER, OWNER_NOTE, PARTIES, QTY_AT, RESULT_AT, RESULTS, TITLE, marks)

N = len(COLS)
WIDTHS = (6, 18, 20, 22, 19, 10, 20, 6, 13, 42)      # 176 characters: A4 landscape at SCALE %
SCALE = 75
BOX = Border(*(Side(style="thin", color=FAINT),) * 4)
EXTRA_AT = ((1, 2), (3, 3), (4, 5), (6, 6), (7, 8), (9, 10))      # columns of the sheet each EXTRA_COLS title covers
SIGN_AT = ((1, 3), (4, 7), (8, 10))
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)


def _span(ws, r: int, a: int, b: int, value: Any = None, font=None, align=LEFT, box: bool = False, last: Optional[int] = None):
    if b > a or (last or r) > r:
        ws.merge_cells(start_row=r, end_row=last or r, start_column=a, end_column=b)
    c = ext_cell(ws, r, a, value)
    c.font, c.alignment = font or _font(11), align
    if box:
        for rr in range(r, (last or r) + 1):
            for cc in range(a, b + 1):
                ws.cell(rr, cc).border = BOX
    return c


def _header(ws, r: int, titles) -> None:
    for (a, b), t in titles:
        _span(ws, r, a, b, t, _font(10, True), CENTER, True).fill = _fill(SURFACE2)
    ws.row_dimensions[r].height = 24


def build_xlsx(d: Dict[str, Any], logo: Optional[str], doc: Dict[str, Any]) -> bytes:
    """`doc` = documents.service.frame("dc-inventory"), read by the caller: this runs in a worker process."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Biên bản kiểm kê"
    ws.sheet_view.showGridLines = False
    _widths(ws, {col(i): w for i, w in enumerate(WIDTHS, 1)})
    img = logo_image(logo, 54)
    if img is not None:
        ws.add_image(img, "A1")
    _span(ws, 1, 4, 9, TITLE, _font(18, True, NAVY), CENTER, last=2)
    _span(ws, 3, 4, 9, f"Kỳ kiểm kê: {d['period'] or '.' * 40}", _font(11, False, MUTED), CENTER)
    for r, (k, v) in enumerate(marks(doc), 1):
        _span(ws, r, 10, 10, f"{k}: {v or '.' * 24}")
    facts = [(f"Ngày kiểm kê: {d['date'] or '.' * 30}", f"Số liệu sổ tính đến: {d['today']}"), (f"Địa điểm: {d['sites']}", f"Phạm vi: {d['scope']}"),
             (f"Người lập: {d['by']}", f"{OWNER}: {'.' * 40} {OWNER_NOTE}")]
    for r, (a, b) in enumerate(facts, 5):
        _span(ws, r, 1, 4, a)
        _span(ws, r, 5, N, b)
    r = 8
    if d["filters"]:
        _span(ws, r, 1, N, f"Bộ lọc: {d['filters']}")
        ws.row_dimensions[r].height = 15 * (1 + len(d["filters"]) // 170) + 3
        r += 1
    for i in range(1, r):
        ws.row_dimensions[i].height = ws.row_dimensions[i].height or 20

    head = r + 1
    _header(ws, head, [((i, i), c[0]) for i, c in enumerate(COLS, 1)])
    first = r = head + 1
    font, bold = _font(10), _font(10, True)
    for site, xs in d["groups"].items():
        _span(ws, r, 1, N, f"Địa điểm {site} · {len(xs)} dòng", bold, box=True).fill = _fill(SURFACE2)
        ws.row_dimensions[r].height = 18
        for x in xs:
            r += 1
            for i, (_, _, key) in enumerate(COLS, 1):
                c = ext_cell(ws, r, i, x[key] if key else None)
                c.font, c.border, c.alignment = font, BOX, CENTER if key in ("no", "site", "qty", None) and i < N else LEFT
        _fit_heights(ws, r - len(xs) + 1, r, {i: w - 3 for i, w in enumerate(WIDTHS, 1)})
        r += 1
    cells = f"{col(RESULT_AT)}{first}:{col(RESULT_AT)}{r - 1}"
    pick = DataValidation(type="list", formula1=f'"{",".join(RESULTS)}"', allow_blank=True, showErrorMessage=True, errorTitle="Kết quả", error=f"Chọn {', '.join(RESULTS)}.")
    ws.add_data_validation(pick)
    pick.add(cells)
    _span(ws, r, 1, QTY_AT - 1, "Tổng cộng", bold, Alignment(horizontal="right", vertical="center", indent=1), True)
    for c in range(QTY_AT, N + 1):
        _span(ws, r, c, c, d["qty"] if c == QTY_AT else None, bold, CENTER, True)
    ws.row_dimensions[r].height = 20

    ws.row_breaks.append(Break(id=r))                 # what follows prints on one page of its own: the signatures are never cut
    r += 2                                            # a blank row under the header row repeated on that page
    _span(ws, r, 1, N, EXTRA_TITLE, bold)
    _header(ws, r + 1, [(at, c[0]) for at, c in zip(EXTRA_AT, EXTRA_COLS)])
    for r in range(r + 2, r + 2 + EXTRA_ROWS):
        for a, b in EXTRA_AT:
            _span(ws, r, a, b, box=True)
        ws.row_dimensions[r].height = 22
    r += 2
    _span(ws, r, 1, N, "Kết luận và kiến nghị", bold)
    _span(ws, r + 1, 1, N, box=True, align=Alignment(vertical="top", wrap_text=True, indent=1), last=r + 3)
    r += 5
    _span(ws, r, 1, N, d["confirm"])
    counts = [*((x, f'COUNTIF({cells},"{x}")') for x in RESULTS), ("Chưa kiểm", f"{d['rows']}-COUNTA({cells})")]
    _span(ws, r + 1, 1, N, None, bold)
    ws.cell(r + 1, 1, "=" + '&"      "&'.join(f'"{label}: "&({f})' for label, f in counts))
    r += 3
    for (a, b), party in zip(SIGN_AT, PARTIES):
        _span(ws, r, a, b, f"{party}\nKý, ghi rõ họ tên{chr(10) * 6}Họ tên: {'.' * 36}\nNgày: ........ / ........ / ............", _font(11), Alignment(horizontal="center", vertical="top", wrap_text=True),
              True, last=r + 7)
    for i in range(r, r + 8):
        ws.row_dimensions[i].height = 20
    _span(ws, r + 9, 1, N, ISO_NOTE, _font(9, False, MUTED))

    _print_setup(ws)
    ws.sheet_properties.pageSetUpPr.fitToPage = False
    ws.page_setup.fitToWidth = ws.page_setup.fitToHeight = None
    ws.page_setup.scale = SCALE
    ws.print_title_rows = f"{head}:{head}"
    ws.freeze_panes = f"A{head + 1}"
    ws.oddFooter.left.text, ws.oddFooter.right.text = f"Số liệu sổ tính đến {d['today']}", "Trang &P / &N"
    return to_bytes(wb)
