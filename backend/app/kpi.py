"""KPI điều hành 12 tháng (Trang chủ → KPI 12 tháng).

Point-in-time ratios are recorded once per Vietnam day at the leader (job "kpi", metrics kind "kpi", entity "all") because
the sources keep only the current state; MTTA / MTTR come from the event store (events.stats) and SLA from the incidents
(events.sla.report per month), both already historical. Nothing here recomputes a module: each value is that module's
own number."""
import datetime as dt
import logging
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from . import metrics
from .cmdb.query import parse_attrs
from .timeutil import to_vn_date, vn_day_start, vn_to_utc

METRICS = {   # key → (label, unit, higher is better)
    "backupCoveragePct": ("VM đang bật có backup", "%", True),
    "ownerCoveragePct": ("VM đang bật thuộc hệ thống có owner", "%", True),
    "sophosCoveragePct": ("VM đang bật có agent Sophos", "%", True),
    "completePct": ("Thiết bị đủ 3 mảnh (chạy + sổ + bảo hành)", "%", True),
    "patchedPct": ("Host / vCenter đã vá hết VMSA", "%", True),
    "firmwarePct": ("Linh kiện Dell có firmware đạt baseline", "%", True),
    "xcheckOpen": ("Phát hiện đối soát đang mở", "", False),
    "incidentsOpen": ("Sự cố đang mở", "", False),
    "reclaimSaving": ("Tiền có thể thu hồi / tháng", "đ", False),
}


log = logging.getLogger(__name__)


def _safe(db: Session, key: str, fn) -> Optional[float]:
    sp = db.begin_nested()           # a failed statement must not abort the transaction on PostgreSQL
    try:
        v = fn()
        sp.commit()
        return v
    except Exception as exc:  # noqa: BLE001 — one module failing must not lose the whole day's point
        sp.rollback()
        log.warning("kpi value %s skipped: %s", key, exc, exc_info=True)
        return None


def _firmware_pct(db: Session) -> Optional[float]:
    """Firmware components at their baseline: configured OME sources only; no baseline (NULL) and "unknown" are left out,
    like the Dell server page (only upgrade / downgrade count as behind)."""
    from .hardware.models import HwFirmwareState as F
    from .hardware.service import _keys
    n = dict(db.query(F.compliance, func.count(F.id)).filter(F.source_key.in_(_keys() or [""]), F.compliance.in_(("ok", "upgrade", "downgrade")))
             .group_by(F.compliance).all())
    return _pct(n.get("ok", 0), sum(n.values()))


def _pct(n: int, d: int) -> Optional[float]:
    return round(n * 100 / d, 1) if d else None


def compute(db: Session) -> Dict[str, Optional[float]]:
    from .cmdb.models import Ci, CiLink
    from .config import get_settings
    from .correlation import service as xc
    from .correlation.models import XcheckFinding
    from .events.models import OpsIncident
    from .owners.models import System, SystemMember
    on = {cid for cid, a in db.query(Ci.id, Ci.attrs).filter(Ci.type == "vm", Ci.status == "active")
          if parse_attrs(a).get("powerOn")}
    sophos = {cid for cid, a in db.query(Ci.id, Ci.attrs).filter(Ci.type == "vm", Ci.status == "active", Ci.attrs.like('%"sophos"%'))
              if parse_attrs(a).get("sophos")}
    backed = {f for (f,) in db.query(CiLink.from_ci).filter(CiLink.relation == "protected_by")}
    owned = {c for (c,) in db.query(SystemMember.ci_id).join(System, System.id == SystemMember.system_id)
             .filter(System.owner_email.isnot(None), System.owner_email != "")}
    from .showback import reclaim
    rc = reclaim.report(db)
    saving = None if rc["pricesMissing"] else rc["total"]["saving"]           # no showback prices yet: no KPI
    from .lifecycle import service as lifecycle
    return {"backupCoveragePct": _pct(len(on & backed), len(on)), "ownerCoveragePct": _pct(len(on & owned), len(on)),
            "sophosCoveragePct": _pct(len(on & sophos), len(on)) if get_settings().endpoint() else None,
            "patchedPct": _safe(db, "patchedPct", lambda: lifecycle.report(db)["summary"]["patchedPct"]), "firmwarePct": _safe(db, "firmwarePct", lambda: _firmware_pct(db)),
            "completePct": xc.devices(db, True)["kpi"]["completePct"],
            "xcheckOpen": db.query(func.count(XcheckFinding.id)).filter(XcheckFinding.state == "open", XcheckFinding.level != "info").scalar(),
            "incidentsOpen": db.query(func.count(OpsIncident.id)).filter(OpsIncident.status != "resolved").scalar(),
            "reclaimSaving": saving}


def maybe_record(now: Optional[dt.datetime] = None) -> Optional[Dict[str, int]]:
    """Leader job: one point per KPI and Vietnam day; None = already recorded today."""
    from .database import SessionLocal
    from .models import MetricPoint
    now = now or dt.datetime.utcnow()
    with SessionLocal() as db:
        if db.query(func.count(MetricPoint.id)).filter(MetricPoint.kind == "kpi", MetricPoint.at >= vn_day_start(now)).scalar():
            return None
        pts = [("all", k, v) for k, v in compute(db).items() if v is not None]
        metrics.record(db, "kpi", pts, now)
        db.commit()
        return {"points": len(pts)}


def _months(now: dt.datetime, n: int = 12) -> List[str]:
    """The last n Vietnam months, oldest first ('YYYY-MM')."""
    d = to_vn_date(now).replace(day=1)
    out = []
    for _ in range(n):
        out.append(f"{d:%Y-%m}")
        d = (d - dt.timedelta(days=1)).replace(day=1)
    return out[::-1]


def history(db: Session, osc=None, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """{months, current, series: {key: [last recorded point of each month]}, mtta, mttr, slaOnTargetPct}. "current" is the
    latest recorded point (the leader records one a day) — the page never recomputes the modules."""
    from .events import changes, sla
    from .events import service as events
    now = now or dt.datetime.utcnow()
    months = _months(now)
    since = vn_to_utc(dt.date.fromisoformat(months[0] + "-01"))
    series, current = {}, {}
    for key in METRICS:
        last: Dict[str, float] = {}
        pts = metrics.series(db, "kpi", ["all"], key, since, now).get("all", [])
        for t, v in pts:
            last[f"{to_vn_date(t):%Y-%m}"] = round(v, 1)
        series[key] = [last.get(m) for m in months]
        current[key] = round(pts[-1][1], 1) if pts else None
    cf = {r["month"]: r for r in changes.failure_stats(db, 12, osc, now)["byMonth"]}
    st = {r["key"]: r for r in events.stats(db, 12, osc, now)["byMonth"]}
    return {"months": months, "labels": {k: {"label": v[0], "unit": v[1], "higherIsBetter": v[2]} for k, v in METRICS.items()},
            "current": current, "series": series,
            "mttaMin": [(st.get(m) or {}).get("mttaMin") for m in months], "mttrMin": [(st.get(m) or {}).get("mttrMin") for m in months],
            "incidents": [(st.get(m) or {}).get("incidents") or 0 for m in months],
            "slaOnTargetPct": sla.on_target_by_month(db, months),
            "changes": [cf[m]["changes"] for m in months], "changeFailPct": [cf[m]["pct"] for m in months]}
