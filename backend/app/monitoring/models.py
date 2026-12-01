"""Latest Zabbix state per source, replaced at each sync. IPs stay in zbx_host.ips_json (no net_iface rows yet)."""
from sqlalchemy import Boolean, Column, DateTime, Index, Integer, String, Text, UniqueConstraint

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


from ..shared.stored_text import json_column as _json  # noqa: E402

_json(ZbxHost.groups_json, list, "Nhóm host Zabbix", nullable=False)
_json(ZbxHost.ips_json, list, "Interface host Zabbix", nullable=False)
