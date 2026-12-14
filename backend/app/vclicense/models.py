"""vSphere licenses read from vCenter (R3). The license key itself is never stored: only its last characters."""
from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, Float, Integer, String, UniqueConstraint

from ..models import Base, utcnow
from ..shared.schema import in_check as _in

KINDS = ("host", "vcenter", "other")


class VcLicenseState(Base):
    """One license key of one vCenter, replaced per vCenter at each sync."""
    __tablename__ = "vc_license_state"
    __table_args__ = (UniqueConstraint("vcenter_key", "key_id", name="uq_vc_license_state"),)

    id = Column(Integer, primary_key=True)
    vcenter_key = Column(String(64), nullable=False)
    key_id = Column(String(160), nullable=False)
    key_tail = Column(String(8))
    name = Column(String(255), nullable=False, default="")
    edition_key = Column(String(128), nullable=False, default="")
    cost_unit = Column(String(64), nullable=False, default="")
    total = Column(Float, nullable=False, default=0)
    used = Column(Float, nullable=False, default=0)
    expires_at = Column(DateTime)
    is_eval = Column(Boolean, nullable=False, default=False)
    captured_at = Column(DateTime, nullable=False, default=utcnow)


class VcLicenseAssign(Base):
    """Which entity (host / vCenter / other) holds which key."""
    __tablename__ = "vc_license_assign"
    __table_args__ = (UniqueConstraint("vcenter_key", "entity_id", "key_id", name="uq_vc_license_assign"),
                      CheckConstraint(_in("kind", KINDS), name="ck_vc_license_assign_kind"))

    id = Column(Integer, primary_key=True)
    vcenter_key = Column(String(64), nullable=False)
    entity_id = Column(String(128), nullable=False)
    entity_name = Column(String(255), nullable=False, default="")
    kind = Column(String(16), nullable=False)
    key_id = Column(String(160), nullable=False)
    captured_at = Column(DateTime, nullable=False, default=utcnow)
