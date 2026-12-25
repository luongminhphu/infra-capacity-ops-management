"""Register of controlled documents: one row per document an administrator edited (or added by hand, report_key NULL).
The defaults of documents/registry.py are never written here."""
from sqlalchemy import CheckConstraint, Column, DateTime, Integer, String

from ..database import Base
from ..models import utcnow
from ..shared.schema import in_check
from .registry import CLASSIFICATIONS, DEFAULT_CLASSIFICATION, DEFAULT_VERSION


class ControlledDocument(Base):
    __tablename__ = "controlled_document"
    __table_args__ = (CheckConstraint(in_check("classification", tuple(CLASSIFICATIONS)), name="ck_controlled_document_class"),)

    id = Column(Integer, primary_key=True)
    report_key = Column(String(40), nullable=True, unique=True)      # NULL = a document that is no ICO report
    title = Column(String(255), nullable=False)
    code = Column(String(40), nullable=True, unique=True)            # NULL = not given yet (printed as dots)
    version = Column(String(16), nullable=False, default=DEFAULT_VERSION)
    classification = Column(String(16), nullable=False, default=DEFAULT_CLASSIFICATION)
    signers = Column(String(255), nullable=True)                     # "Vai trò | Vai trò"; NULL = the default of registry.SIGNERS, "" = no block
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)
    updated_by = Column(String(255), nullable=True)
