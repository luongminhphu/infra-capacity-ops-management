"""T-18: inbox single flight, bulk ack, latest_runs memo per session, poll sleep."""
import datetime as dt
import threading
import time

from app import inbox
from app.collectors.scheduler import sleep_seconds
from app.database import SessionLocal, ensure_schema as init_db
from app.models import InboxAck, User


def _reset(items):
    inbox._cache.update(at=time.monotonic() - inbox.CACHE_SECONDS - 5, items=items, errors=[])


def _run10(monkeypatch, delay=0.3):
    calls = []

    def fake_build(db, today):
        calls.append(1)
        time.sleep(delay)
        inbox._cache.update(at=time.monotonic(), items=[{"k": "new"}], errors=[])
        return [{"k": "new"}], [{"k": "new"}], []
    monkeypatch.setattr(inbox, "_build", fake_build)
    monkeypatch.setattr(inbox, "_shared_get", lambda db: None)
    out = []

    def work():
        t = time.monotonic()
        items, _ = inbox.collect(None, today=dt.date(2026, 1, 1))
        out.append((items, time.monotonic() - t))
    ths = [threading.Thread(target=work) for _ in range(10)]
    [t.start() for t in ths]
    [t.join() for t in ths]
    return calls, out


def test_expired_with_stale_copy_one_build_others_instant(monkeypatch):
    init_db()
    _reset([{"k": "old"}])
    calls, out = _run10(monkeypatch)
    assert len(calls) == 1
    assert sum(1 for items, _ in out if items == [{"k": "old"}]) == 9
    assert all(d < 0.2 for items, d in out if items == [{"k": "old"}])


def test_expired_without_stale_copy_one_build_all_same(monkeypatch):
    init_db()
    _reset(None)
    calls, out = _run10(monkeypatch)
    assert len(calls) == 1
    assert all(items == [{"k": "new"}] for items, _ in out)


def test_bulk_ack_same_as_one_by_one_few_queries():
    from sqlalchemy import event
    from app.database import engine
    from app.routers.home import _ack_many, _ack_one
    init_db()
    keys = [f"k{i}" for i in range(200)]
    u = User(username="ackuser")
    with SessionLocal() as db:
        db.query(InboxAck).filter(InboxAck.username.in_(["ackuser", "ackref"])).delete(synchronize_session=False)
        db.add(InboxAck(username="ackuser", item_key="k0", state="done"))
        db.add(InboxAck(username="ackref", item_key="k0", state="done"))
        db.commit()
        n = []
        ev = lambda *a: n.append(1)  # noqa: E731
        event.listen(engine, "before_cursor_execute", ev)
        _ack_many(db, u, keys, "snooze", dt.date(2026, 12, 1))
        event.remove(engine, "before_cursor_execute", ev)
        assert len(n) <= 5   # read marks, count, update existing, insert new, (evict)
    with SessionLocal() as db:
        ref = User(username="ackref")
        for k in keys:
            _ack_one(db, ref, k, "snooze", dt.date(2026, 12, 1))
        got = lambda name: {r.item_key: (r.state, r.until) for r in db.query(InboxAck).filter_by(username=name)}  # noqa: E731
        assert got("ackuser") == got("ackref") and len(got("ackuser")) == 200


def test_latest_runs_once_per_session():
    from sqlalchemy import event
    from app import data_access
    from app.database import engine
    init_db()
    n = []
    ev = lambda *a: n.append(1)  # noqa: E731
    with SessionLocal() as db:
        event.listen(engine, "before_cursor_execute", ev)
        data_access.latest_runs(db)
        first = len(n)
        data_access.latest_runs(db)
        event.remove(engine, "before_cursor_execute", ev)
    assert first >= 1 and len(n) == first


def test_sleep_compensates_run_time():
    assert sleep_seconds(3600, 10.4) == 3600 - 10.4
    assert sleep_seconds(300, 400) == 60.0              # a round longer than the interval still rests a minute
    assert sleep_seconds(30, 400) == 30.0


def test_stale_copy_too_old_is_not_served(monkeypatch):
    """An old copy past SHARED_SECONDS (a pod idle overnight) is never served: every caller waits for the rebuild."""
    init_db()
    inbox._cache.update(at=time.monotonic() - inbox.SHARED_SECONDS - 5, items=[{"k": "old"}], errors=[])
    calls, out = _run10(monkeypatch)
    assert len(calls) == 1
    assert all(items == [{"k": "new"}] for items, _ in out)


def test_bulk_ack_race_falls_back_instead_of_500(monkeypatch):
    """Two tabs: a key inserted by another request after _ack_many read its marks → per-key fallback, no IntegrityError."""
    from app.routers import home
    init_db()
    with SessionLocal() as db:
        u = db.query(User).first() or User(username="race-user", password_hash="x")
        if u.id is None:
            db.add(u)
            db.commit()
        db.query(InboxAck).filter_by(username=u.username).delete()
        db.commit()
        real = db.query

        def racing_query(*a, **kw):        # first read of the marks, then another session inserts "r1"
            q = real(*a, **kw)
            if a and a[0] is InboxAck and not getattr(racing_query, "done", False):
                racing_query.done = True
                with SessionLocal() as other:
                    other.add(InboxAck(username=u.username, item_key="r1", state="done", created_at=dt.datetime.utcnow()))
                    other.commit()
            return q
        monkeypatch.setattr(db, "query", racing_query)
        home._ack_many(db, u, ["r1", "r2"], "done", None)
        monkeypatch.setattr(db, "query", real)
        keys = {r.item_key for r in db.query(InboxAck).filter_by(username=u.username)}
    assert keys == {"r1", "r2"}
