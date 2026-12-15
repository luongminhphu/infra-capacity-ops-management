"""Sync one Flex source (or its demo). Replaced per NODE (NB-F4): a node that read fine gets its components replaced
(state_since kept while the level is unchanged), a node that failed keeps its old components and records the error, a node
gone from /v1/nodes is deleted. Per-source lock, leader only; log lines carry exception type names only."""
import datetime as dt
import json
import logging
from typing import Any, Dict

from sqlalchemy.orm import Session

from .. import metrics
from ..timeutil import to_iso_utc
from . import FlexConfig, FlexError
from .models import FlexComponent, FlexNode, FlexSourceState
from .parse import UNREADABLE_NOTE, _key, parse_hardware

logger = logging.getLogger(__name__)


def read(cfg: FlexConfig) -> Dict[str, Any]:
    if cfg.demo:
        from . import demo_generator
        return demo_generator.collect(cfg)
    from . import client
    return client.collect(cfg)


def _since(prev, level: str, now: dt.datetime):
    """state_since of a component: unknown (None) when first seen already failing (it may have failed long before we looked);
    kept while it stays failing (bad <-> crit); `now` when it turns failing or recovers."""
    if prev is None:
        return now if level == "ok" else None
    old_level, old_since = prev
    if (old_level == "ok") != (level == "ok"):
        return now
    return old_since or (now if level == "ok" else None)


def store(db: Session, cfg: FlexConfig, data: Dict[str, Any], now: dt.datetime) -> FlexSourceState:
    key = cfg.key
    nodes = {n["name"]: n for n in data.get("nodes") or []}
    old = {n.name: n for n in db.query(FlexNode).filter_by(source_key=key)}
    since: Dict[str, Dict[tuple, tuple]] = {}              # node -> component key -> (level, state_since), one read for the source
    for c in db.query(FlexComponent).filter_by(source_key=key):
        since.setdefault(c.node, {})[(c.enclosure_kind, c.enclosure_id, c.type, c.comp_id)] = (c.level, c.state_since)
    gone = set(old) - set(nodes)
    for name in gone:
        db.delete(old[name])
    replaced, rows = set(), []
    for name, n in nodes.items():
        row = old.get(name) or FlexNode(source_key=key, name=name)
        db.add(row)
        row.serial, row.version = n.get("serial"), n.get("version")
        row.firmware, row.bios, row.ipmi_ip = n.get("firmware"), n.get("bios"), n.get("ipmiIp")
        row.ip = n.get("ip")
        row.polled_at, row.note, row.error = now, n.get("note"), (n.get("error") or None)
        row.hw_error_code, row.hw_error_message, row.hw_last_failed = (
            n.get("hwErrorCode"), n.get("hwErrorMessage"), n.get("hwLastFailed"))
        if n.get("services") is not None:              # None = keep the previous read
            row.services_json = json.dumps(n["services"], ensure_ascii=False, default=to_iso_utc)
        if n.get("error") or n.get("hardware") is None:
            row.last_responded = n.get("lastResponded") or row.last_responded
            continue                                   # unreadable: keep the previous components and cache times
        hw = parse_hardware(n["hardware"], n.get("faults"))
        if hw["components"] is None:                   # grid document without any enclosure key: keep what we had
            row.note = UNREADABLE_NOTE
            continue
        row.last_cached, row.last_responded = hw["lastCached"], hw["lastResponded"]
        replaced.add(name)
        prev = since.get(name, {})
        rows += [{
            "source_key": key, "node": name, "enclosure_kind": c["enclosureKind"], "enclosure_id": c["enclosureId"],
            "type": c["type"], "comp_id": c["id"], "state": c["state"], "status": c["status"],
            "level": c["level"], "props_json": json.dumps(c["props"], ensure_ascii=False),
            "state_since": _since(prev.get(_key(c)), c["level"], now)} for c in hw["components"]]
    if gone | replaced:
        db.query(FlexComponent).filter(FlexComponent.source_key == key, FlexComponent.node.in_(gone | replaced)).delete(synchronize_session=False)
    db.bulk_insert_mappings(FlexComponent, rows)
    st = db.get(FlexSourceState, key) or FlexSourceState(source_key=key)
    db.add(st)
    st.last_ok_at, st.last_error, st.last_error_at = now, None, None
    st.token_expires_at, st.note = data.get("tokenExpiresAt"), data.get("note")
    if data.get("storage") is not None:                # a failed /v3/storage read keeps the previous capacity
        st.storage_json = json.dumps(data["storage"], ensure_ascii=False)
    if data.get("instances") is not None:              # a failed /v3/instances read keeps the previous instances
        st.instances_json = json.dumps(data["instances"], ensure_ascii=False)
    return st


def sync(db: Session, cfg: FlexConfig) -> Dict[str, Any]:
    from ..collectors.locks import source_lock
    with source_lock("flex", cfg.key):
        try:
            data = read(cfg)
        except Exception as exc:  # noqa: BLE001 — recorded on the source row, then re-raised
            msg = str(exc) if isinstance(exc, FlexError) else f"Lỗi đọc Flex: {type(exc).__name__}"
            logger.warning("Flex sync failed for %s: %s", cfg.key, type(exc).__name__)
            try:
                db.rollback()
                st = db.get(FlexSourceState, cfg.key) or FlexSourceState(source_key=cfg.key)
                db.add(st)
                st.last_error, st.last_error_at = msg[:1000], dt.datetime.utcnow()
                db.commit()
            except Exception:  # noqa: BLE001
                db.rollback()
            raise FlexError(msg) from exc
        store(db, cfg, data, dt.datetime.utcnow())
        s = data.get("storage") or {}
        metrics.record(db, "flex", [(cfg.key, m, s.get(m)) for m in ("capacity", "allocated", "available")])
        db.commit()
        logger.info("Synced Flex %s: %d nodes", cfg.key, len(data["nodes"]))
        return {"key": cfg.key, "ok": True, "nodes": len(data["nodes"])}
