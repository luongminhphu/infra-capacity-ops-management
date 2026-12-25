"""Excel "So sánh phương án & TCO" (Giải pháp & báo giá S3) — same numbers as the page and the PDF (solution.cases.out).

Sheets: So sánh (one column per option: capacity check, storage, costs), TCO theo năm (VND per year, SUM formulas),
Nhu cầu VM (the case demand)."""
from typing import Any, Dict

from openpyxl import Workbook
from openpyxl.utils import get_column_letter

from .documents.service import frame
from .excel_style import MONEY, _print_setup, _sheet_title, _widths, _write_rows, to_bytes
from .shared.levels import LEVEL_TEXT



def build(c: Dict[str, Any]) -> bytes:
    opts, years, cmp_ = c["options"], c["years"], c["compare"]
    wb = Workbook()
    ws = wb.active
    ws.title = "So sánh"
    sub = f"{c['customer'] or ''} · {years} năm · tỷ giá {c['fxUsdVnd'] or '—'} VND / USD · {cmp_['text']}".strip(" ·")
    r = _sheet_title(ws, f"SO SÁNH PHƯƠNG ÁN & TCO — {c['name']}", sub, 1 + len(opts))
    k = lambda o, f: f(o["check"]) if o["check"] else None  # noqa: E731
    t = lambda o, key: o["tco"].get(key)  # noqa: E731
    rows = [["Nền tảng", *[o["platformLabel"] for o in opts]],
            ["Socket × core / host", *[f"{o['host']['sockets']}×{o['host']['coresPerSocket']}" if o["host"]["sockets"] and o["host"]["coresPerSocket"] else None for o in opts]],
            ["RAM / host (GB)", *[o["host"]["ramGB"] for o in opts]],
            ["Số host", *[o["host"]["hosts"] for o in opts]],
            ["Số host cần (N+x)", *[k(o, lambda x: x["hostsNeeded"]) for o in opts]],
            ["Mức dùng CPU (%)", *[k(o, lambda x: round(x["cpuPct"], 1) if x["cpuPct"] is not None else None) for o in opts]],
            ["Mức dùng RAM (%)", *[k(o, lambda x: round(x["ramPct"], 1) if x["ramPct"] is not None else None) for o in opts]],
            ["Mất x host: gánh được", *[k(o, lambda x: "Có" if x["failure"]["ok"] else "Không") for o in opts]],
            ["Phải mở rộng từ năm", *[k(o, lambda x: x["expandYear"]) for o in opts]],
            ["Storage cần (GB)", *[round(o["storage"]["neededGB"]) for o in opts]],
            ["Storage có (GB)", *[round(o["storage"]["haveGB"]) if o["storage"]["haveGB"] else None for o in opts]],
            ["Kết luận", *[LEVEL_TEXT[o["check"]["level"]] if o["check"] else "Chưa đủ dữ liệu" for o in opts]],
            ["Nhận định", *[o["verdict"] for o in opts]],
            ["Chi phí một lần (VND)", *[t(o, "capex") for o in opts]],
            ["Hằng năm — năm cuối (VND)", *[t(o, "recurring") for o in opts]],
            [f"TCO {years} năm (VND)", *[t(o, "tco") for o in opts]],
            ["TCO / VM / tháng (VND)", *[(cmp_["byLabel"].get(o["label"]) or {}).get("perVmMonth") for o in opts]],
            ["Chưa tính được", *[o["tco"].get("missing") for o in opts]]]
    _write_rows(ws, r, ["", *[f"{o['label']}{' · ' + o['name'] if o['name'] else ''}" for o in opts]], rows, wrap_cols=tuple(range(2, len(opts) + 2)))
    for i in range(len(rows)):
        if "VND" in rows[i][0]:
            for j in range(2, len(opts) + 2):
                ws.cell(row=r + 1 + i, column=j).number_format = MONEY
    _widths(ws, {"A": 28, **{get_column_letter(j): 30 for j in range(2, len(opts) + 2)}})
    _print_setup(ws, landscape=True)

    y = wb.create_sheet("TCO theo năm")
    priced = [o for o in opts if o["tco"].get("yearly")]
    r = _sheet_title(y, "TCO THEO NĂM (VND)", "Một lần năm 1 · hỗ trợ / subscription gia hạn sau khi hết kỳ · license hypervisor hằng năm", 1 + 4 * len(priced))
    head = ["Năm"] + [f"{o['label']} — {h}" for o in priced for h in ("Một lần", "Hỗ trợ / subscription", "License", "Tổng năm")]
    data = [[f"Năm {n}"] + [v for o in priced for v in (o["tco"]["yearly"][n - 1]["oneOff"], o["tco"]["yearly"][n - 1]["termed"],
                                                         o["tco"]["yearly"][n - 1]["license"], o["tco"]["yearly"][n - 1]["total"])]
            for n in range(1, years + 1)]
    last = _write_rows(y, r, head, data, fmts={j: MONEY for j in range(2, len(head) + 1)})
    y.cell(row=last + 1, column=1, value="Cộng")
    for j in range(2, len(head) + 1):
        col = get_column_letter(j)
        cell = y.cell(row=last + 1, column=j, value=f"=SUM({col}{r + 1}:{col}{last})")
        cell.number_format = MONEY
    _widths(y, {"A": 10, **{get_column_letter(j): 18 for j in range(2, len(head) + 1)}})
    _print_setup(y, landscape=True)

    v = wb.create_sheet("Nhu cầu VM")
    r = _sheet_title(v, "NHU CẦU VM", f"{c['demand']['vmCount']} VM", 6)
    _write_rows(v, r, ["Tên", "SL", "vCPU", "RAM (GB)", "Disk (GB)", "Ghi chú"],
                [[x.get("name"), x.get("qty"), x.get("vcpu"), x.get("ramGB"), x.get("diskGB"), x.get("note")] for x in c["vms"]])
    _widths(v, {"A": 30, "B": 8, "C": 8, "D": 12, "E": 12, "F": 40})
    return to_bytes(wb, frame("solution"))
