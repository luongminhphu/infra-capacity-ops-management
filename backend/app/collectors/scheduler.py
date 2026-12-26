"""Polling: vCenter inventory snapshots and backup-server syncs.

Performance notes
* vCenter properties are fetched in bulk by vcenter/client.py (PropertyCollector).
* Idle / powered-off durations come from each VM's previous snapshot in ONE query
  (not one history query per VM).
* Snapshot rows are written with bulk INSERTs.
* Sources are polled concurrently (SYNC_CONCURRENCY threads, one DB session each).

Reliability
* Every vCenter SOAP call has a socket timeout (vcenter/client.py) and each source has an
  overall deadline in a round (SYNC_SOURCE_DEADLINE_SECONDS): one hung source cannot stall the
  other sources, the next round or the 90 % Discord alerts.
* A source is synced by one thread at a time (collectors/locks.py), shared with manual syncs.
* The loop records a heartbeat read by /api/health/ready.
"""
import asyncio
import contextlib
import contextvars
import json
import datetime as dt
import logging
import math
import queue
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from .. import capacity, data_access, jobruns, leader, observability
from ..config import Settings, VCenterConfig, get_settings
from ..database import SessionLocal
from ..models import ClusterAggregate, HostSnapshot, SnapshotRun, VmSnapshot
from ..shared.bulk import insert_rows
from ..vcenter import client as vcenter_client
from ..vcenter import demo_generator
from .locks import SourceBusy, source_lock
from . import retention

logger = logging.getLogger("vco.scheduler")

IDLE_CPU_PCT = 5.0
PREVIOUS_RUNS = 5        # look for a VM's previous snapshot in this many recent successful runs


def _enrich_activity(db: Session, vcenter_key: str, vm_rows: List[Dict[str, Any]],
                     now: Optional[dt.datetime] = None) -> None:
    """Fill lastActivityDays / powerOffDays from our own polling history (a single
    vCenter snapshot has no notion of "idle since").

    Each stored snapshot already holds the duration up to its own capture time, so the
    start of the current idle / off streak is `previous.captured_at - previous.days`
    when the VM was in the same state in its previous snapshot — one query for all VMs
    instead of walking every VM's history."""
    now = now or dt.datetime.utcnow()
    run_ids = [r for (r,) in db.query(SnapshotRun.id)
               .filter(SnapshotRun.vcenter_key == vcenter_key, SnapshotRun.source == "live",
                       SnapshotRun.status == "ok", SnapshotRun.finished_at.isnot(None))
               .order_by(SnapshotRun.started_at.desc()).limit(PREVIOUS_RUNS)]
    # Previous state of each VM, matched by instance UUID when vCenter gives one (a renamed VM keeps its
    # history; two VMs with the same name in different clusters no longer share it — DAT-06), by name otherwise.
    by_uuid: Dict[str, Any] = {}
    by_name: Dict[str, Any] = {}
    if run_ids:
        rows = (db.query(VmSnapshot.vm, VmSnapshot.instance_uuid, VmSnapshot.captured_at, VmSnapshot.is_powered_on,
                         VmSnapshot.cpu_usage_pct_raw, VmSnapshot.last_activity_days, VmSnapshot.power_off_days)
                .filter(VmSnapshot.run_id.in_(run_ids)).all())
        for r in rows:
            for index, key in ((by_uuid, r.instance_uuid), (by_name, r.vm)):
                if not key:
                    continue
                p = index.get(key)
                if p is None or r.captured_at > p.captured_at:
                    index[key] = r

    def previous_of(v: Dict[str, Any]) -> Any:
        uuid = v.get("instanceUuid")
        if uuid:
            p = by_uuid.get(uuid)
            if p is not None:
                return p
            q = by_name.get(v.get("vm"))         # legacy snapshot stored before uuids: same name, no uuid
            return q if q is not None and not q.instance_uuid else None
        return by_name.get(v.get("vm"))

    def days_since(start: dt.datetime) -> float:
        return max(0.0, (now - start).total_seconds() / 86400.0)

    for v in vm_rows:
        p = previous_of(v)
        if v.get("isPoweredOn"):
            cpu = v.get("cpuUsagePctRaw")
            if cpu is not None and cpu >= IDLE_CPU_PCT:
                v["lastActivityDays"] = 0
            elif p is not None and p.is_powered_on and (p.cpu_usage_pct_raw or 0) < IDLE_CPU_PCT:
                v["lastActivityDays"] = days_since(p.captured_at - dt.timedelta(days=p.last_activity_days or 0))
            else:
                v["lastActivityDays"] = 0
        elif p is not None and not p.is_powered_on:
            v["powerOffDays"] = days_since(p.captured_at - dt.timedelta(days=p.power_off_days or 0))
        else:
            v["powerOffDays"] = 0


def _safe(v):
    return v if (v is not None and math.isfinite(v)) else None


def _int_or_none(v):
    try:
        return int(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _host_inventory_cols(h: Dict[str, Any]) -> Dict[str, Any]:
    """Map camelCase collector/import row → HostSnapshot inventory columns."""
    return {
        "vendor": h.get("vendor"), "model": h.get("model"), "esxi_version": h.get("esxiVersion"),
        "esxi_build": h.get("esxiBuild"), "cpu_model": h.get("cpuModel"),
        "cpu_sockets": _int_or_none(h.get("cpuSockets")), "cpu_threads": _int_or_none(h.get("cpuThreads")),
        "cluster_ha": h.get("clusterHa"), "cluster_drs": h.get("clusterDrs"),
        "serial": _str64(h.get("serial")), "hw_uuid": _str64(h.get("hwUuid")),
    }


def _str64(v: Any) -> Optional[str]:
    s = str(v).strip() if v is not None else ""
    return s[:64] or None


def _vm_inventory_cols(v: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "guest_id": v.get("guestId"), "guest_full_name": v.get("guestFullName"),
        "tools_guest_full_name": v.get("toolsGuestFullName"), "tools_guest_family": v.get("toolsGuestFamily"),
        "tools_status": v.get("toolsStatus"), "guest_hostname": v.get("guestHostname"),
        "folder_path": (str(v["folderPath"])[:512] if v.get("folderPath") else None),
        "ds_count": v.get("datastoreCount"),
        "resource_pool": (str(v["resourcePool"])[:255] if v.get("resourcePool") else None),
        # Bulk INSERT bypasses the stored_text listener: built with json.dumps on a dict of strings.
        "custom_attrs": json.dumps({str(k)[:64]: str(x)[:255] for k, x in list(v["customAttrs"].items())[:30]}, ensure_ascii=False)
        if isinstance(v.get("customAttrs"), dict) and v["customAttrs"] else None,
    }


def sync_vcenter(db: Session, cfg: VCenterConfig, settings: Optional[Settings] = None) -> SnapshotRun:
    """Query one vCenter (or generate demo data), persist a full SnapshotRun and return it,
    with `host_count`, `vm_count`, `finding_count` set on the instance. Raises
    vcenter_client.VCenterConnectionError on connection failure (the run is still
    persisted with status='error' for visibility)."""
    with source_lock("vcenter", cfg.key):           # raises SourceBusy while another sync runs
        return _sync_vcenter_locked(db, cfg, settings or get_settings())


def _sync_vcenter_locked(db: Session, cfg: VCenterConfig, settings: Settings) -> SnapshotRun:
    started_at = dt.datetime.utcnow()
    try:
        platform = getattr(cfg, "platform", "vmware")
        from ..events import changes
        events_since = changes.cursor(db, cfg.key)            # G6: vCenter events are read from here on
        from ..storage import paths as host_paths
        try:
            paths_known = host_paths.known(db, cfg.key)       # VC-5: which hosts are due for the path read
        except Exception:                                     # optional data must not stop the inventory; reading all of them heals the rows
            logger.exception("Could not read the last storage path state of %s", cfg.key)
            paths_known = {}
        db.rollback()                                        # no transaction stays open while vCenter answers
        if cfg.demo:
            host_rows, vm_rows = demo_generator.collect_inventory(cfg)
            extras = demo_generator.collect_extras(cfg, host_rows, vm_rows)
            until = dt.datetime.utcnow()
            extras["events"] = demo_generator.collect_events(cfg, host_rows, vm_rows, events_since or until - dt.timedelta(hours=24), until)
            extras["eventsUntil"] = until
        elif platform in ("proxmox", "nutanix"):
            from ..hypervisors import PLATFORM_LABELS, nutanix, proxmox
            from ..storage import StorageError
            try:
                host_rows, vm_rows, extras = (proxmox if platform == "proxmox" else nutanix).collect(cfg)
            except StorageError as exc:     # same failure path as a vCenter: the run is recorded with the error
                raise vcenter_client.VCenterConnectionError(
                    f"Không đọc được {PLATFORM_LABELS[platform]} '{cfg.name}' ({cfg.host}): {exc}") from exc
        else:
            # same session: inventory + datastores / snapshots / alarms / host health (read-only)
            host_rows, vm_rows, extras = vcenter_client.collect_inventory_full(cfg, events_since, paths_known)
        # The run row is written only once vCenter has answered: no DB transaction (and, on
        # SQLite, no database write lock) stays open while waiting on the network.
        run = SnapshotRun(vcenter_key=cfg.key, source="live", status="ok", started_at=started_at)
        db.add(run)
        db.flush()
        now = dt.datetime.utcnow()
        _enrich_activity(db, cfg.key, vm_rows, now)
        try:
            from ..contention import hold, usage
            with db.begin_nested():                 # optional counters: a failure here must not lose the inventory
                held = hold.now_held(db, cfg.key, extras)
                usage.update(db, cfg.key, vm_rows, (extras.get("perf") or {}).get("cpu") or {}, now, held)
                hold.apply(db, cfg.key, vm_rows, extras, now)
        except Exception:  # noqa: BLE001 — no right-sizing figures in this run
            logger.warning("CPU history not stored for %s", cfg.key, exc_info=True)
        # Same policy as the live dashboard (env defaults + admin overrides in app_settings),
        # so stored aggregates / findings match what users saw when the snapshot was taken.
        policy = data_access.get_effective_policy(db, settings)
        common = {"run_id": run.id, "vcenter_key": cfg.key, "captured_at": now}

        insert_rows(db, HostSnapshot, [{
            **common, "cluster": h["cluster"], "host": h["host"], "cores": h["cores"], "cpu_mhz": h.get("cpuMhz", 0),
            "ram_gb": h["ramGB"], "cpu_usage_pct_raw": h.get("cpuUsagePctRaw"), "ram_usage_pct_raw": h.get("ramUsagePctRaw"),
            "status": h.get("status", "connected"), **_host_inventory_cols(h),
        } for h in host_rows])
        insert_rows(db, VmSnapshot, [{
            **common, "cluster": v["cluster"], "host": v.get("host"), "vm": v["vm"], "instance_uuid": v.get("instanceUuid"),
            "power_state": v["powerState"], "is_powered_on": v["isPoweredOn"], "ip_address": v.get("ipAddress"),
            "vcpu": v["vcpu"], "ram_gb": v["ramGB"], "disk_prov_gb": v["diskProvGB"], "disk_used_gb": v["diskUsedGB"],
            "datastore": v["datastore"], "cpu_usage_pct_raw": v.get("cpuUsagePctRaw"),
            "ram_usage_pct_raw": v.get("ramUsagePctRaw"), "last_activity_days": v.get("lastActivityDays"),
            "power_off_days": v.get("powerOffDays"), "cpu_busy_pct": v.get("cpuBusyPct"), "cpu_peak_pct": v.get("cpuPeakPct"),
            "cpu_days": v.get("cpuDays"), "cpu_hold": v.get("cpuHold"), **_vm_inventory_cols(v),
        } for v in vm_rows])

        cluster_rows = capacity.build_cluster_rows(host_rows, vm_rows, policy)
        insert_rows(db, ClusterAggregate, [{
            **common, "cluster": c["name"], "host_count": c["hosts"], "vm_count": c["vms"],
            "total_cores": c["model"]["totalCores"], "total_logical_cores": c["model"]["totalLogicalCores"],
            "total_ram_gb": c["model"]["totalRamGB"], "used_vcpu": c["model"]["usedVcpu"],
            "used_ram_gb": c["model"]["usedRamGB"], "prov_storage_gb": c["model"]["provStorageGB"],
            "used_storage_gb": c["model"]["usedStorageGB"], "cpu_overcommit": _safe(c["model"]["cpuOvercommit"]),
            "ram_overcommit": _safe(c["model"]["ramOvercommit"]), "cpu_pct": _safe(c["model"]["cpuPct"]),
            "ram_pct": _safe(c["model"]["ramPct"]),
        } for c in cluster_rows])

        # Count only (run.finding_count): findings are computed on read, the old per-run table had no reader.
        findings = capacity.build_compliance_findings(host_rows, vm_rows, policy)

        from .. import infra
        infra.store(db, cfg.key, extras, now)      # latest state + datastore usage history (metric_points)
        from ..correlation import net
        nics = net.from_inventory(host_rows, vm_rows)
        network = extras.get("network", {})         # None: could not be read, the previous round stays
        if network is None:
            nics = net.keep_cards(db, cfg.key, nics, vm_rows)
        net.store(db, "vcenter", cfg.key, nics, now)   # every NIC / IP (đợt E)
        try:
            with db.begin_nested():                 # switches and port groups are optional (VN)
                if network is not None:
                    net.store_network(db, cfg.key, network, now)
        except Exception:  # noqa: BLE001
            logger.warning("Virtual network not stored for %s", cfg.key, exc_info=True)
        try:
            with db.begin_nested():                 # paths are optional data too (VC-5)
                host_paths.store(db, cfg.key, extras, host_rows, now)
        except Exception:  # noqa: BLE001
            logger.warning("Storage paths not stored for %s", cfg.key, exc_info=True)
        from ..baseline import service as baseline
        baseline.store(db, cfg.key, extras, now)    # configuration facts (G9a), evaluated on read
        try:
            from ..vcaccess import service as vcaccess
            with db.begin_nested():                 # a failure here must not lose the inventory (N4)
                vcaccess.store(db, cfg.key, extras, now)
        except Exception as exc:  # noqa: BLE001 — principal names may sit in the error text: log the type only
            logger.warning("vCenter access review not stored for %s (%s)", cfg.key, type(exc).__name__)
        try:
            from ..vclicense import service as vclicense
            with db.begin_nested():                 # license keys are optional data too (R3)
                vclicense.store(db, cfg.key, extras, now)
        except Exception as exc:  # noqa: BLE001 — log the type only
            logger.warning("vSphere licenses not stored for %s (%s)", cfg.key, type(exc).__name__)
        from ..lifecycle import service as lifecycle
        lifecycle.store_product(db, cfg.key, extras, now)   # vCenter version / build (G9b)
        from ..contention import service as contention
        contention.store(db, cfg.key, extras, now)  # CPU ready / co-stop / balloon / swap / latency (G9c) + metrics history
        if cfg.demo:
            lifecycle.seed_demo(db)                 # sample EoGS / VMSA tables, only while both are empty
        changes.store(db, cfg.key, extras.get("events"), extras.get("eventsUntil"))     # change log (G6), deduplicated

        run.status = "ok"
        run.finished_at = dt.datetime.utcnow()
        db.commit()
        run.host_count, run.vm_count, run.finding_count = len(host_rows), len(vm_rows), len(findings)
        logger.info("Synced vCenter %s: %d hosts, %d vms, %d findings in %.1fs", cfg.key, len(host_rows), len(vm_rows),
                    len(findings), (run.finished_at - run.started_at).total_seconds())
        return run
    except Exception as exc:  # noqa: BLE001 — logged, recorded as an error run, re-raised
        # Log the original error first: if the database is the thing that is down, recording
        # the run below fails too and must not hide this stack.
        logger.exception("Sync failed for vCenter %s", cfg.key)
        try:
            db.rollback()
            # Record the failure as a NEW row (same pattern as backup/collector.py). Re-merging the
            # rolled-back `run` would reuse its flushed primary key, which SQLite hands out again
            # to a concurrent sync once this INSERT is rolled back — the error row then collides
            # with that run's id and is never saved.
            failed = SnapshotRun(vcenter_key=cfg.key, source="live", status="error", error_message=str(exc),
                                 started_at=started_at, finished_at=dt.datetime.utcnow())
            db.add(failed)
            db.commit()
        except Exception:  # noqa: BLE001 — keep the original error as the one raised
            logger.exception("Could not record the failed sync run of vCenter %s", cfg.key)
            try:
                db.rollback()
            except Exception:  # noqa: BLE001
                pass
        raise


# ---------------------------------------------------------------------------
# Running several sources at once
# ---------------------------------------------------------------------------
def vcenter_result(cfg: VCenterConfig, run: SnapshotRun) -> Dict[str, Any]:
    return {"vcenterKey": cfg.key, "ok": True, "runId": run.id, "hostCount": run.host_count, "vmCount": run.vm_count,
            "findingCount": run.finding_count, "finishedAt": run.finished_at}


def backup_result(cfg, run) -> Dict[str, Any]:
    return {"key": cfg.key, "ok": True, "jobs": run.jobs_fetched, "warning": run.error_message,
            "finishedAt": run.finished_at}


def _sync_vcenter_task(cfg: VCenterConfig, settings: Settings) -> Dict[str, Any]:
    with SessionLocal() as db:
        return vcenter_result(cfg, sync_vcenter(db, cfg, settings))


def _sync_backup_task(cfg, settings: Settings, deep: bool = False) -> Dict[str, Any]:
    from ..backup.collector import sync_netbackup
    with SessionLocal() as db:
        return backup_result(cfg, sync_netbackup(db, cfg, settings, deep=deep))


def deadline_seconds(settings: Optional[Settings] = None) -> float:
    return max(10, (settings or get_settings()).sync_source_deadline_seconds)


def run_syncs(tasks: List[Callable[[], Dict[str, Any]]], keys: List[Dict[str, Any]], workers: int,
              deadline: Optional[float] = None) -> List[Dict[str, Any]]:
    """Shared maintenance lock around _run_syncs: a configuration restore never overlaps a sync (manual ones included)."""
    with leader.maintenance_shared():
        return _run_syncs(tasks, keys, workers, deadline)


def _run_syncs(tasks: List[Callable[[], Dict[str, Any]]], keys: List[Dict[str, Any]], workers: int,
               deadline: Optional[float] = None) -> List[Dict[str, Any]]:
    """Run sync tasks in parallel threads (at most `workers` at once) and return one result per
    task, in order. A failure becomes {"ok": False, "error": ...}; a source already being synced
    {"ok": False, "skipped": True, ...}. A task still running `deadline` seconds after it started
    is abandoned: reported as failed, its daemon thread left to end on its socket timeout (it
    keeps the source lock until then, so the next round skips that source instead of piling up).

    Plain threads rather than ThreadPoolExecutor: leaving a `with ThreadPoolExecutor` block
    waits for every thread, so one hung source used to block the whole round."""
    n = len(tasks)
    if not n:
        return []
    deadline = deadline if deadline is not None else deadline_seconds()
    workers = max(1, min(workers, n))
    done: "queue.Queue" = queue.Queue()
    results: List[Optional[Dict[str, Any]]] = [None] * n
    running: Dict[int, float] = {}          # task index -> monotonic start
    starts: Dict[int, Tuple[float, dt.datetime]] = {}
    ends: Dict[int, float] = {}
    next_idx = 0

    def runner(i: int) -> None:
        try:
            done.put((i, tasks[i](), None))
        except BaseException as exc:  # noqa: BLE001 — handed over to the waiting thread
            done.put((i, None, exc))

    while next_idx < n or running:
        while next_idx < n and len(running) < workers:
            running[next_idx] = time.monotonic()
            starts[next_idx] = (running[next_idx], dt.datetime.utcnow())
            # own copy of the caller's context per thread: log lines keep the round's job id
            threading.Thread(target=contextvars.copy_context().run, args=(runner, next_idx),
                             name=f"sync-{next_idx}", daemon=True).start()
            next_idx += 1
        wait = max(0.01, min(running.values()) + deadline - time.monotonic())
        try:
            i, res, exc = done.get(timeout=wait)
        except queue.Empty:
            now = time.monotonic()
            for i, start in list(running.items()):
                if now - start >= deadline:
                    del running[i]
                    name = keys[i].get("vcenterKey") or keys[i].get("key")
                    logger.error("Sync of %s still running after %.0fs (SYNC_SOURCE_DEADLINE_SECONDS); "
                                 "abandoned for this round", name, deadline)
                    results[i] = {**keys[i], "ok": False, "timedOut": True,
                                  "error": f"Quá hạn {int(deadline)} giây, bỏ qua lượt này (SYNC_SOURCE_DEADLINE_SECONDS)."}
            continue
        if i not in running:                 # finished after being abandoned: already reported
            continue
        ends[i] = time.monotonic()
        del running[i]
        if exc is None:
            results[i] = res
        elif isinstance(exc, SourceBusy):
            results[i] = {**keys[i], "ok": False, "skipped": True, "error": str(exc)}
        else:                                # already logged and recorded as an error run
            results[i] = {**keys[i], "ok": False, "error": public_error(exc)}
    jobruns.record_syncs(results, starts, ends)
    return [r for r in results if r is not None]


def public_error(exc: BaseException) -> str:
    """Message safe to show in the UI: our own connection errors are written for operators
    (no secrets); anything else (SQL, library internals) stays in the log only."""
    from ..backup.client import NetBackupError
    from ..storage import StorageError
    from ..vcenter.readonly import ReadOnlyViolation
    if isinstance(exc, (vcenter_client.VCenterConnectionError, ReadOnlyViolation, NetBackupError, StorageError, SourceBusy)):
        return str(exc)
    return "Đồng bộ thất bại. Xem log máy chủ để biết chi tiết."


def sync_vcenters(settings: Settings, configs: Optional[List[VCenterConfig]] = None) -> List[Dict[str, Any]]:
    configs = settings.vcenters() if configs is None else configs
    return run_syncs([lambda c=c: _sync_vcenter_task(c, settings) for c in configs],
                     [{"vcenterKey": c.key} for c in configs], settings.sync_concurrency, deadline_seconds(settings))


def sync_backups(settings: Settings, configs=None) -> List[Dict[str, Any]]:
    configs = settings.netbackups() if configs is None else configs
    return run_syncs([lambda c=c: _sync_backup_task(c, settings) for c in configs],
                     [{"key": c.key} for c in configs], settings.sync_concurrency, deadline_seconds(settings))


def _sync_storage_task(cfg, peers: List[str]) -> Dict[str, Any]:
    from ..storage.collector import sync_storage
    with SessionLocal() as db:
        return sync_storage(db, cfg, peers)


def sync_storages(settings: Settings, configs=None) -> List[Dict[str, Any]]:
    configs = settings.storages() if configs is None else configs
    peers = {v: [c.key for c in configs if c.vendor == v and c.demo] for v in ("pure", "netapp")}
    return run_syncs([lambda c=c: _sync_storage_task(c, peers[c.vendor]) for c in configs],
                     [{"key": c.key} for c in configs], settings.sync_concurrency, deadline_seconds(settings))


def _sync_ome_task(cfg) -> Dict[str, Any]:
    """One Dell OME source (hardware/collector.py), under its per-source lock."""
    from ..hardware.collector import sync_hardware
    with SessionLocal() as db:
        return sync_hardware(db, cfg)


def _sync_ipam_task(cfg) -> Dict[str, Any]:
    """One IPAM source (ipam/collector.py), under its per-source lock."""
    from ..ipam.collector import sync_ipam
    with SessionLocal() as db:
        return sync_ipam(db, cfg)


def _sync_monitoring_task(cfg) -> Dict[str, Any]:
    """One Zabbix source (monitoring/collector.py), under its per-source lock."""
    from ..monitoring.collector import sync
    with SessionLocal() as db:
        return sync(db, cfg)


def _sync_flex_task(cfg) -> Dict[str, Any]:
    """One Flex Appliance source (flex/collector.py), under its per-source lock."""
    from ..flex.collector import sync
    with SessionLocal() as db:
        return sync(db, cfg)


def _sync_std_agent_task(cfg) -> Dict[str, Any]:
    """One Elastic Fleet / Patch Manager Plus source (std_agents/collector.py), under its per-source lock."""
    from ..std_agents.collector import sync
    with SessionLocal() as db:
        return sync(db, cfg)


SDP_ASSETS_EVERY = dt.timedelta(hours=6)


def _sync_sdp_assets(db, cfg, force: bool = False) -> None:
    """SDP workstation inventory, at most every 6 hours; a failure is recorded on its state row, never on the request sync."""
    from ..std_agents.collector import sync_sdp
    from ..std_agents.models import StdAgentSourceState
    row = db.get(StdAgentSourceState, cfg.key)
    last = max([t for t in (row and row.last_ok_at, row and row.last_error_at) if t], default=None)
    if not force and last and dt.datetime.utcnow() - last < SDP_ASSETS_EVERY:
        return
    try:
        sync_sdp(db, cfg)
    except Exception:  # noqa: BLE001 — recorded by sync(); must not fail the request sync
        logger.warning("SDP workstation inventory failed for %s", cfg.key, exc_info=True)


def _sync_endpoint_task(cfg, force: bool = False) -> Dict[str, Any]:
    """One Sophos Central source (endpoint/collector.py), under its per-source lock (đợt E7)."""
    from ..endpoint.collector import sync_endpoint
    with SessionLocal() as db:
        return sync_endpoint(db, cfg, force=force)


def _sync_itsm_task(cfg, force: bool = False) -> Dict[str, Any]:
    """One ServiceDesk Plus source (itsm/collector.py): backfill batches every round, then every interval_minutes."""
    from ..itsm.collector import sync_itsm
    with SessionLocal() as db:
        res = sync_itsm(db, cfg, force=force)
        _sync_sdp_assets(db, cfg, force)
        return res


def sync_hardware_sources(settings: Settings, configs=None) -> List[Dict[str, Any]]:
    configs = settings.hardware() if configs is None else configs
    return run_syncs([lambda c=c: _sync_ome_task(c) for c in configs], [{"key": c.key} for c in configs],
                     settings.sync_concurrency, deadline_seconds(settings))


def sync_everything(settings: Settings, deep: bool = False) -> List[Dict[str, Any]]:
    """deep: a manual "sync all" — backup servers re-read a week of jobs (backup/collector.DEEP_LOOKBACK).
    All vCenters, backup servers, storage arrays and OME instances concurrently (vCenters first in the queue:
    backup coverage reads the VM inventory, storage correlation reads the datastores)."""
    vcs, nbus, arrays, hws, ipams = settings.vcenters(), settings.netbackups(), settings.storages(), settings.hardware(), settings.ipam()
    itsms, eps, mons, stds, flexes = settings.itsm(), settings.endpoint(), settings.monitoring(), settings.std_agents(), settings.flex()
    peers = {v: [c.key for c in arrays if c.vendor == v and c.demo] for v in ("pure", "netapp")}
    tasks = [lambda c=c: _sync_vcenter_task(c, settings) for c in vcs] + \
            [lambda c=c: _sync_backup_task(c, settings, deep) for c in nbus] + \
            [lambda c=c: _sync_storage_task(c, peers[c.vendor]) for c in arrays] + \
            [lambda c=c: _sync_ome_task(c) for c in hws] + \
            [lambda c=c: _sync_ipam_task(c) for c in ipams] + \
            [lambda c=c: _sync_itsm_task(c) for c in itsms] + \
            [lambda c=c: _sync_endpoint_task(c) for c in eps] + \
            [lambda c=c: _sync_monitoring_task(c) for c in mons] + \
            [lambda c=c: _sync_flex_task(c) for c in flexes] + \
            [lambda c=c: _sync_std_agent_task(c) for c in stds]
    keys = [{"vcenterKey": c.key} for c in vcs] + [{"key": c.key} for c in nbus] + [{"key": c.key} for c in arrays] + \
           [{"key": c.key} for c in hws] + [{"key": c.key} for c in ipams] + [{"key": c.key} for c in itsms] + \
           [{"key": c.key} for c in eps] + [{"key": c.key} for c in mons] + [{"key": c.key} for c in flexes] + [{"key": c.key} for c in stds]
    return run_syncs(tasks, keys, settings.sync_concurrency, deadline_seconds(settings))


def _ops_alerts() -> Optional[Dict[str, int]]:
    """Discord alerts for capacity / backup at the 90 % level (docs/design/super-app.md decision 5).
    Returns the counters ({"new", "resolved", "sent", "failed"}) or None when the check failed."""
    from .. import inbox, ops_alerts
    from ..events import service as events
    try:
        with SessionLocal() as db:
            computed = inbox._compute(db, ops_alerts._today())     # once per round: event store + Discord alerts
            try:
                ev = events.run(db, *computed)
            except Exception:  # noqa: BLE001 — the event store must not stop the Discord alerts
                db.rollback()
                logger.exception("Event store update failed")
                ev = None
            out = ops_alerts.check_and_notify(db, computed=computed)
            if ev:
                out.update({f"ev_{k}": v for k, v in ev.items()})
            return out
    except Exception:  # noqa: BLE001 — an alert failure must not stop the polling loop
        logger.exception("Operations alerts check failed")
        return None


def _build_cmdb() -> Optional[Dict[str, Any]]:
    """Rebuild the CI registry from what this round stored (cmdb/builder.py). None when the build failed."""
    from ..cmdb import builder
    try:
        with SessionLocal() as db:
            return builder.build_all(db)
    except Exception:  # noqa: BLE001 — the registry is derived data: a failure must not stop the polling loop
        logger.exception("CI registry build failed")
        return None


def _correlate() -> Optional[Dict[str, Any]]:
    """Serial index + IP history + reconciliation findings (correlation/, đợt E), after the CI build. None on failure."""
    from ..correlation import engine
    try:
        with SessionLocal(expire_on_commit=False) as db:     # the rule context keeps the rows it loaded (index.build)
            return engine.run(db)
    except Exception:  # noqa: BLE001 — derived data: never stops the polling loop
        logger.exception("Correlation run failed")
        return None


_DERIVED_BUSY = "Bỏ qua: sổ CI đang được dựng ở luồng / pod khác."


def _derived(anywhere: bool = False) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """cmdb → xcheck → owners. Callers hold the "derived" lock: reconciliation never reads a registry that another
    thread / pod is half-way writing (build_all commits in four steps)."""
    cmdb = jobruns.timed("cmdb", _build_cmdb, anywhere=anywhere)      # after every source of the round
    if not cmdb:
        for job in ("xcheck", "owners"):
            jobruns.skipped(job, "Bỏ qua: dựng sổ CI lỗi.")
        return None, None
    jobruns.timed("xcheck", _correlate, anywhere=anywhere)
    return cmdb, jobruns.timed("owners", _assign_owners, anywhere=anywhere)


def _derived_round() -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]], bool]:
    """The poll round's derived steps; busy (a manual sync's rebuild holds the lock) = skipped, not an error."""
    from . import locks
    try:
        with locks.source_lock("leader-step", "derived"):
            return (*_derived(), False)
    except locks.SourceBusy:
        for job in ("cmdb", "xcheck", "owners"):
            jobruns.skipped(job, _DERIVED_BUSY)
        return None, None, True


def rebuild_derived(tries: int = 12, wait: float = 10.0) -> bool:
    """CI registry, reconciliation and owner rules right after a manual sync, instead of at the next round (up to
    POLL_INTERVAL_MINUTES later: a new agent source read "pending" until then). Any pod, under the same "derived" lock
    as the round (it waits for a round already building, so the data just synced is included) and the restore lock.
    shortcut: gives up after tries × wait seconds — then the next round picks the data up."""
    from .. import inbox, leader
    from . import locks
    for attempt in range(tries):
        try:
            with leader.maintenance_shared(), locks.source_lock("leader-step", "derived"):
                _derived(anywhere=True)
            inbox.invalidate()
            return True
        except locks.SourceBusy:
            if attempt + 1 < tries:
                time.sleep(wait)
    jobruns.skipped("cmdb", _DERIVED_BUSY)
    return False


def start_rebuild() -> None:
    """rebuild_derived in a daemon thread: the manual sync answers without waiting for the build."""
    threading.Thread(target=contextvars.copy_context().run, args=(rebuild_derived,), name="rebuild-derived",
                     daemon=True).start()


def _assign_owners() -> Optional[Dict[str, Any]]:
    """Automatic system assignment from vCenter attributes / owner rules (owners/rules.py), after the CI build.
    ServiceDesk requests are linked to systems / VM CIs first (itsm/link.py): they feed the lowest source "itsm"."""
    from ..itsm import link
    from ..owners import rules
    try:
        with SessionLocal() as db:
            try:
                link.run(db)
            except Exception:  # noqa: BLE001 — the other owner sources still apply
                db.rollback()
                logger.exception("ITSM request linking failed")
            return rules.run(db)
    except Exception:  # noqa: BLE001 — derived data: never stops the polling loop
        logger.exception("Owner rules run failed")
        return None


def _seed_demo_quote() -> None:
    """DEMO: a checked server quote for the standard host (procurement); own session so a failure never touches the DR round."""
    from ..solution import service as solution
    try:
        with SessionLocal() as db:
            if any(c.demo for c in get_settings().vcenters()):
                solution.seed_demo(db)
                db.commit()
    except Exception:  # noqa: BLE001 — demo data only
        logger.exception("Demo quote seed failed")


def _all_vcenters_demo() -> bool:
    vcs = get_settings().vcenters()
    return bool(vcs) and all(v.demo for v in vcs)


def _seed_demo_fulfil() -> None:
    """DEMO: new-VM requests built on the demo VMs (provisioning check); own session, like the quote seed."""
    from ..itsm import fulfil
    try:
        with SessionLocal() as db:
            if not _all_vcenters_demo():                        # never put demo requests next to real VMs
                return
            for c in get_settings().itsm():
                if c.demo:
                    fulfil.seed_demo(db, c.key)
                    db.commit()
                    break
    except Exception:  # noqa: BLE001 — demo data only
        logger.exception("Demo provisioning seed failed")


def _seed_demo_racks() -> None:
    """DEMO (N5): sample racks, own session / commit so a failure cannot roll back the DR seed; only when every vCenter is demo."""
    from ..racks import service as racks
    try:
        with SessionLocal() as db:
            if not _all_vcenters_demo():                        # never put demo devices next to real ones
                return
            racks.seed_demo(db)
            db.commit()                                         # leaving the session rolls back on error
    except Exception:  # noqa: BLE001 — demo data only
        logger.exception("Demo rack seed failed")


def _dr_round() -> Optional[Dict[str, Any]]:
    """Khôi phục & DR (G9d): VCSA health + backup, and vLCM image compliance (R5), of every VMware vCenter every 6 hours (read-only);
    DEMO: sample systems / drill while no system exists."""
    from ..dr import service as dr
    from ..vlcm import service as vlcm_service
    out = {"vcsa": 0, "vlcm": 0}
    try:
        with SessionLocal() as db:
            for cfg in get_settings().vcenters():
                if getattr(cfg, "platform", "vmware") != "vmware":
                    continue
                if dr.maybe_read_vcsa(db, cfg):
                    out["vcsa"] += 1
                    db.commit()
                try:       # vLCM image compliance (R5): one vCenter failing never stops the others
                    if vlcm_service.maybe_read(db, cfg):
                        out["vlcm"] += 1
                        db.commit()
                except Exception:  # noqa: BLE001
                    logger.exception("vLCM read failed for %s", cfg.key)
                    db.rollback()
            if any(c.demo for c in get_settings().vcenters()):
                dr.seed_demo(db)
                db.commit()
        _seed_demo_quote()
        _seed_demo_fulfil()
        _seed_demo_racks()
        return out
    except Exception:  # noqa: BLE001 — DR facts are optional: never stops the polling loop
        logger.exception("DR round failed")
        return None


def _health_scores() -> Optional[Dict[str, Any]]:
    """Daily point of every cluster / system health score (G10a); None when already done today or on error (logged)."""
    from ..healthscore import service
    try:
        return service.maybe_record()
    except Exception:  # noqa: BLE001 — the trend is optional: never stops the polling loop
        logger.exception("Health score history failed")
        return None


def _monthly_report() -> Optional[Dict[str, Any]]:
    """Báo cáo vận hành tháng (G10b): build + e-mail last month's report once, from the first working day of the month."""
    from ..monthly import service
    with SessionLocal() as db:
        return service.tick(db)


def _weekly_digest() -> Optional[Dict[str, Any]]:
    """Bản tin vận hành tuần (Đ5-F5): queue / e-mail last week's digest on the first working day of the week."""
    from ..monthly import weekly
    with SessionLocal() as db:
        return weekly.tick_weekly(db)


def _owner_reviews() -> Optional[Dict[str, Any]]:
    """Open the review campaign of the period (once) and send its pending e-mails (owners/review.py)."""
    from ..owners import review
    try:
        with SessionLocal() as db:
            return review.tick(db)
    except Exception:  # noqa: BLE001 — e-mails are retried next round; never stops the polling loop
        logger.exception("Owner review round failed")
        return None


def round_summary(results: List[Dict[str, Any]], seconds: float, alerts: Optional[Dict[str, int]],
                  purge: Optional[Dict[str, int]]) -> str:
    """One key=value line per scheduler round (audit BEQ-11), easy to grep / parse:
    job=poll sources=3 ok=2 failed=1 skipped=0 duration_ms=4210 failed_keys=vc2 alerts_new=1 ..."""
    ok = sum(1 for r in results if r.get("ok"))
    skipped = [r.get("vcenterKey") or r.get("key") for r in results if r.get("skipped")]
    failed = [r.get("vcenterKey") or r.get("key") for r in results if not r.get("ok") and not r.get("skipped")]
    parts = [f"job=poll sources={len(results)} ok={ok} failed={len(failed)} skipped={len(skipped)}",
             f"duration_ms={int(seconds * 1000)}"]
    if failed:
        parts.append("failed_keys=" + ",".join(str(k) for k in failed))
    if skipped:
        parts.append("skipped_keys=" + ",".join(str(k) for k in skipped))
    if alerts is None:
        parts.append("alerts=error")
    else:
        parts.append(" ".join(f"alerts_{k}={alerts.get(k, 0)}" for k in ("new", "resolved", "sent", "failed")))
    if purge:
        parts.append(" ".join(f"purged_{k}={v}" for k, v in sorted(purge.items())))
    return " ".join(parts)


# ---------------------------------------------------------------------------
# Heartbeat (read by /api/health/ready)
# ---------------------------------------------------------------------------
_heartbeat: Dict[str, Any] = {"at": None, "interval": None, "rounds": 0}


def _beat(interval: float) -> None:
    _heartbeat.update(at=time.monotonic(), interval=interval)


def heartbeat_status(settings: Optional[Settings] = None) -> Dict[str, Any]:
    """{"ok", "ageSeconds", "maxAgeSeconds", "rounds", "reason"?}. The loop beats before and
    after every round and between syncs and alerts, so a gap longer than 3 poll intervals + two
    source deadlines (more sources than SYNC_CONCURRENCY run in waves) + 2 min margin means the
    loop is stuck or dead."""
    settings = settings or get_settings()
    at, interval = _heartbeat["at"], _heartbeat["interval"]
    if at is None:
        return {"ok": False, "reason": "scheduler_not_started"}
    age = time.monotonic() - at
    max_age = 3 * interval + 2 * deadline_seconds(settings) + 120
    out = {"ok": age <= max_age, "ageSeconds": round(age), "maxAgeSeconds": round(max_age),
           "rounds": _heartbeat["rounds"], "leader": leader.status()}
    if not out["ok"]:
        out["reason"] = "scheduler_stale"
    return out


leader.heartbeat = heartbeat_status


def sleep_seconds(interval: float, ran: float) -> float:
    """Sleep so rounds start `interval` apart (a 10 s round no longer drifts the 60-minute poll by 4 minutes a day)."""
    return max(min(60.0, interval), interval - ran)   # floor: a round longer than the interval still rests a minute


_dsscan_task: Optional["asyncio.Task[None]"] = None


def _dsscan_round(manual: bool = False) -> None:
    from ..dsfiles import service as dsfiles_service
    with leader.maintenance_shared():      # a config restore waits for the scan, as for the poll round
        jobruns.timed("dsscan", dsfiles_service.scan_round, None, manual, none_is="skipped", anywhere=manual)


def _dsscan_manual() -> None:
    try:
        _dsscan_round(manual=True)
    except Exception:  # noqa: BLE001 — recorded in job_runs by timed()
        logger.exception("Manual datastore file scan failed")


def start_dsscan() -> None:
    """"Quét ngay" on any pod, in a daemon thread; the "leader-step" lock of timed() keeps it off a scheduled scan.
    The copied context gives its job_runs row the request id as run_id."""
    threading.Thread(target=contextvars.copy_context().run, args=(_dsscan_manual,), name="dsscan-manual", daemon=True).start()


async def _run_dsscan() -> None:
    try:       # orphaned datastore files (R2): one datastore per opted-in vCenter; recorded in job_runs
        await asyncio.to_thread(_dsscan_round)
    except Exception:  # noqa: BLE001
        logger.exception("Datastore file scan failed")


def _start_dsscan() -> None:
    """Run the scan beside the poll loop (a datastore Task can take minutes); never two at once."""
    global _dsscan_task
    if _dsscan_task is None or _dsscan_task.done():
        _dsscan_task = asyncio.create_task(_run_dsscan())


def _round_steps() -> List[Tuple[str, Callable[[], Any], str]]:
    """Leader work after the syncs, in order: (job_runs name, function, what a None result means)."""
    from .. import anomaly, blob_jobs, db_health, kpi, metrics
    from ..lifecycle import tls
    from ..showback import reclaim_track
    from ..spend import filetext
    return [
        ("dr", _dr_round, "error"),
        ("reviews", _owner_reviews, "error"),
        ("anomaly", anomaly.maybe_scan, "skipped"),          # before the alerts, so a new sign goes out in this round
        ("alerts", _ops_alerts, "error"),
        ("dbsize", db_health.maybe_measure, "skipped"),      # before the purge
        ("retention", retention.maybe_purge, "skipped"),
        ("metrics", metrics.maybe_rollup, "skipped"),
        ("score", _health_scores, "skipped"),
        ("kpi", kpi.maybe_record, "skipped"),
        ("reclaim", reclaim_track.maybe_track, "skipped"),   # before the monthly report, which quotes it
        ("monthly", _monthly_report, "skipped"),
        ("weekly-digest", _weekly_digest, "skipped"),
        ("tls", tls.maybe_scan, "skipped"),
        ("blob", blob_jobs.tick, "skipped"),
        ("filetext", filetext.tick, "skipped"),
    ]


async def _run_steps(steps, beat: Callable[[], None]) -> Dict[str, Any]:
    """{job: result}. A failing step is recorded in job_runs by timed(), logged, and never stops the ones after it."""
    out: Dict[str, Any] = {}
    for job, fn, none_is in steps:
        try:
            out[job] = await asyncio.to_thread(jobruns.timed, job, fn, none_is=none_is)
        except Exception:  # noqa: BLE001
            logger.exception("Background step %s failed; the round goes on", job)
            out[job] = None
        beat()
    return out


async def scheduler_loop(app_settings: Settings):
    """Poll every source each interval, off the API event loop."""
    interval = app_settings.poll_minutes * 60
    while True:
        # Several replicas: only the leader pod polls; standby pods wait here (and keep beating).
        await leader.wait_until_leader(lambda: _beat(interval))
        started = time.monotonic()
        _beat(interval)
        job = observability.job_context("poll")
        job.__enter__()   # every log line of this round (threads included) carries the job id
        held = contextlib.ExitStack()
        try:
            await asyncio.to_thread(held.enter_context, leader.maintenance_shared())   # waits while a configuration restore runs
            results = await asyncio.to_thread(sync_everything, app_settings)
            _beat(interval)
            cmdb, owners, busy = await asyncio.to_thread(_derived_round)
            _beat(interval)
            done = await _run_steps(_round_steps(), lambda: _beat(interval))
            reviews, rolled = done["reviews"], done["metrics"]
            line = round_summary(results, time.monotonic() - started, done["alerts"], done["retention"])
            if rolled:
                line += " " + " ".join(f"metrics_{k}={v}" for k, v in sorted(rolled.items()))
            line += (f" cmdb_ms={int(cmdb['seconds'] * 1000)} cmdb_cis={cmdb['cis']} cmdb_links={cmdb['links']}"
                     f" cmdb_retired={cmdb['retired']}") if cmdb else (" cmdb=busy" if busy else " cmdb=error")
            if owners:
                line += f" owners_add={owners['add']} owners_change={owners['change']} owners_remove={owners['remove']}"
            if reviews:
                line += (f" review_opened={reviews['opened'] or '-'} review_sent={reviews['sent']} review_failed={reviews['failed']}"
                         f" review_waiting={reviews['waiting']}")
            logger.info("%s", line)
            await asyncio.to_thread(jobruns.record_round, results, time.monotonic() - started)
            _beat(interval)
            _start_dsscan()
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            logger.exception("Scheduled sync cycle failed; will retry next cycle")
        finally:
            await asyncio.to_thread(held.close)
            job.__exit__(None, None, None)
        _heartbeat["rounds"] += 1
        _beat(interval)
        await asyncio.sleep(sleep_seconds(interval, time.monotonic() - started))
