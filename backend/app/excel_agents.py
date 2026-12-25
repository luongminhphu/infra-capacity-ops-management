"""Excel "Tuân thủ agent tiêu chuẩn": summary, matrix, gaps, exemptions, sources; same numbers as std_agents.compliance.build."""
from typing import Any, Dict

from openpyxl import Workbook

from .documents.service import frame
from .excel_style import _sheet_title, _widths, _write_rows, to_bytes
from .report_agents import exempt_lines, gap_lines, na_lines, owner_text, state_text, unmatched_lines
from .shared.levels import LEVEL_TEXT


def build_xlsx(d: Dict[str, Any]) -> bytes:
    agents, t = d["agents"], d["total"]
    wb = Workbook()
    ws = wb.active
    ws.title = "Tóm tắt"
    row = _sheet_title(ws, "Tuân thủ agent tiêu chuẩn", f"{d['conclusion']} Phạm vi: {d.get('ownerScope') or 'toàn bộ'}.", 13)
    _write_rows(ws, row, ["Agent", "Nguồn", "Đạt", "Mất liên lạc", "Thiếu", "Chưa rõ", "Miễn trừ", "Không áp dụng", "% đạt", "Mức",
                              "Tổng agent", "Agent đã ghép VM", "Agent không khớp VM"],
                [[s["label"], "Đã khai báo" if s["configured"] else "Chưa khai báo", s["ok"], s["stale"], s["missing"], s["unknown"], s["exempt"], s["na"],
                  s["pct"], LEVEL_TEXT.get(s["level"], ""), s.get("agentsTotal"), s.get("agentsMatched"), s.get("agentsUnmatched")] for s in d["stats"]]
                + [["Tất cả agent (VM đạt đủ)", "", t["full"], "", "", "", "", "", t["pct"], LEVEL_TEXT.get(t["level"], ""), "", "", ""]], fmts={9: "0.0"})
    _widths(ws, {"A": 28, "B": 16, "C": 10, "D": 14, "E": 10, "F": 10, "G": 10, "H": 16, "I": 9, "J": 14, "K": 12, "L": 18, "M": 20})
    wm = wb.create_sheet("Ma trận")
    r = _sheet_title(wm, "Ma trận VM × agent", "Ghép theo tên = độ tin cậy vừa", 7 + len(agents))
    _write_rows(wm, r, ["VM", "IP", "Cluster", "Hệ thống", "Owner", "HĐH"] + [a["label"] for a in agents] + ["Đạt"],
                [[v["name"], v.get("ip"), v.get("cluster"), v.get("system"), owner_text(v), v.get("os")] + [state_text(v["cells"][a["code"]]) for a in agents]
                 + [f"{v['okCount']}/{v['applicable']}"] for v in d["rows"]])
    _widths(wm, {"A": 28, "B": 16, "C": 18, "D": 24, "E": 24, "F": 26, **{chr(71 + i): 22 for i in range(len(agents))}, chr(71 + len(agents)): 8})
    wg = wb.create_sheet("VM thiếu agent")
    r = _sheet_title(wg, "VM thiếu agent hoặc mất liên lạc", "Mỗi dòng một VM × agent", 7)
    _write_rows(wg, r, ["VM", "IP", "Owner", "Agent", "Trạng thái", "Liên lạc cuối", "Nguồn"],
                [[g["vm"], g["ip"], g["owner"], g["agent"], g["state"], g["lastCheckin"], g["source"]] for g in gap_lines(d)])
    _widths(wg, {"A": 28, "B": 16, "C": 24, "D": 14, "E": 14, "F": 22, "G": 18})
    we = wb.create_sheet("Miễn trừ")
    r = _sheet_title(we, "Miễn trừ còn hạn", "Do admin khai; hết hạn thì VM tính lại như thường", 6)
    _write_rows(we, r, ["VM", "IP", "Agent", "Lý do", "Người đặt", "Hết hạn"],
                [[x["vm"], x["ip"], x["agent"], x["reason"], x["by"], x["expiresOn"]] for x in exempt_lines(d)])
    _widths(we, {"A": 28, "B": 16, "C": 14, "D": 50, "E": 18, "F": 14})
    wn = wb.create_sheet("Nguồn dữ liệu")
    r = _sheet_title(wn, "Nguồn dữ liệu", "Nguồn chưa khai báo thì cột agent không tính", 5)
    _write_rows(wn, r, ["Agent", "Nguồn", "Mô tả", "Ô chưa rõ", "Ô ghép yếu (đang đạt)"],
                [[s["label"], "Đã khai báo" if s["configured"] else "Chưa khai báo", s["desc"], s["unknown"], s["weak"]] for s in d["stats"]])
    _widths(wn, {"A": 16, "B": 16, "C": 26, "D": 12, "E": 22})
    wu = wb.create_sheet("Agent không khớp VM")
    r = _sheet_title(wu, "Agent không khớp VM", "Agent có trong nguồn nhưng không ghép được với VM nào", 8)
    _write_rows(wu, r, ["Agent", "Nguồn", "Máy", "IP", "HĐH", "Liên lạc cuối", "Trạng thái", "Lý do"],
                [[u["agent"], u["source"], u["hostname"], u["ips"], u["os"], u["lastCheckin"], u["state"], u["reason"]] for u in unmatched_lines(d)])
    _widths(wu, {"A": 14, "B": 18, "C": 28, "D": 24, "E": 26, "F": 22, "G": 14, "H": 40})
    wa = wb.create_sheet("VM không áp dụng")
    r = _sheet_title(wa, "VM không áp dụng agent", "Appliance, thiết bị ngoài phạm vi HĐH, VM mới tạo: không tính vào mẫu số", 3)
    _write_rows(wa, r, ["VM", "IP", "Lý do"], [[x["vm"], x["ip"], x["reason"]] for x in na_lines(d)])
    _widths(wa, {"A": 28, "B": 16, "C": 60})
    return to_bytes(wb, frame("agents"))
