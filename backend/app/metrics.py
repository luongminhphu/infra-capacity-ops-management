"""Time series in tiers: raw points (METRICS_RAW_DAYS, default 7) → hourly (45 days, min 35) → daily (3 years).

Collectors call `record()` once per poll; the leader's scheduler round calls `maybe_rollup()`, which at
most once per ROLLUP_EVERY recomputes the hourly buckets of the last few hours and the daily buckets of
today / yesterday from the raw points, then deletes what is past each tier's retention. Readers call
`series()`: it picks the finest tier that still covers the requested window and appends the raw points
newer than the last rollup, so a chart over 30 days is ~720 hourly values instead of ~2 900 raw ones.

Rollups are recomputed from raw (idempotent), so a missed or repeated run never double-counts.
"""
import datetime as dt
import logging
import threading
from collections import defaultdict
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from .models import DsTopVm, MetricPoint, MetricRollup

logger = logging.getLogger(__name__)

ROLLUP_EVERY = dt.timedelta(minutes=55)
RAW_MIN_DAYS = 2                    # yesterday's raw points feed the daily bucket recomputed today
HOURS_BACK = 3                      # hourly buckets recomputed each run (covers a missed run or two)
_last_run: Optional[dt.datetime] = None
_run_lock = threading.Lock()

Point = Tuple[str, str, float]      # (entity, metric, value)


def record(db: Session, kind: str, points: Iterable[Point], at: Optional[dt.datetime] = None) -> int:
    """Bulk insert one poll's values (non-finite values are skipped). Caller commits."""
    at = at or dt.datetime.utcnow()
    rows = [{"kind": kind, "entity": str(e)[:255], "metric": m, "at": at, "value": float(v)}
            for e, m, v in points if v is not None and v == v and abs(float(v)) != float("inf")]
    if rows:
        db.bulk_insert_mappings(MetricPoint, rows)
    return len(rows)


def _floor(t: dt.datetime, period: str) -> dt.datetime:
    return t.replace(minute=0, second=0, microsecond=0) if period == "hour" else t.replace(hour=0, minute=0, second=0, microsecond=0)


def _upsert(db: Session, period: str, buckets: Dict[Tuple[str, str, str, dt.datetime], List[Tuple[dt.datetime, float]]]) -> int:
    if not buckets:
        return 0
    starts = {k[3] for k in buckets}
    existing = {(r.kind, r.entity, r.metric, r.start): r for r in db.query(MetricRollup)
                .filter(MetricRollup.period == period, MetricRollup.start.in_(starts))}
    new, upd = [], []
    for key, vals in buckets.items():
        vals.sort()
        nums = [v for _, v in vals]
        row = existing.get(key)
        agg = {"count": len(nums), "sum": sum(nums), "min": min(nums), "max": max(nums), "last": nums[-1]}
        if row is None:
            new.append({"kind": key[0], "entity": key[1], "metric": key[2], "period": period, "start": key[3], **agg})
        elif (row.count, row.sum, row.min, row.max, row.last) != tuple(agg.values()):   # unchanged buckets are not rewritten
            upd.append({"id": row.id, **agg})
    if new:
        db.bulk_insert_mappings(MetricRollup, new)
    if upd:
        db.bulk_update_mappings(MetricRollup, upd)
    return len(buckets)


def raw_days(values: Dict[str, int]) -> int:
    """Raw retention in days; an older env value below 2 would delete raw points before yesterday's daily bucket is final."""
    return max(RAW_MIN_DAYS, values["metrics_raw"])


def purge_metrics(db: Session, now: Optional[dt.datetime] = None, budget_s: Optional[float] = None,
                  pause_s: float = 0.0) -> Dict[str, int]:
    """Delete raw points / hourly / daily buckets past retention, in chunks (each chunk commits). `budget_s` = one time
    budget for all of them (None = unlimited); `more` = 1 when it ran out with rows left (next rollup continues)."""
    import time
    from . import retention_policy as rp
    from .collectors.retention import delete_chunked
    v = rp.values(db)
    now = now or dt.datetime.utcnow()
    deadline = None if budget_s is None else time.monotonic() + budget_s
    jobs = {"purgedTop": (DsTopVm, DsTopVm.at < now - dt.timedelta(days=v["metrics_hourly"])),
            "purgedRaw": (MetricPoint, MetricPoint.at < now - dt.timedelta(days=raw_days(v))),
            "purgedHour": (MetricRollup, and_(MetricRollup.period == "hour",
                                              MetricRollup.start < now - dt.timedelta(days=v["metrics_hourly"]))),
            "purgedDay": (MetricRollup, and_(MetricRollup.period == "day",
                                             MetricRollup.start < now - dt.timedelta(days=v["metrics_daily"])))}
    out: Dict[str, int] = {k: delete_chunked(db, m, c, deadline=deadline, pause_s=pause_s, order=m.start if m is MetricRollup else m.at)
                           for k, (m, c) in jobs.items()}
    if deadline is not None:      # unlimited runs (admin button) add no "more": it would hide the snapshot one
        out["more"] = int(time.monotonic() >= deadline and any(db.query(m.id).filter(c).first() for m, c in jobs.values()))
    return out


def rollup(db: Session, now: Optional[dt.datetime] = None) -> Dict[str, int]:
    """Recompute recent hourly / daily buckets from raw points and purge past retention. Caller commits."""
    now = now or dt.datetime.utcnow()
    since = _floor(now, "day") - dt.timedelta(days=1)                 # yesterday 00:00: covers both tiers
    hour_from = _floor(now, "hour") - dt.timedelta(hours=HOURS_BACK)
    hourly: Dict[Tuple[str, str, str, dt.datetime], List[Tuple[dt.datetime, float]]] = defaultdict(list)
    daily: Dict[Tuple[str, str, str, dt.datetime], List[Tuple[dt.datetime, float]]] = defaultdict(list)
    q = (db.query(MetricPoint.kind, MetricPoint.entity, MetricPoint.metric, MetricPoint.at, MetricPoint.value)
         .filter(MetricPoint.at >= since).yield_per(5000))
    for kind, entity, metric, at, value in q:
        if at >= hour_from:
            hourly[(kind, entity, metric, _floor(at, "hour"))].append((at, value))
        daily[(kind, entity, metric, _floor(at, "day"))].append((at, value))
    out = {"hour": _upsert(db, "hour", hourly), "day": _upsert(db, "day", daily)}
    from .collectors.retention import PAUSE_S, TIME_BUDGET_S
    out.update(purge_metrics(db, now, TIME_BUDGET_S, PAUSE_S))
    return out


def maybe_rollup(now: Optional[dt.datetime] = None) -> Optional[Dict[str, int]]:
    """At most once per ROLLUP_EVERY in this process (the leader's round); never raises."""
    global _last_run
    from .database import SessionLocal
    now = now or dt.datetime.utcnow()
    if not _run_lock.acquire(blocking=False):
        return None
    try:
        if _last_run is not None and now - _last_run < ROLLUP_EVERY:
            return None
        with SessionLocal() as db:
            out = rollup(db, now)
            db.commit()
        _last_run = now
        return out
    except Exception:  # noqa: BLE001 — never stops polling; retried next round
        logger.exception("Metric rollup failed; will retry next round")
        return None
    finally:
        _run_lock.release()


def values_at(db: Session, kind: str, names: Sequence[str], times: Sequence[dt.datetime], max_age_h: int) -> Dict[str, Dict[str, Dict[dt.datetime, float]]]:
    """{entity: {metric: {time: last value at or before it, at most max_age_h old}}} for whole-hour `times` (any time in the last two
    days, where raw points are read too). Hourly buckets are looked up by start, so months of boundaries cost one IN query."""
    lag, tail = dt.timedelta(hours=max_age_h), [t for t in times if t > max(times) - dt.timedelta(days=2)]
    slots = {_floor(t, "hour") - dt.timedelta(hours=h): t for t in times if t == _floor(t, "hour") for h in range(1, max_age_h + 1)}
    best: Dict[Tuple[str, str, dt.datetime], Tuple[dt.datetime, float]] = {}

    def offer(entity: str, metric: str, t: dt.datetime, at: dt.datetime, value: float) -> None:
        k = (entity, metric, t)
        if k not in best or at > best[k][0]:
            best[k] = (at, value)

    q = db.query(MetricRollup.entity, MetricRollup.metric, MetricRollup.start, MetricRollup.last).filter(
        MetricRollup.kind == kind, MetricRollup.metric.in_(names), MetricRollup.period == "hour", MetricRollup.start.in_(list(slots)))
    for entity, metric, start, last in q.yield_per(5000):
        offer(entity, metric, slots[start], start, last)
    q = db.query(MetricPoint.entity, MetricPoint.metric, MetricPoint.at, MetricPoint.value).filter(
        MetricPoint.kind == kind, MetricPoint.metric.in_(names), or_(*(MetricPoint.at.between(t - lag, t) for t in tail)))
    for entity, metric, at, value in q.yield_per(5000):
        for t in tail:
            if t - lag <= at <= t:
                offer(entity, metric, t, at, value)
    out: Dict[str, Dict[str, Dict[dt.datetime, float]]] = defaultdict(lambda: defaultdict(dict))
    for (entity, metric, t), (_at, value) in best.items():
        out[entity][metric][t] = value
    return out


def _tier(db: Session, kind: str, entities: Sequence[str], metric: str, since: dt.datetime, now: dt.datetime) -> str:
    """Finest tier whose real data reaches back to `since` (oldest point ≤ since + one step); else the allowed tier
    (window within its retention) holding the oldest data, finest on a tie. One MIN query per allowed tier."""
    from . import retention_policy as rp
    v = rp.values(db)
    span = now - since
    ents = list(entities)
    tiers = (("raw", raw_days(v), dt.timedelta(hours=1)), ("hour", v["metrics_hourly"], dt.timedelta(hours=1)),
             ("day", v["metrics_daily"], dt.timedelta(days=1)))
    best, best_min = None, None
    for name, days, step in tiers:
        if span > dt.timedelta(days=days) and name != "day":
            continue
        if name == "raw":
            q = db.query(func.min(MetricPoint.at)).filter(MetricPoint.kind == kind, MetricPoint.metric == metric,
                                                          MetricPoint.entity.in_(ents))
        else:
            q = db.query(func.min(MetricRollup.start)).filter(MetricRollup.kind == kind, MetricRollup.metric == metric,
                                                              MetricRollup.period == name, MetricRollup.entity.in_(ents))
        oldest = q.scalar()
        if oldest is not None and oldest <= since + step:
            return name
        if best is None or (oldest is not None and (best_min is None or oldest < best_min)):
            best, best_min = name, oldest
    return best or "day"


def series(db: Session, kind: str, entities: Sequence[str], metric: str, since: dt.datetime,
           now: Optional[dt.datetime] = None, period: Optional[str] = None) -> Dict[str, List[Tuple[dt.datetime, float]]]:
    """{entity: [(time, value), …]} oldest first, from the finest tier whose data really covers the window (raw, hourly,
    daily averages — see `_tier`; period: that tier, whatever it covers), plus raw points newer than the last bucket."""
    now = now or dt.datetime.utcnow()
    out: Dict[str, List[Tuple[dt.datetime, float]]] = {e: [] for e in entities}
    if not entities:
        return out
    period = period or _tier(db, kind, entities, metric, since, now)
    if period == "raw":
        rows = (db.query(MetricPoint.entity, MetricPoint.at, MetricPoint.value)
                .filter(MetricPoint.kind == kind, MetricPoint.metric == metric, MetricPoint.entity.in_(list(entities)),
                        MetricPoint.at >= since).order_by(MetricPoint.at))
        for e, at, val in rows:
            out[e].append((at, val))
        return out
    last_start: Dict[str, dt.datetime] = {}
    rows = (db.query(MetricRollup.entity, MetricRollup.start, MetricRollup.sum, MetricRollup.count)
            .filter(MetricRollup.kind == kind, MetricRollup.metric == metric, MetricRollup.period == period,
                    MetricRollup.entity.in_(list(entities)), MetricRollup.start >= _floor(since, period))
            .order_by(MetricRollup.start))
    step = dt.timedelta(hours=1) if period == "hour" else dt.timedelta(days=1)
    for e, start, total, count in rows:
        out[e].append((start, total / count if count else 0.0))
        last_start[e] = start
    tail_from = min((t + step for t in last_start.values()), default=since)
    raw = (db.query(MetricPoint.entity, MetricPoint.at, MetricPoint.value)
           .filter(MetricPoint.kind == kind, MetricPoint.metric == metric, MetricPoint.entity.in_(list(entities)),
                   MetricPoint.at >= tail_from).order_by(MetricPoint.at))
    for e, at, v in raw:
        if e not in last_start or at >= last_start[e] + step:
            out[e].append((at, v))
    return out


MAX_FORECAST_DAYS = 3650     # beyond 10 years a "full date" means nothing (and huge values overflow datetime)


def linear_forecast(points: Sequence[Tuple[dt.datetime, float]], limit: float, min_days: float = 3.0) -> Optional[Dict[str, float]]:
    """Least-squares trend of a growing value; {"perDay", "daysToLimit"} or None when there is too little
    history (< min_days) or no growth. daysToLimit is measured from the last point; None when the trend
    reaches the limit only after MAX_FORECAST_DAYS (a near-flat series)."""
    if len(points) < 3:
        return None
    t0 = points[0][0]
    xs = [(t - t0).total_seconds() / 86400 for t, _ in points]
    if xs[-1] - xs[0] < min_days:
        return None
    ys = [v for _, v in points]
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        return None
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    if slope <= 0:
        return {"perDay": slope, "daysToLimit": None}
    last_fit = my + slope * (xs[-1] - mx)
    days = max(0.0, (limit - last_fit) / slope)
    return {"perDay": slope, "daysToLimit": days if days <= MAX_FORECAST_DAYS else None}
