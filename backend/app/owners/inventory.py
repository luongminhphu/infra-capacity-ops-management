"""VMs per business system — ONE source of numbers for the "Danh sách VM theo hệ thống" PDF, its Excel and the
owner review e-mail drafts (owners/mail_drafts.py).

build(db, osc) → {"systems": [...], "unowned": [...] | None, "totals": {...}, "scope": str, "backupMonitored": bool}
* Systems: active systems of the owner filter (scope_systems), with owner / backup / support / manager and their VMs.
* VM rows: CI registry (name, vCenter, cluster, host, power, vCPU, RAM) enriched with the latest collected row
  (disk, guest OS, IP, datastore) and the backup state (protected / failing / unprotected, None = not monitored).
* Unowned VMs (active, in no system) only without an owner filter — a filtered report is about those systems.
"""
import json
from typing import Any, Dict, List, Optional, Sequence, Union

from sqlalchemy.orm import Session

from .. import vm_ip
from ..cmdb.models import Ci
from . import review, service
from .models import ReviewCampaign, ReviewItem, System, SystemMember

BACKUP_LABELS = {"protected": "Có backup", "failing": "Backup lỗi", "unprotected": "Chưa backup", None: "—"}


def _vm(c: Ci, by_name: dict, backup: Optional[dict]) -> Dict[str, Any]:
    a = json.loads(c.attrs or "{}")
    vc = a.get("vcenterKey") or ""
    key = (vc, (c.name or "").lower())
    row = by_name.get(key) or {}
    power = row.get("isPoweredOn") if row else a.get("powerOn")
    if backup is None:
        b = None
    else:
        b = backup.get(key) or ("protected" if power else None)     # powered-off VMs are not expected to be backed up
    return {"ciId": c.id, "vm": c.name, "vcenterKey": vc, "cluster": row.get("cluster") or a.get("cluster"),
            "host": row.get("host") or a.get("host"), "powerOn": bool(power),
            "vcpu": row.get("vcpu") if row.get("vcpu") is not None else a.get("vcpu"),
            "ramGB": row.get("ramGB") if row.get("ramGB") is not None else a.get("ramGB"),
            "diskGB": row.get("diskProvGB"), "os": row.get("guestFullName") or row.get("toolsGuestFullName"),
            "ip": row.get("ipAddress"), "hostname": row.get("guestHostname"), "datastore": row.get("datastore"), "backup": b, "backupLabel": BACKUP_LABELS.get(b, "—"),
            "status": c.status}


def _totals(vms: List[Dict[str, Any]]) -> Dict[str, Any]:
    num = lambda k: round(sum(float(v.get(k) or 0) for v in vms), 1)           # noqa: E731
    return {"vms": len(vms), "on": sum(1 for v in vms if v["powerOn"]), "off": sum(1 for v in vms if not v["powerOn"]),
            "vcpu": num("vcpu"), "ramGB": num("ramGB"), "diskGB": num("diskGB"),
            "unprotected": sum(1 for v in vms if v["backup"] == "unprotected"),
            "failing": sum(1 for v in vms if v["backup"] == "failing")}


def system_out(s: System) -> Dict[str, Any]:
    return {"id": s.id, "code": s.code, "name": s.name, "project": s.project, "department": s.department,
            "env": s.env, "envLabel": service.ENV_LABELS.get(s.env, s.env), "criticality": s.criticality,
            "criticalityLabel": service.CRITICALITY_LABELS.get(s.criticality, str(s.criticality)),
            "ownerEmail": s.owner_email, "ownerName": s.owner_name, "backupEmail": s.deputy_email, "backupName": s.deputy_name,
            "managerEmail": s.manager_email, "supportEmails": service.emails_of(s.support_emails), "supportName": s.support_name,
            "supportContact": s.support_contact, "costCenter": s.cost_center}


def _baseline(db: Session, compare: Union[bool, str]) -> Optional[ReviewCampaign]:
    """Root review campaign to compare with: the label given, or the newest one opened before the current period that has
    items (dry runs count). The period is decided by time, not by label, so a custom-named campaign never counts as past."""
    q = db.query(ReviewCampaign).filter(ReviewCampaign.parent_id.is_(None))
    if isinstance(compare, str):
        return q.filter(ReviewCampaign.period_label == compare).first()
    current = review.period_label(review.today_vn())
    for c in q.order_by(ReviewCampaign.opened_at.desc(), ReviewCampaign.id.desc()):
        if review.period_label((c.opened_at + review.VN_OFFSET).date()) == current:     # opened in this period, whatever its name
            continue
        cids = review.campaign_ids(db, c)
        if cids and db.query(ReviewItem.id).filter(ReviewItem.campaign_id.in_(cids)).first():
            return c
    return None


def _chunks(ids: Sequence[int], n: int = 500):
    for i in range(0, len(ids), n):
        yield ids[i:i + n]


def _apply_diff(db: Session, out: List[Dict[str, Any]], base: ReviewCampaign) -> None:
    """Mark VMs added since `base`, list removed ones. Per system: s["baselineMissing"], s["added"] (ciIds), s["removed"]
    (VM rows from the review items), s["diffTotals"]={added, removed}; vm["diff"] = "new" | "newMoved". Never touches vms / totals."""
    cids, sids = review.campaign_ids(db, base), [s["id"] for s in out]
    items: Dict[int, list] = {}
    for part in _chunks(sids):
        for r in (db.query(ReviewItem.ci_id, ReviewItem.vm_name, ReviewItem.vcenter_key, ReviewItem.system_id, ReviewItem.signals)
                  .filter(ReviewItem.campaign_id.in_(cids), ReviewItem.system_id.in_(part))):
            items.setdefault(r.system_id, []).append(r)
    in_base_name = {(r.vcenter_key, r.vm_name.lower()) for rs in items.values() for r in rs if r.ci_id is None}
    partial = base.batched and base.status != "closed"      # an open batched period holds only the batches sent so far
    removed_all: List[Dict[str, Any]] = []
    gone: Dict[int, List[Dict[str, Any]]] = {}          # ci_id → removed rows (reason is set below in one batch)
    added_vms: List[Dict[str, Any]] = []
    for s in out:
        rs = items.get(s["id"], [])
        s["baselineMissing"] = partial and not rs
        s["added"], s["removed"] = [], []
        if not s["baselineMissing"]:
            cur_ci = {v["ciId"] for v in s["vms"]}
            cur_name = {(v["vcenterKey"], (v["vm"] or "").lower()) for v in s["vms"]}
            was_ci = {r.ci_id for r in rs if r.ci_id is not None}
            was_name = {(r.vcenter_key, r.vm_name.lower()) for r in rs if r.ci_id is None}
            for v in s["vms"]:
                if v["ciId"] in was_ci or (v["vcenterKey"], (v["vm"] or "").lower()) in was_name:
                    continue
                v["diff"] = "new"
                s["added"].append(v["ciId"])
                added_vms.append(v)
            for r in rs:
                if r.ci_id in cur_ci or (r.ci_id is None and (r.vcenter_key, r.vm_name.lower()) in cur_name):
                    continue
                sig = json.loads(r.signals or "{}")
                row = {"ciId": r.ci_id, "name": r.vm_name, "vcenter": r.vcenter_key, "ip": None, "vcpu": sig.get("vcpu"),
                       "ramGB": sig.get("ramGB"), "diskProvGB": sig.get("diskProvGB"), "poweredOn": sig.get("poweredOn"),
                       "reason": None if r.ci_id is None else "retired", "_sid": s["id"]}
                s["removed"].append(row)
                removed_all.append(row)
                if r.ci_id is not None:
                    gone.setdefault(r.ci_id, []).append(row)
        s["diffTotals"] = {"added": len(s["added"]), "removed": len(s["removed"])}
    # moved in: the VM sat in a system of the baseline (any system, also outside the scope)
    added_ids = list({v["ciId"] for v in added_vms})
    had = set()
    for part in _chunks(added_ids):
        had.update(i for (i,) in db.query(ReviewItem.ci_id).filter(
            ReviewItem.campaign_id.in_(cids), ReviewItem.ci_id.in_(part), ReviewItem.system_id.isnot(None)))
    for v in added_vms:
        if v["ciId"] in had or (v["vcenterKey"], (v["vm"] or "").lower()) in in_base_name:
            v["diff"] = "newMoved"
    if not removed_all:
        return
    ids = list(gone)
    state = {}
    for part in _chunks(ids):
        state.update(db.query(Ci.id, Ci.status).filter(Ci.id.in_(part)).all())
    member: Dict[int, set] = {}
    for part in _chunks(ids):
        for ci_id, sid in db.query(SystemMember.ci_id, SystemMember.system_id).filter(SystemMember.ci_id.in_(part)):
            member.setdefault(ci_id, set()).add(sid)
    for ci_id, rows in gone.items():
        for row in rows:
            if state.get(ci_id) == "retired" or ci_id not in state:
                continue
            row["reason"] = "moved" if member.get(ci_id, set()) - {row["_sid"]} else "unassigned"
    vm_ip.attach(db, removed_all, vm_key="name", vc_key="vcenter")
    for row in removed_all:
        row.pop("_sid")


def build(db: Session, osc=None, include_unowned: bool = True, owner: Optional[str] = None,
          systems: Optional[Sequence[str]] = None, compare: Union[bool, str, None] = None) -> Dict[str, Any]:
    """owner (e-mail, lower case): only the systems of that owner — one e-mail draft, no rebuild of every system.
    systems (codes): only those systems, applied before any total is computed.
    compare: True = against the newest review period before the current one, "<label>" = that period; adds "baseline"
    ({id, label, openedAt} | None) and the per-system diff fields (see _apply_diff). None / False = output unchanged."""
    picked = set(systems or ())
    by_name, _ = review._vm_rows(db)
    backup = review._backup_states(db)
    active = bool(osc is not None and osc.active)
    systems = service.scope_systems(db, osc if active else None).order_by(System.code).all()
    if owner:
        systems = [s for s in systems if (s.owner_email or "").lower() == owner]
    if picked:
        systems = [s for s in systems if s.code in picked]
    sids = [s.id for s in systems]
    members: Dict[int, List[Ci]] = {i: [] for i in sids}
    for i in range(0, len(sids), 500):
        for sid, c in (db.query(SystemMember.system_id, Ci).join(Ci, Ci.id == SystemMember.ci_id)
                       .filter(SystemMember.system_id.in_(sids[i:i + 500]), Ci.type == "vm", Ci.status == "active")):
            members[sid].append(c)
    out = []
    for s in systems:
        vms = sorted((_vm(c, by_name, backup) for c in members[s.id]), key=lambda v: (v["vm"] or "").lower())
        out.append({**system_out(s), "vms": vms, "totals": _totals(vms)})
    unowned = None
    if include_unowned and not active:
        rows = (db.query(Ci).outerjoin(SystemMember, SystemMember.ci_id == Ci.id)
                .filter(Ci.type == "vm", Ci.status == "active", SystemMember.id.is_(None)).order_by(Ci.name, Ci.id).all())
        unowned = [_vm(c, by_name, backup) for c in rows]
    all_vms = [v for s in out for v in s["vms"]]
    totals = {**_totals(all_vms), "systems": len(out), "noOwner": sum(1 for s in out if not s["ownerEmail"]),
              "noVm": sum(1 for s in out if not s["vms"]), "unowned": len(unowned) if unowned is not None else None}
    res = {"systems": out, "unowned": unowned, "totals": totals, "scope": osc.describe(db) if active else "",
           "backupMonitored": backup is not None}
    if compare:
        base = _baseline(db, compare)
        res["baseline"] = {"id": base.id, "label": base.period_label, "openedAt": base.opened_at.isoformat()} if base else None
        if base:
            _apply_diff(db, out, base)
    return res
