"""Daily expiry reminders (docs/design/spend-module.md §2.3, §6, §8).

Once-only per (item, end date, threshold, channel) is enforced by the UNIQUE constraint on
spend_reminder_log / renewal_reminder_log. What is due comes from renewals.due (Opex, licenses,
Dell warranties, vSphere keys), muted objects left out. Each run:
  1. pending rows older than STALE (process died mid-send) -> 'unknown', never re-sent
     (at-most-once: a duplicate reminder costs more trust than one missed threshold);
  2. for every item expiring within the largest threshold, pick the SMALLEST threshold
     already reached; larger unsent ones become 'skipped' (catch-up after downtime sends one
     message, not three); up to 30 days overdue (not Dell) there is one more notice, threshold 0;
  3. new rows are committed as 'pending' BEFORE sending; failed rows are retried on later
     runs up to MAX_ATTEMPTS;
  4. one digest message per channel.
"""
import asyncio
import datetime as dt
import logging
import threading
from typing import Dict, List, Optional, Sequence, Tuple

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import SessionLocal
from ..features import get_features, is_on
from . import fiscal, renewals, service, settings as spend_settings
from .models import (RENEWAL_SOURCES, OpexItem, RenewalReminderLog, SpendNotifyChannel, SpendReminderLog,
                     SpendSmtpConfig, SpendVendor)
from .notify import NotifyError, PartialDelivery, ReminderLine, send

logger = logging.getLogger("vco.spend.reminder")

MAX_ATTEMPTS = 5
STALE = dt.timedelta(hours=1)
OVERDUE = dt.timedelta(days=30)
DELL_NAMED = 10
LOOP_SECONDS = 15 * 60
_lock = threading.Lock()


def pick_threshold(days_left: int, thresholds: Sequence[int]) -> Tuple[Optional[int], List[int]]:
    """(threshold to send now, larger thresholds to mark skipped). Nothing when not yet due or past due."""
    if days_left < 0:
        return None, []
    due = sorted(t for t in thresholds if days_left <= t)
    if not due:
        return None, []
    return due[0], due[1:]


def line_for(item: OpexItem, vendor: Optional[SpendVendor], today: dt.date, base_url: str) -> ReminderLine:
    return ReminderLine(
        code=item.code, title=item.title, vendor=vendor.name if vendor else "",
        end_date=service.date_vn(item.end_date), days_left=(item.end_date - today).days,
        amount="" if item.amount_gross is None else service.money_vn(item.amount_gross), owner=item.owner_name or "",
        owner_email=item.owner_email, link=f"{base_url}/#/spend-opex?code={item.code}" if base_url else None)


def _plain_line(code: str, title: str, end: dt.date, today: dt.date, base_url: str, path: str) -> ReminderLine:
    return ReminderLine(code=code, title=title, vendor="", end_date=service.date_vn(end), days_left=(end - today).days,
                        amount="", owner="", owner_email=None, link=f"{base_url}/#/{path}" if base_url else None)


def _lines(db: Session, pairs: list, today: dt.date, base_url: str) -> List[Tuple[ReminderLine, list]]:
    """[(log row, Due)] → [(message line, its log rows)]: Dell servers ending the same day share one line."""
    ids = {d.item.vendor_id for _, d in pairs if d.item is not None}
    vendors = {v.id: v for v in db.query(SpendVendor).filter(SpendVendor.id.in_(ids))} if ids else {}
    out, dell = [], {}
    for row, d in pairs:
        if d.source == "dell":
            dell.setdefault(d.end_date, []).append((row, d))
        elif d.item is not None:
            out.append((line_for(d.item, vendors.get(d.item.vendor_id), today, base_url), [row]))
        else:
            out.append((_plain_line(d.title, d.detail, d.end_date, today, base_url, d.page), [row]))
    for end, group in sorted(dell.items()):
        group.sort(key=lambda p: p[1].ref)
        names = [f"{d.ref} ({d.name})" if d.name else d.ref for _, d in group[:DELL_NAMED]]
        more = f", … và {len(group) - DELL_NAMED} máy khác" if len(group) > DELL_NAMED else ""
        first = group[0][1]
        path = first.page + (f"?{first.query}" if len(group) == 1 else "")
        out.append((_plain_line("Bảo hành Dell", f"{len(group)} máy chủ: {', '.join(names)[:600]}{more}", end, today, base_url, path),
                    [r for r, _ in group]))
    return out


def _key(row) -> tuple:
    """(source, ref, end date, threshold, channel) of a row of either log."""
    source, ref = ("opex", str(row.opex_id)) if isinstance(row, SpendReminderLog) else (row.source, row.ref)
    return source, ref, row.end_date, row.threshold_days, row.channel_id


def _new_row(d: renewals.Due, threshold: int, channel_id: int, status: str, now: dt.datetime):
    """Opex thresholds keep their own log (nothing is re-sent after the upgrade); everything else goes to the renewal log."""
    common = dict(end_date=d.end_date, threshold_days=threshold, channel_id=channel_id, status=status, attempts=0, created_at=now)
    if d.source == "opex" and threshold > 0:
        return SpendReminderLog(opex_id=int(d.ref), **common)
    return RenewalReminderLog(source=d.source, ref=d.ref, title=d.title[:300], **common)


def run(db: Session, now: Optional[dt.datetime] = None) -> Dict[str, object]:
    from ..leader import db_source_lock
    with _lock, db_source_lock("job", "spend-reminders") as mine:      # one run across pods: failed rows are re-sent once
        if not mine:
            return {"items": 0, "sent": 0, "failed": 0, "skipped": 0, "busy": True}
        return _run(db, now or dt.datetime.utcnow())


def _run(db: Session, now: dt.datetime) -> Dict[str, object]:
    cfg = spend_settings.load(db)
    today = fiscal.today_vn(now)
    stale = sum(db.query(log).filter(log.status == "pending", log.created_at < now - STALE)
                .update({log.status: "unknown", log.last_error: "Tiến trình dừng giữa lúc gửi — không gửi lại để tránh trùng."},
                        synchronize_session=False)
                for log in (SpendReminderLog, RenewalReminderLog))
    db.commit()

    channels = db.query(SpendNotifyChannel).filter(SpendNotifyChannel.enabled.is_(True)).order_by(SpendNotifyChannel.id).all()
    horizon = today + dt.timedelta(days=max(cfg.reminder_days))
    # Overdue Dell warranties are not sent: the WCRT case of the "asset" inbox source already reports those that matter.
    items = [d for d in renewals.due(db, today, until=horizon, since=today - OVERDUE, sources=RENEWAL_SOURCES)
             if not d.muted and not (d.source == "dell" and d.end_date < today)]
    summary = {"at": now, "today": today, "items": len(items), "channels": len(channels), "stale": stale,
               "sent": 0, "failed": 0, "skipped": 0}
    if not channels or not items:
        _save_state(db, summary)
        return summary

    opex_ids = [int(d.ref) for d in items if d.source == "opex"]
    existing = {_key(r): r for r in db.query(SpendReminderLog).filter(SpendReminderLog.opex_id.in_(opex_ids))}
    existing.update((_key(r), r) for r in db.query(RenewalReminderLog)
                    .filter(RenewalReminderLog.ref.in_([d.ref for d in items])))
    to_send: Dict[int, list] = {c.id: [] for c in channels}
    for d in items:
        days = (d.end_date - today).days
        target, skipped = (0, []) if days < 0 else pick_threshold(days, cfg.reminder_days)     # 0 = the one overdue notice
        if target is None:
            continue
        for ch in channels:
            for t in skipped:
                if (d.source, d.ref, d.end_date, t, ch.id) not in existing:
                    db.add(_new_row(d, t, ch.id, "skipped", now))
                    summary["skipped"] += 1
            row = existing.get((d.source, d.ref, d.end_date, target, ch.id))
            if row is None:
                row = _new_row(d, target, ch.id, "pending", now)
                db.add(row)
                to_send[ch.id].append((row, d))
            elif row.status == "failed" and row.attempts < MAX_ATTEMPTS:
                to_send[ch.id].append((row, d))
    try:
        digests = {c: _lines(db, pairs, today, cfg.app_base_url) for c, pairs in to_send.items() if pairs}      # a commit expires the items
        db.commit()        # rows exist BEFORE anything is sent
    except IntegrityError:
        db.rollback()      # another run inserted the same rows: it owns those deliveries
        logger.warning("Reminder run raced with another run; skipped this cycle")
        return summary

    smtp_cfg = db.get(SpendSmtpConfig, 1)
    for ch in channels:
        lines = digests.get(ch.id)
        if not lines:
            continue
        error = partial = None
        unreached: list = []
        try:
            send(ch, smtp_cfg, [ln for ln, _ in lines])
        except PartialDelivery as exc:       # some of it went out: a retry would repeat that part → recorded as sent
            partial, unreached = str(exc), exc.unreached
        except NotifyError as exc:
            error = str(exc)
        except Exception as exc:  # noqa: BLE001 — a bug in one channel must not stop the others
            logger.exception("Unexpected error sending reminders to channel %s", ch.id)
            error = f"Lỗi không xác định: {type(exc).__name__}"
        failed = 0
        for ln, rows in lines:
            lost = error or (partial if ln in unreached else None)      # no address for this line: nothing to repeat
            for r in rows:
                r.attempts += 1
                if lost:
                    r.status, r.last_error = "failed", lost[:500]
                    failed += 1
                else:
                    r.status, r.sent_at, r.last_error = "sent", dt.datetime.utcnow(), (partial or "")[:500] or None
        summary["failed"] += failed
        summary["sent"] += len(to_send[ch.id]) - failed
        db.commit()
        if failed:
            logger.warning("Reminder channel %s (%s) failed for %d items: %s", ch.id, ch.kind, failed, error or partial)
    _save_state(db, summary)
    logger.info("Reminder run %s: %d items due window, sent=%d failed=%d skipped=%d stale=%d", today, summary["items"],
                summary["sent"], summary["failed"], summary["skipped"], stale)
    return summary


def _save_state(db: Session, summary: Dict[str, object]) -> None:
    spend_settings.set_state(db, "reminder", {k: summary[k] for k in ("at", "today", "sent", "failed", "skipped", "stale")})
    db.commit()


def tick(now: Optional[dt.datetime] = None) -> Optional[Dict[str, object]]:
    """Called every LOOP_SECONDS: runs when the module is on and the configured hour has passed.
    Re-running the same day only retries failures — every delivery is guarded by the log."""
    from .. import leader
    now = now or dt.datetime.utcnow()
    db = SessionLocal()
    try:
        if not is_on(get_features(db), "spend"):
            return None
        local = now.replace(tzinfo=dt.timezone.utc).astimezone(fiscal.VN_TZ)
        if local.hour < spend_settings.load(db).reminder_hour:
            return None
        with leader.maintenance_shared():          # a configuration restore never overlaps a reminder run
            summary = run(db, now)
            try:
                from .contracts import purge_due        # files of old contract versions after Final
                purge_due(db, now)
            except Exception:  # noqa: BLE001 — a purge error must not hide the reminder result
                db.rollback()
                logger.exception("Contract purge failed; retrying next cycle")
            return summary
    finally:
        db.close()


async def reminder_loop() -> None:
    from ..leader import wait_until_leader
    while True:
        await wait_until_leader()          # several replicas: only the leader pod sends reminders
        try:
            await asyncio.to_thread(tick)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            logger.exception("Spend reminder tick failed; retrying next cycle")
        await asyncio.sleep(LOOP_SECONDS)
