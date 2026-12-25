"""Tables of the ISO 27001 page."""
from sqlalchemy import CheckConstraint, Column, Date, DateTime, Integer, String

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
