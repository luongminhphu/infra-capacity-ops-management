"""Nhu cầu hạ tầng → Yêu cầu ServiceDesk (ICO v2 G7b): review queue of the requests read from ServiceDesk Plus.

Reads: any user of the full app (get_current_user). Decisions (approve / skip), labels and "read again": admin only.
The original body is shown in a sandboxed iframe (no scripts, no external resources): see display_html."""
import datetime as dt
import json
import logging
import re
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..access import require_operate
from ..database import get_db
from ..downloads import attachment
from ..features import require_feature
from ..itsm import evaluate, fulfil, link, process
from ..itsm.models import BEFORE_FIELDS, KIND_LABELS, REQUEST_KINDS, STORED_FIELDS, ItsmLabelMap, ItsmLabelProposal, ItsmProjectMap, ItsmRequest, ItsmRequestCi, ItsmRequestLine
from ..itsm.parse import DEFAULT_LABELS, parse_html
from ..models import AuditLog, User
from ..scope import OwnerScope, owner_scope_query
from ..security import get_current_user, require_admin
from ..spend import service as spend_service
from ..spend.roles import has_role, require_spend
from ..shared.text import norm_text
from ..timeutil import to_iso_utc as _iso

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/itsm", tags=["itsm"])
STATUS_LABELS = {"parsed": "Đọc tự động", "review": "Chờ duyệt", "failed": "Bỏ qua", None: "Chưa đọc"}
FIELD_LABELS = {"vm_name": "Tên VM", "env": "Môi trường", "os": "Hệ điều hành", "vcpu": "vCPU", "ram_gb": "RAM (GB)",
                "disk_gb": "Disk (GB)", "qty": "Số lượng", "project": "Dự án", "ip": "IP", "subnet": "Subnet",
                "backup_policy": "Backup", "monitoring": "Monitoring", "note": "Mô tả",
                "disk_os_gb": "Disk OS (GB)", "disk_extra": "Disk phụ (GB)", "ignore": "Bỏ qua cột này",
                "vcpu_before": "vCPU as-is", "ram_gb_before": "RAM as-is (GB)", "disk_gb_before": "Disk as-is (GB)"}
LABEL_FIELDS = {k: v for k, v in FIELD_LABELS.items() if k not in BEFORE_FIELDS}
DECIDE_FIELDS = (*LABEL_FIELDS, "disk_os_gb", "disk_extra")
_DROP_TAGS = re.compile(r"<\s*/?\s*(img|link|meta|base|form|input|button|svg|video|audio|source|object|embed|iframe)\b[^>]*>", re.I)
_STYLE_ATTR = re.compile(r"\s+(style|src|href|background)\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", re.I)


def display_html(html: Optional[str]) -> str:
    """Body for the sandboxed iframe: already cleaned at storage (no scripts / handlers); here also no element or attribute
    that would make the reader's browser fetch something (images, links, styles with url())."""
    return _STYLE_ATTR.sub("", _DROP_TAGS.sub("", html or ""))


def _out(r: ItsmRequest, lines: Optional[List[ItsmRequestLine]] = None) -> Dict[str, Any]:
    d = {"id": r.id, "source": r.source_key, "reqId": r.req_id, "template": r.template, "subject": r.subject, "kind": r.kind,
         "kindLabel": KIND_LABELS.get(r.kind, r.kind), "requester": r.requester_name, "requesterEmail": r.requester_email,
         "department": r.department, "status": r.status, "approvalStatus": r.approval_status, "createdAt": _iso(r.created_at),
         "parseStatus": r.parse_status, "parseLabel": STATUS_LABELS.get(r.parse_status, r.parse_status),
         "confidence": r.confidence, "reviewedBy": r.reviewed_by, "reviewedAt": _iso(r.reviewed_at)}
    if lines is not None:
        d["lines"] = [{"lineNo": x.line_no, **{f: getattr(x, f) for f in STORED_FIELDS}} for x in lines]
    return d


@router.get("/requests", summary="Danh sách yêu cầu ServiceDesk đã đọc, lọc theo trạng thái")
def requests(status: str = Query(default="review", pattern="^(review|parsed|failed|reviewed|all)$"),
             kind: Optional[str] = Query(default=None, max_length=16), q: Optional[str] = Query(default=None, max_length=120),
             user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    qry = db.query(ItsmRequest)
    if status == "reviewed":
        qry = qry.filter(ItsmRequest.reviewed_at.isnot(None))
    elif status != "all":
        qry = qry.filter(ItsmRequest.parse_status == status, ItsmRequest.reviewed_at.is_(None) if status == "review" else True)
    if kind in REQUEST_KINDS:
        qry = qry.filter(ItsmRequest.kind == kind)
    if q:
        like = f"%{q.strip()}%"
        qry = qry.filter(or_(ItsmRequest.subject.ilike(like), ItsmRequest.req_id.ilike(like), ItsmRequest.requester_email.ilike(like)))
    rows = qry.order_by(ItsmRequest.created_at.desc(), ItsmRequest.id.desc()).limit(1001).all()
    counts = dict(db.query(ItsmRequest.parse_status, func.count(ItsmRequest.id)).group_by(ItsmRequest.parse_status).all())
    pending = db.query(func.count(ItsmRequest.id)).filter(ItsmRequest.parse_status == "review", ItsmRequest.reviewed_at.is_(None)).scalar()
    total = sum(counts.values())
    with_table = db.query(func.count(ItsmRequest.id)).filter(ItsmRequest.description.ilike("%<table%")).scalar() or 0
    auto_tables = (db.query(func.count(ItsmRequest.id)).filter(ItsmRequest.description.ilike("%<table%"),
                                                               ItsmRequest.parse_status == "parsed", ItsmRequest.reviewed_at.is_(None)).scalar() or 0)
    read = dict(db.query(ItsmRequestLine.request_id, func.count(ItsmRequestLine.id)).filter(ItsmRequestLine.request_id.in_([r.id for r in rows]))
                .group_by(ItsmRequestLine.request_id).all())
    return {"items": [{**_out(r), "lineCount": read.get(r.id, 0)} for r in rows[:1000]], "truncated": len(rows) > 1000,
            "summary": {"total": total, "parsed": counts.get("parsed", 0), "pending": pending,
                        "counted": process.counted(db.query(func.count(ItsmRequest.id))).scalar(),
                        "failed": counts.get("failed", 0), "notParsed": counts.get(None, 0),
                        "autoTablePct": round(auto_tables * 100 / with_table, 1) if with_table else None},
            "kinds": [{"key": k, "label": v} for k, v in KIND_LABELS.items()]}


def _req(db: Session, rid: int) -> ItsmRequest:
    r = db.get(ItsmRequest, rid)
    if r is None:
        raise HTTPException(404, "Không có yêu cầu này.")
    return r


@router.get("/requests/{rid}", summary="Chi tiết một yêu cầu ServiceDesk kèm các dòng VM")
def request_detail(rid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    r = _req(db, rid)
    lines = db.query(ItsmRequestLine).filter_by(request_id=r.id).order_by(ItsmRequestLine.line_no).all()
    res = parse_html(r.description, process.labels(db, r.template))
    from ..cmdb.models import Ci
    from ..owners.models import System
    s = db.get(System, r.system_id) if r.system_id else None
    from .. import vm_ip
    vms = vm_ip.attach(db, [{"lineNo": n, "match": m, "ciId": cid, "vm": name, "retired": st == "retired",
                             "vcenterKey": json.loads(attrs or "{}").get("vcenterKey") or ""}
                            for n, m, cid, name, st, attrs in
                            db.query(ItsmRequestCi.line_no, ItsmRequestCi.match, Ci.id, Ci.name, Ci.status, Ci.attrs)
                            .join(Ci, Ci.id == ItsmRequestCi.ci_id).filter(ItsmRequestCi.request_id == r.id)
                            .order_by(ItsmRequestCi.line_no, Ci.name)])
    return {**_out(r, lines), "bodyHtml": display_html(r.description), "unknownLabels": res["unknownLabels"],
            "project": r.project, "sdpUrl": link.sdp_url(r.source_key, r.req_id),
            "system": {"id": s.id, "code": s.code, "name": s.name} if s else None,
            "vms": vms,
            "fields": [{"key": k, "label": FIELD_LABELS[k] + (" to-be" if r.kind == "resize" and k in ("vcpu", "ram_gb", "disk_gb") else "")}
                       for k in _fields(r.kind)],
            "labelFields": [{"key": k, "label": v} for k, v in LABEL_FIELDS.items()]}


REVIEW_ORDER = ("vm_name", "vcpu", "ram_gb", "disk_gb", "qty", "env", "os", "project", "ip", "subnet", "backup_policy", "monitoring", "note")     # sizes first: what is checked


def _fields(kind: str) -> List[str]:
    """Columns of the review table: a reconfiguration shows As-is next to To-be for vCPU / RAM / Disk."""
    out = []
    for f in REVIEW_ORDER:
        if kind == "resize" and f in ("vcpu", "ram_gb", "disk_gb"):
            out.append(f + "_before")
        out.append(f)
    return out


@router.post("/requests/{rid}/review", summary="Duyệt hoặc bỏ qua yêu cầu ServiceDesk")
def review(rid: int, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    """{action: approve | skip, lines?: [...], kind?} — approve saves the (edited) lines. A later call replaces the decision (the
    body is never re-parsed over a person's decision). Approval needs the values of its kind (process.check_lines)."""
    action = data.get("action")
    if action not in ("approve", "skip"):
        raise HTTPException(400, "Thao tác phải là approve hoặc skip.")
    lines = data.get("lines")
    if lines is not None and (not isinstance(lines, list) or not all(isinstance(x, dict) for x in lines)):
        raise HTTPException(422, "lines phải là danh sách dòng.")
    r = _req(db, rid)
    if action == "approve":
        kind = data.get("kind") if data.get("kind") in REQUEST_KINDS else r.kind
        if lines is None:          # approve what the reader found: the same rules apply to it
            stored = db.query(ItsmRequestLine).filter_by(request_id=r.id).order_by(ItsmRequestLine.line_no).all()
            process.check_lines(kind, [{f: getattr(x, f) for f in STORED_FIELDS} for x in stored])
        else:
            lines = process.check_lines(kind, lines)
    process.review(db, r, user, action, lines, data.get("kind"))
    db.add(AuditLog(username=user.username, action=f"itsm.review.{action}", detail=f'{{"request": "{r.req_id}"}}'))
    db.commit()
    evaluate.invalidate()
    return request_detail(rid, user, db)


@router.get("/projects", summary="Dự án trong yêu cầu và hệ thống tương ứng")
def projects(user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """Projects named in the requests → system: confirmed mapping, exact match, or close suggestions to confirm (G7c)."""
    from ..owners.models import System
    systems = {s.id: s for s in db.query(System)}
    mapped = {m.project_norm for m in db.query(ItsmProjectMap)}
    rows = (process.counted(db.query(ItsmRequest.project, ItsmRequest.system_id, func.count(ItsmRequest.id)))
            .filter(ItsmRequest.project.isnot(None)).group_by(ItsmRequest.project, ItsmRequest.system_id).all())
    matcher = link.SystemMatcher(db) if any(sid is None for _, sid, _ in rows) else None
    out = []
    for project, sid, n in sorted(rows, key=lambda x: (x[1] is not None, -x[2], x[0])):
        s = systems.get(sid)
        out.append({"project": project, "requests": n, "system": {"id": s.id, "code": s.code, "name": s.name} if s else None,
                    "how": None if s is None else "mapped" if norm_text(project) in mapped else "exact",
                    "suggestions": matcher.suggest(project) if s is None else []})
    return {"projects": out, "systems": [{"id": s.id, "code": s.code, "name": s.name}
                                         for s in sorted(systems.values(), key=lambda s: s.code) if s.status == "active"]}


@router.post("/projects", summary="Xác nhận hoặc gỡ ánh xạ dự án với hệ thống")
def map_project(data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    """{project, systemId} confirms project → system for every request naming it; systemId null removes the mapping."""
    from ..owners.models import System
    project = str(data.get("project") or "").strip()[:255]
    key = norm_text(project)
    if not key:
        raise HTTPException(422, "Thiếu tên dự án.")
    sid = data.get("systemId")
    m = db.query(ItsmProjectMap).filter_by(project_norm=key).first()
    if sid is None:
        if m is not None:
            db.delete(m)
    else:
        s = db.get(System, sid) if isinstance(sid, int) else None
        if s is None or s.status != "active":
            raise HTTPException(422, "Hệ thống không tồn tại hoặc đã ngừng.")
        if m is None:
            db.add(ItsmProjectMap(project_norm=key, project=project, system_id=s.id, created_by=user.username))
        else:
            m.system_id, m.created_by = s.id, user.username
    db.add(AuditLog(username=user.username, action="itsm.project.map", detail=json.dumps({"project": project, "systemId": sid})))
    db.flush()
    link.run(db)        # re-link now; owner assignment ("itsm" source) follows at the next round
    return projects(user, db)


@router.get("/labels", summary="Ánh xạ nhãn cột bảng yêu cầu")
def get_labels(user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    custom = db.query(ItsmLabelMap).order_by(ItsmLabelMap.label_norm, ItsmLabelMap.template).all()
    return {"custom": [{"id": x.id, "label": x.label_norm, "field": x.field, "fieldLabel": FIELD_LABELS.get(x.field),
                        "template": x.template, "status": x.status, "source": x.source, "evidence": x.evidence,
                        "createdBy": x.created_by} for x in custom],
            "builtIn": [{"label": k, "field": v, "fieldLabel": FIELD_LABELS[v]} for k, v in sorted(DEFAULT_LABELS.items())],
            "fields": [{"key": k, "label": v} for k, v in LABEL_FIELDS.items()]}


@router.post("/labels", summary="Thêm ánh xạ nhãn cột cho bộ đọc bảng")
def add_label(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    """A table label seen on the review screen → a standard field (template '' = every template); every request no person
    decided is read again."""
    label, field = norm_text(str(data.get("label") or ""))[:128], data.get("field")
    template = str(data.get("template") or "").strip()[:255]
    if not label or field not in LABEL_FIELDS:
        raise HTTPException(400, "Nhập nhãn và chọn trường chuẩn.")
    row = db.query(ItsmLabelMap).filter_by(label_norm=label, template=template).first()
    existed = row is not None
    if row is None:
        db.add(ItsmLabelMap(label_norm=label, field=field, template=template, created_by=user.username))
    else:
        row.field, row.status, row.source, row.created_by = field, "approved", "manual", user.username
    spend_service.audit(db, user, request, "itsm.label.add", label=label, field=field, template=template)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Nhãn vừa được thêm bởi người khác — tải lại.") from None
    evaluate.invalidate()
    # a new label only changes requests that listed it as unknown; a changed one can change any request of its template
    ids = process.undecided_ids(db, template) if existed else process.affected_ids(db, {label})
    return {"label": label, "field": field, "template": template, "reparsed": _reparse(db, user, ids, [label])}


@router.delete("/labels/{lid}", summary="Xoá ánh xạ nhãn cột")
def delete_label(lid: int, request: Request, user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    row = db.get(ItsmLabelMap, lid)
    if row is None:
        raise HTTPException(404, "Không có nhãn này.")
    spend_service.audit(db, user, request, "itsm.label.delete", label=row.label_norm, field=row.field, template=row.template)
    label, template = row.label_norm, row.template
    db.delete(row)
    db.commit()
    evaluate.invalidate()
    return {"ok": True, "reparsed": _reparse(db, user, process.undecided_ids(db, template), [label])}


def _reparse(db: Session, user: User, ids: List[int], labels: List[str]) -> Dict[str, int]:
    """Targeted re-read of requests nobody decided (process.reparse_ids) + an audit row with the number that changed."""
    out = process.reparse_ids(db, ids)
    db.add(AuditLog(username=user.username, action="itsm.reparse", detail=json.dumps({"labels": labels, **out}, ensure_ascii=False)))
    db.commit()
    return out


def _proposal(p: ItsmLabelProposal) -> Dict[str, Any]:
    return {"id": p.id, "label": p.label, "labelNorm": p.label_norm, "template": p.template, "field": p.field,
            "fieldLabel": FIELD_LABELS.get(p.field), "status": p.status, "reason": p.reason, "score": p.score, "requests": p.requests,
            "examples": json.loads(p.examples or "[]"), "decidedBy": p.decided_by, "decidedAt": _iso(p.decided_at)}


@router.get("/label-proposals", summary="Nhãn cột bộ đọc đề xuất, chờ admin duyệt")
def label_proposals(status: str = Query(default="pending"), user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    """Labels the reader could learn or guess (itsm/learn.py), waiting for an admin. Example cells come from requests: escape."""
    q = db.query(ItsmLabelProposal)
    if status != "all":
        q = q.filter(ItsmLabelProposal.status == status)
    rows = q.order_by(ItsmLabelProposal.score.desc(), ItsmLabelProposal.requests.desc(), ItsmLabelProposal.id).limit(500).all()
    return {"proposals": [_proposal(p) for p in rows], "fields": [{"key": k, "label": v} for k, v in LABEL_FIELDS.items()]}


@router.post("/label-proposals/decide", summary="Duyệt, từ chối hoặc bỏ qua đề xuất nhãn cột")
def decide_proposals(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    """{items: [{id, action: approve | reject | ignore, field?, template?}]} — approve writes itsm_label_map (approved), ignore
    writes it with field "ignore", reject only marks the proposal. Then ONE targeted re-read of the requests nobody decided
    that carried those labels; over REPARSE_INLINE requests it runs in the background → {queued}."""
    items = data.get("items")
    if not isinstance(items, list) or not items or len(items) > 200 or not all(isinstance(x, dict) for x in items):
        raise HTTPException(422, "items phải là danh sách 1–200 quyết định.")
    todo, seen = [], set()
    for it in items:                                           # validate the whole batch before changing anything
        action, pid = it.get("action"), it.get("id")
        if action not in ("approve", "reject", "ignore") or not isinstance(pid, int):
            raise HTTPException(422, "Mỗi mục cần id và action là approve, reject hoặc ignore.")
        field = it.get("field")
        if field is not None and (not isinstance(field, str) or field not in DECIDE_FIELDS):
            raise HTTPException(422, "Trường chuẩn không hợp lệ.")
        p = db.get(ItsmLabelProposal, pid)
        if p is None or p.status != "pending":
            continue                                           # decided meanwhile by someone else: reported by `processed`
        template = str(it.get("template") if it.get("template") is not None else p.template).strip()[:255]
        if (p.label_norm, template) in seen:
            raise HTTPException(422, "Hai mục cùng nhãn và mẫu phiếu trong một lô.")
        seen.add((p.label_norm, template))
        todo.append((p, action, "ignore" if action == "ignore" else field or p.field, template))
    now, applied, processed = dt.datetime.utcnow(), set(), []
    done = {"approve": 0, "reject": 0, "ignore": 0}
    for p, action, field, template in todo:
        if action != "reject":
            row = db.query(ItsmLabelMap).filter_by(label_norm=p.label_norm, template=template).first()
            fields = dict(field=field, status="approved", source="learned" if p.reason == "learned" else "suggested",
                          evidence=p.requests, created_by=user.username)
            if row is None:
                db.add(ItsmLabelMap(label_norm=p.label_norm, template=template, **fields))
            else:
                for k, v in fields.items():
                    setattr(row, k, v)
            applied.add(p.label_norm)
        p.status = {"approve": "approved", "reject": "rejected", "ignore": "ignored"}[action]
        p.decided_by, p.decided_at = user.username, now
        done[action] += 1
        processed.append(p.id)
        spend_service.audit(db, user, request, f"itsm.label.proposal.{action}", label=p.label_norm, field=field, template=template,
                            reason=p.reason, requests=p.requests)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Nhãn vừa được thêm bởi người khác — tải lại.") from None
    evaluate.invalidate()
    out: Dict[str, Any] = {"decided": done, "processed": processed}
    if applied:
        res = _reparse(db, user, process.affected_ids(db, applied), sorted(applied))
        out.update({"queued": res["queued"]} if "queued" in res else {"reparsed": res})
    return out


@router.get("/parser-stats", summary="Chất lượng bộ đọc bảng yêu cầu")
def parser_stats(user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    """How well the table reader does (itsm/evaluate.py): auto-read share, edit rate, unknown labels, accuracy on approved requests."""
    return {**evaluate.stats(db), "fieldLabels": FIELD_LABELS}


@router.get("/stats", summary="Thống kê cấp, đổi cấu hình, thu hồi VM theo tháng")
def request_stats(months: int = Query(default=12, ge=1, le=24), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """VM provisioning / reconfiguration / decommission over the last `months` months (default one year)."""
    return {**process.stats(db, months), "kinds": [{"key": k, "label": v} for k, v in KIND_LABELS.items()]}


# ---------------------------------------------------------------- G8: annual review + next year's plan
def _year(year: Optional[int]) -> int:
    from ..spend.fiscal import today_vn
    cur = today_vn().year
    y = year or cur
    if not cur - 5 <= y <= cur:
        raise HTTPException(400, f"Năm tổng kết từ {cur - 5} đến {cur}.")
    return y


@router.get("/annual", summary="Tổng kết năm và kế hoạch hạ tầng năm sau")
def annual_view(year: Optional[int] = Query(default=None), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """Tổng kết năm `year` + kế hoạch năm `year` + 1 (itsm/annual.py — same numbers as the PDF / Excel)."""
    from ..itsm import annual
    return jsonable_encoder(annual.build(db, _year(year)))


@router.put("/annual/{plan_year}/inputs", summary="Lưu dự án và tham số của kế hoạch năm sau")
def annual_inputs(plan_year: int, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    """Projects typed for next year + parameters (factor on / off, standard host, unit price, target %)."""
    from ..itsm import annual
    year = _year(plan_year - 1)
    try:
        params, projects = annual.clean_inputs(data)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    annual.save_inputs(db, year + 1, params, projects, user.username)
    db.add(AuditLog(username=user.username, action="itsm.plan.inputs", detail=json.dumps({"year": year + 1, "projects": len(projects)})))
    db.commit()
    return jsonable_encoder(annual.build(db, year))


@router.get("/annual/{plan_year}/standard-config/options", dependencies=[Depends(require_spend("viewer"))], summary="Cấu hình máy chủ chuẩn lấy từ báo giá đã kiểm")
def annual_standard_options(plan_year: int, user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    """Server configurations of checked vendor quotes that can be the standard host."""
    from ..itsm import standard_config
    return {"items": standard_config.options(db)}


@router.get("/annual/{plan_year}/standard-config", summary="Máy chủ chuẩn của năm so với báo giá nguồn")
def annual_standard_status(plan_year: int, user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """Is the standard host copied into the year parameters still what its source quote says (price changed / deleted)."""
    from ..itsm import annual, standard_config
    std = annual.inputs(db, _year(plan_year - 1) + 1)["params"].get("standardConfig")
    st = standard_config.status(db, std)
    if not has_role(user, "viewer"):            # price / quote code are Chi phí data: everybody else sees the state only
        return {k: st[k] for k in ("state", "message") if k in st}
    return {"standardConfig": std, **st}


@router.post("/annual/{plan_year}/standard-config", dependencies=[Depends(require_spend("viewer"))], summary="Sao chép cấu hình máy chủ từ báo giá vào tham số năm")
def annual_standard_config(plan_year: int, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    """Copy a quote's server configuration (sockets / cores / RAM / price of ONE host × rate) into the parameters of the year."""
    from ..itsm import annual, standard_config
    year = _year(plan_year - 1)
    try:
        cid = int(data.get("configId"))
        std = standard_config.standard_profile(db, cid, data.get("fxRate"))
    except (TypeError, ValueError) as exc:           # Invalid is a ValueError too
        raise HTTPException(422, str(exc) if isinstance(exc, standard_config.Invalid) else "Chọn một cấu hình.") from exc
    inp = annual.inputs(db, year + 1)
    annual.save_inputs(db, year + 1, standard_config.apply(inp["params"], std), inp["projects"], user.username)
    db.add(AuditLog(username=user.username, action="itsm.plan.standard", detail=json.dumps({"year": year + 1, "configId": cid, "unitPrice": std["unitPrice"], "fxRate": std["fxRate"]})))
    db.commit()
    return jsonable_encoder(annual.build(db, year))


@router.post("/annual/{plan_year}/budget", dependencies=[Depends(require_feature("spend"))], summary="Đưa kế hoạch năm sau vào Kế hoạch ngân sách")
def annual_to_budget(plan_year: int, request: Request, user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    """“Đưa vào Kế hoạch ngân sách”: freeze the plan and create / update the Capex lines “Mở rộng hạ tầng ảo hoá <năm>” and “License cho host mới <năm>” of the
    draft budget plan of that fiscal year (one line per year: source "capacity", sourceId = year). Without a draft plan the result
    is kept and the line appears when the plan is created."""
    from ..itsm import annual
    from ..spend import budget_plan as bp, settings as spend_settings
    from ..spend.models import BudgetPlan
    d = annual.build(db, _year(plan_year - 1))
    snap = annual.push(db, d, user.username)
    db.flush()
    plan = (db.query(BudgetPlan).filter(BudgetPlan.fiscal_year == d["planYear"], BudgetPlan.status == "draft")
            .order_by(BudgetPlan.version.desc()).first())
    stats = bp.refresh(db, plan, spend_settings.load(db), user, only=("capacity", "license")) if plan else None
    spend_service.audit(db, user, request, "spend.plan.capacity", year=d["planYear"], nodes=snap["nodes"], amount=snap["amount"],
                        licenseAmount=(snap.get("license") or {}).get("amount"),
                        plan=bp.plan_label(plan) if plan else None, lines=stats)
    db.commit()
    return {"snapshot": snap, "plan": {"id": plan.id, "label": bp.plan_label(plan)} if plan else None, "lines": stats}


def _provision(osc: OwnerScope, db: Session, status: Optional[str], month: Optional[str], since: Optional[str]) -> Dict[str, Any]:
    try:
        at = dt.datetime.fromisoformat(since) if since else None
    except ValueError:
        raise HTTPException(400, "since phải là ngày YYYY-MM-DD")
    states = [s for s in (status or "").split(",") if s]
    if set(states) - set(fulfil.STATUS_LABELS):
        raise HTTPException(400, "status không hợp lệ")
    res = osc.resolve(db)
    return fulfil.report(db, {"since": at or dt.datetime.utcnow() - dt.timedelta(days=365), "status": states or None, "month": month,
                              "ciIds": None if res is None else res["ciIds"]})


@router.get("/provision", summary="Đối soát phiếu cấp VM với VM thực tế")
def provision(status: Optional[str] = Query(default=None, max_length=200), month: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
              since: Optional[str] = Query(default=None, max_length=10), osc: OwnerScope = Depends(owner_scope_query),
              user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """Đối soát cấp mới: new-VM requests ↔ the VM built. status = comma list of fulfil.STATUS_LABELS keys."""
    return {**_provision(osc, db, status, month, since), "statusLabels": fulfil.STATUS_LABELS}


@router.get("/provision/report.pdf", summary="Tải PDF báo cáo đối soát cấp VM")
def provision_pdf(status: Optional[str] = Query(default=None, max_length=200), month: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
                  since: Optional[str] = Query(default=None, max_length=10), osc: OwnerScope = Depends(owner_scope_query),
                  user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..report_provision import build_pdf
    return attachment(build_pdf(_provision(osc, db, status, month, since), user.display_name or user.username), "ICO_Doi_soat_cap_VM_moi.pdf")


@router.get("/provision/report.xlsx", summary="Tải Excel báo cáo đối soát cấp VM")
def provision_xlsx(status: Optional[str] = Query(default=None, max_length=200), month: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
                   since: Optional[str] = Query(default=None, max_length=10), osc: OwnerScope = Depends(owner_scope_query),
                   user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..excel_provision import build_xlsx
    return attachment(build_xlsx(_provision(osc, db, status, month, since)), "ICO_Doi_soat_cap_VM_moi.xlsx")


def _annual_report(year: Optional[int], db: Session):
    from ..itsm import annual
    return annual.build(db, _year(year))


@router.get("/annual/report.pdf", summary="Tải PDF tổng kết năm và kế hoạch năm sau")
def annual_pdf(year: Optional[int] = Query(default=None), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..report_annual import build_pdf
    d = _annual_report(year, db)
    return attachment(build_pdf(d, user.display_name or user.username), f"ICO_Nhu_cau_ha_tang_{d['year']}_ke_hoach_{d['planYear']}.pdf")


@router.get("/annual/report.xlsx", summary="Tải Excel tổng kết năm và kế hoạch năm sau")
def annual_xlsx(year: Optional[int] = Query(default=None), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..excel_annual import build_xlsx
    d = _annual_report(year, db)
    return attachment(build_xlsx(d), f"ICO_Nhu_cau_ha_tang_{d['year']}_ke_hoach_{d['planYear']}.xlsx")
