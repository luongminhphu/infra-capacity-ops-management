"""Office renovation (cải tạo văn phòng) — standard cost groups, KPIs, history comparison and the
reader of the "Summarize" comparison workbook. Pure / deterministic: no AI; the only database code is
`it_money` (kind = it projects, read in batches).

KPIs follow the company workbook: cost per network node and per meeting room with VC are
ROUNDUP(total / count, 0); a project without data shows "không có số liệu" (never 0, never
divided)."""
import datetime as dt
import json
import math
import re
import statistics
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..shared.identity import norm_serial
from ..shared.text import like_pattern, norm_text, parse_number, to_int
from ..timeutil import to_iso_utc, to_vn_date
from . import prices
from .models import (
    PROJECT_PHASES, CapexItem, Contract, ContractPayment, DocBundle, DocItem, DocLink, ProjectMilestone, Quotation,
    QuotationLine, QuoteRequest, RenovationProject, SpendFile, SpendFileText,
)

WORKSTREAMS = ("cabling", "network", "vc")
WS_LABELS = {"cabling": "IT Facility — Cabling (gồm Hub)", "network": "IT Network", "vc": "Video Conference"}
KIND_LABELS = {"estimate": "Dự toán", "awarded": "Báo giá trúng", "actual": "Thực chi"}
TYPE_LABELS = {"it": "Dự án IT", "renovation": "Cải tạo văn phòng"}
MILESTONE_STATES = {"done": "Xong", "overdue": "Quá hạn", "soon": "Sắp đến", "open": "Chưa xong"}
SERIALS_SHOWN = 5
THRESHOLD = 0.15
SCALE_BAND = Decimal("0.5")  # "similar scale": a peer metric within current * (1 +- 50 %)

# Phases (D11). "closed" is not stored: it is what a project with status = closed shows.
PHASE_LABELS = {"init": "Khởi tạo", "survey": "Khảo sát", "quote": "Chào giá", "approve": "Phê duyệt", "execute": "Triển khai",
                "accept": "Nghiệm thu", "handover": "Bàn giao", "closed": "Đóng"}
PHASE_GATED = ("accept", "handover")           # entering / leaving / ticking these needs an approver (F3)
# Documents expected once a phase is reached (D13): phase -> doc_items.category.
PHASE_DOCS = {"quote": ("quotation",), "approve": ("contract",), "accept": ("acceptance",), "handover": ("handover", "co", "cq")}
DOC_LABELS = {"quotation": "Báo giá", "contract": "Hợp đồng", "acceptance": "Biên bản nghiệm thu", "handover": "Biên bản bàn giao",
              "co": "CO (chứng nhận xuất xứ)", "cq": "CQ (chứng nhận chất lượng)"}
MILESTONE_SOON_DAYS = 14
MILESTONE_STALE_DAYS = 90                      # overdue longer than this drops off the agenda; delete the milestone or close the project


def phase_of(p: Any) -> str:
    return "closed" if p.status == "closed" else p.phase


def phase_needs_approver(*phases: Optional[str]) -> bool:
    return any(x in PHASE_GATED for x in phases)


def phase_list() -> List[Dict[str, Any]]:
    """Every phase in order (with the derived "closed") — the one source of names and gates for the page."""
    return [{"key": k, "label": PHASE_LABELS[k], "gated": k in PHASE_GATED} for k in (*PROJECT_PHASES, "closed")]


def milestone_needs_approver(old: str, new: str, done_touched: bool, was_done: bool) -> bool:
    """Moving a milestone in or out of a gated phase, ticking it, or editing / deleting a finished one needs an approver."""
    return (old != new and phase_needs_approver(old, new)) or (new in PHASE_GATED and (done_touched or was_done))


def status_for_phase(phase: str) -> str:
    return "executing" if PROJECT_PHASES.index(phase) >= PROJECT_PHASES.index("execute") else "planning"


def checklist(present: Any, phase: str) -> List[Dict[str, Any]]:
    """One row per expected document of every phase up to the current one (all of them once closed)."""
    upto = len(PROJECT_PHASES) if phase == "closed" else PROJECT_PHASES.index(phase) + 1
    return [{"phase": ph, "category": c, "label": DOC_LABELS.get(c, c), "done": c in present}
            for ph in PROJECT_PHASES[:upto] for c in PHASE_DOCS.get(ph, ())]


def _trusted_bundle_items(db: Session, link_cond: Any, *cols: Any):
    """Current items (+ bundle code, + `cols`) of the bundles whose link matches `link_cond` that a person typed, or that AI produced in a
    bundle someone has saved (split_at) (F2)."""
    return (db.query(DocItem, DocBundle.code, *cols).join(DocLink, DocItem.bundle_id == DocLink.bundle_id).join(DocBundle, DocBundle.id == DocItem.bundle_id)
            .filter(link_cond, DocItem.superseded_at.is_(None), or_(DocItem.source == "manual", DocBundle.split_at.isnot(None))))


def quote_contract_categories(db: Session, projects: Sequence[Any]) -> Dict[int, set]:
    """Checklist categories a project gets from elsewhere than its documents list: a quotation file in one of its quote packages (the
    renovation link, or an IT project's Capex) and, for an IT project with Capex, a signed contract. Two queries whatever the number of projects."""
    out: Dict[int, set] = {p.id: set() for p in projects}
    capex: Dict[int, List[int]] = {}
    for p in projects:
        if p.kind == "it" and p.capex_project_id:
            capex.setdefault(p.capex_project_id, []).append(p.id)
    if not out:
        return out
    cond = QuoteRequest.renovation_project_id.in_(list(out))
    if capex:
        cond = or_(cond, QuoteRequest.capex_project_id.in_(list(capex)))
    for rid, cid in (db.query(QuoteRequest.renovation_project_id, QuoteRequest.capex_project_id)
                     .join(Quotation, Quotation.request_id == QuoteRequest.id).filter(Quotation.file_id.isnot(None), cond).distinct()):
        for pid in ([rid] if rid in out else []) + capex.get(cid, []):
            out[pid].add("quotation")
    if capex:
        for (cid,) in db.query(Contract.capex_project_id).filter(Contract.capex_project_id.in_(list(capex)), Contract.status == "signed").distinct():
            for pid in capex[cid]:
                out[pid].add("contract")
    return out


def doc_categories_many(db: Session, projects: Sequence[Any]) -> Dict[int, set]:
    """Checklist categories present per project id: its own uploaded documents, the trusted items of linked bundles and
    `quote_contract_categories`. Four queries whatever the number of projects."""
    out = quote_contract_categories(db, projects)
    if not out:
        return out
    ids = list(out)
    for pid, cat in db.query(DocItem.project_id, DocItem.category).filter(DocItem.project_id.in_(ids)).distinct():
        out[pid].add(cat)
    for pid, cat in _trusted_bundle_items(db, DocLink.project_id.in_(ids)).with_entities(DocLink.project_id, DocItem.category).distinct():
        out[pid].add(cat)
    return out


_EXCERPT = 160


def excerpt(text: str, needle: str) -> Dict[str, Any]:
    """{"excerpt", "mark": [a, b] | None}: ≤ 160 raw characters around the first accent / case-insensitive match of `needle` (already `norm_text`),
    whitespace collapsed, `mark` = offsets of the match inside the returned string (after the "…" prefix). `norm_text` does not keep length, so
    the text is folded character by character (with offsets), in blocks, stopping at the first match."""
    out: List[str] = []
    pos: List[int] = []
    folds: Dict[str, str] = {}
    at = -1
    for n, ch in enumerate(text):
        if unicodedata.category(ch) == "Mn":
            continue
        f = folds[ch] if ch in folds else folds.setdefault(ch, norm_text(ch))
        if f:
            out.append(f)
            pos.extend([n] * len(f))
        elif out and out[-1] != " ":
            out.append(" ")
            pos.append(n)
        if (n + 1) % 8192 == 0:
            at = "".join(out).find(needle)
            if at >= 0:
                break
    if at < 0:
        at = "".join(out).find(needle)       # the tail (also when the last character is a combining mark)
    if at < 0:
        return {"excerpt": "", "mark": None}
    start, end = pos[at], pos[at + len(needle) - 1] + 1
    pad = max(0, (_EXCERPT - (end - start)) // 2)
    a, b = max(0, start - pad), min(len(text), end + pad)
    squash = lambda t: re.sub(r"\s+", " ", t)
    before, marked, after = squash(text[a:start]).lstrip(), squash(text[start:end]), squash(text[end:b]).rstrip()
    lead = "…" if a > 0 else ""
    m0 = len(lead) + len(before)
    return {"excerpt": lead + before + marked + after + ("…" if b < len(text) else ""), "mark": [m0, m0 + len(marked)]}


_HIT_KEYS = ("projectCode", "projectName", "fileId", "fileName", "uploadedAt", "truncated")


def _hit(row: Sequence[Any], category: str, title: Optional[str], source: str, bundle: Optional[str] = None) -> Dict[str, Any]:
    return {**dict(zip(_HIT_KEYS, row)), "category": category, "title": title, "source": source, "bundleCode": bundle}


def search(db: Session, q: str, limit: int = 30) -> Dict[str, Any]:
    """Projects by code / name / floor and documents reachable from a project (own uploads, trusted items of linked bundles, quotation files of
    its quote packages) whose extracted text (status ok, file not purged) contains `q`. Raw text excerpts: the caller escapes."""
    from .doc_bundles import CATEGORIES
    needle = norm_text(q)
    if not needle:
        return {"projects": [], "documents": []}
    P = RenovationProject
    ps = [p for p in db.query(P).order_by(P.year.desc(), P.code) if any(needle in norm_text(v) for v in (p.code, p.name, p.floor) if v)][:20]
    pat = like_pattern(needle)
    base = lambda qry: (qry.join(SpendFile, SpendFile.id == SpendFileText.file_id).filter(
        SpendFileText.status == "ok", SpendFileText.text_norm.like(pat, escape="\\"), SpendFile.purged_at.is_(None)))
    cols = (P.code, P.name, SpendFile.id, SpendFile.original_name, SpendFile.uploaded_at, SpendFileText.truncated)
    hits: List[Dict[str, Any]] = []
    for r in (base(db.query(DocItem, *cols).join(P, P.id == DocItem.project_id).join(SpendFileText, SpendFileText.file_id == DocItem.file_id))
              .order_by(SpendFile.uploaded_at.desc()).limit(limit)):
        hits.append(_hit(r[1:], r[0].category, r[0].title, "upload"))
    tb = (_trusted_bundle_items(db, DocLink.project_id.isnot(None), *cols).join(P, P.id == DocLink.project_id)
          .join(SpendFileText, SpendFileText.file_id == DocItem.file_id))
    for r in base(tb).order_by(SpendFile.uploaded_at.desc()).limit(limit):
        hits.append(_hit(r[2:], r[0].category, r[0].title, "bundle", r[1]))
    capex = or_(QuoteRequest.renovation_project_id == P.id, (P.kind == "it") & P.capex_project_id.isnot(None) & (QuoteRequest.capex_project_id == P.capex_project_id))
    for r in (base(db.query(Quotation, *cols).join(QuoteRequest, QuoteRequest.id == Quotation.request_id).join(P, capex)
                   .join(SpendFileText, SpendFileText.file_id == Quotation.file_id)).order_by(SpendFile.uploaded_at.desc()).limit(limit)):
        hits.append(_hit(r[1:], "quotation", r[0].quote_no, "quotation"))
    hits.sort(key=lambda h: (h["uploadedAt"], h["fileId"]), reverse=True)
    docs, seen = [], set()
    for h in hits:
        if (h["projectCode"], h["fileId"]) not in seen:
            seen.add((h["projectCode"], h["fileId"]))
            docs.append(h)
    docs = docs[:limit]
    texts = dict(db.query(SpendFileText.file_id, SpendFileText.text).filter(SpendFileText.file_id.in_({h["fileId"] for h in docs}))) if docs else {}
    out = [{"projectCode": h["projectCode"], "projectName": h["projectName"], "category": h["category"], "categoryLabel": CATEGORIES.get(h["category"], h["category"]),
            "title": h["title"] or h["fileName"], "fileName": h["fileName"], "source": h["source"], "bundleCode": h["bundleCode"],
            **excerpt(texts.get(h["fileId"]) or "", needle), "truncated": bool(h["truncated"])} for h in docs]
    return {"projects": [{"code": p.code, "name": p.name, "kind": p.kind, "year": p.year, "floor": p.floor} for p in ps], "documents": out}


def serials_text(serials: list, shown: Optional[int] = None) -> str:
    """Serial numbers joined; `shown` caps the list and appends "… +k"."""
    cut = serials if shown is None else serials[:shown]
    return ", ".join(cut) + (f" … +{len(serials) - len(cut)}" if len(cut) < len(serials) else "")


def _doc_out(i: DocItem, f: Optional[SpendFile], bundle: Optional[str], labels: Dict[str, str]) -> Dict[str, Any]:
    serials = json.loads(i.serials) if i.serials else []
    return {"id": i.id, "category": i.category, "categoryLabel": labels[i.category], "title": i.title, "docNumber": i.doc_number,
            "issuedOn": i.issued_on.isoformat() if i.issued_on else None, "vendor": i.vendor_name, "vendorId": i.vendor_id, "amount": i.amount,
            "serials": serials, "serialKeys": [k for k in map(norm_serial, serials) if k], "source": "bundle" if bundle else "upload",
            "bundleCode": bundle, "titleText": " · ".join(v for v in (i.title, i.doc_number) if v) or "—",
            "sourceLabel": f"Hồ sơ {bundle}" if bundle else "Tải lên", "fileName": f.original_name if f else None, "sizeBytes": f.size_bytes if f else None,
            "createdAt": to_iso_utc(i.created_at), "createdBy": i.created_by}


def documents(db: Session, p: Any) -> List[Dict[str, Any]]:
    """Own uploaded documents + current trusted items of linked bundles, by category then oldest first. Two queries, no per-row lookups."""
    from .doc_bundles import CATEGORIES
    own = db.query(DocItem).filter(DocItem.project_id == p.id).all()
    linked = _trusted_bundle_items(db, DocLink.project_id == p.id).all()
    fl = {f.id: f for f in db.query(SpendFile).filter(SpendFile.id.in_([i.file_id for i in own + [x for x, _ in linked] if i.file_id] or [0]))}
    rows = [_doc_out(i, fl.get(i.file_id), None, CATEGORIES) for i in own] + [_doc_out(i, fl.get(i.file_id), code, CATEGORIES) for i, code in linked]
    order = {c: n for n, c in enumerate(CATEGORIES)}
    return sorted(rows, key=lambda r: (order[r["category"]], r["createdAt"] or "", r["id"]))


def _overdue(done_at: Any, due: Optional[dt.date], today: dt.date) -> bool:
    return done_at is None and due is not None and due < today


def milestone_out(m: Any, today: dt.date) -> Dict[str, Any]:
    """`state` (done / overdue / soon / open) + `stateLabel` and `doneDate` (VN calendar day) are what the page, the PDF and the Excel print."""
    overdue = _overdue(m.done_at, m.due_date, today)
    state = ("done" if m.done_at else "overdue" if overdue else
             "soon" if m.due_date and (m.due_date - today).days <= MILESTONE_SOON_DAYS else "open")
    return {"id": m.id, "phase": m.phase, "phaseLabel": PHASE_LABELS[m.phase], "name": m.name,
            "dueDate": m.due_date.isoformat() if m.due_date else None,
            "doneAt": to_iso_utc(m.done_at) if m.done_at else None, "doneDate": to_vn_date(m.done_at).isoformat() if m.done_at else None,
            "doneBy": m.done_by, "note": m.note, "overdue": overdue, "state": state, "stateLabel": MILESTONE_STATES[state]}


_NEXT_COLS = (ProjectMilestone.project_id, ProjectMilestone.id, ProjectMilestone.phase, ProjectMilestone.name, ProjectMilestone.due_date,
              ProjectMilestone.done_at, ProjectMilestone.done_by, ProjectMilestone.note)


def next_milestones(db: Session, open_project_ids: Sequence[int], today: dt.date) -> Tuple[Dict[int, Any], Dict[int, int]]:
    """(earliest undone milestone with a due date, number of overdue ones) of each (not closed) project, one query."""
    nxt: Dict[int, Any] = {}
    late: Dict[int, int] = {}
    if open_project_ids:
        for m in (db.query(*_NEXT_COLS).filter(ProjectMilestone.project_id.in_(list(open_project_ids)), ProjectMilestone.done_at.is_(None),
                                               ProjectMilestone.due_date.isnot(None)).order_by(ProjectMilestone.due_date, ProjectMilestone.id)):
            nxt.setdefault(m.project_id, m)
            late[m.project_id] = late.get(m.project_id, 0) + _overdue(m.done_at, m.due_date, today)
    return nxt, late


def open_milestones(db: Session, until: dt.date, since: Optional[dt.date] = None, limit: Optional[int] = None) -> List[Any]:
    """Undone milestones of projects not closed, due from `since` (None = no lower bound) to `until`, by due date.
    Rows: id, name, phase, due_date, code, project (name) — shared by the Inbox and the agenda."""
    q = (db.query(ProjectMilestone.id, ProjectMilestone.name, ProjectMilestone.phase, ProjectMilestone.due_date, RenovationProject.code,
                  RenovationProject.name.label("project"))
         .join(RenovationProject, RenovationProject.id == ProjectMilestone.project_id)
         .filter(ProjectMilestone.done_at.is_(None), ProjectMilestone.due_date.isnot(None), ProjectMilestone.due_date <= until,
                 RenovationProject.status != "closed"))
    if since is not None:
        q = q.filter(ProjectMilestone.due_date >= since)
    q = q.order_by(ProjectMilestone.due_date, ProjectMilestone.id)
    return (q.limit(limit) if limit else q).all()


# Standard cost groups, from the company workbook (Summarize). Aliases map vendor line descriptions.
DEFAULT_GROUPS: Dict[str, List[Tuple[str, List[str]]]] = {
    "cabling": [
        ("CABLING MATERIALS", ["cáp mạng", "cat6", "cat6a", "commscope", "patch panel", "outlet", "ổ cắm mạng", "cáp đồng"]),
        ("CÁP QUANG", ["fiber", "fibre", "cáp quang", "odf", "single mode", "multimode"]),
        ("PVC CONDUIT AND ACCESSORIES", ["ống pvc", "conduit", "máng cáp", "phụ kiện ống"]),
        ("RACK CABINET", ["rack", "tủ rack", "cabinet"]),
        ("ACCESS CONTROL", ["kiểm soát ra vào", "access control", "suprema", "elock", "khoá từ"]),
        ("CAMERA", ["camera", "cctv", "vivotek", "nvr"]),
        ("RAISE FLOOR FOR HUBROOM", ["sàn nâng", "raised floor", "raise floor"]),
        ("UPS", ["ups", "apc", "bộ lưu điện"]),
        ("AIR CONDITION FOR HUB ROOM", ["điều hoà", "điều hòa", "air condition", "daikin", "máy lạnh"]),
        ("INSTALL FEE", ["nhân công", "install", "lắp đặt", "thi công"]),
        ("ĐIỆN NGUỒN UPS CHO VC VÀ TIVI PHÒNG HỌP", ["điện nguồn", "nguồn ups cho vc", "điện cho tivi"]),
        ("DỊCH VỤ DI DỜI MÁY TÍNH", ["di dời", "relocation", "move pc"]),
        ("PROJECT MANAGEMENT", ["quản lý dự án", "project management", "pm fee"]),
        ("PHÁT SINH", ["phát sinh", "contingency", "chi phí thi công tạm"]),
    ],
    "network": [
        ("Access Point", ["access point", "wifi", "meraki", "ap "]),
        ("Switch", ["switch", "layer 3", "layer 2", "c9300", "c9350", "bản quyền", "license", "dna", "essential"]),
        ("SFP 10G", ["sfp", "module quang", "transceiver"]),
        ("Chi phí triển khai thiết bị IT & vật tư dây nhảy", ["triển khai", "dây nhảy", "patch cord", "cấu hình", "deployment"]),
    ],
    "vc": [
        ("Phòng họp có VC", ["(vc)", "video conference", "hội nghị truyền hình"]),
        ("Phòng họp chỉ trình chiếu", ["trình chiếu", "presentation", "không dây"]),
        ("Thiết bị / dịch vụ chung VC", ["license vc", "dịch vụ vc", "chung"]),
    ],
}


def roundup(total: Optional[int], count: Optional[int]) -> Optional[int]:
    if total is None or not count:
        return None
    return -(-int(total) // int(count))                          # integer ceil, same as ROUNDUP(x, 0) for x >= 0


def tags_of(text: Optional[str]) -> List[str]:
    return [t.strip() for t in re.split(r"[,;&/]+", text or "") if t.strip()]


def same_config(a: Optional[str], b: Optional[str]) -> bool:
    return {norm_text(t) for t in tags_of(a)} == {norm_text(t) for t in tags_of(b)}


# ---------------------------------------------------------------- mapping lines to groups
def match_group(text: str, groups: Sequence[Tuple[int, str, str]]) -> Optional[int]:
    """groups: (id, name, aliases-text). Exact name first, then the longest alias contained in the text."""
    t = norm_text(text)
    if not t:
        return None
    for gid, name, _ in groups:
        if norm_text(name) == t or t.startswith(norm_text(name) + " ") or norm_text(name).startswith(t + " "):
            return gid
    # The alias found EARLIEST in the text wins ("phòng IS (VC) (nếu … trình chiếu …)" is a VC room);
    # on the same position the longest alias wins.
    best, best_key = None, None
    padded = f" {t} "
    for gid, name, aliases in groups:
        for a in [name] + [x for x in (aliases or "").splitlines() if x.strip()]:
            na = norm_text(a)
            if not na:
                continue
            pos = padded.find(f" {na} ")
            if pos < 0 and len(na) >= 5:
                pos = t.find(na)
            if pos >= 0 and (best_key is None or (pos, -len(na)) < best_key):
                best, best_key = gid, (pos, -len(na))
    return best


# ---------------------------------------------------------------- KPIs and history comparison
@dataclass
class ProjectView:
    id: int
    code: str
    label: str                      # "FL6 (2026)"
    year: int
    nodes: Optional[int]
    headcount: Optional[int]
    vc_rooms: Optional[int]
    access_points: Optional[int]
    config: Optional[str]
    amounts: Dict[str, Dict[int, Dict[str, int]]]   # ws -> group_id -> kind -> amount


PREFERENCE_HISTORY = ("actual", "awarded")                # user decision: compare history by thực chi
PREFERENCE_CURRENT = ("actual", "awarded", "estimate")


def pick(kinds: Dict[str, int], order: Sequence[str]) -> Tuple[Optional[int], Optional[str]]:
    for k in order:
        if kinds.get(k) is not None:
            return kinds[k], k
    return None, None


def it_main(money: Dict[str, Any], closed: bool) -> Tuple[Optional[int], Optional[str]]:
    """Headline money of an IT project: actual only once closed, then awarded, then estimate (a partial actual is not the project cost)."""
    return pick(money, PREFERENCE_CURRENT if closed else PREFERENCE_CURRENT[1:])


def ws_total(p: ProjectView, ws: str, order: Sequence[str]) -> Tuple[Optional[int], Dict[int, Tuple[int, str]]]:
    per: Dict[int, Tuple[int, str]] = {}
    for gid, kinds in p.amounts.get(ws, {}).items():
        v, k = pick(kinds, order)
        if v is not None:
            per[gid] = (v, k)
    return (sum(v for v, _ in per.values()) if per else None), per


def kpis(ws: str, total: Optional[int], p: ProjectView) -> Dict[str, Optional[int]]:
    if ws == "cabling":
        return {"perNode": roundup(total, p.nodes), "perHead": roundup(total, p.headcount)}
    if ws == "network":
        return {"perNode": roundup(total, p.nodes), "perAp": roundup(total, p.access_points)}
    return {"perRoom": roundup(total, p.vc_rooms)}


KPI_LABELS = {"perNode": "đ / node mạng", "perHead": "đ / nhân sự", "perAp": "đ / access point", "perRoom": "đ / phòng họp VC"}
MAIN_KPI = {"cabling": "perNode", "network": "perNode", "vc": "perRoom"}


def _median(xs: List[int]) -> Optional[int]:
    return int(statistics.median(xs)) if xs else None


def compare(current: ProjectView, history: Sequence[ProjectView], groups: Dict[str, List[Tuple[int, str]]],
            threshold: float = THRESHOLD) -> Dict[str, Any]:
    """Current project vs previous projects, per workstream: totals, KPIs, per group, alerts.
    History values use thực chi, else báo giá trúng (never dự toán)."""
    out: Dict[str, Any] = {}
    for ws in WORKSTREAMS:
        cur_total, cur_per = ws_total(current, ws, PREFERENCE_CURRENT)
        cur_kpi = kpis(ws, cur_total, current)
        cols = []
        for h in history:
            t, per = ws_total(h, ws, PREFERENCE_HISTORY)
            cols.append({"projectId": h.id, "code": h.code, "label": h.label, "config": h.config, "total": t,
                         "kpi": kpis(ws, t, h), "sameConfig": same_config(h.config, current.config),
                         "groups": {gid: v for gid, (v, _) in per.items()},
                         "kinds": sorted({k for _, k in per.values()}), "nodes": h.nodes, "headcount": h.headcount,
                         "count": h.vc_rooms if ws == "vc" else h.nodes})
        main = MAIN_KPI[ws]
        same = [c["kpi"][main] for c in cols if c["sameConfig"] and c["kpi"][main] is not None]
        anyc = [c["kpi"][main] for c in cols if c["kpi"][main] is not None]
        basis = same if same else anyc
        med = _median(basis)
        alerts = []
        dev = None
        if cur_kpi[main] is not None and med:
            dev = round((cur_kpi[main] - med) * 100 / med, 1)
            if abs(dev) > threshold * 100:
                word = "cao hơn" if dev > 0 else "thấp hơn"
                pct = f"{dev:+.1f}%".replace(".", ",")
                msg = f"{WS_LABELS[ws]}: {_vn(cur_kpi[main])} {KPI_LABELS[main]}, {word} trung vị lịch sử {_vn(med)} ({pct})."
                if not same:
                    cfgs = sorted({c['config'] for c in cols if c['config']})
                    msg += f" Khác cấu hình ({current.config or 'chưa ghi'} so với {', '.join(cfgs) or 'chưa ghi'}) — không kết luận đắt / rẻ."
                alerts.append({"level": "info" if not same else ("warn" if abs(dev) <= 2 * threshold * 100 else "crit"), "message": msg})
        elif cur_total is not None and not anyc:
            alerts.append({"level": "info", "message": f"{WS_LABELS[ws]}: chưa có số liệu lịch sử để so sánh."})
        rows = []
        for gid, name in groups.get(ws, []):
            hv = [c["groups"].get(gid) for c in cols]
            hist_vals = [v for v in hv if v is not None]
            cv = cur_per.get(gid, (None, None))[0]
            gmed = _median(hist_vals)
            rows.append({"groupId": gid, "name": name, "current": cv, "currentKind": cur_per.get(gid, (None, None))[1],
                         "history": hv, "median": gmed, "min": min(hist_vals) if hist_vals else None,
                         "max": max(hist_vals) if hist_vals else None,
                         "deviationPct": round((cv - gmed) * 100 / gmed, 1) if cv is not None and gmed else None})
        out[ws] = {"total": cur_total, "kinds": sorted({k for _, k in cur_per.values()}), "kpi": cur_kpi, "mainKpi": main,
                   "median": med, "deviationPct": dev, "sameConfigCount": len(same), "history": cols, "rows": rows, "alerts": alerts}
    return out


# ---------------------------------------------------------------- IT projects (kind = it)
MAX_SCALE_PAIRS, MAX_SCALE_NAME = 20, 40


def parse_scale(raw: Any) -> List[Dict[str, Any]]:
    """[{"name", "value"}] -> cleaned list; ValueError (Vietnamese message) on bad input. Names are unique after norm_text."""
    if raw in (None, ""):
        return []
    if not isinstance(raw, list) or len(raw) > MAX_SCALE_PAIRS:
        raise ValueError(f"Quy mô là danh sách tối đa {MAX_SCALE_PAIRS} chỉ số.")
    out, seen = [], set()
    for x in raw:
        name = str(x.get("name") or "").strip() if isinstance(x, dict) else ""
        v = x.get("value") if isinstance(x, dict) else None
        if not name or len(name) > MAX_SCALE_NAME:
            raise ValueError(f"Tên chỉ số quy mô phải có 1–{MAX_SCALE_NAME} ký tự.")
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 10 ** 9:
            raise ValueError(f"Giá trị chỉ số “{name}” phải là số không âm.")
        if norm_text(name) in seen:
            raise ValueError(f"Chỉ số “{name}” bị trùng.")
        seen.add(norm_text(name))
        out.append({"name": name, "value": v})
    return out


def scale_of(p: Any) -> List[Dict[str, Any]]:
    try:
        return json.loads(p.scale_json) if p.scale_json else []
    except ValueError:
        return []


def it_money(db: Session, projects: Sequence[Any]) -> Dict[int, Dict[str, Any]]:
    """{project_id: {estimate, awarded, actual, source, vatMixed, awardedPartial, awardedMissing}} for kind = it projects, batched.

    With a Capex project (source "capex"): estimate = Σ capex_items.amount_net; awarded = Σ subtotal before VAT (× fx, same
    figure as the quote page) of the selected quotation of requests linked to that Capex — a request whose quotation has no
    item lines or no fx is skipped and listed in `awardedMissing` (`awardedPartial`); actual = Σ paid_amount (else amount)
    of paid payments of contracts of that Capex (after VAT). Net / before-VAT / after-VAT figures are NOT converted:
    `vatMixed` is True when an actual (after VAT) sits next to the others, so the UI can say so.
    Without Capex (source "manual"): the three manual_* numbers."""
    out: Dict[int, Dict[str, Any]] = {}
    capex_ids = {p.capex_project_id for p in projects if p.capex_project_id}
    est: Dict[int, int] = {}
    paid: Dict[int, int] = {}
    awd: Dict[int, int] = {}
    missing: Dict[int, List[str]] = {}
    if capex_ids:
        est = dict(db.query(CapexItem.project_id, func.sum(CapexItem.amount_net))
                   .filter(CapexItem.project_id.in_(capex_ids)).group_by(CapexItem.project_id).all())
        paid = dict(db.query(Contract.capex_project_id, func.sum(func.coalesce(ContractPayment.paid_amount, ContractPayment.amount)))
                    .join(ContractPayment, ContractPayment.contract_id == Contract.id)
                    .filter(Contract.capex_project_id.in_(capex_ids), ContractPayment.status == "paid")
                    .group_by(Contract.capex_project_id).all())
        rows = (db.query(QuoteRequest.capex_project_id, QuoteRequest.code, Quotation)
                .join(Quotation, Quotation.id == QuoteRequest.selected_quotation_id)
                .filter(QuoteRequest.capex_project_id.in_(capex_ids)).order_by(QuoteRequest.id).all())
        lines: Dict[int, List[QuotationLine]] = {}
        for l in db.query(QuotationLine).filter(QuotationLine.quotation_id.in_([q.id for _, _, q in rows] or [0])):
            lines.setdefault(l.quotation_id, []).append(l)
        for cid, code, q in rows:
            sub = prices.subtotal_vnd(q, lines.get(q.id, []))
            if sub is None or not prices.fx(q):
                missing.setdefault(cid, []).append(code)
            else:
                awd[cid] = awd.get(cid, 0) + sub
    for p in projects:
        if p.capex_project_id:
            e = est.get(p.capex_project_id)
            act = paid.get(p.capex_project_id)
            miss = missing.get(p.capex_project_id, [])
            out[p.id] = {"estimate": int(e) if e is not None else None, "awarded": awd.get(p.capex_project_id),
                         "actual": int(act) if act is not None else None, "source": "capex", "vatMixed": act is not None,
                         "awardedPartial": bool(miss), "awardedMissing": miss}
        else:
            out[p.id] = {"estimate": p.manual_estimate, "awarded": p.manual_awarded, "actual": p.manual_actual,
                         "source": "manual", "vatMixed": False, "awardedPartial": False, "awardedMissing": []}
    return out


def _unit(total: Optional[int], value: Any) -> Optional[int]:
    """ROUNDUP(total / value, 0) for a decimal value; None when there is no total or the value is 0."""
    if total is None or not value:
        return None
    return math.ceil(Decimal(total) / Decimal(str(value)))


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float, Decimal)) and not isinstance(v, bool) and v > 0


def compare_it(current: Dict[str, Any], others: Sequence[Dict[str, Any]], tags: bool = False, similar: bool = False,
               threshold: float = THRESHOLD) -> Dict[str, Any]:
    """Cost per scale metric of an IT project against other IT projects sharing a metric name (norm_text).

    Each project: {id, code, name, tags, closed, scale: [{name, value}], money: {estimate, awarded, actual}}. The money used is
    actual, else awarded, else estimate for a closed project (`closed`), awarded else estimate for an open one (a partial
    actual is not the project cost). `tags=True` keeps only projects with the same config_tags. `similar=True` lets a peer
    into a metric row only when both values are > 0 and the peer's lies within current * (1 +- SCALE_BAND), bounds included.
    Per metric: unit prices, the median of the others and the deviation of the current one; `exceeds` is None below 2 unit prices.
    `excludedBySizeTotal` = peers left in no metric row by `similar`."""
    def cost(p):
        return it_main(p.get("money") or {}, p.get("closed"))

    cur_total, cur_kind = cost(current)
    cur_scale = {norm_text(x["name"]): x for x in current.get("scale") or []}
    peers, excluded_tags = [], 0
    for o in others:
        if o["id"] == current["id"]:
            continue
        common = {norm_text(x["name"]): x["value"] for x in o.get("scale") or [] if norm_text(x["name"]) in cur_scale}
        if not common:
            continue
        if tags and not same_config(o.get("tags"), current.get("tags")):
            excluded_tags += 1
            continue
        t, kind = cost(o)
        peers.append({"id": o["id"], "code": o["code"], "name": o["name"], "tags": o.get("tags"), "total": t, "kind": kind, "values": common})
    metrics, kept = [], set()
    for key, x in cur_scale.items():
        cur_v = Decimal(str(x["value"])) if similar and _is_num(x["value"]) else None
        rows, out = [], 0
        for pr in peers:
            if key not in pr["values"]:
                continue
            if similar:
                raw = pr["values"][key]
                v = Decimal(str(raw)) if _is_num(raw) else None
                if not (cur_v and v and cur_v * (1 - SCALE_BAND) <= v <= cur_v * (1 + SCALE_BAND)):
                    out += 1
                    continue
            rows.append({"id": pr["id"], "code": pr["code"], "name": pr["name"], "unit": _unit(pr["total"], pr["values"][key]),
                         "value": pr["values"][key], "kind": pr["kind"]})
            kept.add(pr["id"])
        vals = [r["unit"] for r in rows if r["unit"] is not None]
        unit, med = _unit(cur_total, x["value"]), _median(vals)
        dev = round((unit - med) * 100 / med, 1) if unit is not None and med else None
        metrics.append({"name": x["name"], "value": x["value"], "unit": unit, "median": med, "deviationPct": dev,
                        "exceeds": (dev is not None and abs(dev) > threshold * 100) if len(vals) >= 2 else None,
                        "excludedBySize": out, "peers": rows})
    return {"total": cur_total, "kind": cur_kind, "threshold": threshold, "similar": similar, "band": float(SCALE_BAND),
            "excludedByTags": excluded_tags, "excludedBySizeTotal": len({pr["id"] for pr in peers} - kept) if similar else 0,
            "peers": [{k: v for k, v in pr.items() if k != "values"} for pr in peers],
            "metrics": [m for m in metrics if m["peers"]]}


# ---------------------------------------------------------------- reading the "Summarize" workbook
_FLOOR = re.compile(r"\b(FL\s*\d{1,3}[A-Z]?|L\s*\d{1,3}|T(?:ầng|ang)\s*\d{1,3})\b", re.I)


def parse_header(text: Any) -> Dict[str, Any]:
    """'FL12 \\n(62 nodes) - 24 NS' / 'FL6 \\n(10G & Wifi7)' -> floor, nodes, headcount, config."""
    s = str(text or "").replace("\n", " ")
    m = _FLOOR.search(s)
    floor = re.sub(r"\s+", "", m.group(1)).upper() if m else None
    nodes = re.search(r"(\d+)\s*nodes?", s, re.I)
    ns = re.search(r"(\d+)\s*NS\b", s)
    config = None
    for par in re.findall(r"\(([^)]*)\)", s):
        if not re.search(r"\d+\s*nodes?", par, re.I):
            config = par.strip()
    return {"floor": floor, "nodes": int(nodes.group(1)) if nodes else None, "headcount": int(ns.group(1)) if ns else None,
            "config": config}


def _ws_of(title: str) -> Optional[str]:
    t = norm_text(title)
    if "video" in t or "conference" in t or re.search(r"\bvc\b", t):
        return "vc"
    if "network" in t or "mang" in t.split():
        return "network"
    if "facility" in t or "cabling" in t or "ha tang" in t:
        return "cabling"
    return None


@dataclass
class ImportedProject:
    floor: str
    nodes: Optional[int] = None
    headcount: Optional[int] = None
    config: Optional[str] = None
    vc_rooms: Optional[int] = None
    meeting_rooms: Optional[int] = None
    amounts: Dict[str, Dict[str, int]] = field(default_factory=dict)    # ws -> label -> amount
    stated: Dict[str, int] = field(default_factory=dict)                # ws -> total printed in the block


@dataclass
class SummarizeResult:
    projects: List[ImportedProject] = field(default_factory=list)
    findings: List[Dict[str, Any]] = field(default_factory=list)
    message: str = ""


def _cells(ws_) -> List[List[Any]]:
    return [list(r) for r in ws_.iter_rows(max_row=400, max_col=40, values_only=True)]


def read_summarize(data: bytes) -> SummarizeResult:
    from ..shared import xlsx_io
    try:
        wb = xlsx_io.open_workbook(data)
    except xlsx_io.XlsxError as exc:
        return SummarizeResult(message=str(exc))
    res = SummarizeResult()
    by_floor: Dict[str, ImportedProject] = {}
    for sheet in wb.worksheets[:5]:
        rows = _cells(sheet)
        _read_sheet(rows, res, by_floor)
    res.projects = list(by_floor.values())
    if not res.projects:
        res.message = "Không tìm thấy bảng so sánh lịch sử (dòng tiêu đề “Components” với các cột tầng FL…)."
    return res


def _text(v: Any) -> str:
    return str(v).strip() if v not in (None, "") else ""


def _read_sheet(rows: List[List[Any]], res: SummarizeResult, by_floor: Dict[str, ImportedProject]) -> None:
    i = 0
    while i < len(rows):
        row = rows[i]
        # A comparison block: header row with "Components" followed by ≥ 1 column whose header names a floor.
        comp_cols = [j for j, v in enumerate(row) if norm_text(_text(v)) == "components"]
        hit = None
        for cj in comp_cols:
            floors = [(j, parse_header(v)) for j, v in enumerate(row) if j > cj and parse_header(v)["floor"]]
            if floors:
                hit = (cj, floors)
        if not hit:
            i += 1
            continue
        cj, floors = hit
        # Workstream: title of the left block on the row above (B8 "FL6 - IT FACILITY"); the right title is checked too.
        above = rows[i - 1] if i else []
        left = next((_text(v) for v in above[:cj] if _ws_of(_text(v))), "")
        right = next((_text(v) for v in above[cj - 1:] if "so sanh" in norm_text(_text(v))), "")
        ws = _ws_of(left) or _ws_of(right)
        if not ws:
            i += 1
            continue
        if right and _ws_of(right) and _ws_of(right) != ws:
            res.findings.append({"code": "LABEL", "message": f"Tiêu đề bảng so sánh “{right}” không khớp khối {WS_LABELS[ws]} (dòng {i})."})
        projects = []
        for j, h in floors:
            p = by_floor.setdefault(h["floor"], ImportedProject(floor=h["floor"]))
            p.nodes = p.nodes or h["nodes"]
            p.headcount = p.headcount or h["headcount"]
            p.config = p.config or h["config"]
            projects.append((j, p))
        # Left block columns (current floor detail): "Price" column on the same header row.
        price_col = next((j for j, v in enumerate(row[:cj]) if norm_text(_text(v)) in ("price", "don gia", "du toan")), None)
        left_comp = next((j for j, v in enumerate(row[:cj]) if norm_text(_text(v)) == "components"), None)
        k = i + 1
        lefts: Dict[str, Optional[int]] = {}
        while k < len(rows):
            r = rows[k]
            label = _text(r[cj]) if cj < len(r) else ""
            lab_n = norm_text(label)
            if not label:
                vals = [(p, to_int(parse_number(r[j]))) for j, p in projects if j < len(r)]
                if k == i + 1 and any(v is not None for _, v in vals):      # totals row right under the header
                    for p, v in vals:
                        if v is not None:
                            p.stated[ws] = v
                    if left_comp is not None and price_col is not None:
                        pass
                    k += 1
                    continue
                if not any(_text(x) for x in r):
                    break
                k += 1
                continue
            if lab_n.startswith("chi phi trung binh") or lab_n.startswith("tong") or "so sanh" in lab_n or lab_n == "components":
                if lab_n.startswith("chi phi trung binh"):
                    k += 1
                    continue
                break
            for j, p in projects:
                v = to_int(parse_number(r[j])) if j < len(r) else None
                if v:                       # 0 / empty = not bought or no data: never a 0 in the medians
                    p.amounts.setdefault(ws, {})[label] = p.amounts.setdefault(ws, {}).get(label, 0) + v
            k += 1
        # Left block lines (dự toán of the current floor) for the estimate-vs-history check (#1 in the design).
        if left_comp is not None and price_col is not None:
            k2 = i + 1
            while k2 < len(rows):
                r = rows[k2]
                lab = _text(r[left_comp]) if left_comp < len(r) else ""
                if not lab and not any(_text(x) for x in r[:cj]):
                    break
                if lab and not norm_text(lab).startswith("chi phi trung binh"):
                    lefts[lab] = to_int(parse_number(r[price_col]))
                k2 += 1
        _check_block(ws, projects, lefts, rows, i, cj, price_col, res)
        if ws == "vc":
            for _, p in projects:
                vals = p.amounts.get("vc", {})
                p.meeting_rooms = sum(1 for v in vals.values() if v) or None
                p.vc_rooms = sum(1 for lab, v in vals.items() if v and "(vc)" in lab.lower()) or None
        i = k


def _check_block(ws: str, projects, lefts: Dict[str, Optional[int]], rows, i: int, cj: int, price_col, res: SummarizeResult) -> None:
    for _, p in projects:
        got = sum(p.amounts.get(ws, {}).values())
        st = p.stated.get(ws)
        if st is not None and p.amounts.get(ws) and abs(st - got) > 1000:
            res.findings.append({"code": "TOTAL", "floor": p.floor, "workstream": ws,
                                 "message": f"{p.floor} · {WS_LABELS[ws]}: tổng ghi {_vn(st)} khác cộng các nhóm {_vn(got)}."})
        if st == 0 or (st is None and not p.amounts.get(ws)):
            res.findings.append({"code": "NODATA", "floor": p.floor, "workstream": ws,
                                 "message": f"{p.floor} · {WS_LABELS[ws]}: không có số liệu — không dùng để so sánh (không ghi 0)."})
    if not lefts or price_col is None:
        return
    est_total = to_int(parse_number(rows[i + 1][price_col])) if i + 1 < len(rows) and price_col < len(rows[i + 1]) else None
    # The current floor = the comparison column whose amounts match the left block best.
    cur = None
    for _, p in projects:
        same = sum(1 for lab, v in lefts.items() if v is not None and p.amounts.get(ws, {}).get(lab) == v)
        if same and (cur is None or same > cur[1]):
            cur = (p, same)
    if not cur:
        return
    p = cur[0]
    hist = p.amounts.get(ws, {})
    gaps = [(lab, hist.get(lab)) for lab, v in lefts.items() if not v and hist.get(lab)]
    if est_total is not None and gaps:
        hist_total = p.stated.get(ws) or sum(hist.values())
        res.findings.append({
            "code": "ESTIMATE", "floor": p.floor, "workstream": ws, "amount": hist_total - est_total,
            "message": (f"{p.floor} · {WS_LABELS[ws]}: dự toán {_vn(est_total)} thấp hơn số so sánh {_vn(hist_total)}, lệch "
                        f"{_vn(hist_total - est_total)} — " + " + ".join(f"{lab} {_vn(v)}" for lab, v in gaps) +
                        " có trong bảng so sánh nhưng trống ở cột dự toán.")})


def _vn(v: Optional[int]) -> str:
    return "—" if v is None else f"{v:,}".replace(",", ".")
