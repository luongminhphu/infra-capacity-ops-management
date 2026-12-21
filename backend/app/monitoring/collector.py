"""Sync one Zabbix source (or its demo): replace the source's hosts in one transaction (first_seen carried over) and record
the result on zbx_source_state. A real source that returns no host keeps the old rows (error). Per-source lock, leader only."""
import datetime as dt
import json
import logging
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from . import MonitoringConfig, MonitoringError
from .devices import is_empty
from .models import ZbxDevice, ZbxHost, ZbxItemState, ZbxSourceState

logger = logging.getLogger(__name__)


def read(cfg: MonitoringConfig) -> Dict[str, Any]:
    if cfg.demo:
        from . import demo_generator
        return demo_generator.collect(cfg)
    from . import zabbix
    return zabbix.collect(cfg)


def read_metrics(cfg: MonitoringConfig, version: str, hosts: List[Dict[str, Any]], want_trend: bool, need_trend) -> Dict[str, Any]:
    if cfg.demo:
        from . import demo_generator
        return demo_generator.collect_metrics(cfg, hosts, want_trend)
    from . import zabbix
    return zabbix.collect_metrics(cfg, zabbix.parse_version(version), [h["hostid"] for h in hosts], want_trend, need_trend)


def read_devices(cfg: MonitoringConfig, version: str, hosts: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    if cfg.demo:
        from . import demo_generator
        return demo_generator.collect_devices(cfg, hosts)
    from . import zabbix
    return zabbix.collect_devices(cfg, zabbix.parse_version(version), [h["hostid"] for h in hosts])


def _utc(epoch):
    return dt.datetime.utcfromtimestamp(epoch) if epoch else None


def store_metrics(db: Session, cfg: MonitoringConfig, hosts: List[Dict[str, Any]], data: Dict[str, Any], old: Dict[tuple, Any],
                  now: dt.datetime) -> int:
    """Replace zbx_item_state of the source (item.get reads every enabled host or fails, so nothing partial). A row whose trend
    was not read this round (not due / cut by the budget) keeps its old peak / slope / days. Returns hosts without a matching item."""
    rows: Dict[tuple, Dict[str, Any]] = {}
    for it in data["items"]:
        r = rows.setdefault((it["hostid"], it["kind"], it["fs"]), {"itemid": None})
        if it["metric"] == "pused":
            r.update(itemid=it["itemid"], used_pct=it["value"], measured_at=_utc(it["measuredAt"]))
        else:
            r["total_bytes"] = it["value"]
    out = []
    for (hostid, kind, fs), r in rows.items():
        trend = data["trends"].get(r["itemid"])
        o = old.get((hostid, kind, fs))
        if trend is not None:
            fields = {"peak_pct": trend["peakPct"], "slope_pct_day": trend["slopePctDay"], "trend_days": trend["trendDays"], "trend_at": now}
        elif o is not None:
            fields = {"peak_pct": o.peak_pct, "slope_pct_day": o.slope_pct_day, "trend_days": o.trend_days, "trend_at": o.trend_at}
        else:
            fields = {}
        out.append({"source_key": cfg.key, "hostid": hostid, "kind": kind, "fs": fs, "used_pct": r.get("used_pct"),
                    "total_bytes": r.get("total_bytes"), "measured_at": r.get("measured_at"), **fields})
    db.query(ZbxItemState).filter_by(source_key=cfg.key).delete(synchronize_session=False)
    db.bulk_insert_mappings(ZbxItemState, out)
    return len({h["hostid"] for h in hosts} - {k[0] for k in rows})


def _sync_metrics(db: Session, cfg: MonitoringConfig, data_hosts: Dict[str, Any], now: dt.datetime) -> None:
    """Items + (daily) trend of the enabled hosts, after the hosts are committed: any failure only lands in metrics_note."""
    from ..config import get_settings
    row = _state(db, cfg)
    try:
        enabled = [h for h in data_hosts["hosts"] if h["enabled"]]
        old = {(r.hostid, r.kind, r.fs): r for r in db.query(ZbxItemState).filter_by(source_key=cfg.key)}
        fresh = now - dt.timedelta(hours=get_settings().zabbix_trend_hours)
        want = row.trend_at is None or row.trend_at < fresh

        def stale(it):                                    # trend still to read: never read, or older than the interval
            o = old.get((it["hostid"], it["kind"], it["fs"]))
            return o is None or o.trend_at is None or o.trend_at < fresh

        data = read_metrics(cfg, data_hosts.get("version"), enabled, want, stale)
        missing = store_metrics(db, cfg, enabled, data, old, now)
        notes = [f"{missing} host không có item phân vùng / RAM khớp khoá chuẩn."] if missing else []
        if data.get("trendError"):
            notes.append(f"Không đọc được trend ({data['cut']} item chưa đọc): {data['trendError']}")
        elif data["cut"]:
            notes.append(f"Trend cắt: còn {data['cut']} item chưa đọc.")
        row.metrics_at, row.metrics_note = now, " ".join(notes) or None
        if want and not data["cut"]:
            row.trend_at = now
        db.commit()
    except Exception as exc:  # noqa: BLE001 — host sync stays ok, old numbers stay
        db.rollback()
        msg = str(exc) if isinstance(exc, MonitoringError) else f"Lỗi đọc số đo Zabbix: {type(exc).__name__}"
        logger.warning("Zabbix metrics failed for %s: %s", cfg.key, msg)
        try:
            _state(db, cfg).metrics_note = f"Không đọc được số đo: {msg}"[:1000]
            db.commit()
        except Exception:  # noqa: BLE001 — the hosts are already committed
            db.rollback()


def _sync_devices(db: Session, cfg: MonitoringConfig, data_hosts: Dict[str, Any], now: dt.datetime) -> None:
    """Hardware items of the enabled hosts in cfg.device_groups, after the hosts are committed: replaces zbx_device of the source;
    any failure keeps the old rows and only lands in devices_note."""
    row = _state(db, cfg)
    try:
        wanted = {g.strip().lower() for g in cfg.device_groups if g.strip()}
        hosts = [h for h in data_hosts["hosts"] if h["enabled"] and wanted & {g.lower() for g in h["groups"]}]
        if not wanted:
            db.query(ZbxDevice).filter_by(source_key=cfg.key).delete(synchronize_session=False)
            row.devices_at = row.devices_note = None
            db.commit()
            return
        if not hosts:                                  # a typo in the group name must not wipe good rows
            row.devices_note = f"Không host nào thuộc nhóm thiết bị đã khai: {', '.join(cfg.device_groups)[:200]}."
            db.commit()
            return
        parsed = read_devices(cfg, data_hosts.get("version"), hosts)
        old = {r.hostid: r for r in db.query(ZbxDevice).filter_by(source_key=cfg.key)}
        out = []
        for hid, d in parsed.items():
            o = old.get(hid)
            # Identity items report on the heartbeat (lastclock 0 in between): keep the last known value when this round lacks it.
            keep_ports = o is not None and not d["ports"]["total"] and json.loads(o.ports_json or "{}").get("total")
            out.append({
                "source_key": cfg.key, "hostid": hid, "vendor": d["vendor"] or (o and o.vendor), "model": d["model"] or (o and o.model),
                "firmware": d["firmware"] or (o and o.firmware),
                "serials_json": o.serials_json if o is not None and not d["serials"] else json.dumps(d["serials"], ensure_ascii=False),
                "components_json": json.dumps(d["components"], ensure_ascii=False),
                "ports_json": o.ports_json if keep_ports else json.dumps(d["ports"]),
                "level": d["level"], "unknown_n": d["unknownN"], "measured_at": _utc(d["measuredAt"])})
        db.query(ZbxDevice).filter_by(source_key=cfg.key).delete(synchronize_session=False)
        db.bulk_insert_mappings(ZbxDevice, out)
        empty, unknown = sum(is_empty(d) for d in parsed.values()), sum(d["unknownN"] for d in parsed.values())
        notes = ([f"{empty} host thiết bị không có item nào khớp khoá chuẩn."] if empty else []) + \
                ([f"{unknown} trạng thái cảm biến có chữ lạ, chưa tính mức."] if unknown else [])
        row.devices_at, row.devices_note = now, " ".join(notes) or None
        db.commit()
    except Exception as exc:  # noqa: BLE001 — host sync stays ok, old rows stay
        db.rollback()
        msg = str(exc) if isinstance(exc, MonitoringError) else f"Lỗi đọc thiết bị Zabbix: {type(exc).__name__}"
        logger.warning("Zabbix devices failed for %s: %s", cfg.key, msg)
        try:
            _state(db, cfg).devices_note = f"Không đọc được thiết bị: {msg}"[:1000]
            db.commit()
        except Exception:  # noqa: BLE001 — the hosts are already committed
            db.rollback()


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
        now = dt.datetime.utcnow()
        store(db, cfg, data, now)
        db.commit()
        _sync_metrics(db, cfg, data, now)
        _sync_devices(db, cfg, data, now)
        logger.info("Synced Zabbix %s: %d hosts", cfg.key, len(data["hosts"]))
        return {"key": cfg.key, "ok": True, "hosts": len(data["hosts"])}
