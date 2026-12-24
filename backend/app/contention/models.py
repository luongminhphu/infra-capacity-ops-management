"""Latest contention figures per VM / host (ICO v2 G9c), replaced per vCenter at each sync."""
from sqlalchemy import BigInteger, CheckConstraint, Column, Date, DateTime, Float, Index, Integer, String, Text, UniqueConstraint

from ..models import Base, utcnow
from ..shared.schema import in_check as _in


class ContentionState(Base):
    __tablename__ = "contention_state"
    __table_args__ = (CheckConstraint(_in("kind", ("vm", "host")), name="ck_contention_kind"),
                      Index("ix_contention_vc", "vcenter_key", "kind"))

    id = Column(Integer, primary_key=True)
    vcenter_key = Column(String(64), nullable=False)
    kind = Column(String(4), nullable=False)
    name = Column(String(255), nullable=False)
    cluster = Column(String(255))
    host = Column(String(255))
    vcpu = Column(Integer)
    ready_pct = Column(Float)
    costop_pct = Column(Float)
    balloon_mb = Column(Float)
    swapped_mb = Column(Float)
    latency_ms = Column(Float)
    balloon_polls = Column(Integer, nullable=False, default=0)     # consecutive syncs with balloon > 0
    swap_polls = Column(Integer, nullable=False, default=0)        # consecutive syncs with swapped > 0
    limited_pct = Column(Float)                                    # held back by a CPU limit (vcenter/perf.py); NULL = not measured
    active_mb = Column(Float)
    drop_pct = Column(Float)
    drop_polls = Column(Integer)                                   # consecutive syncs with drop_pct ≥ rules.DROP
    cpu_pct = Column(Float)                                        # host only
    luns = Column(Text)                                            # host only: JSON {NAA: [device ms, kernel ms]}
    hot_since = Column(DateTime)                                   # sync that saw it go from ok to contended; NULL = ok, or not seen starting
    captured_at = Column(DateTime, nullable=False, default=utcnow)


class VmCpuDay(Base):
    """CPU load of one VM on one Vietnam day: the half-hours measured and the busiest of them (contention/usage.py). Kept 30 days."""
    __tablename__ = "vm_cpu_day"
    __table_args__ = (UniqueConstraint("vcenter_key", "vm_key", "day", name="uq_vm_cpu_day"), Index("ix_vm_cpu_day", "vcenter_key", "day"))

    id = Column(Integer, primary_key=True)
    vcenter_key = Column(String(64), nullable=False)
    vm_key = Column(String(300), nullable=False)          # instanceUuid, else "name:<vm>"
    day = Column(Date, nullable=False)
    vcpu = Column(Integer, nullable=False)                # the % below are of this many vCPUs
    slots = Column(BigInteger, nullable=False)            # bit n = half-hour n of the day was measured
    busy_pct = Column(Float, nullable=False)              # p95 of the 20 s samples in the busiest half-hour
    hot_slots = Column(BigInteger)                        # bit n = median of half-hour n ≥ 80 %; NULL = before this was recorded
    held = Column(Integer)                                # bits hold.LIMIT / hold.RAM seen on that day; NULL = none


from ..shared.stored_text import json_column as _json  # noqa: E402

_json(ContentionState.luns, dict, "Độ trễ từng LUN của host")
