"""Test environment: a throw-away SQLite database and one demo NetBackup server,
set before any app module creates the SQLAlchemy engine."""
import datetime
import os
import tempfile

import time_machine

_db = os.path.join(tempfile.mkdtemp(prefix="ico-test-"), "test.db")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_db}")
os.environ.setdefault("SPEND_FILES_DIR", os.path.join(os.path.dirname(_db), "files"))
os.environ.setdefault("JWT_SECRET", "test-secret-0123456789")
os.environ.setdefault("ADMIN_PASSWORD", "Admin12345!")
os.environ.setdefault("ENABLE_SCHEDULER", "false")
os.environ.setdefault("NETBACKUP_1_DEMO", "true")
os.environ.setdefault("NETBACKUP_1_KEY", "nbu-test")
os.environ.setdefault("NETBACKUP_1_HOST", "nbu-master.test.local")

# Much test data is written for the end of 2026, so the suite runs on that day: CI decides whether an image is built and must not
# turn red with the calendar. TEST_NOW=<ISO date> tries another day (some data then no longer fits).
time_machine.travel(datetime.datetime.fromisoformat(os.environ.get("TEST_NOW", "2026-12-15T02:00:00+00:00")), tick=True).start()


import pytest  # noqa: E402
from sqlalchemy import event  # noqa: E402

from app.database import engine as _engine  # noqa: E402

# bcrypt cost 4 (minimum) instead of 12: password hashing dominated the suite; production is unchanged.
import bcrypt as _bcrypt  # noqa: E402
_gensalt = _bcrypt.gensalt
_bcrypt.gensalt = lambda rounds=4, prefix=b"2b": _gensalt(rounds, prefix)


# SCH-11: SQLite leaves foreign keys unenforced unless every connection asks for it. PostgreSQL always
# enforces them, so the tests must too (RESTRICT / CASCADE, orphan rows).
@event.listens_for(_engine, "connect")
def _sqlite_fk_on(dbapi_conn, _record):
    if _engine.dialect.name == "sqlite":
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()


@pytest.fixture(autouse=True)
def _reset_login_throttle():
    """Every test starts with a clean failed-login counter (app/login_guard.py)."""
    from app import login_guard
    from app.database import engine
    from app.models import LoginFailure
    LoginFailure.__table__.create(engine, checkfirst=True)      # first test may run before the app created the schema
    login_guard.reset()
    yield




@pytest.fixture(autouse=True)
def _no_rebuild_thread():
    """A manual sync rebuilds the CI registry in a daemon thread; tests call scheduler.rebuild_derived themselves.
    No `monkeypatch` here: sharing it would delay a test's own undo past other fixtures' teardown."""
    from app.collectors import scheduler
    calls, real = [], scheduler.start_rebuild
    scheduler.start_rebuild = lambda: calls.append(1)
    yield calls
    scheduler.start_rebuild = real


@pytest.fixture(autouse=True)
def _fresh_run_cache():
    """Tests wipe and recreate snapshot runs / backup jobs (SQLite may reuse ids): start each test without cached rows."""
    from app import data_access
    from app.backup import analysis
    from app.documents import service as documents
    documents.invalidate()
    data_access.invalidate_run_cache()
    analysis.invalidate_jobs_cache()
    from app import history
    history._changes_cache.clear()
    history._alias_cache.clear()
    yield
