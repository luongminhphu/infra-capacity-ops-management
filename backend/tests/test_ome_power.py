"""N5-1: OME Power Manager reading (opt-in) — allow per source, fixed Metrics body, defensive parser, read plan,
collector replace / keep / clear, demo."""
import ast
import dataclasses
import datetime as dt
import json
import pathlib

import pytest

from app.database import SessionLocal
from app.hardware import HardwareConfig, HardwareError, collector, demo_generator, ome
from app.hardware.models import HwPowerState, HwSourceState
from app.models import DataSource
from app.storage import http
from test_spend_opex import app_  # noqa: F401  (fixture)

FIX = pathlib.Path(__file__).parent / "fixtures"
CFG = HardwareConfig("ome-p", "OME P", "ome.local", username="u", password="p", power_manager=True)
OFF = dataclasses.replace(CFG, power_manager=False)


def _fix(name):
    return json.loads((FIX / name).read_text())


# ---------------------------------------------------------------- allow / body
def test_metrics_post_only_when_source_enables_power_manager():
    on, off = ome.allow_for(CFG), ome.allow_for(OFF)
    assert on("POST", "/api/MetricService/Metrics") and not off("POST", "/api/MetricService/Metrics")
    for a in (on, off):
        assert a("POST", "/api/SessionService/Sessions")
        assert not a("POST", "/api/PowerService/Actions/PowerService.SetPowerCap")
        assert not a("POST", "/api/PowerService/MonitoredDevices")
        assert not a("POST", "/api/MetricService/Metrics/Actions/x")
        assert not a("PUT", "/api/MetricService/Metrics")
        assert not a("DELETE", "/api/MetricService/Metrics")
        assert not a("DELETE", "/api/PowerService/MonitoredDevices(1)")


def test_client_refuses_metrics_when_off():
    with pytest.raises(HardwareError, match="chỉ đọc"):
        ome.OmeClient(OFF).power_metrics(1)


def test_metrics_body_is_fixed():
    assert ome.metrics_body(42) == {"PluginId": "2F6D05BE-EE4B-4B0E-B873-C8D2F64A4625", "EntityType": 0, "EntityId": 42,
                                    "MetricTypes": [1, 3], "Duration": 6, "SortOrder": 0}
    assert ome.metrics_body("42")["EntityId"] == 42


def test_post_literal_only_in_session_and_metrics_code():
    ok = {"allow", "_allow", "login", "power_metrics"}
    for f in pathlib.Path(ome.__file__).parent.glob("*.py"):
        def walk(node, fn):
            for ch in ast.iter_child_nodes(node):
                owner = ch.name if isinstance(ch, ast.FunctionDef) else fn
                if isinstance(ch, ast.Constant) and ch.value in ("POST", "PUT", "PATCH"):
                    assert owner in ok, (f.name, owner, ch.value)
                walk(ch, owner)
        walk(ast.parse(f.read_text()), None)


# ---------------------------------------------------------------- parser
def test_parse_power_series():
    p = ome.parse_power(_fix("ome_power_metrics.json"))
    assert p["maxW"] == 450 and p["samples"] == 3 and p["measuredAt"] == "2026-11-20T01:00:00"
    assert p["avgW"] == pytest.approx(233.33, abs=0.01)


@pytest.mark.parametrize("payload", [
    {"Value": [{"Type": 3, "Value": 200, "Timestamp": "2026-11-20 01:00:00"}]},       # no max point
    {"Value": [{"Type": 1, "Value": "n/a", "Timestamp": "2026-11-20 01:00:00"}]},
    {"Value": [{"Type": 1, "Value": 0}]}, {"Value": [{"Type": 1, "Value": -5}]},
    {"Value": "x"}, {"Value": []}, {}, None, [], {"Value": [None]}])
def test_parse_power_unexpected_shapes_are_none(payload):
    assert ome.parse_power(payload) is None


def test_parse_power_single_max_without_avg():
    p = ome.parse_power({"Value": [{"Type": 1, "Value": 380.5}]})
    assert p == {"maxW": 380.5, "avgW": None, "samples": 1, "measuredAt": None}


# ---------------------------------------------------------------- collect (fake transport)
def _transport(monitored, metrics, calls):
    def fake(self, method, path, params=None, headers=None, body=None):
        calls.append((method, path.split("?")[0], body))
        if method == "POST" and path == ome.SESSIONS:
            return {"Id": "s-1"}, {"x-auth-token": "t"}
        if method == "DELETE":
            return {}, {}
        if path.startswith("/api/DeviceService/Devices?"):
            return {"value": [{"Id": 10074, "Type": 1000, "DeviceServiceTag": "7FHKZ53", "Status": 1000},
                              {"Id": 10075, "Type": 1000, "DeviceServiceTag": "9QWXY63", "Status": 1000}]}, {}
        if path.startswith(ome.MONITORED):
            if isinstance(monitored, Exception):
                raise monitored
            return monitored, {}
        if path == ome.METRICS:
            r = metrics[body["EntityId"]]
            if isinstance(r, Exception):
                raise r
            return r, {}
        raise AssertionError(path)
    return fake


def test_collect_reads_only_monitored_servers(monkeypatch):
    calls = []
    monkeypatch.setattr(http.JsonClient, "request", _transport(_fix("ome_power_monitored.json"), {
        10074: _fix("ome_power_metrics.json"), 10075: {"Value": []}}, calls))
    out = ome.collect(CFG, {"power": True})
    assert set(out["power"]) == {10074} and out["power"][10074]["maxW"] == 450
    assert [c[1] for c in calls if c[0] == "POST" and c[1] == ome.METRICS] == [ome.METRICS] * 2
    assert all(c[2] == ome.metrics_body(c[2]["EntityId"]) for c in calls if c[1] == ome.METRICS)


def test_collect_power_off_or_not_due_sends_nothing(monkeypatch):
    calls = []
    monkeypatch.setattr(http.JsonClient, "request", _transport(_fix("ome_power_monitored.json"), {}, calls))
    assert "power" not in ome.collect(OFF, {"power": True})
    assert "power" not in ome.collect(CFG, {"power": False})
    assert not [c for c in calls if c[1] in (ome.METRICS, ome.MONITORED)]


def test_collect_plugin_missing_is_a_note_not_an_error(monkeypatch):
    err = HardwareError("Không có API (404)", status=404)
    monkeypatch.setattr(http.JsonClient, "request", _transport(err, {}, []))
    out = ome.collect(CFG, {"power": True})
    assert out["power"] is None and out["warnings"] == ["Power Manager chưa cài hoặc tài khoản không đủ quyền đọc số đo."]


def test_collect_timeout_leaves_power_unset_and_one_failed_device_is_skipped(monkeypatch):
    monkeypatch.setattr(http.JsonClient, "request", _transport(HardwareError("Hết thời gian chờ"), {}, []))
    out = ome.collect(CFG, {"power": True})
    assert "power" not in out and out["warnings"] == ["Power Manager: Hết thời gian chờ"]
    monkeypatch.setattr(http.JsonClient, "request", _transport(_fix("ome_power_monitored.json"), {
        10074: _fix("ome_power_metrics.json"), 10075: HardwareError("403", status=403)}, []))
    out = ome.collect(CFG, {"power": True})
    assert set(out["power"]) == {10074} and "1 máy không đọc được" in out["warnings"][0]


# ---------------------------------------------------------------- plan + collector
def test_plan_power_due_every_24h():
    now = dt.datetime(2026, 11, 20, 12, 0)
    assert collector.plan_for(None, now)["power"] is True
    st = HwSourceState(source_key="k", power_at=now - dt.timedelta(hours=23))
    assert collector.plan_for(st, now)["power"] is False
    st.power_at = now - dt.timedelta(hours=24)
    assert collector.plan_for(st, now)["power"] is True


@pytest.fixture()
def db(app_):
    s = SessionLocal()

    def wipe():
        for m in (HwPowerState, HwSourceState):
            s.query(m).delete()
        s.query(DataSource).filter(DataSource.kind == "ome").delete(synchronize_session=False)
        s.commit()
    wipe()
    yield s
    s.rollback()
    wipe()
    s.close()


def _store(db, cfg, **extra):
    now = dt.datetime(2026, 11, 20, 12, 0)
    collector.store(db, cfg, {"devices": [], "health": [], **extra}, now)
    db.commit()
    return {r.device_id: (r.max_w, r.avg_w) for r in db.query(HwPowerState).filter_by(source_key=cfg.key)}


def test_collector_replaces_keeps_and_clears(db):
    p = lambda mx: {"maxW": mx, "avgW": mx * 0.6, "samples": 3, "measuredAt": "2026-11-20T01:00:00"}  # noqa: E731
    assert _store(db, CFG, power={1: p(400), 2: p(300)}) == {1: (400, 240.0), 2: (300, 180.0)}
    assert db.query(HwSourceState).one().power_at is not None
    assert _store(db, CFG) == {1: (400, 240.0), 2: (300, 180.0)}                  # not read this round: kept
    assert _store(db, CFG, power=None) == {1: (400, 240.0), 2: (300, 180.0)}      # not readable: kept
    assert _store(db, CFG, power={2: p(350)}) == {2: (350, 210.0)}                 # replaced
    assert _store(db, OFF) == {}                                                   # switched off: cleared
    assert db.query(HwSourceState).one().power_at is None


# ---------------------------------------------------------------- demo
def test_demo_power_on_and_off():
    cfg = dataclasses.replace(CFG, key="demo-ome", demo=True)
    out = demo_generator.collect(cfg, {"power": True})
    tags = {d["deviceId"]: d["name"] for d in out["devices"]}
    assert out["power"] and set(out["power"]) < set(tags)
    assert len(out["power"]) == len(tags) - 1                                       # one server answers without a max point
    for p in out["power"].values():
        assert 280 <= p["maxW"] <= 520 and p["avgW"] == pytest.approx(p["maxW"] * 0.6, abs=0.06)
    assert "power" not in demo_generator.collect(dataclasses.replace(cfg, power_manager=False), {"power": True})
    assert "power" not in demo_generator.collect(cfg, {"power": False})
