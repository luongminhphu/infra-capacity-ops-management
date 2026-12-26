"""Settings → Sao lưu & khôi phục: export of the configuration file and of the spend attachment packs (admin)."""
import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import downloads
from ..config_backup import attachments, crypto, export, relink, restore
from ..database import get_db
from ..models import AuditLog, User
from ..security import require_admin, client_ip
from ..shared import xlsx_io
from .auth import require_recent

router = APIRouter(prefix="/api/admin/config-backup", tags=["config_backup"])


STEP_UP = "xuất hoặc khôi phục cấu hình"
MAX_UPLOAD = 30 * 1024 * 1024     # the configuration file holds no blobs; the global body limit is 32 MB


class ExportBody(BaseModel):
    passphrase: str


def _audit(db: Session, user: User, request: Request, action: str, **detail) -> None:
    db.add(AuditLog(username=user.username, action=action, client_ip=client_ip(request),
                    detail=json.dumps(detail, ensure_ascii=False)))
    db.commit()


@router.post("/export", summary="Tải file cấu hình (mã hoá bí mật bằng mật khẩu file)")
def export_config(body: ExportBody, request: Request, user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    require_recent(request, STEP_UP)
    if len(body.passphrase) < crypto.MIN_PASSPHRASE:
        raise HTTPException(400, f"Mật khẩu file cần ít nhất {crypto.MIN_PASSPHRASE} ký tự.")
    data = export.build(db, body.passphrase)
    _audit(db, user, request, "config_backup.export", bytes=len(data))
    return downloads.attachment(data, f"ico-config-{downloads.stamp()}.zip")


@router.get("/attachments", summary="Kế hoạch các gói file đính kèm Chi phí")
def attachment_plan(user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    return {"parts": attachments.plan(db)}


@router.get("/attachments/{part}", summary="Tải một gói file đính kèm (khoảng id theo kế hoạch)")
def attachment_part(part: int, first: int, last: int, request: Request, user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    try:
        data = attachments.part(db, part, first, last)
    except LookupError:
        raise HTTPException(404, "Không có gói này.")
    _audit(db, user, request, "config_backup.attachments", part=part, first=first, last=last, bytes=len(data))
    return downloads.attachment(data, f"ico-attachments-{part:03d}-{downloads.stamp()}.zip")


async def _read_upload(request: Request, file: UploadFile) -> bytes:
    return await xlsx_io.read_limited(request, file, MAX_UPLOAD, "File cấu hình")


@router.post("/restore/preview", summary="Xem trước file cấu hình trước khi khôi phục")
async def restore_preview(request: Request, file: UploadFile = File(...), passphrase: str = Form(...),
                          user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    return await run_in_threadpool(restore.preview, db, await _read_upload(request, file), passphrase, user)


@router.post("/restore", summary="Khôi phục cấu hình từ file (ghi đè các nhóm có trong file)")
async def restore_apply(request: Request, file: UploadFile = File(...), passphrase: str = Form(...), overwrite: bool = Form(False),
                        user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    require_recent(request, STEP_UP)          # before the upload is read
    out = await run_in_threadpool(restore.apply, db, await _read_upload(request, file), passphrase, user, overwrite)
    _audit(db, user, request, "config_backup.restore", overwrite=overwrite, groups=out["groups"], droppedChannels=out["droppedChannels"])
    return out


@router.post("/restore/attachments", summary="Nạp một gói file đính kèm Chi phí vào kho file")
async def restore_attachments(request: Request, file: UploadFile = File(...), user: User = Depends(require_admin),
                              db: Session = Depends(get_db, scope="function")):
    out = await run_in_threadpool(attachments.restore_part, db, await _read_upload(request, file))
    _audit(db, user, request, "config_backup.attachments_restore", **out)
    return out


@router.post("/restore/relink", summary="Gán lại VM theo file cấu hình (gán tay, miễn trừ agent, bảo trì)")
async def restore_relink(request: Request, file: UploadFile = File(...), passphrase: str = Form(...),
                         user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    out = await run_in_threadpool(relink.apply, db, await _read_upload(request, file), passphrase)
    _audit(db, user, request, "config_backup.relink", matched=out["matched"], kept=out["kept"], unmatched=out["unmatched"])
    return out
