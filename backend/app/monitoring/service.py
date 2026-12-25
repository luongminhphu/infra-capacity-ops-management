"""Zabbix block of the VM card: reads exactly the hosts the CI registry matched (attrs.zabbix), not the whole table.
Also the OS partition / RAM view per VM (one source for the card and the Inbox source `guestdisk`)."""
import datetime as dt
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from ..cmdb.models import Ci
from ..cmdb.query import parse_attrs
from ..models import utcnow
from ..shared.levels import LEVEL_RANK, worst
from ..timeutil import to_iso_utc
from .devices import STALE_HOURS
from .models import ZbxHost, ZbxItemState

FREE_SKIP_GB = 50       # a partition with this much free space is fine unless a fill forecast says otherwise
FULL_DAYS = 30          # "full within" horizon of the forecast
GIB = 1024 ** 3


def needs_action(d) -> bool:
    """A partition that puts its VM in the Inbox: CẢNH BÁO or worse, or full within FULL_DAYS."""
    return d["level"] in ("crit", "bad") or (d["daysToFull"] is not None and d["daysToFull"] <= FULL_DAYS)


def fs_level(used_pct: Optional[float], total_bytes: Optional[float], slope_pct_day: Optional[float], trend_days: Optional[int],
             measured_at: Optional[dt.datetime], now: dt.datetime) -> Tuple[Optional[str], Optional[float], bool]:
    """(level | None, days to full | None, stale). Pure. D-GD5: >= 95 crit, >= 90 bad, >= 85 warn, full within FULL_DAYS warn."""
    if used_pct is None or measured_at is None:
        return None, None, False
    if now - measured_at > dt.timedelta(hours=STALE_HOURS):
        return None, None, True
    days = (100 - used_pct) / slope_pct_day if (trend_days or 0) >= 7 and slope_pct_day and slope_pct_day > 0 else None
    soon = days is not None and days <= FULL_DAYS
    if total_bytes and total_bytes * (100 - used_pct) / 100 / GIB >= FREE_SKIP_GB and not soon:
        return "ok", days, False
    for limit, level in ((95, "crit"), (90, "bad"), (85, "warn")):
        if used_pct >= limit:
            return level, days, False
    return ("warn" if soon else "ok"), days, False


def _fresh(r: ZbxItemState, now: dt.datetime) -> bool:
    """RAM numbers feed money: the sample is < STALE_HOURS old and the trend summary < 2 trend intervals old."""
    from ..config import get_settings
    trend_max = dt.timedelta(hours=2 * get_settings().zabbix_trend_hours)
    return bool(r.measured_at and now - r.measured_at <= dt.timedelta(hours=STALE_HOURS) and r.trend_at and now - r.trend_at <= trend_max)


def _entry(refs: List[Tuple[str, str]], high: bool, items: Dict[Tuple[str, str], List[ZbxItemState]], now: dt.datetime) -> Dict[str, Any]:
    disks, mem = [], None
    for ref in refs:
        for r in items.get(ref, ()):
            if r.kind == "fs":
                level, days, stale = fs_level(r.used_pct, r.total_bytes, r.slope_pct_day, r.trend_days, r.measured_at, now)
                if r.used_pct is None:
                    continue
                disks.append({"fs": r.fs, "usedPct": r.used_pct, "totalGB": round(r.total_bytes / GIB, 1) if r.total_bytes else None,
                              "daysToFull": round(days, 1) if days is not None else None, "level": level, "stale": stale,
                              "measuredAt": to_iso_utc(r.measured_at)})
            elif r.kind == "mem" and len(refs) == 1 and high and r.used_pct is not None and _fresh(r, now):   # D-GD6: one trusted host only
                mem = {"usedPct": r.used_pct, "peakPct": r.peak_pct, "totalGB": round(r.total_bytes / GIB, 1) if r.total_bytes else None,
                       "trendDays": r.trend_days}
    disks.sort(key=lambda d: (LEVEL_RANK.get(d["level"], 9), -d["usedPct"]))
    levels = [d["level"] for d in disks if d["level"]]
    return {"disks": disks, "memory": mem, "level": worst(*levels) if levels else None}


def _items(db: Session, refs: List[Tuple[str, str]]) -> Dict[Tuple[str, str], List[ZbxItemState]]:
    out: Dict[Tuple[str, str], List[ZbxItemState]] = {}
    if refs:
        want = set(refs)            # IN on the few source keys, host pairs filtered here (thousands of OR terms break SQLite)
        q = db.query(ZbxItemState).filter(ZbxItemState.source_key.in_({s for s, _ in want}))
        if len(want) <= 50:         # one VM card: read only its hosts
            q = q.filter(ZbxItemState.hostid.in_({i for _, i in want}))
        for r in q:
            if (r.source_key, r.hostid) in want:
                out.setdefault((r.source_key, r.hostid), []).append(r)
    return out


def vm_metrics(db: Session, now: Optional[dt.datetime] = None) -> Dict[Tuple[str, str], Dict[str, Any]]:
    """(vcenterKey, vm name) → partitions / RAM of the VMs matched to Zabbix hosts. Two queries for any number of VMs."""
    now = now or utcnow()
    cis = [(c.id, c.name, parse_attrs(c.attrs)) for c in db.query(Ci.id, Ci.name, Ci.attrs).filter(
        Ci.type == "vm", Ci.status == "active", Ci.attrs.like('%"zabbix"%'))]
    cis = [(i, n, a) for i, n, a in cis if (a.get("zabbix") or {}).get("hosts")]
    refs = [(h["source"], h["hostid"]) for _, _, a in cis for h in a["zabbix"]["hosts"]]
    items = _items(db, refs)
    out = {}
    for _, name, a in cis:
        z = a["zabbix"]
        e = _entry([(h["source"], h["hostid"]) for h in z["hosts"]], z.get("confidence") == "high", items, now)
        out[(a.get("vcenterKey") or "", name)] = {**e, "vcenterKey": a.get("vcenterKey") or "", "vm": name,
                                                  "confidence": z.get("confidence")}
    return out


def vm_block(db: Session, z: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    refs = [(h["source"], h["hostid"]) for h in (z or {}).get("hosts") or []]
    if not refs:
        return None
    rows = db.query(ZbxHost).filter(or_(*[and_(ZbxHost.source_key == s, ZbxHost.hostid == i) for s, i in refs])).order_by(ZbxHost.host).all()
    return {**_entry(refs, z.get("confidence") == "high", _items(db, refs), utcnow()), "monitored": bool(z.get("monitored")) and any(h.enabled for h in rows), "matchedBy": z.get("matchedBy") or [], "confidence": z.get("confidence"),
            "hosts": [{"host": h.host, "name": h.name, "enabled": bool(h.enabled), "maintenance": bool(h.maintenance),
                       "discovered": bool(h.discovered), "available": h.available} for h in rows]}
