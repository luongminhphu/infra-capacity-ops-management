"""Latest Flex Appliance state: per source, per node, per hardware component (replaced per node at each sync)."""
from sqlalchemy import Column, DateTime, Index, Integer, String, Text, UniqueConstraint

from ..models import Base


class FlexSourceState(Base):
    __tablename__ = "flex_source_state"

    source_key = Column(String(64), primary_key=True)
    last_ok_at = Column(DateTime)
    last_error = Column(Text)
    last_error_at = Column(DateTime)
    token_expires_at = Column(DateTime)
    note = Column(Text)
    storage_json = Column(Text)           # parse_storage result
    instances_json = Column(Text)         # list of parse_instance results


class FlexNode(Base):
    __tablename__ = "flex_node"
    __table_args__ = (UniqueConstraint("source_key", "name", name="uq_flex_node"),)

    id = Column(Integer, primary_key=True)
    source_key = Column(String(64), nullable=False)
    name = Column(String(255), nullable=False)
    serial = Column(String(128))
    version = Column(String(64))
    firmware = Column(String(64))
    bios = Column(String(64))
    ip = Column(String(64))
    ipmi_ip = Column(String(64))
    last_cached = Column(DateTime)
    last_responded = Column(DateTime)
    polled_at = Column(DateTime)
    error = Column(Text)
    note = Column(Text)
    hw_error_code = Column(String(64))     # appliance still gathering hardware data (health/hardware answered an error body)
    hw_error_message = Column(Text)
    hw_last_failed = Column(DateTime)
    services_json = Column(Text)           # parse_services result of health/services (FX-2); None = never read


class FlexComponent(Base):
    __tablename__ = "flex_component"
    __table_args__ = (Index("ix_flex_component_node", "source_key", "node"),)

    id = Column(Integer, primary_key=True)
    source_key = Column(String(64), nullable=False)
    node = Column(String(255), nullable=False)
    enclosure_kind = Column(String(16), nullable=False)
    enclosure_id = Column(String(64), nullable=False, default="")
    type = Column(String(64), nullable=False, default="")
    comp_id = Column(String(128), nullable=False, default="")
    state = Column(String(64))
    status = Column(String(64))
    level = Column(String(8))             # ok | bad | crit | None (unknown)
    state_since = Column(DateTime)
    props_json = Column(Text)


from ..shared.stored_text import json_column as _json  # noqa: E402

_json(FlexSourceState.storage_json, dict, "Dung lượng Flex")
_json(FlexSourceState.instances_json, list, "Instance Flex")
_json(FlexComponent.props_json, dict, "Thuộc tính linh kiện Flex")
_json(FlexNode.services_json, dict, "Dịch vụ appliance Flex")
