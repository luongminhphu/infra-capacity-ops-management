"""Sync one Zabbix source (or its demo): replace the source's hosts in one transaction (first_seen carried over) and record
the result on zbx_source_state. A real source that returns no host keeps the old rows (error). Per-source lock, leader only."""
import datetime as dt
import json
import logging
from typing import Any, Dict

from sqlalchemy.orm import Session

from . import MonitoringConfig, MonitoringError
from .models import ZbxHost, ZbxSourceState

logger = logging.getLogger(__name__)


def read(cfg: MonitoringConfig) -> Dict[str, Any]:
    if cfg.demo:
        from . import demo_generator
        return demo_generator.collect(cfg)
    from . import zabbix
    return zabbix.collect(cfg)


def _state(db: Session, cfg: MonitoringConfig) -> ZbxSourceState:
    row = db.get(ZbxSourceState, cfg.key)
    if row is None:
        row = ZbxSourceState(source_key=cfg.key, name=(cfg.name or cfg.key)[:255])
        db.add(row)
    return row


def store(db: Session, cfg: MonitoringConfig, data: Dict[str, Any], now: dt.datetime) -> ZbxSourceState:
    first = dict(db.query(ZbxHost.hostid, ZbxHost.first_seen).filter(ZbxHost.source_key == cfg.key))
    hosts = {h["hostid"]: h for h in data.get("hosts") or []}
    db.query(ZbxHost).filter_by(source_key=cfg.key).delete(synchronize_session=False)
    db.bulk_insert_mappings(ZbxHost, [{
        "source_key": cfg.key, "hostid": hid, "host": h.get("host"), "name": h.get("name"), "enabled": h["enabled"],
        "maintenance": h["maintenance"], "discovered": h["discovered"], "available": h["available"],
        "groups_json": json.dumps(h["groups"], ensure_ascii=False), "ips_json": json.dumps(h["interfaces"], ensure_ascii=False),
        "serial": h.get("serial"), "mac": h.get("mac"), "first_seen": first.get(hid) or now} for hid, h in hosts.items()])
    row = _state(db, cfg)
    row.name, row.version, row.host_count = (cfg.name or cfg.key)[:255], data.get("version"), len(hosts)
    row.last_ok_at, row.last_error, row.last_error_at = now, None, None
    return row


def sync(db: Session, cfg: MonitoringConfig) -> Dict[str, Any]:
    from ..collectors.locks import source_lock
    with source_lock("monitoring", cfg.key):
        try:
            data = read(cfg)
        except Exception as exc:  # noqa: BLE001 — recorded on the source row, then re-raised
            msg = str(exc) if isinstance(exc, MonitoringError) else f"Lỗi đọc Zabbix: {type(exc).__name__}"
            logger.warning("Zabbix sync failed for %s: %s", cfg.key, msg)
            try:
                db.rollback()
                row = _state(db, cfg)
                row.last_error, row.last_error_at = msg[:1000], dt.datetime.utcnow()
                db.commit()
            except Exception:  # noqa: BLE001
                db.rollback()
            raise MonitoringError(msg) from exc
        store(db, cfg, data, dt.datetime.utcnow())
        db.commit()
        logger.info("Synced Zabbix %s: %d hosts", cfg.key, len(data["hosts"]))
        return {"key": cfg.key, "ok": True, "hosts": len(data["hosts"])}
