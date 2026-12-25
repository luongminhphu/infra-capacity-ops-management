"""Excel "Quyền quản trị vCenter" — same dict as the PDF (report_vcaccess); also the A.8.2 evidence file."""
from typing import Any, Dict, List

from openpyxl import Workbook

from .documents.service import frame
from .excel_style import _sheet_title, _widths, _write_rows, to_bytes
from .shared.levels import LEVEL_TEXT
from .timeutil import parse_iso_to_vn_str
from .vcaccess.text import ASSUMPTIONS, TIERS, ico_text, principal_text, review_text, scope_text


def _grant(r: Dict[str, Any]) -> List[Any]:
    return [r["vcenterName"], r["principal"], "group" if r["isGroup"] else "user", r["roleName"], TIERS[r["tier"]], scope_text(r), r["entityType"],
            "Có" if r["propagate"] else "Không", "; ".join(r["sensitive"]), review_text(r), r["review"]["note"], ", ".join(r["findings"])]


def build_xlsx(d: Dict[str, Any]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Quyền"
    head = ["vCenter", "Principal", "Loại", "Role", "Bậc", "Phạm vi", "Loại đối tượng", "Lan xuống", "Quyền bậc A", "Xác nhận", "Ghi chú xác nhận", "Phát hiện"]
    r = _sheet_title(ws, "Quyền quản trị vCenter", "Quyền cần rà soát", len(head))
    _write_rows(ws, r, head, [_grant(g) for g in d["grants"]])
    _widths(ws, {"A": 16, "B": 32, "C": 8, "D": 22, "E": 26, "F": 50, "G": 16, "H": 11, "I": 50, "J": 30, "K": 30, "L": 24})
    wf = wb.create_sheet("Phát hiện")
    head = ["Mức", "Quy tắc", "Mã", "vCenter", "Principal", "Role", "Phạm vi", "Chi tiết"]
    r = _sheet_title(wf, "Phát hiện", "", len(head))
    _write_rows(wf, r, head, [[LEVEL_TEXT.get(f["level"], "Liệt kê"), f["rule"], f["code"], f["vcenterName"], f["principal"], f["roleName"], f["entityPath"], f["detail"]]
                              for f in d["findings"]])
    _widths(wf, {"A": 14, "B": 9, "C": 14, "D": 16, "E": 32, "F": 22, "G": 50, "H": 70})
    wb_ = wb.create_sheet("Tài khoản hệ thống")
    head = ["vCenter", "Principal", "Role", "Bậc", "Phạm vi", "Xác nhận"]
    r = _sheet_title(wb_, "Tài khoản hệ thống của vCenter", "", len(head))
    _write_rows(wb_, r, head, [[g["vcenterName"], principal_text(g), g["roleName"], TIERS[g["tier"]], scope_text(g), review_text(g)] for g in d["builtin"]])
    _widths(wb_, {"A": 16, "B": 40, "C": 24, "D": 26, "E": 50, "F": 30})
    wv = wb.create_sheet("vCenter")
    head = ["vCenter", "Lần đọc (giờ VN)", "Dữ liệu cũ", "Tài khoản ICO", "Kết quả kiểm", "Kiểm lần cuối (giờ VN)", "Quyền cần rà soát", "Bậc A", "Phát hiện"]
    r = _sheet_title(wv, "Theo vCenter", "", len(head))
    _write_rows(wv, r, head, [[v["name"], parse_iso_to_vn_str(v["capturedAt"]), "Có" if v["stale"] else "", v["icoUser"], ico_text(v), parse_iso_to_vn_str(v["icoCheckedAt"]),
                               v["counts"]["person"], v["counts"]["tierA"], v["counts"]["findings"]] for v in d["vcenters"]])
    _widths(wv, {"A": 16, "B": 20, "C": 11, "D": 32, "E": 60, "F": 22, "G": 18, "H": 8, "I": 10})
    wn = wb.create_sheet("Ghi chú")
    r = _sheet_title(wn, "Ghi chú", "", 2)
    sm = d["summary"]
    _write_rows(wn, r, ["Mục", "Nội dung"], [*[[k["label"], sm[k["key"]]] for k in d["kpi"]], ["Giới hạn", d["note"]], *[["Giả định", a] for a in ASSUMPTIONS]])
    _widths(wn, {"A": 30, "B": 110})
    return to_bytes(wb, frame("vcaccess"))
