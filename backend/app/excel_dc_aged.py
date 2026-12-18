"""Excel "Thiết bị DC dùng từ 5 năm": one row per device past the age limit with the assessment and recommendation, plus a
per-group sheet; same numbers as dc_assets.aged_report (PDF). Contract codes only when the report was built with opex_detail."""
import datetime as dt
from typing import Any, Dict, Optional

from openpyxl import Workbook
from openpyxl.utils import get_column_letter

from .dc_assets import HW_STATE_TEXT, age_text
from .excel_style import _sheet_title, _widths, _write_rows, to_bytes


def _d(iso: Optional[str]) -> Optional[dt.date]:
    return dt.date.fromisoformat(iso) if iso else None


def build_xlsx(d: Dict[str, Any]) -> bytes:
    k, detail = d["kpis"], d["opexDetail"]
    wb = Workbook()
    ws = wb.active
    limit = age_text(d["limitMonths"])
    ws.title = f"Thiết bị ≥ {limit}"
    sub = f"{k['devices']} thiết bị · {k['must']} bắt buộc · {k['should']} nên có · {k['review']} xem lại khi đến hạn"
    if d["unknown"]:
        sub += f" · {d['unknown']} thiết bị thiếu ngày đưa vào sử dụng nên không có trong danh sách"
    head = ["Mã tài sản", "Thiết bị", "Nhóm", "Loại", "Hãng", "Model", "SN", "Số lượng", "Site", "Vị trí", "Nghiệp vụ", "Đưa vào dùng", "Tuổi (tháng)",
            "Tuổi", "Đủ ngưỡng từ", "Bảo hành HW", "Hết bảo hành HW"] + (["Hợp đồng HW"] if detail else []) + [
            "Dell OME hết", "License / firmware", "Hết license", "Mức", "Lý do", "Quyết định", "Lý do quyết định", "Xem lại đến", "Ưu tiên", "Đề xuất"]
    rows = []
    for x in d["items"]:
        dec = x["decision"] or {}
        rows.append([x["assetTag"], x["deviceId"], x["categoryLabel"], x["kindName"], x["brand"], x["model"], x["serial"], x["qty"], x["siteCode"],
                     x["location"], x["business"], _d(x["acquiredOn"]), x["ageMonths"], x["ageText"], _d(x["limitDate"]),
                     HW_STATE_TEXT[x["hw"]["state"]], _d(x["hw"]["endDate"])] + ([x["hw"].get("code")] if detail else []) + [
                     _d(x["dellEnd"]), HW_STATE_TEXT[x["license"]["state"]], _d(x["license"]["endDate"]), x["levelText"], "; ".join(x["reasons"]),
                     dec.get("label"), dec.get("reasonLabel") or None, _d(dec.get("until")), x["recommend"]["priorityText"], x["recommend"]["text"]])
    dates = {i + 1: "dd/mm/yyyy" for i, h in enumerate(head) if h in ("Đưa vào dùng", "Đủ ngưỡng từ", "Hết bảo hành HW", "Dell OME hết", "Hết license", "Xem lại đến")}
    row = _sheet_title(ws, f"Thiết bị Data Center dùng từ {limit}", sub, len(head))
    _write_rows(ws, row, head, rows, dates, wrap_cols=(head.index("Lý do") + 1, len(head)))
    _widths(ws, {get_column_letter(i + 1): w for i, w in enumerate(
        [18, 22, 12, 16, 12, 20, 18, 8, 8, 14, 20, 12, 9, 13, 12, 16, 12] + ([16] if detail else []) + [12, 16, 12, 14, 40, 22, 20, 12, 18, 60])})
    wg = wb.create_sheet("Theo nhóm")
    r2 = _sheet_title(wg, "Tổng hợp theo nhóm thiết bị", "Số thiết bị tính theo số lượng", 7)
    _write_rows(wg, r2, ["Nhóm", "Thiết bị", "Bắt buộc", "Nên có", "Xem lại khi đến hạn", "Lâu nhất (tháng)"],
                [[c["label"], c["devices"], c["must"], c["should"], c["review"], c["oldestMonths"]] for c in d["byCategory"]])
    _widths(wg, {"A": 24, "B": 12, "C": 12, "D": 12, "E": 20, "F": 16})
    return to_bytes(wb)
