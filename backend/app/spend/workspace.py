"""Hồ sơ khoản chi: the whole chain of one Opex item / Capex project (line -> proposal -> quote -> contract -> instalments -> documents).

One source for the workspace page. Facts come from `workflow.for_lines` (read once), states from its steps (no second rule),
so the number of queries does not depend on how many contracts / instalments the line has."""
from typing import Any, Dict, List, Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

from . import fiscal, payments, workflow
from .models import Contract, ContractPayment, DocBundle, DocLink, PaymentDocument, SpendVendor

# workflow step that owns each block; payments follow "schedule" until the schedule is filled, then "payment"
_STEP = {"line": "info", "proposal": "proposal", "quote": "quote", "contract": "contract", "docs": "docs"}
# main action of a block when the wizard's next step is elsewhere: plain navigation to the existing page / frame
_NAV = {"line": ("Mở khoản chi", "line-open"), "proposal": ("Mở tờ trình", "pp-goto"), "quote": ("Mở trang báo giá", "qt-goto"),
        "contract": ("Mở hợp đồng", "ct-goto"), "payments": ("Mở đợt thanh toán", "ct-goto"), "docs": ("Mở hồ sơ chứng từ", "docs-goto")}
# which block the wizard's current step belongs to
_OWNER = {"approve": "line", "proposal": "proposal", "quote": "quote", "contract": "contract", "schedule": "payments", "payment": "payments"}


def _state(w: Dict[str, Any], key: str) -> str:
    st = {s["key"]: s["state"] for s in w["steps"]}
    if key == "payments":
        return st["schedule"] if st["schedule"] != "done" else st["payment"]
    return st.get(_STEP[key], "optional")


def _owner_block(w: Dict[str, Any]) -> Optional[str]:
    if w["current"]:
        return _OWNER.get(w["current"])
    n = w["next"]
    return None if not n else ("line" if n["action"] == "renew" else "docs")


def build(db: Session, kind: str, item: Any) -> Dict[str, Any]:
    facts: Dict[Any, Any] = {}
    w = workflow.for_lines(db, **{f"{kind}_ids": [item.id]}, facts=facts)[(kind, item.id)]
    f, refs = facts[(kind, item.id)], workflow.refs(db, kind, item)
    cts = sorted(f["contracts"], key=lambda c: c["id"])
    rows = {c.id: c for c in db.query(Contract).filter(Contract.id.in_([c["id"] for c in cts] or [0]))}
    pays = ({p.id: p for p in db.query(ContractPayment).filter(ContractPayment.contract_id.in_(rows)).order_by(ContractPayment.contract_id, ContractPayment.seq)}
            if rows else {})
    missing: Dict[int, List[str]] = {}
    for pid, name in (db.query(PaymentDocument.payment_id, PaymentDocument.name).filter(
            PaymentDocument.payment_id.in_(pays), PaymentDocument.required.is_(True), PaymentDocument.done.is_(False))
            .order_by(PaymentDocument.sort_order, PaymentDocument.id) if pays else []):
        missing.setdefault(pid, []).append(name)
    today = fiscal.today_vn()
    link = {"linkKind": kind, "linkCode": item.code}
    contract_items, pay_items = [], []
    for c in cts:
        row = rows[c["id"]]
        value, overridden, _ = payments.contract_value_info(row, f["budget"], link)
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

    first = cts[0]["code"] if cts else None
    items = {"proposal": [{"code": p["code"], "status": p["status"], "statusLabel": p["statusLabel"]} for p in refs["proposals"]],
             "quote": [{"code": q["code"], "status": q["status"]} for q in refs["quotes"]],
             "contract": contract_items, "payments": pay_items, "docs": docs}
    owner = _owner_block(w)
    blocks = []
    for key, label in (("line", "Dòng ngân sách"), ("proposal", "Tờ trình"), ("quote", "Báo giá"), ("contract", "Hợp đồng"),
                       ("payments", "Đợt thanh toán"), ("docs", "Hồ sơ chứng từ")):
        nav_label, nav = _NAV[key]
        action = {"label": nav_label, "nav": nav, "code": first if key in ("contract", "payments") else None}
        n = w["next"]
        if n and key == owner:     # the wizard's own next step wins over plain navigation
            action = {"label": n["label"], "nav": n["action"], "code": n.get("code")}
            if n.get("paymentId"):
                action["paymentId"] = n["paymentId"]
        block = {"key": key, "label": label, "state": _state(w, key), "action": action}
        if key == "line":
            block["summary"] = {"budget": f["budget"], "status": item.status, "contracts": len(cts), "scheduled": f["scheduled"]}
        else:
            block["items"] = items[key]
        blocks.append(block)
    head = ({"title": item.title, "owner": item.owner_name,
             "vendor": db.query(SpendVendor.name).filter(SpendVendor.id == item.vendor_id).scalar()} if kind == "opex"
            else {"title": item.name, "owner": item.owner_name, "vendor": None})
    return {"kind": kind, "code": item.code, "status": item.status, "fiscalYear": item.fiscal_year, "budget": f["budget"],
            **head, "workflow": w, "blocks": blocks}
