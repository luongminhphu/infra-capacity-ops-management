"""Latest Zabbix state per source, replaced at each sync. IPs stay in zbx_host.ips_json (no net_iface rows yet)."""
from sqlalchemy import Boolean, Column, DateTime, Float, Index, Integer, String, Text, UniqueConstraint

from ..models import Base, utcnow


class ZbxSourceState(Base):
    __tablename__ = "zbx_source_state"

    source_key = Column(String(64), primary_key=True)
    name = Column(String(255), nullable=False)
    version = Column(String(32))
    host_count = Column(Integer)
    last_ok_at = Column(DateTime)
    last_error = Column(Text)
    last_error_at = Column(DateTime)
    metrics_at = Column(DateTime)         # last item.get round that finished
    trend_at = Column(DateTime)           # last trend.get round that read every item (not cut)
    metrics_note = Column(Text)
    devices_at = Column(DateTime)         # last device item.get round that finished
    devices_note = Column(Text)


class ZbxHost(Base):
    __tablename__ = "zbx_host"
    __table_args__ = (UniqueConstraint("source_key", "hostid", name="uq_zbx_host"), Index("ix_zbx_host_source", "source_key"))

    id = Column(Integer, primary_key=True)
    source_key = Column(String(64), nullable=False)
    hostid = Column(String(32), nullable=False)
    host = Column(String(255))
    name = Column(String(255))
    enabled = Column(Boolean, nullable=False, default=True)
    maintenance = Column(Boolean, nullable=False, default=False)
    discovered = Column(Boolean, nullable=False, default=False)
    available = Column(String(8), nullable=False, default="unknown")      # ok | bad | unknown
    groups_json = Column(Text, nullable=False, default="[]")
    ips_json = Column(Text, nullable=False, default="[]")                 # slim interface list: ip / dns / useip / main / type / available
    serial = Column(String(128))
    mac = Column(String(17))
    first_seen = Column(DateTime, nullable=False, default=utcnow)


class ZbxItemState(Base):
    """OS partition / RAM numbers of one host: latest value (item.get) + 30-day trend summary (trend.get). One row per (host, kind, fs)."""
    __tablename__ = "zbx_item_state"
    __table_args__ = (UniqueConstraint("source_key", "hostid", "kind", "fs", name="uq_zbx_item_state"), Index("ix_zbx_item_state_source", "source_key"))

    id = Column(Integer, primary_key=True)
    source_key = Column(String(64), nullable=False)
    hostid = Column(String(32), nullable=False)
    kind = Column(String(8), nullable=False)                              # fs | mem
    fs = Column(String(255), nullable=False, default="")                  # mount point / drive; "" for mem
    used_pct = Column(Float)
    total_bytes = Column(Float)
    measured_at = Column(DateTime)                                        # lastclock of the pused item; None = no value yet
    peak_pct = Column(Float)
    slope_pct_day = Column(Float)
    trend_days = Column(Integer)
    trend_at = Column(DateTime)


class ZbxDevice(Base):
    """Hardware numbers of one network device host (switch / firewall): parsed from item.get, no raw item values kept."""
    __tablename__ = "zbx_device"
    __table_args__ = (UniqueConstraint("source_key", "hostid", name="uq_zbx_device"), Index("ix_zbx_device_source", "source_key"))

    id = Column(Integer, primary_key=True)
    source_key = Column(String(64), nullable=False)
    hostid = Column(String(32), nullable=False)
    vendor = Column(String(64))
    model = Column(String(255))
    firmware = Column(String(255))
    serials_json = Column(Text, nullable=False, default="[]")             # [{serial, member}]
    components_json = Column(Text, nullable=False, default="[]")          # [{kind psu|fan|temp|cluster, member, name, level, text}]
    ports_json = Column(Text, nullable=False, default="{}")               # {total, up, down, bySpeed}
    level = Column(String(8))                                             # worst component level; None = no sensor read
    unknown_n = Column(Integer, nullable=False, default=0)
    measured_at = Column(DateTime)


from ..shared.stored_text import json_column as _json  # noqa: E402

_json(ZbxHost.groups_json, list, "Nhóm host Zabbix", nullable=False)
_json(ZbxHost.ips_json, list, "Interface host Zabbix", nullable=False)
_json(ZbxDevice.serials_json, list, "Serial thiết bị Zabbix", nullable=False)
_json(ZbxDevice.components_json, list, "Linh kiện thiết bị Zabbix", nullable=False)
_json(ZbxDevice.ports_json, dict, "Cổng thiết bị Zabbix", nullable=False)
