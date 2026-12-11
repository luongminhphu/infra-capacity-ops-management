"""N3: ransomware readiness calc (pure) + dr.rules.drill_credit + endpoint.service.sophos_healthy."""
import datetime as dt

from app.dr import rules as R
from app.endpoint.service import sophos_healthy
from app.ransomware import calc
from app.shared.levels import LEVEL_RANK

M = calc.measured
NOW = dt.datetime(2026, 12, 12, 8, 0)


def _all(**over):
    base = {"worm": M(8, 10), "rpo": M(9, 10), "drill": M(1, 1), "sophos": M(10, 10), "patch": M(9, 10), "ssh": M(2, 2)}
    base.update(over)
    return calc.score(base)


def _g(r, key):
    return next(g for g in r["groups"] if g["key"] == key)


def test_all_measured():
    r = _all()
    assert _g(r, "recover")["score"] == 88.3          # (20 + 18 + 15) / 60
    assert _g(r, "prevent")["score"] == 97.5          # (20 + 9 + 10) / 40
    assert r["score"] == 92.0 and r["level"] == "ok"
    assert r["coverage"] == {"measured": 6, "applicable": 6} and r["unmeasured"] == []


def test_no_backup_monotonic():
    none = _all(worm=M(0, 10), rpo=M(0, 10), drill=M(0, 1))
    one = _all(worm=M(0, 10), rpo=M(1, 10), drill=M(0, 1))
    assert none["score"] == 39.0 and one["score"] == 41.0 and one["score"] > none["score"]
    assert LEVEL_RANK[none["level"]] <= LEVEL_RANK["bad"] and LEVEL_RANK[one["level"]] <= LEVEL_RANK["bad"]


def test_unmeasured_sophos_gives_no_score():
    r = _all(sophos=calc.unmeasured("Sophos chưa khai"))
    assert _g(r, "prevent")["score"] is None and r["score"] is None and r["level"] is None
    assert r["coverage"] == {"measured": 5, "applicable": 6}
    assert r["unmeasured"] == [{"key": "sophos", "label": "Sophos khoẻ", "reason": "Sophos chưa khai"}]


def test_na_drill_rescales_group():
    r = _all(drill=calc.drill_component(None), worm=M(5, 10), rpo=M(10, 10))
    g = _g(r, "recover")
    assert g["weight"] == 45 and g["score"] == 72.2   # (12.5 + 20) / 45
    assert r["coverage"] == {"measured": 5, "applicable": 5}


def test_total_zero_is_unmeasured_and_group_with_two_unmeasured_is_none():
    r = _all(worm=M(0, 0))
    assert r["unmeasured"][0]["reason"] == calc.NO_OBJECTS and _g(r, "recover")["score"] is None
    r = _all(worm=calc.unmeasured("x"), rpo=calc.unmeasured("y"))
    assert _g(r, "recover")["score"] is None and len(r["unmeasured"]) == 2


def test_overall_level_is_worse_group():
    r = _all(worm=M(10, 10), rpo=M(10, 10), drill=M(10, 10), sophos=M(6, 10), patch=M(6, 10), ssh=M(6, 10))
    assert _g(r, "recover")["score"] == 100.0 and _g(r, "prevent")["score"] == 60.0
    assert r["score"] == 84.0 and r["level"] == "bad"


def test_drill_credit():
    today = dt.date(2026, 12, 12)
    fresh = today - dt.timedelta(days=30)
    old = today - dt.timedelta(days=366)
    assert R.drill_credit(1, fresh, "ok", today) == 1.0
    assert R.drill_credit(3, fresh, "partial", today) == 0.5
    assert R.drill_credit(1, fresh, "failed", today) == 0.0
    assert R.drill_credit(3, fresh, "failed", today) == 0.0
    assert R.drill_credit(1, old, "ok", today) == 0.0 and R.drill_credit(1, None, None, today) == 0.0
    assert R.drill_credit(3, old, "ok", today) is None and R.drill_credit(3, None, None, today) is None


def test_sophos_healthy():
    fresh = (NOW - dt.timedelta(days=1)).isoformat()
    ok = {"health": "good", "tamper": True, "lastSeen": fresh}
    assert sophos_healthy(ok, NOW)
    assert sophos_healthy({**ok, "tamper": None}, NOW)
    assert not sophos_healthy({**ok, "tamper": False}, NOW)
    assert not sophos_healthy({**ok, "health": "unknown"}, NOW)
    assert not sophos_healthy({**ok, "lastSeen": (NOW - dt.timedelta(days=8)).isoformat()}, NOW)
    assert not sophos_healthy({**ok, "lastSeen": None}, NOW)
    assert sophos_healthy({**ok, "lastSeen": fresh + "Z"}, NOW)                       # trailing Z
    assert not sophos_healthy({**ok, "lastSeen": (NOW - dt.timedelta(days=8)).isoformat() + "Z"}, NOW)
    assert not sophos_healthy({**ok, "lastSeen": "not a date"}, NOW)
    assert not sophos_healthy(None, NOW)


def test_na_cannot_shrink_the_denominator():
    na = calc.na("x")
    only_drill = _all(worm=na, rpo=na, sophos=na, patch=na, ssh=na)          # 15 / 60 and nothing live in prevent
    assert _g(only_drill, "recover")["score"] is None and _g(only_drill, "prevent")["score"] is None and only_drill["score"] is None
    ssh_only = _all(sophos=na, patch=na)                                     # 10 / 40 measured
    assert _g(ssh_only, "prevent")["score"] is None and ssh_only["score"] is None
    assert _g(_all(patch=na), "prevent")["score"] == 100.0                  # 30 / 40 = 75 % measured
