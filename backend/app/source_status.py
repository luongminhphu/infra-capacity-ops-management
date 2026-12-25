"""Connection status of every configured data source (top bar + Cài đặt → Nguồn dữ liệu), from the last real sync:

  ok     — the last attempt worked and its data is fresh (within STALE_FACTOR × the poll interval, at least 3 h);
  error  — the last attempt failed (its message, written for operators, never a secret);
  stale  — the last good sync is older than that (scheduler stopped, source skipped / busy for a long time);
  never  — no sync yet (a source added since the last round: Đồng bộ ngay reads it at once).

Families: virtualisation (vCenter / Proxmox VE / Nutanix — snapshot_runs), backup (NetBackup — backup_sync_runs), flex (Flex Appliance — flex_source_state),
storage (Pure / NetApp — storage_array_states), hardware (Dell OME — hw_source_state). Reads the database only.
"""
import datetime as dt
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session

from .shared import neterr

FAMILIES = {"virtualization": "Ảo hoá", "backup": "Backup", "flex": "Flex Appliance", "storage": "Storage", "hardware": "Dell OME", "ipam": "IPAM", "itsm": "ServiceDesk", "endpoint": "Endpoint (Sophos)", "monitoring": "Giám sát (Zabbix)", "std_agents": "Agent tiêu chuẩn"}
KIND_LABELS = {"vcenter": "vCenter", "proxmox": "Proxmox VE", "nutanix": "Nutanix", "netbackup": "NetBackup",
               "pure": "Pure FlashArray", "netapp": "NetApp ONTAP", "ome": "Dell OME", "gestioip": "GestióIP", "sdp": "ServiceDesk Plus", "sophos": "Sophos Central", "zabbix": "Zabbix", "elastic": "Elastic Fleet (HSOC)", "pmp": "Patch Manager Plus", "flex": "Flex Appliance"}
STATE_TEXT = {"ok": "Kết nối tốt", "error": "Lỗi kết nối", "stale": "Dữ liệu cũ", "never": "Chưa đồng bộ"}
STATE_LEVEL = {"ok": "ok", "error": "crit", "stale": "warn", "never": "na"}
STALE_FACTOR = 3
MIN_STALE = dt.timedelta(hours=3)


def _iso(v: Optional[dt.datetime]) -> Optional[str]:
    return v.isoformat() + "Z" if v else None


def state_of(last_ok: Optional[dt.datetime], last_error: Optional[dt.datetime], now: dt.datetime,
             stale_after: dt.timedelta) -> str:
    """Pure: state from the last good and the last failed sync times."""
    if last_error is not None and (last_ok is None or last_error >= last_ok):
        return "error"
    if last_ok is None:
        return "never"
    return "stale" if now - last_ok > stale_after else "ok"


def stale_after() -> dt.timedelta:
    from .config import get_settings
    return max(MIN_STALE, dt.timedelta(minutes=STALE_FACTOR * max(1, int(get_settings().poll_interval_minutes))))


def _runs(db: Session, model, key_col, keys: List[str]) -> Dict[str, Dict[str, Any]]:
    """key → {lastOk, lastError, error, lastSync} from a runs table (status ok | error), three grouped queries."""
    out: Dict[str, Dict[str, Any]] = {k: {"lastOk": None, "lastError": None, "error": None, "lastSync": None} for k in keys}
    if not keys:
        return out
    col = getattr(model, key_col)
    when = func.coalesce(model.finished_at, model.started_at)
    for k, at in db.query(col, func.max(when)).filter(col.in_(keys), model.status == "ok").group_by(col):
        out[k]["lastOk"] = at
    last_err = dict(db.query(col, func.max(model.id)).filter(col.in_(keys), model.status != "ok").group_by(col).all())
    if last_err:
        for r in db.query(model).filter(model.id.in_(list(last_err.values()))):
            k = getattr(r, key_col)
            out[k]["lastError"] = r.finished_at or r.started_at
            out[k]["error"] = (r.error_message or "Đồng bộ thất bại.")[:500]
    for d in out.values():
        d["lastSync"] = max([x for x in (d["lastOk"], d["lastError"]) if x is not None], default=None)
    return out


def _states(db: Session, model, keys: List[str]) -> Dict[str, Dict[str, Any]]:
    """key → status from a per-source state row (last_ok_at / last_error / last_error_at)."""
    out: Dict[str, Dict[str, Any]] = {k: {"lastOk": None, "lastError": None, "error": None, "lastSync": None} for k in keys}
    for r in db.query(model).filter(model.source_key.in_(keys or [""])):
        d = out[r.source_key]
        d["lastOk"], d["lastError"] = r.last_ok_at, r.last_error_at if r.last_error else None
        d["error"] = (r.last_error or "")[:500] or None
        d["lastSync"] = max([x for x in (d["lastOk"], d["lastError"]) if x is not None], default=None)
    return out


def configured() -> List[Tuple[str, str, Any]]:
    """(family, kind, config) of every source that is polled (environment + enabled UI rows)."""
    from .config import get_settings
    s = get_settings()
    out: List[Tuple[str, str, Any]] = []
    for c in s.vcenters():
        out.append(("virtualization", {"vmware": "vcenter"}.get(getattr(c, "platform", "vmware"), getattr(c, "platform", "vcenter")), c))
    out += [("backup", "netbackup", c) for c in s.netbackups()]
    out += [("flex", "flex", c) for c in s.flex()]
    out += [("storage", c.vendor, c) for c in s.storages()]
    out += [("hardware", getattr(c, "kind", "ome"), c) for c in s.hardware()]
    out += [("ipam", getattr(c, "kind", "gestioip"), c) for c in s.ipam()]
    out += [("itsm", getattr(c, "kind", "sdp"), c) for c in s.itsm()]
    out += [("endpoint", getattr(c, "kind", "sophos"), c) for c in s.endpoint()]
    out += [("monitoring", getattr(c, "kind", "zabbix"), c) for c in s.monitoring()]
    out += [("std_agents", c.kind, c) for c in s.std_agents()]
    return out


def status_all(db: Session, now: Optional[dt.datetime] = None, families: Optional[Set[str]] = None) -> List[Dict[str, Any]]:
    """Status of every configured source; `families` keeps only those families and reads only their run tables."""
    from .endpoint.models import EpSourceState
    from .flex.models import FlexSourceState
    from .hardware.models import HwSourceState
    from .ipam.models import IpamSourceState
    from .itsm.models import ItsmSourceState
    from .monitoring.models import ZbxSourceState
    from .std_agents.models import StdAgentSourceState
    from .models import BackupSyncRun, SnapshotRun, StorageArrayState
    now = now or dt.datetime.utcnow()
    srcs = [x for x in configured() if families is None or x[0] in families]
    keys = lambda fam: [c.key for f, _, c in srcs if f == fam]  # noqa: E731
    readers = {"virtualization": lambda k: _runs(db, SnapshotRun, "vcenter_key", k),
               "backup": lambda k: _runs(db, BackupSyncRun, "nbu_key", k),
               "flex": lambda k: _states(db, FlexSourceState, k),
               "storage": lambda k: _states(db, StorageArrayState, k),
               "hardware": lambda k: _states(db, HwSourceState, k),
               "ipam": lambda k: _states(db, IpamSourceState, k),
               "itsm": lambda k: _states(db, ItsmSourceState, k),
               "endpoint": lambda k: _states(db, EpSourceState, k),
               "monitoring": lambda k: _states(db, ZbxSourceState, k),
               "std_agents": lambda k: _states(db, StdAgentSourceState, k)}
    data = {fam: read(keys(fam)) for fam, read in readers.items() if families is None or fam in families}
    limit = stale_after()
    out = []
    for fam, kind, c in srcs:
        d = data[fam].get(c.key) or {}
        st = state_of(d.get("lastOk"), d.get("lastError"), now, limit)
        err = d.get("error") if st == "error" else None
        out.append({"family": fam, "familyLabel": FAMILIES[fam], "kind": kind, "kindLabel": KIND_LABELS.get(kind, kind),
                    "key": c.key, "name": c.name or c.key, "demo": bool(getattr(c, "demo", False)), "state": st,
                    "stateText": STATE_TEXT[st], "level": STATE_LEVEL[st], "lastSyncAt": _iso(d.get("lastSync")),
                    "lastOkAt": _iso(d.get("lastOk")), "lastErrorAt": _iso(d.get("lastError")),
                    "error": neterr.explain(err) or err, "errorDetail": err})
    return out


def visible(items: List[Dict[str, Any]], user) -> List[Dict[str, Any]]:
    """The sources whose data the user's role can open."""
    from .access import can_open
    from .access.routes import FAMILY_AREA
    return [i for i in items if can_open(user, FAMILY_AREA.get(i["family"], "settings"))]


def summary(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Per family: total, ok, worst state (error > stale > never > ok) — the top bar chips."""
    rank = {"error": 0, "stale": 1, "never": 2, "ok": 3}
    fams = []
    for fam, label in FAMILIES.items():
        rows = [i for i in items if i["family"] == fam]
        if not rows:
            continue
        worst = min((i["state"] for i in rows), key=lambda s: rank[s])
        fams.append({"family": fam, "label": label, "total": len(rows), "ok": sum(1 for i in rows if i["state"] == "ok"),
                     "state": worst, "level": STATE_LEVEL[worst]})
    worst = min((i["state"] for i in items), key=lambda s: rank[s]) if items else "never"
    return {"total": len(items), "ok": sum(1 for i in items if i["state"] == "ok"), "state": worst,
            "level": STATE_LEVEL[worst], "families": fams}
