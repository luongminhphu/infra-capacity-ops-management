"""Settings → Sao lưu & khôi phục: export of the configuration file and of the spend attachment packs (admin)."""
import json

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import downloads
from ..config_backup import attachments, crypto, export
from ..database import get_db
from ..models import AuditLog, User
from ..security import require_admin

router = APIRouter(prefix="/api/admin/config-backup", tags=["config_backup"])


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
