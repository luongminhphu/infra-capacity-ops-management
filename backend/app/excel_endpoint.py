"""Excel "Bảo vệ endpoint" — agents, VM without agent, alerts of 30 days; same numbers as endpoint.service.report."""
from typing import Any, Dict

from openpyxl import Workbook

from .excel_style import _sheet_title, _widths, _write_rows, to_bytes
from .shared.levels import LEVEL_TEXT

HEALTH = {"good": "Tốt", "suspicious": "Đáng ngờ", "bad": "Xấu", "unknown": "Chưa rõ"}


def build_xlsx(d: Dict[str, Any]) -> bytes:
    k = d["kpi"]
    wb = Workbook()
    ws = wb.active
    ws.title = "Agent"
    row = _sheet_title(ws, "Bảo vệ endpoint — agent Sophos",
                       f"{k['endpoints']} agent · {k['vmsMissing']} VM thiếu agent · {k['unhealthy']} không khoẻ", 9)
    _write_rows(ws, row, ["Endpoint", "VM", "IP", "HĐH", "Sức khoẻ", "Tamper protection", "Phiên bản agent", "Liên lạc cuối", "Nguồn"],
                [[e["hostname"], (e["vm"] or {}).get("name"), (e["vm"] or {}).get("ip"), e["os"], HEALTH.get(e["health"], e["health"]),
                  "Tắt" if e["tamper"] is False else "Bật" if e["tamper"] else "", e["agentVersion"], e["lastSeenAt"], e["sourceKey"]]
                 for e in d["endpoints"]])
    _widths(ws, {"A": 26, "B": 26, "C": 16, "D": 28, "E": 11, "F": 12, "G": 14, "H": 20, "I": 12})
    wm = wb.create_sheet("VM chưa có agent")
    r2 = _sheet_title(wm, "VM máy chủ chưa có agent Sophos", "Quy tắc P01 — mức VƯỢT NGƯỠNG khi VM thuộc hệ thống mức 1–2", 4)
    _write_rows(wm, r2, ["Mã đối soát", "Mức", "VM", "IP"],
                [[m["code"], LEVEL_TEXT.get(m["level"], ""), (m["vm"] or {}).get("name"), (m["vm"] or {}).get("ip")] for m in d["missing"]])
    _widths(wm, {"A": 12, "B": 14, "C": 30, "D": 16})
    wa = wb.create_sheet("Cảnh báo 30 ngày")
    r3 = _sheet_title(wa, "Cảnh báo Sophos 30 ngày", "Mức cao = VƯỢT NGƯỠNG, trung bình = CẢNH BÁO", 7)
    _write_rows(wa, r3, ["Thời điểm", "Mức", "Máy", "VM", "IP", "Loại", "Nội dung"],
                [[a["at"], LEVEL_TEXT.get(a["level"], ""), a["hostname"], (a["vm"] or {}).get("name"), (a["vm"] or {}).get("ip"),
                  a["type"], a["description"]] for a in d["alerts"]])
    _widths(wa, {"A": 20, "B": 14, "C": 24, "D": 24, "E": 16, "F": 30, "G": 70})
    return to_bytes(wb)
