"""Khôi phục & DR — storage (catalog images, VCSA state, drills) and the one report every consumer reads (page, system card,
Excel / PDF, Inbox), plus the client → RPO map that backup/analysis uses for RPO by system criticality."""
import datetime as dt
import json
import logging
from collections import Counter, defaultdict
from typing import Any, Dict, Iterable, List, Optional, Tuple

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..backup.client import vm_client_keys
from ..timeutil import to_iso_utc
from . import rules as R
from ..outage.models import OutageSite, OutageSiteMember, OutageStorageUnit
from .models import DRILL_RESULTS, BackupImage, BackupImageState, RestoreDrill, VcsaState

logger = logging.getLogger(__name__)
VCSA_EVERY = dt.timedelta(hours=6)
CATALOG_DAYS = 8
CATALOG_MAX_AGE = dt.timedelta(days=2)    # check_catalog: the newest catalog read must be younger than this
JOB_DAYS = 30                          # attach_last_jobs: how far back a good job is looked for
RESTORE_DAYS = 400                     # first catalog read: every unexpired image (monthly fulls kept 1 year)
BASELINE_DAYS = 45                     # backup jobs read for a what-if baseline when the catalog has no Full
RESULT_LABELS = {"ok": "Đạt", "partial": "Đạt một phần", "failed": "Không đạt"}


# ---------------------------------------------------------------- storage
def store_images(db: Session, nbu_key: str, images: List[Dict[str, Any]], units: List[Dict[str, Any]],
                 now: Optional[dt.datetime] = None) -> int:
    """Newest restorable image per client of one primary server (replaced). Caller commits."""
    now = now or dt.datetime.utcnow()
    best = R.newest_restorable(images, {u["name"] for u in units if u.get("worm")}, now)
    db.query(BackupImageState).filter(BackupImageState.nbu_key == nbu_key).delete(synchronize_session=False)
    db.bulk_insert_mappings(BackupImageState, [{"nbu_key": nbu_key, "client_key": k[:255], "client": v["client"][:255], "policy": v["policy"],
                                                "last_backup_at": v["lastBackupAt"], "expires_at": v["expiresAt"], "copies": v["copies"],
                                                "immutable": v["immutable"], "captured_at": now} for k, v in best.items()])
    return len(best)


def sync_catalog(db: Session, cfg, now: Optional[dt.datetime] = None) -> Optional[int]:
    """Catalog + storage units of one NetBackup (after its job sync). The first read takes RESTORE_DAYS (every unexpired
    image), later ones from a day before the newest stored image (at least CATALOG_DAYS). A read error is logged and keeps
    the previous state."""
    from ..backup import client as nbu, demo_generator
    now = now or dt.datetime.utcnow()
    newest = db.query(func.max(BackupImage.backup_time)).filter(BackupImage.nbu_key == cfg.key).scalar()
    recent = now - dt.timedelta(days=CATALOG_DAYS)
    unread = db.query(BackupImage.id).filter(BackupImage.nbu_key == cfg.key, BackupImage.storage_units.is_(None),
                                             or_(BackupImage.expires_at > now, BackupImage.expires_at.is_(None))).first() is not None     # stored before copies were kept: re-read every live image once
    since = now - dt.timedelta(days=RESTORE_DAYS) if newest is None or unread else max(now - dt.timedelta(days=RESTORE_DAYS),
                                                                              min(recent, newest - dt.timedelta(days=1)))
    try:
        if cfg.demo:
            from ..backup.collector import _known_vm_names
            names = _known_vm_names(db, None)
            images = [i for i in (nbu.parse_image(x) for x in demo_generator.images_payload(cfg, names, now, since)) if i]
            units = [u for u in (nbu.parse_storage_unit(x) for x in demo_generator.storage_units_payload(cfg)) if u]
        else:
            images, units = nbu.collect_dr(cfg, since)
    except Exception:  # noqa: BLE001 — DR facts are optional: the job sync already succeeded
        logger.warning("NetBackup catalog not readable for %s", cfg.key, exc_info=True)
        return None
    store_restore_images(db, cfg.key, images, now)
    if unread:                                               # a full read happened: rows still NULL have no live copy in the catalog
        n = (db.query(BackupImage).filter(BackupImage.nbu_key == cfg.key, BackupImage.storage_units.is_(None))
             .update({BackupImage.storage_units: "[]"}, synchronize_session=False))
        logger.info("Catalog re-read for %s: %d image rows marked as read", cfg.key, n)
    _note_units(db, cfg.key, {u["name"] for u in units} | {c["storageUnit"] for i in images for c in i.get("copies") or [] if c.get("storageUnit")}, now,
                {u["name"]: pool_name(u["diskPool"], _pool_names(db, cfg.key)) for u in units if u.get("diskPool")})
    return store_images(db, cfg.key, [i for i in images if i["backupTime"] >= recent], units, now)


def _pool_names(db: Session, nbu_key: str) -> set:
    """Disk pool names of this server's latest storage read (what the Dung lượng / NAS what-if tables are keyed by)."""
    from ..models import BackupStorageSnapshot
    run = db.query(func.max(BackupStorageSnapshot.run_id)).filter(BackupStorageSnapshot.nbu_key == nbu_key).scalar()
    return {n for (n,) in db.query(BackupStorageSnapshot.name).filter(BackupStorageSnapshot.run_id == run)} if run else set()


def pool_name(raw: str, names: set) -> str:
    """The disk pool a storage unit points at, as the disk-pool list names it: NetBackup gives a name or an id that ends with
    "_<pool name>" (e.g. "PureDisk_nbu01_Backup_Storage"). Unmatched: the raw value."""
    if raw in names:
        return raw
    low = raw.lower()
    hits = [n for n in names if low == n.lower() or low.endswith("_" + n.lower())]
    return max(hits, key=len) if hits else raw                  # longest suffix wins ("Storage" vs "Backup_Storage")


def _note_units(db: Session, nbu_key: str, names: set, now: dt.datetime, pools: Optional[Dict[str, str]] = None) -> None:
    """Storage units seen by this server get a row (location NULL until an admin declares it; the declared fields of existing rows
    are left alone). `pools` (unit -> disk pool, read from the API) is kept current on every row."""
    pools = {k[:255]: v[:255] for k, v in (pools or {}).items()}
    have = {r.name: r for r in db.query(OutageStorageUnit).filter(OutageStorageUnit.nbu_key == nbu_key)}
    for n, pool in pools.items():
        if n in have and have[n].disk_pool != pool:
            have[n].disk_pool = pool
    db.bulk_insert_mappings(OutageStorageUnit, [{"nbu_key": nbu_key, "name": n, "disk_pool": pools.get(n), "first_seen": now, "updated_at": now}
                                                for n in sorted({x[:255] for x in names} - set(have))])


def store_restore_images(db: Session, nbu_key: str, images: List[Dict[str, Any]], now: dt.datetime) -> int:
    """Adds the images not stored yet (by backupId), refreshes the copies of the stored ones in the read window (a copy
    duplicated later by SLP) and removes the expired ones of one primary server. Caller commits."""
    stored: Dict[str, Any] = {}
    if images:
        first = min(im["backupTime"] for im in images)
        stored = {r[1]: r for r in db.query(BackupImage.id, BackupImage.backup_id, BackupImage.storage_units, BackupImage.copies,
                                            BackupImage.expires_at).filter(BackupImage.nbu_key == nbu_key, BackupImage.backup_time >= first)}
    seen = set(stored)
    rows, updates = [], []
    for im in images:
        bid = str(im.get("backupId") or f"{im['client']}_{int(im['backupTime'].timestamp())}")[:255]
        live = R.live_copies(im, now)
        if not im.get("clientKey") or not live:
            continue
        units = json.dumps(sorted(([c["storageUnit"], c["expiration"].isoformat() + "Z" if c.get("expiration") else None]
                                   for c in live if c.get("storageUnit")), key=lambda u: (u[0], u[1] or "")))
        expires = max((c["expiration"] for c in live if c.get("expiration")), default=None)
        if bid in seen:
            row = stored.get(bid)
            if row is not None and tuple(row[2:]) != (units, len(live), expires):
                updates.append({"id": row[0], "storage_units": units, "copies": len(live), "expires_at": expires})
            continue
        seen.add(bid)
        rows.append({"nbu_key": nbu_key, "backup_id": bid, "client_key": im["clientKey"][:255], "client": im["client"][:255],
                     "policy": im.get("policy"), "schedule": im.get("schedule"), "kind": im.get("kind") or "OTHER",
                     "cumulative": bool(im.get("cumulative")), "backup_time": im["backupTime"], "expires_at": expires,
                     "kbytes": im.get("kbytes"), "copies": len(live), "storage_units": units, "captured_at": now})
    db.bulk_update_mappings(BackupImage, updates)
    db.query(BackupImage).filter(BackupImage.nbu_key == nbu_key, BackupImage.expires_at <= now).delete(synchronize_session=False)
    db.bulk_insert_mappings(BackupImage, rows)
    return len(rows)


def _catalog(db: Session, keys: List[str]) -> List[Dict[str, Any]]:
    rows = db.query(BackupImage).filter(BackupImage.client_key.in_(keys)).all() if keys else []
    return [{"backupTime": r.backup_time, "kind": r.kind, "cumulative": r.cumulative, "kbytes": r.kbytes, "policy": r.policy,
             "schedule": r.schedule, "expiresAt": r.expires_at, "capturedAt": r.captured_at} for r in rows]


def _job_images(db: Session, keys: List[str], since: dt.datetime) -> List[Dict[str, Any]]:
    """Successful backup jobs of the client as images (baseline when the catalog has no Full yet)."""
    from ..backup.client import backup_kind, is_cumulative
    from ..models import BackupJob
    rows = (db.query(BackupJob.start_time, BackupJob.schedule_type, BackupJob.kbytes)
            .filter(BackupJob.client_key.in_(keys), BackupJob.category == "backup", BackupJob.status.in_((0, 1)),
                    BackupJob.start_time >= since).all()) if keys else []
    return [{"backupTime": t, "kind": backup_kind(st), "cumulative": is_cumulative(st), "kbytes": kb} for t, st, kb in rows if t]


def _long_term(points: List[Dict[str, Any]], before: dt.date) -> List[Dict[str, Any]]:
    """Newest restorable point of each month before the calendar (Việt Nam days), newest month first."""
    from ..timeutil import to_vn_date
    best: Dict[str, Dict[str, Any]] = {}
    for p in points:                                         # newest first
        d = to_vn_date(p["at"])
        if p["restorable"] and d < before:
            best.setdefault(d.strftime("%Y-%m"), p)
    return [{"month": m, "at": p["at"], "kind": p["kind"], "readGB": p["readGB"]} for m, p in sorted(best.items(), reverse=True)]


def client_detail(db: Session, key: str, osc=None, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """One backup client: its restore points (catalog; chains + calendar of the last weeks, one point a month before),
    the VM behind it (coverage matching: backup.client.vm_client_keys; within the owner scope `osc`), its policies as
    schedule forms and the baseline of a what-if from its real backups — size of the newest Full and daily change rate of
    its Incrementals (catalog, else the backup jobs of BASELINE_DAYS)."""
    from ..backup import analysis
    from ..backup.client import client_key
    from .. import data_access
    from . import simulate
    now = now or dt.datetime.utcnow()
    _, vms, _ = data_access.get_latest_combined(db, include_import=True)
    if osc is not None and osc.active:
        vms = osc.filter_vms(db, vms)
    vm = next((v for v in vms if key in vm_client_keys(v)), None)
    keys = sorted({key, *(vm_client_keys(vm) if vm else [])})
    catalog = _catalog(db, keys)
    res = simulate.stats(R.restore_points(catalog, chain_since=simulate.chain_since(now)), now)
    used = {p["policy"] for p in res["points"] if p["policy"]}
    policies = [{"nbuKey": p["nbuKey"], "name": p["name"], "policyType": p["policyType"], "active": p["active"],
                 "schedules": simulate.from_netbackup(p["schedules"])}
                for p in analysis.latest_policies(db, names=used, client_like=keys)      # SQL match, then the exact client key
                if p["name"] in used or any(client_key(str(c)) in keys for c in p["clients"] or [])]
    used_gb = vm.get("diskUsedGB") if vm else None
    base = simulate.baseline(catalog, used_gb)
    if base is None or base["sizeSource"] != "full" or base["changePct"] is None:
        jobs = simulate.baseline(_job_images(db, keys, now - dt.timedelta(days=BASELINE_DAYS)), used_gb)
        if jobs and jobs["sizeSource"] == "full":
            base = {**jobs, "from": "jobs"}
    if base is not None:
        base.setdefault("from", "catalog")
    res.update({"key": key, "policies": policies, "baseline": base, "at": now,
                "calendar": simulate.calendar(res["points"], [], [], now), "longTerm": _long_term(res["points"], simulate.calendar_start(now)),
                "capturedAt": max((c["capturedAt"] for c in catalog), default=None),
                "vm": {"name": vm.get("vm"), "ip": vm.get("ipAddress"), "vcenterKey": vm.get("vcenterKey"), "usedGB": used_gb,
                       "provGB": vm.get("diskProvGB"), "powerState": vm.get("powerState")} if vm else None})
    return res


def maybe_read_vcsa(db: Session, cfg, now: Optional[dt.datetime] = None) -> bool:
    """Read the appliance of one VMware vCenter every VCSA_EVERY (an error is stored as such, not raised). Commits before the network call (no transaction held while the appliance answers); the caller commits the row."""
    from ..storage import StorageError
    from ..vcenter import appliance
    now = now or dt.datetime.utcnow()
    row = db.query(VcsaState).filter(VcsaState.vcenter_key == cfg.key).first()
    if row is not None and now - row.captured_at < VCSA_EVERY:
        return False
    row = row or VcsaState(vcenter_key=cfg.key)
    db.commit()  # release the transaction before the network read; commit (not rollback) keeps any pending write of the caller
    try:
        d, err = (appliance.demo(cfg, now) if cfg.demo else appliance.read(cfg)), None
    except StorageError as exc:
        d, err = {}, str(exc)[:500]
    parse = lambda v: dt.datetime.fromisoformat(v[:-1]) if v else None  # noqa: E731
    row.health = json.dumps(d.get("health") or {})
    row.schedules, row.location = d.get("schedules") or 0, d.get("location")
    row.last_job_at, row.last_job_status, row.last_job_message = parse(d.get("lastJobAt")), d.get("lastJobStatus"), d.get("lastJobMessage")
    row.last_success_at, row.error, row.captured_at = parse(d.get("lastSuccessAt")), err, now
    db.add(row)
    return True


# ---------------------------------------------------------------- systems ↔ VMs ↔ backup clients
def system_members(db: Session) -> Dict[int, List[Dict[str, Any]]]:
    """system id → latest VM rows of its members (name + vCenter of the VM CI)."""
    from .. import data_access
    from ..cmdb.models import Ci
    from ..owners.models import SystemMember
    _h, vms, _ = data_access.get_latest_combined(db, None)
    by = {((v.get("vcenterKey") or ""), v.get("vm")): v for v in vms if v.get("vm")}
    out: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    for sid, name, attrs in db.query(SystemMember.system_id, Ci.name, Ci.attrs).join(Ci, Ci.id == SystemMember.ci_id).filter(Ci.status == "active"):
        vc = json.loads(attrs or "{}").get("vcenterKey") or ""
        out[sid].append(by.get((vc, name)) or {"vm": name, "vcenterKey": vc})
    return out


def client_rpo(db: Session, rpo_text: str, members: Optional[Dict[int, List[Dict[str, Any]]]] = None) -> Dict[str, Tuple[float, int]]:
    """backup client key → (RPO hours, criticality) of its most critical system (lowest level number when a client serves several). Feeds backup/analysis.
    members: `system_members(db)` when the caller already read it."""
    from ..owners.models import System
    rpo = R.parse_rpo(rpo_text)
    crit = {s.id: s.criticality for s in db.query(System.id, System.criticality).filter(System.status == "active")}
    best: Dict[str, int] = {}
    for sid, vms in (members if members is not None else system_members(db)).items():
        if sid not in crit:
            continue
        for v in vms:
            c = crit[sid]
            for k in vm_client_keys(v):
                best[k] = min(best.get(k, c), c)
    return {k: (float(rpo[c]), c) for k, c in best.items()}


def latest_images(db: Session, keys: Optional[Iterable[str]] = None) -> Dict[str, BackupImageState]:
    """client key → its newest restorable image over every primary server (one read; `keys` limits it to those client keys)."""
    from ..cmdb.registry import chunks
    images: Dict[str, BackupImageState] = {}
    queries = [db.query(BackupImageState)] if keys is None else [db.query(BackupImageState).filter(BackupImageState.client_key.in_(p)) for p in chunks(sorted(set(keys)))]
    for q in queries:
        for im in q:
            cur = images.get(im.client_key)
            if cur is None or im.last_backup_at > cur.last_backup_at:
                images[im.client_key] = im
    return images


def backup_unusable(db: Session, now: dt.datetime, statuses: Optional[List[Dict[str, Any]]] = None,
                    check_catalog: bool = False) -> Optional[Tuple[str, str]]:
    """(code, text) of why backup data cannot be trusted: off · nosource · error · stale (catalog not read within CATALOG_MAX_AGE,
    only with check_catalog); None = usable. `statuses` = source_status.status_all of the caller's round (read here when omitted)."""
    from .. import source_status
    from ..features import get_features, is_on
    if not is_on(get_features(db), "backup"):
        return "off", "Module backup đang tắt"
    nbu = [s for s in (statuses if statuses is not None else source_status.status_all(db, now, families={"backup"})) if s["family"] == "backup"]
    if not nbu:
        return "nosource", "Chưa khai báo nguồn NetBackup"
    bad = [s["name"] for s in nbu if s["state"] != "ok"]
    if bad:
        return "error", f"Nguồn NetBackup {', '.join(bad)} lỗi hoặc dữ liệu cũ"
    if check_catalog:
        at = db.query(func.max(BackupImageState.captured_at)).filter(BackupImageState.nbu_key.in_([s["key"] for s in nbu])).scalar()
        if at is None or now - at > CATALOG_MAX_AGE:
            return "stale", "Catalog NetBackup chưa đọc được hoặc đã cũ"
    return None


def vm_backups(db: Session, vm_rows: Dict[Any, Dict[str, Any]], now: dt.datetime, th=None,
               systems: Optional[Dict[Any, Dict[str, Any]]] = None, universe: Optional[Iterable[Dict[str, Any]]] = None) -> Dict[Any, Dict[str, Any]]:
    """Backup state per VM. vm_rows / systems / result share the caller's keys (e.g. VM CI id); `systems` = `owners.service.systems_of_vms`.
    state: ok (within RPO) · late (over RPO) · none (no catalog row) · ambiguous (its only matching client key is shared by
    several VMs of `universe` — default vm_rows, pass every VM so a subset cannot hide a shared key — so the image cannot be assigned). RPO = the system's criticality (active system), else `th.rpo_hours`."""
    from ..backup import service as backup_service
    th = th or backup_service.thresholds(db)
    rpo = R.parse_rpo(th.rpo_by_criticality)
    keys = {k: vm_client_keys(v) for k, v in vm_rows.items()}
    wanted = {c for ks in keys.values() for c in ks}
    images = latest_images(db, wanted)
    users: Dict[str, int] = Counter(c for v in (vm_rows.values() if universe is None else universe) for c in set(vm_client_keys(v)) if c in wanted)
    out: Dict[Any, Dict[str, Any]] = {}
    for k in vm_rows:
        sysd = (systems or {}).get(k)
        rpo_h = float(rpo[sysd["criticality"]]) if sysd else float(th.rpo_hours)
        own = [c for c in keys[k] if users[c] == 1 and c in images]
        im = images[own[0]] if own else None
        state = "ambiguous" if im is None and any(c in images for c in keys[k]) else "none"
        hours = round((now - im.last_backup_at).total_seconds() / 3600, 1) if im else None
        if im:
            state = "ok" if hours <= rpo_h else "late"
        out[k] = {"state": state, "lastBackupAt": im.last_backup_at.isoformat() + "Z" if im else None, "hoursSince": hours,
                  "rpoHours": rpo_h, "immutable": bool(im and im.immutable)}
    return out


def full_report(db: Session, osc=None, today: Optional[dt.date] = None) -> Dict[str, Any]:
    """`report` + `disks` (VMs with a disk that a VMware backup leaves out): the page, the PDF / Excel and the ISO evidence."""
    from . import disks
    members = system_members(db)
    return {**report(db, today, osc=osc, members=members), "disks": disks.report(db, members, osc)}


def page_report(db: Session, osc=None) -> Dict[str, Any]:
    """`full_report` for the page: + `lastSuccessAt` of each VM with a catalog image: its newest good backup job of the last JOB_DAYS days, so the page can say
    when job history and catalog disagree (same check as Client & RPO). One query per 500 clients."""
    from ..cmdb.registry import chunks
    from ..models import BackupJob as J
    rep = full_report(db, osc)
    rows = [r for s in rep["systems"] for r in s["vmRows"] if r["clientKey"]]
    last: Dict[str, dt.datetime] = {}
    for keys in chunks(sorted({r["clientKey"] for r in rows})):
        last.update(db.query(J.client_key, func.max(func.coalesce(J.end_time, J.start_time))).filter(
            J.client_key.in_(keys), J.category == "backup", J.state == "DONE", J.status <= 1,
            J.start_time >= dt.datetime.utcnow() - dt.timedelta(days=JOB_DAYS)).group_by(J.client_key).all())
    for r in rows:
        r["lastSuccessAt"] = to_iso_utc(last.get(r["clientKey"]))
    return rep


def report(db: Session, today: Optional[dt.date] = None, now: Optional[dt.datetime] = None, osc=None, th=None, members=None) -> Dict[str, Any]:
    """osc (owner filter): the selected systems, their drills, and the VCSA of the vCenters their VMs run on.
    th / members: backup thresholds / `system_members(db)` the caller already read (one inventory read per request)."""
    from ..backup import service as backup_service
    from ..owners.models import System
    from ..spend.fiscal import today_vn
    today, now = today or today_vn(), now or dt.datetime.utcnow()
    rpo = R.parse_rpo((th or backup_service.thresholds(db)).rpo_by_criticality)
    images = latest_images(db)
    drills = db.query(RestoreDrill).order_by(RestoreDrill.drilled_on.desc(), RestoreDrill.id.desc()).all()
    last_drill: Dict[int, RestoreDrill] = {}
    for d in drills:
        last_drill.setdefault(d.system_id, d)
    members = members if members is not None else system_members(db)
    fp = osc.footprint(db) if osc is not None else None
    sq = db.query(System).filter(System.status == "active")
    if fp is not None:
        sq = sq.filter(System.id.in_(fp["systemIds"] or [-1]))
        drills = [d for d in drills if d.system_id in fp["systemIds"]]
    systems = []
    for s in sq.order_by(System.criticality, System.code):
        vms = members.get(s.id, [])
        rows = []
        for v in vms:
            im = next((images[k] for k in vm_client_keys(v) if k in images), None)
            rows.append({"clientKey": im.client_key if im else None, "vm": v["vm"], "vcenterKey": v.get("vcenterKey") or "", "ip": v.get("ipAddress"),
                         "lastBackupAt": im.last_backup_at.isoformat() + "Z" if im else None,
                         "hoursSince": round((now - im.last_backup_at).total_seconds() / 3600, 1) if im else None,
                         "expiresAt": im.expires_at.isoformat() + "Z" if im and im.expires_at else None,
                         "copies": im.copies if im else 0, "immutable": bool(im and im.immutable)})
        protected = sum(1 for r in rows if r["lastBackupAt"])
        imm = sum(1 for r in rows if r["immutable"])
        ld = last_drill.get(s.id)
        done = (ld.drilled_on, today, ld.result) if ld else (None, today)
        due = R.drill_due(s.criticality, *done)
        dl, il = R.drill(s.criticality, *done), R.immutable(s.criticality, protected, imm)
        late = [r for r in rows if r["hoursSince"] is not None and r["hoursSince"] > rpo[s.criticality]]
        # the system level = the worst of its parts (drill, immutable copy, RPO), so every table of the page shows one level per system
        rl = ({"level": "bad" if s.criticality in R.CRITICAL else "warn", "reason": f"{len(late)} VM quá RPO {rpo[s.criticality]:g} giờ"} if late
              else {"level": "ok", "reason": None})
        systems.append({"id": s.id, "code": s.code, "name": s.name, "criticality": s.criticality, "rpoHours": rpo[s.criticality],
                        "vms": len(rows), "protected": protected, "immutable": imm, "overRpo": len(late),
                        "lastDrill": {"on": ld.drilled_on.isoformat(), "result": ld.result, "resultLabel": RESULT_LABELS[ld.result],
                                      "rtoMinutes": ld.rto_minutes} if ld else None,
                        "drillDue": due.isoformat() if due else None, "drillDaysLeft": (due - today).days if due else None,
                        "drill": dl, "immutableCheck": il, "level": R.worst([dl["level"], il["level"], rl["level"]]),
                        "reasons": [x for x in (dl["reason"], il["reason"], rl["reason"]) if x], "vmRows": rows})
    vcsa = []
    vq = db.query(VcsaState)
    if fp is not None:
        vq = vq.filter(VcsaState.vcenter_key.in_(fp["vcenters"] or [""]))
    for v in vq.order_by(VcsaState.vcenter_key):
        st = {"health": json.loads(v.health or "{}"), "schedules": v.schedules, "lastJobStatus": v.last_job_status,
              "lastJobMessage": v.last_job_message, "lastSuccessAt": v.last_success_at, "error": v.error}
        a = R.vcsa(st, now)
        vcsa.append({"vcenterKey": v.vcenter_key, "health": st["health"], "schedules": v.schedules, "location": v.location,
                     "lastJobAt": v.last_job_at.isoformat() + "Z" if v.last_job_at else None, "lastJobStatus": v.last_job_status,
                     "lastSuccessAt": v.last_success_at.isoformat() + "Z" if v.last_success_at else None, "error": v.error,
                     "checkedAt": v.captured_at.isoformat() + "Z", **a})
    names = {s["id"]: f"{s['code']} — {s['name']}" for s in systems}
    return {"systems": systems, "vcsa": vcsa, "rpo": rpo, "ownerScope": osc.describe(db) if fp is not None else "",
            "drills": [{"id": d.id, "systemId": d.system_id, "system": names.get(d.system_id), "vm": d.vm, "on": d.drilled_on.isoformat(),
                        "performedBy": d.performed_by, "backupRef": d.backup_ref, "rtoMinutes": d.rto_minutes, "result": d.result,
                        "resultLabel": RESULT_LABELS[d.result], "evidence": d.evidence, "note": d.note} for d in drills[:500]],
            "summary": {"systems": len(systems), "critical": sum(1 for s in systems if s["criticality"] in R.CRITICAL),
                        "noImmutable": sum(1 for s in systems if s["immutableCheck"]["level"] != "ok"),
                        "drillDue": sum(1 for s in systems if s["drill"]["level"] == "bad"),
                        "vcsaIssues": sum(1 for v in vcsa if v["level"] in ("crit", "bad", "warn")),
                        "catalogClients": len(images)}}


def due_drills(db: Session, today: dt.date, days: int) -> List[Dict[str, Any]]:
    """Criticality 1–2 systems whose next drill is due within `days` (late ones included), soonest first. One query per table."""
    from ..owners.models import System
    last = {sid: (on, result) for sid, on, result in db.query(RestoreDrill.system_id, RestoreDrill.drilled_on, RestoreDrill.result)
            .order_by(RestoreDrill.drilled_on, RestoreDrill.id)}        # the newest drill of a system wins
    end, out = today + dt.timedelta(days=days), []
    for s in db.query(System).filter(System.status == "active", System.criticality.in_(R.CRITICAL)):
        on, result = last.get(s.id, (None, "ok"))
        due = R.drill_due(s.criticality, on, today, result)
        if due <= end:
            out.append({"id": s.id, "code": s.code, "name": s.name, "criticality": s.criticality, "last": on, "due": due,
                        "daysLeft": (due - today).days})
    return sorted(out, key=lambda x: (x["due"], x["code"]))


# ---------------------------------------------------------------- drills
def _gaps(rto: Optional[int], evidence: Optional[str]) -> List[str]:
    """What a pass still lacks as proof (0 minutes is not a measurement)."""
    return [name for name, value in (("RTO đo được (từ 1 phút)", rto), ("biên bản", evidence)) if not value]


def add_drill(db: Session, data: Dict[str, Any], user: str, today: dt.date, old: Optional[RestoreDrill] = None) -> RestoreDrill:
    """New drill, or `old` corrected in place: its recorder and time stay, and a VM / day left as recorded is not judged by today's members.
    A pass needs a measured RTO and minutes; one recorded before that rule keeps its gaps while its system and day stay."""
    from ..owners.models import System
    try:
        sid = int(data.get("systemId"))
    except (TypeError, ValueError):
        raise ValueError("Chọn hệ thống.") from None
    if db.get(System, sid) is None:
        raise ValueError("Hệ thống không tồn tại.")
    try:
        on = dt.date.fromisoformat(str(data.get("on") or ""))
    except ValueError:
        raise ValueError("Ngày diễn tập không hợp lệ (yyyy-mm-dd).") from None
    if on > today or (on < today - dt.timedelta(days=3 * 366) and not (old and on == old.drilled_on)):
        raise ValueError("Ngày diễn tập phải trong 3 năm qua và không ở tương lai.")
    result = data.get("result")
    if result not in DRILL_RESULTS:
        raise ValueError("Kết quả phải là Đạt / Đạt một phần / Không đạt.")
    who = str(data.get("performedBy") or "").strip()[:255]
    if not who:
        raise ValueError("Cần người thực hiện.")
    rto = data.get("rtoMinutes")
    try:
        rto = int(rto) if rto not in (None, "") else None
    except (TypeError, ValueError):
        raise ValueError("RTO đo được tính bằng phút (số nguyên).") from None
    if rto is not None and not 0 <= rto <= 60 * 24 * 30:
        raise ValueError("RTO đo được từ 0 đến 43.200 phút.")
    txt = lambda k, n: (str(data.get(k) or "").strip()[:n] or None)  # noqa: E731
    vm = txt("vm", 255)
    if vm and not (old and vm == old.vm and sid == old.system_id):
        from ..cmdb.models import Ci
        from ..owners.models import SystemMember
        names = {n.lower() for n, in db.query(Ci.name).join(SystemMember, SystemMember.ci_id == Ci.id).filter(SystemMember.system_id == sid)}
        if vm.lower() not in names:
            raise ValueError(f"VM {vm} không thuộc hệ thống này.")
    evidence = txt("evidence", 500)
    if result == "ok":
        kept = _gaps(old.rto_minutes, old.evidence) if old and old.result == "ok" and (old.system_id, old.drilled_on) == (sid, on) else []
        missing = [g for g in _gaps(rto, evidence) if g not in kept]
        if missing:
            raise ValueError(f"Kết quả Đạt cần có {' và '.join(missing)}.")
    d = old or RestoreDrill(created_by=user)
    d.system_id, d.vm, d.drilled_on, d.performed_by, d.rto_minutes, d.result = sid, vm, on, who, rto, result
    d.backup_ref, d.evidence, d.note = txt("backupRef", 255), evidence, txt("note", 1000)
    db.add(d)
    return d


# ---------------------------------------------------------------- demo
def seed_demo(db: Session) -> None:
    """DEMO only, while there is no system at all: two systems (criticality 1 and 2) with a few VMs each, and an old drill for
    the second — so the DR page and Inbox have something to show. Systems typed by people are never touched."""
    from types import SimpleNamespace as NS
    from ..cmdb.models import Ci
    from ..owners import service as owners
    from ..owners.models import System, SystemMember
    _seed_outage_demo(db)
    if db.query(System.id).first():
        return
    vms = db.query(Ci.id, Ci.name).filter(Ci.type == "vm", Ci.status == "active").order_by(Ci.name).all()
    if len(vms) < 8:
        return
    who = NS(username="demo", is_admin=True, owner_admin=True, auth_source="local")
    core = owners.create(db, who, {"name": "Core Banking (demo)", "criticality": 1, "ownerEmail": ""})
    web = owners.create(db, who, {"name": "Cổng thông tin (demo)", "criticality": 2, "ownerEmail": ""})
    now = dt.datetime.utcnow()
    db.add_all([SystemMember(ci_id=cid, system_id=(core if i < 4 else web).id, source="manual", assigned_by="demo", assigned_at=now)
                for i, (cid, _n) in enumerate(vms[:8])])
    db.add(RestoreDrill(system_id=web.id, vm=vms[4][1], drilled_on=dt.date.today() - dt.timedelta(days=430), performed_by="demo",
                        result="ok", rto_minutes=95, evidence="Biên bản DR-2025-07 (mẫu demo)", created_by="demo"))


def _seed_outage_demo(db: Session) -> None:
    """DEMO only: site DC = all demo vCenters but the last, site DR = the last one (DC.dr_site = DR; one vCenter = DC alone), and the
    locations of the demo storage units that an admin has not declared: the normal one on DC, the WORM one on DR (else offsite)."""
    from ..config import get_settings
    cfg = get_settings()
    demo = [c for c in cfg.vcenters() if c.demo]
    if not demo:
        return
    vcs = [c.key for c in demo if getattr(c, "platform", "vmware") == getattr(demo[0], "platform", "vmware")]
    dr = len(vcs) > 1
    members = {k: "DC" for k in (vcs[:-1] if dr else vcs)}
    if dr:
        members[vcs[-1]] = "DR"
    if db.query(OutageSite.name).first() is None:            # only on an empty table: never re-create what an admin removed
        for name in dict.fromkeys(members.values()):
            db.add(OutageSite(name=name, updated_by="demo"))
        db.flush()
        if dr:
            db.get(OutageSite, "DC").dr_site = "DR"
        db.add_all([OutageSiteMember(vcenter_key=k, site=s, updated_by="demo") for k, s in members.items()])
    where = {"stu-msdp-01": ("site", "DC"), "stu-msdp-dr-worm": ("site", "DR") if dr else ("offsite", None)}
    for u in db.query(OutageStorageUnit).filter(OutageStorageUnit.name.in_(where), OutageStorageUnit.location.is_(None), OutageStorageUnit.updated_by.is_(None),
                                                OutageStorageUnit.nbu_key.in_([n.key for n in cfg.netbackups() if n.demo])):
        u.location, u.site, u.updated_by = (*where[u.name], "demo")
