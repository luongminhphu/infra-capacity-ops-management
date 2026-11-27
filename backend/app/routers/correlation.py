"""Đối soát dữ liệu (đợt E): IP lookup / history, serial aliases, findings, device matrix, report.
Reads: any user of the full app (get_current_user). Aliases and rule settings: admin."""
import datetime as dt
from typing import Optional

from fastapi import APIRouter, Depends, Path, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..correlation import service
from ..database import get_db
from ..downloads import attachment
from ..models import User
from ..scope import OwnerScope, owner_scope_query
from ..security import get_current_user, require_admin

router = APIRouter(prefix="/api/correlation", tags=["correlation"])


@router.get("/ip")
def cidr(cidr: str = Query(min_length=3, max_length=64), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return service.cidr_lookup(db, cidr)


@router.get("/ip/{ip}")
def ip_lookup(ip: str = Path(min_length=2, max_length=64), at: Optional[dt.datetime] = Query(default=None),
              user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if at is not None and at.tzinfo is not None:
        at = at.astimezone(dt.timezone.utc).replace(tzinfo=None)
    return service.ip_lookup(db, ip, at)


class AliasIn(BaseModel):
    alias: str = Field(min_length=1, max_length=128)
    canonical: str = Field(min_length=1, max_length=128)
    reason: str = Field(min_length=3, max_length=255)


@router.get("/aliases")
def aliases(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"items": service.aliases(db)}


@router.post("/aliases")
def add_alias(body: AliasIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return service.add_alias(db, user, body.alias, body.canonical, body.reason)


@router.delete("/aliases/{alias}")
def remove_alias(alias: str = Path(min_length=1, max_length=128), user: User = Depends(require_admin),
                 db: Session = Depends(get_db)):
    service.remove_alias(db, user, alias)
    return {"ok": True}


def _spend_ok(db: Session, user: User) -> bool:
    from ..features import get_features
    from ..services.entities import _spend_ok as ok
    return ok(user, get_features(db))


RULE_RX = r"^[SIXP]\d{2}(,[SIXP]\d{2})*$"
LEVEL_RX = r"^(crit|bad|warn|info)(,(crit|bad|warn|info))*$"


@router.get("/findings")
def findings(rule: Optional[str] = Query(default=None, pattern=RULE_RX), level: Optional[str] = Query(default=None, pattern=LEVEL_RX),
             state: Optional[str] = Query(default="open", pattern="^(open|resolved|ignored)$"),
             q: Optional[str] = Query(default=None, max_length=128), offset: int = Query(default=0, ge=0),
             limit: int = Query(default=500, ge=1, le=500), osc: OwnerScope = Depends(owner_scope_query),
             user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return service.findings(db, _spend_ok(db, user), osc, offset, limit, rule=rule, level=level, state=state, q=q)


class DecisionIn(BaseModel):
    action: str = Field(pattern="^(ignore|resolve|reopen)$")
    reason: Optional[str] = Field(default=None, max_length=500)
    until: Optional[dt.date] = None


@router.post("/findings/{code}")
def decide(body: DecisionIn, code: str = Path(min_length=3, max_length=16), user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    """Owner admin (or Chi phí editor for the Opex rules) — checked in service.decide."""
    return service.decide(db, user, code, body.action, body.reason, body.until)


@router.get("/rules")
def rules_get(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ..correlation import engine
    return {"items": service.rules_out(engine.config(db))}


@router.put("/rules")
def rules_put(body: dict, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    from ..correlation import engine
    return {"items": service.rules_out(engine.save_config(db, body.get("rules") or {}))}


DEVICE_ARGS = dict(q=Query(default=None, max_length=128), missing=Query(default=None, pattern="^(virtualization|hardware|storage|asset|finance)$"),
                   rule=Query(default=None, pattern=RULE_RX), level=Query(default=None, pattern=LEVEL_RX))


def _devices(db: Session, user: User, osc: OwnerScope, q, missing, rule, level, offset: int = 0, limit: int = 500):
    out = service.devices(db, _spend_ok(db, user), osc, q, missing, rule, level, offset, limit)
    out["ownerScope"] = osc.describe(db) if osc.active else ""
    out["filters"] = {"q": q, "missing": missing, "rule": rule, "level": level}
    return out


@router.get("/devices")
def devices(q: Optional[str] = DEVICE_ARGS["q"], missing: Optional[str] = DEVICE_ARGS["missing"],
            rule: Optional[str] = DEVICE_ARGS["rule"], level: Optional[str] = DEVICE_ARGS["level"],
            offset: int = Query(default=0, ge=0), limit: int = Query(default=500, ge=1, le=500),
            osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _devices(db, user, osc, q, missing, rule, level, offset, limit)


def _report_data(db: Session, user: User, osc: OwnerScope, q, missing, rule, level):
    d = _devices(db, user, osc, q, missing, rule, level, 0, 100000)
    d["findings"] = service.findings(db, _spend_ok(db, user), osc, 0, 100000, rule=rule, level=level, state="open", q=q)
    d["ips"] = service.open_bindings(db) if not osc.active else []
    return d


@router.get("/report.pdf")
def report_pdf(q: Optional[str] = DEVICE_ARGS["q"], missing: Optional[str] = DEVICE_ARGS["missing"],
               rule: Optional[str] = DEVICE_ARGS["rule"], level: Optional[str] = DEVICE_ARGS["level"],
               osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ..report_xcheck import build_pdf
    return attachment(build_pdf(_report_data(db, user, osc, q, missing, rule, level), user.display_name or user.username),
                      "ICO_Doi_soat_du_lieu.pdf")


@router.get("/report.xlsx")
def report_xlsx(q: Optional[str] = DEVICE_ARGS["q"], missing: Optional[str] = DEVICE_ARGS["missing"],
                rule: Optional[str] = DEVICE_ARGS["rule"], level: Optional[str] = DEVICE_ARGS["level"],
                osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ..excel_xcheck import build_xlsx
    return attachment(build_xlsx(_report_data(db, user, osc, q, missing, rule, level)), "ICO_Doi_soat_du_lieu.xlsx")
