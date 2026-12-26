"""Hồ sơ hệ thống — one shared view of a system across every module (one source of numbers for the system dialog, the owner
portal, the monthly / review emails and Hỏi ICO).

Reads only what the leader already wrote each round — no module is recomputed here:
  * VMs of the system (system_members → CI attrs: power, size, host) + their current IP (correlation ip_binding);
  * where they run: host → physical server (ci_link hosted_on / runs_on) and datastore (stored_on);
  * the CI state = ops_event_open (open events per CI and source, written by events.run) for the VMs and what they run on;
  * open incidents (G5), reconciliation findings (đợt E), backup client links, Sophos agent (attrs.sophos).
Eight indexed queries whatever the size of the system.
"""
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Set

from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..cmdb.query import parse_attrs
from ..shared.levels import LEVEL_RANK, worst
from ..timeutil import to_iso_utc

FACETS = {   # event source → facet of the profile (label shown in the dialog)
    "capacity": "Capacity", "contention": "Nghẽn tài nguyên", "datastore": "Datastore", "guestdisk": "Ổ đĩa trong HĐH", "snapshot": "Snapshot VM",
    "alarm": "Alarm vCenter", "health": "Cảm biến host", "hardware": "Phần cứng", "storage": "Mảng lưu trữ",
    "backup": "Backup", "flex": "Flex Appliance", "dr": "Khôi phục & DR", "config": "Lệch cấu hình", "lifecycle": "Vòng đời & bản vá",
    "xcheck": "Đối soát dữ liệu", "endpoint": "Bảo vệ endpoint", "vcenter": "Event vCenter",
}


def related_cis(db: Session, system_ids: Optional[List[int]] = None) -> Dict[int, Set[int]]:
    """System id → its VM CIs + the hosts, physical servers and main datastores they run on / are stored on. Three queries for
    any number of systems (SLA of every system, maintenance windows, the profile)."""
    from ..cmdb.models import CiLink, primary_links
    from .models import SystemMember
    q = db.query(SystemMember.system_id, SystemMember.ci_id)
    if system_ids is not None:
        q = q.filter(SystemMember.system_id.in_(system_ids or [-1]))
    members = q.all()
    vms = {c for _s, c in members}
    down: Dict[int, Set[int]] = defaultdict(set)
    hosts: Set[int] = set()
    for f, t, rel in db.query(CiLink.from_ci, CiLink.to_ci, CiLink.relation).filter(
            CiLink.from_ci.in_(vms or {-1}), CiLink.relation.in_(("hosted_on", "stored_on")), primary_links()):
        down[f].add(t)
        if rel == "hosted_on":
            hosts.add(t)
    for f, t in db.query(CiLink.from_ci, CiLink.to_ci).filter(CiLink.relation == "runs_on", CiLink.from_ci.in_(hosts or {-1})):
        down[f].add(t)
    out: Dict[int, Set[int]] = defaultdict(set)
    for sid, vm in members:
        out[sid] |= {vm} | down[vm] | {s for h in down[vm] for s in down.get(h, ())}
    return out


def _sees(user):
    """Area filter of a full-app reader. None = the owner of these systems (cổng Owner): every module of their own systems."""
    from ..access import can_open
    return (lambda area: True) if user is None else (lambda area: can_open(user, area))


def build(db: Session, system_id: int, spend_ok: bool, user=None) -> Dict[str, Any]:
    from ..access.routes import SOURCE_AREA
    from ..cmdb.models import Ci, CiLink, primary_links
    from ..correlation.models import IpBinding, XcheckFinding
    from ..correlation.service import visible
    from ..events.models import OpsEventOpen, OpsIncident
    from ..events.service import on_storage_of
    from .models import SystemMember
    vm_ids = [c for (c,) in db.query(SystemMember.ci_id).filter(SystemMember.system_id == system_id)]
    if not vm_ids:
        return {"vms": [], "facets": [], "placement": {"host": [], "server": [], "datastore": []}, "level": "ok",
                "counts": {"vms": 0, "on": 0}, "incidents": [], "findings": []}
    links = db.query(CiLink.from_ci, CiLink.to_ci, CiLink.relation).filter(CiLink.from_ci.in_(vm_ids), primary_links()).all()
    host_of = {f: t for f, t, r in links if r == "hosted_on"}
    ds_of = defaultdict(list)
    backed = {f for f, _t, r in links if r == "protected_by"}
    for f, t, r in links:
        if r == "stored_on":
            ds_of[f].append(t)
    server_of = dict(db.query(CiLink.from_ci, CiLink.to_ci).filter(CiLink.relation == "runs_on",
                                                                     CiLink.from_ci.in_(set(host_of.values()) or {-1})))
    related: Set[int] = set(vm_ids) | set(host_of.values()) | set(server_of.values()) | {d for v in ds_of.values() for d in v}
    cis = {cid: (typ, name, parse_attrs(a)) for cid, typ, name, a in db.query(Ci.id, Ci.type, Ci.name, Ci.attrs).filter(Ci.id.in_(related))}
    ips: Dict[int, str] = {}
    for cid, ip in (db.query(IpBinding.ci_id, IpBinding.ip).filter(IpBinding.ci_id.in_(vm_ids), IpBinding.ended_at.is_(None),
                                                                  IpBinding.role == "guest").order_by(IpBinding.ip)):
        ips.setdefault(cid, ip)
    sees = _sees(user)
    events = [e for e in db.query(OpsEventOpen.source, OpsEventOpen.ci_id, OpsEventOpen.level, OpsEventOpen.title).filter(
        OpsEventOpen.ci_id.in_(related)) if sees(SOURCE_AREA.get(e[0], "settings"))]
    incidents = (db.query(OpsIncident).filter(OpsIncident.status != "resolved",
                                              or_(OpsIncident.ci_id.in_(related), on_storage_of(related)))
                 .order_by(OpsIncident.opened_at.desc()).limit(50).all()) if sees("incidents") else []
    # named after what is shared: the title may be that of a VM of another system
    shared = dict(db.query(OpsEventOpen.incident_id, OpsEventOpen.title).filter(OpsEventOpen.source == "storage", OpsEventOpen.incident_id.in_(
        [i.id for i in incidents if i.ci_id not in related] or [-1])).order_by(OpsEventOpen.id))
    findings = (visible(db.query(XcheckFinding.code, XcheckFinding.rule, XcheckFinding.level, XcheckFinding.title, XcheckFinding.ci_id),
                        spend_ok)                           # Opex findings only for users who may see Chi phí
                .filter(XcheckFinding.state == "open", XcheckFinding.ci_id.in_(related), XcheckFinding.level != "info")
                .order_by(XcheckFinding.level, XcheckFinding.code).limit(100).all()) if sees("inventory") else []

    from ..endpoint.service import protected_vm_ids
    protected = protected_vm_ids(db)
    vms: List[Dict[str, Any]] = []
    for v in vm_ids:
        typ, name, a = cis.get(v, ("vm", f"#{v}", {}))
        h = host_of.get(v)
        vms.append({"ciId": v, "name": name, "ip": ips.get(v), "vcenterKey": a.get("vcenterKey"), "cluster": a.get("cluster"),
                    "powerOn": bool(a.get("powerOn")), "vcpu": a.get("vcpu"), "ramGB": a.get("ramGB"),
                    "host": cis[h][1] if h in cis else a.get("host"), "server": cis[server_of[h]][1] if server_of.get(h) in cis else None,
                    "backup": v in backed if sees("backup") else None,
                    "sophos": (a.get("sophos") or {}).get("health") if v in protected and sees("security") else None})
    vms.sort(key=lambda x: (not x["powerOn"], x["name"] or ""))
    on = [v for v in vms if v["powerOn"]]

    by_source: Dict[str, List] = defaultdict(list)
    for src, cid, lv, title in events:
        by_source[src].append((cid, lv, title))
    facets = [{"key": src, "label": FACETS.get(src, src), "level": worst(*(lv for _c, lv, _t in rows)), "count": len(rows),
               "objects": len({c for c, _l, _t in rows}), "top": [t for _c, _l, t in sorted(rows, key=lambda r: LEVEL_RANK.get(r[1], 9))[:3]]}
              for src, rows in by_source.items()]
    no_backup = [v for v in on if v["backup"] is False]
    if no_backup:
        facets.append({"key": "coverage-backup", "label": "VM chưa có backup", "level": "bad", "count": len(no_backup),
                       "objects": len(no_backup), "top": [f"{v['name']} ({v['ip'] or 'không có IP'})" for v in no_backup[:3]]})
    facets.sort(key=lambda f: (LEVEL_RANK.get(f["level"], 9), f["label"]))

    placement = {k: [{"name": n, "vms": c} for n, c in Counter(x for x in (v[k] for v in on) if x).most_common()]
                 for k in ("host", "server")}
    placement["datastore"] = [{"name": cis[d][1], "vms": c} for d, c in Counter(d for v in on for d in ds_of.get(v["ciId"], [])).most_common()
                              if d in cis]
    level = worst(*(f["level"] for f in facets), *(i.peak_level for i in incidents)) if facets or incidents else "ok"
    from ..events import sla
    slarow = (sla.report(db, None, [system_id], related={system_id: related})["items"] or [None])[0] if sees("change") else None
    return {"vms": vms, "facets": facets, "level": level, "placement": placement, "sla": slarow,
            "counts": {"vms": len(vms), "on": len(on), "noBackup": len(no_backup) if sees("backup") else None,
                       "sophos": sum(1 for v in on if v["sophos"]) if sees("security") else None,
                       "incidents": len(incidents) if sees("incidents") else None, "findings": len(findings) if sees("inventory") else None},
            "incidents": [{"id": i.id, "title": i.title if i.ci_id in related else shared.get(i.id, "Sự cố ở storage dùng chung"), "level": i.peak_level, "status": i.status,
                           "openedAt": to_iso_utc(i.opened_at)} for i in incidents],
            "findings": [{"code": c, "rule": r, "level": lv, "title": t, "ciId": ci} for c, r, lv, t, ci in findings]}


def overview(db: Session, system_ids: List[int], user=None) -> Dict[str, Any]:
    """The owner portal's "Mọi hệ thống" verdict: the numbers of `build` summed over all the owner's systems, in a fixed number
    of queries (never `build` per system)."""
    from ..access.routes import SOURCE_AREA
    from ..cmdb.models import Ci, CiLink
    from ..correlation.models import IpBinding
    from ..events.models import OpsEventOpen, OpsIncident
    from ..events.service import on_storage_of
    sees = _sees(user)
    rel = related_cis(db, system_ids)
    from .models import SystemMember
    vm_ids = {c for (c,) in db.query(SystemMember.ci_id).filter(SystemMember.system_id.in_(system_ids or [-1]))}
    related = {c for s in rel.values() for c in s}
    on = {cid: name for cid, name, a in db.query(Ci.id, Ci.name, Ci.attrs).filter(Ci.id.in_(vm_ids or {-1}))
          if parse_attrs(a).get("powerOn")}
    backed = {f for (f,) in db.query(CiLink.from_ci).filter(CiLink.relation == "protected_by", CiLink.from_ci.in_(on or {-1}))}
    missing = sorted((n, c) for c, n in on.items() if c not in backed) if sees("backup") else []
    ips = {}
    for cid, ip in db.query(IpBinding.ci_id, IpBinding.ip).filter(IpBinding.ci_id.in_([c for _n, c in missing[:3]] or [-1]),
                                                                 IpBinding.ended_at.is_(None), IpBinding.role == "guest").order_by(IpBinding.ip):
        ips.setdefault(cid, ip)
    levels = [lv for lv, src in db.query(OpsEventOpen.level, OpsEventOpen.source).filter(OpsEventOpen.ci_id.in_(related or {-1}))
              if sees(SOURCE_AREA.get(src, "settings"))]
    inc_rows = db.query(OpsIncident.id, OpsIncident.peak_level, OpsIncident.ci_id).filter(
        OpsIncident.status != "resolved", or_(OpsIncident.ci_id.in_(related or {-1}), on_storage_of(related))).all() if sees("incidents") else []
    inc = [lv for _i, lv, _c in inc_rows]
    about: Dict[int, set] = {i: {c} for i, _lv, c in inc_rows}
    for i, c in db.query(OpsEventOpen.incident_id, OpsEventOpen.ci_id).join(OpsIncident, OpsIncident.id == OpsEventOpen.incident_id).filter(
            OpsIncident.status != "resolved", on_storage_of(related), OpsEventOpen.ci_id.in_(related)) if inc_rows else ():
        about.get(i, set()).add(c)                              # an incident opened since the first query counts next time
    sys_of: Dict[int, List[int]] = {}
    for sid in system_ids:
        for c in rel.get(sid, ()):
            sys_of.setdefault(c, []).append(sid)
    n_inc: Dict[int, int] = {}
    for cis_ in about.values():
        for sid in {s for c in cis_ for s in sys_of.get(c, ())}:
            n_inc[sid] = n_inc.get(sid, 0) + 1
    per_system = [(sid, n_inc[sid]) for sid in system_ids if n_inc.get(sid)]
    level = worst(*levels, *inc, *(["bad"] if missing else [])) if levels or inc or missing else "ok"
    return {"systems": len(system_ids), "vms": len(vm_ids), "on": len(on), "noBackup": len(missing) if sees("backup") else None, "incidents": len(inc) if sees("incidents") else None,
            "openEvents": len(levels), "level": level,
            "incidentSystems": [{"id": sid, "incidents": n} for sid, n in per_system],
            "noBackupSample": [{"name": n, "ip": ips.get(c)} for n, c in missing[:3]]}
