"""dc_rack: a rack declared by an admin. Device placement lives on dc_assets (rack_id, u_start, u_height, power_w)."""
from sqlalchemy import CheckConstraint, Column, DateTime, Float, Integer, String

from ..database import Base
from ..models import utcnow


class DcRack(Base):
    __tablename__ = "dc_rack"
    __table_args__ = (
        CheckConstraint("u_count BETWEEN 1 AND 60", name="ck_dc_rack_u"),
        CheckConstraint("warn_pct BETWEEN 50 AND 95", name="ck_dc_rack_warn"),
    )

    id = Column(Integer, primary_key=True)
    name = Column(String(64), nullable=False, unique=True)
    location = Column(String(128))                    # room / row (dc_assets.location keeps the Excel text)
    u_count = Column(Integer, nullable=False, default=42)
    power_kw = Column(Float)                          # usable power; empty = power level not graded
    warn_pct = Column(Integer, nullable=False, default=80)
    notes = Column(String(500))
    updated_by = Column(String(255))
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)
