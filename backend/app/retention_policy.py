"""Data retention registry: one list of data kinds, their default / min / max and how to count them.

The admin sets how long each kind is kept (Settings → Lưu trữ dữ liệu, `app_settings` row `retention.<key>`); every
purge reads the effective value through `get` / `values`. Environment variables (SNAPSHOT_RETENTION_MONTHS …) stay as the
default, so existing deployments behave the same until an admin changes a value. Evidence kinds (ISO 27001) cannot be
set below 12 months. Incidents are never purged (they are the monthly statistics).
"""
import datetime as dt
import json
import logging
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple

from sqlalchemy import Date, func, text
from sqlalchemy.orm import Session

from .collectors.retention import delete_chunked, months_ago, thin_victims
from .config import get_settings
from .models import AppSetting

logger = logging.getLogger("vco.retention")

PREFIX = "retention."
GROUPS = ("Kiểm kê & hiệu năng", "Backup", "Sự kiện & đối soát", "Nhật ký hệ thống", "Báo cáo & AI")
ISO_NOTE = "Bằng chứng ISO 27001 · tối thiểu 12 tháng"
MANUAL_JOB = "retention-manual"
STATEMENT_TIMEOUT_MS = 8000


@dataclass(frozen=True)
class Spec:
    key: str
    label: str
    group: str
    unit: str                                  # "ngày" | "tháng"
    default: Callable[[], int]                 # env (Settings) or constant; read at call time
    min: int
    max: int
    targets: Callable[[Session], List[Tuple[Any, Any, tuple]]]   # [(model, time column, extra filters)] counted / purged
    iso: bool = False
    note: str = ""
    job: Optional[str] = None                  # job_runs job that records the purge counters …
    counter: Optional[str] = None              # … and the counter key of this kind
    keep: Optional[Callable[[Session], tuple]] = None   # filters of rows that are never deleted (excluded from willDelete only)
    will_unit: str = "dòng"                    # what willDelete counts


def _snapshots(_db=None):
    from .models import SnapshotRun
    return [(SnapshotRun, SnapshotRun.started_at, ())]


def _keep_newest_runs(db):
    """The newest good run of each vCenter is never deleted."""
    from .collectors import retention as r
    from .models import SnapshotRun
    keep = r._protected_run_ids(db)
    return (SnapshotRun.id.notin_(keep),) if keep else ()


def _events(_db=None):
    from .events.models import OpsEvent
    return [(OpsEvent, OpsEvent.at, ())]


def _changes(_db=None):
    from .events.models import ChangeLog
    return [(ChangeLog, ChangeLog.at, ())]


def _correlation(_db=None):
    from .correlation.models import IpBinding, XcheckFinding
    return [(IpBinding, IpBinding.ended_at, ()), (XcheckFinding, XcheckFinding.resolved_at, (XcheckFinding.state == "resolved",))]


def _hw(_db=None):
    from .hardware.models import HwAlert
    return [(HwAlert, HwAlert.at, ())]


def _ep_alert(_db=None):
    from .endpoint.models import EpAlert
    return [(EpAlert, EpAlert.raised_at, ())]


def _backup(_db=None):
    from .models import BackupJob
    return [(BackupJob, BackupJob.start_time, ())]


def _metric_raw(_db=None):
    from .models import MetricPoint
    return [(MetricPoint, MetricPoint.at, ())]


def _rollup(period: str):
    def targets(_db=None):
        from .models import MetricRollup
        return [(MetricRollup, MetricRollup.start, (MetricRollup.period == period,))]
    return targets


def _simple(name: str, col: str):
    def targets(_db=None):
        from . import models
        m = getattr(models, name)
        return [(m, getattr(m, col), ())]
    return targets


def _page_flow(_db=None):
    from .models import PageFlow
    return [(PageFlow, PageFlow.day, ())]


def _s(attr: str, fallback: int) -> Callable[[], int]:
    return lambda: int(getattr(get_settings(), attr, fallback))


SPECS: Tuple[Spec, ...] = (
    Spec("snapshots", "Lịch sử kiểm kê vCenter / Proxmox / Nutanix", GROUPS[0], "tháng", _s("snapshot_retention_months", 6), 1, 120,
         _snapshots, note="Luôn giữ lần đọc tốt mới nhất của mỗi nguồn.", job="retention", counter="aged_runs",
         keep=_keep_newest_runs, will_unit="lần đọc (kèm dòng VM / host)"),
    Spec("snapshots_full", "Lịch sử kiểm kê giữ đủ mọi lần đọc", GROUPS[0], "ngày", _s("snapshot_full_days", 14), 0, 60,
         _snapshots, note="Cũ hơn: giữ 1 lần đọc mỗi 6 giờ. 0 = không thưa.", job="retention", counter="thinned_runs",
         will_unit="lần đọc (kèm dòng VM / host)"),
    Spec("metrics_raw", "Số đo thô (chuỗi thời gian)", GROUPS[0], "ngày", _s("metrics_raw_days", 7), 2, 90, _metric_raw,
         job="metrics", counter="purgedRaw"),
    Spec("metrics_hourly", "Số đo gộp theo giờ", GROUPS[0], "ngày", lambda: max(35, _s("metrics_hourly_days", 45)()), 35, 730, _rollup("hour"),
         job="metrics", counter="purgedHour"),
    Spec("metrics_daily", "Số đo gộp theo ngày", GROUPS[0], "ngày", _s("metrics_daily_days", 1095), 90, 3650, _rollup("day"),
         note="Dùng cho dự báo đầy và xu hướng nhiều năm.", job="metrics", counter="purgedDay"),
    Spec("hw_alert", "Cảnh báo phần cứng Dell OME", GROUPS[0], "tháng", _s("hw_alert_retention_months", 13), 1, 120, _hw,
         job="retention", counter="hw_alert"),
    Spec("backup", "Lịch sử job / lần đồng bộ NetBackup", GROUPS[1], "ngày", _s("backup_retention_days", 183), 30, 1095, _backup,
         note="Luôn giữ lần đồng bộ tốt mới nhất của mỗi máy chủ."),
    Spec("ops_event", "Sự kiện hạ tầng", GROUPS[2], "tháng", lambda: 13, 12, 120, _events, iso=True,
         note="Sự cố (incident) giữ mãi, không bị xoá.", job="retention", counter="ops_event"),
    Spec("change_log", "Nhật ký thay đổi", GROUPS[2], "tháng", lambda: 13, 12, 120, _changes, iso=True,
         job="retention", counter="change_log"),
    Spec("ep_alert", "Cảnh báo Sophos Central", GROUPS[2], "tháng", lambda: 13, 1, 120, _ep_alert,
         job="retention", counter="ep_alert"),
    Spec("correlation", "Lịch sử IP và finding đối soát", GROUPS[2], "tháng", lambda: 13, 12, 120, _correlation, iso=True,
         job="retention", counter="ip_binding"),
    Spec("app_logs", "Nhật ký ứng dụng và hiệu năng request", GROUPS[3], "ngày", _s("obs_retention_days", 30), 1, 365, _simple("AppLog", "at")),
    Spec("job_runs", "Lịch sử chạy job nền", GROUPS[3], "ngày", lambda: 90, 7, 730, _simple("JobRun", "started_at")),
    Spec("audit_log", "Nhật ký thao tác (audit)", GROUPS[3], "ngày", lambda: 365, 365, 3650, _simple("AuditLog", "at"), iso=True),
    Spec("ai_runs", "Lịch sử gọi AI", GROUPS[4], "ngày", lambda: 400, 30, 1825, _simple("AiRun", "created_at")),
    Spec("page_flow", "Đường đi giữa các trang (đo mức dùng)", GROUPS[3], "ngày", lambda: 400, 30, 1825, _page_flow),
    Spec("report_archive", "Kho báo cáo PDF", GROUPS[4], "ngày", lambda: 400, 30, 1825, _simple("ReportArchive", "created_at"),
         note="Mỗi người giữ tối đa 100 bản gần nhất."),
)
BY_KEY: Dict[str, Spec] = {s.key: s for s in SPECS}
_PERF_LINKED = {"app_logs"}                    # perf_buckets follow the app-log retention (same cutoff)


def cutoff(spec: Spec, value: int, now: Optional[dt.datetime] = None) -> dt.datetime:
    now = now or dt.datetime.utcnow()
    return months_ago(now, value) if spec.unit == "tháng" else now - dt.timedelta(days=value)


_warned: set = set()


def overrides(db: Session) -> Dict[str, int]:
    """Admin-set values within [min, max] — one query for every kind."""
    out: Dict[str, int] = {}
    for k, v in db.query(AppSetting.key, AppSetting.value).filter(AppSetting.key.like(PREFIX + "%")).all():
        spec = BY_KEY.get(k[len(PREFIX):])
        try:
            n = int(v)
        except (TypeError, ValueError):
            n = None
        if spec and n is not None and spec.min <= n <= spec.max:
            out[spec.key] = n
        elif spec and spec.key == "snapshots_full":   # thinning cannot be undone: a broken override turns it off, not on
            if v not in _warned:
                _warned.add(v)
                logger.warning("Retention: unreadable %s%s = %r, thinning off", PREFIX, spec.key, v)
            out[spec.key] = 0
    return out


def values(db: Session) -> Dict[str, int]:
    """Effective value of every kind (read once per purge): app_settings, else the environment / built-in default."""
    ov = overrides(db)
    return {s.key: ov.get(s.key, s.default()) for s in SPECS}


def get(db: Session, key: str) -> int:
    return values(db)[key]


def cutoff_of(db: Session, key: str, now: Optional[dt.datetime] = None) -> dt.datetime:
    return cutoff(BY_KEY[key], get(db, key), now)


def set_value(db: Session, key: str, value: int) -> None:
    """Caller validates and commits."""
    row = db.get(AppSetting, PREFIX + key)
    if row:
        row.value = str(value)
    else:
        db.add(AppSetting(key=PREFIX + key, value=str(value)))


# ------------------------------------------------------------------ counting
def _limit_time(db: Session) -> None:
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text(f"SET LOCAL statement_timeout = {STATEMENT_TIMEOUT_MS}"))


def _estimate(db: Session, model) -> Optional[int]:
    """PostgreSQL planner row count (no table scan); None when unknown (never analyzed) or not PostgreSQL."""
    if db.get_bind().dialect.name != "postgresql":
        return None
    n = db.execute(text("SELECT reltuples::bigint FROM pg_class WHERE relname = :t AND relkind = 'r'"), {"t": model.__tablename__}).scalar()
    return int(n) if n is not None and n >= 0 else None


def scan(db: Session, spec: Spec, value: int, now: Optional[dt.datetime] = None,
         months: Optional[int] = None) -> Dict[str, Any]:
    """rows / oldest / willDelete for one kind with `value`. willDelete counts only `col < cutoff` (index range);
    value ≤ 0 (purge turned off by the environment) deletes nothing. Raises on statement timeout."""
    _limit_time(db)
    disabled = value <= 0
    if spec.key == "snapshots_full":   # same pick as the purge; rows / oldest belong to the "snapshots" line
        months = values(db)["snapshots"] if months is None else months    # caller passes the month value being saved
        floor = months_ago(now or dt.datetime.utcnow(), months) if months > 0 else None
        will = 0 if disabled or floor is None else len(thin_victims(db, value, now, floor))
        return {"rows": None, "oldest": None, "willDelete": will, "disabled": disabled}
    cut = None if disabled else cutoff(spec, value, now)
    rows, will, oldest = 0, 0, None
    for model, col, filters in spec.targets(db):
        est = None if filters else _estimate(db, model)
        rows += est if est is not None else db.query(func.count(model.id)).filter(*filters).scalar() or 0
        mn = db.query(func.min(col)).filter(*filters).scalar()
        if type(mn) is dt.date:                  # Date column (page_flow): compare / format as a datetime
            mn = dt.datetime.combine(mn, dt.time())
        oldest = mn if oldest is None or (mn is not None and mn < oldest) else oldest
        if not disabled:
            bound = cut.date() if isinstance(col.type, Date) else cut       # same day cut as purge_page_flow
            will += db.query(func.count(model.id)).filter(col < bound, *filters, *(spec.keep(db) if spec.keep else ())).scalar() or 0
    return {"rows": rows, "oldest": oldest, "willDelete": will, "disabled": disabled}


def _sizes(db: Session) -> Dict[str, int]:
    if db.get_bind().dialect.name != "postgresql":
        return {}
    rows = db.execute(text("SELECT c.relname, pg_total_relation_size(c.oid) FROM pg_class c WHERE c.relkind = 'r'")).all()
    return {r[0]: int(r[1]) for r in rows}


def _tables(spec: Spec, db: Session) -> List[str]:
    names = [m.__tablename__ for m, _c, _f in spec.targets(db)]
    if spec.key == "snapshots":
        from .collectors.retention import CHILD_MODELS
        names += [m.__tablename__ for m in CHILD_MODELS]
    if spec.key in _PERF_LINKED:
        names.append("perf_buckets")
    return names


def _last_runs(db: Session) -> Dict[str, Tuple[Optional[dt.datetime], Dict[str, Any]]]:
    from .models import JobRun
    out: Dict[str, Tuple[Optional[dt.datetime], Dict[str, Any]]] = {}
    for job in {s.job for s in SPECS if s.job}:
        r = (db.query(JobRun).filter(JobRun.job == job, JobRun.status == "ok").order_by(JobRun.started_at.desc()).first())
        try:
            counters = json.loads(r.counters) if r and r.counters else {}
        except ValueError:
            counters = {}
        out[job] = (r.started_at if r else None, counters)
    return out


def report(db: Session, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    vals, ov = values(db), overrides(db)
    runs = _last_runs(db)
    sizes: Dict[str, int] = {}
    total = None
    try:
        _limit_time(db)
        sizes = _sizes(db)
        if db.get_bind().dialect.name == "postgresql":
            total = int(db.execute(text("SELECT pg_database_size(current_database())")).scalar() or 0)
    except Exception:  # noqa: BLE001 — sizes are informative only
        db.rollback()
        logger.warning("Retention: could not read database sizes", exc_info=True)
    items = []
    for s in SPECS:
        item = {"key": s.key, "label": s.label, "group": s.group, "unit": s.unit, "value": vals[s.key], "default": s.default(),
                "min": s.min, "max": s.max, "custom": s.key in ov, "isoNote": ISO_NOTE if s.iso else None, "note": s.note or None,
                "rows": None, "oldest": None, "willDelete": None, "disabled": vals[s.key] <= 0, "willUnit": s.will_unit,
                "sizeBytes": sum(sizes.get(t, 0) for t in _tables(s, db)) if sizes and s.key != "snapshots_full" else None}
        try:
            st = scan(db, s, vals[s.key], now)
            item.update(rows=st["rows"], oldest=st["oldest"].replace(microsecond=0).isoformat() + "Z" if st["oldest"] else None,
                        willDelete=st["willDelete"])
        except Exception:  # noqa: BLE001 — one slow table must not hide the others
            db.rollback()
            logger.warning("Retention: counting %s failed", s.key, exc_info=True)
        if s.job:
            at, counters = runs.get(s.job, (None, {}))
            item["lastPurgeAt"] = at.replace(microsecond=0).isoformat() + "Z" if at else None
            item["lastPurgeCount"] = counters.get(s.counter) if at else None
            item["lastPurgeMore"] = bool(at and counters.get("more"))
        else:
            item["lastPurgeAt"], item["lastPurgeCount"], item["lastPurgeMore"] = None, None, False
        items.append(item)
    return {"items": items, "groups": list(GROUPS), "databaseBytes": total}


def validate(updates: Dict[str, Any]) -> Dict[str, int]:
    """key → int within [min, max]; raises ValueError with a Vietnamese message."""
    out: Dict[str, int] = {}
    for k, v in updates.items():
        s = BY_KEY.get(k)
        if not s:
            raise ValueError(f"Loại dữ liệu không tồn tại: {k}.")
        if isinstance(v, bool) or not isinstance(v, int):
            raise ValueError(f"{s.label}: giá trị phải là số nguyên.")
        if not s.min <= v <= s.max:
            extra = " (bằng chứng ISO 27001)" if s.iso else ""
            raise ValueError(f"{s.label}: phải từ {s.min} đến {s.max} {s.unit}{extra}.")
        out[k] = v
    return out


# ------------------------------------------------------------------ purge now
def purge_page_flow(db: Session, value: int, now: Optional[dt.datetime] = None) -> int:
    from .models import PageFlow
    return delete_chunked(db, PageFlow, PageFlow.day < cutoff(BY_KEY["page_flow"], value, now).date()) if value > 0 else 0


def purge_report_archive(db: Session, value: int, now: Optional[dt.datetime] = None) -> int:
    from . import report_archive
    from .models import ReportArchive
    return report_archive.delete_where(db, ReportArchive.created_at < cutoff(BY_KEY["report_archive"], value, now))


def purge_ai_runs(db: Session, now: Optional[dt.datetime] = None) -> Dict[str, int]:
    """AI runs only for the admin button: the daily pass leaves them to ai_platform.alert_if_needed."""
    from .models import AiRun
    return {"ai_runs": delete_chunked(db, AiRun, AiRun.created_at < cutoff(BY_KEY["ai_runs"], get(db, "ai_runs"), now))}


def run_now() -> Optional[Dict[str, Any]]:
    """Every purge once, now (admin button). Returns the counters, or None when another purge runs (this pod or another)."""
    from . import metrics, observability
    from .collectors import retention
    from .database import SessionLocal
    from .leader import db_source_lock
    with db_source_lock("job", "retention") as mine, SessionLocal() as db:
        if not mine:
            return None
        counts: Dict[str, Any] = dict(retention.purge_all(db))
        counts.update(purge_ai_runs(db))
        m = metrics.purge_metrics(db, budget_s=None)
        m.pop("more")                       # unlimited budget: keep the snapshot "more"
        counts.update(m)
        db.commit()
        if counts.get("more"):              # the 60 s budget ran out: the next poll goes on instead of tomorrow
            retention._last_purge = None
        observability.purge_old()
    return counts
