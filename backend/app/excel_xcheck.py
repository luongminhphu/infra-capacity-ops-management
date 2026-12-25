"""Excel "Đối soát dữ liệu" — device × source matrix, open findings, IPs held now; same numbers as correlation.service."""
from typing import Any, Dict

from openpyxl import Workbook

from .documents.service import frame
from .excel_style import _sheet_title, _widths, _write_rows, to_bytes
from .shared.levels import LEVEL_TEXT

CELL = {"yes": "Có", "no": "Không", "diff": "Lệch"}


def build_xlsx(d: Dict[str, Any]) -> bytes:
    k, fd, fams = d["kpi"], d["findings"], d["families"]
    wb = Workbook()
    ws = wb.active
    ws.title = "Thiết bị"
    row = _sheet_title(ws, "Đối soát dữ liệu — thiết bị × nguồn",
                       f"{k['devices']} thiết bị · {k['running']} đang chạy · {fd['total']} phát hiện mở", 4 + len(fams))
    _write_rows(ws, row, ["Serial", "Tên", "Model", *[d["familyLabels"][f] for f in fams], "Bảo hành Dell đến", "Phát hiện"],
                [[r["serial"], r["name"], r["model"], *[CELL[r["cells"][f]] for f in fams], r["dellEnd"],
                  " · ".join(x["code"] for x in r["findings"])] for r in d["items"]])
    _widths(ws, {"A": 16, "B": 28, "C": 20, "D": 10, "E": 10, "F": 10, "G": 10, "H": 10, "I": 14, "J": 40})
    ws.freeze_panes = ws.cell(row=row + 1, column=2)
    wf = wb.create_sheet("Phát hiện")
    r2 = _sheet_title(wf, "Phát hiện đối soát đang mở", "Mã đối soát ổn định giữa các vòng đồng bộ", 9)
    _write_rows(wf, r2, ["Mã đối soát", "Quy tắc", "Tên quy tắc", "Mức", "Phát hiện", "Đối tượng", "IP", "Từ", "Bằng chứng"],
                [[f["code"], f["rule"], f["ruleLabel"], LEVEL_TEXT.get(f["level"], "Thông tin"), f["title"],
                  (f.get("ci") or {}).get("name"), (f.get("ci") or {}).get("ip"), f["firstSeen"],
                  " — ".join(f"{e['source']} · {e['field']}: {e['value']}{' (' + e['ip'] + ')' if e.get('ip') else ''}" for e in f["detail"])] for f in fd["items"]])
    _widths(wf, {"A": 12, "B": 8, "C": 34, "D": 14, "E": 60, "F": 26, "G": 16, "H": 20, "I": 60})
    wi = wb.create_sheet("IP đang dùng")
    r3 = _sheet_title(wi, "IP đang dùng", "Ai đang giữ IP nào, theo nguồn báo (lịch sử 13 tháng: trang Tra IP)", 6)
    _write_rows(wi, r3, ["IP", "Vai trò", "Đối tượng", "Nguồn", "Mã nguồn", "Từ"],
                [[b["ip"], b["roleLabel"], (b.get("ci") or {}).get("name") or b["label"], b["sourceLabel"], b["sourceKey"], b["firstSeen"]]
                 for b in d.get("ips") or []])
    _widths(wi, {"A": 16, "B": 20, "C": 30, "D": 12, "E": 14, "F": 20})
    return to_bytes(wb, frame("xcheck"))
