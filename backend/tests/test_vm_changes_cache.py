"""history.get_vm_changes: cached by (first / last run id per scope, months, clusters, hosts); single compute per key."""
import datetime as dt

from sqlalchemy import event

from app import history
from app.models import SnapshotRun, VmSnapshot
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)


def _run(db, vms):
    now = dt.datetime.utcnow()
    run = SnapshotRun(vcenter_key="vc1", source="live", status="ok", started_at=now, finished_at=now)
    db.add(run)
    db.flush()
    db.add_all(VmSnapshot(run_id=run.id, vcenter_key="vc1", cluster=cl, vm=n, vcpu=4, ram_gb=8, disk_prov_gb=10, captured_at=now)
               for n, cl in vms)
    db.commit()


def _queries(db, fn):
    n = []
    ev = lambda *a: n.append(1)  # noqa: E731
    event.listen(db.get_bind(), "before_cursor_execute", ev)
    try:
        return fn(), len(n)
    finally:
        event.remove(db.get_bind(), "before_cursor_execute", ev)


def test_cache_hit_skips_snapshot_reads_and_new_run_refreshes(db):  # noqa: F811
    _run(db, [("a", "C1"), ("b", "C2")])
    _run(db, [("a", "C1"), ("b", "C2"), ("c", "C1")])
    first, n1 = _queries(db, lambda: history.get_vm_changes(db, ["vc1"], 1))
    assert [r["vm"] for r in first["added"]] == ["c"]
    second, n2 = _queries(db, lambda: history.get_vm_changes(db, ["vc1"], 1))
    assert second is first and n2 == 2 and n1 > n2  # only the 2 cheap run lookups
    _run(db, [("a", "C1"), ("b", "C2"), ("c", "C1"), ("d", "C2")])
    third = history.get_vm_changes(db, ["vc1"], 1)
    assert [r["vm"] for r in third["added"]] == ["c", "d"]


def test_key_includes_clusters(db):  # noqa: F811
    _run(db, [("a", "C1")])
    _run(db, [("a", "C1"), ("c", "C1"), ("d", "C2")])
    assert [r["vm"] for r in history.get_vm_changes(db, ["vc1"], 1, clusters=["C1"])["added"]] == ["c"]
    assert [r["vm"] for r in history.get_vm_changes(db, ["vc1"], 1, clusters=["C2"])["added"]] == ["d"]
    assert len(history.get_vm_changes(db, ["vc1"], 1)["added"]) == 2


def test_window_runs_many_matches_single(db):  # noqa: F811
    t = dt.datetime.utcnow() - dt.timedelta(days=2)
    for key, hrs, st in [("vc1", 0, "ok"), ("vc1", 5, "ok"), ("vc1", 5, "ok"), ("vc2", 1, "ok"), ("vc2", 9, "failed"), (None, 3, "ok")]:
        at = t + dt.timedelta(hours=hrs)
        db.add(SnapshotRun(vcenter_key=key, source="live" if key else "import", status=st, started_at=at, finished_at=at))
    db.commit()
    since = t - dt.timedelta(days=1)
    many = history._window_runs_many(db, ["vc1", "vc2", None, "vc3"], since)
    for k in ["vc1", "vc2", None, "vc3"]:
        one = history._window_runs(db, k, since)
        assert tuple(r and r.id for r in many[k]) == tuple(r and r.id for r in one), k
