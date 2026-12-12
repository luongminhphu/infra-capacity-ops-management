"""N5-1c: OME Devices(Id)/Power reading through iDRAC — read-only allow, defensive parser, per-server read rules,
read plan, collector replace / keep, demo."""
import ast
import dataclasses
import datetime as dt
import json
import pathlib

import pytest

from app.database import SessionLocal
from app.hardware import HardwareConfig, HardwareError, collector, demo_generator, ome
from app.hardware.models import HwPowerState, HwSourceState
from app.storage import http
from test_spend_opex import app_  # noqa: F401  (fixture)

FIX = pathlib.Path(__file__).parent / "fixtures"
CFG = HardwareConfig("ome-p", "OME P", "ome.local", username="u", password="p")
GOOD = json.loads((FIX / "ome_device_power.json").read_text())


# ---------------------------------------------------------------- allow
def test_allow_refuses_every_post_but_sessions():
    assert ome.allow("POST", "/api/SessionService/Sessions")
    for m, p in (("POST", "/api/MetricService/Metrics"), ("POST", "/api/DeviceService/Devices(1)/Power"),
                 ("PUT", "/api/DeviceService/Devices(1)/Power"), ("DELETE", "/api/DeviceService/Devices(1)")):
        assert not ome.allow(m, p)


def test_no_power_manager_leftovers_in_app():
    app = pathlib.Path(ome.__file__).parents[1]
    for f in app.rglob("*.py"):
        t = f.read_text()
        assert "MetricService" not in t and "PowerService" not in t, f


def test_post_literal_only_in_session_code():
    for f in pathlib.Path(ome.__file__).parent.glob("*.py"):
        def walk(node, fn):
            for ch in ast.iter_child_nodes(node):
                owner = ch.name if isinstance(ch, ast.FunctionDef) else fn
                if isinstance(ch, ast.Constant) and ch.value in ("POST", "PUT", "PATCH"):
                    assert owner in {"allow", "login"}, (f.name, owner, ch.value)
                walk(ch, owner)
        walk(ast.parse(f.read_text()), None)


# ---------------------------------------------------------------- parser
def test_parse_device_power_fixture():
    p = ome.parse_device_power(GOOD)
    assert (p["currentW"], p["avgW"], p["peakW"]) == (312, 290, 455)
    assert p["peakAt"] == "2026-11-18T14:05:00" and p["since"] == "2026-10-21T00:00:00"


def test_parse_device_power_alt_keys_and_unit():
    p = ome.parse_device_power({"power": "250", "powerUnit": "Watt"})
    assert p["currentW"] == 250 and p["peakW"] is None and p["avgW"] is None
    assert ome.parse_device_power({"instantaneousPower": 100, "unit": "BTU/hr"}) is None


@pytest.mark.parametrize("payload", [{}, None, [], "x", {"instantaneousPower": "0", "peakPower": "-3"},
                                     {"instantaneousPower": "n/a", "peakPower": None}])
def test_parse_device_power_unexpected_is_none(payload):
    assert ome.parse_device_power(payload) is None


def test_parse_device_power_bad_field_only_drops_that_field():
    p = ome.parse_device_power({"instantaneousPower": "0", "avgPower": "x", "peakPower": "400", "since": "garbage"})
    assert p["currentW"] is None and p["avgW"] is None and p["peakW"] == 400 and p["since"] is None


# ---------------------------------------------------------------- collect (fake transport)
def _transport(answers, calls=None, connected=None):
    def fake(self, method, path, params=None, headers=None, body=None):
        if calls is not None:
            calls.append((method, path.split("?")[0]))
        if method == "POST" and path == ome.SESSIONS:
            return {"Id": "s-1"}, {"x-auth-token": "t"}
        if method == "DELETE":
            return {}, {}
        if path.startswith("/api/DeviceService/Devices?"):
            return {"value": [{"Id": 10074, "Type": 1000, "DeviceServiceTag": "7FHKZ53", "Status": 1000},
                              {"Id": 10075, "Type": 1000, "DeviceServiceTag": "9QWXY63", "Status": 1000,
                               **({"ConnectionState": connected} if connected is not None else {})}]}, {}
        for dev, r in answers.items():
            if path == f"/api/DeviceService/Devices({dev})/Power":
                if isinstance(r, Exception):
                    raise r
                return r, {}
        raise AssertionError(path)
    return fake


def test_collect_reads_every_server_with_get(monkeypatch):
    calls = []
    monkeypatch.setattr(http.JsonClient, "request", _transport({10074: GOOD, 10075: {}}, calls))
    pw = ome.collect(CFG, {"power": True})["power"]
    assert set(pw["values"]) == {10074} and pw["values"][10074]["peakW"] == 455
    assert pw["seen"] == {10074, 10075} and pw["complete"] is True
    assert [c for c in calls if c[1].endswith("/Power")] == [("GET", "/api/DeviceService/Devices(10074)/Power"),
                                                             ("GET", "/api/DeviceService/Devices(10075)/Power")]


def test_collect_skips_disconnected_and_not_due(monkeypatch):
    calls = []
    monkeypatch.setattr(http.JsonClient, "request", _transport({10074: GOOD}, calls, connected=False))
    pw = ome.collect(CFG, {"power": True})["power"]
    assert set(pw["values"]) == {10074} and pw["seen"] == {10074, 10075}
    assert "power" not in ome.collect(CFG, {"power": False})


def test_collect_timeout_on_second_server_leaves_power_unset(monkeypatch):
    monkeypatch.setattr(http.JsonClient, "request", _transport({10074: GOOD, 10075: HardwareError("Hết thời gian chờ")}))
    out = ome.collect(CFG, {"power": True})
    assert "power" not in out and out["warnings"] == ["Công suất: Hết thời gian chờ"]


def test_collect_one_404_skips_that_server_partial(monkeypatch):
    monkeypatch.setattr(http.JsonClient, "request", _transport({10074: GOOD, 10075: HardwareError("404", status=404)}))
    out = ome.collect(CFG, {"power": True})
    assert set(out["power"]["values"]) == {10074} and out["power"]["complete"] is True      # a 404 does not hold the round open
    assert "1 máy không đọc được" in out["warnings"][0]


def test_collect_one_500_keeps_round_open(monkeypatch):
    monkeypatch.setattr(http.JsonClient, "request", _transport({10074: GOOD, 10075: HardwareError("500", status=500)}))
    assert ome.collect(CFG, {"power": True})["power"]["complete"] is False


def test_collect_reads_unread_then_oldest_first_and_continues_after_budget(monkeypatch):
    calls = []
    monkeypatch.setattr(http.JsonClient, "request", _transport({10074: GOOD, 10075: GOOD}, calls))
    ome.collect(CFG, {"power": True, "powerOrder": [10075]})                        # 10074 never read: first
    assert [c[1] for c in calls if c[1].endswith("/Power")][0].startswith("/api/DeviceService/Devices(10074)")
    calls.clear()
    ome.collect(CFG, {"power": True, "powerOrder": [10075, 10074]})                 # 10075 is the oldest
    assert [c[1] for c in calls if c[1].endswith("/Power")][0].startswith("/api/DeviceService/Devices(10075)")
    calls.clear()
    monkeypatch.setattr(ome.get_settings(), "ome_power_max_devices", 1)
    out = ome.collect(CFG, {"power": True, "powerOrder": [10074]})                  # cap 1: only the never-read one
    assert set(out["power"]["values"]) == {10075} and out["power"]["complete"] is True


def test_collect_every_server_403_is_a_permission_note(monkeypatch):
    err = HardwareError("403", status=403)
    monkeypatch.setattr(http.JsonClient, "request", _transport({10074: err, 10075: err}))
    out = ome.collect(CFG, {"power": True})
    assert out["power"] is None and out["warnings"] == ["Tài khoản OME không đủ quyền đọc công suất máy chủ."]


def test_collect_budget_exhausted_is_partial(monkeypatch):
    monkeypatch.setattr(http.JsonClient, "request", _transport({10074: GOOD, 10075: GOOD}))
    monkeypatch.setattr(ome.get_settings(), "ome_power_budget_seconds", -1)
    out = ome.collect(CFG, {"power": True})
    assert out["power"]["values"] == {} and out["power"]["complete"] is False
    assert "hết thời gian, đọc được 0 / 2 máy" in out["warnings"][0]


# ---------------------------------------------------------------- plan + collector
def test_plan_power_due_hourly():
    now = dt.datetime(2026, 11, 20, 12, 0)
    assert collector.plan_for(None, now)["power"] is True
    st = HwSourceState(source_key="k", power_at=now - dt.timedelta(minutes=59))
    assert collector.plan_for(st, now)["power"] is False
    st.power_at = now - dt.timedelta(hours=1)
    assert collector.plan_for(st, now)["power"] is True


@pytest.fixture()
def db(app_):
    s = SessionLocal()

    def wipe():
        for m in (HwPowerState, HwSourceState):
            s.query(m).delete()
        s.commit()
    wipe()
    yield s
    s.rollback()
    wipe()
    s.close()


def _store(db, **extra):
    collector.store(db, CFG, {"devices": [], "health": [], **extra}, dt.datetime(2026, 11, 20, 12, 0))
    db.commit()
    return {r.device_id: (r.max_w, r.current_w, r.avg_w) for r in db.query(HwPowerState).filter_by(source_key=CFG.key)}


def _pw(values, seen=None, complete=True):
    p = lambda mx: {"currentW": mx - 100, "avgW": mx - 150, "peakW": mx, "peakAt": "2026-11-18T14:05:00", "since": "2026-10-21T00:00:00"}  # noqa: E731
    return {"values": {d: p(m) for d, m in values.items()}, "seen": set(seen or values), "complete": complete}


def test_collector_replaces_keeps_and_drops_gone_servers(db):
    assert _store(db, power=_pw({1: 400, 2: 300})) == {1: (400, 300, 250), 2: (300, 200, 150)}
    row = db.query(HwPowerState).filter_by(device_id=1).one()
    assert row.measured_at == row.captured_at == dt.datetime(2026, 11, 20, 12, 0) and row.since_at == dt.datetime(2026, 10, 21)
    assert db.query(HwSourceState).one().power_at is not None
    assert _store(db) == {1: (400, 300, 250), 2: (300, 200, 150)}                   # not read this round: kept
    assert _store(db, power=None) == {1: (400, 300, 250), 2: (300, 200, 150)}       # not readable: kept
    assert _store(db, power=_pw({2: 350}, {2})) == {2: (350, 250, 200)}              # server 1 gone from OME: dropped


def test_collector_partial_read_keeps_unread_rows_and_power_at(db):
    _store(db, power=_pw({i: 100 * i for i in range(1, 6)}))
    db.query(HwSourceState).one().power_at = None
    db.commit()
    got = _store(db, power=_pw({1: 150, 2: 250, 4: 450, 5: 550}, range(1, 6), complete=False))   # server 3 failed
    assert got == {1: (150, 50, 0), 2: (250, 150, 100), 3: (300, 200, 150), 4: (450, 350, 300), 5: (550, 450, 400)}
    assert db.query(HwSourceState).one().power_at is None                           # retried by the next poll


# ---------------------------------------------------------------- demo
def test_demo_power_for_every_server_but_the_empty_one():
    cfg = dataclasses.replace(CFG, key="demo-ome", demo=True)
    out = demo_generator.collect(cfg, {"power": True})
    ids = {d["deviceId"] for d in out["devices"]}
    assert len(out["power"]["values"]) == len(ids) - 1 and out["power"]["seen"] == ids and out["power"]["complete"]
    for p in out["power"]["values"].values():
        assert 180 <= p["currentW"] <= 420 and p["avgW"] == p["currentW"] - 15 and 300 <= p["peakW"] <= 560
    assert "power" not in demo_generator.collect(cfg, {"power": False})


def test_sync_orders_power_by_oldest_capture(db, monkeypatch):
    _store(db, power=_pw({1: 400, 2: 300}))
    db.query(HwPowerState).filter_by(device_id=1).one().captured_at = dt.datetime(2026, 11, 1)
    db.commit()
    seen = {}
    monkeypatch.setattr(collector, "read", lambda cfg, plan: seen.update(plan) or {"devices": [], "health": []})
    collector.sync_hardware(db, CFG)
    assert seen["powerOrder"] == [1, 2]
