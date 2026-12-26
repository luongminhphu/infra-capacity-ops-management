"""Mô phỏng sự cố (outage/service.py): simulation for every user of the full app (follows the owner filter);
site / storage-unit configuration for admins. No /api/owner route: the Owner portal does not see this page."""
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..downloads import attachment, stamp
from ..models import User
from ..outage import calc, service
from ..scope import OwnerScope, owner_scope_query
from ..security import get_current_user, require_admin
from ..timeutil import iso_tree

router = APIRouter(prefix="/api/outage", tags=["outage"])


def _simulation(t: List[str] = Query(default=[], max_length=300), at: Optional[str] = Query(default=None, max_length=40),
                haRestartMin: float = Query(default=calc.DEFAULTS["haRestartMin"], ge=0, le=240), restoreMBps: Optional[float] = Query(default=None, ge=1, le=10000),
                streams: int = Query(default=calc.DEFAULTS["streams"], ge=1, le=64), repairHours: float = Query(default=calc.DEFAULTS["repairHours"], ge=1, le=24 * 90),
                rto: str = Query(default=calc.DEFAULTS["rto"], max_length=40, pattern=r"^[0-9.,\s]*$"),
                haUnknown: Optional[str] = Query(default=None, pattern="^(assume_on|assume_off)$"),
                osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """Shared by the page and the PDF / Excel downloads: same query, same numbers."""
    params = {"haRestartMin": haRestartMin, "restoreMBps": restoreMBps, "streams": streams, "repairHours": repairHours, "rto": rto,
              "haUnknown": haUnknown}
    return iso_tree(service.run(db, t, at, params, osc))


@router.get("", summary="Mô phỏng ảnh hưởng khi mất một cụm hạ tầng")
def simulate(sim: Dict[str, Any] = Depends(_simulation)):
    return sim


@router.get("/report.pdf", summary="Tải PDF mô phỏng sự cố")
def report_pdf(sim: Dict[str, Any] = Depends(_simulation), user: User = Depends(get_current_user)):
    from ..report_outage import build_pdf
    return attachment(build_pdf(sim, user.display_name or user.username), f"ICO_Mo_phong_su_co_{stamp()}.pdf")


@router.get("/report.xlsx", summary="Tải Excel mô phỏng sự cố")
def report_xlsx(sim: Dict[str, Any] = Depends(_simulation)):
    from ..excel_outage import build_xlsx
    return attachment(build_xlsx(sim), f"ICO_Mo_phong_su_co_{stamp()}.xlsx")


@router.get("/targets", summary="Danh sách đối tượng có thể chọn để mô phỏng")
def targets(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return {"items": service.targets(db, osc)}


@router.get("/config", summary="Đọc cấu hình site và hạ tầng mô phỏng")
def get_config(user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    return service.config(db)


@router.put("/sites", summary="Lưu cấu hình site mô phỏng")
def put_sites(data: Dict[str, Any] = Body(...), user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    warnings = service.save_sites(db, user, data)
    return {**service.config(db), "warnings": warnings}


@router.put("/storage-units/{unit_id}", summary="Lưu cấu hình một storage unit")
def put_unit(unit_id: int, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    service.save_unit(db, user, unit_id, data)
    return service.config(db)
