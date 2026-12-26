"""Chi phí & Hợp đồng — vendor profiles, quotation requests (3 quotes), checks, comparison,
vendor evaluation form (EVALUATION FORM layout), selection.

Vendor documents use the vendor SHORT NAME (service.vendor_label) everywhere: comparison
headers, evaluation columns, conclusions, exports and tờ trình."""
import datetime as dt
import json
from dataclasses import astuple
import re
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import case, exists, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import ai_platform, dc_assets, excel_quotes
from ..database import get_db
from ..features import require_feature
from ..models import DcAsset, User
from ..pagination import paginate
from ..racks.models import DcRack
from ..spend import ai, capex, codes, files, fiscal, prices, quote_eval, quote_layout as ql, quotes as qm, service, settings as spend_settings
from ..shared.errors import bad as _bad
from ..spend.models import (
    WORKSTREAMS, CapexItem, CapexProject, Contract, EvaluationCriterion, EvaluationScore, OpexItem, QuoteRequest, Quotation,
    QuotationFinding, QuotationLine, RenovationProject, SpendAiConfig, SpendFile, SpendQuoteLayout, SpendVendor,
)
from ..spend.roles import has_role, require_spend
from ..timeutil import to_iso_utc

router = APIRouter(prefix="/api/spend", tags=["spend-quotes"], dependencies=[Depends(require_feature("spend"))])
STATUS_LABELS = {"draft": "Nháp", "comparing": "Đang so sánh", "selected": "Đã chọn NCC", "closed": "Đóng"}
STATE_LABELS = {"pending": "Chưa đọc", "extracted": "Đã đọc — chờ kiểm tra", "verified": "Đã kiểm tra", "failed": "Không đọc được"}
VENDOR_STATUS = {"active": "Đang dùng", "paused": "Tạm ngừng", "blocked": "Không hợp tác"}
MAX_LINES = 500


def _d(v: Any) -> Optional[Decimal]:
    return qm.parse_number(v)


def _iso(d) -> Optional[str]:
    return d.isoformat() if d else None


def _num(v: Optional[Decimal]) -> Optional[float]:
    return None if v is None else float(v)


# ================================================================ vendors
def _vendor_out(v: SpendVendor) -> Dict[str, Any]:
    return {"id": v.id, "name": v.name, "shortName": v.short_name, "label": service.vendor_label(v), "taxCode": v.tax_code,
            "aliases": [a for a in (v.aliases or "").splitlines() if a.strip()], "address": v.address,
            "contactName": v.contact_name, "contactEmail": v.contact_email, "contactPhone": v.contact_phone,
            "website": v.website, "tags": [t.strip() for t in (v.tags or "").split(",") if t.strip()], "notes": v.notes,
            "status": v.status or "active", "statusLabel": VENDOR_STATUS.get(v.status or "active"), "statusReason": v.status_reason,
            "active": v.active}


def _placeholder():
    """A supplier that was asked but sent nothing yet: no file, no typed line. Every other quotation counts as received."""
    return Quotation.file_id.is_(None) & ~exists().where(QuotationLine.quotation_id == Quotation.id)


def _live_devices(q):
    """DC devices in use that are not inner components (DX-9)."""
    return dc_assets.exclude_components(q.filter(DcAsset.vendor_id.isnot(None), DcAsset.removed.is_(False)))


@router.get("/vendor-profiles", summary="Danh sách hồ sơ nhà cung cấp")
def list_vendor_profiles(response: Response, offset: int = Query(default=0, ge=0), limit: int = Query(default=2000, ge=1, le=5000),
                         user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    """By name. Capped and paged (audit API-05): X-Total-Count / X-Has-More headers."""
    vendors = paginate(db.query(SpendVendor).order_by(SpendVendor.name, SpendVendor.id), response, offset, limit)
    opex = dict(db.query(OpexItem.vendor_id, func.sum(OpexItem.amount_gross)).group_by(OpexItem.vendor_id).all())
    capex = dict(db.query(CapexItem.vendor_id, func.sum(CapexItem.amount_gross)).group_by(CapexItem.vendor_id).all())
    contracts = dict(db.query(Contract.vendor_id, func.count(Contract.id)).group_by(Contract.vendor_id).all())
    quotes = dict(db.query(Quotation.vendor_id, func.count(Quotation.id)).filter(~_placeholder()).group_by(Quotation.vendor_id).all())
    won = dict(db.query(Quotation.vendor_id, func.count(Quotation.id))
               .join(QuoteRequest, QuoteRequest.selected_quotation_id == Quotation.id).group_by(Quotation.vendor_id).all())
    devices = dict(_live_devices(db.query(DcAsset.vendor_id, func.count(DcAsset.id))).group_by(DcAsset.vendor_id).all())
    return [{**_vendor_out(v), "devices": devices.get(v.id, 0), "opexTotal": int(opex.get(v.id) or 0), "capexTotal": int(capex.get(v.id) or 0),
             "contracts": contracts.get(v.id, 0), "quotes": quotes.get(v.id, 0), "won": won.get(v.id, 0)} for v in vendors]


@router.get("/vendor-profiles/{vendor_id}", summary="Hồ sơ một nhà cung cấp")
def vendor_profile(vendor_id: int, user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    v = db.get(SpendVendor, vendor_id)
    if not v:
        raise HTTPException(404, "Không tìm thấy nhà cung cấp.")
    opex = db.query(OpexItem).filter_by(vendor_id=v.id).order_by(OpexItem.end_date.desc()).limit(100).all()
    items = (db.query(CapexItem, CapexProject).join(CapexProject, CapexProject.id == CapexItem.project_id)
             .filter(CapexItem.vendor_id == v.id).order_by(CapexProject.fiscal_year.desc()).limit(100).all())
    cts = db.query(Contract).filter_by(vendor_id=v.id).order_by(Contract.id.desc()).limit(100).all()
    qs = (db.query(Quotation, QuoteRequest).join(QuoteRequest, QuoteRequest.id == Quotation.request_id)
          .filter(Quotation.vendor_id == v.id).order_by(QuoteRequest.id.desc()).limit(100).all())
    empty = {i for (i,) in db.query(Quotation.id).filter(Quotation.vendor_id == v.id, _placeholder())}
    totals = _eval_totals(db, [r.id for _, r in qs])
    devs = (_live_devices(db.query(DcAsset, DcRack.name)).filter(DcAsset.vendor_id == v.id)
            .outerjoin(DcRack, DcRack.id == DcAsset.rack_id).order_by(DcAsset.device_id, DcAsset.id))
    return {
        **_vendor_out(v),
        "deviceCount": _live_devices(db.query(func.count(DcAsset.id))).filter(DcAsset.vendor_id == v.id).scalar(),
        "devices": [{"id": a.id, "deviceId": a.device_id, "model": a.model, "serial": a.serial, "assetTag": a.asset_tag, "rackName": rack}
                    for a, rack in devs.limit(100)],
        "opex": [{"code": o.code, "title": o.title, "fiscalYear": o.fiscal_year, "status": o.status, "amountGross": o.amount_gross,
                  "endDate": _iso(o.end_date)} for o in opex],
        "capexItems": [{"projectCode": p.code, "projectName": p.name, "fiscalYear": p.fiscal_year, "description": i.description,
                        "amountGross": i.amount_gross} for i, p in items],
        "contracts": [{"code": c.code, "title": c.title, "status": c.status} for c in cts],
        "quotes": [{"code": r.code, "title": r.title, "status": r.status, "won": r.selected_quotation_id == q.id, "received": q.id not in empty,
                    "total": prices.quote_total_vnd(q), "evalTotal": _num(totals.get((r.id, q.id))),
                    "evalClass": qm.classify(totals.get((r.id, q.id)))} for q, r in qs],
    }


@router.put("/vendor-profiles/{vendor_id}", summary="Cập nhật hồ sơ nhà cung cấp")
def update_vendor_profile(vendor_id: int, request: Request, data: Dict[str, Any] = Body(...),
                          user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    v = db.get(SpendVendor, vendor_id)
    if not v:
        raise HTTPException(404, "Không tìm thấy nhà cung cấp.")
    t = service._text
    name = t(data.get("name"), "tên nhà cung cấp", 255, required=True)
    short = t(data.get("shortName"), "tên viết tắt", 64)
    if short and any(c in short for c in "\n\r\t"):
        _bad("Tên viết tắt không hợp lệ.")
    if short:
        clash = (db.query(SpendVendor).filter(func.lower(SpendVendor.short_name) == short.lower(), SpendVendor.id != v.id).first())
        if clash:
            raise HTTPException(409, f"Tên viết tắt “{short}” đang dùng cho {clash.name}.")
    status = data.get("status") or "active"
    if status not in VENDOR_STATUS:
        _bad("Trạng thái nhà cung cấp không hợp lệ.")
    if status != "active" and not str(data.get("statusReason") or "").strip():
        _bad("Ghi lý do khi tạm ngừng / không hợp tác.")
    if status != (v.status or "active") and not has_role(user, "approver"):
        raise HTTPException(403, "Đổi trạng thái nhà cung cấp cần quyền Duyệt.")
    raw_aliases = data.get("aliases") or []
    if not isinstance(raw_aliases, list):
        _bad("Tên gọi khác không hợp lệ.")
    aliases = [str(a).strip()[:255] for a in raw_aliases if str(a).strip()][:20]
    _no_name_clash(db, v, [name] + ([short] if short else []) + aliases)
    email = t(data.get("contactEmail"), "email liên hệ", 255)
    if email and not service.EMAIL_RE.match(email):
        _bad("Email liên hệ không hợp lệ.")
    before = _vendor_out(v)
    v.name, v.name_norm, v.short_name = name, service.norm_name(name), short
    v.aliases = "\n".join(aliases) or None
    v.tax_code = t(data.get("taxCode"), "mã số thuế", 32)
    v.address = t(data.get("address"), "địa chỉ", 500)
    v.contact_name = t(data.get("contactName"), "người liên hệ", 128)
    v.contact_email, v.contact_phone = email, t(data.get("contactPhone"), "điện thoại", 64)
    v.website = t(data.get("website"), "website", 255)
    v.tags = ", ".join(x.strip()[:60] for x in (data.get("tags") or []) if str(x).strip())[:500] or None
    v.notes = t(data.get("notes"), "ghi chú", 5000)
    v.status, v.status_reason = status, t(data.get("statusReason"), "lý do", 500) if status != "active" else None
    v.active = status == "active"
    service.audit(db, user, request, "spend.vendor.profile", id=v.id, before={k: before[k] for k in ("name", "shortName", "status")},
                  after={"name": name, "shortName": short, "status": status})
    service.commit_or_409(db, "Tên hoặc tên viết tắt trùng với nhà cung cấp khác.")
    return _vendor_out(v)


def _no_name_clash(db: Session, v: SpendVendor, names: List[str]) -> None:
    """Name, short name and aliases must not point at another vendor (uploads resolve vendors by them)."""
    mine = {service.norm_name(n) for n in names if n}
    for o in db.query(SpendVendor).filter(SpendVendor.id != v.id):
        theirs = {o.name_norm} | ({service.norm_name(o.short_name)} if o.short_name else set()) | \
                 {service.norm_name(a) for a in (o.aliases or "").splitlines() if a.strip()}
        hit = mine & theirs
        if hit:
            raise HTTPException(409, f"Tên “{next(iter(hit))}” đã dùng cho nhà cung cấp {o.name}.")


# ================================================================ helpers
def _request(db: Session, code: str) -> QuoteRequest:
    r = db.query(QuoteRequest).filter(QuoteRequest.code == code).first()
    if not r:
        raise HTTPException(404, f"Không tìm thấy gói báo giá {code}.")
    return r


def _quotation(db: Session, r: QuoteRequest, qid: int) -> Quotation:
    q = db.query(Quotation).filter(Quotation.id == qid, Quotation.request_id == r.id).first()
    if not q:
        raise HTTPException(404, "Không tìm thấy báo giá trong gói này.")
    return q


def _usable_vendor(v: Optional[SpendVendor]) -> None:
    if v is not None and (v.status or "active") == "blocked":
        raise HTTPException(409, f"{service.vendor_label(v)} đang ở trạng thái Không hợp tác — đổi trạng thái ở trang Nhà cung cấp nếu cần.")


def _editable(r: QuoteRequest) -> None:
    if r.status in ("selected", "closed"):
        raise HTTPException(409, "Gói đã chọn nhà cung cấp — mở lại (quyền Duyệt) để sửa.")


_fx = prices.fx


def _lines(db: Session, q: Quotation) -> List[QuotationLine]:
    return db.query(QuotationLine).filter_by(quotation_id=q.id).order_by(QuotationLine.seq).all()


def _as_qm_lines(lines: List[QuotationLine], raw: bool = False) -> List[qm.Line]:
    """raw: the lines as transcribed, before the layout changed which ones count (and how many times)."""
    return [qm.Line((l.raw_type or l.line_type) if raw else l.line_type, l.description, l.model, l.unit, _dec(l.qty),
                    _dec(l.unit_price), _dec(l.amount), _dec(l.vat_pct), _dec(l.vat_amount), None if raw else _dec(l.sets),
                    l.seq_label) for l in lines]


def _stated(q: Quotation) -> ql.Stated:
    return ql.Stated(_dec(q.stated_subtotal), _dec(q.stated_discount), _dec(q.stated_vat), _dec(q.stated_total), _dec(q.vat_pct))


def _layout_row(db: Session, q: Quotation) -> Optional[SpendQuoteLayout]:
    """The layout remembered for this vendor + table shape."""
    return db.query(SpendQuoteLayout).filter_by(vendor_id=q.vendor_id, sig=q.layout_sig).first() if q.layout_sig else None


def _prior(db: Session, q: Quotation) -> tuple:
    m = _layout_row(db, q)
    return ql.parse_keys(m.layout) if m else ()


def _unverify(q: Quotation) -> None:
    """Lines changed: "Đã kiểm tra" no longer holds."""
    q.state = "extracted" if q.state in ("verified", "pending", "failed") else q.state
    q.verified_at = q.verified_by = None


_line_total = prices.line_total


def run_checks(db: Session, r: QuoteRequest, q: Quotation) -> Dict[str, Any]:
    """Recompute findings of one quotation (stored, replaced each time)."""
    lines = _lines(db, q)
    findings, comp = qm.check(_as_qm_lines(lines), *astuple(_stated(q)), q.currency or "VND", _dec(q.fx_rate))
    db.query(QuotationFinding).filter_by(quotation_id=q.id).delete(synchronize_session=False)
    for f in findings:
        db.add(QuotationFinding(quotation_id=q.id, line_id=lines[f.line_index].id if f.line_index is not None else None,
                                code=f.code, severity=f.severity, expected=f.expected, actual=f.actual, message=f.message[:500]))
    if q.vat_pct is None and comp.get("vatPct") is not None:
        q.vat_pct = comp["vatPct"]
    return comp


def _dec(v) -> Optional[Decimal]:
    return None if v is None else Decimal(v)


def _eval_totals(db: Session, request_ids: List[int]) -> Dict[tuple, Optional[Decimal]]:
    if not request_ids:
        return {}
    crit = db.query(EvaluationCriterion).filter(EvaluationCriterion.request_id.in_(request_ids)).all()
    by_req: Dict[int, List[EvaluationCriterion]] = {}
    for c in crit:
        by_req.setdefault(c.request_id, []).append(c)
    scores = {(s.criterion_id, s.quotation_id): Decimal(s.score)
              for s in db.query(EvaluationScore).filter(EvaluationScore.criterion_id.in_([c.id for c in crit] or [0]))}
    out = {}
    qids = db.query(Quotation.id, Quotation.request_id).filter(Quotation.request_id.in_(request_ids)).all()
    for qid, rid in qids:
        cs = by_req.get(rid, [])
        out[(rid, qid)] = qm.weighted_total((Decimal(c.weight), scores.get((c.id, qid))) for c in cs) if cs else None
    return out


def _quotation_out(db: Session, q: Quotation, vendors: Dict[int, SpendVendor], with_lines: bool = False) -> Dict[str, Any]:
    v = vendors.get(q.vendor_id)
    fs = db.query(QuotationFinding).filter_by(quotation_id=q.id).order_by(QuotationFinding.id).all()
    lines = _lines(db, q)
    items = [l for l in lines if l.line_type == "item"]
    computed = sum((_line_total(l) or Decimal(0) for l in items), Decimal(0))
    rates = sorted({float(r) for r in (qm.line_vat_pct(x) for x in _as_qm_lines(items)) if r is not None})
    f = db.get(SpendFile, q.file_id) if q.file_id else None
    out = {
        "id": q.id, "vendorId": q.vendor_id, "vendorLabel": service.vendor_label(v), "vendorName": v.name if v else None,
        "vendorHasShortName": bool(v and v.short_name), "quoteNo": q.quote_no, "quoteDate": _iso(q.quote_date),
        "validUntil": _iso(q.valid_until), "currency": q.currency, "fxRate": _num(q.fx_rate), "vatPct": _num(q.vat_pct),
        "vatRates": rates,
        "statedSubtotal": q.stated_subtotal, "statedDiscount": q.stated_discount, "statedVat": q.stated_vat, "statedTotal": q.stated_total,
        "computedSubtotal": qm.to_int(computed) if items else None,
        "subtotalVnd": prices.subtotal_vnd(q, items), "totalVnd": prices.quote_total_vnd(q),
        "deliveryTerms": q.delivery_terms, "warrantyTerms": q.warranty_terms, "paymentTerms": q.payment_terms, "notes": q.notes,
        "state": q.state, "stateLabel": STATE_LABELS[q.state], "method": q.extraction_method, "message": q.extraction_message,
        "verifiedBy": q.verified_by, "verifiedAt": to_iso_utc(q.verified_at), "rowVersion": q.row_version,
        "file": service.file_out(f) if f else None, "itemCount": len(items),
        "findings": [{"id": x.id, "lineId": x.line_id, "code": x.code, "label": qm.FINDING_LABELS.get(x.code, x.code),
                      "severity": x.severity, "message": x.message,
                      "expected": _num(x.expected), "actual": _num(x.actual)} for x in fs],
    }
    if with_lines:
        out["lines"] = [{"id": l.id, "seq": l.seq, "lineType": l.line_type, "description": l.description, "model": l.model,
                         "unit": l.unit, "qty": _num(l.qty), "unitPrice": _num(l.unit_price), "amount": _num(l.amount),
                         "vatPct": _num(l.vat_pct), "vatAmount": _num(l.vat_amount), "sets": _num(l.sets),
                         "matchKey": l.match_key} for l in lines]
        if q.layout is not None:
            choice = ql.reconcile(_as_qm_lines(lines, raw=True), _stated(q), _prior(db, q))
            out["layout"] = {"current": q.layout, "label": ql.label(ql.parse_keys(q.layout)),
                             "candidates": [c.out() for c in choice.candidates]}
    return out


def _suggestion_out(sg: Dict[str, Any]) -> Dict[str, Any]:
    return {"scores": {str(c): {str(q): float(v) for q, v in per.items()} for c, per in sg["scores"].items()},
            "priceCriteria": sg["priceCriteria"], "pick": sg["pick"], "conclusion": sg["conclusion"]}


def _evaluation_out(db: Session, r: QuoteRequest, quotations: List[Quotation], vendors: Dict[int, SpendVendor]) -> Dict[str, Any]:
    crit = db.query(EvaluationCriterion).filter_by(request_id=r.id).order_by(EvaluationCriterion.section, EvaluationCriterion.seq).all()
    scores = {(s.criterion_id, s.quotation_id): Decimal(s.score)
              for s in db.query(EvaluationScore).filter(EvaluationScore.criterion_id.in_([c.id for c in crit] or [0]))}
    totals = {q.id: qm.weighted_total((Decimal(c.weight), scores.get((c.id, q.id))) for c in crit) for q in quotations}
    price_hint = qm.suggest_price_score({q.id: _dec(prices.quote_total_vnd(q)) for q in quotations})
    return {
        "department": r.eval_department, "date": _iso(r.eval_date), "service": r.eval_service or r.title,
        "conclusion": r.eval_conclusion, "evaluator": r.eval_evaluator, "approver": r.eval_approver,
        "criteria": [{"id": c.id, "section": c.section, "seq": c.seq, "name": c.name, "weight": float(c.weight),
                      "scores": {str(q.id): _num(scores.get((c.id, q.id))) for q in quotations}} for c in crit],
        "totals": {str(qid): _num(t) for qid, t in totals.items()},
        "classes": {str(qid): qm.classify(t) for qid, t in totals.items()},
        "priceScoreHint": {str(k): float(v) for k, v in price_hint.items()},
        "suggestion": _suggestion_out(qm.suggest_evaluation(
            [(c.id, c.name) for c in crit], {q.id: _dec(prices.quote_total_vnd(q)) for q in quotations},
            {q.id: service.vendor_label(vendors.get(q.vendor_id)) for q in quotations})),
        "columns": [{"quotationId": q.id, "label": service.vendor_label(vendors.get(q.vendor_id))} for q in quotations],
    }


def _detail(db: Session, r: QuoteRequest) -> Dict[str, Any]:
    quotations = db.query(Quotation).filter_by(request_id=r.id).order_by(Quotation.id).all()
    vendors = {v.id: v for v in db.query(SpendVendor).filter(SpendVendor.id.in_([q.vendor_id for q in quotations] or [0]))}
    cpx = db.get(CapexProject, r.capex_project_id) if r.capex_project_id else None
    opx = db.get(OpexItem, r.opex_id) if r.opex_id else None
    rp = db.get(RenovationProject, r.renovation_project_id) if r.renovation_project_id else None
    sel = next((q for q in quotations if q.id == r.selected_quotation_id), None)
    link = {"capex_project_id": r.capex_project_id} if r.capex_project_id else {"opex_id": r.opex_id} if r.opex_id else {}
    warnings = []
    if r.estimate_amount is not None and sel is not None:
        sub = _quotation_out(db, sel, vendors)["subtotalVnd"]
        if sub is not None and r.estimate_amount and abs(sub - r.estimate_amount) > r.estimate_amount / 100:
            warnings.append(f"Dự toán {qm.vnd(Decimal(r.estimate_amount))} khác giá trị báo giá được chọn trước VAT "
                            f"{qm.vnd(Decimal(sub))} (lệch {qm.vnd(Decimal(sub - r.estimate_amount))}).")
    no_short = sorted({service.vendor_label(vendors.get(q.vendor_id)) for q in quotations
                       if vendors.get(q.vendor_id) and not vendors[q.vendor_id].short_name})
    if no_short:
        warnings.append("Chưa có tên viết tắt: " + ", ".join(no_short) + " — nhập ở trang Nhà cung cấp để dùng thống nhất trong tài liệu.")
    return {
        "id": r.id, "code": r.code, "title": r.title, "workstream": r.workstream, "workstreamLabel": qm.WORKSTREAM_LABELS[r.workstream],
        "description": r.description, "capex": {"code": cpx.code, "name": cpx.name} if cpx else None,
        "capexAssets": capex.assets_brief(db, cpx.id if cpx else None), "opexCode": opx.code if opx else None,
        "renovation": {"code": rp.code, "name": rp.name, "floor": rp.floor} if rp else None,
        "estimateAmount": r.estimate_amount, "minQuotes": r.min_quotes, "status": r.status, "statusLabel": STATUS_LABELS[r.status],
        "selectedQuotationId": r.selected_quotation_id, "selectionReason": r.selection_reason,
        "selectedBy": r.selected_by, "selectedAt": to_iso_utc(r.selected_at),
        "quotations": [_quotation_out(db, q, vendors) for q in quotations],
        "evaluation": _evaluation_out(db, r, quotations, vendors), "warnings": warnings,
        "aiEnabled": ai_platform.enabled(db.get(SpendAiConfig, 1), "quote_extract"),
        "aiCompareEnabled": ai_platform.enabled(db.get(SpendAiConfig, 1), "quote_compare"),
        "aiSummary": _ai_summary_out(r),
        "contracts": [{"code": c.code, "title": c.title} for c in db.query(Contract).filter_by(**link)] if link else [],
        "createdBy": r.created_by, "createdAt": to_iso_utc(r.created_at), "updatedBy": r.updated_by, "updatedAt": to_iso_utc(r.updated_at),
    }


def _ai_summary_out(r: QuoteRequest) -> Optional[Dict[str, Any]]:
    if not r.ai_summary:
        return None
    try:
        data = json.loads(r.ai_summary)
    except ValueError:
        return None
    return {**data, "at": to_iso_utc(r.ai_summary_at), "by": r.ai_summary_by}


def _seed_criteria(db: Session, r: QuoteRequest) -> None:
    for i, (name, w) in enumerate(qm.STANDARD_CRITERIA, 1):
        db.add(EvaluationCriterion(request_id=r.id, section="A", seq=i, name=name, weight=w))
    ext = qm.EXTENDED_DEFAULTS[r.workstream]
    share = Decimal("0.30") / len(ext)
    for i, name in enumerate(ext, 1):
        db.add(EvaluationCriterion(request_id=r.id, section="B", seq=i, name=name, weight=share.quantize(Decimal("0.0001"))))


# ================================================================ requests
@router.get("/quotes", summary="Danh sách yêu cầu báo giá")
def list_requests(response: Response, offset: int = Query(default=0, ge=0), limit: int = Query(default=500, ge=1, le=2000),
                  user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    """Newest first. Paged (audit API-05): X-Total-Count / X-Has-More headers."""
    rows = paginate(db.query(QuoteRequest).order_by(QuoteRequest.id.desc()), response, offset, limit)
    counts = {rid: (n, int(v or 0)) for rid, n, v in db.query(
        Quotation.request_id, func.count(Quotation.id), func.sum(case((Quotation.state == "verified", 1), else_=0))).group_by(Quotation.request_id)}
    empty = dict(db.query(Quotation.request_id, func.count(Quotation.id)).filter(
        _placeholder()).group_by(Quotation.request_id))
    sel_ids = [r.selected_quotation_id for r in rows if r.selected_quotation_id]
    sel = {q.id: q for q in db.query(Quotation).filter(Quotation.id.in_(sel_ids))} if sel_ids else {}
    vendors = {v.id: v for v in db.query(SpendVendor).filter(SpendVendor.id.in_([q.vendor_id for q in sel.values()] or [0]))}
    return [{"code": r.code, "title": r.title, "workstream": r.workstream, "workstreamLabel": qm.WORKSTREAM_LABELS[r.workstream],
             "status": r.status, "statusLabel": STATUS_LABELS[r.status], "quotations": counts.get(r.id, (0, 0))[0], "received": counts.get(r.id, (0, 0))[0] - empty.get(r.id, 0),
             "verified": counts.get(r.id, (0, 0))[1], "minQuotes": r.min_quotes,
             "selectedVendor": service.vendor_label(vendors.get(sel[r.selected_quotation_id].vendor_id)) if r.selected_quotation_id in sel else None,
             "selectedTotal": prices.quote_total_vnd(sel[r.selected_quotation_id]) if r.selected_quotation_id in sel else None,
             "updatedAt": to_iso_utc(r.updated_at or r.created_at)} for r in rows]


def _budget_id(db: Session, model, code: str, label: str) -> int:
    row = db.query(model.id).filter_by(code=code).first()
    if not row:
        _bad(f"Không có {label} {code}.")
    return row[0]


def _apply_request(db: Session, r: QuoteRequest, data: Dict[str, Any]) -> None:
    r.title = service._text(data.get("title"), "tên gói", 255, required=True)
    ws = data.get("workstream") or r.workstream or "other"
    if ws not in WORKSTREAMS:
        _bad("Khối không hợp lệ.")
    r.workstream = ws
    r.description = service._text(data.get("description"), "mô tả", 5000)
    est = data.get("estimateAmount")
    r.estimate_amount = service._money(est, "Dự toán") if est not in (None, "") else None
    try:
        r.min_quotes = int(data.get("minQuotes") or r.min_quotes or 3)
    except (TypeError, ValueError):
        _bad("Số báo giá tối thiểu không hợp lệ.")
    if not 1 <= r.min_quotes <= 10:
        _bad("Số báo giá tối thiểu từ 1 đến 10.")
    if "capexCode" in data:       # absent key = keep the link (an old client PUT must not drop it)
        code = str(data.get("capexCode") or "").strip()
        r.capex_project_id = _budget_id(db, CapexProject, code, "dự án Capex") if code else None
    if "opexCode" in data:
        code = str(data.get("opexCode") or "").strip()
        r.opex_id = _budget_id(db, OpexItem, code, "khoản Opex") if code else None
    if r.opex_id and r.capex_project_id:
        _bad("Gói báo giá gắn với một dự án Capex hoặc một khoản Opex, không cả hai.")
    rcode = str(data.get("renovationCode") or "").strip()
    if rcode:
        rp = db.query(RenovationProject).filter_by(code=rcode).first()
        if not rp or rp.kind != "renovation":     # IT projects link their quotes through the Capex project
            _bad(f"Không có dự án cải tạo {rcode} — dự án IT gắn báo giá qua dự án Capex.")
        if r.workstream not in ("cabling", "network", "vc"):
            _bad("Gói gắn dự án cải tạo phải thuộc khối Cabling, Network hoặc Video Conference.")
        r.renovation_project_id = rp.id
    else:
        r.renovation_project_id = None


@router.post("/quotes", summary="Tạo yêu cầu báo giá")
def create_request(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_spend("editor")),
                   db: Session = Depends(get_db, scope="function")):
    cfg = spend_settings.load(db)
    r = QuoteRequest(status="draft", created_by=user.username, min_quotes=3)
    _apply_request(db, r, data)
    r.code = codes.next_code(db, "quote", fiscal.fiscal_year(fiscal.today_vn(), cfg.fiscal_start_month))
    r.eval_department = cfg.proposal_department or "ITD"
    r.eval_date, r.eval_service = fiscal.today_vn(), r.title
    db.add(r)
    db.flush()
    _seed_criteria(db, r)
    service.audit(db, user, request, "spend.quote.create", code=r.code, title=r.title)
    service.commit_or_409(db, "Không tạo được mã gói (trùng do thao tác đồng thời) — thử lại.")
    return _detail(db, r)


@router.get("/quotes/{code}", summary="Chi tiết yêu cầu báo giá")
def get_request(code: str, user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    return _detail(db, _request(db, code))


@router.put("/quotes/{code}", summary="Cập nhật yêu cầu báo giá")
def update_request(code: str, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_spend("editor")),
                   db: Session = Depends(get_db, scope="function")):
    r = _request(db, code)
    _editable(r)
    _apply_request(db, r, data)
    r.updated_at, r.updated_by = dt.datetime.utcnow(), user.username
    service.audit(db, user, request, "spend.quote.update", code=r.code)
    db.commit()
    return _detail(db, r)


@router.delete("/quotes/{code}", summary="Xoá yêu cầu báo giá")
def delete_request(code: str, request: Request, user: User = Depends(require_spend("admin")), db: Session = Depends(get_db, scope="function")):
    r = _request(db, code)
    _editable(r)
    qs = db.query(Quotation).filter_by(request_id=r.id).all()
    fl = [db.get(SpendFile, q.file_id) for q in qs if q.file_id]
    service.audit(db, user, request, "spend.quote.delete", code=r.code, title=r.title)
    crit_ids = [c.id for c in db.query(EvaluationCriterion.id).filter_by(request_id=r.id)]
    db.query(EvaluationScore).filter(EvaluationScore.criterion_id.in_(crit_ids or [0])).delete(synchronize_session=False)
    db.query(EvaluationCriterion).filter_by(request_id=r.id).delete(synchronize_session=False)
    for q in qs:
        db.query(QuotationFinding).filter_by(quotation_id=q.id).delete(synchronize_session=False)
        db.query(QuotationLine).filter_by(quotation_id=q.id).delete(synchronize_session=False)
        db.delete(q)
    db.flush()
    for f in fl:
        db.delete(f)
    db.delete(r)
    db.commit()
    for f in fl:
        files.remove(f)
    return {"ok": True}


# ================================================================ quotations
def _store_extracted(db: Session, q: Quotation, ex: qm.Extracted, readings: Optional[List[ql.Candidate]] = None) -> None:
    """readings: already scored for these lines (PDF text check) — reused unless a number had to be dropped."""
    db.query(QuotationLine).filter_by(quotation_id=q.id).delete(synchronize_session=False)
    lines = ex.lines[:MAX_LINES]
    dropped = sum(qm.fit_line(l) for l in lines)              # out-of-range numbers → empty, never a DB error
    vat_rate = qm.fit(ex.vat_pct, "vat_pct")
    if ex.vat_pct is not None and (vat_rate is None or vat_rate > 20):
        dropped, vat_rate = dropped + 1, None                 # a tax amount read as the rate: let the engine infer it
    ex.vat_pct = vat_rate
    for attr in ("subtotal", "discount", "vat", "total"):
        if qm.fit(getattr(ex, attr), "amount") is None and getattr(ex, attr) is not None:
            dropped += 1
            setattr(ex, attr, None)
    q.layout_sig = ql.signature(lines, q.extraction_method or "")
    prior = _prior(db, q)
    choice = ql.choose(readings if readings and not dropped else ql.readings(lines, ql.Stated.of(ex)), prior)
    best = choice.best
    q.layout = ",".join(best.keys)
    for i, (raw, l) in enumerate(zip(lines, best.lines), 1):
        db.add(QuotationLine(quotation_id=q.id, seq=i, line_type=l.line_type, description=(l.description or "—")[:2000],
                             model=l.model, unit=l.unit, qty=l.qty, unit_price=l.unit_price, amount=l.amount,
                             vat_pct=l.vat_pct, vat_amount=l.vat_amount, sets=l.sets, raw_type=raw.line_type, seq_label=raw.seq))
    said = [*best.notes]
    if prior and best.keys == prior:
        said.insert(0, "Dùng cách hiểu bảng đã ghi nhớ cho NCC này.")
    if choice.ambiguous:
        said.append("Có cách hiểu bảng khác cũng khớp số NCC ghi — xem “Cách hiểu bảng” trong Xem / sửa dòng.")
    if said:
        ex.message = " ".join([ex.message or "", "Cách hiểu bảng:", *said]).strip()
    if dropped:
        ex.message = " ".join([ex.message or "", f"{dropped} ô số đọc được không hợp lý (vd thuế suất là số tiền) nên để trống — "
                               "nhập lại theo file gốc."]).strip()
    q.vat_pct = ex.vat_pct
    q.stated_subtotal, q.stated_discount = qm.to_int(ex.subtotal), qm.to_int(ex.discount)
    q.stated_vat, q.stated_total = qm.to_int(ex.vat), qm.to_int(ex.total)
    has_items = any(l.line_type == "item" for l in ex.lines)
    q.state = "extracted" if has_items else "failed"
    q.extraction_message = (ex.message or ("" if has_items else "Không đọc được dòng hàng nào."))[:500] or None
    q.verified_at = q.verified_by = None


@router.post("/quotes/{code}/quotations", summary="Tải lên báo giá của nhà cung cấp")
async def add_quotation(code: str, request: Request, file: Optional[UploadFile] = File(default=None),
                        vendorId: Optional[int] = Form(default=None), vendorName: Optional[str] = Form(default=None),
                        user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    r = _request(db, code)
    _editable(r)
    vid = service.resolve_vendor(db, {"vendorId": vendorId, "vendorName": vendorName}, user, request)
    q = db.query(Quotation).filter_by(request_id=r.id, vendor_id=vid).first()
    has_file = file is not None and bool(file.filename)
    # a vendor listed without a file, lines or typed totals takes the file it was waiting for; anything else is never overwritten
    typed = q is not None and any(v is not None for v in (q.vat_pct, q.stated_subtotal, q.stated_discount, q.stated_vat, q.stated_total))
    if q is not None and (not has_file or q.file_id or typed or db.query(QuotationLine.id).filter_by(quotation_id=q.id).first()):
        raise HTTPException(409, "Nhà cung cấp này đã có báo giá trong gói: mở “Xem / sửa báo giá” để sửa dòng, hoặc xoá báo giá đó rồi tải file mới.")
    _usable_vendor(db.get(SpendVendor, vid))
    if q is not None:
        service.bump_version(db, q)                           # a second upload or an open edit form of this vendor gets 409 instead of overwriting
    q = q or Quotation(request_id=r.id, vendor_id=vid, currency="VND", state="pending", created_by=user.username, row_version=1)
    tmp = final = None
    try:
        _pending = _readings = None
        if has_file:
            data = await files.read_upload(file)
            row, tmp, final = files.store(db, data, file.filename, user.username)
            q.file_id = row.id
            if row.mime == files.XLSX:
                q.extraction_method = "excel"
                _pending = await run_in_threadpool(qm.read_xlsx, data)
            elif row.mime == files.DOCX:
                q.extraction_method = "docx"
                _pending = await run_in_threadpool(qm.read_docx, data)
            else:                                             # PDF with a text layer: read now; a scan waits for the AI
                ex = await run_in_threadpool(qm.read_pdf, data)
                _readings = await run_in_threadpool(ql.text_readings, ex, MAX_LINES)
                if _readings is not None:
                    q.extraction_method, _pending = "pdf", ex
        else:
            q.extraction_method = "manual"
        db.add(q)
        db.flush()
        if _pending is not None:
            _store_extracted(db, q, _pending, _readings)
            db.flush()
            run_checks(db, r, q)
        if r.status == "draft":
            r.status = "comparing"
        service.audit(db, user, request, "spend.quote.add", code=r.code, quotation=q.id, vendor=vid, method=q.extraction_method)
        db.commit()
        if tmp is not None:
            files.finalize(tmp, final)
    except Exception:
        db.rollback()
        files.discard(tmp)
        raise
    return _detail(db, r)


@router.get("/quotes/{code}/quotations/{qid}", summary="Chi tiết một báo giá")
def get_quotation(code: str, qid: int, user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    r = _request(db, code)
    q = _quotation(db, r, qid)
    return _quotation_out(db, q, {q.vendor_id: db.get(SpendVendor, q.vendor_id)}, with_lines=True)


@router.post("/quotes/{code}/quotations/{qid}/extract", summary="Đọc các dòng của báo giá từ file")
def extract_quotation(code: str, qid: int, request: Request, user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    """Read the attached file again: Excel / Word / PDF with a text layer by code, a scanned PDF with the AI."""
    r = _request(db, code)
    _editable(r)
    q = _quotation(db, r, qid)
    f = db.get(SpendFile, q.file_id) if q.file_id else None
    if f is None or f.purged_at:
        raise HTTPException(409, "Báo giá chưa có file — nhập dòng bằng tay.")
    data = files.read_bytes(f)
    if f.mime == files.XLSX:
        ex, q.extraction_method = qm.read_xlsx(data), "excel"
    elif f.mime == files.DOCX:
        ex, q.extraction_method = qm.read_docx(data), "docx"
    elif (readings := ql.text_readings(text := qm.read_pdf(data), MAX_LINES)) is not None:
        ex, q.extraction_method = text, "pdf"
    else:
        try:
            raw, _ = ai_platform.run(db, user, "quote_extract", lambda: ai.extract_quotation(db.get(SpendAiConfig, 1), data))
        except (ai.AiError, ai_platform.AiBlocked) as exc:
            q.state, q.extraction_message = "failed", str(exc)[:500]
            if ai.enabled(db.get(SpendAiConfig, 1)):
                service.audit(db, user, request, "spend.quote.ai_extract", code=r.code, quotation=q.id, sha256=f.sha256, failed=True)
            db.commit()
            raise HTTPException(422, str(exc)) from exc
        ex, q.extraction_method = _from_ai(q, raw), "ai"
        service.audit(db, user, request, "spend.quote.ai_extract", code=r.code, quotation=q.id, sha256=f.sha256)
    _store_extracted(db, q, ex, readings)
    db.flush()
    run_checks(db, r, q)
    service.bump_version(db, q)
    db.commit()
    return _quotation_out(db, q, {q.vendor_id: db.get(SpendVendor, q.vendor_id)}, with_lines=True)


def _vat_cell(v: Any) -> Optional[Decimal]:
    """Tax printed on a line: "-", "KCT", "không chịu thuế" mean 0; empty means not printed."""
    s = str(v or "").strip()
    if s in ("-", "–", "—") or qm.norm_text(s) in ("kct", "khong chiu thue", "mien thue"):
        return Decimal(0)
    return _d(s)


def _vat_rate(v: Any) -> Optional[Decimal]:
    r = _vat_cell(v)
    return r if r is None or Decimal(0) <= r <= Decimal(20) else None


def _from_ai(q: Quotation, raw: Dict[str, Any]) -> qm.Extracted:
    ex = qm.Extracted(message="Đọc bằng AI — đối chiếu với file gốc trước khi bấm “Đã kiểm tra”.")
    for l in raw.get("lines", []):
        t = l.get("line_type") if l.get("line_type") in ("item", "discount", "subtotal", "vat", "total", "note") else "item"
        ex.lines.append(qm.Line(t, str(l.get("description") or "")[:2000], str(l.get("model") or "")[:255] or None,
                                str(l.get("unit") or "")[:32] or None, _d(l.get("qty")), _d(l.get("unit_price")), _d(l.get("amount")),
                                _vat_rate(l.get("vat_pct")), _vat_cell(l.get("vat_amount")), seq=str(l.get("seq") or "").strip()[:16] or None))
    ex.vat_pct, ex.subtotal, ex.discount = _d(raw.get("vat_pct")), _d(raw.get("subtotal")), _d(raw.get("discount"))
    ex.vat, ex.total = _d(raw.get("vat")), _d(raw.get("total"))
    q.quote_no = str(raw.get("quote_no") or "")[:64] or q.quote_no
    for attr, key in (("quote_date", "quote_date"), ("valid_until", "valid_until")):
        try:
            setattr(q, attr, dt.date.fromisoformat(str(raw.get(key) or "")[:10]))
        except ValueError:
            pass
    cur = str(raw.get("currency") or "").strip().upper()[:3]
    if cur in ("USD", "EUR", "SGD", "JPY"):
        q.currency = cur
    for attr, key in (("delivery_terms", "delivery_terms"), ("warranty_terms", "warranty_terms"), ("payment_terms", "payment_terms")):
        val = str(raw.get(key) or "").strip()[:500]
        if val:
            setattr(q, attr, val)
    return ex


def _line_vat_pct(v: Any, i: int) -> Optional[Decimal]:
    r = _vat_cell(v)
    if r is not None and not Decimal(0) <= r <= Decimal(20):
        _bad(f"Dòng {i}: VAT % phải từ 0 đến 20 (KCT = 0).")
    return r


def _line_sets(v: Any, i: int) -> Optional[Decimal]:
    n = _d(v)
    if n is None or n == 1:
        return None
    if not Decimal(0) < n <= Decimal(10_000):
        _bad(f"Dòng {i}: Số bộ phải lớn hơn 0.")
    return n


@router.put("/quotes/{code}/quotations/{qid}", summary="Sửa các dòng của báo giá")
def update_quotation(code: str, qid: int, request: Request, data: Dict[str, Any] = Body(...),
                     user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    """Header + full list of lines as checked by a person. Any edit clears "Đã kiểm tra"."""
    r = _request(db, code)
    _editable(r)
    q = _quotation(db, r, qid)
    service.bump_version(db, q, data.get("rowVersion") or 0)
    t = service._text
    q.quote_no = t(data.get("quoteNo"), "số báo giá", 64)
    for attr, key, label in (("quote_date", "quoteDate", "Ngày báo giá"), ("valid_until", "validUntil", "Hiệu lực")):
        setattr(q, attr, service._date(data[key], label) if data.get(key) else None)
    cur = str(data.get("currency") or "VND").upper()
    if len(cur) != 3 or not cur.isalpha():
        _bad("Mã tiền tệ gồm 3 chữ cái (VND, USD…).")
    q.currency = cur
    q.fx_rate = _d(data.get("fxRate")) if cur != "VND" else None
    if q.fx_rate is not None and not Decimal(0) < q.fx_rate < Decimal(10_000_000):
        _bad("Tỷ giá phải lớn hơn 0.")
    q.vat_pct = _d(data.get("vatPct"))
    if q.vat_pct is not None and not Decimal(0) <= q.vat_pct <= Decimal(100):
        _bad("VAT (%) là thuế suất, vd 8 hoặc 10 — không phải số tiền thuế.")
    for attr, key in (("stated_subtotal", "statedSubtotal"), ("stated_discount", "statedDiscount"), ("stated_vat", "statedVat"),
                      ("stated_total", "statedTotal")):
        setattr(q, attr, qm.to_int(_d(data.get(key))))
    for attr, key, label in (("delivery_terms", "deliveryTerms", "giao hàng"), ("warranty_terms", "warrantyTerms", "bảo hành"),
                             ("payment_terms", "paymentTerms", "thanh toán")):
        setattr(q, attr, t(data.get(key), f"điều khoản {label}", 500))
    q.notes = t(data.get("notes"), "ghi chú", 5000)
    rows = data.get("lines")
    if rows is not None:
        if not isinstance(rows, list) or not all(isinstance(x, dict) for x in rows):
            _bad("Danh sách dòng không hợp lệ.")
        if len(rows) > MAX_LINES:
            _bad(f"Tối đa {MAX_LINES} dòng.")
        db.query(QuotationLine).filter_by(quotation_id=q.id).delete(synchronize_session=False)
        for i, l in enumerate(rows, 1):
            for key, label, lim in (("qty", "SL", "1e12"), ("unitPrice", "đơn giá", "1e15"), ("amount", "thành tiền", "1e15"),
                                    ("vatAmount", "thuế GTGT", "1e15")):
                v = _d(l.get(key))
                if v is not None and abs(v) >= Decimal(lim):
                    _bad(f"Dòng {i}: {label} quá lớn.")
            lt = l.get("lineType") or "item"
            if lt not in ("item", "discount", "subtotal", "vat", "total", "note"):
                _bad(f"Dòng {i}: loại dòng không hợp lệ.")
            db.add(QuotationLine(quotation_id=q.id, seq=i, line_type=lt,
                                 description=t(l.get("description"), f"mô tả dòng {i}", 2000, required=True),
                                 model=t(l.get("model"), "model", 255), unit=t(l.get("unit"), "đơn vị", 32),
                                 qty=_d(l.get("qty")), unit_price=_d(l.get("unitPrice")), amount=_d(l.get("amount")),
                                 vat_pct=_line_vat_pct(l.get("vatPct"), i), vat_amount=_vat_cell(l.get("vatAmount")),
                                 sets=_line_sets(l.get("sets"), i),
                                 match_key=t(l.get("matchKey"), "khoá ghép", 255)))
        if q.extraction_method is None:
            q.extraction_method = "manual"
        q.layout = None                                       # the person's lines are final: no layout to re-apply
    _unverify(q)
    q.updated_at, q.updated_by = dt.datetime.utcnow(), user.username
    db.flush()
    run_checks(db, r, q)
    service.audit(db, user, request, "spend.quote.edit", code=r.code, quotation=q.id, total=q.stated_total)
    db.commit()
    return _quotation_out(db, q, {q.vendor_id: db.get(SpendVendor, q.vendor_id)}, with_lines=True)


@router.post("/quotes/{code}/quotations/{qid}/verify", summary="Xác nhận các dòng khớp báo giá gốc")
def verify_quotation(code: str, qid: int, request: Request, data: Dict[str, Any] = Body(default={}), user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    """A person confirms the lines match the vendor's document (the vendor's own arithmetic errors stay as findings)."""
    r = _request(db, code)
    _editable(r)
    q = _quotation(db, r, qid)
    if not db.query(QuotationLine.id).filter_by(quotation_id=q.id, line_type="item").first():
        raise HTTPException(409, "Báo giá chưa có dòng hàng nào.")
    service.bump_version(db, q, data.get("rowVersion"),
                         "Báo giá vừa được sửa / đọc lại — tải lại và kiểm tra trước khi xác nhận.")
    q.state, q.verified_at, q.verified_by = "verified", dt.datetime.utcnow(), user.username
    _remember_layout(db, q, user)
    service.audit(db, user, request, "spend.quote.verify", code=r.code, quotation=q.id)
    db.commit()
    return _detail(db, r)


def _remember_layout(db: Session, q: Quotation, user: User) -> None:
    """A verified quotation whose lines land on the vendor's subtotal teaches the layout for this vendor + table shape."""
    if q.layout is None or not q.layout_sig or db.query(QuotationFinding.id).filter_by(quotation_id=q.id, code="SUBTOTAL").first():
        return
    m = _layout_row(db, q)
    if m is None:
        db.add(SpendQuoteLayout(vendor_id=q.vendor_id, sig=q.layout_sig, layout=q.layout, updated_by=user.username))
        return
    m.layout, m.updated_at, m.updated_by = q.layout, dt.datetime.utcnow(), user.username


@router.get("/quote-layouts", summary="Danh sách cách hiểu bảng báo giá đã nhớ")
def list_quote_layouts(user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    """What the quotation reader has learned (vendor + table shape → layout) and how often it reads right unaided."""
    rows = (db.query(SpendQuoteLayout, SpendVendor).join(SpendVendor, SpendVendor.id == SpendQuoteLayout.vendor_id)
            .order_by(SpendQuoteLayout.updated_at.desc()).all())
    return {"items": [{"id": m.id, "vendorId": v.id, "vendorLabel": service.vendor_label(v), "shape": ql.describe(m.sig),
                       "layout": m.layout, "label": ql.label(ql.parse_keys(m.layout)), "updatedAt": to_iso_utc(m.updated_at),
                       "updatedBy": m.updated_by} for m, v in rows],
            "stats": quote_eval.db_stats(db)}


@router.delete("/quote-layouts/{lid}", summary="Xoá cách hiểu bảng báo giá đã nhớ")
def forget_quote_layout(lid: int, request: Request, user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    """Forget a learned layout (learned from a quotation verified with the wrong reading)."""
    m = db.get(SpendQuoteLayout, lid)
    if m is None:
        raise HTTPException(404, "Không tìm thấy mẫu đã học.")
    service.audit(db, user, request, "spend.quote.layout_forget", vendor=m.vendor_id, sig=m.sig, layout=m.layout)
    db.delete(m)
    db.commit()
    return {"ok": True}


@router.post("/quotes/{code}/quotations/{qid}/layout", summary="Đọc lại báo giá theo cách hiểu bảng khác")
def set_layout(code: str, qid: int, request: Request, data: Dict[str, Any] = Body(...),
               user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    """Read the transcribed lines with another layout (Cách hiểu bảng) — no new AI call."""
    r = _request(db, code)
    _editable(r)
    q = _quotation(db, r, qid)
    if q.layout is None:
        raise HTTPException(409, "Dòng báo giá đã được sửa tay — đọc lại file để chọn cách hiểu bảng.")
    try:
        keys = ql.parse_keys(str(data.get("layout") or ""))
    except ValueError as exc:
        _bad(str(exc))
    service.bump_version(db, q, data.get("rowVersion"))
    rows = _lines(db, q)
    out, _ = ql.apply(_as_qm_lines(rows, raw=True), keys)
    for row, l in zip(rows, out):
        row.line_type, row.sets = l.line_type, l.sets
    q.layout = ",".join(keys)
    _unverify(q)
    db.flush()
    run_checks(db, r, q)
    service.audit(db, user, request, "spend.quote.layout", code=r.code, quotation=q.id, layout=q.layout)
    db.commit()
    return _quotation_out(db, q, {q.vendor_id: db.get(SpendVendor, q.vendor_id)}, with_lines=True)


@router.delete("/quotes/{code}/quotations/{qid}", summary="Xoá một báo giá")
def delete_quotation(code: str, qid: int, request: Request, user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    r = _request(db, code)
    _editable(r)
    q = _quotation(db, r, qid)
    f = db.get(SpendFile, q.file_id) if q.file_id else None
    service.audit(db, user, request, "spend.quote.remove", code=r.code, quotation=q.id, vendor=q.vendor_id)
    db.query(EvaluationScore).filter_by(quotation_id=q.id).delete(synchronize_session=False)
    db.query(QuotationFinding).filter_by(quotation_id=q.id).delete(synchronize_session=False)
    db.query(QuotationLine).filter_by(quotation_id=q.id).delete(synchronize_session=False)
    db.delete(q)
    db.flush()
    if f is not None:
        db.delete(f)
    db.commit()
    if f is not None:
        files.remove(f)
    return _detail(db, r)


# ================================================================ comparison
def comparison(db: Session, r: QuoteRequest) -> Dict[str, Any]:
    quotations = db.query(Quotation).filter_by(request_id=r.id).order_by(Quotation.id).all()
    vendors = {v.id: v for v in db.query(SpendVendor).filter(SpendVendor.id.in_([q.vendor_id for q in quotations] or [0]))}
    per = []
    for q in quotations:
        fx = _fx(q)
        lines = [{"id": l.id, "description": l.description, "model": l.model, "unit": l.unit,
                  "qty": _num(Decimal(l.qty) * Decimal(l.sets or 1)) if l.qty is not None else None,
                  "unitPrice": _num(l.unit_price), "amount": _num(_line_total(l)), "matchKey": l.match_key,
                  "amountVnd": (_line_total(l) * fx) if _line_total(l) is not None else None,
                  "unitPriceVnd": (Decimal(l.unit_price) * fx) if l.unit_price is not None else None}
                 for l in _lines(db, q) if l.line_type == "item"]
        per.append((q.id, lines))
    rows = qm.align(per)
    for row in rows:
        for c in row["cells"].values():
            c["amountVnd"] = qm.to_int(c["amountVnd"]) if c["amountVnd"] is not None else None
            c["unitPriceVnd"] = qm.to_int(c["unitPriceVnd"]) if c["unitPriceVnd"] is not None else None
        row["cells"] = {str(k): v for k, v in row["cells"].items()}
        row["minQuotation"] = str(row["minQuotation"]) if row["minQuotation"] is not None else None
    outs = {q.id: _quotation_out(db, q, vendors) for q in quotations}
    subs = {qid: o["subtotalVnd"] for qid, o in outs.items() if o["subtotalVnd"] is not None}
    lo = min(subs.values()) if subs else None
    ranked = sorted(subs, key=subs.get)
    common = [r_ for r_ in rows if len(r_["cells"]) == len(quotations)]
    common_tot = {str(q.id): sum((c["amountVnd"] or 0) for r_ in common for k, c in r_["cells"].items() if k == str(q.id)) for q in quotations}
    return {
        "columns": [{"quotationId": q.id, "label": service.vendor_label(vendors.get(q.vendor_id)), "state": q.state,
                     "subtotalVnd": outs[q.id]["subtotalVnd"], "totalVnd": outs[q.id]["totalVnd"], "vatPct": outs[q.id]["vatPct"],
                     "rank": ranked.index(q.id) + 1 if q.id in ranked else None,
                     "diffPct": round((subs[q.id] - lo) * 100 / lo, 1) if q.id in subs and lo else None,
                     "commonTotalVnd": common_tot[str(q.id)], "findings": len(outs[q.id]["findings"]),
                     "critFindings": sum(1 for f in outs[q.id]["findings"] if f["severity"] == "crit"),
                     "deliveryTerms": q.delivery_terms, "warrantyTerms": q.warranty_terms, "paymentTerms": q.payment_terms,
                     "validUntil": _iso(q.valid_until)} for q in quotations],
        "rows": rows, "commonRows": len(common),
    }


@router.get("/quotes/{code}/comparison", summary="Bảng so sánh báo giá")
def get_comparison(code: str, user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    return comparison(db, _request(db, code))


@router.post("/quotes/{code}/match", summary="Đặt dòng báo giá vào hàng so sánh")
def set_match(code: str, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_spend("editor")),
              db: Session = Depends(get_db, scope="function")):
    """Put a line in a comparison row (key of that row), or back to automatic (key empty)."""
    r = _request(db, code)
    _editable(r)
    line = (db.query(QuotationLine).join(Quotation, Quotation.id == QuotationLine.quotation_id)
            .filter(QuotationLine.id == int(data.get("lineId") or 0), Quotation.request_id == r.id).first())
    if not line:
        raise HTTPException(404, "Không tìm thấy dòng trong gói này.")
    line.match_key = service._text(data.get("key"), "khoá ghép", 255)
    db.commit()
    return comparison(db, r)


# ================================================================ evaluation
@router.put("/quotes/{code}/evaluation", summary="Lưu đánh giá nhà cung cấp")
def save_evaluation(code: str, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_spend("editor")),
                    db: Session = Depends(get_db, scope="function")):
    r = _request(db, code)
    _editable(r)
    t = service._text
    r.eval_department = t(data.get("department"), "bộ phận đánh giá", 64)
    r.eval_date = service._date(data["date"], "Ngày đánh giá") if data.get("date") else None
    r.eval_service = t(data.get("service"), "loại hình sản phẩm, dịch vụ", 255)
    r.eval_conclusion = t(data.get("conclusion"), "kết luận", 255)
    r.eval_evaluator = t(data.get("evaluator"), "người đánh giá", 128)
    r.eval_approver = t(data.get("approver"), "trưởng bộ phận", 128)
    qids = {q.id for q in db.query(Quotation).filter_by(request_id=r.id)}
    crit_in = data.get("criteria") or []
    if not isinstance(crit_in, list) or len(crit_in) > 14:
        _bad("Phiếu đánh giá tối đa 14 tiêu chí.")
    parsed = []
    for i, c in enumerate(crit_in):
        if not isinstance(c, dict) or not isinstance(c.get("scores") or {}, dict) or len(c.get("scores") or {}) > len(qids):
            _bad(f"Tiêu chí {i + 1}: dữ liệu không hợp lệ.")
        sec = c.get("section")
        if sec not in ("A", "B"):
            _bad(f"Tiêu chí {i + 1}: phần phải là A hoặc B.")
        w = _d(c.get("weight"))
        w = w.quantize(Decimal("0.0001")) if w is not None else None
        if w is None or not Decimal(0) < w <= 1:
            _bad(f"Tiêu chí {i + 1}: tỷ trọng từ 0 đến 1 (vd 0,15).")
        parsed.append((sec, t(c.get("name"), f"tên tiêu chí {i + 1}", 255, required=True), w, c.get("scores") or {}))
    err = qm.validate_criteria([(s, n, w) for s, n, w, _ in parsed])
    if err:
        _bad(err)
    old = [c.id for c in db.query(EvaluationCriterion.id).filter_by(request_id=r.id)]
    db.query(EvaluationScore).filter(EvaluationScore.criterion_id.in_(old or [0])).delete(synchronize_session=False)
    db.query(EvaluationCriterion).filter_by(request_id=r.id).delete(synchronize_session=False)
    seqs = {"A": 0, "B": 0}
    for sec, name, w, scores in parsed:
        seqs[sec] += 1
        c = EvaluationCriterion(request_id=r.id, section=sec, seq=seqs[sec], name=name, weight=w)
        db.add(c)
        db.flush()
        for k, v in scores.items():
            if v in (None, ""):
                continue
            try:
                qid = int(k)
            except ValueError:
                continue
            if qid not in qids:
                _bad("Điểm cho báo giá không thuộc gói này.")
            s = _d(v)
            if s is None or not Decimal(1) <= s <= Decimal(10):
                _bad(f"Điểm “{name}” phải từ 1 đến 10.")
            db.add(EvaluationScore(criterion_id=c.id, quotation_id=qid, score=s, scored_by=user.username))
    r.updated_at, r.updated_by = dt.datetime.utcnow(), user.username
    service.audit(db, user, request, "spend.quote.evaluation", code=r.code)
    db.commit()
    return _detail(db, r)


# ================================================================ selection
@router.post("/quotes/{code}/select", summary="Chốt nhà cung cấp trúng")
def select_vendor(code: str, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_spend("approver")),
                  db: Session = Depends(get_db, scope="function")):
    r = _request(db, code)
    if r.status not in ("draft", "comparing"):
        raise HTTPException(409, "Gói đã chọn nhà cung cấp.")
    q = _quotation(db, r, int(data.get("quotationId") or 0))
    if q.state != "verified":
        raise HTTPException(409, "Chỉ chọn được báo giá đã kiểm tra.")
    verified = db.query(Quotation).filter_by(request_id=r.id, state="verified").count()
    reason = service._text(data.get("reason"), "lý do lựa chọn", 5000)
    if verified < r.min_quotes and not reason:
        raise HTTPException(409, f"Mới có {verified}/{r.min_quotes} báo giá đã kiểm tra — ghi lý do (vd độc quyền, chỉ 1 NCC) để chọn.")
    v = db.get(SpendVendor, q.vendor_id)
    _usable_vendor(v)
    r.status, r.selected_quotation_id, r.selection_reason = "selected", q.id, reason
    r.selected_at, r.selected_by = dt.datetime.utcnow(), user.username
    if not r.eval_conclusion:
        r.eval_conclusion = f"Đề xuất chọn {service.vendor_label(v)}"
    service.audit(db, user, request, "spend.quote.select", code=r.code, quotation=q.id, vendor=service.vendor_label(v),
                  total=prices.quote_total_vnd(q), verified=verified)
    db.commit()
    return _detail(db, r)


@router.post("/quotes/{code}/reopen", summary="Mở lại yêu cầu báo giá đã chốt")
def reopen_request(code: str, request: Request, user: User = Depends(require_spend("approver")), db: Session = Depends(get_db, scope="function")):
    r = _request(db, code)
    if r.status != "selected":
        raise HTTPException(409, "Gói chưa chọn nhà cung cấp.")
    r.status, r.selected_quotation_id, r.selected_at, r.selected_by = "comparing", None, None, None
    service.audit(db, user, request, "spend.quote.reopen", code=r.code)
    db.commit()
    return _detail(db, r)


# ================================================================ exports
def _download(content: bytes, name: str) -> Response:
    from ..downloads import attachment
    return attachment(content, name)


@router.get("/quotes/{code}/comparison.xlsx", summary="Tải Excel bảng so sánh báo giá")
def export_comparison(code: str, user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    r = _request(db, code)
    d = _detail(db, r)
    lines = {q["id"]: get_quotation(code, q["id"], user, db)["lines"] for q in d["quotations"]}
    return _download(excel_quotes.build_comparison_xlsx(d, comparison(db, r), lines), f"so-sanh-bao-gia-{r.code}.xlsx")


@router.get("/quotes/{code}/evaluation.xlsx", summary="Tải Excel đánh giá nhà cung cấp")
def export_evaluation(code: str, user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    r = _request(db, code)
    return _download(excel_quotes.build_evaluation_xlsx(_detail(db, r)), f"evaluation-form-{r.code}.xlsx")


# ================================================================ V3 — AI differences, unit price history, quick-create
AI_LINES_PER_QUOTE = 150


_line_vnd = prices.line_vnd


def ai_payload(db: Session, r: QuoteRequest) -> Dict[str, Any]:
    """What the AI sees: scope of the request, and per vendor (short name) its lines, totals and terms.
    No contacts, internal notes, files or users."""
    quotations = db.query(Quotation).filter_by(request_id=r.id).order_by(Quotation.id).all()
    vendors = {v.id: v for v in db.query(SpendVendor).filter(SpendVendor.id.in_([q.vendor_id for q in quotations] or [0]))}
    out = []
    for q in quotations:
        lines = [l for l in _lines(db, q) if l.line_type in ("item", "note")][:AI_LINES_PER_QUOTE]
        out.append({
            "ncc": service.vendor_label(vendors.get(q.vendor_id)), "da_kiem_tra": q.state == "verified",
            "tong_truoc_vat_vnd": _quotation_out(db, q, vendors)["subtotalVnd"], "tong_ncc_ghi_vnd": prices.quote_total_vnd(q),
            "vat_pct": _num(q.vat_pct), "hieu_luc_den": _iso(q.valid_until), "giao_hang": q.delivery_terms,
            "bao_hanh": q.warranty_terms, "thanh_toan": q.payment_terms,
            "dong": [{"loai": l.line_type, "mo_ta": l.description[:300], "model": l.model, "dvt": l.unit, "sl": _num(l.qty),
                      **({"don_gia_vnd": _line_vnd(l, q)["unitPriceVnd"], "thanh_tien_vnd": _line_vnd(l, q)["amountVnd"]}
                         if l.line_type == "item" else {})} for l in lines],
        })
    return {"goi": r.title, "khoi": qm.WORKSTREAM_LABELS[r.workstream], "pham_vi": (r.description or "")[:3000] or None,
            "bao_gia": out}


@router.post("/quotes/{code}/ai-summary", summary="Tóm tắt so sánh báo giá bằng AI")
def ai_summary(code: str, request: Request, user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    """AI: differences of content / configuration between the quotations (not prices: those are computed)."""
    r = _request(db, code)
    if db.query(Quotation).filter_by(request_id=r.id).count() < 2:
        raise HTTPException(409, "Cần ít nhất 2 báo giá để so sánh.")
    cfg = db.get(SpendAiConfig, 1)
    try:
        ai_platform.check(db, "quote_compare", user)
    except ai_platform.AiBlocked as exc:
        raise HTTPException(409, str(exc)) from exc
    payload = ai_payload(db, r)
    service.audit(db, user, request, "spend.quote.ai_summary", code=r.code, vendors=[v["ncc"] for v in payload["bao_gia"]])
    db.commit()                                          # the outbound send is recorded even if the call fails
    try:
        res, _ = ai_platform.run(db, user, "quote_compare", lambda: ai.compare_quotes(cfg, payload))
    except ai_platform.AiBlocked as exc:
        raise HTTPException(409, str(exc)) from exc
    except ai.AiError as exc:
        raise HTTPException(422, str(exc)) from exc
    r.ai_summary = json.dumps(res, ensure_ascii=False)
    r.ai_summary_at, r.ai_summary_by = dt.datetime.utcnow(), user.username
    db.commit()
    return _detail(db, r)


@router.get("/price-history", summary="Lịch sử giá theo mặt hàng")
def price_history(q: str, user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    """Unit prices of an item (model or words of the description) across verified quotations, vendors and years."""
    term = " ".join(re.sub(r"[%_\\]+", " ", q or "").split())[:80]     # wildcards are never user-controlled
    if len(term) < 3:
        _bad("Nhập ít nhất 3 ký tự (model hoặc tên hàng).")
    like = f"%{term}%"
    rows = (db.query(QuotationLine, Quotation, QuoteRequest)
            .join(Quotation, Quotation.id == QuotationLine.quotation_id)
            .join(QuoteRequest, QuoteRequest.id == Quotation.request_id)
            .filter(Quotation.state == "verified", QuotationLine.line_type == "item")
            .filter((QuotationLine.model.ilike(like)) | (QuotationLine.description.ilike(like)))
            .order_by(QuoteRequest.id.desc()).limit(300).all())
    vendors = {v.id: v for v in db.query(SpendVendor).filter(SpendVendor.id.in_({q_.vendor_id for _, q_, _ in rows} or {0}))}
    items, points = [], []
    for l, q_, r in rows:
        when = q_.quote_date or (q_.verified_at.date() if q_.verified_at else None)
        price = _line_vnd(l, q_)["unitPriceVnd"]
        items.append({"date": _iso(when), "year": when.year if when else None, "vendor": service.vendor_label(vendors.get(q_.vendor_id)),
                      "request": r.code, "requestTitle": r.title, "description": l.description, "model": l.model, "unit": l.unit,
                      "qty": _num(l.qty), "unitPriceVnd": price, "selected": r.selected_quotation_id == q_.id})
        if price is not None and when:
            points.append((l.model, when.year, price))
    return {"items": items, "truncated": len(rows) == 300,
            "byModel": prices.year_stats(points)}


def _selected(db: Session, r: QuoteRequest) -> Quotation:
    if r.status != "selected" or not r.selected_quotation_id:
        raise HTTPException(409, "Gói chưa chọn nhà cung cấp.")
    q = db.get(Quotation, r.selected_quotation_id)
    if q is None:
        raise HTTPException(409, "Báo giá được chọn không còn.")
    return q


@router.post("/quotes/{code}/capex", summary="Tạo Capex từ báo giá đã chốt")
def create_capex_from_quote(code: str, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_spend("editor")),
                            db: Session = Depends(get_db, scope="function")):
    """Capex project from the selected quotation: one item per line, or one item for the whole quotation."""
    from . import spend_capex
    r = db.query(QuoteRequest).filter(QuoteRequest.code == code).with_for_update().first() or _request(db, code)
    q = _selected(db, r)
    if r.capex_project_id:
        raise HTTPException(409, "Gói đã gắn dự án Capex.")
    if r.opex_id:
        raise HTTPException(409, f"Gói đã gắn khoản Opex {db.get(OpexItem, r.opex_id).code}.")
    v = db.get(SpendVendor, q.vendor_id)
    vat = Decimal(q.vat_pct) if q.vat_pct is not None else Decimal(10)
    mode = data.get("mode") or "total"
    if mode not in ("total", "lines"):
        _bad("Cách tạo hạng mục không hợp lệ.")
    base = {"categoryId": data.get("categoryId"), "vendorId": v.id, "vatPct": str(vat),
            "coverageYears": data.get("coverageYears") or 0, "startDate": data.get("startDate")}
    if mode == "lines":
        lines = [l for l in _lines(db, q) if l.line_type == "item"]
        if len(lines) > capex.MAX_ITEMS:
            _bad(f"Báo giá có {len(lines)} dòng (tối đa {capex.MAX_ITEMS}) — chọn tạo 1 hạng mục tổng.")
        items = []
        for l in lines:
            amt = _line_vnd(l, q)["amountVnd"]
            if not amt or amt < 0:
                continue
            qty = int(l.qty) if l.qty is not None and Decimal(l.qty) == int(l.qty) and l.qty > 0 else 1
            items.append({**base, "description": (f"{l.description} {l.model or ''}").strip()[:255], "quantity": qty, "amountNet": amt})
        if not items:
            _bad("Báo giá không có dòng hàng có giá trị — chọn tạo 1 hạng mục tổng.")
        if any(l.line_type == "discount" for l in _lines(db, q)):
            _bad("Báo giá có dòng chiết khấu — chọn tạo 1 hạng mục tổng để khớp giá trị sau chiết khấu.")
    else:
        sub = _quotation_out(db, q, {v.id: v})["subtotalVnd"]
        if not sub:
            _bad("Báo giá chưa có giá trị trước VAT.")
        items = [{**base, "description": f"{r.title} — {service.vendor_label(v)}"[:255], "quantity": 1, "amountNet": sub}]
    body = {"name": service._text(data.get("name"), "tên dự án", 255) or r.title, "description": f"Tạo từ gói báo giá {r.code}.",
            "fiscalYear": data.get("fiscalYear") or int(r.code.split("-")[1]), "goLiveDate": data.get("goLiveDate"), "items": items}
    cfg = spend_settings.load(db)
    p = CapexProject(status="draft", created_by=user.username, row_version=1)
    spend_capex._apply_project(db, p, body, cfg)
    p.code = codes.next_code(db, "capex", p.fiscal_year)
    db.add(p)
    db.flush()
    capex.apply_items(db, p, items, user, request)
    r.capex_project_id = p.id
    service.audit(db, user, request, "spend.quote.to_capex", code=r.code, capex=p.code, mode=mode, items=len(items))
    service.commit_or_409(db, "Không tạo được mã Capex (trùng do thao tác đồng thời) — thử lại.")
    return {**_detail(db, r), "capexCode": p.code}


@router.post("/quotes/{code}/contract", summary="Tạo hợp đồng từ báo giá đã chốt")
def create_contract_from_quote(code: str, request: Request, user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    r = db.query(QuoteRequest).filter(QuoteRequest.code == code).with_for_update().first() or _request(db, code)
    q = _selected(db, r)
    if not (r.capex_project_id or r.opex_id):
        raise HTTPException(409, "Gắn dự án Capex hoặc khoản Opex cho gói trước.")
    v = db.get(SpendVendor, q.vendor_id)
    if r.opex_id:
        opx = db.get(OpexItem, r.opex_id)
        link, owner, year = {"opex_id": opx.id}, opx, opx.fiscal_year
    else:
        cpx = db.get(CapexProject, r.capex_project_id)
        link, owner, year = {"capex_project_id": cpx.id}, cpx, cpx.fiscal_year
    existing = db.query(Contract).filter_by(vendor_id=v.id, **link).first()
    if existing:
        raise HTTPException(409, f"Đã có hợp đồng {existing.code} với {service.vendor_label(v)} cho {owner.code}.")
    c = Contract(title=f"Hợp đồng {r.title} — {service.vendor_label(v)}"[:255], status="draft", current_version_no=0,
                 created_by=user.username, vendor_id=v.id, note=f"Tạo từ gói báo giá {r.code}.", **link)
    try:
        c.code = codes.next_code(db, "contract", year)
        db.add(c)
        service.audit(db, user, request, "spend.quote.to_contract", code=r.code, contract=c.code)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Không tạo được mã hợp đồng — thử lại.") from exc
    return {**_detail(db, r), "contractCode": c.code}
