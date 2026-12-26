"""ISO 27001 → Tài liệu, Lịch định kỳ, Khắc phục (area "iso"): read with Xem, change with Thao tác. ICO keeps the link, never the file."""
from typing import Any, Dict

from fastapi import APIRouter, Body, Depends, File, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from .. import inbox
from ..access import can, require_operate
from ..database import get_db
from ..documents.service import CodeTaken
from ..downloads import attachment
from ..evidence import service as evidence
from ..features import get_features, is_on
from ..iso import actions, documents, schedule
from ..iso.models import IsoAction, IsoDocument, IsoTask, IsoTaskLog
from ..models import User
from ..security import get_current_user
from ..shared.xlsx_io import XlsxError, read_upload
from ..spend.fiscal import today_vn

router = APIRouter(prefix="/api/iso", tags=["iso"])


def _changed(db: Session, user: User, action: str, detail: Dict[str, Any], report):
    out = inbox.changed(db, user, action, detail, report)
    evidence.invalidate()
    return out


def _docs(db: Session):
    return documents.listing(db, today_vn())


def _try(fn):
    """A refused value is 422, a code already in use or a step out of turn 409."""
    try:
        return fn()
    except (CodeTaken, actions.Conflict) as exc:
        raise HTTPException(409, str(exc)) from None
    except (XlsxError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from None


def _doc(db: Session, doc_id: int) -> IsoDocument:
    row = db.get(IsoDocument, doc_id)
    if row is None:
        raise HTTPException(404, "Tài liệu không còn trong danh mục.")
    return row


@router.get("/documents", summary="Danh mục tài liệu ISO 27001")
def list_documents(user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return _docs(db)


@router.get("/documents.xlsx", summary="Tải Excel danh mục tài liệu (sửa rồi nhập lại được)")
def documents_xlsx(user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return attachment(documents.build_xlsx(documents.rows(db, today_vn())), "ICO_Danh_muc_tai_lieu.xlsx")


@router.post("/documents", summary="Thêm một tài liệu vào danh mục")
def add_document(data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    diff = _try(lambda: documents.save(db, data, user.username, today_vn()))
    return _changed(db, user, "iso.document.add", diff["after"], _docs)


@router.put("/documents/{doc_id}", summary="Sửa một tài liệu trong danh mục")
def update_document(doc_id: int, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    diff = _try(lambda: documents.save(db, data, user.username, today_vn(), _doc(db, doc_id)))
    return _changed(db, user, "iso.document.update", diff, _docs)


@router.delete("/documents/{doc_id}", summary="Xoá một tài liệu khỏi danh mục")
def delete_document(doc_id: int, user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    row = _doc(db, doc_id)
    detail = documents._out(row, today_vn())
    db.delete(row)
    return _changed(db, user, "iso.document.delete", detail, _docs)


@router.post("/documents/import/preview", summary="Xem trước việc nhập danh mục tài liệu từ Excel")
async def preview_documents(request: Request, file: UploadFile = File(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    data = await read_upload(request, file)
    return await run_in_threadpool(_try, lambda: documents.plan(db, data, today_vn())[0])


@router.post("/documents/import", summary="Nhập danh mục tài liệu từ Excel, tất cả hoặc không")
async def import_documents(request: Request, file: UploadFile = File(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    data = await read_upload(request, file)
    done = await run_in_threadpool(_try, lambda: documents.commit(db, data, user.username, today_vn()))
    return _changed(db, user, "iso.document.import",
                    {"created": len(done["create"]), "updated": len(done["update"]), "file": (file.filename or "")[:120]}, _docs)


# ---------------------------------------------------------------- Lịch định kỳ
def _schedule(user: User):
    def view(db: Session):
        on = get_features(db)
        return schedule.listing(db, today_vn(), lambda area: can(user, area) and (area != "backup" or is_on(on, "backup")))
    return view


def _task(db: Session, task_id: int) -> IsoTask:
    row = db.get(IsoTask, task_id)
    if row is None:
        raise HTTPException(404, "Việc này không còn trong lịch.")
    return row


@router.get("/schedule", summary="Lịch việc định kỳ ISO 27001")
def list_schedule(user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return _schedule(user)(db)


@router.get("/schedule.xlsx", summary="Tải Excel lịch việc định kỳ và các lần đã làm")
def schedule_xlsx(user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return attachment(schedule.build_xlsx(_schedule(user)(db)), "ICO_Lich_dinh_ky.xlsx")


@router.post("/tasks", summary="Thêm việc định kỳ do người làm ghi")
def add_task(data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    row = _try(lambda: schedule.save(db, data, user.username))
    return _changed(db, user, "iso.task.add", schedule.brief(row), _schedule(user))


@router.put("/tasks/{task_id}", summary="Sửa hoặc ngừng theo dõi một việc định kỳ")
def update_task(task_id: int, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    row = _task(db, task_id)
    before = schedule.brief(row)
    _try(lambda: schedule.save(db, data, user.username, row))
    return _changed(db, user, "iso.task.update", {"before": before, "after": schedule.brief(row)}, _schedule(user))


@router.delete("/tasks/{task_id}", summary="Xoá việc định kỳ chưa từng ghi hoàn thành")
def delete_task(task_id: int, user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    row = _task(db, task_id)
    if schedule.has_log(db, row):
        raise HTTPException(409, "Việc này đã có lần hoàn thành. Chọn Ngừng theo dõi để giữ lịch sử.")
    detail = schedule.brief(row)
    db.delete(row)
    return _changed(db, user, "iso.task.delete", detail, _schedule(user))


@router.post("/tasks/{task_id}/done", summary="Ghi một lần hoàn thành việc định kỳ")
def complete_task(task_id: int, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    row = _task(db, task_id)
    log = _try(lambda: schedule.done(db, row, data, user.username, today_vn()))
    return _changed(db, user, "iso.task.done", {"task": row.title, "on": log.done_on.isoformat(), "by": log.done_by, "evidence": log.evidence}, _schedule(user))


@router.post("/tasks/logs/{log_id}/cancel", summary="Huỷ một lần hoàn thành ghi nhầm, giữ lại dòng cũ")
def cancel_task_log(log_id: int, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    log = db.get(IsoTaskLog, log_id, with_for_update=True)      # two people cancelling at once: the second one reads the first
    if log is None:
        raise HTTPException(404, "Không thấy lần hoàn thành này.")
    row = _try(lambda: schedule.cancel(db, log, data.get("reason"), user.username))
    return _changed(db, user, "iso.task.cancel", {"task": log.task_id, "on": log.done_on.isoformat(), "reason": row.note}, _schedule(user))


# ---------------------------------------------------------------- Khắc phục
def _actions(user: User):
    return lambda db: actions.listing(db, today_vn(), user)


def _action(db: Session, action_id: int) -> IsoAction:
    row = db.get(IsoAction, action_id, with_for_update=True)
    if row is None:
        raise HTTPException(404, "Điểm khắc phục không còn trong danh sách.")
    return row


@router.get("/actions", summary="Điểm không phù hợp và khắc phục")
def list_actions(user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return _actions(user)(db)


@router.get("/actions.xlsx", summary="Tải Excel điểm khắc phục và các bước đã làm")
def actions_xlsx(user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    today = today_vn()
    return attachment(actions.build_xlsx(actions.rows(db, today), today), "ICO_Khac_phuc.xlsx")


@router.post("/actions", summary="Ghi một điểm khắc phục")
def add_action(data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    row = _try(lambda: actions.save(db, data, user.username))
    return _changed(db, user, "iso.action.add", {"code": actions.code(row), "title": row.title}, _actions(user))


@router.put("/actions/{action_id}", summary="Sửa một điểm khắc phục đang mở")
def update_action(action_id: int, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    row = _action(db, action_id)
    _try(lambda: actions.save(db, data, user.username, row))
    return _changed(db, user, "iso.action.update", {"code": actions.code(row), "title": row.title, "dueOn": row.due_on.isoformat()}, _actions(user))


@router.post("/actions/{action_id}/done", summary="Ghi đã khắc phục, chuyển sang chờ kiểm tra hiệu quả")
def complete_action(action_id: int, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    row = _action(db, action_id)
    _try(lambda: actions.done(db, row, data, user, today_vn()))
    return _changed(db, user, "iso.action.done", {"code": actions.code(row)}, _actions(user))


@router.post("/actions/{action_id}/verify", summary="Kiểm tra hiệu quả khắc phục; người khắc phục làm thì ghi là tự kiểm tra")
def verify_action(action_id: int, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    row = _action(db, action_id)
    _try(lambda: actions.verify(db, row, data, user, today_vn()))
    return _changed(db, user, "iso.action.verify", {"code": actions.code(row), "status": actions.state(row)}, _actions(user))
