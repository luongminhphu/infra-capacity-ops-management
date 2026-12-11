"""Kiểm tra trước thay đổi (prechange/service.py): every user of the full app; no /api/owner route (the Owner portal does not see it)."""
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import User
from ..prechange import service
from ..security import get_current_user
from ..timeutil import iso_tree

router = APIRouter(prefix="/api/prechange", tags=["prechange"])


@router.get("", summary="Kiểm tra trước khi bảo trì host, cluster hoặc datastore")
def check(t: str = Query(max_length=300), start: Optional[str] = Query(default=None, alias="from", max_length=40),
          end: Optional[str] = Query(default=None, alias="to", max_length=40), user: User = Depends(get_current_user),
          db: Session = Depends(get_db)) -> Dict[str, Any]:
    return iso_tree(service.report(db, t, start, end))
