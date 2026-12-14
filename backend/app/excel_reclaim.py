"""Excel "Dọn rác hệ thống" — same rows as showback/reclaim.report (page Hệ thống & Owner → Dọn rác hệ thống)."""
from typing import Any, Dict

from openpyxl import Workbook

from .excel_style import _sheet_title, _widths, _write_rows, to_bytes
from .shared.text import vn_num


def build_xlsx(d: Dict[str, Any]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Đề xuất"
    row = _sheet_title(ws, "Dọn rác hệ thống — tiết kiệm mỗi tháng (đ)",
                       f"{d['total']['count']} đề xuất · {vn_num(d['total']['saving'])} đ / tháng theo đơn giá showback năm {d['year']}", 10)
    _write_rows(ws, row, ["Đề xuất", "Mã đối soát", "Đối tượng", "IP", "vCenter", "Hệ thống", "Owner", "Lý do", "vCPU sau", "Tiết kiệm / tháng (đ)"],
                [[r["kindLabel"], r["code"], r["vm"], r["ip"], r["vcenterKey"],
                  f"{r['system']['code']} — {r['system']['name']}" if r["system"] else "hạ tầng" if r["kind"] == "empty_datastore" else "", (r["system"] or {}).get("ownerEmail"),
                  r["reason"], r["vcpuAfter"], r["saving"]] for r in d["items"]])
    _widths(ws, {"A": 22, "B": 12, "C": 28, "D": 16, "E": 10, "F": 30, "G": 28, "H": 50, "I": 9, "J": 18})
    ws2 = wb.create_sheet("Theo hệ thống")
    r2 = _sheet_title(ws2, "Tiết kiệm theo hệ thống", "Gửi owner xác nhận trong kỳ rà soát", 4)
    _write_rows(ws2, r2, ["Hệ thống", "Owner", "Số đề xuất", "Tiết kiệm / tháng (đ)"],
                [[g["system"], g["owner"], g["count"], g["saving"]] for g in d["bySystem"]])
    _widths(ws2, {"A": 36, "B": 30, "C": 12, "D": 20})
    return to_bytes(wb)
