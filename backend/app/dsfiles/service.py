"""Orphaned datastore files (R2): scheduled scan of one datastore per vCenter, candidates kept until seen twice.

Read-only on vCenter (`vcenter/dsfiles.py`); the leader runs `scan_round` as the last step of the poll round."""
import datetime as dt
import hashlib
import logging
import time
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from .. import config, leader
from ..collectors.locks import SourceBusy, source_lock
from ..config import get_settings
from ..database import SessionLocal
from ..models import DatastoreState
from ..shared.identity import SCANNABLE_DS_TYPES, datastore_backing_key
from ..timeutil import parse_iso_utc, to_iso_utc
from ..vcenter import dsfiles as client
from . import rules
from .models import WHOLE, DsFileFinding, DsScanState

logger = logging.getLogger(__name__)

REST_HOURS = 24            # a vCenter whose Task timed out (or lacks the right) is left alone this long; failed datastores retry after it
VERIFY_HOURS = 1           # in-use re-check of datastores with findings, at most this often (prune reads every VM)
SHOW_HOURS = 24            # findings whose in-use set was not confirmed within this window are not shown
NO_PERMISSION = "Tài khoản ICO thiếu quyền"      # start of the note; the client adds which right, on what
SHARED = "Datastore dùng chung với vCenter khác — chưa quét (hoãn)"
NO_BACKING = "Không xác định được LUN / export NFS phía sau — chưa quét"
NEVER_SCANNED = (SHARED, NO_BACKING)
UNSYNCED = "Có vCenter đã khai chưa đồng bộ datastore — chưa biết datastore nào dùng chung, chưa quét"


def _fresh_since(now: dt.datetime) -> dt.datetime:
    """A datastore not scanned for 1,5 cycles is no longer reported on."""
    return now - dt.timedelta(hours=1.5 * config.DSSCAN_HOURS)


def _pkey(path: str) -> str:
    return hashlib.sha1(path.encode("utf-8")).hexdigest()


def _state(db: Session, vc: str, ds_key: str) -> DsScanState:
    row = db.query(DsScanState).filter_by(vcenter_key=vc, ds_key=ds_key).one_or_none()
    if row is None:
        row = DsScanState(vcenter_key=vc, ds_key=ds_key, ds_name="", scanned_at=dt.datetime.utcnow(), status="running")
        db.add(row)
    return row


def _resting(states: Dict[Any, DsScanState], vc: str, now: dt.datetime, manual: bool = False) -> bool:
    w = states.get((vc, WHOLE))
    if w is None or (manual and (w.note or "").startswith(NO_PERMISSION)):      # a timeout still rests: its Task may be running
        return False
    return w.scanned_at > now - dt.timedelta(hours=REST_HOURS)


def pick(db: Session, cfgs: List[Any], now: dt.datetime, manual: bool = False) -> Dict[str, DatastoreState]:
    """vCenter key → the one datastore to scan now. `cfgs` = every declared VMware vCenter (the backing must be unique among them);
    only those with `ds_scan` get a pick. Datastores that cannot be scanned get a `skipped` row (written on change only).
    manual ("Quét ngay") skips only the day of rest after a missing right; every other interval stays."""
    scanning = [c.key for c in cfgs if c.ds_scan]
    if not scanning:
        return {}
    # every stored datastore, also of a vCenter switched off now: a LUN it shares must not look unused
    ds = db.query(DatastoreState).all()
    states = {(s.vcenter_key, s.ds_key): s for s in db.query(DsScanState).filter(DsScanState.vcenter_key.in_(scanning)).all()}
    synced = {d.vcenter_key for d in ds}
    if any(c.key not in synced for c in cfgs):
        for vc in scanning:
            if not _resting(states, vc, now):
                _rest(db, vc, UNSYNCED, now)
        db.commit()
        return {}
    for vc in scanning:      # every vCenter is synced: this reason is over, no need to wait out the day
        w = states.get((vc, WHOLE))
        if w is not None and w.note == UNSYNCED:
            db.delete(states.pop((vc, WHOLE)))
    keys = {id(d): datastore_backing_key(d) for d in ds}
    seen: Dict[Any, set] = {}
    for d in ds:
        if keys[id(d)]:
            seen.setdefault(keys[id(d)], set()).add(d.vcenter_key)
    due = now - dt.timedelta(hours=config.DSSCAN_HOURS)
    best: Dict[str, Any] = {}
    for d in ds:
        if (d.vcenter_key not in scanning or (d.ds_type or "").lower() not in SCANNABLE_DS_TYPES or not d.accessible
                or (d.maintenance or "normal") != "normal"):
            continue
        k = keys[id(d)]
        why = NO_BACKING if k is None else SHARED if len(seen[k]) > 1 else None
        row = states.get((d.vcenter_key, d.ds_key))
        if why:
            if row is None or row.status != "skipped" or row.note != why:
                r = row or _state(db, d.vcenter_key, d.ds_key)
                r.ds_name, r.status, r.note, r.scanned_at, r.finished_at = d.name, "skipped", why, now, now
            continue
        # skipped by pick (shared / no backing) = never scanned; a blocked scan rests a full cycle like any other
        last = row.scanned_at if row is not None and row.note not in NEVER_SCANNED else None
        st = row.status if row is not None else None
        retry = st in ("error", "running")    # failed / cut short: try again after a day
        refused = st == "no_permission"       # the vCenter row rests for it; once that ends its note is old
        if not refused and last is not None and last > (now - dt.timedelta(hours=REST_HOURS) if retry else due):
            continue
        order = (not (manual and refused), last or dt.datetime.min, d.name)
        if d.vcenter_key not in best or order < best[d.vcenter_key][0]:
            best[d.vcenter_key] = (order, d)
    db.commit()
    return {vc: d for vc, (_o, d) in best.items() if not _resting(states, vc, now, manual)}


def _rest(db: Session, vc: str, note: str, now: dt.datetime) -> None:
    w = _state(db, vc, WHOLE)
    w.scanned_at, w.status, w.note, w.finished_at = now, "error", note[:500], now


def claim(db: Session, vc: str, ds: DatastoreState, now: dt.datetime) -> None:
    """Take the datastore for this round: committed before the client runs, so another pod / a restart does not scan it again."""
    r = _state(db, vc, ds.ds_key)
    r.ds_name, r.status, r.scanned_at, r.finished_at, r.note, r.file_count = ds.name, "running", now, None, None, 0
    db.commit()


def store(db: Session, vc: str, ds_key: str, result: Dict[str, Any], now: dt.datetime, demo: bool = False) -> int:
    """Keep the findings of one datastore: known path → first_seen kept, seen_count + 1; new → 1; gone → deleted.
    A `blocked` scan leaves the old findings alone. Demo data counts as already seen twice, so the page is not empty for a week."""
    r = _state(db, vc, ds_key)
    r.finished_at = now
    out = rules.classify(result, now)
    if out["note"]:
        r.status, r.note = "skipped", str(out["note"])[:500]
        db.commit()
        return 0
    old = {f.path_key: f for f in db.query(DsFileFinding).filter_by(vcenter_key=vc, ds_key=ds_key).all()}
    keep = set()
    for f in out["findings"]:
        path = f["path"][:1024]
        k = _pkey(path)
        keep.add(k)
        row = old.get(k)
        if row is None:
            row = DsFileFinding(vcenter_key=vc, ds_key=ds_key, path=path, path_key=k, first_seen=now, seen_count=0)
            db.add(row)
        row.kind, row.size_gb, row.files, row.modified_at = f["kind"], f["sizeGb"], f["files"], parse_iso_utc(f["modifiedAt"])
        row.last_seen = now
        row.seen_count = max(2 if demo else 1, (row.seen_count or 0) + 1)
    for k, row in old.items():
        if k not in keep:
            db.delete(row)
    r.status, r.note, r.file_count, r.verified_at = "ok", None, len(result.get("files") or []), now
    r.skipped_dirs = out["skippedDirs"]
    from ..showback import reclaim_track
    db.flush()      # an error in the findings themselves is raised, not taken for one of the follow-up
    try:            # same transaction as the findings it closes, but a failure there must not lose the scan
        with db.begin_nested():
            reclaim_track.on_scan(db, vc, ds_key, result.get("files") or [], {f["path"][:1024] for f in out["findings"]}, now)
    except Exception:  # noqa: BLE001
        logger.exception("Reclaim follow-up of the scan failed for %s %s", vc, ds_key)
    db.commit()
    return len(out["findings"])


_prune_tried: Dict[str, dt.datetime] = {}   # vCenter → last in-use read, trusted or not (a blocked read must not repeat every round)


def prune(db: Session, cfg: Any, now: dt.datetime) -> int:
    """Delete findings that a VM uses now (a VM registered / re-attached after the scan); an untrusted read removes nothing
    and leaves `verified_at` as it was, so the findings drop off the page after SHOW_HOURS. At most every VERIFY_HOURS."""
    rows = (db.query(DsFileFinding.id, DsFileFinding.ds_key, DsFileFinding.path, DsFileFinding.kind)
            .filter_by(vcenter_key=cfg.key).all())          # plain tuples: still usable after the commit below
    fresh = now - dt.timedelta(hours=VERIFY_HOURS)
    if not rows or _prune_tried.get(cfg.key, dt.datetime.min) > fresh:
        return 0
    checked = dict(db.query(DsScanState.ds_key, DsScanState.verified_at).filter(DsScanState.vcenter_key == cfg.key))
    if all((checked.get(r.ds_key) or dt.datetime.min) > fresh for r in rows):      # just verified by a scan
        return 0
    _prune_tried[cfg.key] = now
    ds_keys = sorted({r.ds_key for r in rows})
    db.commit()         # release the connection while the vCenter read runs
    try:
        got = client.read_used(cfg, ds_keys)
    except Exception:  # noqa: BLE001
        logger.exception("Datastore in-use read failed for %s", cfg.key)
        return 0
    for k, u in got.items():
        if u and u.get("blocked"):      # say why the findings are about to leave the page; cleared by the next trusted read
            (db.query(DsScanState).filter_by(vcenter_key=cfg.key, ds_key=k, status="ok")
             .update({DsScanState.note: str(u["blocked"])[:500]}, synchronize_session=False))
    trusted = {k: rules.used_index(u.get("used"), u.get("vmxDirs")) for k, u in got.items() if u and not u.get("blocked")}
    gone = [r.id for r in rows if r.ds_key in trusted and rules.is_used(r.path, r.kind, trusted[r.ds_key])]
    if gone:      # in use again: not a cleaned file
        from ..showback import reclaim_track
        ids = set(gone)
        reclaim_track.drop_files(db, cfg.key, [(r.ds_key, r.path) for r in rows if r.id in ids])
        db.query(DsFileFinding).filter(DsFileFinding.id.in_(gone)).delete(synchronize_session=False)
    if trusted:
        (db.query(DsScanState).filter(DsScanState.vcenter_key == cfg.key, DsScanState.ds_key.in_(list(trusted)))
         .update({DsScanState.verified_at: now, DsScanState.note: None}, synchronize_session=False))
    db.commit()
    return len(gone)


def _fail(db: Session, vc: str, ds_key: str, status: str, note: str, now: dt.datetime) -> None:
    r = _state(db, vc, ds_key)
    r.status, r.note, r.finished_at = status, note[:500], now
    db.commit()


def scan_round(now: Optional[dt.datetime] = None, manual: bool = False) -> Optional[Dict[str, int]]:
    """One datastore per opted-in vCenter. manual = the "Quét ngay" button: any pod, see pick()."""
    cfgs = get_settings().vmware_vcenters()
    enabled = [c for c in cfgs if c.ds_scan]
    if not enabled:
        return None
    out = {"scanned": 0, "findings": 0, "errors": 0}
    deadline = time.monotonic() + config.DSSCAN_BUDGET_SECONDS
    with SessionLocal() as db:
        picks = pick(db, cfgs, now or dt.datetime.utcnow(), manual)
        for cfg in enabled:
            if not manual and not leader.is_leader():      # runs beside the poll loop: stop if this pod lost leadership meanwhile
                break
            try:
                with source_lock("dsscan", cfg.key):
                    at = dt.datetime.utcnow() if now is None else now
                    prune(db, cfg, at)
                    ds = picks.get(cfg.key)
                    # a Task is only started with time for its full timeout: a budget cut is not a slow vCenter
                    if ds is None or deadline - time.monotonic() < config.DSSCAN_TASK_TIMEOUT:
                        continue
                    claim(db, cfg.key, ds, at)
                    try:
                        res = client.scan(cfg, ds.ds_key, config.DSSCAN_TASK_TIMEOUT)
                    except client.DsScanNoPermission as exc:
                        logger.warning("Datastore scan refused on %s %s: %s", cfg.key, ds.ds_key, exc)
                        note = f"{NO_PERMISSION} {exc}"
                        _fail(db, cfg.key, ds.ds_key, "no_permission", note, at)
                        _rest(db, cfg.key, f"{note} – datastore {ds.name}", at)      # the other datastores would fail the same way
                        db.commit()
                        out["errors"] += 1
                    except client.DsScanTimeout as exc:
                        _fail(db, cfg.key, ds.ds_key, "error", str(exc), at)
                        _rest(db, cfg.key, str(exc), at)      # a slow vCenter rests
                        db.commit()
                        out["errors"] += 1
                    except client.DsScanError as exc:
                        _fail(db, cfg.key, ds.ds_key, "error", str(exc), at)
                        out["errors"] += 1
                    except Exception:  # noqa: BLE001
                        logger.exception("Datastore scan failed for %s", cfg.key)
                        _fail(db, cfg.key, ds.ds_key, "error", "Không quét được datastore (xem log)", at)
                        out["errors"] += 1
                    else:
                        out["findings"] += store(db, cfg.key, ds.ds_key, res, at, cfg.demo)
                        out["scanned"] += 1
                        # the right is there: drop the old reason, the schedule goes on
                        db.query(DsScanState).filter_by(vcenter_key=cfg.key, ds_key=WHOLE).delete()
                        db.commit()
            except SourceBusy:
                continue
    return out


def rows(db: Session, keys: List[str], now: Optional[dt.datetime] = None) -> List[Dict[str, Any]]:
    """Candidates for the page: seen on ≥ 2 scans and still fresh (a datastore not scanned for 1,5 cycles drops out)."""
    now = now or dt.datetime.utcnow()
    if not keys:
        return []
    fresh = _fresh_since(now)
    # the last scan must be ok and the in-use set confirmed lately (VM disconnected, vCenter unreachable: not shown)
    q = (db.query(DsFileFinding, DsScanState)
         .join(DsScanState, (DsScanState.vcenter_key == DsFileFinding.vcenter_key) & (DsScanState.ds_key == DsFileFinding.ds_key))
         .filter(DsFileFinding.vcenter_key.in_(keys), DsFileFinding.seen_count >= 2, DsFileFinding.last_seen >= fresh,
                 DsScanState.status == "ok", DsScanState.verified_at >= now - dt.timedelta(hours=SHOW_HOURS)))
    out = [{"vcenterKey": f.vcenter_key, "dsKey": f.ds_key, "dsName": s.ds_name, "path": f.path,
            "kind": f.kind, "sizeGb": f.size_gb, "files": f.files, "modifiedAt": to_iso_utc(f.modified_at),
            "firstSeen": to_iso_utc(f.first_seen), "lastSeen": to_iso_utc(f.last_seen), "seenCount": f.seen_count,
            "scannedAt": to_iso_utc(s.scanned_at)} for f, s in q]
    out.sort(key=lambda r: (-r["sizeGb"], r["path"]))
    return out


def status(db: Session, cfgs: List[Any], now: Optional[dt.datetime] = None) -> List[Dict[str, Any]]:
    """Per vCenter with the scan on: datastores scanned / failed / skipped / without permission, folders left out, last scan,
    note = why the vCenter rests, else the latest reason a datastore gave no result."""
    on = [c for c in cfgs if c.ds_scan]
    now = now or dt.datetime.utcnow()
    recent = _fresh_since(now)
    st: Dict[str, List[DsScanState]] = {}
    for s in db.query(DsScanState).filter(DsScanState.vcenter_key.in_([c.key for c in on])).all():
        st.setdefault(s.vcenter_key, []).append(s)
    out = []
    for c in on:
        n: Dict[str, int] = {}
        last, note, why, dirs = None, None, None, 0
        for s in st.get(c.key, []):
            if s.ds_key == WHOLE:
                note = s.note if s.scanned_at > now - dt.timedelta(hours=REST_HOURS) else None
                continue
            n[s.status] = n.get(s.status, 0) + 1
            dirs += (s.skipped_dirs or 0) if s.status == "ok" else 0
            if s.note and s.scanned_at > recent and s.note not in NEVER_SCANNED and (why is None or s.scanned_at > why.scanned_at):
                why = s
            if s.status != "skipped" and (last is None or s.scanned_at > last):
                last = s.scanned_at
        out.append({"key": c.key, "name": c.name, "ok": n.get("ok", 0), "error": n.get("error", 0), "skipped": n.get("skipped", 0),
                    "noPermission": n.get("no_permission", 0), "skippedDirs": dirs, "lastScanAt": to_iso_utc(last),
                    "note": note or (f"{why.ds_name}: {why.note}" if why else None)})
    return out
