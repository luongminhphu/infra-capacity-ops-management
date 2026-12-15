"""vLCM image compliance (R5): store the last scan result of every cluster host, read every EVERY at the leader (read-only)."""
import datetime as dt
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..cmdb.registry import chunks
from ..config import get_settings
from ..timeutil import parse_iso_utc
from .models import VlcmHostState, VlcmSourceState

EVERY = dt.timedelta(hours=6)
KEEP = dt.timedelta(hours=48)

# camelCase key of a vlcm.read host dict -> column of VlcmHostState
_COLS = {"status": "status", "impact": "impact", "baseStatus": "base_status", "baseCur": "base_cur", "baseTgt": "base_tgt",
         "addonStatus": "addon_status", "addonCur": "addon_cur", "addonTgt": "addon_tgt", "hspStatus": "hsp_status",
         "hspCur": "hsp_cur", "hspTgt": "hsp_tgt", "compBad": "comp_bad", "commit": "commit"}


def _fit(col: str, v: Any) -> Any:
    """Cut a string to its column width (PostgreSQL refuses longer values; a future enum or a long commit id must not fail the round)."""
    n = getattr(VlcmHostState.__table__.c[col].type, "length", None)
    return v[:n] if n and isinstance(v, str) else v


def maybe_read(db: Session, cfg, now: Optional[dt.datetime] = None) -> bool:
    """Read one VMware vCenter when the last read is older than EVERY. Commits before the network call; the caller commits the result."""
    from ..vcenter import demo_generator, vlcm
    now = now or dt.datetime.utcnow()
    last = db.query(VlcmSourceState.read_at).filter(VlcmSourceState.vcenter_key == cfg.key).scalar()
    if last is not None and now - last < EVERY:
        return False
    prefer = [m for (m,) in db.query(VlcmHostState.cluster_moid).filter(VlcmHostState.vcenter_key == cfg.key)
              .group_by(VlcmHostState.cluster_moid).order_by(func.min(VlcmHostState.captured_at))]
    db.commit()  # release the transaction before the network read
    store(db, cfg.key, demo_generator.collect_vlcm(cfg) if cfg.demo else vlcm.read(cfg, prefer), now)
    return True


def store(db: Session, vc: str, data: Dict[str, Any], now: dt.datetime) -> None:
    """Upsert the read state and replace host rows per cluster (see R5 D-R5-2)."""
    from .. import data_access
    from ..models import HostSnapshot
    status, clusters = data.get("status") or "error", data.get("clusters") or []
    count = lambda r: sum(1 for c in clusters if c["result"] == r)  # noqa: E731
    seen = {h["host"] for c in clusters for h in c["hosts"]}
    run = data_access.latest_run_for_key(db, vc, source="live") if status == "ok" and seen else None
    inv = {h for (h,) in db.query(HostSnapshot.host).filter(HostSnapshot.run_id == run.id)} if run else set()
    st = db.query(VlcmSourceState).filter(VlcmSourceState.vcenter_key == vc).first() or VlcmSourceState(vcenter_key=vc)
    st.status, st.error, st.read_at = status, (data.get("error") or None), now
    st.clusters, st.no_result, st.denied, st.failed, st.cut = len(clusters), count("noResult"), count("denied"), count("error"), count("cut")
    st.incompatible = sum(1 for c in clusters for h in c["hosts"] if h.get("status") == "INCOMPATIBLE")
    st.unmatched = len(seen - inv) if inv else 0   # no inventory yet → nothing to compare with
    db.add(st)
    db.flush()
    if status != "ok":
        return
    moids = {c["moid"] for c in clusters}
    drop = {c["moid"] for c in clusters if c["result"] in ("ok", "noResult")}
    if moids:   # an empty cluster list (missing System.Read, odd answer) never wipes the stored rows; they age out after KEEP
        drop |= {m for (m,) in db.query(VlcmHostState.cluster_moid).filter(VlcmHostState.vcenter_key == vc).distinct()} - moids
    names, rows = set(), []
    for c in clusters:
        if c["result"] != "ok":
            continue
        for h in c["hosts"]:
            if h["host"] in names:
                continue
            names.add(h["host"])
            rows.append({"vcenter_key": vc, "host": _fit("host", h["host"]), "cluster": _fit("cluster", c["name"] or ""), "cluster_moid": c["moid"], "captured_at": now,
                         "scan_time": parse_iso_utc(h.get("scanTime")), **{col: _fit(col, h.get(k)) for k, col in _COLS.items()}})
    if drop:
        db.query(VlcmHostState).filter(VlcmHostState.vcenter_key == vc, VlcmHostState.cluster_moid.in_(drop)).delete(synchronize_session=False)
    for part in chunks(sorted(names)):   # a host moved from a cluster that was not re-read this time (unique vCenter + host)
        db.query(VlcmHostState).filter(VlcmHostState.vcenter_key == vc, VlcmHostState.host.in_(part)).delete(synchronize_session=False)
    if rows:
        db.bulk_insert_mappings(VlcmHostState, rows)


def rows(db: Session, vcenter_keys: Optional[List[str]] = None, now: Optional[dt.datetime] = None) -> Dict[Tuple[str, str], Dict[str, Any]]:
    """(vCenter key, host) → camelCase row, only rows captured within KEEP."""
    q = db.query(VlcmHostState).filter(VlcmHostState.captured_at >= (now or dt.datetime.utcnow()) - KEEP)
    if vcenter_keys is not None:
        q = q.filter(VlcmHostState.vcenter_key.in_(vcenter_keys))
    return {(r.vcenter_key, r.host): {**{k: getattr(r, col) for k, col in _COLS.items()}, "host": r.host, "cluster": r.cluster,
                                      "scanTime": r.scan_time} for r in q}


def note(db: Session, vcenter_keys: Optional[List[str]], stale: int = 0) -> Optional[str]:
    """One Vietnamese line about what vLCM could not tell, per vCenter; None when there is nothing to say or no state.
    `stale` = hosts whose image drift was dropped because their build moved since the last scan (rollout preview)."""
    q = db.query(VlcmSourceState)
    if vcenter_keys is not None:
        q = q.filter(VlcmSourceState.vcenter_key.in_(vcenter_keys))
    names = {c.key: c.name for c in get_settings().vcenters()}
    parts = []
    for s in q.order_by(VlcmSourceState.vcenter_key):
        if s.status == "noPermission":
            what = ["chưa có quyền Image Privileges → Read"]
        elif s.status == "error":
            what = ["đọc lỗi"]
        else:
            what = []
            if s.clusters == 0:
                what.append("danh sách cluster rỗng (kiểm quyền System.Read)")
            for n, text in ((s.no_result, "{} cluster chưa có kết quả kiểm tra (dùng baseline hoặc chưa chạy Check compliance)"),
                            (s.denied, "{} cluster thiếu quyền"), (s.failed + s.cut, "{} cluster đọc lỗi / bị cắt"),
                            (s.incompatible, "{} host không áp được image (incompatible) — xử lý image trước"),
                            (s.unmatched, "{} host vLCM không khớp tên host kiểm kê")):
                if n:
                    what.append(text.format(n))
        if what:
            parts.append(f"{names.get(s.vcenter_key) or s.vcenter_key}: " + "; ".join(what))
    if stale:
        parts.append(f"{stale} host có kết quả kiểm tra cũ hơn build hiện tại, không đưa vào kế hoạch — chạy lại Check compliance")
    return "vLCM — " + " | ".join(parts) if parts else None
