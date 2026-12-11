"""N0b-2a: Flex Appliance page data (flex/service.py) and /api/flex."""
import datetime as dt
import json
from types import SimpleNamespace

import pytest

from app import inbox, metrics
from app.backup import analysis
from app.config import get_settings
from app.database import SessionLocal
from app.flex import FlexConfig, collector, service
from app.flex.models import FlexComponent, FlexNode, FlexSourceState
from app.models import BackupJob, BackupStorageSnapshot, BackupSyncRun, DataSource, MetricPoint
from test_spend_opex import admin, app_  # noqa: F401  (fixtures)

KEY, NBU = "flex-s", "nbu-fx"
TB = 10 ** 12


@pytest.fixture()
def db(app_, admin):
    from app import sources
    s = SessionLocal()

    def wipe():
        for m in (FlexComponent, FlexNode, FlexSourceState):
            s.query(m).delete()
        s.query(MetricPoint).filter(MetricPoint.kind == "flex").delete()
        for m in (BackupJob, BackupStorageSnapshot, BackupSyncRun):
            s.query(m).filter(m.nbu_key == NBU).delete()
        s.query(DataSource).filter(DataSource.kind == "flex").delete()
        s.commit()
        sources.invalidate_cache()
        analysis.invalidate_jobs_cache()
    wipe()
    assert admin.post("/api/admin/sources", json={"kind": "flex", "key": KEY, "name": "Flex test", "demo": True}).status_code == 200
    sources.invalidate_cache()
    collector.sync(s, FlexConfig(key=KEY, name="Flex test", host="", demo=True))
    s.query(MetricPoint).filter(MetricPoint.kind == "flex").delete()
    s.commit()
    yield s
    wipe()
    s.close()


def _src(db):
    return service.report(db, KEY)["sources"][0]


def _set(db, **fields):
    st = db.get(FlexSourceState, KEY)
    for k, v in fields.items():
        setattr(st, k, json.dumps(v) if isinstance(v, (dict, list)) else v)
    db.commit()


def _kinds(src):
    return {i["kind"] for i in src["issues"]}


def test_demo_report_shape(db):
    s = _src(db)
    assert s["state"] == "ok" and s["level"] == "crit" and len(s["nodes"]) == 1
    n = s["nodes"][0]
    assert n["level"] == "crit" and not n["stale"] and n["hwError"] is None
    assert [e["kind"] for e in n["enclosures"]] == ["appliance", "rbods"]
    power = next(t for t in n["enclosures"][0]["types"] if t["type"] == "Power")["components"]
    assert [c["level"] for c in power] == ["ok", "crit"]
    assert {i["title"] for i in s["issues"] if i["kind"] == "component"} == {"Power Supply 2: Failed", "Disk 7: Degraded"}
    assert s["capacity"]["allocatedPct"] == 62.0 and s["capacity"]["level"] == "ok"
    assert len(s["capacity"]["volumes"]) == 6 and "không cho biết phần đã dùng" in s["capacity"]["note"]
    assert any(i["level"] == "crit" and "1 linh kiện Power" in i["text"] for i in s["insights"])
    assert service.report(db, "khong-co")["sources"] == []


def test_real_capacity_case_and_shared_level(db):
    _set(db, storage_json={"capacity": 82003982381219, "allocated": 82521411645939, "available": -517429264720, "reserved": 0, "enclosures": []})
    s = _src(db)
    assert s["capacity"]["allocatedPct"] == 100.6 and s["capacity"]["level"] == "crit"
    assert any(i["kind"] == "capacity" and i["level"] == "crit" for i in s["issues"])
    assert any("100,6 %" in i["text"] and "−481,9 GB" in i["text"] for i in s["insights"])
    inb = [i for i in inbox.flex_items(db) if i["alertKey"].startswith("flexcap|")]
    assert [i["level"] for i in inb] == ["crit"]
    for alloc, level in ((85, "warn"), (91, "bad"), (70, "ok"), (100, "crit")):
        assert service.capacity_level(alloc, 100 - alloc) == level
    assert service.capacity_level(50, -1) == "crit" and service.capacity_level(None, None) == "ok"


def test_hardware_error_node(db):
    n = db.query(FlexNode).one()
    n.hw_error_code, n.hw_last_failed = "V-476-0-30002", dt.datetime.utcnow() - dt.timedelta(days=2)
    db.query(FlexComponent).delete()
    db.commit()
    s = _src(db)
    node = s["nodes"][0]
    assert node["hwError"]["code"] == "V-476-0-30002" and node["level"] == "bad" and node["enclosures"] == []
    assert "hwError" in _kinds(s)
    assert any("V-476-0-30002" in i["text"] for i in s["insights"])
    n.hw_last_failed = dt.datetime.utcnow() - dt.timedelta(days=9)
    db.commit()
    assert _src(db)["nodes"][0]["level"] == "crit"


def test_nbu_pools_match_and_miss(db, monkeypatch):
    s = _src(db)
    assert s["nbuPools"] is None and "nbu.demo.local" in s["nbuNote"]
    real = get_settings()
    cfg = SimpleNamespace(key=NBU, host="nbu.other-domain.test")
    monkeypatch.setattr(service, "get_settings", lambda: SimpleNamespace(flex=real.flex, netbackups=lambda: [cfg]))
    run = BackupSyncRun(nbu_key=NBU, status="ok", started_at=dt.datetime.utcnow(), pool_count=1)
    db.add(run)
    db.flush()
    db.add(BackupStorageSnapshot(run_id=run.id, nbu_key=NBU, name="dp-1", storage_type="PureDisk", total_bytes=100.0, used_bytes=40.0,
                                 high_water_pct=90.0, state="UP", captured_at=dt.datetime.utcnow()))
    db.commit()
    s = _src(db)
    assert s["nbuKey"] == NBU and s["nbuNote"] is None
    assert [(p["name"], p["usedPct"], p["highWaterPct"], p["state"]) for p in s["nbuPools"]] == [("dp-1", 40.0, 90.0, "UP")]


def test_trend_forecast_days_to_full(db):
    _set(db, storage_json={"capacity": 15 * TB, "allocated": 5 * TB, "available": 10 * TB, "enclosures": []})
    now = dt.datetime.utcnow()
    for d in range(5):
        metrics.record(db, "flex", [(KEY, "allocated", (1 + d) * TB)], at=now - dt.timedelta(days=4 - d))
    db.commit()
    t = _src(db)["capacity"]["trend"]
    assert len(t["points"]) == 5 and t["perDayBytes"] == pytest.approx(TB, rel=0.01) and t["daysToFull"] == pytest.approx(10, abs=0.2)
    assert any("Dự báo" in i["text"] and i["level"] == "bad" for i in _src(db)["insights"])
    db.query(MetricPoint).filter(MetricPoint.kind == "flex").delete()
    db.commit()
    assert _src(db)["capacity"]["trend"]["daysToFull"] is None


def _job(i, media, end, client="vm-a"):
    return BackupJob(nbu_key=NBU, job_id=i, category="backup", policy_name="pol", client_name=client, client_key=client, status=129,
                     start_time=end - dt.timedelta(minutes=5), end_time=end, media_server=media)


def test_issue_detail_counts_only_media_servers_of_the_node(db, monkeypatch):
    real = get_settings()
    monkeypatch.setattr(service, "get_settings", lambda: SimpleNamespace(flex=real.flex, netbackups=lambda: [SimpleNamespace(key=NBU, host="nbu.demo.local")]))
    now = dt.datetime.utcnow()
    db.query(FlexComponent).update({"state_since": now - dt.timedelta(hours=1)})
    db.add(BackupSyncRun(nbu_key=NBU, status="ok", started_at=now, pool_count=0))
    db.add_all([_job(1, "media01.demo.local", now - dt.timedelta(minutes=30)), _job(2, "media01", now - dt.timedelta(minutes=20), "vm-b"),
                _job(3, "other-media", now - dt.timedelta(minutes=10)), _job(4, "media01.demo.local", now - dt.timedelta(days=3)),
                _job(5, "other-media", now - dt.timedelta(days=16))])                 # oldest job: the history reaches the baseline window
    db.commit()
    s = _src(db)
    psu = next(i for i in s["issues"] if i["title"].startswith("Power Supply"))
    d = service.issue(db, KEY, psu["id"])
    cj = d["concurrentJobs"]
    assert cj["label"] == "Job lỗi cùng thời gian" and cj["total"] == 2 and cj["baselinePerDay"] == 0.1
    assert {j["client"] for j in cj["sampleJobs"]} == {"vm-a", "vm-b"} and all("ip" in j for j in cj["sampleJobs"])
    assert d["measures"] and any(m["label"] == "Trạng thái (State)" and m["value"] == "Failed" for m in d["measures"])
    assert "support" not in " ".join(d["actions"]).lower() and d["issue"]["since"] is not None
    assert service.issue(db, KEY, "FLX-NOPE") is None and service.issue(db, "none", psu["id"]) is None


def test_actions_never_suggest_writes(db):
    _set(db, storage_json={"capacity": 100, "allocated": 120, "available": -20, "enclosures": []})
    n = db.query(FlexNode).one()
    n.hw_error_code, n.hw_last_failed = "V-1", dt.datetime.utcnow()
    n.last_cached = dt.datetime.utcnow() - dt.timedelta(hours=5)
    db.commit()
    s = _src(db)
    assert {"component", "hwError", "stale", "capacity"} <= _kinds(s)
    for i in s["issues"]:
        d = service.issue(db, KEY, i["id"])
        assert d["actions"] and "support" not in " ".join(d["actions"]).lower()
        if i["kind"] == "hwError":
            assert "V-1" in d["actions"][0]


def test_routes(db, admin, app_):
    from fastapi.testclient import TestClient
    r = admin.get("/api/flex", params={"source": KEY})
    assert r.status_code == 200 and r.json()["sources"][0]["key"] == KEY
    iid = r.json()["sources"][0]["issues"][0]["id"]
    assert admin.get(f"/api/flex/issues/{iid}", params={"source": KEY}).json()["issue"]["id"] == iid
    assert admin.get("/api/flex/issues/FLX-NOPE", params={"source": KEY}).status_code == 404
    assert TestClient(app_).get("/api/flex").status_code == 401


def test_route_hidden_without_backup_feature(db, admin, monkeypatch):
    monkeypatch.setattr("app.features.is_on", lambda f, feat: feat != "backup")
    assert admin.get("/api/flex").status_code == 404


def _psu_issue(db, monkeypatch, since):
    real = get_settings()
    monkeypatch.setattr(service, "get_settings", lambda: SimpleNamespace(flex=real.flex, netbackups=lambda: [SimpleNamespace(key=NBU, host="nbu.demo.local")]))
    now = dt.datetime.utcnow()
    db.query(FlexComponent).update({"state_since": since(now)})
    db.commit()
    psu = next(i for i in _src(db)["issues"] if i["title"].startswith("Power Supply"))
    return now, psu


def test_baseline_window_is_14_days_before_the_start_not_before_since(db, monkeypatch):
    now, psu = _psu_issue(db, monkeypatch, lambda n: n - dt.timedelta(days=200))
    db.add_all([_job(1, "media01", now - dt.timedelta(days=30)),           # before the 14-day window: history exists, job not counted
                _job(2, "media01", now - dt.timedelta(days=10)), _job(3, "media01", now - dt.timedelta(days=20))])
    db.commit()
    start = now - dt.timedelta(days=service.JOB_WINDOW_DAYS)
    cj = service.issue(db, KEY, psu["id"])["concurrentJobs"]
    assert abs(cj["from"] - start) < dt.timedelta(seconds=5) and cj["total"] == 0
    assert cj["baselinePerDay"] == round(1 / service.BASELINE_DAYS, 1)       # only the job 10 days back is inside [start - 14 d, start)


def test_baseline_is_none_when_history_is_shorter_than_the_window(db, monkeypatch):
    now, psu = _psu_issue(db, monkeypatch, lambda n: n - dt.timedelta(hours=3))
    db.add(_job(1, "media01", now - dt.timedelta(hours=1)))
    db.add(_job(2, "media01", now - dt.timedelta(days=5)))
    db.commit()
    cj = service.issue(db, KEY, psu["id"])["concurrentJobs"]
    assert cj["total"] == 1 and cj["baselinePerDay"] is None


def test_read_error_alone_is_a_note_not_an_issue_and_state_text_never_says_none(db):
    n = db.query(FlexNode).one()
    n.error = "timeout"
    c = db.query(FlexComponent).filter(FlexComponent.level.in_(("bad", "crit"))).first()
    c.state = c.status = None
    db.commit()
    s = _src(db)
    assert all(i["ref"] != "error" for i in s["issues"]) and s["nodes"][0]["error"] == "timeout"
    assert all("None" not in i["title"] + i["summary"] for i in s["issues"])


def test_capacity_level_on_rounded_percent_and_no_forecast_when_crit(db):
    assert service.capacity_level(round(89.94, 1), 10) == "warn" and service.capacity_level(round(89.96, 1), 10) == "bad"
    _set(db, storage_json={"capacity": 100 * TB, "allocated": 89.96 * TB, "available": 10 * TB, "enclosures": []})
    assert _src(db)["capacity"]["level"] == "bad"
    _set(db, storage_json={"capacity": 100 * TB, "allocated": 89.94 * TB, "available": 10 * TB, "enclosures": []})
    assert _src(db)["capacity"]["level"] == "warn"
    _set(db, storage_json={"capacity": 10 * TB, "allocated": 12 * TB, "available": -2 * TB, "enclosures": []})
    now = dt.datetime.utcnow()
    for d in range(5):
        metrics.record(db, "flex", [(KEY, "allocated", (8 + d) * TB)], at=now - dt.timedelta(days=4 - d))
    db.commit()
    assert not any("Dự báo" in i["text"] for i in _src(db)["insights"])


def test_fmt_bytes_is_binary_and_keeps_sign():
    assert service.fmt_bytes(1024 ** 3) == "1,0 GB" and service.fmt_bytes(1000 * 1024 ** 3) == "1.000,0 GB"
    assert service.fmt_bytes(2 * 1024 ** 4) == "2,0 TB" and service.fmt_bytes(-512 * 1024 ** 3) == "−512,0 GB"


def test_capacity_of_and_node_reasons_are_the_one_rule(db):
    st = db.get(FlexSourceState, KEY)
    c = service.capacity_of(st)
    assert (c["pct"], c["level"], c["total"], c["allocated"]) == (62.0, "ok", 1000 * TB, 620 * TB)
    st.storage_json = json.dumps({"capacity": 100, "allocated": 120, "available": -20})
    assert service.capacity_of(st)["level"] == "crit" and service.capacity_of(None) is None
    n = db.query(FlexNode).one()
    comps = db.query(FlexComponent).filter_by(node=n.name).all()
    rs = service.node_reasons(n, comps, dt.datetime.utcnow())
    assert sorted((r["kind"], r["level"]) for r in rs) == [("component", "bad"), ("component", "crit")]
    page = {i["id"] for i in _src(db)["issues"] if i["kind"] == "component"}
    assert len(page) == 2


def test_source_goes_stale_when_the_last_good_read_is_old(db):
    assert _src(db)["state"] == "ok"
    db.get(FlexSourceState, KEY).last_ok_at = dt.datetime.utcnow() - dt.timedelta(days=2)
    db.commit()
    s = _src(db)
    assert s["state"] == "stale" and s["level"] == "crit"      # crit from the PSU; stale alone would be warn


def test_concurrent_jobs_counts_only_leaf_failed_backup_jobs(db, monkeypatch):
    now, psu = _psu_issue(db, monkeypatch, lambda n: n - dt.timedelta(hours=3))
    parent = _job(1, "media01", now - dt.timedelta(minutes=30))
    child = _job(2, "media01", now - dt.timedelta(minutes=25), "vm-b")
    child.parent_job_id = 1
    ok = _job(3, "media01", now - dt.timedelta(minutes=20), "vm-c")
    ok.status = 0
    db.add_all([parent, child, ok])
    db.commit()
    cj = service.issue(db, KEY, psu["id"])["concurrentJobs"]
    assert cj["total"] == 1 and cj["sampleJobs"][0]["client"] == "vm-b"
