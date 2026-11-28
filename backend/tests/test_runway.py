"""Inbox runway: months_to_threshold maths and the cluster runway provider."""
import datetime as dt
import math

import pytest

from app import history, inbox, planning
from app.database import SessionLocal
from app.models import SnapshotRun

from test_spend_opex import app_  # noqa: F401,F811  (fixture)


def test_months_to_threshold():
    assert planning.months_to_threshold(80, 10) == pytest.approx(3 * math.log(1.25) / math.log(1.1), abs=1e-6)
    assert round(planning.months_to_threshold(80, 10), 2) == 7.02
    assert planning.months_to_threshold(100, 5) == 0
    for args in ((50, 0), (50, -3), (0, 5), (50, 5, 0), (50, float("nan"))):
        assert planning.months_to_threshold(*args) is None


def _series(start, end, days=80):
    """cpuPct grows start -> end over `days`; ramPct flat 40."""
    today = dt.date.today()
    n = 4
    return [{"date": (today - dt.timedelta(days=days - days * i // (n - 1))).isoformat(),
             "cpuPct": start + (end - start) * i / (n - 1), "ramPct": 40.0} for i in range(n)]


def _hist(groups):
    return {"groups": [{"key": k, "label": k.split("::")[1], "series": s} for k, s in groups.items()]}


@pytest.fixture
def run(app_, monkeypatch):
    db = SessionLocal()
    at = dt.datetime.utcnow()
    r = SnapshotRun(vcenter_key="rw1", source="live", status="ok", started_at=at, finished_at=at)
    db.add(r)
    db.commit()
    inbox._runway_memo.update(run=None, history=None)
    calls = []

    def fake(groups):
        monkeypatch.setattr(history, "get_resource_history", lambda *a, **k: calls.append(1) or _hist(groups))
    yield db, fake, calls
    db.close()
    inbox._runway_memo.update(run=None, history=None)


def test_runway_levels_vc_and_memo(run):
    db, fake, calls = run
    # vcA::c1 grows ~7 %/quarter (> 180 days), short has < 60 days, hot is >= 90 %, added is flat
    fake({"vcA::c1": _series(70, 74), "vcB::c1": _series(70, 85), "vcA::short": _series(70, 85, days=30),
          "vcA::hot": _series(80, 92), "vcA::added": _series(70, 70)})
    items = inbox.runway_items(db)
    assert {i["ci"]["vc"] for i in items} == {"vcB"}          # vcA::c1 too slow; short / hot / flat dropped
    it = items[0]
    g = planning._quarterly_growth_from_series(_series(70, 85), "cpuPct")
    days = planning.months_to_threshold(85, g) * 30.4
    assert 0 < days <= 90 and it["source"] == "runway" and it["feature"] == "planning" and it["push"] is False
    assert it["level"] == "bad"
    assert it["ci"] == {"type": "cluster", "name": "c1", "vc": "vcB"}
    assert it["alertKey"] == inbox._key("runway", "vcB::c1")
    inbox.runway_items(db)
    assert len(calls) == 1                                    # memo: no new ok run


def test_runway_same_name_two_vcenters(run):
    db, fake, _ = run
    fake({"vcA::c1": _series(70, 85), "vcB::c1": _series(70, 85)})
    assert sorted(i["ci"]["vc"] for i in inbox.runway_items(db)) == ["vcA", "vcB"]


def test_runway_warn_between_90_and_180_days(run):
    db, fake, _ = run
    fake({"vcA::w": _series(70, 80)})
    items = inbox.runway_items(db)
    g = planning._quarterly_growth_from_series(_series(70, 80), "cpuPct")
    days = planning.months_to_threshold(80, g) * 30.4
    assert 90 < days <= 180
    assert [i["level"] for i in items] == ["warn"]


def test_runway_skips_low_ramp_and_stopped_series(run):
    """20 → 45 % in 80 days is a ramp-up, not a trend to extrapolate; a series that stopped 10 days ago is not forecast."""
    db, fake, _ = run
    stopped = [dict(p, date=(dt.date.fromisoformat(p["date"]) - dt.timedelta(days=10)).isoformat()) for p in _series(70, 85)]
    fake({"vcA::ramp": _series(20, 45), "vcA::gone": stopped})
    assert inbox.runway_items(db) == []
