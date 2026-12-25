"""Excel "Liên thông dữ liệu thiết bị DC": coverage per link, devices missing a link, running devices not in the ledger;
same numbers as dcim_linkage.build (the page). Opex column / code only when the result carries them (Chi phí viewers)."""
from typing import Any, Dict

from openpyxl import Workbook
from openpyxl.utils import get_column_letter

from .documents.service import frame
from .excel_style import _sheet_title, _widths, _write_rows, to_bytes

MARK = {"yes": "✓", "no": "✗", "na": "—", "unknown": "?"}


def _verdict(d: Dict[str, Any]) -> str:
    s = d["verdict"]
    if d["topMissing"]:
        s += " · thiếu nhiều nhất: " + ", ".join(f"{t['label']} ({t['missing']})" for t in d["topMissing"])
    return s + "".join(" · " + n for n in d["notes"])


def build_xlsx(d: Dict[str, Any]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Độ phủ"
    r = _sheet_title(ws, "Liên thông dữ liệu thiết bị Data Center", _verdict(d), 4)
    _write_rows(ws, r, ["Liên kết", "Áp dụng", "Đã có", "Tỷ lệ (%)"], [[c["label"], c["applicable"], c["yes"], c["pct"]] for c in d["coverage"]])
    _widths(ws, {"A": 28, "B": 12, "C": 12, "D": 12})
    cols = d["columns"]
    wm = wb.create_sheet("Thiếu liên kết")
    spec = ([("Thiết bị", 24), ("Nhóm", 12), ("Hãng", 12), ("Model", 20), ("SN", 18), ("Số lượng", 9), ("Site", 8), ("Tủ", 12)]
            + [(c["label"], 10) for c in d["coverage"]] + [("Số VM", 10), ("VM có hệ thống", 10), ("Hệ thống", 24)]
            + ([("Mã khoản Opex", 16)] if "opex" in cols else []) + [("Gợi ý", 60)])
    head = [h for h, _ in spec]
    rows = []
    for x in d["rows"]:
        o, known = x["owner"], x["owner"]["state"] != "unknown"
        rows.append([x["name"], x["categoryLabel"], x["brand"], x["model"], x["serial"], x["qty"], x["site"], x["rack"]]
                    + [MARK[x["links"][c["key"]]] for c in d["coverage"]]
                    + ([o["vms"], o["vmsWithSystem"], ", ".join(o["systems"])] if known else [None, None, "Chưa đủ dữ liệu"])
                    + ([x.get("opexCode")] if "opex" in cols else []) + ["; ".join(x["suggestions"])])
    r = _sheet_title(wm, "Thiết bị thiếu liên kết", f"{len(d['rows'])} dòng thiết bị · ✓ có · ✗ thiếu · — không áp dụng", len(head))
    _write_rows(wm, r, head, rows, wrap_cols=(len(head),))
    _widths(wm, {get_column_letter(i + 1): w for i, (_, w) in enumerate(spec)})
    wu = wb.create_sheet("Chưa có trong danh mục")
    r = _sheet_title(wu, "Thiết bị đang chạy chưa có trong danh mục", "Theo đối soát S01 (nguồn vCenter / OME / storage)", 6)
    _write_rows(wu, r, ["Mã đối soát", "SN", "Model", "Tên", "Nguồn", "Gợi ý"],
                [[u["code"], u["serial"], u["model"], u["name"], u["refType"], u["hint"]] for u in d["unregistered"]])
    _widths(wu, {"A": 14, "B": 20, "C": 22, "D": 28, "E": 20, "F": 34})
    return to_bytes(wb, frame(None))
