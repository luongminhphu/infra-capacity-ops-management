"""AI on highly variable data (super app SA5): backup failures, import column mapping, OS
classification, VM changes. Suggestions only — applying them uses the existing APIs."""
import datetime as dt
import json
from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import ai_data, ai_platform
from ..access import require_operate
from ..database import get_db
from ..features import ensure_feature
from ..models import ImportMapping, User
from ..security import get_current_user, is_admin, require_admin
from ..shared import ai_transport as transport

router = APIRouter(prefix="/api", tags=["ai-data"])


def _feature(db: Session, key: str) -> None:
    ensure_feature(db, key)


def _ai(fn):
    try:
        return fn()
    except ai_platform.AiBlocked as exc:
        raise HTTPException(409, str(exc)) from exc
    except transport.AiError as exc:
        raise HTTPException(422, str(exc)) from exc


# ---------------------------------------------------------------- A3
@router.post("/ai/backup-analysis", summary="AI phân tích lỗi backup trong kỳ")
def backup_analysis(server: Optional[str] = Query(default="all"), days: int = Query(default=7, ge=1, le=90),
                    user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    _feature(db, "backup")
    from ..backup.service import build_summary
    rep = build_summary(db, server, days)
    return _ai(lambda: ai_data.analyze_backup(db, user, rep))


# ---------------------------------------------------------------- A4
def _target(v: Any) -> str:
    if v not in ai_data.FIELDS:
        raise HTTPException(400, "Loại file phải là hosts hoặc vms.")
    return v


def _headers(v: Any):
    try:
        return ai_data.clean_headers(v)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None


@router.post("/import-mappings/lookup", summary="Tìm ánh xạ cột đã lưu cho bố cục file")
def mapping_lookup(data: Dict[str, Any] = Body(...), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """Saved mapping for this file layout (same set of column names), if any, plus the field list."""
    target, headers = _target(data.get("target")), _headers(data.get("headers"))
    row = db.query(ImportMapping).filter(ImportMapping.target == target, ImportMapping.signature == ai_data.signature(headers)).first()
    saved = None
    if row:
        mp = ai_data.clean_mapping(target, json.loads(row.mapping_json), headers)
        if mp:
            saved = {**ai_data.mapping_out(row), "mapping": mp}
            row.uses = (row.uses or 0) + 1
            db.commit()
    return {"fields": ai_data.fields_out(target), "saved": saved}


@router.post("/ai/column-mapping", summary="AI gợi ý ánh xạ cột khi nhập file")
def column_mapping(data: Dict[str, Any] = Body(...), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    target, headers = _target(data.get("target")), _headers(data.get("headers"))
    return _ai(lambda: ai_data.suggest_mapping(db, user, target, headers, data.get("samples")))


@router.put("/import-mappings", summary="Lưu ánh xạ cột đã xác nhận")
def mapping_save(data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    """Store the mapping the user confirmed, keyed by the layout's header signature."""
    target, headers = _target(data.get("target")), _headers(data.get("headers"))
    mp = ai_data.clean_mapping(target, data.get("mapping"), headers)
    missing = [ai_data.FIELDS[target][f][0] for f in ai_data.REQUIRED[target] if f not in mp]
    if missing:
        raise HTTPException(400, "Thiếu cột bắt buộc: " + ", ".join(missing) + ".")
    source = "ai" if data.get("source") == "ai" else "manual"
    sig = ai_data.signature(headers)
    row = db.query(ImportMapping).filter(ImportMapping.target == target, ImportMapping.signature == sig).first()
    now = dt.datetime.utcnow()
    if row and row.created_by != user.username and not is_admin(user):
        raise HTTPException(403, f"Cách ánh xạ cho bộ cột này do {row.created_by} lưu — chỉ người đó hoặc admin sửa được.")
    if not row:
        if db.query(ImportMapping).count() >= ai_data.MAX_MAPPINGS:
            raise HTTPException(409, f"Đã lưu tối đa {ai_data.MAX_MAPPINGS} cách ánh xạ — admin xoá bớt trước khi lưu thêm.")
        if db.query(ImportMapping).filter(ImportMapping.created_by == user.username).count() >= ai_data.MAX_MAPPINGS_PER_USER:
            raise HTTPException(409, f"Mỗi người lưu tối đa {ai_data.MAX_MAPPINGS_PER_USER} cách ánh xạ.")
        row = ImportMapping(target=target, signature=sig, created_by=user.username, created_at=now, uses=0)
        db.add(row)
    row.headers_json, row.mapping_json, row.source = json.dumps(headers, ensure_ascii=False), json.dumps(mp), source
    row.updated_by, row.updated_at = user.username, now
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Cách ánh xạ này vừa được người khác lưu — tải lại rồi thử lại.") from None
    return ai_data.mapping_out(row)


@router.get("/import-mappings", summary="Danh sách ánh xạ cột đã lưu")
def mapping_list(user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    return [{**ai_data.mapping_out(r), "headers": json.loads(r.headers_json), "createdBy": r.created_by}
            for r in db.query(ImportMapping).order_by(ImportMapping.updated_at.desc()).limit(ai_data.MAX_MAPPINGS)]


@router.delete("/import-mappings/{mapping_id}", summary="Xoá ánh xạ cột đã lưu")
def mapping_delete(mapping_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    n = db.query(ImportMapping).filter(ImportMapping.id == mapping_id).delete()
    db.commit()
    if not n:
        raise HTTPException(404, "Không tìm thấy cách ánh xạ.")
    return {"ok": True}


# ---------------------------------------------------------------- A5
@router.post("/ai/os-classify", summary="AI phân loại hệ điều hành của VM")
def os_classify(vcenter: Optional[str] = Query(default="all"), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    # The OS page (Tài sản → Hệ điều hành) is not part of the License module: no feature gate.
    from ..licensing.inventory import _load_inventory
    _, classified, _ = _load_inventory(db, vcenter)
    return _ai(lambda: ai_data.classify_os(db, user, classified))


# ---------------------------------------------------------------- A10 Hỏi ICO
@router.post("/ai/ask", summary="Hỏi ICO: trả lời câu hỏi bằng công cụ chỉ đọc")
def ask_ico(data: Dict[str, Any] = Body(...), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """Question → answer from read-only tools, run with the asking user's rights (SA6)."""
    from .. import ask_ico as ask_mod
    try:
        return _ai(lambda: ask_mod.ask(db, user, data.get("question")))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None


@router.post("/ai/ask/{run_id}/feedback", summary="Đánh giá câu trả lời của Hỏi ICO")
def ask_feedback(run_id: int, data: Dict[str, Any] = Body(...), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """👍 / 👎 on one Hỏi ICO answer of the caller (value: up | down | null to clear)."""
    from .. import ask_ico as ask_mod
    try:
        ask_mod.feedback(db, user, run_id, data.get("value"))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    return {"ok": True}


# ---------------------------------------------------------------- A6
@router.post("/ai/vm-changes", summary="AI nhận xét biến động VM theo kỳ")
def vm_changes(vcenter: Optional[str] = Query(default="all"), months: int = Query(default=12),
               clusters: Optional[str] = Query(default=None), hosts: Optional[str] = Query(default=None),
               user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from .. import history
    from ..scope import scope_keys as _scope_keys, split_csv as _split_csv
    ch = history.get_vm_changes(db, _scope_keys(vcenter), months, clusters=_split_csv(clusters), hosts=_split_csv(hosts))
    return _ai(lambda: ai_data.summarize_changes(db, user, ch))
