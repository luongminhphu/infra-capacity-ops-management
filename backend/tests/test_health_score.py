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
    assert rep["outside"] == []                                   # every event above belongs to a cluster / system
    db.add_all([ev("lifecycle", "crit", None, "vcsa"), ev("lifecycle", "warn", None, "tls"), ev("endpoint", "bad", vm1, "sophos")])
    db.commit()
    out = service.report(db)["outside"]          # endpoint on a cluster VM: no component reads it, so it still shows
    assert [(o["source"], o["level"], o["count"], o["sample"]) for o in out] == [("lifecycle", "crit", 2, "vcsa"), ("endpoint", "bad", 1, "sophos")]
    monkeypatch.setattr("app.events.service._hidden_sources", lambda _db: {"lifecycle"})
    assert [o["source"] for o in service.report(db)["outside"]] == ["endpoint"]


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


def test_entity_equals_report_row_for_every_cluster_and_system(db, monkeypatch):  # noqa: F811
    """entity() reads only the CIs / links / events of one row yet returns exactly its report() row."""
    from app.cmdb.models import Ci, CiLink
    from app.events.models import OpsEventOpen
    from app.owners.models import System, SystemMember
    monkeypatch.setattr(service, "available", lambda _db: ALL)
    now = dt.datetime(2026, 11, 21)

    def ci(t, name, status="active"):
        c = Ci(type=t, name=name, source_kind="vcenter", source_key=f"{t}-{name}", status=status, first_seen=now, last_seen=now,
               attrs=json.dumps({"vcenterKey": "vc1"}))
        db.add(c)
        db.flush()
        return c.id

    def link(f, t, rel):
        db.add(CiLink(from_ci=f, to_ci=t, relation=rel, source="vcenter", confidence="strong", first_seen=now, last_seen=now))
    cl1, cl2 = ci("cluster", "A"), ci("cluster", "B")
    ci("cluster", "EMPTY")
    h1, h2, h3, gone = ci("hypervisor_host", "h1"), ci("hypervisor_host", "h2"), ci("hypervisor_host", "h3"), ci("hypervisor_host", "gone", "retired")
    v = [ci("vm", f"vm{i}") for i in range(5)]
    ds1, ds2 = ci("datastore", "DS1"), ci("datastore", "DS2")
    for h, c in ((h1, cl1), (h2, cl1), (h3, cl2), (gone, cl2)):
        link(h, c, "member_of")
    for vm, h in zip(v, (h1, h1, h2, h3, gone)):
        link(vm, h, "hosted_on")
    link(v[0], ds1, "stored_on")
    link(v[3], ds1, "stored_on")
    link(v[3], ds2, "stored_on")
    s1 = System(code="SYS-0001", name="Core", name_norm="core", criticality=1, env="prod")
    s2 = System(code="SYS-0002", name="Edge", name_norm="edge", criticality=2, env="prod")
    s3 = System(code="SYS-0003", name="Off", name_norm="off", criticality=3, env="prod", status="retired")
    db.add_all([s1, s2, s3])
    db.flush()
    for vm, s in ((v[0], s1), (v[3], s1), (v[1], s2), (v[4], s2)):
        db.add(SystemMember(ci_id=vm, system_id=s.id, source="manual"))
    ev = lambda src, lv, cid, k: OpsEventOpen(source=src, event_key=k, ci_id=cid, level=lv, title=k, opened_at=now, last_seen=now)  # noqa: E731
    db.add_all([ev("hardware", "crit", h1, "psu"), ev("datastore", "bad", ds1, "ds1"), ev("datastore", "warn", ds2, "ds2"),
                ev("contention", "warn", v[3], "ready"), ev("config", "bad", cl2, "ha-off"), ev("hardware", "bad", h3, "fan")])
    db.commit()
    rep = service.report(db)
    assert len(rep["clusters"]) == 3 and len(rep["systems"]) == 2
    for c in rep["clusters"]:
        assert service.entity(db, ci=c["ciId"]) == c
    for s in rep["systems"]:
        assert service.entity(db, system=s["id"]) == s
    assert [c["vms"] for c in sorted(rep["clusters"], key=lambda x: x["name"])] == [3, 1, 0]
    assert service.entity(db, ci=h1) is None and service.entity(db, ci=99999) is None          # not a cluster / unknown
    assert service.entity(db, system=s3.id) is None and service.entity(db) is None               # retired / nothing asked


def test_entity_reads_few_rows(db, monkeypatch):  # noqa: F811
    """One cluster = a handful of queries and no scan of unrelated CIs (counted with the SQL event hook)."""
    from sqlalchemy import event
    from app.cmdb.models import Ci
    monkeypatch.setattr(service, "available", lambda _db: ALL)
    now = dt.datetime(2026, 11, 21)
    db.add_all([Ci(type="cluster", name=f"C{i}", source_kind="vcenter", source_key=f"c{i}", status="active", first_seen=now, last_seen=now,
                   attrs="{}") for i in range(30)])
    db.commit()
    cid = db.query(Ci.id).first()[0]
    n = []
    hook = lambda *a: n.append(a[2])  # noqa: E731
    event.listen(db.get_bind(), "before_cursor_execute", hook)
    assert service.entity(db, ci=cid)["name"] == "C0"
    event.remove(db.get_bind(), "before_cursor_execute", hook)
    assert len(n) <= 12 and not any("ci.attrs" in q and "ci.id IN" not in q for q in n)


def test_esxi_lifecycle_counts_for_its_cluster(db, monkeypatch):  # noqa: F811
    """Two hosts of PRD past the end of support = one deduction; a VMSA that is also open on the vCenter counts for PRD and stays outside too."""
    from app.cmdb.models import Ci
    from app.events.models import OpsEventOpen
    from app.lifecycle import service as lifecycle
    from app.lifecycle.models import LifecycleEogs, VmsaAdvisory
    from app.spend.fiscal import today_vn
    monkeypatch.setattr(service, "available", lambda _db: ALL)
    now = dt.datetime(2026, 11, 21)
    esxi = lambda n, cl, v, b: {"product": "esxi", "name": n, "vcenterKey": "vc1", "cluster": cl, "version": v, "build": b}  # noqa: E731
    monkeypatch.setattr(lifecycle, "products", lambda _db: [esxi("e1", "PRD", "7.0.3", "100"), esxi("e2", "PRD", "7.0.3", "100"), esxi("e3", "DEV", "8.0.3", "900"),
                                                            {**esxi("vc1", None, "8.0.3", "100"), "product": "vcenter"}])
    db.add_all([Ci(type="cluster", name=n, source_kind="vcenter", source_key=n, status="active", first_seen=now, last_seen=now, attrs='{"vcenterKey": "vc1"}') for n in ("PRD", "DEV")])
    db.add_all([LifecycleEogs(product="esxi", version="7.0", eogs=today_vn() - dt.timedelta(days=30)),
                VmsaAdvisory(vmsa="VMSA-1", cvss=9.8, product="esxi", version="7.0", fixed_build=500), VmsaAdvisory(vmsa="VMSA-1", cvss=9.8, product="vcenter", version="8.0", fixed_build=500)])
    db.add_all([OpsEventOpen(source="lifecycle", event_key=k, level="bad", title=k, opened_at=now, last_seen=now) for k in ("lc|eogs|esxi|7.0", "lc|vmsa|VMSA-1")])
    db.commit()
    rep = service.report(db)
    c = {x["name"]: x for x in rep["clusters"]}
    life = next(k for k in c["PRD"]["components"] if k["key"] == "lifecycle")
    # 15 × (0,35 + 0,35): VƯỢT NGƯỠNG of the lifecycle page counts as CẢNH BÁO, as in the Inbox
    assert [(i["title"], i["level"]) for i in life["issues"]] == [("2 host ESXi 7.0 đã hết hỗ trợ", "bad"), ("2 host ESXi chưa vá VMSA-1 (CVSS 9.8)", "bad")]
    assert (life["deduction"], c["PRD"]["score"], c["DEV"]["score"]) == (10.5, 89.5, 100.0)
    assert [(o["source"], o["count"], o["sample"]) for o in rep["outside"]] == [("lifecycle", 1, "lc|vmsa|VMSA-1")]
    assert service.entity(db, ci=c["PRD"]["ciId"])["score"] == 89.5
