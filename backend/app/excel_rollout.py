"""Excel "Kế hoạch nâng cấp" — same numbers as the PDF (report_rollout) and GET /api/rollout/{id}."""
from typing import Any, Dict

from openpyxl import Workbook

from .documents.service import frame
from .excel_style import _sheet_title, _widths, _write_rows, to_bytes
from .report_rollout import KPI, host_rows, plan_info


def build_xlsx(d: Dict[str, Any]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Kế hoạch"
    pr = d["progress"]
    r = _sheet_title(ws, d["plan"]["title"], "Kế hoạch nâng cấp theo đợt", 2)
    _write_rows(ws, r, ["Mục", "Giá trị"], [*plan_info(d), *[[label, pr[k]] for k, label in KPI]])
    _widths(ws, {"A": 20, "B": 90})
    wh = wb.create_sheet("Host")
    head = ["Đợt", "Đêm", "Bắt đầu", "Kết thúc", "vCenter", "Cluster", "Host", "Lý do lúc lập", "Đích ESXi (build)", "Firmware đích", "Trạng thái", "Lý do trạng thái", "Ghi chú"]
    r = _sheet_title(wh, "Host trong kế hoạch", "", len(head))
    _write_rows(wh, r, head, [[h["wave"], h["night"], h["start"], h["end"], h["vcenter"], h["cluster"], h["host"], h["reasons"], h["esxi"], h["firmware"],
                               h["stateText"], h["stateReasons"], h["note"]] for h in host_rows(d)])
    _widths(wh, {"A": 6, "B": 12, "C": 18, "D": 18, "E": 16, "F": 22, "G": 28, "H": 60, "I": 16, "J": 40, "K": 16, "L": 40, "M": 30})
    wr = wb.create_sheet("Runbook")
    r = _sheet_title(wr, "Runbook", "", 2)
    _write_rows(wr, r, ["Bước", "Việc cần làm"], [[i, s] for i, s in enumerate(d["runbook"], 1)])
    _widths(wr, {"A": 8, "B": 110})
    return to_bytes(wb, frame("rollout"))
