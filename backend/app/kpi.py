"""KPI điều hành 12 tháng (Trang chủ → KPI 12 tháng).

Point-in-time ratios are recorded once per Vietnam day at the leader (job "kpi", metrics kind "kpi", entity "all") because
the sources keep only the current state; MTTA / MTTR come from the event store (events.stats) and SLA from the incidents
(events.sla.report per month), both already historical. Nothing here recomputes a module: each value is that module's
own number."""
import datetime as dt
import json
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from . import metrics
from .timeutil import vn_day_start

METRICS = {   # key → (label, unit, higher is better)
    "backupCoveragePct": ("VM đang bật có backup", "%", True),
    "ownerCoveragePct": ("VM đang bật thuộc hệ thống có owner", "%", True),
    "sophosCoveragePct": ("VM đang bật có agent Sophos", "%", True),
    "completePct": ("Thiết bị đủ 3 mảnh (chạy + sổ + bảo hành)", "%", True),
    "xcheckOpen": ("Phát hiện đối soát đang mở", "", False),
    "incidentsOpen": ("Sự cố đang mở", "", False),
    "reclaimSaving": ("Tiền có thể thu hồi / tháng", "đ", False),
}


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
          if json.loads(a or "{}").get("powerOn")}
    sophos = {cid for cid, a in db.query(Ci.id, Ci.attrs).filter(Ci.type == "vm", Ci.status == "active", Ci.attrs.like('%"sophos"%'))
              if json.loads(a or "{}").get("sophos")}
    backed = {f for (f,) in db.query(CiLink.from_ci).filter(CiLink.relation == "protected_by")}
    owned = {c for (c,) in db.query(SystemMember.ci_id).join(System, System.id == SystemMember.system_id)
             .filter(System.owner_email.isnot(None), System.owner_email != "")}
    try:
        from .showback import reclaim
        saving = reclaim.report(db)["total"]["saving"]
    except Exception:  # noqa: BLE001 — showback prices not set yet: the KPI is simply missing
        saving = None
    return {"backupCoveragePct": _pct(len(on & backed), len(on)), "ownerCoveragePct": _pct(len(on & owned), len(on)),
            "sophosCoveragePct": _pct(len(on & sophos), len(on)) if get_settings().endpoint() else None,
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
    vn = now + dt.timedelta(hours=7)
    out, y, m = [], vn.year, vn.month
    for _ in range(n):
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return out[::-1]


def history(db: Session, osc=None, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """{months, current, series: {key: [value per month — last recorded point of the month]}, mtta, mttr, slaOnTargetPct}."""
    from .events import service as events
    from .events import sla
    now = now or dt.datetime.utcnow()
    months = _months(now)
    since = dt.datetime.strptime(months[0] + "-01", "%Y-%m-%d") - dt.timedelta(hours=7)
    series = {}
    for key in METRICS:
        pts = metrics.series(db, "kpi", ["all"], key, since, now).get("all", [])
        last: Dict[str, float] = {}
        for t, v in pts:
            last[(t + dt.timedelta(hours=7)).strftime("%Y-%m")] = round(v, 1)
        series[key] = [last.get(m) for m in months]
    st = {r["key"]: r for r in events.stats(db, 12, osc, now)["byMonth"]}
    on_target = []
    for m in months:
        try:
            rep = sla.report(db, m)
        except Exception:  # noqa: BLE001 — month outside the event retention: no SLA
            on_target.append(None)
            continue
        on_target.append(_pct(sum(1 for r in rep["items"] if r["availability"] >= r["target"]), len(rep["items"])))
    return {"months": months, "labels": {k: {"label": v[0], "unit": v[1], "higherIsBetter": v[2]} for k, v in METRICS.items()},
            "current": compute(db), "series": series,
            "mttaMin": [(st.get(m) or {}).get("mttaMin") for m in months], "mttrMin": [(st.get(m) or {}).get("mttrMin") for m in months],
            "incidents": [(st.get(m) or {}).get("incidents") or 0 for m in months], "slaOnTargetPct": on_target}
