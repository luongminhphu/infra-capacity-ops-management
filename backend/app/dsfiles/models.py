"""Tables of the orphaned datastore file review (R2): scan state per datastore + candidate findings."""
from sqlalchemy import CheckConstraint, Column, DateTime, Float, Integer, String, UniqueConstraint

from ..models import Base
from ..shared.schema import in_check as _in

STATUSES = ("ok", "error", "skipped", "no_permission", "running")
KINDS = ("orphan_vmdk", "orphan_snapshot", "unregistered_vm")
WHOLE = "*"      # ds_key of the row that holds the state of a whole vCenter (rest after a timeout)


class DsScanState(Base):
    """Last scan attempt of one datastore; `scanned_at` is written (and committed) before the client runs."""
    __tablename__ = "ds_scan_state"
    __table_args__ = (UniqueConstraint("vcenter_key", "ds_key", name="uq_ds_scan_state"),
                      CheckConstraint(_in("status", STATUSES), name="ck_ds_scan_status"))

    id = Column(Integer, primary_key=True)
    vcenter_key = Column(String(64), nullable=False)
    ds_key = Column(String(64), nullable=False)
    ds_name = Column(String(255), nullable=False, default="")
    scanned_at = Column(DateTime, nullable=False)
    finished_at = Column(DateTime)
    status = Column(String(16), nullable=False)
    note = Column(String(500))
    file_count = Column(Integer, nullable=False, default=0)
    skipped_dirs = Column(Integer)       # folders with disks left out because something ICO does not know may use them
    verified_at = Column(DateTime)       # last trusted in-use read (scan or prune); findings older than a day are not shown


class DsFileFinding(Base):
    """Orphan candidate; replaced per datastore after each finished scan (first_seen / seen_count kept per path)."""
    __tablename__ = "ds_file_finding"
    __table_args__ = (UniqueConstraint("vcenter_key", "ds_key", "path_key", name="uq_ds_file_finding"),
                      CheckConstraint(_in("kind", KINDS), name="ck_ds_finding_kind"))

    id = Column(Integer, primary_key=True)
    vcenter_key = Column(String(64), nullable=False, index=True)
    ds_key = Column(String(64), nullable=False)
    path = Column(String(1024), nullable=False)
    path_key = Column(String(40), nullable=False)      # sha1 of the path: a short, safe UNIQUE key
    kind = Column(String(32), nullable=False)
    size_gb = Column(Float, nullable=False, default=0)
    files = Column(Integer, nullable=False, default=1)
    modified_at = Column(DateTime)
    first_seen = Column(DateTime, nullable=False)
    last_seen = Column(DateTime, nullable=False)
    seen_count = Column(Integer, nullable=False, default=1)
