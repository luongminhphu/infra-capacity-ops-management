"""Internal unit prices (ICO v2 G9e)."""
from sqlalchemy import BigInteger, CheckConstraint, Column, DateTime, Integer, String, UniqueConstraint

from ..models import Base, utcnow
from ..shared.schema import in_check as _in

ITEMS = ("vcpu", "ram_gb", "disk_gb", "backup_gb", "win_vm")


class UnitPrice(Base):
    """VND per unit per month for one fiscal year. Disk may have a price per storage tier (tier = monitored array source key;
    "" = every other datastore)."""
    __tablename__ = "showback_price"
    __table_args__ = (UniqueConstraint("fiscal_year", "item", "tier", name="uq_showback_price"),
                      CheckConstraint(_in("item", ITEMS), name="ck_showback_price_item"),
                      CheckConstraint("amount >= 0", name="ck_showback_price_amount"),
                      CheckConstraint("fiscal_year BETWEEN 2000 AND 2100", name="ck_showback_price_fy"))

    id = Column(Integer, primary_key=True)
    fiscal_year = Column(Integer, nullable=False)
    item = Column(String(12), nullable=False)
    tier = Column(String(64), nullable=False, default="")
    amount = Column(BigInteger, nullable=False)                 # VND (integer) per unit per month
    updated_by = Column(String(255))
    updated_at = Column(DateTime, nullable=False, default=utcnow)
