"""excel_style._write_rows copies a column's first cell style to the rest: every cell must look as before."""
import datetime as dt

from openpyxl import Workbook

from app.excel_style import FONT, _write_rows


def _look(c):
    return (c.font.name, c.font.sz, c.font.b, c.alignment.vertical, c.alignment.wrap_text, c.number_format, c.data_type)


def test_every_cell_keeps_font_alignment_format_and_dates():
    ws = Workbook().active
    rows = [["a", 1, dt.datetime(2026, 12, 1, 8, 30), 0.5, "=SUM(A1)", dt.date(2026, 1, 2)],
            ["b", 2.5, dt.datetime(2026, 12, 2), 0.25, "=cmd|' /C calc'!A0", None],
            ["c", None, None, 1, "x", dt.date(2026, 3, 4)]]
    last = _write_rows(ws, 1, ["T", "N", "Lúc", "Tỷ lệ", "Ghi chú", "Ngày"], rows, fmts={4: "0.0%"}, wrap_cols=(5,))
    assert last == 4
    for r in range(2, 5):
        assert _look(ws.cell(r, 1))[:5] == (FONT, 10, False, "top", False)
        assert ws.cell(r, 4).number_format == "0.0%"
        assert ws.cell(r, 5).alignment.wrap_text is True and ws.cell(r, 5).data_type == "s"   # formula-like text stays text
    assert ws.cell(2, 3).number_format == ws.cell(3, 3).number_format != "General"            # dates keep openpyxl's format
    assert ws.cell(2, 6).is_date and ws.cell(4, 6).is_date and ws.cell(4, 3).number_format == "General"
    ws.cell(3, 1).fill = ws.cell(3, 1).fill.copy(fgColor="FFFF0000", fill_type="solid")       # callers colour cells after
    assert ws.cell(2, 1).fill.fill_type is None and ws.cell(4, 1).fill.fill_type is None
