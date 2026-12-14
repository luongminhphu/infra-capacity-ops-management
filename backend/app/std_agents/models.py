"""Latest standard-agent state per source (Elastic Fleet / Patch Manager Plus), replaced at each sync."""
from sqlalchemy import CheckConstraint, Column, Date, DateTime, Integer, String, Text, UniqueConstraint

from ..models import Base, utcnow
from ..shared.schema import in_check

AGENT_CODES = ("hsoc", "sophos", "pmp", "sdp")      # columns of the compliance matrix (std_agents/compliance.AGENTS)
EXEMPT_AGENTS = AGENT_CODES + ("all",)              # "all" = appliance: not applicable to every column


class StdAgentSourceState(Base):
    __tablename__ = "std_agent_source_state"

    source_key = Column(String(64), primary_key=True)
    kind = Column(String(16), nullable=False)
    name = Column(String(255), nullable=False)
    version = Column(String(32))
    agent_count = Column(Integer)
    last_ok_at = Column(DateTime)
    last_error = Column(Text)
    last_error_at = Column(DateTime)


class StdAgentHost(Base):
    __tablename__ = "std_agent_host"
    __table_args__ = (UniqueConstraint("source_key", "agent_id", name="uq_std_agent_host"),)

    id = Column(Integer, primary_key=True)
    source_key = Column(String(64), nullable=False)
    kind = Column(String(16), nullable=False)
    agent_id = Column(String(128), nullable=False)
    hostname = Column(String(255))
    fqdn = Column(String(255))
    ips_json = Column(Text, nullable=False, default="[]")
    macs_json = Column(Text, nullable=False, default="[]")
    os = Column(String(255))
    version = Column(String(32))
    status = Column(String(16), nullable=False, default="unknown")        # Fleet status / PMP live status (online | offline | degraded | orphaned …); a note only, contact age decides
    last_checkin = Column(DateTime)                                       # naive UTC
    first_seen = Column(DateTime, nullable=False, default=utcnow)
    match_candidates = Column(Text)                                       # JSON list of up to 5 VM names while ambiguous, else NULL
    match_state = Column(String(16))                                      # matched | pinned | ambiguous | none | workstation; NULL = CI build pending


class StdAgentExemption(Base):
    """A VM (CI) excused from one standard agent, with a reason and an optional end date (admin-written)."""
    __tablename__ = "std_agent_exemption"
    __table_args__ = (UniqueConstraint("ci_id", "agent", name="uq_std_agent_exemption"),
                      CheckConstraint(in_check("agent", EXEMPT_AGENTS), name="ck_std_agent_exemption_agent"))

    id = Column(Integer, primary_key=True)
    ci_id = Column(Integer, nullable=False, index=True)
    agent = Column(String(16), nullable=False)
    reason = Column(String(500), nullable=False)
    created_by = Column(String(255))
    created_at = Column(DateTime, nullable=False, default=utcnow)
    expires_on = Column(Date)


from ..shared.stored_text import json_column as _json  # noqa: E402

_json(StdAgentHost.ips_json, list, "IP agent", nullable=False)
_json(StdAgentHost.macs_json, list, "MAC agent", nullable=False)
_json(StdAgentHost.match_candidates, list, "VM ứng viên")
