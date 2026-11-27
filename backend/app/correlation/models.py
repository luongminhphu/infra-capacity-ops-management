"""Tables of the correlation layer. All derived from the sources' stored state except serial_alias (typed by an admin)
and the decisions on findings (ignore / resolve)."""
from sqlalchemy import CheckConstraint, Column, DateTime, Index, Integer, String

from ..models import Base, utcnow
from ..shared.schema import in_check as _in

NET_SOURCES = ("vcenter", "sophos")
NET_OWNERS = ("vm", "host", "endpoint")
NET_ROLES = ("guest", "mgmt", "vmotion", "vsan", "other")


class NetIface(Base):
    """Current NICs / IPs reported by one source, replaced at each successful sync of that source (a failed source keeps
    its rows). source_kind "vcenter" covers every hypervisor platform (vCenter / Proxmox / Nutanix keys)."""
    __tablename__ = "net_iface"
    __table_args__ = (CheckConstraint(_in("source_kind", NET_SOURCES), name="ck_net_iface_source"),
                      CheckConstraint(_in("owner_kind", NET_OWNERS), name="ck_net_iface_owner"),
                      CheckConstraint(_in("role", NET_ROLES), name="ck_net_iface_role"),
                      Index("ix_net_iface_source", "source_kind", "source_key"))

    id = Column(Integer, primary_key=True)
    source_kind = Column(String(16), nullable=False)
    source_key = Column(String(64), nullable=False)
    owner_kind = Column(String(16), nullable=False)
    owner_ref = Column(String(255), nullable=False)       # VM instanceUuid (else name) / host name / Sophos endpoint id
    owner_name = Column(String(255))
    role = Column(String(12), nullable=False)
    nic = Column(String(64))
    ip = Column(String(64), index=True)                   # shared/identity.ip_for_identity
    mac = Column(String(17), index=True)                  # shared/identity.norm_mac
    captured_at = Column(DateTime, nullable=False, default=utcnow)
