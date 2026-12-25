"""Excel "Mô phỏng sự cố" — same numbers as the PDF (report_outage) and GET /api/outage."""
from typing import Any, Dict

from openpyxl import Workbook

from .documents.service import frame
from .excel_style import _sheet_title, _widths, _write_rows, to_bytes
from .report_outage import STATE_TEXT, kpi_rows, note_lines, param_rows, scope_line
from .shared.levels import LEVEL_TEXT


def build_xlsx(d: Dict[str, Any]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Tóm tắt"
    r = _sheet_title(ws, "Mô phỏng sự cố", scope_line(d) + (f" · {d['ownerScope']}" if d.get("ownerScope") else ""), 3)
    r = _write_rows(ws, r, ["Chỉ số", "Giá trị", "Ghi chú"], [list(x) for x in kpi_rows(d)]) + 2
    r = _write_rows(ws, r, ["Giả định", "Giá trị", ""], [[a, b, ""] for a, b in param_rows(d)] + [["Lưu ý", x, ""] for x in note_lines(d)])
    _widths(ws, {"A": 32, "B": 70, "C": 36})
    unpriced = d["kpi"]["costMissing"] and not d["kpi"]["totalCost"]      # no unit price: blank, not 0
    wsys = wb.create_sheet("Hệ thống")
    r = _sheet_title(wsys, "Hệ thống bị ảnh hưởng", "Chạy lại và mất dữ liệu tính theo giờ", 9)
    _write_rows(wsys, r, ["Mức", "Hệ thống", "Mức quan trọng", "VM", "Chạy lại sau (giờ)", "Mất dữ liệu (giờ)", "Chi phí (đ)", "Lý do",
                          "Diễn tập gần nhất (RTO đo, giờ)"],
                [[LEVEL_TEXT.get(s["level"], ""), s["system"], s["criticality"], s["vms"], s["recoveryHours"], "mất hẳn" if s["dataLossHours"] is None else s["dataLossHours"], None if unpriced else s["cost"],
                  "; ".join(s["reasons"]), None if s.get("drillRtoMin") is None else s["drillRtoMin"] / 60] for s in d["systems"]],
                {5: "0.0", 6: "0.0", 7: "#,##0", 9: "0.0"})
    _widths(wsys, {"A": 14, "B": 30, "C": 10, "D": 7, "E": 14, "F": 14, "G": 16, "H": 60, "I": 16})
    wk = wb.create_sheet("Kịch bản")
    r = _sheet_title(wk, "Kịch bản phục hồi từng bước", "", 6)
    _write_rows(wk, r, ["Bước", "Việc", "Mục tiêu", "Bắt đầu (giờ)", "Xong (giờ)", "Ghi chú"],
                [[s["step"], s["task"], s["target"], s["startMin"] / 60, s["doneMin"] / 60, s["note"]] for s in d["scenario"]], {4: "0.0", 5: "0.0"})
    _widths(wk, {"A": 7, "B": 70, "C": 24, "D": 14, "E": 12, "F": 26})
    wv = wb.create_sheet("VM")
    r = _sheet_title(wv, "VM ngừng", "Theo thứ tự ưu tiên khôi phục", 11)
    _write_rows(wv, r, ["VM", "IP", "vCenter", "Hệ thống", "Mức quan trọng", "Trạng thái", "Lý do", "Đích", "Chạy lại sau (giờ)", "Mất dữ liệu (giờ)",
                        "Chi phí (đ)"],
                [[v["vm"], v["ip"], v["vcenterKey"], v["system"], v["criticality"], STATE_TEXT[v["state"]], v["reason"],
                  f"{v['target']['cluster']} · {v['target']['dsName']}" if v.get("target") else None,
                  None if v["doneMin"] is None else v["doneMin"] / 60, "mất hẳn" if v.get("lostData") else v["dataLossHours"], None if v.get("costMissing") else v["cost"]] for v in d["vms"]], {9: "0.0", 10: "0.0", 11: "#,##0"})
    _widths(wv, {"A": 32, "B": 15, "C": 12, "D": 26, "E": 10, "F": 26, "G": 50, "H": 30, "I": 14, "J": 14, "K": 14})
    wo = wb.create_sheet("Dữ liệu tắt")
    r = _sheet_title(wo, "VM tắt có đĩa trên datastore hỏng, VM chưa rõ datastore", "Không tính vào thời gian chạy lại", 5)
    _write_rows(wo, r, ["Loại", "VM", "IP", "vCenter", "Hệ thống"],
                [[kind, v["vm"], v["ip"], v["vcenterKey"], v["system"]] for kind, key in (("VM tắt, đĩa trên datastore hỏng", "dataOnly"), ("VM bật, chưa rõ datastore", "unknownDatastore"))
                 for v in d[key]])
    _widths(wo, {"A": 32, "B": 32, "C": 15, "D": 12, "E": 30})
    return to_bytes(wb, frame("outage"))
