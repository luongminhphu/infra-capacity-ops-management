"""Contention — storage (latest state + metrics history) and the one report every consumer reads (page, cards, Inbox)."""
import datetime as dt
import json
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..timeutil import iso_z
from .. import metrics
from ..cmdb.models import vc_key
from ..cmdb.registry import chunks
from ..models import MetricPoint
from ..scope import in_vm_scope
from ..shared.levels import worst, LEVEL_RANK
from ..shared.text import percentile
from . import rules as R
from .models import ContentionState

METRICS = (("readyPct", "ready_pct"), ("costopPct", "costop_pct"), ("balloonMB", "balloon_mb"), ("swappedMB", "swapped_mb"),
           ("latencyMs", "latency_ms"), ("limitedPct", "limited_pct"), ("activeMB", "active_mb"), ("dropPct", "drop_pct"),
           ("cpuPct", "cpu_pct"))
RECORDED = {"vm": ("readyPct", "costopPct", "latencyMs"), "host": ("latencyMs", "balloonMB")}   # history (charts); balloon / swap
# of VMs are judged on the consecutive-sync counters, which keeps the volume at 3 points per VM and sync


def store(db: Session, vcenter_key: str, extras: Dict[str, Any], now: Optional[dt.datetime] = None) -> int:
    """Replace the latest figures of one vCenter and record them in metrics.py. extras["perf"] None = not readable this round
    (previous state kept); missing = a source without counters (cleared). Caller commits."""
    if "perf" in (extras or {}) and extras["perf"] is None:
        return 0
    perf = (extras or {}).get("perf") or {}
    now = now or dt.datetime.utcnow()
    prev = {(s.kind, s.name): {**_row(s), "hotSince": s.hot_since}
            for s in db.query(ContentionState).filter(ContentionState.vcenter_key == vcenter_key)}
    db.query(ContentionState).filter(ContentionState.vcenter_key == vcenter_key).delete(synchronize_session=False)
    rows, points = [], {"vm": [], "host": []}
    for kind, items, name_key in (("vm", perf.get("vms") or [], "vm"), ("host", perf.get("hosts") or [], "host")):
        for it in items:
            name = str(it[name_key])[:255]
            was = prev.get((kind, name), it)          # a demo row brings its own past to the first sync
            row = {"vcenter_key": vcenter_key, "kind": kind, "name": name, "cluster": it.get("cluster"), "host": it.get("host"),
                   "vcpu": it.get("vcpu"), "captured_at": now, "luns": json.dumps(it["luns"]) if it.get("luns") else None}
            polls = {"balloonPolls": (it.get("balloonMB") or 0) > 0, "swapPolls": (it.get("swappedMB") or 0) > 0,
                     "dropPolls": (it.get("dropPct") or 0) >= R.DROP}
            polls = {k: (was.get(k) or 0) + 1 if on else 0 for k, on in polls.items()}
            row.update(balloon_polls=polls["balloonPolls"], swap_polls=polls["swapPolls"], drop_polls=polls["dropPolls"], hot_since=None)
            if R.assess({**it, **polls})[0] != "ok":
                row["hot_since"] = now if was.get("level") == "ok" else was.get("hotSince")
            for key, col in METRICS:
                row[col] = it.get(key)
                if key in RECORDED[kind] and it.get(key) is not None:
                    points[kind].append((vc_key(vcenter_key, name), key, it[key]))
            rows.append(row)
    db.bulk_insert_mappings(ContentionState, rows)
    for kind, pts in points.items():
        metrics.record(db, kind, pts, now)
    metrics.record(db, "cluster", [(vc_key(vcenter_key, cl), k, v) for cl, f in R.cluster_figures(perf.get("vms") or []).items()
                                   for k, v in f.items()], now)
    return len(rows)


def _row(s: ContentionState) -> Dict[str, Any]:
    r = {"kind": s.kind, "name": s.name, "vcenterKey": s.vcenter_key, "cluster": s.cluster, "host": s.host, "vcpu": s.vcpu,
         "balloonPolls": s.balloon_polls, "swapPolls": s.swap_polls, "dropPolls": s.drop_polls or 0, "hotSince": iso_z(s.hot_since),
         **{k: getattr(s, c) for k, c in METRICS}}
    r["level"], r["reasons"] = R.assess(r)
    return r


def report(db: Session, osc=None) -> Dict[str, Any]:
    """osc (owner filter): the VMs of the selected systems, the hosts they run on, and the cluster findings of their
    clusters (a cluster finding is still measured on all of its VMs)."""
    from .. import vm_ip
    rows = [_row(s) for s in db.query(ContentionState)]
    vms = [r for r in rows if r["kind"] == "vm"]
    hosts = [r for r in rows if r["kind"] == "host"]
    clusters = R.clusters(vms)
    fp = osc.footprint(db) if osc is not None else None
    if fp is not None:
        vms = [r for r in vms if in_vm_scope(fp["resolved"], {"vm": r["name"], "vcenterKey": r["vcenterKey"]})]
        hosts = [r for r in hosts if (r["vcenterKey"] or "", (r["name"] or "").lower()) in fp["hosts"]]
        clusters = [c for c in clusters if (c["vcenterKey"] or "", c["cluster"]) in fp["clusters"]]
    vm_ip.attach(db, vms, vm_key="name")
    rank = lambda r: (LEVEL_RANK[r["level"]], -(r.get("readyPct") or 0), r["name"])  # noqa: E731
    vms.sort(key=rank)
    hosts.sort(key=lambda r: (LEVEL_RANK[r["level"]], -(r.get("latencyMs") or 0), r["name"]))
    captured = db.query(func.max(ContentionState.captured_at)).scalar()
    return {"vms": vms, "hosts": hosts, "clusters": clusters, "ownerScope": osc.describe(db) if fp is not None else "",
            "summary": {"level": worst("ok", *(r["level"] for r in vms + hosts + clusters)), "vms": len(vms), "hosts": len(hosts), "hotVms": sum(1 for r in vms if r["level"] != "ok"),
                        "badVms": sum(1 for r in vms if r["level"] == "bad"), "hotHosts": sum(1 for r in hosts if r["level"] != "ok"),
                        "capturedAt": captured.isoformat() + "Z" if captured else None},
            "thresholds": {"ready": R.READY, "costop": R.COSTOP, "latency": R.LATENCY, "sustained": R.SUSTAINED,
                           "clusterSharePct": R.CLUSTER_SHARE * 100}}


def p95s(db: Session, windows: Dict[Any, Any], min_points: int = 1, names: Tuple[str, ...] = ("readyPct", "costopPct")) -> Dict[Any, Dict[str, float]]:
    """{(vCenter, VM): {metric: p95}} over its own (start, end] window, from the raw points; fewer than min_points = left out."""
    ids = {vc_key(vc, name): (vc, name) for vc, name in windows}
    points: Dict[Any, Dict[str, List[float]]] = {}
    M = MetricPoint
    for part in chunks(list(ids)):
        q = db.query(M.entity, M.metric, M.at, M.value).filter(M.kind == "vm", M.metric.in_(names), M.entity.in_(part), M.at > min(w[0] for w in windows.values()))
        for entity, metric, at, value in q:
            start, end = windows[ids[entity]]
            if start < at <= end:
                points.setdefault(ids[entity], {}).setdefault(metric, []).append(value)
    return {k: {m: percentile(v, 95) for m, v in got.items() if len(v) >= min_points} for k, got in points.items()}


def shortages(db: Session) -> Dict[str, Any]:
    """Who waits now, for the proposals that would help (showback/reclaim.helps): cpu / ram = {(vCenter, host): VM names}, costop = {(vCenter, VM): %}."""
    out: Dict[str, Any] = {"cpu": {}, "ram": {}, "costop": {}}
    S = ContentionState
    for vc, name, host, ready, limited, costop, balloon, swap in db.query(S.vcenter_key, S.name, S.host, S.ready_pct, S.limited_pct, S.costop_pct, S.balloon_polls,
                                                                         S.swap_polls).filter(S.kind == "vm"):
        if (costop or 0) >= R.COSTOP[0]:
            out["costop"][(vc, name)] = costop
        if host and ((ready or 0) - (limited or 0) >= R.READY[0] or (costop or 0) >= R.COSTOP[0]):
            out["cpu"].setdefault((vc, host), set()).add(name)
        if host and max(balloon, swap) >= R.SUSTAINED:
            out["ram"].setdefault((vc, host), set()).add(name)
    return out


def for_entity(db: Session, kind: str, name: str, vcenter_key: str) -> Optional[Dict[str, Any]]:
    s = (db.query(ContentionState).filter(ContentionState.vcenter_key == (vcenter_key or ""), ContentionState.kind == kind,
                                          ContentionState.name == name).first())
    return _row(s) if s else None


def of_cluster(db: Session, vcenter_key: str, cluster: str) -> Tuple[List[Dict[str, Any]], Optional[dt.datetime]]:
    """(rows of the VMs and hosts of one cluster and of whatever waits for its disk in the vCenter: they may share a datastore, when they were measured)."""
    S = ContentionState
    got = db.query(S).filter(S.vcenter_key == vcenter_key, or_(S.cluster == cluster, S.latency_ms >= R.LATENCY[0])).all()
    return [_row(s) for s in got], max((s.captured_at for s in got), default=None)


def history(db: Session, kind: str, name: str, vcenter_key: str, days: int, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """Series of one VM / host for the chart (raw, hourly or daily from metrics.py by window)."""
    now = now or dt.datetime.utcnow()
    e = vc_key(vcenter_key, name)
    since = now - dt.timedelta(days=days)
    return {k: [[iso_z(t), round(v, 2)] for t, v in metrics.series(db, kind, [e], k, since, now)[e]]
            for k in RECORDED[kind]}


HEATMAP = {"readyP95": ("%", R.READY), "costopP95": ("%", R.COSTOP),
           "contendedPct": ("%", (R.CLUSTER_SHARE * 50, R.CLUSTER_SHARE * 100))}   # warn = half the cluster-finding share


def heatmap(db: Session, metric: str, days: int, osc=None, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """Cluster x hour grid from the `cluster` series (one metrics.series call). values = [[clusterIndex, hourIndex, value]];
    hours are the distinct points present (hourly / daily tier by window)."""
    unit, (warn, bad) = HEATMAP[metric]
    now = now or dt.datetime.utcnow()
    fp = osc.footprint(db) if osc is not None else None
    clusters = [{"key": vc_key(vc, cl), "name": cl, "vcenter": vc} for vc, cl in
                db.query(ContentionState.vcenter_key, ContentionState.cluster)
                .filter(ContentionState.kind == "vm", ContentionState.cluster.isnot(None)).distinct().order_by(ContentionState.cluster)
                if fp is None or (vc or "", cl) in fp["clusters"]]
    ser = metrics.series(db, "cluster", [c["key"] for c in clusters], metric, now - dt.timedelta(days=days), now)
    hours = sorted({t for pts in ser.values() for t, _ in pts})
    idx = {t: j for j, t in enumerate(hours)}
    values = [[i, idx[t], round(v, 2)] for i, c in enumerate(clusters) for t, v in ser[c["key"]]]
    return {"metric": metric, "unit": unit, "clusters": clusters, "hours": [iso_z(t) for t in hours],
            "values": values, "thresholds": {"warn": warn, "bad": bad}}
