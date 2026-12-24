"""Dọn rác khép vòng: which reclaim proposals were really carried out, and what that saves per month.

ICO never cleans anything: once a Vietnam day the leader compares the open proposals (`reclaim_item`) with the current
inventory, and a datastore scan does the same for its files (`on_scan`, in the transaction of dsfiles.service.store).

  VM removed            gone from every vCenter by instanceUuid and by name. vCenter logs the same VmRemovedEvent for "delete" and
                        for "remove from inventory", so CPU / RAM / licence are confirmed by the event and the disk only by a later
                        scan of its datastore that finds no file of that VM. No event (Proxmox, Nutanix) → nothing is confirmed.
  idle VM powered off   CPU / RAM / licence confirmed; its disk comes back later as "VM tắt lâu"
  vCPU / RAM            what was really cut × the unit price (only while the VM runs)
  snapshot              GB really freed × the disk price
  files, datastore      no money (GB only)

A change is believed only when it still holds WAIT_DAYS after it was first seen (longer while some source cannot be read), and it
is taken back when the VM returns or grows again. Backup images live on until their retention, so backup money is never counted."""
import datetime as dt
import hashlib
import re
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from .. import data_access, infra
from ..capacity import cpu_collecting
from ..dsfiles import rules as dsrules
from ..dsfiles.models import KINDS as FILE_KINDS, DsFileFinding
from ..events.models import ChangeLog
from ..models import CacheEntry, DatastoreState, VmSnapshotState
from ..shared.identity import datastore_backing_key
from ..shared.text import vn_num
from ..timeutil import to_iso_utc, to_vn_date, to_vn_str, vn_to_utc
from . import cut_effect, service as showback
from .models import ReclaimItem as Item
from .reclaim import KIND_LABELS, OBJECTS, report

WAIT_DAYS, WAIT_PARTIAL_DAYS = 3, 7          # Vietnam days a change must hold; the longer one while a source is not readable
EXIT_DAYS, EXIT_SLOW_DAYS = 7, 45            # no longer proposed for this long = dropped (files: a few scan cycles; vCPU: while measuring)
FRESH = dt.timedelta(hours=24)
YEAR = dt.timedelta(days=365)
MARK_KEY = "reclaim_track"
WHOLE = ("decommission", "idle")
CUT = {"rightsize": ("vcpu", "vcpu", "vCPU"), "rightsize_ram": ("ramGB", "ram_gb", "GB RAM")}      # kind → (VM field, price, unit)
MIN_CUT = 1                                  # vCPU / GB
TRACKED = (*WHOLE, *CUT, "snapshot", "empty_datastore", *FILE_KINDS)
EVENT = {"deleted": "vm_removed", "off": "vm_powered_off", "cut": "vm_reconfigured"}
DROP = "drop"


def _sha(s: str) -> str:
    return hashlib.sha1(s.encode("utf-8")).hexdigest()


def _rel(path: str) -> str:
    """'[ds] a/B.vmdk' → 'a/b.vmdk': a renamed datastore keeps its files."""
    return (dsrules.split_path(path) or ("", path))[1].strip("/").lower()


def _status(r: Item) -> str:
    return ("Đã quay lại" if r.state == "reverted" else "Đã xác nhận" if not r.saving_unsure else "Xác nhận một phần" if r.saving else "Chưa kiểm được")


def _file_key(ds_key: str, path: str) -> str:
    return f"{ds_key}/{_sha(_rel(path))}"


class Now:
    """Current inventory of the configured virtualization sources."""

    def __init__(self, db: Session, now: dt.datetime, keys: List[str]):
        self.db, self.at = db, now
        runs = data_access.latest_runs(db, keys, include_import=False)
        self.read_at = {k: r.finished_at for k, _s, r in runs if r.finished_at and r.finished_at >= now - FRESH}
        self.all_read = len(self.read_at) == len(keys)
        self.wait = WAIT_DAYS if self.all_read else WAIT_PARTIAL_DAYS
        self.by_uuid: Dict[str, List[Dict[str, Any]]] = {}
        self.by_name: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
        self.names: Set[str] = set()
        for v in data_access.get_latest_combined(db, keys, include_import=False, runs=runs)[1]:
            if v.get("vm"):
                self.by_name.setdefault((v.get("vcenterKey") or "", v["vm"]), []).append(v)
                self.names.add(v["vm"].lower())
                if len(v.get("instanceUuid") or "") >= 32:
                    self.by_uuid.setdefault(v["instanceUuid"], []).append(v)
        self.snaps = {(s.vcenter_key, s.vm): s for s in db.query(VmSnapshotState).filter(VmSnapshotState.vcenter_key.in_(keys))}
        self.stores = db.query(DatastoreState).filter(DatastoreState.vcenter_key.in_(keys)).all()
        self.backings = {_sha(repr(k)) for k in map(datastore_backing_key, self.stores) if k}
        self.ds_keys = infra.datastore_keys(db)

    def one(self, vc: str, name: str) -> Optional[Dict[str, Any]]:
        """The VM of that name; None when unknown or not unique in the vCenter."""
        got = self.by_name.get((vc, name)) or []
        return got[0] if len(got) == 1 else None

    def vm(self, it: Item) -> Optional[Dict[str, Any]]:
        same = self.by_uuid.get(it.object_key) or []       # the same VM, first of all in its own vCenter
        got = [v for v in same if v.get("vcenterKey") == it.vcenter_key] or self.by_name.get((it.vcenter_key, it.name)) or same
        return got[0] if got else None


def judge(it: Item, cur: Now) -> Any:
    """What the inventory says about an open item: None = not cleaned, DROP = nothing left to follow, else (outcome, quantity now)."""
    if it.kind == "empty_datastore":
        others = [d for d in cur.stores if d.vcenter_key == it.vcenter_key and d.captured_at >= cur.at - FRESH]
        here = it.object_key in cur.backings or any(d.ds_key == it.place for d in others)
        return ("returned", None) if others and not here else None
    v = cur.vm(it)
    if v is not None and v.get("vcenterKey") != it.vcenter_key:      # moved: proposed again under its new vCenter, never counted twice
        return DROP
    if it.kind in WHOLE:
        if v is None:
            return None if it.name.lower() in cur.names else ("deleted", None)
        return ("off", None) if it.kind == "idle" and v.get("vcpu") and not v.get("isPoweredOn") else None      # 0 vCPU = config not readable
    if v is None:
        return DROP
    if it.kind in CUT:
        have = float(v.get(CUT[it.kind][0]) or 0)
        return ("cut", have) if v.get("isPoweredOn") and 0 < have <= (it.qty_before or 0) - MIN_CUT else None
    s = cur.snaps.get((v.get("vcenterKey") or "", v["vm"]))
    if not v.get("vcpu") or cur.one(it.vcenter_key, v["vm"]) is None or s is not None and (s.size_gb is None or s.oldest_at is None):      # not readable now
        return None
    if s is not None and not (it.mark and s.oldest_at > it.mark + dt.timedelta(days=1)):
        return None
    left = float(s.size_gb) if s is not None else 0.0
    return ("freed", left) if left < (it.qty_before or 0) else None


def _collecting(it: Item, cur: Now) -> bool:
    """A vCPU proposal whose VM has no 14 days of CPU history yet, or is held back (contention/hold.py): not proposed again, but nothing
    says it is no longer true."""
    v = cur.vm(it) or {}
    return it.kind == "rightsize" and (cpu_collecting(v) or bool(v.get("cpuHold")))


def _object(r: Dict[str, Any], cur: Now) -> Optional[Dict[str, Any]]:
    """Baseline of a proposal: identity + what a clean-up would give. None = cannot be followed (duplicate name, no backing)."""
    if r["kind"] in FILE_KINDS:
        return {"object_key": _file_key(r["dsKey"], r["vm"]), "place": r["dsKey"], "size_gb": r["sizeGb"]}
    if r["kind"] == "empty_datastore":
        d = next((x for x in cur.stores if (x.vcenter_key, x.ds_key) == (r["vcenterKey"], r["dsKey"])), None)
        k = datastore_backing_key(d) if d is not None else None
        return {"object_key": _sha(repr(k)), "place": d.ds_key, "size_gb": d.capacity_gb} if k else None
    vc = r["vcenterKey"] or ""
    v = cur.one(vc, r["vm"])
    if v is None:
        return None
    uuid = v.get("instanceUuid") or ""
    out = {"object_key": uuid if len(uuid) >= 32 else f"name:{r['vm']}", "saving": r["saving"]}
    if r["kind"] in WHOLE:
        return {**out, "saving": r["saving"] - r["savingDisk"] - r["savingBackup"], "saving_unsure": r["savingDisk"],
                "place": cur.ds_keys.get((vc, v.get("datastore"))) if v.get("datastoreCount") == 1 else None}      # several: one scan proves nothing
    if r["kind"] in CUT:
        return {**out, "qty_before": float(v.get(CUT[r["kind"]][0]) or 0)}
    s = cur.snaps.get((vc, r["vm"]))
    return {**out, "qty_before": s.size_gb, "size_gb": s.size_gb, "mark": s.oldest_at} if s is not None else None


def _decide(it: Item, outcome: str, left: Optional[float], cur: Now) -> None:
    ev = None
    if outcome in EVENT:
        ev = (cur.db.query(ChangeLog).filter(ChangeLog.vcenter_key == it.vcenter_key, ChangeLog.kind == EVENT[outcome], ChangeLog.object_name == it.name,
                                             ChangeLog.at >= it.last_seen - dt.timedelta(days=1), ChangeLog.at <= cur.at)
              .order_by(ChangeLog.at.desc()).first())
    it.state, it.outcome, it.decided_at = "done", outcome, cur.at
    it.done_at, it.done_by = (ev.at, ev.user_name) if ev else (it.noticed_at, None)
    cut_effect.resized(it, it.done_at)
    when = to_vn_str(it.done_at, "%d/%m/%Y")
    if outcome == "deleted":
        if ev is None or not cur.all_read:         # the same event is written when a VM moves to a vCenter ICO cannot read
            it.saving, it.saving_unsure, it.place = 0, it.saving + it.saving_unsure, None      # no place: a scan must not confirm it either
            it.evidence = "VM không còn trong nguồn, " + ("không có nhật ký xoá" if ev is None else "nhưng có nguồn khác không đọc được")
        else:
            it.evidence = f"vCenter ghi gỡ VM ngày {when}; chưa kiểm được đĩa đã xoá"
    elif outcome == "off":
        it.saving_unsure = 0
        it.evidence = f"VM đã tắt từ {when}; đĩa vẫn còn"
    elif outcome == "returned":
        it.evidence = "Datastore không còn ở vCenter nào"
    else:
        it.qty_after = left
        freed = it.qty_before - left
        it.saving = int(round(freed * (it.unit_price or 0)))
        unit = CUT[it.kind][2] if outcome == "cut" else "GB snapshot"
        d = 0 if it.kind == "rightsize" else 1
        it.evidence = f"{vn_num(it.qty_before, d)} → {vn_num(left, d)} {unit}"
        if outcome == "freed":
            it.size_gb = freed


def _take_back(it: Item, cur: Now) -> bool:
    """A finished item whose VM is back (or grew again). True = something changed."""
    v = cur.vm(it)
    if it.outcome == "deleted":
        back = v is not None or it.name.lower() in cur.names
        why = "VM xuất hiện lại"
    elif it.outcome == "off":
        back, why = v is not None and bool(v.get("isPoweredOn")), "VM được bật lại"
    else:
        have = float((v or {}).get(CUT[it.kind][0]) or 0)
        if have <= (it.qty_after or 0):
            return False
        back, why = have >= it.qty_before, f"tăng lại {vn_num(have, 0)} {CUT[it.kind][2]}"
        if not back:
            it.qty_after, it.saving = have, int(round((it.qty_before - have) * (it.unit_price or 0)))
            it.evidence = f"{it.evidence}; {why}"[:300]
            cut_effect.resized(it, cur.at if it.kind == "rightsize" else None)      # Zabbix's 30-day peak still holds the days at the smaller size
            return True
    if not back:
        return False
    if not it.saving:                      # never confirmed: nothing to take back
        cur.db.delete(it)
        return True
    it.state, it.reverted_at, it.evidence = "reverted", cur.at, f"{it.evidence}; {why}"[:300]
    return True


def track(db: Session, now: dt.datetime) -> Optional[Dict[str, int]]:
    """One look: judge the open items, take back what returned, then open / refresh the current proposals. Caller commits."""
    from ..config import get_settings
    from ..monitoring.service import vm_metrics
    keys = sorted({c.key for c in get_settings().vcenters()})
    if not keys:
        return None
    cur = Now(db, now, keys)
    out = {"open": 0, "done": 0, "reverted": 0, "dropped": 0}
    today = to_vn_date(now)
    rep = report(db, now=now)              # the slow reads come before any write: no row lock is held meanwhile
    mem = {k: m["memory"] for k, m in vm_metrics(db, now).items()}
    noticed: List[Item] = []
    held: Dict[tuple, Item] = {}           # open items kept, for the refresh below
    for it in db.query(Item).filter(Item.state == "open"):
        if it.vcenter_key not in keys:
            db.delete(it)
            out["dropped"] += 1
            continue
        got = None
        if it.kind not in FILE_KINDS and it.vcenter_key in cur.read_at:
            seen = cur.read_at[it.vcenter_key]
            got = judge(it, cur) if seen > it.last_seen else None
            if got is None:
                it.last_seen, it.noticed_at = max(seen, it.last_seen), None
            elif got != DROP:
                if it.noticed_at is None:
                    it.noticed_at = now
                    noticed.append(it)
                if (today - to_vn_date(it.noticed_at)).days >= cur.wait:
                    _decide(it, got[0], got[1], cur)
                    out["done"] += 1
                    continue
        exit_days = EXIT_SLOW_DAYS if it.kind in FILE_KINDS or _collecting(it, cur) else EXIT_DAYS
        if got == DROP or not it.noticed_at and it.proposed_at < now - dt.timedelta(days=exit_days):
            db.delete(it)
            out["dropped"] += 1
            continue
        held[it.kind, it.vcenter_key, it.object_key] = it
    for it in db.query(Item).filter(Item.state == "done", Item.kind.in_((*WHOLE, *CUT)), Item.decided_at >= now - YEAR,
                                    Item.vcenter_key.in_(list(cur.read_at))):
        out["reverted"] += _take_back(it, cur)
    cut_effect.noticed(db, noticed)
    cut_effect.measure(db, db.query(Item).filter(Item.state == "done", Item.kind.in_(tuple(CUT)), Item.perf.isnot(None), Item.decided_at >= now - YEAR,
                                                 Item.vcenter_key.in_(list(cur.read_at))).all(),
                       cur.vm, lambda it, v: float(v.get(CUT[it.kind][0]) or 0), mem, now)
    db.flush()                             # closed / deleted rows leave the partial unique index before new ones enter
    prices = showback.prices(db, rep["year"])
    unit = {k: float(prices.get(p) or 0) for k, (_f, p, _u) in CUT.items()} | {"snapshot": float(prices["disk_gb"].get("") or 0)}
    for r in rep["items"]:
        vc = r["vcenterKey"] or ""
        base = _object(r, cur) if r["kind"] in TRACKED and vc in cur.read_at else None
        if base is None:
            continue
        key = (r["kind"], vc, base["object_key"])
        it = held.get(key)
        if it is None:
            it = held[key] = Item(kind=r["kind"], vcenter_key=vc, object_key=base["object_key"], last_seen=cur.read_at[vc])
            db.add(it)
        it.proposed_at = now
        if it.noticed_at:                  # already partly cleaned: keep the level it is compared with
            continue
        s = r["system"] or {}
        it.name, it.ip, it.system_id = r["vm"], r["ip"], s.get("id")
        it.system_label = f"{s['code']} — {s['name']}"[:300] if s else None
        it.unit_price = unit.get(r["kind"])
        for k, v in base.items():
            setattr(it, k, v)
        cut_effect.proposed(it, cur.vm(it) or {}, mem.get((vc, r["vm"])))
    out["open"] = len(held)
    return out


def maybe_track(now: Optional[dt.datetime] = None) -> Optional[Dict[str, int]]:
    """Leader job: once per Vietnam day; None = done today or no virtualization source."""
    from ..database import SessionLocal
    now = now or dt.datetime.utcnow()
    with SessionLocal() as db:
        row = db.get(CacheEntry, MARK_KEY)
        if row is not None and to_vn_date(row.computed_at) == to_vn_date(now):
            return None
        out = track(db, now)
        if out is not None:
            db.merge(CacheEntry(key=MARK_KEY, value="{}", computed_at=now))
            db.commit()
        return out


# ---------------------------------------------------------------- datastore scan
def _stem(rel: str) -> str:
    """One key for a disk's descriptor and extents: removing only x.vmdk while x-flat.vmdk stays frees nothing."""
    folder, _, name = rel.rpartition("/")
    m = dsrules._GROUP.match(name)
    return f"{folder}/{m['base']}" if m else rel


def on_scan(db: Session, vc: str, ds_key: str, files: List[Dict[str, Any]], still: Set[str], now: dt.datetime) -> None:
    """A finished, trusted scan of one datastore. files: every file seen; still: paths that remain candidates. The caller commits
    together with the findings it is replacing."""
    items = db.query(Item).filter(Item.vcenter_key == vc, Item.place == ds_key,
                                  or_((Item.state == "open") & Item.kind.in_(FILE_KINDS),
                                      (Item.state == "done") & (Item.outcome == "deleted") & (Item.saving_unsure > 0) & (Item.decided_at >= now - YEAR))).all()
    if not items:
        return
    rels = {_rel(dsrules._prefix(f["folder"]) + f["name"]) for f in files if dsrules.split_path(f["folder"])}
    folders = {r.rpartition("/")[0] for r in rels}
    stems = {_stem(r) for r in rels}
    left = {_rel(p) for p in still}
    newest = db.query(func.max(DsFileFinding.first_seen)).filter(DsFileFinding.vcenter_key == vc, DsFileFinding.ds_key == ds_key).scalar()
    for it in items:
        if it.state == "open":
            rel = _rel(it.name)
            if rel in left:
                it.last_seen = now
            elif rel in folders if it.kind == "unregistered_vm" else _stem(rel) in stems:
                db.delete(it)                    # there, but no longer an orphan
            else:
                it.state, it.outcome, it.noticed_at, it.done_at, it.decided_at = "done", "deleted", now, now, now
                it.evidence = "Lượt quét datastore không còn thấy file"
            continue
        # files younger than RECENT_DAYS are no findings yet, so an unregistered VM could not show up earlier
        if now < it.done_at + dt.timedelta(days=dsrules.RECENT_DAYS + 1):
            continue
        day = to_vn_str(now, "%d/%m/%Y")
        named = re.compile(rf"(^|/){re.escape(it.name.lower())}(?![a-z0-9])")
        # a renamed VM keeps its old folder name: any orphan that appeared since then is reason enough not to confirm
        if newest and newest > it.last_seen or any(named.search(r) for r in rels):
            it.evidence = f"VM đã gỡ khỏi vCenter, datastore vẫn còn file (quét {day})"
        else:
            it.late_saving, it.late_at = it.saving_unsure, now
            it.saving, it.saving_unsure = it.saving + it.saving_unsure, 0
            it.evidence = f"VM đã gỡ, datastore không còn file (quét {day})"


def drop_files(db: Session, vc: str, paths: Iterable[Tuple[str, str]]) -> None:
    keys = [_file_key(ds, p) for ds, p in paths]
    db.query(Item).filter(Item.vcenter_key == vc, Item.state == "open", Item.kind.in_(FILE_KINDS), Item.object_key.in_(keys)).delete(synchronize_session=False)


# ---------------------------------------------------------------- results
def totals(rows: List[Item], start: Optional[dt.datetime] = None, end: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """Sums over finished items. With a window, each amount counts in the month it was confirmed: disks confirmed by a scan in a later
    month (`late_saving`) are that month's `lateSaving`, still unsure in the month of the removal, so the months add up to the year.
    `count` leaves out VMs that only left the inventory with nothing confirmed (`unsureCount`)."""
    out = {"count": 0, "unsureCount": 0, "saving": 0, "savingUnsure": 0, "lateSaving": 0, "fileGb": 0.0, "reverted": 0, "revertedSaving": 0}
    for r in rows:
        if r.state == "reverted":
            out["reverted"] += 1
            out["revertedSaving"] += r.saving
            continue
        if start and r.decided_at < start:
            out["saving"] += r.late_saving
            out["lateSaving"] += r.late_saving
            continue
        later = r.late_saving if end and r.late_at and r.late_at >= end else 0
        out["saving"] += r.saving - later
        out["savingUnsure"] += r.saving_unsure + later
        out["count" if r.kind not in WHOLE or r.saving > later else "unsureCount"] += 1
        out["fileGb"] += r.size_gb or 0 if r.kind in FILE_KINDS else 0
    return {**out, "fileGb": round(out["fileGb"], 1)}


def month(db: Session, start: dt.datetime, end: dt.datetime, only=()) -> Dict[str, Any]:
    """What was concluded, confirmed late or taken back in [start, end). only: extra filters (owner scope)."""
    within = lambda col: (col >= start) & (col < end)  # noqa: E731
    rows = (db.query(Item).filter(or_((Item.state == "done") & or_(within(Item.decided_at), within(Item.late_at)),
                                      (Item.state == "reverted") & within(Item.reverted_at)), *only).all())
    kinds = [(lbl, [r for r in rows if r.kind == k and r.state == "done"]) for k, lbl in KIND_LABELS.items()]
    return {**totals(rows, start, end), "byKind": [{"label": lbl, **totals(g, start, end)} for lbl, g in kinds if g]}


def cleaned(db: Session, osc=None, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """Page / Excel: everything concluded in the last 365 days, newest first, plus the totals of this Vietnam month."""
    now = now or dt.datetime.utcnow()
    only = [Item.system_id.in_(osc.resolve(db)["systemIds"])] if osc is not None and osc.active else []
    rows = db.query(Item).filter(Item.state != "open", Item.decided_at >= now - YEAR, *only).order_by(Item.decided_at.desc(), Item.saving.desc(), Item.id).all()
    first = vn_to_utc(to_vn_date(now).replace(day=1))
    return {"month": month(db, first, now + dt.timedelta(seconds=1), only), "year": totals(rows),
            "items": [{"kind": r.kind, "kindLabel": KIND_LABELS.get(r.kind, r.kind), "object": OBJECTS.get(r.kind), "name": r.name, "ip": r.ip,
                       "vcenterKey": r.vcenter_key, "system": r.system_label, "systemId": r.system_id, "state": r.state, "status": _status(r), "saving": r.saving,
                       "savingUnsure": r.saving_unsure, "sizeGb": r.size_gb, "doneAt": to_iso_utc(r.done_at), "decidedAt": to_iso_utc(r.decided_at),
                       "doneBy": r.done_by, "evidence": r.evidence, "effect": cut_effect.view(r, now)} for r in rows]}
