"""Backup report as a service: the one entry point every module uses (page, Trang chủ / hộp việc,
thẻ VM, AI phân tích lỗi, Hỏi ICO) instead of importing the router."""
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from .. import data_access
from ..models import AppSetting, BackupScheduleRule, BackupScopeRule
from . import analysis


def _keys(server: Optional[str]) -> Optional[List[str]]:
    return None if not server or server == "all" else [server]


def thresholds(db: Session) -> analysis.BackupThresholds:
    overrides = {r.key: r.value for r in db.query(AppSetting).filter(AppSetting.key.like("backup_%")).all()}
    return analysis.thresholds_from(overrides)


def _vms(db: Session):
    _, vms, _ = data_access.get_latest_combined(db, include_import=True)
    return vms


def scope_rules(db: Session) -> List[Dict[str, Any]]:
    return [{"vcenterKey": r.vcenter_key, "cluster": r.cluster, "host": r.host}
            for r in db.query(BackupScopeRule).order_by(BackupScopeRule.vcenter_key, BackupScopeRule.cluster, BackupScopeRule.host).all()]


def _csv_days(v: Optional[str]) -> List[int]:
    return [int(x) for x in (v or "").split(",") if x.strip().isdigit()]


def schedule_rules(db: Session) -> List[Dict[str, Any]]:
    return [{"id": r.id, "system": r.system, "policyPatterns": r.policy_patterns or "", "fullDays": _csv_days(r.full_days),
             "incrDays": _csv_days(r.incr_days), "startTime": r.start_time, "endTime": r.end_time,
             "retentionDays": r.retention_days, "enabled": bool(r.enabled), "note": r.note}
            for r in db.query(BackupScheduleRule).order_by(BackupScheduleRule.system).all()]


def _client_ips(rep: Dict[str, Any], vms: list) -> None:
    """IP of the VM behind each backup client / failed job (same matching as coverage: VM name, guest hostname, IP)."""
    from .client import client_key
    ips: Dict[str, str] = {}
    for v in vms:
        ip = v.get("ipAddress")
        if not ip:
            continue
        for k in (client_key(v.get("vm")), client_key(v.get("guestHostname")), ip):
            if k:
                ips.setdefault(k, ip)
    for c in rep.get("clients") or []:
        c.setdefault("ip", ips.get(c.get("key")) or ips.get(client_key(c.get("client"))))
    for j in rep.get("failedJobs") or []:
        j.setdefault("ip", ips.get(client_key(j.get("client"))))


def build_summary(db: Session, server: Optional[str], days: int, check_feature: bool = False, osc=None) -> Dict[str, Any]:
    """Full backup report for a server ("all" = every server) over `days`. check_feature: answer 404
    when the Backup module is switched off (callers outside the gated router).
    osc (scope.OwnerScope): coverage counts only the VMs of the selected systems / owners, and the client list keeps
    the clients matching those VMs (name, guest hostname or IP — the coverage rule); job KPIs stay server-wide."""
    if check_feature:
        from ..features import ensure_feature
        ensure_feature(db, "backup")
    vms = _vms(db)
    if osc is not None and osc.active:
        vms = osc.filter_vms(db, vms)
    from ..dr import service as dr
    th = thresholds(db)
    rep = analysis.build_report(db, keys=_keys(server), days=days, th=th, vms=vms, scope=scope_rules(db),
                                schedules=schedule_rules(db), client_rpo=dr.client_rpo(db, th.rpo_by_criticality))
    _client_ips(rep, vms)
    if osc is not None and osc.active:
        from .client import client_key
        keys = {k for v in vms for k in (client_key(v.get("vm")), client_key(v.get("guestHostname")), v.get("ipAddress")) if k}
        rep["clients"] = [c for c in rep.get("clients") or [] if c.get("key") in keys]
        rep["ownerScope"] = osc.describe(db)
    return rep


