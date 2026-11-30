"""Tables of Khôi phục & DR (ICO v2 G9d)."""
from sqlalchemy import BigInteger, Boolean, CheckConstraint, Column, Date, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, text

from ..models import Base, utcnow
from ..shared.schema import in_check as _in

DRILL_RESULTS = ("ok", "partial", "failed")


class BackupImageState(Base):
    """Newest restorable NetBackup image per client (catalog, last 8 days), replaced per primary server at each sync."""
    __tablename__ = "backup_image_state"
    __table_args__ = (UniqueConstraint("nbu_key", "client_key", name="uq_backup_image_state"),)

    id = Column(Integer, primary_key=True)
    nbu_key = Column(String(64), nullable=False)
    client_key = Column(String(255), nullable=False)
    client = Column(String(255), nullable=False)
    policy = Column(String(255))
    last_backup_at = Column(DateTime, nullable=False)
    expires_at = Column(DateTime)
    copies = Column(Integer, nullable=False, default=1)
    immutable = Column(Boolean, nullable=False, default=False)     # a restorable copy sits on a WORM storage unit
    captured_at = Column(DateTime, nullable=False, default=utcnow)


class BackupImage(Base):
    """Every unexpired NetBackup catalog image (restore points of each client): filled once from the long catalog window,
    then new images of each sync are added and expired ones removed (dr/service.store_restore_images)."""
    __tablename__ = "backup_image"
    __table_args__ = (UniqueConstraint("nbu_key", "backup_id", name="uq_backup_image"), Index("ix_backup_image_client", "client_key", "backup_time"),
                      Index("ix_backup_image_expires", "nbu_key", "expires_at"),
                      Index("ix_backup_image_units_null", "nbu_key", postgresql_where=text("storage_units IS NULL"),
                            sqlite_where=text("storage_units IS NULL")))     # `sync_catalog` reads the images whose units are not read yet

    id = Column(Integer, primary_key=True)
    nbu_key = Column(String(64), nullable=False)
    backup_id = Column(String(255), nullable=False)               # NetBackup backupId (unique per primary server)
    client_key = Column(String(255), nullable=False)
    client = Column(String(255), nullable=False)
    policy = Column(String(255))
    schedule = Column(String(255))
    kind = Column(String(8), nullable=False)                      # FULL | INCR | OTHER (backup.client.backup_kind)
    cumulative = Column(Boolean, nullable=False, default=False)   # cumulative incremental: only needs the last FULL
    backup_time = Column(DateTime, nullable=False)
    expires_at = Column(DateTime)                                 # the copy that lives longest
    kbytes = Column(BigInteger)
    copies = Column(Integer, nullable=False, default=1)
    storage_units = Column(Text)                                  # JSON [[unit, expiresISO|null], …] live copies at write time; NULL = not read yet
    captured_at = Column(DateTime, nullable=False, default=utcnow)


class VcsaState(Base):
    """VCSA health + file-based backup of one vCenter (appliance API), refreshed every few hours."""
    __tablename__ = "vcsa_state"
    __table_args__ = (UniqueConstraint("vcenter_key", name="uq_vcsa_state"),)

    id = Column(Integer, primary_key=True)
    vcenter_key = Column(String(64), nullable=False)
    health = Column(Text, nullable=False, default="{}")           # JSON {system, storage, database, swap, load, mem: green|yellow|orange|red}
    schedules = Column(Integer, nullable=False, default=0)
    location = Column(String(255))
    last_job_at = Column(DateTime)
    last_job_status = Column(String(32))
    last_job_message = Column(String(300))
    last_success_at = Column(DateTime)
    error = Column(String(500))
    captured_at = Column(DateTime, nullable=False, default=utcnow)


class RestoreDrill(Base):
    """A restore drill done for a business system (entered by the infrastructure team)."""
    __tablename__ = "restore_drill"
    __table_args__ = (CheckConstraint(_in("result", DRILL_RESULTS), name="ck_restore_drill_result"),
                      CheckConstraint("rto_minutes IS NULL OR rto_minutes >= 0", name="ck_restore_drill_rto"))

    id = Column(Integer, primary_key=True)
    system_id = Column(Integer, ForeignKey("systems.id", ondelete="CASCADE"), nullable=False, index=True)
    vm = Column(String(255))
    drilled_on = Column(Date, nullable=False)
    performed_by = Column(String(255), nullable=False)
    backup_ref = Column(String(255))                              # image / copy / backup date used
    rto_minutes = Column(Integer)
    result = Column(String(8), nullable=False)
    evidence = Column(String(500))                                # minutes / ticket reference (text, no file)
    note = Column(String(1000))
    created_by = Column(String(255))
    created_at = Column(DateTime, nullable=False, default=utcnow)


from ..shared.stored_text import json_column as _json  # noqa: E402

_json(VcsaState.health, dict, "Sức khoẻ VCSA", nullable=False)
_json(BackupImage.storage_units, list, "Bản sao của image")
