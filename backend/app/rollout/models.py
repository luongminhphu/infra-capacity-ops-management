"""Staged upgrade plan storage (N2). Items keep the target and the reasons as they were when the plan was made; progress is derived
when read (rollout/service.py)."""
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, String, Text

from ..models import Base, utcnow
from ..shared.schema import in_check as _in

PLAN_SCOPES = ("esxi", "firmware", "both")
PLAN_STATUSES = ("active", "closed")
ITEM_STATES = ("planned", "skipped", "failed")


class RolloutPlan(Base):
    __tablename__ = "rollout_plan"
    __table_args__ = (CheckConstraint(_in("scope", PLAN_SCOPES), name="ck_rollout_plan_scope"),
                      CheckConstraint(_in("status", PLAN_STATUSES), name="ck_rollout_plan_status"))

    id = Column(Integer, primary_key=True)
    title = Column(String(255), nullable=False)
    scope = Column(String(8), nullable=False)
    params = Column(Text, nullable=False)                       # JSON: startDate, weekdays, times, minutesPerHost, maxPerNight, pilot, esxiTargetLine, parallel
    status = Column(String(8), nullable=False, default="active")
    created_by = Column(String(255))
    created_at = Column(DateTime, nullable=False, default=utcnow)
    closed_at = Column(DateTime)


class RolloutItem(Base):
    __tablename__ = "rollout_item"
    __table_args__ = (CheckConstraint(_in("state", ITEM_STATES), name="ck_rollout_item_state"),
                      Index("ix_rollout_item_wave", "plan_id", "wave"))

    id = Column(Integer, primary_key=True)
    plan_id = Column(Integer, ForeignKey("rollout_plan.id", ondelete="CASCADE"), nullable=False)
    vcenter_key = Column(String(64), nullable=False)
    host = Column(String(255), nullable=False)
    cluster = Column(String(255))
    serial = Column(String(128))                                # shared/identity.norm_serial of the host
    service_tag = Column(String(64))                            # usable serial: the OME / physical_server key
    wave = Column(Integer, nullable=False)
    starts_at = Column(DateTime, nullable=False)                # UTC
    ends_at = Column(DateTime, nullable=False)
    target = Column(Text, nullable=False)                       # JSON {esxi: {line, build}, firmware: [...]} (rollout/calc.host_needs)
    reasons = Column(Text, nullable=False)                      # JSON list of reasons when the plan was made
    state = Column(String(8), nullable=False, default="planned")
    note = Column(String(500))
    final_state = Column(String(16))                            # derived state frozen when the plan is closed
    updated_by = Column(String(255))
    updated_at = Column(DateTime)
    maint_window_id = Column(Integer)                           # no FK: the window can be deleted on its own page


from ..shared.stored_text import json_column as _json  # noqa: E402

_json(RolloutPlan.params, dict, "Tham số kế hoạch nâng cấp", nullable=False)
_json(RolloutItem.target, dict, "Đích nâng cấp của host", nullable=False)
_json(RolloutItem.reasons, list, "Lý do nâng cấp của host", nullable=False)
