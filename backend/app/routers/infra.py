"""Infrastructure health pages (Giai đoạn 1) and operations alert rules (Cài đặt → Cảnh báo)."""
import json
from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from ..timeutil import iso_z
from .. import alert_rules, anomaly, inbox, infra
from ..database import get_db
from ..downloads import attachment, stamp
from ..models import AuditLog, User
from ..owners.service import attach_system
from ..scope import OwnerScope, Scope, in_vm_scope, owner_scope_query
from ..security import get_current_user, require_admin, client_ip

router = APIRouter(prefix="/api", tags=["infra"])


def _scope(vcenter: Optional[str], clusters: Optional[str], hosts: Optional[str]) -> Scope:
    return Scope.from_query(vcenter or "all", clusters, hosts)


@router.get("/infra/summary", summary="Tổng quan sức khoẻ hạ tầng theo phạm vi")
def summary(vcenter: Optional[str] = "all", clusters: Optional[str] = None, hosts: Optional[str] = None,
            user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return infra.summary(db, _scope(vcenter, clusters, hosts))


@router.get("/infra/datastores", summary="Danh sách datastore và mức đầy")
def datastores(vcenter: Optional[str] = "all", clusters: Optional[str] = None, hosts: Optional[str] = None,
               user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return infra.datastores(db, _scope(vcenter, clusters, hosts))


@router.get("/infra/datastores/{vcenter_key}/{ds_key}/history", summary="Lịch sử dung lượng một datastore")
def datastore_history(vcenter_key: str, ds_key: str, days: int = 30, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db, scope="function")):
    return infra.datastore_history(db, vcenter_key, ds_key, days)


@router.get("/infra/storage", summary="Danh sách mảng lưu trữ và mức dùng")
def storage(user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return infra.storage(db)


@router.post("/infra/storage/sync", summary="Đọc lại mọi mảng lưu trữ ngay")
def storage_sync(user: User = Depends(require_admin)):
    """Read every storage array now (read-only), like the scheduler round does."""
    from ..collectors.scheduler import sync_storages
    from ..config import get_settings
    return {"results": sync_storages(get_settings())}


@router.get("/infra/storage/{source_key}/history", summary="Lịch sử dung lượng một mảng lưu trữ")
def storage_history(source_key: str, days: int = 30, user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    import datetime as dt
    from .. import metrics
    now = dt.datetime.utcnow()
    since = now - dt.timedelta(days=max(1, min(days, 1095)))
    out = {}
    for m in ("usedGB", "capacityGB", "latencyReadMs", "latencyWriteMs", "iops"):
        out[m] = [[iso_z(t), round(v, 2)] for t, v in metrics.series(db, "array", [source_key], m, since, now)[source_key]]
    return out


@router.get("/infra/storage/{source_key}/vms", summary="VM và hệ thống có dữ liệu trên một mảng hoặc volume")
def storage_vms(source_key: str, volume: Optional[str] = None, container: Optional[str] = None,
                user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """Not filtered by owner: a volume is shared, and its impact is what is asked for (like Kiểm tra trước thay đổi)."""
    from ..access import can_open
    from ..storage import chain
    out = chain.affected(db, source_key, container, volume, with_systems=can_open(user, "owners"))
    if out is None:
        raise HTTPException(404, "Không có mảng hoặc volume này trong lần đọc mới nhất.")
    return out


@router.get("/infra/storage/{source_key}/volume-history", summary="Lịch sử tải và độ trễ một volume, VM đứng đầu lúc chậm")
def storage_volume_history(source_key: str, volume: str, container: Optional[str] = None, days: int = Query(7, ge=1, le=30),
                           user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from ..storage import chain
    out = chain.volume_history(db, source_key, container, volume, days)
    if out is None:
        raise HTTPException(404, "Không có volume này trong lần đọc mới nhất.")
    return out


@router.get("/infra/storage/path", summary="Sơ đồ đường đi storage: hệ thống → VM → datastore → mảng")
def storage_path(vcenter: Optional[str] = "all", array: Optional[str] = None, vm: Optional[str] = None, vc: Optional[str] = None, system: Optional[int] = None,
                 osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """The VMs with a slow disk and where each is slow. vm + vc or system: every path of that VM / system. An array or a VM is shown whole, whatever
    the owner filter (like the array's VM list and the VM card)."""
    from .. import data_access
    from ..access import can_open
    from ..storage import chain
    owners = can_open(user, "owners")
    if system is not None:
        if not owners:
            raise HTTPException(403, "Vai trò của bạn không xem được Hệ thống & Owner.")
        osc = OwnerScope(systems=[str(system)])
    vms = inventory = data_access.get_latest_combined(db, None)[1]
    if vm:
        vms = [v for v in vms if v["vm"] == vm and (v.get("vcenterKey") or "") == (vc or "")]
    elif not array:
        vms = osc.filter_vms(db, [v for v in vms if system is not None or vcenter in (None, "", "all") or v.get("vcenterKey") == vcenter])
    out = chain.path_map(db, vms, inventory, array=array or None, everything=bool(vm) or system is not None, with_systems=owners)
    if out is None:
        raise HTTPException(404, "Không có mảng này trong lần đọc mới nhất.")
    return out


@router.get("/infra/snapshots", summary="Danh sách snapshot VM")
def snapshots(vcenter: Optional[str] = "all", clusters: Optional[str] = None, hosts: Optional[str] = None,
              osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return attach_system(db, osc.filter_vms(db, infra.snapshots(db, _scope(vcenter, clusters, hosts))))


@router.get("/infra/guest-disks", summary="Ổ đĩa trong HĐH sắp đầy (số đo Zabbix)")
def guest_disks(vcenter: Optional[str] = "all", clusters: Optional[str] = None, hosts: Optional[str] = None,
                osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return attach_system(db, osc.filter_vms(db, infra.guest_disks(db, _scope(vcenter, clusters, hosts))))


@router.get("/infra/alarms", summary="Danh sách alarm vCenter")
def alarms(vcenter: Optional[str] = "all", clusters: Optional[str] = None, hosts: Optional[str] = None,
           osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    rows = infra.alarms(db, _scope(vcenter, clusters, hosts))
    r = osc.resolve(db)
    if r is None:
        return rows
    # owner filter: VM alarms of the VMs in scope only (host / cluster alarms are not owned by a system)
    return [a for a in rows if a["entityType"] == "vm" and in_vm_scope(r, {"vcenterKey": a["vcenterKey"], "vm": a["entity"]})]


def _scope_label(db: Session, sc: Scope, osc: OwnerScope) -> str:
    parts = []
    if sc.vcenter:
        parts.append(f"vCenter {sc.vcenter}")
    if sc.clusters:
        parts.append("cluster " + ", ".join(sc.clusters[:5]) + (f" và {len(sc.clusters) - 5} khác" if len(sc.clusters) > 5 else ""))
    if sc.hosts:
        parts.append(f"{len(sc.hosts)} host")
    label = osc.describe(db) if osc.active else ""
    return " · ".join(parts + ([label] if label else []))


@router.get("/infra/report.pdf", summary="Tải PDF báo cáo sức khoẻ hạ tầng")
def infra_report_pdf(vcenter: Optional[str] = "all", clusters: Optional[str] = None, hosts: Optional[str] = None,
                     osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """Sức khoẻ hạ tầng (PDF): datastore, mảng lưu trữ, snapshot VM, alarm, sức khoẻ host — the rows of the pages."""
    from .. import report_infra
    sc = _scope(vcenter, clusters, hosts)
    data = report_infra.build_pdf(infra.report_data(db, sc, osc), user.display_name or user.username, _scope_label(db, sc, osc))
    return attachment(data, f"suc-khoe-ha-tang-{stamp()}.pdf")


@router.get("/infra/report.xlsx", summary="Tải Excel báo cáo sức khoẻ hạ tầng")
def infra_report_xlsx(vcenter: Optional[str] = "all", clusters: Optional[str] = None, hosts: Optional[str] = None,
                      osc: OwnerScope = Depends(owner_scope_query), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    from .. import excel_infra
    sc = _scope(vcenter, clusters, hosts)
    data = excel_infra.build_xlsx(infra.report_data(db, sc, osc), _scope_label(db, sc, osc))
    return attachment(data, f"suc-khoe-ha-tang-{stamp()}.xlsx")


@router.get("/infra/health", summary="Sức khoẻ phần cứng các host")
def health(vcenter: Optional[str] = "all", clusters: Optional[str] = None, hosts: Optional[str] = None,
           user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return infra.host_health(db, _scope(vcenter, clusters, hosts))


# ---------------------------------------------------------------- alert rules (admin)
def _ops_channels(db: Session):
    from ..ops_alerts import OPS_KINDS
    from ..spend.models import SpendNotifyChannel
    return (db.query(SpendNotifyChannel).filter(SpendNotifyChannel.kind.in_(OPS_KINDS), SpendNotifyChannel.ops_alerts.is_(True))
            .order_by(SpendNotifyChannel.name).all())


@router.get("/settings/alerts", summary="Đọc quy tắc cảnh báo vận hành")
def get_alert_rules(user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    return alert_rules.out(db, _ops_channels(db))


@router.put("/settings/alerts", summary="Lưu quy tắc cảnh báo vận hành")
def put_alert_rules(request: Request, body: Dict[str, Any] = Body(...), user: User = Depends(require_admin),
                    db: Session = Depends(get_db, scope="function")):
    before = alert_rules.out(db, [])
    try:
        alert_rules.save(db, body, [str(c.id) for c in _ops_channels(db)])
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    db.flush()
    after = alert_rules.out(db, [])
    db.add(AuditLog(username=user.username, action="settings.alerts", client_ip=client_ip(request),
                    detail=json.dumps({"before": {"rules": before["rules"], "quiet": before["quiet"]},
                                       "after": {"rules": after["rules"], "quiet": after["quiet"]}}, ensure_ascii=False)))
    db.commit()
    return alert_rules.out(db, _ops_channels(db))


@router.get("/settings/anomaly", summary="Đọc độ nhạy phát hiện bất thường và số cảnh báo thử")
def get_anomaly_settings(user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    return anomaly.report(db)


@router.put("/settings/anomaly", summary="Lưu độ nhạy phát hiện bất thường và quét lại")
def put_anomaly_settings(request: Request, sensitivity: str = Body(..., embed=True), user: User = Depends(require_admin),
                         db: Session = Depends(get_db, scope="function")):
    before = anomaly.sensitivity(db)
    try:
        anomaly.save(db, sensitivity)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    db.add(AuditLog(username=user.username, action="settings.anomaly", client_ip=client_ip(request),
                    detail=json.dumps({"before": before, "after": sensitivity})))
    db.commit()
    anomaly.rescan()
    inbox.invalidate()
    return anomaly.report(db)
