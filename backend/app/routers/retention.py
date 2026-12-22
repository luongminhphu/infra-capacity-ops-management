"""Settings → Lưu trữ dữ liệu: how long each kind of data is kept (admin). Values live in app_settings
(retention_policy.py); the environment variables stay as the defaults."""
import contextvars
import json
import logging
import os
import re
import threading
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import db_health, jobruns, observability, retention_policy as rp
from ..database import get_db
from ..models import AuditLog, JobRun, User
from ..security import require_admin

router = APIRouter(prefix="/api/admin/retention", tags=["retention"])
logger = logging.getLogger("vco.retention")
_RUN_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")


class RetentionUpdate(BaseModel):
    values: Dict[str, int]
    confirm: bool = False


class AlertUpdate(BaseModel):
    volumeGb: Optional[float] = None     # sent as null = clear the admin value (the environment applies)
    warnPct: Optional[int] = None
    badPct: Optional[int] = None
    critPct: Optional[int] = None
    tableGrowthPct: Optional[int] = None
    tableMinMb: Optional[int] = None


_ALERT_KEYS = {"volumeGb": "volume_gb", "warnPct": "warn_pct", "badPct": "bad_pct", "critPct": "crit_pct",
               "tableGrowthPct": "table_growth_pct", "tableMinMb": "table_min_mb"}


def _audit(db: Session, user: User, request: Request, action: str, **detail) -> None:
    db.add(AuditLog(username=user.username, action=action, client_ip=request.client.host if request.client else None,
                    detail=json.dumps(detail, ensure_ascii=False)))


@router.get("", summary="Thời gian lưu dữ liệu và lượng dữ liệu hiện có")
def get_retention(user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return rp.report(db)


@router.get("/preview", summary="Số dòng sẽ bị xoá nếu đổi thời gian lưu")
def preview(key: str = Query(...), value: int = Query(...), user: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Rows the next purge would delete with a trial value (nothing is changed)."""
    try:
        rp.validate({key: value})
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    try:
        return {"key": key, "value": value, "willDelete": rp.scan(db, rp.BY_KEY[key], value)["willDelete"]}
    except Exception:  # noqa: BLE001 — statement timeout on a huge table
        db.rollback()
        logger.warning("Retention preview of %s timed out", key, exc_info=True)
        return {"key": key, "value": value, "willDelete": None, "note": "Bảng quá lớn, chưa đếm được số dòng sẽ xoá."}


@router.put("", summary="Cập nhật thời gian lưu dữ liệu")
def update_retention(payload: RetentionUpdate, request: Request, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    try:
        new = rp.validate(payload.values)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    cur = rp.values(db)
    changed = {k: v for k, v in new.items() if v != cur[k]}
    after = {**cur, **changed}
    will: Dict[str, Optional[int]] = {}      # None = could not count (timeout) → treated as "deletes rows"
    # a new month value moves (or switches on) the thinning too: count it with the values being saved
    counted = dict(changed, snapshots_full=after["snapshots_full"]) if "snapshots" in changed else changed
    for k, v in counted.items():
        try:
            n = rp.scan(db, rp.BY_KEY[k], v, months=after["snapshots"])["willDelete"]
        except Exception:  # noqa: BLE001 — statement timeout on a huge table
            db.rollback()
            logger.warning("Retention: counting %s timed out", k, exc_info=True)
            n = None
        if n is None or n > 0:
            will[k] = n
    if will and not payload.confirm:
        raise HTTPException(409, "Thay đổi sẽ xoá dữ liệu không khôi phục được: " + "; ".join(
            f"{rp.BY_KEY[k].label} " + ("không đếm được số dòng" if n is None else f"{n:,} {rp.BY_KEY[k].will_unit}".replace(",", "."))
            for k, n in will.items()) + ". Xác nhận để tiếp tục.")
    for k, v in changed.items():
        rp.set_value(db, k, v)
    if changed:
        _audit(db, user, request, "retention.update", changes={k: {"from": cur[k], "to": v} for k, v in changed.items()},
               willDelete=will)
    db.commit()
    return {"changed": sorted(changed), "willDelete": will}


@router.get("/alerts", summary="Cảnh báo dung lượng cơ sở dữ liệu")
def get_alerts(user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return db_health.report(db)


@router.put("/alerts", summary="Cập nhật ngưỡng cảnh báo dung lượng cơ sở dữ liệu")
def update_alerts(payload: AlertUpdate, request: Request, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    sent = {_ALERT_KEYS[k]: getattr(payload, k) for k in payload.model_fields_set if k in _ALERT_KEYS
            and (k == "volumeGb" or getattr(payload, k) is not None)}
    cur = db_health.settings(db)
    try:
        new = db_health.validate(sent, cur)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    saved = {**cur, "volume_gb": cur["volume_override"]}       # compare with what is stored, not the env fallback
    changed: Dict[str, Any] = {k: v for k, v in new.items() if v != saved[k]}
    db_health.save(db, changed)
    if changed:
        _audit(db, user, request, "retention.alert.update",
               changes={k: {"from": saved[k], "to": v} for k, v in changed.items()})
    db.commit()
    return {"changed": sorted(changed)}


_bg = threading.Lock()


def _run_background() -> None:
    try:
        jobruns._timed("retention-manual", rp.run_now, (), "skipped")
    except Exception:  # noqa: BLE001 — recorded in job_runs by _timed
        logger.exception("Manual retention purge failed")
    finally:
        _bg.release()


@router.post("/run", summary="Dọn dữ liệu quá hạn ngay")
def run_now(request: Request, response: Response, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Purge every kind now, in the background (same code as the daily pass); progress at GET /runs/{runId}."""
    if not _bg.acquire(blocking=False):
        raise HTTPException(409, "Đang dọn dữ liệu — chờ lượt hiện tại xong.")
    rid = observability.current_request_id() or os.urandom(8).hex()
    try:
        _audit(db, user, request, "retention.run", runId=rid)
        db.commit()
        threading.Thread(target=contextvars.copy_context().run, args=(_run_background,), name="retention-run", daemon=True).start()
    except Exception:
        _bg.release()
        raise
    response.status_code = 202
    return {"runId": rid}


@router.get("/runs/{run_id}", summary="Tiến độ lần dọn dữ liệu")
def run_status(run_id: str, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    if not _RUN_ID.match(run_id):
        raise HTTPException(400, "Mã lần chạy không hợp lệ.")
    r = db.query(JobRun).filter(JobRun.run_id == run_id, JobRun.job == "retention-manual").order_by(JobRun.id.desc()).first()
    return {"done": True, "run": jobruns.out(r)} if r else {"done": False}
