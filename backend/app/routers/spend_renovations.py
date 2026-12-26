"""Chi phí & Hợp đồng — Cải tạo văn phòng (IT): projects with scale, 3 workstreams, standard cost
groups, amounts per kind (dự toán / báo giá trúng / thực chi), history comparison, import of the
"Summarize" workbook, exports (Excel in the Summarize layout, PDF)."""
import datetime as dt
import json
import math
import re
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import excel_renovation, report_renovation
from ..database import get_db
from ..downloads import stamp
from ..features import require_feature
from ..models import User
from ..spend import codes, doc_bundles, files, quotes as qm, renovation as rv, service
from ..spend.fiscal import today_vn
from ..shared.errors import bad as _bad
from ..spend.models import (
    COST_KINDS, PROJECT_PHASES, CapexProject, DocItem, ProjectMilestone, Quotation, QuotationLine, QuoteRequest, RenovationCost,
    RenovationCostGroup, RenovationProject, SpendFile, SpendVendor,
)
from ..spend.roles import has_role, require_spend
from ..timeutil import to_iso_utc

DOCS_BLOCK = "Dự án còn tài liệu — xoá tài liệu trước."
router = APIRouter(prefix="/api/spend", tags=["spend-renovations"], dependencies=[Depends(require_feature("spend"))])
STATUS_LABELS = {"planning": "Lập kế hoạch", "executing": "Đang thi công", "closed": "Đã chốt"}
SCALE_FIELDS = (("nodes", "nodes", "số node mạng"), ("headcount", "headcount", "số nhân sự"), ("area_m2", "areaM2", "diện tích"),
                ("hub_rooms", "hubRooms", "số phòng hub"), ("meeting_rooms", "meetingRooms", "số phòng họp"),
                ("vc_rooms", "vcRooms", "số phòng họp có VC"), ("access_points", "accessPoints", "số access point"))
MAX_AMOUNT = 10 ** 13
MAX_GROUPS = 60
FLOOR_RE = re.compile(r"^[A-Z0-9][A-Z0-9_.-]{0,31}$")


# ================================================================ groups
def groups_by_ws(db: Session, active_only: bool = False) -> Dict[str, List[RenovationCostGroup]]:
    if db.query(RenovationCostGroup.id).first() is None:
        service.ensure_defaults(db)
    q = db.query(RenovationCostGroup)
    if active_only:
        q = q.filter(RenovationCostGroup.active.is_(True))
    out: Dict[str, List[RenovationCostGroup]] = {ws: [] for ws in rv.WORKSTREAMS}
    for g in q.order_by(RenovationCostGroup.workstream, RenovationCostGroup.seq, RenovationCostGroup.id):
        out[g.workstream].append(g)
    return out


def _group_out(g: RenovationCostGroup) -> Dict[str, Any]:
    return {"id": g.id, "workstream": g.workstream, "name": g.name, "seq": g.seq, "active": g.active,
            "aliases": [a for a in (g.aliases or "").splitlines() if a.strip()]}


@router.get("/renovation-groups", summary="Danh sách nhóm chi phí cải tạo")
def list_groups(user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    return {ws: [_group_out(g) for g in gs] for ws, gs in groups_by_ws(db).items()}


@router.put("/renovation-groups", summary="Lưu nhóm chi phí cải tạo")
def save_groups(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_spend("admin")),
                db: Session = Depends(get_db, scope="function")):
    """Full list per workstream: existing ids are updated, new rows created. Groups in use are deactivated, never deleted."""
    existing = {g.id: g for gs in groups_by_ws(db).values() for g in gs}
    for ws in rv.WORKSTREAMS:
        rows = data.get(ws)
        if rows is None:
            continue
        if not isinstance(rows, list) or len(rows) > 60:
            _bad("Tối đa 60 nhóm chi phí mỗi khối.")
        names = set()
        for i, r in enumerate(rows):
            if not isinstance(r, dict):
                _bad("Dữ liệu nhóm chi phí không hợp lệ.")
            name = service._text(r.get("name"), "tên nhóm chi phí", 255, required=True)
            if name.lower() in names:
                _bad(f"Nhóm “{name}” bị trùng trong khối {rv.WS_LABELS[ws]}.")
            names.add(name.lower())
            raw_aliases = r.get("aliases") or []
            if not isinstance(raw_aliases, list):
                _bad("Tên gọi khác phải là danh sách.")
            aliases = "\n".join(str(a).strip()[:120] for a in raw_aliases[:40] if str(a).strip()) or None
            try:
                g = existing.get(int(r["id"])) if r.get("id") else None
            except (TypeError, ValueError):
                _bad("Mã nhóm chi phí không hợp lệ.")
            if g is not None and g.workstream != ws:
                _bad("Nhóm chi phí không thuộc khối này.")
            if g is None:
                g = RenovationCostGroup(workstream=ws)
                db.add(g)
            g.name, g.aliases, g.seq, g.active = name, aliases, i, bool(r.get("active", True))
    service.audit(db, user, request, "spend.renovation.groups")
    service.commit_or_409(db, "Tên nhóm chi phí trùng.")
    return list_groups(user, db)


# ================================================================ helpers
def _invalid(msg: str):
    raise HTTPException(422, msg)


def _project(db: Session, code: str, kind: Optional[str] = None) -> RenovationProject:
    """`kind` set = the endpoint only works for that kind (409 otherwise)."""
    p = db.query(RenovationProject).filter(RenovationProject.code == code).first()
    if not p:
        raise HTTPException(404, f"Không tìm thấy dự án {code}.")
    if kind and p.kind != kind:
        raise HTTPException(409, "Chức năng này chỉ dành cho dự án cải tạo văn phòng." if kind == "renovation"
                            else "Chức năng này chỉ dành cho dự án IT.")
    return p


def _label(p: RenovationProject) -> str:
    return f"{p.floor or p.name} ({p.year})"


def _view(p: RenovationProject, costs: List[RenovationCost], gws: Dict[int, str]) -> rv.ProjectView:
    amounts: Dict[str, Dict[int, Dict[str, int]]] = {}
    for c in costs:
        ws = gws.get(c.group_id)
        if ws:
            amounts.setdefault(ws, {}).setdefault(c.group_id, {})[c.kind] = c.amount
    return rv.ProjectView(id=p.id, code=p.code, label=_label(p), year=p.year, nodes=p.nodes, headcount=p.headcount,
                          vc_rooms=p.vc_rooms, access_points=p.access_points, config=p.config_tags, amounts=amounts)


def _costs_of(db: Session, ids: List[int]) -> Dict[int, List[RenovationCost]]:
    out: Dict[int, List[RenovationCost]] = {i: [] for i in ids}
    if ids:
        for c in db.query(RenovationCost).filter(RenovationCost.project_id.in_(ids)):
            out[c.project_id].append(c)
    return out


def _project_out(p: RenovationProject) -> Dict[str, Any]:
    phase = rv.phase_of(p)
    return {"id": p.id, "code": p.code, "kind": p.kind, "name": p.name, "floor": p.floor, "year": p.year, "status": p.status,
            "scale": rv.scale_of(p), "manualEstimate": p.manual_estimate, "manualAwarded": p.manual_awarded, "manualActual": p.manual_actual,
            "statusLabel": STATUS_LABELS[p.status], "phase": phase, "phaseLabel": rv.PHASE_LABELS[phase],
            "isHistorical": p.is_historical,
            **{key: getattr(p, attr) for attr, key, _ in SCALE_FIELDS},
            "configTags": p.config_tags, "notes": p.notes, "rowVersion": p.row_version,
            "closedAt": to_iso_utc(p.closed_at), "closedBy": p.closed_by,
            "createdBy": p.created_by, "createdAt": to_iso_utc(p.created_at), "updatedBy": p.updated_by,
            "updatedAt": to_iso_utc(p.updated_at)}


def _milestone_perms(user: Optional[User], p: RenovationProject, m: ProjectMilestone) -> Dict[str, bool]:
    """What `user` may do with a milestone — the same gate as the endpoints (`rv.milestone_needs_approver`)."""
    ok = user is not None and p.status != "closed" and has_role(user, "editor")
    appr = ok and has_role(user, "approver")
    done = m.done_at is not None
    return {"canTick": ok and (appr or not rv.milestone_needs_approver(m.phase, m.phase, True, done)),
            "canEdit": ok and (appr or not rv.milestone_needs_approver(m.phase, m.phase, False, done))}


def _can_edit_docs(user: Optional[User], p: RenovationProject) -> bool:
    """A closed project is frozen for editors: only an approver changes its documents (D17)."""
    return user is not None and has_role(user, "approver" if p.status == "closed" else "editor")


def _progress(db: Session, p: RenovationProject, user: Optional[User]) -> Dict[str, Any]:
    """Milestones, phases, documents and checklist — the web page and the exports read the same numbers (`user` None = exports: only the
    permission flags are False). A historical project has none of these (the page hides them)."""
    if p.is_historical:
        return {"milestones": [], "phases": rv.phase_list(), "documents": [], "checklist": [], "canEditDocs": False}
    today = today_vn()
    ms = (db.query(ProjectMilestone).filter_by(project_id=p.id)
          .order_by(ProjectMilestone.due_date.is_(None), ProjectMilestone.due_date, ProjectMilestone.id).all())
    docs = rv.documents(db, p)
    present = {d["category"] for d in docs} | rv.quote_contract_categories(db, [p])[p.id]
    return {"milestones": [{**rv.milestone_out(m, today), **_milestone_perms(user, p, m)} for m in ms], "phases": rv.phase_list(),
            "checklist": rv.checklist(present, rv.phase_of(p)), "documents": docs,
            "canEditDocs": _can_edit_docs(user, p)}


def history_for(db: Session, p: RenovationProject) -> List[RenovationProject]:
    """Previous projects: historical ones and closed ones of earlier years (or same year, other floor)."""
    return (db.query(RenovationProject).filter(RenovationProject.id != p.id, RenovationProject.kind == "renovation")
            .filter((RenovationProject.is_historical.is_(True)) | (RenovationProject.status == "closed"))
            .filter(RenovationProject.year <= p.year)
            .order_by(RenovationProject.year.desc(), RenovationProject.floor).limit(20).all())


def _it_view(p: RenovationProject, money: Dict[str, Any]) -> Dict[str, Any]:
    return {"id": p.id, "code": p.code, "name": p.name, "tags": p.config_tags, "closed": p.status == "closed", "scale": rv.scale_of(p), "money": money}


def build_it_detail(db: Session, p: RenovationProject, same_tags: bool = False, user: Optional[User] = None,
                    similar: bool = False) -> Dict[str, Any]:
    others = db.query(RenovationProject).filter(RenovationProject.kind == "it", RenovationProject.id != p.id).all()
    money = rv.it_money(db, [p] + others)
    cpx = db.get(CapexProject, p.capex_project_id) if p.capex_project_id else None
    reqs = (db.query(QuoteRequest).filter(QuoteRequest.capex_project_id == p.capex_project_id).order_by(QuoteRequest.id).all()
            if p.capex_project_id else [])
    return {**_project_out(p), **_progress(db, p, user), "capex": {"code": cpx.code, "name": cpx.name} if cpx else None, "money": money[p.id],
            "compare": rv.compare_it(_it_view(p, money[p.id]), [_it_view(o, money[o.id]) for o in others], tags=same_tags, similar=similar),
            "quoteRequests": [{"code": r.code, "title": r.title, "status": r.status} for r in reqs]}


def build_detail(db: Session, p: RenovationProject, history_ids: Optional[List[int]] = None, user: Optional[User] = None) -> Dict[str, Any]:
    """`user` set = each milestone carries canTick / canEdit for that user (the web page); exports leave it out."""
    if p.kind == "it":
        return build_it_detail(db, p, user=user)
    gmap = groups_by_ws(db)
    gws = {g.id: ws for ws, gs in gmap.items() for g in gs}
    hist = history_for(db, p)
    if history_ids is not None:
        hist = [h for h in hist if h.id in set(history_ids)]
    costs = _costs_of(db, [p.id] + [h.id for h in hist])
    cur = _view(p, costs[p.id], gws)
    comp = rv.compare(cur, [_view(h, costs[h.id], gws) for h in hist],
                      {ws: [(g.id, g.name) for g in gs if g.active or any(c.group_id == g.id for c in costs[p.id])]
                       for ws, gs in gmap.items()})
    matrix = {}
    for c in costs[p.id]:
        matrix.setdefault(str(c.group_id), {})[c.kind] = {"amount": c.amount, "source": c.source, "note": c.note,
                                                          "updatedBy": c.updated_by, "updatedAt": to_iso_utc(c.updated_at)}
    reqs = db.query(QuoteRequest).filter(QuoteRequest.renovation_project_id == p.id).order_by(QuoteRequest.id).all()
    sel_ids = [r.selected_quotation_id for r in reqs if r.selected_quotation_id]
    sel = {q.id: q for q in db.query(Quotation).filter(Quotation.id.in_(sel_ids or [0]))}
    vendors = {v.id: v for v in db.query(SpendVendor).filter(SpendVendor.id.in_([q.vendor_id for q in sel.values()] or [0]))}
    cpx = db.get(CapexProject, p.capex_project_id) if p.capex_project_id else None
    warnings = []
    for ws in rv.WORKSTREAMS:
        est = sum(v["estimate"]["amount"] for k, v in matrix.items() if gws.get(int(k)) == ws and "estimate" in v)
        aw = sum(v["awarded"]["amount"] for k, v in matrix.items() if gws.get(int(k)) == ws and "awarded" in v)
        if est and aw and abs(aw - est) > est / 100:
            warnings.append(f"{rv.WS_LABELS[ws]}: dự toán {rv._vn(est)} khác báo giá trúng {rv._vn(aw)} "
                            f"(lệch {rv._vn(aw - est)}, {((aw - est) * 100 / est):+.1f}%).".replace(".0%", "%"))
    for attr, key, label in SCALE_FIELDS[:1] + SCALE_FIELDS[5:6]:
        if getattr(p, attr) is None:
            warnings.append(f"Chưa nhập {label} — không tính được chi phí / {('node' if attr == 'nodes' else 'phòng họp VC')}.")
    return {
        **_project_out(p), **_progress(db, p, user), "capex": {"code": cpx.code, "name": cpx.name} if cpx else None,
        "groups": {ws: [_group_out(g) for g in gs] for ws, gs in gmap.items()},
        "costs": matrix, "comparison": comp,
        "historyAvailable": [{"id": h.id, "code": h.code, "label": _label(h), "config": h.config_tags}
                             for h in history_for(db, p)],
        "quoteRequests": [{"code": r.code, "title": r.title, "workstream": r.workstream, "status": r.status,
                           "selectedVendor": service.vendor_label(vendors.get(sel[r.selected_quotation_id].vendor_id))
                           if r.selected_quotation_id in sel else None,
                           "selectedSubtotal": sel[r.selected_quotation_id].stated_subtotal if r.selected_quotation_id in sel else None}
                          for r in reqs],
        "warnings": warnings,
    }


def _int_or_none(v: Any, label: str) -> Optional[int]:
    if v in (None, ""):
        return None
    try:
        n = int(v)
    except (TypeError, ValueError):
        _bad(f"{label[:1].upper()}{label[1:]} phải là số nguyên.")
    if not 0 <= n <= 1_000_000:
        _bad(f"{label[:1].upper()}{label[1:]} không hợp lệ.")
    return n


def _manual(v: Any, label: str) -> Optional[int]:
    if v in (None, ""):
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v != int(v) or not 0 <= v <= MAX_AMOUNT:
        _invalid(f"{label} phải là số tiền VND nguyên, không âm.")
    return int(v)


def _apply(db: Session, p: RenovationProject, data: Dict[str, Any], allow_historical: bool = False) -> None:
    t = service._text
    p.name = t(data.get("name"), "tên dự án", 255, required=True)
    try:
        p.year = int(data.get("year") or 0)
    except (TypeError, ValueError):
        _bad("Năm không hợp lệ.")
    if not 2000 <= p.year <= 2100:
        _bad("Năm không hợp lệ.")
    if p.kind == "it":
        try:
            p.scale_json = json.dumps(rv.parse_scale(data.get("scale")), ensure_ascii=False) if data.get("scale") else None
        except ValueError as exc:
            _invalid(str(exc))
        p.manual_estimate, p.manual_awarded, p.manual_actual = (
            _manual(data.get(k), lab) for k, lab in (("manualEstimate", "Dự toán"), ("manualAwarded", "Báo giá trúng"),
                                                     ("manualActual", "Thực chi")))
    else:
        p.floor = (t(data.get("floor"), "tầng", 32, required=True) or "").upper().replace(" ", "")
        if not FLOOR_RE.match(p.floor):
            _bad("Tầng chỉ gồm chữ không dấu, số, “-”, “_” hoặc “.” (vd FL6, FL12A, B1).")
        for attr, key, label in SCALE_FIELDS:
            setattr(p, attr, _int_or_none(data.get(key), label))
    p.config_tags = ", ".join(rv.tags_of(t(data.get("configTags"), "cấu hình", 255))) or None
    p.notes = t(data.get("notes"), "ghi chú", 5000)
    if "isHistorical" in data and bool(data["isHistorical"]) != bool(p.is_historical):
        if not allow_historical:
            raise HTTPException(403, "Đánh dấu dự án lịch sử cần quyền Duyệt (hoặc nhập từ file).")
        p.is_historical = bool(data["isHistorical"])
    if p.is_historical:       # planning / executing follow the phase (PUT /phase); closing is the "Chốt thực chi" button
        p.status = "closed"
    code = str(data.get("capexCode") or "").strip()
    if code:
        cpx = db.query(CapexProject).filter_by(code=code).first()
        if not cpx:
            _bad(f"Không có dự án Capex {code}.")
        clash = db.query(RenovationProject.code).filter(RenovationProject.kind == "it", RenovationProject.capex_project_id == cpx.id,
                                                        RenovationProject.id != p.id).first() if p.kind == "it" else None
        if clash:
            raise HTTPException(409, f"Dự án Capex {code} đã gắn dự án IT {clash[0]}.")
        p.capex_project_id = cpx.id
    else:
        p.capex_project_id = None
    if p.kind == "it" and p.capex_project_id:      # the Capex is the source of the numbers
        p.manual_estimate = p.manual_awarded = p.manual_actual = None


# ================================================================ projects
def _list_rows(db: Session, ps: List[RenovationProject]) -> List[Dict[str, Any]]:
    """Rows of the project list — the page and the portfolio Excel read the same numbers. `main` = the headline money (IT: actual only
    once closed, then awarded, then estimate; renovation: the sum of workstream totals) and `mainKind` says which (None for renovation)."""
    today = today_vn()
    nxt, late = rv.next_milestones(db, [p.id for p in ps if p.status != "closed"], today)
    it_ps = [p for p in ps if p.kind == "it"]
    money = rv.it_money(db, it_ps) if it_ps else {}
    gws = {g.id: ws for ws, gs in groups_by_ws(db).items() for g in gs}
    costs = _costs_of(db, [p.id for p in ps])
    out = []
    for p in ps:
        base = {**_project_out(p), "nextMilestone": rv.milestone_out(nxt[p.id], today) if p.id in nxt else None,
                "overdueCount": late.get(p.id, 0) if p.status != "closed" else None}
        if p.kind == "it":
            main, kind = rv.it_main(money[p.id], p.status == "closed")
            out.append({**base, "money": money[p.id], "main": main, "mainKind": kind})
            continue
        v = _view(p, costs[p.id], gws)
        order = rv.PREFERENCE_HISTORY if p.is_historical or p.status == "closed" else rv.PREFERENCE_CURRENT
        per = {}
        for ws in rv.WORKSTREAMS:
            total, _ = rv.ws_total(v, ws, order)
            k = rv.kpis(ws, total, v)
            per[ws] = {"total": total, "kpi": k[rv.MAIN_KPI[ws]]}
        total = sum(x["total"] for x in per.values() if x["total"] is not None) if any(x["total"] is not None for x in per.values()) else None
        out.append({**base, "workstreams": per, "total": total, "main": total, "mainKind": None})
    return out


def _filtered(db: Session, kind: Optional[str], state: str = "all", limit: int = 500) -> List[RenovationProject]:
    q = db.query(RenovationProject)
    if kind:
        q = q.filter(RenovationProject.kind == kind)
    if state != "all":
        q = q.filter(RenovationProject.status == "closed" if state == "closed" else RenovationProject.status != "closed")
    return q.order_by(RenovationProject.year.desc(), RenovationProject.floor, RenovationProject.code).limit(limit).all()


@router.get("/renovations", summary="Danh sách dự án cải tạo")
def list_projects(kind: Optional[str] = None, user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    """kind = renovation | it; no kind = both (each row carries `kind`)."""
    if kind not in (None, "", "renovation", "it"):
        _invalid("Loại dự án không hợp lệ.")
    return _list_rows(db, _filtered(db, kind))


@router.get("/renovations/search", summary="Tìm dự án cải tạo")
def search_projects(q: str = "", user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    """Projects by code / name and documents of projects whose extracted text contains q (declared before `/renovations/{code}`)."""
    q = q.strip()
    if not (2 <= len(rv.norm_text(q)) and len(q) <= 80):
        _invalid("Từ khoá tìm kiếm từ 2 đến 80 ký tự.")
    return rv.search(db, q)


@router.get("/renovations/portfolio.xlsx", summary="Tải Excel danh mục dự án cải tạo")
def portfolio_xlsx(kind: str = "", state: str = "all", user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    """One row per project (same numbers as the list). Declared before `/renovations/{code}`."""
    if kind not in ("", "it", "renovation") or state not in ("all", "open", "closed"):
        _invalid("Bộ lọc không hợp lệ.")
    ps = _filtered(db, kind, state, limit=501)
    cut, ps = len(ps) > 500, ps[:500]
    rows = _list_rows(db, ps)
    cats = rv.doc_categories_many(db, [p for p in ps if not p.is_historical])
    for p, r in zip(ps, rows):
        r["missingDocs"] = None if p.is_historical else [c["label"] for c in rv.checklist(cats[p.id], rv.phase_of(p)) if not c["done"]]
    return _download(excel_renovation.build_portfolio_xlsx(rows, cut), f"danh-muc-du-an-{stamp()}.xlsx",
                     "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.post("/renovations", summary="Tạo dự án cải tạo")
def create_project(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_spend("editor")),
                   db: Session = Depends(get_db, scope="function")):
    kind = data.get("kind") or "renovation"
    if kind not in ("renovation", "it"):
        _invalid("Loại dự án không hợp lệ.")
    p = RenovationProject(created_by=user.username, kind=kind, status="planning", is_historical=False, row_version=1)
    _apply(db, p, data, allow_historical=has_role(user, "approver"))
    if kind == "renovation" and db.query(RenovationProject.id).filter_by(kind="renovation", floor=p.floor, year=p.year).first():
        raise HTTPException(409, f"Đã có dự án {p.floor} năm {p.year}.")
    try:
        p.code = codes.next_code(db, "renovation" if kind == "renovation" else "it_project", p.year)
        db.add(p)
        service.audit(db, user, request, "spend.renovation.create", code=p.code, kind=kind, floor=p.floor, year=p.year)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Trùng mã hoặc trùng tầng / năm — thử lại.") from exc
    return build_detail(db, p, user=user)


@router.get("/renovations/{code}", summary="Chi tiết dự án cải tạo")
def get_project(code: str, history: Optional[str] = None, sameTags: bool = False, similar: bool = False, user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    ids = None
    if history:
        try:
            ids = [int(x) for x in history.split(",") if x.strip()][:20]
        except ValueError:
            _bad("Danh sách dự án so sánh không hợp lệ.")
    p = _project(db, code)
    return build_it_detail(db, p, sameTags, user, similar=similar) if p.kind == "it" else build_detail(db, p, ids, user)


@router.put("/renovations/{code}", summary="Cập nhật dự án cải tạo")
def update_project(code: str, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_spend("editor")),
                   db: Session = Depends(get_db, scope="function")):
    p = _project(db, code)
    if data.get("kind") not in (None, "", p.kind):
        _invalid("Không đổi được loại dự án sau khi tạo.")
    try:
        version = int(data.get("rowVersion") or 0)
    except (TypeError, ValueError):
        _bad("rowVersion không hợp lệ.")
    service.bump_version(db, p, version, "Dự án vừa được người khác sửa — tải lại.")   # SCH-01
    if p.status == "closed" and not has_role(user, "approver"):
        raise HTTPException(403, "Dự án đã chốt — cần quyền Duyệt để sửa.")
    floor, year = p.floor, p.year
    _apply(db, p, data, allow_historical=has_role(user, "approver"))
    if p.kind == "renovation" and (p.floor, p.year) != (floor, year) and db.query(RenovationProject.id).filter(
            RenovationProject.kind == "renovation", RenovationProject.floor == p.floor, RenovationProject.year == p.year, RenovationProject.id != p.id).first():
        raise HTTPException(409, f"Đã có dự án {p.floor} năm {p.year}.")
    p.updated_at, p.updated_by = dt.datetime.utcnow(), user.username
    service.audit(db, user, request, "spend.renovation.update", code=p.code)
    db.commit()
    return build_detail(db, p, user=user)


@router.delete("/renovations/{code}", summary="Xoá dự án cải tạo")
def delete_project(code: str, request: Request, user: User = Depends(require_spend("admin")), db: Session = Depends(get_db, scope="function")):
    p = _project(db, code)
    if db.query(QuoteRequest.id).filter_by(renovation_project_id=p.id).first():
        raise HTTPException(409, "Dự án đang gắn gói báo giá — bỏ liên kết trước khi xoá.")
    if db.query(DocItem.id).filter_by(project_id=p.id).first():
        raise HTTPException(409, DOCS_BLOCK)
    service.audit(db, user, request, "spend.renovation.delete", code=p.code, floor=p.floor, year=p.year)
    db.query(RenovationCost).filter_by(project_id=p.id).delete(synchronize_session=False)
    db.query(ProjectMilestone).filter_by(project_id=p.id).delete(synchronize_session=False)
    db.delete(p)
    try:
        db.commit()
    except IntegrityError as exc:                        # a document was uploaded after the check
        db.rollback()
        raise HTTPException(409, DOCS_BLOCK) from exc
    return {"ok": True}


@router.put("/renovations/{code}/costs", summary="Lưu chi phí của dự án cải tạo")
def save_costs(code: str, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_spend("editor")),
               db: Session = Depends(get_db, scope="function")):
    """[{groupId, kind, amount|null, note}] — null removes the value. Thực chi needs an approver."""
    p = _project(db, code, "renovation")
    if p.status == "closed" and not has_role(user, "approver"):
        raise HTTPException(403, "Dự án đã chốt — cần quyền Duyệt để sửa số liệu.")
    rows = data.get("costs")
    if not isinstance(rows, list) or len(rows) > 600:
        _bad("Danh sách số liệu không hợp lệ.")
    groups = {g.id for gs in groups_by_ws(db).values() for g in gs}
    existing = {(c.group_id, c.kind): c for c in db.query(RenovationCost).filter_by(project_id=p.id)}
    changed = []
    for r in rows:
        if not isinstance(r, dict):
            _bad("Dữ liệu không hợp lệ.")
        try:
            gid = int(r.get("groupId"))
        except (TypeError, ValueError):
            _bad("Nhóm chi phí không hợp lệ.")
        kind = r.get("kind")
        if gid not in groups or kind not in COST_KINDS:
            _bad("Nhóm chi phí hoặc loại số liệu không hợp lệ.")
        if kind == "actual" and not p.is_historical and not has_role(user, "approver"):
            raise HTTPException(403, "Nhập thực chi cần quyền Duyệt.")
        amt = r.get("amount")
        c = existing.get((gid, kind))
        if amt in (None, ""):
            if c is not None:
                changed.append((gid, kind, c.amount, None))
                db.delete(c)
            continue
        val = qm.to_int(qm.parse_number(amt))           # accepts 2.000.000.000 / 2,000,000,000 / 2000000000
        if val is None or not 0 <= val <= MAX_AMOUNT:
            _bad("Số tiền không hợp lệ.")
        if c is None:
            c = RenovationCost(project_id=p.id, group_id=gid, kind=kind, amount=val, source="manual", updated_by=user.username)
            db.add(c)
            changed.append((gid, kind, None, val))
        elif c.amount != val or (r.get("note") or None) != c.note:
            changed.append((gid, kind, c.amount, val))
            c.amount, c.source = val, "manual"
        c.note = service._text(r.get("note"), "ghi chú", 500)
        c.updated_at, c.updated_by = dt.datetime.utcnow(), user.username
    if changed:
        service.bump_version(db, p)
        service.audit(db, user, request, "spend.renovation.costs", code=p.code, changes=changed[:100])
    db.commit()
    return build_detail(db, p, user=user)


# ================================================================ link with quotations
def _line_amount_vnd(l: QuotationLine, q: Quotation) -> Optional[int]:
    fx = Decimal(1) if (q.currency or "VND") == "VND" else Decimal(q.fx_rate or 0)
    if l.amount is not None:
        a = Decimal(l.amount)
    elif l.qty is not None and l.unit_price is not None:
        a = Decimal(l.qty) * Decimal(l.unit_price)
    else:
        return None
    a *= Decimal(l.sets) if l.sets is not None else 1          # breakdown of one room of a bundle × N
    return int((a * fx).quantize(Decimal(1)))


def awarded_from_quotes(db: Session, p: RenovationProject) -> Dict[str, Any]:
    gmap = groups_by_ws(db, active_only=True)
    reqs = db.query(QuoteRequest).filter(QuoteRequest.renovation_project_id == p.id).all()
    per: Dict[int, int] = {}
    unmatched, used = [], []
    for r in reqs:
        if r.workstream not in rv.WORKSTREAMS or not r.selected_quotation_id:
            continue
        q = db.get(Quotation, r.selected_quotation_id)
        if q is None:
            continue
        gl = [(g.id, g.name, g.aliases) for g in gmap[r.workstream]]
        ids = {g.id for g in gmap[r.workstream]}
        used.append(r.code)
        for l in db.query(QuotationLine).filter_by(quotation_id=q.id, line_type="item").order_by(QuotationLine.seq):
            amt = _line_amount_vnd(l, q)
            if amt is None:
                continue
            gid = l.cost_group_id if l.cost_group_id in ids else rv.match_group(f"{l.description} {l.model or ''}", gl)
            if gid is None:
                unmatched.append({"lineId": l.id, "request": r.code, "workstream": r.workstream, "description": l.description,
                                  "model": l.model, "amount": amt})
                continue
            per[gid] = per.get(gid, 0) + amt
    return {"amounts": per, "unmatched": unmatched, "requests": used}


@router.get("/renovations/{code}/quote-mapping", summary="Ánh xạ báo giá vào nhóm chi phí")
def quote_mapping(code: str, user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    m = awarded_from_quotes(db, _project(db, code, "renovation"))
    return {"amounts": {str(k): v for k, v in m["amounts"].items()}, "unmatched": m["unmatched"], "requests": m["requests"]}


@router.post("/renovations/{code}/pull-quotes", summary="Kéo số liệu từ báo giá vào dự án")
def pull_quotes(code: str, request: Request, user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    """Báo giá trúng per cost group = lines of the selected quotation of each linked request (before VAT)."""
    p = _project(db, code, "renovation")
    if p.status == "closed":
        raise HTTPException(409, "Dự án đã chốt.")
    m = awarded_from_quotes(db, p)
    if not m["requests"]:
        raise HTTPException(409, "Chưa có gói báo giá nào của dự án đã chọn nhà cung cấp.")
    if m["unmatched"]:
        raise HTTPException(409, f"Còn {len(m['unmatched'])} dòng báo giá chưa gắn nhóm chi phí — gắn nhóm trước khi lấy số.")
    bad = [gid for gid, amt in m["amounts"].items() if not 0 <= amt <= MAX_AMOUNT]
    if bad:
        raise HTTPException(409, "Tổng một nhóm chi phí âm hoặc quá lớn (kiểm tra dòng chiết khấu / tỷ giá của báo giá).")
    ws_of = {g.id: ws for ws, gs in groups_by_ws(db).items() for g in gs}
    pulled_ws = {r.workstream for r in db.query(QuoteRequest).filter(QuoteRequest.code.in_(m["requests"]))}
    for c in db.query(RenovationCost).filter_by(project_id=p.id, kind="awarded"):
        if ws_of.get(c.group_id) in pulled_ws:
            db.delete(c)
    db.flush()
    for gid, amt in m["amounts"].items():
        db.add(RenovationCost(project_id=p.id, group_id=gid, kind="awarded", amount=amt, source="quote", updated_by=user.username,
                              note="Từ " + ", ".join(m["requests"])))
    service.bump_version(db, p)
    service.audit(db, user, request, "spend.renovation.pull_quotes", code=p.code, requests=m["requests"],
                  total=sum(m["amounts"].values()))
    db.commit()
    return build_detail(db, p, user=user)


@router.put("/renovations/{code}/line-group", summary="Gán dòng chi phí vào nhóm")
def set_line_group(code: str, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_spend("editor")),
                   db: Session = Depends(get_db, scope="function")):
    p = _project(db, code, "renovation")
    if p.status == "closed":
        raise HTTPException(409, "Dự án đã chốt.")
    try:
        line_id, gid = int(data.get("lineId") or 0), (int(data["groupId"]) if data.get("groupId") else None)
    except (TypeError, ValueError):
        _bad("Dữ liệu không hợp lệ.")
    row = (db.query(QuotationLine, QuoteRequest).join(Quotation, Quotation.id == QuotationLine.quotation_id)
           .join(QuoteRequest, QuoteRequest.id == Quotation.request_id)
           .filter(QuotationLine.id == line_id, QuoteRequest.renovation_project_id == p.id).first())
    if not row:
        raise HTTPException(404, "Không tìm thấy dòng báo giá của dự án này.")
    line, r = row
    if gid is not None:
        g = db.get(RenovationCostGroup, gid)
        if not g or g.workstream != r.workstream:
            _bad("Nhóm chi phí không thuộc khối của gói báo giá.")
    line.cost_group_id = gid
    db.commit()
    return quote_mapping(code, user, db)


# ================================================================ phase + milestones
GATE_MESSAGE = "Giai đoạn / mốc nghiệm thu và bàn giao cần quyền Duyệt."


def _open_project(db: Session, code: str) -> RenovationProject:
    p = _project(db, code)
    if p.status == "closed":
        raise HTTPException(409, "Dự án đã chốt.")
    return p


def _gate(user: User, *phases: Optional[str]) -> None:
    if rv.phase_needs_approver(*phases) and not has_role(user, "approver"):
        raise HTTPException(403, GATE_MESSAGE)


def _gate_milestone(user: User, old: str, new: str, done_touched: bool, was_done: bool) -> None:
    if rv.milestone_needs_approver(old, new, done_touched, was_done) and not has_role(user, "approver"):
        raise HTTPException(403, GATE_MESSAGE)


def _phase(v: Any) -> str:
    if v not in PROJECT_PHASES:
        _invalid("Giai đoạn không hợp lệ (chốt dự án bằng nút “Chốt thực chi”).")
    return v


def _milestone(db: Session, p: RenovationProject, mid: int) -> ProjectMilestone:
    m = db.query(ProjectMilestone).filter_by(id=mid, project_id=p.id).first()
    if not m:
        raise HTTPException(404, "Không tìm thấy mốc.")
    return m


@router.put("/renovations/{code}/phase", summary="Chuyển giai đoạn dự án cải tạo")
def set_phase(code: str, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_spend("editor")),
              db: Session = Depends(get_db, scope="function")):
    p = _open_project(db, code)
    new = _phase(data.get("phase"))
    _gate(user, p.phase, new)
    old = p.phase
    p.phase, p.status = new, rv.status_for_phase(new)
    p.updated_at, p.updated_by = dt.datetime.utcnow(), user.username
    service.bump_version(db, p)
    service.audit(db, user, request, "spend.renovation.phase", code=p.code, old=old, new=new)
    db.commit()
    return build_detail(db, p, user=user)


@router.post("/renovations/{code}/milestones", summary="Thêm mốc tiến độ")
def add_milestone(code: str, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_spend("editor")),
                  db: Session = Depends(get_db, scope="function")):
    p = _open_project(db, code)
    phase = _phase(data.get("phase") or p.phase)
    m = ProjectMilestone(project_id=p.id, phase=phase, created_by=user.username,
                         name=service._text(data.get("name"), "tên mốc", 255, required=True), due_date=service._date(data.get("dueDate"), "Hạn mốc"),
                         note=service._text(data.get("note"), "ghi chú", 2000))
    db.add(m)
    service.audit(db, user, request, "spend.renovation.milestone.create", code=p.code, name=m.name, phase=m.phase)
    db.commit()
    return build_detail(db, p, user=user)


@router.put("/renovations/{code}/milestones/{mid}", summary="Sửa mốc tiến độ")
def update_milestone(code: str, mid: int, request: Request, data: Dict[str, Any] = Body(...),
                     user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    p = _open_project(db, code)
    m = _milestone(db, p, mid)
    old_phase, was_done = m.phase, m.done_at is not None
    if "done" in data and not isinstance(data["done"], bool):
        _invalid("Trường done phải là true / false.")
    if "name" in data:
        m.name = service._text(data["name"], "tên mốc", 255, required=True)
    if "dueDate" in data:
        m.due_date = service._date(data["dueDate"], "Hạn mốc")
    if "note" in data:
        m.note = service._text(data["note"], "ghi chú", 2000)
    if "phase" in data:
        m.phase = _phase(data["phase"])
    _gate_milestone(user, old_phase, m.phase, "done" in data, was_done)
    if "done" in data and data["done"] != (m.done_at is not None):
        m.done_at, m.done_by = (dt.datetime.utcnow(), user.username) if data["done"] else (None, None)
    service.audit(db, user, request, "spend.renovation.milestone.update", code=p.code, id=m.id, name=m.name, phase=m.phase,
                  done=m.done_at is not None)
    db.commit()
    return build_detail(db, p, user=user)


@router.delete("/renovations/{code}/milestones/{mid}", summary="Xoá mốc tiến độ")
def delete_milestone(code: str, mid: int, request: Request, user: User = Depends(require_spend("editor")),
                     db: Session = Depends(get_db, scope="function")):
    p = _open_project(db, code)
    m = _milestone(db, p, mid)
    _gate_milestone(user, m.phase, m.phase, False, m.done_at is not None)
    service.audit(db, user, request, "spend.renovation.milestone.delete", code=p.code, id=m.id, name=m.name, phase=m.phase)
    db.delete(m)
    db.commit()
    return build_detail(db, p, user=user)


# ================================================================ close
@router.post("/renovations/{code}/close", summary="Chốt dự án cải tạo")
def close_project(code: str, request: Request, user: User = Depends(require_spend("approver")), db: Session = Depends(get_db, scope="function")):
    """Chốt thực chi: groups without thực chi take báo giá trúng (source noted); the project becomes history."""
    p = _open_project(db, code)
    costs = db.query(RenovationCost).filter_by(project_id=p.id).all()
    have = {c.group_id for c in costs if c.kind == "actual"}
    copied = 0
    for c in costs:
        if c.kind == "awarded" and c.group_id not in have:
            db.add(RenovationCost(project_id=p.id, group_id=c.group_id, kind="actual", amount=c.amount, source=c.source,
                                  note="Chốt theo báo giá trúng", updated_by=user.username))
            copied += 1
    if p.kind == "renovation" and not have and not copied:
        raise HTTPException(409, "Chưa có thực chi hay báo giá trúng nào để chốt.")
    p.status, p.closed_at, p.closed_by = "closed", dt.datetime.utcnow(), user.username
    service.bump_version(db, p)
    service.audit(db, user, request, "spend.renovation.close", code=p.code, copied=copied)
    db.commit()
    return build_detail(db, p, user=user)


@router.post("/renovations/{code}/reopen", summary="Mở lại dự án cải tạo")
def reopen_project(code: str, request: Request, user: User = Depends(require_spend("approver")), db: Session = Depends(get_db, scope="function")):
    p = _project(db, code)
    if p.status != "closed" or p.is_historical:
        raise HTTPException(409, "Chỉ mở lại được dự án đã chốt (không phải dự án lịch sử nhập từ file).")
    if rv.PROJECT_PHASES.index(p.phase) < rv.PROJECT_PHASES.index("execute"):   # closed before phases existed
        p.phase = "execute"
    p.status, p.closed_at, p.closed_by = rv.status_for_phase(p.phase), None, None
    service.bump_version(db, p)
    service.audit(db, user, request, "spend.renovation.reopen", code=p.code)
    db.commit()
    return build_detail(db, p, user=user)


# ================================================================ project documents (P-03)
MAX_PROJECT_SERIALS = 200
IMAGE_HINT = " CO / CQ dạng ảnh hãy scan thành PDF."


def _serial_list(v: Any) -> List[str]:
    """Serials as typed (one per line, comma or semicolon); a list is accepted too. De-duplication is in `doc_bundles.item_fields`."""
    return list(v) if isinstance(v, list) else [x for x in re.split(r"[\n,;]+", str(v or "")) if x.strip()]


def _doc_fields(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Validated doc_items columns from the form / JSON body. PUT is a full replace: a field left out is cleared."""
    return doc_bundles.item_fields({**raw, "serials": _serial_list(raw.get("serials")), "vendor": raw.get("vendor")}, MAX_PROJECT_SERIALS)


def _doc_project(db: Session, code: str, user: User) -> RenovationProject:
    p = _project(db, code)
    if not _can_edit_docs(user, p):
        raise HTTPException(403, "Dự án đã chốt — cần quyền Duyệt để sửa tài liệu.")
    return p


def _project_doc(db: Session, p: RenovationProject, doc_id: int) -> DocItem:
    it = db.query(DocItem).filter(DocItem.id == doc_id, DocItem.project_id == p.id, DocItem.bundle_id.is_(None)).first()
    if not it:
        raise HTTPException(404, "Không tìm thấy tài liệu trong dự án này.")
    return it


@router.post("/renovations/{code}/documents", summary="Đính kèm tài liệu vào dự án")
async def add_document(code: str, request: Request, file: UploadFile = File(...), category: str = Form(...), title: Optional[str] = Form(None),
                       docNumber: Optional[str] = Form(None), issuedOn: Optional[str] = Form(None),
                       vendor: Optional[str] = Form(None), amount: Optional[str] = Form(None), serials: Optional[str] = Form(None),
                       user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    p = _doc_project(db, code, user)
    cols = _doc_fields(dict(category=category, title=title, docNumber=docNumber, issuedOn=issuedOn,
                            vendor=vendor, amount=amount, serials=serials))
    data = await files.read_upload(file)
    try:
        row, tmp, final = files.store(db, data, file.filename, user.username)
    except HTTPException as exc:
        if exc.status_code == 415:
            raise HTTPException(415, str(exc.detail) + IMAGE_HINT) from exc
        raise
    try:
        db.add(DocItem(project_id=p.id, seq=1, file_id=row.id, created_by=user.username, **cols))
        service.audit(db, user, request, "spend.renovation.doc_add", code=p.code, category=cols["category"], sha256=row.sha256)
        db.commit()
        files.finalize(tmp, final)
    except Exception:
        db.rollback()
        files.discard(tmp)
        raise
    return build_detail(db, p, user=user)


@router.put("/renovations/{code}/documents/{doc_id}", summary="Sửa thông tin tài liệu dự án")
def update_document(code: str, doc_id: int, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_spend("editor")),
                    db: Session = Depends(get_db, scope="function")):
    p = _doc_project(db, code, user)
    it = _project_doc(db, p, doc_id)
    for k, v in _doc_fields(data).items():
        setattr(it, k, v)
    service.audit(db, user, request, "spend.renovation.doc_update", code=p.code, id=it.id)
    db.commit()
    return build_detail(db, p, user=user)


@router.delete("/renovations/{code}/documents/{doc_id}", summary="Xoá tài liệu dự án")
def delete_document(code: str, doc_id: int, request: Request, user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    p = _doc_project(db, code, user)
    it = _project_doc(db, p, doc_id)
    row = db.get(SpendFile, it.file_id)
    service.audit(db, user, request, "spend.renovation.doc_delete", code=p.code, id=it.id, category=it.category, sha256=row.sha256)
    db.delete(it)
    db.flush()
    db.delete(row)
    db.commit()
    files.remove(row)                                    # after the commit: a failed commit keeps the file
    return build_detail(db, p, user=user)


@router.get("/renovations/{code}/documents/{doc_id}/file", summary="Tải tài liệu của dự án")
def download_document(code: str, doc_id: int, user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    row = db.get(SpendFile, _project_doc(db, _project(db, code), doc_id).file_id)
    return _download(doc_bundles.read_file(row), row.original_name, row.mime)


# ================================================================ import of the Summarize workbook
def _preview(db: Session, res: rv.SummarizeResult) -> Dict[str, Any]:
    gmap = groups_by_ws(db)
    out = []
    for ip in res.projects:
        blocks = {}
        for ws, labels in ip.amounts.items():
            gl = [(g.id, g.name, g.aliases) for g in gmap[ws]]
            names = {g.id: g.name for g in gmap[ws]}
            lines = []
            for lab, amt in labels.items():
                gid = rv.match_group(lab, gl)
                lines.append({"label": lab, "amount": amt, "groupId": gid, "group": names.get(gid)})
            blocks[ws] = {"total": sum(labels.values()), "stated": ip.stated.get(ws), "lines": lines}
        exist = db.query(RenovationProject).filter(RenovationProject.kind == "renovation", RenovationProject.floor == ip.floor).order_by(RenovationProject.year.desc()).all()
        out.append({"floor": ip.floor, "nodes": ip.nodes, "headcount": ip.headcount, "configTags": ip.config,
                    "vcRooms": ip.vc_rooms, "meetingRooms": ip.meeting_rooms, "blocks": blocks,
                    "existing": [{"code": e.code, "year": e.year, "isHistorical": e.is_historical} for e in exist]})
    return {"projects": out, "findings": [{**f, "label": qm.FINDING_LABELS.get(f["code"], f["code"])} for f in res.findings],
            "message": res.message}


@router.post("/renovations/import", summary="Nhập dự án cải tạo cũ từ Excel (xem trước / áp dụng)")
async def import_summarize(request: Request, file: UploadFile = File(...), apply: Optional[str] = Form(default=None),
                           user: User = Depends(require_spend("admin")), db: Session = Depends(get_db, scope="function")):
    """Without `apply`: preview. With `apply` = {"projects": [{floor, year, kind, name, include}]}: create / update
    historical projects (status closed) and their amounts; unknown labels become new cost groups."""
    data = await files.read_upload(file)
    try:
        if files.detect_type(data, (files.XLSX,)) != files.XLSX:
            raise HTTPException(415, "Chỉ nhận file .xlsx.")
    except files.FileRejected as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    res = await run_in_threadpool(rv.read_summarize, data)
    prev = _preview(db, res)
    if not apply:
        return prev
    try:
        choices = json.loads(apply)
        picks = {str(c["floor"]).upper(): c for c in choices.get("projects", []) if isinstance(c, dict) and c.get("include", True)}
    except (ValueError, TypeError, KeyError, AttributeError):
        _bad("Lựa chọn nhập không hợp lệ.")
    gmap = groups_by_ws(db)
    created, updated = [], []
    try:
        for ip in res.projects:
            c = picks.get(ip.floor)
            if not c:
                continue
            kind = c.get("kind") or "actual"
            if kind not in COST_KINDS:
                _bad("Loại số liệu không hợp lệ.")
            try:
                year = int(c.get("year"))
            except (TypeError, ValueError):
                _bad(f"Nhập năm cho {ip.floor}.")
            if not 2000 <= year <= 2100:
                _bad(f"Năm của {ip.floor} không hợp lệ.")
            p = db.query(RenovationProject).filter_by(kind="renovation", floor=ip.floor, year=year).first()
            if p is None:
                p = RenovationProject(floor=ip.floor, year=year, name=service._text(c.get("name"), "tên", 255) or f"Cải tạo {ip.floor}",
                                      status="closed", is_historical=True, created_by=user.username, row_version=1,
                                      code=codes.next_code(db, "renovation", year))
                db.add(p)
                created.append(ip.floor)
            else:
                if not p.is_historical:
                    _bad(f"{ip.floor} {year} là dự án do người dùng quản lý — không ghi đè bằng số liệu nhập.")
                updated.append(ip.floor)
                service.bump_version(db, p)
            for attr, val in (("nodes", ip.nodes), ("headcount", ip.headcount), ("config_tags", ip.config),
                              ("vc_rooms", ip.vc_rooms), ("meeting_rooms", ip.meeting_rooms)):
                if getattr(p, attr) is None and val is not None:
                    setattr(p, attr, val)
            db.flush()
            sums: Dict[int, int] = {}
            for ws, labels in ip.amounts.items():
                gl = [(g.id, g.name, g.aliases) for g in gmap[ws]]
                for lab, amt in labels.items():
                    if not rv.norm_text(lab) or not 0 < amt <= MAX_AMOUNT:
                        continue
                    gid = rv.match_group(lab, gl)
                    if gid is None:
                        name = lab.strip()[:255]
                        g = next((x for x in gmap[ws] if x.name.lower() == name.lower()), None)
                        if g is None:
                            if len(gmap[ws]) >= MAX_GROUPS:
                                _bad(f"Khối {rv.WS_LABELS[ws]} đã có {MAX_GROUPS} nhóm chi phí — thêm tên gọi khác cho nhóm có sẵn "
                                     f"để ghép “{name[:60]}”.")
                            g = RenovationCostGroup(workstream=ws, name=name, seq=len(gmap[ws]), active=True)
                            db.add(g)
                            db.flush()
                            gmap[ws].append(g)
                            gl.append((g.id, g.name, g.aliases))
                        gid = g.id
                    sums[gid] = sums.get(gid, 0) + amt
            old = {x.group_id: x for x in db.query(RenovationCost).filter_by(project_id=p.id, kind=kind)}
            for gid, amt in sums.items():
                x = old.get(gid)
                if x is None:
                    db.add(RenovationCost(project_id=p.id, group_id=gid, kind=kind, amount=amt, source="import",
                                          note=f"Nhập từ {files.clean_name(file.filename, files.XLSX)}", updated_by=user.username))
                else:
                    x.amount, x.source, x.updated_by, x.updated_at = amt, "import", user.username, dt.datetime.utcnow()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Trùng dự án / nhóm chi phí do thao tác đồng thời — thử lại.") from exc
    service.audit(db, user, request, "spend.renovation.import", file=files.clean_name(file.filename, files.XLSX),
                  created=created, updated=updated)
    service.commit_or_409(db, "Trùng dự án (tầng / năm) — thử lại.")
    return {**prev, "created": created, "updated": updated}


# ================================================================ exports
def _slug(p: RenovationProject) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", f"cai-tao-{p.floor}-{p.year}" if p.kind == "renovation" else f"du-an-{p.code}")[:60]


def _download(content: bytes, name: str, media: str) -> Response:
    from ..downloads import attachment
    return attachment(content, name, media)


def _export_data(db: Session, p: RenovationProject) -> Dict[str, Any]:
    d = build_detail(db, p)
    if p.kind == "it":
        return d
    vendors = {}
    for r in db.query(QuoteRequest).filter(QuoteRequest.renovation_project_id == p.id).order_by(QuoteRequest.id):
        qs = db.query(Quotation).filter_by(request_id=r.id).order_by(Quotation.id).all()
        vs = {v.id: v for v in db.query(SpendVendor).filter(SpendVendor.id.in_([q.vendor_id for q in qs] or [0]))}
        if r.workstream in rv.WORKSTREAMS and r.workstream not in vendors:
            vendors[r.workstream] = {"request": r.code, "selected": r.selected_quotation_id,
                                     "columns": [{"id": q.id, "label": service.vendor_label(vs.get(q.vendor_id)),
                                                  "subtotal": q.stated_subtotal} for q in qs]}
    d["vendors"] = vendors
    return d


@router.get("/renovations/{code}/export.xlsx", summary="Tải Excel dự án cải tạo")
def export_xlsx(code: str, user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    p = _project(db, code)
    return _download(excel_renovation.build_xlsx(_export_data(db, p)), f"{_slug(p)}.xlsx",
                     "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.get("/renovations/{code}/export.pdf", summary="Tải PDF dự án cải tạo")
def export_pdf(code: str, user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    p = _project(db, code)
    return _download(report_renovation.build_pdf(_export_data(db, p), user.username), f"{_slug(p)}.pdf", "application/pdf")
