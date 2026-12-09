"""Sync one standard-agent source (or its demo): replace the source's agents in one transaction (first_seen carried over) and
record the result on std_agent_source_state. A real source that returns no agent keeps the old rows (error). Per-source lock, leader only."""
import datetime as dt
import json
import logging
from typing import Any, Callable, Dict, Optional

from sqlalchemy.orm import Session

from . import AgentSourceConfig, AgentSourceError
from .models import StdAgentHost, StdAgentSourceState

logger = logging.getLogger(__name__)


def read(cfg: AgentSourceConfig) -> Dict[str, Any]:
    if cfg.demo:
        from . import demo_generator
        return demo_generator.collect(cfg)
    from . import fleet, pmp
    return (pmp if cfg.kind == "pmp" else fleet).collect(cfg)


def _state(db: Session, cfg: AgentSourceConfig) -> StdAgentSourceState:
    row = db.get(StdAgentSourceState, cfg.key)
    if row is None:
        row = StdAgentSourceState(source_key=cfg.key, kind=cfg.kind, name=(cfg.name or cfg.key)[:255])
        db.add(row)
    return row


def store(db: Session, cfg: AgentSourceConfig, data: Dict[str, Any], now: dt.datetime) -> StdAgentSourceState:
    old = {a: (f, m, c) for a, f, m, c in db.query(StdAgentHost.agent_id, StdAgentHost.first_seen, StdAgentHost.match_state,
                                                    StdAgentHost.match_candidates)
           .filter(StdAgentHost.source_key == cfg.key)}        # first_seen and the CI build's last match survive the replace
    agents = {a["agentId"]: a for a in data.get("agents") or []}
    db.query(StdAgentHost).filter_by(source_key=cfg.key, kind=cfg.kind).delete(synchronize_session=False)
    db.bulk_insert_mappings(StdAgentHost, [{
        "source_key": cfg.key, "kind": cfg.kind, "agent_id": aid, "hostname": a.get("hostname"), "fqdn": a.get("fqdn"),
        "ips_json": json.dumps(a["ips"]), "macs_json": json.dumps(a["macs"]), "os": a.get("os"), "version": a.get("version"),
        "status": a["status"], "last_checkin": a.get("lastCheckin"), "first_seen": old.get(aid, (None,))[0] or now,
        "match_state": old.get(aid, (None, None))[1], "match_candidates": old.get(aid, (None, None, None))[2]} for aid, a in agents.items()])
    row = _state(db, cfg)
    row.kind, row.name, row.version, row.agent_count = cfg.kind, (cfg.name or cfg.key)[:255], data.get("version"), len(agents)
    row.last_ok_at, row.last_error, row.last_error_at = now, None, None
    return row


def sync(db: Session, cfg: AgentSourceConfig, reader: Optional[Callable[[AgentSourceConfig], Dict[str, Any]]] = None) -> Dict[str, Any]:
    from ..collectors.locks import source_lock
    with source_lock("std_agents", cfg.key):
        try:
            data = (reader or read)(cfg)
            if not cfg.demo and not data["agents"]:
                raw = data.get("raw") or 0
                raise AgentSourceError(f"Nguồn đọc {raw} bản ghi, không bản ghi nào hợp lệ — kiểm tra phiên bản API; giữ dữ liệu cũ."
                                       if raw else "Nguồn không trả agent nào — kiểm tra quyền của key / token; giữ dữ liệu cũ.")
        except Exception as exc:  # noqa: BLE001 — recorded on the source row, then re-raised
            msg = str(exc) if isinstance(exc, AgentSourceError) else f"Lỗi đọc nguồn agent: {type(exc).__name__}"
            logger.warning("Agent source sync failed for %s: %s", cfg.key, msg)
            try:
                db.rollback()
                row = _state(db, cfg)
                row.last_error, row.last_error_at = msg[:1000], dt.datetime.utcnow()
                db.commit()
            except Exception:  # noqa: BLE001
                db.rollback()
            raise AgentSourceError(msg) from exc
        store(db, cfg, data, dt.datetime.utcnow())
        db.commit()
        logger.info("Synced agent source %s: %d agents", cfg.key, len(data["agents"]))
        return {"key": cfg.key, "ok": True, "agents": len(data["agents"])}


def sync_sdp(db: Session, itsm_cfg) -> Dict[str, Any]:
    """ServiceDesk Plus workstation inventory stored as kind "sdp" under the SDP source's own key."""
    from . import sdp_assets
    cfg = AgentSourceConfig(key=itsm_cfg.key, name=itsm_cfg.name, host=itsm_cfg.host, kind="sdp", demo=itsm_cfg.demo)
    return sync(db, cfg, lambda _c: sdp_assets.collect(itsm_cfg))
