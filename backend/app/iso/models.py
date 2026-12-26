"""Tables of the ISO 27001 page."""
from sqlalchemy import Boolean, CheckConstraint, Column, Date, DateTime, ForeignKey, Integer, String, false

from ..documents.registry import KINDS
from ..models import Base, utcnow
from ..shared.schema import in_check

STATUSES = {"draft": "Nháp", "active": "Đang áp dụng", "retired": "Hết hiệu lực"}


class IsoDocument(Base):
    """A document kept outside ICO (procedure, guide, form): ICO holds its identity, review date and link, never the file.
    ICO's own report templates stay in controlled_document."""
    __tablename__ = "iso_document"
    __table_args__ = (CheckConstraint(in_check("kind", tuple(KINDS)), name="ck_iso_document_kind"),
                      CheckConstraint(in_check("status", tuple(STATUSES)), name="ck_iso_document_status"))

    id = Column(Integer, primary_key=True)
    code = Column(String(40), nullable=True, unique=True)          # NULL = HSC has not given one yet
    title = Column(String(255), nullable=False)
    kind = Column(String(4), nullable=False)
    version = Column(String(16), nullable=False)
    owner = Column(String(120), nullable=True)
    approver = Column(String(120), nullable=True)
    approved_on = Column(Date, nullable=True)
    review_on = Column(Date, nullable=True)
    status = Column(String(8), nullable=False, default="draft")
    link = Column(String(1000), nullable=True)                     # https only
    controls = Column(String(400), nullable=True)                  # catalog codes joined with "; "
    updated_by = Column(String(255), nullable=True)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class IsoTask(Base):
    """Recurring work a person records (supplier assessment, UPS maintenance…). Tasks ICO can date by itself are code, not rows."""
    __tablename__ = "iso_task"
    __table_args__ = (CheckConstraint("every_months BETWEEN 1 AND 60", name="ck_iso_task_months"),)

    id = Column(Integer, primary_key=True)
    title = Column(String(255), nullable=False)
    controls = Column(String(400), nullable=True)                  # as IsoDocument.controls
    every_months = Column(Integer, nullable=False)
    first_due = Column(Date, nullable=False)                       # counts until the first completion
    owner = Column(String(120), nullable=True)
    note = Column(String(1000), nullable=True)
    active = Column(Boolean, nullable=False, default=True)
    updated_by = Column(String(255), nullable=True)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class IsoTaskLog(Base):
    """One completion, append-only: a mistake is undone by a row with `cancels_id` (its note = why)."""
    __tablename__ = "iso_task_log"

    id = Column(Integer, primary_key=True)
    task_id = Column(Integer, ForeignKey("iso_task.id", ondelete="CASCADE"), nullable=False, index=True)
    done_on = Column(Date, nullable=False)
    done_by = Column(String(120), nullable=False)
    evidence = Column(String(1000), nullable=True)                 # number of the minutes, or a link
    note = Column(String(1000), nullable=True)
    logged_by = Column(String(255), nullable=False)
    logged_at = Column(DateTime, nullable=False, default=utcnow)
    cancels_id = Column(Integer, ForeignKey("iso_task_log.id", ondelete="CASCADE"), nullable=True, unique=True)


# What readers see. "self" is not stored: a "done" row with self_checked_on, closed by who fixed it, nobody independent has checked.
STATES = {"open": "Đang mở", "done": "Chờ kiểm tra", "self": "Đã đóng, tự kiểm tra", "verified": "Đã đóng"}
ACTION_STATES = tuple(k for k in STATES if k != "self")
ACTION_STEPS = {"create": "Ghi nhận", "due": "Đổi hạn", "done": "Đã khắc phục", "accept": "Kiểm tra đạt", "reject": "Kiểm tra không đạt"}
SELF_STEPS = {"accept": "Tự kiểm tra đạt", "reject": "Tự kiểm tra không đạt"}


class IsoAction(Base):
    """A nonconformity and its corrective action (KP-<id>). "verified" = checked by another account than the one that recorded the fix;
    a check by the same account only sets self_checked_on, so code that ignores it still says "Chờ kiểm tra"."""
    __tablename__ = "iso_action"
    __table_args__ = (CheckConstraint(in_check("status", ACTION_STATES), name="ck_iso_action_status"),)

    id = Column(Integer, primary_key=True)
    title = Column(String(255), nullable=False)
    source = Column(String(255), nullable=True)                    # where it was found
    controls = Column(String(400), nullable=True)
    owner = Column(String(120), nullable=True)
    immediate = Column(String(2000), nullable=True)
    root_cause = Column(String(2000), nullable=True)
    prevent = Column(String(2000), nullable=True)
    due_on = Column(Date, nullable=False)
    status = Column(String(8), nullable=False, default="open", index=True)
    done_on = Column(Date, nullable=True)
    done_by = Column(String(255), nullable=True)                   # username of who recorded the fix
    done_by_id = Column(Integer, nullable=True)                    # users.id, no FK: SSO renames a username; not restored from a config backup
    self_checked_on = Column(Date, nullable=True)                  # kept when someone else confirms later
    verified_on = Column(Date, nullable=True)
    incident_id = Column(Integer, ForeignKey("ops_incident.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class IsoActionLog(Base):
    """Steps of an action, append-only: who, when, with what evidence."""
    __tablename__ = "iso_action_log"
    __table_args__ = (CheckConstraint(in_check("step", tuple(ACTION_STEPS)), name="ck_iso_action_log_step"),)

    id = Column(Integer, primary_key=True)
    action_id = Column(Integer, ForeignKey("iso_action.id", ondelete="CASCADE"), nullable=False, index=True)
    at = Column(DateTime, nullable=False, default=utcnow)
    by = Column(String(255), nullable=False)
    step = Column(String(8), nullable=False)
    note = Column(String(1000), nullable=True)
    self_check = Column(Boolean, nullable=False, default=False, server_default=false())      # accept / reject by who recorded the fix
