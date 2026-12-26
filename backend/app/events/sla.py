"""Cửa sổ bảo trì + SLA theo hệ thống.

Downtime of a system = union of the intervals of its VƯỢT NGƯỠNG incidents (G5, on the system's VMs or on the hosts /
servers / datastores under them, owners/profile.related_cis), minus the maintenance windows that cover it, clipped to the
period. Availability = 1 − downtime / period. Target by criticality (TARGETS). Pure interval maths in `availability`.
"""
import datetime as dt
import json
import uuid
from collections import defaultdict
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..timeutil import VN_TZ, add_months, to_iso_utc, to_vn_date
from .models import MaintWindow, OpsEvent, OpsIncident

TARGETS = {1: 99.9, 2: 99.5, 3: 99.0, 4: 98.0}        # % per month by system criticality
Interval = Tuple[dt.datetime, dt.datetime]
SERIES_MAX = 60                                       # occurrences of one repeated window
SERIES_DAYS = 364                                     # how far ahead the last one may start


# ---------------------------------------------------------------- interval maths (pure)
def merge(intervals: Iterable[Interval]) -> List[Interval]:
    out: List[Interval] = []
    for a, b in sorted(i for i in intervals if i[1] > i[0]):
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def subtract(intervals: List[Interval], holes: List[Interval]) -> List[Interval]:
    out = []
    for a, b in merge(intervals):
        cur = a
        for h0, h1 in merge(holes):
            if h1 <= cur or h0 >= b:
                continue
            if h0 > cur:
                out.append((cur, h0))
            cur = max(cur, h1)
        if cur < b:
            out.append((cur, b))
    return out


def availability(down: List[Interval], maint: List[Interval], start: dt.datetime, end: dt.datetime) -> Tuple[float, float]:
    """(availability %, downtime minutes) over [start, end): downtime clipped to the period, maintenance not counted."""
    clipped = [(max(a, start), min(b, end)) for a, b in down]
    real = subtract(clipped, [(max(a, start), min(b, end)) for a, b in maint])
    minutes = sum((b - a).total_seconds() for a, b in real) / 60
    total = (end - start).total_seconds() / 60
    return (round(100 * (1 - minutes / total), 3) if total > 0 else 100.0), round(minutes, 1)


def month_range(month: Optional[str], today: Optional[dt.date] = None) -> Tuple[str, dt.datetime, dt.datetime]:
    """'YYYY-MM' (Vietnam calendar) → (label, UTC start, UTC end); default = current month, which ends now."""
    from ..monthly import service as monthly
    m = month or f"{today or to_vn_date(dt.datetime.utcnow()):%Y-%m}"
    try:
        start, end = monthly.window(m)
    except ValueError:
        raise HTTPException(422, "Tháng dạng YYYY-MM.")
    end = min(end, dt.datetime.utcnow())
    if end <= start:
        raise HTTPException(422, "Tháng chưa bắt đầu.")
    return monthly.label(m), start, end


# ---------------------------------------------------------------- maintenance windows
def windows(db: Session, start: dt.datetime, end: dt.datetime) -> List[MaintWindow]:
    return db.query(MaintWindow).filter(MaintWindow.starts_at < end, MaintWindow.ends_at > start).order_by(MaintWindow.starts_at).all()


def covered_cis(db: Session, wins: List[MaintWindow]) -> Tuple[bool, Set[int]]:
    """(an "all" window is among them, CI ids covered by the others): system → its related CIs; ci → that CI and what
    `ci_cover` puts under it."""
    from ..owners.profile import related_cis
    if any(w.scope == "all" for w in wins):
        return True, set()
    ids: Set[int] = set()
    sys_ids = [w.scope_id for w in wins if w.scope == "system" and w.scope_id]
    for s in related_cis(db, sys_ids).values() if sys_ids else ():
        ids |= s
    for cover in ci_cover(db, {w.scope_id for w in wins if w.scope == "ci" and w.scope_id}).values():
        ids |= cover
    return False, ids


def ci_cover(db: Session, ci_ids: Set[int], storage: bool = True) -> Dict[int, Set[int]]:
    """CI → itself + what runs on it / is stored on it (cluster / server → hosts → their VMs; datastore → the VMs whose main datastore
    it is). Two queries for all. A window on a cluster covers its hosts and their VMs (member_of: from host to cluster); one on an
    array / volume covers the volumes and datastores below, not the VMs: their backup and CPU items must keep alerting.
    storage=False leaves that last part out: the SLA drops all downtime of a system any CI of which is covered."""
    from ..cmdb.models import CiLink, primary_links
    if not ci_ids:
        return {}
    rels = ("hosted_on", "runs_on", "member_of", "stored_on") + (("backed_by", "on") if storage else ())
    below: Dict[int, Set[int]] = defaultdict(set)
    for f, t in db.query(CiLink.from_ci, CiLink.to_ci).filter(CiLink.to_ci.in_(ci_ids), CiLink.relation.in_(rels),
                                                              (CiLink.relation != "stored_on") | primary_links()):
        below[t].add(f)
    hop = {f for s in below.values() for f in s}
    second: Dict[int, Set[int]] = defaultdict(set)
    for f, t in db.query(CiLink.from_ci, CiLink.to_ci).filter(CiLink.to_ci.in_(hop or {-1}), CiLink.relation.in_(("hosted_on", "backed_by"))):
        second[t].add(f)
    return {c: {c} | below[c] | {v for h in below[c] for v in second[h]} for c in ci_ids}


def muted_alert_keys(db: Session, items: List[Dict[str, Any]], now: Optional[dt.datetime] = None) -> Set[str]:
    """Alert keys of inbox items whose CI is under an active maintenance window: ops_alerts keeps them as they are."""
    now = now or dt.datetime.utcnow()
    active = windows(db, now, now + dt.timedelta(seconds=1))
    if not active:
        return set()
    every, ids = covered_cis(db, active)
    if every:
        return {it.get("alertKey") or it["key"] for it in items}
    from .service import CiResolver
    resolve = CiResolver(db)
    of = {it.get("alertKey") or it["key"]: resolve(it["ci"]) for it in items if it.get("ci")}
    return {k for k, ci in of.items() if ci in ids} | _waiting_for_storage(db, items, of, {w.scope_id for w in active if w.scope == "ci" and w.scope_id})


def _waiting_for_storage(db: Session, items: List[Dict[str, Any]], of: Dict[str, Optional[int]], window_cis: Set[int]) -> Set[str]:
    """Alert keys of the VMs whose only problem is a slow disk, when the volume they wait for, or all of their datastores, are under a window on
    an array or volume. Their other alerts go on."""
    from ..cmdb.models import Ci, CiLink, settled_datastores
    slow = [(it["alertKey"], it.get("volume")) for it in items if it.get("disk") == "only" and of.get(it["alertKey"])]
    storage = {i for (i,) in db.query(Ci.id).filter(Ci.id.in_(window_cis), Ci.type.in_(("storage_array", "storage_volume")))} if slow and window_cis else set()
    if not storage:
        return set()
    under = {c for cover in ci_cover(db, storage).values() for c in cover}
    on: Dict[int, Set[int]] = defaultdict(set)
    for vm, ds in db.query(CiLink.from_ci, CiLink.to_ci).filter(CiLink.relation == "stored_on", settled_datastores(), CiLink.from_ci.in_({of[k] for k, _ in slow})):
        on[vm].add(ds)
    return {k for k, volume in slow if of.get(volume) in under or (on[of[k]] and on[of[k]] <= under)}


def _rollout_windows(db: Session, ids: Iterable[int]) -> Set[int]:
    """Of these window ids, the ones a rollout plan made (they are changed from the plan, not on the maintenance page)."""
    from ..rollout.models import RolloutItem
    return {i for (i,) in db.query(RolloutItem.maint_window_id).filter(RolloutItem.maint_window_id.in_(list(ids) or [-1]))}


def window_out(w: MaintWindow, names: Dict[Tuple[str, int], str], now: dt.datetime, rollout: Set[int] = frozenset()) -> Dict[str, Any]:
    state = "active" if w.starts_at <= now < w.ends_at else "planned" if w.starts_at > now else "done"
    return {"id": w.id, "title": w.title, "scope": w.scope, "scopeId": w.scope_id, "scopeName": names.get((w.scope, w.scope_id or 0)),
            "startsAt": to_iso_utc(w.starts_at), "endsAt": to_iso_utc(w.ends_at), "note": w.note, "createdBy": w.created_by,
            "state": state, "seriesId": w.series_id, "rollout": w.id in rollout}


def list_windows(db: Session, days: int = 60) -> List[Dict[str, Any]]:
    from ..cmdb.models import Ci
    from ..owners.models import System
    now = dt.datetime.utcnow()
    rows = windows(db, now - dt.timedelta(days=days), now + dt.timedelta(days=365))
    names: Dict[Tuple[str, int], str] = {}
    sys_ids = {w.scope_id for w in rows if w.scope == "system"}
    ci_ids = {w.scope_id for w in rows if w.scope == "ci"}
    for i, code, name in db.query(System.id, System.code, System.name).filter(System.id.in_(sys_ids or {-1})):
        names[("system", i)] = f"{code} — {name}"
    for i, typ, name, attrs in db.query(Ci.id, Ci.type, Ci.name, Ci.attrs).filter(Ci.id.in_(ci_ids or {-1})):
        ome = json.loads(attrs or "{}").get("omeName") if typ == "physical_server" else None      # the CI name is the service tag
        names[("ci", i)] = f"{ome} ({name})" if ome else name
    linked = _rollout_windows(db, [w.id for w in rows])
    return [window_out(w, names, now, linked) for w in sorted(rows, key=lambda w: w.starts_at, reverse=True)]


def _fields(db: Session, data: Dict[str, Any]) -> Dict[str, Any]:
    """Validated columns of one window (the first occurrence of a series)."""
    from ..cmdb.models import Ci
    from ..owners.models import System
    title = str(data.get("title") or "").strip()[:255]
    scope = data.get("scope")
    if not title:
        raise HTTPException(422, "Nhập tên cửa sổ bảo trì.")
    if scope not in ("all", "system", "ci"):
        raise HTTPException(422, "Phạm vi: toàn bộ, một hệ thống hoặc một đối tượng.")
    sid = data.get("scopeId")
    if scope == "system" and (not isinstance(sid, int) or db.get(System, sid) is None):
        raise HTTPException(422, "Không có hệ thống này.")
    if scope == "ci" and (not isinstance(sid, int) or db.get(Ci, sid) is None):
        raise HTTPException(422, "Không có đối tượng này trong sổ CI.")
    try:
        start = dt.datetime.fromisoformat(str(data.get("startsAt")).replace("Z", "+00:00"))
        end = dt.datetime.fromisoformat(str(data.get("endsAt")).replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(422, "Thời gian bắt đầu / kết thúc không hợp lệ.")
    start, end = (t.astimezone(dt.timezone.utc).replace(tzinfo=None) if t.tzinfo else t for t in (start, end))
    if end <= start or end - start > dt.timedelta(days=14):
        raise HTTPException(422, "Kết thúc phải sau bắt đầu, tối đa 14 ngày.")
    if end < dt.datetime.utcnow() - dt.timedelta(days=31):
        raise HTTPException(422, "Không khai cửa sổ đã kết thúc quá 31 ngày (SLA tháng đó đã chốt).")
    return {"title": title, "scope": scope, "scope_id": sid if scope != "all" else None, "starts_at": start, "ends_at": end,
            "note": str(data.get("note") or "").strip()[:500] or None}


def save_window(db: Session, user, data: Dict[str, Any]) -> MaintWindow:
    from ..owners.service import audit
    f = _fields(db, data)
    w = MaintWindow(**f, created_by=user.username)
    db.add(w)
    audit(db, user, "maintenance.create", title=w.title, scope=w.scope, scopeId=w.scope_id, startsAt=w.starts_at, endsAt=w.ends_at)
    db.commit()
    return w


def occurrences(start: dt.datetime, end: dt.datetime, repeat: str, until: dt.date, now: dt.datetime) -> List[Interval]:
    """Every occurrence of a repeated window (naive UTC), counted from the first one on the Vietnam calendar so that a
    month-end day does not drift (31/01, 28/02, 31/03). `until` is a Vietnam date, inclusive."""
    offset = VN_TZ.utcoffset(None)
    first, out = start + offset, []
    while True:
        i = len(out)
        day = first.date() + dt.timedelta(weeks=i) if repeat == "weekly" else add_months(first.date(), i)
        if day > until:
            break
        a = dt.datetime.combine(day, first.time()) - offset
        if a > now + dt.timedelta(days=SERIES_DAYS):
            raise HTTPException(422, f"Lần cuối phải trong {SERIES_DAYS} ngày kể từ bây giờ: chọn Đến ngày sớm hơn.")
        if i >= SERIES_MAX:
            raise HTTPException(422, f"Tối đa {SERIES_MAX} lần trong một chuỗi.")
        out.append((a, a + (end - start)))
    if len(out) < 2:
        raise HTTPException(422, "Chuỗi lặp cần ít nhất 2 lần: chọn Đến ngày muộn hơn.")
    return out


def save_series(db: Session, user, data: Dict[str, Any]) -> Dict[str, Any]:
    """Repeated window: one row per occurrence, all checked before any is written. dryRun only returns the list."""
    from ..owners.service import audit
    from ..security import is_admin
    repeat = data.get("repeat")
    if repeat not in ("weekly", "monthly"):
        raise HTTPException(422, "Lặp lại: hàng tuần hoặc hàng tháng.")
    f = _fields(db, data)
    if f["scope"] == "all" and not is_admin(user):
        raise HTTPException(403, "Chỉ quản trị viên được lặp lại cửa sổ cho toàn bộ hạ tầng.")
    try:
        until = dt.date.fromisoformat(str(data.get("until")))
    except ValueError:
        raise HTTPException(422, "Chọn Đến ngày của chuỗi lặp.")
    now = dt.datetime.utcnow()
    if f["ends_at"] - f["starts_at"] > dt.timedelta(hours=24):
        raise HTTPException(422, "Cửa sổ lặp lại dài tối đa 24 giờ mỗi lần.")
    if f["starts_at"] < now:
        raise HTTPException(422, "Lần đầu của chuỗi lặp không được ở quá khứ.")
    occ = occurrences(f["starts_at"], f["ends_at"], repeat, until, now)
    if data.get("dryRun"):
        return {"count": len(occ), "occurrences": [{"startsAt": to_iso_utc(a), "endsAt": to_iso_utc(b)} for a, b in occ]}
    sid = str(uuid.uuid4())
    rows = [MaintWindow(**{**f, "starts_at": a, "ends_at": b}, series_id=sid, created_by=user.username) for a, b in occ]
    db.add_all(rows)
    audit(db, user, "maintenance.create", title=f["title"], scope=f["scope"], scopeId=f["scope_id"], startsAt=occ[0][0],
          endsAt=occ[-1][1], repeat=repeat, seriesId=sid, count=len(occ))
    db.commit()
    return {"id": rows[0].id, "seriesId": sid, "count": len(occ)}


def _window(db: Session, wid: int) -> MaintWindow:
    w = db.get(MaintWindow, wid)
    if w is None:
        raise HTTPException(404, "Không có cửa sổ bảo trì này.")
    return w


def update_window(db: Session, user, wid: int, data: Dict[str, Any]) -> MaintWindow:
    """Change one single window (same checks as creating it). Series and rollout windows are changed elsewhere."""
    from ..owners.service import audit
    w = _window(db, wid)
    if w.series_id:
        raise HTTPException(422, "Cửa sổ thuộc chuỗi lặp không sửa được: xoá các lần sắp tới rồi tạo lại.")
    if _rollout_windows(db, [wid]):
        raise HTTPException(422, "Cửa sổ của kế hoạch nâng cấp: đổi ở trang Kế hoạch nâng cấp.")
    if w.ends_at < dt.datetime.utcnow() - dt.timedelta(days=31):
        raise HTTPException(422, "Không sửa cửa sổ đã kết thúc quá 31 ngày (SLA tháng đó đã chốt).")
    f = _fields(db, data)
    old = {"title": w.title, "scope": w.scope, "scopeId": w.scope_id, "startsAt": w.starts_at, "endsAt": w.ends_at}
    for k, v in f.items():
        setattr(w, k, v)
    audit(db, user, "maintenance.update", id=wid, title=w.title, scope=w.scope, scopeId=w.scope_id, startsAt=w.starts_at,
          endsAt=w.ends_at, old=old)
    db.commit()
    return w


def delete_series(db: Session, user, wid: int) -> int:
    """Every not-yet-started occurrence of the series window `wid` belongs to; returns how many."""
    from ..owners.service import audit
    w = _window(db, wid)
    if not w.series_id:
        raise HTTPException(422, "Cửa sổ này không thuộc chuỗi lặp.")
    n = db.query(MaintWindow).filter(MaintWindow.series_id == w.series_id, MaintWindow.starts_at > dt.datetime.utcnow()) \
        .delete(synchronize_session=False)
    audit(db, user, "maintenance.delete", title=w.title, scope=w.scope, scopeId=w.scope_id, seriesId=w.series_id, count=n)
    db.commit()
    return n


def delete_window(db: Session, user, wid: int) -> None:
    from ..owners.service import audit
    w = _window(db, wid)
    audit(db, user, "maintenance.delete", title=w.title, scope=w.scope, scopeId=w.scope_id)
    db.delete(w)
    db.commit()


# ---------------------------------------------------------------- SLA
def _load(db: Session, start: dt.datetime, end: dt.datetime, system_ids: Optional[List[int]],
          related: Optional[Dict[int, Set[int]]] = None) -> Dict[str, Any]:
    """Everything the SLA of [start, end) needs, read once: systems, their CIs, VƯỢT NGƯỠNG incidents, windows."""
    from ..owners.models import System
    from ..owners.profile import related_cis
    q = db.query(System).filter(System.status == "active")
    if system_ids is not None:
        q = q.filter(System.id.in_(system_ids or [-1]))
    systems = q.order_by(System.criticality, System.code).all()
    rel = related if related is not None else related_cis(db, [s.id for s in systems])
    iq = db.query(OpsIncident.ci_id, OpsIncident.root_ci_id, OpsIncident.opened_at, OpsIncident.resolved_at, OpsIncident.id).filter(
        OpsIncident.peak_level == "crit", OpsIncident.opened_at < end,
        (OpsIncident.resolved_at.is_(None)) | (OpsIncident.resolved_at > start))
    if system_ids is not None:                 # one system's dialog: only the incidents on its CIs
        cis = set().union(*rel.values()) if rel else set()
        iq = iq.filter((OpsIncident.ci_id.in_(cis or {-1})) | (OpsIncident.root_ci_id.in_(cis or {-1})))
    wins = windows(db, start, end)
    return {"systems": systems, "rel": rel, "incidents": iq.all(), "wins": wins,
            "cover": ci_cover(db, {w.scope_id for w in wins if w.scope == "ci" and w.scope_id}, storage=False)}


def _rows(d: Dict[str, Any], start: dt.datetime, end: dt.datetime) -> List[Dict[str, Any]]:
    by_ci: Dict[int, List[Interval]] = defaultdict(list)
    ids: Dict[int, Set[int]] = defaultdict(set)
    for ci, root, a, b, iid in d["incidents"]:
        for c in {ci, root} - {None}:
            by_ci[c].append((a, b or end))
            ids[c].add(iid)
    wins = [w for w in d["wins"] if w.starts_at < end and w.ends_at > start]
    every = [(w.starts_at, w.ends_at) for w in wins if w.scope == "all"]
    by_sys_win = defaultdict(list)
    for w in wins:
        if w.scope == "system":
            by_sys_win[w.scope_id].append((w.starts_at, w.ends_at))
    ci_wins = [w for w in wins if w.scope == "ci"]
    rows = []
    for s in d["systems"]:
        cis = d["rel"].get(s.id, set())
        down = [i for c in cis for i in by_ci.get(c, [])]
        maint = every + by_sys_win.get(s.id, []) + [(w.starts_at, w.ends_at) for w in ci_wins if d["cover"].get(w.scope_id, set()) & cis]
        pct, minutes = availability(down, maint, start, end)
        target = TARGETS.get(s.criticality or 3, 99.0)
        level = "ok" if pct >= target else "warn" if pct >= target - 0.5 else "bad" if pct >= target - 2 else "crit"
        inc_ids = sorted(set().union(*(ids.get(c, ()) for c in cis)))
        rows.append({"systemId": s.id, "code": s.code, "name": s.name, "criticality": s.criticality,
                     "availability": pct, "target": target, "downtimeMinutes": minutes, "level": level,
                     "incidents": len(inc_ids), "incidentIds": inc_ids, "maintenanceMinutes": round(sum(
                         (min(b, end) - max(a, start)).total_seconds() for a, b in merge(maint) if b > start and a < end) / 60, 1)})
    rows.sort(key=lambda r: (r["availability"] - r["target"], r["code"]))
    return rows


def recorded_since(db: Session) -> Optional[dt.datetime]:
    """First event / incident ICO ever recorded (None = none yet): before it, "no downtime" is not evidence."""
    firsts = db.query(func.min(OpsEvent.at)).scalar(), db.query(func.min(OpsIncident.opened_at)).scalar()
    return min((x for x in firsts if x), default=None)


def _no_record(since: Optional[dt.datetime], end: dt.datetime) -> bool:
    """[.., end) is wholly before the first record; the running month always counts."""
    return end <= min(since or dt.datetime.max, month_range(None)[1])


def data_days(since: Optional[dt.datetime], start: dt.datetime, end: dt.datetime) -> Tuple[int, int]:
    """(Vietnam days of [start, end) on which ICO was already recording, days of the period): how much of the figure is evidence."""
    first, last = to_vn_date(start), to_vn_date(end - dt.timedelta(seconds=1))
    have = (last - max(first, to_vn_date(since))).days + 1 if since and since < end else 0
    return have, (last - first).days + 1


def report(db: Session, month: Optional[str] = None, system_ids: Optional[List[int]] = None,
           related: Optional[Dict[int, Set[int]]] = None) -> Dict[str, Any]:
    """Availability of every active system (or `system_ids`) over a month. related: owners/profile.related_cis already read."""
    label, start, end = month_range(month)
    since = recorded_since(db)
    no_data = _no_record(since, end)
    d = _load(db, start, end, system_ids, related)
    rows = [] if no_data else _rows(d, start, end)
    breach = [r for r in rows if r["availability"] < r["target"]]
    have, days = data_days(since, start, end)
    return {"dataDays": have, "periodDays": days, "month": label, "start": to_iso_utc(start), "end": to_iso_utc(end), "targets": TARGETS, "items": rows,
            "noData": no_data, "recordedFrom": to_iso_utc(since) if since and start < since < end else None, "noRecord": since is None,
            "summary": {"systems": len(rows), "breach": len(breach), "worst": rows[0] if rows else None,
                        "outside": _open_outside(db, d["rel"]) if system_ids is None else None}}


def _open_outside(db: Session, rel: Dict[int, Set[int]]) -> int:
    """VƯỢT NGƯỠNG incidents open now on no system: they lower nobody's SLA, so the page says how many there are."""
    from .service import _hidden_sources
    known = set().union(*rel.values())
    q = db.query(OpsIncident.ci_id, OpsIncident.root_ci_id).filter(OpsIncident.peak_level == "crit", OpsIncident.status != "resolved",
                                                                   OpsIncident.source.notin_(_hidden_sources(db)))
    return sum(1 for ci, root in q if not {ci, root} & known)


def scope_system_ids(db: Session, osc) -> Optional[List[int]]:
    """Systems of the owner filter (None = all) — what report(system_ids=) takes."""
    if osc is None or not osc.active:
        return None
    from ..owners.models import System
    from ..owners.service import scope_systems
    return [i for (i,) in scope_systems(db, osc, System.id)]


def on_target_by_month(db: Session, months: List[str]) -> List[Optional[float]]:
    """% of systems meeting their target, per month (KPI 12 tháng): the data is read once for the whole span."""
    ranges = [month_range(m) for m in months]
    d = _load(db, ranges[0][1], ranges[-1][2], None)
    since, out = recorded_since(db), []
    for _label, start, end in ranges:
        rows = [] if _no_record(since, end) else _rows(d, start, end)
        out.append(round(sum(1 for r in rows if r["availability"] >= r["target"]) * 100 / len(rows), 1) if rows else None)
    return out
