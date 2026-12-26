"""Excel "Khôi phục & DR" — same numbers as dr.service.report (page, PDF, Inbox). ICO v2 G9d."""
from typing import Any, Dict

from openpyxl import Workbook

from .documents.service import frame
from .excel_style import _sheet_title, _widths, _write_rows, to_bytes
from .shared.levels import LEVEL_TEXT

LV = {**LEVEL_TEXT, "na": "Không xác định"}


def build_xlsx(d: Dict[str, Any]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Theo hệ thống"
    r = _sheet_title(ws, "Khôi phục & DR theo hệ thống", "RPO theo mức quan trọng, bản immutable, diễn tập khôi phục"
                     + (f" · {d['ownerScope']}" if d.get("ownerScope") else ""), 12)
    _write_rows(ws, r, ["Mức", "Mã", "Hệ thống", "Mức quan trọng", "RPO (giờ)", "VM", "Có backup", "Có bản immutable", "Quá RPO",
                        "Diễn tập gần nhất", "Kết quả", "Lý do"],
                [[LV[s["level"]], s["code"], s["name"], s["criticality"], s["rpoHours"], s["vms"], s["protected"], s["immutable"], s["overRpo"],
                  (s["lastDrill"] or {}).get("on"), (s["lastDrill"] or {}).get("resultLabel"), "; ".join(s["reasons"])] for s in d["systems"]])
    _widths(ws, {"A": 14, "B": 11, "C": 30, "D": 10, "E": 9, "F": 7, "G": 10, "H": 12, "I": 9, "J": 14, "K": 14, "L": 50})
    wv = wb.create_sheet("VM")
    r = _sheet_title(wv, "VM của hệ thống — bản backup khôi phục được", "Catalog NetBackup 8 ngày gần nhất", 9)
    _write_rows(wv, r, ["Hệ thống", "VM", "IP", "vCenter", "Backup gần nhất", "Cách đây (giờ)", "Hết hạn", "Số bản", "Immutable"],
                [[s["code"], v["vm"], v.get("ip"), v["vcenterKey"], v["lastBackupAt"], v["hoursSince"], v["expiresAt"], v["copies"],
                  "Có" if v["immutable"] else ""] for s in d["systems"] for v in s["vmRows"]])
    _widths(wv, {"A": 11, "B": 32, "C": 15, "D": 10, "E": 22, "F": 12, "G": 22, "H": 8, "I": 10})
    wc = wb.create_sheet("VCSA")
    r = _sheet_title(wc, "Backup và sức khoẻ VCSA", "vSphere Automation API (chỉ đọc)", 7)
    _write_rows(wc, r, ["Mức", "vCenter", "Lịch backup", "Lần gần nhất", "Kết quả", "Thành công gần nhất", "Lý do"],
                [[LV[v["level"]], v["vcenterKey"], v["schedules"], v["lastJobAt"], v["lastJobStatus"], v["lastSuccessAt"], "; ".join(v["reasons"])]
                 for v in d["vcsa"]])
    _widths(wc, {"A": 14, "B": 14, "C": 10, "D": 22, "E": 12, "F": 22, "G": 60})
    wk = wb.create_sheet("Đĩa không backup")
    r = _sheet_title(wk, "Đĩa không nằm trong backup VMware", d["disks"]["note"], 10)
    _write_rows(wk, r, ["Kết luận", "VM", "IP", "vCenter", "Hệ thống", "Đĩa", "Loại", "GB", "Policy", "Việc cần làm"],
                [[v["stateLabel"], v["vm"], v["ip"], v["vcenterKey"], v["system"], x["name"], x["why"], x["gb"], ", ".join(v["policies"]), v["note"]]
                 for v in d["disks"]["rows"] for x in v["disks"]])
    _widths(wk, {"A": 28, "B": 32, "C": 15, "D": 10, "E": 30, "F": 16, "G": 14, "H": 10, "I": 36, "J": 60})
    wd = wb.create_sheet("Diễn tập")
    r = _sheet_title(wd, "Sổ diễn tập khôi phục", "", 9)
    _write_rows(wd, r, ["Ngày", "Hệ thống", "VM", "Người thực hiện", "Bản backup dùng", "RTO đo được (phút)", "Kết quả", "Biên bản", "Ghi chú"],
                [[x["on"], x["system"], x["vm"], x["performedBy"], x["backupRef"], x["rtoMinutes"], x["resultLabel"], x["evidence"], x["note"]]
                 for x in d["drills"]])
    _widths(wd, {"A": 12, "B": 30, "C": 26, "D": 22, "E": 24, "F": 14, "G": 14, "H": 30, "I": 40})
    return to_bytes(wb, frame("dr"))
