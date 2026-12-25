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
    assert [x["name"] for x in out["fit"]] == ["B", "A"] and out["fit"][0]["headroomW"] == 6500   # headroom under the 90 % fit limit
    assert [x["name"] for x in out["unknownPower"]] == ["C"]


def test_overlap_grouped_per_pair_and_fit_fix_first():
    r = calc.analyze_rack(rack(id=1, name="A", powerKw=8), [dev(1, 5, 4, declaredW=100), dev(2, 5, 4, declaredW=100)], NOW)
    assert [(e["device"], e["u"]) for e in r["errors"]] == [("d1 và d2", "5–8")]
    ok = calc.analyze_rack(rack(id=2, name="B", powerKw=8), [dev(3, 1, 1, declaredW=100)], NOW)
    out = calc.fit([r, ok], 2, 100)
    assert [x["name"] for x in out["fit"]] == ["B"]
    assert out["fixFirst"][0]["name"] == "A" and out["fixFirst"][0]["errors"] == ["d1 và d2 chồng U5–8"]


def item(i, s, h, face, kind="patch_panel", **kw):
    return {"uid": f"i{i}", "itemId": i, "passive": True, "kind": kind, "name": f"p{i}", "rackId": 1, "uStart": s, "uHeight": h,
            "face": face, **kw}


def test_face_overlap_rules():
    front = dev(1, 10, 1, face="front")
    r = calc.analyze_rack(rack(), [front, item(1, 10, 1, "rear")], NOW)         # front + rear in one U: no clash
    assert r["errors"] == [] and (r["usedU"], r["usedUFront"], r["usedURear"]) == (1, 1, 1)
    r = calc.analyze_rack(rack(), [dev(1, 10, 1), item(1, 10, 1, "rear")], NOW)  # a full-depth device clashes with both faces
    assert [(e["kind"], e["u"], e["device"], e["deviceIds"]) for e in r["errors"]] == [("overlap", "10", "d1 và p1", ["a1", "i1"])]
    r = calc.analyze_rack(rack(), [item(1, 10, 1, "rear"), item(2, 10, 1, "rear")], NOW)
    assert [e["kind"] for e in r["errors"]] == ["overlap"] and r["level"] == "crit"
    r = calc.analyze_rack(rack(), [dev(1, 10, 2, face="rear"), dev(2, 11, 2, face="front"), dev(3, 11, 1, face="full")], NOW)
    assert [e["u"] for e in r["errors"]] == ["11", "11"]                         # d3 clashes with d1 and d2, d1 / d2 do not clash
    assert r["usedU"] == 3 and (r["usedUFront"], r["usedURear"]) == (2, 2)


def test_blank_panels_are_free_space_but_can_clash():
    r = calc.analyze_rack(rack(), [dev(1, 1, 20), item(1, 21, 22, "front", kind="blank")], NOW)
    assert r["errors"] == [] and r["usedU"] == 20 and r["largestFree"] == 22 and r["pctU"] == 47.6
    r = calc.analyze_rack(rack(), [dev(1, 1, 20), item(1, 20, 3, "front", kind="blank")], NOW)
    assert [e["u"] for e in r["errors"]] == ["20"] and r["usedU"] == 20


def test_passive_items_take_no_power_and_old_rows_are_unchanged():
    ds = [dev(1, 1, 1, declaredW=900), item(1, 5, 1, "rear")]
    r = calc.analyze_rack(rack(powerKw=8), ds, NOW)
    assert r["totalW"] == 900 and r["missingPower"] == 0 and r["powerStatus"] == "ok"
    p = [d for d in r["devices"] if d.get("passive")][0]
    assert (p["powerW"], p["powerSource"], p["powerSourceText"]) == (0, "passive", "Thụ động")
    old = calc.analyze_rack(rack(powerKw=8), [dev(1, 1, 2, declaredW=900)], NOW)
    assert old["devices"][0]["uid"] == "a1" and old["usedUFront"] == old["usedURear"] == 2


def test_passive_items_with_watts_count_like_devices_without_are_zero():
    """Owner rule 23/12/2026: W written = counted, not written = uses no power (never "missing"); the kind does not matter."""
    feeds = [{"name": n, "breakerA": 10, "volts": 200, "phases": 1, "deratePct": 80} for n in "AB"]      # 1.6 kW each
    rk = rack(feeds=feeds, feedMode="2n", maxKg=900)
    server = dev(1, 1, 2, declaredW=300, feed="AB", weightKg=20)
    shelf = item(1, 5, 4, "full", kind="disk_shelf", declaredW=450, feed="A", weightKg=45)
    plain = [item(2, 20, 1, "rear", feed="B", weightKg=30), item(3, 21, 2, "full", kind="disk_shelf"), item(4, 23, 1, "rear", kind="pdu", declaredW=0)]
    r = calc.analyze_rack(rk, [server, shelf, *plain], NOW)
    assert (r["totalW"], r["missingPower"], r["feedUnknown"], r["weightKg"], r["missingWeight"]) == (750, 0, 0, 95, 0)
    assert {f["name"]: f["loadW"] for f in r["feedsOut"]} == {"A": 750, "B": 300}
    assert r["redundancy"]["singleFeed"] == ["p1"] and r["freeW"] == 1600 * 0.9 - 750
    by = {d["uid"]: (d["powerW"], d["powerSourceText"]) for d in r["devices"]}
    assert by["i1"] == (450, "Khai tay") and by["i2"] == by["i3"] == by["i4"] == (0, "Thụ động")
    assert calc.fit([r], 1, 600)["fit"] and calc.fit([r], 1, 700)["rejected"][0]["reason"] == "Vượt điện"
    r = calc.analyze_rack({**rk, "feedMode": "shared"}, [{**shelf, "feed": "AB"}, *plain], NOW)           # shared: half on each branch
    assert {f["name"]: f["loadW"] for f in r["feedsOut"]} == {"A": 225, "B": 225} and r["totalW"] == 450
    r = calc.analyze_rack(rk, [server, item(5, 30, 1, "rear", kind="other", declaredW=60)], NOW)          # any kind; no branch = both
    assert (r["totalW"], r["feedUnknown"], r["powerStatus"]) == (360, 1, "ok") and {f["loadW"] for f in r["feedsOut"]} == {360}


def test_missing_data_is_not_safe_and_level_is_explained():
    r = calc.analyze_rack(rack(), [dev(1, 1, 2, declaredW=100)], NOW)                      # no kW declared
    assert (r["level"], r["levelText"], r["levelTone"], r["why"]) == ("ok", "Chưa đủ dữ liệu", "na", "chưa khai kW")
    r = calc.analyze_rack(rack(powerKw=8), [dev(1, 1, 2)], NOW)                             # one device of unknown power
    assert (r["level"], r["gap"]) == ("ok", "1 thiết bị chưa rõ công suất")
    r = calc.analyze_rack(rack(powerKw=8, maxKg=500), [dev(1, 1, 2, declaredW=100)], NOW)   # floor limit, no kg
    assert (r["levelText"], r["gap"]) == ("Chưa đủ dữ liệu", "thiếu kg của 1 thiết bị")
    r = calc.analyze_rack(rack(powerKw=8), [dev(1, 1, 2, declaredW=100)], NOW)
    assert (r["levelText"], r["levelTone"], r["why"]) == ("AN TOÀN", "ok", "")
    r = calc.analyze_rack(rack(powerKw=1), [dev(1, 1, 2, declaredW=950)], NOW)              # 95 % of 1 kW
    assert (r["level"], r["levelText"], r["why"]) == ("bad", "CẢNH BÁO", "công suất 95,0 %")
    r = calc.analyze_rack(rack(), [dev(1, 11, 1), dev(2, 11, 1)], NOW)                      # no kW, but the overlap still wins
    assert (r["level"], r["gap"], r["why"]) == ("crit", "", "2 thiết bị chồng U11")
