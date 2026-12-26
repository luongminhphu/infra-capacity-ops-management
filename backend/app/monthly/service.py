"""Báo cáo vận hành tháng (ICO v2 G10b) — one content builder for the PDF (page download, report centre, e-mail) and an
outbox that sends it once per recipient per month.

* Content: each module's own function (health score, incident stats, change log, open items of the inbox — capacity /
  backup / hardware…, DR and lifecycle summaries, ITSM demand); nothing is recomputed here. A section that fails is
  reported as unreadable, the others still go out.
* Due on the first working day (Mon–Fri, not a configured holiday, Vietnam time) of month M or later in M; the report
  covers M − 1.
* Outbox (like owners/review.py): monthly_report_run UNIQUE month (PDF built once), monthly_report_notice UNIQUE
  (month, recipient). A row is claimed (pending/failed → sending, its own commit) before the SMTP call; a crash after the
  claim leaves it "sending" and it is never resent (at most once). dry_run keeps the rows as "preview"."""
import datetime as dt
import hashlib
import logging
import re
from collections import Counter
from typing import Any, Callable, Dict, List, Optional

from sqlalchemy import func, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import get_settings
from ..shared import blobstore, mailer
from ..shared.mail_frame import button, p, page
from ..timeutil import add_months, to_vn_str
from .models import MonthlyReportConfig, MonthlyReportNotice, MonthlyReportRun

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
ARCHIVE_USER = "ICO (báo cáo tháng tự động)"
PDF_PATH = "/api/monthly-report/report.pdf"
ITEM_SOURCES = ("capacity", "backup", "dr", "hardware", "flex", "lifecycle", "config", "contention", "datastore", "storage")
CHART_MONTHS, TOP_ITEMS = 6, 2
# What management is asked for when a source has items at CẢNH BÁO / VƯỢT NGƯỠNG
ASK = {"capacity": "Duyệt bổ sung tài nguyên hoặc thu hồi VM không dùng", "backup": "Chốt hạn xử lý job lỗi và VM chưa có backup",
       "dr": "Chốt lịch diễn tập khôi phục, bản backup chống sửa xoá, backup vCenter", "hardware": "Duyệt thay linh kiện hoặc mở phiếu bảo hành",
       "flex": "Duyệt xử lý phần cứng hoặc dung lượng Flex Appliance", "lifecycle": "Duyệt lịch vá, nâng cấp hoặc gia hạn",
       "config": "Duyệt lịch sửa cấu hình hoặc ngoại lệ có thời hạn", "contention": "Chọn đổi cấu hình VM, chuyển host hoặc bổ sung tài nguyên",
       "datastore": "Duyệt dọn, chuyển VM hoặc mở rộng datastore", "storage": "Duyệt dọn hoặc mở rộng dung lượng mảng"}
_MONTH = re.compile(r"^(20\d\d)-(0[1-9]|1[0-2])$")


# ---------------------------------------------------------------- calendar
def parse_month(month: str) -> str:
    if not _MONTH.match(month or ""):
        raise ValueError("Tháng theo dạng YYYY-MM.")
    return month


def previous_month(today: dt.date) -> str:
    first = today.replace(day=1) - dt.timedelta(days=1)
    return first.strftime("%Y-%m")


def first_working_day(year: int, month: int, holidays=frozenset()) -> dt.date:
    """First Mon–Fri of the month that is not a holiday; a month of holidays only falls back to its first Mon–Fri."""
    d = dt.date(year, month, 1)
    days = []
    while d.month == month:
        if d.weekday() < 5:
            if d not in holidays:
                return d
            days.append(d)
        d += dt.timedelta(days=1)
    return days[0]


MAX_HOLIDAYS = 60


def parse_holidays(raw: Any) -> List[str]:
    if isinstance(raw, (list, tuple)) and all(isinstance(x, str) for x in raw):
        raw = ",".join(raw)
    if raw is not None and not isinstance(raw, str):
        raise ValueError("Ngày nghỉ lễ phải là chuỗi hoặc danh sách ngày YYYY-MM-DD.")
    out = set()
    for item in re.split(r"[,\s;]+", raw or ""):
        if item:
            try:
                out.add(dt.date.fromisoformat(item).isoformat())
            except ValueError:
                raise ValueError(f"Ngày nghỉ lễ “{item[:20]}” không hợp lệ — nhập dạng YYYY-MM-DD.") from None
    if len(out) > MAX_HOLIDAYS:
        raise ValueError(f"Tối đa {MAX_HOLIDAYS} ngày nghỉ lễ.")
    return sorted(out)


def window(month: str):
    """[start, end) of a Vietnam month in naive UTC."""
    y, m = map(int, parse_month(month).split("-"))
    start = dt.datetime(y, m, 1) - dt.timedelta(hours=7)
    end = dt.datetime(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(hours=7)
    return start, end


def label(month: str) -> str:
    y, m = month.split("-")
    return f"{m}/{y}"


# ---------------------------------------------------------------- content
def _section(fn: Callable[[], Any]) -> Any:
    try:
        return fn()
    except Exception:  # noqa: BLE001 — one module failing must not stop the report
        logger.exception("Monthly report section failed")
        return None


def build(db: Session, month: str, today: Optional[dt.date] = None) -> Dict[str, Any]:
    from .. import inbox
    from ..features import get_features
    from ..spend.fiscal import today_vn
    today = today or today_vn()
    start, end = window(month)
    last = end - dt.timedelta(seconds=1)
    features = get_features(db)
    on = lambda f: features.get(f) is not False  # noqa: E731

    def health():
        from ..healthscore import service
        rep = service.report(db)
        cl = rep["clusters"]
        return {"clusters": len(cl), "avg": round(sum(c["score"] for c in cl) / len(cl), 1) if cl else None,
                "worstClusters": cl[:5], "worstSystems": rep["systems"][:5],
                "levels": Counter(c["level"] for c in cl + rep["systems"])}

    def incidents():
        from ..events import service
        st = service.stats(db, months=CHART_MONTHS, now=last)
        by = {r["key"]: r for r in st["byMonth"]}
        keys = [add_months(dt.date.fromisoformat(f"{month}-01"), -i).strftime("%Y-%m") for i in range(CHART_MONTHS)]
        oldest = db.query(func.min(service.OpsIncident.opened_at)).scalar()
        first = to_vn_str(oldest, "%Y-%m") if oldest else month       # months before the first recorded incident are unknown, not 0
        return {"month": by.get(month), "prev": by.get(keys[1]),
                "trend": [{"label": label(k), "incidents": (by.get(k) or {}).get("incidents", 0)} for k in reversed(keys) if k >= first]}

    def changes():
        from ..events.changes import count_by_kind
        by = count_by_kind(db, start, end)
        return {"total": sum(r["count"] for r in by), "byKind": by}

    def items():
        got, errors = inbox._compute(db, today)
        rank = {"crit": 0, "bad": 1, "warn": 2}
        out = {}
        for src in ITEM_SOURCES:
            rows = sorted((it for it in got if it["source"] == src and it["level"] in rank and not it["role"]      # what only some roles may see is not mailed
                           and not (it.get("feature") and not on(it["feature"]))), key=lambda it: (rank[it["level"]], it["title"]))
            top = {}                                       # one line per title, at its worst level, worst first
            for it in rows:
                top.setdefault(it["title"], {"level": it["level"], "title": it["title"]})
            out[src] = {"label": inbox.SOURCE_LABELS.get(src, src), "error": src in errors,
                        "counts": {lv: sum(1 for it in rows if it["level"] == lv) for lv in rank},
                        "top": list(top.values())[:TOP_ITEMS]}
        return out

    def dr():
        from ..dr import service
        return service.report(db, today)["summary"] if on("backup") else None

    def lifecycle():
        from ..lifecycle import service
        return service.report(db, today)["summary"]

    def demand():
        from ..itsm import process
        st = process.stats(db, months=1, now=last)
        return next((r for r in st["byMonth"] if r["month"] == month), None) or {}

    def cleaned():
        from ..showback import reclaim_track
        return reclaim_track.month(db, start, end)

    d = {"month": month, "label": label(month), "health": _section(health), "incidents": _section(incidents),
         "changes": _section(changes), "items": _section(items), "dr": _section(dr), "lifecycle": _section(lifecycle),
         "demand": _section(demand), "cleaned": _section(cleaned)}
    d["decisions"] = None if d["items"] is None else decisions(d["items"])
    d["headline"] = headline(d)
    return d


def decisions(items: Dict[str, Any]) -> List[Dict[str, Any]]:
    """One line per source with open items at CẢNH BÁO / VƯỢT NGƯỠNG, worst first: the worst item, how many more, what is asked."""
    out = [{"level": s["top"][0]["level"], "source": s["label"], "title": s["top"][0]["title"], "more": s["counts"]["crit"] + s["counts"]["bad"] - 1, "ask": ASK[src]}
           for src, s in items.items() if s["counts"]["crit"] + s["counts"]["bad"]]
    return sorted(out, key=lambda r: (r["level"] != "crit", -r["more"]))


def headline(d: Dict[str, Any]) -> str:
    from ..pdf_kit import vn
    parts = []
    h = d.get("health") or {}
    if h.get("avg") is not None:
        parts.append(f"điểm sức khoẻ cluster trung bình {vn(h['avg'], 1)}")
    inc = (d.get("incidents") or {}).get("month")
    parts.append(f"{vn(inc['incidents'])} sự cố ({vn(inc['crit'])} VƯỢT NGƯỠNG)" if inc else "không có sự cố")
    if d.get("changes"):
        parts.append(f"{vn(d['changes']['total'])} thay đổi vCenter")
    cl = d.get("cleaned") or {}
    if cl.get("count") or cl.get("saving"):
        parts.append(f"đã dọn {vn(cl['count'])} mục, tiết kiệm xác nhận {vn(cl['saving'])} đ / tháng")
    crit = sum(s["counts"]["crit"] + s["counts"]["bad"] for s in (d.get("items") or {}).values())
    parts.append(f"{vn(crit)} mục CẢNH BÁO / VƯỢT NGƯỠNG đang mở")
    return f"Tháng {d['label']}: " + ", ".join(parts) + "."


def pdf(db: Session, month: str) -> bytes:
    from ..report_monthly import build_pdf
    return build_pdf(build(db, month), ARCHIVE_USER)


# ---------------------------------------------------------------- settings
def config(db: Session) -> MonthlyReportConfig:
    return db.get(MonthlyReportConfig, 1) or MonthlyReportConfig(id=1, enabled=False, dry_run=True, recipients=None,
                                                                 weekly_enabled=False, weekly_dry_run=True)


def save_config(db: Session, data: Dict[str, Any], user: str) -> MonthlyReportConfig:
    from ..spend.notify import NotifyError, parse_recipients
    try:
        to = parse_recipients(data.get("recipients"))
    except NotifyError as exc:
        raise ValueError(str(exc)) from None
    row = db.get(MonthlyReportConfig, 1)
    if row is None:
        row = MonthlyReportConfig(id=1, weekly_enabled=False, weekly_dry_run=True)
        db.add(row)
    row.enabled, row.dry_run = bool(data.get("enabled")), bool(data.get("dryRun", True))
    if "weeklyEnabled" in data:              # a PUT without the key keeps the weekly digest settings
        row.weekly_enabled = bool(data["weeklyEnabled"])
    if "weeklyDryRun" in data:
        row.weekly_dry_run = bool(data["weeklyDryRun"])
    row.recipients = ", ".join(to) or None
    if "holidays" in data:                   # a PUT without the key keeps the list
        row.holidays = ", ".join(parse_holidays(data["holidays"])) or None
    row.updated_by, row.updated_at = user, dt.datetime.utcnow()
    return row


def config_out(db: Session, limit: int = 60) -> Dict[str, Any]:
    c = config(db)
    rows = db.query(MonthlyReportNotice).order_by(MonthlyReportNotice.month.desc(), MonthlyReportNotice.recipient).limit(limit)
    from .models import WeeklyDigestNotice
    wk = db.query(WeeklyDigestNotice).order_by(WeeklyDigestNotice.week.desc(), WeeklyDigestNotice.recipient).limit(limit)
    return {"enabled": bool(c.enabled), "dryRun": c.dry_run is not False, "recipients": c.recipients or "",
            "weeklyEnabled": bool(c.weekly_enabled), "weeklyDryRun": c.weekly_dry_run is not False,
            "weeklyNotices": [{"week": n.week, "recipient": n.recipient, "status": n.status, "attempts": n.attempts,
                               "sentAt": to_vn_str(n.sent_at) if n.sent_at else None, "error": n.error} for n in wk],
            "holidays": parse_holidays(c.holidays),
            "updatedBy": c.updated_by, "updatedAt": to_vn_str(c.updated_at) if c.updated_at else None,
            "notices": [{"month": n.month, "recipient": n.recipient, "status": n.status, "attempts": n.attempts,
                         "sentAt": to_vn_str(n.sent_at) if n.sent_at else None, "error": n.error} for n in rows]}


# ---------------------------------------------------------------- outbox
def _ensure_run(db: Session, month: str) -> MonthlyReportRun:
    run = db.query(MonthlyReportRun).filter(MonthlyReportRun.month == month).first()
    if run:
        return run
    content = build(db, month)
    from ..report_monthly import build_pdf
    data = build_pdf(content, ARCHIVE_USER)
    bucket, key = get_settings().s3_bucket_reports, blobstore.report_key("monthly", month)
    backend = blobstore.put_quiet(bucket, key, data, "application/pdf")
    run = MonthlyReportRun(month=month, pdf=data, headline=content["headline"][:500], sha256=hashlib.sha256(data).hexdigest(),
                           storage_key=key if backend else None, blob_backend=backend)
    db.add(run)
    try:
        db.commit()
    except IntegrityError:                  # another pod built it first: use theirs
        db.rollback()
        blobstore.delete_quiet(backend, bucket, key)
        return db.query(MonthlyReportRun).filter(MonthlyReportRun.month == month).one()
    except Exception:
        db.rollback()
        blobstore.delete_quiet(backend, bucket, key)
        raise
    from .. import report_archive
    _section(lambda: report_archive.save(ARCHIVE_USER, PDF_PATH, f"month={month}",
                                         f'attachment; filename="{filename(month)}"', data))
    return run


def pdf_of(run: MonthlyReportRun) -> bytes:
    """The month's PDF: from the object store when intact, else the DB column."""
    return blobstore.read_or(run.blob_backend or "fs", get_settings().s3_bucket_reports, run.storage_key, run.sha256,
                             lambda: run.pdf, "monthly report")


def filename(month: str) -> str:
    return f"ICO_Bao_cao_thang_{month}.pdf"


def queue_notices(db: Session, col, period: str, recipients: List[str], dry_run: bool) -> None:
    """Outbox rows of one period (col = Model.month / Model.week); shared with the weekly digest."""
    Model = col.class_
    have = {r for (r,) in db.query(Model.recipient).filter(col == period)}
    for to in recipients:
        if to in have:
            continue
        db.add(Model(**{col.key: period}, recipient=to, status="preview" if dry_run else "pending"))
        try:
            db.commit()
        except IntegrityError:              # queued by another sender meanwhile
            db.rollback()
    if not dry_run:                          # dry run switched off: previews of the CURRENT recipients become real e-mails (C-87)
        db.query(Model).filter(col == period, Model.status == "preview", Model.recipient.in_(recipients)) \
            .update({"status": "pending"}, synchronize_session=False)
        db.commit()


def open_notices(db: Session, col, period: str, recipients: List[str]):
    """Query of the rows still to send (pending, or failed with attempts left) for the current recipients only:
    rows of a removed recipient stay untouched, never mailed (C-87)."""
    Model = col.class_
    return db.query(Model.id).filter(col == period, Model.recipient.in_(recipients), Model.status.in_(("pending", "failed")),
                                     Model.attempts < MAX_ATTEMPTS)


def deliver_notices(db: Session, col, period: str, recipients: List[str], smtp_name: str, make_message: Callable[[], tuple],
                    send, now: dt.datetime) -> Dict[str, int]:
    """Claim (pending/failed → sending, own commit) then send each row of the period; make_message() -> (subject, text,
    html, attachments) runs only when a row is due. A crash after the claim leaves "sending": never resent."""
    from ..spend.notify import smtp_settings
    Model = col.class_
    out = {"sent": 0, "failed": 0}
    ids = [i for (i,) in open_notices(db, col, period, recipients)]
    if not ids:
        return out
    cfg = smtp_settings(db, smtp_name)
    if cfg is None:
        raise ValueError(mailer.SMTP_MISSING)
    try:
        subject, text, body, attachments = make_message()
    except blobstore.BlobError as exc:        # the PDF cannot be read: send nothing (never an empty attachment), note why, keep
        db.query(Model).filter(Model.id.in_(ids), Model.status.in_(("pending", "failed"))).update(   # attempts: retried next round
            {"error": blobstore.safe_error(exc)[:300]}, synchronize_session=False)
        db.commit()
        return {"sent": 0, "failed": len(ids)}
    for nid in ids:
        claimed = db.execute(update(Model)
                             .where(Model.id == nid, Model.status.in_(("pending", "failed")), Model.attempts < MAX_ATTEMPTS)
                             .values(status="sending", claimed_at=now, attempts=Model.attempts + 1)
                             .execution_options(synchronize_session=False)).rowcount
        db.commit()
        if not claimed:                      # another sender took it
            continue
        n = db.get(Model, nid)
        try:
            send(cfg, [n.recipient], subject, text, body, attachments)
        except Exception as exc:  # noqa: BLE001 — refused by the server before acceptance: retried next round
            n.status, n.error = "failed", str(exc)[:300]
            out["failed"] += 1
        else:
            n.status, n.sent_at, n.error = "sent", dt.datetime.utcnow(), None
            out["sent"] += 1
        db.commit()
    return out


def _deliver(db: Session, run: MonthlyReportRun, recipients: List[str], send, now: dt.datetime) -> Dict[str, int]:
    def message():
        text = (f"{run.headline or ''}\n\nBáo cáo đầy đủ ở file PDF đính kèm (cũng có trong Kho báo cáo của ICO).\n"
                "Email gửi tự động mỗi tháng — đổi người nhận ở Cài đặt → Cảnh báo → Báo cáo tháng.")
        return (f"[ICO] Báo cáo vận hành tháng {label(run.month)}", text,
                page("Báo cáo tháng", f"Báo cáo vận hành tháng {label(run.month)}",
                     [p(run.headline or ""), p("Báo cáo đầy đủ ở file PDF đính kèm, cũng có trong Kho báo cáo của ICO."),
                      button("Mở Kho báo cáo", "/#/docs/archive")],
                     "Thư tự động mỗi tháng từ ICO. Đổi người nhận: Cài đặt → Cảnh báo → Báo cáo tháng.", doc="monthly"),
                [(filename(run.month), pdf_of(run), "application/pdf")])
    return deliver_notices(db, MonthlyReportNotice.month, run.month, recipients, "ICO – Báo cáo tháng", message, send, now)


def tick(db: Session, today: Optional[dt.date] = None, now: Optional[dt.datetime] = None, force: bool = False,
         send=None) -> Optional[Dict[str, Any]]:
    """Leader step (and "Chạy ngay"). None when off / not due / nothing left to do."""
    from ..leader import db_source_lock
    from ..spend.fiscal import today_vn
    from ..spend.notify import parse_recipients
    today, now, send = today or today_vn(), now or dt.datetime.utcnow(), send or mailer.send
    c = config(db)
    if not c.enabled:
        return None
    if not force and today < first_working_day(today.year, today.month, frozenset(map(dt.date.fromisoformat, parse_holidays(c.holidays)))):
        return None
    month = previous_month(today)
    recipients = parse_recipients(c.recipients)
    dry = c.dry_run is not False
    open_rows = open_notices(db, MonthlyReportNotice.month, month, recipients).first()
    queued = {r for (r,) in db.query(MonthlyReportNotice.recipient).filter(MonthlyReportNotice.month == month)}
    has_run = db.query(MonthlyReportRun.id).filter(MonthlyReportRun.month == month).first()
    preview_left = not dry and db.query(MonthlyReportNotice.id).filter(MonthlyReportNotice.month == month, MonthlyReportNotice.status == "preview",
                                                                       MonthlyReportNotice.recipient.in_(recipients)).first()
    if has_run and not open_rows and not preview_left and set(recipients) <= queued:
        return None                          # this month is done
    with db_source_lock("job", "monthly-report") as mine:
        if not mine:
            return None
        run = _ensure_run(db, month)
        queue_notices(db, MonthlyReportNotice.month, month, recipients, dry)
        res = {"month": month, "dryRun": dry, "recipients": len(recipients), "sent": 0, "failed": 0}
        if not dry:
            res.update(_deliver(db, run, recipients, send, now))
        return res
