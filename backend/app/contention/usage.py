"""CPU load of each VM over 30 days, for right-sizing (capacity.right_vcpu). One quickStats reading says nothing about a VM that
works by day, or for one hour a night, so every sync adds the last hour (vcenter/perf.py) to one row per VM and Vietnam day.

  cpuBusyPct  p90 (nearest rank) over the days of each day's busiest half-hour: a job that moves around the clock still counts
  cpuPeakPct  the busiest half-hour of all: month-end work is a floor for the new size
  cpuDays     days with at least MIN_SLOTS of the 48 half-hours measured; polling less often than hourly never gets there
All three are read from the table, so a round without counters changes nothing; None = never measured (Proxmox, Nutanix, import)."""
import datetime as dt
from typing import Any, Dict, List, Tuple

from sqlalchemy.orm import Session

from ..cmdb.registry import chunks
from ..shared.bulk import insert_rows
from ..shared.text import percentile
from ..timeutil import to_vn_date
from ..vcenter.perf import vm_key
from .models import VmCpuDay

WINDOW_DAYS = 30
MIN_SLOTS = 40

Loads = Dict[str, Dict[dt.date, Tuple[int, float]]]


def figures(days: List[Tuple[int, float]]) -> Dict[str, Any]:
    """[(slots, busy %)] of one VM at its present vCPU count → the three figures."""
    if not days:
        return {"cpuBusyPct": None, "cpuPeakPct": None, "cpuDays": None}
    busy = [b for _, b in days]
    return {"cpuBusyPct": percentile(busy, 90), "cpuPeakPct": max(busy), "cpuDays": sum(1 for s, _ in days if s.bit_count() >= MIN_SLOTS)}


def update(db: Session, vcenter_key: str, vm_rows: List[Dict[str, Any]], loads: Loads, now: dt.datetime) -> None:
    """Merge the loads just read and set the figures on every VM row. Reading the same hour twice changes nothing (max of max).
    A VM whose vCPU count changed starts again: its old percentages are of another size. Caller commits."""
    T = VmCpuDay
    since = to_vn_date(now) - dt.timedelta(days=WINDOW_DAYS - 1)
    db.query(T).filter(T.vcenter_key == vcenter_key, T.day < since).delete(synchronize_session=False)
    stored: Dict[str, Dict[dt.date, Tuple[int, int, int, float]]] = {}
    for rid, key, day, vcpu, slots, busy in (db.query(T.id, T.vm_key, T.day, T.vcpu, T.slots, T.busy_pct)
                                             .filter(T.vcenter_key == vcenter_key, T.day >= since)):
        stored.setdefault(key, {})[day] = (rid, vcpu, slots, busy)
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
        days = {d: (s, b) for d, (_id, _c, s, b) in have.items()}
        for day, (slots, busy) in loads.get(key, {}).items():
            if day < since:
                continue
            old = days.get(day)
            days[day] = got = (old[0] | slots, max(old[1], busy)) if old else (slots, busy)
            if got == old:
                continue
            row = {"slots": got[0], "busy_pct": got[1]}
            if day in have:
                changed.append({"id": have[day][0], **row})
            else:
                new.append({"vcenter_key": vcenter_key, "vm_key": key, "day": day, "vcpu": vcpu, **row})
        v.update(figures(list(days.values())))
        if resized and not days:                         # measured again from here, not "never measured"
            v["cpuDays"] = 0
    for part in chunks(stale):
        db.query(T).filter(T.id.in_(part)).delete(synchronize_session=False)
    insert_rows(db, T, new)
    if changed:
        db.bulk_update_mappings(T, changed)
