"""Excel "Sẵn sàng chống ransomware" — same rows as the PDF (report_ransomware); also the A.8.7 evidence file, so it always carries
the coverage and the reason of every unmeasured component."""
from typing import Any, Dict

from openpyxl import Workbook

from .excel_style import _sheet_title, _widths, _write_rows, to_bytes
from .report_ransomware import COMPONENTS, KPI, NO_SCORE, coverage_text, failing, group_score
from .shared.levels import LEVEL_TEXT


def _cell(s: Dict[str, Any], key: str) -> Any:
    c = next(x for x in s["components"] if x["key"] == key)
    return round(c["p"] * 100, 1) if c["p"] is not None else ("Không áp dụng" if c["state"] == "na" else NO_SCORE) + (f": {c['reason']}" if c.get("reason") else "")


def build_xlsx(d: Dict[str, Any]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Hệ thống"
    head = ["Mã", "Hệ thống", "Mức quan trọng", *[f"{label} (%)" for _, label in COMPONENTS], "Khôi phục", "Chống lây", "Điểm chung", "Mức", "Độ phủ",
            "Chưa đo được", "Ghi chú"]
    r = _sheet_title(ws, "Sẵn sàng chống ransomware", d.get("ownerScope") or "Toàn tổ chức", len(head))
    _write_rows(ws, r, head, [[s["code"], s["name"], s["criticality"], *[_cell(s, k) for k, _ in COMPONENTS], group_score(s, "recover") if group_score(s, "recover") is not None else NO_SCORE,
                               group_score(s, "prevent") if group_score(s, "prevent") is not None else NO_SCORE, s["score"] if s["score"] is not None else NO_SCORE,
                               LEVEL_TEXT.get(s["level"], NO_SCORE), coverage_text(s), "; ".join(f"{u['label']}: {u.get('reason') or ''}" for u in s["unmeasured"]),
                               "; ".join(s["notes"])] for s in d["systems"]])
    _widths(ws, {"A": 12, "B": 30, "C": 14, **{c: 12 for c in "DEFGHI"}, "J": 12, "K": 12, "L": 12, "M": 14, "N": 30, "O": 60, "P": 60})
    wf = wb.create_sheet("Chưa đạt")
    head = ["Hệ thống", "Thành phần", "Đối tượng", "IP", "vCenter", "Chi tiết"]
    r = _sheet_title(wf, "Đối tượng chưa đạt", "", len(head))
    _write_rows(wf, r, head, [[f"{s['code']} {s['name']}", f["component"], f["object"], f["ip"], f["vcenter"], f["detail"]] for s in d["systems"] for f in failing(s)])
    _widths(wf, {"A": 36, "B": 28, "C": 28, "D": 16, "E": 16, "F": 50})
    wn = wb.create_sheet("Ghi chú")
    r = _sheet_title(wn, "Ghi chú", "", 2)
    sm = d["summary"]
    _write_rows(wn, r, ["Mục", "Nội dung"], [*[[label, sm[k]] for k, label in KPI], *[["Ghi chú", n] for n in d["notes"]]])
    _widths(wn, {"A": 24, "B": 110})
    return to_bytes(wb)
