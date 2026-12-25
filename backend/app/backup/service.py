"""Backup report as a service: the one entry point every module uses (page, Trang chủ / Inbox,
thẻ VM, AI phân tích lỗi, Hỏi ICO) instead of importing the router."""
import datetime as dt
import json
import logging
from collections import defaultdict
from typing import Any, Dict, List, NamedTuple, Optional

from sqlalchemy import exists
from sqlalchemy.orm import Session, aliased

from .. import data_access
from ..models import AppSetting, BackupJob, BackupScheduleRule, BackupScopeRule
from . import analysis, status_codes
from .offload import copies

logger = logging.getLogger(__name__)


def _keys(server: Optional[str]) -> Optional[List[str]]:
    return None if not server or server == "all" else [server]


def _all_keys(db: Session) -> List[str]:
    from ..models import BackupSyncRun
    return [r[0] for r in db.query(BackupSyncRun.nbu_key).distinct()]


def _owner_client_keys(db: Session, osc) -> Optional[set]:
    """Canonical client keys of the Owner-filtered VMs (None when no Owner filter is active)."""
    if osc is None or not osc.active:
        return None
    from .client import vm_client_keys
    return {k for v in osc.filter_vms(db, _vms(db)) for k in vm_client_keys(v)}


def is_leaf(since: Optional[dt.datetime] = None):
    """SQL condition: no other job names this BackupJob row as its parent (same rule as analysis._leaf_jobs), so a parent's kilobytes
    and status are not counted next to its children's. `since` = look only for children started from then (cheaper on a long table)."""
    child = aliased(BackupJob)
    cond = [child.nbu_key == BackupJob.nbu_key, child.parent_job_id == BackupJob.job_id]
    return ~exists().where(*cond, *([child.start_time >= since] if since else []))


def thresholds(db: Session) -> analysis.BackupThresholds:
    overrides = {r.key: r.value for r in db.query(AppSetting).filter(AppSetting.key.like("backup_%")).all()}
    return analysis.thresholds_from(overrides)


def _vms(db: Session):
    _, vms, _ = data_access.get_latest_combined(db, include_import=True)
    return vms


def scope_rules(db: Session) -> List[Dict[str, Any]]:
    return [{"vcenterKey": r.vcenter_key, "cluster": r.cluster, "host": r.host}
            for r in db.query(BackupScopeRule).order_by(BackupScopeRule.vcenter_key, BackupScopeRule.cluster, BackupScopeRule.host).all()]


def _csv_days(v: Optional[str]) -> List[int]:
    return [int(x) for x in (v or "").split(",") if x.strip().isdigit()]


def schedule_rules(db: Session) -> List[Dict[str, Any]]:
    return [{"id": r.id, "system": r.system, "policyPatterns": r.policy_patterns or "", "fullDays": _csv_days(r.full_days),
             "incrDays": _csv_days(r.incr_days), "startTime": r.start_time, "endTime": r.end_time,
             "retentionDays": r.retention_days, "enabled": bool(r.enabled), "note": r.note}
            for r in db.query(BackupScheduleRule).order_by(BackupScheduleRule.system).all()]


def _client_ips(rep: Dict[str, Any], vms: list) -> None:
    """IP of the VM behind each backup client / failed job (same matching as coverage: VM name, guest hostname, IP)."""
    from .client import client_key, vm_client_keys
    ips: Dict[str, str] = {}
    for v in vms:
        if v.get("ipAddress"):
            for k in vm_client_keys(v):
                ips.setdefault(k, v["ipAddress"])
    for c in rep.get("clients") or []:
        c.setdefault("ip", ips.get(c.get("key")) or ips.get(client_key(c.get("client"))))
    for j in rep.get("failedJobs") or []:
        j.setdefault("ip", ips.get(client_key(j.get("client"))))
    z = rep.get("sizeStats") or {}
    for r in (z.get("bySize") or []) + (z.get("byTotal") or []):
        r.setdefault("ip", ips.get(r.get("clientKey")) or ips.get(client_key(r.get("client"))))


class SummaryInputs(NamedTuple):
    """What `build_summary` read besides the report, for callers that need it again (no second read of the inventory, thresholds, scope)."""
    vms: List[Dict[str, Any]]
    th: analysis.BackupThresholds
    scope: List[Dict[str, Any]]
    members: Dict[int, List[Dict[str, Any]]]        # system id -> member VM rows (`dr.service.system_members`), for the DR report


def _client_extras(db: Session, rep: Dict[str, Any], keys: Optional[List[str]]) -> None:
    """Per client: `action` (what to do about the last failed / partial job) and `catalogAt` (newest unexpired Full / Incremental
    image of the catalog), so the page can say when job history and catalog disagree."""
    from sqlalchemy import func, or_
    from ..dr.models import BackupImage as I
    from ..timeutil import to_iso_utc
    q = db.query(I.client_key, func.max(I.backup_time)).filter(I.kind.in_(("FULL", "INCR")),
                                                               or_(I.expires_at.is_(None), I.expires_at > dt.datetime.utcnow()))
    if keys:
        q = q.filter(I.nbu_key.in_(keys))
    newest = dict(q.group_by(I.client_key).all())
    for c in rep.get("clients") or []:
        code = c.get("lastStatus")
        c["action"] = status_codes.GROUP_ACTION[status_codes.group_of(code)] if code else None
        c["catalogAt"] = to_iso_utc(newest.get(c.get("key")))


def build_summary_inputs(db: Session, server: Optional[str], days: int, check_feature: bool = False, osc=None):
    """`build_summary` plus the inputs it read: (report, SummaryInputs). `vms` has the Owner filter applied."""
    if check_feature:
        from ..features import ensure_feature
        ensure_feature(db, "backup")
    vms = _vms(db)
    if osc is not None and osc.active:
        vms = osc.filter_vms(db, vms)
    from ..dr import service as dr
    th, scope, members = thresholds(db), scope_rules(db), dr.system_members(db)
    rep = analysis.build_report(db, keys=_keys(server), days=days, th=th, vms=vms, scope=scope,
                                schedules=schedule_rules(db), client_rpo=dr.client_rpo(db, th.rpo_by_criticality, members))
    _client_ips(rep, vms)
    _client_extras(db, rep, _keys(server))
    if osc is not None and osc.active:
        from .client import vm_client_keys
        keys = {k for v in vms for k in vm_client_keys(v)}
        rep["clients"] = [c for c in rep.get("clients") or [] if c.get("key") in keys]
        rep["ownerScope"] = osc.describe(db)
    return rep, SummaryInputs(vms, th, scope, members)


def build_summary(db: Session, server: Optional[str], days: int, check_feature: bool = False, osc=None) -> Dict[str, Any]:
    """Full backup report for a server ("all" = every server) over `days`. check_feature: answer 404
    when the Backup module is switched off (callers outside the gated router).
    osc (scope.OwnerScope): coverage counts only the VMs of the selected systems / owners, and the client list keeps
    the clients matching those VMs (name, guest hostname or IP — the coverage rule); job KPIs stay server-wide."""
    return build_summary_inputs(db, server, days, check_feature, osc)[0]


def coverage_owners(db: Session, rep: Dict[str, Any], inp: SummaryInputs) -> None:
    """The page's list of VMs without a good backup says who to ask (`system` {id, code, name, ownerEmail}) and carries `ciId`
    so systems can be assigned in bulk. `excludedVms` lists the VMs the name rule leaves out, with who added the word."""
    from ..cmdb.models import Ci
    from ..owners.models import System
    cov = rep.get("coverage") or {}
    if cov.get("available"):
        cov["excludedVms"] = _excluded_vms(db, inp)
    rows = (cov.get("unprotectedVms") or []) + (cov.get("failingVms") or [])
    if not rows:
        return
    systems = {s.id: {"id": s.id, "code": s.code, "name": s.name, "ownerEmail": s.owner_email}
               for s in db.query(System).filter(System.status == "active")}
    by = {(v.get("vcenterKey") or "", v.get("vm")): systems[sid] for sid, vms in inp.members.items() if sid in systems for v in vms}
    ids = {(json.loads(attrs or "{}").get("vcenterKey") or "", name): i for i, name, attrs in
           db.query(Ci.id, Ci.name, Ci.attrs).filter(Ci.type == "vm", Ci.status == "active", Ci.name.in_({r.get("vm") for r in rows}))}
    for r in rows:
        key = (r.get("vcenterKey") or "", r.get("vm"))
        r["system"] = by.get(key)
        r["ciId"] = ids.get(key)


def _excluded_vms(db: Session, inp: SummaryInputs) -> List[Dict[str, Any]]:
    """In-scope VMs skipped by `coverage_exclude`; `by` / `at` = the latest audit row that added the matching word."""
    from ..models import AuditLog
    from ..timeutil import to_iso_utc
    words = [x.strip().lower() for x in (inp.th.coverage_exclude or "").split(",") if x.strip()]
    rows = []
    for v in inp.vms:
        hit = next((w for w in words if w in (v.get("vm") or "").lower()), None)
        if hit and analysis.in_scope(v, inp.scope):
            rows.append({"vm": v.get("vm"), "ip": v.get("ipAddress"), "vcenterKey": v.get("vcenterKey"), "word": hit, "by": None, "at": None})
    if not rows:
        return rows
    added: Dict[str, Any] = {}
    for a in db.query(AuditLog).filter(AuditLog.action == "backup.thresholds").order_by(AuditLog.id.desc()).limit(500):
        was, now = (json.loads(a.detail or "{}").get("coverage_exclude") or [None, None])
        old = {x.strip().lower() for x in (was or "").split(",")}
        for w in (x.strip().lower() for x in (now or "").split(",")):
            if w and w not in old:
                added.setdefault(w, (a.username, to_iso_utc(a.at)))
    for r in rows:
        r["by"], r["at"] = added.get(r["word"], (None, None))
    return sorted(rows, key=lambda r: r["vm"] or "")


def vms_without_system(inp: SummaryInputs) -> int:
    """Running VMs of the backup coverage (in scope, not excluded by name) that belong to no system: the `no_system` argument of
    `backup.brief.backup_brief`. Built from what `build_summary_inputs` read (Owner filter applied)."""
    in_system = {(v.get("vcenterKey") or "", v.get("vm")) for vms in inp.members.values() for v in vms}
    is_excluded = analysis.coverage_excluder(inp.th)
    return sum(1 for v in inp.vms if v.get("isPoweredOn") and analysis.in_scope(v, inp.scope) and not is_excluded(v.get("vm"))
               and ((v.get("vcenterKey") or ""), v.get("vm")) not in in_system)


def executive_brief(db: Session, server: Optional[str], days: int, osc=None):
    """(report, DR report or None, brief) of one request: the inputs are read once and shared by the report, DR and the brief."""
    from ..dr import service as dr_service
    from .brief import backup_brief
    res, inp = build_summary_inputs(db, server, days, osc=osc)
    try:
        dr = dr_service.report(db, osc=osc, th=inp.th, members=inp.members)
    except Exception:
        logger.exception("DR report unavailable for the backup brief")
        dr = None
    return res, dr, backup_brief(res, dr, bool(osc is not None and osc.active), days, no_system=vms_without_system(inp))


def _catalog(db: Session, keys: List[str]):
    """(unit -> disk pool map, images with live copies): the catalog read of the NAS what-if and of the pool fill fallback."""
    hit = db.info.setdefault("bk_catalog", {}).get(tuple(keys))          # one read per request (session): report, pool fallback and what-if share it
    if hit:
        return hit
    from ..dr.models import BackupImage
    from ..outage.models import OutageStorageUnit
    unit_pool = {(r.nbu_key, r.name): r.disk_pool for r in db.query(OutageStorageUnit).filter(
        OutageStorageUnit.nbu_key.in_(keys), OutageStorageUnit.disk_pool.isnot(None))}
    images = [(k, p, kb, copies(units), written, expires) for k, p, kb, units, written, expires in      # NULL units (not read yet) = no copy listed
              db.query(BackupImage.nbu_key, BackupImage.policy, BackupImage.kbytes, BackupImage.storage_units, BackupImage.backup_time,
                       BackupImage.expires_at).filter(BackupImage.nbu_key.in_(keys))]
    images = _units_from_jobs(db, keys, images)
    db.info["bk_catalog"][tuple(keys)] = unit_pool, images
    return unit_pool, images


def _units_named_like_pools(unit_pool: Dict[Any, str], images: List[tuple], pool_rows: List[Dict[str, Any]]) -> Dict[Any, str]:
    """Storage units the storage-unit list did not map (a job's destination, an older unit) that are named after a disk pool
    ("Backup_Storage", "stu_disk_Backup_Storage") go on that pool, like `dr.service.pool_name` does for the API's pool ids; on a
    server with a single disk pool every unit still unresolved goes on it.
    shortcut: a tape / cloud unit of such a server is counted on the disk pool too; upgrade by reading the unit type."""
    from ..dr.service import pool_name
    names: Dict[str, set] = defaultdict(set)
    for r in pool_rows:
        names[r["nbuKey"]].add(r["name"])
    # a pool kept as NetBackup gave it (an id, or read before the pool list existed) is renamed to the pool row it points at
    out = {(k, u): pool_name(v, names[k]) for (k, u), v in unit_pool.items()}
    for k, _p, _kb, units, *_ in images:
        for unit, _e in copies(units):
            if out.get((k, unit)) not in names[k]:
                guess = pool_name(unit, names[k])
                if guess not in names[k] and len(names[k]) == 1:     # a server with one disk pool: every unit leads to it
                    guess = next(iter(names[k]))
                if guess in names[k]:
                    out[(k, unit)] = guess
    return out


ANY_STORAGE = {"", "any", "any_available", "any available", "__any__", "-", "none"}


def _units_from_policy(images: List[tuple], policies: List[Dict[str, Any]], pool_rows: List[Dict[str, Any]]) -> List[tuple]:
    """Images still without a storage unit (none in the catalog, no recent job) take the storage their policy names; a policy on
    "any available" storage takes the server's only disk pool when it has exactly one. Flagged like the job fallback (7th field)."""
    storage = {(p["nbuKey"], p["name"]): (p.get("storage") or "").strip() for p in policies}
    pools: Dict[str, List[str]] = defaultdict(list)
    for r in pool_rows:
        pools[r["nbuKey"]].append(r["name"])
    out = []
    for k, p, kb, units, written, expires, *flag in images:
        unit = None
        if copies(units) == []:
            st = storage.get((k, p), "")
            unit = st if st.lower() not in ANY_STORAGE else (pools[k][0] if len(pools[k]) == 1 else None)
        out.append((k, p, kb, [[unit, expires.isoformat() if expires else None]], written, expires, True) if unit
                   else (k, p, kb, units, written, expires, *(flag or [False])))
    return out


def _units_from_jobs(db: Session, keys: List[str], images: List[tuple]) -> List[tuple]:
    """Images NetBackup listed with no storage unit per copy get the storage unit their policy's backup jobs wrote to (most data in
    the last 60 days), as one copy expiring with the image. The 7th field flags them so the what-if can say the pool is inferred.
    shortcut: a policy writing to several storage units is put on its main one; upgrade if the catalog starts returning copies."""
    import datetime as dt
    from sqlalchemy import func
    missing = {(k, p) for k, p, _kb, units, *_ in images if p and copies(units) == []}
    if not missing:
        return images
    rows = (db.query(BackupJob.nbu_key, BackupJob.policy_name, BackupJob.storage_unit, func.sum(BackupJob.kbytes))
            .filter(BackupJob.nbu_key.in_(keys), BackupJob.category == "backup", BackupJob.storage_unit.isnot(None),
                    BackupJob.start_time >= dt.datetime.utcnow() - dt.timedelta(days=60))
            .group_by(BackupJob.nbu_key, BackupJob.policy_name, BackupJob.storage_unit).all())
    best: Dict[Any, Any] = {}
    for k, p, unit, kb in rows:
        if (k, p) in missing and (kb or 0) >= best.get((k, p), (None, -1))[1]:
            best[(k, p)] = (unit, kb or 0)
    out = []
    for k, p, kb, units, written, expires in images:
        unit = best.get((k, p), (None,))[0] if copies(units) == [] else None
        if unit:
            out.append((k, p, kb, [[unit, expires.isoformat() if expires else None]], written, expires, True))
        else:
            out.append((k, p, kb, units, written, expires, False))
    return out


def catalog_growth(db: Session, keys: List[str], now) -> Dict[Any, Any]:
    """`offload.catalog_growth` of the catalog: the growth rate fallback of `analysis.storage_table` (read only when it is needed)."""
    from . import offload as off
    unit_pool, images = _catalog(db, keys)
    return off.catalog_growth(images, unit_pool, now)


def offload(db: Session, server: Optional[str], policies: List[str], now: Optional[Any] = None, th: Optional[analysis.BackupThresholds] = None,
            pools: Optional[List[str]] = None, **scenario: Any) -> Dict[str, Any]:
    """NAS offload what-if (backup/offload.py) for `policies` ("<nbuKey>|<name>", or a bare name = that policy on every server).
    Shared storage: no Owner filter. `th` = thresholds the caller already read (none: read here). `pools` = "<nbuKey>|<name>" (or bare name) of the disk pools
    the policies leave (none: every pool they are on; an unknown pool raises ValueError); `scenario` = nas_capacity_tb / nas_ratio / start / growth_pct_year."""
    import datetime as dt
    from . import offload as off
    now = now or dt.datetime.utcnow()
    keys = _keys(server)
    if keys is None:
        keys = _all_keys(db)
    th = th or thresholds(db)
    storage, history = analysis.load_storage(db, keys, now)
    unit_pool, images = _catalog(db, keys)                       # read once: the simulation and the pool fill fallback share it
    pool_rows, _ = analysis.storage_table(storage, history, th, now, lambda: off.catalog_growth(images, unit_pool, now))
    selected = set()
    for p in policies:
        head, _, tail = p.partition("|")
        if tail and head in keys:
            selected.add((head, tail))
        else:
            selected |= {(k, p) for k in keys}
    chosen = None
    if pools:
        known = {(r["nbuKey"], r["name"]) for r in pool_rows}
        chosen = set()
        for p in pools:
            head, _, tail = p.partition("|")
            got = {(head, tail)} if tail and head in keys else {k for k in known if k[1] == p}
            if not got & known:
                raise ValueError(f"Disk pool “{p}” không thuộc máy chủ backup đã chọn")
            chosen |= got & known
    latest = analysis.latest_policies(db, keys)
    known = {(p["nbuKey"], p["name"]) for p in latest}
    images = _units_from_policy(images, latest, pool_rows)
    unit_pool = _units_named_like_pools(unit_pool, images, pool_rows)
    out = off.simulate(pool_rows, unit_pool, images, selected, th, now, pools_selected=chosen, known_policies=known, **scenario)
    from sqlalchemy import func
    from ..dr.models import BackupImage
    from ..timeutil import to_iso_utc
    out["catalog"]["readAt"] = to_iso_utc(db.query(func.max(BackupImage.captured_at)).filter(BackupImage.nbu_key.in_(keys)).scalar())
    return out


def diagnose_report(db: Session, keys: Optional[List[str]], day: Optional[Any] = None, now: Optional[Any] = None, osc=None) -> Dict[str, Any]:
    """Why jobs failed on one Vietnam day (backup/diagnose.py): the one number source of the page, PDF and Excel.
    osc (scope.OwnerScope): keeps the diagnoses with a job of a client of the selected VMs (judged on the whole cluster); `jobs` / `clients`
    and the totals stay estate-wide, `ownerJobs` counts the owner's jobs."""
    import datetime as dt
    from sqlalchemy import func
    from ..config import get_settings
    from ..models import BackupStorageSnapshot, BackupTryLog
    from ..outage.models import OutageStorageUnit
    from ..timeutil import to_iso_utc, to_vn_date, vn_to_utc
    from .. import vm_ip
    from . import diagnose as dg
    from ..flex import service as flex_service
    now = now or dt.datetime.utcnow()
    day = day or to_vn_date(now)
    if keys is None:
        keys = _all_keys(db)
    jobs = analysis._load_jobs(db, keys, vn_to_utc(day - dt.timedelta(days=dg.BASELINE_DAYS)))
    lo, hi = vn_to_utc(day) - dt.timedelta(days=1), vn_to_utc(day) + dt.timedelta(days=2)
    S = BackupStorageSnapshot
    snaps = db.query(S).filter(S.nbu_key.in_(keys), S.captured_at.between(lo, hi)).all()
    have = {(s.nbu_key, s.name) for s in snaps}                # a pool with nothing in the window falls back to its newest snapshot
    newest = [i for k, n, i in db.query(S.nbu_key, S.name, func.max(S.id)).filter(S.nbu_key.in_(keys)).group_by(S.nbu_key, S.name)
              if (k, n) not in have]
    if newest:
        snaps += db.query(S).filter(S.id.in_(newest)).all()
    pool_history = [{**analysis._storage_dict(s), "volumes": json.loads(s.volumes_json or "[]")} for s in snaps]
    unit_pool = {(r.nbu_key, r.name): r.disk_pool for r in db.query(OutageStorageUnit).filter(
        OutageStorageUnit.nbu_key.in_(keys), OutageStorageUnit.disk_pool.isnot(None))}
    failed = {(j["nbuKey"], j["jobId"]) for j in jobs if status_codes.outcome(j.get("status")) == "failed" and j.get("endTime") and lo <= j["endTime"] < hi}
    try_logs: Dict[Any, Any] = {}
    ids = sorted({i for _, i in failed})
    for n in range(0, len(ids), 500):
        for r in (db.query(BackupTryLog).filter(BackupTryLog.nbu_key.in_(keys), BackupTryLog.job_id.in_(ids[n:n + 500]))
                  .order_by(BackupTryLog.try_no)):             # ascending: the largest try_no overwrites
            if (r.nbu_key, r.job_id) in failed:
                try_logs[(r.nbu_key, r.job_id)] = {"status": r.status, "endedAt": r.ended_at, "lines": (r.lines or "").splitlines()}
    owner = _owner_client_keys(db, osc)
    slack = max(dt.timedelta(hours=1), 2 * dt.timedelta(minutes=get_settings().poll_interval_minutes))   # a snapshot is "at the time" within two polls
    out = dg.diagnose(jobs, day, pool_history=pool_history, unit_pool=unit_pool, try_logs=try_logs, slack=slack, owner_clients=owner,
                      flex_hw=flex_service.diagnose_hw(db))
    if owner is not None:
        out["ownerScope"] = osc.describe(db)
    vm_ip.attach(db, [s for d in out["diagnoses"] for s in d["sampleJobs"]] + out["scattered"]["sampleJobs"] + out["heatmap"]["rows"],
                 vm_key="client", vc_key=None)
    first = db.query(func.min(BackupJob.end_time)).filter(BackupJob.nbu_key.in_(keys)).scalar()      # the earliest day with job data
    out.update(day=day.isoformat(), generatedAt=to_iso_utc(now), firstDay=to_vn_date(first).isoformat() if first else None)
    return out
