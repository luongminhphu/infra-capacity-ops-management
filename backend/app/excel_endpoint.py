"""Excel "Bảo vệ endpoint" — agents, VM without agent, alerts of 30 days; same numbers as endpoint.service.report."""
from typing import Any, Dict

from openpyxl import Workbook

from .endpoint import HEALTH_TEXT
from .documents.service import frame
from .excel_style import _sheet_title, _widths, _write_rows, to_bytes
from .report_endpoint import BY, STATE, match_text
from .shared.levels import LEVEL_TEXT

CONF = {"high": "Cao", "medium": "Vừa", "low": "Thấp"}


def build_xlsx(d: Dict[str, Any]) -> bytes:
    k = d["kpi"]
    wb = Workbook()
    ws = wb.active
    ws.title = "Agent"
    row = _sheet_title(ws, "Bảo vệ endpoint — agent Sophos",
                       f"{k['endpoints']} agent · {'—' if k['vmsMissing'] is None else k['vmsMissing']} VM thiếu agent · {k['unhealthy']} không khoẻ · Phạm vi: {d.get('ownerScope') or 'toàn bộ'}", 10)
    _write_rows(ws, row, ["Endpoint", "VM", "IP", "HĐH", "Sức khoẻ", "Tamper protection", "Phiên bản agent", "Liên lạc cuối", "Nguồn", "Ghép VM"],
                [[e["hostname"], (e["vm"] or {}).get("name"), (e["vm"] or {}).get("ip"), e["os"], HEALTH_TEXT.get(e["health"], e["health"] or "").capitalize(),
                  "Tắt" if e["tamper"] is False else "Bật" if e["tamper"] else "", e["agentVersion"], e["lastSeenAt"], e["sourceKey"], match_text(e["match"])]
                 for e in d["endpoints"]])
    _widths(ws, {"A": 26, "B": 26, "C": 16, "D": 28, "E": 11, "F": 12, "G": 14, "H": 20, "I": 12, "J": 40})
    wx = wb.create_sheet("Đối soát agent ↔ VM")
    rx = _sheet_title(wx, "Đối soát agent Sophos ↔ VM", "Cách ghép, độ tin cậy và ứng viên; ghép tay thắng ghép tự động", 9)
    _write_rows(wx, rx, ["Endpoint", "Loại", "Trạng thái ghép", "VM", "IP VM", "Cách ghép", "Độ tin cậy", "Ứng viên", "Lý do"],
                [[e["hostname"] or e["endpointId"], e["type"], STATE.get(m["state"], m["state"]), (e["vm"] or {}).get("name"), (e["vm"] or {}).get("ip"),
                  " · ".join(BY.get(x, x) for x in m["matchedBy"]), CONF.get(m["confidence"], m["confidence"]),
                  "; ".join(f"{c['name']} ({c.get('ip') or '—'}) · {c['score']}" for c in m["candidates"]),
                  f"ghép tay bởi {m['pinnedBy']}" if m["state"] == "pinned" and m.get("pinnedBy") else m["reason"]]
                 for e in d["endpoints"] for m in (e["match"],)])
    _widths(wx, {"A": 26, "B": 12, "C": 16, "D": 26, "E": 16, "F": 18, "G": 12, "H": 60, "I": 40})
    wm = wb.create_sheet("VM chưa có agent")
    r2 = _sheet_title(wm, "VM máy chủ chưa có agent Sophos", "Quy tắc P01 — mức VƯỢT NGƯỠNG khi VM thuộc hệ thống mức 1–2", 4)
    _write_rows(wm, r2, ["Mã đối soát", "Mức", "VM", "IP"],
                [[m["code"] or "—", LEVEL_TEXT.get(m["level"], ""), (m["vm"] or {}).get("name"), (m["vm"] or {}).get("ip")] for m in d["missing"]])
    _widths(wm, {"A": 12, "B": 14, "C": 30, "D": 16})
    wa = wb.create_sheet("Cảnh báo 30 ngày")
    r3 = _sheet_title(wa, "Cảnh báo Sophos 30 ngày", "Mức cao chưa chặn = VƯỢT NGƯỠNG; đã chặn = THEO DÕI (trừ khi lặp ≥ 2 lần / 7 ngày)", 8)
    _write_rows(wa, r3, ["Thời điểm", "Mức", "Máy", "VM", "IP", "Loại", "Nội dung", "Đã chặn"],
                [[a["at"], LEVEL_TEXT.get(a["level"], ""), a["hostname"], (a["vm"] or {}).get("name"), (a["vm"] or {}).get("ip"),
                  a["type"], a["description"], "Có" if a.get("blocked") else "Không"] for a in d["alerts"]])
    _widths(wa, {"A": 20, "B": 14, "C": 24, "D": 24, "E": 16, "F": 30, "G": 70, "H": 10})
    return to_bytes(wb, frame("endpoint"))
