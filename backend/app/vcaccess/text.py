"""Fixed wording shared by the PDF and the Excel of the vCenter access review (the page reads the same from the report payload)."""
from typing import Any, Dict

from ..timeutil import parse_iso_to_vn_str

KPI = [("grants", "Quyền cần rà soát"), ("tierA", "Bậc A"), ("V03", "Chưa xác nhận / quá hạn"), ("V02", "Gán thẳng quyền sửa phân quyền"),
       ("V01", "Tài khoản ICO thừa quyền")]
TIERS = {"A": "A — quản trị nền tảng", "B": "B — tác động VM / dữ liệu"}
ICO_TEXT = {"ok": "Chỉ có quyền chỉ-đọc", "bad": "Thừa quyền", "unknown": "Chưa kiểm được"}
ASSUMPTIONS = ("Quyền của tài khoản ICO được kiểm bằng quyền hiệu dụng của phiên đọc, nên tính cả Global Permission và group.",
               "Xác nhận chỉ có giá trị khi role, phạm vi và lan xuống không đổi kể từ lúc xác nhận; vCenter dựng lại thì phải xác nhận lại.",
               "Tài khoản hệ thống của vCenter (solution user, group mặc định) chỉ cần xác nhận một lần.")


def scope_text(r: Dict[str, Any]) -> str:
    return "Toàn vCenter" if r["isRoot"] else (r["entityPath"] or r["entityMoid"])


def review_text(r: Dict[str, Any]) -> str:
    rv = r["review"]
    if rv["status"] == "pending":
        return "Chưa xác nhận"
    return f"{'Quá hạn · ' if rv['status'] == 'expired' else ''}{rv['reviewedBy'] or '—'} · {parse_iso_to_vn_str(rv['reviewedAt'], '%d/%m/%Y')}"


def principal_text(r: Dict[str, Any]) -> str:
    return f"{r['principal']} ({'group' if r['isGroup'] else 'user'})"


def ico_text(v: Dict[str, Any]) -> str:
    if not v["read"]:
        return "Chưa đọc được"
    if v["icoStatus"] == "bad":
        return f"{ICO_TEXT['bad']}: {v['icoExtraText']}"
    if v["icoStatus"] == "unknown":
        return ICO_TEXT["unknown"] + (f" — {v['icoNote']}" if v["icoNote"] else "")
    return ICO_TEXT["ok"] + (f" + {v['icoAllowedText']}" if v.get("icoAllowedText") else "")
