"""excel_style._write_rows copies a column's first cell style to the rest: every cell must look as before."""
import datetime as dt
import io

from openpyxl import Workbook, load_workbook

from app.excel_style import FONT, NAVY, OK, SURFACE2, _sheet_title, _write_rows, to_bytes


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
    assert ws.cell(2, 3).number_format == ws.cell(3, 3).number_format == "dd/mm/yyyy hh:mm"
    assert ws.cell(2, 6).is_date and ws.cell(4, 6).is_date and ws.cell(4, 3).number_format == "General"
    ws.cell(3, 1).fill = ws.cell(3, 1).fill.copy(fgColor="FFFF0000", fill_type="solid")       # callers colour cells after
    assert ws.cell(2, 1).fill.fill_type is None and ws.cell(4, 1).fill.fill_type is None


DOC = {"numbered": True, "code": "ITD-BC-HT-01", "version": "0.1", "classification": "HẠN CHẾ", "logo": None}


def test_values_of_the_api_become_readable_cells():
    ws = Workbook().active
    _write_rows(ws, 1, ["Mức", "Lúc", "Ngày", "Giờ địa phương", "Số"],
                [["AN TOÀN", "2026-12-25T19:30:00+00:00", "2026-12-26", "2026-12-26T02:30", 3], ["khác", "2026-12-25T19:30:00Z", "2026-13-45", None, 2.5]], {5: "#,##0.0"})
    assert ws["A2"].font.color.rgb == "00" + OK and ws["A3"].fill.fill_type is None
    assert ws["B2"].value == ws["B3"].value == dt.datetime(2026, 12, 26, 2, 30) and ws["C2"].value == dt.date(2026, 12, 26)
    assert ws["C3"].value == "2026-13-45" and ws["D2"].value == "2026-12-26T02:30"           # not a date · a time without an offset may be local already
    assert (ws["E2"].number_format, ws["E3"].number_format) == ("#,##0", "#,##0.0")
    assert (ws["E1"].alignment.horizontal, ws["A1"].alignment.horizontal, ws["A1"].fill.fgColor.rgb) == ("right", "left", "00" + SURFACE2)


def test_dates_excel_cannot_hold_stay_text_and_a_date_never_takes_a_number_format():
    ws = Workbook().active
    odd = ["9999-12-31T23:59:59Z", "0001-01-01T00:00:00Z", "1800-01-01"]
    _write_rows(ws, 1, ["Ngày"], [[v] for v in odd] + [["2026-12-26"]], {1: "#,##0"})
    assert [ws.cell(r, 1).value for r in (2, 3, 4)] == odd
    assert ws["A5"].is_date and ws["A5"].number_format == "dd/mm/yyyy"


def _saved(wb, doc=DOC):
    return load_workbook(io.BytesIO(to_bytes(wb, doc)))


def test_common_frame_of_every_sheet():
    wb = Workbook()
    ws = wb.active
    r = _sheet_title(ws, "Báo cáo", "Tháng 12", 3)
    _write_rows(ws, r, ["Tên", "Ghi chú", "Số"], [["a", "một đoạn chữ rất dài so với cột của nó", 1]])
    bare = wb.create_sheet("Phụ")
    bare["A1"] = "x"
    bare.oddFooter.left.text = "riêng"
    out = _saved(wb)
    a, b = out.worksheets
    assert a["A3"].value == "Mã tài liệu: ITD-BC-HT-01   ·   Phiên bản: 0.1   ·   Phân loại: HẠN CHẾ" and "A3:C3" in [str(x) for x in a.merged_cells.ranges]
    assert a["C3"].border.bottom.color.rgb == "00" + NAVY and a.print_title_rows == "$4:$4"
    assert a["B5"].alignment.wrap_text and a.row_dimensions[5].height > 60                    # 39 characters in a column of 8.5
    for x in (a, b):
        assert (str(x.page_setup.paperSize), x.page_setup.fitToWidth, x.oddFooter.center.text, x.oddFooter.right.text) == ("9", 1, "&BHẠN CHẾ", "Trang &P / &N")
    assert (a.oddFooter.left.text, b.oddFooter.left.text, out.properties.creator) == ("ITD-BC-HT-01 · phiên bản 0.1 · &A", "riêng", "ICO")
    assert _saved(wb, None) and ws["A3"].value.startswith("Mã tài liệu")


def test_wide_sheet_keeps_its_title_on_the_first_page():
    wb = Workbook()
    ws = wb.active
    r = _sheet_title(ws, "Rộng", "", 40)
    for c in ws.iter_cols(min_col=1, max_col=40, min_row=r, max_row=r):
        ws.column_dimensions[c[0].column_letter].width = 15                                   # 600 characters: three landscape pages across
    _write_rows(ws, r, [f"C{i}" for i in range(40)], [list(range(40))])
    out = _saved(wb).active
    assert out.page_setup.fitToWidth == 3 and "A1:M1" in [str(x) for x in out.merged_cells.ranges]
    assert out["AN3"].border.bottom.style == "medium"                                         # the rule still runs over the whole table


def test_data_file_has_no_code():
    wb = Workbook()
    _sheet_title(wb.active, "T", "s", 2)
    out = _saved(wb, {**DOC, "numbered": False, "code": None, "version": None}).active
    assert out["A3"].value == "Phân loại: HẠN CHẾ" and out.oddFooter.left.text == "ICO · &A"


def test_a_sheet_of_too_many_columns_is_refused_and_user_text_in_a_tile_is_no_formula():
    import pytest
    from pydantic import ValidationError
    from app.excel_style import _section, _tile
    from app.routers.export import XlsxPayload
    with pytest.raises(ValidationError):
        XlsxPayload(sheets=[{"name": "a", "columns": [{"key": "", "label": ""}] * 301, "rows": []}])
    ws = Workbook().active
    _tile(ws, 1, 1, 2, "Host", "=1+1", "=HYPERLINK(1)")
    _section(ws, 5, "=1", 2)
    assert {ws[a].data_type for a in ("A2", "A3", "A5")} == {"s"}
