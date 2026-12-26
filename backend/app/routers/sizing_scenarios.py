"""Saved Sizing scenarios (Quy hoạch → Sizing → Kịch bản đã lưu): private to the author unless shared (read-only for others).
`data` is rebuilt from the Sizing page's own pydantic models, so unknown keys (row ids, logo overrides) never reach the store (C-127)."""
import json
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, update
from sqlalchemy.orm import Session, defer
from sqlalchemy.orm.attributes import set_committed_value

from ..access import require_operate
from ..database import get_db
from ..features import require_feature
from ..login_guard import client_ip
from ..models import SizingScenario, User, utcnow
from ..owners.service import audit
from ..security import get_current_user, is_admin
from ..timeutil import to_iso_utc
from .sizing import MAX_PROFILES, MAX_VMS, ParamsIn, ProfileIn, ReportOptionsIn, VmIn

router = APIRouter(prefix="/api/sizing/scenarios", tags=["sizing"], dependencies=[Depends(require_feature("sizing"))])

MAX_BYTES = 1024 * 1024
MAX_PER_OWNER = 200          # one person cannot fill the table (each scenario ≤ 1 MB)


class DocIn(BaseModel):
    customerName: str = Field(default="", max_length=120)
    customerContact: str = Field(default="", max_length=120)
    preparedOrg: str = Field(default="", max_length=120)
    preparedBy: str = Field(default="", max_length=80)
    approvedBy: str = Field(default="", max_length=80)
    documentCode: str = Field(default="", max_length=60)
    version: str = Field(default="", max_length=20)
    versionNote: str = Field(default="", max_length=200)
    inputSource: str = Field(default="", max_length=200)
    inputDate: str = Field(default="", max_length=40)
    outOfScope: str = Field(default="", max_length=4000)


class ScenarioReportIn(ReportOptionsIn):
    pick: str = Field(default="", max_length=40, pattern=r"^(\d+x\d+x[\d.]+)?$")
    hosts: int = Field(default=0, ge=0, le=500)


class ScenarioDataIn(BaseModel):
    vms: List[VmIn] = Field(max_length=MAX_VMS)
    params: ParamsIn
    profiles: List[ProfileIn] = Field(max_length=MAX_PROFILES)
    doc: DocIn = DocIn()
    report: ScenarioReportIn = ScenarioReportIn()


class ScenarioCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    shared: bool = False
    data: ScenarioDataIn


class ScenarioUpdate(BaseModel):
    rowVersion: int
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    shared: Optional[bool] = None
    data: Optional[ScenarioDataIn] = None


def _me(user: User) -> str:
    return user.username.lower()[:255]


def _dump(data: ScenarioDataIn) -> str:
    text = json.dumps(data.model_dump(), ensure_ascii=False)
    size = len(text.encode("utf-8"))
    if size > MAX_BYTES:
        raise HTTPException(413, f"Kịch bản quá lớn để lưu ({size / MAX_BYTES:.1f} MB), tối đa 1 MB — bớt dòng VM hoặc tách kịch bản.")
    return text


def _out(r: SizingScenario, user: User, with_data: bool = False) -> Dict[str, Any]:
    out = {"id": r.id, "name": r.name, "owner": r.owner, "shared": bool(r.shared), "vmCount": r.vm_count, "mine": r.owner == _me(user),
           "rowVersion": r.row_version, "updatedBy": r.updated_by, "updatedAt": to_iso_utc(r.updated_at)}
    if with_data:
        out["data"] = json.loads(r.data)
    return out


def _visible(db: Session, sid: int, user: User) -> SizingScenario:
    """Someone else's private scenario answers 404, exactly like a missing id."""
    r = db.get(SizingScenario, sid)
    if r is None or not (r.shared or r.owner == _me(user) or is_admin(user)):
        raise HTTPException(404, "Không có kịch bản này.")
    return r


def _editable(db: Session, sid: int, user: User) -> SizingScenario:
    r = _visible(db, sid, user)
    if r.owner != _me(user) and not is_admin(user):
        raise HTTPException(403, "Kịch bản của người khác — chỉ xem được; dùng “Lưu thành bản mới” để có bản của bạn.")
    return r


@router.get("", summary="Danh sách kịch bản sizing đã lưu")
def list_scenarios(db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    q = db.query(SizingScenario).options(defer(SizingScenario.data))
    if not is_admin(user):
        q = q.filter(or_(func.lower(SizingScenario.owner) == _me(user), SizingScenario.shared.is_(True)))
    return {"items": [_out(r, user) for r in q.order_by(SizingScenario.updated_at.desc(), SizingScenario.id.desc()).limit(500)]}


@router.get("/{sid}", summary="Chi tiết một kịch bản sizing")
def get_scenario(sid: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    return _out(_visible(db, sid, user), user, True)


@router.post("", summary="Lưu kịch bản sizing mới")
def create_scenario(body: ScenarioCreate, request: Request, db: Session = Depends(get_db, scope="function"), user: User = Depends(require_operate)):
    if db.query(func.count(SizingScenario.id)).filter(SizingScenario.owner == _me(user)).scalar() >= MAX_PER_OWNER:
        raise HTTPException(409, f"Đã có {MAX_PER_OWNER} kịch bản — xoá bớt bản cũ trước khi lưu bản mới.")
    r = SizingScenario(name=body.name.strip(), owner=_me(user), shared=body.shared, data=_dump(body.data),
                       vm_count=len(body.data.vms), updated_by=user.username)
    if not r.name:
        raise HTTPException(422, "Cần tên kịch bản.")
    db.add(r)
    db.flush()
    audit(db, user, "sizing_scenario.create", client_ip(request), id=r.id, name=r.name, shared=r.shared)
    db.commit()
    return _out(r, user, True)


@router.put("/{sid}", summary="Cập nhật kịch bản sizing")
def update_scenario(sid: int, body: ScenarioUpdate, request: Request, db: Session = Depends(get_db, scope="function"), user: User = Depends(require_operate)):
    r = _editable(db, sid, user)
    # optimistic lock in the database (UPDATE … WHERE row_version = expected): two writers of the same version → one gets 409
    res = db.execute(update(SizingScenario).where(SizingScenario.id == r.id, SizingScenario.row_version == body.rowVersion)
                     .values(row_version=body.rowVersion + 1).execution_options(synchronize_session=False))
    if res.rowcount != 1:
        raise HTTPException(409, "Kịch bản vừa được sửa ở nơi khác — mở lại rồi lưu tiếp.")
    set_committed_value(r, "row_version", body.rowVersion + 1)
    was_shared = bool(r.shared)
    if body.name is not None:
        if not body.name.strip():
            raise HTTPException(422, "Cần tên kịch bản.")
        r.name = body.name.strip()
    if body.shared is not None:
        r.shared = body.shared
    if body.data is not None:
        r.data, r.vm_count = _dump(body.data), len(body.data.vms)
    r.updated_by, r.updated_at = user.username, utcnow()
    audit(db, user, "sizing_scenario.update", client_ip(request), id=r.id, name=r.name, shared=r.shared, sharedChanged=was_shared != bool(r.shared))
    db.commit()
    return _out(r, user, True)


@router.delete("/{sid}", summary="Xoá một kịch bản sizing")
def delete_scenario(sid: int, request: Request, db: Session = Depends(get_db, scope="function"), user: User = Depends(require_operate)):
    r = _editable(db, sid, user)
    audit(db, user, "sizing_scenario.delete", client_ip(request), id=r.id, name=r.name, shared=bool(r.shared))
    db.delete(r)
    db.commit()
    return {"ok": True}
