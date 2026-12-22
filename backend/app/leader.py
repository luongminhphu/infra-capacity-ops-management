"""Coordination between ICO pods (several replicas, RollingUpdate) through PostgreSQL advisory locks.

* Leader: exactly one pod runs the background jobs (vCenter / NetBackup polling, operations alerts,
  retention, spend reminders). Every pod runs `leader_loop()`; the one holding the session-level
  advisory lock LEADER_KEY on its own dedicated connection is the leader. When that pod stops (deploy,
  crash, node loss) PostgreSQL drops its connection and the lock, and another pod takes over within
  RETRY_S seconds. The web API runs on every pod.
* Source lock: a sync of one source (scheduler or the "Đồng bộ ngay" button, on any pod) holds the
  advisory lock (SOURCE_NS, crc32(kind:key)) for its whole duration, on a dedicated connection.

On SQLite (tests, local single-process runs) there is one process: it is always the leader and the
source lock is the in-process one only (collectors/locks.py keeps that part).
"""
import asyncio
import logging
import threading
import zlib
from contextlib import contextmanager
from typing import Any, Callable, Dict, Iterator, Optional

from sqlalchemy import text

logger = logging.getLogger(__name__)

LEADER_NS, LEADER_KEY = 7_410_317, 1           # (int4, int4) form: never collides with the migration lock
SOURCE_NS = 7_410_318
RETRY_S = 15

_state = {"leader": False, "conn": None, "since": None}
_state_lock = threading.Lock()


def _engine():
    from .database import engine
    return engine


def is_postgres() -> bool:
    return _engine().dialect.name == "postgresql"


def is_leader() -> bool:
    if not is_postgres():
        return True
    with _state_lock:
        return bool(_state["leader"])


def status() -> dict:
    pg = is_postgres()
    with _state_lock:                       # not via is_leader(): it takes the same (non-reentrant) lock
        return {"leader": bool(_state["leader"]) if pg else True, "coordinated": pg, "since": _state["since"]}


def _try_acquire() -> bool:
    """One attempt: open a dedicated connection and take the leader lock on it (kept open while leader)."""
    conn = _engine().connect()
    try:
        got = bool(conn.execute(text("SELECT pg_try_advisory_lock(:ns, :k)"), {"ns": LEADER_NS, "k": LEADER_KEY}).scalar())
        conn.commit()                 # end the implicit transaction; the session lock stays
    except Exception:
        conn.close()
        raise
    if not got:
        conn.close()
        return False
    import datetime as dt
    with _state_lock:
        _state.update(leader=True, conn=conn, since=dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z")
    logger.info("This pod is now the ICO leader (background jobs run here)")
    return True


def _still_held() -> bool:
    """The leader connection is alive (a dropped connection means the lock is gone)."""
    with _state_lock:
        conn = _state["conn"]
    if conn is None:
        return False
    try:
        conn.execute(text("SELECT 1")).scalar()
        conn.commit()
        return True
    except Exception:
        return False


heartbeat: Optional[Callable[[], Dict[str, Any]]] = None      # set by collectors/scheduler.py; None = no job loop in this process


def _jobs_alive() -> bool:
    if heartbeat is None:
        return True
    hb = heartbeat()
    return hb.get("reason") == "scheduler_not_started" or bool(hb.get("ok"))


def _drop(reason: str) -> None:
    with _state_lock:
        conn, was = _state["conn"], _state["leader"]
        _state.update(leader=False, conn=None, since=None)
    if conn is not None:
        try:
            conn.close()
        except Exception:
            pass
    if was:
        logger.warning("This pod is no longer the ICO leader (%s)", reason)


def step() -> bool:
    """One election round (also called by tests): keep or try to take leadership. Returns is_leader().
    A leader whose job loop stopped making progress (a step hung: heartbeat stale) gives leadership away, so the
    standby pod takes over the background jobs instead of them staying dead behind a held lock."""
    if not is_postgres():
        return True
    if is_leader():
        if not _still_held():
            _drop("leader connection lost")
        elif not _jobs_alive():
            release()
            logger.error("Background job loop is stuck on this pod: leadership given away")
        return is_leader()
    if not _jobs_alive():                      # a stuck loop must not take leadership back from a healthy pod
        return False
    try:
        _try_acquire()
    except Exception:
        logger.exception("Leader election attempt failed")
    return is_leader()


def release() -> None:
    """Graceful shutdown: give leadership away at once instead of waiting for the connection to time out."""
    with _state_lock:
        conn = _state["conn"]
    if conn is not None:
        try:
            conn.execute(text("SELECT pg_advisory_unlock(:ns, :k)"), {"ns": LEADER_NS, "k": LEADER_KEY})
            conn.commit()
        except Exception:
            pass
    _drop("shutdown")


async def leader_loop() -> None:
    while True:
        await asyncio.to_thread(step)
        await asyncio.sleep(RETRY_S)


async def wait_until_leader(beat=None) -> None:
    """Background jobs call this before each round: standby pods wait here (beating, so readiness stays green)."""
    while not is_leader():
        if beat:
            beat()
        await asyncio.sleep(RETRY_S)


# ---------------------------------------------------------------- maintenance lock (configuration restore)
# Two modes of one advisory lock: background work (poll round, reminders, manual syncs) holds it SHARED for its whole run;
# a configuration restore needs it EXCLUSIVE (try-only: 409 while anything runs), so nothing writes during the restore.
MAINTENANCE_KEY = 2
_maint_n = 0                                     # off PostgreSQL: one process, so a counter is the whole story (-1 exclusive, >= 0 shared runs)
_maint_cond = threading.Condition()
_pg_shared = {"n": 0, "conn": None}              # PostgreSQL: one shared lock per PROCESS, however many runs / threads overlap
_pg_shared_lock = threading.Lock()


def _pg_open(shared: bool):
    """(connection, got): the shared form waits until granted, the exclusive one only tries."""
    conn = _engine().connect()
    try:
        fn = "pg_advisory_lock_shared" if shared else "pg_try_advisory_lock"
        res = conn.execute(text(f"SELECT {fn}(:ns, :k)"), {"ns": LEADER_NS, "k": MAINTENANCE_KEY}).scalar()
        conn.commit()
    except Exception:
        conn.close()
        raise
    return conn, shared or bool(res)


def _pg_close(conn, unlock_fn: Optional[str]) -> None:
    try:
        if unlock_fn:
            conn.execute(text(f"SELECT {unlock_fn}(:ns, :k)"), {"ns": LEADER_NS, "k": MAINTENANCE_KEY})
            conn.commit()
    except Exception:  # noqa: BLE001 — closing the session releases the lock; never hand a held lock back to the pool
        conn.invalidate()
    finally:
        conn.close()


@contextmanager
def maintenance_shared() -> Iterator[bool]:
    """Held by every background run that writes configuration-adjacent data; waits while a restore runs.
    Re-entrant per process (also across threads): only the first run takes the lock, the last one gives it back."""
    global _maint_n
    if is_postgres():
        with _pg_shared_lock:
            if not _pg_shared["n"]:
                _pg_shared["conn"], _ = _pg_open(True)
            _pg_shared["n"] += 1
        try:
            yield True
        finally:
            with _pg_shared_lock:
                _pg_shared["n"] -= 1
                if not _pg_shared["n"]:
                    conn, _pg_shared["conn"] = _pg_shared["conn"], None
                    _pg_close(conn, "pg_advisory_unlock_shared")
        return
    with _maint_cond:
        while _maint_n < 0:
            _maint_cond.wait()
        _maint_n += 1
    try:
        yield True
    finally:
        with _maint_cond:
            _maint_n -= 1
            _maint_cond.notify_all()


@contextmanager
def maintenance_exclusive() -> Iterator[bool]:
    """Yields True when nothing else holds the lock in any mode (the configuration restore); never waits."""
    global _maint_n
    if is_postgres():
        conn, got = _pg_open(False)
        try:
            yield got
        finally:
            _pg_close(conn, "pg_advisory_unlock" if got else None)
        return
    with _maint_cond:
        got = _maint_n == 0
        if got:
            _maint_n = -1
    try:
        yield got
    finally:
        if got:
            with _maint_cond:
                _maint_n = 0
                _maint_cond.notify_all()


# ---------------------------------------------------------------- per-source lock across pods
def source_key(kind: str, key: str) -> int:
    return zlib.crc32(f"{kind}:{key}".encode()) & 0x7FFFFFFF


@contextmanager
def db_source_lock(kind: str, key: str) -> Iterator[bool]:
    """Yields True when this pod holds the cross-pod lock of the source (always True off PostgreSQL)."""
    if not is_postgres():
        yield True
        return
    conn = _engine().connect()
    try:
        got = bool(conn.execute(text("SELECT pg_try_advisory_lock(:ns, :k)"), {"ns": SOURCE_NS, "k": source_key(kind, key)}).scalar())
        conn.commit()
        try:
            yield got
        finally:
            if got:
                try:
                    conn.execute(text("SELECT pg_advisory_unlock(:ns, :k)"), {"ns": SOURCE_NS, "k": source_key(kind, key)})
                    conn.commit()
                except Exception:
                    pass
    finally:
        conn.close()
