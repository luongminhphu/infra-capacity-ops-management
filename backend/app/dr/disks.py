"""Đĩa không nằm trong backup VMware: independent disks and physical RDMs are left out of a NetBackup VMware backup, whose job still ends well
(NetBackup for VMware guide, "Notes and restrictions" and the RDM appendix). Disks: facts of vcenter/config_facts.py; policies: the good backup
jobs of the last JOB_DAYS days under the name / hostname / IP of the VM.

It never changes an RPO, a system level or the ransomware score: an agent backup under another client name (a cluster, a listener) is not seen here,
and neither are the disks a policy excludes on purpose."""
import datetime as dt
import json
import re
from collections import Counter, defaultdict
from typing import Any, Dict, Iterable, List, Optional, Tuple

from sqlalchemy.orm import Session

from ..backup.client import vm_client_keys
from ..baseline.models import CfgFactState
from ..cmdb.registry import chunks
from ..models import BackupJob as J

JOB_DAYS = 30
WHY = {"independent": "Independent", "rdm": "RDM physical"}
STATES = {"missed": "Chưa thấy cách backup khác", "other": "Có backup loại khác", "unknown": "Không kiểm được"}
NOTES = {"missed": "Backup VMware không chứa dữ liệu của đĩa này, và không có job loại khác dưới tên hoặc IP của VM",
         "other": "Kiểm lại backup loại khác có gồm đĩa này",
         "unknown": "Không có job VMware khớp riêng VM này: xem trên NetBackup"}
Key = Tuple[str, str]                  # (vCenter, VM)
Job = Tuple[str, str]                  # (policy type, policy)


def good_job(now: dt.datetime) -> Tuple[Any, ...]:
    """Conditions on BackupJob: a backup of the last JOB_DAYS days that ended well."""
    return J.category == "backup", J.state == "DONE", J.status <= 1, J.start_time >= now - dt.timedelta(days=JOB_DAYS)


def why_left_out(d: Dict[str, Any]) -> Optional[str]:
    """independent_nonpersistent is not listed: what it holds is dropped at power-off by design."""
    return "rdm" if d.get("type") == "rdmPhysical" else "independent" if d.get("mode") == "independent_persistent" else None


def is_vmware(policy_type: Any) -> bool:
    return "VMWARE" in re.sub(r"[^A-Z]", "", str(policy_type or "").upper())


def state(own: Iterable[Job], shared: Iterable[Job]) -> Optional[str]:
    """own: jobs of client keys only this VM has; shared: of keys other VMs have too. None = no backup at all (see Độ phủ backup)."""
    own, shared = list(own), list(shared)
    if any(is_vmware(t) for t, _p in own):
        return "other" if any(not is_vmware(t) for t, _p in own + shared) else "missed"
    return "unknown" if own or shared else None


def _rows(db: Session, found: Dict[Key, Tuple[Dict[str, Any], List[Dict[str, Any]]]], vms: List[Dict[str, Any]], now: Optional[dt.datetime]) -> List[Dict[str, Any]]:
    """found: {VM: (inventory row, its disks left out)}; vms: every VM, to tell a client key that several share."""
    keys = {k: set(vm_client_keys(v)) for k, (v, _d) in found.items()}
    wanted = set().union(*keys.values()) if keys else set()
    users = Counter(c for v in vms for c in set(vm_client_keys(v)) if c in wanted)
    jobs: Dict[str, List[Job]] = defaultdict(list)
    for part in chunks(sorted(wanted)):
        for client, kind, policy in db.query(J.client_key, J.policy_type, J.policy_name).filter(
                J.client_key.in_(part), *good_job(now or dt.datetime.utcnow())).distinct():
            jobs[client].append((kind or "", policy or ""))
    out = []
    for k, (v, disks) in found.items():
        own, shared = ([j for c in keys[k] if (users[c] > 1) == many for j in jobs[c]] for many in (False, True))
        st = state(own, shared)
        out.append({"vm": v["vm"], "vcenterKey": k[0], "ip": v.get("ipAddress"), "state": st, "stateLabel": STATES.get(st), "note": NOTES.get(st),
                    "policies": sorted({f"{p} ({t or 'không rõ loại'})" for t, p in own + shared}), "gb": round(sum(d["gb"] for d in disks), 1),
                    "disks": [{"name": d["name"], "gb": d["gb"], "why": WHY[why_left_out(d)]} for d in disks]})
    return out


def _left_out(disks: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [d for d in disks if why_left_out(d)]


def for_vm(db: Session, v: Dict[str, Any], disks: List[Dict[str, Any]], vms: List[Dict[str, Any]], now: Optional[dt.datetime] = None) -> Optional[Dict[str, Any]]:
    """None = nothing to say: no such disk, or no backup at all."""
    gone = _left_out(disks)
    row = _rows(db, {(v.get("vcenterKey") or "", v["vm"]): (v, gone)}, vms, now)[0] if gone else None
    return row if row and row["state"] else None


def report(db: Session, systems: List[Dict[str, Any]], osc=None, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """systems: those of `dr.service.report`. `unread` = VMs whose disks are not known: not read, or two VMs of one name in a vCenter."""
    from .. import data_access
    vms = data_access.get_latest_combined(db, None)[1]
    names = Counter((v.get("vcenterKey") or "", v["vm"]) for v in vms)
    inv = {(v.get("vcenterKey") or "", v["vm"]): v for v in (osc.filter_vms(db, vms) if osc is not None else vms)}
    found, seen, unread = {}, set(), set()
    for vc, name, raw in db.query(CfgFactState.vcenter_key, CfgFactState.entity, CfgFactState.facts).filter(CfgFactState.scope == "vm"):
        if (vc, name) not in inv:
            continue
        seen.add((vc, name))
        disks = json.loads(raw or "{}").get("disks")
        if disks is None or names[(vc, name)] > 1:
            unread.add((vc, name))
        elif gone := _left_out(disks):
            found[(vc, name)] = (inv[(vc, name)], gone)
    read = {vc for vc, _n in seen}                                      # sources with VM facts at all: Proxmox / Nutanix have none
    unread |= {k for k in inv if k[0] in read and k not in seen}
    rows = _rows(db, found, vms, now)
    system = {(m["vcenterKey"] or "", m["vm"]): s for s in systems for m in s["vmRows"]}
    for r in rows:
        s = system.get((r["vcenterKey"], r["vm"]))
        r["systemId"], r["system"] = (s["id"], f"{s['code']} — {s['name']}") if s else (None, None)
    shown = sorted((r for r in rows if r["state"]), key=lambda r: (list(STATES).index(r["state"]), -r["gb"], r["vm"]))
    count = Counter(r["state"] for r in rows)
    summary = {**{s: count[s] for s in STATES}, "noJob": count[None], "unread": len(unread)}
    return {"rows": shown, "summary": summary, "note": _note(summary)}


def _note(s: Dict[str, Any]) -> str:
    """What the list leaves out, in the same words on the page, the PDF and the Excel."""
    return " ".join(filter(None, (
        "Đĩa independent và RDM physical không có dữ liệu trong bản backup VMware dù job báo thành công. ICO không đọc danh sách đĩa bị loại trong policy, và không thấy backup chạy dưới tên khác của ứng dụng (cluster, listener).",
        f"{s['noJob']} VM có loại đĩa này nhưng không có job nào trong {JOB_DAYS} ngày: xem Độ phủ backup." if s["noJob"] else "",
        f"{s['unread']} VM chưa đọc được đĩa." if s["unread"] else "")))
