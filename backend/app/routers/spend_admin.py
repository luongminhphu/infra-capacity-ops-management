"""Chi phí & Hợp đồng — admin configuration: SMTP, reminder channels, reminder log, user roles.

Secrets (SMTP password, Discord webhook URL) are write-only: stored with secrets_box, the API
only answers hasPassword / hasWebhook, audit rows say "changed" without the value.
"""
import datetime as dt
from typing import Any, Dict, Literal, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import secrets_box
from ..database import get_db
from ..features import require_feature
from ..models import User
from ..security import is_admin
from ..spend import fiscal, files, renewals, reminders, service, settings as spend_settings
from ..spend.models import (CHANNEL_KINDS, OpexItem, RenewalReminderLog, SpendNotifyChannel, SpendReminderLog,
                            SpendSmtpConfig)
from ..spend.notify import NotifyError, ReminderLine, parse_recipients, send, validate_discord_url, validate_slack_url, validate_teams_url
from ..shared.webhook import telegram_url, validate_telegram_chat
from ..spend.roles import LABELS, ROLES, effective_role, require_spend
from ..timeutil import to_iso_utc

router = APIRouter(prefix="/api/spend/admin", tags=["spend-admin"], dependencies=[Depends(require_feature("spend"))])
admin = require_spend("admin")


def _readable(token: Optional[str]) -> Optional[bool]:
    if not token:
        return None
    try:
        secrets_box.decrypt(token)
        return True
    except secrets_box.SecretUnreadable:
        return False


# ---------------------------------------------------------------- SMTP
def _smtp_out(row: Optional[SpendSmtpConfig]) -> Dict[str, Any]:
    if not row:
        return {"configured": False, "host": "", "port": 587, "security": "starttls", "username": "", "fromAddr": "",
                "hasPassword": False, "secretsKeyConfigured": secrets_box.dedicated_key()}
    return {"configured": True, "host": row.host, "port": row.port, "security": row.security, "username": row.username or "",
            "fromAddr": row.from_addr, "hasPassword": bool(row.password_enc), "passwordReadable": _readable(row.password_enc),
            "updatedAt": to_iso_utc(row.updated_at), "updatedBy": row.updated_by,
            "secretsKeyConfigured": secrets_box.dedicated_key()}


@router.get("/smtp", summary="Cấu hình SMTP gửi nhắc hạn")
def get_smtp(user: User = Depends(admin), db: Session = Depends(get_db, scope="function")):
    return _smtp_out(db.get(SpendSmtpConfig, 1))


@router.put("/smtp", summary="Lưu cấu hình SMTP gửi nhắc hạn")
def put_smtp(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(admin), db: Session = Depends(get_db, scope="function")):
    host = str(data.get("host") or "").strip()
    from_addr = str(data.get("fromAddr") or "").strip()
    security = data.get("security") or "starttls"
    try:
        port = int(data.get("port") or 587)
    except (TypeError, ValueError):
        raise HTTPException(400, "Cổng SMTP phải là số.")
    if not host or len(host) > 255 or any(c in host for c in " /\\@"):
        raise HTTPException(400, "Máy chủ SMTP không hợp lệ.")
    if not 1 <= port <= 65535 or security not in ("starttls", "ssl", "none"):
        raise HTTPException(400, "Cổng hoặc kiểu bảo mật SMTP không hợp lệ.")
    if not service.EMAIL_RE.match(from_addr):
        raise HTTPException(400, "Địa chỉ người gửi không hợp lệ.")
    row = db.get(SpendSmtpConfig, 1) or SpendSmtpConfig(id=1)
    row.host, row.port, row.security, row.from_addr = host, port, security, from_addr
    row.username = str(data.get("username") or "").strip()[:255] or None
    changed = False
    if data.get("password"):
        row.password_enc, changed = secrets_box.encrypt(str(data["password"])), True
    elif data.get("clearPassword"):
        row.password_enc, changed = None, True
    row.updated_at, row.updated_by = dt.datetime.utcnow(), user.username
    db.merge(row)
    service.audit(db, user, request, "spend.smtp.update", host=host, port=port, security=security, passwordChanged=changed)
    db.commit()
    return _smtp_out(db.get(SpendSmtpConfig, 1))


# ---------------------------------------------------------------- channels
def _channel_out(c: SpendNotifyChannel) -> Dict[str, Any]:
    return {"id": c.id, "kind": c.kind, "name": c.name, "enabled": c.enabled, "hasWebhook": bool(c.webhook_enc),
            "webhookReadable": _readable(c.webhook_enc), "recipients": c.recipients or "", "includeOwner": c.include_owner, "opsAlerts": bool(c.ops_alerts), "chatId": c.chat_id or "",
            "opsMinLevel": c.ops_min_level,
            "lastTestAt": to_iso_utc(c.last_test_at), "lastTestOk": c.last_test_ok,
            "updatedAt": to_iso_utc(c.updated_at or c.created_at), "updatedBy": c.updated_by or c.created_by}


@router.get("/channels", summary="Danh sách kênh nhận nhắc hạn và cảnh báo")
def list_channels(user: User = Depends(admin), db: Session = Depends(get_db, scope="function")):
    from .. import alert_rules
    rules = [r for r in alert_rules.rules(db).values() if r.enabled]      # once for the whole list
    labels = {s: v[0] for s, v in alert_rules.SOURCES.items()}
    out = []
    for c in db.query(SpendNotifyChannel).order_by(SpendNotifyChannel.id):
        o = _channel_out(c)
        o["opsSources"] = [{"key": r.source, "label": labels[r.source]} for r in rules if r.to_channel(str(c.id))] if c.ops_alerts else []
        out.append(o)
    return out


WEBHOOK_KINDS = {"discord": (validate_discord_url, "Discord"), "teams": (validate_teams_url, "Teams"), "slack": (validate_slack_url, "Slack")}


def _apply_channel(row: SpendNotifyChannel, data: Dict[str, Any]) -> bool:
    """Returns True when the webhook (secret) changed."""
    name = str(data.get("name") or "").strip()
    if not name or len(name) > 128:
        raise HTTPException(400, "Tên kênh bắt buộc, tối đa 128 ký tự.")
    row.name, row.enabled = name, bool(data.get("enabled", True))
    changed = False
    try:
        if row.kind == "telegram":
            if data.get("botToken"):
                row.webhook_enc, changed = secrets_box.encrypt(telegram_url(str(data["botToken"]))), True
            if not row.webhook_enc:
                raise HTTPException(400, "Nhập bot token Telegram.")
            row.chat_id = validate_telegram_chat(str(data.get("chatId") or row.chat_id or ""))
        elif row.kind in WEBHOOK_KINDS:
            check, label = WEBHOOK_KINDS[row.kind]
            if data.get("webhookUrl"):
                row.webhook_enc, changed = secrets_box.encrypt(check(str(data["webhookUrl"]))), True
            if not row.webhook_enc:
                raise HTTPException(400, f"Nhập webhook {label}.")
        else:
            recipients = parse_recipients(data.get("recipients"))
            row.recipients = ", ".join(recipients) or None
            row.include_owner = bool(data.get("includeOwner"))
            if not recipients and not row.include_owner:
                raise HTTPException(400, "Nhập ít nhất một email nhận hoặc chọn gửi cho người phụ trách.")
    except NotifyError as exc:
        raise HTTPException(400, str(exc)) from exc
    if "opsAlerts" in data:              # absent (on / off switch of the list) = keep
        row.ops_alerts = bool(data["opsAlerts"])
    if "opsMinLevel" in data:
        lvl = data["opsMinLevel"] or None
        if lvl not in (None, "warn", "bad", "crit"):
            raise HTTPException(400, "Mức tối thiểu phải là THEO DÕI, CẢNH BÁO hoặc VƯỢT NGƯỠNG.")
        row.ops_min_level = lvl
    return changed


@router.post("/channels", summary="Tạo kênh nhận nhắc hạn")
def create_channel(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(admin), db: Session = Depends(get_db, scope="function")):
    kind = data.get("kind")
    if kind not in CHANNEL_KINDS:
        raise HTTPException(400, "Loại kênh phải là email, Discord, Teams, Slack hoặc Telegram.")
    row = SpendNotifyChannel(kind=kind, created_by=user.username)
    changed = _apply_channel(row, data)
    db.add(row)
    db.flush()
    service.audit(db, user, request, "spend.channel.create", id=row.id, kind=kind, name=row.name, webhookChanged=changed)
    db.commit()
    return _channel_out(row)


def _channel(db: Session, channel_id: int) -> SpendNotifyChannel:
    row = db.get(SpendNotifyChannel, channel_id)
    if not row:
        raise HTTPException(404, "Không tìm thấy kênh nhắc.")
    return row


@router.put("/channels/{channel_id}", summary="Sửa kênh nhận nhắc hạn")
def update_channel(channel_id: int, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(admin),
                   db: Session = Depends(get_db, scope="function")):
    row = _channel(db, channel_id)
    changed = _apply_channel(row, data)
    row.updated_at, row.updated_by = dt.datetime.utcnow(), user.username
    service.audit(db, user, request, "spend.channel.update", id=row.id, kind=row.kind, name=row.name,
                  enabled=row.enabled, webhookChanged=changed)
    db.commit()
    return _channel_out(row)


@router.delete("/channels/{channel_id}", summary="Xoá kênh nhận nhắc hạn")
def delete_channel(channel_id: int, request: Request, user: User = Depends(admin), db: Session = Depends(get_db, scope="function")):
    row = _channel(db, channel_id)
    service.audit(db, user, request, "spend.channel.delete", id=row.id, kind=row.kind, name=row.name)
    for log in (SpendReminderLog, RenewalReminderLog):
        db.query(log).filter(log.channel_id == row.id).delete(synchronize_session=False)
    db.delete(row)
    db.commit()
    return {"ok": True}


@router.post("/channels/{channel_id}/test", summary="Gửi thử tin tới kênh nhận nhắc hạn")
def test_channel(channel_id: int, request: Request, user: User = Depends(admin), db: Session = Depends(get_db, scope="function")):
    row = _channel(db, channel_id)
    sample = ReminderLine(code="OPX-TEST-0001", title="Tin thử — gia hạn bảo hành máy chủ", vendor="Nhà cung cấp mẫu",
                          end_date=service.date_vn(fiscal.today_vn() + dt.timedelta(days=30)), days_left=30,
                          amount=service.money_vn(123456789), owner=user.display_name or user.username,
                          owner_email=None, link=None)
    try:
        send(row, db.get(SpendSmtpConfig, 1), [sample], test=True)
        ok, message = True, "Đã gửi tin thử."
    except NotifyError as exc:
        ok, message = False, str(exc)
    row.last_test_at, row.last_test_ok = dt.datetime.utcnow(), ok
    service.audit(db, user, request, "spend.channel.test", id=row.id, ok=ok)
    db.commit()
    return {"ok": ok, "message": message}


# ---------------------------------------------------------------- reminder log & run
REMINDER_LOGS = {"opex": SpendReminderLog, "renewal": RenewalReminderLog}


def _log_out(kind: str, r, code: str, title: str, channel: str) -> Dict[str, Any]:
    return {"id": r.id, "log": kind, "code": code, "title": title, "channel": channel, "threshold": r.threshold_days,
            "endDate": r.end_date.isoformat(), "status": r.status, "attempts": r.attempts, "error": r.last_error,
            "createdAt": to_iso_utc(r.created_at), "sentAt": to_iso_utc(r.sent_at)}


@router.get("/reminders", summary="Nhật ký gửi nhắc hạn")
def reminder_log(status: Optional[str] = None, limit: int = Query(default=100, ge=1, le=500),
                 user: User = Depends(admin), db: Session = Depends(get_db, scope="function")):
    queries = {
        "opex": db.query(SpendReminderLog, SpendNotifyChannel.name, OpexItem.code, OpexItem.title)
        .join(OpexItem, OpexItem.id == SpendReminderLog.opex_id),
        "renewal": db.query(RenewalReminderLog, SpendNotifyChannel.name)}
    rows, counts = [], {}
    for kind, qry in queries.items():
        log = REMINDER_LOGS[kind]
        qry = qry.join(SpendNotifyChannel, SpendNotifyChannel.id == log.channel_id)
        if status:
            qry = qry.filter(log.status == status)
        for r, channel, *opex in qry.order_by(log.created_at.desc(), log.id.desc()).limit(limit):
            code, title = opex or (renewals.SOURCE_LABELS[r.source], r.title)
            rows.append((r.created_at, r.id, _log_out(kind, r, code, title, channel)))
        for key, n in db.query(log.status, func.count()).group_by(log.status):
            counts[key] = counts.get(key, 0) + n
    rows.sort(key=lambda x: x[:2], reverse=True)
    return {"state": spend_settings.get_state(db, "reminder"), "counts": counts, "storage": files.disk_usage(),
            "items": [out for _, _, out in rows[:limit]]}


@router.post("/reminders/run", summary="Chạy gửi nhắc hạn ngay")
def run_reminders(request: Request, user: User = Depends(admin), db: Session = Depends(get_db, scope="function")):
    """Run now, whatever the hour — safe to repeat: the log decides what is still unsent."""
    service.audit(db, user, request, "spend.reminder.run")
    db.commit()
    return reminders.run(db)


@router.post("/reminders/{log_id}/retry", summary="Gửi lại một nhắc hạn bị lỗi")
def retry_reminder(log_id: int, request: Request, log: Literal["opex", "renewal"] = "opex", user: User = Depends(admin),
                   db: Session = Depends(get_db, scope="function")):
    """Allow another round of attempts for a failed / unknown delivery (an explicit admin decision)."""
    row = db.get(REMINDER_LOGS[log], log_id)
    if not row or row.status not in ("failed", "unknown"):
        raise HTTPException(409, "Chỉ gửi lại được dòng lỗi hoặc không rõ kết quả.")
    row.status, row.attempts = "failed", 0
    service.audit(db, user, request, "spend.reminder.retry", id=row.id, log=log)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- user roles
@router.get("/users", summary="Danh sách người dùng và quyền Chi phí")
def list_users(user: User = Depends(admin), db: Session = Depends(get_db, scope="function")):
    return {"roles": [{"value": r, "label": LABELS[r]} for r in ROLES],
            "items": [{"id": u.id, "username": u.username, "displayName": u.display_name, "authSource": u.auth_source or "local",
                       "spendRole": u.spend_role or "none", "roleSource": u.spend_role_source, "isAdmin": is_admin(u),
                       "effectiveRole": effective_role(u)} for u in db.query(User).order_by(User.username)]}


@router.put("/users/{user_id}/role", summary="Đặt quyền Chi phí cho người dùng")
def set_user_role(user_id: int, request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(admin),
                  db: Session = Depends(get_db, scope="function")):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(404, "Không tìm thấy người dùng.")
    role = data.get("role")
    if role not in ROLES:
        raise HTTPException(400, "Vai trò không hợp lệ.")
    if target.spend_role_source == "entra":
        raise HTTPException(409, "Vai trò của tài khoản này lấy từ app role Entra ID — đổi trong Entra.")
    before = target.spend_role
    target.spend_role, target.spend_role_source = role, ("ui" if role != "none" else None)
    service.audit(db, user, request, "spend.user.role", target=target.username, role=[before, role])
    db.commit()
    return {"ok": True, "spendRole": role}
