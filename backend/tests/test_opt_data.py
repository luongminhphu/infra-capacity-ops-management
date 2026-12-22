"""OPT-1: the faster history / snapshot-write / purge paths give exactly what the plain ones gave."""
import datetime as dt
import random

import pytest
from sqlalchemy import create_engine, event, insert
from sqlalchemy.orm import sessionmaker

from app import capacity, history, metrics
from app.database import Base
from app.models import BackupJob, ClusterAggregate, HostSnapshot, MetricRollup, SnapshotRun, VmSnapshot
from app.shared.bulk import insert_rows


@pytest.fixture()
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine)() as s:
        yield s


def _every_run(db, since, *conds):
    """The rows the old code read: every good run, oldest first; get_resource_history itself keeps the last one per day."""
    return (db.query(*history.TREND_COLUMNS).join(SnapshotRun, SnapshotRun.id == ClusterAggregate.run_id)
            .filter(ClusterAggregate.captured_at >= since, SnapshotRun.status == "ok", *conds)
            .order_by(ClusterAggregate.captured_at, ClusterAggregate.run_id, ClusterAggregate.id).all())


def _fill(db, seed):
    rnd, now = random.Random(seed), dt.datetime.utcnow()
    for back in range(1, 12):
        day = (now - dt.timedelta(days=back)).date()
        for vc in ("vc1", "vc2", None):
            # 17:00 UTC = midnight in Vietnam; the repeated time is a tie between two runs
            for hh, mm, us in ((0, 5, 0), (16, 59, 999999), (17, 0, 0), (17, 0, 0), (17, 0, 1), rnd.choice([(3, 0, 0), (23, 59, 59)])):
                at = dt.datetime.combine(day, dt.time(hh, mm, 0, us))
                run = SnapshotRun(vcenter_key=vc, source="live", status="error" if rnd.random() < .15 else "ok", started_at=at, finished_at=at)
                db.add(run)
                db.flush()
                names = [rnd.choice(["OLD", "NEW"]), "C2"] + (["C2"] if vc is None else [])     # an import may repeat a cluster name
                for c in names:
                    db.add(ClusterAggregate(run_id=run.id, vcenter_key=vc, cluster=c, captured_at=at, host_count=rnd.randint(1, 9),
                                            vm_count=rnd.randint(1, 99), used_vcpu=rnd.randint(1, 900), total_logical_cores=rnd.randint(1, 900),
                                            used_ram_gb=rnd.randint(1, 900), total_ram_gb=rnd.randint(1, 900)))
    db.commit()


@pytest.mark.parametrize("seed", range(6))
def test_history_equals_the_full_read(db, monkeypatch, seed):
    _fill(db, seed)
    monkeypatch.setattr(history, "cluster_aliases_for_window", lambda *a, **k: {("vc1", "OLD"): "NEW", ("import", "OLD"): "NEW"})
    fast = history.daily_latest
    assert len(fast(db, dt.datetime(2000, 1, 1))) < len(_every_run(db, dt.datetime(2000, 1, 1))) / 2
    for scope, group, imported, clusters in ((None, "vcenter", True, None), (None, "cluster", True, None), (None, "cluster", False, None),
                                             (["vc1"], "cluster", True, None), (["vc1", "vc2"], "vcenter", True, ["NEW"])):
        got = []
        for read in (_every_run, fast):
            monkeypatch.setattr(history, "daily_latest", read)
            out = history.get_resource_history(db, scope, 3, group, capacity.Policy(), include_import=imported, clusters=clusters)
            got.append({k: v for k, v in out.items() if k not in ("since", "until")})       # the time of the call
        assert got[0] == got[1] and got[0]["groups"]


def test_renames_of_two_runs_are_worked_out_once(db, monkeypatch):
    at = dt.datetime.utcnow() - dt.timedelta(days=5)
    for d in (0, 1):
        t = at + dt.timedelta(days=d)
        db.add(SnapshotRun(vcenter_key="alias-once", source="live", status="ok", started_at=t, finished_at=t))
    db.commit()
    calls = []
    monkeypatch.setattr(history, "detect_renames", lambda a, b: calls.append(1) or {"clusterAlias": {"A": "B"}})
    for _ in range(3):
        assert history.cluster_aliases_for_window(db, ["alias-once"], at - dt.timedelta(days=1)) == {("alias-once", "A"): "B"}
    assert len(calls) == 1


def _rows(db, model):
    cols = [c.key for c in model.__table__.columns if c.key not in ("id", "run_id")]
    return [tuple(getattr(r, c) for c in cols) for r in db.query(model).order_by(model.id)]


def test_insert_rows_stores_what_the_orm_insert_stored(db):
    now = dt.datetime(2026, 12, 1)
    run = SnapshotRun(vcenter_key="vc1", source="live", status="ok", started_at=now, finished_at=now)
    db.add(run)
    db.commit()
    common = {"run_id": run.id, "vcenter_key": "vc1", "captured_at": now}
    vms = [{**common, "cluster": None if i == 3 else "C1", "vm": f"vm{i}", "host": None if i % 2 else "h1", "vcpu": None if i % 3 == 0 else 4,
            "datastore": None if i % 4 == 0 else "DS1", "is_powered_on": None if i == 5 else False, "power_state": None if i == 6 else "Powered Off",
            "ip_address": f"10.0.0.{i}" if i % 5 else None, "disk_used_gb": 0} for i in range(40)]
    hosts = [{**common, "cluster": "C1", "host": f"h{i}", "cores": None if i else 32, "status": None, "vendor": "Dell" if i % 2 else None} for i in range(6)]
    jobs = [{"nbu_key": "n", "job_id": i, "updated_at": now, "category": None if i % 2 else "nas", "client_name": None if i % 3 else "c"} for i in range(9)]
    clusters = [{**common, "cluster": f"C{i}", "used_vcpu": None if i else 7, "cpu_pct": None if i % 2 else 50.5} for i in range(6)]
    sent = []
    event.listen(db.get_bind(), "before_cursor_execute", lambda c, cur, s, p, ctx, many: sent.append(s) if s.startswith("INSERT") else None)
    for model, rows in ((VmSnapshot, vms), (HostSnapshot, hosts), (ClusterAggregate, clusters), (BackupJob, jobs)):
        db.execute(insert(model), rows)
        old = _rows(db, model)
        db.query(model).delete()
        sent.clear()
        insert_rows(db, model, rows)
        assert _rows(db, model) == old
        assert len(sent) == 1, "one executemany batch"
    assert db.query(VmSnapshot).filter_by(vm="vm0").one().datastore == "UNKNOWN"


def test_first_and_last_seen_of_the_asked_vms_only(db):
    t0 = dt.datetime(2026, 12, 1)
    for d in range(3):
        run = SnapshotRun(vcenter_key=None, source="import", status="ok", started_at=t0, finished_at=t0)
        db.add(run)
        db.flush()
        insert_rows(db, VmSnapshot, [{"run_id": run.id, "vcenter_key": k, "cluster": "C", "vm": f"vm{i}", "captured_at": t0 + dt.timedelta(days=d + (k is not None))}
                                     for i in range(600) for k in (None, "vc1")])
    for key, first in ((None, t0), ("vc1", t0 + dt.timedelta(days=1))):       # > 500 names: two queries; scopes stay apart
        got = history._seen_span(db, VmSnapshot.vm, key, t0, {f"vm{i}" for i in range(550)} | {"gone"})
        assert got == {f"vm{i}": (first, first + dt.timedelta(days=2)) for i in range(550)}
    assert history._seen_span(db, VmSnapshot.vm, None, t0 + dt.timedelta(days=1), {"vm1"})["vm1"][0] == t0 + dt.timedelta(days=1)
    assert history._seen_span(db, VmSnapshot.vm, None, t0, set()) == {}


def test_metric_purge_walks_the_range_index(db):
    now = dt.datetime.utcnow()
    for i, days in enumerate((400, 1, 200, 2)):
        db.add(MetricRollup(kind="k", entity=str(i), metric="m", period="hour", start=now - dt.timedelta(days=days), count=1, sum=1, min=1, max=1, last=1))
    db.commit()
    sent = []
    event.listen(db.get_bind(), "before_cursor_execute", lambda c, cur, s, p, ctx, many: sent.append(s))
    assert metrics.purge_metrics(db, now)["purgedHour"] == 2
    assert {r.entity for r in db.query(MetricRollup)} == {"1", "3"}
    assert not [s for s in sent if "ORDER BY metric_rollups.id" in s]
