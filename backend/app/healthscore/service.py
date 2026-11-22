"""Health score — open events / incidents → clusters and systems through the CI graph, daily history in metrics.py.

Cluster: events of the cluster CI, its hosts (member_of), the VMs on those hosts (hosted_on) and the datastores those VMs use.
System:  events of its VMs (system_members), of the hosts running them and of those hosts' clusters (the infrastructure it runs on).
Open incidents (G5) count once per entity through their CI (component "incidents")."""
import datetime as dt
import json
from collections import defaultdict
from typing import Any, Dict, List, Optional, Set

from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import metrics
from . import calc
from ..timeutil import to_vn_date, vn_day_start

SOURCE_PAGE = {"capacity": "dashboard", "datastore": "infra-ds", "snapshot": "infra-snap", "storage": "infra-storage", "contention": "cap-contention",
               "config": "infra-config", "lifecycle": "infra-lifecycle", "backup": "bk-clients", "dr": "bk-dr", "health": "infra-health",
               "hardware": "hardware", "alarm": "infra-alarm", "incident": "incidents"}


def available(db: Session) -> List[str]:
    """Components whose sources exist: VMware-only reads (contention, config, lifecycle) need a VMware vCenter; backup needs the
    Backup module and a NetBackup source."""
    from ..config import get_settings
    from ..features import get_features, is_on
    s = get_settings()
    vmware = any(getattr(c, "platform", "vmware") == "vmware" for c in s.vcenters())
    out = ["capacity", "hardware", "incidents"]
    if vmware:
        out += ["contention", "config", "lifecycle"]
    if is_on(get_features(db), "backup") and s.netbackups():
        out.append("backup")
    return out


def _graph(db: Session):
    from ..cmdb.models import Ci, CiLink
    cis = {cid: (t, name, json.loads(attrs or "{}")) for cid, t, name, attrs in
           db.query(Ci.id, Ci.type, Ci.name, Ci.attrs).filter(Ci.status == "active", Ci.type.in_(("vm", "hypervisor_host", "cluster", "datastore")))}
    host_of, cluster_of_host, ds_of = {}, {}, defaultdict(set)
    for f, t, rel in db.query(CiLink.from_ci, CiLink.to_ci, CiLink.relation).filter(CiLink.relation.in_(("hosted_on", "member_of", "stored_on"))):
        if f not in cis or t not in cis:
            continue
        if rel == "hosted_on":
            host_of[f] = t
        elif rel == "member_of":
            cluster_of_host[f] = t
        else:
            ds_of[f].add(t)
    return cis, host_of, cluster_of_host, ds_of


def _events(db: Session) -> Dict[int, List[Dict[str, Any]]]:
    from ..events.models import OpsEventOpen, OpsIncident
    out: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    for e in db.query(OpsEventOpen).filter(OpsEventOpen.ci_id.isnot(None)):
        out[e.ci_id].append({"source": e.source, "level": e.level, "title": e.title, "key": e.event_key, "page": SOURCE_PAGE.get(e.source)})
    for i in db.query(OpsIncident).filter(OpsIncident.status != "resolved", OpsIncident.ci_id.isnot(None)):
        out[i.ci_id].append({"source": "incident", "level": i.peak_level, "title": f"Sự cố #{i.id}: {i.title}", "key": f"incident:{i.id}",
                             "page": "incidents"})
    return out


def _collect(cis: Set[int], events: Dict[int, List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    seen, out = set(), []
    for c in cis:
        for e in events.get(c, []):
            if e["key"] not in seen:
                seen.add(e["key"])
                out.append(e)
    return out


def report(db: Session, osc=None) -> Dict[str, Any]:
    """osc (owner filter): the systems selected, and the clusters that run one of their VMs (scored whole)."""
    from ..owners.models import System, SystemMember
    av = available(db)
    cis, host_of, cluster_of_host, ds_of = _graph(db)
    events = _events(db)
    members: Dict[int, Set[int]] = defaultdict(set)              # cluster CI → every CI counted for it
    for cid, (t, _n, _a) in cis.items():
        if t == "cluster":
            members[cid].add(cid)
        elif t == "hypervisor_host" and cid in cluster_of_host:
            members[cluster_of_host[cid]].add(cid)
        elif t == "vm" and host_of.get(cid) in cluster_of_host:
            cl = cluster_of_host[host_of[cid]]
            members[cl] |= {cid} | ds_of.get(cid, set())
    clusters = []
    for cl, ids in members.items():
        _t, name, attrs = cis[cl]
        r = calc.score(_collect(ids, events), av)
        clusters.append({"ciId": cl, "name": name, "vcenterKey": attrs.get("vcenterKey") or "", "entity": f"cluster:{cl}",
                         "vms": sum(1 for i in ids if cis[i][0] == "vm"), **r})
    sys_cis: Dict[int, Set[int]] = defaultdict(set)
    for sid, vm in db.query(SystemMember.system_id, SystemMember.ci_id):
        if vm in cis:
            host = host_of.get(vm)
            sys_cis[sid] |= {vm} | ({host, cluster_of_host[host]} if host in cluster_of_host else {host} if host else set())
    systems = []
    for s in db.query(System).filter(System.status == "active"):
        ids = sys_cis.get(s.id, set())
        r = calc.score(_collect(ids, events), av)
        systems.append({"id": s.id, "code": s.code, "name": s.name, "criticality": s.criticality, "entity": f"system:{s.id}",
                        "vms": sum(1 for i in ids if cis.get(i, ("",))[0] == "vm"), **r})
    fp = osc.footprint(db) if osc is not None else None
    if fp is not None:
        clusters = [c for c in clusters if members[c["ciId"]] & fp["ciIds"]]
        systems = [s for s in systems if s["id"] in fp["systemIds"]]
    key = lambda x: (x["score"], x.get("name") or "")  # noqa: E731
    clusters.sort(key=key)
    systems.sort(key=key)
    return {"clusters": clusters, "systems": systems, "available": av, "weights": {k: w for k, _l, w, _s in calc.COMPONENTS},
            "ownerScope": osc.describe(db) if fp is not None else ""}


def maybe_record(now: Optional[dt.datetime] = None) -> Optional[Dict[str, int]]:
    """Leader job: one score point per cluster / system and day (metrics kind "score") for the 90-day trend; None = done today."""
    from ..database import SessionLocal
    from ..models import MetricPoint
    now = now or dt.datetime.utcnow()
    day = vn_day_start(now)                  # one point per Việt Nam day, not per UTC day (07:00 → 07:00 VN)
    with SessionLocal() as db:
        if db.query(func.count(MetricPoint.id)).filter(MetricPoint.kind == "score", MetricPoint.at >= day).scalar():
            return None
        rep = report(db)
        pts = [(x["entity"], "score", x["score"]) for x in rep["clusters"] + rep["systems"]]
        metrics.record(db, "score", pts, now)
        db.commit()
        return {"points": len(pts)}


def history(db: Session, entities: List[str], days: int = 90, now: Optional[dt.datetime] = None) -> Dict[str, List[List[Any]]]:
    now = now or dt.datetime.utcnow()
    got = metrics.series(db, "score", entities, "score", now - dt.timedelta(days=days), now)
    return {e: [[to_vn_date(t).isoformat(), round(v, 1)] for t, v in pts] for e, pts in got.items()}
