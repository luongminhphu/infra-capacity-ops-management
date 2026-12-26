"""Event store + incident lifecycle (ICO v2 G5).

record_transitions() compares what is wrong now with ops_event_open and appends open / worse / better / clear rows to ops_event.
The watched items are the inbox items of the infrastructure sources (inbox.PROVIDERS, computed once per leader round and shared with
the Discord alerts), keyed by their alertKey — so the Inbox, the Discord alerts and the event store see the same objects.
A source that failed this round is "unknown": its open events stay open (no false clear).

Incidents: an event that opens on a CI without an unresolved incident opens one; other events of the same CI join it; when every
event of the incident has cleared it is resolved by "system". Flapping: ≥ FLAP_OPENS opens of one event within FLAP_HOURS → flapping,
announced once on every operations channel."""
import datetime as dt
import json
import logging
import re
from collections import Counter, defaultdict
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from fastapi import HTTPException
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session

from .. import vm_ip
from ..inbox import SOURCE_LABELS
from ..itsm.link import sdp_base, sdp_url
from ..shared.levels import LEVEL_RANK, worst
from ..timeutil import to_iso_utc as _iso, to_vn_str
from .models import LEVELS, OpsEvent, OpsEventOpen, OpsIncident

logger = logging.getLogger(__name__)

SOURCES = ("capacity", "backup", "datastore", "guestdisk", "snapshot", "alarm", "health", "storage", "hardware", "flex", "config", "lifecycle", "contention", "dr",
           "xcheck", "endpoint")
SOURCE_FEATURE = {"backup": "backup", "flex": "backup"}
# family in source_status.FAMILIES whose sync reads the source: tells when the problem was last not there (assist._lag)
SYNC_FAMILY = {**dict.fromkeys(("capacity", "contention", "datastore", "snapshot", "alarm", "health"), "virtualization"), "backup": "backup",
               "storage": "storage", "hardware": "hardware", "flex": "flex", "guestdisk": "monitoring"}
# "vcenter" = one-off vCenter events from the change log (G6); not an inbox source
SOURCE_NAMES = {**SOURCE_LABELS, "vcenter": "Event vCenter"}
FLAP_OPENS = 4
FLAP_HOURS = 6
REOPEN_DAYS = 7
BULK_MAX = 200
FLAP_PER_MESSAGE = 10                 # 10 × ≤ 190 characters: one Discord message
CI_TYPES = ("vm", "hypervisor_host", "cluster", "datastore", "storage_array", "storage_volume", "physical_server", "backup_client")
STORAGE_TYPES = ("storage_array", "storage_volume", "datastore")
Current = Dict[str, Tuple[str, Optional[int], str, str]]      # event_key → (level, ci_id, title, detail)


# ---------------------------------------------------------------- CI of an inbox item
class CiResolver:
    """Maps an item's `ci` hint to a CI id with one query: {"type", "key"} = exact source_key; {"type", "name", "vc"?} = by name."""

    def __init__(self, db: Session):
        from ..cmdb.models import Ci
        self.by_key: Dict[Tuple[str, str], int] = {}
        self.by_name: Dict[Tuple[str, str, str], int] = {}
        for cid, typ, key, name, attrs in (db.query(Ci.id, Ci.type, Ci.source_key, Ci.name, Ci.attrs)
                                           .filter(Ci.status == "active", Ci.type.in_(CI_TYPES))):
            self.by_key[(typ, key)] = cid
            n = (name or "").lower()
            vc = json.loads(attrs or "{}").get("vcenterKey") or ""
            self.by_name.setdefault((typ, vc, n), cid)
            self.by_name.setdefault((typ, "", n), cid)          # lookups without vCenter: first match

    def __call__(self, hint: Optional[Dict[str, Any]]) -> Optional[int]:
        if not hint:
            return None
        if hint.get("key"):
            return self.by_key.get((hint["type"], hint["key"]))
        return self.by_name.get((hint["type"], hint.get("vc") or "", str(hint.get("name") or "").lower()))


def current_from_items(db: Session, items: Iterable[Dict[str, Any]], resolve: Optional[CiResolver] = None) -> Dict[str, Current]:
    """Inbox items of the watched sources → {source: {alertKey: (level, ci_id, title, detail)}}."""
    resolve = resolve or CiResolver(db)
    out: Dict[str, Current] = {s: {} for s in SOURCES}
    for it in items:
        if it["source"] in out and it["level"] in LEVELS and not it.get("role"):   # admin-only items are no incidents
            out[it["source"]][it["alertKey"]] = (it["level"], resolve(it.get("ci")), it["title"], it.get("detail") or "")
    return out


# ---------------------------------------------------------------- transitions
def disk_waits(items: Iterable[Dict[str, Any]]) -> Dict[str, Tuple[bool, Optional[str]]]:
    """Contention items of VMs, and of clusters that only wait for their disks → {event_key: (it waits for its disk, event key of the slow volume it is on)}."""
    return {it["alertKey"]: (bool(it["disk"]), it.get("volume")) for it in items if "disk" in it}


def record_transitions(db: Session, current: Dict[str, Current], unknown: Iterable[str] = (), now: Optional[dt.datetime] = None,
                       points: Iterable[Dict[str, Any]] = (), waits: Optional[Dict[str, Tuple[bool, Optional[str]]]] = None) -> Dict[str, int]:
    """current: {source: {event_key: (level, ci_id, title, detail)}} for every watched source; sources in `unknown` (failed this
    round) keep their open events untouched. Idempotent: the same `current` twice writes nothing the second time. Commits.
    points: one-off events that open no state (G6: HA restart, host failed — {source, key, level, ciId, title, detail, at}).
    New events (opens + points) are placed upstream first (physical server → host → VM), so a group forms in one round.
    waits = disk_waits(items): a VM that waits for a slow volume belongs to the incident of that volume, however old either is; one
    that is short of CPU or memory only never joins an incident of the storage under it."""
    now, waits = now or dt.datetime.utcnow(), waits or {}
    skip = set(unknown)
    open_rows = {(r.source, r.event_key): r for r in db.query(OpsEventOpen)}
    by_id = {i.id: i for i in db.query(OpsIncident).filter(OpsIncident.status != "resolved").order_by(OpsIncident.id)}
    incidents = {i.group_key: i for i in by_id.values()}      # a reopen racing this round can leave two of one group: by_id closes both
    earlier = set(by_id)                       # incidents open before this round (a late-read event must not open + close at once)
    counts = Counter()
    touched: Set[int] = set()

    new_keys = [(s, k) for s, cur in current.items() if s not in skip for k in cur if (s, k) not in open_rows]
    recent = _recent_opens(db, [k for _, k in new_keys], now)

    def event(src, key, ci_id, inc_id, level, transition, title, detail=""):
        db.add(OpsEvent(at=now, source=src, ci_id=ci_id, incident_id=inc_id, event_key=key, level=level, transition=transition,
                        title=title[:500], detail=(detail or "")[:2000]))
        counts[transition] += 1

    fresh: List[Dict[str, Any]] = [dict(p, point=True) for p in points]
    for src, cur in current.items():
        if src in skip:
            continue
        for key, (level, ci_id, title, detail) in cur.items():
            row = open_rows.get((src, key))
            if row is None:
                fresh.append({"source": src, "key": key, "level": level, "ciId": ci_id, "title": title, "detail": detail})
                continue
            row.last_seen, row.title = now, title[:500]
            if row.ci_id is None and ci_id is not None:       # CI appeared after the event opened (sổ CI built later)
                row.ci_id = ci_id
            if level != row.level:
                event(src, key, row.ci_id, row.incident_id, level,
                      "worse" if LEVEL_RANK[level] < LEVEL_RANK[row.level] else "better", title, detail)
                row.level = level
                inc = by_id.get(row.incident_id)
                if inc is not None:
                    _raise_peak(inc, level, title)
    held = {k: r.incident_id for (_, k), r in open_rows.items()}
    apart = any(v in held and k in held and held[k] != held[v] for k, (_, v) in waits.items() if v)          # a VM outside the incident of its volume
    corr = _Correlator(db, now, incidents, by_id, [f["ciId"] for f in fresh], open_rows, waits, "contention" in skip) if fresh or apart else None
    for f in sorted(fresh, key=lambda f: corr.rank(f["ciId"])):
        src, key, level, ci_id, title = f["source"], f["key"], f["level"], f["ciId"], f["title"]
        at = f.get("at") or now
        inc = _incident_for(db, incidents, by_id, src, key, ci_id, level, title, at, corr)        # `at` = event time
        inc.event_count += 1
        if not f.get("point"):
            if recent.get(key, 0) + 1 >= FLAP_OPENS:
                inc.flapping = True
            open_rows[(src, key)] = OpsEventOpen(source=src, event_key=key, ci_id=ci_id, incident_id=inc.id, level=level, title=title[:500],
                                                 opened_at=now, last_seen=now)
            db.add(open_rows[(src, key)])
        db.add(OpsEvent(at=at, source=src, ci_id=ci_id, incident_id=inc.id, event_key=key, level=level, transition="open",
                        title=title[:500], detail=(f.get("detail") or "")[:2000]))
        counts["point" if f.get("point") else "open"] += 1
    for (src, key), row in list(open_rows.items()):
        if src in skip or src not in current or key in current[src]:
            continue
        event(src, key, row.ci_id, row.incident_id, None, "clear", row.title)
        touched.add(row.incident_id)
        db.delete(open_rows.pop((src, key)))
    db.flush()
    if not skip & {"storage", "contention"}:
        touched |= _split_off(db, incidents, by_id, open_rows, waits, now)
    if corr is not None:
        touched |= corr.gather()
        db.flush()
    # Resolved: every event of the incident cleared, or it holds only one-off events (HA restart, host failed) and the
    # correlation window — the time later events could still join it — has passed.
    with_open = {i for (i,) in db.query(OpsEventOpen.incident_id).distinct()}
    quiet = now - dt.timedelta(minutes=_correlate_minutes())
    for inc in list(by_id.values()):
        if inc.id not in with_open and (inc.id in touched or (inc.id in earlier and inc.opened_at < quiet)):
            inc.status, inc.resolved_at, inc.resolved_by = "resolved", now, "system"
            counts["resolved"] += 1
    db.commit()
    return dict(counts)


def _recent_opens(db: Session, keys: List[str], now: dt.datetime) -> Dict[str, int]:
    out: Dict[str, int] = {}
    since = now - dt.timedelta(hours=FLAP_HOURS)
    for i in range(0, len(keys), 500):
        for key, n in (db.query(OpsEvent.event_key, func.count(OpsEvent.id))
                       .filter(OpsEvent.event_key.in_(keys[i:i + 500]), OpsEvent.transition == "open", OpsEvent.at >= since)
                       .group_by(OpsEvent.event_key)):
            out[key] = n
    return out


def _raise_peak(inc: OpsIncident, level: str, title: str) -> None:
    """A worse event raises the incident's peak level and renames it (the incident is named after its worst event)."""
    peak = worst(inc.peak_level, level)
    if peak != inc.peak_level:
        inc.title, inc.peak_level = title[:500], peak


def _new_incident(db: Session, incidents, by_id, src: str, group: str, ci_id: Optional[int], level: str, title: str, at: dt.datetime) -> OpsIncident:
    inc = OpsIncident(ci_id=ci_id, root_ci_id=ci_id, group_key=group, source=src, title=title[:500], status="open", peak_level=level, opened_at=at, event_count=0)
    db.add(inc)
    db.flush()
    incidents[group] = by_id[inc.id] = inc
    return inc


def _move_event(db: Session, row: OpsEventOpen, old: OpsIncident, new: OpsIncident) -> None:
    """An open event goes on in another incident, with the history row that opened it; what came before stays with the old one."""
    opened = (db.query(OpsEvent).filter(OpsEvent.source == row.source, OpsEvent.event_key == row.event_key, OpsEvent.transition == "open", OpsEvent.incident_id == old.id)
              .order_by(OpsEvent.id.desc()).first())
    if opened is not None:
        opened.incident_id = new.id
        old.event_count, new.event_count = old.event_count - 1, new.event_count + 1
    row.incident_id = new.id
    _raise_peak(new, row.level, row.title)


def _split_off(db: Session, incidents, by_id, open_rows, waits, now: dt.datetime) -> Set[int]:
    """A volume that is fast again: what is left open in its incident is about VMs short of CPU or memory. They go on in incidents of their own, opened
    now (the time before is in the first one), so that the volume's closes and does not take the next wave. Returns the incidents left without events."""
    rows_of: Dict[int, List[OpsEventOpen]] = defaultdict(list)
    for r in open_rows.values():
        rows_of[r.incident_id].append(r)
    done: Set[int] = set()
    for inc in [i for i in by_id.values() if i.source == "storage"]:
        rows = rows_of[inc.id]
        if not rows or any(r.source != "contention" or waits.get(r.event_key, (False, None))[0] for r in rows):
            continue
        for r in rows:
            group = f"ci:{r.ci_id}" if r.ci_id is not None else f"ev:{r.source}:{r.event_key}"[:255]
            own = next((i for i in by_id.values() if i.group_key == group and i is not inc), None)
            _move_event(db, r, inc, own or _new_incident(db, incidents, by_id, r.source, group, r.ci_id, r.level, r.title, now))
        done.add(inc.id)
    db.flush()
    return done


def _incident_for(db, incidents, by_id, src, key, ci_id, level, title, now, corr=None) -> OpsIncident:
    group = f"ci:{ci_id}" if ci_id is not None else f"ev:{src}:{key}"[:255]
    waiting, volume = corr.waits.get(key, (True, None)) if corr is not None and src == "contention" else (True, None)
    inc = (corr.incident_of(volume) if volume else None) or incidents.get(group)
    if inc is None and ci_id is not None and corr is not None:
        inc = corr.join(ci_id, now, storage=waiting)       # G6: an incident of a strongly linked CI opened within 15 minutes of it
        if inc is not None:
            incidents[group] = inc
    if inc is None:
        inc = _new_incident(db, incidents, by_id, src, group, ci_id, level, title, now)
    else:
        _raise_peak(inc, level, title)
    return inc


# ---------------------------------------------------------------- G6: grouping along the CI graph
TYPE_RANK = {"physical_server": 0, "storage_array": 0, "storage_volume": 1, "cluster": 1, "hypervisor_host": 2,
             "datastore": 2, "vm": 3, "backup_client": 4}


def _correlate_minutes() -> int:
    from ..config import get_settings
    return get_settings().event_correlate_minutes


def _worked_on(inc: OpsIncident) -> bool:
    return bool(inc.acked_at or inc.assignee or inc.ticket_ref)


class _Correlator:
    """Joins a new event to an unresolved incident opened within EVENT_CORRELATE_MINUTES on a CI linked to it by STRONG
    dependency links (upstream: what it runs on; downstream: what runs on it). Weak links (name / IP guesses) never group.
    Several such incidents (e.g. two VMs restarted before their host's alarm arrived) are merged into the oldest; the
    incident's root becomes the most upstream CI that has an event (PSU of the physical server, not the VM).
    Two storage problems that have nothing in common but an object using both (a VM with a disk on each) stay two incidents: that
    object joins one of them (LK-4b)."""

    def __init__(self, db: Session, now: dt.datetime, incidents: Dict[str, OpsIncident], by_id: Dict[int, OpsIncident],
                 ci_ids: Iterable[Optional[int]], open_rows: Dict[Tuple[str, str], OpsEventOpen], waits: Dict[str, Tuple[bool, Optional[str]]],
                 blind: bool = False):
        """blind: contention was not read this round, so which VM waits for its disk is unknown and keeps nothing apart."""
        from ..cmdb.impact import DependencyGraph
        from ..cmdb.models import Ci, settled_datastores
        self.db, self.incidents, self.by_id, self.open_rows, self.waits = db, incidents, by_id, open_rows, waits
        self.blind = blind
        self.window = dt.timedelta(minutes=_correlate_minutes())
        self.graph = DependencyGraph(db, settled_datastores())
        ids = {i for i in ci_ids if i} | {x for i in by_id.values() for x in (i.ci_id, i.root_ci_id) if x} | {r.ci_id for r in open_rows.values() if r.ci_id}
        self.types = dict(db.query(Ci.id, Ci.type).filter(Ci.id.in_(list(ids) or [-1]))) if ids else {}

    def rank(self, ci_id: Optional[int]) -> int:
        return TYPE_RANK.get(self.types.get(ci_id), 5)

    def _reach(self, ci_id: int, side: Dict[int, Dict[int, bool]]) -> Set[int]:
        return set(self.graph.reach(ci_id, side, strong=True))

    def join(self, ci_id: int, at: dt.datetime, storage: bool = True) -> Optional[OpsIncident]:
        """`at` = time of the event (a vCenter event read late keeps its own time): incidents opened within the window
        around it count. storage=False: the event is not about storage, leave those incidents alone."""
        up, down = self._reach(ci_id, self.graph.up), self._reach(ci_id, self.graph.down)
        own = self.types.get(ci_id) in STORAGE_TYPES
        take, choose = [], []
        for i in self.by_id.values():
            if i.status == "resolved" or abs(i.opened_at - at) > self.window or not {i.ci_id, i.root_ci_id} & (up | down):
                continue
            on = self._storage(i)
            if own and self._not_storage(i):
                continue
            if not on or own and on & down:                # not about storage, or about what this storage carries
                take.append(i)
            elif storage and (on & up or not own):         # an incident of other storage reached through a VM they share: not this one's
                choose.append(i)
        hits = take + self._one_storage(choose, up | down)
        return self._combine(hits, ci_id) if hits else None

    def gather(self) -> Set[int]:
        """Every round: a slow volume and the incidents of the VMs that wait for it are one incident, whichever came first. An incident
        with any other open event, or about other storage, is left alone, and so is a second one that somebody already works on.
        One opened more than FLAP_HOURS before was about something else first: somebody's work on it stays where it is; if nobody works on it its
        events move, so the volume's incident does not start days early. Returns the incidents left without events."""
        done: Set[int] = set()
        by_volume: Dict[str, Set[int]] = {}
        for (_, key), r in self.open_rows.items():
            if (v := self.waits.get(key, (False, None))[1]) and r.source == "contention":
                by_volume.setdefault(v, set()).add(r.incident_id)
        for volume, ids in by_volume.items():
            row, inc = self.open_rows.get(("storage", volume)), self.incident_of(volume)
            if inc is None or row.ci_id is None:
                continue
            near = {row.ci_id} | self._reach(row.ci_id, self.graph.up) | self._reach(row.ci_id, self.graph.down)
            same = [i for i in (self.by_id[x] for x in sorted(ids & set(self.by_id))) if i is not inc and (rows := self._open(i)) and self._storage(i) <= near
                    and all(r.source == "contention" and self.waits.get(r.event_key, (False, None))[1] == volume for r in rows)]
            old = [i for i in same if inc.opened_at - i.opened_at > dt.timedelta(hours=FLAP_HOURS)]
            worked = next((i for i in (inc, *same) if _worked_on(i) and i not in old), None)
            same = [i for i in same if i is worked or not _worked_on(i)]
            for i in [i for i in old if i in same]:
                for r in self._open(i):
                    _move_event(self.db, r, i, inc)
                same.remove(i)
                done.add(i.id)
            if same:
                inc = self._combine([inc, *same], row.ci_id)
            if inc.source == "contention":                      # about the volume, not the VM that came first: a later alarm of that VM is not its business
                inc.source, inc.ci_id, inc.group_key = row.source, row.ci_id, f"ci:{row.ci_id}"
                if inc.peak_level == row.level:                 # else named after its worst event
                    inc.title = row.title
        return done

    def incident_of(self, volume: str) -> Optional[OpsIncident]:
        row = self.open_rows.get(("storage", volume))
        return self.by_id.get(row.incident_id) if row is not None else None

    def _open(self, inc: OpsIncident) -> List[OpsEventOpen]:
        return [r for r in self.open_rows.values() if r.incident_id == inc.id]

    def _storage(self, inc: OpsIncident) -> Set[int]:
        """The storage objects the incident is about."""
        return {c for c in (inc.ci_id, inc.root_ci_id, *(r.ci_id for r in self._open(inc))) if self.types.get(c) in STORAGE_TYPES}

    def _not_storage(self, inc: OpsIncident) -> bool:
        """Only VMs, clusters, hosts short of CPU or memory (or no longer contended this round)."""
        rows = self._open(inc)
        return bool(rows) and all(r.source == "contention" and not self.waits.get(r.event_key, (self.blind, None))[0] for r in rows)

    def _one_storage(self, incs: List[OpsIncident], related: Set[int]) -> List[OpsIncident]:
        """Of the incidents about storage, those about one connected part of it: first the part that already has the object itself or what it
        runs on, then the most upstream, then the oldest."""
        parts: List[Tuple[Set[int], List[OpsIncident]]] = []
        for i in incs:
            on, mine = self._storage(i), [i]
            wide = on.union(*(self._reach(c, self.graph.up) for c in on))
            rest = []
            for p_on, p_incs in parts:
                if p_on & wide or on & p_on.union(*(self._reach(c, self.graph.up) for c in p_on)):
                    on, mine = on | p_on, mine + p_incs
                else:
                    rest.append((p_on, p_incs))
            parts = rest + [(on, mine)]
        inside = lambda x: any(c in related and self.types.get(c) not in STORAGE_TYPES for i in x for c in (i.ci_id, i.root_ci_id))     # noqa: E731
        return min(parts, key=lambda p: (not inside(p[1]), min(self.rank(c) for c in p[0]), min((i.opened_at, i.id) for i in p[1])), default=(set(), []))[1]

    def _combine(self, incs: List[OpsIncident], ci_id: int) -> OpsIncident:
        """Merge into the one somebody works on, else the oldest; root = the most upstream CI with an event: none of the other roots is above it."""
        target, *others = sorted(incs, key=lambda i: (not _worked_on(i), i.opened_at, i.id))
        target.opened_at = min(i.opened_at for i in incs)
        roots = {target.root_ci_id or target.ci_id, ci_id}
        for other in others:
            roots.add(other.root_ci_id or other.ci_id)
            self._merge(other, target)
        roots.discard(None)
        top = [r for r in roots if not (self._reach(r, self.graph.up) & (roots - {r}))]
        target.root_ci_id = min(top, key=lambda r: (self.rank(r), r != ci_id, r)) if top else target.root_ci_id
        return target

    def _merge(self, other: OpsIncident, target: OpsIncident) -> None:
        self.db.flush()
        self.db.refresh(other, ["security", "root_cause", "lessons", "status", "acked_at", "acked_by", "assignee", "ticket_ref", "note"])      # a person may have written them since the round started
        self.db.query(OpsEvent).filter(OpsEvent.incident_id == other.id).update({"incident_id": target.id}, synchronize_session="evaluate")
        self.db.query(OpsEventOpen).filter(OpsEventOpen.incident_id == other.id).update({"incident_id": target.id},
                                                                                         synchronize_session="evaluate")
        target.event_count += other.event_count
        _raise_peak(target, other.peak_level, other.title)
        target.flapping = bool(target.flapping or other.flapping)
        if other.acked_at and not target.acked_at:
            target.acked_at, target.acked_by, target.status = other.acked_at, other.acked_by, other.status
        lost = [x for x, kept in ((_assignee_names(self.db, [other]).get(other.assignee, other.assignee), target.assignee), (other.ticket_ref, target.ticket_ref)) if x and kept]
        if lost and (other.assignee, other.ticket_ref) != (target.assignee, target.ticket_ref):
            other.note = " · ".join(filter(None, (other.note, f"Gộp từ sự cố #{other.id}: {', '.join(lost)}")))
        target.assignee = target.assignee or other.assignee
        target.ticket_ref = target.ticket_ref or other.ticket_ref
        for k in ("note", "root_cause", "lessons"):
            setattr(target, k, " · ".join(dict.fromkeys(n for n in (getattr(target, k), getattr(other, k)) if n))[:2000] or None)
        target.security = bool(target.security or other.security)
        from ..iso.models import IsoAction
        self.db.query(IsoAction).filter(IsoAction.incident_id == other.id).update({"incident_id": target.id}, synchronize_session=False)
        for k in [k for k, v in self.incidents.items() if v is other]:
            self.incidents[k] = target
        self.by_id.pop(other.id, None)
        self.db.delete(other)                   # nobody works on it, or both were opened within minutes; its events now belong to target


def notify_flapping(db: Session, post=None, now: Optional[dt.datetime] = None, mail=None) -> int:
    """Tell each operations channel once per flapping incident that is open or closed within FLAP_HOURS (a flapping incident often
    auto-resolves between rounds; an old one is not announced when a first channel is added), and once per object in that time.
    Delivery is tracked per channel (flap_sent_channels) and stored at once, so a channel that failed gets it next round and the others are not
    told twice; flap_alerted is set when no channel is owed it any more. A channel is not owed what is below its lowest level or what the rule
    of the source turns off or sends elsewhere; in quiet hours anything but VƯỢT NGƯỠNG waits, and so does what a maintenance window covers.
    At most FLAP_PER_MESSAGE incidents per message (the rest follow next round). Returns how many incidents are done with."""
    from .. import alert_rules, ops_alerts, secrets_box
    from ..shared.mail_frame import b, button, page, pill, table
    from ..shared.webhook import WebhookError
    from . import sla
    now = now or dt.datetime.utcnow()
    recent = now - dt.timedelta(hours=FLAP_HOURS)
    rows = (db.query(OpsIncident).filter(OpsIncident.flapping.is_(True), or_(OpsIncident.status != "resolved", OpsIncident.resolved_at >= recent))
            .order_by(OpsIncident.id).all())
    pending = [i for i in rows if not i.flap_alerted]
    channels = ops_alerts._channels(db) if pending else []
    if not channels:
        return 0
    active = sla.windows(db, now, now + dt.timedelta(seconds=1))
    every, covered = sla.covered_cis(db, active) if active else (False, set())
    pending = [i for i in pending if not every and not {i.ci_id, i.root_ci_id} & covered]
    rules, quiet = alert_rules.rules(db), alert_rules.quiet(db).active(now)
    sent = {i.id: set(filter(None, (i.flap_sent_channels or "").split(","))) for i in rows}
    owed: Dict[int, Set[str]] = {i.id: set() for i in pending}
    for ch in channels:
        cid = str(ch.id)
        told = {i.group_key for i in rows if cid in sent[i.id]}
        todo = []
        for i in pending:
            if i.group_key in told or not ops_alerts._min_ok(ch, {"level": i.peak_level}) or (i.source in rules and not (rules[i.source].enabled and rules[i.source].to_channel(cid))):
                continue
            owed[i.id].add(cid)
            if not quiet or i.peak_level == "crit":
                todo.append(i)
                told.add(i.group_key)
        todo = todo[:FLAP_PER_MESSAGE]
        if not todo:
            continue
        what = f"mở / hết ≥ {FLAP_OPENS} lần trong {FLAP_HOURS} giờ"
        try:
            _limit, escape, head, send = ops_alerts.sender(db, ch, "sự cố chập chờn", post, mail)
            send(head + "\n" + "\n".join(f"• Sự cố #{i.id}: {escape(i.title[:150])} — {what}" for i in todo), f"[ICO] Sự cố chập chờn: {len(todo)}",
                 lambda: page("Sự cố chập chờn", what, [table(("Mức", "Sự cố"), [(pill(i.peak_level), b(f"#{i.id} {i.title[:150]}")) for i in todo], nowrap=(0,)),
                                                         button("Mở danh sách sự cố", "/#/incidents")], ops_alerts.MAIL_WHY))
        except (WebhookError, secrets_box.SecretUnreadable, ValueError) as exc:
            logger.warning("Flapping alert to channel %s failed: %s", ch.id, exc)
            continue
        for i in todo:
            sent[i.id].add(cid)
            i.flap_sent_channels = ",".join(sorted(sent[i.id]))
        db.commit()
    for i in pending:
        i.flap_alerted = owed[i.id] <= sent[i.id]
    db.commit()
    return sum(1 for i in pending if i.flap_alerted)


def _points(db: Session) -> List[Dict[str, Any]]:
    """Change-log events that are incidents by themselves (HA restart, host failed / lost) not turned into events yet;
    marked handled here (committed with the transitions)."""
    from .changes import KIND_LABELS, POINT_LEVEL
    from .models import ChangeLog
    rows = (db.query(ChangeLog).filter(ChangeLog.handled.is_(False), ChangeLog.kind.in_(list(POINT_LEVEL)))
            .order_by(ChangeLog.at, ChangeLog.id).limit(500).all())
    for r in rows:
        r.handled = True
    planned = _planned(db, rows)
    return [{"source": "vcenter", "key": vce_event_key(r), "level": POINT_LEVEL[r.kind], "ciId": r.ci_id,
             "title": f"{KIND_LABELS[r.kind]}: {r.object_name or '—'}", "detail": r.message or "", "at": r.at} for r in rows if r.id not in planned]


def _planned(db: Session, rows: List[Any]) -> Set[int]:
    """Ids of the "host lost" rows whose host was in maintenance at that time (patch, reboot): no incident."""
    from .models import ChangeLog
    lost = [r for r in rows if r.kind == "host_connection_lost" and r.object_name]
    if not lost:
        return set()
    marks = (db.query(ChangeLog.vcenter_key, ChangeLog.object_name, ChangeLog.at, ChangeLog.kind)
             .filter(ChangeLog.kind.in_(("host_maintenance_enter", "host_maintenance_exit")), ChangeLog.object_name.in_({r.object_name for r in lost}))
             .order_by(ChangeLog.at, ChangeLog.id).all())
    out = set()
    for r in lost:
        last = [m.kind for m in marks if (m.vcenter_key, m.object_name) == (r.vcenter_key, r.object_name) and m.at <= r.at][-1:]
        if last == ["host_maintenance_enter"]:
            out.add(r.id)
    return out


def vce_event_key(r) -> str:
    """Event key of a change-log row that is an incident by itself (also how changes.detail finds that incident)."""
    return f"vce|{r.vcenter_key}|{r.vc_event_id}"


def _backfill_ci(db: Session) -> None:
    """Change-log rows stored during a sync before the CI existed (first sync, VM created this round): the CI build of this
    round has run since, so look them up again (last 2 days only)."""
    from ..cmdb.models import vc_key
    from .models import ChangeLog
    rows = (db.query(ChangeLog).filter(ChangeLog.ci_id.is_(None), ChangeLog.object_name.isnot(None),
                                       ChangeLog.object_type.in_(("vm", "host")),
                                       ChangeLog.at >= dt.datetime.utcnow() - dt.timedelta(days=2)).limit(5000).all())
    if not rows:
        return
    resolve = CiResolver(db)
    for r in rows:
        r.ci_id = resolve({"type": "vm", "name": r.object_name, "vc": r.vcenter_key} if r.object_type == "vm"
                          else {"type": "hypervisor_host", "key": vc_key(r.vcenter_key, r.object_name)})


def run(db: Session, items: List[Dict[str, Any]], errors: Iterable[str], post=None) -> Dict[str, int]:
    """Leader round: inbox items already computed for the Discord alerts + one-off vCenter events → transitions,
    grouping along the CI graph, flapping alert."""
    _backfill_ci(db)
    resolve = CiResolver(db)
    counts = record_transitions(db, current_from_items(db, items, resolve), [e for e in errors if e in SOURCES], points=_points(db), waits=disk_waits(items))
    if "storage" not in errors:
        _keep_waiting(db, items, resolve)
    counts["flapAlerted"] = notify_flapping(db, post)
    return counts


WAITING_KEY = "storage.waiting"


def _keep_waiting(db: Session, items: List[Dict[str, Any]], resolve: CiResolver) -> None:
    """Every VM that waits for a slow volume, also below the level that opens an event of its own, for the pages that ask whose system it touches:
    {alert key of the volume: [VM CI ids]}. Working it out reads the whole inventory, so only the leader does."""
    from ..models import CacheEntry
    slow = {it["alertKey"]: it["slowVms"] for it in items if it.get("slowVms")}
    if not slow and db.get(CacheEntry, WAITING_KEY) is None:
        return
    value = {k: sorted({c for vc, vm, *_ in vms if (c := resolve({"type": "vm", "name": vm, "vc": vc}))}) for k, vms in slow.items()}
    db.merge(CacheEntry(key=WAITING_KEY, value=json.dumps(value), computed_at=dt.datetime.utcnow()))
    db.commit()


def waiting_vms(db: Session) -> Dict[int, Set[int]]:
    """Unresolved incident of a slow volume → the VM CIs that wait for it."""
    from ..models import CacheEntry
    open_ = db.query(OpsEventOpen.incident_id, OpsEventOpen.event_key).filter(OpsEventOpen.source == "storage", OpsEventOpen.event_key.startswith("stv|")).all()
    row = db.get(CacheEntry, WAITING_KEY) if open_ else None
    kept = json.loads(row.value) if row else {}
    out: Dict[int, Set[int]] = defaultdict(set)
    for iid, key in open_:
        out[iid].update(kept.get(key, ()))
    return out


def purge(db: Session, now: Optional[dt.datetime] = None) -> Dict[str, int]:
    """Events and change-log rows older than their retention (incidents stay: they are the monthly statistics)."""
    from .. import retention_policy as rp
    from ..collectors.retention import delete_chunked
    from .models import ChangeLog
    now = now or dt.datetime.utcnow()
    v = rp.values(db)
    return {k: delete_chunked(db, m, m.at < rp.cutoff(rp.BY_KEY[k], v[k], now)) for k, m in (("ops_event", OpsEvent), ("change_log", ChangeLog))}


# ---------------------------------------------------------------- reads
def _hidden_sources(db: Session, user=None) -> Set[str]:
    """Sources of modules that are off; with `user`, also those whose feature area their role cannot see (the event line of one object)."""
    from ..features import get_features, is_on
    f = get_features(db)
    off = {s for s, feat in SOURCE_FEATURE.items() if not is_on(f, feat)}
    if user is not None:
        from ..access import can_open
        from ..access.routes import SOURCE_AREA
        off |= {s for s, area in SOURCE_AREA.items() if not can_open(user, area)}
    return off


def open_on(db: Session, ci_ids: Iterable[int]) -> Dict[str, List[Dict[str, Any]]]:
    """Unresolved incidents (ci or root ci in the set) and open events (ci in the set), sources of disabled features hidden.
    `items` = events + the incidents whose (source, ciId) no open event already covers."""
    from ..cmdb.registry import chunks
    hidden = _hidden_sources(db)
    incs: Dict[int, OpsIncident] = {}
    evs: List[OpsEventOpen] = []
    for part in chunks(list(ci_ids)):
        iq = db.query(OpsIncident).filter(OpsIncident.status != "resolved", or_(OpsIncident.ci_id.in_(part), OpsIncident.root_ci_id.in_(part)))
        eq = db.query(OpsEventOpen).filter(OpsEventOpen.ci_id.in_(part))
        if hidden:
            iq, eq = iq.filter(OpsIncident.source.notin_(list(hidden))), eq.filter(OpsEventOpen.source.notin_(list(hidden)))
        incs.update({r.id: r for r in iq})
        evs += eq.all()
    incidents = [{"id": r.id, "source": r.source, "level": r.peak_level, "title": r.title, "ciId": r.ci_id, "rootCiId": r.root_ci_id, "openedAt": _iso(r.opened_at)}
                 for r in sorted(incs.values(), key=lambda r: r.opened_at)]
    events = [{"source": e.source, "level": e.level, "title": e.title, "ciId": e.ci_id, "rootCiId": None, "openedAt": _iso(e.opened_at), "incidentId": e.incident_id}
              for e in sorted(evs, key=lambda e: e.opened_at)]
    seen = {(e["source"], e["ciId"]) for e in events}
    return {"incidents": incidents, "events": events, "items": events + [i for i in incidents if (i["source"], i["ciId"]) not in seen]}


def count_incidents(db: Session, *criteria) -> int:
    """Incidents of the enabled sources matching the criteria (e.g. resolved in [lo, hi), whenever they were opened)."""
    q = db.query(func.count(OpsIncident.id)).filter(*criteria)
    hidden = _hidden_sources(db)
    return (q.filter(OpsIncident.source.notin_(hidden)) if hidden else q).scalar() or 0


def scope_ci_ids(db: Session, osc) -> Optional[Set[int]]:
    """CIs of the owner filter: the VMs of the selected systems + what they run on / are stored on (one hop of ci_link)."""
    if osc is None or not osc.active:
        return None
    from ..cmdb.models import CiLink, settled_datastores
    from ..owners.models import System, SystemMember
    from ..owners.service import scope_systems
    sids = [i for (i,) in scope_systems(db, osc, System.id)]
    vms = {c for (c,) in db.query(SystemMember.ci_id).filter(SystemMember.system_id.in_(sids or [-1]))}
    out = set(vms)
    ids = list(vms)
    for i in range(0, len(ids), 500):
        out |= {t for (t,) in db.query(CiLink.to_ci).filter(CiLink.from_ci.in_(ids[i:i + 500]), settled_datastores())}
    return out


def _ci_names(db: Session, ids: Iterable[int]) -> Dict[int, Dict[str, Any]]:
    from ..cmdb.models import Ci
    ids = [i for i in set(ids) if i]
    out = {}
    for i in range(0, len(ids), 500):
        for cid, typ, name, attrs in db.query(Ci.id, Ci.type, Ci.name, Ci.attrs).filter(Ci.id.in_(ids[i:i + 500])):
            out[cid] = {"id": cid, "type": typ, "name": name}
            if typ in ("vm", "hypervisor_host", "cluster", "datastore"):       # two vCenters can use the same name
                out[cid]["vcenterKey"] = json.loads(attrs or "{}").get("vcenterKey")
    vms = [c for c in out.values() if c["type"] == "vm"]
    vm_ip.attach(db, vms, vm_key="name")                                        # rule 9: a VM never without its IP
    for c in vms:
        c.pop("vcenterKey", None)
        if not c.get("ip"):
            c.pop("ip", None)
    return out


def incident_out(i: OpsIncident, cis: Dict[int, Dict[str, Any]], names: Optional[Dict[str, str]] = None,
                 base: Optional[str] = None) -> Dict[str, Any]:
    numeric = bool(i.ticket_ref and re.fullmatch(r"\d{1,20}", i.ticket_ref))          # only a number is a SDP woID
    return {"id": i.id, "ticketRef": i.ticket_ref, "ticketUrl": sdp_url(None, i.ticket_ref, base) if numeric and base else None, "title": i.title, "source": i.source, "sourceLabel": SOURCE_NAMES.get(i.source, i.source), "status": i.status, "level": i.peak_level, "ci": cis.get(i.ci_id),
            "root": cis.get(i.root_ci_id) if i.root_ci_id and i.root_ci_id != i.ci_id else None,
            "openedAt": _iso(i.opened_at), "ackedAt": _iso(i.acked_at), "ackedBy": i.acked_by, "resolvedAt": _iso(i.resolved_at),
            "resolvedBy": i.resolved_by, "assignee": i.assignee, "assigneeName": names.get(i.assignee) if names else None, "eventCount": i.event_count, "flapping": bool(i.flapping),
            "note": i.note, "security": bool(i.security), "rootCause": i.root_cause, "lessons": i.lessons}


def _assignee_names(db: Session, rows) -> Dict[str, str]:
    """username → display name for the assignees of these incidents (one query)."""
    from ..models import User
    u = {r.assignee for r in rows if r.assignee}
    return {x.username: x.display_name for x in db.query(User).filter(User.username.in_(u)) if x.display_name} if u else {}


def event_out(e: OpsEvent) -> Dict[str, Any]:
    return {"id": e.id, "at": _iso(e.at), "source": e.source, "sourceLabel": SOURCE_NAMES.get(e.source, e.source), "ciId": e.ci_id, "incidentId": e.incident_id, "level": e.level,
            "transition": e.transition, "title": e.title, "detail": e.detail}


def _active_faults(db: Session, ids: List[int]) -> Dict[int, int]:
    """incident id → events still open at the source: closing an incident does not fix them."""
    return dict(db.query(OpsEventOpen.incident_id, func.count()).filter(OpsEventOpen.incident_id.in_(ids or [-1]))
                .group_by(OpsEventOpen.incident_id).all())


def about(ids: Iterable[int]):
    """Incidents on these CIs, also one of something they share (a host, a volume) that has an event of theirs."""
    mine = list(ids) or [-1]
    return or_(OpsIncident.ci_id.in_(mine), OpsIncident.root_ci_id.in_(mine), OpsIncident.id.in_(select(OpsEvent.incident_id).where(OpsEvent.ci_id.in_(mine), OpsEvent.incident_id.isnot(None))))


def on_storage_of(ids: Iterable[int]):
    """Unresolved incidents about storage where these CIs have an open event (a VM that waits for a volume), whichever object came first.
    Open events only, unlike `about`: a VM that waits no more is out of it."""
    E = OpsEventOpen
    return and_(or_(OpsIncident.source == "storage", OpsIncident.id.in_(select(E.incident_id).where(E.source == "storage", E.incident_id.isnot(None)))),
                OpsIncident.id.in_(select(E.incident_id).where(E.ci_id.in_(list(ids) or [-1]), E.incident_id.isnot(None))))


def list_incidents(db: Session, status: Optional[str] = None, level: Optional[str] = None, source: Optional[str] = None,
                   days: Optional[int] = None, osc=None, limit: int = 500, since: Optional[dt.datetime] = None,
                   until: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """since / until = opened_at in [since, until) (the period reports); days = the last N days."""
    q = db.query(OpsIncident)
    hidden = _hidden_sources(db)
    if hidden:
        q = q.filter(OpsIncident.source.notin_(hidden))
    if status == "active":
        q = q.filter(OpsIncident.status != "resolved")
    elif status:
        q = q.filter(OpsIncident.status == status)
    if level:
        q = q.filter(OpsIncident.peak_level == level)
    if source:
        q = q.filter(OpsIncident.source == source)
    if days:
        q = q.filter(OpsIncident.opened_at >= dt.datetime.utcnow() - dt.timedelta(days=days))
    if since:
        q = q.filter(OpsIncident.opened_at >= since)
    if until:
        q = q.filter(OpsIncident.opened_at < until)
    ids = scope_ci_ids(db, osc)
    if ids is not None:
        q = q.filter(or_(about(ids), OpsIncident.id.in_([i for i, vms in waiting_vms(db).items() if vms & ids])))
    rows = q.order_by(OpsIncident.opened_at.desc(), OpsIncident.id.desc()).limit(limit + 1).all()
    cis = _ci_names(db, [x for r in rows[:limit] for x in (r.ci_id, r.root_ci_id)])
    names = _assignee_names(db, rows[:limit])
    base = sdp_base() if any(r.ticket_ref for r in rows[:limit]) else None
    active = _active_faults(db, [r.id for r in rows[:limit]])
    return {"items": [{**incident_out(r, cis, names, base), "activeFaults": active.get(r.id, 0)} for r in rows[:limit]], "truncated": len(rows) > limit,
            "sources": [{"key": k, "label": SOURCE_NAMES[k]} for k in (*SOURCES, "vcenter") if k not in hidden]}


def get_incident(db: Session, iid: int) -> OpsIncident:
    inc = db.get(OpsIncident, iid)
    if inc is None or inc.source in _hidden_sources(db):
        raise HTTPException(404, "Không có sự cố này.")
    return inc


def incident_detail(db: Session, iid: int) -> Dict[str, Any]:
    inc = get_incident(db, iid)
    from . import changes
    evs = db.query(OpsEvent).filter(OpsEvent.incident_id == iid).order_by(OpsEvent.at, OpsEvent.id).limit(1000).all()
    cis = {inc.ci_id, inc.root_ci_id} | {e.ci_id for e in evs}
    return {**incident_out(inc, _ci_names(db, [inc.ci_id, inc.root_ci_id]), _assignee_names(db, [inc]), sdp_base()), "events": [event_out(e) for e in evs],
            "volume": _volume(db, inc, evs),
            "activeFaults": _active_faults(db, [iid]).get(iid, 0), "canReopen": _reopen_block(db, inc, dt.datetime.utcnow()) is None,
            "changesBefore": changes.before(db, cis, inc.opened_at)}        # G6: what changed on these CIs in the 24 h before


def _volume(db: Session, inc: OpsIncident, evs: List[OpsEvent]) -> Optional[Dict[str, str]]:
    """The array volume the incident is about (its root first, else the last one with an event), as /infra/storage/{source}/vms takes it."""
    from ..cmdb.models import Ci
    keys = {i: key for i, key in db.query(Ci.id, Ci.source_key).filter(Ci.type == "storage_volume", Ci.id.in_({inc.root_ci_id, *(e.ci_id for e in evs)} - {None}))}
    key = keys.get(inc.root_ci_id) or next((keys[e.ci_id] for e in reversed(evs) if e.ci_id in keys), None)
    return dict(zip(("sourceKey", "container", "name"), key.split(":", 2))) if key else None


def ci_timeline(db: Session, ci_id: int, user=None, limit: int = 300) -> List[Dict[str, Any]]:
    hidden = _hidden_sources(db, user)
    q = db.query(OpsEvent).filter(OpsEvent.ci_id == ci_id)
    if hidden:
        q = q.filter(OpsEvent.source.notin_(hidden))
    out = [event_out(e) for e in q.order_by(OpsEvent.at.desc(), OpsEvent.id.desc()).limit(limit)]
    from ..access import can
    sees = lambda area: user is None or can(user, area)  # noqa: E731
    if sees("inventory"):
        out += _ip_points(db, ci_id, limit)          # IP held / released (đợt E6): ip_binding is already the history
    if sees("dcim"):
        from ..racks.service import placement_points
        out += placement_points(db, ci_id, limit)    # DX-13: put in / moved / taken out of a rack (audit_log)
    out.sort(key=lambda e: e["at"] or "", reverse=True)
    return out[:limit]


def _ip_points(db: Session, ci_id: int, limit: int) -> List[Dict[str, Any]]:
    from ..correlation.models import IpBinding
    from ..correlation.service import ROLE_LABELS
    out = []
    for b in (db.query(IpBinding).filter(IpBinding.ci_id == ci_id, IpBinding.role != "declared")
              .order_by(IpBinding.first_seen.desc()).limit(limit)):
        title = f"IP {b.ip} · {ROLE_LABELS.get(b.role, b.role)}"
        out.append({"id": None, "at": _iso(b.first_seen), "source": "ip", "sourceLabel": "Lịch sử IP", "ciId": ci_id,
                    "incidentId": None, "level": "info", "transition": "ip_on", "title": title, "detail": b.label})
        if b.ended_at:
            out.append({"id": None, "at": _iso(b.ended_at), "source": "ip", "sourceLabel": "Lịch sử IP", "ciId": ci_id,
                        "incidentId": None, "level": None, "transition": "ip_off", "title": title, "detail": b.label})
    return out


def app_users(db: Session, username: Optional[str] = None) -> List[Any]:
    """Full-scope users who can open the app (owner-portal accounts never see incidents / the inbox); one username → one-row lookup."""
    from ..models import User
    from ..security import can_use_app
    q = db.query(User).filter(User.access_scope == "full")
    if username is not None:
        q = q.filter(User.username == username)
    return [u for u in q.order_by(User.display_name, User.username).limit(500).all() if can_use_app(u)]


def assignees(db: Session, iid: int) -> List[Dict[str, str]]:
    """People incident `iid` can be given to (name only — no email / role); 404 when the caller cannot see the incident.
    The only hidden-source rule is the module feature switch, which is the same for every user."""
    get_incident(db, iid)
    return [{"username": u.username, "displayName": u.display_name or u.username} for u in app_users(db)]


def act(db: Session, user, iid: int, action: str, assignee: Optional[str] = None, note: Optional[str] = None,
        ip: Optional[str] = None) -> Dict[str, Any]:
    """ack / unack (by who picked it up, or an admin) / assign / ticket (note = SDP number, empty clears) / note (how it was handled, also on a closed incident) / resolve / reopen by a person (audit_log). Resolving with events still open is allowed: a new event opens a new incident."""
    from ..owners.service import audit
    inc = get_incident(db, iid)
    now = dt.datetime.utcnow()
    who = user.display_name or user.username
    if action == "ack":
        if inc.status != "open":
            raise HTTPException(409, "Chỉ nhận được sự cố đang mở.")
        inc.status, inc.acked_at, inc.acked_by = "acked", now, who
    elif action == "unack":
        from ..security import is_admin
        if inc.status != "acked":
            raise HTTPException(409, "Chỉ bỏ nhận được sự cố đã nhận.")
        if inc.acked_by != who and not is_admin(user):
            raise HTTPException(403, f"Chỉ {inc.acked_by} (người đã nhận) hoặc quản trị viên mới bỏ nhận được.")
        inc.status, inc.acked_at, inc.acked_by = "open", None, None
    elif action == "reopen":
        _reopen(db, inc, now)
    elif action == "assign":
        who_to = (assignee or "").strip()
        if who_to and not app_users(db, who_to):
            raise HTTPException(400, "Người được giao không tồn tại hoặc không dùng được ứng dụng. Chọn trong danh sách.")
        inc.assignee = who_to or None
    elif action == "ticket":
        ref = (note or "").strip()
        if ref and not re.fullmatch(r"[A-Za-z0-9#._-]{1,32}", ref):
            raise HTTPException(400, "Số phiếu chỉ gồm chữ, số và # . _ - (tối đa 32 ký tự).")
        inc.ticket_ref, note = ref or None, None
    elif action == "resolve":
        if inc.status == "resolved":
            raise HTTPException(409, "Sự cố đã đóng.")
        note = note if (note or "").strip() else None      # an empty box keeps the note already written
        if inc.peak_level == "crit" and note is None and not inc.note and _active_faults(db, [iid]):
            raise HTTPException(400, "Sự cố VƯỢT NGƯỠNG còn lỗi ở nguồn: ghi lý do đóng.")
        inc.status, inc.resolved_at, inc.resolved_by = "resolved", now, who
        inc.acked_at, inc.acked_by = inc.acked_at or now, inc.acked_by or who
    elif action != "note":
        raise HTTPException(400, "Thao tác không hợp lệ.")
    old = inc.note
    if note is not None:
        inc.note = note.strip()[:2000] or None
    audit(db, user, f"incident.{action}", ip, id=iid, assignee=inc.assignee, ticket=inc.ticket_ref,
          **({"oldNote": old} if old and old != inc.note else {}))
    db.commit()
    return incident_out(inc, _ci_names(db, [inc.ci_id]), _assignee_names(db, [inc]), sdp_base())


def security_review(db: Session, user, iid: int, security: bool, root_cause: str, lessons: str, ip: Optional[str] = None) -> Dict[str, Any]:
    """Mark (or unmark) an information security incident with its root cause and lessons; also on a closed one."""
    from ..owners.service import audit
    inc = get_incident(db, iid)
    old = {"security": bool(inc.security), "rootCause": inc.root_cause, "lessons": inc.lessons}
    inc.security = security
    inc.root_cause, inc.lessons = root_cause.strip()[:2000] or None, lessons.strip()[:2000] or None
    audit(db, user, "incident.security", ip, id=iid, security=security, old=old)
    db.commit()
    return incident_out(inc, _ci_names(db, [inc.ci_id]), _assignee_names(db, [inc]), sdp_base())


def _reopen_block(db: Session, inc: OpsIncident, now: dt.datetime) -> Optional[str]:
    """Why a closed incident cannot be reopened, None = it can: only while something is still wrong and no other incident took over
    the object — otherwise the next round would close it again, or two open incidents would share a group_key."""
    if inc.status != "resolved":
        return "Chỉ mở lại được sự cố đã đóng."
    if now - inc.resolved_at > dt.timedelta(days=REOPEN_DAYS):
        return f"Sự cố đã đóng quá {REOPEN_DAYS} ngày nên không mở lại được."
    # an incident of one-off events (HA restart, host lost) never has an open event: it can come back until the round itself would close it
    fresh = inc.opened_at >= now - dt.timedelta(minutes=_correlate_minutes()) and db.query(OpsEvent.id).filter(
        OpsEvent.incident_id == inc.id, OpsEvent.event_key.like("vce|%")).first()
    if not fresh and not db.query(OpsEventOpen.id).filter(OpsEventOpen.incident_id == inc.id).first():
        return "Không còn sự kiện nào đang mở nên không cần mở lại."
    other = db.query(OpsIncident.id).filter(OpsIncident.group_key == inc.group_key, OpsIncident.status != "resolved").first()
    return f"Đã có sự cố #{other.id} đang mở cho đối tượng này." if other else None


def _reopen(db: Session, inc: OpsIncident, now: dt.datetime) -> None:
    """Undo a close."""
    block = _reopen_block(db, inc, now)
    if block:
        raise HTTPException(409, block)
    for e in db.query(OpsEventOpen).filter(OpsEventOpen.incident_id == inc.id):
        _raise_peak(inc, e.level, e.title)
    if inc.acked_at == inc.resolved_at:              # resolve filled it in: nobody had picked the incident up
        inc.acked_at = inc.acked_by = None
    inc.status = "acked" if inc.acked_at else "open"
    inc.resolved_at = inc.resolved_by = None


def bulk_ack(db: Session, user, ids: Any, ip: Optional[str] = None) -> Dict[str, Any]:
    """Pick up many open incidents in one conditional UPDATE; `acked` = the ids this call really took (RETURNING)."""
    from ..owners.service import audit
    if (not isinstance(ids, list) or not 1 <= len(ids) <= BULK_MAX
            or any(type(i) is not int or not 0 < i < 2 ** 31 for i in ids) or len(set(ids)) != len(ids)):
        raise HTTPException(400, f"Chọn từ 1 đến {BULK_MAX} sự cố, mã là số nguyên không trùng.")
    stmt = update(OpsIncident).where(OpsIncident.id.in_(ids), OpsIncident.status == "open")
    hidden = _hidden_sources(db)
    if hidden:
        stmt = stmt.where(OpsIncident.source.notin_(hidden))
    acked = sorted(db.scalars(stmt.values(status="acked", acked_at=dt.datetime.utcnow(), acked_by=user.display_name or user.username)
                              .returning(OpsIncident.id)))
    for iid in acked:
        audit(db, user, "incident.ack", ip, id=iid)
    db.commit()
    return {"acked": acked, "skipped": len(ids) - len(acked)}


# ---------------------------------------------------------------- statistics
def _avg_min(vals: List[float]) -> Optional[float]:
    return round(sum(vals) / len(vals), 1) if vals else None


def stats(db: Session, months: int = 6, osc=None, now: Optional[dt.datetime] = None, until: Optional[dt.datetime] = None,
          since: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """MTTA (open → ack) and MTTR (open → resolved) in minutes per Vietnam month, per source and per system; top 10 CIs.
    until: only incidents opened before it (a past period); default = no upper bound.
    since: first opening time (a past period, e.g. one week); default = start of the oldest of `months` months.
    "overall" = MTTA / MTTR over every counted incident (a period may span two months)."""
    from ..collectors.retention import months_ago
    from ..owners.models import System, SystemMember
    now = now or dt.datetime.utcnow()
    vn_now = now + dt.timedelta(hours=7)                     # the window is Vietnam months, like _vn_month
    since = since or months_ago(vn_now, months - 1).replace(day=1, hour=0, minute=0, second=0, microsecond=0) - dt.timedelta(hours=7)
    q = db.query(OpsIncident).filter(OpsIncident.opened_at >= since)
    if until:
        q = q.filter(OpsIncident.opened_at < until)
    hidden = _hidden_sources(db)
    if hidden:
        q = q.filter(OpsIncident.source.notin_(hidden))
    ids = scope_ci_ids(db, osc)
    if ids is not None:
        q = q.filter(about(ids))
    rows = q.all()
    sys_of = dict(db.query(SystemMember.ci_id, System.name).join(System, System.id == SystemMember.system_id)
                  .filter(SystemMember.ci_id.in_({r.ci_id for r in rows if r.ci_id} or {-1})))

    def group(key) -> List[Dict[str, Any]]:
        g: Dict[str, Dict[str, list]] = defaultdict(lambda: {"n": [], "tta": [], "ttr": []})
        for r in rows:
            k = key(r)
            if k is None:
                continue
            g[k]["n"].append(r)
            if r.acked_at:
                g[k]["tta"].append((r.acked_at - r.opened_at).total_seconds() / 60)
            if r.resolved_at:
                g[k]["ttr"].append((r.resolved_at - r.opened_at).total_seconds() / 60)
        return [{"key": k, "label": SOURCE_NAMES.get(k, k), "incidents": len(v["n"]), "crit": sum(1 for r in v["n"] if r.peak_level == "crit"),
                 "open": sum(1 for r in v["n"] if r.status != "resolved"), "mttaMin": _avg_min(v["tta"]), "mttrMin": _avg_min(v["ttr"]),
                 "acked": len(v["tta"])}
                for k, v in sorted(g.items())]
    top = Counter(r.ci_id for r in rows if r.ci_id).most_common(10)
    cis = _ci_names(db, [c for c, _ in top])
    return {"overall": next(iter(group(lambda r: "all")), None),
            "byMonth": group(lambda r: to_vn_str(r.opened_at, "%Y-%m")), "bySource": group(lambda r: r.source),
            "bySystem": group(lambda r: sys_of.get(r.ci_id)),
            "topCis": [{"ci": cis.get(c), "incidents": n} for c, n in top],
            "open": sum(1 for r in rows if r.status != "resolved"), "total": len(rows), "months": months}
