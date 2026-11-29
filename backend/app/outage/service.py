"""Mô phỏng sự cố, DB side: read everything once, run outage.calc (simulate + assess), apply the owner filter, and the admin
configuration of sites / storage-unit locations. Reads the database only (rule 1: nothing is called on the infrastructure)."""
import datetime as dt
import json
import statistics
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from . import calc
from .calc import _dt as to_utc
from .models import UNIT_LOCATIONS, OutageSite, OutageSiteMember, OutageStorageUnit

MBPS_MIN, MBPS_MAX, MBPS_DEFAULT = 20.0, 1000.0, 200.0
FULL_MIN_KB = 10 * 1024 * 1024                              # FULL jobs under 10 GB say little about restore speed
MAX_TARGETS = 50
ASSUMPTIONS = ("Máy chủ NetBackup, VCSA và hạ tầng ngoài mục tiêu được coi là không bị tắt.",
               "Không mô phỏng DRS, affinity, restart priority của vSphere; HA khởi động lại theo thứ tự mức quan trọng.",
               "Sức chứa tính theo ngưỡng overcommit đã cấu hình; một vCenter không có site khai báo là một site riêng.",
               "Chi phí là chi phí hạ tầng (showback) của VM ngừng, không phải thiệt hại kinh doanh.")


def restore_mbps(db: Session) -> tuple:
    """(MB/s, source): median of the successful FULL backup jobs of at least 10 GB, clamped to [20, 1000]; none → 200."""
    from ..backup.client import backup_kind
    from ..models import BackupJob
    rows = (db.query(BackupJob.kbytes, BackupJob.elapsed_sec, BackupJob.schedule_type)
            .filter(BackupJob.category == "backup", BackupJob.status.in_((0, 1)), BackupJob.kbytes >= FULL_MIN_KB, BackupJob.elapsed_sec > 0)
            .order_by(BackupJob.start_time.desc()).limit(500).all())
    speeds = [kb / 1024 / sec for kb, sec, st in rows if backup_kind(st) == "FULL"]
    if not speeds:
        return MBPS_DEFAULT, "mặc định"
    return round(min(MBPS_MAX, max(MBPS_MIN, statistics.median(speeds))), 1), "suy từ job FULL"


def _images(db: Session, vms: List[Dict[str, Any]], at: dt.datetime) -> Dict[str, List[Dict[str, Any]]]:
    """Catalog images of the clients of `vms` taken up to `at`, one batched query per 500 keys (never the whole catalog).
    Expiry is not filtered here: calc.simulate judges each copy's own expiry."""
    from ..backup.client import vm_client_keys
    from ..dr.models import BackupImage as B
    keys = sorted({k for v in vms for k in vm_client_keys(v)})
    out: Dict[str, List[Dict[str, Any]]] = {}
    for i in range(0, len(keys), 500):
        for r in (db.query(B.client_key, B.backup_time, B.kind, B.cumulative, B.kbytes, B.expires_at, B.storage_units, B.nbu_key,
                           B.policy, B.schedule).filter(B.client_key.in_(keys[i:i + 500]), B.backup_time <= at)):
            out.setdefault(r.client_key, []).append({
                "backupTime": r.backup_time, "kind": r.kind, "cumulative": r.cumulative, "kbytes": r.kbytes, "expiresAt": r.expires_at,
                "storageUnits": json.loads(r.storage_units) if r.storage_units else None, "nbuKey": r.nbu_key, "policy": r.policy,
                "schedule": r.schedule})
    return out


def _sites(db: Session) -> Dict[str, Dict[str, Any]]:
    out = {s.name: {"vcenters": [], "drSite": s.dr_site} for s in db.query(OutageSite)}
    for m in db.query(OutageSiteMember).order_by(OutageSiteMember.vcenter_key):
        out.setdefault(m.site, {"vcenters": [], "drSite": None})["vcenters"].append(m.vcenter_key)
    return out


def _sla_inputs(db: Session, now: dt.datetime, system_ids) -> Dict[int, Dict[str, float]]:
    """Per affected system: SLA target %, downtime minutes already used this month, minutes of the whole month.
    shortcut: month length from monthly.window, not sla.report's start / end (its end is clamped to now; the budget is the whole month)."""
    from ..events import sla
    from ..monthly import service as monthly
    from ..timeutil import to_vn_date
    if not system_ids:
        return {}
    start, end = monthly.window(f"{to_vn_date(now):%Y-%m}")
    month_min = (end - start).total_seconds() / 60
    return {r["systemId"]: {"target": r["target"], "usedMin": r["downtimeMinutes"], "monthMin": month_min}
            for r in sla.report(db, system_ids=sorted(system_ids))["items"]}


def _units(db: Session, sites: Dict[str, Dict[str, Any]], known_vcs) -> Dict[tuple, Dict[str, Any]]:
    """Storage unit places. A unit on a site that no longer exists follows its vCenter key into that vCenter's site, else it falls
    back to 'unknown place' (an assumption) instead of staying alive in a dead name."""
    vc_site = {vc: n for n, s in sites.items() for vc in s["vcenters"]}
    live = set(sites) | {vc for vc in known_vcs if vc not in vc_site}
    out = {}
    for u in db.query(OutageStorageUnit):
        loc, site = u.location, u.site
        if loc == "site" and site not in live:
            site = vc_site.get(site)
            loc = "site" if site else None
        out[(u.nbu_key, u.name)] = {"location": loc, "site": site, "array": u.array_source_key}
    return out


def _parse_targets(targets: List[str]) -> List[Dict[str, Any]]:
    if not targets or len(targets) > MAX_TARGETS:
        raise HTTPException(422, f"Chọn từ 1 đến {MAX_TARGETS} mục tiêu.")
    out = []
    for t in targets:
        try:
            if len(t) > 300:
                raise ValueError
            out.append(calc.parse_target(t))
        except ValueError:
            raise HTTPException(422, f"Mục tiêu không hợp lệ ({t[:80]}): dùng host / cluster / datastore:vCenter:tên, array:khoá, "
                                     "vcenter:khoá hoặc site:tên.")
    return out


def run(db: Session, targets: List[str], at: Optional[Any], params: Dict[str, Any], osc=None) -> Dict[str, Any]:
    """Simulate the outage of `targets` (calc.parse_target strings) at `at` (clamped to [latest sync, now])."""
    from .. import data_access, infra
    from ..backup import service as backup_service
    from ..backup.client import vm_client_keys
    from ..config import get_settings
    from ..dr.models import BackupImageState, RestoreDrill
    from ..models import DatastoreState
    from ..owners.models import System
    from ..showback import service as showback
    parsed = _parse_targets(targets)
    now = dt.datetime.utcnow()
    hosts, vms, meta = data_access.get_latest_combined(db, include_import=True)
    synced = {m.get("vcenterKey"): to_utc(m["finishedAt"]) for m in meta if m.get("finishedAt")}
    latest = max(synced.values(), default=now)
    oldest = min(synced.values(), default=latest)
    try:
        at = min(max(to_utc(at) if at else latest, latest), now)
    except (ValueError, OverflowError):
        raise HTTPException(422, "Thời điểm sự cố (at) không hợp lệ.")

    backing_full = infra.datastore_backing(db)                  # read once; showback.report reads its own (accepted)
    backing = {k: b["sourceKey"] for k, b in backing_full.items()}
    sites = _sites(db)
    vcs = {h["vcenterKey"] for h in hosts} | {v["vcenterKey"] for v in vms}
    ok = {"site": set(sites) | vcs, "vcenter": {h["vcenterKey"] for h in hosts}, "array": set(backing.values())}
    missing = [t for t in parsed if t["type"] in ok and (t.get("name") or t.get("key") or t.get("vcenterKey")) not in ok[t["type"]]]
    if missing:
        raise HTTPException(422, "Không có trong dữ liệu: " + ", ".join((t.get("name") or t.get("key") or t.get("vcenterKey"))[:80]
                                                                       for t in missing))

    # one read of the systems + monthly cost of every VM (showback), the datastores, backing, sites and storage units
    sb = showback.report(db, with_basis=False)
    by_vm = {(r["vcenterKey"], r["vm"]): r for r in sb["vms"]}
    crit = dict(db.query(System.id, System.criticality))
    ds_keys = infra.datastore_keys(db)
    rows = []
    for v in vms:
        s = (by_vm.get((v.get("vcenterKey") or "", v.get("vm"))) or {}).get("system")
        rows.append({**v, "dsKey": ds_keys.get((v.get("vcenterKey"), v.get("datastore"))),
                     "system": {"id": s["id"], "name": s["name"], "criticality": crit.get(s["id"])} if s else None})
    datastores = [{"vcenterKey": d.vcenter_key, "dsKey": d.ds_key, "name": d.name, "freeGB": d.free_gb, "hostCount": d.host_count,
                   "clusters": json.loads(d.clusters or "[]") or None} for d in db.query(DatastoreState)]
    units = _units(db, sites, vcs | set(_vcenter_cfg()))
    mbps, mbps_src = (float(params["restoreMBps"]), "nhập tay") if params.get("restoreMBps") else restore_mbps(db)
    p = {**{k: v for k, v in params.items() if v is not None and k != "restoreMBps"}, "restoreMBps": mbps,
         "rpo": backup_service.thresholds(db).rpo_by_criticality}
    pol = data_access.get_effective_policy(db, get_settings())

    def sim_with(images):
        return calc.simulate(hosts, rows, datastores, backing, sites, units, images, parsed, pol, at, p)

    sim = sim_with({})                                       # pass 1 tells which VMs need a restore; only their images are read
    if sim["unknownTargets"]:
        raise HTTPException(422, "Không tìm thấy mục tiêu: " + ", ".join(
            (t.get("name") or t.get("key") or "?")[:80] for t in sim["unknownTargets"]))
    restore = {(r["vcenterKey"], r["vm"]) for r in sim["vms"] if r["cause"] == "datastore"}
    images = _images(db, [v for v in rows if (v["vcenterKey"], v["vm"]) in restore], at)
    if images:
        sim = sim_with(images)

    costs = {k: r["cost"]["total"] for k, r in by_vm.items()}
    vm_rows = calc.assess_vms(sim, at, p, costs)             # on the whole simulation: the restore queue is shared by every VM
    scoped = osc is not None and osc.active
    data_only, unknown_ds = sim["dataOnly"], sim["unknownDatastore"]
    if scoped:                                               # everything below is recomputed on the VMs in scope
        vm_rows, data_only, unknown_ds = (osc.filter_vms(db, x) for x in (vm_rows, data_only, unknown_ds))
        rows = osc.filter_vms(db, rows)
    drills = {}
    for sid, rto in (db.query(RestoreDrill.system_id, RestoreDrill.rto_minutes).filter(RestoreDrill.rto_minutes.isnot(None))
                     .order_by(RestoreDrill.drilled_on, RestoreDrill.id)):
        drills[sid] = rto
    res = calc.summarize(vm_rows, at, p, _sla_inputs(db, now, {r["systemId"] for r in vm_rows} - {None}), drills)
    on = [v for v in rows if v.get("isPoweredOn")]
    protected = {k for (k,) in db.query(BackupImageState.client_key)}
    stale = [f"Dữ liệu vCenter {vc} cũ hơn 24 giờ." for vc, t in sorted(synced.items(), key=str) if latest - t > dt.timedelta(hours=24)]
    return {
        "at": at, "dataAt": latest, "dataOldestAt": oldest, "warnings": stale, "scope": "incident", "targets": list(targets),
        "ownerScope": osc.describe(db) if scoped else "",
        "params": {"haRestartMin": p.get("haRestartMin", 5), "streams": p.get("streams", 4), "repairHours": p.get("repairHours", 72),
                   "rto": p.get("rto") or "4,8,24,72", "rpo": p["rpo"], "haUnknown": p.get("haUnknown"),
                   "restoreMBps": mbps, "restoreMBpsSource": mbps_src},
        "coverage": {"poweredOnVms": len(on), "withSystem": sum(bool(v["system"]) for v in on),
                     "withBackup": sum(bool(set(vm_client_keys(v)) & protected) for v in on)},
        **res, "dataOnly": data_only, "unknownDatastore": unknown_ds, "deadHosts": sim["deadHosts"],
        "deadDatastores": sim["deadDatastores"], "deadArrays": sim["deadArrays"], "deadUnits": sim["deadUnits"],
        "assumptions": list(ASSUMPTIONS)}


# ---------------------------------------------------------------- selectable targets
def targets(db: Session, osc=None) -> List[Dict[str, Any]]:
    """Targets the page can offer: {id (calc.parse_target format), type, label, group}; inside the owner filter only what the
    selected systems touch (their vCenters / clusters / hosts / datastores / arrays and the sites of those vCenters)."""
    from .. import data_access, infra
    from ..models import DatastoreState
    hosts, _vms, _m = data_access.get_latest_combined(db, include_import=False)
    fp = osc.footprint(db) if osc is not None and osc.active else None
    vcs = list(_vcenter_cfg())
    sites = _sites(db)
    in_site = {vc for s in sites.values() for vc in s["vcenters"]}
    named = [(n, s["vcenters"]) for n, s in sorted(sites.items())] + [(vc, [vc]) for vc in vcs if vc not in in_site]
    ds_used = {(v.get("vcenterKey") or "", v.get("datastore")) for v in fp["vms"]} if fp else None
    backing = infra.datastore_backing(db)
    out: List[Dict[str, Any]] = []
    add = lambda typ, ident, label, group: out.append({"id": f"{typ}:{ident}", "type": typ, "label": label, "group": group})  # noqa: E731
    for name, members in named:
        if fp is None or fp["vcenters"] & set(members):
            add("site", name, name, "Site")
    for vc in vcs:
        if fp is None or vc in fp["vcenters"]:
            add("vcenter", vc, vc, "vCenter")
    seen = set()
    for h in hosts:
        vc, cl, name = h["vcenterKey"], h.get("cluster"), h["host"]
        if cl and (vc, cl) not in seen and (fp is None or (vc, cl) in fp["clusters"]):
            seen.add((vc, cl))
            add("cluster", f"{vc}:{cl}", cl, f"Cluster · {vc}")
        if fp is None or (vc, str(name).lower()) in fp["hosts"]:
            add("host", f"{vc}:{name}", name, f"Host · {vc}")
    arrays = {}
    for d in db.query(DatastoreState.vcenter_key, DatastoreState.ds_key, DatastoreState.name):
        if ds_used is not None and (d.vcenter_key, d.name) not in ds_used:
            continue
        add("datastore", f"{d.vcenter_key}:{d.name}", d.name, f"Datastore · {d.vcenter_key}")
        b = backing.get((d.vcenter_key, d.ds_key))
        if b:
            arrays[b["sourceKey"]] = b["array"]
    for key, name in sorted(arrays.items()):
        add("array", key, name, "Mảng storage")
    return out


# ---------------------------------------------------------------- admin configuration
def _vcenter_cfg() -> Dict[str, Any]:
    from ..config import get_settings
    return {c.key: c for c in get_settings().vcenters()}


def config(db: Session) -> Dict[str, Any]:
    from .. import infra
    from ..config import get_settings
    cfg = _vcenter_cfg()
    sites = _sites(db)
    where = {vc: n for n, s in sites.items() for vc in s["vcenters"]}
    return {"sites": [{"name": n, **s} for n, s in sorted(sites.items())],
            "vcenters": [{"key": k, "name": c.name, "platform": getattr(c, "platform", "vmware"), "site": where.get(k, k)} for k, c in cfg.items()],
            "units": [{"id": u.id, "nbuKey": u.nbu_key, "name": u.name, "location": u.location, "site": u.site,
                       "arraySourceKey": u.array_source_key, "updatedBy": u.updated_by}
                      for u in db.query(OutageStorageUnit).order_by(OutageStorageUnit.nbu_key, OutageStorageUnit.name)],
            "netbackups": [{"key": n.key, "name": n.name} for n in get_settings().netbackups()],
            "arrays": [{"sourceKey": k, "name": n} for k, n in sorted({(b["sourceKey"], b["array"]) for b in infra.datastore_backing(db).values()})]}


def save_sites(db: Session, user, data: Dict[str, Any]) -> List[str]:
    """Replace all sites + members + DR links. Returns warnings (DR site on another platform, storage units left on a site that is gone)."""
    from ..owners.service import audit
    items = data.get("sites")
    if not isinstance(items, list) or len(items) > 50:
        raise HTTPException(422, "Danh sách site không hợp lệ (tối đa 50).")
    cfg = _vcenter_cfg()
    clean, owner = {}, {}
    for it in items:
        vcs = it.get("vcenters") if isinstance(it, dict) else None
        if not isinstance(it, dict) or not (vcs is None or isinstance(vcs, list) and all(isinstance(x, str) for x in vcs)):
            raise HTTPException(422, "Mỗi site là một đối tượng có danh sách vCenter (chuỗi).")
        name = str(it.get("name") or "").strip()
        if not 1 <= len(name) <= 64:
            raise HTTPException(422, "Tên site dài 1–64 ký tự.")
        if name in clean:
            raise HTTPException(422, f"Trùng tên site: {name}.")
        members = list(dict.fromkeys(vcs or []))
        for vc in members:
            if vc not in cfg:
                raise HTTPException(422, f"vCenter không có trong danh sách nguồn: {vc}.")
            if vc in owner:
                raise HTTPException(422, f"vCenter {vc} chỉ thuộc một site ({owner[vc]} và {name}).")
            owner[vc] = name
        if name in cfg and name not in members:
            raise HTTPException(422, f"Tên site {name} trùng khoá một vCenter khác.")
        clean[name] = {"vcenters": members, "drSite": str(it.get("drSite") or "").strip() or None}
    warnings = []
    for name, s in clean.items():
        dr = s["drSite"]
        if dr == name:
            raise HTTPException(422, f"Site {name} không thể là site dự phòng của chính nó.")
        if dr and dr not in clean:
            raise HTTPException(422, f"Site dự phòng của {name} ({dr}) không có trong danh sách.")
        if dr:
            plat = lambda site: {getattr(cfg[vc], "platform", "vmware") for vc in clean[site]["vcenters"]}  # noqa: E731
            if plat(dr) - plat(name):
                warnings.append(f"Site dự phòng {dr} có vCenter khác nền tảng với {name}: VM không khôi phục sang được.")
    live = set(clean) | {vc for vc in cfg if vc not in owner}                     # a vCenter in no site is a site named after itself
    for u in db.query(OutageStorageUnit).filter(OutageStorageUnit.location == "site"):
        if u.site not in live and u.site not in owner:
            warnings.append(f"Storage unit {u.name} ({u.nbu_key}) đặt tại site {u.site} không còn tồn tại: vị trí chỉ là giả định.")
    db.query(OutageSite).update({OutageSite.dr_site: None})
    db.query(OutageSiteMember).delete()
    db.query(OutageSite).delete()
    db.flush()
    db.add_all([OutageSite(name=n, updated_by=user.username) for n in clean])
    db.flush()
    for n, s in clean.items():
        db.get(OutageSite, n).dr_site = s["drSite"]
    db.add_all([OutageSiteMember(vcenter_key=vc, site=n, updated_by=user.username) for n, s in clean.items() for vc in s["vcenters"]])
    audit(db, user, "outage.sites", sites=clean)
    db.commit()
    return warnings


def save_unit(db: Session, user, unit_id: int, data: Dict[str, Any]) -> None:
    from ..owners.service import audit
    u = db.get(OutageStorageUnit, unit_id)
    if u is None:
        raise HTTPException(404, "Không có storage unit này.")
    loc = data.get("location") or None
    if loc is not None and loc not in UNIT_LOCATIONS:
        raise HTTPException(422, "Vị trí: site, mảng storage, offsite hoặc để trống.")
    site = str(data.get("site") or "").strip()[:64] or None
    arr = str(data.get("arraySourceKey") or "").strip()[:255] or None
    if loc == "site":
        known = set(_sites(db)) | set(_vcenter_cfg())
        if site not in known:
            raise HTTPException(422, "Chọn site đã khai báo (hoặc một vCenter) cho storage unit đặt tại site.")
    elif loc == "array" and arr is None:
        raise HTTPException(422, "Chọn mảng storage cho storage unit đặt trên mảng.")
    u.location, u.site, u.array_source_key = loc, site if loc == "site" else None, arr if loc == "array" else None
    u.updated_by, u.updated_at = user.username, dt.datetime.utcnow()
    audit(db, user, "outage.storage_unit", id=unit_id, name=u.name, location=loc, site=u.site, array=u.array_source_key)
    db.commit()
