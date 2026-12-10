"""Settings → Sao lưu & khôi phục: export of the configuration file and of the spend attachment packs (admin)."""
import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import downloads
from ..config_backup import attachments, crypto, export, relink, restore
from ..database import get_db
from ..models import AuditLog, User
from ..security import require_admin

router = APIRouter(prefix="/api/admin/config-backup", tags=["config_backup"])


MAX_UPLOAD = 30 * 1024 * 1024     # the configuration file holds no blobs; the global body limit is 32 MB


class ExportBody(BaseModel):
    passphrase: str


def _audit(db: Session, user: User, request: Request, action: str, **detail) -> None:
    db.add(AuditLog(username=user.username, action=action, client_ip=request.client.host if request.client else None,
                    detail=json.dumps(detail, ensure_ascii=False)))
    db.commit()


@router.post("/export", summary="Tải file cấu hình (mã hoá bí mật bằng mật khẩu file)")
def export_config(body: ExportBody, request: Request, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    if len(body.passphrase) < crypto.MIN_PASSPHRASE:
        raise HTTPException(400, f"Mật khẩu file cần ít nhất {crypto.MIN_PASSPHRASE} ký tự.")
    data = export.build(db, body.passphrase)
    _audit(db, user, request, "config_backup.export", bytes=len(data))
    return downloads.attachment(data, f"ico-config-{downloads.stamp()}.zip")


@router.get("/attachments", summary="Kế hoạch các gói file đính kèm Chi phí")
def attachment_plan(user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return {"parts": attachments.plan(db)}


@router.get("/attachments/{part}", summary="Tải một gói file đính kèm (khoảng id theo kế hoạch)")
def attachment_part(part: int, first: int, last: int, request: Request, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    try:
        data = attachments.part(db, part, first, last)
    except LookupError:
        raise HTTPException(404, "Không có gói này.")
    _audit(db, user, request, "config_backup.attachments", part=part, first=first, last=last, bytes=len(data))
    return downloads.attachment(data, f"ico-attachments-{part:03d}-{downloads.stamp()}.zip")


def _read_upload(file: UploadFile) -> bytes:
    data = file.file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "File cấu hình quá lớn (tối đa 30 MB).")
    return data


@router.post("/restore/preview", summary="Xem trước file cấu hình trước khi khôi phục")
def restore_preview(file: UploadFile = File(...), passphrase: str = Form(...), user: User = Depends(require_admin),
                    db: Session = Depends(get_db)):
    try:
        return restore.preview(db, _read_upload(file), passphrase, user)
    except restore.RestoreError as exc:
        raise HTTPException(exc.status, str(exc)) from None


@router.post("/restore", summary="Khôi phục cấu hình từ file (ghi đè các nhóm có trong file)")
def restore_apply(request: Request, file: UploadFile = File(...), passphrase: str = Form(...), overwrite: bool = Form(False),
                  user: User = Depends(require_admin), db: Session = Depends(get_db)):
    try:
        out = restore.apply(db, _read_upload(file), passphrase, user, overwrite)
    except restore.RestoreError as exc:
        raise HTTPException(exc.status, str(exc)) from None
    _audit(db, user, request, "config_backup.restore", overwrite=overwrite, groups=out["groups"], droppedChannels=out["droppedChannels"])
    return out


@router.post("/restore/attachments", summary="Nạp một gói file đính kèm Chi phí vào kho file")
def restore_attachments(request: Request, file: UploadFile = File(...), user: User = Depends(require_admin), db: Session = Depends(get_db)):
    try:
        out = attachments.restore_part(db, _read_upload(file))
    except restore.RestoreError as exc:
        raise HTTPException(exc.status, str(exc)) from None
    _audit(db, user, request, "config_backup.attachments_restore", **out)
    return out


@router.post("/restore/relink", summary="Gán lại VM theo file cấu hình (gán tay, miễn trừ agent, bảo trì)")
def restore_relink(request: Request, file: UploadFile = File(...), passphrase: str = Form(...), user: User = Depends(require_admin),
                   db: Session = Depends(get_db)):
    try:
        out = relink.apply(db, _read_upload(file), passphrase)
    except restore.RestoreError as exc:
        raise HTTPException(exc.status, str(exc)) from None
    _audit(db, user, request, "config_backup.relink", matched=out["matched"], kept=out["kept"], unmatched=out["unmatched"])
    return out
