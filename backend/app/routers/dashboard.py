import datetime as dt
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from .. import capacity, data_access, history
from ..config import get_settings
from ..database import get_db
from ..models import User
from ..security import get_current_user
from ..shared.fastjson import FastJSON
from ..timeutil import to_vn_date

from ..scope import OwnerScope, owner_scope_query, scope_keys as _scope_keys, split_csv as _split_csv

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/trend", summary="Chuỗi CPU / RAM toàn tổ chức theo ngày và dự báo đầy")
def trend_history(
    days: int = Query(default=90, ge=1, le=365),
    db: Session = Depends(get_db, scope="function"),
    user: User = Depends(get_current_user),
):
    """Org-wide daily used-vs-total CPU/RAM series from persisted
    ClusterAggregate history, plus a simple linear-regression forecast of days
    until capacity saturation. This is the one thing the frontend cannot
    reconstruct from a single 'latest snapshot' fetch — everything else in the
    Executive view is computed client-side from /api/data/latest, reusing the
    same calculation functions as the Technical view."""
    since = dt.datetime.utcnow() - dt.timedelta(days=days)
    # Same rule as history.get_resource_history (audit DAT-03): only successful runs, and for each
    # (VN day, vCenter, cluster) only the LAST snapshot of that day — several polls a day (schedule,
    # manual sync, import) must not be summed, or the totals scale with the number of polls.
    daily = {}
    for row in history.daily_latest(db, since):
        day_key = to_vn_date(row.captured_at).isoformat()  # bucket by VN calendar day, not UTC
        d = daily.setdefault(day_key, {"date": day_key, "usedVcpu": 0.0, "usedRamGB": 0.0, "totalLogicalCores": 0.0, "totalRamGB": 0.0})
        d["usedVcpu"] += row.used_vcpu or 0
        d["usedRamGB"] += row.used_ram_gb or 0
        d["totalLogicalCores"] += row.total_logical_cores or 0
        d["totalRamGB"] += row.total_ram_gb or 0
    trend = sorted(daily.values(), key=lambda d: d["date"])

    forecast = _forecast_capacity(trend)
    return {"trend": trend, "forecast": forecast}


def _linreg(xs: List[float], ys: List[float]):
    n = len(xs)
    if n < 2:
        return None
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    denom = sum((x - mean_x) ** 2 for x in xs)
    if denom == 0:
        return None
    slope = sum((xs[i] - mean_x) * (ys[i] - mean_y) for i in range(n)) / denom
    intercept = mean_y - slope * mean_x
    return slope, intercept


def _forecast_capacity(trend: List[dict]) -> dict:
    """Directional, transparent linear-regression forecast — NOT a precision
    capacity model. Projects days-to-100% physical capacity from the recent
    used/total trend so Executive view can flag "needs investment soon"."""
    if len(trend) < 3:
        return {"available": False, "reason": "Chưa đủ dữ liệu lịch sử (cần tối thiểu 3 điểm dữ liệu) để dự báo xu hướng."}

    xs = list(range(len(trend)))
    cpu_pct_series = [
        (t["usedVcpu"] / t["totalLogicalCores"] * 100) if t["totalLogicalCores"] else None
        for t in trend
    ]
    ram_pct_series = [
        (t["usedRamGB"] / t["totalRamGB"] * 100) if t["totalRamGB"] else None
        for t in trend
    ]

    result = {"available": True, "cpu": None, "ram": None}
    for label, series in (("cpu", cpu_pct_series), ("ram", ram_pct_series)):
        pts = [(x, y) for x, y in zip(xs, series) if y is not None]
        if len(pts) < 3:
            continue
        reg = _linreg([p[0] for p in pts], [p[1] for p in pts])
        if not reg:
            continue
        slope, _intercept = reg
        current_pct = pts[-1][1]
        if slope <= 0.0001:
            result[label] = {
                "slopePerSample": round(slope, 4), "currentPct": round(current_pct, 1), "daysTo100Pct": None,
                "insight": "Xu hướng sử dụng ổn định hoặc giảm — chưa cần bổ sung năng lực trong ngắn hạn.",
            }
            continue
        days_per_sample = _days_span(trend)
        samples_to_100 = (100 - current_pct) / slope
        days_to_100 = samples_to_100 * days_per_sample if samples_to_100 > 0 else None
        result[label] = {
            "slopePerSample": round(slope, 4), "currentPct": round(current_pct, 1),
            "daysTo100Pct": round(days_to_100, 0) if days_to_100 else None,
            "insight": (
                f"Với tốc độ tăng trưởng hiện tại, {label.upper()} dự kiến chạm ngưỡng 100% công suất vật lý sau khoảng {int(days_to_100)} ngày — nên đưa vào kế hoạch đầu tư/mở rộng."
                if days_to_100 and days_to_100 > 0 else
                "Tốc độ tăng trưởng chưa đủ rõ ràng để đưa ra mốc thời gian dự báo cụ thể."
            ),
        }
    return result


def _days_span(trend: List[dict]) -> float:
    if len(trend) < 2:
        return 1.0
    d0 = dt.date.fromisoformat(trend[0]["date"])
    d1 = dt.date.fromisoformat(trend[-1]["date"])
    span_days = max(1, (d1 - d0).days)
    return span_days / max(1, len(trend) - 1)






@router.get("/history", summary="Lịch sử tài nguyên theo vCenter hoặc cluster")
def resource_history(
    vcenter: Optional[str] = Query(default="all"),
    months: int = Query(default=12, description="Look-back window: 3, 6 or 12 months"),
    group: str = Query(default="cluster", pattern="^(vcenter|cluster)$"),
    clusters: Optional[str] = Query(default=None, description="Comma-separated cluster names to include (omit = every cluster)"),
    db: Session = Depends(get_db, scope="function"),
    user: User = Depends(get_current_user),
):
    """CPU/RAM change over time per cluster (default — one cluster = one
    project team) or per vCenter, from snapshot history (daily, latest run
    per day). Percentages use the current overcommit policy so they line up
    with the rest of the dashboard."""
    policy = data_access.get_effective_policy(db, get_settings())
    data = history.get_resource_history(db, _scope_keys(vcenter), months, group, policy, clusters=_split_csv(clusters))
    # Same plain-language reading as the PDF section so web and report agree.
    from .. import report_pdf
    data["insights"] = []
    if data.get("available"):
        lost = 0
        if report_pdf.history_days(data) >= report_pdf.HISTORY_MIN_DAYS:      # a shorter span gives no forecast, so nothing to qualify
            hosts, vms, _ = data_access.get_latest_combined(db, _scope_keys(vcenter))
            names = _split_csv(clusters)
            if names:
                hosts = [h for h in hosts if h.get("cluster") in names]
            lost = capacity.n1_lost(capacity.evaluate_ha_headroom(hosts, vms, policy))
        data["insights"] = report_pdf._history_insights(data, lost)
    return data


@router.get("/vm-changes", summary="Biến động số VM theo tháng")
def vm_changes(
    vcenter: Optional[str] = Query(default="all"),
    months: int = Query(default=12),
    clusters: Optional[str] = Query(default=None, description="Comma-separated cluster names to include (omit = every cluster)"),
    hosts: Optional[str] = Query(default=None, description="Comma-separated host names to include (omit = every host)"),
    db: Session = Depends(get_db, scope="function"),
    user: User = Depends(get_current_user),
):
    """VMs added / removed per cluster between the first and the latest
    snapshot inside the look-back window (optionally limited to the given
    clusters and/or hosts)."""
    return history.get_vm_changes(db, _scope_keys(vcenter), months, clusters=_split_csv(clusters), hosts=_split_csv(hosts))


@router.get("/executive", summary="Số liệu tổng quan cho dashboard Điều hành")
def executive_overview(
    vcenter: Optional[str] = Query(default="all", description="Page vCenter filter ('all', a key or 'import')"),
    storage: Optional[str] = Query(default=None, description="Same as /api/reports/brief?storage="),
    months: int = Query(default=12, description="History look-back window: 3, 6 or 12 months"),
    group: str = Query(default="cluster", pattern="^(vcenter|cluster)$"),
    days: int = Query(default=90, ge=1, le=365, description="Trend window, as /api/dashboard/trend?days="),
    osc: OwnerScope = Depends(owner_scope_query),
    db: Session = Depends(get_db, scope="function"),
    user: User = Depends(get_current_user),
):
    """Everything the Executive page loads, in one request (audit API-02). Each piece is
    produced by the function behind the endpoint the page called before, with the same
    parameters, so the numbers are identical:
      trend      = /api/dashboard/trend?days=
      byVcenter  = /api/data/latest?group_by_vcenter=true -> byVcenter (flat hosts/vms dropped)
      brief      = /api/reports/brief?vcenter=&storage=  ('import' scope reads as 'all', as the page did)
      history    = /api/dashboard/history?vcenter=&months=&group=
      vmChanges  = /api/dashboard/vm-changes?vcenter=&months="""
    from . import reports
    vcenter = vcenter or "all"
    brief_scope = "all" if vcenter == "import" else vcenter
    by_vc = data_access.get_latest_grouped(db, include_import=True).get("byVcenter", {})
    if osc.active:                      # owner filter: per-vCenter KPIs and the brief on the VMs in scope (trend / history stay global)
        for part in by_vc.values():
            part["hosts"], part["vms"] = osc.filter_rows(db, part.get("hosts") or [], part.get("vms") or [])
    out = {
        "trend": trend_history(days=days, db=db, user=user),
        "byVcenter": by_vc,
        "brief": reports.management_brief(vcenter=brief_scope, storage=storage, osc=osc, db=db, user=user),
        "history": resource_history(vcenter=vcenter, months=months, group=group, clusters=None, db=db, user=user),
        "vmChanges": vm_changes(vcenter=vcenter, months=months, clusters=None, hosts=None, db=db, user=user),
    }
    if osc.active:                      # the unfiltered response keeps its exact shape
        out["ownerScope"] = osc.describe(db)
    return FastJSON(out)
