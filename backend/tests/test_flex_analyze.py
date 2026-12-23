"""FX-1: Flex per-node analysis (flex/analyze.py pure + service._analysis on the test database)."""
import datetime as dt
from types import SimpleNamespace

from app.backup.diagnose import flex_type_matches
from app.config import get_settings
from app.flex import analyze, service
from app.models import BackupJob, BackupSyncRun
from app.outage.models import OutageStorageUnit
from app.timeutil import to_vn_date
from test_flex_service import KEY, NBU, db  # noqa: F401  (fixture)
from test_spend_opex import admin, app_  # noqa: F401  (fixtures)

NOW = dt.datetime(2026, 12, 14, 5, 0)           # 12:00 on 14/12 in Vietnam
TODAY = to_vn_date(NOW)
FULL_SYNC = {TODAY - dt.timedelta(days=k) for k in range(14)}
POOL = {"name": "dp-1", "usedPct": 99.0, "highWaterPct": 98.0, "state": "UP", "status": "bad", "capturedAt": NOW, "fill": {"daysToHwm": None}}


def _jobs(n, status=129, ago=0, stu="stu-1", clients=1):
    return [{"endTime": NOW - dt.timedelta(days=ago, minutes=i), "status": status, "storageUnit": stu, "mediaServer": "media01",
             "clientKey": f"c{i % clients}"} for i in range(n)]


def _node(failed=(), sync=FULL_SYNC, **kw):
    return {"node": "n1", "nbuKey": "nbu", "mediaServers": ["media01"], "failed": list(failed), "syncDays": set(sync), "components": [], "hwError": None,
            "pools": [], "unitPool": {}, "instancesBad": [], **kw}


def _run(**kw):
    return analyze.analyze([_node(**kw)], NOW)["nodes"][0]


def test_129_with_full_pool_is_current_only_cause_and_84_without_pool_is_code_only():
    n = _run(failed=_jobs(12, 129, clients=3), pools=[POOL], unitPool={"stu-1": "dp-1"})
    g = n["groups"][0]
    assert (g["group"], g["scope"], g["jobs7"], g["jobsPrev7"], g["clients7"], g["level"]) == ("storage", "stu-1", 12, 0, 3, "bad")
    assert g["cause"].startswith("Disk pool dp-1 chạm ngưỡng") and g["confidence"] == "current_only"
    assert g["evidence"][0]["kind"] == "pool" and "99,0%" in g["evidence"][0]["text"] and g["topCodes"][0]["code"] == 129
    assert any(r["title"].startswith("Disk pool dp-1 chạm ngưỡng") and r["level"] == "bad" for r in n["recommendations"])
    g2 = _run(failed=_jobs(3, 84))["groups"][0]
    assert g2["confidence"] == "code_only" and "chưa có bằng chứng" in g2["cause"] and g2["evidence"] == [] and g2["level"] == "warn"


def test_hardware_is_evidence_never_a_cause():
    comps = [{"type": "Disk", "id": "Disk 7", "state": "Degraded", "level": "bad", "since": NOW},
             {"type": "PSU", "id": "PSU 2", "state": "Failed", "level": "crit", "since": NOW}]
    g = _run(failed=_jobs(4, 84), components=comps)["groups"][0]
    assert [e["kind"] for e in g["evidence"]] == ["flex"] and "Disk 7" in g["evidence"][0]["text"] and "không phải nguyên nhân" in g["evidence"][0]["text"]
    assert g["confidence"] == "code_only" and "Disk" not in g["cause"]
    assert not flex_type_matches("storage", "PSU") and not flex_type_matches("storage", "Power Supply Fan") and flex_type_matches("client", "NIC")
    g = _run(failed=_jobs(4, 84), hwError={"code": "V-1", "since": NOW})["groups"][0]
    assert g["evidence"][0]["kind"] == "hwError" and g["confidence"] == "code_only"


def test_pool_down_and_unknown_state():
    down = dict(POOL, usedPct=10.0, state="down")
    g = _run(failed=_jobs(2, 2074), pools=[down], unitPool={"stu-1": "dp-1"})["groups"][0]
    assert g["cause"] == "Disk pool dp-1 DOWN" and g["confidence"] == "current_only"
    recs = _run(failed=_jobs(2, 2074), pools=[down], unitPool={"stu-1": "dp-1"})["recommendations"]
    assert [r["action"] for r in recs if "dp-1" in r["title"]] == [analyze.DOWN_ACTION]
    idle = _run(pools=[dict(POOL, usedPct=99.0)])["recommendations"]           # over the high-water mark without failed jobs
    assert [(r["level"], r["title"], r["action"]) for r in idle] == [("bad", "Disk pool dp-1 đã vượt ngưỡng high-water", analyze.FULL_ACTION)]
    g = _run(failed=_jobs(2, 2074), pools=[dict(down, state=None)], unitPool={"stu-1": "dp-1"})["groups"][0]
    assert g["confidence"] == "code_only"


def test_trend_up_down_flat_and_missing_day():
    t = lambda a, b, **k: _run(failed=_jobs(a) + _jobs(b, ago=8), **k)["trend"]  # noqa: E731
    assert (t(12, 4)["direction"], t(12, 4)["last7"], t(12, 4)["prev7"]) == ("up", 12, 4)
    assert t(2, 10)["direction"] == "down" and t(6, 5)["direction"] == "flat"
    miss = t(12, 4, sync=FULL_SYNC - {TODAY - dt.timedelta(days=3)})
    assert t(12, 4)["text"] == "7 ngày qua 12 job lỗi so với 4 của 7 ngày trước — Tăng."
    assert miss["direction"] is None and miss["text"].startswith("Chưa đủ dữ liệu: thiếu 1 ngày")
    assert miss["direction"] is None and miss["missingDays"] == [(TODAY - dt.timedelta(days=3)).isoformat()]


def test_window_196_recommends_schedule_only_when_rising():
    rise = _run(failed=_jobs(12, 196) + _jobs(2, 196, ago=8))
    assert any(r["title"] == "Gợi ý xem xét lịch / cửa sổ backup các policy của media01" for r in rise["recommendations"])
    gap = _run(failed=_jobs(12, 196), sync=FULL_SYNC - {TODAY - dt.timedelta(days=10)})   # prev7 unknown: no "rising" claim
    assert gap["trend"]["direction"] is None and not any("lịch" in r["title"] for r in gap["recommendations"])
    flat = _run(failed=_jobs(6, 196) + _jobs(5, 196, ago=8))
    assert not any("lịch" in r["title"] for r in flat["recommendations"])


def test_pool_near_hwm_hardware_and_instance_recommendations():
    pool = dict(POOL, usedPct=80.0, status="warn", fill={"daysToHwm": 20, "dateHwm": "2027-01-03"})
    comps = [{"type": "PSU", "id": "PSU 2", "state": "Failed", "level": "crit", "since": NOW}]
    n = _run(pools=[pool], unitPool={"stu-1": "dp-1"}, components=comps, instancesBad=["media-inst"])
    assert n["groups"] == [] and [r["level"] for r in n["recommendations"]] == ["crit", "warn", "warn"]
    assert {r["title"] for r in n["recommendations"]} == {"PSU 2: Failed", "Disk pool dp-1 sắp chạm ngưỡng high-water", "Instance không ONLINE"}
    assert "Kiểm tra nguồn điện" in n["recommendations"][0]["action"] and len(analyze.LIMITS) == 3
    why = next(r["why"] for r in n["recommendations"] if "dp-1" in r["title"])
    assert why.endswith("Dự báo chạm ngưỡng: 20 ngày (03/01/2027).")
    ok = _run(pools=[dict(pool, status="ok")])                  # the admin's thresholds say fine: no recommendation
    assert ok["recommendations"] == [] and ok["pools"][0]["overHwm"] is False and ok["pools"][0]["down"] is False


def test_service_report_has_analysis_without_nbu_and_with_it(db,  # noqa: F811
                                                               monkeypatch):
    assert service.report(db, KEY)["sources"][0]["analysis"] is None
    real = get_settings()
    monkeypatch.setattr(service, "get_settings", lambda: SimpleNamespace(flex=real.flex, netbackups=lambda: [SimpleNamespace(key=NBU, host="nbu.demo.local")]))
    now = dt.datetime.utcnow()
    db.add(BackupSyncRun(nbu_key=NBU, status="ok", started_at=now, pool_count=0))
    db.add(OutageStorageUnit(nbu_key=NBU, name="stu-1", disk_pool="dp-1"))
    db.add_all([BackupJob(nbu_key=NBU, job_id=i, category="backup", client_name=f"vm{i}", client_key=f"vm{i}", status=129, storage_unit="stu-1",
                          media_server="media01.demo.local", start_time=now - dt.timedelta(minutes=10 + i), end_time=now - dt.timedelta(minutes=5 + i)) for i in range(1, 4)])
    db.commit()
    a = service.report(db, KEY)["sources"][0]["analysis"]
    n = a["nodes"][0]
    assert a["limits"] and "media01" in n["mediaServers"] and n["groups"][0]["jobs7"] == 3 and n["groups"][0]["scope"] == "stu-1"
    assert n["trend"]["direction"] is None            # only today has a good read


def test_direction_edges():
    d = analyze.direction
    assert (d(5, 0), d(4, 0), d(15, 10), d(14, 10), d(5, 10), d(6, 10), d(0, 4)) == ("up", "flat", "up", "flat", "down", "flat", "flat")
