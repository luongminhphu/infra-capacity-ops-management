"""Tờ trình .docx của Kế hoạch mua sắm: fill a copy of the newest uploaded template (kind A / B) from `dossier.build`. No AI, nothing stored."""
from typing import Any, Dict, List

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..shared.blobstore import BlobError, BlobNotFound, safe_error
from ..spend import files, fiscal, proposal_doc, service
from ..spend.models import BudgetPlan, ProposalTemplate, SpendFile
from . import dossier


def _content(d: Dict[str, Any], sections: List[Dict[str, Any]]) -> Dict[str, Any]:
    items, m, t = d["items"], service.money_vn, d["totals"]
    net, gross = t["itemsNet"], t["itemsGross"]
    quote = sum(1 for i in items for l in i["lines"] if l["priceNote"])
    intro = (f"Kính trình phê duyệt kế hoạch mua sắm năm {d['plan']['fiscalYear']} ({d['plan']['code']}): {len(items)} hạng mục, "
             f"dự toán {m(net)} trước VAT ({m(gross)} sau VAT); {quote} dòng cần báo giá.")
    if t["outsideGross"]:
        intro += f" Ngoài hồ sơ này: gia hạn Opex và khoản đã ghi nhận {m(t['outsideGross'])} sau VAT."
    free = [s for s in sections if s["kind"] == "editable" and not s["appendix"]]
    cost = next((s for s in free if proposal_doc._COST.search(s["heading"])), None)
    why = next((s for s in free if s is not cost), None)
    out: Dict[int, List[Dict[str, Any]]] = {}
    rows = [["Hạng mục", "Số dòng", "Trước VAT", "Sau VAT"]]
    rows += [[i["title"], str(len(i["lines"])), m(i["amountNet"]), m(i["amountGross"])] for i in items]
    rows.append(["Tổng cộng", str(t["itemsCount"]), m(net), m(gross)])
    table = {"type": "table", "rows": rows}
    if cost:
        out[cost["index"]] = [table]
    if why and items:
        out[why["index"]] = [{"type": "bullet", "text": f"{i['title']}: " + " ".join((x.rstrip(".") + ".") for x in i["why"][:3])
                              if i["why"] else i["title"] + "."} for i in items]
        if not cost:                                   # template has no cost section: the table closes the reasons section
            out[why["index"]].append(table)
    elif not cost:
        intro += " (Mẫu không có mục chi phí — xem bảng dự toán ở trang hồ sơ.)"
    return {"intro": intro, "sections": out}


def build_docx(db: Session, plan: BudgetPlan, kind: str) -> bytes:
    t = db.query(ProposalTemplate).filter_by(kind=kind, active=True).order_by(ProposalTemplate.id.desc()).first()
    if t is None:
        raise HTTPException(404, f"Chưa có mẫu tờ trình loại {kind} — tải lên ở Chi phí → Tờ trình.")
    try:
        data = files.read_bytes(db.get(SpendFile, t.file_id))
    except BlobError as exc:
        raise HTTPException(404 if isinstance(exc, BlobNotFound) else 503, safe_error(exc)) from exc
    d = dossier.build(db, plan)
    people = proposal_doc.recipients_of(db, kind)
    header = proposal_doc.header_for(f"Kế hoạch mua sắm năm {plan.fiscal_year} ({d['plan']['code']})", None, people, fiscal.today_vn())
    try:
        return proposal_doc.fill(data, header, people, _content(d, proposal_doc.outline(data)["sections"]), [])
    except proposal_doc.TemplateError as exc:
        raise HTTPException(422, str(exc)) from exc
