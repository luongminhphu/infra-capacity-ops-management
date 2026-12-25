"""Excel of the procurement dossier: sheet BOM (standard configuration × hosts, the Chuẩn hoá BOM layout with formulas),
Dự toán (every included plan line by item, with the price source), Thiết bị (devices of replace / extend / warranty lines).
Numbers come from procurement.dossier.build (the same dict as the PDF); no standard configuration -> no BOM sheet."""
from typing import Any, Dict

from openpyxl import Workbook

from .excel_bom import bom_workbook
from .documents.service import frame
from .excel_style import _sheet_title, _widths, _write_rows, to_bytes
from .procurement.dossier import QUOTE_NEEDED, usable
from .report_procurement import device_rows
from .spend import budget_plan as bp
from .spend.service import money_vn


def _bom_input(d: Dict[str, Any], bom: Dict[str, Any], username: str) -> Dict[str, Any]:
    """excel_bom.bom_workbook data: one server configuration, quantity = hosts, per-host prices in the quote currency."""
    fx = f" Tỷ giá {bom['fxRate']:g} VND/USD" + (f" ngày {bom['fxDate']}" if bom.get("fxDate") else "") + "." if bom.get("fxRate") else ""
    items = [{"pn": ln["pn"], "desc": ln["desc"], "qty": 1, "price": ln["perHost"], "total": ln["perHost"], "costClass": ln["costClass"],
              "isModel": i == 0, "module": "" if ln["inHostPrice"] else "tách khỏi giá host"} for i, ln in enumerate(bom["lines"])]
    return {"project": {"name": f"{d['plan']['code']} — BOM host mở rộng", "preparedBy": username, "currency": bom["currency"], "hideEmpty": False,
                        "note": f"Cấu hình chuẩn {bom['title']}, {bom['hosts']} host. Giá host (không gồm license / subscription / hỗ trợ tách riêng) "
                                f"= {money_vn(bom['hostPerUnitVnd'])}/host." + fx},
            "quote": {"quoteNo": bom["quoteCode"]},
            "configs": [{"title": bom["title"], "category": "server", "qty": bom["hosts"], "priceBasis": "per_unit", "items": items,
                         "summary": [["Cấu hình chuẩn", bom["title"]], ["Số host", str(bom["hosts"])]]}]}


def build_xlsx(d: Dict[str, Any], username: str) -> bytes:
    bom = next((i["bom"] for i in d["items"] if i.get("bom")), None)
    if bom:
        wb = bom_workbook(_bom_input(d, bom, username))
    else:
        wb = Workbook()
        wb.active.title = "Dự toán"
    ws = wb["Dự toán"] if not bom else wb.create_sheet("Dự toán")
    head = ["Hạng mục", "Dòng kế hoạch", "Ưu tiên", "Số tiền trước VAT (đ)", "Số tiền sau VAT (đ)", "Giá gợi ý / nguồn giá"]
    r = _sheet_title(ws, f"DỰ TOÁN {d['plan']['code']} — năm {d['plan']['fiscalYear']}",
                     f"Trạng thái {d['plan']['statusLabel']} · lập bởi {username} · VND", len(head))
    rows = [[it["title"], l["title"], bp.PRIORITY_LABELS.get(l["priority"], ""), l["amountNet"], l["amountGross"],
             (f"Gợi ý {money_vn(l['price']['amountNet'])} — {l['price']['source']}" if usable(l["price"]) else QUOTE_NEEDED)]
            for it in d["items"] for l in it["lines"]]
    last = _write_rows(ws, r, head, rows, {4: "#,##0", 5: "#,##0"}, wrap_cols=(1, 2, 6))
    first = r + 1
    if rows:
        ws.cell(row=last + 1, column=2, value="Tổng cộng")
        for col in (4, 5):
            c = ws.cell(row=last + 1, column=col, value=f"=SUM({ws.cell(row=first, column=col).coordinate}:{ws.cell(row=last, column=col).coordinate})")
            c.number_format = "#,##0"
    _widths(ws, {"A": 30, "B": 44, "C": 11, "D": 20, "E": 20, "F": 60})
    dv = wb.create_sheet("Thiết bị")
    r = _sheet_title(dv, f"THIẾT BỊ {d['plan']['code']}", "Thiết bị thuộc các dòng thay thế, dùng tiếp và gia hạn bảo hành", 4)
    _write_rows(dv, r, ["Dòng kế hoạch", "Serial", "Model", "Thông tin"], device_rows(d), wrap_cols=(1, 3, 4))
    _widths(dv, {"A": 44, "B": 22, "C": 26, "D": 52})
    return to_bytes(wb, frame("procurement"))
