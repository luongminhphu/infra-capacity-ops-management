"""Tables of Mô phỏng sự cố: sites (groups of vCenters) with their DR site and where each NetBackup storage unit lives."""
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String, UniqueConstraint

from ..models import Base, utcnow
from ..shared.schema import in_check as _in

UNIT_LOCATIONS = ("site", "array", "offsite")


class OutageSite(Base):
    """A site (data centre) = a group of vCenters; dr_site = the site that takes over when this one is lost (entered by an admin)."""
    __tablename__ = "outage_site"
    __table_args__ = (CheckConstraint("dr_site IS NULL OR dr_site <> name", name="ck_outage_site_distinct"),)

    name = Column(String(64), primary_key=True)
    dr_site = Column(String(64), ForeignKey("outage_site.name", ondelete="SET NULL"))
    updated_at = Column(DateTime, nullable=False, default=utcnow)
    updated_by = Column(String(255))


class OutageSiteMember(Base):
    """A vCenter belongs to exactly one site."""
    __tablename__ = "outage_site_member"

    vcenter_key = Column(String(64), primary_key=True)
    site = Column(String(64), ForeignKey("outage_site.name", ondelete="CASCADE"), nullable=False)
    updated_at = Column(DateTime, nullable=False, default=utcnow)
    updated_by = Column(String(255))


class OutageStorageUnit(Base):
    """A NetBackup storage unit and where it sits: in a site, on a storage array, or offsite. NULL location = not declared."""
    __tablename__ = "outage_storage_unit"
    __table_args__ = (UniqueConstraint("nbu_key", "name", name="uq_outage_storage_unit"),
                      CheckConstraint("location IS NULL OR " + _in("location", UNIT_LOCATIONS), name="ck_outage_storage_unit_location"))

    id = Column(Integer, primary_key=True)
    nbu_key = Column(String(64), nullable=False)
    name = Column(String(255), nullable=False)
    location = Column(String(8))
    site = Column(String(64))
    array_source_key = Column(String(255))
    disk_pool = Column(String(255))                 # NetBackup disk pool behind the unit (NULL = tape / cloud / unknown); read from the API, not declared
    first_seen = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow)
    updated_by = Column(String(255))
