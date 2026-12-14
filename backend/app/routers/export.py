import csv
import datetime as dt
import io
import json
from typing import Optional

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from .. import capacity, data_access
from ..config import get_settings
from ..database import get_db
from ..excel_style import csv_safe, guard_formula, xl_text
from ..login_guard import client_ip
from ..models import AuditLog, User
from ..security import get_current_user

from ..scope import OwnerScope, owner_scope_query, scope_keys as _scope_keys

router = APIRouter(prefix="/api/export", tags=["export"])

# Same labels as frontend ui.js UI_POWER_LABEL, so the server CSV matches the one built in the browser.
_POWER_VI = {"Powered On": "Bật", "Powered Off": "Tắt", "Suspended": "Tạm dừng"}


class _SafeCsvWriter:
    """csv.writer whose text cells cannot start a formula (VM / host names come from vCenter)."""

    def __init__(self, buf):
        self._w = csv.writer(buf)

    def writerow(self, row):
        self._w.writerow([csv_safe(v) for v in row])




@router.get("/csv", summary="Tải CSV host, VM hoặc phát hiện compliance")
def export_csv(
    type: str = Query(default="hosts", pattern="^(hosts|vms|findings)$"),
    vcenter: Optional[str] = Query(default="all"),
    osc: OwnerScope = Depends(owner_scope_query),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    settings = get_settings()
    policy = data_access.get_effective_policy(db, settings)
    host_rows, vm_rows, _ = data_access.get_latest_combined(db, _scope_keys(vcenter))
    host_rows, vm_rows = osc.filter_rows(db, host_rows, vm_rows)

    buf = io.StringIO()
    if type == "hosts":
        rows = capacity.build_host_rows(host_rows, vm_rows, policy)
        writer = _SafeCsvWriter(buf)
        writer.writerow(["Cluster", "Host", "CPU core", "RAM (GB)", "vCPU dùng", "RAM dùng (GB)", "CPU %", "RAM %", "Trạng thái"])
        for r in rows:
            writer.writerow([r.get("cluster"), r.get("host"), r.get("cores"), r.get("ramGB"),
                              r.get("vcpuUsed"), r.get("ramUsedGB"), r.get("cpuPct"), r.get("ramPct"),
                              r.get("overall", {}).get("text")])
    elif type == "vms":
        fields = ["cluster", "host", "vm", "ipAddress", "powerState", "vcpu", "ramGB", "diskProvGB", "diskUsedGB", "datastore"]
        writer = _SafeCsvWriter(buf)
        writer.writerow(["Cluster", "Host", "VM", "IP", "Trạng thái nguồn", "vCPU", "RAM (GB)", "Disk cấp (GB)", "Disk dùng (GB)", "Datastore"])
        for v in vm_rows:
            writer.writerow([_POWER_VI.get(v.get(f), v.get(f)) if f == "powerState" else v.get(f) for f in fields])
    else:
        findings = capacity.build_compliance_findings(host_rows, vm_rows, policy)
        fields = ["severity", "type", "typeLabel", "entity", "ip", "cluster", "metric", "recommendation"]
        writer = _SafeCsvWriter(buf)
        writer.writerow(fields)
        for f in findings:
            writer.writerow([f.get(k) for k in fields])

    buf.seek(0)
    filename = f"ico_{type}_{dt.datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---------------------------------------------------------------------------
# Excel export of what the user currently sees in the Inventory tables.
# The browser already holds the filtered/sorted rows (global vCenter/cluster/
# host filter + table search/status/cluster filters), so it posts them here
# and gets a formatted .xlsx back — no need to replicate the UI filters.
# ---------------------------------------------------------------------------
from typing import Any, Dict, List  # noqa: E402

from fastapi import HTTPException  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

MAX_XLSX_ROWS = 100_000


class XlsxColumn(BaseModel):
    key: str
    label: str
    fmt: Optional[str] = None  # "int" | "num1" | "pct" | None (text)


class XlsxSheet(BaseModel):
    name: str = Field(min_length=1, max_length=200)  # _safe_sheet_name strips and cuts to Excel's 31
    columns: List[XlsxColumn]
    rows: List[Dict[str, Any]]


class XlsxPayload(BaseModel):
    filename: str = "export"
    sheets: List[XlsxSheet]


def _safe_sheet_name(name: str) -> str:
    bad = '[]:*?/\\'
    return "".join(c for c in xl_text(name) if c not in bad)[:31] or "Sheet"


@router.post("/xlsx", summary="Tải Excel từ dữ liệu bảng đã dựng sẵn ở giao diện")
def export_xlsx(payload: XlsxPayload, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError:  # pragma: no cover
        raise HTTPException(status_code=501, detail="Máy chủ chưa cài openpyxl nên không xuất được Excel.")

    total_rows = sum(len(s.rows) for s in payload.sheets)
    if total_rows > MAX_XLSX_ROWS:
        raise HTTPException(status_code=413, detail=f"Quá nhiều dòng ({total_rows:,}); giới hạn {MAX_XLSX_ROWS:,}.")

    wb = Workbook()
    wb.remove(wb.active)
    head_font = Font(bold=True, color="FFFFFF")
    head_fill = PatternFill("solid", fgColor="074B9B")
    number_formats = {"int": "#,##0", "num1": "#,##0.0", "pct": "0.0"}

    for sheet in payload.sheets or []:
        ws = wb.create_sheet(_safe_sheet_name(sheet.name))
        ws.append([xl_text(c.label) for c in sheet.columns])
        for cell in ws[1]:
            guard_formula(cell)
            cell.font = head_font
            cell.fill = head_fill
            cell.alignment = Alignment(vertical="center", wrap_text=True)
        for row in sheet.rows:
            values = []
            for c in sheet.columns:
                v = row.get(c.key)
                if isinstance(v, float) and (v != v or v in (float("inf"), float("-inf"))):
                    v = None  # NaN / Infinity → empty cell
                values.append(xl_text(v))
            ws.append(values)
            for cell in ws[ws.max_row]:
                guard_formula(cell)  # every value comes from the browser: never a formula
        widths = []
        for idx, c in enumerate(sheet.columns, 1):
            fmt = number_formats.get(c.fmt or "")
            longest = len(c.label)
            for r in range(2, ws.max_row + 1):
                cell = ws.cell(row=r, column=idx)
                if fmt and isinstance(cell.value, (int, float)):
                    cell.number_format = fmt
                longest = max(longest, len(str(cell.value)) if cell.value is not None else 0)
            widths.append(min(48, max(8, longest + 2)))
        for idx, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(idx)].width = w
        ws.freeze_panes = "A2"
        if sheet.columns:
            ws.auto_filter.ref = f"A1:{get_column_letter(len(sheet.columns))}{max(1, ws.max_row)}"

    if not wb.sheetnames:
        wb.create_sheet("Sheet")
    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    # Lists of every page (Chi phí included) leave a trace like the server reports do; written once the file is built.
    db.add(AuditLog(username=user.username, action="export.xlsx", client_ip=client_ip(request) or None,
                    detail=json.dumps({"filename": payload.filename[:120], "sheets": [s.name[:40] for s in payload.sheets], "rows": total_rows},
                                      ensure_ascii=False)))
    db.commit()
    # ASCII only: HTTP headers are latin-1 and str.isalnum() accepts Vietnamese letters.
    safe = "".join(ch for ch in payload.filename if (ch.isalnum() and ch.isascii()) or ch in "-_") or "export"
    filename = f"{safe}_{dt.datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    return StreamingResponse(
        out,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
