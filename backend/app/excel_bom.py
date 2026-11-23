"""Chuẩn hoá BOM — professional Excel output.

Sheet "BOM": title band, info block (dự án, khách hàng, hãng, số / ngày / hiệu lực báo giá), then one section per
category (I. Máy chủ, II. Thiết bị mạng…). Amounts are plain numbers, the currency is in the headers; list price and
% off appear only when the quote gives a net price below the list (the sheet turns landscape then).
Each configuration gets a heading row, a summary box (Model, CPU, RAM… per unit) and its item table;
line totals are formulas (=SL×Đơn giá) and every subtotal / total is a SUM formula, so edits in Excel
stay consistent. Sheet "Tổng hợp": one row per category and per configuration with formulas pointing
to the BOM sheet, plus the split by cost class (phần cứng, license, hỗ trợ theo kỳ, dịch vụ — the input of a TCO).
Sheet "Dữ liệu gốc": the lines as read with their cost class, for traceability.
All text from the vendor file / user is written as text (never a formula)."""
import datetime as dt
import io
from typing import Any, Dict, List, Optional

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Side
from openpyxl.utils import get_column_letter

from .bom import CATEGORIES, CATEGORY_LABELS, COST_CLASS_LABELS, COST_CLASSES
from .excel_style import BLUE, FAINT, INK, LINE, MUTED, NAVY, SURFACE, _fill, _font, _print_setup, _section, _sheet_title
from .timeutil import VN_TZ
from .shared.text import vn_g

ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"]
THIN = Side(style="thin", color=LINE)
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
LIGHT = "DFE9F6"          # category / config bands (brand blue tint)
SUMMARY_FILL = SURFACE
WHITE = "FFFFFF"


def _money_fmt(currency: str) -> str:
    """Plain numbers: the currency is written once, in the column headers and the info block."""
    return "#,##0.00" if currency == "USD" else "#,##0"


def _columns(commercial: bool, currency: str) -> List[tuple]:
    """(key, header, width). List price / % off only when the quote gives a net price below the list (CCW, IRIS)."""
    cur = f" ({currency})"
    cols = [("no", "STT", 6), ("pn", "Mã hàng (P/N)", 20), ("desc", "Mô tả", 58), ("unit", "ĐVT", 7), ("qty", "SL", 7)]
    if commercial:
        cols += [("list", "Giá list" + cur, 14), ("disc", "% giảm", 8)]
    return cols + [("price", ("Đơn giá net" if commercial else "Đơn giá") + cur, 15), ("total", "Thành tiền" + cur, 17), ("note", "Ghi chú", 22)]


def _t(ws, row: int, col: int, value: Any, **style):
    """Text (or number) cell; strings starting with = + - @ stay text."""
    c = ws.cell(row=row, column=col, value=value)
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@"):
        c.data_type = "s"
    for k, v in style.items():
        setattr(c, k, v)
    return c


def _fill_row(ws, row: int, ncol: int, fill: str, border: bool = True) -> None:
    for col in range(1, ncol + 1):
        ws.cell(row=row, column=col).fill = _fill(fill)
        if border:
            ws.cell(row=row, column=col).border = BOX


def _info_block(ws, row: int, pairs: List[tuple], ncol: int) -> int:
    """Two key / value pairs per row under the title band (Dự án · Khách hàng, Hãng · Số báo giá…)."""
    pairs = [(k, str(v)[:200]) for k, v in pairs if v not in (None, "")]
    half = ncol // 2
    for i in range(0, len(pairs), 2):
        for j, (k, v) in enumerate(pairs[i:i + 2]):
            c0 = 1 + j * half
            ws.merge_cells(start_row=row, start_column=c0, end_row=row, end_column=c0 + 1)
            _t(ws, row, c0, k, font=_font(9.5, False, MUTED), alignment=Alignment(vertical="center", indent=1))
            ws.merge_cells(start_row=row, start_column=c0 + 2, end_row=row, end_column=c0 + half - 1)
            _t(ws, row, c0 + 2, v, font=_font(10, True, INK), alignment=Alignment(vertical="center"))
        for col in range(1, ncol + 1):
            ws.cell(row=row, column=col).border = Border(bottom=Side(style="hair", color=LINE))
        ws.row_dimensions[row].height = 18
        row += 1
    return row + 1


def _total_row(ws, row: int, label: str, value: Any, ncol: int, tcol: int, money: str, fill: str, color: str, size: float = 10.5) -> None:
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=tcol - 1)
    _t(ws, row, 1, label, font=_font(size, True, color), alignment=Alignment(horizontal="right", vertical="center", indent=1))
    c = ws.cell(row=row, column=tcol, value=value)
    c.number_format, c.font = money, _font(size, True, color)
    c.alignment = Alignment(vertical="center")
    _fill_row(ws, row, ncol, fill)
    ws.row_dimensions[row].height = 20


def _footer(ws, left: str) -> None:
    ws.oddFooter.left.text = left.replace("&", "&&")[:80]
    ws.oddFooter.left.size = ws.oddFooter.right.size = 8
    ws.oddFooter.right.text = "Trang &P / &N"


def build_bom_xlsx(data: Dict[str, Any]) -> bytes:
    """data = {project: {name, customer, preparedBy, note, currency, vatPct, hideEmpty},
               quote: optional {vendor, distributor, quoteNo, quoteDate, validUntil, terms}, configs: [...]}"""
    p = data.get("project") or {}
    q = data.get("quote") or {}
    currency = "USD" if p.get("currency") == "USD" else "VND"
    money = _money_fmt(currency)
    vat = p.get("vatPct")
    vat = float(vat) if isinstance(vat, (int, float)) and 0 < float(vat) <= 20 else None
    hide_empty = p.get("hideEmpty") is not False
    configs = []
    for c in data.get("configs") or []:
        items = [it for it in c.get("items") or [] if not (hide_empty and it.get("empty"))]
        if items:
            configs.append({**c, "items": items})
    commercial = any(_n(it.get("listPrice")) for c in configs for it in c["items"])
    cols = _columns(commercial, currency)
    ncol = len(cols)
    ci = {k: i for i, (k, _, _) in enumerate(cols, 1)}                   # key → column number
    L = {k: get_column_letter(i) for k, i in ci.items()}                  # key → column letter
    tcol = ci["total"]

    wb = Workbook()
    ws = wb.active
    ws.title = "BOM"
    name = str(p.get("name") or "")[:120]
    title = "BẢNG KÊ THIẾT BỊ (BILL OF MATERIALS)" + (f" — {name}" if name else "")
    today = f"{dt.datetime.now(VN_TZ):%d/%m/%Y}"
    sub = f"Ngày lập {today} · Tiền tệ {currency}" + (" · Giá chưa gồm VAT" if not vat else "")
    row = _sheet_title(ws, title, sub, ncol) - 1
    for i, (_, _, w) in enumerate(cols, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    row = _info_block(ws, row, [("Khách hàng", p.get("customer")), ("Người lập", p.get("preparedBy")), ("Hãng", q.get("vendor")),
                                ("Nhà phân phối", q.get("distributor")), ("Số báo giá", q.get("quoteNo")), ("Ngày báo giá", q.get("quoteDate")),
                                ("Hiệu lực đến", q.get("validUntil"))], ncol)
    note = " ".join(x for x in (str(p.get("note") or "")[:1000], str(q.get("terms") or "")[:1000]) if x)
    if note:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=ncol)
        _t(ws, row, 1, note, font=_font(9.5, False, MUTED, italic=True), alignment=Alignment(wrap_text=True, vertical="top", indent=1))
        ws.row_dimensions[row].height = max(18, 14 * (1 + len(note) // 150))
        row += 2
    for i, (_, h, _) in enumerate(cols, 1):
        _t(ws, row, i, h, font=_font(10, True, WHITE), fill=_fill(NAVY), border=BOX,
           alignment=Alignment(horizontal="center", vertical="center", wrap_text=True))
    ws.row_dimensions[row].height = 30
    ws.freeze_panes = ws.cell(row=row + 1, column=1)
    ws.print_title_rows = f"{row}:{row}"
    row += 1

    cat_total_cells: List[tuple] = []          # (category label, cell ref) for the summary sheet
    cfg_total_cells: List[tuple] = []          # (section no, title, category, qty, cell ref, summary)
    by_cat = {k: [c for c in configs if c.get("category") == k] for k, _ in CATEGORIES}
    sec = 0
    for key, label in CATEGORIES:
        group = by_cat[key]
        if not group:
            continue
        roman = ROMAN[sec] if sec < len(ROMAN) else str(sec + 1)
        sec += 1
        cat_row = row
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=tcol - 1)
        _t(ws, row, 1, f"{roman}. {label.upper()}", font=_font(11.5, True, WHITE), alignment=Alignment(vertical="center", indent=1))
        _fill_row(ws, row, ncol, NAVY)
        ws.row_dimensions[row].height = 24
        row += 1
        sub_cells = []
        for j, c in enumerate(group, 1):
            qty = c.get("qty") or 1
            ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=ncol)
            _t(ws, row, 1, f"{roman}.{j}   {str(c.get('title') or '')[:150]}   ·   Số lượng: {qty}", font=_font(10.5, True, NAVY),
               alignment=Alignment(vertical="center", indent=1))
            _fill_row(ws, row, ncol, LIGHT)
            ws.row_dimensions[row].height = 21
            row += 1
            # summary box (per unit); the quantity is on the band above
            summary = [s for s in (c.get("summary") or []) if isinstance(s, (list, tuple)) and len(s) == 2 and str(s[1]).strip()
                       and s[0] != "Số lượng"][:14]
            if summary:
                _t(ws, row, 2, "Thông số chính (mỗi thiết bị)", font=_font(9, True, MUTED), alignment=Alignment(vertical="bottom"))
                ws.row_dimensions[row].height = 16
                row += 1
                for lbl, val in summary:
                    lbl = "Giá niêm yết (file gốc)" if str(lbl).startswith("Giá niêm yết") else str(lbl)[:60]
                    if lbl.startswith(("Giá", "Thành tiền")) and val:
                        val = f"{val} {currency}"
                    _t(ws, row, 2, lbl, font=_font(9.5, True, INK), fill=_fill(SUMMARY_FILL), border=BOX,
                       alignment=Alignment(vertical="top", wrap_text=True))
                    ws.merge_cells(start_row=row, start_column=3, end_row=row, end_column=ncol)
                    _t(ws, row, 3, str(val)[:800], font=_font(9.5, False, INK), border=BOX, alignment=Alignment(vertical="top", wrap_text=True))
                    for col in range(4, ncol + 1):
                        ws.cell(row=row, column=col).border = BOX
                    ws.row_dimensions[row].height = 15 * max(1 + len(str(val)) // 120, 1 + len(lbl) // 24)
                    row += 1
                row += 1
            first = row
            for n, it in enumerate(c["items"][:1000], 1):
                bold = bool(it.get("isModel"))
                f = _font(9.5, bold)
                top = Alignment(vertical="top")
                _t(ws, row, ci["no"], n, font=_font(9.5, bold, MUTED), alignment=Alignment(horizontal="center", vertical="top"), border=BOX)
                _t(ws, row, ci["pn"], str(it.get("pn") or "")[:80], font=f, alignment=top, border=BOX)
                _t(ws, row, ci["desc"], str(it.get("desc") or "")[:1000], font=f, alignment=Alignment(vertical="top", wrap_text=True), border=BOX)
                _t(ws, row, ci["unit"], str(it.get("unit") or "")[:20], font=_font(9.5), alignment=Alignment(horizontal="center", vertical="top"), border=BOX)
                qv, pr, tot = _n(it.get("qty")), _n(it.get("price")), _n(it.get("total"))
                _t(ws, row, ci["qty"], qv, font=_font(9.5), number_format=_qty_fmt(qv), alignment=Alignment(horizontal="center", vertical="top"), border=BOX)
                if commercial:
                    lp = _n(it.get("listPrice"))
                    _t(ws, row, ci["list"], lp, font=_font(9.5, False, MUTED), number_format=money, alignment=top, border=BOX)
                    d = ws.cell(row=row, column=ci["disc"],
                                value=f'=IF(AND(ISNUMBER({L["list"]}{row}),ISNUMBER({L["price"]}{row}),{L["list"]}{row}>0),1-{L["price"]}{row}/{L["list"]}{row},"")'
                                if lp is not None else None)
                    d.number_format, d.font, d.border, d.alignment = "0.0%", _font(9.5, False, MUTED), BOX, Alignment(horizontal="center", vertical="top")
                _t(ws, row, ci["price"], pr, font=_font(9.5), number_format=money, alignment=top, border=BOX)
                cell = ws.cell(row=row, column=tcol)
                e, pcell = f"{L['qty']}{row}", f"{L['price']}{row}"
                cell.value = f"=IF(AND(ISNUMBER({e}),ISNUMBER({pcell})),{e}*{pcell},{tot if tot is not None else 0})" if pr is not None else tot
                cell.number_format, cell.font, cell.border, cell.alignment = money, f, BOX, top
                _t(ws, row, ci["note"], str(it.get("module") or "")[:60], font=_font(8.5, False, MUTED), border=BOX,
                   alignment=Alignment(vertical="top", wrap_text=True))
                ws.row_dimensions[row].height = max(15, 13 * (1 + len(str(it.get("desc") or "")) // 80))
                row += 1
            last = row - 1
            per_unit = c.get("priceBasis") == "per_unit" and int(qty) > 1
            T = L["total"]
            totals = [(f"Cộng {roman}.{j}" + (" — 1 thiết bị" if per_unit else ""), f"=SUM({T}{first}:{T}{last})")]
            if per_unit:
                totals.append((f"Thành tiền {roman}.{j} — {qty} thiết bị", f"={T}{row}*{qty}"))
            for lbl, formula in totals:
                _total_row(ws, row, lbl, formula, ncol, tcol, money, LIGHT, NAVY, 10)
                row += 1
            sub_cells.append(f"{T}{row - 1}")
            cfg_total_cells.append((f"{roman}.{j}", str(c.get("title") or "")[:150], label, qty, f"{T}{row - 1}", c.get("summary") or []))
            row += 1
        ct = ws.cell(row=cat_row, column=tcol, value="=" + "+".join(sub_cells))   # category subtotal on its band
        ct.number_format, ct.font = money, _font(11, True, WHITE)
        ct.alignment = Alignment(vertical="center")
        cat_total_cells.append((f"{roman}. {label}", f"{L['total']}{cat_row}"))

    # grand totals
    grand = row
    _total_row(ws, row, "TỔNG CỘNG" + (" (chưa VAT)" if vat else ""), "=" + "+".join(c for _, c in cat_total_cells) if cat_total_cells else 0,
               ncol, tcol, money, NAVY, WHITE, 11)
    row += 1
    if vat:
        T = L["total"]
        _total_row(ws, row, f"VAT {vn_g(vat)}%", f"=ROUND({T}{grand}*{vat:g}/100,{2 if currency == 'USD' else 0})", ncol, tcol, money, LIGHT, NAVY, 10.5)
        _total_row(ws, row + 1, "TỔNG CỘNG (gồm VAT)", f"={T}{grand}+{T}{row}", ncol, tcol, money, NAVY, WHITE, 11)
        row += 2
    _print_setup(ws, landscape=commercial)
    _footer(ws, title)
    ws.sheet_view.zoomScale = 100

    # ------------------------------------------------ Tổng hợp: one column grid for the three tables
    s = wb.create_sheet("Tổng hợp")
    r = _sheet_title(s, "TỔNG HỢP" + (f" — {name}" if name else ""), sub, 7)
    for col, w in zip("ABCDEFG", (8, 48, 12, 12, 18, 10, 64)):
        s.column_dimensions[col].width = w

    def head(r: int, labels: List[str]) -> int:
        for i, h in enumerate(labels, 1):
            _t(s, r, i, h, font=_font(10, True, WHITE), fill=_fill(NAVY), border=BOX,
               alignment=Alignment(horizontal="center", vertical="center", wrap_text=True))
        s.row_dimensions[r].height = 22
        return r + 1

    def num(r: int, col: int, value: Any, fmt: str, bold: bool = False, color: str = INK) -> None:
        c = s.cell(row=r, column=col, value=value)                   # formulas / numbers only (never vendor text)
        c.number_format, c.border, c.font, c.alignment = fmt, BOX, _font(10, bold, color), Alignment(vertical="top")

    def share(r: int, total: str) -> None:
        num(r, 6, f"=IF({total}=0,0,E{r}/{total})", "0.0%")

    r = _section(s, r, "Theo đầu mục", 7)
    r = head(r, ["Mục", "Đầu mục", "Số cấu hình", "Số thiết bị", f"Thành tiền ({currency})", "Tỷ trọng"])
    first, last = r, r + len(cat_total_cells) - 1
    total_ref = f"$E${last + 1}"
    for lbl, ref in cat_total_cells:
        roman, _, cat = lbl.partition(". ")
        cfgs = [x for x in cfg_total_cells if x[2] == cat]
        _t(s, r, 1, roman, font=_font(10, True, NAVY), border=BOX, alignment=Alignment(horizontal="center"))
        _t(s, r, 2, cat, font=_font(10, True), border=BOX)
        num(r, 3, len(cfgs), "#,##0")
        num(r, 4, sum(int(x[3] or 1) for x in cfgs), "#,##0")
        num(r, 5, f"='BOM'!{ref}", money)
        share(r, total_ref)
        r += 1
    _t(s, r, 1, "TỔNG CỘNG" + (" (chưa VAT)" if vat else ""), font=_font(10.5, True, WHITE))
    s.merge_cells(start_row=r, start_column=1, end_row=r, end_column=4)
    num(r, 5, f"=SUM(E{first}:E{last})" if cat_total_cells else 0, money, True, WHITE)
    for col in range(1, 7):
        s.cell(row=r, column=col).fill = _fill(NAVY)
    r += 2

    # cost classes (TCO input): sums over the raw-data sheet, so the split follows the lines as read
    raw_rows = _raw_rows(configs)
    n = max(2, len(raw_rows) + 1)
    rng = lambda col: f"'Dữ liệu gốc'!${col}$2:${col}${n}"  # noqa: E731
    r = _section(s, r, "Theo loại chi phí — đầu vào TCO", 7)
    r = head(r, ["", "Loại chi phí", "Số dòng", "", f"Thành tiền ({currency})", "Tỷ trọng"])
    for _, lbl in COST_CLASSES:
        if not any(x[8] == lbl for x in raw_rows):
            continue
        s.cell(row=r, column=1).border = s.cell(row=r, column=4).border = BOX
        _t(s, r, 2, lbl, font=_font(10), border=BOX)
        num(r, 3, f"=COUNTIF({rng('I')},B{r})", "#,##0")
        num(r, 5, f"=SUMIF({rng('I')},B{r},{rng('K')})", money)
        share(r, total_ref)
        r += 1
    r += 1

    r = _section(s, r, "Chi tiết cấu hình", 7)
    r = head(r, ["Mục", "Cấu hình", "SL", "", f"Thành tiền ({currency})", "", "Thông số chính (mỗi thiết bị)"])
    for no, ttl, _cat, qty, ref, summ in cfg_total_cells:
        brief = " · ".join(f"{a}: {b}" for a, b in summ if a not in ("Model", "Số lượng") and not a.startswith(("Giá", "Thành tiền")))[:600]
        _t(s, r, 1, no, font=_font(9.5, False, MUTED), border=BOX, alignment=Alignment(horizontal="center", vertical="top"))
        _t(s, r, 2, ttl, font=_font(9.5, True), border=BOX, alignment=Alignment(wrap_text=True, vertical="top"))
        num(r, 3, qty, "#,##0")
        s.cell(row=r, column=4).border = s.cell(row=r, column=6).border = BOX
        num(r, 5, f"='BOM'!{ref}", money)
        _t(s, r, 7, brief, font=_font(9), border=BOX, alignment=Alignment(wrap_text=True, vertical="top"))
        s.row_dimensions[r].height = max(16, 13 * max(1 + len(brief) // 90, 1 + len(ttl) // 50))
        r += 1
    _print_setup(s, landscape=True)
    _footer(s, title)

    # ------------------------------------------------ Dữ liệu gốc
    g = wb.create_sheet("Dữ liệu gốc")
    heads = ["Đầu mục", "Cấu hình", "P/N", "Mô tả", "ĐVT", "SL", "Đơn giá", "Thành tiền", "Loại chi phí", "Số tháng", "Thành tiền cả cấu hình"]
    for i, (h, w) in enumerate(zip(heads, [22, 30, 18, 70, 8, 8, 14, 16, 22, 10, 18]), 1):
        g.column_dimensions[get_column_letter(i)].width = w
        _t(g, 1, i, h, font=_font(10, True, WHITE), fill=_fill(NAVY), alignment=Alignment(vertical="center", wrap_text=True))
    for rr, vals in enumerate(raw_rows, 2):
        for i, v in enumerate(vals, 1):
            c = _t(g, rr, i, v, font=_font(9))
            if i in (7, 8, 11):
                c.number_format = money
    g.freeze_panes = "A2"
    g.auto_filter.ref = f"A1:K{max(1, len(raw_rows) + 1)}"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _raw_rows(configs: List[Dict[str, Any]]) -> List[list]:
    """The lines as read, with the cost class and the line total for the whole configuration
    (per-unit price bases × number of units) — the source of the cost-class table."""
    out = []
    for c in configs:
        k = int(c.get("qty") or 1) if c.get("priceBasis") == "per_unit" else 1
        for it in c["items"][:1000]:
            tot = _n(it.get("total"))
            cls = it.get("costClass") if it.get("costClass") in COST_CLASS_LABELS else "hw"
            out.append([CATEGORY_LABELS.get(c.get("category"), "Khác"), str(c.get("title") or "")[:150], str(it.get("pn") or "")[:80],
                        str(it.get("desc") or "")[:1000], str(it.get("unit") or "")[:20], _n(it.get("qty")), _n(it.get("price")), tot,
                        COST_CLASS_LABELS[cls], _n(it.get("termMonths")), tot * k if tot is not None else None])
    return out


def _qty_fmt(q: Optional[float]) -> str:
    """Whole quantities show without a decimal point. Excel renders "#,##0.##" on 2 as "2." (trailing
    separator), so that format is only used when the quantity really has a fraction."""
    if q is not None and float(q).is_integer():
        return "#,##0"
    return "#,##0.##"


def _n(v: Any) -> Optional[float]:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return v if abs(v) < 1e15 else None
    from .shared.text import parse_number
    d = parse_number(v)
    return float(d) if d is not None else None


__all__ = ["build_bom_xlsx", "BLUE", "FAINT"]
