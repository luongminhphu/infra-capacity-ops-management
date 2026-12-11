"""Why did backup jobs fail on one Vietnam day (N0): failure clusters over the 14-day baseline, with evidence that carries
its measuring time and a 3-step confidence. Pure functions; `service.diagnose_report` reads the database."""
import datetime as dt
from collections import Counter, defaultdict
from typing import Any, Dict, List, Tuple

from ..shared.codes import fnv_code
from ..shared.levels import LEVEL_RANK
from ..timeutil import to_iso_utc, to_vn_date
from . import status_codes as sc
from .analysis import _leaf_jobs

BASELINE_DAYS = 14
MIN_JOBS = 5
BURST_CLIENTS = 3
BURST_WINDOW = dt.timedelta(hours=2)
SAMPLE_MAX = 50
TRYLOG_LINES = 10
UNKNOWN = "(không rõ)"
CONF_RANK = {"matched": 2, "code_only": 1, "current_only": 0}
DISK_DOWN_CODES = (2074, 2106, 213)


def _units(jobs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Finished backup leaf jobs, the last one of each (day, server, client, policy, schedule): a failed try followed by a good retry is no failure."""
    last: Dict[Tuple, Dict[str, Any]] = {}
    for j in _leaf_jobs(jobs):
        if j.get("category") != "backup" or not j.get("endTime"):
            continue
        k = (to_vn_date(j["endTime"]), j["nbuKey"], j.get("clientKey") or j.get("clientName"), j.get("policyName"), j.get("scheduleName"))
        if k not in last or j["endTime"] >= last[k]["endTime"]:
            last[k] = j
    return list(last.values())


def _scope(j: Dict[str, Any], group: str) -> str:
    return (j.get("storageUnit") if group == "storage" else j.get("mediaServer")) or UNKNOWN


def _burst(failed: List[Dict[str, Any]]) -> bool:
    """>= 3 distinct clients ending in failure inside one sliding 2-hour window."""
    js = sorted(failed, key=lambda j: j["endTime"])
    for i, a in enumerate(js):
        win = {(b.get("clientKey") or b.get("clientName")) for b in js[i:] if b["endTime"] - a["endTime"] <= BURST_WINDOW}
        if len(win) >= BURST_CLIENTS:
            return True
    return False


def _sample(j: Dict[str, Any]) -> Dict[str, Any]:
    return {"nbuKey": j["nbuKey"], "jobId": j["jobId"], "client": j.get("clientName"), "policy": j.get("policyName"),
            "schedule": j.get("scheduleName"), "status": j.get("status"), "endTime": to_iso_utc(j["endTime"])}


def _pool_evidence(pool: str, snaps: List[Dict[str, Any]], last_at: dt.datetime, slack: dt.timedelta, hwm_default: float) -> Tuple[List[Dict], Dict]:
    """Evidence of the pool snapshot nearest to `last_at` (matched within `slack`, else the newest one as current_only) + facts for the cause."""
    if not snaps:
        return [], {}
    near = min(snaps, key=lambda s: abs(s["capturedAt"] - last_at))
    matched = abs(near["capturedAt"] - last_at) <= slack
    s = near if matched else max(snaps, key=lambda s: s["capturedAt"])
    conf = "matched" if matched else "current_only"
    when = to_iso_utc(s["capturedAt"])
    suffix = "" if matched else f" (đo lúc {to_iso_utc(s['capturedAt'])}, không chắc lúc lỗi)"
    ev, facts = [], {"pool": pool, "matched": matched}
    hwm = s.get("highWaterPct") or hwm_default
    pct = s["usedBytes"] * 100.0 / s["totalBytes"] if s.get("usedBytes") is not None and s.get("totalBytes") else None
    if pct is not None and pct >= hwm:
        ev.append({"kind": "pool", "text": f"Pool {pool} đã dùng {pct:.0f}% ≥ ngưỡng {hwm:.0f}%{suffix}", "measuredAt": when, "confidence": conf})
        facts["full"] = True
    if (s.get("state") or "").upper() == "DOWN":
        ev.append({"kind": "pool", "text": f"Pool {pool} đang DOWN{suffix}", "measuredAt": when, "confidence": conf})
        facts["down"] = f"pool {pool}"
    for v in s.get("volumes") or []:
        if (v.get("state") or "").upper() == "DOWN":
            ev.append({"kind": "volume", "text": f"Volume {v.get('name')} của pool {pool} đang DOWN{suffix}", "measuredAt": when, "confidence": conf})
            facts.setdefault("down", f"volume {v.get('name')}")
    return ev, facts


def _cause(group: str, top: int, evidence: List[Dict], facts: Dict) -> str:
    if facts.get("matched"):
        if top == 129 and facts.get("full"):
            return f"Disk pool {facts['pool']} đầy (≥ ngưỡng high-water)"
        if top in DISK_DOWN_CODES and facts.get("down"):
            return f"Disk {facts['down']} DOWN"
    if any(e["kind"] == "trylog" and e["confidence"] == "matched" for e in evidence):
        return f"{sc.GROUPS[group]} — theo try-log của job lỗi"
    return f"{sc.GROUPS[group]} — chưa có bằng chứng ngoài mã lỗi"


def _diagnosis(day, nbu, group, scope, jobs, baseline, pool_history, unit_pool, try_logs, hwm_default, slack) -> Dict[str, Any]:
    n = len(jobs)
    jobs = sorted(jobs, key=lambda j: j["endTime"])
    first, last = jobs[0]["endTime"], jobs[-1]["endTime"]
    clients = {(j.get("clientKey") or j.get("clientName")) for j in jobs}
    codes = Counter(j["status"] for j in jobs)
    top = codes.most_common(1)[0][0]
    evidence: List[Dict[str, Any]] = []
    facts: Dict[str, Any] = {}
    pool = unit_pool.get((nbu, scope)) if group == "storage" else None
    if pool:
        snaps = [s for s in pool_history if s["nbuKey"] == nbu and s["name"] == pool]
        ev, facts = _pool_evidence(pool, snaps, last, slack, hwm_default)
        evidence += ev
    for j in reversed(jobs):                                   # newest failed job that has a try-log
        tl = try_logs.get((nbu, j["jobId"]))
        if tl:
            hits = [x for x in tl.get("lines") or [] if any(w in x for w in ("ERROR", "CRITICAL", "WARNING"))][:TRYLOG_LINES]
            if hits:
                evidence.append({"kind": "trylog", "text": "\n".join(hits), "measuredAt": to_iso_utc(tl.get("endedAt") or j["endTime"]),
                                 "confidence": "matched" if tl.get("status") == top else "code_only"})
            break
    evidence.append({"kind": "code", "text": f"{codes[top]} job lỗi mã {top} — {sc.describe(top)}", "measuredAt": None, "confidence": "code_only"})
    conf = max((e["confidence"] for e in evidence), key=CONF_RANK.get)
    timeline = [{"at": to_iso_utc(first), "text": f"Lỗi đầu tiên: {jobs[0].get('clientName')} (mã {jobs[0]['status']})"}]
    timeline += [{"at": e["measuredAt"], "text": e["text"].splitlines()[0]} for e in evidence if e["measuredAt"]]
    timeline.append({"at": to_iso_utc(last), "text": f"Lỗi cuối cùng: {jobs[-1].get('clientName')} (mã {jobs[-1]['status']})"})
    timeline.sort(key=lambda t: t["at"])
    return {"id": fnv_code("BKD", nbu, day.isoformat(), group, scope), "nbuKey": nbu, "group": group, "groupLabel": sc.GROUPS[group],
            "scope": scope, "level": "crit" if n >= 20 or len(clients) >= 10 else "bad" if n >= 10 else "warn",
            "cause": _cause(group, top, evidence, facts), "confidence": conf, "evidence": evidence,
            "jobs": n, "clients": len(clients), "baseline": round(baseline, 2), "firstAt": to_iso_utc(first), "lastAt": to_iso_utc(last),
            "codes": [{"code": c, "desc": sc.describe(c), "jobs": k} for c, k in codes.most_common()],
            "action": sc.GROUP_ACTION[group], "timeline": timeline,
            "sampleJobs": [_sample(j) for j in reversed(jobs[-SAMPLE_MAX:])]}


def _history(units: List[Dict[str, Any]], day: dt.date) -> List[Dict[str, Any]]:
    """Per Vietnam day, the baseline window + `day` (oldest first), over the same de-duplicated units as the baseline."""
    by_day: Dict[dt.date, List[Dict[str, Any]]] = defaultdict(list)
    for j in units:
        by_day[to_vn_date(j["endTime"])].append(j)
    out = []
    for d in (day - dt.timedelta(days=k) for k in range(BASELINE_DAYS, -1, -1)):
        js = by_day.get(d, [])
        bad = [j for j in js if (j.get("status") or 0) > 1]
        out.append({"day": d.isoformat(), "leafJobs": len(js), "failed": len(bad),
                    "failedClients": len({(j.get("clientKey") or j.get("clientName")) for j in bad}),
                    "byGroup": dict(Counter(sc.group_of(j["status"]) for j in bad))})
    return out


def diagnose(jobs: List[Dict[str, Any]], day: dt.date, *, pool_history: List[Dict[str, Any]], unit_pool: Dict[Tuple[str, str], str],
             try_logs: Dict[Tuple[str, int], Dict[str, Any]], hwm_default: float = 95.0,
             slack: dt.timedelta = dt.timedelta(hours=2)) -> Dict[str, Any]:
    units = _units(jobs)
    today = [j for j in units if to_vn_date(j["endTime"]) == day]
    base_from = day - dt.timedelta(days=BASELINE_DAYS)
    base: Counter = Counter()                                  # failures per cluster key over the baseline days; absent days count 0
    for j in units:
        d = to_vn_date(j["endTime"])
        if base_from <= d < day and (j.get("status") or 0) > 1:
            g = sc.group_of(j["status"])
            base[(j["nbuKey"], g, _scope(j, g))] += 1
    failed = [j for j in today if (j.get("status") or 0) > 1]
    clusters: Dict[Tuple, List[Dict[str, Any]]] = defaultdict(list)
    for j in failed:
        g = sc.group_of(j["status"])
        clusters[(j["nbuKey"], g, _scope(j, g))].append(j)
    diagnoses, rest = [], []
    for (nbu, g, scope), js in clusters.items():
        b = base[(nbu, g, scope)] / BASELINE_DAYS
        n = len(js)
        if (n >= MIN_JOBS and n >= 2 * b) or (_burst(js) and n >= 2 * b + 1):
            diagnoses.append(_diagnosis(day, nbu, g, scope, js, b, pool_history, unit_pool, try_logs, hwm_default, slack))
        else:
            rest += js
    diagnoses.sort(key=lambda d: (LEVEL_RANK[d["level"]], -d["jobs"]))
    by_group = Counter(sc.group_of(j["status"]) for j in rest)
    rest.sort(key=lambda j: j["endTime"], reverse=True)
    failed_clients = len({(j.get("clientKey") or j.get("clientName")) for j in failed})
    scattered = {"jobs": len(rest), "clients": len({(j.get("clientKey") or j.get("clientName")) for j in rest}),
                 "byGroup": [{"group": g, "label": sc.GROUP_SHORT[g], "jobs": k} for g, k in by_group.most_common()],
                 "sampleJobs": [_sample(j) for j in rest[:SAMPLE_MAX]]}
    totals = {"leafJobs": len(today), "failed": len(failed), "failedClients": failed_clients}
    if diagnoses:
        head = f"{len(failed)} / {len(today)} job lỗi — {len(diagnoses)} chẩn đoán: " + "; ".join(f"{d['cause']} ({d['jobs']} job)" for d in diagnoses[:3])
    elif failed:
        head = f"Không có cụm lỗi bất thường — {len(rest)} lỗi rải rác"
    else:
        head = "Không có job lỗi trong ngày"
    return {"headline": head, "totals": totals, "history": _history(units, day), "diagnoses": diagnoses, "scattered": scattered}
