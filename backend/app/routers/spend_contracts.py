"""Chi phí & Hợp đồng — contracts with immutable versions (one branch), comparison, Final / Signed,
and the delayed purge of old version files."""
import datetime as dt
import json
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..features import require_feature
from ..models import AuditLog, User
from ..pagination import paginate
from ..spend import codes, contracts, execution, files, payments as payment_ops, prices, service, settings as spend_settings, workflow
from ..spend.models import (
    EDITOR_PARTIES, CapexProject, Contract, ContractVersion, OpexItem, Proposal, ProposalContract, ProposalOpex, Quotation,
    QuoteRequest, SpendFile, SpendVendor,
)
from ..shared.errors import bad as _bad
from ..spend.roles import require_spend
from ..timeutil import to_iso_utc

router = APIRouter(prefix="/api/spend/contracts", tags=["spend-contracts"], dependencies=[Depends(require_feature("spend"))])


def _summary(c: Contract, links: Dict[str, Any], vendor: Optional[str], budget: Optional[int]) -> Dict[str, Any]:
    value, overridden, source = payment_ops.contract_value_info(c, budget, links)
    return {
        "id": c.id, "code": c.code, "title": c.title, "status": c.status, "statusLabel": contracts.STATUS_LABELS[c.status],
        "vendorId": c.vendor_id, "vendorName": vendor, **links, "value": value, "valueOverridden": overridden,
        "valueSource": source,
        "currentVersion": c.current_version_no, "finalVersion": c.final_version_no,
        "purgeDueAt": to_iso_utc(c.purge_due_at), "purgeCancelledAt": to_iso_utc(c.purge_cancelled_at),
        "purgeCancelledBy": c.purge_cancelled_by, "purgeDoneAt": to_iso_utc(c.purge_done_at),
        "updatedAt": to_iso_utc(c.updated_at or c.created_at), "updatedBy": c.updated_by or c.created_by,
    }


def _links(db: Session, rows: List[Contract]) -> Dict[int, Dict[str, Any]]:
    opex_ids = {c.opex_id for c in rows if c.opex_id}
    cpx_ids = {c.capex_project_id for c in rows if c.capex_project_id}
    opex = {o.id: o for o in db.query(OpexItem).filter(OpexItem.id.in_(opex_ids))} if opex_ids else {}
    cpx = {p.id: p for p in db.query(CapexProject).filter(CapexProject.id.in_(cpx_ids))} if cpx_ids else {}
    out = {}
    for c in rows:
        if c.opex_id:
            o = opex.get(c.opex_id)
            out[c.id] = {"linkKind": "opex", "linkCode": o.code if o else None, "linkTitle": o.title if o else None}
        else:
            p = cpx.get(c.capex_project_id)
            out[c.id] = {"linkKind": "capex", "linkCode": p.code if p else None, "linkTitle": p.name if p else None}
    return out


def _flow_related(db: Session, c: Contract, link: Dict[str, Any]) -> Dict[str, Any]:
    """Contract step + step bar of the parent line (same source as the Opex / Capex wizard) + the records around the contract.
    Budget and facts come from one `workflow.for_lines` read."""
    kind, line_id = payment_ops.budget_key(c)
    facts: Dict[Any, Any] = {}
    w = workflow.for_lines(db, **{f"{kind}_ids": [line_id]}, facts=facts)[(kind, line_id)]
    f = facts[(kind, line_id)]
    return {
        "budget": f["budget"],
        "step": workflow.contract_step(next(x for x in f["contracts"] if x["id"] == c.id)),
        "flow": {**workflow.short(w), "steps": w["steps"]},
        "related": {
            "line": {"kind": kind, "code": link["linkCode"], "title": link["linkTitle"]},
            "proposals": [{"code": p.code, "subject": p.subject, "status": p.status, "statusLabel": workflow.PROPOSAL_LABELS[p.status]}
                          for p in db.query(Proposal).join(ProposalContract, ProposalContract.proposal_id == Proposal.id)
                          .filter(ProposalContract.contract_id == c.id).order_by(Proposal.id)],
            "quotes": workflow.refs(db, kind, db.get(OpexItem if kind == "opex" else CapexProject, line_id))["quotes"],
        },
    }


def _detail(db: Session, c: Contract) -> Dict[str, Any]:
    vendor = db.get(SpendVendor, c.vendor_id) if c.vendor_id else None
    versions = db.query(ContractVersion).filter_by(contract_id=c.id).order_by(ContractVersion.version_no).all()
    fl = {f.id: f for f in db.query(SpendFile).filter(SpendFile.id.in_([v.file_id for v in versions] + [c.signed_file_id or 0]))}
    signed = fl.get(c.signed_file_id)
    link = _links(db, [c])[c.id]
    flow = _flow_related(db, c, link)
    return {
        **_summary(c, link, vendor.name if vendor else None, flow.pop("budget")), **flow,
        "note": c.note, "createdBy": c.created_by, "createdAt": to_iso_utc(c.created_at),
        "finalizedAt": to_iso_utc(c.finalized_at), "finalizedBy": c.finalized_by,
        "signedAt": to_iso_utc(c.signed_at), "signedBy": c.signed_by,
        "signedFile": service.file_out(signed) if signed else None,
        "versions": [{
            "versionNo": v.version_no, "party": v.editor_party, "partyLabel": contracts.PARTY_LABELS[v.editor_party],
            "note": v.note, "uploadedBy": v.uploaded_by, "uploadedAt": to_iso_utc(v.uploaded_at),
            "file": service.file_out(fl[v.file_id]) if v.file_id in fl else None,
            "hasText": v.text_content is not None, "isFinal": v.version_no == c.final_version_no,
        } for v in reversed(versions)],
    }


def _touch(c: Contract, user: User) -> None:
    c.updated_at, c.updated_by = dt.datetime.utcnow(), user.username


def _proposal_for(db: Session, code: str, opex: Optional[OpexItem], capex: Optional[CapexProject]) -> Proposal:
    """The tờ trình named at creation must be about the same Opex item / Capex project as the contract."""
    p = db.query(Proposal).filter_by(code=code).first()
    if not p:
        raise HTTPException(400, f"Không có tờ trình {code}.")
    if p.status != "approved":
        raise HTTPException(400, f"Tờ trình {code} chưa được duyệt.")
    ok = (p.capex_project_id == capex.id) if capex else bool(db.get(ProposalOpex, (p.id, opex.id)))
    if not ok:
        raise HTTPException(400, f"Tờ trình {code} không thuộc cùng khoản Opex / dự án Capex với hợp đồng.")
    return p


def _chosen_quote(db: Session, p: Proposal) -> Optional[Quotation]:
    """Quotation selected in the proposal's quote package; None when the proposal spans several Opex items (no single total)."""
    if not p.quote_request_id or db.query(ProposalOpex).filter_by(proposal_id=p.id).count() > 1:
        return None
    r = db.get(QuoteRequest, p.quote_request_id)
    return db.get(Quotation, r.selected_quotation_id) if r and r.selected_quotation_id else None


# ---------------------------------------------------------------- list / create
@router.get("", summary="Danh sách hợp đồng")
def list_contracts(response: Response, status: Optional[str] = None, opex: Optional[str] = None, capex: Optional[str] = None,
                   q: Optional[str] = None, offset: int = Query(default=0, ge=0), limit: int = Query(default=500, ge=1, le=2000),
                   user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    """Newest first. Paged (audit API-05): the body stays a list, X-Total-Count / X-Has-More carry the total."""
    qry = db.query(Contract)
    if status in contracts.STATUS_LABELS:
        qry = qry.filter(Contract.status == status)
    if opex:
        qry = qry.filter(Contract.opex_id.in_(db.query(OpexItem.id).filter(OpexItem.code == opex)))
    if capex:
        qry = qry.filter(Contract.capex_project_id.in_(db.query(CapexProject.id).filter(CapexProject.code == capex)))
    if q:
        like = f"%{q.strip()[:100]}%"
        qry = qry.filter(Contract.code.ilike(like) | Contract.title.ilike(like))
    rows = paginate(qry.order_by(Contract.id.desc()), response, offset, limit)
    links = _links(db, rows)
    vendors = dict(db.query(SpendVendor.id, SpendVendor.name).filter(SpendVendor.id.in_({c.vendor_id for c in rows if c.vendor_id})))
    money = execution.by_contract(db, [c.id for c in rows])
    budget = execution.budgets(db, {c.opex_id for c in rows if c.opex_id}, {c.capex_project_id for c in rows if c.capex_project_id})
    facts = workflow.contract_facts(db, rows)
    key = payment_ops.budget_key
    late = payment_ops.overdue_by_contract(db, [c.id for c in rows])
    out = [{**_summary(c, links[c.id], vendors.get(c.vendor_id), budget.get(key(c))), "scheduled": money[c.id]["scheduled"],
            "paid": money[c.id]["paid"], "overdue": late.get(c.id, (0, 0))[0], "linkBudget": budget.get(key(c)),
            "step": workflow.contract_step(facts[c.id])} for c in rows]
    for o in out:
        o["scheduleOver"] = payment_ops.schedule_over(o["value"], o["scheduled"])
    return out


@router.get("/steps", summary="Đếm hợp đồng theo bước")
def count_steps(user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    """Every contract (no filter, no paging) bucketed by its next step and counted when its schedule exceeds its value."""
    rows = db.query(Contract).all()
    facts = workflow.contract_facts(db, rows)
    counts = dict.fromkeys(("upload", "finalize", "sign", "schedule", "submit", "pay", "done"), 0)
    for f in facts.values():
        counts[workflow.contract_step(f)["key"]] += 1
    over = payment_ops.schedule_overs(db, rows)
    late = payment_ops.overdue_by_contract(db, [c.id for c in rows])
    codes = {c.id: c.code for c in rows}
    return {"total": len(facts), "counts": counts, "scheduleOver": sum(1 for v in over.values() if v),
            "overdue": {"count": sum(n for n, _ in late.values()), "amount": sum(a for _, a in late.values()),
                        "codes": sorted(codes[i] for i in late)}}


@router.post("", summary="Tạo hợp đồng")
def create_contract(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_spend("editor")),
                    db: Session = Depends(get_db, scope="function")):
    title = service._text(data.get("title"), "tên hợp đồng", 255, required=True, field="title")
    opex_code, capex_code = (data.get("opexCode") or "").strip(), (data.get("capexCode") or "").strip()
    if bool(opex_code) == bool(capex_code):
        _bad("Hợp đồng phải gắn với đúng một mã Opex hoặc một mã Capex.", "opexCode" if opex_code else "capexCode")
    c = Contract(title=title, status="draft", current_version_no=0, created_by=user.username,
                 note=service._text(data.get("note"), "ghi chú", 5000))
    if opex_code:
        o = db.query(OpexItem).filter_by(code=opex_code).first()
        if not o:
            _bad(f"Không có khoản Opex {opex_code}.", "opexCode")
        c.opex_id, c.vendor_id, year = o.id, o.vendor_id, o.fiscal_year
    else:
        p = db.query(CapexProject).filter_by(code=capex_code).first()
        if not p:
            _bad(f"Không có dự án Capex {capex_code}.", "capexCode")
        c.capex_project_id, year = p.id, p.fiscal_year
    proposal = _proposal_for(db, str(data["proposalCode"]).strip(), o if opex_code else None, None if opex_code else p) \
        if data.get("proposalCode") else None
    q = _chosen_quote(db, proposal) if proposal else None
    if q:
        c.vendor_id = q.vendor_id
        total = prices.quote_total_vnd(q)
        if total and q.stated_vat is not None:      # a total without a stated VAT may be pre-VAT: not a safe contract value
            req = db.get(QuoteRequest, q.request_id)
            c.value_amount, c.value_note = total, f"Theo báo giá {service.vendor_label(db.get(SpendVendor, q.vendor_id))} · {req.code}"
    if data.get("value") is not None:
        c.value_amount, c.value_note = payment_ops.positive_money(data["value"]), service._text(data.get("valueNote"), "nguồn giá trị", 255)
    if data.get("vendorId") or data.get("vendorName"):
        c.vendor_id = service.resolve_vendor(db, data, user, request)
    if opex_code and c.vendor_id is None:
        _bad("Chọn nhà cung cấp cho hợp đồng.", "vendorName")
    c.code = codes.next_code(db, "contract", year)
    db.add(c)
    db.flush()
    if proposal:
        contracts.link_proposal(db, user, request, proposal, c)
    service.audit(db, user, request, "spend.contract.create", code=c.code, title=title, opex=opex_code or None, capex=capex_code or None,
                  value=c.value_amount, proposal=proposal.code if proposal else None)
    service.commit_or_409(db, "Không tạo được mã hợp đồng (trùng do thao tác đồng thời) — thử lại.")
    return _detail(db, c)


@router.get("/{code}", summary="Chi tiết một hợp đồng")
def get_contract(code: str, user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    return _detail(db, service.contract_by_code(db, code))


@router.put("/{code}", summary="Sửa hợp đồng")
def update_contract(code: str, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_spend("editor")),
                    db: Session = Depends(get_db, scope="function")):
    """Title, vendor and note only; the link to Opex / Capex never changes (create a new contract)."""
    c = service.contract_by_code(db, code)
    if c.status in ("final", "signed"):
        raise HTTPException(409, "Hợp đồng đã chốt / đã ký không sửa được thông tin.")
    c.title = service._text(data.get("title"), "tên hợp đồng", 255, required=True)
    c.note = service._text(data.get("note"), "ghi chú", 5000)
    if data.get("vendorId") or data.get("vendorName"):
        c.vendor_id = service.resolve_vendor(db, data, user, request)
    _touch(c, user)
    service.audit(db, user, request, "spend.contract.update", code=c.code, title=c.title)
    db.commit()
    return _detail(db, c)


@router.put("/{code}/value", summary="Sửa giá trị hợp đồng")
def set_value(code: str, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_spend("approver")),
              db: Session = Depends(get_db, scope="function")):
    """Any status, signed included: the signed value may differ from the quotation. null = back to the Opex / Capex budget."""
    c = service.contract_by_code(db, code)
    if "value" not in data:
        raise HTTPException(400, "Thiếu trường value (null = quay về ngân sách khoản Opex / dự án Capex).")
    before = {"value": c.value_amount, "note": c.value_note}
    c.value_amount = None if data.get("value") is None else payment_ops.positive_money(data["value"])
    c.value_note = service._text(data.get("note"), "nguồn giá trị", 255) if c.value_amount is not None else None
    _touch(c, user)
    service.audit(db, user, request, "spend.contract.value", code=c.code, before=before, after={"value": c.value_amount, "note": c.value_note})
    db.commit()
    return _detail(db, c)


# ---------------------------------------------------------------- versions
@router.post("/{code}/versions", summary="Tải lên phiên bản mới của hợp đồng")
async def upload_version(code: str, request: Request, file: UploadFile = File(...), editorParty: str = Form(...),
                         baseVersion: int = Form(...), note: Optional[str] = Form(default=None),
                         user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    c = service.contract_by_code(db, code)
    if c.status not in ("draft", "negotiating"):
        raise HTTPException(409, "Hợp đồng đã chốt — không nhận version mới.")
    if editorParty not in EDITOR_PARTIES:
        raise HTTPException(400, "Bên chỉnh sửa phải là Legal, Finance hoặc Đối tác.")
    if baseVersion != c.current_version_no:
        raise HTTPException(409, f"Đã có version v{c.current_version_no} mới hơn bản bạn đang sửa (v{baseVersion}) — "
                                 f"tải v{c.current_version_no} về, cập nhật rồi upload lại.")
    data = await files.read_upload(file)
    try:
        paragraphs = contracts.docx_paragraphs(data) if data[:4] == b"PK\x03\x04" else None
    except contracts.DocxTextError as exc:
        raise HTTPException(415, str(exc)) from exc
    row, tmp, final = files.store(db, data, file.filename, user.username, allowed=(files.DOCX,))
    try:
        # Single branch: only the request that still sees `baseVersion` as current moves it forward.
        res = db.execute(update(Contract).where(Contract.id == c.id, Contract.current_version_no == baseVersion,
                                                Contract.status.in_(("draft", "negotiating")))
                         .values(current_version_no=baseVersion + 1, updated_at=dt.datetime.utcnow(), updated_by=user.username,
                                 status="negotiating" if baseVersion + 1 >= 2 else Contract.status))
        if res.rowcount != 1:
            raise HTTPException(409, "Một version khác vừa được upload — tải bản mới nhất rồi thử lại.")
        db.add(ContractVersion(contract_id=c.id, version_no=baseVersion + 1, editor_party=editorParty, file_id=row.id,
                               text_content=json.dumps(paragraphs, ensure_ascii=False),
                               note=service._text(note, "ghi chú", 1000), uploaded_by=user.username))
        service.audit(db, user, request, "spend.contract.version", code=c.code, version=baseVersion + 1, party=editorParty,
                      file=row.original_name, sha256=row.sha256)
        db.commit()
        files.finalize(tmp, final)
    except IntegrityError as exc:
        db.rollback()
        files.discard(tmp)
        raise HTTPException(409, "Một version khác vừa được upload — tải bản mới nhất rồi thử lại.") from exc
    except Exception:
        db.rollback()
        files.discard(tmp)
        raise
    db.refresh(c)
    return _detail(db, c)


@router.get("/{code}/diff", summary="So sánh hai phiên bản hợp đồng")
def diff_versions(code: str, from_: int = Query(alias="from", ge=1), to: int = Query(ge=1),
                  user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    c = service.contract_by_code(db, code)
    if from_ >= to:
        raise HTTPException(400, "Chọn version cũ hơn ở “từ” và mới hơn ở “đến”.")
    rows = (db.query(ContractVersion).filter(ContractVersion.contract_id == c.id, ContractVersion.version_no >= from_,
                                             ContractVersion.version_no <= to).order_by(ContractVersion.version_no).all())
    if len(rows) != to - from_ + 1:
        raise HTTPException(404, "Không có đủ các version trong khoảng này.")
    chain = []
    for v in rows:
        paras = contracts.paragraphs_of(v)
        if paras is None:
            raise HTTPException(410, f"Nội dung v{v.version_no} đã bị xoá theo chính sách lưu trữ — không so sánh được.")
        chain.append((v.version_no, v.editor_party, paras))
    out = contracts.compare(chain)
    out.update({"from": from_, "to": to, "parties": contracts.PARTY_LABELS,
                "versions": [{"versionNo": v.version_no, "party": v.editor_party, "uploadedBy": v.uploaded_by,
                              "uploadedAt": to_iso_utc(v.uploaded_at)} for v in rows]})
    return out


@router.post("/{code}/diff/ai", summary="Tóm tắt bằng AI khác biệt giữa hai phiên bản hợp đồng")
def diff_ai_summary(code: str, from_: int = Query(alias="from", ge=1), to: int = Query(ge=1),
                    user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    """A8 — AI summary of the from→to changes (topic, risk for the buyer). Same access as the diff."""
    from .. import ai_advanced, ai_platform
    from ..shared import ai_transport as transport
    diff = diff_versions(code, from_, to, user, db)
    try:
        return ai_advanced.contract_summary(db, user, diff)
    except ai_platform.AiBlocked as exc:
        raise HTTPException(409, str(exc)) from exc
    except transport.AiError as exc:
        raise HTTPException(422, str(exc)) from exc


# ---------------------------------------------------------------- status
@router.post("/{code}/negotiate", summary="Chuyển hợp đồng sang đàm phán")
def start_negotiation(code: str, request: Request, user: User = Depends(require_spend("editor")), db: Session = Depends(get_db, scope="function")):
    c = service.contract_by_code(db, code)
    if c.status != "draft":
        raise HTTPException(409, "Chỉ hợp đồng nháp mới chuyển sang đàm phán.")
    c.status = "negotiating"
    _touch(c, user)
    service.audit(db, user, request, "spend.contract.status", code=c.code, status=["draft", "negotiating"])
    db.commit()
    return _detail(db, c)


@router.post("/{code}/finalize", summary="Chốt phiên bản hợp đồng")
def finalize(code: str, request: Request, data: Dict[str, Any] = Body(default={}), user: User = Depends(require_spend("approver")),
             db: Session = Depends(get_db, scope="function")):
    c = service.contract_by_code(db, code)
    if c.status not in ("draft", "negotiating"):
        raise HTTPException(409, "Hợp đồng đã chốt.")
    if c.current_version_no < 1:
        raise HTTPException(409, "Chưa có version nào để chốt.")
    no = int(data.get("versionNo") or c.current_version_no)
    if not db.query(ContractVersion.id).filter_by(contract_id=c.id, version_no=no).first():
        raise HTTPException(400, f"Không có version v{no}.")
    cfg = spend_settings.load(db)
    before, seen_versions = c.status, c.current_version_no
    now = dt.datetime.utcnow()
    # One conditional UPDATE: a version uploaded (or a finalize / status change) since this request read the contract
    # → 409, instead of fixing an older version and purging the newer upload.
    res = db.execute(update(Contract).where(Contract.id == c.id, Contract.status == before,
                                            Contract.current_version_no == seen_versions)
                     .values(status="final", final_version_no=no, finalized_at=now, finalized_by=user.username,
                             purge_due_at=now + dt.timedelta(days=cfg.purge_days), purge_cancelled_at=None,
                             purge_cancelled_by=None, updated_at=now, updated_by=user.username)
                     .execution_options(synchronize_session=False))
    if res.rowcount != 1:
        raise HTTPException(409, "Hợp đồng vừa được người khác thay đổi (version mới / trạng thái) — tải lại rồi thử lại.")
    db.expire(c)
    service.audit(db, user, request, "spend.contract.finalize", code=c.code, status=[before, "final"], finalVersion=no,
                  purgeDueAt=c.purge_due_at)
    db.commit()
    return _detail(db, c)


@router.post("/{code}/sign", summary="Tải bản ký và đánh dấu hợp đồng đã ký")
async def sign(code: str, request: Request, file: UploadFile = File(...), signedAt: Optional[str] = Form(default=None),
               user: User = Depends(require_spend("approver")), db: Session = Depends(get_db, scope="function")):
    """Signed scan after Final, or straight away for an old contract archived without Word versions."""
    c = service.contract_by_code(db, code)
    direct = c.status in ("draft", "negotiating") and c.current_version_no == 0
    if c.status != "final" and not direct:
        raise HTTPException(409, "Chỉ hợp đồng đã chốt Final, hoặc hợp đồng chưa có phiên bản Word nào, mới cập nhật bản ký.")
    before, seen_versions = c.status, c.current_version_no
    signed_on = service.past_date(signedAt, "Ngày ký") if signedAt else None
    data = await files.read_upload(file)
    row, tmp, final = files.store(db, data, file.filename, user.username, allowed=(files.PDF,))
    try:
        now = dt.datetime.utcnow()
        signed_at = dt.datetime.combine(signed_on, dt.time(5, 0)) if signed_on else now      # 12:00 VN
        # Conditional UPDATE: a Word version uploaded meanwhile (or another sign) → 409 instead of signing over it.
        res = db.execute(update(Contract).where(Contract.id == c.id, Contract.status == before,
                                                Contract.current_version_no == seen_versions)
                         .values(status="signed", signed_file_id=row.id, signed_at=signed_at, signed_by=user.username,
                                 updated_at=now, updated_by=user.username)
                         .execution_options(synchronize_session=False))
        if res.rowcount != 1:
            raise HTTPException(409, "Hợp đồng vừa được người khác thay đổi — tải lại rồi thử lại.")
        db.expire(c)
        service.audit(db, user, request, "spend.contract.sign", code=c.code, status=[before, "signed"], direct=direct or None,
                      signedAt=signed_on.isoformat() if signed_on else None, file=row.original_name, sha256=row.sha256)
        db.commit()
        files.finalize(tmp, final)
    except Exception:
        db.rollback()
        files.discard(tmp)
        raise
    return _detail(db, c)


@router.post("/{code}/purge/cancel", summary="Huỷ lịch xoá vĩnh viễn hợp đồng")
def cancel_purge(code: str, request: Request, user: User = Depends(require_spend("admin")), db: Session = Depends(get_db, scope="function")):
    c = service.contract_by_code(db, code)
    if c.purge_due_at is None or c.purge_done_at is not None:
        raise HTTPException(409, "Không có lịch xoá nào đang chờ.")
    c.purge_cancelled_at, c.purge_cancelled_by = dt.datetime.utcnow(), user.username
    _touch(c, user)
    service.audit(db, user, request, "spend.contract.purge_cancel", code=c.code)
    db.commit()
    return _detail(db, c)


@router.post("/{code}/purge/resume", summary="Khôi phục lịch xoá vĩnh viễn hợp đồng")
def resume_purge(code: str, request: Request, user: User = Depends(require_spend("admin")), db: Session = Depends(get_db, scope="function")):
    c = service.contract_by_code(db, code)
    if c.purge_cancelled_at is None or c.purge_done_at is not None:
        raise HTTPException(409, "Lịch xoá không ở trạng thái đã huỷ.")
    c.purge_cancelled_at = c.purge_cancelled_by = None
    c.purge_due_at = max(c.purge_due_at, dt.datetime.utcnow())
    _touch(c, user)
    service.audit(db, user, request, "spend.contract.purge_resume", code=c.code)
    db.commit()
    return _detail(db, c)


@router.get("/{code}/history", summary="Lịch sử thay đổi của hợp đồng")
def contract_history(code: str, user: User = Depends(require_spend("viewer")), db: Session = Depends(get_db, scope="function")):
    c = service.contract_by_code(db, code)
    rows = (db.query(AuditLog).filter(AuditLog.action.like("spend.contract.%"), AuditLog.detail.like(f'%"code": "{c.code}"%'))
            .order_by(AuditLog.at.desc()).limit(200).all())
    return [{"at": to_iso_utc(r.at), "username": r.username, "action": r.action, "detail": r.detail} for r in rows]


@router.delete("/{code}", summary="Xoá hợp đồng")
def delete_contract(code: str, request: Request, user: User = Depends(require_spend("admin")), db: Session = Depends(get_db, scope="function")):
    c = service.contract_by_code(db, code)
    if c.status in ("final", "signed"):
        raise HTTPException(409, "Hợp đồng đã chốt / đã ký không xoá được.")
    versions = db.query(ContractVersion).filter_by(contract_id=c.id).all()
    fl = db.query(SpendFile).filter(SpendFile.id.in_([v.file_id for v in versions])).all() if versions else []
    service.audit(db, user, request, "spend.contract.delete", code=c.code, title=c.title,
                  files=[{"name": f.original_name, "sha256": f.sha256} for f in fl])
    from ..spend.models import ContractPayment, PaymentDocument
    payments = db.query(ContractPayment).filter(ContractPayment.contract_id == c.id).all()
    if any(pm.status != "pending" for pm in payments):
        raise HTTPException(409, "Hợp đồng đã có đợt nộp hồ sơ / đã thanh toán — không xoá được.")
    doc_files = [d.file_id for d in db.query(PaymentDocument).filter(PaymentDocument.payment_id.in_([pm.id for pm in payments] or [0]))
                 if d.file_id]
    db.query(PaymentDocument).filter(PaymentDocument.payment_id.in_([pm.id for pm in payments] or [0])).delete(synchronize_session=False)
    for pm in payments:
        db.delete(pm)
    fl += db.query(SpendFile).filter(SpendFile.id.in_(doc_files)).all() if doc_files else []
    db.query(ProposalContract).filter(ProposalContract.contract_id == c.id).delete(synchronize_session=False)
    for v in versions:
        db.delete(v)
    db.flush()
    for f in fl:
        db.delete(f)
    db.delete(c)
    db.commit()
    for f in fl:
        files.remove(f)
    return {"ok": True}


@router.post("/purge/run", summary="Chạy xoá vĩnh viễn các hợp đồng đã đến hạn")
def run_purge(request: Request, user: User = Depends(require_spend("admin")), db: Session = Depends(get_db, scope="function")):
    """Run the purge now (the daily job does it too); only contracts whose waiting time is over."""
    service.audit(db, user, request, "spend.contract.purge_run")
    db.commit()
    return {"purged": contracts.purge_due(db, username=user.username)}
