"""Document register: list, save, Excel round trip. Rows of ICO's own reports are read from documents.service, never written here."""
import datetime as dt
import re
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlsplit

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..documents import service as reports
from ..documents.registry import KINDS
from ..evidence.catalog import CATALOG
from ..shared.text import norm_text
from .models import STATUSES, IsoDocument

SOON_DAYS = 30
MAX_ROWS = 1000
CONTROLS = {r["code"]: r["title"] for r in CATALOG}
_CONTROL = {re.sub(r"[^A-Z0-9.]", "", c.upper()): c for c in CONTROLS}
# field → column title of the workbook; "id" is the hidden key of the round trip
HEAD = {"id": "ID", "code": "Mã", "title": "Tên tài liệu", "kind": "Loại", "version": "Phiên bản", "owner": "Phụ trách", "approver": "Người duyệt",
        "approvedOn": "Ngày duyệt", "reviewOn": "Rà soát lại", "status": "Trạng thái", "controls": "Biện pháp", "link": "Link bản gốc"}
_COLS = {"code": "code", "title": "title", "kind": "kind", "version": "version", "owner": "owner", "approver": "approver", "approvedOn": "approved_on",
         "reviewOn": "review_on", "status": "status", "controls": "controls", "link": "link"}


class Taken(ValueError):
    """The code belongs to another document (HTTP 409)."""


def text(v: Any, label: str, size: int) -> Optional[str]:
    s = " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", str(v)).split()) if v is not None else ""
    if len(s) > size:
        raise ValueError(f"{label} tối đa {size} ký tự.")
    return s or None


def iso_date(v: Any, label: str) -> Optional[dt.date]:
    if v in (None, ""):
        return None
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return dt.datetime.strptime(str(v).strip(), fmt).date()
        except ValueError:
            pass
    raise ValueError(f"{label} phải là ngày, dạng dd/mm/yyyy.")


def _pick(v: Any, options: Dict[str, str], label: str) -> str:
    """A key or its Vietnamese label."""
    hit = next((k for k, t in options.items() if norm_text(str(v or "")) in (norm_text(k), norm_text(t))), None)
    if hit is None:
        raise ValueError(f"{label} phải là một trong: {', '.join(options.values())}.")
    return hit


def _link(v: Any) -> Optional[str]:
    s = str(v or "").strip()
    if not s:
        return None
    try:
        u = urlsplit(s)
        ok = u.scheme == "https" and u.hostname and "@" not in u.netloc
    except ValueError:
        ok = False
    if not ok or len(s) > 1000 or re.search(r"[\s\x00-\x1f\"'<>\\]", s):
        raise ValueError("Link bản gốc phải bắt đầu bằng https://, không có dấu cách, tối đa 1.000 ký tự.")
    return s


def control_codes(v: Any) -> List[str]:
    """Catalog codes from a list or "A.8.13; A.5.30"; unknown code = ValueError."""
    out = []
    for raw in (v if isinstance(v, list) else re.split(r"[;,\n]", str(v or ""))):
        key = re.sub(r"[^A-Z0-9.]", "", str(raw).upper())
        if not key:
            continue
        if key not in _CONTROL:
            raise ValueError(f"Không có biện pháp “{str(raw).strip()[:40]}” trong danh mục.")
        out.append(_CONTROL[key])
    return [c for c in CONTROLS if c in out]


def clean(data: Dict[str, Any], today: dt.date) -> Dict[str, Any]:
    """Column values of one document; ValueError names the field."""
    title = text(data.get("title"), "Tên tài liệu", 255)
    if not title:
        raise ValueError("Cần tên tài liệu.")
    code = (text(data.get("code"), "Mã", 40) or "").upper() or None
    if code and not reports.CODE_RX.fullmatch(code):
        raise ValueError("Mã tài liệu gồm chữ không dấu, số, dấu gạch nối, chấm, gạch chéo; tối đa 40 ký tự.")
    version = data.get("version")
    out = {"code": code, "title": title, "kind": _pick(data.get("kind"), KINDS, "Loại"),
           "version": text(version, "Phiên bản", 16) or "0.1", "owner": text(data.get("owner"), "Phụ trách", 120),
           "approver": text(data.get("approver"), "Người duyệt", 120), "approved_on": iso_date(data.get("approvedOn"), "Ngày duyệt"),
           "review_on": iso_date(data.get("reviewOn"), "Rà soát lại"), "status": _pick(data.get("status") or "draft", STATUSES, "Trạng thái"),
           "link": _link(data.get("link")), "controls": "; ".join(control_codes(data.get("controls"))) or None}
    if out["approved_on"] and out["approved_on"] > today:
        raise ValueError("Ngày duyệt không ở tương lai.")
    if out["status"] == "active" and not (out["approved_on"] and out["review_on"]):
        raise ValueError("Tài liệu đang áp dụng cần ngày duyệt và ngày rà soát lại.")
    if out["approved_on"] and out["review_on"] and out["review_on"] <= out["approved_on"]:
        raise ValueError("Ngày rà soát lại phải sau ngày duyệt.")
    return out


def _out(r: IsoDocument, today: dt.date) -> Dict[str, Any]:
    left = (r.review_on - today).days if r.review_on and r.status == "active" else None
    return {"id": r.id, "code": r.code, "title": r.title, "kind": r.kind, "kindLabel": KINDS[r.kind], "version": r.version, "owner": r.owner,
            "approver": r.approver, "approvedOn": r.approved_on.isoformat() if r.approved_on else None,
            "reviewOn": r.review_on.isoformat() if r.review_on else None, "status": r.status, "statusLabel": STATUSES[r.status], "link": r.link,
            "controls": r.controls.split("; ") if r.controls else [], "daysLeft": left}


def rows(db: Session, today: dt.date) -> List[Dict[str, Any]]:
    """Soonest review first, then documents without one."""
    out = [_out(r, today) for r in db.query(IsoDocument)]
    return sorted(out, key=lambda r: (r["status"] == "retired", r["daysLeft"] is None, r["daysLeft"] or 0, r["code"] or "~", r["title"]))


def due(db: Session, today: dt.date, days: int) -> List[Dict[str, Any]]:
    """Documents in use whose review falls within `days` (late ones included)."""
    q = db.query(IsoDocument).filter(IsoDocument.status == "active", IsoDocument.review_on <= today + dt.timedelta(days=days))
    return [_out(r, today) for r in q.order_by(IsoDocument.review_on, IsoDocument.id)]


def listing(db: Session, today: dt.date) -> Dict[str, Any]:
    docs = rows(db, today)
    active = [d for d in docs if d["status"] == "active"]
    return {"documents": docs, "summary": summary(docs),
            "reports": [{"code": d["code"], "title": d["title"], "version": d["version"]} for d in reports.listing(db)],
            "uncovered": [c for c in CONTROLS if not any(c in d["controls"] for d in active)],
            "kinds": KINDS, "statuses": STATUSES, "controls": [{"code": c, "title": t} for c, t in CONTROLS.items()]}


def summary(docs: List[Dict[str, Any]]) -> Dict[str, int]:
    left = [d["daysLeft"] for d in docs if d["daysLeft"] is not None]
    return {"total": len(docs), "active": sum(d["status"] == "active" for d in docs), "draft": sum(d["status"] == "draft" for d in docs),
            "overdue": sum(n < 0 for n in left), "soon": sum(0 <= n <= SOON_DAYS for n in left)}


def _check_code(code: Optional[str], codes: Dict[str, str]) -> None:
    if code and code in codes:
        raise Taken(f"Mã {code} đang dùng cho “{codes[code]}”.")


def _report_codes(db: Session) -> Dict[str, str]:
    return {d["code"]: d["title"] for d in reports.listing(db) if d["code"]}


def save(db: Session, data: Dict[str, Any], user: str, today: dt.date, row: Optional[IsoDocument] = None) -> Dict[str, Any]:
    """New document, or `row` changed (the caller commits). Returns {"before", "after"}."""
    vals = clean(data, today)
    others = {d.code: d.title for d in db.query(IsoDocument).filter(IsoDocument.code == vals["code"]) if d is not row} if vals["code"] else {}
    _check_code(vals["code"], {**_report_codes(db), **others})
    before = _out(row, today) if row else None
    if row is None:
        row = IsoDocument()
        db.add(row)
    for k, v in vals.items():
        setattr(row, k, v)
    row.updated_by = user
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise Taken("Có người vừa dùng mã này. Tải lại trang rồi thử lại.") from None
    return {"before": before, "after": _out(row, today)}


# ---------------------------------------------------------------- Excel
def build_xlsx(docs: List[Dict[str, Any]]) -> bytes:
    from openpyxl import Workbook
    from ..documents.service import frame
    from ..excel_style import _sheet_title, _widths, _write_rows, to_bytes
    wb = Workbook()
    ws = wb.active
    ws.title = "Tài liệu"
    row = _sheet_title(ws, "Danh mục tài liệu", "Sửa trên file này rồi nhập lại vào ICO. Dòng không có trong file thì giữ nguyên.", len(HEAD))
    show = {"kind": lambda d: d["kindLabel"], "status": lambda d: d["statusLabel"], "controls": lambda d: "; ".join(d["controls"])}
    _write_rows(ws, row, list(HEAD.values()), [[show[f](d) if f in show else d[f] for f in HEAD] for d in docs], {1: "0"})
    for col in "BE":                                        # typed "2.0" stays "2.0", in new lines too
        ws.column_dimensions[col].number_format = "@"
        for r in range(row + 1, row + 1 + len(docs)):
            ws[f"{col}{r}"].number_format = "@"
    _widths(ws, dict(zip("ABCDEFGHIJKL", (6, 18, 44, 20, 11, 22, 22, 13, 13, 16, 28, 60))))
    ws.column_dimensions["A"].hidden = True
    return to_bytes(wb, frame(None))


def plan(db: Session, data: bytes, today: dt.date) -> Tuple[Dict[str, Any], List[Tuple[Optional[IsoDocument], Dict[str, Any]]]]:
    """(preview, [(row or None, values)]) of a workbook: matched by the hidden ID, then by code, then by title among documents
    without a code (a line typed by hand has no ID, so the same file can be imported twice); nothing is deleted."""
    from ..shared.xlsx_io import XlsxError, read_rows
    names = {norm_text(t): f for f, t in HEAD.items()}
    for _sheet, lines in read_rows(data, max_sheets=5, max_rows=MAX_ROWS + 21, max_cols=30):
        at = next((i for i, r in enumerate(lines[:20]) if norm_text(HEAD["title"]) in [norm_text(str(c or "")) for c in r]), None)
        if at is not None:
            break
    else:
        raise XlsxError("Không thấy cột “Tên tài liệu”. Hãy dùng file xuất từ trang này làm mẫu.")
    if len(lines) - at - 1 > MAX_ROWS:
        raise XlsxError(f"File có hơn {MAX_ROWS} dòng tài liệu. Hãy tách thành nhiều file.")
    cols = {names[norm_text(str(c or ""))]: i for i, c in enumerate(lines[at]) if norm_text(str(c or "")) in names}
    have = db.query(IsoDocument).all()
    by_id, by_code = {r.id: r for r in have}, {r.code: r for r in have if r.code}
    by_title = {(norm_text(r.title), r.kind): r for r in have if not r.code}
    taken, writes, seen = _report_codes(db), [], set()
    out: Dict[str, Any] = {"create": [], "update": [], "same": 0, "errors": []}
    for n, line in enumerate(lines[at + 1:], at + 2):
        got = {f: line[i] if i < len(line) else None for f, i in cols.items()}
        if not any(v not in (None, "") for f, v in got.items() if f != "id"):
            continue
        row = by_id.get(got.get("id"))
        try:
            if row and (got.get("code") or "") != (row.code or "") and norm_text(str(got.get("title") or "")) != norm_text(row.title):
                raise ValueError(f"ID ở cột ẩn thuộc tài liệu khác (“{row.title}”). Hãy xuất lại file từ ICO này rồi sửa.")
            if row is None:
                row = by_code.get(str(got.get("code") or "").strip().upper())
            if row is None and got.get("title"):
                row = by_title.get((norm_text(" ".join(str(got["title"]).split())), _pick(got.get("kind"), KINDS, "Loại")))
            if row:                                          # a column missing from the file keeps its value, so does an emptied status or version
                old = _out(row, today)
                got = {**{f: old[f] for f in _COLS}, **{f: v for f, v in got.items() if f not in ("status", "version") or v not in (None, "")}}
            vals = clean(got, today)
            if row and row.id in seen:
                raise ValueError("Tài liệu này đã có ở một dòng phía trên.")
            _check_code(vals["code"], taken)
        except ValueError as exc:
            out["errors"].append({"row": n, "title": str(got.get("title") or got.get("code") or "")[:120], "message": str(exc)})
            continue
        if vals["code"]:
            taken[vals["code"]] = vals["title"]
        if row:
            seen.add(row.id)
        changed = [HEAD[f] for f, c in _COLS.items() if getattr(row, c) != vals[c]] if row else None
        if row and not changed:
            out["same"] += 1
            continue
        out["update" if row else "create"].append({"row": n, "code": vals["code"], "title": vals["title"], "changed": changed or []})
        writes.append((row, vals))
    for r in have:                                           # a code given away in the file but still held by a document outside it
        if r.id not in seen and r.code in taken and any(v["code"] == r.code for _row, v in writes):
            out["errors"].append({"row": 0, "title": r.title, "message": f"Mã {r.code} đang dùng cho “{r.title}”, tài liệu này không có trong file."})
    return out, writes


def commit(db: Session, data: bytes, user: str, today: dt.date) -> Dict[str, Any]:
    """Write a workbook, all rows or none (the caller commits)."""
    preview, writes = plan(db, data, today)
    if preview["errors"]:
        raise ValueError(f"Còn {len(preview['errors'])} dòng lỗi, chưa ghi gì.")
    for row, vals in writes:                                 # free the codes first: two documents may swap theirs
        if row is not None and row.code != vals["code"]:
            row.code = None
    try:
        db.flush()
        for row, vals in writes:
            if row is None:
                row = IsoDocument()
                db.add(row)
            for k, v in vals.items():
                setattr(row, k, v)
            row.updated_by = user
        db.flush()
    except IntegrityError:
        db.rollback()
        raise Taken("Danh mục vừa bị sửa ở nơi khác. Tải lại trang rồi nhập lại.") from None
    return preview
