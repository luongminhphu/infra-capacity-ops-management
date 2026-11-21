"""Outgoing webhooks (Discord, Microsoft Teams, Slack, Telegram): URL validation and a JSON POST that never follows redirects.
Shared by reminders (Chi phí), operations alerts and the AI cost alert. Teams (G10b): an Incoming Webhook
(*.webhook.office.com) or a Workflows "post to a channel when a webhook request is received" URL (*.logic.azure.com,
*.api.powerplatform.com) — https on 443 only, no credentials in the URL; the message is an Adaptive Card whose text is escaped.
Slack: Incoming Webhook https://hooks.slack.com/services/… only; &, <, > escaped (no <!channel> / <@user> / link injection).
Telegram: Bot API sendMessage on api.telegram.org only (the bot token is part of the URL: stored encrypted, never in a message);
plain text (no parse_mode) with link preview off."""
import json
import re
import ssl
import urllib.error
import urllib.request
from urllib.parse import urlparse

DISCORD_HOSTS = {"discord.com", "discordapp.com", "ptb.discord.com", "canary.discord.com"}
TIMEOUT = 15
USER_AGENT = "ICO/1.0"


class WebhookError(Exception):
    """Delivery failed; the message is safe to show and to store."""


NotifyError = WebhookError      # name used by the callers' messages


def validate_discord_url(url: str) -> str:
    url = (url or "").strip()
    u = urlparse(url)
    if (u.scheme != "https" or (u.hostname or "").lower() not in DISCORD_HOSTS or u.port not in (None, 443)
            or u.username or u.password or not re.match(r"^/api/webhooks/\d+/[A-Za-z0-9_\-]+/?$", u.path or "")
            or u.query or u.fragment):
        raise WebhookError("Webhook Discord phải có dạng https://discord.com/api/webhooks/<id>/<token>.")
    return url



TEAMS_SUFFIXES = (".webhook.office.com", ".logic.azure.com", ".api.powerplatform.com")
_MD = re.compile(r"([\\`*_{}\[\]()#+\-.!|>~<])")
_CTRL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def validate_teams_url(url: str) -> str:
    url = (url or "").strip()
    u = urlparse(url)
    host = (u.hostname or "").lower()
    if (u.scheme != "https" or not host.endswith(TEAMS_SUFFIXES) or u.port not in (None, 443) or u.username or u.password
            or u.fragment or len(u.path or "") < 2 or len(url) > 2000):
        raise WebhookError("Webhook Teams phải là https://…webhook.office.com/… (Incoming Webhook) hoặc URL Workflows "
                           "(…logic.azure.com / …api.powerplatform.com).")
    return url


def teams_escape(text: str) -> str:
    """Plain text for an Adaptive Card TextBlock: control characters dropped, Markdown characters escaped (no link / bold
    injection from a VM or alarm name)."""
    return _MD.sub(r"\\\1", _CTRL.sub(" ", str(text or "")))


def teams_payload(title: str, lines) -> dict:
    """Adaptive Card message accepted by both the Incoming Webhook and the Workflows trigger. Text must be escaped already."""
    body = [{"type": "TextBlock", "text": title, "weight": "Bolder", "wrap": True}]
    body += [{"type": "TextBlock", "text": ln, "wrap": True, "spacing": "Small"} for ln in lines]
    return {"type": "message", "attachments": [{"contentType": "application/vnd.microsoft.card.adaptive", "contentUrl": None,
                                                "content": {"$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                                                            "type": "AdaptiveCard", "version": "1.4", "body": body}}]}


SLACK_HOST = "hooks.slack.com"


def validate_slack_url(url: str) -> str:
    url = (url or "").strip()
    u = urlparse(url)
    if (u.scheme != "https" or (u.hostname or "").lower() != SLACK_HOST or u.port not in (None, 443) or u.username or u.password
            or u.fragment or u.query or not (u.path or "").startswith("/services/") or len(url) > 500):
        raise WebhookError("Webhook Slack phải là https://hooks.slack.com/services/… (Incoming Webhook).")
    return url


def slack_escape(text: str) -> str:
    """Slack mrkdwn control characters (&, <, >) escaped as Slack documents; control characters dropped."""
    return _CTRL.sub(" ", str(text or "")).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def slack_payload(text: str) -> dict:
    """Text must be escaped already. No link / media unfurl."""
    return {"text": text, "unfurl_links": False, "unfurl_media": False}


TELEGRAM_HOST = "api.telegram.org"
_TG_TOKEN = re.compile(r"^\d{5,15}:[A-Za-z0-9_-]{30,64}$")
_TG_CHAT = re.compile(r"^(-?\d{1,20}|@[A-Za-z][A-Za-z0-9_]{4,31})$")


def telegram_url(token: str) -> str:
    token = (token or "").strip()
    if not _TG_TOKEN.match(token):
        raise WebhookError("Bot token Telegram không hợp lệ (dạng 123456789:AA…, lấy từ @BotFather).")
    return f"https://{TELEGRAM_HOST}/bot{token}/sendMessage"


def validate_telegram_url(url: str) -> str:
    u = urlparse((url or "").strip())
    path = u.path or ""
    if (u.scheme != "https" or (u.hostname or "").lower() != TELEGRAM_HOST or u.port not in (None, 443) or u.query or u.fragment
            or not path.startswith("/bot") or not path.endswith("/sendMessage") or not _TG_TOKEN.match(path[4:-len("/sendMessage")])):
        raise WebhookError("Bot token Telegram đã lưu không hợp lệ — nhập lại.")
    return url.strip()


def validate_telegram_chat(chat: str) -> str:
    chat = (chat or "").strip()
    if not _TG_CHAT.match(chat):
        raise WebhookError("Chat ID Telegram phải là số (vd -1001234567890) hoặc @tên_kênh.")
    return chat


def telegram_payload(chat_id: str, text: str) -> dict:
    return {"chat_id": chat_id, "text": _CTRL.sub(" ", text), "disable_web_page_preview": True}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # noqa: D401
        return None


def post_json(url: str, payload: dict, user_agent: str = USER_AGENT, service: str = "") -> None:
    host = (urlparse(url).hostname or "").lower()
    service = service or ("Teams" if host.endswith(TEAMS_SUFFIXES) else "Slack" if host == SLACK_HOST
                          else "Telegram" if host == TELEGRAM_HOST else "Discord")
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": user_agent})
    opener = urllib.request.build_opener(_NoRedirect, urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    try:
        with opener.open(req, timeout=TIMEOUT) as resp:
            if resp.status >= 300:
                raise WebhookError(f"{service} trả mã HTTP {resp.status}.")
    except urllib.error.HTTPError as exc:
        hint = {401: "webhook không hợp lệ", 404: "webhook đã bị xoá", 429: "bị giới hạn tốc độ, sẽ thử lại"}.get(exc.code, "")
        raise WebhookError(f"{service} trả mã HTTP {exc.code}{' — ' + hint if hint else ''}.") from None
    except (urllib.error.URLError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise WebhookError(f"Không kết nối được {service}: {type(reason).__name__}.") from None


