"""Giải pháp & báo giá → Báo giá hãng (docs/design/solution-quotes.md S1): upload a vendor quote (.xlsx: Dell configurator,
Cisco CCW, HPE…), keep it in a standard form, review category / quantities / cost class, confirm, export the standard
Excel (excel_bom) or a one-page PDF summary. Same switch as Chuẩn hoá BOM; rights follow the spend roles (net prices)."""
import json
from typing import Any, Dict, List

from fastapi import APIRouter, Body, Depends, File, HTTPException, Request, UploadFile
from pydantic import TypeAdapter, ValidationError
from sqlalchemy.orm import Session

from .. import excel_bom, excel_solution, report_solution
from ..database import get_db
from ..downloads import attachment, stamp
from ..features import require_feature
from ..models import User
from ..solution import cases, service
from ..solution.models import SolutionCase, VendorQuote
from ..spend.roles import require_spend
from .bom import parse_upload
from .sizing import MAX_VMS, ParamsIn, VmIn, read_vm_upload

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


# ---------------------------------------------------------------- Hồ sơ giải pháp (S2): demand + options A / B / C
_VMS = TypeAdapter(List[VmIn])


def _case(db: Session, cid: int) -> SolutionCase:
    c = db.get(SolutionCase, cid)
    if c is None:
        raise HTTPException(404, "Không có hồ sơ này.")
    return c


def _validated(data: Dict[str, Any]) -> Dict[str, Any]:
    """VM list and params checked with the Sizing page's own models (same limits, same defaults)."""
    out = dict(data)
    try:
        if "vms" in data:
            vms = _VMS.validate_python(data["vms"] or [])
            if len(vms) > MAX_VMS:
                raise HTTPException(413, f"Tối đa {MAX_VMS} dòng VM.")
            out["vms"] = [v.model_dump() for v in vms]
        if "params" in data:
            out["params"] = ParamsIn(**(data["params"] or {})).model_dump()
    except ValidationError as exc:
        e = exc.errors()[0]
        raise HTTPException(400, f"Dữ liệu không hợp lệ ({'.'.join(str(x) for x in e['loc'])}): {e['msg']}") from None
    return out


@router.get("/cases")
def list_cases(db: Session = Depends(get_db), user: User = Depends(require_spend("viewer"))):
    return {"items": cases.listing(db)}


@router.post("/cases")
def create_case(data: Dict[str, Any] = Body(...), db: Session = Depends(get_db), user: User = Depends(require_spend("editor"))):
    name = str(data.get("name") or "").strip()[:200]
    if not name:
        raise HTTPException(400, "Cần tên hồ sơ.")
    given = _validated({k: data[k] for k in ("vms", "params") if k in data})  # optional: seeded from a Sizing scenario
    c = SolutionCase(name=name, customer=str(data.get("customer") or "").strip()[:200] or None,
                     vms=json.dumps(given.get("vms", []), ensure_ascii=False),
                     params=json.dumps(given.get("params") or ParamsIn().model_dump(), ensure_ascii=False), created_by=user.username, updated_by=user.username)
    db.add(c)
    db.commit()
    return cases.out(db, c)


@router.post("/cases/vms/import")
async def import_vms(file: UploadFile = File(...), user: User = Depends(require_spend("editor"))):
    return await read_vm_upload(file)


@router.get("/cases/{cid}")
def get_case(cid: int, db: Session = Depends(get_db), user: User = Depends(require_spend("viewer"))):
    return cases.out(db, _case(db, cid))


@router.put("/cases/{cid}")
def update_case(cid: int, data: Dict[str, Any] = Body(...), db: Session = Depends(get_db), user: User = Depends(require_spend("editor"))):
    c = _case(db, cid)
    try:
        cases.save(db, c, _validated(data), user.username)
    except cases.CaseError as exc:
        db.rollback()
        raise HTTPException(409 if isinstance(exc, cases.CaseConflict) else 400, str(exc)) from None
    db.commit()
    return cases.out(db, c)


@router.delete("/cases/{cid}")
def delete_case(cid: int, db: Session = Depends(get_db), user: User = Depends(require_spend("editor"))):
    db.delete(_case(db, cid))
    db.commit()
    return {"ok": True}


@router.get("/cases/{cid}/report.pdf")
def case_pdf(cid: int, db: Session = Depends(get_db), user: User = Depends(require_spend("viewer"))):
    c = _case(db, cid)
    return attachment(report_solution.build_case_pdf(cases.out(db, c), user.username), f"phuong-an-tco-{c.id}-{stamp()}.pdf")


@router.get("/cases/{cid}/report.xlsx")
def case_xlsx(cid: int, db: Session = Depends(get_db), user: User = Depends(require_spend("viewer"))):
    c = _case(db, cid)
    return attachment(excel_solution.build(cases.out(db, c)), f"phuong-an-tco-{c.id}-{stamp()}.xlsx")
