"""Nonconformities and corrective actions (KP-n): open → done (cause and prevention written) → verified by someone else, or back to open.
Who recorded the fix may close it alone; it is then shown as "self", never as verified, until another account checks it."""
import datetime as dt
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models import User
from ..shared.text import login_name
from ..timeutil import to_vn_date
from .documents import CONTROL_LIST, SOON_DAYS, control_codes, iso_date, text
from .models import ACTION_STATES, ACTION_STEPS, SELF_CHECKED, IsoAction, IsoActionLog

CHECK_DAYS = 7      # a fix nobody checked for this long comes back to the Inbox
STATES = {"open": ACTION_STATES["open"], "done": ACTION_STATES["done"], "self": SELF_CHECKED, "verified": ACTION_STATES["verified"]}      # what readers see
_TEXTS = {"immediate": ("immediate", "Xử lý ngay"), "rootCause": ("root_cause", "Nguyên nhân gốc"), "prevent": ("prevent", "Ngăn lặp lại")}


class Conflict(ValueError):
    """The step does not fit the state, or the person may not take it (HTTP 409)."""


def code(row: IsoAction) -> str:
    return f"KP-{row.id}"


def _accounts(db: Session, me: Optional[User]) -> Tuple[Set[int], Set[str]]:
    """Ids and usernames of the reader, with any other account on the same e-mail (a local and an SSO one). The id survives a rename at the
    identity provider; the name covers a row restored without its id."""
    if me is None:
        return set(), set()
    mail = (me.email or "").strip().lower()
    same = db.query(User.id, User.username).filter(func.lower(func.trim(User.email)) == mail).all() if mail else []
    return {me.id, *(i for i, _n in same)}, {me.username, *(n for _i, n in same)}


def _own(r: IsoAction, mine: Tuple[Set[int], Set[str]]) -> bool:
    return r.done_by in mine[1] or (r.done_by_id is not None and r.done_by_id in mine[0])


def state(r: IsoAction) -> str:
    return "self" if r.status == "done" and r.self_checked_on else r.status


def _out(r: IsoAction, logs: List[IsoActionLog], today: dt.date, mine: Tuple[Set[int], Set[str]] = (set(), set())) -> Dict[str, Any]:
    left = (r.due_on - today).days if r.status == "open" else None
    return {"id": r.id, "code": code(r), "title": r.title, "source": r.source, "controls": r.controls.split("; ") if r.controls else [], "owner": r.owner,
            **{f: getattr(r, c) for f, (c, _label) in _TEXTS.items()}, "dueOn": r.due_on.isoformat(), "daysLeft": left, "status": state(r),
            "statusLabel": STATES[state(r)], "doneOn": r.done_on.isoformat() if r.done_on else None, "doneBy": login_name(r.done_by),
            "selfCheckedOn": r.self_checked_on.isoformat() if r.self_checked_on else None, "verifiedOn": r.verified_on.isoformat() if r.verified_on else None,
            "incidentId": r.incident_id, "openedOn": to_vn_date(r.created_at).isoformat(), "mine": _own(r, mine),
            "log": [{"on": to_vn_date(x.at).isoformat(), "by": x.by, "step": x.step, "stepLabel": ("Tự kiểm tra " + ACTION_STEPS[x.step][len("Kiểm tra "):]) if x.self_check else ACTION_STEPS[x.step], "note": x.note} for x in logs]}


def rows(db: Session, today: dt.date, me: Optional[User] = None, with_log: bool = True) -> List[Dict[str, Any]]:
    """Open ones by due date, then waiting for a check, then self-checked, then closed (latest first)."""
    logs: Dict[int, List[IsoActionLog]] = {}
    for x in db.query(IsoActionLog).order_by(IsoActionLog.id) if with_log else ():
        logs.setdefault(x.action_id, []).append(x)
    order, mine = list(STATES), _accounts(db, me)
    out = [_out(r, logs.get(r.id, []), today, mine) for r in db.query(IsoAction)]
    return sorted(out, key=lambda a: (order.index(a["status"]), a["daysLeft"] or 0, -a["id"]))


def summary(items: List[Dict[str, Any]]) -> Dict[str, int]:
    left = [a["daysLeft"] for a in items if a["status"] == "open"]
    return {"total": len(items), **{s: sum(a["status"] == s for a in items) for s in STATES}, "late": sum(n < 0 for n in left),
            "soon": sum(0 <= n <= SOON_DAYS for n in left)}


def listing(db: Session, today: dt.date, me: User) -> Dict[str, Any]:
    items = rows(db, today, me)
    return {"actions": items, "summary": summary(items), "controls": CONTROL_LIST}


def due(db: Session, today: dt.date, days: int) -> List[Dict[str, Any]]:
    q = db.query(IsoAction).filter(IsoAction.status == "open", IsoAction.due_on <= today + dt.timedelta(days=days)).order_by(IsoAction.due_on, IsoAction.id)
    return [_out(r, [], today) for r in q]


def unchecked(db: Session, today: dt.date) -> List[Dict[str, Any]]:
    q = db.query(IsoAction).filter(IsoAction.status == "done", IsoAction.self_checked_on.is_(None), IsoAction.done_on <= today - dt.timedelta(days=CHECK_DAYS)).order_by(IsoAction.done_on, IsoAction.id)
    return [_out(r, [], today) for r in q]


def _log(db: Session, row: IsoAction, step: str, user: str, note: Optional[str], self_check: bool = False) -> None:
    db.add(IsoActionLog(action_id=row.id, step=step, by=user, note=note, self_check=self_check))


def save(db: Session, data: Dict[str, Any], user: str, row: Optional[IsoAction] = None) -> IsoAction:
    """New action, or an open one changed (the caller commits). A closed or waiting one keeps what was checked."""
    if row is not None and row.status != "open":
        raise Conflict("Điểm này đã ghi khắc phục, không sửa nội dung được nữa.")
    title = text(data.get("title"), "Tên điểm", 255)
    if not title:
        raise ValueError("Cần tên điểm khắc phục.")
    on = iso_date(data.get("dueOn"), "Hạn xử lý")
    if on is None:
        raise ValueError("Cần hạn xử lý.")
    vals = {"title": title, "due_on": on, "source": text(data.get("source"), "Phát hiện từ", 255), "owner": text(data.get("owner"), "Phụ trách", 120),
            "controls": "; ".join(control_codes(data.get("controls"))) or None, **{c: text(data.get(f), label, 2000) for f, (c, label) in _TEXTS.items()}}
    incident = str(data.get("incidentId") or "")
    if incident:
        from ..events.models import OpsIncident
        if not incident.isdecimal() or len(incident) > 9 or db.get(OpsIncident, int(incident)) is None:
            raise ValueError("Không có sự cố này.")
    vals["incident_id"] = int(incident) if incident else None
    old = row.due_on if row else None
    if row is None:
        row = IsoAction(status="open")
        db.add(row)
    for k, v in vals.items():
        setattr(row, k, v)
    db.flush()
    if old is None:
        _log(db, row, "create", user, None)
    elif old != on:
        _log(db, row, "due", user, f"{old:%d/%m/%Y} → {on:%d/%m/%Y}")
    return row


def done(db: Session, row: IsoAction, data: Dict[str, Any], user: User, today: dt.date) -> None:
    if row.status != "open":
        raise Conflict("Điểm này không còn ở trạng thái đang mở.")
    if not (row.root_cause and row.prevent):
        raise ValueError("Ghi nguyên nhân gốc và cách ngăn lặp lại trước khi ghi đã khắc phục.")
    on, note = iso_date(data.get("on"), "Ngày khắc phục"), text(data.get("note"), "Bằng chứng", 1000)
    if on is None or on > today or on < to_vn_date(row.created_at) - dt.timedelta(days=366):
        raise ValueError("Ngày khắc phục không hợp lệ hoặc ở tương lai.")
    if not note:
        raise ValueError("Cần bằng chứng đã khắc phục (số phiếu, biên bản hoặc link).")
    row.status, row.done_on, row.done_by, row.done_by_id = "done", on, user.username, user.id
    _log(db, row, "done", user.username, note)


def verify(db: Session, row: IsoAction, data: Dict[str, Any], user: User, today: dt.date) -> None:
    """`ok` false sends it back to open with the reason. Who recorded the fix closes it as a self-check, once; only another account verifies."""
    if row.status != "done":
        raise Conflict("Điểm này chưa ở bước kiểm tra.")
    own = _own(row, _accounts(db, user))
    if own and row.self_checked_on:
        raise Conflict("Bạn đã tự kiểm tra điểm này. Lần kiểm tra tiếp theo cần người khác làm.")
    note = text(data.get("note"), "Kết quả kiểm tra", 1000)
    if not note:
        raise ValueError("Cần ghi kết quả kiểm tra.")
    if data.get("ok") is True:
        if own:
            row.self_checked_on = today
        else:
            row.status, row.verified_on = "verified", today
        _log(db, row, "accept", user.username, note, own)
    elif data.get("ok") is False:
        row.status, row.done_on, row.done_by, row.done_by_id, row.self_checked_on = "open", None, None, None, None
        _log(db, row, "reject", user.username, note, own)
    else:
        raise ValueError("Chọn đạt hoặc không đạt.")


def build_xlsx(items: List[Dict[str, Any]], today: dt.date) -> bytes:
    from openpyxl import Workbook
    from ..documents.service import frame
    from ..excel_style import _sheet_title, _widths, _write_rows, to_bytes
    wb = Workbook()
    ws = wb.active
    ws.title = "Khắc phục"
    row = _sheet_title(ws, "Điểm không phù hợp và khắc phục", f"Tính đến {today:%d/%m/%Y}. “{SELF_CHECKED}” = người khắc phục tự kiểm tra, chưa có người kiểm tra độc lập", 14)
    _write_rows(ws, row, ["Mã", "Điểm", "Phát hiện từ", "Biện pháp", "Phụ trách", "Xử lý ngay", "Nguyên nhân gốc", "Ngăn lặp lại", "Hạn", "Trạng thái", "Ngày khắc phục",
                          "Ngày tự kiểm tra", "Ngày người khác kiểm tra", "Sự cố"],
                [[a["code"], a["title"], a["source"], "; ".join(a["controls"]), a["owner"], a["immediate"], a["rootCause"], a["prevent"], a["dueOn"], a["statusLabel"],
                  a["doneOn"], a["selfCheckedOn"], a["verifiedOn"], f"#{a['incidentId']}" if a["incidentId"] else None] for a in items])
    _widths(ws, dict(zip("ABCDEFGHIJKLMN", (9, 40, 26, 16, 20, 36, 36, 36, 13, 24, 15, 17, 24, 10))))
    log = wb.create_sheet("Các bước")
    row = _sheet_title(log, "Các bước đã làm", "Chỉ thêm, không sửa", 5)
    _write_rows(log, row, ["Mã", "Ngày", "Bước", "Người ghi", "Nội dung"], [[a["code"], x["on"], x["stepLabel"], x["by"], x["note"]] for a in items for x in a["log"]])
    _widths(log, dict(zip("ABCDE", (9, 13, 20, 20, 70))))
    return to_bytes(wb, frame(None))
