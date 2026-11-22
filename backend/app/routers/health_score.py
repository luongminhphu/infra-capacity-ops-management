"""Điểm sức khoẻ theo cluster / hệ thống (ICO v2 G10a) — read-only API for every signed-in user."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..healthscore import service
from ..models import User
from ..scope import OwnerScope, owner_scope_query
from ..security import get_current_user

router = APIRouter(prefix="/api/health-score", tags=["health-score"])


@router.get("")
def report(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Every cluster and system with its score, level and breakdown (component → deduction → open events)."""
    rep = service.report(db, osc)
    hist = service.history(db, [x["entity"] for x in rep["clusters"] + rep["systems"]], 90)
    for x in rep["clusters"] + rep["systems"]:
        x["trend"] = hist.get(x["entity"], [])
    return rep


@router.get("/entity")
def one(ci: Optional[int] = Query(default=None, ge=1), system: Optional[int] = Query(default=None, ge=1),
        user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Breakdown of one cluster (CI id) or one system, for its card."""
    rep = service.report(db)
    hit = next((c for c in rep["clusters"] if c["ciId"] == ci), None) if ci else next((s for s in rep["systems"] if s["id"] == system), None)
    if hit is None:
        raise HTTPException(404, "Không có điểm sức khoẻ cho đối tượng này.")
    hit["trend"] = service.history(db, [hit["entity"]], 90).get(hit["entity"], [])
    return hit
