from typing import Any, Dict

from fastapi import APIRouter, Depends, Request

from .. import api_catalog
from ..models import User
from ..security import require_admin

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/api-catalog")
def get_api_catalog(request: Request, user: User = Depends(require_admin)) -> Dict[str, Any]:
    return {"items": api_catalog.build(request.app), "groups": api_catalog.groups()}


@router.get("/openapi.json")
def get_openapi(request: Request, user: User = Depends(require_admin)) -> Dict[str, Any]:
    return request.app.openapi()
