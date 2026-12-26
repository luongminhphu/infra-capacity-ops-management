"""ISO 27001 → Tài liệu (area "iso"): read with Xem, change with Thao tác. ICO keeps the link, never the file."""
from typing import Any, Dict

from fastapi import APIRouter, Body, Depends, File, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from .. import inbox
from ..access import require_operate
from ..database import get_db
from ..documents.service import CodeTaken
from ..downloads import attachment
from ..evidence import service as evidence
from ..iso import documents
from ..iso.models import IsoDocument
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
    """A refused value is 422, a code already in use 409."""
    try:
        return fn()
    except CodeTaken as exc:
        raise HTTPException(409, str(exc)) from None
    except (XlsxError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from None


def _doc(db: Session, doc_id: int) -> IsoDocument:
    row = db.get(IsoDocument, doc_id)
    if row is None:
        raise HTTPException(404, "Tài liệu không còn trong danh mục.")
    return row


@router.get("/documents", summary="Danh mục tài liệu ISO 27001")
def list_documents(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _docs(db)


@router.get("/documents.xlsx", summary="Tải Excel danh mục tài liệu (sửa rồi nhập lại được)")
def documents_xlsx(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return attachment(documents.build_xlsx(documents.rows(db, today_vn())), "ICO_Danh_muc_tai_lieu.xlsx")


@router.post("/documents", summary="Thêm một tài liệu vào danh mục")
def add_document(data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db)):
    diff = _try(lambda: documents.save(db, data, user.username, today_vn()))
    return _changed(db, user, "iso.document.add", diff["after"], _docs)


@router.put("/documents/{doc_id}", summary="Sửa một tài liệu trong danh mục")
def update_document(doc_id: int, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db)):
    diff = _try(lambda: documents.save(db, data, user.username, today_vn(), _doc(db, doc_id)))
    return _changed(db, user, "iso.document.update", diff, _docs)


@router.delete("/documents/{doc_id}", summary="Xoá một tài liệu khỏi danh mục")
def delete_document(doc_id: int, user: User = Depends(require_operate), db: Session = Depends(get_db)):
    row = _doc(db, doc_id)
    detail = documents._out(row, today_vn())
    db.delete(row)
    return _changed(db, user, "iso.document.delete", detail, _docs)


@router.post("/documents/import/preview", summary="Xem trước việc nhập danh mục tài liệu từ Excel")
async def preview_documents(request: Request, file: UploadFile = File(...), user: User = Depends(require_operate), db: Session = Depends(get_db)):
    data = await read_upload(request, file)
    return await run_in_threadpool(_try, lambda: documents.plan(db, data, today_vn())[0])


@router.post("/documents/import", summary="Nhập danh mục tài liệu từ Excel, tất cả hoặc không")
async def import_documents(request: Request, file: UploadFile = File(...), user: User = Depends(require_operate), db: Session = Depends(get_db)):
    data = await read_upload(request, file)
    done = await run_in_threadpool(_try, lambda: documents.commit(db, data, user.username, today_vn()))
    return _changed(db, user, "iso.document.import",
                    {"created": len(done["create"]), "updated": len(done["update"]), "file": (file.filename or "")[:120]}, _docs)
