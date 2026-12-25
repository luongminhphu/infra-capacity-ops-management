"""Excel "Đối soát cấp VM mới" — same numbers as itsm.fulfil.report (page, PDF, Inbox rule X07)."""
from typing import Any, Dict

from openpyxl import Workbook

from .documents.service import frame
from .excel_style import _sheet_title, _widths, _write_rows, to_bytes
from .itsm.fulfil import POINT_NAMES
from .report_provision import diffs


def build_xlsx(d: Dict[str, Any]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Phiếu"
    r = _sheet_title(ws, "Đối soát cấp VM mới — phiếu", "Phiếu ServiceDesk Plus ↔ VM thực tế", 8)
    _write_rows(ws, r, ["Phiếu SDP", "Tiêu đề", "Dự án", "Hệ thống", "Trạng thái", "Tạo", "Đóng", "Số dòng"],
                [[x["reqId"], x["subject"], x["project"], x["system"], x["statusLabel"], x["createdAt"], x["resolvedAt"], len(x["lines"])]
                 for x in d["requests"]])
    _widths(ws, {"A": 12, "B": 40, "C": 22, "D": 22, "E": 16, "F": 22, "G": 22, "H": 9})
    wl = wb.create_sheet("Dòng & điểm")
    r = _sheet_title(wl, "Đối soát cấp VM mới — dòng và điểm kiểm", "Mỗi điểm: ok / diff / nodata / wait / na", 12 + len(POINT_NAMES))
    _write_rows(wl, r, ["Phiếu SDP", "Dòng", "VM", "IP phiếu", "IP thực tế", "Trạng thái", "Điểm lệch", "Cơ sở", *POINT_NAMES.values()],
                [[x["reqId"], ln["lineNo"], ln["vmName"], ln["requestedIp"], ln["ip"], ln["statusLabel"], diffs(ln), ln["basis"],
                  *[(ln["points"] or {}).get(k, {}).get("state") for k in POINT_NAMES]] for x in d["requests"] for ln in x["lines"]])
    _widths(wl, {"A": 12, "B": 6, "C": 30, "D": 18, "E": 18, "F": 16, "G": 50, "H": 10})
    return to_bytes(wb, frame("provision"))
