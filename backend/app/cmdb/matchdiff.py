"""Read-only spike (K3a): VMs "with backup" by the CI link `protected_by` (A, what kpi.backupCoveragePct uses) versus by
`backup.client.vm_client_keys` (B, what the Backup / RPO / DR / Showback pages use).

B follows the Backup page's coverage (`backup/analysis.py::_coverage`): the source is the backup JOBS, not the policies —
a VM is covered when a leaf backup job with status 0 / 1 ended within `coverage_days` for a client key in
`vm_client_keys(vm)` (VM name, guest hostname, raw IP). Unlike the page it counts every VM of the latest snapshot
(powered off, excluded names, out of scope included; they show up as the reason `vmOff` when off).

Run: `python -m app.cmdb.matchdiff [--names]`. SELECT only, prints counts as JSON; `--names` adds VM names (on site only).
"""
import argparse
import datetime as dt
import json
import sys
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Set

from ..shared.identity import nbu_client_key, norm_ip


def _builder_clients(db, jobs: List[Dict[str, Any]], now: dt.datetime):
    """Client keys the CI builder links (`builder._backup`): jobs of the last CLIENT_WINDOW_DAYS + active-policy clients.
    Also returns the client keys of active and of inactive policies (latest ok policy read of each server)."""
    from ..models import BackupPolicySnapshot, BackupSyncRun
    from .builder import CLIENT_WINDOW_DAYS
    since = now - dt.timedelta(days=CLIENT_WINDOW_DAYS)
    in_jobs = {j["clientKey"] for j in jobs if j["clientKey"] and j["startTime"] and j["startTime"] >= since}
    runs = {}
    for nbu, rid in (db.query(BackupSyncRun.nbu_key, BackupSyncRun.id).filter(BackupSyncRun.status == "ok", BackupSyncRun.policy_count > 0)
                     .order_by(BackupSyncRun.started_at)):
        runs[nbu] = rid                                               # newest per server wins
    active: Set[str] = set()
    inactive: Set[str] = set()
    for clients, is_active in db.query(BackupPolicySnapshot.clients_json, BackupPolicySnapshot.active).filter(
            BackupPolicySnapshot.run_id.in_(list(runs.values()) or [0])):
        (inactive if is_active is False else active).update(k for k in (nbu_client_key(c) for c in json.loads(clients or "[]")) if k)
    return in_jobs | active, active, inactive - active


def run(db, now: Optional[dt.datetime] = None, names: bool = False) -> Dict[str, Any]:
    from .. import data_access
    from ..backup import analysis, service
    from ..backup.client import vm_client_keys
    from .models import Ci, CiLink
    now = now or dt.datetime.utcnow()
    th = service.thresholds(db)
    jobs = analysis._load_jobs(db, None, now - dt.timedelta(days=analysis.LOOKBACK_DAYS))
    since = now - dt.timedelta(days=th.coverage_days)
    ok = {j["clientKey"] for j in analysis._leaf_jobs([j for j in jobs if j["category"] == "backup"])
          if j["clientKey"] and j["status"] is not None and j["status"] <= 1 and (j["endTime"] or j["startTime"]) >= since}
    known, in_active, in_inactive = _builder_clients(db, jobs, now)

    ci_of = {}                                                        # (vcenterKey, vm name) -> CI id, active VM CIs
    for cid, name, attrs in db.query(Ci.id, Ci.name, Ci.attrs).filter(Ci.type == "vm", Ci.status == "active"):
        ci_of[(json.loads(attrs or "{}").get("vcenterKey") or "", name)] = cid
    linked_ci = {f for (f,) in db.query(CiLink.from_ci).filter(CiLink.relation == "protected_by")}

    _, vms, _ = data_access.get_latest_combined(db, include_import=False)
    sets: Dict[str, List[str]] = {"both": [], "onlyA": [], "onlyB": [], "neither": []}
    reasons: Dict[str, Counter] = {"onlyA": Counter(), "onlyB": Counter()}
    named: Dict[str, Dict[str, List[str]]] = {"onlyA": defaultdict(list), "onlyB": defaultdict(list)}
    seen_ci: Set[int] = set()
    for v in vms:
        cid = ci_of.get((v.get("vcenterKey") or "", v["vm"]))
        in_a = cid is not None and cid in linked_ci
        if cid is not None:
            seen_ci.add(cid)
        raw = set(vm_client_keys(v))
        hit = raw & ok
        in_b = bool(hit)
        label = f"{v.get('vcenterKey') or ''}/{v['vm']} ({v.get('ipAddress') or '-'})"
        group = "both" if in_a and in_b else "onlyA" if in_a else "onlyB" if in_b else "neither"
        sets[group].append(label)
        if group not in reasons:
            continue
        # keys the builder uses: same helpers, but the IP is canonicalised (norm_ip) where vm_client_keys keeps it raw
        bkeys = {k for k in (nbu_client_key(v.get("vm")), nbu_client_key(v.get("guestHostname")), norm_ip(v.get("ipAddress"))) if k}
        linked = bkeys & known
        if not v.get("isPoweredOn") and group == "onlyA":
            why = "vmOff"
        elif group == "onlyA":
            if linked and not linked & raw:
                why = "normalization"
            elif linked & in_active and not (linked - in_active):
                why = "activePolicyNoRecentSuccess"
            elif linked:
                why = "clientOnlyInJobsNoRecentSuccess"
            else:
                why = "other"                                         # link left over from an older build
        elif cid is None:
            why = "noCiForVm"
        elif not linked and hit - bkeys:
            why = "normalization"
        elif not linked and hit & in_inactive:
            why = "policyInactive"
        else:
            why = "other"                                             # e.g. CI link not rebuilt yet
        reasons[group][why] += 1
        named[group][why].append(label)
    out: Dict[str, Any] = {
        "totalVms": len(vms), "both": len(sets["both"]), "onlyA": len(sets["onlyA"]), "onlyB": len(sets["onlyB"]),
        "neither": len(sets["neither"]), "coverageDays": th.coverage_days,
        "vmCiWithoutSnapshotVm": len(set(ci_of.values()) - seen_ci),
        "onlyAReasons": dict(reasons["onlyA"]), "onlyBReasons": dict(reasons["onlyB"]),
    }
    if names:
        out["names"] = {g: dict(d) for g, d in named.items()}
    return out


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--names", action="store_true", help="also print VM names / IPs (on site only)")
    args = ap.parse_args(argv)
    from ..database import SessionLocal
    with SessionLocal() as db:
        print(json.dumps(run(db, names=args.names), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
