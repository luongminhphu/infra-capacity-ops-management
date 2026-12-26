"""Đối soát dữ liệu (đợt E): IP lookup / history, serial aliases, findings, device matrix, report.
Reads: any user of the full app (get_current_user). Aliases and rule settings: admin."""
import datetime as dt
from typing import Optional

from fastapi import APIRouter, Depends, Path, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..access import require_operate
from ..correlation import service
from ..database import get_db
from ..downloads import attachment
from ..models import User
from ..scope import OwnerScope, owner_scope_query
from ..security import get_current_user, require_admin
from ..shared.fastjson import FastJSON

router = APIRouter(prefix="/api/correlation", tags=["correlation"])


@router.get("/ip", summary="Tra các IP trong một dải CIDR và đối tượng đang giữ")
def cidr(cidr: str = Query(min_length=3, max_length=64), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return service.cidr_lookup(db, user, cidr)


@router.get("/ip/{ip}", summary="Tra một IP: đối tượng đang giữ và lịch sử gán")
def ip_lookup(ip: str = Path(min_length=2, max_length=64), at: Optional[dt.datetime] = Query(default=None),
              user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    if at is not None and at.tzinfo is not None:
        at = at.astimezone(dt.timezone.utc).replace(tzinfo=None)
    return service.ip_lookup(db, user, ip, at, _spend_ok(db, user))


@router.get("/vlan/{vlan}", summary="Tra một VLAN: port group, card mạng VM / host và dải IPAM")
def vlan_lookup(vlan: int = Path(ge=1, le=4094), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return service.vlan_lookup(db, user, vlan)


class AliasIn(BaseModel):
    alias: str = Field(min_length=1, max_length=128)
    canonical: str = Field(min_length=1, max_length=128)
    reason: str = Field(min_length=3, max_length=255)


@router.get("/aliases", summary="Danh sách bí danh serial")
def aliases(user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return {"items": service.aliases(db)}


@router.post("/aliases", summary="Thêm bí danh serial")
def add_alias(body: AliasIn, user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    return service.add_alias(db, user, body.alias, body.canonical, body.reason)


@router.delete("/aliases/{alias}", summary="Xoá bí danh serial")
def remove_alias(alias: str = Path(min_length=1, max_length=128), user: User = Depends(require_operate),
                 db: Session = Depends(get_db, scope="function")):
    service.remove_alias(db, user, alias)
    return {"ok": True}


def _spend_ok(db: Session, user: User) -> bool:
    from ..features import get_features
    from ..services.entities import _spend_ok as ok
    return ok(user, get_features(db))


RULE_RX = r"^[SIXP]\d{2}(,[SIXP]\d{2})*$"
LEVEL_RX = r"^(crit|bad|warn|info)(,(crit|bad|warn|info))*$"


@router.get("/findings", summary="Danh sách chênh lệch đối soát dữ liệu")
def findings(rule: Optional[str] = Query(default=None, pattern=RULE_RX), level: Optional[str] = Query(default=None, pattern=LEVEL_RX),
             state: Optional[str] = Query(default="open", pattern="^(open|resolved|ignored)$"),
             q: Optional[str] = Query(default=None, max_length=128), offset: int = Query(default=0, ge=0),
             limit: int = Query(default=500, ge=1, le=500), osc: OwnerScope = Depends(owner_scope_query),
             user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return FastJSON(service.findings(db, _spend_ok(db, user), osc, offset, limit, rule=rule, level=level, state=state, q=q))


class DecisionIn(BaseModel):
    action: str = Field(pattern="^(ignore|resolve|reopen)$")
    reason: Optional[str] = Field(default=None, max_length=500)
    until: Optional[dt.date] = None


@router.post("/findings/{code}", summary="Quyết định xử lý một chênh lệch đối soát")
def decide(body: DecisionIn, code: str = Path(min_length=3, max_length=16), user: User = Depends(get_current_user),
           db: Session = Depends(get_db, scope="function")):
    """Owner admin (or Chi phí editor for the Opex rules) — checked in service.decide."""
    return service.decide(db, user, code, body.action, body.reason, body.until)


@router.get("/rules", summary="Danh sách quy tắc đối soát và cài đặt")
def rules_get(user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..correlation import engine
    return {"items": service.rules_out(engine.config(db))}


@router.put("/rules", summary="Lưu cài đặt quy tắc đối soát")
def rules_put(body: dict, user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    from ..correlation import engine
    return {"items": service.rules_out(engine.save_config(db, body.get("rules") or {}))}


def device_filter(q: Optional[str] = Query(default=None, max_length=128),
                  missing: Optional[str] = Query(default=None, pattern="^(virtualization|hardware|storage|asset|finance)$"),
                  rule: Optional[str] = Query(default=None, pattern=RULE_RX),
                  level: Optional[str] = Query(default=None, pattern=LEVEL_RX)) -> dict:
    """Filters of the device matrix, its PDF and Excel (one place for the four query parameters)."""
    return {"q": q, "missing": missing, "rule": rule, "level": level}


def _devices(db: Session, user: User, osc: OwnerScope, f: dict, offset: int = 0, limit: int = 500):
    out = service.devices(db, _spend_ok(db, user), osc, f["q"], f["missing"], f["rule"], f["level"], offset, limit)
    out["ownerScope"] = osc.describe(db) if osc.active else ""
    out["filters"] = f
    return out


@router.get("/devices", summary="Ma trận thiết bị theo nguồn dữ liệu")
def devices(f: dict = Depends(device_filter), offset: int = Query(default=0, ge=0), limit: int = Query(default=500, ge=1, le=500),
            osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return _devices(db, user, osc, f, offset, limit)


def _report_data(db: Session, user: User, osc: OwnerScope, f: dict):
    d = _devices(db, user, osc, f, 0, 100000)
    d["findings"] = service.findings(db, _spend_ok(db, user), osc, 0, 100000, rule=f["rule"], level=f["level"], state="open", q=f["q"])
    d["ips"] = service.open_bindings(db) if not osc.active else []
    return d


@router.get("/report.pdf", summary="Tải PDF báo cáo đối soát dữ liệu")
def report_pdf(f: dict = Depends(device_filter), osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user),
               db: Session = Depends(get_db, scope="function")):
    from ..report_xcheck import build_pdf
    return attachment(build_pdf(_report_data(db, user, osc, f), user.display_name or user.username), "ICO_Doi_soat_du_lieu.pdf")


@router.get("/report.xlsx", summary="Tải Excel báo cáo đối soát dữ liệu")
def report_xlsx(f: dict = Depends(device_filter), osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user),
                db: Session = Depends(get_db, scope="function")):
    from ..excel_xcheck import build_xlsx
    return attachment(build_xlsx(_report_data(db, user, osc, f)), "ICO_Doi_soat_du_lieu.xlsx")
