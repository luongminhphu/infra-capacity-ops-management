"""Dọn rác xong bớt được mấy host: per VMware cluster, how many hosts could go once every proposal of Dọn rác hệ thống is done.

A host may go only while what stays still carries the cluster in 12 months, at the growth ICO has seen, on four tests (planning._fits,
the same as Kế hoạch năm sau: ≤ 80 % in normal use, ≤ 100 % with the largest host lost): allocated vCPU and RAM against the overcommit
thresholds, and the highest CPU and RAM read in 30 days against the hardware. What was not measured or read gives a reason, never a number."""
import datetime as dt
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import planning
from ..capacity import Policy, build_capacity_model
from ..prechange import calc as pc

TARGET_PCT = 80.0
GROW_MONTHS = 12
PEAK_DAYS, PEAK_MIN_DAYS = 30, 10
DAY_READS = 8                            # a day read fewer times says little about its peak (retention keeps 4 reads of an old day)
TREND_DAYS = 90
FRESH = dt.timedelta(hours=24)
Key = Tuple[str, str]                    # (vCenter, cluster or VM name)


def _free(hosts, vms, health, datastores, facts, rules) -> List[Dict[str, Any]]:
    """The hosts every VM may leave, smallest first. A host named by a VM–host rule stays: ICO does not check the room inside its group."""
    held = {n for r in rules if r["on"] for n in r["hosts"]}
    out = []
    for h in sorted(hosts, key=lambda h: (h.get("cores") or 0, h.get("ramGB") or 0, h["host"])):
        t = {"type": "host", "vcenterKey": h["vcenterKey"], "name": h["host"]}
        if h["host"] not in held and all(r["level"] == "info" for r in pc.stuck_vms(t, hosts, vms, health, facts) + pc.local_datastore(t, hosts, vms, datastores)):
            out.append(h)
    return out


def _spare(hosts, vms, free, rules, policy: Policy, growth: Dict[str, float], peak: Dict[str, float], off: Dict[str, float]) -> int:
    """How many of `free` may go, in that order. off = allocation of the last 30 days that is powered off today: it may come back."""
    on = [v for v in vms if v.get("isPoweredOn")]
    vcpu, ram = sum(v.get("vcpu") or 0 for v in on) + off["vcpu"], sum(v.get("ramGB") or 0 for v in on) + off["ramGB"]
    names = {v["vm"] for v in on}
    apart = max((len(names & set(r["vms"])) for r in rules if r["on"] and r["kind"] == "apart"), default=0)
    barred = [set(r["hosts"]) for r in rules if r["on"] and r["kind"] in ("mustNot", "shouldNot") and names & set(r["vms"])]
    biggest = max((v.get("ramGB") or 0 for v in on), default=0)
    ht = max(1.0, policy.ht_factor or 2.0)

    def fits(k: int) -> bool:
        left = [h for h in hosts if h not in free[:k]]
        cores, rams = sorted(h.get("cores") or 0 for h in left), sorted(h.get("ramGB") or 0 for h in left)
        if len(left) < max(2, apart + 1) or rams[-2] < biggest or any(sum(h["host"] not in b for h in left) < 2 for b in barred):
            return False
        return all(planning._fits(planning._grow(need, growth[g], GROW_MONTHS), sum(have) * f, have[-1] * f, len(left), oc, TARGET_PCT) for need, g, have, f, oc in (
            (vcpu, "cpu", cores, ht, policy.cpu_overcommit_max), (ram, "ram", rams, 1, policy.ram_overcommit_max),
            (min(peak["cores"], vcpu), "cpu", cores, 1, 1.0), (min(peak["ramGB"], ram), "ram", rams, 1, 1.0)))      # VMs cannot use more than they were given
    k = 0
    while k < len(free) and fits(k + 1):
        k += 1
    return k


def _licence_cores(hosts) -> Optional[int]:
    if not all(h.get("cpuSockets") for h in hosts):
        return None
    return sum(planning.license_need(1, h["cpuSockets"], -(-int(h.get("cores") or 0) // h["cpuSockets"]))["vmwareCores"] for h in hosts)


def cluster(hosts: List[Dict[str, Any]], vms: List[Dict[str, Any]], cuts: Dict[Key, Dict[str, Any]], policy: Policy, x: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """One cluster (hosts / vms are its own). cuts: {(vCenter, VM): {"remove"} | {"vcpu", "ramGB"}}. x: health, datastores, facts, vsan as
    rollout reads them; contended = {cluster: bool}, growth = {cluster: {cpu, ram} in % a quarter},
    most = {cluster: {vcpu, ramGB} allocated at most in 30 days}, peak = {cluster: {cores, ramGB, days}}.
    None = the proposals change nothing here; {"why"} = ICO cannot say."""
    vc, name = key = (hosts[0]["vcenterKey"], hosts[0]["cluster"])
    mine = [(v, cuts[(vc, v["vm"])]) for v in vms if v.get("isPoweredOn") and (vc, v["vm"]) in cuts]
    if len(hosts) < 3 or not mine:
        return None
    out: Dict[str, Any] = {"vcenterKey": vc, "cluster": name, "hosts": len(hosts)}
    growth, peak = x["growth"].get(key), x["peak"].get(key)
    facts = x["facts"].get((vc, "cluster", name)) or {}
    out["why"] = ("có host đang bảo trì hoặc mất kết nối" if not all(pc._usable(h, x["health"]) for h in hosts) else
                  "cluster dùng vSAN" if any((vc, h["host"]) in x["vsan"] for h in hosts) else
                  "chưa có số đo nghẽn trong 24 giờ" if key not in x["contended"] else
                  "cluster đang nghẽn" if x["contended"][key] else
                  f"chưa đủ {PEAK_MIN_DAYS} ngày đo CPU / RAM thật đều đặn" if not peak or peak["days"] < PEAK_MIN_DAYS else
                  "chưa đủ 30 ngày để biết mức tăng" if not growth or None in growth.values() else
                  "chưa đọc được luật DRS" if "rules" not in facts else None)
    if out["why"]:
        return out
    gone = {v["vm"] for v, c in mine if c.get("remove")}
    size = {v["vm"]: {k: c[k] for k in ("vcpu", "ramGB") if k in c} for v, c in mine if not c.get("remove")}
    after = [{**v, **size.get(v["vm"], {})} for v in vms if v["vm"] not in gone]
    rest = lambda rows: _free(hosts, rows, x["health"], x["datastores"], x["facts"], facts["rules"])      # noqa: E731
    free = rest(after)
    if not free:
        return {**out, "why": "chưa có host nào chuyển hết VM đi được"}
    off = {f: max(0.0, most - sum(v.get(f) or 0 for v in vms if v.get("isPoweredOn"))) for f, most in x["most"][key].items()}
    k = _spare(hosts, after, free, facts["rules"], policy, growth, peak, off)
    today = _spare(hosts, vms, rest(vms), facts["rules"], policy, growth, peak, off)
    if k <= today:
        return None
    model = build_capacity_model([h for h in hosts if h not in free[:k]], after, policy)
    return {**out, "today": today, "after": k, "removeHosts": [h["host"] for h in free[:k]], "licenceCores": _licence_cores(free[:k]),
            "cpuPct": model["cpuPct"], "ramPct": model["ramPct"], "growth": growth,
            "removeVms": sorted(gone), "resizeVms": [{"vm": n, **s} for n, s in sorted(size.items())]}


def _peaks(db: Session, keys: List[str], now: dt.datetime) -> Dict[Key, Dict[str, float]]:
    """The highest CPU (cores) and RAM (GB) each cluster really used in one read of the last 30 days, summed in SQL per read."""
    from ..models import HostSnapshot as H
    rows = (db.query(H.vcenter_key, H.cluster, func.min(H.captured_at), func.sum(H.cores * H.cpu_usage_pct_raw / 100), func.sum(H.ram_gb * H.ram_usage_pct_raw / 100))
            .filter(H.vcenter_key.in_(keys), H.captured_at >= now - dt.timedelta(days=PEAK_DAYS)).group_by(H.run_id, H.vcenter_key, H.cluster))
    got = defaultdict(list)
    for vc, cl, at, cores, ram in rows:
        if cores and ram:                    # a source that does not say how busy its hosts are is not an idle one
            got[(vc, cl)].append((at.date(), cores, ram))
    return {k: {"cores": max(r[1] for r in v), "ramGB": max(r[2] for r in v), "days": sum(n >= DAY_READS for n in Counter(r[0] for r in v).values())} for k, v in got.items()}


def _growth(db: Session, keys: List[str], now: dt.datetime) -> Tuple[Dict[Key, Dict[str, Optional[float]]], Dict[Key, Dict[str, float]]]:
    """(growth, most allocated in 30 days) per cluster, one point a day."""
    from ..history import daily_latest
    from ..models import ClusterAggregate
    series = defaultdict(list)
    for r in daily_latest(db, now - dt.timedelta(days=TREND_DAYS), ClusterAggregate.vcenter_key.in_(keys)):
        series[(r.vcenter_key, r.cluster)].append({"date": r.captured_at.date().isoformat(), "usedVcpu": r.used_vcpu, "usedRamGB": r.used_ram_gb})
    pick = {"cpu": "usedVcpu", "ram": "usedRamGB"}
    out = {k: {g: planning._quarterly_growth_from_series(s, f) for g, f in pick.items()} for k, s in series.items()}
    since = (now - dt.timedelta(days=PEAK_DAYS)).date().isoformat()
    most = {k: {g: max((p[f] or 0 for p in s if p["date"] >= since), default=0) for g, f in (("vcpu", "usedVcpu"), ("ramGB", "usedRamGB"))} for k, s in series.items()}
    return {k: {g: None if v is None else max(0.0, v) for g, v in got.items()} for k, got in out.items()}, most


def cuts_of(picked: List[Any], ram_after: Dict[Key, int]) -> Dict[Key, Dict[str, Any]]:
    """What reclaim.rightsizing proposes, priced or not, as changes to the inventory."""
    out: Dict[Key, Dict[str, Any]] = {}
    for kind, f, after in picked:
        out[(f.get("vcenterKey") or "", f["entity"])] = {"vcpu": after} if kind == "rightsize" else {"remove": True}
    for k, ram in ram_after.items():
        out.setdefault(k, {})["ramGB"] = ram
    return out


def report(db: Session, cuts: Dict[Key, Dict[str, Any]], now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """{"rows": clusters where the clean-up frees hosts, most first, "unsure": clusters with proposals ICO cannot judge, with why}."""
    from .. import data_access
    from ..baseline.service import placement
    from ..config import get_settings
    from ..contention import rules as R, service as contention
    from ..contention.models import ContentionState as S
    from ..prechange.service import host_state
    now = now or dt.datetime.utcnow()
    keys = sorted({c.key for c in get_settings().vmware_vcenters()} & {vc for vc, _vm in cuts})
    if not keys:
        return {"rows": [], "unsure": []}
    all_hosts, all_vms, _ = data_access.get_latest_combined(db, keys, include_import=False)
    twice = {k for k, n in Counter((v.get("vcenterKey"), v["vm"]) for v in all_vms).items() if n > 1}      # two VMs of one name: not told apart
    cuts = {k: c for k, c in cuts.items() if k not in twice}
    health, datastores, vsan = host_state(db, keys)
    seen = R.clusters([contention._row(s) for s in db.query(S).filter(S.kind == "vm", S.vcenter_key.in_(keys), S.captured_at >= now - FRESH)])
    growth, most = _growth(db, keys, now)
    x = {"health": health, "datastores": datastores, "vsan": vsan, "facts": placement(db, keys, now), "peak": _peaks(db, keys, now),
         "growth": growth, "most": most, "contended": {(c["vcenterKey"], c["cluster"]): c["level"] != "ok" for c in seen}}
    hosts, vms = defaultdict(list), defaultdict(list)
    for h in all_hosts:
        hosts[(h["vcenterKey"], h.get("cluster"))].append(h)
    for v in all_vms:
        vms[(v["vcenterKey"], v.get("cluster"))].append(v)
    policy = data_access.get_effective_policy(db, get_settings())
    got = [r for k, hs in sorted(hosts.items(), key=lambda i: (i[0][0], i[0][1] or "")) if k[1] for r in [cluster(hs, vms[k], cuts, policy, x)] if r]
    return {"rows": sorted((r for r in got if not r["why"]), key=lambda r: -r["after"]), "unsure": [r for r in got if r["why"]]}
