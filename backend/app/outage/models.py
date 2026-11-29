"""Tables of Mô phỏng sự cố: DR site of each vCenter and where each NetBackup storage unit lives."""
from sqlalchemy import CheckConstraint, Column, DateTime, Integer, String, UniqueConstraint

from ..models import Base, utcnow
from ..shared.schema import in_check as _in

UNIT_LOCATIONS = ("site", "array", "offsite")


class OutageSiteMap(Base):
    """vCenter → the vCenter of its disaster-recovery site (entered by an admin)."""
    __tablename__ = "outage_site_map"
    __table_args__ = (CheckConstraint("vcenter_key <> dr_vcenter_key", name="ck_outage_site_map_distinct"),)

    vcenter_key = Column(String(64), primary_key=True)
    dr_vcenter_key = Column(String(64), nullable=False)
    updated_at = Column(DateTime, nullable=False, default=utcnow)
    updated_by = Column(String(255))


class OutageStorageUnit(Base):
    """A NetBackup storage unit and where it sits: in a vCenter's site, on a storage array, or offsite. NULL location = not declared."""
    __tablename__ = "outage_storage_unit"
    __table_args__ = (UniqueConstraint("nbu_key", "name", name="uq_outage_storage_unit"),
                      CheckConstraint("location IS NULL OR " + _in("location", UNIT_LOCATIONS), name="ck_outage_storage_unit_location"))

    id = Column(Integer, primary_key=True)
    nbu_key = Column(String(64), nullable=False)
    name = Column(String(255), nullable=False)
    location = Column(String(8))
    vcenter_key = Column(String(64))
    array_source_key = Column(String(255))
    first_seen = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow)
    updated_by = Column(String(255))
