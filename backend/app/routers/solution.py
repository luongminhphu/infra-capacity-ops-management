"""Giải pháp & báo giá → Báo giá hãng (docs/design/solution-quotes.md S1): upload a vendor quote (.xlsx: Dell configurator,
Cisco CCW, HPE…), keep it in a standard form, review category / quantities / cost class, confirm, export the standard
Excel (excel_bom) or a one-page PDF summary. Same switch as Chuẩn hoá BOM; rights follow the spend roles (net prices)."""
from typing import Any, Dict

from fastapi import APIRouter, Body, Depends, File, HTTPException, Request, UploadFile
from sqlalchemy.orm import Session

from .. import excel_bom, report_solution
from ..database import get_db
from ..downloads import attachment, stamp
from ..features import require_feature
from ..models import User
from ..solution import service
from ..solution.models import VendorQuote
from ..spend.roles import require_spend
from .bom import parse_upload

router = APIRouter(prefix="/api/solution", tags=["solution"], dependencies=[Depends(require_feature("bom"))])


def _get(db: Session, qid: int) -> VendorQuote:
    q = db.get(VendorQuote, qid)
    if q is None:
        raise HTTPException(404, "Không có báo giá này.")
    return q


@router.get("/quotes")
def list_quotes(db: Session = Depends(get_db), user: User = Depends(require_spend("viewer"))):
    return {"items": service.listing(db)}


@router.post("/quotes")
async def upload(request: Request, file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(require_spend("editor"))):
    parsed = await parse_upload(request, file)
    q = service.create(db, parsed, file_name=parsed["fileName"], user=user.username)
    db.commit()
    return service.out(db, q)


@router.get("/quotes/{qid}")
def get_quote(qid: int, db: Session = Depends(get_db), user: User = Depends(require_spend("viewer"))):
    return service.out(db, _get(db, qid))


@router.put("/quotes/{qid}")
def update_quote(qid: int, data: Dict[str, Any] = Body(...), db: Session = Depends(get_db), user: User = Depends(require_spend("editor"))):
    q = _get(db, qid)
    try:
        service.update(db, q, data, user.username)
    except service.QuoteError as exc:
        db.rollback()
        raise HTTPException(409 if isinstance(exc, service.QuoteConflict) else 400, str(exc)) from None
    db.commit()
    return service.out(db, q)


@router.post("/quotes/{qid}/confirm")
def confirm_quote(qid: int, data: Dict[str, Any] = Body(...), db: Session = Depends(get_db), user: User = Depends(require_spend("editor"))):
    q = _get(db, qid)
    try:
        service.confirm(q, data.get("rowVersion"), user.username)
    except service.QuoteConflict as exc:
        raise HTTPException(409, str(exc)) from None
    db.commit()
    return service.out(db, q)


@router.delete("/quotes/{qid}")
def delete_quote(qid: int, db: Session = Depends(get_db), user: User = Depends(require_spend("editor"))):
    db.delete(_get(db, qid))
    db.commit()
    return {"ok": True}


def _slug(q: VendorQuote) -> str:
    return "-".join(x for x in (q.vendor, q.quote_no) if x) or f"bao-gia-{q.id}"


@router.get("/quotes/{qid}/export.xlsx")
def export_xlsx(qid: int, db: Session = Depends(get_db), user: User = Depends(require_spend("viewer"))):
    q = _get(db, qid)
    content = excel_bom.build_bom_xlsx(service.excel_input(service.out(db, q), user.username))
    return attachment(content, f"bao-gia-hang-{_slug(q)}-{stamp()}.xlsx")


@router.get("/quotes/{qid}/report.pdf")
def export_pdf(qid: int, db: Session = Depends(get_db), user: User = Depends(require_spend("viewer"))):
    q = _get(db, qid)
    return attachment(report_solution.build_pdf(service.out(db, q), user.username), f"bao-gia-hang-{_slug(q)}-{stamp()}.pdf")
