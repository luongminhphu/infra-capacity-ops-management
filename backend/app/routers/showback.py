"""Chi phí hạ tầng theo hệ thống (showback, ICO v2 G9e): report (every signed-in user), unit prices (Chi phí admin), PDF / Excel."""
import json
import os
from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from .. import access, config, jobruns, observability
from ..collectors import scheduler
from ..config import get_settings
from ..database import get_db
from ..downloads import attachment
from ..features import require_feature
from ..models import AuditLog, User
from ..scope import OwnerScope, owner_scope_query
from ..security import get_current_user, require_admin, client_ip
from ..shared.fastjson import FastJSON
from ..showback import service
from ..spend.roles import has_role, require_spend

router = APIRouter(prefix="/api/showback", tags=["showback"])
YEAR = Query(default=None, ge=2000, le=2100)


def _report(db: Session, year: Optional[int], osc: OwnerScope, user: User) -> Dict[str, Any]:
    """The Opex / Capex totals behind the prices (`basis`) are Chi phí data."""
    return service.report(db, year, osc=osc, with_basis=has_role(user, "viewer"))


@router.get("", summary="Báo cáo chi phí showback theo hệ thống và phòng ban")
def report(year: Optional[int] = YEAR, osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user),
           db: Session = Depends(get_db, scope="function")):
    return FastJSON(_report(db, year, osc, user))


@router.put("/prices/{year}", dependencies=[Depends(require_feature("spend"))], summary="Lưu đơn giá showback của một năm tài chính")
def save_prices(year: int, data: Dict[str, Any] = Body(...), user: User = Depends(require_spend("admin")), db: Session = Depends(get_db, scope="function")):
    """VND per unit per month of a fiscal year; replaces every price of that year."""
    try:
        service.save_prices(db, year, data, user.username)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    db.add(AuditLog(username=user.username, action="showback.prices", detail=json.dumps({"year": year, **data}, ensure_ascii=False, default=str)))
    db.commit()
    return service.report(db, year)


@router.get("/report.xlsx", summary="Tải Excel báo cáo showback")
def report_xlsx(year: Optional[int] = YEAR, osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user),
                db: Session = Depends(get_db, scope="function")):
    from ..excel_showback import build_xlsx
    d = _report(db, year, osc, user)
    return attachment(build_xlsx(d), f"ICO_Showback_{d['year']}.xlsx")


@router.get("/report.pdf", summary="Tải PDF báo cáo showback")
def report_pdf(year: Optional[int] = YEAR, osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user),
               db: Session = Depends(get_db, scope="function")):
    from ..report_showback import build_pdf
    d = _report(db, year, osc, user)
    return attachment(build_pdf(d, user.display_name or user.username), f"ICO_Showback_{d['year']}.pdf")


def _reclaim(db: Session, osc: OwnerScope, user: User) -> Dict[str, Any]:
    from ..showback import host_saving, reclaim, reclaim_track
    d = reclaim.report(db, osc)
    cuts = d.pop("cuts")
    show = not osc.active and access.can(user, "capacity")      # hosts are shared by every owner
    return {**d, "cleaned": reclaim_track.cleaned(db, osc), "hostSaving": host_saving.report(db, cuts) if show else None}


@router.get("/reclaim", summary="Dọn rác hệ thống: đề xuất thu hồi và tiền tiết kiệm")
def reclaim(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """Dọn rác hệ thống: VM tắt lâu / không dùng / thừa vCPU / RAM / snapshot cũ / datastore không còn VM, mỗi dòng có tiền tiết kiệm mỗi tháng (showback/reclaim.py)."""
    from ..owners.service import find_vms
    d = _reclaim(db, osc, user)
    vms = [r for r in d["items"] if not r.get("object")]
    found = find_vms(db, [(r["vm"].lower(), r["vcenterKey"] or "") for r in vms])
    for r in vms:      # the CI id lets the page assign a system to the ticked rows; ambiguous names get none
        cands = found.get((r["vm"].lower(), r["vcenterKey"] or ""), [])
        r["ciId"] = cands[0].id if len(cands) == 1 else None
    return d


@router.get("/reclaim.xlsx", summary="Tải Excel dọn rác hệ thống")
def reclaim_xlsx(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..excel_reclaim import build_xlsx
    return attachment(build_xlsx(_reclaim(db, osc, user)), "ICO_Don_rac_he_thong.xlsx")


@router.post("/reclaim/scan", status_code=202, summary="Quét ngay file mồ côi trên datastore")
def scan_datastores(request: Request, user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    """One datastore per opted-in vCenter, in the background (read-only, same limits as the scheduled scan)."""
    if not any(c.ds_scan for c in get_settings().vmware_vcenters()):
        raise HTTPException(409, "Chưa vCenter nào bật quét file datastore.")
    rid = observability.current_request_id() or os.urandom(8).hex()
    db.add(AuditLog(username=user.username, action="dsfiles.scan", client_ip=client_ip(request),
                    detail=json.dumps({"runId": rid})))
    db.commit()
    scheduler.start_dsscan()
    return {"runId": rid, "deadlineSeconds": config.DSSCAN_BUDGET_SECONDS + 120}


@router.get("/reclaim/scan-runs/{run_id}", summary="Tiến độ lượt quét ngay datastore")
def scan_run(run_id: str, user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    """run.status `skipped` = another scan holds the lock."""
    return jobruns.run_state(db, "dsscan", run_id)
