"""Recurring work of the ISO page. "Auto" tasks read their last / next date from the records ICO already keeps (never from the audit
log or any table a retention rule cuts); manual ones are typed in and completed by a person, in an append-only log."""
import datetime as dt
from typing import Any, Callable, Dict, List, Optional

from sqlalchemy.orm import Session

from ..shared.text import login_name
from ..timeutil import add_months, to_vn_date
from . import documents
from .documents import SOON_DAYS, control_codes, iso_date, text
from .models import IsoTask, IsoTaskLog

HISTORY_DAYS = 3 * 366


# ---------------------------------------------------------------- tasks ICO records by itself
def _auto(key: str, area: str, title: str, controls: List[str], cycle: str, page: str, last: Optional[dt.date], due: Optional[dt.date], today: dt.date,
          detail: str, never: Optional[str] = None) -> Dict[str, Any]:
    """`never` = what was never done, in words: late even though it has no date to count from (dropped from the row once a date is late by itself)."""
    left = (due - today).days if due else None
    return {"key": key, "area": area, "id": None, "title": title, "controls": controls, "cycle": cycle, "auto": True, "page": page, "owner": None, "note": None,
            "active": True, "lastOn": last.isoformat() if last else None, "due": due.isoformat() if due else None, "daysLeft": left,
            "late": bool(never) or (left is not None and left < 0), "never": None if left is not None and left < 0 else never, "detail": detail, "log": []}


def _drill(db: Session, today: dt.date) -> Dict[str, Any]:
    """Due as soon as ONE critical system is: a drill of another system does not move it."""
    from ..dr import service as dr
    rows = dr.due_drills(db, today, 100_000)
    valid = sum(r["last"] is not None and r["due"] > r["last"] and r["daysLeft"] >= 0 for r in rows)      # a failed drill is due on its own day
    return _auto("drill", "backup", "Diễn tập khôi phục hệ thống mức 1, 2", ["A.5.30"], "12 tháng", "bk-dr", max((r["last"] for r in rows if r["last"]), default=None),
                 rows[0]["due"] if rows else None, today, f"{valid} / {len(rows)} hệ thống còn hạn" if rows else "Chưa khai hệ thống mức 1, 2",
                 never="Có hệ thống chưa diễn tập lần nào" if any(r["last"] is None for r in rows) else None)


def _owner_review(db: Session, today: dt.date) -> Dict[str, Any]:
    from ..owners.models import ReviewCampaign as R, System
    from ..owners.review import not_leftover, period_months
    months = period_months()
    # a dry run, the parent of a split campaign and its "/x" remainder e-mail nobody, so they are no review
    sent = db.query(R).filter(R.dry_run.is_(False), R.batched.is_(False), not_leftover())
    last = sent.order_by(R.opened_at.desc()).first()
    if last is not None and last.parent_id:
        last = sent.filter(R.parent_id == last.parent_id).order_by(R.opened_at).first()      # later parts do not move the date
    on = to_vn_date(last.opened_at) if last else None
    state = "Chưa gửi kỳ nào (không tính chạy thử)" if last is None else f"Kỳ {last.period_label} {'đang mở' if last.status == 'open' else 'đã đóng'}"
    return _auto("owner_review", "owners", "Rà soát owner hệ thống và VM", ["A.5.9", "A.5.18"], f"{months} tháng", "set-reviews", on,
                 add_months(on, months) if on else None, today, state, never="Chưa rà soát lần nào" if last is None and db.query(System.id).filter(System.status == "active").first() else None)


def _vc_access(db: Session, today: dt.date) -> Dict[str, Any]:
    from ..vcaccess import service
    from ..vcaccess.rules import REVIEW_DAYS
    s = service.next_confirm(db, today)
    state = f"{s['confirmed']} / {s['total']} quyền đã xác nhận còn hạn" if s["total"] else "Chưa có quyền nào cần xác nhận"
    return _auto("vc_access", "audit", "Xác nhận quyền quản trị vCenter", ["A.8.2"], f"{REVIEW_DAYS} ngày", "security-access", s["last"], s["due"], today,
                 state + (f"; chưa đọc được quyền của {s['unread']} vCenter" if s["unread"] else ""), never="Có quyền chưa xác nhận" if s["pending"] else None)


def _documents(db: Session, today: dt.date) -> Dict[str, Any]:
    active = [d for d in documents.rows(db, today) if d["status"] == "active" and d["daysLeft"] is not None]
    late = sum(d["daysLeft"] < 0 for d in active)
    return _auto("documents", "iso", "Rà soát lại tài liệu", ["A.5.37"], "Theo từng tài liệu", "iso-documents", None,
                 dt.date.fromisoformat(active[0]["reviewOn"]) if active else None, today,
                 f"{late} / {len(active)} tài liệu quá hạn" if active else "Chưa có tài liệu nào đang áp dụng")


AUTO = (("backup", _drill), ("owners", _owner_review), ("audit", _vc_access), ("iso", _documents))      # area of the records + builder


# ---------------------------------------------------------------- tasks people record
def _log_out(r: IsoTaskLog, cancelled: Dict[int, IsoTaskLog]) -> Dict[str, Any]:
    c = cancelled.get(r.id)
    return {"id": r.id, "on": r.done_on.isoformat(), "by": r.done_by, "evidence": r.evidence, "note": r.note, "loggedBy": login_name(r.logged_by),
            "cancelled": {"by": login_name(c.logged_by), "reason": c.note} if c else None}


def _manual(t: IsoTask, logs: List[IsoTaskLog], today: dt.date) -> Dict[str, Any]:
    cancelled = {r.cancels_id: r for r in logs if r.cancels_id}
    done = sorted((r for r in logs if not r.cancels_id), key=lambda r: (r.done_on, r.id), reverse=True)
    last = next((r.done_on for r in done if r.id not in cancelled), None)
    due = add_months(last, t.every_months) if last else t.first_due
    left = (due - today).days if t.active else None
    return {"key": f"task-{t.id}", "area": "iso", "id": t.id, "title": t.title, "controls": t.controls.split("; ") if t.controls else [], "cycle": f"{t.every_months} tháng",
            "auto": False, "page": None, "owner": t.owner, "note": t.note, "active": t.active, "everyMonths": t.every_months,
            "firstDue": t.first_due.isoformat(), "lastOn": last.isoformat() if last else None, "due": due.isoformat() if t.active else None,
            "daysLeft": left, "late": left is not None and left < 0, "never": None, "detail": "", "log": [_log_out(r, cancelled) for r in done]}


def manual(db: Session, today: dt.date, active_only: bool = False) -> List[Dict[str, Any]]:
    q = db.query(IsoTask).order_by(IsoTask.id)
    tasks = q.filter(IsoTask.active.is_(True)).all() if active_only else q.all()
    logs: Dict[int, List[IsoTaskLog]] = {}
    for r in db.query(IsoTaskLog).filter(IsoTaskLog.task_id.in_([t.id for t in tasks])).order_by(IsoTaskLog.id):
        logs.setdefault(r.task_id, []).append(r)
    return [_manual(t, logs.get(t.id, []), today) for t in tasks]


def _order(t: Dict[str, Any]):
    return (not t["active"], not t["late"], t["daysLeft"] is None, t["daysLeft"] or 0, t["title"])


def listing(db: Session, today: dt.date, can: Callable[[str], bool]) -> Dict[str, Any]:
    """`can(area)`: a task whose records the reader may not open is counted in `hidden`, not shown."""
    seen = [fn(db, today) for area, fn in AUTO if can(area)]
    tasks = sorted(seen + manual(db, today), key=_order)
    live = [t for t in tasks if t["active"]]
    return {"tasks": tasks, "today": today.isoformat(), "hidden": len(AUTO) - len(seen), "controls": documents.CONTROL_LIST,
            "summary": {"soon": sum(not t["late"] and t["daysLeft"] is not None and t["daysLeft"] <= SOON_DAYS for t in live)}}


def reminders(db: Session, today: dt.date, days: int, can: Callable[[str], bool] = lambda area: True) -> List[Dict[str, Any]]:
    """Tasks for the Inbox and the calendar: late, or due within `days`. Drills and documents are left out: their own items remind already."""
    tasks = [fn(db, today) for area, fn in AUTO if fn in (_owner_review, _vc_access) and can(area)] + manual(db, today, active_only=True)
    return sorted((t for t in tasks if t["late"] or (t["daysLeft"] is not None and t["daysLeft"] <= days)), key=_order)


def save(db: Session, data: Dict[str, Any], user: str, row: Optional[IsoTask] = None) -> IsoTask:
    """New task, or `row` changed (the caller commits)."""
    title = text(data.get("title"), "Tên việc", 255)
    if not title:
        raise ValueError("Cần tên việc.")
    try:
        months = int(data.get("everyMonths"))
    except (TypeError, ValueError):
        months = 0
    if not 1 <= months <= 60:
        raise ValueError("Chu kỳ từ 1 đến 60 tháng.")
    first = iso_date(data.get("firstDue"), "Hạn đầu tiên")
    if first is None:
        raise ValueError("Cần hạn đầu tiên.")
    if row is None:
        row = IsoTask(active=True)
        db.add(row)
    row.title, row.every_months, row.first_due = title, months, first
    row.controls = "; ".join(control_codes(data.get("controls"))) or None
    row.owner, row.note = text(data.get("owner"), "Phụ trách", 120), text(data.get("note"), "Ghi chú", 1000)
    row.active, row.updated_by = data.get("active", row.active) is not False, user
    db.flush()
    return row


def brief(t: IsoTask) -> Dict[str, Any]:
    """What the operation log keeps."""
    return {"id": t.id, "title": t.title, "controls": t.controls, "everyMonths": t.every_months, "firstDue": t.first_due.isoformat(), "owner": t.owner, "active": t.active}


def done(db: Session, task: IsoTask, data: Dict[str, Any], user: str, today: dt.date) -> IsoTaskLog:
    on = iso_date(data.get("on"), "Ngày làm")
    if on is None or on > today or on < today - dt.timedelta(days=HISTORY_DAYS):
        raise ValueError("Ngày làm phải trong 3 năm qua và không ở tương lai.")
    who = text(data.get("by"), "Người làm", 120)
    if not who:
        raise ValueError("Cần người làm.")
    evidence = text(data.get("evidence"), "Biên bản", 1000)
    if not evidence:
        raise ValueError("Cần số biên bản hoặc link bằng chứng.")
    if db.query(IsoTaskLog.id).filter(IsoTaskLog.task_id == task.id, IsoTaskLog.done_on == on, IsoTaskLog.cancels_id.is_(None),
                                      IsoTaskLog.id.notin_(db.query(IsoTaskLog.cancels_id).filter(IsoTaskLog.cancels_id.isnot(None)))).first():
        raise ValueError("Ngày này đã có một lần hoàn thành.")
    row = IsoTaskLog(task_id=task.id, done_on=on, done_by=who, evidence=evidence, note=text(data.get("note"), "Ghi chú", 1000), logged_by=user)
    db.add(row)
    db.flush()
    return row


def cancel(db: Session, log: IsoTaskLog, reason: Any, user: str) -> IsoTaskLog:
    """A wrong entry is cancelled by a new row; the first one stays for the auditor."""
    why = text(reason, "Lý do", 1000)
    if not why:
        raise ValueError("Cần lý do huỷ.")
    if log.cancels_id or db.query(IsoTaskLog.id).filter(IsoTaskLog.cancels_id == log.id).first():
        raise ValueError("Dòng này đã huỷ.")
    row = IsoTaskLog(task_id=log.task_id, done_on=log.done_on, done_by=log.done_by, note=why, logged_by=user, cancels_id=log.id)
    db.add(row)
    db.flush()
    return row


def has_log(db: Session, task: IsoTask) -> bool:
    return db.query(IsoTaskLog.id).filter(IsoTaskLog.task_id == task.id).first() is not None


def build_xlsx(d: Dict[str, Any]) -> bytes:
    from openpyxl import Workbook
    from ..documents.service import frame
    from ..excel_style import _sheet_title, _widths, _write_rows, to_bytes
    wb = Workbook()
    ws = wb.active
    ws.title = "Lịch định kỳ"
    row = _sheet_title(ws, "Lịch việc định kỳ ISO 27001", f"Tính đến {dt.date.fromisoformat(d['today']):%d/%m/%Y}" + (f". {d['hidden']} việc không hiện vì chức năng đang tắt hoặc bạn chưa có quyền xem" if d["hidden"] else ""), 9)
    _write_rows(ws, row, ["Việc", "Biện pháp", "Chu kỳ", "Cách ghi", "Phụ trách", "Lần gần nhất", "Hạn", "Tình trạng", "Chi tiết"],
                [[t["title"], "; ".join(t["controls"]), t["cycle"], "ICO tự ghi" if t["auto"] else "Người làm ghi", t["owner"], t["lastOn"], t["due"],
                  "Ngừng theo dõi" if not t["active"] else "Quá hạn" if t["late"] else "", t["detail"] or t["note"]] for t in d["tasks"]])
    _widths(ws, dict(zip("ABCDEFGHI", (44, 18, 18, 16, 22, 14, 14, 16, 44))))
    log = wb.create_sheet("Lần đã làm")
    row = _sheet_title(log, "Lần đã làm", "Việc người làm ghi; dòng huỷ được giữ lại", 7)
    _write_rows(log, row, ["Việc", "Ngày làm", "Người làm", "Biên bản / bằng chứng", "Ghi chú", "Người ghi", "Huỷ"],
                [[t["title"], x["on"], x["by"], x["evidence"], x["note"], x["loggedBy"],
                  f"{x['cancelled']['by']}: {x['cancelled']['reason']}" if x["cancelled"] else None] for t in d["tasks"] for x in t["log"]])
    _widths(log, dict(zip("ABCDEFG", (44, 14, 22, 44, 36, 20, 36))))
    return to_bytes(wb, frame(None))
