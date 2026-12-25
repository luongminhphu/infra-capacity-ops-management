"""Excel "Tổng hợp tài sản & license" — same numbers as licensing.summary.build; numbers stay numeric."""
from typing import Any, Dict

from openpyxl import Workbook

from .documents.service import frame
from .excel_style import _sheet_title, _widths, _write_rows, to_bytes
from .licensing.os_classify import CATEGORY_LABEL
from .licensing.summary import undeclared
from .report_asset_summary import CONF
from .report_license import NOT_DECLARED, STATUS_TXT
from .timeutil import parse_iso_to_vn_str


def build_xlsx(d: Dict[str, Any]) -> bytes:
    hw, vt, ep, sw = d["hardware"], d["virtual"], d["endpoint"], d["software"]
    wb = Workbook()
    ws = wb.active
    ws.title = "Nhu cầu license"
    on = d["licenseOn"]
    head = ["Sản phẩm", "Đơn vị", "Nhu cầu"] + (["Đang có", "Thiếu", "Trạng thái"] if on else []) + ["Độ tin cậy", "Cách tính", "Ghi chú"]
    row = _sheet_title(ws, "Nhu cầu license", f"Tạo lúc {parse_iso_to_vn_str(d['generatedAt'])}", len(head))
    _write_rows(ws, row, head, [[r["label"], r["unit"], r["demand"]]
                                + ([NOT_DECLARED if undeclared(r) else r["entitled"], r["shortfall"], STATUS_TXT.get(r["status"], (r["status"],))[0]] if on else [])
                                + [CONF.get(r["confidence"], r["confidence"]), r["basis"], "; ".join(r["gaps"])] for r in d["licenses"]],
                wrap_cols=(len(head) - 2, len(head) - 1))
    _widths(ws, {"A": 34, "B": 8, "C": 12, "D": 12, "E": 12, "F": 16, "G": 14, "H": 50, "I": 60})

    w2 = wb.create_sheet("Phần cứng")
    r2 = _sheet_title(w2, "Phần cứng", "Máy chủ vật lý, host ảo hoá, mảng lưu trữ", 4)
    phys = hw["physicalServers"]
    rows = [["Máy chủ vật lý", None, phys["total"], None], ["  làm host ảo hoá", None, phys["virtualization"], None],
            ["  chạy trực tiếp", None, phys["bareMetal"], None], ["  chạy trực tiếp Windows", None, phys["bareMetalWindows"], None]]
    rows += [[f"Nhà sản xuất {v['name']}", None, v["count"], None] for v in phys["byVendor"]]
    rows += [[f"Host {k}", None, p["count"], f"{p['sockets']} socket · {p['cores']} core"] for k, p in sorted(hw["hosts"].items())]
    rows += [["Mảng lưu trữ", None, hw["storageArrays"], None], ["Thiết bị Dell OME", None, hw["ome"]["devices"], None]]
    _write_rows(w2, r2, ["Hạng mục", "", "Số lượng", "Ghi chú"], rows)
    _widths(w2, {"A": 34, "B": 2, "C": 12, "D": 30})

    w3 = wb.create_sheet("HĐH guest")
    r3 = _sheet_title(w3, "HĐH của VM", f"{vt['total']} VM · {vt['poweredOn']} bật", 3)
    _write_rows(w3, r3, ["Nhóm", "Phiên bản", "VM"],
                [[CATEGORY_LABEL.get(c, c), None, n["count"]] for c, n in sorted(vt["byCategory"].items())]
                + [["Windows", k, n] for k, n in vt["windowsVersions"].items()]
                + [["Linux", v["name"], v["count"]] for v in vt["linuxVersions"]])
    _widths(w3, {"A": 20, "B": 34, "C": 10})

    w4 = wb.create_sheet("Endpoint")
    r4 = _sheet_title(w4, "Endpoint Sophos", f"{ep['alive']} agent hoạt động · " + (ep["pendingLabel"] or ep["coverageSub"]), 4)
    _write_rows(w4, r4, ["Loại", "Nền tảng", "Hoạt động", "Mất liên lạc"],
                [[r["type"], r["platform"], r["alive"], r["stale"]] for r in ep["byTypePlatform"]])
    _widths(w4, {"A": 14, "B": 14, "C": 12, "D": 14})

    w5 = wb.create_sheet("VM thiếu Sophos")
    r5 = _sheet_title(w5, "VM máy chủ thiếu agent Sophos", "Chờ ghép agent ↔ VM (lần dựng sổ CI kế tiếp), chưa đánh giá" if ep.get("pending") else "VM bật, HĐH máy chủ, chưa ghép agent", 4)
    _write_rows(w5, r5, ["Tên VM", "IP", "vCenter", "HĐH"], [[m["vm"], m["ip"], m["vcenterKey"], CATEGORY_LABEL.get(m["category"], m["category"])] for m in ep["missing"]])
    _widths(w5, {"A": 30, "B": 16, "C": 16, "D": 18})

    w6 = wb.create_sheet("Phần mềm")
    r6 = _sheet_title(w6, "Phần mềm cài đặt", sw["note"] or f"Dữ liệu lúc {parse_iso_to_vn_str(sw['capturedAt'])}", 2)
    _write_rows(w6, r6, ["Sản phẩm", "Số máy"], [["Máy có dữ liệu phần mềm", sw["reported"]], ["Endpoint Windows hoạt động", sw["windowsEndpoints"]]]
                + [[p, n] for p, n in sw["products"].items()])
    _widths(w6, {"A": 32, "B": 12})
    return to_bytes(wb, frame("asset-summary"))
