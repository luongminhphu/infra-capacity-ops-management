"""Đối soát dữ liệu (đợt E): IP lookup / history, serial aliases, findings, device matrix, report.
Reads: any user of the full app (get_current_user). Aliases and rule settings: admin."""
import datetime as dt
from typing import Optional

from fastapi import APIRouter, Depends, Path, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..correlation import service
from ..database import get_db
from ..models import User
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
