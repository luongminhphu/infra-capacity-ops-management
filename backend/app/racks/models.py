"""dc_site / dc_cage / dc_rack / dc_rack_item: sites, caged areas (rows x cols grid) and racks declared by an admin. Device placement lives on
dc_assets (rack_id, u_start, u_height, power_w)."""
from sqlalchemy import CheckConstraint, Column, Date, DateTime, Float, ForeignKey, Index, Integer, Numeric, String, text

from ..database import Base
from ..models import utcnow
from ..shared.schema import in_check
from .text import FACES, FEED_CHOICES, FEED_MODES, FEED_NAMES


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
        CheckConstraint(in_check("feed_mode", FEED_MODES), name="ck_dc_rack_feed_mode"),
        CheckConstraint("max_kg IS NULL OR max_kg BETWEEN 1 AND 5000", name="ck_dc_rack_max_kg"),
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
    feed_mode = Column(String(8), nullable=False, default="2n", server_default="2n")   # RD-4: 2n (each branch carries all) | shared
    max_kg = Column(Integer)                          # RD-4: max static floor load, kg
    checked_at = Column(DateTime)                     # KT: last stock-take saved (check.save); every run is in audit_log "racks.check"
    checked_by = Column(String(255))
    check_total = Column(Integer)                     # devices the ledger put in the rack then / seen / seen but belonging elsewhere
    check_found = Column(Integer)
    check_extra = Column(Integer)
    updated_by = Column(String(255))
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class DcRackItem(Base):
    """Passive item in a rack (patch panel, ODF, cable management, blank, shelf, power strip, disk shelf): takes U on one face, no serial.
    power_w / weight_kg are optional: NULL = uses no power / weight not counted, never "unknown" (owner decision 23/12/2026).
    `kind` is validated in service.save_item (KIND_TEXT) so new kinds need no CHECK change."""
    __tablename__ = "dc_rack_item"
    __table_args__ = (
        CheckConstraint("u_start >= 1", name="ck_dc_rack_item_start"),
        CheckConstraint("u_height BETWEEN 0 AND 10", name="ck_dc_rack_item_height"),
        CheckConstraint(in_check("face", FACES), name="ck_dc_rack_item_face"),
        CheckConstraint(in_check("feed", FEED_CHOICES), name="ck_dc_rack_item_feed"),
    )

    id = Column(Integer, primary_key=True)
    rack_id = Column(Integer, ForeignKey("dc_rack.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = Column(String(16), nullable=False)
    label = Column(String(64))
    partner = Column(String(128))                     # owner of a third-party device; read only when kind = "partner"
    u_start = Column(Integer, nullable=False)
    u_height = Column(Integer, nullable=False, default=1)
    face = Column(String(8), nullable=False, default="full")
    power_w = Column(Integer)
    feed = Column(String(2))                          # A | B | AB; NULL = not declared
    weight_kg = Column(Integer)
    notes = Column(String(500))
    updated_by = Column(String(255))
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class DcDeviceType(Base):
    """Device template by model: U height, mounting face, rated W of one PSU and weight. `model_key` = shared.text.norm_text(model)."""
    __tablename__ = "dc_device_type"
    __table_args__ = (
        CheckConstraint("u_height BETWEEN 0 AND 20", name="ck_dc_device_type_u"),
        CheckConstraint(in_check("face", FACES), name="ck_dc_device_type_face"),
        CheckConstraint("rated_w IS NULL OR rated_w BETWEEN 0 AND 100000", name="ck_dc_device_type_w"),
        CheckConstraint("weight_kg IS NULL OR weight_kg BETWEEN 0 AND 2000", name="ck_dc_device_type_kg"),
        Index("uq_dc_device_type_model", "model_key", unique=True),
    )

    id = Column(Integer, primary_key=True)
    brand = Column(String(64))
    model = Column(String(128), nullable=False)
    model_key = Column(String(128), nullable=False)
    u_height = Column(Integer, nullable=False, default=1)
    face = Column(String(8), nullable=False, default="full")
    rated_w = Column(Integer)
    weight_kg = Column(Numeric(6, 1))
    notes = Column(String(500))
    updated_by = Column(String(255))
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class DcRackFeed(Base):
    """RD-4: one power branch (A / B) of a rack. Usable kW = calc.feed_kw(breaker_a, volts, phases, derate_pct); volts of a 3-phase branch is line voltage."""
    __tablename__ = "dc_rack_feed"
    __table_args__ = (
        CheckConstraint(in_check("name", FEED_NAMES), name="ck_dc_rack_feed_name"),
        CheckConstraint("breaker_a BETWEEN 1 AND 400", name="ck_dc_rack_feed_a"),
        CheckConstraint("volts BETWEEN 100 AND 480", name="ck_dc_rack_feed_v"),
        CheckConstraint("phases IN (1, 3)", name="ck_dc_rack_feed_ph"),
        CheckConstraint("derate_pct BETWEEN 50 AND 100", name="ck_dc_rack_feed_derate"),
        Index("uq_dc_rack_feed_name", "rack_id", "name", unique=True),
    )

    id = Column(Integer, primary_key=True)
    rack_id = Column(Integer, ForeignKey("dc_rack.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(1), nullable=False)
    breaker_a = Column(Integer, nullable=False)
    volts = Column(Integer, nullable=False, default=230)
    phases = Column(Integer, nullable=False, default=1)
    derate_pct = Column(Integer, nullable=False, default=80)
    notes = Column(String(200))


class DcReservation(Base):
    """RD-5: U / power / weight held in a rack for a project until `until` (VN date); expired = ignored by calc, kept for the admin to extend or delete.
    u_start is NULL when u_height = 0 (power only)."""
    __tablename__ = "dc_reservation"
    __table_args__ = (
        CheckConstraint("u_height BETWEEN 0 AND 20", name="ck_dc_reservation_h"),
        CheckConstraint(in_check("face", FACES), name="ck_dc_reservation_face"),
        CheckConstraint("power_w IS NULL OR power_w >= 0", name="ck_dc_reservation_w"),
        CheckConstraint("weight_kg IS NULL OR weight_kg >= 0", name="ck_dc_reservation_kg"),
    )

    id = Column(Integer, primary_key=True)
    rack_id = Column(Integer, ForeignKey("dc_rack.id", ondelete="CASCADE"), nullable=False, index=True)
    u_start = Column(Integer)
    u_height = Column(Integer, nullable=False, default=1)
    face = Column(String(8), nullable=False, default="full")
    power_w = Column(Integer)
    weight_kg = Column(Integer)
    project = Column(String(128), nullable=False)
    holder = Column(String(128))
    until = Column(Date, nullable=False)
    notes = Column(String(500))
    created_by = Column(String(255))
    updated_by = Column(String(255))
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)
