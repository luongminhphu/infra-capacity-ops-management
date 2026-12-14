"""Change log (ICO v2 G6): vCenter events stored per vCenter with a read cursor, the CI they are about, and the reads of
the "Nhật ký thay đổi" page, the entity card and the incident page ("thay đổi trong 24 giờ trước sự cố").

Events carry the person who did it; the snapshot comparison (history.get_vm_changes) only sees the result. The page shows
the events, then the snapshot changes no event explains (added / removed / resized VMs without a matching event)."""
import bisect
import datetime as dt
import json
import logging
from typing import Any, Dict, Iterable, List, Optional, Set

from sqlalchemy.orm import Session

from ..cmdb.models import vc_key
from ..shared.text import like_pattern
from ..timeutil import to_iso_utc as _iso
from .models import CHANGE_KINDS, ChangeCursor, ChangeLog

logger = logging.getLogger(__name__)

KIND_LABELS = {"vm_created": "Tạo VM", "vm_removed": "Xoá VM", "vm_reconfigured": "Đổi cấu hình VM", "vm_migrated": "Di chuyển VM",
               "vm_powered_on": "Bật VM", "vm_powered_off": "Tắt VM", "host_connection_lost": "Host mất kết nối",
               "host_maintenance_enter": "Host vào bảo trì", "host_maintenance_exit": "Host ra khỏi bảo trì",
               "ha_vm_restarted": "HA khởi động lại VM", "ha_host_failed": "HA: host lỗi", "alarm_status": "Alarm đổi trạng thái"}
# Timeline lanes (fixed order): kind -> lane label.
KIND_GROUP = {"vm_created": "Tạo / xoá VM", "vm_removed": "Tạo / xoá VM", "vm_reconfigured": "Cấu hình / nguồn VM",
              "vm_powered_on": "Cấu hình / nguồn VM", "vm_powered_off": "Cấu hình / nguồn VM", "vm_migrated": "Di chuyển VM",
              "host_connection_lost": "Host", "host_maintenance_enter": "Host", "host_maintenance_exit": "Host",
              "ha_vm_restarted": "HA / alarm", "ha_host_failed": "HA / alarm", "alarm_status": "HA / alarm"}
LANES = list(dict.fromkeys(KIND_GROUP.values()))
LANE_OF = {k: LANES.index(v) for k, v in KIND_GROUP.items()}
_UNSET = object()      # "scope ids not computed yet" (None means unrestricted)
# Changes that are incidents by themselves (no "cleared" state): turned into ops_event rows by events.service.run.
POINT_LEVEL = {"ha_host_failed": "crit", "host_connection_lost": "crit", "ha_vm_restarted": "bad"}
BEFORE_INCIDENT = dt.timedelta(hours=24)
FAIL_WINDOW = BEFORE_INCIDENT
# Operator actions (what a change-failure rate is about): not the point-in-time incidents and not alarm noise.
CHANGE_ACTIONS = tuple(k for k in CHANGE_KINDS if k not in POINT_LEVEL and k != "alarm_status")
MAX_LIST = 1000


def cursor(db: Session, vcenter: str) -> Optional[dt.datetime]:
    row = db.get(ChangeCursor, vcenter)
    return row.until if row else None


def store(db: Session, vcenter: str, events: Optional[List[Dict[str, Any]]], until: Optional[dt.datetime]) -> int:
    """Insert the events not stored yet (UNIQUE vCenter + event id) with their CI, move the cursor to `until`.
    events None = the read failed: nothing changes, the next round reads the same window. No commit (the sync commits)."""
    if events is None or until is None:
        return 0
    have = set()
    ids = [e["id"] for e in events]
    for i in range(0, len(ids), 500):
        have |= {x for (x,) in db.query(ChangeLog.vc_event_id).filter(ChangeLog.vcenter_key == vcenter,
                                                                      ChangeLog.vc_event_id.in_(ids[i:i + 500]))}
    new = [e for e in events if e["id"] not in have and e["kind"] in CHANGE_KINDS]
    if new:
        from .service import CiResolver
        resolve = CiResolver(db)
        hint = {"vm": lambda n: {"type": "vm", "name": n, "vc": vcenter},
                "host": lambda n: {"type": "hypervisor_host", "key": vc_key(vcenter, n)}}
        db.bulk_insert_mappings(ChangeLog, [{
            "at": e["at"], "vcenter_key": vcenter, "vc_event_id": e["id"], "kind": e["kind"], "user_name": (e.get("userName") or None),
            "object_type": e.get("objectType"), "object_name": (e.get("objectName") or "")[:255] or None,
            "message": (e.get("message") or "")[:1000] or None, "detail": json.dumps(e.get("detail") or {}, ensure_ascii=False),
            "ci_id": resolve(hint[e["objectType"]](e["objectName"])) if e.get("objectType") in hint and e.get("objectName") else None,
            "handled": e["kind"] not in POINT_LEVEL} for e in new])
    row = db.get(ChangeCursor, vcenter)
    if row is None:
        db.add(ChangeCursor(vcenter_key=vcenter, until=until))
        db.flush()                                    # autoflush is off: a second store before commit must see it
    elif until > row.until:
        row.until = until
    return len(new)


def out(r: ChangeLog, cis: Dict[int, Dict[str, Any]]) -> Dict[str, Any]:
    return {"id": r.id, "at": _iso(r.at), "vcenterKey": r.vcenter_key, "kind": r.kind, "kindLabel": KIND_LABELS.get(r.kind, r.kind),
            "user": r.user_name, "objectType": r.object_type, "object": r.object_name, "message": r.message,
            "detail": json.loads(r.detail or "{}"), "ci": cis.get(r.ci_id), "source": "event"}


def _rows(db: Session, rows: List[ChangeLog]) -> List[Dict[str, Any]]:
    """Output rows with their CI and, for VMs, the IP next to the name (rule 9)."""
    from .. import vm_ip
    from .service import _ci_names
    cis = _ci_names(db, (r.ci_id for r in rows))
    items = [out(r, cis) for r in rows]
    vm_ip.attach(db, items, vm_key="object", only=lambda i: i["objectType"] == "vm")
    return items


def listing(db: Session, kind: Optional[str] = None, user: Optional[str] = None, days: int = 7, q: Optional[str] = None,
            osc=None, now: Optional[dt.datetime] = None, ci: Optional[int] = None) -> Dict[str, Any]:
    """Nhật ký thay đổi: events (newest first) + snapshot changes no event explains."""
    from .service import scope_ci_ids
    now = now or dt.datetime.utcnow()
    since = now - dt.timedelta(days=days)
    qry = db.query(ChangeLog).filter(ChangeLog.at >= since)
    if kind:
        qry = qry.filter(ChangeLog.kind == kind)
    if user:
        qry = qry.filter(ChangeLog.user_name.ilike(like_pattern(user.strip()[:80]), escape="\\"))
    if q:
        qry = qry.filter(ChangeLog.object_name.ilike(like_pattern(q.strip()[:80]), escape="\\"))
    if ci:
        qry = qry.filter(ChangeLog.ci_id == ci)
    ids = scope_ci_ids(db, osc)
    if ids is not None:
        qry = qry.filter(ChangeLog.ci_id.in_(list(ids) or [-1]))
    rows = qry.order_by(ChangeLog.at.desc(), ChangeLog.id.desc()).limit(MAX_LIST + 1).all()
    users = sorted({u for (u,) in db.query(ChangeLog.user_name).filter(ChangeLog.at >= since, ChangeLog.user_name.isnot(None)).distinct()})
    snapshot = _unexplained(db, days, rows) if not (kind or user or ci or ids is not None) else []
    # The reference set ignores the kind / user / q / ci filters: an incident credits the LAST change on its CI, filtered or not.
    flags = {i: bad for i, _, _, _, bad in _marked(db, since, now - FAIL_WINDOW, osc, ids)}
    truncated = len(rows) > MAX_LIST
    items = _rows(db, rows[:MAX_LIST])
    for it in items:
        it["followedByIncident"] = flags.get(it["id"])
    n_followed = sum(flags.values())
    return {"items": items, "truncated": truncated, "users": users,
            "kinds": [{"key": k, "label": KIND_LABELS[k]} for k in CHANGE_KINDS], "snapshot": snapshot, "days": days,
            "followed": {"actions": len(flags), "followed": n_followed, "windowHours": int(FAIL_WINDOW.total_seconds() // 3600),
                         "pct": _pct(n_followed, len(flags))},
            "timeline": _timeline([(r.at, r.kind, r.id) for r in rows] if not truncated else
                                  qry.with_entities(ChangeLog.at, ChangeLog.kind, ChangeLog.id).all(), flags, since, now, days)}


def _timeline(rows: List[Any], flags: Dict[int, bool], since: dt.datetime, now: dt.datetime, days: int) -> Dict[str, Any]:
    """Counts per lane x bucket over ALL matching rows (not cut at MAX_LIST). Lane = KIND_GROUP, bucket = hour (<= 7 days) or Vietnam day."""
    from ..timeutil import vn_day_start
    step = 60 if days <= 7 else 1440
    # shortcut: bucketed in Python after fetching three columns (no SQL bucket function shared by SQLite / PostgreSQL); move to SQL if rows reach millions.
    acc: Dict[Any, List[int]] = {}
    for at, k, i in rows:
        lane = LANE_OF[k]                              # kinds are limited to CHANGE_KINDS at store()
        t = at.replace(minute=0, second=0, microsecond=0) if step == 60 else vn_day_start(at)
        b = acc.setdefault((t, lane), [0, 0])
        b[0] += 1
        b[1] += bool(flags.get(i))
    used = sorted({lane for _, lane in acc})
    pos = {lane: j for j, lane in enumerate(used)}
    return {"bucketMinutes": step, "lanes": [LANES[x] for x in used], "since": _iso(since), "until": _iso(now),
            "points": [{"t": _iso(t), "lane": pos[lane], "n": b[0], "followed": b[1]} for (t, lane), b in sorted(acc.items())]}


def _unexplained(db: Session, days: int, events: List[ChangeLog]) -> List[Dict[str, Any]]:
    """VMs added / removed / resized between snapshots in the window that no create / remove / reconfigure event covers
    (changes made while the event read was off, or older than the first event window)."""
    from .. import history
    sp = db.begin_nested()  # a failed statement must not abort the request's transaction on PostgreSQL
    try:
        diff = history.get_vm_changes(db, None, max(1, round(days / 30)) if days >= 30 else 1)
        sp.commit()
    except Exception:  # noqa: BLE001 — the comparison is a complement; the events still show
        sp.rollback()
        logger.warning("Snapshot comparison failed", exc_info=True)
        return []
    seen = {(r.kind, (r.object_name or "").lower()) for r in events}
    want = (("added", "vm_created", "Thêm VM (so sánh snapshot)"), ("removed", "vm_removed", "Bớt VM (so sánh snapshot)"),
            ("resized", "vm_reconfigured", "Đổi cấu hình (so sánh snapshot)"))
    out_rows = []
    for key, kind, label in want:
        for v in diff.get(key) or []:
            name = v.get("vm") or v.get("name")
            if name and (kind, name.lower()) not in seen:
                out_rows.append({"kind": kind, "kindLabel": label, "object": name, "objectType": "vm",
                                 "vcenterKey": v.get("vcenterKey"), "ip": v.get("ipAddress") or v.get("ip"), "source": "snapshot"})
    return out_rows[:MAX_LIST]


def _period(db: Session, lo: dt.datetime, hi: dt.datetime, osc=None, ids: Any = _UNSET):
    from .service import scope_ci_ids
    q = db.query(ChangeLog).filter(ChangeLog.at >= lo, ChangeLog.at < hi)
    if ids is _UNSET:
        ids = scope_ci_ids(db, osc)
    return q if ids is None else q.filter(ChangeLog.ci_id.in_(list(ids) or [-1]))


def between(db: Session, lo: dt.datetime, hi: dt.datetime, osc=None, limit: Optional[int] = None) -> List[Dict[str, Any]]:
    """Changes in [lo, hi), newest first, with the IP next to a VM (period reports, ISO A.8.32)."""
    q = _period(db, lo, hi, osc).order_by(ChangeLog.at.desc(), ChangeLog.id.desc())
    return _rows(db, (q.limit(limit) if limit else q).all())


def count_by_kind(db: Session, lo: dt.datetime, hi: dt.datetime, osc=None) -> List[Dict[str, Any]]:
    from sqlalchemy import func
    rows = _period(db, lo, hi, osc).with_entities(ChangeLog.kind, func.count(ChangeLog.id)).group_by(ChangeLog.kind).all()
    return sorted(({"kind": k, "label": KIND_LABELS.get(k, k), "count": n} for k, n in rows), key=lambda r: -r["count"])


def for_ci(db: Session, ci_id: int, limit: int = 200) -> List[Dict[str, Any]]:
    rows = db.query(ChangeLog).filter(ChangeLog.ci_id == ci_id).order_by(ChangeLog.at.desc(), ChangeLog.id.desc()).limit(limit).all()
    return _rows(db, rows)


def before(db: Session, ci_ids: Iterable[int], at: dt.datetime, limit: int = 100) -> List[Dict[str, Any]]:
    """Changes on these CIs in the 24 hours before `at` (the incident page)."""
    ids: Set[int] = {i for i in ci_ids if i}
    if not ids:
        return []
    rows = (db.query(ChangeLog).filter(ChangeLog.ci_id.in_(list(ids)), ChangeLog.at >= at - BEFORE_INCIDENT, ChangeLog.at <= at)
            .order_by(ChangeLog.at.desc()).limit(limit).all())
    return _rows(db, rows)


def _credit(changes: List[Any], incidents: Dict[int, List[Any]], window: dt.timedelta = FAIL_WINDOW) -> List[Any]:
    """The one rule: each incident credits only the LAST change on its CI before it, when that change is at most `window` earlier.
    changes = [(at, ci_id)], incidents = ci_id → [(opened_at, key)] → [(change index, key, ci_id)]."""
    by: Dict[int, List[Any]] = {}
    for i, (at, ci) in enumerate(changes):
        if ci:
            by.setdefault(ci, []).append((at, i))
    out = []
    for ci, opened in incidents.items():
        xs = sorted(by.get(ci, []))
        ats = [a for a, _ in xs]
        for t, key in opened:
            j = bisect.bisect_left(ats, t) - 1
            if j >= 0 and t - ats[j] <= window:
                out.append((xs[j][1], key, ci))
    return out


def failure_marks(changes: List[Any], incidents: Dict[int, List[dt.datetime]], window: dt.timedelta = FAIL_WINDOW) -> List[bool]:
    """changes = [(at, ci_id)], incidents = ci_id → opened_at. Each incident marks only the LAST change on its CI before it,
    when that change is at most `window` earlier — one incident is one failed change, not every edit of the day."""
    out = [False] * len(changes)
    for i, _, _ in _credit(changes, {ci: [(t, None) for t in ts] for ci, ts in incidents.items()}, window):
        out[i] = True
    return out


def _pct(failed: int, n: int) -> Optional[float]:
    return round(failed * 100 / n, 1) if n else None


def _cluster_of(db: Session) -> Dict[int, Any]:
    """CI id (vm / host / cluster) → cluster CI id, from two relations (hosted_on, member_of) — two queries, no per-CI lookup.
    Current placement: a removed VM has no host link any more and falls out of the cluster table."""
    from ..cmdb.models import Ci, CiLink
    hosted, member = {}, {}
    for f, t, rel in db.query(CiLink.from_ci, CiLink.to_ci, CiLink.relation).filter(CiLink.relation.in_(("hosted_on", "member_of"))):
        (hosted if rel == "hosted_on" else member)[f] = t
    clusters = {c for (c,) in db.query(Ci.id).filter(Ci.type == "cluster")}
    out = {h: c for h, c in member.items() if c in clusters}
    out.update({v: out[h] for v, h in hosted.items() if h in out})
    out.update({c: c for c in clusters})
    return out


def _cluster_labels(db: Session, ids: List[int]) -> Dict[int, str]:
    """Cluster name, with its vCenter when two clusters of the list share a name."""
    from ..cmdb.models import Ci
    from ..cmdb.query import parse_attrs
    rows = {i: (n, parse_attrs(a).get("vcenterKey") or "") for i, n, a in db.query(Ci.id, Ci.name, Ci.attrs).filter(Ci.id.in_(ids or [-1]))}
    dup = {n for n, _ in rows.values() if sum(1 for m, _ in rows.values() if m == n) > 1}
    return {i: f"{n} ({vc})" if n in dup and vc else n for i, (n, vc) in rows.items()}


def _marked_core(db: Session, since: dt.datetime, until: dt.datetime, osc=None, ids: Any = _UNSET, hidden=None):
    """→ (rows [(id, at, kind, ci_id)], incidents {id: (opened_at, title, level, status, cis)}, credits {(incident id, ci id): change id}).
    ids = only these CIs (credit is decided per CI, so the result for them is the same as for the whole estate)."""
    from sqlalchemy import or_
    from .models import OpsEvent, OpsIncident
    from .service import _hidden_sources
    # Changes up to until + FAIL_WINDOW credit incidents too (a later change on the CI takes the incident), then only [since, until) is kept.
    rows = _period(db, since, until + FAIL_WINDOW, osc, ids).filter(ChangeLog.kind.in_(CHANGE_ACTIONS), ChangeLog.user_name.isnot(None)) \
        .order_by(ChangeLog.at, ChangeLog.id).with_entities(ChangeLog.id, ChangeLog.at, ChangeLog.kind, ChangeLog.ci_id).all()
    iq = db.query(OpsIncident.id, OpsIncident.opened_at, OpsIncident.ci_id, OpsIncident.root_ci_id, OpsIncident.title,
                  OpsIncident.peak_level, OpsIncident.status) \
        .filter(OpsIncident.opened_at > since, OpsIncident.opened_at <= until + FAIL_WINDOW)
    hidden = _hidden_sources(db) if hidden is None else hidden
    if hidden:
        iq = iq.filter(OpsIncident.source.notin_(hidden))
    if ids is not _UNSET and ids is not None:
        ids = list(ids) or [-1]
        iq = iq.filter(or_(OpsIncident.ci_id.in_(ids), OpsIncident.root_ci_id.in_(ids),
                           OpsIncident.id.in_(db.query(OpsEvent.incident_id).filter(OpsEvent.ci_id.in_(ids)))))
    incs = iq.all()
    cis: Dict[int, set] = {r[0]: {c for c in (r[2], r[3]) if c} for r in incs}
    iids = list(cis)
    for k in range(0, len(iids), 500):
        for iid, ci in db.query(OpsEvent.incident_id, OpsEvent.ci_id).filter(OpsEvent.incident_id.in_(iids[k:k + 500]), OpsEvent.ci_id.isnot(None)).distinct():
            cis[iid].add(ci)
    by_ci: Dict[int, List[Any]] = {}
    for r in incs:
        for c in cis[r[0]]:
            by_ci.setdefault(c, []).append((r[1], r[0]))
    credit = _credit([(r[1], r[3]) for r in rows], by_ci)
    return rows, {r[0]: (r[1], r[4], r[5], r[6], cis[r[0]]) for r in incs}, {(iid, ci): rows[i][0] for i, iid, ci in credit}


def _marked(db: Session, since: dt.datetime, until: dt.datetime, osc=None, ids: Any = _UNSET) -> List[Any]:
    """Reference set of change actions done by a person in [since, until) → [(id, at, kind, ci_id, followed)], where followed =
    an incident (visible sources only) opened on the same CI within FAIL_WINDOW after it (see failure_marks)."""
    rows, _, credit = _marked_core(db, since, until, osc, ids)
    done = set(credit.values())
    return [(*r, r[0] in done) for r in rows if r[1] < until]


def _inc_out(iid: int, title: str, level: str, status: str, opened: dt.datetime) -> Dict[str, Any]:
    return {"id": iid, "title": title, "level": level, "status": status, "openedAt": _iso(opened)}


def detail(db: Session, change_id: int, now: Optional[dt.datetime] = None) -> Optional[Dict[str, Any]]:
    """One change for the detail pane: the row, the incidents that followed it (and which change each one is credited to),
    the incident it is by itself (point events) and the other changes on the same CI within a day."""
    from .models import OpsEvent, OpsIncident
    from .service import _hidden_sources, vce_event_key
    r = db.get(ChangeLog, change_id)
    if r is None:
        return None
    now = now or dt.datetime.utcnow()
    hidden = _hidden_sources(db)
    reason = "no_user" if r.user_name is None else "not_action" if r.kind not in CHANGE_ACTIONS else "recent" if r.at >= now - FAIL_WINDOW else None
    incidents: List[Dict[str, Any]] = []
    flag = False if reason is None else None      # no CI: a person's old action is in the reference set, never followed
    if r.ci_id:
        # Same call as listing, window moved to this change: incidents in (at, at + FAIL_WINDOW], changes from at - FAIL_WINDOW.
        # Credit is decided per CI, so only this CI's actions are loaded (same result as the whole estate).
        _, incs, credit = _marked_core(db, r.at - FAIL_WINDOW, r.at + dt.timedelta(microseconds=1), ids=[r.ci_id], hidden=hidden)
        if reason is None:
            flag = r.id in credit.values()
        for iid, (opened, title, level, status, cis) in sorted(incs.items(), key=lambda kv: (kv[1][0], kv[0])):
            if r.ci_id in cis and r.at < opened <= r.at + FAIL_WINDOW:
                incidents.append({**_inc_out(iid, title, level, status, opened), "creditedChangeId": credit.get((iid, r.ci_id))})
        near = (db.query(ChangeLog).filter(ChangeLog.ci_id == r.ci_id, ChangeLog.id != r.id, ChangeLog.at >= r.at - FAIL_WINDOW,
                                           ChangeLog.at <= r.at + FAIL_WINDOW)
                .order_by(ChangeLog.at.desc(), ChangeLog.id.desc()).limit(20).all())
    else:
        near = []
    item, *nearby = _rows(db, [r, *near])
    own = None
    if r.kind in POINT_LEVEL and "vcenter" not in hidden:
        i = (db.query(OpsIncident).join(OpsEvent, OpsEvent.incident_id == OpsIncident.id)
             .filter(OpsEvent.source == "vcenter", OpsEvent.event_key == vce_event_key(r), OpsEvent.transition == "open")
             .order_by(OpsEvent.id).first())
        if i:
            own = _inc_out(i.id, i.title, i.peak_level, i.status, i.opened_at)
    item["followedByIncident"] = flag
    item["followedReason"] = reason
    return {"item": item, "incidents": incidents[:20], "ownIncident": own, "nearby": nearby}


def failure_stats(db: Session, months: int = 12, osc=None, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """Share of change actions done by a person (DRS / HA moves have no user) followed by an incident on the same CI within
    FAIL_WINDOW — by month, kind, cluster and Vietnam hour. Direct CI match only; no spread to host / cluster. Changes of the
    last FAIL_WINDOW are left out (their window is still open)."""
    from ..kpi import _months
    from ..timeutil import to_vn_date, vn_to_utc
    now = now or dt.datetime.utcnow()
    ms = _months(now, months)
    since = vn_to_utc(dt.date.fromisoformat(ms[0] + "-01"))
    rows = _marked(db, since, now - FAIL_WINDOW, osc)
    cluster = _cluster_of(db) if rows else {}
    mon, kind, clu = {m: [0, 0] for m in ms}, {}, {}
    hour = [[0, 0] for _ in range(24)]
    for _, at, k, ci, bad in rows:
        buckets = [mon.setdefault(f"{to_vn_date(at):%Y-%m}", [0, 0]), kind.setdefault(k, [0, 0]), hour[(at + dt.timedelta(hours=7)).hour]]
        if ci in cluster:
            buckets.append(clu.setdefault(cluster[ci], [0, 0]))
        for b in buckets:
            b[0] += 1
            b[1] += bad
    row = lambda b: {"changes": b[0], "failed": b[1], "pct": _pct(b[1], b[0])}      # noqa: E731
    top = sorted(clu.items(), key=lambda kv: (-kv[1][1], -kv[1][0], kv[0]))[:10]
    names = _cluster_labels(db, [c for c, _ in top])
    n, f = sum(b[0] for b in kind.values()), sum(b[1] for b in kind.values())
    return {"months": ms, "windowHours": int(FAIL_WINDOW.total_seconds() // 3600),
            "byMonth": [{"month": m, **row(mon[m])} for m in ms],
            "byKind": [{"kind": k, "label": KIND_LABELS.get(k, k), **row(b)} for k, b in sorted(kind.items(), key=lambda kv: (-kv[1][1], -kv[1][0]))],
            "byCluster": [{"clusterId": c, "cluster": names.get(c, str(c)), **row(b)} for c, b in top],
            "byHour": [{"hour": h, "changes": b[0], "failed": b[1]} for h, b in enumerate(hour)],
            "total": {"changes": n, "failed": f, "pct": _pct(f, n)}}
