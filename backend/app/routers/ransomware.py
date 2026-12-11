"""Sẵn sàng chống ransomware theo hệ thống (ransomware/service.py): read-only, every user of the full app (owner filter by query)."""
from typing import Any

from fastapi import APIRouter, Depends, Path
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import User
from ..ransomware import service
from ..scope import OwnerScope, owner_scope_query
from ..security import get_current_user
from ..shared.fastjson import FastJSON

router = APIRouter(prefix="/api/ransomware", tags=["ransomware"])


@router.get("", summary="Điểm sẵn sàng chống ransomware theo hệ thống")
def report(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Any:
    return FastJSON(service.report(db, osc))


@router.get("/systems/{system_id}", summary="Chi tiết sẵn sàng ransomware của một hệ thống")
def one(system_id: int = Path(ge=1), osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user),
        db: Session = Depends(get_db)) -> Any:
    return FastJSON(service.entity(db, system_id, osc))
