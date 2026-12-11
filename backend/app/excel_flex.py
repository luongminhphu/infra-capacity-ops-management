"""Excel "Flex Appliance" — same numbers as flex.service.report (page, PDF). N0b-2b."""
from typing import Any, Dict

from openpyxl import Workbook

from .excel_style import _sheet_title, _widths, _write_rows, to_bytes
from .report_flex import GB
from .shared.levels import LEVEL_TEXT
from .timeutil import parse_iso_to_vn_str as vn_time

_G = lambda v: None if v is None else round(v / GB, 1)  # noqa: E731
_L = lambda v: LEVEL_TEXT.get(v, "") if v else ""  # noqa: E731
_T = lambda v: vn_time(v) if v else ""  # noqa: E731


def _sheet(wb: Workbook, title: str, sub: str, head, rows, widths, first=False, wrap=()) -> None:
    ws = wb.active if first else wb.create_sheet()
    ws.title = title
    r = _sheet_title(ws, title, sub, len(head))
    _write_rows(ws, r, head, rows, wrap_cols=wrap)
    _widths(ws, widths)


def build_xlsx(d: Dict[str, Any]) -> bytes:
    wb = Workbook()
    ss = d["sources"]
    _sheet(wb, "Tổng quan", "Số GB là dung lượng cấp phát, không phải phần đã dùng", ["Nguồn", "Mức", "Cấp phát %", "Vật lý (GB)", "Cấp phát (GB)", "Còn trống (GB)", "Đọc lúc"],
           [[s["name"], _L(s["level"]), (s["capacity"] or {}).get("allocatedPct"), _G((s["capacity"] or {}).get("totalBytes")),
             _G((s["capacity"] or {}).get("allocatedBytes")), _G((s["capacity"] or {}).get("availableBytes")), _T(s["lastOkAt"])] for s in ss],
           {"A": 30, "B": 14, "C": 12, "D": 14, "E": 14, "F": 14, "G": 18}, first=True)
    _sheet(wb, "Vấn đề", "Mỗi dòng là một lý do khiến mức không phải AN TOÀN", ["Nguồn", "Mức", "Vấn đề", "Mô tả", "Node", "Từ khi"],
           [[s["name"], _L(i["level"]), i["title"], i["summary"], i["node"], _T(i["since"])] for s in ss for i in s["issues"]],
           {"A": 24, "B": 14, "C": 34, "D": 70, "E": 18, "F": 18}, wrap=(4,))
    _sheet(wb, "Linh kiện", "Mọi linh kiện Flex báo về, kể cả bình thường", ["Nguồn", "Node", "Enclosure", "Loại", "Linh kiện", "Mức", "Trạng thái", "Status", "Từ khi"],
           [[s["name"], n["name"], f"{e['kind']} {e['id']}", t["type"], c["id"], _L(c["level"]), c["state"], c["status"], _T(c["since"])]
            for s in ss for n in s["nodes"] for e in n["enclosures"] for t in e["types"] for c in t["components"]],
           {"A": 24, "B": 18, "C": 18, "D": 16, "E": 18, "F": 14, "G": 16, "H": 14, "I": 18})
    _sheet(wb, "Volume", "Dung lượng cấp phát của volume (không có phần đã dùng)", ["Nguồn", "Instance", "Loại", "Volume", "Mount", "Cấp phát (GB)", "Immutable"],
           [[s["name"], v["instance"], v["type"], v["name"], v["mount"], _G(v["sizeBytes"]), "Có" if v["immutable"] else "Không"]
            for s in ss if s["capacity"] for v in s["capacity"]["volumes"]],
           {"A": 24, "B": 24, "C": 14, "D": 24, "E": 24, "F": 14, "G": 12})
    _sheet(wb, "Instance", "IP lấy từ cấu hình mạng của instance", ["Nguồn", "Instance", "IP", "Hostname", "Ứng dụng", "Phiên bản", "Node", "Trạng thái"],
           [[s["name"], i.get("name"), ", ".join(i.get("ips") or []), i.get("hostname"), i.get("application"), i.get("version"), ", ".join(i.get("nodes") or []),
             ", ".join(f"{x.get('node')}: {x.get('status')}" for x in i.get("states") or [])] for s in ss for i in s["instances"]],
           {"A": 24, "B": 24, "C": 20, "D": 28, "E": 18, "F": 12, "G": 18, "H": 30})
    _sheet(wb, "Disk pool", "Disk pool NetBackup của primary chạy trên appliance", ["Nguồn", "Disk pool", "Loại", "Tổng (GB)", "Đã dùng (GB)", "Đã dùng %", "Trạng thái", "Đo lúc"],
           [[s["name"], p["name"], p["type"], _G(p["totalBytes"]), _G(p["usedBytes"]), p["usedPct"], p["state"], _T(p["capturedAt"])] for s in ss for p in s["nbuPools"] or []],
           {"A": 24, "B": 28, "C": 14, "D": 14, "E": 14, "F": 12, "G": 14, "H": 18})
    return to_bytes(wb)
