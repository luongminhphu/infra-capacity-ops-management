"""Database size watch (Cài đặt → Lưu trữ dữ liệu): one PostgreSQL measurement a day into `metrics` kind "db"
(entity "total" / table name × metric bytes / dead / live), and the Inbox source `database` computed from those saved
numbers only (never asks pg_*). File size shrinks only after VACUUM FULL / pg_repack run by hand."""
import datetime as dt
import json
import logging
import math
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func, text
from sqlalchemy.orm import Session

from . import metrics
from .config import get_settings
from .inbox import _fact, _facts, _num, item
from .models import AppSetting, JobRun, MetricPoint
from .timeutil import to_iso_utc, to_vn_date

logger = logging.getLogger("vco.retention")

PREFIX = "retention.alert."
KIND = "db"
TOP_TABLES = 15
GIB = 1024 ** 3
MIB = 1024 ** 2
DEFAULTS: Dict[str, Any] = {"volume_gb": None, "warn_pct": 70, "bad_pct": 80, "crit_pct": 90, "table_growth_pct": 50, "table_min_mb": 500}
VACUUM_DEAD_PCT, VACUUM_MIN_DEAD, VACUUM_RUNS = 20.0, 1_000_000, 3
FORECAST_MIN_POINTS = 7
STALE = dt.timedelta(hours=48)
PAGE = "set-retention"
VACUUM_NOTE = "Dung lượng file chỉ giảm sau VACUUM FULL / pg_repack chạy tay."
_warned_env = False


def env_volume_gb() -> Optional[float]:
    """DB_VOLUME_GB: a plain number of GiB; empty / "20Gi" / ≤ 0 = not declared (never raises)."""
    global _warned_env
    raw = (get_settings().db_volume_gb or "").strip()
    if not raw:
        return None
    try:
        v = float(raw)
    except ValueError:
        v = math.nan
    if math.isfinite(v) and v > 0:
        return v
    if not _warned_env:
        _warned_env = True
        logger.warning("DB_VOLUME_GB=%r is not a plain number of GiB, ignored", raw)
    return None


def _parse(key: str, raw: str) -> Any:
    try:
        v = float(raw)
    except (TypeError, ValueError):
        return DEFAULTS[key]
    if key == "volume_gb":
        return v if math.isfinite(v) and v > 0 else None
    return int(v) if math.isfinite(v) else DEFAULTS[key]


def settings(db: Session) -> Dict[str, Any]:
    """Effective thresholds (one query). volume_gb = admin value, else env; volume_override = the admin value only."""
    out = dict(DEFAULTS)
    for k, v in db.query(AppSetting.key, AppSetting.value).filter(AppSetting.key.like(PREFIX + "%")).all():
        name = k[len(PREFIX):]
        if name in DEFAULTS:
            out[name] = _parse(name, v)
    out["volume_override"] = out["volume_gb"]
    out["volume_gb"] = out["volume_gb"] or env_volume_gb()
    return out


def validate(upd: Dict[str, Any], cur: Dict[str, Any]) -> Dict[str, Any]:
    """Keys of `upd` checked against the merged set; raises ValueError with a Vietnamese message."""
    out: Dict[str, Any] = {}
    if "volume_gb" in upd:
        v = upd["volume_gb"]
        if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or not 1 <= v <= 100000):
            raise ValueError("Dung lượng volume: phải từ 1 đến 100000 GiB.")
        out["volume_gb"] = v
    for k, lo, hi, label in (("table_growth_pct", 1, 1000, "Bảng tăng nhanh (%)"), ("table_min_mb", 0, 1_000_000, "Bảng tối thiểu (MB)")):
        if k in upd:
            v = upd[k]
            if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
                raise ValueError(f"{label}: phải là số nguyên từ {lo} đến {hi}.")
            out[k] = v
    pct = {k: upd.get(k, cur[k]) for k in ("warn_pct", "bad_pct", "crit_pct")}
    if any(k in upd for k in pct):
        if any(isinstance(v, bool) or not isinstance(v, int) for v in pct.values()) or not 0 < pct["warn_pct"] < pct["bad_pct"] < pct["crit_pct"] < 100:
            raise ValueError("Ngưỡng %: theo dõi < cảnh báo < vượt ngưỡng, đều là số nguyên trong khoảng (0, 100).")
        out.update({k: pct[k] for k in pct if k in upd})
    return out


def save(db: Session, values: Dict[str, Any]) -> None:
    """Caller validates and commits. volume_gb None deletes the admin value (env applies again)."""
    for k, v in values.items():
        row = db.get(AppSetting, PREFIX + k)
        if v is None:
            if row:
                db.delete(row)
        elif row:
            row.value = str(v)
        else:
            db.add(AppSetting(key=PREFIX + k, value=str(v)))


# ------------------------------------------------------------------ measure
def measure(db: Session, now: Optional[dt.datetime] = None) -> Optional[Dict[str, int]]:
    """Total + top tables (size, dead / live tuples) into metrics. PostgreSQL only; None otherwise. Caller commits."""
    if db.get_bind().dialect.name != "postgresql":
        return None
    from .retention_policy import _limit_time
    _limit_time(db)
    total = int(db.execute(text("SELECT pg_database_size(current_database())")).scalar() or 0)
    rows = db.execute(text(
        "SELECT s.relname, pg_total_relation_size(s.relid), COALESCE(s.n_dead_tup, 0), COALESCE(s.n_live_tup, 0) "
        "FROM pg_stat_user_tables s ORDER BY 2 DESC LIMIT :n"), {"n": TOP_TABLES}).all()
    pts = [("total", "bytes", total)]
    for name, size, dead, live in rows:
        pts += [(name, "bytes", size), (name, "dead", dead), (name, "live", live)]
    metrics.record(db, KIND, pts, now)
    return {"bytes": total, "tables": len(rows)}


def maybe_measure(now: Optional[dt.datetime] = None) -> Optional[Dict[str, int]]:
    """At most once per Vietnam day, gated by the newest saved point (so pods / restarts do not repeat it). Never raises."""
    from .database import SessionLocal
    now = now or dt.datetime.utcnow()
    try:
        with SessionLocal() as db:
            if db.get_bind().dialect.name != "postgresql":
                return None
            last = db.query(func.max(MetricPoint.at)).filter(MetricPoint.kind == KIND).scalar()
            if last is not None and to_vn_date(last) == to_vn_date(now):
                return None
            out = measure(db, now)
            db.commit()
            return out
    except Exception:  # noqa: BLE001 — a failed measurement must not stop the round
        logger.exception("Database size measurement failed")
        return None


# ------------------------------------------------------------------ read + evaluate
Points = List[Tuple[dt.datetime, float]]


def _linked_retention(db: Session) -> Dict[str, str]:
    from . import retention_policy as rp
    return {t: s.label for s in rp.SPECS for t in rp._tables(s, db)}


def load(db: Session, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """Saved numbers only: metrics kind db (90 days of total, a week of tables) and the last runs of retention / metrics."""
    now = now or dt.datetime.utcnow()
    total = metrics.series(db, KIND, ["total"], "bytes", now - dt.timedelta(days=90), now)["total"]
    data: Dict[str, Any] = {"total": total, "bytes": {}, "dead": {}, "live": {}, "jobs": {}, "linked": {}}
    if total:
        names = [r[0] for r in db.query(MetricPoint.entity).filter(MetricPoint.kind == KIND, MetricPoint.metric == "bytes",
                                                                    MetricPoint.entity != "total",
                                                                    MetricPoint.at >= total[-1][0] - dt.timedelta(days=2)).distinct()]
        data["bytes"] = metrics.series(db, KIND, names, "bytes", now - dt.timedelta(days=9), now)
        data["dead"] = metrics.series(db, KIND, names, "dead", now - dt.timedelta(days=6), now)
        data["live"] = metrics.series(db, KIND, names, "live", now - dt.timedelta(days=6), now)
        data["linked"] = _linked_retention(db)
    for job in ("retention", "metrics"):
        oks = []
        for at, counters in db.query(JobRun.started_at, JobRun.counters).filter(
                JobRun.job == job, JobRun.status == "ok", JobRun.started_at >= now - dt.timedelta(hours=72)):
            try:
                oks.append((at, json.loads(counters) if counters else {}))
            except ValueError:
                oks.append((at, {}))
        data["jobs"][job] = {"last": db.query(func.max(JobRun.started_at)).filter(JobRun.job == job).scalar(), "oks": oks}
    # raw time of the newest measurement: the 90-day series is daily buckets (start of the UTC day), not the reading time
    data["measured_at"] = db.query(func.max(MetricPoint.at)).filter(MetricPoint.kind == KIND).scalar()
    return data


def _near(pts: Points, target: dt.datetime, within: dt.timedelta) -> Optional[Tuple[dt.datetime, float]]:
    best = min(pts, key=lambda p: abs(p[0] - target), default=None)
    return best if best and abs(best[0] - target) <= within else None


def _level(pct: float, st: Dict[str, Any]) -> Optional[str]:
    return next((lv for lv in ("crit", "bad", "warn") if pct >= st[f"{lv}_pct"]), None)


def evaluate(data: Dict[str, Any], st: Dict[str, Any], now: dt.datetime) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    kw = dict(role="admin", page=PAGE, page_label="Mở Lưu trữ dữ liệu")
    total, vol = data["total"], st["volume_gb"]
    measured = data.get("measured_at")
    if measured and now - measured > STALE:     # a failing measurement must not leave the old numbers looking fine
        out.append(item("database", "bad", "db|stale", "Không đo được dung lượng cơ sở dữ liệu",
                        f"Lần đo gần nhất {_num((now - measured).total_seconds() / 3600, 0)} giờ trước; xem Nhật ký job nền (dbsize) "
                        "và nhật ký ứng dụng. Các cảnh báo dung lượng bên dưới dựa trên số cũ.", **kw))
    if total:
        used = total[-1][1]
        used_gb = used / GIB
        if not vol:
            out.append(item("database", "warn", "db|novolume", "Chưa khai dung lượng volume CSDL",
                            "Khai ở Cài đặt → Lưu trữ dữ liệu (hoặc biến DB_VOLUME_GB) để có cảnh báo theo % và dự báo đầy. "
                            f"Đang dùng {_num(used_gb)} GB.", **kw))
        else:
            cap = vol * GIB
            pct = used / cap * 100
            level = _level(pct, st)
            if level:
                out.append(item("database", level, f"db|total|{level}", f"Cơ sở dữ liệu dùng {_num(pct)} % dung lượng volume",
                                f"Đang dùng {_num(used_gb)} / {_num(vol)} GB. Giảm thời gian lưu ở trang này. " + VACUUM_NOTE,
                                alert_key="db|total|crit" if level == "crit" else "db|total",
                                facts=_facts(_fact("Đang dùng", f"{_num(used_gb)} GB"), _fact("Dung lượng khai", f"{_num(vol)} GB"),
                                             _fact("Mức dùng", f"{_num(pct)} %")), **kw))
            if pct < st["crit_pct"] and len(total) >= FORECAST_MIN_POINTS:
                fc = metrics.linear_forecast(total, cap * st["crit_pct"] / 100)
                days = fc and fc["daysToLimit"]
                if days is not None and days < 90:
                    out.append(item("database", "bad" if days < 30 else "warn", "db|forecast",
                                    f"Cơ sở dữ liệu chạm {st['crit_pct']} % volume sau khoảng {_num(days, 0)} ngày",
                                    f"Tăng khoảng {_num(fc['perDay'] / MIB)} MB mỗi ngày (xu hướng 90 ngày). " + VACUUM_NOTE, **kw))
    for name, pts in data["bytes"].items():
        base = _near(pts, pts[-1][0] - dt.timedelta(days=7), dt.timedelta(days=1.5)) if len(pts) > 1 else None
        if base and base[1] > 0 and base[0] < pts[-1][0] - dt.timedelta(days=4):
            grow = (pts[-1][1] - base[1]) / base[1] * 100
            if grow > st["table_growth_pct"] and pts[-1][1] > st["table_min_mb"] * MIB:
                rel = data["linked"].get(name)
                out.append(item("database", "warn", f"db|table|{name}", f"Bảng {name} tăng {_num(grow, 0)} % trong 7 ngày",
                                f"{_num(base[1] / MIB, 0)} → {_num(pts[-1][1] / MIB, 0)} MB." + (f" Liên quan loại lưu trữ: {rel}." if rel else ""), **kw))
    for name, dead in data["dead"].items():
        live = data["live"].get(name, [])
        if len(dead) < VACUUM_RUNS or len(live) < VACUUM_RUNS:
            continue
        last = list(zip([d[1] for d in dead[-VACUUM_RUNS:]], [x[1] for x in live[-VACUUM_RUNS:]]))
        if all(d > VACUUM_MIN_DEAD and d / (d + lv) * 100 > VACUUM_DEAD_PCT for d, lv in last):
            out.append(item("database", "warn", f"db|vacuum|{name}", f"Autovacuum chậm ở bảng {name}",
                            f"{_num(last[-1][0], 0)} dòng chết ({_num(last[-1][0] / (last[-1][0] + last[-1][1]) * 100)} %) qua {VACUUM_RUNS} lần đo liên tiếp.", **kw))
    for job, j in data["jobs"].items():
        # never run (new install) or nothing at all for 48 h (scheduler / leader down: the heartbeat covers it) → no item
        if not j["last"] or j["last"] < now - STALE:
            continue
        recent = [o for o in j["oks"] if o[0] >= now - STALE]
        if not recent:
            msg = f"Job {job} không có lần chạy thành công trong 48 giờ."
        elif (job == "retention" and min(a for a, _c in j["oks"]) <= now - STALE
              and all(c.get("more") == 1 for _a, c in j["oks"])):
            msg = "Job retention chưa dọn hết trong 72 giờ qua (còn dữ liệu quá hạn ở mỗi lượt)."
        else:
            continue
        out.append(item("database", "bad", f"db|job|{job}", f"Job nền {job} có vấn đề", msg, **kw))
    return out


def items(db: Session, now: Optional[dt.datetime] = None) -> List[Dict[str, Any]]:
    now = now or dt.datetime.utcnow()
    return evaluate(load(db, now), settings(db), now)


def report(db: Session, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """GET /api/admin/retention/alerts: thresholds, latest numbers, 90-day history, current items."""
    now = now or dt.datetime.utcnow()
    data, st = load(db, now), settings(db)
    total = data["total"]
    used = total[-1][1] if total else None
    vol = st["volume_gb"]
    pct = round(used / (vol * GIB) * 100, 1) if used is not None and vol else None
    tables = []
    for name, pts in data["bytes"].items():
        dead, live = (data["dead"].get(name) or [(None, 0)])[-1][1], (data["live"].get(name) or [(None, 0)])[-1][1]
        tables.append({"name": name, "bytes": int(pts[-1][1]), "deadPct": round(dead / (dead + live) * 100, 1) if dead + live else 0.0})
    tables.sort(key=lambda t: -t["bytes"])
    return {"settings": {"volumeGb": st["volume_override"], "warnPct": st["warn_pct"], "badPct": st["bad_pct"], "critPct": st["crit_pct"],
                         "tableGrowthPct": st["table_growth_pct"], "tableMinMb": st["table_min_mb"]},
            "envVolumeGb": env_volume_gb(),
            "measuredAt": to_iso_utc(data["measured_at"]),
            "totalBytes": int(used) if used is not None else None,
            "volumeBytes": int(vol * GIB) if vol else None,
            "pct": pct,
            "level": None if pct is None else _level(pct, st) or "ok",
            "tables": tables,
            "history": [{"at": to_iso_utc(at), "bytes": int(v)} for at, v in total],
            "items": evaluate(data, st, now)}
