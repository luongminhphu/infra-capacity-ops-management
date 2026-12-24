"""CPU load of each VM over 30 days, for right-sizing (capacity.right_vcpu). One quickStats reading says nothing about a VM that
works by day, or for one hour a night, so every sync adds the last hour (vcenter/perf.py) to one row per VM and Vietnam day.

  cpuBusyPct  p90 (nearest rank) over the days of each day's busiest half-hour: a job that moves around the clock still counts
  cpuPeakPct  the busiest half-hour of all: month-end work is a floor for the new size
  cpuDays     days with at least MIN_SLOTS of the 48 half-hours measured; polling less often than hourly never gets there
The half-hours a VM is found off count as measured at no load, so one that is switched off every night still collects its days. A day
without any load at all (off all day, or its hours of work never read) says nothing and is left out.
All three are read from the table, so a round without counters changes nothing; None = never measured (Proxmox, Nutanix, import)."""
import datetime as dt
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from ..cmdb.registry import chunks
from ..shared.bulk import insert_rows
from ..shared.text import percentile
from ..timeutil import VN_TZ, to_vn_date
from ..vcenter.perf import vm_key
from . import hold
from .models import VmCpuDay

WINDOW_DAYS = 30
MIN_SLOTS = 40

Loads = Dict[str, Dict[dt.date, Tuple[int, float, int]]]


def off_slots(off_days: float, now: dt.datetime) -> Dict[dt.date, Tuple[int, float, int]]:
    """The whole half-hours a VM spent off (at most the last day), in the shape of perf.day_loads."""
    half = dt.timedelta(minutes=30)
    local = now + VN_TZ.utcoffset(None)
    end = local.replace(minute=local.minute // 30 * 30, second=0, microsecond=0)
    out: Dict[dt.date, Tuple[int, float, int]] = {}
    while end - half >= local - dt.timedelta(days=min(off_days, 1.0)):
        end -= half
        out[end.date()] = (out.get(end.date(), (0,))[0] | 1 << (end.hour * 2 + end.minute // 30), 0.0, 0)
    return out


def figures(days: List[Tuple[int, float]]) -> Dict[str, Any]:
    """[(slots, busy %)] of one VM at its present vCPU count → the three figures."""
    days = [d for d in days if d[1] > 0]
    if not days:
        return {"cpuBusyPct": None, "cpuPeakPct": None, "cpuDays": None}
    busy = [b for _, b in days]
    return {"cpuBusyPct": percentile(busy, 90), "cpuPeakPct": max(busy), "cpuDays": sum(1 for s, _ in days if s.bit_count() >= MIN_SLOTS)}


def update(db: Session, vcenter_key: str, vm_rows: List[Dict[str, Any]], loads: Loads, now: dt.datetime,
           held: Optional[Dict[str, int]] = None) -> None:
    """Merge the loads just read and set the figures on every VM row. Reading the same hour twice changes nothing (max of max).
    A VM whose vCPU count changed starts again: its old percentages are of another size.
    held: what holds a VM back now (hold.now_held), marked on its latest day. Sets heldDays, the marks of the last hold.DAYS days. Caller commits."""
    T = VmCpuDay
    since = to_vn_date(now) - dt.timedelta(days=WINDOW_DAYS - 1)
    db.query(T).filter(T.vcenter_key == vcenter_key, T.day < since).delete(synchronize_session=False)
    stored: Dict[str, Dict[dt.date, Tuple[int, int, int, float, int, int]]] = {}
    for rid, key, day, vcpu, slots, busy, hot, mark in (db.query(T.id, T.vm_key, T.day, T.vcpu, T.slots, T.busy_pct, T.hot_slots, T.held)
                                                        .filter(T.vcenter_key == vcenter_key, T.day >= since)):
        stored.setdefault(key, {})[day] = (rid, vcpu, slots, busy, hot or 0, mark or 0)
    new, changed, stale, seen = [], [], [], set()
    for v in vm_rows:
        key, vcpu = vm_key(v), int(v.get("vcpu") or 0)
        if not vcpu or key in seen:                      # 0 = configuration not readable now; a second VM of that name: not measured
            continue
        seen.add(key)
        have = stored.get(key, {})
        resized = [r[0] for r in have.values() if r[1] != vcpu]
        if resized:                                      # drop, not skip: a cut that was taken back must not revive the old proposal
            stale += resized
            have = {d: r for d, r in have.items() if r[1] == vcpu}
        days = {d: r[2:] for d, r in have.items()}
        load = loads.get(key, {})
        if any(r[1] > 0 for r in days.values()) and not v.get("isPoweredOn", True) and v.get("powerOffDays"):
            load = off_slots(v["powerOffDays"], now)
        last = max(load, default=None)
        for day, (slots, busy, hot, *mark) in load.items():           # mark: a demo VM brings its own past
            if day < since:
                continue
            old = days.get(day)
            mark = (mark[0] if mark else 0) | ((held or {}).get(key, 0) if day == last else 0)
            days[day] = got = (old[0] | slots, max(old[1], busy), old[2] | hot, old[3] | mark) if old else (slots, busy, hot, mark)
            if got == old:
                continue
            row = {"slots": got[0], "busy_pct": got[1], "hot_slots": got[2], "held": got[3] or None}
            if day in have:
                changed.append({"id": have[day][0], **row})
            else:
                new.append({"vcenter_key": vcenter_key, "vm_key": key, "day": day, "vcpu": vcpu, **row})
        v.update(figures([d[:2] for d in days.values()]))
        v["heldDays"] = [d[3] for day, d in days.items() if d[3] and day > to_vn_date(now) - dt.timedelta(days=hold.DAYS)]
        if resized and not days:                         # measured again from here, not "never measured"
            v["cpuDays"] = 0
    for part in chunks(stale):
        db.query(T).filter(T.id.in_(part)).delete(synchronize_session=False)
    insert_rows(db, T, new)
    if changed:
        db.bulk_update_mappings(T, changed)
