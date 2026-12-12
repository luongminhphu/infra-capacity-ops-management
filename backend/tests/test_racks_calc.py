"""racks/calc.py: space (U), power sources, levels and "where does it fit" with concrete numbers."""
import datetime as dt

from app.racks import calc

NOW = dt.datetime(2026, 12, 12, 8, 0)


def rack(**kw):
    return {"id": 1, "name": "R1", "uCount": 42, "powerKw": None, "warnPct": 80, **kw}


def dev(i, s, h, **kw):
    return {"id": i, "name": f"d{i}", "rackId": 1, "uStart": s, "uHeight": h, "qty": 1, "removed": False,
            "measuredAt": None, "currentW": None, "avgW": None, "peakW": None, "sinceAt": None,
            "declaredW": None, "ratedW": None, **kw}


def meas(w, **kw):
    return {"measuredAt": NOW, "avgW": w, "peakW": w, "sinceAt": NOW - dt.timedelta(days=30), **kw}


def test_free_blocks_and_used_u():
    r = calc.analyze_rack(rack(), [dev(1, 1, 2), dev(2, 3, 2), dev(3, 10, 1)], NOW)
    assert r["usedU"] == 5 and r["largestFree"] == 32 and r["errors"] == []
    assert r["freeBlocks"] == [{"from": 5, "to": 9, "size": 5}, {"from": 11, "to": 42, "size": 32}]
    assert r["uLevel"] == "ok"


def test_overlap_outside_missing_and_pdu():
    r = calc.analyze_rack(rack(), [dev(1, 5, 2), dev(2, 6, 1)], NOW)
    assert r["level"] == "crit" and [(e["kind"], e["u"]) for e in r["errors"]] == [("overlap", "6")]
    r = calc.analyze_rack(rack(), [dev(1, 41, 3)], NOW)
    assert r["errors"][0]["kind"] == "outside" and r["errors"][0]["u"] == "41–43" and r["usedU"] == 2
    r = calc.analyze_rack(rack(), [dev(1, None, None)], NOW)
    assert r["errors"][0]["kind"] == "missing"
    r = calc.analyze_rack(rack(), [dev(1, 1, 0), dev(2, 1, 1)], NOW)       # PDU takes no U
    assert r["usedU"] == 1 and r["errors"] == []


def test_power_sources_levels_and_unknown():
    old = NOW - dt.timedelta(days=4)
    ds = [dev(1, 1, 1, **meas(450)), dev(2, 2, 1, **meas(380)), dev(3, 3, 1, declaredW=900)]
    r = calc.analyze_rack(rack(powerKw=8), ds, NOW)
    assert r["totalW"] == 1730 and r["pctPower"] == 21.6 and r["powerLevel"] == "ok" and r["level"] == "ok"
    r = calc.analyze_rack(rack(powerKw=8), ds + [dev(4, 4, 1)], NOW)
    assert r["powerLevel"] is None and r["missingPower"] == 1 and r["powerStatus"] == "insufficient"
    # declared beats measured; a 4-day-old measurement is ignored (rating is never graded)
    d = calc.device_power(dev(1, 1, 1, **meas(420, peakW=420), declaredW=100), NOW)
    assert (d["powerW"], d["powerSource"], d["powerBasis"]) == (100, "declared", None)
    stale = {**meas(450), "measuredAt": old}
    assert calc.device_power(dev(1, 1, 1, **stale, ratedW=1400), NOW)["powerSource"] == "unknown"
    # peak while the iDRAC window is <= 35 days old, else the average (peak only when there is no average)
    d = calc.device_power(dev(1, 1, 1, **meas(250, peakW=500)), NOW)
    assert (d["powerW"], d["powerBasis"], d["powerSource"]) == (500, "peak", "measured") and d["sinceAt"].startswith("2026-11-12")
    d = calc.device_power(dev(1, 1, 1, **meas(250, peakW=500, sinceAt=NOW - dt.timedelta(days=60))), NOW)
    assert (d["powerW"], d["powerBasis"]) == (250, "avg")
    assert calc.device_power(dev(1, 1, 1, **meas(250, peakW=500, sinceAt=None)), NOW)["powerW"] == 250
    assert calc.device_power(dev(1, 1, 1, **meas(0, avgW=None, peakW=500, sinceAt=None)), NOW)["powerW"] == 500
    # levels: 80 % warn, 90 % bad, 100 % crit
    assert [calc.level(p, 80) for p in (79.9, 80, 90, 100)] == ["ok", "warn", "bad", "crit"]
    r = calc.analyze_rack(rack(powerKw=1), [dev(1, 1, 1, declaredW=950)], NOW)
    assert r["powerLevel"] == "bad" and r["level"] == "bad"


def test_removed_and_qty_not_counted_and_fit():
    r = calc.analyze_rack(rack(), [dev(1, 1, 2, removed=True), dev(2, 3, 2, qty=2)], NOW)
    assert r["usedU"] == 0 and r["needsSplit"] == [{"id": 2, "name": "d2", "qty": 2}]
    a = calc.analyze_rack(rack(id=1, name="A", powerKw=8), [dev(1, 1, 2, declaredW=2000)], NOW)             # 6.000 W left
    b = calc.analyze_rack(rack(id=2, name="B", powerKw=10), [dev(2, 1, 2, declaredW=2000)], NOW)            # 8.000 W left
    c = calc.analyze_rack(rack(id=3, name="C"), [dev(3, 1, 2, declaredW=100)], NOW)                         # no kW
    d = calc.analyze_rack(rack(id=4, name="D", powerKw=1), [dev(4, 1, 2, declaredW=800)], NOW)              # 1.300 / 1.000
    out = calc.fit([a, b, c, d], 2, 500)
    assert [x["name"] for x in out["fit"]] == ["B", "A"] and out["fit"][0]["headroomW"] == 7500
    assert [x["name"] for x in out["unknownPower"]] == ["C"]


def test_overlap_grouped_per_pair_and_fit_fix_first():
    r = calc.analyze_rack(rack(id=1, name="A", powerKw=8), [dev(1, 5, 4, declaredW=100), dev(2, 5, 4, declaredW=100)], NOW)
    assert [(e["device"], e["u"]) for e in r["errors"]] == [("d1 và d2", "5–8")]
    ok = calc.analyze_rack(rack(id=2, name="B", powerKw=8), [dev(3, 1, 1, declaredW=100)], NOW)
    out = calc.fit([r, ok], 2, 100)
    assert [x["name"] for x in out["fit"]] == ["B"]
    assert out["fixFirst"][0]["name"] == "A" and out["fixFirst"][0]["errors"] == ["d1 và d2 chồng U5–8"]
