"""Excel "Chẩn đoán lỗi backup" — same numbers as backup.service.diagnose_report (page, PDF). N0a."""
from typing import Any, Dict

from openpyxl import Workbook

from .documents.service import frame
from .excel_style import _sheet_title, _widths, _write_rows, to_bytes
from .backup.status_codes import GROUP_SHORT
from .report_backup_diagnose import CONF_LABEL, KIND_LABEL, kind_label
from .shared.levels import LEVEL_TEXT
from .timeutil import parse_iso_to_vn_str as vn_time


def build_xlsx(d: Dict[str, Any]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Chẩn đoán"
    sub = f"Ngày {d['day']} · {d['headline']}" + (f" · {d['ownerScope']}" if d.get("ownerScope") else "") + (f" · {d['scopeNote']}" if d.get("scopeNote") else "")
    r = _sheet_title(ws, "Chẩn đoán lỗi backup", sub, 13)
    _write_rows(ws, r, ["Mã", "Mức", "Nguyên nhân", "Độ tin cậy", "Nhóm", "Phạm vi", "Job", "Client", "Nền (job / ngày)", "Lỗi đầu", "Lỗi cuối", "Việc cần làm", "Loại"],
                [[x["id"], LEVEL_TEXT.get(x["level"], x["level"]), x["cause"], CONF_LABEL.get(x["confidence"], ""), x["groupLabel"], x["scope"], x["jobs"],
                  x["clients"], x["baseline"], vn_time(x["firstAt"]), vn_time(x["lastAt"]), x["action"], kind_label(x)] for x in d["diagnoses"]], wrap_cols=(3, 12))
    _widths(ws, {"A": 12, "B": 14, "C": 44, "D": 26, "E": 22, "F": 20, "G": 8, "H": 8, "I": 12, "J": 18, "K": 18, "L": 60, "M": 18})
    we = wb.create_sheet("Bằng chứng")
    r = _sheet_title(we, "Bằng chứng của từng chẩn đoán", "Giờ đo theo giờ Việt Nam", 5)
    _write_rows(we, r, ["Mã chẩn đoán", "Loại", "Nội dung", "Giờ đo", "Độ tin cậy"],
                [[x["id"], KIND_LABEL.get(e["kind"], e["kind"]), e["text"], vn_time(e["measuredAt"]) if e.get("measuredAt") else "", CONF_LABEL.get(e["confidence"], "")]
                 for x in d["diagnoses"] for e in x["evidence"]], wrap_cols=(3,))
    _widths(we, {"A": 12, "B": 12, "C": 70, "D": 18, "E": 26})
    wh = wb.create_sheet("14 ngày")
    r = _sheet_title(wh, "14 ngày gần nhất", f"Tới ngày {d['day']}, theo ngày Việt Nam", 5)
    _write_rows(wh, r, ["Ngày", "Job", "Lỗi", "Client lỗi", "Nhóm chính"],
                [[x["day"], x["leafJobs"], x["failed"], x["failedClients"], GROUP_SHORT.get(x["topGroup"], "")] for x in d["history"]])
    _widths(wh, {"A": 12, "B": 8, "C": 8, "D": 12, "E": 22})
    wj = wb.create_sheet("Job lỗi")
    r = _sheet_title(wj, "Job lỗi mẫu", "Tối đa 50 job mỗi chẩn đoán và mỗi mẫu rải rác", 9)
    rows = [[x["id"], s] for x in d["diagnoses"] for s in x["sampleJobs"]] + [["Rải rác", s] for s in d["scattered"]["sampleJobs"]]
    _write_rows(wj, r, ["Chẩn đoán", "Máy chủ backup", "Job", "Client", "IP", "Policy", "Lịch", "Mã", "Kết thúc"],
                [[g, s["nbuKey"], s["jobId"], s["client"], s.get("ip"), s["policy"], s["schedule"], s["status"], vn_time(s["endTime"])] for g, s in rows])
    _widths(wj, {"A": 12, "B": 14, "C": 10, "D": 30, "E": 16, "F": 28, "G": 14, "H": 7, "I": 18})
    return to_bytes(wb, frame("backup-diagnose"))
