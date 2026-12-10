"""Coordination between pods: leader election and the cross-pod source lock (PostgreSQL advisory locks).

The PostgreSQL tests run when DATABASE_URL points at PostgreSQL (CI runs SQLite: they are skipped there;
run them with DATABASE_URL=postgresql://… python -m pytest tests/test_leader.py)."""
import asyncio

import pytest
from sqlalchemy import text

from app import leader
from app.collectors import locks
from app.database import engine

pg = pytest.mark.skipif(engine.dialect.name != "postgresql", reason="needs PostgreSQL (advisory locks)")


@pytest.fixture(autouse=True)
def _reset():
    leader.release()
    yield
    leader.release()


def _other_pod_try(ns, key):
    """What another pod sees: its own connection trying the same advisory lock."""
    with engine.connect() as c:
        got = bool(c.execute(text("SELECT pg_try_advisory_lock(:ns, :k)"), {"ns": ns, "k": key}).scalar())
        if got:
            c.execute(text("SELECT pg_advisory_unlock(:ns, :k)"), {"ns": ns, "k": key})
        c.commit()
        return got


def test_sqlite_single_process_is_always_leader():
    if engine.dialect.name == "postgresql":
        pytest.skip("SQLite behaviour")
    assert leader.is_leader() and leader.step() and leader.status()["coordinated"] is False
    with leader.db_source_lock("vcenter", "vc1") as got:
        assert got is True


@pg
def test_one_leader_at_a_time_and_handover_on_release():
    assert leader.step() is True and leader.status()["leader"] is True
    assert _other_pod_try(leader.LEADER_NS, leader.LEADER_KEY) is False       # pod B cannot become leader
    assert leader.step() is True                                              # still held next round
    leader.release()                                                          # pod A shuts down
    assert leader.is_leader() is False
    assert _other_pod_try(leader.LEADER_NS, leader.LEADER_KEY) is True        # pod B takes over at once


@pg
def test_leader_lost_when_connection_dies():
    assert leader.step()
    with engine.connect() as c:                                               # e.g. DB failover / network cut
        pid = leader._state["conn"].execute(text("SELECT pg_backend_pid()")).scalar()
        leader._state["conn"].commit()
        c.execute(text("SELECT pg_terminate_backend(:p)"), {"p": pid})
        c.commit()
    assert leader.step() is False or leader.is_leader()                       # dropped, or re-elected on a new connection
    assert leader.step() is True                                              # alone: elected again


@pg
def test_source_lock_across_pods():
    with locks.source_lock("vcenter", "vc-a"):
        assert _other_pod_try(leader.SOURCE_NS, leader.source_key("vcenter", "vc-a")) is False
        # same source from another pod (other connection, other thread state): SourceBusy
        with leader.db_source_lock("vcenter", "vc-b") as got_b:
            assert got_b is True                                              # another source is free
    assert _other_pod_try(leader.SOURCE_NS, leader.source_key("vcenter", "vc-a")) is True


@pg
def test_source_busy_when_another_pod_holds_it():
    with engine.connect() as other:                                           # pod B is syncing vc-x
        other.execute(text("SELECT pg_advisory_lock(:ns, :k)"), {"ns": leader.SOURCE_NS, "k": leader.source_key("vcenter", "vc-x")})
        other.commit()
        with pytest.raises(locks.SourceBusy):
            with locks.source_lock("vcenter", "vc-x"):
                pass
        other.execute(text("SELECT pg_advisory_unlock(:ns, :k)"), {"ns": leader.SOURCE_NS, "k": leader.source_key("vcenter", "vc-x")})
        other.commit()
    with locks.source_lock("vcenter", "vc-x"):                                # free again
        pass


def test_standby_pod_waits_and_keeps_beating(monkeypatch):
    beats = []
    flags = iter([False, False, True])
    monkeypatch.setattr(leader, "is_leader", lambda: next(flags))
    monkeypatch.setattr(leader, "RETRY_S", 0)
    asyncio.run(leader.wait_until_leader(lambda: beats.append(1)))
    assert len(beats) == 2


@pg
def test_stuck_job_loop_gives_leadership_away_and_does_not_take_it_back(monkeypatch):
    assert leader.step() is True
    monkeypatch.setattr(leader, "_jobs_alive", lambda: False)               # a step hung: heartbeat stale
    assert leader.step() is False                                           # released for the standby pod
    assert _other_pod_try(leader.LEADER_NS, leader.LEADER_KEY) is True
    assert leader.step() is False                                           # and not re-taken while still stuck


def test_maintenance_shared_is_shared_exclusive_is_alone():
    with leader.maintenance_shared(), leader.maintenance_shared():
        with leader.maintenance_exclusive() as got:
            assert got is False
    with leader.maintenance_exclusive() as got:
        assert got is True
        with leader.maintenance_exclusive() as again:
            assert again is False
    with leader.maintenance_exclusive() as got:
        assert got is True


def test_shared_waits_for_exclusive():
    import threading
    entered = threading.Event()

    def background():
        with leader.maintenance_shared():
            entered.set()

    with leader.maintenance_exclusive() as got:
        assert got
        t = threading.Thread(target=background)
        t.start()
        assert not entered.wait(0.5)                                          # held back while the restore runs
    assert entered.wait(5)
    t.join()


@pg
def test_maintenance_lock_across_pods():
    with leader.maintenance_shared():
        assert _other_pod_try(leader.LEADER_NS, leader.MAINTENANCE_KEY) is False      # another pod's restore cannot start
        with engine.connect() as c:                                                   # another pod's background run can
            assert c.execute(text("SELECT pg_try_advisory_lock_shared(:ns, :k)"), {"ns": leader.LEADER_NS, "k": leader.MAINTENANCE_KEY}).scalar()
            c.execute(text("SELECT pg_advisory_unlock_shared(:ns, :k)"), {"ns": leader.LEADER_NS, "k": leader.MAINTENANCE_KEY})
            c.commit()
    assert _other_pod_try(leader.LEADER_NS, leader.MAINTENANCE_KEY) is True            # released with the run
    with leader.maintenance_exclusive():
        with engine.connect() as c:
            assert not c.execute(text("SELECT pg_try_advisory_lock_shared(:ns, :k)"), {"ns": leader.LEADER_NS, "k": leader.MAINTENANCE_KEY}).scalar()
            c.commit()


def test_maintenance_shared_nested_across_threads():
    import threading
    inside, leave = threading.Event(), threading.Event()

    def background():
        with leader.maintenance_shared():
            inside.set()
            leave.wait(5)

    t = threading.Thread(target=background)
    with leader.maintenance_shared():
        t.start()
        assert inside.wait(5)
        with leader.maintenance_shared():                                     # nested run, other thread still inside
            pass
        with leader.maintenance_exclusive() as got:
            assert got is False
    with leader.maintenance_exclusive() as got:                               # the other thread still holds its run
        assert got is False
    leave.set()
    t.join()
    with leader.maintenance_exclusive() as got:
        assert got is True


@pg
def test_maintenance_shared_uses_one_connection_per_process():
    with leader.maintenance_shared():
        conn = leader._pg_shared["conn"]
        with leader.maintenance_shared():
            assert leader._pg_shared["conn"] is conn and leader._pg_shared["n"] == 2
        assert _other_pod_try(leader.LEADER_NS, leader.MAINTENANCE_KEY) is False
    assert leader._pg_shared["conn"] is None
    assert _other_pod_try(leader.LEADER_NS, leader.MAINTENANCE_KEY) is True
