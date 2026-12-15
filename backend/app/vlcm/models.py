"""Tables of the vLCM image compliance read (R5): read state per vCenter + last scan result per host."""
from sqlalchemy import CheckConstraint, Column, DateTime, Index, Integer, String, UniqueConstraint

from ..models import Base
from ..shared.schema import in_check as _in

STATUSES = ("ok", "noPermission", "error")


class VlcmSourceState(Base):
    __tablename__ = "vlcm_source_state"
    __table_args__ = (CheckConstraint(_in("status", STATUSES), name="ck_vlcm_source_status"),)

    id = Column(Integer, primary_key=True)
    vcenter_key = Column(String(64), nullable=False, unique=True)
    status = Column(String(16), nullable=False)
    error = Column(String(300))
    clusters = Column(Integer, nullable=False, default=0)
    no_result = Column(Integer, nullable=False, default=0)
    denied = Column(Integer, nullable=False, default=0)
    failed = Column(Integer, nullable=False, default=0)
    cut = Column(Integer, nullable=False, default=0)
    unmatched = Column(Integer, nullable=False, default=0)
    incompatible = Column(Integer, nullable=False, default=0)
    read_at = Column(DateTime, nullable=False)


class VlcmHostState(Base):
    """Replaced per cluster when its compliance result was read; kept (until 48 h old) when the read failed."""
    __tablename__ = "vlcm_host_state"
    __table_args__ = (UniqueConstraint("vcenter_key", "host", name="uq_vlcm_host_state"),
                      Index("ix_vlcm_host_cluster", "vcenter_key", "cluster_moid"))

    id = Column(Integer, primary_key=True)
    vcenter_key = Column(String(64), nullable=False)
    host = Column(String(255), nullable=False)
    cluster = Column(String(255))
    cluster_moid = Column(String(64), nullable=False)
    status = Column(String(16))
    impact = Column(String(48))
    base_status = Column(String(16))
    addon_status = Column(String(16))
    hsp_status = Column(String(16))
    base_cur = Column(String(128))
    base_tgt = Column(String(128))
    addon_cur = Column(String(128))
    addon_tgt = Column(String(128))
    hsp_cur = Column(String(128))
    hsp_tgt = Column(String(128))
    comp_bad = Column(Integer, default=0)
    commit = Column(String(64))
    scan_time = Column(DateTime)
    captured_at = Column(DateTime, nullable=False)
