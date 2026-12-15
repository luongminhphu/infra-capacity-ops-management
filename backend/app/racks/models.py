"""dc_site / dc_cage / dc_rack / dc_rack_item: sites, caged areas (rows x cols grid) and racks declared by an admin. Device placement lives on
dc_assets (rack_id, u_start, u_height, power_w)."""
from sqlalchemy import CheckConstraint, Column, DateTime, Float, ForeignKey, Index, Integer, String, text

from ..database import Base
from ..models import utcnow
from ..shared.schema import in_check
from .text import FACES


class DcSite(Base):
    __tablename__ = "dc_site"

    id = Column(Integer, primary_key=True)
    code = Column(String(16), nullable=False, unique=True)     # DC / DR / HO
    name = Column(String(128), nullable=False)
    notes = Column(String(500))
    updated_by = Column(String(255))
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class DcCage(Base):
    __tablename__ = "dc_cage"
    __table_args__ = (
        CheckConstraint("rows BETWEEN 1 AND 20", name="ck_dc_cage_rows"),
        CheckConstraint("cols BETWEEN 1 AND 30", name="ck_dc_cage_cols"),
        Index("uq_dc_cage_site_name", "site_id", "name", unique=True),
    )

    id = Column(Integer, primary_key=True)
    site_id = Column(Integer, ForeignKey("dc_site.id"), nullable=False)
    name = Column(String(64), nullable=False)
    room = Column(String(64))
    rows = Column(Integer, nullable=False, default=1)
    cols = Column(Integer, nullable=False, default=1)
    notes = Column(String(500))
    updated_by = Column(String(255))
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class DcRack(Base):
    __tablename__ = "dc_rack"
    __table_args__ = (
        CheckConstraint("u_count BETWEEN 1 AND 60", name="ck_dc_rack_u"),
        CheckConstraint("warn_pct BETWEEN 50 AND 95", name="ck_dc_rack_warn"),
        CheckConstraint("(cage_id IS NULL AND grid_row IS NULL AND grid_col IS NULL) OR "
                        "(cage_id IS NOT NULL AND grid_row >= 1 AND grid_col >= 1)", name="ck_dc_rack_slot"),
        Index("uq_dc_rack_site_name", "site_id", "name", unique=True),
        Index("uq_dc_rack_nosite_name", "name", unique=True, sqlite_where=text("site_id IS NULL"),
              postgresql_where=text("site_id IS NULL")),            # NULL site ids never clash in uq_dc_rack_site_name
        Index("uq_dc_rack_slot", "cage_id", "grid_row", "grid_col", unique=True),   # Index, not UniqueConstraint: ensure_schema adds it to old tables
    )

    id = Column(Integer, primary_key=True)
    name = Column(String(64), nullable=False)
    location = Column(String(128))                    # room / row (dc_assets.location keeps the Excel text)
    u_count = Column(Integer, nullable=False, default=42)
    power_kw = Column(Float)                          # usable power; empty = power level not graded
    warn_pct = Column(Integer, nullable=False, default=80)
    notes = Column(String(500))
    cage_id = Column(Integer, ForeignKey("dc_cage.id", ondelete="SET NULL"))
    grid_row = Column(Integer)
    grid_col = Column(Integer)
    site_id = Column(Integer, ForeignKey("dc_site.id"))   # NULL = not assigned to a site; equals the cage's site when in a cage
    updated_by = Column(String(255))
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class DcRackItem(Base):
    """Passive item in a rack (patch panel, ODF, cable management, blank, shelf): takes U on one face, no power, no serial.
    `kind` is validated in service.save_item (KIND_TEXT) so new kinds need no CHECK change."""
    __tablename__ = "dc_rack_item"
    __table_args__ = (
        CheckConstraint("u_start >= 1", name="ck_dc_rack_item_start"),
        CheckConstraint("u_height BETWEEN 0 AND 10", name="ck_dc_rack_item_height"),
        CheckConstraint(in_check("face", FACES), name="ck_dc_rack_item_face"),
    )

    id = Column(Integer, primary_key=True)
    rack_id = Column(Integer, ForeignKey("dc_rack.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = Column(String(16), nullable=False)
    label = Column(String(64))
    u_start = Column(Integer, nullable=False)
    u_height = Column(Integer, nullable=False, default=1)
    face = Column(String(8), nullable=False, default="full")
    notes = Column(String(500))
    updated_by = Column(String(255))
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)
