"""Hồ sơ khoản chi: the whole chain of one Opex item / Capex project (line -> proposal -> quote -> contract -> instalments -> documents).

One source for the workspace page. Facts come from `workflow.for_lines` (read once), states from its steps (no second rule),
so the number of queries does not depend on how many contracts / instalments the line has."""
from typing import Any, Dict, List, Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

from . import execution, fiscal, payments, workflow
from .models import Contract, ContractPayment, DocBundle, DocLink, PaymentDocument, QuoteRequest, SpendVendor

# workflow step that owns each block; payments follow "schedule" until the schedule is filled, then "payment"
_STEP = {"proposal": "proposal", "quote": "quote", "contract": "contract", "docs": "docs"}
# which block the wizard's current step belongs to
_OWNER = {"approve": "line", "proposal": "proposal", "quote": "quote", "contract": "contract", "schedule": "payments", "payment": "payments"}


def _step(w: Dict[str, Any], key: str) -> Dict[str, Any]:
    """The workflow step a block reports (state + note); no second rule."""
    st = {s["key"]: s for s in w["steps"]}
    if key == "payments":
        return st["schedule"] if st["schedule"]["state"] != "done" else st["payment"]
    if key == "line":    # Capex: the approval step; Opex has no such step, so "info"
        return st.get("approve") or st["info"]
    return st.get(_STEP[key]) or {"state": "optional", "note": None}


def _owner_block(w: Dict[str, Any]) -> Optional[str]:
    if w["current"]:
        return _OWNER.get(w["current"])
    n = w["next"]
    return None if not n else ("line" if n["action"] == "renew" else "docs")


def build(db: Session, kind: str, item: Any) -> Dict[str, Any]:
    facts: Dict[Any, Any] = {}
    w = workflow.for_lines(db, **{f"{kind}_ids": [item.id]}, facts=facts)[(kind, item.id)]
    f = facts[(kind, item.id)]
    cts = sorted(f["contracts"], key=lambda c: c["id"])
    inh = f["inheritedFrom"]    # contracts of a renewal ancestor: they belong to that line, so its budget / code apply
    rows = {c.id: c for c in db.query(Contract).filter(Contract.id.in_([c["id"] for c in cts] or [0]))}
    budgets = execution.budgets(db, {r.opex_id for r in rows.values() if r.opex_id},
                                {r.capex_project_id for r in rows.values() if not r.opex_id and r.capex_project_id})
    pays = ({p.id: p for p in db.query(ContractPayment).filter(ContractPayment.contract_id.in_(rows)).order_by(ContractPayment.contract_id, ContractPayment.seq)}
            if rows else {})
    missing: Dict[int, List[str]] = {}
    for pid, name in (db.query(PaymentDocument.payment_id, PaymentDocument.name).filter(
            PaymentDocument.payment_id.in_(pays), PaymentDocument.required.is_(True), PaymentDocument.done.is_(False))
            .order_by(PaymentDocument.sort_order, PaymentDocument.id) if pays else []):
        missing.setdefault(pid, []).append(name)
    today = fiscal.today_vn()
    contract_items, pay_items = [], []
    for c in cts:
        row = rows[c["id"]]
        key = ("opex", row.opex_id) if row.opex_id else ("capex", row.capex_project_id)
        link = {"linkKind": key[0], "linkCode": inh if inh and key[0] == "opex" and key[1] != item.id else item.code}
        value, overridden, _ = payments.contract_value_info(row, budgets.get(key), link)
        step = workflow.contract_step(c)
        contract_items.append({"code": c["code"], "title": row.title, "status": c["status"], "value": value, "valueOverridden": overridden,
                               "step": {"key": step["key"], "label": step["label"]}})
        reached = payments.reached(c["status"], (p["status"] for p in c["payments"]))
        for p in (p for p in pays.values() if p.contract_id == c["id"]):
            pay_items.append({"contractCode": c["code"], "id": p.id, "seq": p.seq, "title": p.title, "amount": p.amount,
                              "dueDate": p.due_date.isoformat() if p.due_date else None, "status": p.status,
                              "statusLabel": payments.STATUS_LABELS[p.status], **payments.tone(p, today),
                              "requiredMissing": missing.get(p.id, []), "reached": reached})
    # bundles linked to the line, to one of its contracts or to one of their instalments
    conds = [DocLink.contract_id.in_(rows or {0}), DocLink.payment_id.in_(pays or {0}),
             DocLink.opex_id == item.id if kind == "opex" else DocLink.capex_project_id == item.id]
    docs = [{"code": b.code, "title": b.title, "status": b.status} for b in
            db.query(DocBundle).filter(DocBundle.id.in_(db.query(DocLink.bundle_id).filter(or_(*conds)))).order_by(DocBundle.code)]
    # proposals come from the workflow facts; quote codes need their own read (facts keep statuses only)
    qcol = QuoteRequest.opex_id if kind == "opex" else QuoteRequest.capex_project_id
    quotes = [{"code": c, "status": s} for c, s in db.query(QuoteRequest.code, QuoteRequest.status).filter(qcol == item.id).order_by(QuoteRequest.id)]
    items = {"proposal": [{"code": p["code"], "status": p["status"], "statusLabel": workflow.PROPOSAL_LABELS[p["status"]]}
                          for p in sorted(f["proposalList"], key=lambda p: p["code"])],
             "quote": quotes, "contract": contract_items, "payments": pay_items, "docs": docs}
    owner = _owner_block(w)
    blocks = []
    for key, label in (("line", "Dòng ngân sách"), ("proposal", "Tờ trình"), ("quote", "Báo giá"), ("contract", "Hợp đồng"),
                       ("payments", "Đợt thanh toán"), ("docs", "Hồ sơ chứng từ")):
        s = _step(w, key)
        block = {"key": key, "label": label, "state": s["state"], "note": s["note"], "next": w["next"] if key == owner else None}
        if key == "line":
            block["summary"] = {"budget": f["budget"], "status": item.status, "contracts": 0 if inh else len(cts), "scheduled": f["scheduled"]}
        else:
            block["items"] = items[key]
        if key in ("contract", "payments", "docs"):
            block["inheritedFrom"] = inh
        blocks.append(block)
    head = ({"title": item.title, "owner": item.owner_name,
             "vendor": db.query(SpendVendor.name).filter(SpendVendor.id == item.vendor_id).scalar()} if kind == "opex"
            else {"title": item.name, "owner": item.owner_name, "vendor": None})
    return {"kind": kind, "code": item.code, "status": item.status, "fiscalYear": item.fiscal_year, "budget": f["budget"],
            **head, "inheritedFrom": inh, "inheritedContract": f["inheritedContract"], "workflow": w, "blocks": blocks}
