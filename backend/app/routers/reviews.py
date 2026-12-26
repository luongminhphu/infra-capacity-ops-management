"""Cài đặt → Rà soát owner (ICO v2 G3a): review campaigns, their items and the e-mails (preview / outbox).

GET  /api/reviews                                   — campaigns (owner admin)
POST /api/reviews {periodLabel?, dueDays?, dryRun?} — open a campaign now (admin; one per period)
GET  /api/reviews/{id}                              — counts, VMs without owner, e-mails (owner admin)
GET  /api/reviews/{id}/items?owner=&flagged=        — items (owner admin)
GET  /api/reviews/{id}/notices/{nid}                — one e-mail: subject, text, HTML (preview; owner admin)
POST /api/reviews/{id}/send                         — leave dry run and send the e-mails (admin; 409 on a batched parent)
POST /api/reviews/{id}/batches {systemIds, due}     — batched parent: a child campaign for the chosen systems (admin)
GET  /api/reviews/{id}/batch-candidates             — systems that can be chosen + the batch they are already in
POST /api/reviews/{id}/close                        — close a batched parent once its batches are closed (admin)"""
import datetime as dt
import json
from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..database import get_db
from ..downloads import attachment
from .. import vm_ip
from ..models import User
from ..owners import review
from ..owners.models import ReviewCampaign, ReviewItem, ReviewNotice, System, SystemMember
from ..cmdb.models import Ci
from ..security import require_admin
from .owners import require_owner_admin

router = APIRouter(prefix="/api/reviews", tags=["owner-reviews"])


def _c(db: Session, cid: int) -> ReviewCampaign:
    c = db.get(ReviewCampaign, cid)
    if c is None:
        raise HTTPException(404, "Không có kỳ rà soát này.")
    return c


def _out(c: ReviewCampaign) -> Dict[str, Any]:
    return {"id": c.id, "periodLabel": c.period_label, "openedAt": c.opened_at.isoformat() + "Z", "openedBy": c.opened_by,
            "dueAt": c.due_at.isoformat(), "closedAt": c.closed_at.isoformat() + "Z" if c.closed_at else None, "status": c.status,
            "dryRun": bool(c.dry_run), "itemCount": c.item_count, "portalLink": review.portal_link(c.id),
            "batched": bool(c.batched), "parentId": c.parent_id}


def _item(i: ReviewItem) -> Dict[str, Any]:
    return {"id": i.id, "ciId": i.ci_id, "vm": i.vm_name, "vcenterKey": i.vcenter_key, "systemCode": i.system_code,
            "systemName": i.system_name, "ownerEmail": i.owner_email, "signals": json.loads(i.signals or "{}"),
            "flagged": bool(i.flagged), "reasons": json.loads(i.reasons or "[]"), "decision": i.decision}


def _notice(n: ReviewNotice) -> Dict[str, Any]:
    return {"id": n.id, "recipient": n.recipient, "kind": n.kind, "status": n.status, "subject": n.subject, "vmCount": n.vm_count,
            "attempts": n.attempts, "sentAt": n.sent_at.isoformat() + "Z" if n.sent_at else None, "error": n.error}


@router.get("", summary="Danh sách kỳ rà soát owner gần đây")
def list_campaigns(user: User = Depends(require_owner_admin), db: Session = Depends(get_db, scope="function")):
    rows = db.query(ReviewCampaign).filter(ReviewCampaign.parent_id.is_(None)) \
        .order_by(ReviewCampaign.opened_at.desc(), ReviewCampaign.id.desc()).limit(50).all()
    kids: Dict[int, list] = {}
    parents = [c.id for c in rows if c.batched]
    if parents:
        for k in db.query(ReviewCampaign).filter(ReviewCampaign.parent_id.in_(parents), review.not_leftover()).order_by(ReviewCampaign.id):
            kids.setdefault(k.parent_id, []).append(k)
    all_kids = [k for ks in kids.values() for k in ks]
    stats = review.response_stats(db, [c.id for c in rows if not c.batched] + [k.id for k in all_kids])
    sent = review.sent_campaign_ids(db, [k.id for k in all_kids])

    def _resp(c: ReviewCampaign) -> Dict[str, Any]:
        o, d = stats.get(c.id, (0, 0))
        return {"owned": o, "decided": d}

    def _parent(c: ReviewCampaign) -> Dict[str, Any]:       # only the batches already e-mailed count in the rate
        done = [stats.get(k.id, (0, 0)) for k in kids.get(c.id, []) if k.id in sent]
        return {"owned": sum(o for o, _ in done), "decided": sum(d for _, d in done)}
    return {"items": [{**_out(c), **_parent(c), "children": [{**_out(k), **_resp(k), "sent": k.id in sent} for k in kids.get(c.id, [])]}
                      if c.batched else {**_out(c), **_resp(c)} for c in rows], "nextLabel": review.period_label(review.today_vn()),
            "startMonths": review.start_months(), "batchedDefault": bool(review.get_settings().review_batched)}


@router.post("", summary="Mở ngay kỳ rà soát owner")
def open_now(data: Dict[str, Any] = Body(default={}), user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    label = data.get("periodLabel")
    if label is not None and (not isinstance(label, str) or not 1 <= len(label.strip()) <= 16):
        raise HTTPException(422, "Tên kỳ 1–16 ký tự (vd 2027-H1).")
    batched = data.get("batched")
    if batched is not None and not isinstance(batched, bool):
        raise HTTPException(422, "batched phải là true / false.")
    due = data.get("dueDays")
    if due is not None and (not isinstance(due, int) or isinstance(due, bool) or not 1 <= due <= 120):
        raise HTTPException(422, "Hạn xác nhận 1–120 ngày.")
    dry = data.get("dryRun")
    if dry is not None and not isinstance(dry, bool):
        raise HTTPException(422, "dryRun phải là true / false.")
    try:
        c = review.open_campaign(db, label.strip() if label else None, due, dry, by=user.username, batched=batched)
    except review.Exists as exc:
        raise HTTPException(409, str(exc))
    except review.Invalid as exc:
        raise HTTPException(422, str(exc))
    return _out(c)


@router.post("/{cid}/batches", summary="Tạo đợt rà soát con cho nhóm hệ thống")
def create_batch(cid: int, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    ids = data.get("systemIds")
    if not isinstance(ids, list) or not ids or len(ids) > 2000 or not all(isinstance(i, int) and not isinstance(i, bool) for i in ids):
        raise HTTPException(422, "systemIds phải là danh sách số nguyên (1–2000).")
    try:
        due = dt.date.fromisoformat(str(data.get("due") or ""))
    except ValueError:
        raise HTTPException(422, "Hạn của đợt phải dạng yyyy-mm-dd.") from None
    try:
        return _out(review.create_batch(db, _c(db, cid), ids, due, user.username))
    except review.Conflict as exc:
        raise HTTPException(409, str(exc))
    except review.Invalid as exc:
        raise HTTPException(400, str(exc))


@router.get("/{cid}/batch-candidates", summary="Hệ thống có thể đưa vào đợt rà soát con")
def batch_candidates(cid: int, user: User = Depends(require_owner_admin), db: Session = Depends(get_db, scope="function")):
    c = _c(db, cid)
    if not c.batched:
        raise HTTPException(409, "Đây không phải kỳ theo đợt.")
    vms = dict(db.query(SystemMember.system_id, func.count(Ci.id)).join(Ci, Ci.id == SystemMember.ci_id)
               .filter(Ci.type == "vm", Ci.status == "active").group_by(SystemMember.system_id))
    used = dict(db.query(ReviewItem.system_id, func.min(ReviewCampaign.period_label)).join(ReviewCampaign, ReviewCampaign.id == ReviewItem.campaign_id)
                .filter(ReviewCampaign.parent_id == c.id, ReviewItem.system_id.isnot(None), review.not_leftover())
                .group_by(ReviewItem.system_id))
    rows = db.query(System).filter(System.status == "active", System.owner_email.isnot(None)).order_by(System.owner_email, System.code).all()
    return {"items": [{"id": s.id, "code": s.code, "name": s.name, "ownerEmail": s.owner_email, "vmCount": vms.get(s.id, 0),
                       "batch": used.get(s.id)} for s in rows if vms.get(s.id)]}


@router.post("/{cid}/close", summary="Đóng kỳ rà soát")
def close(cid: int, user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    try:
        return _out(review.close_parent(db, _c(db, cid), user.username))
    except review.Conflict as exc:
        raise HTTPException(409, str(exc))


@router.get("/queue/reassign", summary="Hàng chờ gán lại owner từ kết quả rà soát")
def reassign_queue(user: User = Depends(require_owner_admin), db: Session = Depends(get_db, scope="function")):
    """"Chuyển owner" / "Không phải của tôi" waiting for an admin to re-assign the VM (never changed automatically)."""
    rows = (db.query(ReviewItem, ReviewCampaign.period_label).join(ReviewCampaign, ReviewCampaign.id == ReviewItem.campaign_id)
            .filter(ReviewItem.decision.in_(("transfer", "not_mine")), ReviewItem.resolved_at.is_(None))
            .order_by(ReviewCampaign.opened_at.desc(), ReviewItem.vm_name).limit(2000).all())
    return {"items": vm_ip.attach(db, [{**_item(i), "periodLabel": p, "transferTo": i.transfer_to, "decidedBy": i.decided_by, "note": i.note}
                      for i, p in rows])}


@router.get("/{cid}", summary="Chi tiết kỳ rà soát và tiến độ theo owner")
def campaign(cid: int, user: User = Depends(require_owner_admin), db: Session = Depends(get_db, scope="function")):
    c = _c(db, cid)
    base = db.query(ReviewItem).filter(ReviewItem.campaign_id.in_(review.campaign_ids(db, c)))
    total = base.count()
    owned = base.filter(ReviewItem.owner_email.isnot(None)).join(ReviewCampaign, ReviewCampaign.id == ReviewItem.campaign_id) \
        .filter(review.not_leftover()).count()          # "/x" VMs were never e-mailed
    flagged = base.filter(ReviewItem.flagged.is_(True)).count()
    no_owner = base.filter(ReviewItem.owner_email.is_(None))
    unowned = no_owner.order_by(ReviewItem.vm_name).limit(1000).all()
    by_status = dict(db.query(ReviewNotice.status, func.count(ReviewNotice.id)).filter(ReviewNotice.campaign_id == c.id)
                     .group_by(ReviewNotice.status))
    notices = db.query(ReviewNotice).filter(ReviewNotice.campaign_id == c.id).order_by(ReviewNotice.recipient, ReviewNotice.kind).all()
    return {**_out(c), "counts": {"items": total, "owned": owned, "unowned": no_owner.count(), "flagged": flagged,
                                  "owners": len({n.recipient for n in notices}), "notices": by_status},
            "unowned": vm_ip.attach(db, [_item(i) for i in unowned]), "notices": [_notice(n) for n in notices]}


@router.get("/{cid}/items", summary="Danh sách dòng rà soát của một kỳ")
def items(cid: int, owner: Optional[str] = Query(default=None, max_length=255), flagged: Optional[bool] = None,
          user: User = Depends(require_owner_admin), db: Session = Depends(get_db, scope="function")):
    c = _c(db, cid)
    q = db.query(ReviewItem).filter(ReviewItem.campaign_id.in_(review.campaign_ids(db, c)))
    if owner:
        q = q.filter(ReviewItem.owner_email == owner.strip().lower())
    if flagged is not None:
        q = q.filter(ReviewItem.flagged.is_(flagged))
    return {"items": vm_ip.attach(db, [_item(i) for i in q.order_by(ReviewItem.owner_email, ReviewItem.flagged.desc(), ReviewItem.vm_name).limit(5000)])}


@router.get("/{cid}/notices/{nid}", summary="Nội dung email nhắc của kỳ rà soát")
def notice(cid: int, nid: int, user: User = Depends(require_owner_admin), db: Session = Depends(get_db, scope="function")):
    n = db.get(ReviewNotice, nid)
    if n is None or n.campaign_id != cid:
        raise HTTPException(404, "Không có email này.")
    return {**_notice(n), "bodyText": n.body_text, "bodyHtml": n.body_html}


@router.post("/{cid}/send", summary="Gửi email rà soát tới owner")
def send(cid: int, user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    c = _c(db, cid)
    try:
        return review.send_campaign(db, c, user.username)
    except ValueError as exc:
        raise HTTPException(409, str(exc))


# ---------------------------------------------------------------- G3b: results, infra decisions, re-assign queue, reports
@router.get("/{cid}/summary", summary="Tổng kết kết quả kỳ rà soát")
def campaign_summary(cid: int, user: User = Depends(require_owner_admin), db: Session = Depends(get_db, scope="function")):
    return review.summary(db, _c(db, cid))


@router.put("/{cid}/items", summary="Team hạ tầng xác nhận các dòng rà soát")
def infra_decide(cid: int, data: Dict[str, Any] = Body(...), user: User = Depends(require_owner_admin), db: Session = Depends(get_db, scope="function")):
    """Team hạ tầng settles items (also after closing: "chờ team hạ tầng xác nhận")."""
    c = _c(db, cid)
    ids = data.get("itemIds")
    if not isinstance(ids, list) or not ids or len(ids) > 2000 or not all(isinstance(i, int) and not isinstance(i, bool) for i in ids):
        raise HTTPException(422, "itemIds phải là danh sách số nguyên (1–2000).")
    items = db.query(ReviewItem).filter(ReviewItem.campaign_id.in_(review.campaign_ids(db, c)), ReviewItem.id.in_(set(ids))).all()
    if len(items) != len(set(ids)):
        raise HTTPException(404, "Không có VM này trong kỳ.")
    try:
        return {"saved": review.decide(db, c, items, data, user.username, infra=True)}
    except review.Invalid as exc:
        raise HTTPException(400, str(exc))


@router.post("/items/{iid}/resolve", summary="Đánh dấu dòng rà soát đã xử lý")
def resolve_item(iid: int, user: User = Depends(require_owner_admin), db: Session = Depends(get_db, scope="function")):
    it = db.get(ReviewItem, iid)
    if it is None:
        raise HTTPException(404, "Không có VM này.")
    try:
        review.resolve(db, it, user.username)
    except review.Invalid as exc:
        raise HTTPException(400, str(exc))
    return {"ok": True}


@router.get("/{cid}/report.pdf", summary="Tải PDF báo cáo kỳ rà soát owner")
def report_pdf(cid: int, user: User = Depends(require_owner_admin), db: Session = Depends(get_db, scope="function")):
    from .. import report_review
    c = _c(db, cid)
    return attachment(report_review.build_pdf(review.summary(db, c), user.display_name or user.username),
                      f"ICO_Ra_soat_owner_{c.period_label.replace('/', '-')}.pdf")


@router.get("/{cid}/report.xlsx", summary="Tải Excel báo cáo kỳ rà soát owner")
def report_xlsx(cid: int, user: User = Depends(require_owner_admin), db: Session = Depends(get_db, scope="function")):
    from .. import excel_review
    c = _c(db, cid)
    return attachment(excel_review.build_xlsx(review.summary(db, c)), f"ICO_Ra_soat_owner_{c.period_label.replace('/', '-')}.xlsx")
