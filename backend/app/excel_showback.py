"""Excel "Chi phí hạ tầng theo hệ thống" (showback) — same numbers as showback.service.report. ICO v2 G9e."""
from typing import Any, Dict

from openpyxl import Workbook

from .documents.service import frame
from .excel_style import _sheet_title, _widths, _write_rows, to_bytes
from .showback.calc import NO_PRICE, PARTS, missing_note

MONEY = "#,##0"
HEAD = ["Số VM", "vCPU", "RAM (GB)", "Disk (GB)", "CPU (đ)", "RAM (đ)", "Disk (đ)", "Backup (đ)", "License (đ)", "Tổng / tháng (đ)"]


def _money(cost, missing):
    return [NO_PRICE if p in missing else cost[p] for p in PARTS]


def _group_rows(rows, missing):
    return [[g["label"], g["vms"], g["vcpu"], g["ramGB"], g["diskGB"], *_money(g, missing), g["total"]] for g in rows]


def build_xlsx(d: Dict[str, Any]) -> bytes:
    fmt = {k: MONEY for k in range(6, 12)}
    miss = d.get("missing") or []
    gap = f" · Tổng {missing_note(miss)}" if miss else ""
    wb = Workbook()
    ws = wb.active
    ws.title = "Theo hệ thống"
    r = _sheet_title(ws, f"Chi phí hạ tầng theo hệ thống — năm tài chính {d['year']}",
                     "Showback, đồng / tháng, chưa VAT" + gap + (f" · {d['ownerScope']}" if d.get("ownerScope") else ""), 11)
    _write_rows(ws, r, ["Hệ thống"] + HEAD, _group_rows(d["bySystem"], miss), fmt)
    _widths(ws, {"A": 36})
    for title, key, first in (("Theo phòng ban", "byDepartment", "Phòng ban"), ("Theo cluster", "byCluster", "Cluster")):
        w = wb.create_sheet(title)
        r = _sheet_title(w, f"Chi phí hạ tầng {title.lower()} — {d['year']}", "đồng / tháng" + gap, 11)
        _write_rows(w, r, [first] + HEAD, _group_rows(d[key], miss), fmt)
        _widths(w, {"A": 34})
    wv = wb.create_sheet("VM")
    r = _sheet_title(wv, "Chi phí từng VM", "VM tắt chỉ tính disk (và backup)" + gap, 15)
    _write_rows(wv, r, ["VM", "IP", "vCenter", "Cluster", "Hệ thống", "Bật", "vCPU", "RAM (GB)", "Disk (GB)", "Tầng storage", "CPU (đ)", "RAM (đ)",
                        "Disk (đ)", "Backup (đ)", "License (đ)", "Tổng (đ)"],
                [[v["vm"], v.get("ip"), v["vcenterKey"], v.get("cluster"), (v["system"] or {}).get("code"), "Có" if v["poweredOn"] else "",
                  v["vcpu"], v["ramGB"], v["diskGB"], v.get("tierName"), *_money(v["cost"], miss), v["cost"]["total"]] for v in d["vms"]], {k: MONEY for k in range(11, 17)})
    _widths(wv, {"A": 32, "B": 15, "D": 20, "E": 11, "J": 18})
    wp = wb.create_sheet("Đơn giá")
    r = _sheet_title(wp, f"Đơn giá nội bộ năm {d['year']}", "đồng / đơn vị / tháng", 3)
    pr = d["prices"]
    rows = [[name, "", NO_PRICE if part in miss else pr[key]] for name, part, key in (
        ("vCPU", "cpu", "vcpu"), ("RAM (GB)", "ram", "ram_gb"), ("Backup (GB front-end)", "backup", "backup_gb"), ("License Windows (VM)", "license", "win_vm"))]
    names = {t["key"]: t["name"] for t in d.get("tiers") or []}
    rows += [["Disk (GB)", names.get(t, t) if t else "mặc định", NO_PRICE if "disk" in miss else a] for t, a in sorted(pr["disk_gb"].items())]
    _write_rows(wp, r, ["Hạng mục", "Tầng", "Đơn giá (đ)"], rows, {3: MONEY})
    _widths(wp, {"A": 26, "B": 24, "C": 16})
    return to_bytes(wb, frame("showback"))
