"""Bản tin vận hành tuần (ICO v2 Đ5-F5): one short e-mail per ISO week (Vietnam time), sent on Monday or the first working day
of the week. Counts only — no inbox titles, no incident titles, nothing behind a role or a disabled feature — so the
e-mail leaks no cost data (C-80). Outbox, claim and dry-run rules are the monthly ones (monthly/service.py)."""
import datetime as dt
import html
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from ..shared.levels import LEVEL_TEXT
from . import service
from .models import WeeklyDigestNotice

SMTP_NAME = "ICO – Bản tin tuần"
RANK = ("crit", "bad", "warn")


def last_week(today: dt.date):
    """(YYYY-Www, start, end) of the ISO week before the one holding `today`: [Mon 00:00, next Mon 00:00) Vietnam time, naive UTC."""
    monday = today - dt.timedelta(days=today.weekday() + 7)
    start = dt.datetime.combine(monday, dt.time()) - dt.timedelta(hours=7)
    return monday.strftime("%G-W%V"), start, start + dt.timedelta(days=7)


def send_day(today: dt.date, holidays=frozenset()) -> Optional[dt.date]:
    """First Mon–Fri of today's week that is not a holiday; None when all five are (the week is skipped)."""
    monday = today - dt.timedelta(days=today.weekday())
    return next((d for d in (monday + dt.timedelta(days=i) for i in range(5)) if d not in holidays), None)


def build_week(db: Session, today: dt.date) -> Dict[str, Any]:
    from .. import inbox
    from ..events import service as ev
    from ..events.changes import count_by_kind
    from ..events.models import OpsIncident
    from ..features import get_features, is_on
    week, start, end = last_week(today)
    st = ev.stats(db, since=start, until=end)
    feats = get_features(db)
    got, errors = inbox._compute(db, today)
    shown = [it for it in got if it["level"] in RANK and not it.get("role") and is_on(feats, it.get("feature"))
             and (it["source"] in service.ITEM_SOURCES or it["source"] == "runway")]
    counts = {src: {lv: sum(1 for it in shown if it["source"] == src and it["level"] == lv) for lv in RANK}
              for src in service.ITEM_SOURCES}
    runway = []
    for it in shown:
        if it["source"] == "runway" and it.get("ci"):
            when = next((f["value"] for f in it["facts"] if f["label"] == "Ngày dự kiến"), "")
            runway.append({"name": it["ci"]["name"], "vc": it["ci"].get("vc") or "", "when": when})
    by = count_by_kind(db, start, end)
    return {"week": week, "start": start, "end": end, "incidents": st["overall"] or {"incidents": 0, "mttaMin": None, "mttrMin": None},
            "resolved": ev.count_incidents(db, OpsIncident.resolved_at >= start, OpsIncident.resolved_at < end),
            "stillOpen": ev.count_incidents(db, OpsIncident.status != "resolved"),
            "changes": by, "counts": counts, "errors": sorted(e for e in errors if e in service.ITEM_SOURCES or e == "runway"), "runway": sorted(runway, key=lambda r: (r["name"], r["vc"]))}


def render(d: Dict[str, Any]) -> Dict[str, str]:
    """subject / text / html of the digest. Every string passes html.escape."""
    from ..config import get_settings
    from ..pdf_kit import vn
    from ..timeutil import to_vn_str
    period = f"{to_vn_str(d['start'], '%d/%m/%Y')} – {to_vn_str(d['end'] - dt.timedelta(seconds=1), '%d/%m/%Y')}"
    inc = d["incidents"]
    mins = lambda v: "—" if v is None else f"{vn(v, 0)} phút"  # noqa: E731
    lines: List[tuple] = [("Sự cố mở trong tuần", vn(inc["incidents"])), ("Sự cố đóng trong tuần", vn(d["resolved"])),
                          ("Sự cố còn mở", vn(d["stillOpen"])), ("MTTA / MTTR của tuần", f"{mins(inc['mttaMin'])} / {mins(inc['mttrMin'])}")]
    chg = ", ".join(f"{r['label']}: {vn(r['count'])}" for r in d["changes"]) or "không có"
    lines.append(("Thay đổi vCenter", f"{vn(sum(r['count'] for r in d['changes']))} ({chg})" if d["changes"] else "không có"))
    inbox_rows = [(src, c) for src, c in d["counts"].items() if any(c.values())]
    from .. import inbox
    items = "".join(f"<tr><td style='padding:2px 12px 2px 0'>{html.escape(inbox.SOURCE_LABELS.get(src, src))}</td>"
                    + "".join(f"<td style='padding:2px 12px 2px 0'>{html.escape(LEVEL_TEXT[lv])}: {vn(c[lv])}</td>" for lv in ("crit", "bad", "warn"))
                    + "</tr>" for src, c in inbox_rows) or "<tr><td>Không có mục CẢNH BÁO / VƯỢT NGƯỠNG.</td></tr>"
    runway = "".join(f"<li>{html.escape(r['name'])} ({html.escape(r['vc'])})"
                     f"{' — dự kiến ' + html.escape(r['when']) if r['when'] else ''}</li>" for r in d["runway"])
    base = get_settings().public_base()
    link = f"<p><a href='{html.escape(base, quote=True)}/#/incidents'>Mở ICO</a></p>" if base.lower().startswith(("http://", "https://")) else ""
    rows = "".join(f"<tr><td style='padding:2px 12px 2px 0'>{html.escape(k)}</td><td><b>{html.escape(v)}</b></td></tr>" for k, v in lines)
    body = (f"<div style='font-family:Arial,sans-serif;font-size:13px'><h3>Bản tin vận hành tuần {html.escape(d['week'])} ({period})</h3>"
            f"<table>{rows}</table><h4>Mục Inbox đang CẢNH BÁO / VƯỢT NGƯỠNG (số liệu Inbox tại thời điểm gửi)</h4><table>{items}</table>"
            + (f"<h4>Cluster sắp chạm ngưỡng</h4><ul>{runway}</ul>" if runway else "")
            + (f"<p>Nguồn chưa đọc được: {html.escape(', '.join(inbox.SOURCE_LABELS.get(e, e) for e in d['errors']))}</p>" if d["errors"] else "") + link
            + "<p style='color:#555'>Email gửi tự động mỗi tuần — đổi người nhận ở Cài đặt → Cảnh báo → Báo cáo tháng.</p></div>")
    text = "\n".join(f"{k}: {v}" for k, v in lines)
    text += "\n\nMục Inbox CẢNH BÁO / VƯỢT NGƯỠNG (tại thời điểm gửi):\n" + "\n".join(
        f"- {inbox.SOURCE_LABELS.get(src, src)}: " + ", ".join(f"{LEVEL_TEXT[lv]} {vn(c[lv])}" for lv in RANK if c[lv]) for src, c in inbox_rows)
    if d["runway"]:
        text += "\n\nCluster sắp chạm ngưỡng:\n" + "\n".join(f"- {r['name']} ({r['vc']})" + (f" — dự kiến {r['when']}" if r["when"] else "") for r in d["runway"])
    return {"subject": f"[ICO] Bản tin vận hành tuần {d['week']}", "text": f"Bản tin tuần {d['week']} ({period})\n{text}", "html": body}


def tick_weekly(db: Session, today: Optional[dt.date] = None, now: Optional[dt.datetime] = None, force: bool = False,
                send=None) -> Optional[Dict[str, Any]]:
    """Leader step (and "Chạy ngay"). None when off / not due / nothing left to do. Cheap checks run before the lock and
    before anything is built; a dry run only queues "preview" rows."""
    from ..leader import db_source_lock
    from ..shared import mailer
    from ..spend.fiscal import today_vn
    from ..spend.notify import parse_recipients
    now = now or dt.datetime.utcnow()
    today, send = today or today_vn(now), send or mailer.send
    c = service.config(db)
    if not c.weekly_enabled:                 # independent of the monthly switch (C-88)
        return None
    due = send_day(today, frozenset(map(dt.date.fromisoformat, service.parse_holidays(c.holidays))))
    if due is None or (not force and today < due):
        return None
    week = last_week(today)[0]
    col = WeeklyDigestNotice.week
    recipients, dry = parse_recipients(c.recipients), c.weekly_dry_run is not False
    queued = {r for (r,) in db.query(WeeklyDigestNotice.recipient).filter(col == week)}
    if dry:                                  # a dry run only needs a row per recipient (C-89)
        if set(recipients) <= queued:
            return None
    elif (set(recipients) <= queued and not service.open_notices(db, col, week, recipients).first()
          and not db.query(WeeklyDigestNotice.id).filter(col == week, WeeklyDigestNotice.status == "preview",
                                                         WeeklyDigestNotice.recipient.in_(recipients)).first()):
        return None
    with db_source_lock("job", "weekly-digest") as mine:
        if not mine:
            return None
        service.queue_notices(db, col, week, recipients, dry)
        res = {"week": week, "dryRun": dry, "recipients": len(recipients), "sent": 0, "failed": 0}
        if not dry:
            def message():
                m = render(build_week(db, today))
                return m["subject"], m["text"], m["html"], []
            res.update(service.deliver_notices(db, col, week, recipients, SMTP_NAME, message, send, now))
        return res
