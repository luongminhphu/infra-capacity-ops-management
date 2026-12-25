"""Why did backup jobs fail on one Vietnam day (N0): failure clusters over the 14-day baseline, with evidence that carries
its measuring time and a 3-step confidence. Pure functions; `service.diagnose_report` reads the database."""
import datetime as dt
import re
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Set, Tuple

from ..shared.codes import fnv_code
from ..shared.identity import short_name
from ..shared.levels import LEVEL_RANK
from ..timeutil import to_iso_utc, to_vn_date, to_vn_str
from . import status_codes as sc
from .analysis import DEFAULT_HWM_PCT, _leaf_jobs

BASELINE_DAYS = 14
MIN_JOBS = 5
BURST_CLIENTS = 3
BURST_WINDOW = dt.timedelta(hours=2)
SAMPLE_MAX = 50
TRYLOG_LINES = 10
UNKNOWN = "(không rõ)"
CONF_RANK = {"matched": 2, "code_only": 1, "current_only": 0}
DISK_DOWN_CODES = (2074, 2106, 213)
RETRY_WINDOW = dt.timedelta(hours=4)
FLEX_MAX = 5
FLEX_NONE = {"fan", "power", "psu", "temperature", "thermal"}                       # these tokens in a Flex component type: no group
FLEX_TYPES = {"storage": {"disk", "disks", "drive", "enclosure", "raid", "controller", "storage", "shelf"},   # whole-word tokens -> failure group
              "client": {"network", "nic", "fc", "fibre", "fibrechannel", "hba", "adapter", "port", "ports", "interface"}}


def _ck(j: Dict[str, Any]) -> Any:
    return j.get("clientKey") or j.get("clientName")


def _units(jobs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Finished backup leaf jobs; a failed one is dropped only when a good job of the same (server, client, policy, schedule) started
    after it ended, within RETRY_WINDOW (a retry). A good job 12 hours later, or one running in parallel, hides nothing."""
    leaf = [j for j in _leaf_jobs(jobs) if j.get("category") == "backup" and j.get("endTime")]
    good: Dict[Tuple, List[dt.datetime]] = defaultdict(list)
    key = lambda j: (j["nbuKey"], _ck(j), j.get("policyName"), j.get("scheduleName"))  # noqa: E731
    for j in leaf:
        if sc.outcome(j.get("status")) != "failed" and j.get("startTime"):
            good[key(j)].append(j["startTime"])
    return [j for j in leaf if sc.outcome(j.get("status")) != "failed"
            or not any(dt.timedelta(0) <= s - j["endTime"] <= RETRY_WINDOW for s in good.get(key(j), ()))]


def _scope(j: Dict[str, Any], group: str) -> str:
    return (j.get("storageUnit") if group == "storage" else j.get("mediaServer")) or UNKNOWN


def _burst(failed: List[Dict[str, Any]]) -> bool:
    """>= 3 distinct clients ending in failure inside one sliding 2-hour window."""
    js = sorted(failed, key=lambda j: j["endTime"])
    for i, a in enumerate(js):
        win = {_ck(b) for b in js[i:] if b["endTime"] - a["endTime"] <= BURST_WINDOW}
        if len(win) >= BURST_CLIENTS:
            return True
    return False


def _sample(j: Dict[str, Any], own: Optional[Set] = None) -> Dict[str, Any]:
    out = {"nbuKey": j["nbuKey"], "jobId": j["jobId"], "client": j.get("clientName"), "policy": j.get("policyName"),
           "schedule": j.get("scheduleName"), "status": j.get("status"), "endTime": to_iso_utc(j["endTime"])}
    if own is not None:
        out["own"] = _ck(j) in own
    return out


def _pool_evidence(pool: str, snaps: List[Dict[str, Any]], last_at: dt.datetime, slack: dt.timedelta, hwm_default: float) -> Tuple[List[Dict], Dict]:
    """Evidence of the pool snapshot nearest to `last_at` (matched within `slack`, else the newest one as current_only) + facts for the cause."""
    if not snaps:
        return [], {}
    near = min(snaps, key=lambda s: abs(s["capturedAt"] - last_at))
    matched = abs(near["capturedAt"] - last_at) <= slack
    s = near if matched else max(snaps, key=lambda s: s["capturedAt"])
    conf = "matched" if matched else "current_only"
    when = to_iso_utc(s["capturedAt"])
    suffix = "" if matched else f" (đo lúc {when}, không chắc lúc lỗi)"
    ev, facts = [], {"pool": pool, "matched": matched}
    hwm = s.get("highWaterPct") or hwm_default
    pct = s["usedBytes"] * 100.0 / s["totalBytes"] if s.get("usedBytes") is not None and s.get("totalBytes") else None
    if pct is not None and pct >= hwm:
        ev.append({"kind": "pool", "text": f"Pool {pool} đã dùng {pct:.0f} % ≥ ngưỡng {hwm:.0f} %{suffix}", "measuredAt": when, "confidence": conf})
        facts["full"] = True
    if (s.get("state") or "").upper() == "DOWN":
        ev.append({"kind": "pool", "text": f"Pool {pool} đang DOWN{suffix}", "measuredAt": when, "confidence": conf})
        facts["down"] = f"pool {pool}"
    for v in s.get("volumes") or []:
        if (v.get("state") or "").upper() == "DOWN":
            ev.append({"kind": "volume", "text": f"Volume {v.get('name')} của pool {pool} đang DOWN{suffix}", "measuredAt": when, "confidence": conf})
            facts.setdefault("down", f"volume {v.get('name')}")
    return ev, facts


def component_label(type_: str, comp_id: str) -> str:
    return comp_id if comp_id.lower().startswith(type_.lower().rstrip("s")) else f"{type_} {comp_id}".strip()      # "Disks" + "Disk 7"


def flex_type_matches(group: str, type_: Optional[str]) -> bool:
    """Whether a Flex component type can explain a failure group: whole-word tokens, never fan / power / temperature."""
    tokens = set(re.split(r"[^a-z0-9]+", (type_ or "").lower()))
    return not tokens & FLEX_NONE and bool(tokens & FLEX_TYPES.get(group, set()))


def _flex_evidence(group: str, nbu: str, jobs: List[Dict[str, Any]], last: dt.datetime, slack: dt.timedelta, flex_hw: List[Dict[str, Any]],
                   persistent: bool) -> List[Dict]:
    """Hardware state of the Flex node that runs the cluster's media server (NB-F1): evidence only, never a cause. A component error
    counts only for a group it can explain and only if it began before the cluster ended; unreadable hardware health counts for every
    group when it began before the cluster ended. A persistent cluster has no failure moment, so nothing is `matched`."""
    media = {short_name(j.get("mediaServer")) for j in jobs}
    first = min(j["endTime"] for j in jobs)
    comps, notes = [], []
    for n in flex_hw:
        if n["nbuKey"] != nbu or not (n["mediaHosts"] & media):
            continue
        when = to_iso_utc(n.get("lastCached")) if n.get("lastCached") else None
        h = n.get("hwError")
        if h and h.get("since") and h["since"] <= last + slack:
            notes.append({"kind": "flex", "measuredAt": when, "confidence": "current_only",
                          "text": f"Không đọc được sức khoẻ phần cứng node {n['node']} (mã {h['code']}) từ {to_vn_str(h['since'])}"
                                  " — lỗi phần cứng có thể không hiện"})
        for c in n["components"]:
            since = c.get("since")
            if not flex_type_matches(group, c["type"]) or (since and since > last + slack):
                continue
            matched = not persistent and since is not None and abs(since - first) <= slack
            text = f"Node {n['node']}: {component_label(c['type'], c['id'])} {c['state']}"
            if not matched:
                text += f" (từ {to_vn_str(since)}, không chắc liên quan)" if since else " (không rõ thời điểm, không chắc liên quan)"
            comps.append({"kind": "flex", "text": text, "measuredAt": to_iso_utc(since) if matched else when,
                          "confidence": "matched" if matched else "current_only"})
    return (notes + sorted(comps, key=lambda e: e["confidence"] != "matched"))[:FLEX_MAX]


def _cause(group: str, top: int, evidence: List[Dict], facts: Dict) -> Tuple[str, str]:
    """(cause, confidence): the confidence is the best evidence the cause is actually built on, else code_only."""
    if facts.get("matched"):
        if top == 129 and facts.get("full"):
            return f"Disk pool {facts['pool']} chạm ngưỡng dừng ghi", "matched"
        if top in DISK_DOWN_CODES and facts.get("down"):
            return f"Disk {facts['down']} DOWN", "matched"
    if any(e["kind"] == "trylog" and e["confidence"] == "matched" for e in evidence):
        return f"{sc.GROUPS[group]} — theo try-log của job lỗi", "matched"
    return f"{sc.GROUPS[group]} — chưa có bằng chứng ngoài mã lỗi", "code_only"


def group_level(jobs: int, clients: int) -> str:
    """Level of a failure group by its failed jobs and distinct clients (shared with flex/analyze)."""
    return "crit" if jobs >= 20 or clients >= 10 else "bad" if jobs >= 10 else "warn"


def _diagnosis(day, nbu, group, scope, jobs, baseline, persist_days, pool_history, unit_pool, try_logs, hwm_default, slack, owner, flex_hw) -> Dict[str, Any]:
    n = len(jobs)
    jobs = sorted(jobs, key=lambda j: j["endTime"])
    first, last = jobs[0]["endTime"], jobs[-1]["endTime"]
    clients = {_ck(j) for j in jobs}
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
    evidence += _flex_evidence(group, nbu, jobs, last, slack, flex_hw, persist_days is not None)
    evidence.append({"kind": "code", "text": f"{codes[top]} job lỗi mã {top} — {sc.describe(top)}", "measuredAt": None, "confidence": "code_only"})
    cause, conf = _cause(group, top, evidence, facts)
    newest = list(reversed(jobs))
    if owner is not None:                                      # the owner's own jobs first, then the rest, capped
        own = [j for j in newest if _ck(j) in owner]
        newest = own + [j for j in newest if _ck(j) not in owner]
    timeline = [{"at": to_iso_utc(first), "text": f"Lỗi đầu tiên: {jobs[0].get('clientName')} (mã {jobs[0]['status']})"}]
    timeline += [{"at": e["measuredAt"], "text": e["text"].splitlines()[0]} for e in evidence if e["measuredAt"]]
    timeline.append({"at": to_iso_utc(last), "text": f"Lỗi cuối cùng: {jobs[-1].get('clientName')} (mã {jobs[-1]['status']})"})
    timeline.sort(key=lambda t: t["at"])
    action = sc.GROUP_ACTION[group]
    if facts.get("full") and cause.startswith("Disk pool"):
        action = (f"Giải phóng hoặc mở rộng disk pool {facts['pool']}: rà soát retention và chạy image cleanup, chuyển tạm policy đang ghi vào pool "
                  "sang storage unit khác, rồi chạy lại các job lỗi.")
    out = {"id": fnv_code("BKD", nbu, day.isoformat(), group, scope), "nbuKey": nbu, "kind": "spike" if persist_days is None else "persistent",
           "persistDays": persist_days, "group": group, "groupLabel": sc.GROUPS[group],
            "scope": scope, "level": group_level(n, len(clients)),
            "cause": cause, "confidence": conf, "evidence": evidence,
            "jobs": n, "clients": len(clients), "baseline": round(baseline, 2), "firstAt": to_iso_utc(first), "lastAt": to_iso_utc(last),
            "codes": [{"code": c, "desc": sc.describe(c), "jobs": k} for c, k in codes.most_common()],
            "action": action, "timeline": timeline,
            "sampleJobs": [_sample(j, owner) for j in newest[:SAMPLE_MAX]]}
    if owner is not None:
        mine = [j for j in jobs if _ck(j) in owner]
        out.update(ownerJobs=len(mine), ownerClients=len({_ck(j) for j in mine}))
    return out


def _window(day: dt.date) -> List[dt.date]:
    """The baseline window + `day`, oldest first (shared by `_history` and `heatmap`)."""
    return [day - dt.timedelta(days=k) for k in range(BASELINE_DAYS, -1, -1)]


def _history(units: List[Dict[str, Any]], day: dt.date) -> List[Dict[str, Any]]:
    """Per Vietnam day, the baseline window + `day` (oldest first), over the same de-duplicated units as the baseline."""
    by_day: Dict[dt.date, List[Dict[str, Any]]] = defaultdict(list)
    for j in units:
        by_day[to_vn_date(j["endTime"])].append(j)
    out = []
    for d in _window(day):
        js = by_day.get(d, [])
        bad = [j for j in js if sc.outcome(j.get("status")) == "failed"]
        by_group = dict(Counter(sc.group_of(j["status"]) for j in bad))
        out.append({"day": d.isoformat(), "leafJobs": len(js), "failed": len(bad), "failedClients": len({_ck(j) for j in bad}),
                    "byGroup": by_group, "topGroup": max(by_group, key=by_group.get) if by_group else None})
    return out


def heatmap(units: List[Dict[str, Any]], day: dt.date, owner_clients: Optional[Set] = None, top: int = 30) -> Dict[str, Any]:
    """Failed units (already through `_units`) per (server, client) per Vietnam day over the same days as `_history` (a column sums to
    `history[i].failed` when nothing is cut). owner_clients filters first, then the `top` rows by (failures on `day`, window total, name)."""
    days = _window(day)
    col = {d: i for i, d in enumerate(days)}
    cells: Dict[Tuple, Counter] = defaultdict(Counter)
    name: Dict[Tuple, Tuple[dt.datetime, str]] = {}
    total: Counter = Counter()
    for j in units:
        d = to_vn_date(j["endTime"])
        if d not in col or sc.outcome(j.get("status")) != "failed":
            continue
        ck = _ck(j)
        if owner_clients is not None and ck not in owner_clients:
            continue
        k = (j["nbuKey"], ck)
        cells[k][d] += 1
        total[k] += 1
        if k not in name or j["endTime"] > name[k][0]:
            name[k] = (j["endTime"], j.get("clientName") or str(ck))
    ranked = sorted(cells, key=lambda k: (-cells[k][day], -total[k], name[k][1]))
    shown = ranked[:top]
    rows = [{"nbuKey": k[0], "client": name[k][1], "total": total[k], "today": cells[k][day], "new": total[k] == cells[k][day]} for k in shown]
    failing = [k for k in ranked if cells[k][day]]      # "new" = failed on `day` and on no other day of the window
    values = [[i, col[d], n] for i, k in enumerate(shown) for d, n in sorted(cells[k].items())]
    return {"days": [d.isoformat() for d in days], "rows": rows, "values": values, "clientsTotal": len(ranked),
            "todayClients": len(failing), "newToday": sum(1 for k in failing if total[k] == cells[k][day]),
            "otherFailed": sum(total[k] for k in ranked[top:])}


def diagnose(jobs: List[Dict[str, Any]], day: dt.date, *, pool_history: List[Dict[str, Any]], unit_pool: Dict[Tuple[str, str], str],
             try_logs: Dict[Tuple[str, int], Dict[str, Any]], hwm_default: float = DEFAULT_HWM_PCT,
             slack: dt.timedelta = dt.timedelta(hours=2), owner_clients: Optional[Set] = None,
             flex_hw: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """owner_clients (canonical client keys): keep the diagnoses with at least one job of those clients (judged on the whole cluster) and
    only their scattered jobs; `totals` and `history` stay estate-wide (`scopeNote`)."""
    units = _units(jobs)
    today = [j for j in units if to_vn_date(j["endTime"]) == day]
    base_from = day - dt.timedelta(days=BASELINE_DAYS)
    base: Counter = Counter()                                  # failures per cluster key over the baseline days; absent days count 0
    base_days: Dict[Tuple, Set[dt.date]] = defaultdict(set)
    for j in units:
        d = to_vn_date(j["endTime"])
        if base_from <= d < day and sc.outcome(j.get("status")) == "failed":
            g = sc.group_of(j["status"])
            k = (j["nbuKey"], g, _scope(j, g))
            base[k] += 1
            base_days[k].add(d)
    failed = [j for j in today if sc.outcome(j.get("status")) == "failed"]
    clusters: Dict[Tuple, List[Dict[str, Any]]] = defaultdict(list)
    for j in failed:
        g = sc.group_of(j["status"])
        clusters[(j["nbuKey"], g, _scope(j, g))].append(j)
    diagnoses, rest = [], []
    for (nbu, g, scope), js in clusters.items():
        b = base[(nbu, g, scope)] / BASELINE_DAYS
        n = len(js)
        spike = n >= 2 * b                                      # above the baseline; below it an n >= MIN_JOBS cluster is a persistent failure
        if (n >= MIN_JOBS) or (_burst(js) and n >= 2 * b + 1):
            if owner_clients is not None and not any(_ck(j) in owner_clients for j in js):
                continue
            persist = None if spike or n < MIN_JOBS else len(base_days[(nbu, g, scope)])
            diagnoses.append(_diagnosis(day, nbu, g, scope, js, b, persist, pool_history, unit_pool, try_logs, hwm_default, slack, owner_clients, flex_hw or []))
        else:
            rest += js
    diagnoses.sort(key=lambda d: (LEVEL_RANK[d["level"]], -d["jobs"]))
    if owner_clients is not None:
        rest = [j for j in rest if _ck(j) in owner_clients]
    by_group = Counter(sc.group_of(j["status"]) for j in rest)
    rest.sort(key=lambda j: j["endTime"], reverse=True)
    failed_clients = len({_ck(j) for j in failed})
    scattered = {"jobs": len(rest), "clients": len({_ck(j) for j in rest}),
                 "byGroup": [{"group": g, "label": sc.GROUP_SHORT[g], "jobs": k} for g, k in by_group.most_common()],
                 "sampleJobs": [_sample(j, owner_clients) for j in rest[:SAMPLE_MAX]]}
    totals = {"leafJobs": len(today), "failed": len(failed), "failedClients": failed_clients}
    if diagnoses:
        part = lambda d: f"{d['cause']} ({d['jobs']} job" + (f", kéo dài {d['persistDays']} ngày)" if d["kind"] == "persistent" else ")")  # noqa: E731
        head = f"{len(failed)} / {len(today)} job lỗi — {len(diagnoses)} chẩn đoán: " + "; ".join(part(d) for d in diagnoses[:3])
    elif rest:
        head = f"Không có cụm lỗi bất thường — {len(rest)} lỗi rải rác"
    elif not today:                         # nothing ran or nothing was read: not good news
        head = "Không có dữ liệu job trong ngày này: backup không chạy hoặc ICO chưa đọc được"
    elif owner_clients is not None and failed:
        head = "Không có job lỗi của owner đang lọc"
    else:
        head = "Không có job lỗi trong ngày"
    out = {"headline": head, "totals": totals, "history": _history(units, day), "heatmap": heatmap(units, day, owner_clients),
           "diagnoses": diagnoses, "scattered": scattered}
    if owner_clients is not None:
        out["scopeNote"] = "Số tổng và 14 ngày là toàn hạ tầng"
        out["heatmap"]["scopeNote"] = "Bản đồ chỉ gồm client của owner đang lọc; cột 14 ngày phía trên vẫn tính toàn hạ tầng."
    return out
