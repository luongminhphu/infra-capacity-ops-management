"""Excel "Kế hoạch tối ưu VM": contention/advice.plan_report, one row per step."""
from typing import Any, Dict

from openpyxl import Workbook

from .excel_style import _sheet_title, _widths, _write_rows, to_bytes
from .shared.levels import LEVEL_TEXT
from .shared.text import vn_num
from .timeutil import parse_iso_to_vn_str


def build_xlsx(d: Dict[str, Any]) -> bytes:
    s, wb = d["summary"], Workbook()
    ws = wb.active
    ws.title = "Kế hoạch"
    r = _sheet_title(ws, "Kế hoạch tối ưu VM", f"{s['vms']} VM · tiết kiệm {vn_num(s['saving'])} đ / tháng · chi phí thêm {vn_num(s['cost'])} đ / tháng theo đơn giá showback năm {d['year']}", 12)
    _write_rows(ws, r, ["VM", "IP", "vCenter", "Cluster", "Hệ thống", "Trạng thái", "Bước", "Việc", "Tắt VM", "Tiết kiệm / tháng (đ)", "Chi phí thêm / tháng (đ)", "Giúp giảm nghẽn"],
                [[x["name"], x["ip"], x["vcenterKey"], x["cluster"], x["system"], LEVEL_TEXT.get(x["level"], "chưa đo"), i, p["text"], "Có" if p["off"] else "",
                  p.get("saving"), p.get("cost"), x["helps"]] for x in d["rows"] for i, p in enumerate(x["steps"], 1)])
    _widths(ws, {"A": 30, "B": 16, "C": 12, "D": 20, "E": 30, "F": 16, "G": 7, "H": 60, "I": 9, "J": 18, "K": 18, "L": 44})
    ws2 = wb.create_sheet("Chưa xét giảm vCPU")
    r = _sheet_title(ws2, "VM chưa xét giảm vCPU", "Mức CPU đo được có thể thấp hơn nhu cầu thật: xử lý lý do trước", 6)
    _write_rows(ws2, r, ["VM", "IP", "vCenter", "Hệ thống", "vCPU", "Lý do"], [[x["vm"], x["ip"], x["vcenterKey"], x["system"], x["vcpu"], x["reason"]] for x in d["held"]])
    _widths(ws2, {"A": 30, "B": 16, "C": 12, "D": 30, "E": 8, "F": 70})
    ws3 = wb.create_sheet("Trước - sau khi cắt")
    r = _sheet_title(ws3, "Trước và sau khi cắt vCPU / RAM", "So 7 ngày trước với 7 ngày gần nhất, từ ngày 7 tới ngày 30 sau khi cắt", 7)
    _write_rows(ws3, r, ["VM", "IP", "vCenter", "Hệ thống", "Đã đổi", "Ngày", "Trước / sau"],
                [[x["name"], x["ip"], x["vcenterKey"], x["system"], x["evidence"], parse_iso_to_vn_str(x["doneAt"], "%d/%m/%Y"), x["effect"]["text"]] for x in d["cuts"]])
    _widths(ws3, {"A": 30, "B": 16, "C": 12, "D": 30, "E": 36, "F": 13, "G": 80})
    return to_bytes(wb)
