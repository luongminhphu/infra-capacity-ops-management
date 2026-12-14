"""Thu hồi tài nguyên (showback/reclaim.py), SPOF rules X04 / X05, KPI 12 tháng (kpi.py)."""
import datetime as dt

from app.correlation import index, rules
from app.showback.reclaim import pick, ram_candidate, rightsize_ram, rightsize_vcpu
from test_spend_opex import _login, admin, app_  # noqa: F401  (fixtures)

NOW = dt.datetime(2026, 11, 27, 8, 0)


def test_rightsize_vcpu():
    assert rightsize_vcpu(16, 3.0, 25.0) == 2              # ceil(16 × 3 / 25) = 2
    assert rightsize_vcpu(16, 10.0, 25.0) == 7             # ceil(6,4) = 7 → saving 9 vCPU
    assert rightsize_vcpu(4, 1.0, 25.0) == 2               # never below 2
    assert rightsize_vcpu(8, 30.0, 25.0) == 8              # never above today
    assert rightsize_vcpu(8, 10.0, 0) == 8


def test_rightsize_ram():
    assert rightsize_ram(32, 30.0) == 16                   # ceil(32 × 30 / 80) = 12 but never below half (16)
    assert rightsize_ram(32, 50.0) == 20                   # ceil(20)
    assert rightsize_ram(8, 10.0) == 4                     # floor 4 GB
    assert rightsize_ram(16, 90.0) == 16                   # never above today


def test_ram_candidate_gates():
    mem = {"peakPct": 30.0, "trendDays": 29, "totalGB": 31.4}
    on = {"isPoweredOn": True, "ramGB": 32}
    assert ram_candidate(on, mem) == 16
    assert ram_candidate({**on, "isPoweredOn": False}, mem) is None
    assert ram_candidate(on, None) is None                             # no single trusted host
    assert ram_candidate(on, {**mem, "trendDays": 20}) is None         # < 28 days
    assert ram_candidate(on, {**mem, "totalGB": 24.0}) is None         # Zabbix total off by > 10 %
    assert ram_candidate({"isPoweredOn": True, "ramGB": 6}, {**mem, "totalGB": 6.0}) == 4      # cut of exactly 2 GB
    assert ram_candidate({"isPoweredOn": True, "ramGB": 5}, {**mem, "totalGB": 5.0}) is None   # 5 → 4: cut < 2 GB


def _ctx(**kw):

    c = index.Ctx(now=NOW)
    c.fam_ok = {"virtualization": True}
    for k, v in kw.items():
        setattr(c, k, v)
    return c


def _run(rid, c):
    return rules.RULES[rid].fn(c, dict(rules.RULES[rid].params))


def test_pick_raw_usage_and_one_row_per_vm():
    raw = {("vc", "a"): {"vcpu": 8, "cpuUsagePctRaw": 8.34}, ("vc", "b"): {"vcpu": 8, "cpuUsagePctRaw": 2.0}}
    fs = [{"type": "vm_overprovision", "entity": "a", "vcenterKey": "vc"},
          {"type": "vm_overprovision", "entity": "b", "vcenterKey": "vc"}, {"type": "vm_idle", "entity": "b", "vcenterKey": "vc"}]
    got = pick(fs, raw, 100 / 6)
    assert [(k, f["entity"], a) for k, f, a in got] == [("idle", "b", None), ("rightsize", "a", 5)]   # ceil(8 × 8,34 / 16,67) = 5


def test_x04_whole_system_on_one_datastore():
    sys1 = {"code": "SYS-0001", "name": "Core", "criticality": 1, "hasOwner": True}
    sys2 = {"code": "SYS-0002", "name": "Web", "criticality": 3, "hasOwner": True}
    cis = {i: {"name": f"ci{i}", "attrs": {"powerOn": True}} for i in (1, 2, 3, 4, 50, 51)}
    links = [(1, 50, "stored_on", "strong"), (2, 50, "stored_on", "strong"),          # Core: both VMs on DS 50
             (3, 50, "stored_on", "strong"), (4, 51, "stored_on", "strong")]          # Web: spread
    f = _run("X04", _ctx(cis=cis, links=links, systems={1: sys1, 2: sys1, 3: sys2, 4: sys2}))
    assert [(x.subject, x.level, x.ci_id) for x in f] == [("SYS-0001|50", "bad", 50)]


def test_x05_critical_system_with_one_vm():
    cis = {1: {"name": "core-01", "attrs": {"powerOn": True}}, 2: {"name": "core-02", "attrs": {"powerOn": False}},
           3: {"name": "web-01", "attrs": {"powerOn": True}}}
    systems = {1: {"code": "SYS-0001", "name": "Core", "criticality": 2, "hasOwner": True},
               2: {"code": "SYS-0001", "name": "Core", "criticality": 2, "hasOwner": True},
               3: {"code": "SYS-0003", "name": "Web", "criticality": 3, "hasOwner": True}}       # mức 3: no finding
    assert [(x.subject, x.ci_id) for x in _run("X05", _ctx(cis=cis, systems=systems))] == [("SYS-0001", 1)]


def test_reclaim_and_kpi_api(app_, admin):
    from app import kpi
    from app.database import SessionLocal
    from app.models import MetricPoint
    r = admin.get("/api/showback/reclaim")
    assert r.status_code == 200 and set(r.json()["byKind"]) == {"decommission", "idle", "rightsize", "rightsize_ram", "snapshot"}
    assert all("systemId" in g for g in r.json()["bySystem"])             # the page links each group to #/systems?id=
    x = admin.get("/api/showback/reclaim.xlsx")
    assert x.status_code == 200 and x.content[:2] == b"PK"
    with SessionLocal() as db:
        db.query(MetricPoint).filter(MetricPoint.kind == "kpi").delete()
        db.commit()
    assert kpi.maybe_record()["points"] >= 2                             # xcheckOpen + incidentsOpen at least
    with SessionLocal() as db:                                           # no showback prices: no "0 đ" point recorded
        assert not db.query(MetricPoint).filter(MetricPoint.kind == "kpi", MetricPoint.metric == "reclaimSaving").count()
    assert kpi.maybe_record() is None                                    # once per Vietnam day
    h = _login(app_, "viewer1").get("/api/kpi").json()
    assert len(h["months"]) == 12 and len(h["mttrMin"]) == 12 and len(h["slaOnTargetPct"]) == 12
    assert h["series"]["xcheckOpen"][-1] is not None                     # today's point lands in the current month
    with SessionLocal() as db:
        db.query(MetricPoint).filter(MetricPoint.kind == "kpi").delete()
        db.commit()
