"""Data left by sources that are no longer configured (Cài đặt → Nguồn dữ liệu → Dữ liệu mồ côi).

Deleting a source keeps its history under its key (a source re-added with the same key continues it). Keys
renamed, removed, or used by DEMO runs therefore leave rows behind. `scan` lists, per family, every key that
has rows but no source (UI row — enabled or not — or environment variable); `purge` deletes them in small
chunks so a large history never holds a long lock. Imported data (vcenter_key NULL / "import") is never
an orphan.
"""
import datetime as dt
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy import and_, func
from sqlalchemy.orm import Session

from .config import get_settings
from .models import (
    BackupJob, BackupPolicySnapshot, BackupStorageSnapshot, BackupSyncRun, BackupScopeRule, ClusterAggregate,
    ComplianceFindingSnapshot, DataSource, DatastoreState, HostHealthState, HostPathState, HostSnapshot, MetricPoint, MetricRollup,
    DsTopVm, SnapshotRun, StorageAlertState, StorageArrayState, StorageVolumeState, VcAlarmState, VmDatastoreState, VmOsOverride, VmSnapshot,
    VmSnapshotState,
)
from .contention.models import VmCpuDay
from .correlation.models import NetIface, VnetPortgroup, VnetSwitch
from .endpoint.models import EpAlert, EpEndpoint, EpSoftware, EpSourceState, EpVmMatch, EpVmPin
from .ipam.models import IpamHost, IpamNetwork, IpamSourceState, IpamVlan
from .itsm.models import ItsmRequest, ItsmSourceState
from .monitoring.models import ZbxDevice, ZbxHost, ZbxItemState, ZbxSourceState
from .std_agents.models import StdAgentHost, StdAgentSourceState
from .dsfiles.models import DsFileFinding, DsScanState
from .vlcm.models import VlcmHostState, VlcmSourceState
from .vcaccess.models import VcAccessState, VcPermState
from .vclicense.models import VcLicenseAssign, VcLicenseState
from .flex.models import FlexComponent, FlexNode, FlexSourceState
from .hardware.models import (
    HwAlert, HwComponentHealth, HwDeviceInventory, HwDeviceState, HwDiskState, HwFirmwareState, HwPartState, HwPowerState,
    HwSourceState, HwWarranty,
)

FAMILIES = {"vcenter": "Nền tảng ảo hoá", "netbackup": "Máy chủ backup", "storage": "Storage", "hardware": "Phần cứng (Dell OME)",
            "ipam": "IPAM (GestióIP)", "itsm": "ServiceDesk Plus",
            "endpoint": "Endpoint (Sophos)", "monitoring": "Giám sát (Zabbix)", "std_agents": "Agent tiêu chuẩn",
            "flex": "Flex Appliance"}
KIND_FAMILY = {"vcenter": "vcenter", "proxmox": "vcenter", "nutanix": "vcenter", "netbackup": "netbackup",
               "pure": "storage", "netapp": "storage", "ome": "hardware",
               "gestioip": "ipam", "sdp": "itsm", "sophos": "endpoint", "zabbix": "monitoring",
               "elastic": "std_agents", "pmp": "std_agents", "flex": "flex"}
NOT_A_SOURCE = {None, "", "import"}
CHUNK = 5000

# family → [(label, model, key column[, row filter])], children before parents (FK run_id → snapshot_runs / backup_sync_runs).
# A table shared by several families (net_iface: vCenter and Sophos rows) carries a filter so each family sees only its rows.
TABLES: Dict[str, List[Tuple[Any, ...]]] = {
    "vcenter": [
        ("VM (lịch sử)", VmSnapshot, "vcenter_key"), ("Host (lịch sử)", HostSnapshot, "vcenter_key"),
        ("Cluster (lịch sử)", ClusterAggregate, "vcenter_key"), ("Phát hiện compliance", ComplianceFindingSnapshot, "vcenter_key"),
        ("Lần đồng bộ", SnapshotRun, "vcenter_key"), ("Datastore", DatastoreState, "vcenter_key"), ("VM ↔ datastore", VmDatastoreState, "vcenter_key"), ("VM đứng đầu mỗi datastore", DsTopVm, "vcenter_key"),
        ("Snapshot VM", VmSnapshotState, "vcenter_key"), ("Alarm", VcAlarmState, "vcenter_key"),
        ("Sức khoẻ host", HostHealthState, "vcenter_key"), ("Đường tới LUN", HostPathState, "vcenter_key"), ("Phân loại HĐH sửa tay", VmOsOverride, "vcenter_key"),
        ("Phạm vi backup", BackupScopeRule, "vcenter_key"),
        ("License vSphere", VcLicenseState, "vcenter_key"), ("Gán license vSphere", VcLicenseAssign, "vcenter_key"),
        ("CPU theo ngày", VmCpuDay, "vcenter_key"), ("Quyền vCenter (đọc)", VcAccessState, "vcenter_key"), ("Quyền vCenter", VcPermState, "vcenter_key"),
        ("File datastore mồ côi", DsFileFinding, "vcenter_key"), ("Trạng thái quét datastore", DsScanState, "vcenter_key"),
        ("vLCM (trạng thái đọc)", VlcmSourceState, "vcenter_key"), ("vLCM (tuân thủ image)", VlcmHostState, "vcenter_key"),
        ("Card mạng / IP (đối soát)", NetIface, "source_key", NetIface.source_kind == "vcenter"),
        ("Switch ảo", VnetSwitch, "vcenter_key"), ("Port group / VLAN", VnetPortgroup, "vcenter_key"),
    ],
    "netbackup": [
        ("Job backup", BackupJob, "nbu_key"), ("Policy (lịch sử)", BackupPolicySnapshot, "nbu_key"),
        ("Disk pool (lịch sử)", BackupStorageSnapshot, "nbu_key"), ("Lần đồng bộ", BackupSyncRun, "nbu_key"),
    ],
    "storage": [
        ("Volume / LUN", StorageVolumeState, "source_key"), ("Alert", StorageAlertState, "source_key"),
        ("Mảng", StorageArrayState, "source_key"),
    ],
    "itsm": [("Yêu cầu SDP", ItsmRequest, "source_key"), ("Trạng thái nguồn", ItsmSourceState, "source_key"),
             ("Máy trạm SDP", StdAgentHost, "source_key", StdAgentHost.kind == "sdp"),
             ("Trạng thái kho máy SDP", StdAgentSourceState, "source_key", StdAgentSourceState.kind == "sdp")],
    "endpoint": [("Endpoint (Sophos)", EpEndpoint, "source_key"), ("Alert Sophos", EpAlert, "source_key"), ("Phần mềm (Sophos XDR)", EpSoftware, "source_key"),
                 ("Ghép endpoint ↔ VM", EpVmMatch, "source_key"), ("Ghép tay endpoint ↔ VM", EpVmPin, "source_key"), ("Trạng thái nguồn", EpSourceState, "source_key"),
                 ("Card mạng / IP (đối soát)", NetIface, "source_key", NetIface.source_kind == "sophos")],
    "std_agents": [("Agent (Fleet / PMP)", StdAgentHost, "source_key", StdAgentHost.kind != "sdp"),
                   ("Trạng thái nguồn", StdAgentSourceState, "source_key", StdAgentSourceState.kind != "sdp")],
    "flex": [("Linh kiện Flex", FlexComponent, "source_key"), ("Node Flex", FlexNode, "source_key"),
             ("Trạng thái nguồn", FlexSourceState, "source_key")],
    "monitoring": [("Host Zabbix", ZbxHost, "source_key"), ("Số đo HĐH (Zabbix)", ZbxItemState, "source_key"), ("Thiết bị mạng (Zabbix)", ZbxDevice, "source_key"), ("Trạng thái nguồn", ZbxSourceState, "source_key")],
    "ipam": [
        ("IP (IPAM)", IpamHost, "source_key"), ("Network (IPAM)", IpamNetwork, "source_key"), ("VLAN (IPAM)", IpamVlan, "source_key"),
        ("Trạng thái nguồn", IpamSourceState, "source_key"),
    ],
    "hardware": [
        ("Sức khoẻ linh kiện", HwComponentHealth, "source_key"), ("Ổ đĩa", HwDiskState, "source_key"),
        ("Linh kiện", HwPartState, "source_key"), ("Firmware", HwFirmwareState, "source_key"),
        ("Inventory máy chủ", HwDeviceInventory, "source_key"), ("Bảo hành Dell", HwWarranty, "source_key"),
        ("Alert phần cứng", HwAlert, "source_key"), ("Công suất máy chủ", HwPowerState, "source_key"), ("Máy chủ", HwDeviceState, "source_key"),
        ("Trạng thái nguồn", HwSourceState, "source_key"),
    ],
}
# Time series: family → metric kinds, entity = key (array) or "key:datastore" (prefixed).
METRIC_KIND = {"vcenter": [("datastore", True)], "storage": [("array", False), ("volume", True)], "flex": [("flex", False)]}


def configured(db: Session) -> Dict[str, Set[str]]:
    """Keys of every source known in Settings (UI rows enabled or not, environment variables)."""
    out: Dict[str, Set[str]] = {f: set() for f in FAMILIES}
    for kind, key in db.query(DataSource.kind, DataSource.key):
        if kind in KIND_FAMILY:
            out[KIND_FAMILY[kind]].add(key)
    s = get_settings()
    out["vcenter"] |= {c.key for c in s.env_vcenters()}
    out["netbackup"] |= {c.key for c in s.env_netbackups()}
    out["flex"] |= {c.key for c in s.env_flex()}
    return out


def _metric_filter(model, kind: str, prefixed: bool, key: str):
    ent = model.entity.like(f"{_escape(key)}:%", escape="\\") if prefixed else model.entity == key
    return (model.kind == kind) & ent


def _escape(key: str) -> str:
    return key.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _last_seen(db: Session, family: str, key: str) -> Optional[dt.datetime]:
    if family == "vcenter":
        return db.query(func.max(SnapshotRun.started_at)).filter(SnapshotRun.vcenter_key == key).scalar()
    if family == "netbackup":
        return db.query(func.max(BackupSyncRun.started_at)).filter(BackupSyncRun.nbu_key == key).scalar()
    if family == "itsm":
        return db.query(func.max(ItsmSourceState.captured_at)).filter(ItsmSourceState.source_key == key).scalar()
    if family == "std_agents":
        return db.query(func.max(StdAgentSourceState.last_ok_at)).filter(StdAgentSourceState.source_key == key).scalar()
    if family == "flex":
        return db.query(func.max(FlexSourceState.last_ok_at)).filter(FlexSourceState.source_key == key).scalar()
    if family == "monitoring":
        return db.query(func.max(ZbxSourceState.last_ok_at)).filter(ZbxSourceState.source_key == key).scalar()
    if family == "endpoint":
        return db.query(func.max(EpSourceState.captured_at)).filter(EpSourceState.source_key == key).scalar()
    if family == "ipam":
        return db.query(func.max(IpamSourceState.captured_at)).filter(IpamSourceState.source_key == key).scalar()
    if family == "hardware":
        return db.query(func.max(HwSourceState.captured_at)).filter(HwSourceState.source_key == key).scalar()
    return db.query(func.max(StorageArrayState.captured_at)).filter(StorageArrayState.source_key == key).scalar()


def scan(db: Session) -> List[Dict[str, Any]]:
    known = configured(db)
    found: Dict[Tuple[str, str], Dict[str, int]] = {}
    for family, tables in TABLES.items():
        for label, model, col, *where in tables:
            c = getattr(model, col)
            for key, n in db.query(c, func.count()).filter(*where).group_by(c):
                if key in NOT_A_SOURCE or key in known[family]:
                    continue
                found.setdefault((family, key), {})[label] = found.get((family, key), {}).get(label, 0) + n
    for family, kind, prefixed in ((f, *k) for f, kinds in METRIC_KIND.items() for k in kinds):
        for model in (MetricPoint, MetricRollup):
            for ent, n in db.query(model.entity, func.count()).filter(model.kind == kind).group_by(model.entity):
                key = ent.split(":", 1)[0] if prefixed else ent
                if key in NOT_A_SOURCE or key in known[family]:
                    continue
                d = found.setdefault((family, key), {})
                d["Chuỗi số liệu"] = d.get("Chuỗi số liệu", 0) + n
    out = []
    for (family, key), tables in sorted(found.items()):
        last = _last_seen(db, family, key)
        out.append({"family": family, "familyLabel": FAMILIES[family], "key": key, "rows": sum(tables.values()),
                    "tables": [{"label": k, "rows": v} for k, v in tables.items()],
                    "lastSeen": last.isoformat() + "Z" if last else None})
    return out


def _chunked_delete(db: Session, model, cond) -> int:
    total = 0
    while True:
        ids = [i for (i,) in db.query(model.id).filter(cond).limit(CHUNK)]
        if not ids:
            return total
        total += db.query(model).filter(model.id.in_(ids)).delete(synchronize_session=False)
        db.commit()


def purge(db: Session, family: str, key: str) -> Dict[str, int]:
    """Delete every row of `key` in `family`. Refused while a source with that key is configured."""
    if family not in FAMILIES:
        raise ValueError("Loại nguồn không hợp lệ.")
    if key in NOT_A_SOURCE:
        raise ValueError("Dữ liệu nhập tay không thuộc nguồn nào — không xoá ở đây.")
    if key in configured(db)[family]:
        raise ValueError("Nguồn này vẫn đang được cấu hình — xoá nguồn trước rồi mới dọn dữ liệu.")
    out: Dict[str, int] = {}
    for label, model, col, *where in TABLES[family]:
        cond = and_(getattr(model, col) == key, *where)
        if hasattr(model, "id"):
            n = _chunked_delete(db, model, cond)
        else:
            n = db.query(model).filter(cond).delete(synchronize_session=False)
            db.commit()
        if n:
            out[label] = out.get(label, 0) + n
    for kind, prefixed in METRIC_KIND.get(family, ()):
        for model in (MetricPoint, MetricRollup):
            n = _chunked_delete(db, model, _metric_filter(model, kind, prefixed, key))
            if n:
                out["Chuỗi số liệu"] = out.get("Chuỗi số liệu", 0) + n
    return out
