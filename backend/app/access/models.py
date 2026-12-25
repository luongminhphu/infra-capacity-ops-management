"""Cells of the role × area matrix that differ from the defaults in access/__init__.py."""
from sqlalchemy import CheckConstraint, Column, DateTime, Integer, String, UniqueConstraint

from ..database import Base
from ..models import utcnow


class RolePermission(Base):
    __tablename__ = "role_permission"
    __table_args__ = (UniqueConstraint("role", "area", name="uq_role_permission"),
                      CheckConstraint("level IN ('none', 'view', 'edit')", name="ck_role_permission_level"))

    id = Column(Integer, primary_key=True)
    role = Column(String(16), nullable=False)
    area = Column(String(16), nullable=False)
    level = Column(String(8), nullable=False)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)
    updated_by = Column(String(255), nullable=True)
