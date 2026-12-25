"""Anomaly watch (Inbox source `anomaly`, Cài đặt → Cảnh báo): a datastore, storage array or backup client that grows far
beyond its own habit, before any fixed threshold is reached. Reads only what ICO already stored (metrics, backup_jobs,
vm_snapshots); the leader scans once an hour and keeps the ready items in `cache_entry` key "anomaly".

Operating day D = 12:00 → 12:00 next day, Vietnam time (as backup.schedule.backup_day): a night is never cut in two.
A sign to look at, not an incident: never VƯỢT NGƯỠNG, not in the event store, not in the health score."""
import datetime as dt
import json
import logging
from bisect import bisect_left
from collections import defaultdict
from statistics import median
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple
from urllib.parse import quote

from sqlalchemy import Date, String, cast, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import infra, jobruns, metrics
from .backup.client import backup_kind
from .backup.schedule import backup_day, night_label
from .backup.service import is_leaf
from .cmdb.models import vc_key
from .data_access import latest_run_for_key
from .inbox import MAX_KEPT, _entity_link, _event, _fact, _facts, _key, _num, item
from .models import AppSetting, BackupJob, CacheEntry, DatastoreState, StorageArrayState, VmSnapshot
from .shared.levels import LEVEL_RANK
from .timeutil import to_iso_utc, vn_to_utc

logger = logging.getLogger(__name__)

SETTING = "anomaly.sensitivity"
OFF = "off"
# k = MADs above the median, ratio = times the median (backup), floor_gb / floor_pct = growth too small to matter
SENSITIVITY: Dict[str, Dict[str, Any]] = {
    "low": {"label": "Thấp", "k": 8, "ratio": 5, "floor_gb": 200, "floor_pct": 10},
    "medium": {"label": "Vừa", "k": 6, "ratio": 3, "floor_gb": 100, "floor_pct": 5},
    "high": {"label": "Cao", "k": 4, "ratio": 2, "floor_gb": 50, "floor_pct": 3},
}
LOOK_DAYS = 4                       # a Friday-evening spike is still listed on Monday
BASE_DAYS, BASE_MIN = 28, 14        # habit of a datastore / array
RUN_MAX = 7                         # abnormal days in a row kept out of the habit; past a week it is the new habit (forecast covers it)
NIGHT_BASE_DAYS, NIGHT_MEDIAN_N = 125, 28       # a monthly large job must be seen at least twice to count as habit
NIGHT_MIN = {"FULL": 4, "REST": 10}
MAX_GAP = 7
MASS_CHANGE = 10                    # an incremental ≥ 10 × its median: many files changed at once
OVER_SECOND = 1.2
FULL_SOON_DAYS = 3
REPLAY_DAYS = 14
EDGE = dt.timedelta(hours=5)        # 12:00 Vietnam = 05:00 UTC; fixed for every object, not the Backup page's cut-off setting
SAMPLE_HOURS = 6                    # a boundary value must be at most this old
RESULT_KEY, PREVIEW_KEY = "anomaly", "anomaly_preview"
RESCAN = dt.timedelta(minutes=55)
STALE = dt.timedelta(hours=6)
TOP_VMS = 5
DAY = dt.timedelta(days=1)

Hit = Dict[str, Any]


def day_start(d: dt.date) -> dt.datetime:
    return vn_to_utc(d, 12)


def _days_back(last: dt.date, n: int) -> List[dt.date]:
    """The n days ending at `last`, oldest first."""
    return [last - DAY * i for i in range(n - 1, -1, -1)]


# ------------------------------------------------------------------ pure: datastore / array growth
def daily_growth(used: Dict[dt.date, float], cap: Dict[dt.date, float]) -> Dict[dt.date, float]:
    """`used` / `cap` = value at the START of each day (the running day's end is the key after it). Growth of day D needs both
    ends and the same capacity (± 1 %): a resized volume is not a growth."""
    out = {}
    for d, u in used.items():
        nxt = d + DAY
        c0, c1 = cap.get(d) or 0, cap.get(nxt) or 0
        if nxt in used and c0 > 0 and c1 > 0 and abs(c1 - c0) <= 0.01 * c0:
            out[d] = used[nxt] - u
    return out


def _second(vals: Sequence[float]) -> float:
    return sorted(vals)[-2] if len(vals) > 1 else 0.0


def growth_hits(used: Dict[dt.date, float], cap: Dict[dt.date, float], growth: Dict[dt.date, float], days: Sequence[dt.date],
                s: Dict[str, Any], pct_factor: float = 1.0) -> List[Hit]:
    """Abnormal days among `days` (oldest first). Abnormal days in a row are one run: they do not teach the habit the next day
    is compared with, and share `since`, so an ongoing run stays one alert."""
    out, run = [], []
    if not used:
        return out
    running = max(used) - DAY
    for d in _days_back(days[-1], len(days) + RUN_MAX):
        g = growth.get(d)
        if len(run) == RUN_MAX:
            run = []
        base = [growth[x] for x in _days_back(d - DAY, BASE_DAYS + len(run)) if x in growth and x not in run]
        limit = None
        if g is not None and len(base) >= BASE_MIN:
            med = median(base)
            mad = 1.4826 * median(abs(x - med) for x in base)
            limit = max(med + s["k"] * mad, OVER_SECOND * _second(base), s["floor_gb"], cap[d + DAY] * s["floor_pct"] * pct_factor / 100)
        if limit is None or g < limit:
            run = []
            continue
        run = run + [d]
        if d < days[0]:
            continue
        after, end = growth.get(d + DAY), d + DAY
        to_full = None
        if after and after >= g / 2:                # the pace holds: worth an estimate (a day not over yet: at least this day's pace)
            end += DAY
            to_full = (cap[end] - used[end]) / (max(after, g) if d + DAY == running else after)
        out.append({"day": d, "since": run[0], "gb": g, "usual": med, "daysToFull": to_full,
                    "level": "bad" if to_full is not None and to_full <= FULL_SOON_DAYS else "warn"})
    return out


def given_back(used: Dict[dt.date, float], hit: Hit) -> bool:
    """At least half of the growth is gone again (snapshot consolidated, files removed)."""
    return used[max(used)] - used[hit["day"]] <= hit["gb"] / 2


# ------------------------------------------------------------------ pure: backup volume per night
def per_night(totals: Dict[dt.date, float], ran: Set[dt.date], full: bool) -> Dict[dt.date, Tuple[float, int]]:
    """{night: (GB per night covered, nights covered)}: an incremental after idle nights carries all their changes."""
    out = {}
    order = sorted(ran)
    prev = dict(zip(order[1:], order))
    for d, gb in totals.items():
        gap = 1 if full or d not in prev else min((d - prev[d]).days, MAX_GAP)
        out[d] = (gb / gap, gap)
    return out


def night_hits(nights: Dict[dt.date, Tuple[float, int]], kind: str, days: Iterable[dt.date], s: Dict[str, Any]) -> List[Hit]:
    out = []
    order = sorted(nights)
    vals = [nights[x][0] for x in order]
    for d in days:
        gb, gap = nights.get(d, (0.0, 1))
        if gb < s["floor_gb"]:                      # the limit is never below it: skips most clients at once
            continue
        base = vals[bisect_left(order, d - DAY * NIGHT_BASE_DAYS):bisect_left(order, d)]
        if len(base) < NIGHT_MIN[kind]:
            continue
        med = median(base[-NIGHT_MEDIAN_N:])
        if gb < max(s["ratio"] * med, OVER_SECOND * _second(base), med + s["floor_gb"]):
            continue
        out.append({"day": d, "gb": gb, "usual": med, "nights": gap, "level": "bad" if kind == "REST" and gb >= MASS_CHANGE * med else "warn"})
    return out


# ------------------------------------------------------------------ read
def _boundaries(db: Session, kind: str, first: dt.date, now: dt.datetime) -> Dict[str, Dict[str, Dict[dt.date, float]]]:
    """{entity: {metric: {day: value at the start of the day}}}, `now` standing for the start of tomorrow."""
    today = backup_day(now)
    edges = {day_start(d): d for d in _days_back(today, (today - first).days + 1)}
    edges[now] = today + DAY
    found = metrics.values_at(db, kind, ("usedGB", "capacityGB"), list(edges), SAMPLE_HOURS)
    return {e: {m: {edges[t]: v for t, v in at.items()} for m, at in by.items()} for e, by in found.items()}


def _volumes(db: Session, look: int, now: dt.datetime) -> List[Dict[str, Any]]:
    """Every datastore / array that exists now, with its daily growth."""
    first = backup_day(now) - DAY * (look + RUN_MAX + BASE_DAYS)
    objs = [{"kind": "datastore", "entity": infra.ds_entity(vc, key), "id": f"{vc}|{key}", "vc": vc, "key": key, "name": name}
            for vc, key, name in db.query(DatastoreState.vcenter_key, DatastoreState.ds_key, DatastoreState.name)]
    objs += [{"kind": "array", "entity": key, "id": key, "vc": "", "key": key, "name": name or key}
             for key, name in db.query(StorageArrayState.source_key, StorageArrayState.name)]
    found = {k: _boundaries(db, k, first, now) for k in {o["kind"] for o in objs}}
    for o in objs:
        m = found[o["kind"]].get(o["entity"], {})
        o["used"], o["cap"] = m.get("usedGB", {}), m.get("capacityGB", {})
        o["growth"] = daily_growth(o["used"], o["cap"])
    return objs


def _night_col(db: Session):
    if db.get_bind().dialect.name == "postgresql":
        return cast(cast(BackupJob.start_time - EDGE, Date), String)
    return func.date(BackupJob.start_time, "-5 hours")


def _backups(db: Session, look: int, now: dt.datetime) -> List[Dict[str, Any]]:
    """GB written per client, FULL / the rest, night: successful leaf backup jobs, summed by the database."""
    since = day_start(backup_day(now) - DAY * (look + NIGHT_BASE_DAYS))
    night = _night_col(db).label("night")
    q = (db.query(BackupJob.nbu_key, BackupJob.client_key, BackupJob.schedule_type, night, func.max(BackupJob.client_name),
                  func.sum(BackupJob.kbytes))
         .filter(BackupJob.category == "backup", BackupJob.status.in_((0, 1)), BackupJob.start_time >= since, BackupJob.start_time <= now,
                 BackupJob.client_key.isnot(None), BackupJob.kbytes.isnot(None), is_leaf(since))
         .group_by(BackupJob.nbu_key, BackupJob.client_key, BackupJob.schedule_type, night))
    totals: Dict[Tuple[str, str], Dict[str, Dict[dt.date, float]]] = defaultdict(lambda: {"FULL": {}, "REST": {}})
    names: Dict[Tuple[str, str], str] = {}
    for nbu, ckey, sched, d, name, kb in q:
        kind, d = "FULL" if backup_kind(sched) == "FULL" else "REST", dt.date.fromisoformat(d)
        t = totals[(nbu, ckey)][kind]
        t[d] = t.get(d, 0.0) + kb / 1024 ** 2
        names[(nbu, ckey)] = name or ckey
    return [{"kind": kind, "nbu": nbu, "key": ckey, "name": names[(nbu, ckey)], "id": f"{nbu}|{ckey}|{kind}",
             "nights": per_night(by_kind[kind], set(by_kind["FULL"]) | set(by_kind["REST"]), kind == "FULL")}
            for (nbu, ckey), by_kind in totals.items() for kind in ("FULL", "REST") if by_kind[kind]]


def _hits(o: Dict[str, Any], days: Sequence[dt.date], s: Dict[str, Any]) -> List[Hit]:
    if "nights" in o:
        return night_hits(o["nights"], o["kind"], days, s)
    return growth_hits(o["used"], o["cap"], o["growth"], days, s, 0.5 if o["kind"] == "array" else 1.0)


def _largest(hits: Iterable[Hit]) -> Optional[Hit]:
    return max(hits, key=lambda h: h["gb"], default=None)


# ------------------------------------------------------------------ evidence + items
def vm_growth(db: Session, vc: str, names: Set[str], since: dt.datetime, until: Optional[dt.datetime] = None) -> Dict[str, List[Dict[str, Any]]]:
    """{datastore name: top VMs by disk growth, new or moved in} between the last run before `since` and the last run before `until`
    (default: the latest run)."""
    new = latest_run_for_key(db, vc, source="live", before=until)
    old = latest_run_for_key(db, vc, source="live", before=since)
    if not new or not old or old.id == new.id:
        return {}
    cols = (VmSnapshot.instance_uuid, VmSnapshot.vm, VmSnapshot.datastore, VmSnapshot.disk_used_gb)
    before = {uuid or vm: (ds, used or 0) for uuid, vm, ds, used in db.query(*cols).filter(VmSnapshot.run_id == old.id)}
    out: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for uuid, vm, ds, used in db.query(*cols).filter(VmSnapshot.run_id == new.id, VmSnapshot.datastore.in_(names)):
        was = before.get(uuid or vm)
        how = "VM mới" if was is None else "tăng" if was[0] == ds else f"chuyển từ {was[0]}"
        gb = (used or 0) - (was[1] if how == "tăng" else 0)
        if gb >= 1:
            out[ds].append({"vm": vm, "gb": gb, "how": how})
    return {ds: sorted(rows, key=lambda r: -r["gb"])[:TOP_VMS] for ds, rows in out.items()}


def _volume_item(o: Dict[str, Any], h: Hit, vms: List[Dict[str, Any]]) -> Dict[str, Any]:
    ds = o["kind"] == "datastore"
    what, night = "Datastore" if ds else "Mảng", night_label(h["day"].isoformat())
    to_full = f"khoảng {_num(h['daysToFull'])} ngày" if h["daysToFull"] is not None else None
    full = f" Giữ tốc độ này thì đầy sau {to_full}." if to_full else ""
    return item("anomaly", h["level"], _key("anom", o["kind"], o["id"], h["since"], h["level"]),
                f"{what} {o['name']} tăng bất thường {_num(h['gb'], 0)} GB trong ngày {night}",
                f"Bình thường khoảng {_num(h['usual'], 0)} GB mỗi ngày.{full}"
                + (" VM tăng nhiều nhất ở danh sách bên dưới." if vms else " Kiểm tra snapshot, VM mới và việc chép dữ liệu trong ngày đó."),
                page="infra-ds" if ds else "infra-storage", query=f"{'ds' if ds else 'array'}={quote(o['id'])}",
                page_label=f"Xem {what.lower()} này", alert_key=_key("anom", o["kind"], o["id"], h["since"]),
                ci={"type": "datastore", "key": vc_key(o["vc"], o["key"])} if ds else {"type": "storage_array", "key": o["key"]},
                facts=_facts(_fact("vCenter", o["vc"]), _fact("Tăng trong ngày", f"{_num(h['gb'], 0)} GB"),
                             _fact("Bình thường", f"{_num(h['usual'], 0)} GB mỗi ngày"),
                             _fact("Bất thường từ", night_label(h["since"].isoformat()) if h["since"] != h["day"] else None),
                             _fact("Đầy sau", to_full)),
                links=_entity_link("vm", vms[0]["vm"], o["vc"]) if vms else None,
                events=[_event("na", f"{v['vm']}: +{_num(v['gb'], 0)} GB ({v['how']})", entity={"type": "vm", "name": v["vm"], "vc": o["vc"]})
                        for v in vms])


def _backup_item(o: Dict[str, Any], h: Hit) -> Dict[str, Any]:
    kind = "bản Full" if o["kind"] == "FULL" else "bản Incremental"
    size = f"{_num(h['gb'] * h['nights'], 0)} GB" + (f" cho {h['nights']} đêm" if h["nights"] > 1 else "")
    times = f", gấp {_num(h['gb'] / h['usual'])} lần thường lệ" if h["usual"] > 0 else ""
    why = ("Nhiều dữ liệu thay đổi cùng lúc: kiểm tra mã hoá hàng loạt (ransomware) trên máy này trước, rồi tới việc chép hoặc chuyển dữ liệu."
           if h["level"] == "bad" else "Kiểm tra dữ liệu mới chép vào, ổ mới thêm hoặc policy vừa đổi.")
    return item("anomaly", h["level"], _key("anom", "backup", o["id"], h["day"], h["level"]),
                f"Backup {o['name']}: {kind} đêm {night_label(h['day'].isoformat())} {size}{times}", why,
                page="bk-clients", query=f"client={quote(o['name'])}", page_label="Xem client này", feature="backup",
                alert_key=_key("anom", "backup", o["id"], h["day"]), ci={"type": "backup_client", "name": o["name"]},
                facts=_facts(_fact("NetBackup", o["nbu"]), _fact("Lần này", size),
                             _fact("Tính mỗi đêm", f"{_num(h['gb'], 0)} GB" if h["nights"] > 1 else None),
                             _fact("Thường lệ mỗi đêm", f"{_num(h['usual'], 0)} GB")))


# ------------------------------------------------------------------ scan
def sensitivity(db: Session) -> str:
    row = db.get(AppSetting, SETTING)
    return row.value if row and row.value in SENSITIVITY else OFF


def save(db: Session, value: Any) -> None:
    """Caller commits."""
    if value != OFF and value not in SENSITIVITY:
        raise ValueError("Độ nhạy phải là off, low, medium hoặc high.")
    db.merge(AppSetting(key=SETTING, value=value))


def scan(db: Session, level: str, now: Optional[dt.datetime] = None) -> List[Dict[str, Any]]:
    """One item per object (its largest abnormal day of the last LOOK_DAYS), worst first."""
    now = now or dt.datetime.utcnow()
    s, days = SENSITIVITY[level], _days_back(backup_day(now), LOOK_DAYS)
    stores = [(o, h) for o in _volumes(db, LOOK_DAYS, now)
              if (h := _largest(x for x in _hits(o, days, s) if not given_back(o["used"], x)))]
    groups: Dict[Tuple[str, dt.date], Set[str]] = defaultdict(set)
    for o, h in stores:
        if o["kind"] == "datastore":
            groups[(o["vc"], h["day"])].add(o["name"])
    vms = {k: vm_growth(db, k[0], names, day_start(k[1])) for k, names in groups.items()}
    out = [_volume_item(o, h, vms.get((o["vc"], h["day"]), {}).get(o["name"], [])) for o, h in stores]
    out += [_backup_item(o, h) for o in _backups(db, LOOK_DAYS, now) if (h := _largest(_hits(o, days, s)))]
    return sorted(out, key=lambda i: (LEVEL_RANK[i["level"]], i["title"]))


def _put(db: Session, key: str, value: Dict[str, Any], now: dt.datetime) -> None:
    db.merge(CacheEntry(key=key, value=json.dumps(value, ensure_ascii=False), computed_at=now))


def maybe_scan(force: bool = False, now: Optional[dt.datetime] = None) -> Optional[Dict[str, int]]:
    """Once an hour, or at once when the sensitivity changed. None = off or still fresh. A failure is raised: the result then
    ages past STALE and the Inbox source reports itself unknown instead of "hết"."""
    from .database import SessionLocal
    now = now or dt.datetime.utcnow()
    with SessionLocal() as db:
        level = sensitivity(db)
        if level == OFF:
            return None
        _data, at = _result(db, level)
        if at and not force and now - at < RESCAN:
            return None
        found = scan(db, level, now)
        _put(db, RESULT_KEY, {"sensitivity": level, "total": len(found), "items": found[:MAX_KEPT]}, now)
        db.commit()
        return {"items": len(found), "bad": sum(i["level"] == "bad" for i in found)}


def rescan() -> None:
    """After an admin changed the sensitivity: any pod, under the same cross-pod lock as the leader's round."""
    try:
        jobruns.timed("anomaly", maybe_scan, True, none_is="skipped", anywhere=True)
    except Exception:  # noqa: BLE001 — the setting is saved; the leader tries again next round
        logger.exception("Anomaly scan after a settings change failed")


def _result(db: Session, level: str) -> Tuple[Dict[str, Any], Optional[dt.datetime]]:
    """Saved scan of this very sensitivity ({} when none yet)."""
    row = db.get(CacheEntry, RESULT_KEY) if level != OFF else None
    data = json.loads(row.value) if row else {}
    return (data, row.computed_at) if data.get("sensitivity") == level else ({}, None)


def items(db: Session, now: Optional[dt.datetime] = None) -> List[Dict[str, Any]]:
    """Inbox provider: the saved result only. On, but no recent scan at this sensitivity = unknown: raise, so the channels do not
    send "Đã hết" and a scan that keeps failing is seen."""
    level = sensitivity(db)
    if level == OFF:
        return []
    data, at = _result(db, level)
    if at is None or (now or dt.datetime.utcnow()) - at > STALE:
        raise RuntimeError("no anomaly scan at this sensitivity in the last 6 hours")
    return data["items"]


# ------------------------------------------------------------------ settings page
def preview(db: Session, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """What the last REPLAY_DAYS finished days would have raised at each sensitivity (one per object and day)."""
    now = now or dt.datetime.utcnow()
    row = db.get(CacheEntry, PREVIEW_KEY)
    if row and now - row.computed_at < STALE:
        return json.loads(row.value)
    days = _days_back(backup_day(now) - DAY, REPLAY_DAYS)
    objs = _volumes(db, REPLAY_DAYS, now) + _backups(db, REPLAY_DAYS, now)
    ready = sum(len(o["nights"]) > NIGHT_MIN[o["kind"]] if "nights" in o else len(o["growth"]) > BASE_MIN for o in objs)
    counts, examples = {}, []
    for level, s in SENSITIVITY.items():
        hits = [(o, h) for o in objs for h in _hits(o, days, s)]
        counts[level] = {"total": len(hits), "bad": sum(h["level"] == "bad" for _o, h in hits)}
        if level == "medium":
            hits.sort(key=lambda x: (x[1]["day"], x[1]["gb"]), reverse=True)
            kinds = {"datastore": "Datastore", "array": "Mảng", "FULL": "Backup Full", "REST": "Backup Incremental"}
            examples = [{"kind": kinds[o["kind"]], "name": o["name"], "day": night_label(h["day"].isoformat()), "level": h["level"],
                         "gb": round(h["gb"], 1), "usualGb": round(h["usual"], 1)} for o, h in hits[:10]]
    out = {"days": REPLAY_DAYS, "objects": len(objs), "ready": ready, "counts": counts, "examples": examples, "at": to_iso_utc(now)}
    try:
        _put(db, PREVIEW_KEY, out, now)
        db.commit()
    except IntegrityError:          # two admins opened the page at once: the other one saved it
        db.rollback()
    return out


def report(db: Session, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    level = sensitivity(db)
    data, at = _result(db, level)
    return {"sensitivity": level, "options": [{"key": OFF, "label": "Tắt"}] + [{"key": k, "label": s["label"], "floorGb": s["floor_gb"], "floorPct": s["floor_pct"], "ratio": s["ratio"]} for k, s in SENSITIVITY.items()],
            "scannedAt": to_iso_utc(at), "active": data.get("total", 0), "preview": preview(db, now)}
