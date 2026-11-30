"""Tờ trình .docx của Kế hoạch mua sắm: fill a copy of the newest uploaded template (kind A / B) from `dossier.build`. No AI, nothing stored."""
from typing import Any, Dict, List

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..spend import files, fiscal, proposal_doc, service
from ..spend.models import BudgetPlan, ProposalTemplate, SpendFile
from . import dossier


def _content(d: Dict[str, Any], sections: List[Dict[str, Any]]) -> Dict[str, Any]:
    items, m = d["items"], service.money_vn
    net, gross = sum(i["amountNet"] for i in items), d["totals"]["total"]
    quote = sum(1 for i in items for l in i["lines"] if l["priceNote"])
    intro = (f"Kính trình phê duyệt kế hoạch mua sắm năm {d['plan']['fiscalYear']} ({d['plan']['code']}): {len(items)} hạng mục, "
             f"tổng dự toán {m(net)} trước VAT, {m(gross)} sau VAT; {quote} dòng cần báo giá.")
    free = [s for s in sections if s["kind"] == "editable"]
    cost = next((s for s in free if not s["appendix"] and proposal_doc._COST.search(s["heading"])), None)
    why = next((s for s in free if s is not cost), None)
    out: Dict[int, List[Dict[str, Any]]] = {}
    if cost:
        rows = [["Hạng mục", "Số dòng", "Trước VAT", "Sau VAT"]]
        rows += [[i["title"], str(len(i["lines"])), m(i["amountNet"]), m(i["amountGross"])] for i in items]
        rows.append(["Tổng cộng", str(sum(len(i["lines"]) for i in items)), m(net), m(gross)])
        out[cost["index"]] = [{"type": "table", "rows": rows}]
    if why and items:
        out[why["index"]] = [{"type": "bullet", "text": f"{i['title']}: " + " ".join((x.rstrip(".") + ".") for x in i["why"][:3])
                              if i["why"] else i["title"] + "."} for i in items]
    return {"intro": intro, "sections": out}


def build_docx(db: Session, plan: BudgetPlan, kind: str) -> bytes:
    t = db.query(ProposalTemplate).filter_by(kind=kind, active=True).order_by(ProposalTemplate.id.desc()).first()
    if t is None:
        raise HTTPException(404, f"Chưa có mẫu tờ trình loại {kind} — tải lên ở Chi phí → Tờ trình.")
    try:
        data = files.path_of(db.get(SpendFile, t.file_id)).read_bytes()
    except OSError as exc:
        raise HTTPException(404, "File mẫu không còn trên volume lưu trữ — tải mẫu lên lại.") from exc
    d = dossier.build(db, plan)
    header = proposal_doc.header_for(f"Kế hoạch mua sắm năm {plan.fiscal_year} ({d['plan']['code']})", None,
                                     proposal_doc.recipients_of(db, kind), fiscal.today_vn())
    try:
        return proposal_doc.fill(data, header, proposal_doc.recipients_of(db, kind), _content(d, proposal_doc.outline(data)["sections"]), [])
    except proposal_doc.TemplateError as exc:
        raise HTTPException(422, str(exc)) from exc
