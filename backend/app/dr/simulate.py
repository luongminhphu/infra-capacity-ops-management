"""Backup policy what-if (pure): the images a set of schedules writes for one VM and the restore points they leave.

A schedule (the form the page edits; `from_netbackup` converts a NetBackup schedule to it):
    {name, type FULL|INCR, cumulative, days [Mon = 0 … Sun = 6] | monthDay 1–31 | nth 1–5 + weekday, start "HH:MM", retentionDays}
`days` = every such weekday; `monthDay` = that day of each month; `nth` + `weekday` = e.g. the first Saturday of each month.
Times are the primary server's local time (Việt Nam). One image per day and start time: when several schedules open together, a
FULL wins over an INCR, then the longest retention (a monthly Full replaces that week's Full, as NetBackup does).
Sizes: Full = VM size; differential Incr = size × change rate; cumulative Incr = changes since the last Full (≤ size).
"""
import datetime as dt
import statistics
from typing import Any, Dict, List, Optional

from ..timeutil import VN_TZ, to_vn_date
from ..backup.schedule import parse_hhmm
from . import rules as R

GB_KB = 1024 ** 2
MAX_SCHEDULES = 10
MAX_SCENARIOS = 3
MAX_RETENTION_DAYS = 3660
CALENDAR_WEEKS = 6
_REPEAT = {"days": [], "monthDay": None, "nth": None, "weekday": None}     # how a schedule repeats; one of them is set


def _runs_on(s: Dict[str, Any], d: dt.date) -> bool:
    if s.get("monthDay"):
        return d.day == s["monthDay"]
    if s.get("nth"):
        return d.weekday() == s.get("weekday") and (d.day - 1) // 7 + 1 == s["nth"]
    return d.weekday() in (s.get("days") or [])


def _slots(schedules: List[Dict[str, Any]], d: dt.date) -> List[tuple]:
    """(start, schedule) that runs on day d, by start time: of the schedules opening together a FULL wins, then the longest retention."""
    slots: Dict[str, List[Dict[str, Any]]] = {}
    for s in schedules:
        if _runs_on(s, d):
            slots.setdefault(s["start"], []).append(s)
    return [(st, min(g, key=lambda s: (s["type"] != "FULL", -s["retentionDays"]))) for st, g in sorted(slots.items())]


def calendar_start(at: dt.datetime) -> dt.date:
    """Monday of the first of the CALENDAR_WEEKS weeks shown up to `at` (Việt Nam days)."""
    today = to_vn_date(at)
    return today - dt.timedelta(days=today.weekday() + 7 * (CALENDAR_WEEKS - 1))


def chain_since(at: dt.datetime) -> dt.datetime:
    """Start of the calendar (naive UTC): restore chains are listed for the points from here on."""
    return _utc(calendar_start(at), "00:00")


def _utc(d: dt.date, hhmm: str) -> dt.datetime:
    h, m = (int(x) for x in hhmm.split(":"))
    return dt.datetime(d.year, d.month, d.day, h, m, tzinfo=VN_TZ).astimezone(dt.timezone.utc).replace(tzinfo=None)


def images(schedules: List[Dict[str, Any]], size_gb: float, change_pct: float, at: dt.datetime, policy: str = "") -> List[Dict[str, Any]]:
    """Every image written from far enough back that the catalog at `at` (naive UTC) is steady, expired ones flagged."""
    horizon = max([365] + [s["retentionDays"] for s in schedules]) + 7 * CALENDAR_WEEKS
    today = to_vn_date(at)
    out: List[Dict[str, Any]] = []
    since_full = None
    for n in range(horizon, -1, -1):
        d = today - dt.timedelta(days=n)
        for start, s in _slots(schedules, d):
            t = _utc(d, start)
            if t >= at:
                continue
            out.append(_image(s, t, size_gb, change_pct, since_full, policy, at))
            if s["type"] == "FULL":
                since_full = t
    return out


def _image(s: Dict[str, Any], t: dt.datetime, size_gb: float, change_pct: float, since_full: Optional[dt.datetime], policy: str,
           at: dt.datetime) -> Dict[str, Any]:
    if s["type"] == "FULL":
        gb = size_gb
    elif s.get("cumulative") and since_full is not None:
        gb = min(size_gb, size_gb * change_pct / 100 * max(1, round((t - since_full).total_seconds() / 86400)))
    else:
        gb = size_gb * change_pct / 100
    exp = t + dt.timedelta(days=s["retentionDays"])
    return {"backupTime": t, "kind": s["type"], "cumulative": bool(s.get("cumulative")), "kbytes": round(gb * GB_KB),
            "policy": policy, "schedule": s["name"], "expiresAt": exp, "expired": exp <= at}


def calendar(points: List[Dict[str, Any]], ims: List[Dict[str, Any]], schedules: List[Dict[str, Any]], at: dt.datetime) -> List[Dict[str, Any]]:
    """Last CALENDAR_WEEKS weeks, Monday first, Việt Nam days: per day the runs (schedule, type, state ok | broken |
    expired | future). The catalog passes its points only (no expired images, no schedules → no future runs)."""
    today, start = to_vn_date(at), calendar_start(at)
    runs: Dict[dt.date, List[Dict[str, Any]]] = {}
    for p in points:
        runs.setdefault(to_vn_date(p["at"]), []).append({"at": p["at"], "schedule": p["schedule"], "kind": p["kind"],
                                                         "state": "ok" if p["restorable"] else "broken"})
    for i in ims:
        if i.get("expired"):
            runs.setdefault(to_vn_date(i["backupTime"]), []).append({"at": i["backupTime"], "schedule": i["schedule"], "kind": i["kind"],
                                                                     "state": "expired"})
    days = []
    for n in range(7 * CALENDAR_WEEKS):
        d = start + dt.timedelta(days=n)
        got = sorted(runs.get(d, []), key=lambda r: r["at"])
        if d >= today:                                  # what is still to run today and later
            done = {r["at"] for r in got}
            got += [{"at": _utc(d, st), "schedule": s["name"], "kind": s["type"], "state": "future"}
                    for st, s in _slots(schedules, d) if _utc(d, st) not in done]
        days.append({"date": d.isoformat(), "runs": got})
    return days


def stats(res: Dict[str, Any], at: dt.datetime) -> Dict[str, Any]:
    """Adds to a restore_points result what a restore can count on at `at`: points of the last 31 days, worst gap
    between them (RPO), oldest restorable point, broken chains, smallest read. Same for the catalog and a simulation."""
    ok = sorted(p["at"] for p in res["points"] if p["restorable"])
    recent = [t for t in ok if t >= at - dt.timedelta(days=31)]
    gaps = [(b - a).total_seconds() / 3600 for a, b in zip(recent, recent[1:])]
    res["summary"].update({
        "pointsLastMonth": len(recent), "oldestRestorable": ok[0] if ok else None,
        "broken": sum(1 for p in res["points"] if not p["restorable"]),
        "rpoHours": round(max(gaps + [(at - recent[-1]).total_seconds() / 3600]), 1) if recent else None,
        "minReadGB": min((p["readGB"] for p in res["points"] if p["restorable"]), default=None)})
    return res


def run(schedules: List[Dict[str, Any]], size_gb: float, change_pct: float, at: dt.datetime, policy: str = "") -> Dict[str, Any]:
    """Restore points of one VM under `schedules` at `at` + storage and network load once steady."""
    ims = images(schedules, size_gb, change_pct, at, policy)
    res = stats(R.restore_points(ims, chain_since=chain_since(at)), at)
    year = [i for i in ims if i["backupTime"] >= at - dt.timedelta(days=365)]
    res["summary"].update({
        "writtenPerYearGB": round(sum(i["kbytes"] for i in year) / GB_KB, 1),
        "fullsPerYear": sum(1 for i in year if i["kind"] == "FULL"), "incrementalsPerYear": sum(1 for i in year if i["kind"] == "INCR")})
    res["calendar"] = calendar(res["points"], ims, schedules, at)
    return res


def compare(body: Dict[str, Any], at: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """POST /api/dr/simulate: {sizeGB, changePct, scenarios: [{name, schedules}] (1–MAX_SCENARIOS)} → one run per scenario,
    all on the same VM size and change rate (the baseline of the VM's real backups, or what the user typed)."""
    at = (at or dt.datetime.utcnow()).replace(microsecond=0)
    try:
        size, change = float(body.get("sizeGB")), float(body.get("changePct"))
    except (TypeError, ValueError):
        raise ValueError("Nhập dung lượng VM (GB) và tỷ lệ thay đổi mỗi ngày (%).") from None
    if not (0 < size <= 1_000_000 and 0 <= change <= 100):
        raise ValueError("Dung lượng VM từ 0 đến 1.000.000 GB, tỷ lệ thay đổi từ 0 đến 100 %.")
    scen = body.get("scenarios")
    if not isinstance(scen, list) or not 1 <= len(scen) <= MAX_SCENARIOS:
        raise ValueError(f"So sánh từ 1 đến {MAX_SCENARIOS} policy.")
    out = []
    for n, sc in enumerate(scen, 1):
        name = str((sc or {}).get("name") or f"Policy {n}").strip()[:64]
        try:
            scheds = validate((sc or {}).get("schedules"))
        except ValueError as exc:
            raise ValueError(f"{name} — {exc}") from None
        out.append({"name": name, **run(scheds, size, change, at, name)})
    return {"at": at, "sizeGB": size, "changePct": change, "scenarios": out}


# ---------------------------------------------------------------- input
def validate(raw: Any) -> List[Dict[str, Any]]:
    """Schedules from the page → clean form. Raises ValueError with a Vietnamese sentence."""
    if not isinstance(raw, list) or not raw:
        raise ValueError("Policy cần ít nhất một schedule.")
    if len(raw) > MAX_SCHEDULES:
        raise ValueError(f"Tối đa {MAX_SCHEDULES} schedule mỗi policy.")
    out = []
    for i, s in enumerate(raw, 1):
        if not isinstance(s, dict):
            raise ValueError(f"Schedule {i} không hợp lệ.")
        name = str(s.get("name") or "").strip()[:64] or f"schedule-{i}"
        typ = str(s.get("type") or "").upper()
        if typ not in ("FULL", "INCR"):
            raise ValueError(f"{name}: loại phải là Full hoặc Incremental.")
        start = parse_hhmm(s.get("start"))
        if not start:
            raise ValueError(f"{name}: giờ bắt đầu theo dạng HH:MM.")
        try:
            ret = int(s.get("retentionDays"))
        except (TypeError, ValueError):
            ret = 0
        if not 1 <= ret <= MAX_RETENTION_DAYS:
            raise ValueError(f"{name}: thời gian giữ từ 1 đến {MAX_RETENTION_DAYS} ngày.")
        clean = {"name": name, "type": typ, "cumulative": typ == "INCR" and bool(s.get("cumulative")), "start": start,
                 "retentionDays": ret, **_REPEAT}
        md, nth = s.get("monthDay"), s.get("nth")
        if md not in (None, ""):
            if not (isinstance(md, int) and 1 <= md <= 31):
                raise ValueError(f"{name}: ngày trong tháng từ 1 đến 31.")
            clean["monthDay"] = md
        elif nth not in (None, ""):
            if not (isinstance(nth, int) and 1 <= nth <= 5 and isinstance(s.get("weekday"), int) and 0 <= s["weekday"] <= 6):
                raise ValueError(f"{name}: chọn tuần (1–5) và thứ trong tháng.")
            clean.update(nth=nth, weekday=s["weekday"])
        else:
            days = s.get("days")
            if not (isinstance(days, list) and days and all(isinstance(d, int) and 0 <= d <= 6 for d in days)):
                raise ValueError(f"{name}: chọn ít nhất một ngày chạy.")
            clean["days"] = sorted(set(days))
        out.append(clean)
    return out


def from_netbackup(schedules: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """NetBackup schedules (backup.client.parse_schedule) → schedule form. A schedule this model cannot express
    (no window, no calendar day) is left out."""
    from ..backup.client import is_cumulative
    from ..backup.schedule import retention_days
    out = []
    for s in schedules or []:
        if s.get("type") not in ("FULL", "INCR"):
            continue
        wins = s.get("windows") or []
        start = min((w["startMin"] for w in wins), default=20 * 60)
        base = {"name": s.get("name") or s["type"], "type": s["type"], "cumulative": is_cumulative(s.get("backupType")),
                "start": f"{start // 60:02d}:{start % 60:02d}", "retentionDays": int(round(retention_days(s.get("retention")) or 14)),
                **_REPEAT}
        weeks = [tuple(w) for w in s.get("calendarWeeks") or []]
        if s.get("kind") == "Calendar":
            if s.get("monthDays"):
                base["monthDay"] = s["monthDays"][0]
            elif weeks and len({w for w, _ in weeks}) < 4:      # e.g. only week 1 → the first <day> of the month
                base.update(nth=weeks[0][0], weekday=weeks[0][1])
            elif s.get("calendarDays"):
                base["days"] = list(s["calendarDays"])
            else:
                continue
        else:
            days = sorted({w["day"] for w in wins})
            if not days:
                continue
            freq = s.get("frequencySec") or 86400
            if freq >= 27 * 86400:
                base.update(nth=1, weekday=days[0])
            else:
                base["days"] = days if freq < 6 * 86400 else days[:1]
        out.append(base)
    return out


def baseline(images: List[Dict[str, Any]], vm_used_gb: Optional[float] = None) -> Optional[Dict[str, Any]]:
    """Size + daily change rate of one VM from its real backups (catalog images or backup jobs: {backupTime, kind,
    cumulative, kbytes}). Full = the newest Full; change = median of the Incrementals as % of the Full before them
    (a cumulative one divided by its days since that Full). No Full → the VM's used disk, change unknown (None)."""
    seq = sorted((i for i in images if i.get("kbytes")), key=lambda i: i["backupTime"])
    fulls = [i for i in seq if i["kind"] == "FULL"]
    rates, last_full = [], None
    for im in seq:
        if im["kind"] == "FULL":
            last_full = im
        elif im["kind"] == "INCR" and last_full:
            days = max(1, round((im["backupTime"] - last_full["backupTime"]).total_seconds() / 86400)) if im.get("cumulative") else 1
            rates.append(im["kbytes"] / last_full["kbytes"] * 100 / days)
    if fulls:
        size, source = fulls[-1]["kbytes"] / GB_KB, "full"
    elif vm_used_gb:
        size, source = float(vm_used_gb), "vm"
    else:
        return None
    change = statistics.median(rates) if rates else None
    return {"sizeGB": round(size, 1), "sizeSource": source, "changePct": round(change, 2) if change is not None else None,
            "samples": len(rates), "fullAt": fulls[-1]["backupTime"] if fulls else None}
