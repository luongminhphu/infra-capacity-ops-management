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

from .. import metrics, vm_ip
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


_GRAPH_TYPES = ("vm", "hypervisor_host", "cluster", "datastore")


def _links(rows, cis):
    """(host_of, cluster_of_host, ds_of) from link rows (from, to, relation), keeping the links whose two ends are in `cis`."""
    host_of, cluster_of_host, ds_of = {}, {}, defaultdict(set)
    for f, t, rel in rows:
        if f not in cis or t not in cis:
            continue
        if rel == "hosted_on":
            host_of[f] = t
        elif rel == "member_of":
            cluster_of_host[f] = t
        else:
            ds_of[f].add(t)
    return host_of, cluster_of_host, ds_of


def _graph(db: Session):
    from ..cmdb.models import Ci, CiLink, primary_links
    cis = {cid: (t, name, json.loads(attrs or "{}")) for cid, t, name, attrs in
           db.query(Ci.id, Ci.type, Ci.name, Ci.attrs).filter(Ci.status == "active", Ci.type.in_(_GRAPH_TYPES))}
    rows = db.query(CiLink.from_ci, CiLink.to_ci, CiLink.relation).filter(CiLink.relation.in_(("hosted_on", "member_of", "stored_on")), primary_links())
    return (cis, *_links(rows, cis))


def _hop(db: Session, rel: str, col: str, ids: Set[int]) -> List[tuple]:
    """Links of one relation whose `col` end (from_ci / to_ci) is in ids — filtered in SQL, so one entity never reads the whole graph."""
    from ..cmdb.models import CiLink, primary_links
    c = getattr(CiLink, col)
    return [(f, t, rel) for f, t in db.query(CiLink.from_ci, CiLink.to_ci).filter(CiLink.relation == rel, c.in_(ids or [-1]), primary_links())]


def _cis(db: Session, ids: Set[int], attrs_of: Set[int]):
    """The graph CIs among `ids`; attrs are parsed only for those in attrs_of."""
    from ..cmdb.models import Ci
    return {cid: (t, name, json.loads(attrs or "{}") if cid in attrs_of else {}) for cid, t, name, attrs in
            db.query(Ci.id, Ci.type, Ci.name, Ci.attrs).filter(Ci.id.in_(ids or [-1]), Ci.status == "active", Ci.type.in_(_GRAPH_TYPES))}


def _events(db: Session, ci_ids: Optional[Set[int]] = None) -> Dict[int, List[Dict[str, Any]]]:
    """Open events and incidents by CI id (only `ci_ids` when given)."""
    from ..events.models import OpsEventOpen, OpsIncident
    out: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    ev_q = db.query(OpsEventOpen).filter(OpsEventOpen.ci_id.isnot(None))
    inc_q = db.query(OpsIncident).filter(OpsIncident.status != "resolved", OpsIncident.ci_id.isnot(None))
    if ci_ids is not None:
        ev_q, inc_q = ev_q.filter(OpsEventOpen.ci_id.in_(ci_ids or [-1])), inc_q.filter(OpsIncident.ci_id.in_(ci_ids or [-1]))
    for e in ev_q:
        out[e.ci_id].append({"source": e.source, "level": e.level, "title": e.title, "key": e.event_key, "page": SOURCE_PAGE.get(e.source)})
    for i in inc_q:
        out[i.ci_id].append({"source": "incident", "level": i.peak_level, "title": f"Sự cố #{i.id}: {i.title}", "key": f"incident:{i.id}",
                             "page": "incidents"})
    return out


def _with_ip(db: Session, events: Dict[int, List[Dict[str, Any]]]) -> Dict[int, List[Dict[str, Any]]]:
    """The IP of the VM next to each of its events (VM lists always carry it)."""
    from ..cmdb.models import Ci
    vms = db.query(Ci.id, Ci.name, Ci.attrs).filter(Ci.type == "vm", Ci.id.in_(list(events) or [-1]))
    for r in vm_ip.attach(db, [{"ci": i, "vm": n, "vcenterKey": json.loads(a or "{}").get("vcenterKey")} for i, n, a in vms]):
        for e in events[r["ci"]]:
            e["ip"] = r["ip"]
    return events


def _collect(cis: Set[int], events: Dict[int, List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    seen, out = set(), []
    for c in cis:
        for e in events.get(c, []):
            if e["key"] not in seen:
                seen.add(e["key"])
                out.append(e)
    return out


def _with_lifecycle(db: Session, cis, events: Dict[int, List[Dict[str, Any]]]) -> Set[str]:
    """ESXi past / near its end of support and open VMSAs, on the cluster of the host. The events themselves are one per product line / advisory for
    the whole site and have no CI. Each counts once per cluster, however many of its hosts are concerned. Returns the event keys counted whole
    (every object of the event is an ESXi host of a cluster in `cis`)."""
    from ..inbox import _key, _slow_burn
    from ..lifecycle import service as lifecycle
    from ..shared.levels import worst
    rep = lifecycle.report(db)
    cluster = {(a.get("vcenterKey") or "", name): c for c, (t, name, a) in cis.items() if t == "cluster"}
    seen: Dict[Any, List[tuple]] = defaultdict(list)          # (cluster CI, event key) → (level, text, host)
    loose: Set[str] = set()
    for r in [r for r in rep["lifecycle"] if r["level"] in calc.FACTOR] + rep["vmsa"]:
        vmsa = r.get("vmsa")
        key = _key("lc", "vmsa", vmsa) if vmsa else _key("lc", "eogs", r["product"], r["line"])
        c = cluster.get((r["vcenterKey"], r.get("cluster"))) if r["product"] == "esxi" else None
        if c is None:
            loose.add(key)
        else:
            text = f"chưa vá {vmsa} (CVSS {r['cvss']:g})" if vmsa else f"{r['line']} " + ("đã hết hỗ trợ" if r["daysLeft"] < 0 else f"hết hỗ trợ sau {r['daysLeft']} ngày")
            seen[(c, key)].append((_slow_burn(r["level"]), text, r["name"]))
    for (c, key), rows in seen.items():
        events[c].append({"source": "lifecycle", "level": worst(*(lv for lv, _t, _h in rows)), "key": key, "page": SOURCE_PAGE["lifecycle"],
                          "title": f"{len({h for _l, _t, h in rows})} host ESXi {rows[0][1]}"})
    return {key for _c, key in seen} - loose


def _cluster_members(cis, host_of, cluster_of_host, ds_of) -> Dict[int, Set[int]]:
    """cluster CI → every CI counted for it."""
    members: Dict[int, Set[int]] = defaultdict(set)
    for cid, (t, _n, _a) in cis.items():
        if t == "cluster":
            members[cid].add(cid)
        elif t == "hypervisor_host" and cid in cluster_of_host:
            members[cluster_of_host[cid]].add(cid)
        elif t == "vm" and host_of.get(cid) in cluster_of_host:
            cl = cluster_of_host[host_of[cid]]
            members[cl] |= {cid} | ds_of.get(cid, set())
    return members


def _cluster_row(cl: int, ids: Set[int], cis, events, av) -> Dict[str, Any]:
    _t, name, attrs = cis[cl]
    return {"ciId": cl, "name": name, "vcenterKey": attrs.get("vcenterKey") or "", "entity": f"cluster:{cl}",
            "vms": sum(1 for i in ids if cis[i][0] == "vm"), **calc.score(_collect(ids, events), av)}


def _system_cis(rows, cis, host_of, cluster_of_host) -> Dict[int, Set[int]]:
    """system id → its VMs, the hosts running them and those hosts' clusters. rows = (system id, VM CI id)."""
    out: Dict[int, Set[int]] = defaultdict(set)
    for sid, vm in rows:
        if vm in cis:
            host = host_of.get(vm)
            out[sid] |= {vm} | ({host, cluster_of_host[host]} if host in cluster_of_host else {host} if host else set())
    return out


def _system_row(s, ids: Set[int], cis, events, av) -> Dict[str, Any]:
    return {"id": s.id, "code": s.code, "name": s.name, "criticality": s.criticality, "entity": f"system:{s.id}",
            "vms": sum(1 for i in ids if cis.get(i, ("",))[0] == "vm"), **calc.score(_collect(ids, events), av)}


def _outside(db: Session, counted: Set[int], keys: Set[str]) -> List[Dict[str, Any]]:
    """Open warn / bad / crit events no score counts, one row per source, worst first: no CI, a CI outside every cluster / active
    system, or a source no component reads (endpoint…) — and not those of a hidden module. keys = events without a CI that _with_lifecycle counted."""
    from ..events.models import OpsEventOpen
    from ..events.service import _hidden_sources
    from ..inbox import SOURCE_LABELS
    from ..shared.levels import LEVEL_RANK, worst
    by: Dict[str, Dict[str, Any]] = {}
    q = db.query(OpsEventOpen).filter(OpsEventOpen.level.in_(("warn", "bad", "crit")))
    hidden = _hidden_sources(db)
    if hidden:
        q = q.filter(OpsEventOpen.source.notin_(hidden))
    for e in q.order_by(OpsEventOpen.id):
        if (e.ci_id in counted or e.event_key in keys) and e.source in calc.SOURCE_COMPONENT:
            continue
        r = by.setdefault(e.source, {"source": e.source, "label": SOURCE_LABELS.get(e.source, e.source), "level": e.level, "count": 0, "sample": e.title})
        if worst(r["level"], e.level) != r["level"]:
            r["level"], r["sample"] = e.level, e.title
        r["count"] += 1
    return sorted(by.values(), key=lambda r: (LEVEL_RANK[r["level"]], r["label"]))


def report(db: Session, osc=None) -> Dict[str, Any]:
    """osc (owner filter): the systems selected, and the clusters that run one of their VMs (scored whole)."""
    from ..owners.models import System, SystemMember
    av = available(db)
    cis, host_of, cluster_of_host, ds_of = _graph(db)
    events = _with_ip(db, _events(db))
    lifecycle = _with_lifecycle(db, cis, events)
    members = _cluster_members(cis, host_of, cluster_of_host, ds_of)
    clusters = [_cluster_row(cl, ids, cis, events, av) for cl, ids in members.items()]
    sys_cis = _system_cis(db.query(SystemMember.system_id, SystemMember.ci_id), cis, host_of, cluster_of_host)
    systems = [_system_row(s, sys_cis.get(s.id, set()), cis, events, av) for s in db.query(System).filter(System.status == "active")]
    fp = osc.footprint(db) if osc is not None else None
    if fp is None:
        outside = _outside(db, set().union(*members.values(), *(sys_cis.get(s["id"], set()) for s in systems)), lifecycle)
    else:
        clusters = [c for c in clusters if members[c["ciId"]] & fp["ciIds"]]
        systems = [s for s in systems if s["id"] in fp["systemIds"]]
        outside = []                                  # infrastructure-wide items are not an owner's
    key = lambda x: (x["score"], x.get("name") or "")  # noqa: E731
    clusters.sort(key=key)
    systems.sort(key=key)
    return {"clusters": clusters, "systems": systems, "outside": outside, "available": av, "weights": {k: w for k, _l, w, _s in calc.COMPONENTS},
            "ownerScope": osc.describe(db) if fp is not None else ""}


def entity(db: Session, ci: Optional[int] = None, system: Optional[int] = None) -> Optional[Dict[str, Any]]:
    """The report() row of one cluster (CI id) or one system, reading only the CIs, links and events that row needs; None = unknown."""
    from ..owners.models import System, SystemMember
    if ci:
        member_rows = _hop(db, "member_of", "to_ci", {ci})
        hosts = {f for f, _t, _r in member_rows}
        vm_rows = _hop(db, "hosted_on", "to_ci", hosts)
        vms = {f for f, _t, _r in vm_rows}
        ds_rows = _hop(db, "stored_on", "from_ci", vms)
        ids = {ci} | hosts | vms | {t for _f, t, _r in ds_rows}
        cis = _cis(db, ids, {ci})
        host_of, cluster_of_host, ds_of = _links(vm_rows + ds_rows + member_rows, cis)
        if ci not in cis or cis[ci][0] != "cluster":
            return None
        members = _cluster_members(cis, host_of, cluster_of_host, ds_of)
        events = _with_ip(db, _events(db, set(cis)))
        _with_lifecycle(db, cis, events)
        return _cluster_row(ci, members[ci], cis, events, available(db))
    s = db.query(System).filter(System.id == system, System.status == "active").first() if system else None
    if s is None:
        return None
    mrows = [(sid, vm) for sid, vm in db.query(SystemMember.system_id, SystemMember.ci_id).filter(SystemMember.system_id == s.id)]
    vms = {vm for _s, vm in mrows}
    host_rows = _hop(db, "hosted_on", "from_ci", vms)
    hosts = {t for _f, t, _r in host_rows}
    cl_rows = _hop(db, "member_of", "from_ci", hosts)
    clusters = {t for _f, t, _r in cl_rows}
    cis = _cis(db, vms | hosts | clusters, clusters)
    host_of, cluster_of_host, _ds = _links(host_rows + cl_rows, cis)
    ids = _system_cis(mrows, cis, host_of, cluster_of_host).get(s.id, set())
    events = _with_ip(db, _events(db, set(cis)))
    _with_lifecycle(db, cis, events)
    return _system_row(s, ids, cis, events, available(db))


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
