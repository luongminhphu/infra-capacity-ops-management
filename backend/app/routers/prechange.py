"""Kiểm tra trước thay đổi (prechange/service.py): every user of the full app; no /api/owner route (the Owner portal does not see it)."""
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..downloads import attachment
from ..models import User
from ..owners import mail_drafts
from ..owners.service import audit
from ..prechange import mail, service
from ..security import get_current_user
from .owners import require_owner_admin
from ..timeutil import iso_tree

router = APIRouter(prefix="/api/prechange", tags=["prechange"])


@router.get("", summary="Kiểm tra trước khi bảo trì host, cluster hoặc datastore")
def check(t: str = Query(max_length=300), start: Optional[str] = Query(default=None, alias="from", max_length=40),
          end: Optional[str] = Query(default=None, alias="to", max_length=40), user: User = Depends(get_current_user),
          db: Session = Depends(get_db)) -> Dict[str, Any]:
    return iso_tree(service.report(db, t, start, end))


def _recipients(db: Session, t: str, start: Optional[str], end: Optional[str]):
    rep = service.report(db, t, start, end)
    return rep, mail.recipients(rep)


@router.get("/recipients", summary="Ai sẽ nhận thông báo bảo trì (owner, Cc, VM)")
def recipients(t: str = Query(max_length=300), start: Optional[str] = Query(default=None, alias="from", max_length=40),
               end: Optional[str] = Query(default=None, alias="to", max_length=40), user: User = Depends(get_current_user),
               db: Session = Depends(get_db)) -> Dict[str, Any]:
    _rep, owners = _recipients(db, t, start, end)
    return {"owners": [{**o, "vms": [{"vm": v["vm"], "ip": v["ip"]} for v in o["vms"]]} for o in owners]}


@router.get("/mail-drafts", summary="Tải nháp email thông báo bảo trì cho owner (.eml hoặc .zip)")
def mail_drafts_download(t: str = Query(max_length=300), start: Optional[str] = Query(default=None, alias="from", max_length=40),
                         end: Optional[str] = Query(default=None, alias="to", max_length=40), owner: str = Query("", max_length=255),
                         user: User = Depends(require_owner_admin), db: Session = Depends(get_db)):
    rep, owners = _recipients(db, t, start, end)
    if not owners:
        raise HTTPException(422, "Không có owner nào để gửi.")
    sender, smtp = user.display_name or user.email or user.username, mail_drafts.smtp_from(db, "ICO – Thông báo bảo trì")
    slug = mail_drafts._slug(rep["target"]["name"])
    if owner.strip():
        o = next((x for x in owners if x["email"] == owner.strip().lower()), None)
        if o is None:
            raise HTTPException(404, "Owner này không có trong danh sách nhận thông báo.")
        name, data = mail.eml(rep, o, sender, smtp)
        audit(db, user, "prechange.mail_drafts.download", target=t, owner=o["email"])
        db.commit()
        return attachment(data, name)
    files = [mail.eml(rep, o, sender, smtp) for o in owners]
    audit(db, user, "prechange.mail_drafts.download", target=t, owners=len(files))
    db.commit()
    return attachment(mail_drafts.zip_all(files), f"bao-tri-{slug}.zip")
