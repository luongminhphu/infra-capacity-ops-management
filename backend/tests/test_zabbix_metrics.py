"""Zabbix item.get / trend.get: key parser, trend summary, read-only whitelist, trend budget, collector isolation, demo cases."""
import pytest

from app.database import Base, SessionLocal, engine
from app.monitoring import MonitoringConfig, MonitoringError, collector, zabbix
from app.monitoring.models import ZbxHost, ZbxItemState, ZbxSourceState

DAY = 86400


def cfg(**kw):
    return MonitoringConfig(key="zbx-m", name="Zabbix", host="zbx.test", api_token="SECRET-TOKEN", **kw)


@pytest.mark.parametrize("key,want", [
    ("vfs.fs.size[/,pused]", ("fs", "/", "pused")),
    ("vfs.fs.size[C:,total]", ("fs", "C:", "total")),
    ('vfs.fs.size["/mnt/a,b",pused]', ("fs", "/mnt/a,b", "pused")),
    ("vfs.fs.dependent.size[/var,pused]", ("fs", "/var", "pused")),
    ("vfs.fs.size[/,free]", None),
    ("vfs.fs.size[/boot,pused]", None),
    ("vfs.fs.size[/boot/efi,pused]", None),
    ("vfs.fs.size[/snap/core/1,pused]", None),
    ("vfs.fs.size[{#FSNAME},pused]", None),
    ("vm.memory.utilization", ("mem", "", "pused")),
    ("vm.memory.util", ("mem", "", "pused")),
    ("vm.memory.size[total]", ("mem", "", "total")),
    ("vm.memory.size[available]", None),
    ("system.cpu.util", None),
])
def test_parse_item_key(key, want):
    assert zabbix.parse_item_key(key) == want


def test_parse_items_zero_clock_has_no_value():
    rows = zabbix.parse_items([{"itemid": "1", "hostid": "9", "key_": "vfs.fs.size[/,pused]", "lastvalue": "55", "lastclock": "0"},
                               {"itemid": "2", "hostid": "9", "key_": "vfs.fs.size[/,pused]", "lastvalue": "55", "lastclock": "1700000000"}])
    assert (rows[0]["value"], rows[0]["measuredAt"]) == (None, None) and (rows[1]["value"], rows[1]["measuredAt"]) == (55.0, 1700000000)


def test_summarize_trend_numbers():
    now = 100 * DAY
    pts = [{"clock": (90 + d) * DAY + 100, "num": "60", "value_avg": "40", "value_max": str(50 + 2 * d)} for d in range(10)]
    pts.append({"clock": 95 * DAY + 5, "num": "60", "value_avg": "40", "value_max": "30"})   # same day, lower max: ignored
    pts.append({"clock": 99 * DAY, "num": "0", "value_avg": "0", "value_max": "99"})          # no samples: ignored
    assert zabbix.summarize_trend(pts, now) == {"peakPct": 68.0, "trendDays": 10, "slopePctDay": 2.0}
    short = zabbix.summarize_trend(pts[:5], now)
    assert (short["peakPct"], short["trendDays"], short["slopePctDay"]) == (58.0, 5, None)
    assert zabbix.summarize_trend([], now) == {"peakPct": None, "trendDays": None, "slopePctDay": None}


def test_call_still_refuses_write_methods(monkeypatch):
    for m in ("item.create", "history.clear", "user.login", "trend.delete", "item.update"):
        with pytest.raises(MonitoringError, match="Chặn"):
            zabbix.call(cfg(), m, {}, (7, 0))
    assert {"item.get", "trend.get"} <= zabbix.READ_METHODS and not any("create" in m or "delete" in m for m in zabbix.READ_METHODS)


def test_collect_items_params_never_extend(monkeypatch):
    sent = []
    monkeypatch.setattr(zabbix, "call", lambda c, m, p, v=None: sent.append((m, p)) or [])
    zabbix.collect_items(cfg(), (7, 0), [str(i) for i in range(501)])
    assert len(sent) == 2 and all(m == "item.get" and p["output"] == zabbix.ITEM_FIELDS and p["monitored"] is True for m, p in sent)
    assert "extend" not in str(sent) and len(sent[0][1]["hostids"]) == 500


def test_collect_trends_stops_when_budget_is_spent(monkeypatch):
    calls = []
    monkeypatch.setattr(zabbix, "call", lambda c, m, p, v=None: calls.append(len(p["itemids"])) or [])
    ticks = iter(range(0, 10000, 100))                    # every clock() call = +100 s
    out, cut = zabbix.collect_trends(cfg(), (7, 0), [str(i) for i in range(120)], 150, 1000, clock=lambda: next(ticks))
    assert cut is None and calls == [50] and len(out) == 50     # budget: the 70 ids left out are the cut
    out, cut = zabbix.collect_trends(cfg(), (7, 0), [str(i) for i in range(120)], 1e9, 60)    # item cap
    assert cut is None and len(out) == 60


def test_collect_trends_timeout_cuts_other_errors_name_method(monkeypatch):
    def boom(msg):
        def f(*a, **k):
            raise MonitoringError(msg)
        return f
    monkeypatch.setattr(zabbix, "call", boom("Hết thời gian chờ / lỗi mạng tới x"))
    assert zabbix.collect_trends(cfg(), (7, 0), ["1"], 60, 10) == ({}, "trend.get: Hết thời gian chờ / lỗi mạng tới x")
    monkeypatch.setattr(zabbix, "call", boom("Zabbix báo lỗi: No permissions"))
    out, err = zabbix.collect_trends(cfg(), (7, 0), ["1"], 60, 10)     # Gate 2 F1: a trend failure never drops the items
    assert out == {} and err.startswith("trend.get: ") and "No permissions" in err


def test_trend_error_keeps_fresh_items(monkeypatch):
    """Gate 2 F1: item.get answers, trend.get is refused → items + error, cut = every trend id."""
    def fake(c, method, params, version=None):
        if method == "item.get":
            return [{"itemid": "9", "hostid": "1", "key_": "vfs.fs.size[/,pused]", "lastvalue": "91.5", "lastclock": "1700000000"}]
        raise MonitoringError("Zabbix báo lỗi: No permissions")
    monkeypatch.setattr(zabbix, "call", fake)
    got = zabbix.collect_metrics(cfg(), (7, 0), ["1"], True, lambda i: True)
    assert [(i["fs"], i["value"]) for i in got["items"]] == [("/", 91.5)]
    assert got["cut"] == 1 and "No permissions" in got["trendError"] and got["trends"] == {}


def _demo(monkeypatch, n=40):
    Base.metadata.create_all(engine)
    monkeypatch.setattr("app.monitoring.demo_generator._demo_vms",
                        lambda: [{"vm": f"vm-{i:02d}", "ipAddress": f"10.1.0.{i + 2}", "ramGB": 16.0} for i in range(n)])
    c = cfg(demo=True)
    c.key = "zbx-m-demo"
    return c


def _clean(c):
    with SessionLocal() as db:
        for m in (ZbxItemState, ZbxHost, ZbxSourceState):
            db.query(m).filter_by(source_key=c.key).delete()
        db.commit()


def test_demo_sync_stores_all_cases(monkeypatch):
    c = _demo(monkeypatch)
    try:
        with SessionLocal() as db:
            assert collector.sync(db, c)["ok"]
            fs = db.query(ZbxItemState).filter_by(source_key=c.key, kind="fs").all()
            mem = db.query(ZbxItemState).filter_by(source_key=c.key, kind="mem").all()
            st = db.get(ZbxSourceState, c.key)
        assert any(r.used_pct >= 95 for r in fs) and any(90 <= r.used_pct < 95 for r in fs) and any(85 <= r.used_pct < 90 for r in fs)
        assert any(r.used_pct < 85 and (r.slope_pct_day or 0) > 0.5 and r.trend_days == 30 for r in fs)
        assert any(r.used_pct >= 90 and r.total_bytes >= 1500 * 1024 ** 3 for r in fs)
        assert any(r.peak_pct is not None and r.peak_pct <= 35 for r in mem) and any(r.trend_days == 20 for r in mem)
        assert not any(r.fs.startswith("/boot") for r in fs) and st.metrics_at and st.trend_at
    finally:
        _clean(c)


def test_metrics_failure_keeps_host_sync_ok(monkeypatch):
    c = _demo(monkeypatch)

    def boom(*a, **k):
        raise MonitoringError("trend.get: No permissions")
    try:
        with SessionLocal() as db:
            collector.sync(db, c)
            n = db.query(ZbxItemState).filter_by(source_key=c.key).count()
            monkeypatch.setattr(collector, "read_metrics", boom)
            assert collector.sync(db, c)["ok"]
            st = db.get(ZbxSourceState, c.key)
            assert st.last_error is None and "trend.get" in st.metrics_note
            assert db.query(ZbxItemState).filter_by(source_key=c.key).count() == n > 0
    finally:
        _clean(c)
