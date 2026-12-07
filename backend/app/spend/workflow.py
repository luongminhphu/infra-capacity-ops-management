"""Wizard steps of an Opex item / Capex project, derived from the data already stored (no status column).

`steps(kind, facts)` is pure; `for_lines` loads the facts of many lines with a fixed number of queries and is the single
source for the detail, the lists and the overview. `refs` gives the cross references of one line."""
from typing import Any, Dict, Iterable, List, Optional, Tuple

from sqlalchemy import case, func
from sqlalchemy.orm import Session

from . import execution, fiscal, settings as spend_settings
from .payments import reached
from .models import (
    BudgetPlan, BudgetPlanLine, CapexProject, Contract, ContractPayment, DocLink, OpexItem, PaymentDocument, Proposal,
    ProposalOpex, QuoteRequest, RenovationProject,
)

CHUNK = 5000
_INFO, _PROPOSAL, _QUOTE, _APPROVE = ("info", "Thông tin"), ("proposal", "Tờ trình"), ("quote", "Báo giá"), ("approve", "Duyệt dự án")
_TAIL = (("contract", "Hợp đồng"), ("schedule", "Đợt thanh toán"), ("payment", "Thanh toán"), ("docs", "Hồ sơ"), ("done", "Hoàn tất"))
STEPS = {"opex": (_INFO, _PROPOSAL) + _TAIL, "capex": (_INFO, _QUOTE, _PROPOSAL, _APPROVE) + _TAIL}
REQUIRED = {"approve", "contract", "schedule", "payment", "done"}
TERMINAL = {"opex": {"stopped": "Đã ngừng", "renewed": "Đã gia hạn"}, "capex": {"closed": "Đã đóng"}}
PROPOSAL_LABELS = {"draft": "Nháp", "submitted": "Đã trình", "approved": "Đã duyệt", "rejected": "Không duyệt"}


def _opt(done: bool, note: Optional[str] = None) -> Tuple[str, Optional[str]]:
    return ("done", note) if done else ("optional", note)


def _reached(c: Dict[str, Any]) -> bool:
    return reached(c["status"], (p["status"] for p in c["payments"]))


def contract_step(c: Dict[str, Any]) -> Dict[str, Any]:
    """The one next step of a contract: c = {code, status, versions, payments: [{id, seq, status}]}. `label` never carries the
    contract code (the caller shows it: `code`). A step about one instalment also carries `paymentId` and `seq`."""
    extra: Dict[str, Any] = {}
    behind = _reached(c)    # contract stage done: go on with the instalments
    if not behind and c["status"] in ("draft", "negotiating"):
        key, label, role = ("finalize", "Chốt bản", "approver") if c["versions"] else ("upload", "Tải bản v1", "editor")
    elif not behind and c["status"] == "final":
        key, label, role = "sign", "Tải bản ký", "approver"
    elif not c["payments"]:
        key, label, role = "schedule", "Khai đợt thanh toán", "editor"
    else:
        p = next((p for p in sorted(c["payments"], key=lambda p: p["seq"]) if p["status"] != "paid"), None)
        if p is None:
            key, label, role = "done", "Hoàn tất", None
        else:
            extra = {"paymentId": p.get("id"), "seq": p["seq"]}
            key, label, role = ("pay", f"Ghi nhận thanh toán đợt {p['seq']}", "approver") if p["status"] == "submitted" \
                else ("submit", f"Nộp hồ sơ đợt {p['seq']}", "editor")
    return {"key": key, "label": label, "action": "ct-goto" if role else None, "role": role, "code": c["code"], **extra}


def contract_facts(db: Session, rows: Iterable[Any]) -> Dict[int, Dict[str, Any]]:
    """{contract id: facts for contract_step}; rows expose id / code / status / current_version_no. One query per chunk."""
    out = {r.id: {"code": r.code, "status": r.status, "versions": r.current_version_no, "payments": []} for r in rows}
    for ids in _in(out):
        for cid, pid, seq, st in db.query(ContractPayment.contract_id, ContractPayment.id, ContractPayment.seq, ContractPayment.status).filter(
                ContractPayment.contract_id.in_(ids)).order_by(ContractPayment.contract_id, ContractPayment.seq):
            out[cid]["payments"].append({"id": pid, "seq": seq, "status": st})
    return out


def _next_of(s: Dict[str, Any]) -> Dict[str, Any]:
    """Contract step as the wizard's "next" action: the label names the contract (wording kept from before: no dot after Final / sign)."""
    return {**s, "label": f"{s['label']}{' ' if s['key'] in ('finalize', 'sign') else ' · '}{s['code']}"}


def _next(kind: str, current: Optional[str], f: Dict[str, Any], finished: bool) -> Optional[Dict[str, Any]]:
    cts = sorted(f.get("contracts") or [], key=lambda c: c["id"])
    if finished:
        if not f.get("inheritedFrom"):      # paid instalments without documents, in the line's own contracts
            for c in cts:
                p = next((p for p in sorted(c["payments"], key=lambda p: p["seq"]) if p["status"] == "paid" and p.get("docsMissing")), None)
                if p:
                    return {"label": f"Liên kết hồ sơ chứng từ đợt {p['seq']} · {c['code']}", "action": "ct-goto", "code": c["code"],
                            "role": "editor", "paymentId": p.get("id"), "seq": p["seq"]}
        if kind == "opex" and f.get("status") == "active" and f.get("cycle") != "one_time" and f.get("daysLeft") is not None \
                and f["daysLeft"] <= f.get("reminderDays", 0):
            return {"label": "Gia hạn", "action": "renew", "code": None, "role": "editor"}
        return None
    if current == "proposal":
        pl = f.get("proposalList") or []    # a proposal already in flight is opened, not duplicated
        for status, verb, role in (("submitted", "Duyệt", "approver"), ("draft", "Hoàn tất", "editor")):
            t = next((t for t in pl if t["status"] == status), None)
            if t:
                return {"label": f"{verb} tờ trình {t['code']}", "action": "pp-open", "code": t["code"], "role": role}
        return {"label": "Soạn tờ trình", "action": "pp-new", "code": None, "role": "editor"}
    if current == "quote":
        return {"label": "Mở trang báo giá", "action": "qt-goto", "code": None, "role": "editor"}
    if current == "approve":
        return {"label": "Duyệt dự án", "action": "cpx-approve", "code": None, "role": "approver"}
    if current == "contract":
        todo = next((c for c in cts if not _reached(c)), None)
        if todo is None:
            return {"label": "Tạo hợp đồng", "action": "ct-new", "code": None, "role": "editor"}
        return _next_of(contract_step(todo))
    if current == "schedule":
        c = next((c for c in cts if not c["payments"]), None)
        if c:
            return _next_of(contract_step(c))
    if current == "payment":
        for c in cts:
            s = contract_step(c)
            if s["key"] in ("submit", "pay"):
                return _next_of(s)
    return None


def steps(kind: str, f: Dict[str, Any]) -> Dict[str, Any]:
    cts = f.get("contracts") or []
    inherited = f.get("inheritedFrom") or (None if cts else f.get("inheritedContract"))
    pays = [p for c in cts for p in c["payments"]]
    props, quotes = f.get("proposals") or [], f.get("quotes") or []
    st: Dict[str, Tuple[str, Optional[str]]] = {"info": ("done", None)}
    pnote = "Đang trình" if {"draft", "submitted"} & set(props) and "approved" not in props else None
    st["proposal"] = _opt("approved" in props, pnote)
    st["quote"] = _opt(bool({"selected", "closed"} & set(quotes)))
    # Money thresholds (D7): a step becomes required from a budget (after VAT); a line with its own contract only gets a warning.
    th, budget = f.get("thresholds") or {}, f.get("budget") or 0
    covered = bool(f.get("inheritedContract")) and not f.get("inheritedFrom")    # Capex-generated Opex: the project's proposal covers it
    over = {k for k in ("proposal", "quote") if th.get(k) and budget >= th[k] and st[k][0] == "optional" and not covered}
    # a line already past the step (own contract, approved / running Capex) is only warned, never pulled back
    own = (bool(cts) and not f.get("inheritedFrom")) or f.get("status") in ("approved", "in_progress") and kind == "capex"
    for k in over:
        note = pnote if k == "proposal" else None
        st[k] = ("warn", note or ("Chưa có tờ trình được duyệt" if k == "proposal" else "Chưa có báo giá được chọn")) if own else ("todo", note)
    required = REQUIRED | (set() if own else over)
    st["approve"] = ("done", None) if f.get("status") in ("approved", "in_progress", "closed") else ("todo", None)
    if inherited and not cts:
        note = f"Hợp đồng ở {inherited}"
        st.update({k: ("optional", note) for k in ("contract", "schedule", "payment", "docs")})
    else:
        pay_done = bool(pays) and all(p["status"] == "paid" for p in pays)
        st["contract"] = ("done" if cts and all(_reached(c) for c in cts) else "todo", None)
        st["schedule"] = ("done" if cts and pays and all(c["payments"] for c in cts) else "todo", None)
        st["payment"] = ("done" if pay_done else "todo", None)
        missing = sum(1 for p in pays if p["status"] == "paid" and p.get("docsMissing"))
        st["docs"] = (("warn", f"Thiếu chứng từ ở {missing} đợt") if missing else ("done", None)) if pay_done else ("todo", None)
        if inherited:    # contracts of an earlier renewal in the chain
            for k in ("contract", "schedule", "payment", "docs"):
                st[k] = (st[k][0], " · ".join(x for x in (st[k][1], f"Hợp đồng ở {inherited}") if x))
    labels = STEPS[kind]
    blocking = [k for k, _ in labels if k in required and k != "done" and st[k][0] not in ("done", "warn", "optional")]
    terminal = TERMINAL[kind].get(f.get("status"))
    current = None if terminal else (blocking[0] if blocking else None)
    finished = not blocking and not terminal
    st["done"] = ("done", None) if not blocking else ("todo", None)
    keys = [k for k, _ in labels]
    if current:    # one-way bar (D11): data already present after the current step is not shown as done; optional stays
        for k in keys[keys.index(current) + 1:]:
            if st[k][0] in ("done", "warn"):
                st[k] = ("todo", None)
    if terminal:    # closed line (renewed / stopped / closed): no open step is shown
        st = {k: ("done" if v[0] == "todo" else v[0], v[1]) for k, v in st.items()}
    out = [{"key": k, "label": lbl, "state": "current" if k == current else st[k][0], "note": st[k][1]} for k, lbl in labels]
    note = None
    budget, scheduled = f.get("budget") or 0, f.get("scheduled") or 0
    if finished and not inherited and budget > 0 and scheduled < budget:
        note = f"Lịch thanh toán mới phủ {round(scheduled * 100 / budget)}% ngân sách"
    label = terminal or (dict(labels)[current] if current else "Hoàn tất")
    return {"steps": out, "current": current, "index": keys.index(current) + 1 if current else None, "total": len(keys),
            "label": label, "terminal": bool(terminal), "next": None if terminal else _next(kind, current, f, finished), "note": note}


def step_key(w: Dict[str, Any]) -> Optional[str]:
    """Bucket of a line in the lists / overview: its current step, "done" when finished, None when stopped / closed."""
    return w["current"] or ("done" if w["label"] == "Hoàn tất" else None)


def short(w: Dict[str, Any]) -> Dict[str, Any]:
    return {"key": step_key(w), "label": w["label"], "index": w["index"], "total": w["total"], "next": w["next"]}


def _in(ids: Iterable[int]):
    ids = sorted(set(ids))
    return [ids[i:i + CHUNK] for i in range(0, len(ids), CHUNK)]


def for_lines(db: Session, opex_ids: Iterable[int] = (), capex_ids: Iterable[int] = (),
              facts: Optional[Dict[Tuple[str, int], Dict[str, Any]]] = None) -> Dict[Tuple[str, int], Dict[str, Any]]:
    """{(kind, id): steps(...)}; a fixed number of queries per chunk of 5.000 lines. `facts` (optional dict) receives the raw
    facts of each line (budget, contracts with instalments) so a caller needing both does not read them twice."""
    out: Dict[Tuple[str, int], Dict[str, Any]] = {}
    o_chunks, c_chunks = _in(opex_ids), _in(capex_ids)
    for i in range(max(len(o_chunks), len(c_chunks))):
        out.update(_chunk(db, o_chunks[i] if i < len(o_chunks) else [], c_chunks[i] if i < len(c_chunks) else [], facts))
    return out


CHAIN_DEPTH = 5


def _ancestors(db: Session, opex_rows: Dict[int, Any]) -> Dict[int, Tuple[str, Optional[int]]]:
    """{id: (code, renewed_from_id)} of the renewal ancestors (up to CHAIN_DEPTH levels), one query per level for the whole batch."""
    anc: Dict[int, Tuple[str, Optional[int]]] = {}
    todo = {r.renewed_from_id for r in opex_rows.values() if r.renewed_from_id}
    for _ in range(CHAIN_DEPTH):
        if not todo:
            break
        rows = db.query(OpexItem.id, OpexItem.code, OpexItem.renewed_from_id).filter(OpexItem.id.in_(todo)).all()
        anc.update({i: (c, p) for i, c, p in rows})
        todo = {p for _, _, p in rows if p and p not in anc}
    return anc


def _chunk(db: Session, opex_ids: List[int], capex_ids: List[int], keep: Optional[Dict[Tuple[str, int], Dict[str, Any]]] = None) -> Dict[Tuple[str, int], Dict[str, Any]]:
    o_ids, c_ids = set(opex_ids), set(capex_ids)
    today, cfg = fiscal.today_vn(), spend_settings.load(db)
    reminder, thresholds = max(cfg.reminder_days or [0]), {"proposal": cfg.proposal_required_from, "quote": cfg.quote_required_from}
    facts: Dict[Tuple[str, int], Dict[str, Any]] = {}
    opex_rows = {}
    if o_ids:
        for r in db.query(OpexItem.id, OpexItem.status, OpexItem.renewed_from_id, OpexItem.capex_project_id, OpexItem.end_date,
                          OpexItem.billing_cycle).filter(OpexItem.id.in_(o_ids)):
            opex_rows[r.id] = r
            facts[("opex", r.id)] = {"status": r.status, "reminderDays": reminder, "cycle": r.billing_cycle,
                                     "daysLeft": (r.end_date - today).days if r.end_date else None}
    if c_ids:
        for i, status in db.query(CapexProject.id, CapexProject.status).filter(CapexProject.id.in_(c_ids)):
            facts[("capex", i)] = {"status": status}
    for key, b in execution.budgets(db, opex_ids=[i for k, i in facts if k == "opex"], capex_ids=[i for k, i in facts if k == "capex"]).items():
        if key in facts:
            facts[key].update(budget=b, thresholds=thresholds, scheduled=0, proposals=[], proposalList=[], quotes=[], contracts=[], inheritedContract=None, inheritedFrom=None)
    anc = _ancestors(db, opex_rows)
    # contracts + instalments of the lines and of their renewal ancestors
    own: Dict[Tuple[str, int], List[Dict[str, Any]]] = {}
    by_id: Dict[int, Dict[str, Any]] = {}
    if facts:
        for r in db.query(Contract.id, Contract.code, Contract.status, Contract.current_version_no, Contract.opex_id, Contract.capex_project_id).filter(
                Contract.opex_id.in_((o_ids | set(anc)) or {0}) | Contract.capex_project_id.in_((c_ids | {r.capex_project_id for r in opex_rows.values() if r.capex_project_id}) or {0})).order_by(Contract.id):
            c = {"id": r.id, "code": r.code, "status": r.status, "versions": r.current_version_no, "payments": [], "amount": 0}
            by_id[r.id] = c
            own.setdefault(("opex", r.opex_id) if r.opex_id else ("capex", r.capex_project_id), []).append(c)
    paid_ids = set()
    if by_id:
        pay_rows = db.query(ContractPayment.id, ContractPayment.contract_id, ContractPayment.seq, ContractPayment.status,
                            ContractPayment.amount).filter(ContractPayment.contract_id.in_(by_id)).order_by(ContractPayment.contract_id, ContractPayment.seq).all()
        for pid, cid, seq, status, amount in pay_rows:
            by_id[cid]["payments"].append({"id": pid, "seq": seq, "status": status, "docsMissing": 0})
            by_id[cid]["amount"] += int(amount or 0)
            if status == "paid":
                paid_ids.add(pid)
    if paid_ids:
        linked = {p for (p,) in db.query(DocLink.payment_id).filter(DocLink.payment_id.in_(paid_ids))}
        req = {p: (n, u) for p, n, u in db.query(
            PaymentDocument.payment_id, func.count(PaymentDocument.id), func.sum(case((PaymentDocument.done.is_(False), 1), else_=0)))
            .filter(PaymentDocument.payment_id.in_(paid_ids), PaymentDocument.required.is_(True)).group_by(PaymentDocument.payment_id)}
        for c in by_id.values():
            for p in c["payments"]:
                if p["id"] in paid_ids and p["id"] not in linked:
                    n, undone = req.get(p["id"], (0, 0))
                    p["docsMissing"] = int(undone or 0) if n else 1
    for key, f in facts.items():
        f["contracts"] = own.get(key, [])
        f["scheduled"] = sum(c["amount"] for c in f["contracts"])
    # proposals / quotes
    if o_ids:
        for oid, status, code in db.query(ProposalOpex.opex_id, Proposal.status, Proposal.code).join(Proposal, Proposal.id == ProposalOpex.proposal_id).filter(ProposalOpex.opex_id.in_(o_ids)):
            facts[("opex", oid)]["proposals"].append(status)
            facts[("opex", oid)]["proposalList"].append({"code": code, "status": status})
        for oid, status in db.query(QuoteRequest.opex_id, QuoteRequest.status).filter(QuoteRequest.opex_id.in_(o_ids)):
            facts[("opex", oid)]["quotes"].append(status)
    if c_ids:
        for cid, status, code in db.query(Proposal.capex_project_id, Proposal.status, Proposal.code).filter(Proposal.capex_project_id.in_(c_ids)):
            facts[("capex", cid)]["proposals"].append(status)
            facts[("capex", cid)]["proposalList"].append({"code": code, "status": status})
        for cid, status in db.query(QuoteRequest.capex_project_id, QuoteRequest.status).filter(QuoteRequest.capex_project_id.in_(c_ids)):
            facts[("capex", cid)]["quotes"].append(status)
    _inherit(db, facts, opex_rows, anc, own)
    if keep is not None:
        keep.update(facts)
    return {k: steps(k[0], f) for k, f in facts.items()}


def _inherit(db: Session, facts: Dict[Tuple[str, int], Dict[str, Any]], opex_rows: Dict[int, Any],
             anc: Dict[int, Tuple[str, Optional[int]]], own: Dict[Tuple[str, int], List[Dict[str, Any]]]) -> None:
    """An Opex with no contract of its own borrows the contracts of the nearest renewal ancestor that has some (inheritedFrom);
    else, if its Capex project has contracts, only the code is noted (inheritedContract, steps optional)."""
    need_capex = []
    for i, r in opex_rows.items():
        f = facts[("opex", i)]
        if f["contracts"]:
            continue
        p = r.renewed_from_id
        for _ in range(CHAIN_DEPTH):
            if p is None or p not in anc:
                break
            if own.get(("opex", p)):
                f["contracts"], f["inheritedFrom"] = own[("opex", p)], anc[p][0]
                break
            p = anc[p][1]
        if not f["inheritedFrom"] and r.capex_project_id:
            need_capex.append(r)
    src_c = {r.capex_project_id for r in need_capex if ("capex", r.capex_project_id) in own}
    codes_c = dict(db.query(CapexProject.id, CapexProject.code).filter(CapexProject.id.in_(src_c))) if src_c else {}
    for r in need_capex:
        facts[("opex", r.id)]["inheritedContract"] = codes_c.get(r.capex_project_id)


def refs(db: Session, kind: str, row: Any) -> Dict[str, Any]:
    """Cross references of one line: tờ trình, báo giá, dự án (Capex), dòng kế hoạch năm sau."""
    if kind == "opex":
        prop = db.query(Proposal).join(ProposalOpex, ProposalOpex.proposal_id == Proposal.id).filter(ProposalOpex.opex_id == row.id)
        quote = db.query(QuoteRequest).filter(QuoteRequest.opex_id == row.id)
        match = (BudgetPlanLine.source.in_(("renewal", "committed")) & (BudgetPlanLine.source_id == row.id))
    else:
        prop = db.query(Proposal).filter(Proposal.capex_project_id == row.id)
        quote = db.query(QuoteRequest).filter(QuoteRequest.capex_project_id == row.id)
        match = (BudgetPlanLine.source == "capex") & (BudgetPlanLine.source_id == row.id)
    lines = (db.query(BudgetPlan.fiscal_year, BudgetPlan.version, BudgetPlan.status, BudgetPlanLine.title, BudgetPlanLine.applied_code)
             .join(BudgetPlan, BudgetPlan.id == BudgetPlanLine.plan_id)
             .filter((BudgetPlanLine.applied_code == row.code) | match).order_by(BudgetPlan.fiscal_year, BudgetPlan.version, BudgetPlanLine.id))
    projects = (db.query(RenovationProject.code, RenovationProject.name).filter(RenovationProject.capex_project_id == row.id).order_by(RenovationProject.id).all()
                if kind == "capex" else [])
    return {
        "proposals": [{"code": p.code, "status": p.status, "statusLabel": PROPOSAL_LABELS[p.status], "imported": bool(p.imported)}
                      for p in prop.order_by(Proposal.id)],
        "quotes": [{"code": q.code, "title": q.title, "status": q.status} for q in quote.order_by(QuoteRequest.id)],
        "projects": [{"code": c, "name": n} for c, n in projects],
        "planLines": [{"fiscalYear": y, "version": v, "planStatus": s, "title": t, "applied": a == row.code} for y, v, s, t, a in lines],
    }


def filter_ids(rows: Iterable[Tuple[Any, ...]], flows: Dict[Tuple[str, int], Dict[str, Any]], kind: str, step: str) -> List[Tuple[Any, ...]]:
    """Keep the rows (first column = line id) whose step bucket is `step`."""
    return [r for r in rows if (kind, r[0]) in flows and step_key(flows[(kind, r[0])]) == step]


def summary(db: Session, fy: Optional[int] = None) -> Dict[str, List[Dict[str, Any]]]:
    """{opex|capex: [{key, label, count}]}: open lines per current step. Required steps are always listed, even with 0; proposal /
    quote (Capex) are listed while their threshold is > 0 (even with 0), else only when a line is on them."""
    oq = db.query(OpexItem.id).filter(OpexItem.status.in_(("planned", "active")))
    cq = db.query(CapexProject.id).filter(CapexProject.status != "closed")
    if fy:
        oq, cq = oq.filter(OpexItem.fiscal_year == fy), cq.filter(CapexProject.fiscal_year == fy)
    flows = for_lines(db, [i for (i,) in oq], [i for (i,) in cq])
    cfg = spend_settings.load(db)
    shown = {"proposal": cfg.proposal_required_from > 0, "quote": cfg.quote_required_from > 0}
    out = {}
    for kind in ("opex", "capex"):
        counts: Dict[Optional[str], int] = {}
        for (k, _), w in flows.items():
            if k == kind:
                counts[step_key(w)] = counts.get(step_key(w), 0) + 1
        out[kind] = [{"key": k, "label": lbl, "count": counts.get(k, 0)} for k, lbl in STEPS[kind]
                     if k in REQUIRED or shown.get(k) or counts.get(k)]
    return out
