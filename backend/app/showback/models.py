"""Internal unit prices (ICO v2 G9e) and the follow-up of reclaim proposals (reclaim_track.py)."""
from sqlalchemy import BigInteger, CheckConstraint, Column, DateTime, Float, Index, Integer, String, Text, UniqueConstraint, text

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


RECLAIM_STATES = ("open", "done", "reverted")
RECLAIM_OUTCOMES = ("deleted", "off", "cut", "freed", "returned")


class ReclaimItem(Base):
    """One reclaim proposal followed until it is cleaned up. While open, `saving` / `saving_unsure` are what a removal would give;
    once done, `saving` is confirmed and `saving_unsure` is what ICO could not check (a VM removed from the inventory may still
    have its disks). VND per month at the showback price of the day it was last measured."""
    __tablename__ = "reclaim_item"
    __table_args__ = (CheckConstraint(_in("state", RECLAIM_STATES), name="ck_reclaim_item_state"),
                      CheckConstraint(f"outcome IS NULL OR {_in('outcome', RECLAIM_OUTCOMES)}", name="ck_reclaim_item_outcome"),
                      CheckConstraint("saving >= 0 AND saving_unsure >= 0", name="ck_reclaim_item_saving"),
                      Index("uq_reclaim_item_open", "kind", "vcenter_key", "object_key", unique=True,
                            postgresql_where=text("state = 'open'"), sqlite_where=text("state = 'open'")))

    id = Column(Integer, primary_key=True)
    kind = Column(String(24), nullable=False)                    # reclaim.KIND_LABELS
    vcenter_key = Column(String(64), nullable=False)
    object_key = Column(String(300), nullable=False)             # instanceUuid | name:<vm> | <ds>/<sha1 path> | <sha1 backing>
    name = Column(String(1024), nullable=False)
    ip = Column(String(64))
    system_id = Column(Integer)                                  # no FK: history outlives a deleted system
    system_label = Column(String(300))
    place = Column(String(64))                                   # datastore key of the VM's disks / of the file
    state = Column(String(12), nullable=False, default="open", index=True)
    outcome = Column(String(12))
    qty_before = Column(Float)                                   # vCPU / RAM GB / snapshot GB at the last proposal
    qty_after = Column(Float)
    unit_price = Column(Float)
    saving = Column(BigInteger, nullable=False, default=0)
    saving_unsure = Column(BigInteger, nullable=False, default=0)
    late_saving = Column(BigInteger, nullable=False, default=0)  # part of `saving` confirmed after decided_at, by a datastore scan
    late_at = Column(DateTime, index=True)
    size_gb = Column(Float)
    mark = Column(DateTime)                                      # date of the oldest snapshot
    last_seen = Column(DateTime, nullable=False)                 # source read that still showed it uncleaned
    proposed_at = Column(DateTime, nullable=False)
    noticed_at = Column(DateTime)                                # cleaned at first sight, waiting to be believed
    done_at = Column(DateTime)                                   # when it happened (vCenter event, else first sight)
    decided_at = Column(DateTime, index=True)
    reverted_at = Column(DateTime)
    done_by = Column(String(255))
    evidence = Column(String(300))
    perf = Column(Text)                                          # vCPU / RAM cuts: load before and after (cut_effect.py)


from ..shared.stored_text import json_column as _json  # noqa: E402

_json(ReclaimItem.perf, dict, "Số đo trước / sau khi cắt")
