"""ICO v2 G10a: health score — fixed events give exact component deductions, a missing source is dropped and the rest rescaled,
cluster / system mapping through the CI graph, daily history point."""
import datetime as dt
import json

from app.healthscore import calc, service
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)

ALL = [c[0] for c in calc.COMPONENTS]


def _e(source, level, title="x"):
    return {"source": source, "level": level, "title": title, "key": f"{source}|{title}|{level}"}


def test_component_deductions_and_levels():
    ev = [_e("capacity", "crit", "cpu"), _e("datastore", "bad", "ds"), _e("dr", "bad", "worm"), _e("incident", "warn", "#1"),
          _e("unknown", "crit"), _e("config", "info")]
    r = calc.score(ev, ALL)
    d = {c["key"]: c["deduction"] for c in r["components"]}
    # capacity 20 × min(1; 0,6 + 0,35) = 19 · backup 20 × 0,35 = 7 · incidents 10 × 0,1 = 1 · unknown source / info ignored
    assert d == {"capacity": 19.0, "contention": 0.0, "config": 0.0, "lifecycle": 0.0, "backup": 7.0, "hardware": 0.0, "incidents": 1.0}
    assert (r["score"], r["level"], r["dropped"]) == (73.0, "warn", [])
    assert [i["title"] for i in r["components"][0]["issues"]] == ["cpu", "ds"]          # worst first: traceable to each event
    many = [_e("hardware", "crit", str(i)) for i in range(5)]
    assert calc.score(many, ALL)["components"][5]["deduction"] == 10.0                  # capped at the component weight
    assert [calc.level_of(x) for x in (85, 84.9, 70, 69.9, 50, 49.9)] == ["ok", "warn", "warn", "bad", "bad", "crit"]


def test_missing_sources_are_dropped_and_rescaled():
    av = ["capacity", "hardware", "incidents"]                    # no VMware reads, no backup module
    r = calc.score([_e("capacity", "crit"), _e("backup", "crit")], av)
    w = {c["key"]: c["weight"] for c in r["components"]}
    assert w == {"capacity": 50.0, "hardware": 25.0, "incidents": 25.0}                  # 20 / 10 / 10 → 100
    assert (r["components"][0]["deduction"], r["score"]) == (30.0, 70.0)                 # 50 × 0,6; backup event ignored
    assert [x["key"] for x in r["dropped"]] == ["contention", "config", "lifecycle", "backup"]


def test_report_maps_events_to_clusters_and_systems(db, monkeypatch):  # noqa: F811
    from app.cmdb.models import Ci, CiLink
    from app.events.models import OpsEventOpen, OpsIncident
    from app.owners.models import System, SystemMember
    monkeypatch.setattr(service, "available", lambda _db: ALL)
    now = dt.datetime(2026, 11, 21)

    def ci(t, name):
        c = Ci(type=t, name=name, source_kind="vcenter", source_key=f"{t}-{name}", status="active", first_seen=now, last_seen=now,
               attrs=json.dumps({"vcenterKey": "vc1"}))
        db.add(c)
        db.flush()
        return c.id
    cl, h1, vm1, vm2, ds = ci("cluster", "PRD"), ci("hypervisor_host", "esx01"), ci("vm", "app01"), ci("vm", "app02"), ci("datastore", "DS1")
    other = ci("cluster", "DEV")
    db.add_all([CiLink(from_ci=h1, to_ci=cl, relation="member_of", source="vcenter", confidence="strong", first_seen=now, last_seen=now),
                CiLink(from_ci=vm1, to_ci=h1, relation="hosted_on", source="vcenter", confidence="strong", first_seen=now, last_seen=now),
                CiLink(from_ci=vm2, to_ci=h1, relation="hosted_on", source="vcenter", confidence="strong", first_seen=now, last_seen=now),
                CiLink(from_ci=vm1, to_ci=ds, relation="stored_on", source="vcenter", confidence="strong", first_seen=now, last_seen=now)])
    s = System(code="SYS-0001", name="Core", name_norm="core", criticality=1, env="prod")
    db.add(s)
    db.flush()
    db.add(SystemMember(ci_id=vm1, system_id=s.id, source="manual"))
    ev = lambda src, lv, cid, k: OpsEventOpen(source=src, event_key=k, ci_id=cid, level=lv, title=k, opened_at=now, last_seen=now)  # noqa: E731
    db.add_all([ev("hardware", "crit", h1, "psu"), ev("datastore", "bad", ds, "ds-full"), ev("contention", "warn", vm2, "ready"),
                ev("config", "bad", other, "ha-off")])
    db.add(OpsIncident(ci_id=vm1, group_key=f"ci:{vm1}", source="backup", title="Backup lỗi", status="open", peak_level="bad", opened_at=now))
    db.commit()
    rep = service.report(db)
    c = {x["name"]: x for x in rep["clusters"]}
    prd = {k["key"]: k["deduction"] for k in c["PRD"]["components"]}
    # hardware 10 × 0,6 · capacity (datastore of app01) 20 × 0,35 · contention 15 × 0,1 · incident on app01 10 × 0,35
    assert (prd["hardware"], prd["capacity"], prd["contention"], prd["incidents"]) == (6.0, 7.0, 1.5, 3.5)
    assert c["PRD"]["score"] == 82.0 and c["PRD"]["vms"] == 2 and c["DEV"]["score"] == 96.5
    sysr = rep["systems"][0]
    keys = {i["key"] for comp in sysr["components"] for i in comp["issues"]}
    assert keys == {"psu", "incident:" + str(db.query(OpsIncident.id).scalar())}          # its VM, its host, its cluster — not app02's
    assert sysr["vms"] == 1


def test_daily_history_point(db, monkeypatch):  # noqa: F811
    from contextlib import contextmanager
    from app.models import MetricPoint
    monkeypatch.setattr(service, "available", lambda _db: ALL)

    @contextmanager
    def same():
        yield db
    monkeypatch.setattr("app.database.SessionLocal", same)
    now = dt.datetime(2026, 11, 21, 5)
    from app.owners.models import System
    db.add(System(code="SYS-0001", name="Core", name_norm="core", criticality=1, env="prod"))
    db.commit()
    assert service.maybe_record(now) == {"points": 1}
    assert service.maybe_record(now + dt.timedelta(hours=3)) is None                  # once a day
    assert db.query(MetricPoint).filter_by(kind="score").one().value == 100.0
    sid = db.query(System.id).scalar()
    assert service.history(db, [f"system:{sid}"], 90, now + dt.timedelta(hours=4))[f"system:{sid}"] == [["2026-11-21", 100.0]]
    # 18:00 UTC = 01:00 on 22/11 in Việt Nam: a new VN day → a second point, labelled 22/11 (not two points on one VN day)
    late = dt.datetime(2026, 11, 21, 18)
    assert service.maybe_record(late) == {"points": 1}
    assert service.maybe_record(dt.datetime(2026, 11, 22, 0, 5)) is None               # still 22/11 in Việt Nam
    assert [d for d, _ in service.history(db, [f"system:{sid}"], 90, late)[f"system:{sid}"]] == ["2026-11-21", "2026-11-22"]
