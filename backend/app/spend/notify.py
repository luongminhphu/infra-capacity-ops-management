"""Outbound reminder channels: SMTP e-mail, Discord, Microsoft Teams, Slack webhooks and Telegram bots.

* Discord URL must be an https Discord webhook (SSRF guard); redirects are not followed;
  user text is markdown-escaped and mentions are disabled (allowed_mentions.parse = []).
* E-mail headers drop CR/LF; the HTML part escapes every value.
* Error messages returned to the UI / log never contain the webhook URL or the password.
"""
import html
import re
from dataclasses import dataclass
from typing import Callable, Iterable, List, Optional, Sequence

from .. import secrets_box
from ..shared import mailer
from .models import SpendNotifyChannel, SpendSmtpConfig
from .service import EMAIL_RE

from ..shared.webhook import (WebhookError as NotifyError, post_json, slack_escape, slack_payload,  # noqa: E402
                              teams_escape, teams_payload, telegram_payload, validate_discord_url, validate_slack_url,
                              validate_teams_url, validate_telegram_url)
DISCORD_LIMIT = 1900          # Discord rejects content over 2000 characters
TEAMS_LIMIT = 10000           # Teams refuses payloads over ~28 KB; Vietnamese text grows about 2.4 times as escaped JSON
CHAT_LIMIT = 3500             # Slack and Telegram
TIMEOUT = 15
USER_AGENT = "ICO-Spend-Reminder/1.0"


@dataclass(eq=False)       # two objects may read the same: a line is found by identity
class ReminderLine:
    code: str
    title: str
    vendor: str            # vendor / amount / owner: "" when the object has none
    end_date: str          # dd/mm/yyyy
    days_left: int
    amount: str            # formatted VND
    owner: str
    owner_email: Optional[str]
    link: Optional[str]


# ---------------------------------------------------------------- validation
def parse_recipients(value: Optional[str]) -> List[str]:
    out = []
    for part in re.split(r"[,;\s]+", value or ""):
        if not part:
            continue
        if not EMAIL_RE.match(part) or len(part) > 254:
            raise NotifyError(f"Địa chỉ email không hợp lệ: {part[:60]}")
        out.append(part)
    if len(out) > 50:
        raise NotifyError("Tối đa 50 người nhận cho một kênh.")
    return out


# ---------------------------------------------------------------- formatting
_MD = re.compile(r"([\\*_~`|>#\[\]()<:-])")


def discord_escape(text: str) -> str:
    """Neutralise markdown, masked links and mentions in user-entered text."""
    t = _MD.sub(r"\\\1", str(text or ""))
    return t.replace("@", "@​")


def _days(d: int) -> str:
    if d < 0:
        return f"đã quá hạn {-d} ngày"
    return "hết hạn hôm nay" if d == 0 else f"còn {d} ngày"


def _title(n: int) -> str:
    return f"{n} mục đến hạn, cần quyết định gia hạn hoặc ngừng:"


def _parts(ln: ReminderLine, esc: Callable[[str], str]):
    """(name, facts) of one line for a chat channel; a part the object does not have is left out."""
    name = esc(ln.title) + (f" ({esc(ln.vendor)})" if ln.vendor else "")
    facts = f"Hết hạn {ln.end_date} ({_days(ln.days_left)})"
    facts += f" · {esc(ln.amount)}" if ln.amount else ""
    facts += f" · Phụ trách: {esc(ln.owner)}" if ln.owner else ""
    return name, facts


def _rows(lines: Sequence[ReminderLine], esc: Callable[[str], str], bullet: str = "• ") -> List[str]:
    out = []
    for ln in lines:
        name, facts = _parts(ln, esc)
        out.append(f"{bullet}{esc(ln.code)} — {name}: {facts[0].lower()}{facts[1:]}" + (f" — {esc(ln.link)}" if ln.link else ""))
    return out


def _split(head: str, rows: Sequence[str], limit: int) -> List[List[str]]:
    """Parts of one digest, each [heading, row, …] at most `limit` characters when joined by newlines."""
    parts = [[head]]
    size = len(head)
    for row in rows:
        if size + 1 + len(row) > limit:
            parts.append(["(tiếp)"])
            size = len(parts[-1][0])
        parts[-1].append(row)
        size += 1 + len(row)
    return parts


def _discord_parts(lines: Sequence[ReminderLine], test: bool = False) -> List[List[str]]:
    head = ("**[ICO] Thử kênh nhắc hạn** — tin thử, không cần xử lý." if test
            else f"**[ICO] Nhắc gia hạn** — {_title(len(lines))}")
    rows = []
    for ln in lines:
        name, facts = _parts(ln, discord_escape)
        rows.append(f"• **{discord_escape(ln.code)}** — {name}\n   {facts}" + (f"\n   <{ln.link}>" if ln.link else ""))
    return _split(head, rows, DISCORD_LIMIT)


def discord_messages(lines: Sequence[ReminderLine], test: bool = False) -> List[str]:
    return ["\n".join(p) for p in _discord_parts(lines, test)]


def _header(text: str) -> str:
    return mailer.header(text)


def email_content(lines: Sequence[ReminderLine], test: bool = False):
    if test:
        subject = "[ICO] Thử kênh nhắc hạn"
        intro = "Đây là email thử từ module Chi phí & Hợp đồng IT. Kênh hoạt động bình thường."
    else:
        subject = f"[ICO] Nhắc gia hạn: {len(lines)} mục đến hạn"
        intro = "Các mục dưới đây đến hạn. Cần quyết định gia hạn hoặc ngừng."
    text = [intro, ""]
    for ln in lines:
        facts = [f"hết hạn {ln.end_date} ({_days(ln.days_left)})", ln.amount, f"phụ trách {ln.owner}" if ln.owner else ""]
        text.append(f"- {ln.code} — {ln.title}" + (f" ({ln.vendor})" if ln.vendor else "") + ": "
                    + ", ".join(f for f in facts if f) + (f"\n  {ln.link}" if ln.link else ""))
    e = html.escape
    rows = "".join(
        f"<tr><td style='padding:4px 8px'><b>{e(ln.code)}</b></td><td style='padding:4px 8px'>{e(ln.title)}</td>"
        f"<td style='padding:4px 8px'>{e(ln.vendor)}</td><td style='padding:4px 8px'>{e(ln.end_date)}<br><small>{e(_days(ln.days_left))}</small></td>"
        f"<td style='padding:4px 8px;text-align:right'>{e(ln.amount)}</td><td style='padding:4px 8px'>{e(ln.owner)}</td>"
        f"<td style='padding:4px 8px'>{('<a href=' + chr(34) + e(ln.link) + chr(34) + '>Mở</a>') if ln.link else ''}</td></tr>"
        for ln in lines)
    table = ("<table style='border-collapse:collapse;font-size:13px' border='1' cellspacing='0'><tr>"
             "<th>Mã</th><th>Dịch vụ</th><th>Nhà cung cấp</th><th>Hết hạn</th><th>Số tiền</th><th>Phụ trách</th><th></th></tr>"
             + rows + "</table>") if lines else ""
    body_html = f"<div style='font-family:Arial,sans-serif'><p>{e(intro)}</p>{table}</div>"
    return subject, "\n".join(text), body_html


# ---------------------------------------------------------------- transport
def _post_json(url: str, payload: dict) -> None:
    post_json(url, payload, USER_AGENT)


class PartialDelivery(NotifyError):
    """Part of a digest went out, part did not. `unreached` = lines nobody received: only those stay failed and are retried."""

    def __init__(self, message: str, unreached: Sequence[ReminderLine] = ()):
        super().__init__(message)
        self.unreached = list(unreached)


def _send_parts(lines: Sequence[ReminderLine], parts: Sequence[List[str]], post: Callable) -> None:
    """Post the parts of `_split` (one row per line, in order)."""
    done = 0
    for i, part in enumerate(parts):
        try:
            post(part)
        except NotifyError as exc:
            raise (PartialDelivery(f"Đã gửi {i} phần, phần {i + 1} lỗi: {exc}", lines[done:]) if i else exc) from None
        done += len(part) - 1


def send_discord(url: str, lines: Sequence[ReminderLine], test: bool = False) -> None:
    url = validate_discord_url(url)
    _send_parts(lines, _discord_parts(lines, test), lambda p: _post_json(
        url, {"content": "\n".join(p), "allowed_mentions": {"parse": []}, "username": "ICO nhắc hạn"}))


def send_teams(url: str, lines: Sequence[ReminderLine], test: bool = False) -> None:
    url = validate_teams_url(url)
    title = ("[ICO] Thử kênh nhắc hạn — tin thử, không cần xử lý." if test
             else f"[ICO] Nhắc gia hạn — {_title(len(lines))}")
    _send_parts(lines, _split(title, _rows(lines, teams_escape, bullet=""), TEAMS_LIMIT),
                lambda p: _post_json(url, teams_payload(p[0], p[1:])))


def send_slack(url: str, lines: Sequence[ReminderLine], test: bool = False) -> None:
    url = validate_slack_url(url)
    head = ("*[ICO] Thử kênh nhắc hạn* — tin thử, không cần xử lý." if test
            else f"*[ICO] Nhắc gia hạn* — {_title(len(lines))}")
    _send_parts(lines, _split(head, _rows(lines, slack_escape), CHAT_LIMIT),
                lambda p: _post_json(url, slack_payload("\n".join(p))))


def send_telegram(url: str, lines: Sequence[ReminderLine], test: bool = False, chat_id: str = "") -> None:
    url = validate_telegram_url(url)
    head = ("[ICO] Thử kênh nhắc hạn — tin thử, không cần xử lý." if test
            else f"[ICO] Nhắc gia hạn — {_title(len(lines))}")
    _send_parts(lines, _split(head, _rows(lines, str), CHAT_LIMIT),
                lambda p: _post_json(url, telegram_payload(chat_id, "\n".join(p))))


def smtp_settings_from(cfg: SpendSmtpConfig, from_name: str = "ICO – Chi phí IT") -> mailer.SmtpSettings:
    try:
        password = secrets_box.decrypt(cfg.password_enc) if cfg.password_enc else ""
    except secrets_box.SecretUnreadable:
        raise NotifyError("Mật khẩu SMTP đã lưu không giải mã được (SECRETS_KEY đổi) — nhập lại.") from None
    return mailer.SmtpSettings(host=cfg.host, port=cfg.port, security=cfg.security, username=cfg.username or "",
                               password=password, from_addr=cfg.from_addr, from_name=from_name)


def smtp_settings(db, from_name: str = "ICO") -> Optional[mailer.SmtpSettings]:
    """The app's SMTP configuration (Cài đặt → Cảnh báo), for other modules (owner reviews…).
    None when not configured. Raises NotifyError when the stored password cannot be decrypted."""
    cfg = db.get(SpendSmtpConfig, 1)
    return smtp_settings_from(cfg, from_name) if cfg is not None and cfg.host else None


def smtp_send(cfg: SpendSmtpConfig, to: Iterable[str], subject: str, text: str, body_html: str) -> None:
    to = list(to)
    if not to:
        return
    try:
        mailer.send(smtp_settings_from(cfg), to, subject, text, body_html)
    except mailer.MailError as exc:
        raise NotifyError(str(exc)) from None


def send_email(cfg: Optional[SpendSmtpConfig], channel: SpendNotifyChannel, lines: Sequence[ReminderLine],
               test: bool = False) -> None:
    """Fixed recipients get every line; with include_owner, each owner also gets their own lines."""
    if cfg is None:
        raise NotifyError(mailer.SMTP_MISSING)
    recipients = parse_recipients(channel.recipients)
    sends = [(recipients, lines)] if recipients else []
    if channel.include_owner and not test:
        by_owner = {}
        for ln in lines:
            if ln.owner_email and ln.owner_email not in recipients:
                by_owner.setdefault(ln.owner_email, []).append(ln)
        sends += [([addr], own) for addr, own in by_owner.items()]
    delivered, errors = [], []
    orphans = [] if recipients or test else [ln for ln in lines if not ln.owner_email]
    if orphans:
        errors.append(f"Không có người nhận (dòng không có email phụ trách): {', '.join(ln.code for ln in orphans)}")
    for to, part in sends:               # one bad address must not stop (or later repeat) the others
        try:
            smtp_send(cfg, to, *email_content(part, test))
            delivered.append(part)
        except NotifyError as exc:
            errors.append(f"{', '.join(to)}: {exc}")
    if errors:
        msg = "; ".join(errors)
        raise PartialDelivery(msg, [ln for ln in lines if not any(ln in part for part in delivered)]) if delivered else NotifyError(msg)


def send(channel: SpendNotifyChannel, smtp_cfg: Optional[SpendSmtpConfig], lines: Sequence[ReminderLine],
         test: bool = False) -> None:
    if channel.kind == "telegram":
        try:
            url = secrets_box.decrypt(channel.webhook_enc)
        except secrets_box.SecretUnreadable:
            raise NotifyError("Bot token đã lưu không giải mã được (SECRETS_KEY đổi) — nhập lại.") from None
        SENDERS["telegram"](url, lines, test, chat_id=channel.chat_id)
    elif channel.kind in ("discord", "teams", "slack"):
        try:
            url = secrets_box.decrypt(channel.webhook_enc)
        except secrets_box.SecretUnreadable:
            raise NotifyError("Webhook đã lưu không giải mã được (SECRETS_KEY đổi) — nhập lại.") from None
        SENDERS[channel.kind](url, lines, test)
    else:
        SENDERS["email"](smtp_cfg, channel, lines, test)


# Indirection so tests can capture deliveries without network access.
SENDERS = {"discord": send_discord, "teams": send_teams, "slack": send_slack, "telegram": send_telegram, "email": send_email}
