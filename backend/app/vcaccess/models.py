"""Tables of the vCenter access review (N4)."""
from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, Index, Integer, String, Text, UniqueConstraint

from ..models import Base, utcnow
from ..shared.schema import in_check as _in

KINDS = ("builtin", "ico", "person")
TIERS = ("A", "B")


class VcAccessState(Base):
    """Latest read of one vCenter: the ICO session, what it can do beyond read-only, the roles in review scope."""
    __tablename__ = "vc_access_state"

    vcenter_key = Column(String(64), primary_key=True)
    vcenter_uuid = Column(String(64))    # about.instanceUuid; a different one = the key now points at another vCenter
    captured_at = Column(DateTime, nullable=False, default=utcnow)
    ico_user = Column(String(255))
    ico_extra = Column(Text)             # JSON list of rights outside System.*; NULL = could not be checked
    ico_checked_at = Column(DateTime)    # when ico_extra was last actually checked (kept while later reads cannot check)
    ico_note = Column(String(500))       # why the last read could not check it
    reads = Column(Text)                 # JSON {failed: [part labels], blocked: [calls the read-only lock refused]} of the latest sync
    roles = Column(Text, nullable=False, default="{}")   # JSON: role id -> {name, tier, sensitive[]}


class VcPermState(Base):
    """One permission inside the review scope (tier A / B), updated in place per vCenter at each sync (ids stay); first_seen kept while grant_hash is the same."""
    __tablename__ = "vc_perm_state"
    __table_args__ = (UniqueConstraint("vcenter_key", "principal_key", "is_group", "role_id", "entity_moid", name="uq_vc_perm_state"),
                      CheckConstraint(_in("kind", KINDS), name="ck_vc_perm_kind"),
                      CheckConstraint(_in("tier", TIERS), name="ck_vc_perm_tier"))

    id = Column(Integer, primary_key=True)
    vcenter_key = Column(String(64), nullable=False)
    principal = Column(String(255), nullable=False)
    principal_key = Column(String(255), nullable=False)
    is_group = Column(Boolean, nullable=False, default=False)
    kind = Column(String(8), nullable=False)
    role_id = Column(Integer, nullable=False)
    role_name = Column(String(255), nullable=False)
    tier = Column(String(1), nullable=False)
    entity_moid = Column(String(64), nullable=False)
    entity_type = Column(String(64))
    entity_path = Column(String(1000))
    is_root = Column(Boolean, nullable=False, default=False)
    propagate = Column(Boolean, nullable=False, default=False)
    grant_hash = Column(String(16), nullable=False)
    first_seen = Column(DateTime, nullable=False, default=utcnow)
    captured_at = Column(DateTime, nullable=False, default=utcnow)


class VcPermReview(Base):
    """An admin's confirmation of one permission (append-only history)."""
    __tablename__ = "vc_perm_review"
    __table_args__ = (Index("ix_vc_perm_review_key", "vcenter_key", "principal_key", "role_id", "entity_moid"),)

    id = Column(Integer, primary_key=True)
    vcenter_key = Column(String(64), nullable=False)
    principal_key = Column(String(255), nullable=False)
    is_group = Column(Boolean, nullable=False, default=False)
    role_id = Column(Integer, nullable=False)
    entity_moid = Column(String(64), nullable=False)
    grant_hash = Column(String(16), nullable=False)
    reviewed_by = Column(String(255), nullable=False)
    reviewed_at = Column(DateTime, nullable=False, default=utcnow)
    note = Column(String(500))


from ..shared.stored_text import json_column as _json  # noqa: E402

_json(VcAccessState.ico_extra, list, "Quyền ngoài chỉ-đọc của phiên ICO")
_json(VcAccessState.reads, dict, "Phần chưa đọc được của vCenter")
_json(VcAccessState.roles, dict, "Role vCenter trong phạm vi rà soát", nullable=False)
