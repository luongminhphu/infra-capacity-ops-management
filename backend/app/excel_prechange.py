"""Excel "Kiểm tra trước thay đổi" — same numbers as the PDF (report_prechange) and GET /api/prechange."""
from typing import Any, Dict

from openpyxl import Workbook

from .documents.service import frame
from .excel_style import _sheet_title, _widths, _write_rows, to_bytes
from .report_prechange import VM_HEAD, level_text, notes, target_text, vm_rows, window_text


def build_xlsx(d: Dict[str, Any]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Tóm tắt"
    r = _sheet_title(ws, "Biên bản kiểm tra trước thay đổi", f"{target_text(d)} · {window_text(d)}", 2)
    r = _write_rows(ws, r, ["Mục", "Giá trị"], [["Kết luận", d["verdict"]["text"]], ["VM bị ảnh hưởng", len(d["vms"])], ["Hệ thống", len(d["systems"])],
                                               *[["Lưu ý", x] for x in notes(d)]]) + 2
    _write_rows(ws, r, ["Mức", "Lý do"], [[level_text(x["level"]), x["text"]] for x in d["reasons"]])
    _widths(ws, {"A": 24, "B": 110})
    wv = wb.create_sheet("VM")
    r = _sheet_title(wv, "VM bị ảnh hưởng", "", len(VM_HEAD))
    _write_rows(wv, r, VM_HEAD, vm_rows(d))
    _widths(wv, {"A": 32, "B": 15, "C": 28, "D": 28, "E": 28, "F": 8, "G": 16})
    we = wb.create_sheet("Sự cố")
    r = _sheet_title(we, "Sự cố và sự kiện đang mở, cửa sổ bảo trì trùng", "", 4)
    _write_rows(we, r, ["Loại", "Mức / nguồn", "Nội dung", "Thời gian"],
                [["Sự cố / sự kiện", f"{e['level']} · {e.get('source') or ''}", e.get("title"), e.get("openedAt")] for e in d["events"]]
                + [["Cửa sổ bảo trì", "", w["title"], f"{w['startsAt']} → {w['endsAt']}"] for w in d["windows"]])
    _widths(we, {"A": 18, "B": 24, "C": 70, "D": 44})
    wr = wb.create_sheet("Người nhận")
    r = _sheet_title(wr, "Người nhận thông báo", f"{d['noRecipient']['vms']} VM / {d['noRecipient']['systems']} hệ thống không có người nhận", 5)
    _write_rows(wr, r, ["Owner", "Email", "Cc", "Hệ thống", "Số VM"],
                [[o["name"], o["email"], ", ".join(o["cc"]), ", ".join(s["code"] for s in o["systems"]), len(o["vms"])] for o in d["recipients"]])
    _widths(wr, {"A": 28, "B": 34, "C": 40, "D": 24, "E": 8})
    return to_bytes(wb, frame("prechange"))
