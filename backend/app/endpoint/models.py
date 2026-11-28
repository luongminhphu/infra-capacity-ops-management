"""Latest Sophos Central state per source (replaced at each sync) + alerts (append, 13 months)."""
from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, Index, Integer, String, Text, UniqueConstraint

from ..models import Base, utcnow
from ..shared.schema import in_check as _in

HEALTH = ("good", "suspicious", "bad", "unknown")
SEVERITIES = ("high", "medium", "low")
PRODUCTS = ("sql_server", "office", "visio", "project", "_reported")     # _reported = endpoint that returned any program row


class EpSourceState(Base):
    __tablename__ = "ep_source_state"
    __table_args__ = (UniqueConstraint("source_key", name="uq_ep_source_state"),)

    id = Column(Integer, primary_key=True)
    source_key = Column(String(64), nullable=False)
    kind = Column(String(16), nullable=False, default="sophos")
    name = Column(String(255), nullable=False)
    tenants = Column(Integer)
    endpoints = Column(Integer)
    alert_cursor = Column(DateTime)                 # newest raisedAt read: next read starts there
    captured_at = Column(DateTime)
    last_ok_at = Column(DateTime)
    last_error = Column(Text)
    last_error_at = Column(DateTime)
    software_at = Column(DateTime)                  # last ATTEMPT of the daily XDR read (also after a failure)
    software_note = Column(Text)                    # why the last read was partial / failed; None = all tenants ok


class EpEndpoint(Base):
    """One managed endpoint (server / computer) of a Sophos tenant; IP / MAC go to net_iface."""
    __tablename__ = "ep_endpoint"
    __table_args__ = (UniqueConstraint("source_key", "endpoint_id", name="uq_ep_endpoint"),
                      CheckConstraint(_in("health", HEALTH), name="ck_ep_endpoint_health"),
                      Index("ix_ep_endpoint_host", "hostname"))

    id = Column(Integer, primary_key=True)
    source_key = Column(String(64), nullable=False)
    tenant_id = Column(String(64))
    endpoint_id = Column(String(64), nullable=False)
    type = Column(String(16))                        # server | computer
    hostname = Column(String(255))
    os_name = Column(String(255))
    os_platform = Column(String(32))
    health = Column(String(12), nullable=False, default="unknown")
    health_services = Column(String(12))
    health_threats = Column(String(12))
    tamper_protection = Column(Boolean)
    products = Column(Text, nullable=False, default="[]")       # JSON ["endpointProtection", "interceptX"…]
    agent_version = Column(String(64))
    isolation = Column(String(16))
    last_seen_at = Column(DateTime)
    first_seen = Column(DateTime, nullable=False, default=utcnow)  # carried over between syncs (P05 waits 30 days)
    captured_at = Column(DateTime, nullable=False, default=utcnow)


class EpAlert(Base):
    __tablename__ = "ep_alert"
    __table_args__ = (UniqueConstraint("source_key", "alert_id", name="uq_ep_alert"),
                      CheckConstraint(_in("severity", SEVERITIES), name="ck_ep_alert_severity"),
                      Index("ix_ep_alert_at", "raised_at"))

    id = Column(Integer, primary_key=True)
    source_key = Column(String(64), nullable=False)
    alert_id = Column(String(64), nullable=False)
    raised_at = Column(DateTime, nullable=False)
    severity = Column(String(8), nullable=False)
    category = Column(String(64))
    type = Column(String(128))
    description = Column(Text)
    endpoint_id = Column(String(64), index=True)
    hostname = Column(String(255))
    captured_at = Column(DateTime, nullable=False, default=utcnow)


class EpSoftware(Base):
    """Licensed program found on an endpoint by the Sophos XDR Data Lake query; replaced per tenant. No FK to ep_endpoint."""
    __tablename__ = "ep_software"
    __table_args__ = (CheckConstraint(_in("product", PRODUCTS), name="ck_ep_software_product"),
                      Index("ix_ep_software_endpoint", "source_key", "endpoint_id"))

    id = Column(Integer, primary_key=True)
    source_key = Column(String(64), nullable=False)
    tenant_id = Column(String(64))
    endpoint_id = Column(String(64), nullable=False)
    hostname = Column(String(255))
    product = Column(String(16), nullable=False)
    name = Column(String(255))
    version = Column(String(64))
    publisher = Column(String(255))
    captured_at = Column(DateTime, nullable=False, default=utcnow)


# JSON kept in Text columns is checked on every ORM write (shared/stored_text.py).
from ..shared.stored_text import json_column as _json  # noqa: E402

_json(EpEndpoint.products, list, "Sản phẩm Sophos đã gán", nullable=False)
