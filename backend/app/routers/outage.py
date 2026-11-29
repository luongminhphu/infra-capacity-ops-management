"""Mô phỏng sự cố (outage/service.py): simulation for every user of the full app (follows the owner filter);
site / storage-unit configuration for admins. No /api/owner route: the Owner portal does not see this page."""
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import User
from ..outage import service
from ..scope import OwnerScope, owner_scope_query
from ..security import get_current_user, require_admin
from ..timeutil import iso_tree

router = APIRouter(prefix="/api/outage", tags=["outage"])


@router.get("")
def simulate(t: List[str] = Query(default=[], max_length=300), at: Optional[str] = Query(default=None, max_length=40),
             haRestartMin: float = Query(default=5, ge=0, le=240), restoreMBps: Optional[float] = Query(default=None, ge=1, le=10000),
             streams: int = Query(default=4, ge=1, le=64), repairHours: float = Query(default=72, ge=1, le=24 * 90),
             rto: str = Query(default="4,8,24,72", max_length=40, pattern=r"^[0-9.,\s]*$"),
             haUnknown: Optional[str] = Query(default=None, pattern="^(assume_on|assume_off)$"),
             osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    params = {"haRestartMin": haRestartMin, "restoreMBps": restoreMBps, "streams": streams, "repairHours": repairHours, "rto": rto,
              "haUnknown": haUnknown}
    return iso_tree(service.run(db, t, at, params, osc))


@router.get("/targets")
def targets(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"items": service.targets(db, osc)}


@router.get("/config")
def get_config(user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return service.config(db)


@router.put("/sites")
def put_sites(data: Dict[str, Any] = Body(...), user: User = Depends(require_admin), db: Session = Depends(get_db)):
    warnings = service.save_sites(db, user, data)
    return {**service.config(db), "warnings": warnings}


@router.put("/storage-units/{unit_id}")
def put_unit(unit_id: int, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin), db: Session = Depends(get_db)):
    service.save_unit(db, user, unit_id, data)
    return service.config(db)
