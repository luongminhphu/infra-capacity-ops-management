"""Kiểm tra trước thay đổi (prechange/service.py): every user of the full app; no /api/owner route (the Owner portal does not see it)."""
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from ..database import get_db
from ..downloads import attachment, stamp
from ..models import User
from ..owners import mail_drafts
from ..owners.service import audit
from ..prechange import mail, service
from ..security import get_current_user, client_ip
from .owners import require_owner_admin
from ..timeutil import iso_tree

router = APIRouter(prefix="/api/prechange", tags=["prechange"])


def _report(t: str = Query(max_length=300), start: Optional[str] = Query(default=None, alias="from", max_length=40),
            end: Optional[str] = Query(default=None, alias="to", max_length=40), db: Session = Depends(get_db, scope="function")) -> Dict[str, Any]:
    """Shared by the page, the mail drafts and the PDF / Excel downloads: same query, same numbers."""
    return service.report(db, t, start, end)


@router.get("", summary="Kiểm tra trước khi bảo trì host, cluster hoặc datastore")
def check(user: User = Depends(get_current_user), rep: Dict[str, Any] = Depends(_report)) -> Dict[str, Any]:
    return iso_tree(rep)


@router.get("/mail-drafts", summary="Tải nháp email thông báo bảo trì cho owner (.eml hoặc .zip)")
def mail_drafts_download(request: Request, owner: str = Query("", max_length=255), user: User = Depends(require_owner_admin),
                         rep: Dict[str, Any] = Depends(_report), db: Session = Depends(get_db, scope="function")):
    owners = rep["recipients"]
    if not owners:
        raise HTTPException(422, "Không có owner nào để gửi.")
    sender, smtp = user.display_name or user.email or user.username, mail_drafts.smtp_from(db, "ICO – Thông báo bảo trì")
    t, one = rep["target"]["id"], owner.strip().lower()
    if one:
        o = next((x for x in owners if x["email"] == one), None)
        if o is None:
            raise HTTPException(404, "Owner này không có trong danh sách nhận thông báo.")
        files, extra = [mail.eml(rep, o, sender, smtp)], {"owner": o["email"]}
    else:
        files, extra = [mail.eml(rep, o, sender, smtp) for o in owners], {"owners": len(owners)}
    audit(db, user, "prechange.mail_drafts.download", client_ip=client_ip(request), target=t, **extra)
    db.commit()
    if one:
        return attachment(files[0][1], files[0][0])
    return attachment(mail_drafts.zip_all(files), f"bao-tri-{mail_drafts.slug(rep['target']['name'])}.zip")


@router.get("/report.pdf", summary="Tải PDF biên bản kiểm tra trước thay đổi")
def report_pdf(user: User = Depends(get_current_user), rep: Dict[str, Any] = Depends(_report)):
    from ..report_prechange import build_pdf
    return attachment(build_pdf(iso_tree(rep), user.display_name or user.username), f"ICO_Kiem_tra_truoc_thay_doi_{stamp()}.pdf")


@router.get("/report.xlsx", summary="Tải Excel biên bản kiểm tra trước thay đổi")
def report_xlsx(user: User = Depends(get_current_user), rep: Dict[str, Any] = Depends(_report)):
    from ..excel_prechange import build_xlsx
    return attachment(build_xlsx(iso_tree(rep)), f"ICO_Kiem_tra_truoc_thay_doi_{stamp()}.xlsx")
