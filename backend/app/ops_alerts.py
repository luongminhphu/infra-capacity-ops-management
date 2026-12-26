"""Operations alerts pushed to Discord / Microsoft Teams / Slack / Telegram / e-mail (decision 5 of docs/design/super-app.md, extended by the rules of
Cài đặt → Cảnh báo — app/alert_rules.py): capacity / backup at the 90 % level, datastore, snapshot, vCenter
alarm and host health items at the level chosen per source. Each alert is sent once per channel while it stays active and
re-armed when it clears, so a flapping metric does not spam the channel. Delivery state is kept
per channel (`sent_channels`): a channel that failed is retried on the next run.

Channels: channels of Cài đặt → Cảnh báo ticked "Nhận cảnh báo vận hành" — Discord, Teams, Slack and Telegram (webhook / bot token encrypted
with secrets_box, host allow-list against SSRF, no redirect) and e-mail (the fixed recipients, SMTP of the same page). Each
channel may set a lowest level (`ops_min_level`); quiet hours apply to every channel. Discord messages are unchanged (G10b)."""
import datetime as dt
import threading
import logging
from typing import Any, Dict, List, Set

from sqlalchemy.orm import Session

from . import inbox, secrets_box
from .models import OpsAlertState

logger = logging.getLogger(__name__)


def _channels(db: Session):
    from .spend.models import SpendNotifyChannel
    return db.query(SpendNotifyChannel).filter(SpendNotifyChannel.kind.in_(OPS_KINDS),
                                               SpendNotifyChannel.enabled.is_(True), SpendNotifyChannel.ops_alerts.is_(True)).all()


OPS_KINDS = ("discord", "teams", "slack", "telegram", "email")


def chunks(new: List[Dict[str, Any]], resolved: List[OpsAlertState], limit: int = 1900, escape=None,
           head: str = "**ICO — cảnh báo vận hành**"):
    """Messages (Discord: ≤ 2000 characters each) with the alerts each one carries: [(text, new_items, resolved_states)].
    A long list is split, nothing is dropped; the caller marks each part delivered as soon as it is posted.
    escape: Discord markdown by default; Teams / e-mail pass their own."""
    if escape is None:
        from .spend.notify import discord_escape as escape
    src = lambda it: inbox.SOURCE_LABELS.get(it.get("source"), "")  # noqa: E731
    lines = [(f"• [{inbox.LEVEL_LABELS[it['level']]}] {src(it) + ': ' if src(it) else ''}{escape(it['title'])}", it, None)
             for it in new] + [(f"• Đã hết: {escape(r.title)}", None, r) for r in resolved]
    out, cur, n_items, r_items = [], head, [], []
    for ln, it, r in lines:
        if len(cur) + 1 + len(ln) > limit:
            out.append((cur, n_items, r_items))
            cur, n_items, r_items = head + " (tiếp)", [], []
        cur += "\n" + ln[:limit - 40]
        (n_items.append(it) if it is not None else r_items.append(r))
    out.append((cur, n_items, r_items))
    return out


def mail_html(new: List[Dict[str, Any]], resolved: List[OpsAlertState]) -> str:
    from .shared.mail_frame import b, button, join, page, pill, small, table
    count = [f"{len(new)} cảnh báo mới"] if new else []
    if resolved:
        count.append(f"{len(resolved)} cảnh báo đã hết")
    def what(it):
        ip = next((str(f["value"]) for f in it.get("facts") or [] if f.get("label") == "IP"), "")
        extra = f" · IP {ip}" if ip and ip not in it["title"] else ""          # same content as the text part: the detail stays in the app
        return join(b(it["title"]), extra, "\n", small(inbox.SOURCE_LABELS.get(it.get("source"), "")))
    rows = [(pill(it["level"], inbox.LEVEL_LABELS[it["level"]]), what(it)) for it in new]
    rows += [(pill("ok", "ĐÃ HẾT"), join(b(r.title), "\n", small(inbox.SOURCE_LABELS.get(_source_of(r), "")))) for r in resolved]
    return page("Cảnh báo vận hành", ", ".join(count), [table(("Mức", "Vấn đề"), rows, nowrap=(0,)), button("Mở danh sách sự cố", "/#/incidents")],
                MAIL_WHY)


MAIL_WHY = "Thư tự động từ ICO. Bạn nhận vì nằm trong kênh cảnh báo vận hành. Đổi người nhận: Cài đặt → Cảnh báo."


def messages(new: List[Dict[str, Any]], resolved: List[OpsAlertState], limit: int = 1900) -> List[str]:
    return [text for text, _, _ in chunks(new, resolved, limit)]


def _today():
    from .spend.fiscal import today_vn
    return today_vn()


from .alert_rules import SOURCES as _RULE_SOURCES

PUSH_SOURCES = tuple(_RULE_SOURCES)     # sources that can push (Cài đặt → Cảnh báo decides which do)
_KEY_PREFIX_SOURCE = {"cap": "capacity", "bk": "backup", "bkf": "backup", "ds": "datastore", "snap": "snapshot",
                      "alarm": "alarm", "hh": "health", "st": "storage", "as": "asset", "aw": "asset",
                      "hw": "hardware", "hwd": "hardware", "hwf": "hardware", "cfg": "config", "lc": "lifecycle", "ct": "contention", "dr": "dr"}


def _source_of(s: OpsAlertState) -> str:
    """Provider of a stored alert (rows written before the `source` column: from the key prefix)."""
    return s.source or _KEY_PREFIX_SOURCE.get(s.key.split("|", 1)[0], "")


def _sent(s: OpsAlertState) -> Set[str]:
    return {c for c in (s.sent_channels or "").split(",") if c}


def _set_sent(s: OpsAlertState, ids: Set[str]) -> None:
    s.sent_channels = ",".join(sorted(ids))


def _akey(it: Dict[str, Any]) -> str:
    return it.get("alertKey") or it["key"]


def _min_ok(ch, it: Dict[str, Any]) -> bool:
    from .shared.levels import LEVEL_RANK
    return not ch.ops_min_level or LEVEL_RANK.get(it["level"], 9) <= LEVEL_RANK.get(ch.ops_min_level, 9)


DISCORD_LIMIT = 1900         # Discord refuses > 2000 characters
SLACK_LIMIT = TELEGRAM_LIMIT = 3500   # Slack truncates long messages, Telegram refuses > 4096 characters           # Slack truncates long messages; split well below
TEAMS_LIMIT = 12000          # characters per Adaptive Card (Teams refuses payloads over ~28 KB)
MAIL_LIMIT = 200_000


def sender(db: Session, ch, what: str, post=None, mail=None):
    """(characters per message, escape(text), head line, send(text, mail subject, html())) of one channel; send raises NotifyError / ValueError on
    failure. html is only called for an e-mail channel."""
    from .shared import mailer
    from .shared.webhook import (post_json, slack_escape, slack_payload, teams_escape, teams_payload, telegram_payload, validate_discord_url,
                                 validate_slack_url, validate_teams_url, validate_telegram_url)
    from .spend.notify import NotifyError, discord_escape, parse_recipients, smtp_settings
    post, mail, head = post or post_json, mail or mailer.send, f"ICO — {what}"
    if ch.kind == "email":
        to = parse_recipients(ch.recipients)
        if not to:
            raise NotifyError("Kênh email chưa có người nhận cố định (email người phụ trách chỉ dùng cho nhắc hạn).")
        cfg = smtp_settings(db, "ICO – Cảnh báo vận hành")
        if cfg is None:
            raise NotifyError(mailer.SMTP_MISSING)

        def send_mail(text, subject, html):
            try:
                mail(cfg, to, subject, text, html())
            except mailer.MailError as exc:
                raise NotifyError(str(exc)) from None
        return MAIL_LIMIT, str, head, send_mail
    secret = secrets_box.decrypt(ch.webhook_enc)
    if ch.kind == "discord":
        url = validate_discord_url(secret)
        return DISCORD_LIMIT, discord_escape, f"**{head}**", lambda t, *_: post(url, {"content": t[:DISCORD_LIMIT], "allowed_mentions": {"parse": []}, "username": "ICO cảnh báo"})
    if ch.kind == "telegram":
        url = validate_telegram_url(secret)
        return TELEGRAM_LIMIT, str, head, lambda t, *_: post(url, telegram_payload(ch.chat_id, t))
    if ch.kind == "slack":
        url = validate_slack_url(secret)
        return SLACK_LIMIT, slack_escape, f"*{head}*", lambda t, *_: post(url, slack_payload(t))
    url = validate_teams_url(secret)
    return TEAMS_LIMIT, teams_escape, head, lambda t, *_: post(url, teams_payload(t.split("\n")[0], t.split("\n")[1:]))


def _deliveries(db: Session, ch, to_new, to_resolve, post, mail):
    """[(send(), new_items, resolved_states)] for one channel."""
    limit, escape, head, send = sender(db, ch, "cảnh báo vận hành", post, mail)
    subject = f"[ICO] Cảnh báo vận hành: {len(to_new)} mới, {len(to_resolve)} đã hết"
    return [(lambda t=text, n=n, r=r: send(t, subject, lambda: mail_html(n, r)), n, r) for text, n, r in chunks(to_new, to_resolve, limit, escape, head)]


_run_lock = threading.Lock()


def check_and_notify(db: Session, post=None, computed=None, mail=None) -> Dict[str, int]:
    """Serialised (BEQ-03): the scheduler round and "Chạy ngay" never send the same alert twice —
    the second caller waits, then sees what the first one recorded. computed: (items, errors) of inbox._compute already
    run this round (the leader shares it with the event store)."""
    from .leader import db_source_lock
    with _run_lock, db_source_lock("job", "ops-alerts") as mine:      # _run_lock: this pod; the DB lock: every pod
        if not mine:                    # the leader's round (or another pod's "Chạy ngay") is sending right now
            return {"new": 0, "resolved": 0, "sent": 0, "failed": 0}
        return _check_and_notify(db, post, computed, mail)


def _check_and_notify(db: Session, post=None, computed=None, mail=None) -> Dict[str, int]:
    """Compare the current push items with the stored state and tell each channel what it has not
    been told yet: the alerts it has not received, and "Đã hết" for the ones it received that have
    cleared. Delivery is tracked per channel, so a channel that failed gets them on a later run.

    Alerts of a provider that failed this run (DB blip, bug) are left exactly as they are:
    a missing provider is "unknown", not "cleared" — no false "Đã hết" followed by a re-alert.
    Returns counters."""
    from .shared import mailer
    from .shared.webhook import WebhookError as NotifyError, post_json as _post_json
    post, mail = post or _post_json, mail or mailer.send
    from .features import get_features
    items, errors = computed or inbox._compute(db, _today())
    unknown = {e for e in errors if e in PUSH_SOURCES}
    if unknown:
        logger.warning("Ops alerts: provider(s) %s failed; their alerts are kept unchanged this run", ", ".join(sorted(unknown)))
    from . import alert_rules
    features = get_features(db)
    rules = alert_rules.rules(db)
    quiet_now = alert_rules.quiet(db).active()
    from .events.sla import muted_alert_keys
    muted = muted_alert_keys(db, items)          # maintenance window: held as they are — neither sent nor "Đã hết"
    current = {it.get("alertKey") or it["key"]: it for it in items if it["source"] in rules and rules[it["source"]].wants(it)
               and not (it.get("feature") and features.get(it["feature"]) is False)
               and (it.get("alertKey") or it["key"]) not in muted}
    states = {s.key: s for s in db.query(OpsAlertState).all()}
    channels = _channels(db)
    channel_ids = {str(ch.id) for ch in channels}
    now = dt.datetime.utcnow()

    for s in states.values():
        if s.sent_channels is None:      # row from before per-channel tracking
            _set_sent(s, set(channel_ids) if s.active and s.last_sent_at else set())

    activated = []
    for k, it in current.items():
        s = states.get(k)
        if s is None or not s.active:
            s = s or OpsAlertState(key=k)
            s.first_at, s.resolved_at, s.last_error, s.active = now, None, None, True
            _set_sent(s, set())          # a re-armed alert is owed to every channel again
            db.add(s)
            states[k] = s
            activated.append(k)
        s.title, s.source = it["title"][:500], it["source"]
    resolved = []
    for k, s in states.items():
        if s.active and k not in current and _source_of(s) not in unknown and k not in muted:
            s.active, s.resolved_at = False, now
            resolved.append(k)
    # Channels deleted since: nothing owed to them any more.
    for s in states.values():
        if _sent(s) - channel_ids and not s.active:
            _set_sent(s, _sent(s) & channel_ids)

    pending = set(activated)
    sent = failed = 0
    db.commit()                       # no transaction stays open while webhooks / SMTP answer (up to 15 s each)
    for ch in channels:
        cid = str(ch.id)
        to_new = [current[k] for k in current if cid not in _sent(states[k]) and rules[current[k]["source"]].to_channel(cid)
                  and _min_ok(ch, current[k])]
        to_resolve = [s for s in states.values() if not s.active and cid in _sent(s)]
        if quiet_now:                 # quiet hours: only VƯỢT NGƯỠNG now, the rest is owed until they end
            to_new = [it for it in to_new if it["level"] == "crit"]
            to_resolve = []
        pending.update(_akey(it) for it in to_new)
        if not to_new and not to_resolve:
            continue
        try:
            for deliver, part_new, part_resolved in _deliveries(db, ch, to_new, to_resolve, post, mail):
                deliver()
                for it in part_new:      # delivered now: a later part failing must not send this one again
                    s = states[_akey(it)]
                    _set_sent(s, _sent(s) | {cid})
                    s.last_sent_at = now
                for s in part_resolved:
                    _set_sent(s, _sent(s) - {cid})
                db.commit()              # delivered is stored at once: a crash later never re-sends this part
        except (NotifyError, secrets_box.SecretUnreadable, ValueError) as exc:
            failed += 1
            logger.warning("Ops alert to channel %s failed: %s", ch.id, exc)
            for it in to_new:
                if cid not in _sent(states[_akey(it)]):
                    states[_akey(it)].last_error = str(exc)[:500]
            continue
        except Exception as exc:  # noqa: BLE001 — a bug must not skip the commit of the other channels' state
            failed += 1
            logger.exception("Ops alert to channel %s failed unexpectedly", ch.id)
            for it in to_new:
                states[_akey(it)].last_error = f"{type(exc).__name__}"[:500]
            continue
        sent += 1
    db.commit()
    return {"new": len(pending), "resolved": len(resolved), "sent": sent, "failed": failed}
