"""Excel "Sự cố & SLA" — same numbers as events.report.build (PDF, ISO A.5.24-A.5.27). Sheets: Tóm tắt, Sự cố, Thay đổi, SLA."""
from typing import Any, Dict

from openpyxl import Workbook

from .events.models import STATUS_LABELS
from .events.report import MAX_CHANGES, MAX_INCIDENTS, minutes, record_note, sla_pass_pct, vn_time
from .documents.service import frame
from .excel_style import _sheet_title, _widths, _write_rows, to_bytes
from .shared.levels import LEVEL_TEXT



def build_xlsx(d: Dict[str, Any]) -> bytes:
    st, inc, ch = d["stats"], d["incidents"], d["changes"]
    sub = f"Trạng thái sự cố tại {vn_time(d['generatedAt'])} (giờ VN)" + (f" · {d['ownerScope']}" if d["ownerScope"] else "")
    wb = Workbook()
    ws = wb.active
    ws.title = "Tóm tắt"
    r = _sheet_title(ws, f"Sự cố & SLA — {d['label']}", sub, 6)
    pct = sla_pass_pct(d)
    r = _write_rows(ws, r, ["Chỉ số", "Giá trị"], [["Sự cố mở trong kỳ", st["total"]], ["Chưa đóng", st["open"]], ["Thay đổi vCenter", ch["total"]],
                                                  ["Hệ thống đạt SLA (%)", pct if pct is not None else "chỉ báo cáo tháng"]]) or r
    by = lambda title, rows: [[title, x["label"], x["incidents"], x["crit"], x["open"], minutes(x["mttaMin"]), minutes(x["mttrMin"])] for x in rows]  # noqa: E731
    _write_rows(ws, r + 2, ["Nhóm", "Tên", "Sự cố", "Vượt ngưỡng", "Chưa đóng", "MTTA", "MTTR"],
                by("Tháng", st["byMonth"]) + by("Nguồn", st["bySource"]) + by("Hệ thống", st["bySystem"])
                + [["Đối tượng nhiều sự cố", " · ".join(filter(None, ((t["ci"] or {}).get("name"), (t["ci"] or {}).get("ip")))), t["incidents"], None, None, None, None] for t in st["topCis"]])
    _widths(ws, {"A": 24, "B": 34, "C": 10, "D": 13, "E": 11, "F": 14, "G": 14})
    wi = wb.create_sheet("Sự cố")
    cap = f"Hiện {MAX_INCIDENTS} sự cố mới nhất, còn nữa" if inc["truncated"] else f"{len(inc['items'])} sự cố"
    r = _sheet_title(wi, "Sự cố mở trong kỳ", cap, 13)
    _write_rows(wi, r, ["Mã", "Mức", "Sự cố", "Đối tượng", "IP", "Gốc sự cố", "Nguồn", "Mở lúc (giờ VN)", "Nhận lúc", "Đóng lúc", "Trạng thái", "Giao cho", "Phiếu SDP"],
                [[i["id"], LEVEL_TEXT.get(i["level"], ""), i["title"], (i["ci"] or {}).get("name"), (i["ci"] or {}).get("ip"), (i["root"] or {}).get("name"), i["sourceLabel"],
                  vn_time(i["openedAt"]), vn_time(i["ackedAt"]), vn_time(i["resolvedAt"]), STATUS_LABELS.get(i["status"], i["status"]),
                  i["assigneeName"] or i["assignee"], i["ticketRef"]] for i in inc["items"]])
    _widths(wi, {"A": 8, "B": 14, "C": 46, "D": 26, "E": 16, "F": 26, "G": 16, "H": 20, "I": 20, "J": 20, "K": 12, "L": 20, "M": 14})
    wc = wb.create_sheet("Thay đổi")
    r = _sheet_title(wc, "Thay đổi trên vCenter", f"Hiện {MAX_CHANGES} thay đổi mới nhất trên {ch['total']}" if ch["truncated"] else f"{ch['total']} thay đổi", 7)
    _write_rows(wc, r, ["Thời điểm (giờ VN)", "vCenter", "Loại", "Người thực hiện", "Đối tượng", "IP", "Nội dung"],
                [[vn_time(x["at"]), x["vcenterKey"], x["kindLabel"], x["user"], x["object"], x.get("ip"), x["message"]] for x in ch["items"]])
    _widths(wc, {"A": 20, "B": 14, "C": 24, "D": 22, "E": 28, "F": 16, "G": 70})
    wl = wb.create_sheet("SLA")
    r = _sheet_title(wl, "SLA hệ thống", record_note(d["sla"]) or "Chỉ có khi báo cáo theo một tháng", 8)
    _write_rows(wl, r, ["Mức", "Mã", "Hệ thống", "Mức quan trọng", "Mục tiêu (%)", "Khả dụng (%)", "Gián đoạn (phút)", "Bảo trì (phút)"],
                [[LEVEL_TEXT.get(x["level"], ""), x["code"], x["name"], x["criticality"], x["target"], x["availability"], x["downtimeMinutes"], x["maintenanceMinutes"]]
                 for x in (d["sla"] or {}).get("items", [])])
    _widths(wl, {"A": 14, "B": 11, "C": 32, "D": 14, "E": 12, "F": 13, "G": 16, "H": 14})
    return to_bytes(wb, frame("incidents"))
