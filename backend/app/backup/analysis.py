"""Backup status analysis — the operations criteria of the module.

Pure functions over plain dicts (``analyze``) plus a loader (``build_report``)
that reads the database. Criteria, all thresholds configurable
(``BackupThresholds``, stored in app_settings with the ``backup_`` prefix):

1. Job success rate      completed backup jobs in the period, counted on *leaf*
                         jobs (a parent/discovery job is not counted twice with
                         its children); status 0 = success, 1 = partial
                         (counted as successful but reported), ≥ 2 = failed.
2. RPO per client        hours since the last successful backup (status 0/1)
                         vs. the RPO target; consecutive failures.
3. Failure causes        status codes grouped by who must act (client/network,
                         data, storage, snapshot, window, configuration).
4. Policy health         inactive policies, active policies that did not run,
                         failure rate per policy.
5. Storage               disk pool usage %, state, growth trend and days until
                         the high-water mark.
6. Running / queued      jobs running or queued longer than the limits.
7. Backup window         night jobs finishing after the window end hour.
8. Copies (DR)           duplication / replication success.
9. VM coverage           VMs in the vCenter inventory with no successful backup
                         (matched by VM name, guest host name or IP).
"""
import datetime as dt
import re
import json
import math
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, fields
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from .. import metrics
from ..shared.lru import LruCache
from ..timeutil import VN_TZ, to_vn_date
from . import schedule as bs
from . import status_codes as sc
from .client import client_key, vm_client_keys

SEV_ORDER = {"critical": 0, "warning": 1, "info": 2}
LOOKBACK_DAYS = 35  # history read for "last successful backup"


@dataclass
class BackupThresholds:
    success_target_pct: float = 95.0
    success_crit_pct: float = 85.0
    rpo_hours: float = 26.0
    rpo_crit_hours: float = 72.0
    consecutive_fail: int = 2
    long_running_hours: float = 12.0
    queued_hours: float = 4.0
    storage_warn_pct: float = 80.0
    storage_crit_pct: float = 90.0
    storage_days_warn: int = 30
    window_end_hour: int = 7
    coverage_days: int = 7
    coverage_exclude: str = "vCLS,template,tmpl"
    schedule_grace_minutes: int = 120
    backup_day_cutoff_hour: int = 12
    schedule_mode: str = "netbackup"
    fixed_window_start: str = "20:00"
    fixed_window_end: str = "04:00"
    rpo_by_criticality: str = "24,24,48,168"     # RPO hours of the system criticality 1..4 (G9d); a VM of no system keeps rpo_hours


# (key, label, unit, hint). Labels stay short so a row of fields lines up; the explanation goes in the hint
# shown under the field (ui-ux-pro-max: input-labels + input-helper-text).
THRESHOLD_META = [
    ("success_target_pct", "Tỷ lệ thành công mục tiêu", "%", ""),
    ("success_crit_pct", "Tỷ lệ thành công nghiêm trọng", "%", "Dưới mức này là nghiêm trọng."),
    ("rpo_hours", "RPO mục tiêu", "giờ", "Tối đa từ bản backup thành công gần nhất."),
    ("rpo_crit_hours", "RPO nghiêm trọng", "giờ", "Quá mức này là nghiêm trọng."),
    ("consecutive_fail", "Lỗi liên tiếp nghiêm trọng", "lần", ""),
    ("long_running_hours", "Job chạy quá lâu", "giờ", ""),
    ("queued_hours", "Job chờ quá lâu", "giờ", "Job ở trạng thái queued."),
    ("storage_warn_pct", "Disk pool cảnh báo", "%", ""),
    ("storage_crit_pct", "Disk pool nghiêm trọng", "%", ""),
    ("storage_days_warn", "Disk pool sắp đầy", "ngày", "Cảnh báo khi dự kiến đầy trong số ngày này."),
    ("window_end_hour", "Kết thúc cửa sổ đêm", "giờ", "Giờ Việt Nam."),
    ("coverage_days", "Hạn độ phủ VM", "ngày", "VM có backup nếu thành công trong số ngày này."),
    ("coverage_exclude", "Bỏ qua VM có tên chứa", "", "Phân cách bằng dấu phẩy."),
    ("schedule_grace_minutes", "Ân hạn lịch backup", "phút", "Sau giờ kết thúc cửa sổ trong lịch."),
    ("backup_day_cutoff_hour", "Mốc tính ngày backup", "giờ", "Job bắt đầu trước giờ này thuộc đêm hôm trước."),
    ("schedule_mode", "Nguồn lịch kiểm tra", "", "Lịch của policy NetBackup: đọc schedule của policy (không có thì dùng khung cố định). Khung cố định: một khung giờ cho mọi policy."),
    ("fixed_window_start", "Khung cố định — bắt đầu", "", "Dạng HH:MM."),
    ("fixed_window_end", "Khung cố định — kết thúc", "", "Dạng HH:MM; nhỏ hơn giờ bắt đầu là sáng hôm sau."),
    ("rpo_by_criticality", "RPO theo mức quan trọng", "giờ", "Mức 1, 2, 3, 4 của hệ thống, phân cách dấu phẩy; VM chưa thuộc hệ thống dùng RPO mục tiêu."),
]


# Accepted range of each numeric threshold, checked on save (stored values are read as they are).
THRESHOLD_LIMITS = {
    "success_target_pct": (1, 100), "success_crit_pct": (0, 100), "rpo_hours": (1, 2160), "rpo_crit_hours": (1, 8760),
    "consecutive_fail": (1, 100), "long_running_hours": (0, 8760), "queued_hours": (0, 8760), "storage_warn_pct": (1, 100),
    "storage_crit_pct": (1, 100), "storage_days_warn": (0, 3650), "window_end_hour": (0, 23), "coverage_days": (1, 365),
    "schedule_grace_minutes": (0, 1440), "backup_day_cutoff_hour": (0, 23),
}
# (low, high, message): low must not exceed high.
THRESHOLD_ORDER = [
    ("success_crit_pct", "success_target_pct", "Tỷ lệ nghiêm trọng phải ≤ tỷ lệ mục tiêu"),
    ("rpo_hours", "rpo_crit_hours", "RPO mục tiêu phải ≤ RPO nghiêm trọng"),
    ("storage_warn_pct", "storage_crit_pct", "Mức cảnh báo disk pool phải ≤ mức nghiêm trọng"),
]


def check_thresholds(th: BackupThresholds, sent: Iterable[str] = ()) -> Optional[Tuple[str, str]]:
    """(field, message) of the first value out of range or out of order in the merged thresholds, else None."""
    sent = set(sent)
    for key, (lo, hi) in THRESHOLD_LIMITS.items():
        if not lo <= getattr(th, key) <= hi:
            return key, f"{next(m[1] for m in THRESHOLD_META if m[0] == key)}: từ {lo} đến {hi}."
    for low, high, msg in THRESHOLD_ORDER:
        a, b = getattr(th, low), getattr(th, high)
        if a > b:
            field = low if low in sent and high not in sent else high
            return field, f"{msg} ({a:g} > {b:g})."
    if len(str(th.coverage_exclude or "")) > 255:       # the column keeps 255: a name cut in half would exclude other VMs
        return "coverage_exclude", "Danh sách loại trừ dài quá 255 ký tự. Rút gọn bằng phần tên chung, ví dụ “tmp-”."
    parts = str(th.rpo_by_criticality).split(",")
    try:
        ok = len(parts) == 4 and all(1 <= float(p) <= 2160 for p in parts)
    except ValueError:
        ok = False
    return None if ok else ("rpo_by_criticality", "RPO theo mức quan trọng: 4 số từ 1 đến 2160 giờ, cách nhau dấu phẩy.")


def thresholds_from(overrides: Dict[str, Any]) -> BackupThresholds:
    th = BackupThresholds()
    for f in fields(BackupThresholds):
        raw = overrides.get("backup_" + f.name)
        if raw is None:
            continue
        cur = getattr(th, f.name)
        try:
            val = str(raw) if isinstance(cur, str) else (int(float(raw)) if isinstance(cur, int) else float(raw))
        except (TypeError, ValueError):
            continue
        setattr(th, f.name, val)
    return th


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------
def _tb(kb: Optional[float]) -> float:
    return (kb or 0) / 1024 ** 3


def _hours(a: Optional[dt.datetime], b: Optional[dt.datetime]) -> Optional[float]:
    if not a or not b:
        return None
    return (b - a).total_seconds() / 3600.0


def _vn(t: Optional[dt.datetime]) -> Optional[dt.datetime]:
    return t.replace(tzinfo=dt.timezone.utc).astimezone(VN_TZ) if t else None


def _pct(a: float, b: float) -> Optional[float]:
    return round(a * 100.0 / b, 1) if b else None


def _retention_vi(text: Optional[str]) -> str:
    """'5 weeks' → 'giữ 5 tuần' (the stored value stays as NetBackup sends it: schedule.retention_days parses it)."""
    if not text:
        return "—"
    return "giữ " + re.sub(r"\b(day|week|month|year)s?\b", lambda m: {"day": "ngày", "week": "tuần", "month": "tháng", "year": "năm"}[m[1]], text)


def _finding(sev: str, area: str, entity: str, title: str, detail: str, action: str) -> Dict[str, Any]:
    """An optional "key" added by the caller = the object's stable identity, when the title carries a number that changes (days, %)."""
    return {"severity": sev, "area": area, "entity": entity, "title": title, "detail": detail, "action": action}


def _leaf_jobs(jobs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    parents = {(j["nbuKey"], j["parentJobId"]) for j in jobs if j.get("parentJobId")}
    return [j for j in jobs if (j["nbuKey"], j["jobId"]) not in parents]


# ---------------------------------------------------------------------------
# analysis
# ---------------------------------------------------------------------------
def storage_level(pct: Optional[float], days_to_full: Optional[float], state: Optional[str], th: BackupThresholds,
                  basis: str = "", hwm: Optional[float] = None) -> Tuple[str, Optional[str]]:
    """(level, reason) of a disk pool: the worse of the level by % used and the level by days to the high-water mark (`basis` = how
    the days were estimated, e.g. "theo catalog"; `hwm` = the pool's high-water mark, named once it is reached); shared with the NAS offload what-if. reason None = AN TOÀN."""
    if state == "DOWN":
        return "crit", "pool DOWN"
    days = ("" if days_to_full is None else f"đã chạm ngưỡng dừng ghi{f' {_fmt(hwm, 0)}%' if hwm else ''}" if days_to_full <= 0
            else f"chạm ngưỡng dừng ghi sau {max(1, round(days_to_full))} ngày{' ' + basis if basis else ''}")
    for lv, pct_lim, day_lim in (("crit", th.storage_crit_pct, th.storage_days_warn / 2), ("warn", th.storage_warn_pct, th.storage_days_warn)):
        hit = [t for t in ((f"đã dùng {_fmt(pct, 0)}%" if pct is not None and pct >= pct_lim else ""),
                           (days if days_to_full is not None and days_to_full < day_lim else "")) if t]
        if hit:
            return lv, "; ".join(hit)
    return "ok", None


FILL_HORIZON_DAYS = 3 * 365
DEFAULT_HWM_PCT = 98.0   # a pool without its own high-water mark (also used by diagnose.py)


def fill_eta(used: Optional[float], total: Optional[float], hwm_pct: Optional[float], per_day: Optional[float], now: dt.datetime,
             source: Optional[str] = None) -> Dict[str, Any]:
    """When a pool (TB) reaches its high-water mark and 100 % at `per_day` TB / day: days + Vietnam date of each, beyond 3 years = None
    with a note. `source` "history" (pool usage trend) / "catalog" (written in the last 30 days, low confidence); no rate = reason in `note`."""
    out: Dict[str, Any] = {"perDayTB": None if per_day is None else round(per_day, 3), "source": source if per_day is not None else None,
                           "confidence": {"history": "cao", "catalog": "thấp"}.get(source) if per_day is not None else None,
                           "daysToHwm": None, "dateHwm": None, "daysToFull": None, "dateFull": None, "note": None}
    if per_day is None or used is None or not total:
        out["note"] = "Chưa đủ dữ liệu để ước tính"
    elif per_day <= 0:
        out["note"] = "Không tăng (ổn định / đang giảm)"
    else:
        hwm = total * (hwm_pct or DEFAULT_HWM_PCT) / 100.0
        for lim, k_d, k_date in ((hwm, "daysToHwm", "dateHwm"), (total, "daysToFull", "dateFull")):
            d = max(0.0, (lim - used) / per_day)
            if d <= FILL_HORIZON_DAYS:
                out[k_d], out[k_date] = max(round(d), int(d > 0)), to_vn_date(now + dt.timedelta(days=d)).isoformat()
        if out["daysToFull"] is None:
            out["note"] = "Không đầy trong 3 năm"
    return out


def fill_label(f: Optional[Dict[str, Any]], which: str = "Hwm") -> str:
    """Text of one `fill_eta` horizon (which = "Hwm" / "Full"): "40 ngày (14/01/2027)", else the note; "theo catalog" when the rate comes from it."""
    if not f:
        return "—"
    d = f.get("daysTo" + which)
    if d is None:
        return f.get("note") or "—"
    return f"{d} ngày ({'/'.join(reversed(f['date' + which].split('-')))})" + (" · theo catalog" if f.get("source") == "catalog" else "")


def storage_table(storage: List[Dict[str, Any]], storage_history: List[Dict[str, Any]], th: BackupThresholds,
                  now: dt.datetime, catalog: Optional[Callable[[], Dict[Tuple[str, str], Tuple[float, float]]]] = None,
                  ) -> Tuple[List[Dict[str, Any]], Dict[Tuple[str, str], List[Tuple[dt.datetime, float, float]]]]:
    """Disk pool rows (TB, % used, 30-day trend, days to high-water, level, `fill` = ETA of high-water and 100 %) and the per-pool history.
    `catalog` (called at most once, only when a pool has no growing usage trend) = {(nbuKey, pool): (logic TB alive, logic TB written in
    the last 30 days)} (offload.catalog_growth): the fallback growth rate, the written logic x used / logic of the pool, over 30 days."""
    hist: Dict[Tuple[str, str], List[Tuple[dt.datetime, float, float]]] = defaultdict(list)
    for s in storage_history:
        if s.get("usedBytes") is not None and s.get("totalBytes"):
            hist[(s["nbuKey"], s["name"])].append((s["capturedAt"], s["usedBytes"], s["totalBytes"]))
    storage_rows, cat = [], None
    for s in storage:
        tot, used = s.get("totalBytes"), s.get("usedBytes")
        pct = _pct(used, tot) if tot and used is not None else None
        h = sorted(hist.get((s["nbuKey"], s["name"]), []))
        recent = [(t, u) for t, u, _ in h if t >= now - dt.timedelta(days=30)]
        hwm = (s.get("highWaterPct") or DEFAULT_HWM_PCT) / 100.0
        fc = metrics.linear_forecast(recent, tot * hwm) if tot and used is not None else None
        slope = fc["perDay"] if fc else None                  # bytes / day
        dtf = fc["daysToLimit"] if fc else None
        used_tb = used / 1024 ** 4 if used is not None else None
        per_day, source = (slope / 1024 ** 4, "history") if slope is not None and slope > 0 else (None, None)
        if per_day is None and catalog and used_tb:
            if cat is None:
                cat = catalog()
            alive, written = cat.get((s["nbuKey"], s["name"]), (0.0, 0.0))
            if alive:
                per_day, source = written / 30.0 * used_tb / alive, "catalog"
        if per_day is None and slope is not None:
            per_day, source = slope / 1024 ** 4, "history"
        fill = fill_eta(used_tb, tot / 1024 ** 4 if tot else None, s.get("highWaterPct"), per_day, now, source)
        # one level per pool: the worse of % used and the days to the high-water mark by the rate `fill` uses (trend or catalog)
        fd = fill["daysToHwm"]
        st, why = storage_level(pct, dtf if fd is None else fd if dtf is None else min(dtf, fd), s.get("state"), th,
                                "theo catalog" if fd is not None and (dtf is None or fd <= dtf) and source == "catalog" else "", s.get("highWaterPct"))
        storage_rows.append({
            "nbuKey": s["nbuKey"], "name": s["name"], "type": s.get("storageType"), "state": s.get("state"),
            "totalTB": round(tot / 1024 ** 4, 2) if tot else None, "usedTB": round(used / 1024 ** 4, 2) if used is not None else None,
            "freeTB": round((tot - used) / 1024 ** 4, 2) if tot and used is not None else None, "usedPct": pct,
            "highWaterPct": s.get("highWaterPct"), "growthTBPerDay": round(slope / 1024 ** 4, 3) if slope is not None else None,
            "daysToFull": round(dtf) if dtf is not None else None,        # to the high-water mark by the usage trend only; `fill` is the full picture
            "fill": fill, "status": st, "levelReason": why, "capturedAt": s.get("capturedAt"),
        })
    storage_rows.sort(key=lambda r: -(r["usedPct"] or 0))
    return storage_rows, hist


def analyze(jobs: List[Dict[str, Any]], policies: List[Dict[str, Any]], storage: List[Dict[str, Any]],
            storage_history: List[Dict[str, Any]], vms: Optional[List[Dict[str, Any]]], th: BackupThresholds,
            now: dt.datetime, days: int = 7, scope: Optional[List[Dict[str, Any]]] = None,
            schedules: Optional[List[Dict[str, Any]]] = None, client_rpo: Optional[Dict[str, Tuple[float, int]]] = None,
            catalog: Optional[Callable[[], Dict[Tuple[str, str], Tuple[float, float]]]] = None) -> Dict[str, Any]:
    """catalog: lazy fallback growth of pools without a usage trend (`storage_table`). client_rpo: backup client key → (RPO hours, criticality) of its most critical system (G9d, dr/service.client_rpo).
    jobs: dicts with nbuKey, jobId, parentJobId, jobType, category, policyName, policyType, scheduleType,
    clientName, clientKey, state, status, startTime, endTime, elapsedSec, kbytes (≥ LOOKBACK_DAYS of history)."""
    start = now - dt.timedelta(days=days)
    day1 = now - dt.timedelta(hours=24)
    backup_all = _leaf_jobs([j for j in jobs if j["category"] == "backup"])
    backup = [j for j in backup_all if j["startTime"] and j["startTime"] >= start]
    done = [j for j in backup if j["status"] is not None]
    outcome = Counter(sc.outcome(j["status"]) for j in done)
    ok_n = outcome["success"] + outcome["partial"]
    rate = _pct(ok_n, len(done))
    done24 = [j for j in done if j["startTime"] >= day1]
    rate24 = _pct(sum(1 for j in done24 if (j["status"] or 0) <= 1), len(done24))
    data_tb = sum(_tb(j["kbytes"]) for j in done if (j["status"] or 0) <= 1)
    data24 = sum(_tb(j["kbytes"]) for j in done24 if (j["status"] or 0) <= 1)
    running = [j for j in backup_all if j["status"] is None and (j["startTime"] or now) >= now - dt.timedelta(days=7)]

    # -- backup schedule (SLA per system) ------------------------------------
    cutoff = th.backup_day_cutoff_hour
    sched = bs.evaluate(schedules or [], backup_all, policies, now, days, th.schedule_grace_minutes, cutoff, auto=True,
                        mode="fixed" if str(th.schedule_mode).strip().lower() == "fixed" else "netbackup",
                        fixed_start=th.fixed_window_start, fixed_end=th.fixed_window_end)
    covered: Dict[str, str] = sched["covered"]
    rule_rpo = {r["system"]: r["rpoHours"] for r in sched["rules"] if r.get("rpoHours")}
    night_pct = {r["system"]: r["compliancePct"] for r in sched["rules"]}
    policy_rpo = {p: rule_rpo[sysname] for p, sysname in covered.items() if sysname in rule_rpo}

    # -- daily trend (backup nights: a job before the cut-off hour belongs to the previous night)
    daily_map: Dict[str, Dict[str, float]] = {}
    night_groups: Dict[str, Counter] = defaultdict(Counter)      # failed jobs of a night by failure group
    today_night = bs.backup_day(now, cutoff)
    for d in range(days - 1, -1, -1):
        key = (today_night - dt.timedelta(days=d)).isoformat()
        daily_map[key] = {"success": 0, "partial": 0, "failed": 0, "tb": 0.0}
    for j in done:
        k = bs.backup_day(j["startTime"], cutoff).isoformat()
        if k in daily_map:
            o = sc.outcome(j["status"])
            daily_map[k][o] += 1
            if o == "failed":
                night_groups[k][sc.group_of(j["status"])] += 1
            else:
                daily_map[k]["tb"] += _tb(j["kbytes"])
    daily = [{"date": k, **{kk: (round(v, 2) if kk == "tb" else int(v)) for kk, v in d.items()},
              "byGroup": dict(night_groups[k])} for k, d in daily_map.items()]

    # -- failure causes ------------------------------------------------------
    failed = [j for j in done if (j["status"] or 0) > 1]
    code_n = Counter(j["status"] for j in failed)
    code_clients: Dict[int, set] = defaultdict(set)
    grp_n: Counter = Counter()
    grp_clients: Dict[str, set] = defaultdict(set)
    for j in failed:
        g = sc.group_of(j["status"])
        grp_n[g] += 1
        grp_clients[g].add(j["clientName"] or "?")
        code_clients[j["status"]].add(j["clientName"] or "?")
    top_codes = [{"code": c, "desc": sc.describe(c), "group": sc.GROUPS[sc.group_of(c)], "count": n,
                  "clients": sorted(code_clients[c])[:8], "clientCount": len(code_clients[c])} for c, n in code_n.most_common(12)]
    failure_groups = [{"group": g, "label": sc.GROUPS[g], "short": sc.GROUP_SHORT[g], "count": n, "clientCount": len(grp_clients[g]),
                       "action": sc.GROUP_ACTION[g]} for g, n in grp_n.most_common()]
    partial_clients = sorted({j["clientName"] for j in done if j["status"] == 1 and j["clientName"]})

    # -- policies (latest snapshot) -------------------------------------------
    pol_by_name = {(p["nbuKey"], p["name"]): p for p in policies}
    active_clients: Dict[str, List[str]] = defaultdict(list)  # client key → policy names
    for p in policies:
        if p.get("active"):
            for c in p.get("clients") or []:
                active_clients[client_key(c)].append(p["name"])

    # -- clients -------------------------------------------------------------
    by_client: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for j in backup_all:
        if j["clientKey"]:
            by_client[j["clientKey"]].append(j)
    for ck in active_clients:
        by_client.setdefault(ck, [])
    clients = []
    for ck, js in by_client.items():
        js_done = sorted([j for j in js if j["status"] is not None], key=lambda j: j["endTime"] or j["startTime"], reverse=True)
        last = js_done[0] if js_done else None
        last_ok = next((j for j in js_done if j["status"] <= 1), None)
        consec = 0
        for j in js_done:
            if j["status"] > 1:
                consec += 1
            else:
                break
        hrs = _hours(last_ok["endTime"] or last_ok["startTime"], now) if last_ok else None
        win = [j for j in js_done if j["startTime"] >= start]
        win_fail = sum(1 for j in win if j["status"] > 1)
        name = (last or (js[0] if js else None) or {}).get("clientName") or ck
        pols = sorted({j["policyName"] for j in js if j["policyName"]} | set(active_clients.get(ck, [])))
        # RPO follows the schedule of the client's system (daily ≈ 33 h, weekly ≈ 177 h); else the global target
        if client_rpo and ck in client_rpo:   # VM of a system: RPO of its criticality, not loosened or tightened by the schedule
            (rpo, crit_level), rpo_src = client_rpo[ck], "criticality"
            rpo_label = f"theo mức {crit_level}"
        else:
            crit_level, sched_rpo = None, [policy_rpo[p] for p in pols if p in policy_rpo]
            rpo, rpo_src, rpo_label = (min(sched_rpo), "schedule", "theo lịch") if sched_rpo else (th.rpo_hours, "global", "ngưỡng chung")
        rpo_crit = rpo + max(0.0, th.rpo_crit_hours - th.rpo_hours)
        if not js_done:
            status, label, note = "crit", "Không có job", "Có trong policy đang bật nhưng không có job backup nào trong 35 ngày."
        elif not last_ok:
            status, label, note = "crit", "Chưa backup được", f"Không có bản backup thành công trong {LOOKBACK_DAYS} ngày; lỗi gần nhất: {sc.describe(last['status'])}."
        elif consec >= th.consecutive_fail or (hrs or 0) > rpo_crit:
            status, label = "crit", ("Lỗi liên tiếp" if consec >= th.consecutive_fail else "Quá RPO")
            note = f"{consec} lần lỗi liên tiếp" if consec else ""
            note = (note + "; " if note else "") + f"bản backup thành công gần nhất cách đây {hrs:.0f} giờ."
        elif hrs > rpo:
            status, label, note = "warn", "Quá RPO", f"Bản backup thành công gần nhất cách đây {hrs:.0f} giờ (RPO {rpo:.0f} giờ {rpo_label})."
        elif last["status"] > 1:
            status, label, note = "warn", "Lỗi lần gần nhất", sc.describe(last["status"])
        elif last["status"] == 1:
            status, label, note = "warn", "Thành công một phần", "Có file không backup được ở lần gần nhất."
        else:
            status, label, note = "ok", "Đạt", ""
        clients.append({
            "client": name, "key": ck, "policies": pols, "policyTypes": sorted({j["policyType"] for j in js if j["policyType"]}),
            "lastJobAt": (last["endTime"] or last["startTime"]) if last else None, "lastStatus": last["status"] if last else None,
            "lastStatusText": sc.describe(last["status"]) if last else "—",
            "lastSuccessAt": (last_ok["endTime"] or last_ok["startTime"]) if last_ok else None,
            "hoursSinceSuccess": round(hrs, 1) if hrs is not None else None, "consecutiveFail": consec,
            "rpoHours": round(rpo, 1), "rpoSource": rpo_src, "rpoLabel": rpo_label, "criticality": crit_level, "system": next((covered[p] for p in pols if p in covered), None),
            "jobs": len(win), "failed": win_fail, "tb": round(sum(_tb(j["kbytes"]) for j in win if j["status"] <= 1), 3),
            "status": status, "statusLabel": label, "note": note,
        })
    clients.sort(key=lambda c: ({"crit": 0, "warn": 1, "ok": 2}[c["status"]], -(c["hoursSinceSuccess"] or 1e9), c["client"]))
    rpo_ok = sum(1 for c in clients if c["hoursSinceSuccess"] is not None and c["hoursSinceSuccess"] <= c["rpoHours"])

    # -- policy table --------------------------------------------------------
    pol_jobs: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    for j in backup:
        if j["policyName"]:
            pol_jobs[(j["nbuKey"], j["policyName"])].append(j)
    last_run: Dict[Tuple[str, str], dt.datetime] = {}
    for j in backup_all:
        k = (j["nbuKey"], j["policyName"])
        if j["startTime"] and (k not in last_run or j["startTime"] > last_run[k]):
            last_run[k] = j["startTime"]
    nights = lambda js: {bs.backup_day(j["startTime"], cutoff) for j in js}
    policy_rows = []
    for k in sorted(set(pol_by_name) | set(pol_jobs)):
        p = pol_by_name.get(k, {"nbuKey": k[0], "name": k[1], "policyType": None, "active": None, "clients": [], "schedules": []})
        js = [j for j in pol_jobs.get(k, []) if j["status"] is not None]
        f = sum(1 for j in js if j["status"] > 1)
        partial = sum(1 for j in js if j["status"] == 1)
        lr = last_run.get(k)
        n_clients = len(p.get("clients") or []) or len({j["clientKey"] for j in pol_jobs.get(k, []) if j["clientKey"]})
        freq = min([s.get("frequencySec") or 86400 for s in p.get("schedules") or []] or [86400])
        if p.get("active") is False:
            st, lbl = "na", "Không hoạt động"
        elif k[1] not in covered and (not lr or _hours(lr, now) > max(48.0, freq / 1800.0)):
            st, lbl = "crit", "Không chạy"   # policies under a schedule are checked night by night instead
        elif js and _pct(len(js) - f, len(js)) < th.success_crit_pct:
            st, lbl = "crit", "Lỗi nhiều"
        elif f:
            st, lbl = "warn", "Có lỗi"
        elif night_pct.get(covered.get(k[1])) == 0 and nights(js) == nights(j for j in js if j["status"] == 1) != set():
            st, lbl = "warn", "Không đêm nào đạt"      # jobs end "partial" every night: no failure, yet no good night either
        else:
            st, lbl = "ok", "Đạt"
        policy_rows.append({
            "nbuKey": k[0], "name": k[1], "policyType": p.get("policyType") or (pol_jobs.get(k) or [{}])[0].get("policyType"),
            "active": p.get("active"), "clients": n_clients, "storage": p.get("storage"),
            "schedules": ", ".join(f"{s.get('name')} ({_retention_vi(s.get('retention'))})" for s in p.get("schedules") or []),
            "lastRunAt": lr, "jobs": len(js), "failed": f, "partial": partial, "successRate": _pct(len(js) - f, len(js)), "status": st, "statusLabel": lbl,
        })
    policy_rows.sort(key=lambda r: ({"crit": 0, "warn": 1, "ok": 2, "na": 3}[r["status"]], r["name"]))

    # -- storage -------------------------------------------------------------
    storage_rows, hist = storage_table(storage, storage_history, th, now, catalog)
    trend_dates = sorted({_vn(t).strftime("%Y-%m-%d") for v in hist.values() for t, _, _ in v if t >= now - dt.timedelta(days=30)})
    trend_series = []
    for (k, name), pts in sorted(hist.items()):
        last_by_day: Dict[str, float] = {}
        for t, u, tot in sorted(pts):
            if t >= now - dt.timedelta(days=30):
                last_by_day[_vn(t).strftime("%Y-%m-%d")] = round(u * 100.0 / tot, 1)
        trend_series.append({"name": name, "nbuKey": k, "values": [last_by_day.get(d) for d in trend_dates]})

    # -- long running / queued -------------------------------------------------
    long_jobs = []
    for j in running:
        age = _hours(j["startTime"], now) or 0
        if j["state"] == "QUEUED" and age > th.queued_hours:
            long_jobs.append({**_job_brief(j), "ageHours": round(age, 1), "kind": "Chờ quá lâu"})
        elif j["state"] != "QUEUED" and age > th.long_running_hours:
            long_jobs.append({**_job_brief(j), "ageHours": round(age, 1), "kind": "Chạy quá lâu"})

    # -- backup window overrun -------------------------------------------------
    overrun = []
    for j in done:
        s, e = _vn(j["startTime"]), _vn(j["endTime"])
        if not e or j.get("policyName") in covered:   # scheduled policies: "late" per night in the schedule check
            continue
        night = s.hour >= 18 or s.hour < th.window_end_hour
        end_limit = (s if s.hour < th.window_end_hour else s + dt.timedelta(days=1)).replace(hour=th.window_end_hour, minute=0, second=0)
        if night and e > end_limit:
            overrun.append(j)

    # -- copies (duplication / replication) -----------------------------------
    copies = [j for j in jobs if j["category"] == "copy" and j["startTime"] and j["startTime"] >= start and j["status"] is not None]
    copy_failed = [j for j in copies if j["status"] > 1]

    # -- VM coverage -------------------------------------------------------------
    coverage = _coverage(vms, backup_all, policies, th, now, scope)

    # -- findings ------------------------------------------------------------------
    findings = []
    if rate is not None:
        if rate < th.success_crit_pct:
            findings.append(_finding("critical", "Job", "Toàn hệ thống", f"Tỷ lệ backup thành công {_fmt(rate)}% — dưới mức {_fmt(th.success_crit_pct, 0)}%",
                                     f"{len(failed)} / {len(done)} job lỗi trong {days} ngày.", "Xử lý theo nhóm nguyên nhân lỗi bên dưới, ưu tiên nhóm có nhiều client nhất."))
        elif rate < th.success_target_pct:
            findings.append(_finding("warning", "Job", "Toàn hệ thống", f"Tỷ lệ backup thành công {_fmt(rate)}% — chưa đạt mục tiêu {_fmt(th.success_target_pct, 0)}%",
                                     f"{len(failed)} / {len(done)} job lỗi trong {days} ngày.", "Xử lý các client lỗi lặp lại để đưa tỷ lệ về mục tiêu."))
    for c in clients:
        if c["status"] == "crit":
            findings.append(_finding("critical", "Client", c["client"], f"{c['client']}: {c['statusLabel'].lower()}", c["note"],
                                     sc.GROUP_ACTION[sc.group_of(c["lastStatus"])] if c["lastStatus"] and c["lastStatus"] > 1
                                     else "Kiểm tra lịch chạy và trạng thái client trong policy."))
    rpo_warn = [c for c in clients if c["status"] == "warn" and c["statusLabel"] == "Quá RPO"]
    if rpo_warn:
        findings.append(_finding("warning", "Client", f"{len(rpo_warn)} client", f"{len(rpo_warn)} client quá RPO mục tiêu",
                                 ", ".join(c["client"] for c in rpo_warn[:10]), "Kiểm tra lịch backup và chạy bù (manual backup) cho các client này."))
    if partial_clients:
        findings.append(_finding("warning", "Job", f"{len(partial_clients)} client", f"{len(partial_clients)} client có job thành công một phần (status 1)",
                                 ", ".join(partial_clients[:10]), "Rà soát file bị bỏ qua (file khoá, quyền truy cập, đường dẫn không tồn tại) trong log job."))
    for g in failure_groups[:3]:
        findings.append(_finding("warning" if g["count"] < 10 else "critical", "Nguyên nhân lỗi", g["label"],
                                 f"{g['count']} job lỗi do {g['label'].lower()} ({g['clientCount']} client)", "", g["action"]))
    for p in policy_rows:
        if p["status"] == "crit" and p["statusLabel"] == "Không chạy":
            findings.append(_finding("critical", "Policy", p["name"], f"Policy {p['name']} không chạy",
                                     "Policy đang bật nhưng không có job backup trong 48 giờ gần nhất.",
                                     "Kiểm tra lịch (schedule), cửa sổ backup và trạng thái frozen/suspended của policy."))
    inactive = [p for p in policy_rows if p["status"] == "na"]
    if inactive:
        findings.append(_finding("info", "Policy", f"{len(inactive)} policy", f"{len(inactive)} policy đang tắt (inactive)",
                                 ", ".join(p["name"] for p in inactive[:10]), "Xác nhận đây là chủ đích; gỡ policy không còn dùng để tránh hiểu nhầm về độ phủ."))
    for s in storage_rows:
        if s["status"] in ("crit", "warn"):
            fl = s["fill"]
            dtf = (f"; dự kiến chạm ngưỡng dừng ghi sau ~{max(1, fl['daysToHwm'])} ngày ({'/'.join(reversed(fl['dateHwm'].split('-')))}"
                   f"{', ước tính từ catalog' if fl['source'] == 'catalog' else ''})") if fl["daysToHwm"] else ""      # 0 = already there: levelReason says so
            what = "đang DOWN" if s["state"] == "DOWN" else f"đã dùng {_fmt(s['usedPct'], 0)}% — {s['levelReason']}"
            findings.append({"key": f"{s['nbuKey']}|{s['name']}", **_finding("critical" if s["status"] == "crit" else "warning", "Storage", s["name"],
                                     f"Disk pool {s['name']} {what}",
                                     f"Còn trống {_fmt(s['freeTB'], 2)} TB{dtf}.",
                                     "Rà soát retention, image hết hạn chưa dọn, chạy dọn dẹp (image cleanup) hoặc lập kế hoạch mở rộng dung lượng.")})
    for j in long_jobs[:10]:
        findings.append(_finding("warning", "Job", j["client"] or j["policy"], f"Job {j['jobId']} {j['kind'].lower()} ({j['ageHours']:.0f} giờ)",
                                 f"Policy {j['policy']}, trạng thái {j['state']}.", "Kiểm tra tài nguyên media server / storage unit và job đang giữ tài nguyên."))
    if overrun:
        cl = Counter(j["clientName"] for j in overrun)
        findings.append(_finding("info", "Cửa sổ backup", f"{len(overrun)} job", f"{len(overrun)} job đêm kết thúc sau {th.window_end_hour}:00",
                                 "Nhiều nhất: " + ", ".join(f"{c} ({n})" for c, n in cl.most_common(5)),
                                 "Dời lịch full, tăng luồng song song hoặc chuyển sang incremental forever / accelerator."))
    if copy_failed:
        findings.append(_finding("warning", "Bản sao DR", f"{len(copy_failed)} job", f"{len(copy_failed)} job nhân bản (duplication/replication) lỗi",
                                 f"Tỷ lệ thành công bản sao: {_fmt(_pct(len(copies) - len(copy_failed), len(copies)))}%.",
                                 "Kiểm tra SLP backlog (nbstlutil report) và kết nối tới storage đích."))
    if coverage.get("available"):
        if coverage["unprotected"]:
            findings.append(_finding("critical" if coverage["pct"] is not None and coverage["pct"] < 90 else "warning", "Độ phủ VM",
                                     f"{coverage['unprotected']} VM", f"{coverage['unprotected']} VM đang chạy chưa có trong backup",
                                     ", ".join(v["vm"] for v in coverage["unprotectedVms"][:10]),
                                     "Xác nhận với System Owner VM có cần backup; bổ sung vào query của VMware policy hoặc ghi nhận ngoại lệ."))
        if coverage["failing"]:
            findings.append(_finding("warning", "Độ phủ VM", f"{coverage['failing']} VM", f"{coverage['failing']} VM có job nhưng chưa backup thành công trong {th.coverage_days} ngày",
                                     ", ".join(v["vm"] for v in coverage["failingVms"][:10]), "Xem lỗi job snapshot / backup của từng VM."))
    for sev, sysname, title, detail, action in sched["findings"]:
        findings.append(_finding(sev, "Lịch backup", sysname, title, detail, action))
    if sched["configured"] and sched["unmappedPolicies"]:
        findings.append(_finding("info", "Lịch backup", f"{len(sched['unmappedPolicies'])} policy",
                                 f"{len(sched['unmappedPolicies'])} policy chưa thuộc lịch backup nào",
                                 ", ".join(sched["unmappedPolicies"][:10]),
                                 "Gán policy vào hệ thống tương ứng ở trang Lịch & tuân thủ, hoặc bỏ qua nếu không cần theo dõi lịch."))
    findings.sort(key=lambda f: SEV_ORDER[f["severity"]])
    counts = {k: sum(1 for f in findings if f["severity"] == k) for k in SEV_ORDER}
    readiness = "crit" if counts["critical"] else ("warn" if counts["warning"] else "ok")

    crit_clients = sum(1 for c in clients if c["status"] == "crit")
    worst_pool = storage_rows[0] if storage_rows else None
    kpis = {
        "jobs": len(done), "success": outcome["success"], "partial": outcome["partial"], "failed": outcome["failed"],
        "running": len(running), "successRate": rate, "successRate24h": rate24, "jobs24h": len(done24),
        "dataTB": round(data_tb, 2), "dataTB24h": round(data24, 2),
        "clients": len(clients), "clientsOk": sum(1 for c in clients if c["status"] == "ok"), "clientsCrit": crit_clients,
        "clientsWarn": sum(1 for c in clients if c["status"] == "warn"), "rpoCompliancePct": _pct(rpo_ok, len(clients)),
        "policies": len(policy_rows), "policiesActive": sum(1 for p in policy_rows if p["active"] is not False),
        "storageMaxPct": worst_pool["usedPct"] if worst_pool else None, "storageMaxName": worst_pool["name"] if worst_pool else None,
        "storageMaxLevel": worst_pool["status"] if worst_pool else None, "storageMaxReason": worst_pool["levelReason"] if worst_pool else None,
        "copyJobs": len(copies), "copyFailed": len(copy_failed), "copyRate": _pct(len(copies) - len(copy_failed), len(copies)),
        "coveragePct": coverage.get("pct"), "longJobs": len(long_jobs), "windowOverrun": len(overrun),
        "scheduleCompliancePct": sched["compliancePct"], "scheduleNights": sched["evaluated"],
        "avgDurationMin": round(sum(j["elapsedSec"] or 0 for j in done) / len(done) / 60, 1) if done else None,
    }
    return {
        "period": {"days": days, "from": start, "to": now},
        "thresholds": asdict(th),
        "kpis": kpis, "daily": daily, "failureGroups": failure_groups, "topCodes": top_codes,
        "clients": clients, "policies": policy_rows, "storage": storage_rows,
        "storageTrend": {"dates": trend_dates, "series": trend_series},
        "longJobs": long_jobs, "coverage": coverage, "schedule": {k: v for k, v in sched.items() if k != "findings"},
        "sizeStats": size_stats(backup, vms),
        "findings": findings, "findingCounts": counts,
        "readiness": readiness, "headline": _headline(kpis, th, coverage, days), "verdict": verdict(findings, readiness),
        "failedJobs": [_job_brief(j) for j in sorted(failed, key=lambda j: j["startTime"], reverse=True)[:500]],
    }


def _job_brief(j: Dict[str, Any]) -> Dict[str, Any]:
    return {"nbuKey": j["nbuKey"], "jobId": j["jobId"], "jobType": j["jobType"], "policy": j["policyName"], "schedule": sc.schedule_label(j.get("scheduleType")),
            "client": j["clientName"], "state": j["state"], "status": j["status"], "statusText": sc.describe(j["status"]),
            "group": sc.GROUPS[sc.group_of(j["status"])] if j["status"] and j["status"] > 1 else "",
            "startTime": j["startTime"], "endTime": j["endTime"], "elapsedSec": j["elapsedSec"],
            "gb": round((j["kbytes"] or 0) / 1024 ** 2, 2)}


def in_scope(vm: Dict[str, Any], rules: Optional[List[Dict[str, Any]]]) -> bool:
    """Backup scope: the systems that must be backed up (e.g. production only).
    No rules = every VM is in scope. A rule names a vCenter, optionally a cluster and a host;
    a VM is in scope when any rule matches it."""
    if not rules:
        return True
    vc = vm.get("vcenterKey") or "import"
    for r in rules:
        if (r.get("vcenterKey") or "import") != vc:
            continue
        if r.get("cluster") and r["cluster"] != vm.get("cluster"):
            continue
        if r.get("host") and r["host"] != vm.get("host"):
            continue
        return True
    return False


def scope_label(rules: Optional[List[Dict[str, Any]]], limit: int = 6) -> str:
    if not rules:
        return "Toàn bộ hệ thống trong inventory vCenter"
    parts = []
    for r in rules:
        p = r.get("vcenterKey") or "import"
        if r.get("cluster"):
            p += " / " + r["cluster"]
        if r.get("host"):
            p += " / " + r["host"]
        parts.append(p)
    more = f" và {len(parts) - limit} mục khác" if len(parts) > limit else ""
    return "; ".join(parts[:limit]) + more


SIZE_TOP_MAX = 50   # rows returned per ranking; the page shows top 10 / 20 / 50


def _gb(kb: Optional[float]) -> float:
    return (kb or 0) / 1024 ** 2


def size_stats(backup: List[Dict[str, Any]], vms: Optional[List[Dict[str, Any]]], top: int = SIZE_TOP_MAX) -> Dict[str, Any]:
    """Data-size statistics per backup client over the period (successful leaf backup jobs, status 0 / 1).

    - sizeGB: size of the client's most recent successful FULL job — the best estimate of how much data the
      server holds for backup. No full in the period → the largest successful job, flagged sizeBasis = "job".
    - totalGB: everything backed up for the client in the period (full + incremental …).
    - largestJob: the biggest single job (GB, schedule, start).
    - vmDiskUsedGB / vmDiskProvGB: the matching vCenter VM (by name, guest hostname or IP), when there is one.
    Returns both rankings (bySize, byTotal) and totals for the share of the top 10."""
    per: Dict[str, Dict[str, Any]] = {}
    for j in backup:
        if j["status"] is None or j["status"] > 1 or not j["clientKey"]:
            continue
        c = per.setdefault(j["clientKey"], {"client": j["clientName"] or j["clientKey"], "jobs": 0, "totalKB": 0.0,
                                            "full": None, "largest": None, "policies": set()})
        kb = float(j["kbytes"] or 0)
        c["jobs"] += 1
        c["totalKB"] += kb
        c["policies"].add(j["policyName"] or "")
        if c["largest"] is None or kb > float(c["largest"]["kbytes"] or 0):
            c["largest"] = j
        if (j.get("scheduleType") or "").upper() == "FULL" and (c["full"] is None or j["startTime"] > c["full"]["startTime"]):
            c["full"] = j
    vm_by_key: Dict[str, Dict[str, Any]] = {}
    for v in vms or []:
        for k in vm_client_keys(v):
            vm_by_key.setdefault(k, v)
    rows = []
    for key, c in per.items():
        basis = c["full"] or c["largest"]
        vm = vm_by_key.get(key)
        lg = c["largest"]
        rows.append({
            "client": c["client"], "clientKey": key, "jobs": c["jobs"],
            "sizeGB": round(_gb(basis["kbytes"]), 1), "sizeBasis": "full" if c["full"] else "job",
            "sizeAt": basis["startTime"],
            "totalGB": round(_gb(c["totalKB"]), 1),
            "largestJob": {"jobId": lg["jobId"], "gb": round(_gb(lg["kbytes"]), 1), "schedule": sc.schedule_label(lg.get("scheduleType")),
                           "policy": lg["policyName"], "startTime": lg["startTime"]},
            "policies": sorted(p for p in c["policies"] if p),
            "vm": vm.get("vm") if vm else None, "vcenterKey": vm.get("vcenterKey") if vm else None,
            "vmDiskUsedGB": round(vm["diskUsedGB"], 1) if vm and vm.get("diskUsedGB") is not None else None,
            "vmDiskProvGB": round(vm["diskProvGB"], 1) if vm and vm.get("diskProvGB") is not None else None,
        })
    total = sum(r["totalGB"] for r in rows)
    by_size = sorted(rows, key=lambda r: (-r["sizeGB"], r["client"]))
    by_total = sorted(rows, key=lambda r: (-r["totalGB"], r["client"]))
    return {
        "clients": len(rows), "totalGB": round(total, 1),
        "top10SharePct": _pct(sum(r["totalGB"] for r in by_total[:10]), total),
        "bySize": by_size[:top], "byTotal": by_total[:top],
    }


def exclude_words(csv: Optional[str]) -> List[str]:
    return [x.strip().lower() for x in (csv or "").split(",") if x.strip()]


def coverage_excluder(th: BackupThresholds):
    """Predicate on a VM name: the coverage skips names containing any `coverage_exclude` entry (vCLS, template…)."""
    excl = exclude_words(th.coverage_exclude)
    return lambda name: any(e in (name or "").lower() for e in excl)


def _coverage(vms: Optional[List[Dict[str, Any]]], backup_all: List[Dict[str, Any]], policies: List[Dict[str, Any]],
              th: BackupThresholds, now: dt.datetime, scope: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    if not vms:
        return {"available": False, "scopeActive": bool(scope), "scopeLabel": scope_label(scope), "scopeRules": scope or [],
                "outOfScope": 0}
    is_excluded = coverage_excluder(th)
    since = now - dt.timedelta(days=th.coverage_days)
    seen: Dict[str, str] = {}  # client key → best outcome ('ok' beats 'fail')
    for j in backup_all:
        ck = j["clientKey"]
        if not ck or j["status"] is None:
            continue
        if j["status"] <= 1 and (j["endTime"] or j["startTime"]) >= since:
            seen[ck] = "ok"
        else:
            seen.setdefault(ck, "fail")
    for p in policies:
        if p.get("active"):
            for c in p.get("clients") or []:
                seen.setdefault(client_key(c), "fail")
    rows, excluded, off, out_scope = [], 0, 0, 0
    for v in vms:
        name = v.get("vm") or ""
        if not in_scope(v, scope):
            out_scope += 1
            continue
        if is_excluded(name):
            excluded += 1
            continue
        if not v.get("isPoweredOn"):
            off += 1
            continue
        keys = vm_client_keys(v)
        res = next((seen[k] for k in keys if seen.get(k) == "ok"), None) or next((seen[k] for k in keys if k in seen), None)
        rows.append({"vm": name, "vcenterKey": v.get("vcenterKey"), "cluster": v.get("cluster"), "host": v.get("host"), "ip": v.get("ipAddress"),
                     "vcpu": v.get("vcpu"), "ramGB": v.get("ramGB"), "diskGB": v.get("diskProvGB"),
                     "state": "protected" if res == "ok" else ("failing" if res == "fail" else "unprotected")})
    n = len(rows)
    prot = sum(1 for r in rows if r["state"] == "protected")
    by_cluster: Dict[Tuple[str, str], Counter] = defaultdict(Counter)
    for r in rows:
        by_cluster[(r["vcenterKey"] or "import", r["cluster"])][r["state"]] += 1
    return {
        "available": True, "total": n, "protected": prot,
        "failing": sum(1 for r in rows if r["state"] == "failing"),
        "unprotected": sum(1 for r in rows if r["state"] == "unprotected"),
        "excluded": excluded, "poweredOff": off, "pct": _pct(prot, n),
        "outOfScope": out_scope, "scopeActive": bool(scope), "scopeLabel": scope_label(scope), "scopeRules": scope or [],
        "byCluster": sorted([{"vcenterKey": k[0], "cluster": k[1], "total": sum(c.values()), "protected": c["protected"],
                              "failing": c["failing"], "unprotected": c["unprotected"], "pct": _pct(c["protected"], sum(c.values()))}
                             for k, c in by_cluster.items()], key=lambda r: (r["pct"] if r["pct"] is not None else 101, r["cluster"])),
        "unprotectedVms": [r for r in rows if r["state"] == "unprotected"],
        "failingVms": [r for r in rows if r["state"] == "failing"],
    }


def _fmt(v: Optional[float], d: int = 1) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "—"
    return f"{v:,.{d}f}".replace(",", "§").replace(".", ",").replace("§", ".")


def verdict(findings: List[Dict[str, Any]], readiness: str) -> Optional[str]:
    """Conclusion first (MASTER §6), one sentence for the page and the PDF: the worst finding by name (disk pool first, then the
    failure cause), then how many other findings of that severity; None when nothing needs action (the headline then leads)."""
    sev = {"crit": "critical", "warn": "warning"}.get(readiness)
    worst = [f for f in findings if f["severity"] == sev] if sev else []
    if not worst:
        return None
    order = {"Storage": 0, "Nguyên nhân lỗi": 1}
    top = min(worst, key=lambda f: order.get(f["area"], 2))
    todo = "xử lý ngay" if sev == "critical" else "theo dõi"
    # "nhóm" = same area and advice (as the findings table groups them; the inbox splits them per job / client). A disk pool
    # in the sentence already explains the failures of the storage group: not counted again.
    own = sc.GROUP_ACTION["storage"] if top["area"] == "Storage" else None
    groups = {(f["area"], f.get("action")) for f in worst if f is not top and not (own and f.get("action") == own)}
    rest = f"; còn {len(groups)} nhóm vấn đề khác cần {todo}" if groups else ""
    return f"{top['title']}{rest}."


def _headline(k: Dict[str, Any], th: BackupThresholds, cov: Dict[str, Any], days: int) -> str:
    if not k["jobs"]:
        return "Chưa có dữ liệu job backup trong kỳ — kiểm tra kết nối NetBackup hoặc chạy đồng bộ."
    parts = [f"Tỷ lệ backup thành công {days} ngày {_fmt(k['successRate'])}% (mục tiêu {_fmt(th.success_target_pct, 0)}%)"]
    if k.get("scheduleCompliancePct") is not None:
        parts.append(f"{_fmt(k['scheduleCompliancePct'])}% đêm backup đúng lịch")
    if k["clients"]:
        parts.append(f"{_fmt(k['rpoCompliancePct'])}% client đạt RPO mục tiêu")
    if k["clientsCrit"]:
        parts.append(f"{k['clientsCrit']} client cần xử lý ngay")
    if cov.get("available") and cov.get("unprotected"):
        parts.append(f"{cov['unprotected']} VM chưa được backup")
    if k["storageMaxLevel"] in ("warn", "crit"):
        parts.append(f"disk pool {k['storageMaxName']} đã dùng {_fmt(k['storageMaxPct'], 0)}% ({k['storageMaxReason']})")
    return " · ".join(parts) + "."


# ---------------------------------------------------------------------------
# Database loader
# ---------------------------------------------------------------------------
def _job_dict(r) -> Dict[str, Any]:
    return {"nbuKey": r.nbu_key, "jobId": r.job_id, "parentJobId": r.parent_job_id, "jobType": r.job_type, "category": r.category,
            "policyName": r.policy_name, "policyType": r.policy_type, "scheduleType": r.schedule_type,
            "scheduleName": r.schedule_name, "clientName": r.client_name,
            "clientKey": r.client_key, "state": r.state, "status": r.status, "startTime": r.start_time, "endTime": r.end_time,
            "elapsedSec": r.elapsed_sec, "kbytes": r.kbytes, "storageUnit": r.storage_unit, "mediaServer": r.media_server}


JOBS_CACHE_SECONDS = 300
# ~58k job dicts per entry at scale (50–70 MB): two entries cover the page's window and one other scope.
_jobs_cache = LruCache(2, JOBS_CACHE_SECONDS)


def invalidate_jobs_cache() -> None:
    _jobs_cache.clear()


def _load_jobs(db, keys: Optional[List[str]], since: dt.datetime) -> List[Dict[str, Any]]:
    """Job rows since `since`, shared by every report of this process until the next NetBackup sync (newest sync run id
    in the key) or JOBS_CACHE_SECONDS. Callers must treat the list as read-only."""
    from sqlalchemy import func
    from ..models import BackupJob, BackupSyncRun
    key = (tuple(keys) if keys is not None else None, since.replace(minute=0, second=0, microsecond=0),
           db.query(func.max(BackupSyncRun.id)).scalar())
    hit = _jobs_cache.get(key)
    if hit is not None:
        return hit
    # Plain column rows, not ORM objects: ~58k jobs at scale, no identity map / change tracking needed.
    cols = ("nbu_key", "job_id", "parent_job_id", "job_type", "category", "policy_name", "policy_type", "schedule_type",
            "schedule_name", "client_name", "client_key", "state", "status", "start_time", "end_time", "elapsed_sec", "kbytes",
            "storage_unit", "media_server")
    q = db.query(*(getattr(BackupJob, c) for c in cols)).filter(BackupJob.start_time >= since)
    if keys is not None:
        q = q.filter(BackupJob.nbu_key.in_(keys))
    jobs = [_job_dict(r) for r in q.all()]
    _jobs_cache.put(key, jobs)
    return jobs


def load_inputs(db, keys: Optional[List[str]], now: dt.datetime, days: int) -> Dict[str, Any]:
    from ..models import BackupSyncRun
    jobs = _load_jobs(db, keys, now - dt.timedelta(days=max(days, LOOKBACK_DAYS)))
    all_keys = keys if keys is not None else [r[0] for r in db.query(BackupSyncRun.nbu_key).distinct().all()]
    storage, history = load_storage(db, all_keys, now)
    def catalog():
        from . import service
        return service.catalog_growth(db, all_keys, now)
    return {"jobs": jobs, "policies": latest_policies(db, all_keys), "storage": storage, "history": history, "catalog": catalog}


def latest_pools(db, key: str) -> List[Dict[str, Any]]:
    """Disk pools of the last good pool read of one primary server."""
    from ..models import BackupSyncRun
    srun = (db.query(BackupSyncRun).filter(BackupSyncRun.nbu_key == key, BackupSyncRun.status == "ok", BackupSyncRun.pool_count > 0)
            .order_by(BackupSyncRun.started_at.desc()).first())
    return [_storage_dict(s) for s in srun.storage] if srun else []


def load_storage(db, all_keys: List[str], now: dt.datetime):
    """(latest disk pools, 31-day pool history) of the given primary servers."""
    from ..models import BackupStorageSnapshot
    storage, history = [], []
    for k in all_keys:
        storage += latest_pools(db, k)
        history += [_storage_dict(s) for s in db.query(BackupStorageSnapshot).filter(
            BackupStorageSnapshot.nbu_key == k, BackupStorageSnapshot.captured_at >= now - dt.timedelta(days=31)).all()]
    return storage, history


def latest_policies(db, keys: Optional[List[str]] = None, names: Optional[Iterable[str]] = None,
                    client_like: Optional[Iterable[str]] = None) -> List[Dict[str, Any]]:
    """Policies of the last good policy read of each primary server (keys None = every server). names / client_like
    narrow it in SQL to those policies or to policies whose client list contains one of those strings."""
    from sqlalchemy import func, or_
    from ..models import BackupPolicySnapshot, BackupSyncRun
    runs = (db.query(BackupSyncRun.nbu_key, func.max(BackupSyncRun.id))
            .filter(BackupSyncRun.status == "ok", BackupSyncRun.policy_count > 0).group_by(BackupSyncRun.nbu_key))
    if keys is not None:
        runs = runs.filter(BackupSyncRun.nbu_key.in_(keys))
    run_of = {rid: k for k, rid in runs.all()}
    if not run_of:
        return []
    q = db.query(BackupPolicySnapshot).filter(BackupPolicySnapshot.run_id.in_(run_of))
    if names is not None or client_like is not None:
        q = q.filter(or_(BackupPolicySnapshot.name.in_(list(names or [])),
                         *[BackupPolicySnapshot.clients_json.contains(c) for c in client_like or []]))
    return [{"nbuKey": run_of[p.run_id], "name": p.name, "policyType": p.policy_type, "active": p.active,
             "clients": json.loads(p.clients_json or "[]"), "schedules": json.loads(p.schedules_json or "[]"),
             "storage": p.storage, "selection": p.selection} for p in q.all()]


def _storage_dict(s) -> Dict[str, Any]:
    return {"nbuKey": s.nbu_key, "name": s.name, "storageType": s.storage_type, "totalBytes": s.total_bytes, "usedBytes": s.used_bytes,
            "freeBytes": s.free_bytes, "highWaterPct": s.high_water_pct, "state": s.state, "capturedAt": s.captured_at}


def build_report(db, keys: Optional[List[str]] = None, days: int = 7, th: Optional[BackupThresholds] = None,
                 vms: Optional[List[Dict[str, Any]]] = None, now: Optional[dt.datetime] = None,
                 scope: Optional[List[Dict[str, Any]]] = None,
                 schedules: Optional[List[Dict[str, Any]]] = None, client_rpo: Optional[Dict[str, Tuple[float, int]]] = None) -> Dict[str, Any]:
    now = now or dt.datetime.utcnow()
    inp = load_inputs(db, keys, now, days)
    return analyze(inp["jobs"], inp["policies"], inp["storage"], inp["history"], vms, th or BackupThresholds(), now, days, scope, schedules,
                   client_rpo, inp["catalog"])


def _full_job_dict(r) -> Dict[str, Any]:
    d = _job_dict(r)
    d.update({"scheduleName": r.schedule_name, "scheduleLabel": sc.schedule_label(r.schedule_type), "files": r.files,
              "statusText": sc.describe(r.status), "group": sc.GROUPS[sc.group_of(r.status)] if r.status and r.status > 1 else "",
              "outcome": sc.outcome(r.status)})
    return d


def iter_jobs(db, keys: Optional[List[str]], since: dt.datetime) -> Iterable[Dict[str, Any]]:
    from ..models import BackupJob
    q = db.query(BackupJob).filter(BackupJob.start_time >= since)
    if keys is not None:
        q = q.filter(BackupJob.nbu_key.in_(keys))
    for r in q.order_by(BackupJob.start_time.desc(), BackupJob.id.desc()).limit(20000):
        yield _full_job_dict(r)


def query_jobs(db, keys: Optional[List[str]], since: dt.datetime, category: Optional[str], outcome: Optional[str], needle: str,
               offset: int, limit: int, until: Optional[dt.datetime] = None, policies: Sequence[str] = ()) -> Tuple[List[Dict[str, Any]], int]:
    """One page of jobs, filtered in SQL (newest first) + the number of matching jobs. `needle` is lower-case."""
    from sqlalchemy import String, and_, cast, func, or_
    from ..models import BackupJob as J
    from ..shared.text import like_pattern
    q = db.query(J).filter(J.start_time >= since)
    if until:
        q = q.filter(J.start_time < until)
    if policies:
        q = q.filter(J.policy_name.in_(policies))
    if keys is not None:
        q = q.filter(J.nbu_key.in_(keys))
    if category and category != "all":
        q = q.filter(J.category == category)
    if outcome:
        q = q.filter({"success": J.status == 0, "partial": J.status == 1, "running": J.status.is_(None),
                      "failed": J.status.notin_((0, 1))}[outcome])   # NOT IN is NULL for running rows, so they stay out
    if re.fullmatch(r"\d{1,12}", needle):          # a bare number = that exact error code (≤ 5 digits), that exact job id, or part of a name
        pat, exact = like_pattern(needle), needle == str(int(needle))      # "007" is part of a name, never code 7
        conds = [func.lower(J.client_name).like(pat, escape="\\"), func.lower(J.policy_name).like(pat, escape="\\")]
        if exact:
            conds.append(J.job_id == int(needle))
        if exact and len(needle) <= 5:
            conds.append(J.status == int(needle))
        q = q.filter(or_(*conds))
    elif needle:
        pat = like_pattern(needle)
        conds = [func.lower(J.client_name).like(pat, escape="\\"), func.lower(J.policy_name).like(pat, escape="\\"),
                 cast(J.job_id, String).like(pat, escape="\\")]
        if re.fullmatch(r"\d{1,3}(\.\d{0,3}){1,3}", needle):      # an IP (or its start): clients the IP column shows with it
            from .. import vm_ip
            idx = vm_ip.index(db)
            full = re.fullmatch(r"(\d{1,3}\.){3}\d{1,3}", needle)
            names = [n for (n,) in q.with_entities(J.client_name).distinct() if (ip := vm_ip.ip_of(idx, n))
                     and (ip == needle if full else ip.startswith(needle))]
            conds.append(J.client_name.in_(names))
        codes = [c for c in sc.CODES if needle in sc.describe(c).lower()]
        if codes:
            conds.append(J.status.in_(codes))
        if needle in sc.describe(None).lower():
            conds.append(J.status.is_(None))
        conds.append(and_(J.status.notin_(list(sc.CODES)),            # codes missing from CODES are described as "Mã lỗi N"
                          ("mã lỗi " + cast(J.status, String)).like(pat, escape="\\")))
        q = q.filter(or_(*conds))
    total = q.count()
    rows = q.order_by(J.start_time.desc(), J.id.desc()).offset(offset).limit(limit).all()
    return [_full_job_dict(r) for r in rows], total
