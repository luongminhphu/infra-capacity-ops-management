"""Bảo mật & tuân thủ → Agent tiêu chuẩn: matrix, PDF (kỹ thuật / điều hành), Excel, exemptions (admin).
Read-only over the database (numbers from std_agents.compliance.build); owner filter keeps the VMs of the selected systems."""
import datetime as dt
import json
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..access import require_operate
from ..cmdb.models import Ci
from ..cmdb.query import parse_attrs
from ..database import get_db
from ..downloads import attachment
from ..models import AuditLog, User, utcnow
from ..scope import OwnerScope, owner_scope_query
from ..security import get_current_user
from ..shared.fastjson import FastJSON
from ..shared.vm_scope import APPLIANCE_WORDS, DEFAULT_REASON
from ..std_agents import compliance
from ..std_agents.models import StdAgentExemption
from ..timeutil import to_iso_utc, to_vn_date

router = APIRouter(prefix="/api/agent-compliance", tags=["agent_compliance"])
EXPIRED_SHOWN_DAYS = 90         # an expired exemption stays listed this long; rows of retired CIs always (admin can delete them)


def _data(db: Session, osc: OwnerScope, reverse: bool = True):
    out = compliance.build(db, osc, reverse=reverse)
    out["ownerScope"] = osc.describe(db) if osc.active else ""
    return out


@router.get("", summary="Ma trận tuân thủ agent tiêu chuẩn của VM")
def report(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return FastJSON(_data(db, osc))


@router.get("/report.xlsx", summary="Tải Excel tuân thủ agent tiêu chuẩn")
def report_xlsx(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..excel_agents import build_xlsx
    return attachment(build_xlsx(_data(db, osc)), "ICO_Tuan_thu_agent.xlsx")


def _pdf(view: str, name: str, osc: OwnerScope, user: User, db: Session):
    from ..report_agents import build_pdf
    return attachment(build_pdf(_data(db, osc, reverse=view == "technical"), user.display_name or user.username, view), name)


@router.get("/report-technical.pdf", summary="Tải PDF tuân thủ agent bản kỹ thuật")
def report_technical(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return _pdf("technical", "ICO_Tuan_thu_agent_ky_thuat.pdf", osc, user, db)


@router.get("/report-executive.pdf", summary="Tải PDF tuân thủ agent bản điều hành")
def report_executive(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return _pdf("executive", "ICO_Tuan_thu_agent_dieu_hanh.pdf", osc, user, db)


@router.get("/exemptions", summary="Danh sách miễn trừ agent còn hạn hoặc mới hết hạn")
def exemptions(osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..correlation.service import scope_ci_ids
    from ..vm_ip import attach
    since = to_vn_date(utcnow()) - dt.timedelta(days=EXPIRED_SHOWN_DAYS)
    scope = scope_ci_ids(db, osc)
    q = db.query(StdAgentExemption, Ci.name, Ci.attrs, Ci.status).join(Ci, Ci.id == StdAgentExemption.ci_id).filter(
        (StdAgentExemption.expires_on.is_(None)) | (StdAgentExemption.expires_on >= since) | (Ci.status != "active"))
    if scope is not None:
        q = q.filter(StdAgentExemption.ci_id.in_(scope))
    today = to_vn_date(utcnow())
    rows = [{"id": e.id, "ciId": e.ci_id, "vm": name, "vcenterKey": parse_attrs(a).get("vcenterKey"), "agent": e.agent, "reason": e.reason,
             "createdBy": e.created_by, "createdAt": to_iso_utc(e.created_at),
             "expiresOn": e.expires_on.isoformat() if e.expires_on else None, "expired": bool(e.expires_on and e.expires_on < today), "retired": status != "active"}
            for e, name, a, status in q.order_by(Ci.name, StdAgentExemption.agent)]
    return FastJSON({"items": attach(db, rows)})


def _audit(db: Session, user: User, action: str, detail: dict) -> None:
    from .. import inbox
    db.add(AuditLog(username=user.username, action=action, detail=json.dumps(detail, ensure_ascii=False)))
    db.commit()
    inbox.invalidate()


@router.delete("/exemptions/{exemption_id}", summary="Bỏ miễn trừ agent")
def exemption_delete(exemption_id: int, user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    ex = db.get(StdAgentExemption, exemption_id)
    if not ex:
        raise HTTPException(404, "Không có miễn trừ này.")
    detail = {"id": ex.id, "ciId": ex.ci_id, "agent": ex.agent}
    db.delete(ex)
    _audit(db, user, "agent.exemption.remove", detail)
    return {"ok": True}


class RuleBody(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    match: Literal["name_contains", "name_prefix", "name_exact", "os_contains"]
    action: Literal["exclude", "include"] = "exclude"
    value: str = Field(min_length=1, max_length=compliance.MAX_VALUE)
    reason: str = Field(min_length=1, max_length=compliance.MAX_REASON)


class RulesBody(BaseModel):
    rules: List[RuleBody] = Field(max_length=compliance.MAX_RULES)


def _rules_view(db: Session) -> dict:
    """Rules + how many active, powered-on VMs each one (and the built-in words) matches right now."""
    rules = compliance.appliance_rules(db)
    default, per, total = compliance.rule_counts(db, rules)
    return {"vmTotal": total, "defaults": {"reason": DEFAULT_REASON, "nameWords": list(APPLIANCE_WORDS), "nameStartsWith": "vcls-", "osContains": "photon",
                         "matched": default},
            "rules": [{**r, "matched": n} for r, n in zip(rules, per)]}


@router.get("/appliance-rules", summary="Quy tắc loại trừ appliance khỏi agent")
def appliance_rules_get(user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return _rules_view(db)


@router.put("/appliance-rules", summary="Thay danh sách quy tắc loại trừ appliance")
def appliance_rules_put(body: RulesBody, user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    rules = [r.model_dump() for r in body.rules]
    if not all(compliance.check_rule(r) for r in rules):
        raise HTTPException(422, "Giá trị hoặc lý do của một quy tắc quá dài.")
    try:
        compliance.save_appliance_rules(db, rules)
        _audit(db, user, "agent.appliance_rules.set", {"count": len(rules), "rules": rules})       # one commit: rules + audit
    except IntegrityError:                                # a concurrent PUT wrote the same rule keys first
        db.rollback()
        raise HTTPException(409, "Quy tắc vừa được người khác lưu — tải lại rồi sửa tiếp.")
    return {"ok": True}         # the page reloads through GET; attrs.agentScope is rewritten by the next CI build


class AppliancesBody(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    ciIds: List[int] = Field(min_length=1, max_length=500)
    reason: str = Field(min_length=3, max_length=500)
    expiresOn: Optional[dt.date] = None


class ExemptionBatchBody(AppliancesBody):
    agents: List[Literal["hsoc", "sophos", "pmp", "sdp"]] = Field(min_length=1, max_length=4)


def _upsert_exemptions(db: Session, user: User, ids: set, agents: List[str], reason: str, expires_on: Optional[dt.date], action: str,
                       extra: dict) -> None:
    """Upsert one exemption per (VM, agent) in ONE transaction + ONE audit row: all of them or none."""
    if expires_on and expires_on < to_vn_date(utcnow()):
        raise HTTPException(422, "Ngày hết hạn phải từ hôm nay trở đi.")
    found = {i for (i,) in db.query(Ci.id).filter(Ci.id.in_(ids), Ci.type == "vm", Ci.status == "active")}
    if found != ids:
        raise HTTPException(404, f"{len(ids - found)} VM không còn trong sổ CI — tải lại trang rồi chọn lại.")
    for _try in range(2):          # the 2nd pass re-reads after a concurrent POST inserted one of the pairs first
        have = {(e.ci_id, e.agent): e for e in db.query(StdAgentExemption).filter(StdAgentExemption.ci_id.in_(ids), StdAgentExemption.agent.in_(agents))}
        for cid in ids:
            for ag in agents:
                ex = have.get((cid, ag)) or StdAgentExemption(ci_id=cid, agent=ag)
                ex.reason, ex.expires_on, ex.created_by, ex.created_at = reason, expires_on, user.username, utcnow()
                db.add(ex)
        try:
            db.flush()
            break
        except IntegrityError:
            db.rollback()
    else:
        raise HTTPException(409, "Không lưu được do xung đột dữ liệu, hãy tải lại rồi thử lại.")
    _audit(db, user, action, {"ciIds": sorted(ids), **extra, "reason": reason, "expiresOn": expires_on.isoformat() if expires_on else None})


@router.post("/exemptions/batch", summary="Miễn trừ nhiều agent cho nhiều VM một lần")
def exemptions_batch(body: ExemptionBatchBody, user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    ids, agents = set(body.ciIds), sorted(set(body.agents))
    _upsert_exemptions(db, user, ids, agents, body.reason, body.expiresOn, "agent.exemption.batch", {"agents": agents})
    return {"ok": True, "count": len(ids) * len(agents)}


@router.post("/appliances", summary="Đánh dấu VM là appliance, không áp dụng agent")
def appliances_set(body: AppliancesBody, user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    ids = set(body.ciIds)
    _upsert_exemptions(db, user, ids, ["all"], body.reason, body.expiresOn, "agent.appliance.set", {})
    return {"ok": True, "count": len(ids)}
