import hashlib
from typing import Optional

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from .. import data_access
from ..database import get_db
from ..models import User
from ..scope import OwnerScope, owner_scope_query
from ..security import get_current_user

router = APIRouter(prefix="/api/data", tags=["data"])


@router.get("/latest", summary="Dữ liệu kiểm kê mới nhất của vCenter")
def latest_data(
    request: Request,
    vcenter: Optional[str] = Query(default="all"),
    include_import: bool = Query(default=True),
    group_by_vcenter: bool = Query(default=False),
    osc: OwnerScope = Depends(owner_scope_query),
    db: Session = Depends(get_db, scope="function"),
    user: User = Depends(get_current_user),
):
    """Raw normalized host/vm rows (same camelCase shape the original
    single-file app's normalize functions produce) for the requested scope, so
    the frontend can reuse its existing buildCapacityModel/buildHostRows/etc.
    JS pipeline unchanged regardless of whether the data came from a live
    vCenter poll or a manual CSV/Excel import."""
    if group_by_vcenter:
        grouped = data_access.get_latest_grouped(db, include_import=include_import)
        if osc.active:
            grouped["hosts"], grouped["vms"] = osc.filter_rows(db, grouped.get("hosts") or [], grouped.get("vms") or [])
            for part in (grouped.get("byVcenter") or {}).values():
                part["hosts"], part["vms"] = osc.filter_rows(db, part.get("hosts") or [], part.get("vms") or [])
            grouped["ownerScope"] = osc.describe(db)
        return grouped
    keys = None if (not vcenter or vcenter == "all") else [vcenter]
    # Unfiltered data only changes with a new sync: an ETag from the run ids lets the browser reuse its copy (304, no
    # rebuild, no 2 MB download at 3,000 VMs). With the owner filter the subset also follows system membership: no ETag.
    runs = data_access.latest_runs(db, keys, include_import)
    etag = None
    if not osc.active:
        etag = '"' + hashlib.sha1(f"{data_access.fingerprint(runs)}|{include_import}".encode()).hexdigest()[:20] + '"'
        if request.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers={"ETag": etag, "Cache-Control": "private, no-cache"})
    host_rows, vm_rows, run_meta = data_access.get_latest_combined(db, runs=runs)
    host_rows, vm_rows = osc.filter_rows(db, host_rows, vm_rows)
    body = {"hosts": host_rows, "vms": vm_rows, "runMeta": run_meta, "ownerScope": osc.describe(db) or None}
    return JSONResponse(body, headers={"ETag": etag, "Cache-Control": "private, no-cache"} if etag else None)
