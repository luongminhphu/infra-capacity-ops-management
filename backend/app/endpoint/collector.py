"""Sync one Sophos Central source (or its demo): replace the source's endpoints (first_seen carried over), append new
alerts (UNIQUE source + alert id, cursor = newest raisedAt), IP / MAC → net_iface. Per-source lock, leader pod only."""
import datetime as dt
import json
import logging
from typing import Any, Dict, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from . import EndpointConfig, EndpointError
from .models import EpAlert, EpEndpoint, EpSoftware, EpSourceState

logger = logging.getLogger(__name__)

SOFTWARE_EVERY = dt.timedelta(hours=24)
SOFTWARE_BUDGET = 120.0                                  # seconds for the whole source (all tenants, polling included)


def read(cfg: EndpointConfig, since: Optional[dt.datetime]) -> Dict[str, Any]:
    if cfg.demo:
        from . import demo_generator
        return demo_generator.collect(cfg, since)
    from . import sophos
    return sophos.collect(cfg, since)


def read_software(cfg: EndpointConfig, ages: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if cfg.demo:
        from . import demo_generator
        return demo_generator.software(cfg)
    from . import sophos
    return sophos.collect_software(cfg, SOFTWARE_BUDGET, ages)


def _state(db: Session, cfg: EndpointConfig) -> EpSourceState:
    row = db.query(EpSourceState).filter_by(source_key=cfg.key).first()
    if row is None:
        row = EpSourceState(source_key=cfg.key, kind=cfg.kind, name=(cfg.name or cfg.key)[:255])
        db.add(row)
    return row


def _dt(v: Optional[str]) -> Optional[dt.datetime]:
    return dt.datetime.fromisoformat(v) if v else None


def store(db: Session, cfg: EndpointConfig, data: Dict[str, Any], now: dt.datetime) -> EpSourceState:
    from ..correlation import net
    first = dict(db.query(EpEndpoint.endpoint_id, EpEndpoint.first_seen).filter(EpEndpoint.source_key == cfg.key))
    eps = {e["endpointId"]: e for e in data.get("endpoints") or []}
    db.query(EpEndpoint).filter_by(source_key=cfg.key).delete(synchronize_session=False)
    db.bulk_insert_mappings(EpEndpoint, [{
        "source_key": cfg.key, "tenant_id": e.get("tenantId"), "endpoint_id": eid, "type": e.get("type"), "hostname": e.get("hostname"),
        "os_name": e.get("osName"), "os_platform": e.get("osPlatform"), "health": e.get("health") or "unknown",
        "health_services": e.get("healthServices"), "health_threats": e.get("healthThreats"), "tamper_protection": e.get("tamper"),
        "products": json.dumps(e.get("products") or []), "agent_version": e.get("agentVersion"), "isolation": e.get("isolation"),
        "last_seen_at": _dt(e.get("lastSeenAt")), "first_seen": first.get(eid) or _dt(e.get("firstSeen")) or now, "captured_at": now}
        for eid, e in eps.items()])
    rows = []
    for eid, e in eps.items():
        base = {"owner_kind": "endpoint", "owner_ref": eid, "owner_name": e.get("hostname"), "role": "guest", "nic": None}
        rows += [{**base, "ip": ip, "mac": None} for ip in e.get("ips") or []]
        rows += [{**base, "ip": None, "mac": m} for m in e.get("macs") or []]
    net.store(db, "sophos", cfg.key, rows, now)
    have = {a for (a,) in db.query(EpAlert.alert_id).filter(EpAlert.source_key == cfg.key,
                                                             EpAlert.alert_id.in_([a["alertId"] for a in data.get("alerts") or []] or [""]))}
    new = [a for a in data.get("alerts") or [] if a["alertId"] not in have]
    db.bulk_insert_mappings(EpAlert, [{
        "source_key": cfg.key, "alert_id": a["alertId"], "raised_at": _dt(a["raisedAt"]), "severity": a["severity"],
        "category": a.get("category"), "type": a.get("type"), "description": a.get("description"), "endpoint_id": a.get("endpointId"),
        "hostname": a.get("hostname"), "captured_at": now} for a in {a["alertId"]: a for a in new}.values()])
    row = _state(db, cfg)
    row.kind, row.name = cfg.kind, (cfg.name or cfg.key)[:255]
    row.tenants, row.endpoints = data.get("tenants"), len(eps)
    newest = max((_dt(a["raisedAt"]) for a in data.get("alerts") or []), default=None)
    if newest and (row.alert_cursor is None or newest > row.alert_cursor):
        row.alert_cursor = newest
    row.captured_at = row.last_ok_at = now
    row.last_error = row.last_error_at = None
    return row


def _note(db: Session, cfg: EndpointConfig, note: Optional[str]) -> None:
    db.rollback()
    _state(db, cfg).software_note = note[:1000] if note else None
    db.commit()


def _sync_software(db: Session, cfg: EndpointConfig, now: dt.datetime, force: bool = False) -> Optional[Any]:
    """Daily XDR read of installed licensed programs: None = not due. The attempt is stamped before Sophos is called
    (a failing tenant is retried tomorrow, not every poll; `force` = admin sync button skips the 24 h wait); only tenants
    read successfully replace their rows."""
    state = _state(db, cfg)
    if not force and state.software_at and now - state.software_at < SOFTWARE_EVERY:
        return None
    state.software_at = now
    db.commit()                                          # no transaction stays open while Sophos answers
    ages = dict(db.query(EpSoftware.tenant_id, func.min(EpSoftware.captured_at)).filter_by(source_key=cfg.key).group_by(EpSoftware.tenant_id))
    db.rollback()
    data = read_software(cfg, ages)
    rows = 0
    for tid, items in (data.get("tenants") or {}).items():
        db.query(EpSoftware).filter_by(source_key=cfg.key, tenant_id=tid).delete(synchronize_session=False)
        db.bulk_insert_mappings(EpSoftware, [{
            "source_key": cfg.key, "tenant_id": tid, "endpoint_id": x["endpointId"], "hostname": x.get("hostname"),
            "product": x["product"], "name": x.get("name"), "version": x.get("version"), "publisher": x.get("publisher"),
            "captured_at": now} for x in items])
        rows += sum(1 for x in items if x["product"] != "_reported")
    note = "; ".join(data.get("errors") or []) or None
    _state(db, cfg).software_note = note[:1000] if note else None
    db.commit()
    return note or rows


def sync_endpoint(db: Session, cfg: EndpointConfig, force: bool = False) -> Dict[str, Any]:
    from ..collectors.locks import source_lock
    with source_lock("endpoint", cfg.key):
        started = dt.datetime.utcnow()
        since = db.query(EpSourceState.alert_cursor).filter_by(source_key=cfg.key).scalar()
        db.rollback()                                    # no transaction stays open while Sophos answers
        try:
            data = read(cfg, since)
        except Exception as exc:  # noqa: BLE001 — recorded on the source row, then re-raised
            msg = str(exc) if isinstance(exc, EndpointError) else f"Lỗi đọc Sophos Central: {type(exc).__name__}"
            logger.warning("Sophos sync failed for %s: %s", cfg.key, msg)
            try:
                db.rollback()
                row = _state(db, cfg)
                row.last_error, row.last_error_at = msg[:1000], dt.datetime.utcnow()
                db.commit()
            except Exception:  # noqa: BLE001
                db.rollback()
            raise EndpointError(msg) from exc
        now = dt.datetime.utcnow()
        store(db, cfg, data, now)
        db.commit()
        logger.info("Synced Sophos %s: %d endpoints, %d alerts in %.1fs", cfg.key, len(data.get("endpoints") or []),
                    len(data.get("alerts") or []), (now - started).total_seconds())
        try:                                             # XDR trouble never fails the endpoint sync
            software = _sync_software(db, cfg, now, force)
        except Exception as exc:  # noqa: BLE001
            software = str(exc) if isinstance(exc, EndpointError) else f"Lỗi đọc Sophos XDR: {type(exc).__name__}"
            logger.warning("Sophos XDR software read failed for %s: %s", cfg.key, software)
            try:
                _note(db, cfg, software)
            except Exception:  # noqa: BLE001
                db.rollback()
        return {"key": cfg.key, "ok": True, "endpoints": len(data.get("endpoints") or []), "alerts": len(data.get("alerts") or []),
                "software": software}
