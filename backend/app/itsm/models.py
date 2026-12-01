"""ServiceDesk Plus requests (ICO v2 G7a, docs/design/ico-v2-plan.md §4 ITSM).

itsm_request keeps one row per request (UNIQUE source + request id), updated in place when SDP changes it; the cleaned
description is stored (≤ 64 KB) so a better parser (G7b) can re-read it without calling SDP again. itsm_source_state keeps
the read cursor and the backfill progress of each source."""
from sqlalchemy import (BigInteger, Boolean, CheckConstraint, Column, Date, DateTime, Float, ForeignKey, Index, Integer, String,
                        Text, UniqueConstraint)

from ..models import Base, utcnow
from ..shared.schema import in_check as _in

REQUEST_KINDS = ("new_vm", "resize", "decommission", "other")
KIND_LABELS = {"new_vm": "Cấp phát mới (VM provisioning)", "resize": "Nâng cấp / tinh chỉnh (VM reconfiguration)",
               "decommission": "Xoá VM (VM Decommission)", "other": "Khác"}
PARSE_STATUSES = ("parsed", "ai", "review", "failed")
CLOSED_WORDS = ("cancel", "reject", "huỷ", "hủy", "từ chối")     # request status words of a cancelled / rejected request


class ItsmSourceState(Base):
    __tablename__ = "itsm_source_state"
    __table_args__ = (UniqueConstraint("source_key", name="uq_itsm_source_state"),)

    id = Column(Integer, primary_key=True)
    source_key = Column(String(64), nullable=False)
    kind = Column(String(16), nullable=False, default="sdp")
    name = Column(String(255), nullable=False)
    cursor_ms = Column(BigInteger)                   # last_updated_time (ms epoch) read up to; None = start of the backfill
    backfill_from = Column(Date)                     # the date the backfill started from (changing it restarts the backfill)
    backfill_done = Column(Boolean, nullable=False, default=False)
    templates = Column(Text)                         # template names the backfill read with (changing them restarts the backfill)
    requests = Column(Integer)                       # rows stored for the source
    captured_at = Column(DateTime)                   # last successful read
    last_ok_at = Column(DateTime)
    last_error = Column(Text)
    last_error_at = Column(DateTime)


class ItsmRequest(Base):
    __tablename__ = "itsm_request"
    __table_args__ = (UniqueConstraint("source_key", "req_id", name="uq_itsm_request"),
                      CheckConstraint(_in("kind", REQUEST_KINDS), name="ck_itsm_request_kind"),
                      CheckConstraint(_in("parse_status", PARSE_STATUSES), name="ck_itsm_request_parse"),     # NULL passes
                      Index("ix_itsm_request_created", "created_at"))

    id = Column(Integer, primary_key=True)
    source_key = Column(String(64), nullable=False)
    req_id = Column(String(32), nullable=False)
    template = Column(String(255))
    subject = Column(String(500))
    kind = Column(String(16), nullable=False, default="other")       # from the template name until G7b reads the body
    requester_name = Column(String(255))
    requester_email = Column(String(255), index=True)
    department = Column(String(255))
    project = Column(String(255))
    system_id = Column(Integer)                                     # G7c: matched business system
    status = Column(String(64))
    approval_status = Column(String(64))
    created_at = Column(DateTime)
    approved_at = Column(DateTime)
    resolved_at = Column(DateTime)
    updated_at = Column(DateTime)
    description = Column(Text)                                      # cleaned HTML (tables kept), ≤ 64 KB
    udf = Column(Text)                                              # JSON of the template's additional fields
    parse_status = Column(String(16))                               # G7b: None = not parsed yet
    confidence = Column(Float)
    reviewed_by = Column(String(255))
    reviewed_at = Column(DateTime)
    unknown_labels = Column(Text)                                   # JSON list (≤ 50): header labels the parser could not map
    reviewed_hash = Column(String(64))                              # sha256 of description when an admin approved the lines
    fetched_at = Column(DateTime, nullable=False, default=utcnow)


LINE_FIELDS = ("vm_name", "env", "os", "vcpu", "ram_gb", "disk_gb", "qty", "project", "ip", "subnet", "backup_policy", "monitoring", "note")
# VM reconfiguration: the As-is configuration next to the To-be one (vcpu / ram_gb / disk_gb) → the change
BEFORE_FIELDS = ("vcpu_before", "ram_gb_before", "disk_gb_before")
STORED_FIELDS = LINE_FIELDS + BEFORE_FIELDS


class ItsmRequestLine(Base):
    """One VM (or one resource change) of a request, read from the body table, by AI (status review) or by a person."""
    __tablename__ = "itsm_request_line"
    __table_args__ = (UniqueConstraint("request_id", "line_no", name="uq_itsm_request_line"),)

    id = Column(Integer, primary_key=True)
    request_id = Column(Integer, ForeignKey("itsm_request.id", ondelete="CASCADE"), nullable=False, index=True)
    line_no = Column(Integer, nullable=False)
    vm_name = Column(String(255))
    env = Column(String(64))
    os = Column(String(128))
    project = Column(String(255))
    ip = Column(String(255))                                        # SDP template columns (VM provisioning / decommission)
    subnet = Column(String(255))
    backup_policy = Column(String(255))
    monitoring = Column(String(255))
    note = Column(String(1000))
    vcpu = Column(Float)
    ram_gb = Column(Float)
    disk_gb = Column(Float)
    qty = Column(Integer, nullable=False, default=1)
    vcpu_before = Column(Float)                                     # As-is (VM reconfiguration); None = not given
    ram_gb_before = Column(Float)
    disk_gb_before = Column(Float)
    raw = Column(Text)                                              # JSON: the cells the line came from


LABEL_STATUSES = ("proposed", "approved", "rejected")
LABEL_SOURCES = ("manual", "learned", "suggested")


class ItsmLabelMap(Base):
    """Label of a body table (normalised with shared.text.norm_text) → standard field. Approved rows add to / override the
    built-in labels of itsm/parse.py; a row with a template wins over the global one ('' = every template). Proposed rows
    wait for an admin and are never applied.
    Uniqueness is (label_norm, template): the old UNIQUE(label_norm) is dropped by database.RETIRED_CHECKS only after
    the new unique index exists, so a pod of the previous release still cannot insert a duplicate global label."""
    __tablename__ = "itsm_label_map"
    __table_args__ = (Index("uq_itsm_label_map_tpl", "label_norm", "template", unique=True),
                      CheckConstraint(_in("field", LINE_FIELDS + ("disk_os_gb", "disk_extra", "ignore")), name="ck_itsm_label_field_v2"),
                      CheckConstraint(_in("status", LABEL_STATUSES), name="ck_itsm_label_status"),
                      CheckConstraint(_in("source", LABEL_SOURCES), name="ck_itsm_label_source"))

    id = Column(Integer, primary_key=True)
    label_norm = Column(String(128), nullable=False)
    field = Column(String(16), nullable=False)
    template = Column(String(255), nullable=False, default="", server_default="")
    status = Column(String(16), nullable=False, default="approved", server_default="approved")
    source = Column(String(16), nullable=False, default="manual", server_default="manual")
    evidence = Column(Integer)
    created_by = Column(String(255))
    created_at = Column(DateTime, nullable=False, default=utcnow)


PROPOSAL_STATUSES = ("pending", "approved", "rejected", "ignored")
PROPOSAL_REASONS = ("learned", "similar", "value_type")


class ItsmLabelEvidence(Base):
    """What one reviewed request says about an unmapped column: this label held this field (agrees) or did not. Rewritten
    per request on every review, so reviewing again never adds up (itsm/learn.py::evidence)."""
    __tablename__ = "itsm_label_evidence"
    __table_args__ = (UniqueConstraint("request_id", "label_norm", "field", "template", name="uq_itsm_label_evidence"),)

    id = Column(Integer, primary_key=True)
    request_id = Column(Integer, ForeignKey("itsm_request.id", ondelete="CASCADE"), nullable=False)
    label_norm = Column(String(128), nullable=False, index=True)
    field = Column(String(16), nullable=False)
    template = Column(String(255), nullable=False, default="", server_default="")
    agrees = Column(Boolean, nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class ItsmLabelProposal(Base):
    """A label an admin may approve (itsm/learn.py::refresh). Kept apart from itsm_label_map: a pod of the previous release
    reads that table without looking at `status`, so a proposal must never sit there. Approve → a row of itsm_label_map."""
    __tablename__ = "itsm_label_proposal"
    __table_args__ = (UniqueConstraint("label_norm", "template", "field", name="uq_itsm_label_proposal"),
                      CheckConstraint(_in("status", PROPOSAL_STATUSES), name="ck_itsm_label_proposal_status"),
                      CheckConstraint(_in("reason", PROPOSAL_REASONS), name="ck_itsm_label_proposal_reason"))

    id = Column(Integer, primary_key=True)
    label_norm = Column(String(128), nullable=False)
    label = Column(String(255), nullable=False)                     # the text as written in a request
    template = Column(String(255), nullable=False, default="", server_default="")
    field = Column(String(16), nullable=False)
    status = Column(String(16), nullable=False, default="pending", server_default="pending")
    reason = Column(String(16), nullable=False)
    score = Column(Float, nullable=False, default=0)
    requests = Column(Integer, nullable=False, default=0)
    examples = Column(Text)                                         # JSON ≤ 3 [{requestId, reqId, values[≤ 3]}]
    decided_by = Column(String(255))
    decided_at = Column(DateTime)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class ItsmRequestCi(Base):
    """A request line ↔ the VM it created / changed / removed (G7c). strong = full name or FQDN (+ created within the request
    window for a new VM); weak = short name only — never used for owner assignment."""
    __tablename__ = "itsm_request_ci"
    __table_args__ = (UniqueConstraint("request_id", "line_no", "ci_id", name="uq_itsm_request_ci"),
                      CheckConstraint(_in("match", ("strong", "weak")), name="ck_itsm_request_ci_match"))

    id = Column(Integer, primary_key=True)
    request_id = Column(Integer, ForeignKey("itsm_request.id", ondelete="CASCADE"), nullable=False, index=True)
    line_no = Column(Integer, nullable=False)
    ci_id = Column(Integer, ForeignKey("ci.id", ondelete="CASCADE"), nullable=False, index=True)
    match = Column(String(8), nullable=False)
    matched_by = Column(String(32), nullable=False)          # name / fqdn / short_name (+ "+window" / "+outside_window" for a new VM)


class ItsmProjectMap(Base):
    """Project (or department) written in requests → business system, confirmed by an admin and reused."""
    __tablename__ = "itsm_project_map"
    __table_args__ = (UniqueConstraint("project_norm", name="uq_itsm_project_map"),)

    id = Column(Integer, primary_key=True)
    project_norm = Column(String(255), nullable=False)
    project = Column(String(255), nullable=False)
    system_id = Column(Integer, ForeignKey("systems.id", ondelete="CASCADE"), nullable=False)
    created_by = Column(String(255))
    created_at = Column(DateTime, nullable=False, default=utcnow)


class ItsmYearPlan(Base):
    """Inputs of next year's infrastructure plan (ICO v2 G8): projects typed for the year + parameters, and the result last
    sent to the budget plan (frozen: the "capacity" Capex line of spend/budget_plan.py is built from it)."""
    __tablename__ = "itsm_year_plan"
    __table_args__ = (UniqueConstraint("year", name="uq_itsm_year_plan"),
                      CheckConstraint("year BETWEEN 2000 AND 2100", name="ck_itsm_year_plan_year"))

    id = Column(Integer, primary_key=True)
    year = Column(Integer, nullable=False)                          # the year planned (next year)
    projects = Column(Text, nullable=False, default="[]")           # JSON [{name, department, cluster, vms, vcpu, ramGB, diskGB}]
    params = Column(Text, nullable=False, default="{}")             # JSON {useFactor, sockets, coresPerSocket, ramGB, unitPrice, targetPct, defaultCluster}
    pushed = Column(Text)                                           # JSON {nodes, amount, title, detail, …} sent to the budget plan
    pushed_at = Column(DateTime)
    pushed_by = Column(String(255))
    updated_by = Column(String(255))
    updated_at = Column(DateTime, nullable=False, default=utcnow)


from ..shared.stored_text import json_column as _json  # noqa: E402

_json(ItsmRequest.udf, dict, "Trường bổ sung của yêu cầu SDP")
_json(ItsmRequest.unknown_labels, list, "Nhãn tiêu đề chưa ánh xạ")
_json(ItsmLabelProposal.examples, list, "Ví dụ của nhãn đề xuất")
_json(ItsmRequestLine.raw, dict, "Ô gốc của dòng yêu cầu")
_json(ItsmYearPlan.projects, list, "Dự án năm sau", nullable=False)
_json(ItsmYearPlan.params, dict, "Tham số kế hoạch năm sau", nullable=False)
_json(ItsmYearPlan.pushed, dict, "Kết quả đã đưa vào kế hoạch ngân sách")
