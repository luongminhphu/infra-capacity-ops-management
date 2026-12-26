"""Excel "Dọn rác hệ thống" — same rows as showback/reclaim.report (page Hệ thống & Owner → Dọn rác hệ thống)."""
from typing import Any, Dict, List

from openpyxl import Workbook

from .documents.service import frame
from .excel_style import _sheet_title, _widths, _write_rows, to_bytes
from .shared.text import vn_num
from .showback.calc import system_label
from .timeutil import parse_iso_to_vn_str


def held_sheet(wb: Workbook, held: List[Dict[str, Any]]) -> None:
    """showback/reclaim.held, also in the workbook Kế hoạch tối ưu VM."""
    ws = wb.create_sheet("Chưa xét giảm vCPU")
    row = _sheet_title(ws, "VM chưa xét giảm vCPU", "Mức CPU đo được có thể thấp hơn nhu cầu thật: xử lý lý do trước", 6)
    _write_rows(ws, row, ["VM", "IP", "vCenter", "Hệ thống", "vCPU", "Lý do"],
                [[r["vm"], r["ip"], r["vcenterKey"], system_label(r, ""), r["vcpu"], r["reason"]] for r in held])
    _widths(ws, {"A": 30, "B": 16, "C": 12, "D": 30, "E": 8, "F": 70})


def build_xlsx(d: Dict[str, Any]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Đề xuất"
    row = _sheet_title(ws, "Dọn rác hệ thống — tiết kiệm mỗi tháng (đ)",
                       f"{d['total']['count']} đề xuất · {vn_num(d['total']['saving'])} đ / tháng theo đơn giá showback năm {d['year']}", 11)
    _write_rows(ws, row, ["Đề xuất", "Mã đối soát", "Đối tượng", "IP", "vCenter", "Hệ thống", "Owner", "Lý do", "vCPU sau", "Tiết kiệm / tháng (đ)", "Giúp giảm nghẽn"],
                [[r["kindLabel"], r["code"], r["vm"], r["ip"], r["vcenterKey"],
                  system_label(r, "hạ tầng" if r.get("object") else ""), (r["system"] or {}).get("ownerEmail"),
                  r["reason"], r["vcpuAfter"], r["saving"], r.get("helps")] for r in d["items"]])
    _widths(ws, {"A": 22, "B": 12, "C": 28, "D": 16, "E": 10, "F": 30, "G": 28, "H": 50, "I": 9, "J": 18, "K": 44})
    ws2 = wb.create_sheet("Theo hệ thống")
    r2 = _sheet_title(ws2, "Tiết kiệm theo hệ thống", "Gửi owner xác nhận trong kỳ rà soát", 4)
    _write_rows(ws2, r2, ["Hệ thống", "Owner", "Số đề xuất", "Tiết kiệm / tháng (đ)"],
                [[g["system"], g["owner"], g["count"], g["saving"]] for g in d["bySystem"]])
    _widths(ws2, {"A": 36, "B": 30, "C": 12, "D": 20})
    if d["hostSaving"]:
        ws4 = wb.create_sheet("Bớt host")
        r4 = _sheet_title(ws4, "Dọn xong bớt được mấy host", "Tối đa, sau khi làm hết đề xuất trên VM đang bật; host còn lại đủ chỗ 12 tháng theo mức tăng đo được", 10)
        _write_rows(ws4, r4, ["vCenter", "Cluster", "Số host", "Bớt được khi chưa dọn", "Bớt được sau khi dọn", "Host bỏ", "CPU sau khi bớt (% ngưỡng)", "RAM sau khi bớt (% ngưỡng)",
                              "License VMware giảm (core, kỳ gia hạn)", "Chưa kết luận vì"],
                    [[r["vcenterKey"], r["cluster"], r["hosts"], r.get("today"), r.get("after"), ", ".join(r.get("removeHosts") or []), r.get("cpuPct"), r.get("ramPct"),
                      r.get("licenceCores"), r["why"]] for r in d["hostSaving"]["rows"] + d["hostSaving"]["unsure"]])
        _widths(ws4, {"A": 12, "B": 26, "C": 9, "D": 14, "E": 14, "F": 44, "G": 14, "H": 14, "I": 20, "J": 44})
    held_sheet(wb, d["held"])
    c = d["cleaned"]
    ws3 = wb.create_sheet("Đã dọn")
    y = c["year"]
    r3 = _sheet_title(ws3, "Đã dọn trong 12 tháng — mức tiết kiệm mỗi tháng (đ)",
                      f"{y['count']} việc · đã xác nhận {vn_num(y['saving'])} đ / tháng · chưa kiểm được {vn_num(y['savingUnsure'])} đ / tháng · "
                      f"{y['unsureCount']} VM rời danh sách chưa có gì xác nhận · {y['reverted']} việc đã quay lại (không tính tiền)", 14)
    _write_rows(ws3, r3, ["Việc", "Đối tượng", "IP", "vCenter", "Hệ thống", "Ngày dọn", "Ngày kết luận", "Trạng thái", "Đã xác nhận / tháng (đ)",
                          "Chưa kiểm được / tháng (đ)", "GB", "Người làm", "Căn cứ", "Trước / sau khi cắt"],
                [[r["kindLabel"], r["name"], r["ip"], r["vcenterKey"], r["system"], parse_iso_to_vn_str(r["doneAt"], "%d/%m/%Y"), parse_iso_to_vn_str(r["decidedAt"], "%d/%m/%Y"),
                  r["status"], r["saving"], r["savingUnsure"], r["sizeGb"], r["doneBy"], r["evidence"], (r["effect"] or {}).get("text")]
                 for r in c["items"]])
    _widths(ws3, {"A": 22, "B": 34, "C": 16, "D": 12, "E": 30, "F": 13, "G": 13, "H": 13, "I": 18, "J": 18, "K": 10, "L": 22, "M": 60, "N": 70})
    return to_bytes(wb, frame("reclaim"))
