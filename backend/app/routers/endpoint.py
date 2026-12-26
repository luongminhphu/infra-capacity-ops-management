"""Bảo mật & tuân thủ → Bảo vệ endpoint (Sophos Central, đợt E7): coverage, agent health, alerts; PDF / Excel.
Read-only over the database; any user of the full app; the owner filter keeps the VMs of the selected systems."""
import json

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..access import require_operate
from ..cmdb.models import Ci
from ..cmdb.query import parse_attrs
from ..database import get_db
from ..downloads import attachment
from ..endpoint import service
from ..endpoint.models import EpEndpoint, EpVmPin
from ..models import AuditLog, User
from ..scope import OwnerScope, owner_scope_query
from ..security import get_current_user
from ..shared.fastjson import FastJSON

router = APIRouter(prefix="/api/endpoint", tags=["endpoint"])


def _data(db: Session, osc: OwnerScope):
    out = service.report(db, osc)
    out["ownerScope"] = osc.describe(db) if osc.active else ""
    return out


@router.get("", summary="Báo cáo bảo vệ endpoint từ Sophos Central")
def endpoint_report(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return FastJSON(_data(db, osc))


@router.get("/report.pdf", summary="Tải PDF báo cáo bảo vệ endpoint")
def report_pdf(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..report_endpoint import build_pdf
    return attachment(build_pdf(_data(db, osc), user.display_name or user.username), "ICO_Bao_ve_endpoint.pdf")


@router.get("/report.xlsx", summary="Tải Excel báo cáo bảo vệ endpoint")
def report_xlsx(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..excel_endpoint import build_xlsx
    return attachment(build_xlsx(_data(db, osc)), "ICO_Bao_ve_endpoint.xlsx")


class PinBody(BaseModel):
    sourceKey: str = Field(min_length=1, max_length=64)
    endpointId: str = Field(min_length=1, max_length=64)
    vcenterKey: str = Field(default="", max_length=64)
    vm: str = Field(min_length=1, max_length=255)
    reason: str = Field(default="", max_length=255)


def _pin_changed(db: Session, user: User, action: str, detail: dict) -> dict:
    from .. import inbox
    db.add(AuditLog(username=user.username, action=action, detail=json.dumps(detail, ensure_ascii=False)))
    db.commit()
    inbox.invalidate()
    return {"ok": True, "pendingRebuild": True}        # the match table is rebuilt with the next CI build


@router.post("/pins", summary="Ghép tay endpoint với VM")
def pin_add(body: PinBody, user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    """Ghép tay endpoint → VM (wins over the automatic match)."""
    if not db.query(EpEndpoint.id).filter_by(source_key=body.sourceKey, endpoint_id=body.endpointId).first():
        raise HTTPException(404, "Không tìm thấy endpoint này.")
    if not any((parse_attrs(a).get("vcenterKey") or "") == body.vcenterKey for (a,) in
               db.query(Ci.attrs).filter(Ci.type == "vm", Ci.status == "active", Ci.name == body.vm)):
        raise HTTPException(422, "Không tìm thấy VM này trong sổ CI.")
    pin = db.query(EpVmPin).filter_by(source_key=body.sourceKey, endpoint_id=body.endpointId).first() or EpVmPin(
        source_key=body.sourceKey, endpoint_id=body.endpointId)
    pin.vcenter_key, pin.vm_name, pin.reason, pin.created_by = body.vcenterKey, body.vm, body.reason.strip() or None, user.username
    db.add(pin)
    return _pin_changed(db, user, "endpoint.pin.add", body.model_dump())


@router.delete("/pins/{source_key}/{endpoint_id}", summary="Bỏ ghép tay endpoint với VM")
def pin_remove(source_key: str, endpoint_id: str, user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    n = db.query(EpVmPin).filter_by(source_key=source_key, endpoint_id=endpoint_id).delete()
    if not n:
        raise HTTPException(404, "Không có ghép tay cho endpoint này.")
    return _pin_changed(db, user, "endpoint.pin.remove", {"sourceKey": source_key, "endpointId": endpoint_id})


@router.get("/vm-candidates", summary="Tìm VM theo tên hoặc IP để ghép endpoint")
def vm_candidates(q: str = Query(min_length=2, max_length=80), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """VMs by name or IP for the manual-match dialog (at most 20, IP next to the name)."""
    from .. import vm_ip
    needle = q.strip().lower()
    by_ip = {n for (vc, n), ip in vm_ip.index(db).items() if vc and needle in ip}
    lname = func.lower(Ci.name)
    rows = (db.query(Ci.name, Ci.attrs).filter(Ci.type == "vm", Ci.status == "active", lname.contains(needle, autoescape=True) | lname.in_(by_ip))
            .order_by(Ci.name).limit(20))
    return vm_ip.attach(db, [{"vm": n, "vcenterKey": parse_attrs(a).get("vcenterKey") or ""} for n, a in rows], vm_key="vm")
