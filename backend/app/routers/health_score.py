"""Điểm sức khoẻ theo cluster / hệ thống (ICO v2 G10a) — read-only API for every signed-in user."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..healthscore import service
from ..models import User
from ..scope import OwnerScope, owner_scope_query
from ..security import get_current_user
from ..shared.fastjson import FastJSON

router = APIRouter(prefix="/api/health-score", tags=["health-score"])


@router.get("", summary="Điểm sức khoẻ của mọi cluster và hệ thống")
def report(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """Every cluster and system with its score, level and breakdown (component → deduction → open events)."""
    rep = service.report(db, osc)
    hist = service.history(db, [x["entity"] for x in rep["clusters"] + rep["systems"]], 90)
    for x in rep["clusters"] + rep["systems"]:
        x["trend"] = hist.get(x["entity"], [])
    return FastJSON(rep)


@router.get("/entity", summary="Chi tiết điểm sức khoẻ của một cluster hoặc hệ thống")
def one(ci: Optional[int] = Query(default=None, ge=1), system: Optional[int] = Query(default=None, ge=1),
        user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """Breakdown of one cluster (CI id) or one system, for its card."""
    hit = service.entity(db, ci, system)
    if hit is None:
        raise HTTPException(404, "Không có điểm sức khoẻ cho đối tượng này.")
    hit["trend"] = service.history(db, [hit["entity"]], 90).get(hit["entity"], [])
    return FastJSON(hit)
