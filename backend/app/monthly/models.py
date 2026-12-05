"""Tables of the monthly operations report (ICO v2 G10b)."""
from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, Integer, LargeBinary, String, Text, UniqueConstraint

from sqlalchemy.sql.expression import false, true

from ..models import Base, utcnow
from ..shared.schema import in_check as _in

NOTICE_STATUSES = ("preview", "pending", "sending", "sent", "failed")


class MonthlyReportConfig(Base):
    """Exactly one row (id = 1): Cài đặt → Báo cáo tháng."""
    __tablename__ = "monthly_report_config"
    __table_args__ = (CheckConstraint("id = 1", name="ck_monthly_cfg_single"),)

    id = Column(Integer, primary_key=True)
    enabled = Column(Boolean, nullable=False, default=False)
    dry_run = Column(Boolean, nullable=False, default=True)       # build the mail list, never send
    recipients = Column(Text)                                     # comma separated e-mail addresses
    holidays = Column(Text)                                       # comma separated YYYY-MM-DD, the report skips them
    weekly_enabled = Column(Boolean, nullable=False, default=False, server_default=false())   # weekly digest, independent of the month
    weekly_dry_run = Column(Boolean, nullable=False, default=True, server_default=true())
    updated_by = Column(String(255))
    updated_at = Column(DateTime)


class MonthlyReportRun(Base):
    """The PDF of one month, built once (UNIQUE month: a second pod / a re-run reuses it)."""
    __tablename__ = "monthly_report_run"
    __table_args__ = (UniqueConstraint("month", name="uq_monthly_report_run"),)

    id = Column(Integer, primary_key=True)
    month = Column(String(7), nullable=False)                     # YYYY-MM covered by the report
    pdf = Column(LargeBinary)                                     # written in full (dual write); NULL once blob_jobs released it (BLOB_DB_RELEASE)
    storage_key = Column(String(80))                              # object in the reports bucket; NULL = only `pdf`
    blob_backend = Column(String(8))
    sha256 = Column(String(64))
    headline = Column(String(500))
    built_at = Column(DateTime, nullable=False, default=utcnow)


class MonthlyReportNotice(Base):
    """Outbox: one e-mail per (month, recipient), claimed (pending/failed → sending, own commit) before the SMTP call.
    A crash after the claim leaves it "sending" and it is never resent: at most once."""
    __tablename__ = "monthly_report_notice"
    __table_args__ = (UniqueConstraint("month", "recipient", name="uq_monthly_report_notice"),
                      CheckConstraint(_in("status", NOTICE_STATUSES), name="ck_monthly_notice_status"),
                      CheckConstraint("attempts >= 0", name="ck_monthly_notice_attempts"))

    id = Column(Integer, primary_key=True)
    month = Column(String(7), nullable=False)
    recipient = Column(String(255), nullable=False)
    status = Column(String(8), nullable=False)
    attempts = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    claimed_at = Column(DateTime)
    sent_at = Column(DateTime)
    error = Column(String(300))


class WeeklyDigestNotice(Base):
    """Outbox of the weekly digest: one e-mail per (ISO week, recipient); same claim rules as MonthlyReportNotice."""
    __tablename__ = "weekly_digest_notice"
    __table_args__ = (UniqueConstraint("week", "recipient", name="uq_weekly_digest_notice"),
                      CheckConstraint(_in("status", NOTICE_STATUSES), name="ck_weekly_notice_status"),
                      CheckConstraint("attempts >= 0", name="ck_weekly_notice_attempts"))

    id = Column(Integer, primary_key=True)
    week = Column(String(8), nullable=False)                      # YYYY-Www (ISO)
    recipient = Column(String(255), nullable=False)
    status = Column(String(8), nullable=False)
    attempts = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    claimed_at = Column(DateTime)
    sent_at = Column(DateTime)
    error = Column(String(300))


# CSV kept in a Text column is checked on every ORM write (shared/stored_text.py).
from ..shared.stored_text import csv_column as _csv  # noqa: E402

_csv(MonthlyReportConfig.holidays, "Ngày nghỉ lễ", r"\d{4}-\d{2}-\d{2}")
