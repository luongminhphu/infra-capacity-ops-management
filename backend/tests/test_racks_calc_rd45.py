"""racks/calc.py RD-4/RD-5: branches A/B, redundancy, BTU, kg, reservations, stranded capacity, fit, elevation."""
import datetime as dt

from app.racks import calc

NOW = dt.datetime(2026, 12, 12, 8, 0)
TODAY = dt.date(2026, 12, 15)


def rack(**kw):
    return {"id": 1, "name": "R1", "uCount": 42, "powerKw": None, "warnPct": 80, **kw}


def dev(i, s, h, w=None, **kw):
    return {"id": i, "name": f"d{i}", "rackId": 1, "uStart": s, "uHeight": h, "qty": 1, "removed": False,
            "measuredAt": None, "currentW": None, "avgW": None, "peakW": None, "sinceAt": None,
            "declaredW": w, "ratedW": None, **kw}


def feed(name, a, v=230, ph=1, d=80):
    return {"name": name, "breakerA": a, "volts": v, "phases": ph, "deratePct": d}


def feeds_ab(kw_b=3):   # A = 5.888 kW; B = 3 kW (13 A x 230 V x 100 %... via 3 kW = 15 A x 200 V)
    return [feed("A", 32), feed("B", 15, v=200, d=100)]


def res(i=1, s=10, h=2, **kw):
    return {"id": i, "rackId": 1, "uStart": s, "uHeight": h, "face": None, "powerW": 0, "weightKg": 0,
            "project": "P", "holder": "x", "until": dt.date(2026, 12, 31), **kw}


def test_feed_kw():
    assert calc.feed_kw(32, 230, 1, 80) == 5.888
    assert calc.feed_kw(16, 400, 3, 80) == 8.868


def test_2n_uneven_branches_worst_case_per_branch():
    r = calc.analyze_rack(rack(feeds=feeds_ab()), [dev(1, 1, 2, 4000, feed="A")], NOW)
    a, b = r["feedsOut"]
    assert (a["kw"], a["loadW"], a["pct"], a["level"]) == (5.888, 4000, 67.9, "ok")
    assert (b["kw"], b["loadW"], b["pct"]) == (3.0, 0, 0.0)
    assert r["powerKw"] == 3.0 and r["pctPower"] == 67.9 and r["powerLevel"] == "ok"
    red = r["redundancy"]
    assert red["status"] == "ok" and red["singleFeed"] == ["d1"]
    assert red["loss"]["A"] == {"loadW": 0, "kwLeft": 3.0, "pct": 0.0}
    assert red["loss"]["B"]["loadW"] == 4000 and red["loss"]["B"]["pct"] == 67.9


def test_2n_ab_devices_overload_branch_b():
    r = calc.analyze_rack(rack(feeds=feeds_ab()), [dev(1, 1, 2, 2000, feed="AB"), dev(2, 3, 2, 1500, feed="AB")], NOW)
    b = r["feedsOut"][1]
    assert (b["loadW"], b["pct"], b["level"]) == (3500, 116.7, "crit")
    assert r["redundancy"]["status"] == "overload" and r["powerLevel"] == "crit" and r["level"] == "crit"


def test_shared_sums_kw_and_halves_ab():
    r = calc.analyze_rack(rack(feedMode="shared", feeds=feeds_ab()), [dev(1, 1, 2, 2000, feed="AB")], NOW)
    assert r["powerKw"] == 8.888 and r["redundancy"] is None
    assert [f["loadW"] for f in r["feedsOut"]] == [1000, 1000]


def test_unknown_feed_and_orphan_feed_note():
    r = calc.analyze_rack(rack(feeds=feeds_ab()), [dev(1, 1, 2, 1000)], NOW)
    assert r["feedUnknown"] == 1 and r["feedsOut"][0]["loadW"] == 1000 and "feedUnknown" not in r["redundancy"]
    r = calc.analyze_rack(rack(feeds=[feed("A", 32)]), [dev(1, 1, 2, 1000, feed="B")], NOW)
    assert r["devices"][0]["feedNote"] == "Nhánh B không có trong tủ: tính vào A"
    assert r["feedsOut"][0]["loadW"] == 1000 and r["redundancy"] is None


def test_old_rack_without_feeds_unchanged():
    r = calc.analyze_rack(rack(powerKw=8), [dev(1, 1, 2, 1000)], NOW)
    assert r["feedsOut"] == [] and r["redundancy"] is None and r["powerKw"] == 8 and r["pctPower"] == 12.5
    assert r["reservations"] == [] and r["reservedU"] == 0 and r["largestFreeAfter"] == r["largestFree"] == 40


def test_btu_and_weight():
    r = calc.analyze_rack(rack(), [dev(1, 1, 1, 1000)], NOW)
    assert r["btuH"] == 3412 and r["btuMissing"] == 0
    r = calc.analyze_rack(rack(maxKg=500), [dev(1, 1, 1, weightKg=20), dev(2, 2, 1, weightKg=20), dev(3, 3, 1)], NOW)
    assert (r["weightKg"], r["missingWeight"], r["pctKg"], r["kgLevel"]) == (40, 1, None, None) and r["level"] == "ok"
    r = calc.analyze_rack(rack(maxKg=500), [dev(1, 1, 1, weightKg=230), dev(2, 2, 1, weightKg=230)], NOW)
    assert (r["pctKg"], r["kgLevel"], r["level"]) == (92.0, "bad", "bad")
    r = calc.analyze_rack(rack(maxKg=400), [dev(1, 1, 1, weightKg=400)], NOW)
    assert r["kgLevel"] == "crit"


def test_reservation_only_shrinks_free_space():
    ds = [dev(1, 1, 2)]
    r = calc.analyze_rack(rack(), ds, NOW, [res(s=10, h=2, powerW=300, weightKg=10)], TODAY)
    assert r["usedU"] == 2 and r["errors"] == [] and r["largestFree"] == 40
    assert r["reservedU"] == 2 and r["reservedW"] == 300 and r["reservedKg"] == 10 and r["largestFreeAfter"] == 31
    assert r["reservations"][0]["active"] and not r["reservations"][0]["overlapsDevice"]
    r = calc.analyze_rack(rack(), ds, NOW, [res(until=dt.date(2026, 12, 14), powerW=300)], TODAY)
    assert r["reservedU"] == 0 and r["reservedW"] == 0 and r["largestFreeAfter"] == 40 and not r["reservations"][0]["active"]
    r = calc.analyze_rack(rack(), ds, NOW, [res(s=2, h=2)], TODAY)
    assert r["reservations"][0]["overlapsDevice"]


def test_stranded_power_and_u():
    # all U held after reservation, 8 kW x 90 % = 7200 W - 1000 W used = 6200 W stuck
    r = calc.analyze_rack(rack(powerKw=8, uCount=4), [dev(1, 1, 2, 1000)], NOW, [res(s=3, h=2)], TODAY)
    assert r["largestFreeAfter"] == 0 and r["freeW"] == 6200 and r["strandedW"] == 6200 and r["strandedU"] == 0
    r = calc.analyze_rack(rack(powerKw=8), [dev(1, 1, 2, 1000)], NOW)           # still U left: nothing stranded in W
    assert r["strandedW"] == 0
    # 1000 W x 90 % = 900 - 700 = 200 W left, 40 U free -> stranded U
    r = calc.analyze_rack(rack(powerKw=1), [dev(1, 1, 2, 700)], NOW)
    assert r["freeW"] == 200 and r["strandedU"] == 40
    r = calc.analyze_rack(rack(powerKw=None), [dev(1, 1, 2, 700)], NOW)
    assert r["freeW"] is None and r["strandedW"] is None and r["strandedU"] is None


def test_fit_rejections():
    rs = calc.analyze([rack(id=1, name="ok", powerKw=8),
                       rack(id=2, name="pw", powerKw=2),
                       rack(id=3, name="ab", feeds=feeds_ab()),
                       rack(id=4, name="kg", powerKw=8, maxKg=100)],
                      [dev(1, 1, 1, 100, rackId=1), dev(2, 1, 1, 1000, rackId=2, ),
                       dev(3, 1, 1, 1000, rackId=3, feed="AB"), dev(4, 1, 1, 100, rackId=4, weightKg=60)],
                      NOW, [res(id=1, rackId=2, s=10, h=1, powerW=700)], TODAY)
    f = calc.fit(rs, 2, 500, kg_needed=50)
    assert [x["name"] for x in f["fit"]] == ["ok", "ab"] and f["fit"][0]["headroomW"] == 8000 * 0.9 - 100 - 500
    why = {x["name"]: x["reason"] for x in f["rejected"]}
    # pw: 1000 + 700 reserved + 500 = 2200 >= 1800; ab: B 3 kW: (1000+500)/3000 = 50 % < 90 -> passes power,
    # loss: 1500 / 3000 ok -> fits too; kg: 60 + 50 >= 100
    assert why["pw"] == "Vượt điện" and why["kg"] == "Quá tải sàn" and "ab" not in why
    f = calc.fit(rs, 2, 2000, kg_needed=None)
    assert {x["name"]: x["reason"] for x in f["rejected"]}["ab"] == "Vượt điện"


def test_fit_notes_unchecked_floor_load():
    # Gate 2 F7: maxKg set, user gives kg, but one device has no kg -> still fits, with a note (no silent skip)
    rs = calc.analyze([rack(id=1, powerKw=8, maxKg=100)], [dev(1, 1, 1, 100, rackId=1, weightKg=None)], NOW)
    f = calc.fit(rs, 2, 500, kg_needed=50)
    assert f["rejected"] == [] and f["fit"][0]["note"] == "Chưa kiểm tải sàn: thiếu kg của 1 thiết bị"
    assert "note" not in calc.fit(rs, 2, 500)["fit"][0]


def test_fit_loss_of_redundancy():
    rs = calc.analyze([rack(feeds=[feed("A", 32), feed("B", 15, v=200, d=100)])], [dev(1, 1, 1, 100, feed="AB")], NOW)
    # B 3 kW carries every A+B watt once A is lost: room under 90 % = 2700 - 100
    assert calc.fit(rs, 1, 2500)["fit"][0]["headroomW"] == 2700 - 100 - 2500
    assert calc.fit(rs, 1, 2950)["rejected"][0]["reason"] == "Vượt điện"
    assert calc.analyze_rack(rack(feeds=[feed("A", 32), feed("B", 16, v=200, d=100)]), [dev(1, 1, 1, 100, feed="AB")], NOW)["redundancy"]["status"] == "ok"


def test_elevation_blocks_overlap_and_extra():
    item = {"uid": "i1", "itemId": 1, "passive": True, "kind": "blank", "name": "bl", "rackId": 1, "uStart": 40, "uHeight": 2, "face": "front"}
    r = calc.analyze_rack(rack(), [dev(1, 5, 2, face="front"), dev(2, 6, 2, face="front"), dev(3, None, None),
                                   dev(4, 20, 0), dev(5, 30, 1), item], NOW, [res(s=10, h=3, face="front")], TODAY)
    e = calc.elevation(r, "front")
    rows = {x["u"]: x for x in e["rows"]}
    assert len(e["rows"]) == 42 and e["rows"][0]["u"] == 42
    assert rows[6]["block"] == {"uid": "a1", "name": "d1", "kind": "device", "span": 2} and rows[5]["covered"] and not rows[6]["covered"]
    assert rows[41]["block"]["kind"] == "blank" and rows[12]["block"]["kind"] == "reservation" and rows[12]["block"]["span"] == 3
    assert rows[30]["block"]["name"] == "d5"
    assert e["extra"] == ["d2: chồng U6–7", "d3: chưa có vị trí"] and e["noU"] == ["d4"]
    assert rows[7]["block"] is None and calc.elevation(r, "rear")["rows"][29]["block"] is None


def test_elevation_rear_full_is_body():
    r = calc.analyze_rack(rack(), [dev(1, 1, 2), dev(2, 5, 1, face="front")], NOW)
    rear = {x["u"]: x for x in calc.elevation(r, "rear")["rows"]}
    assert rear[2]["block"]["kind"] == "body" and rear[5]["block"] is None


def test_free_w_per_branch_with_single_feed_devices():
    # Gate 2 F1: X 3000 W on A only, Y 3000 W on B only; each 32 A branch = 5888 W -> 51 % each
    r = calc.analyze_rack(rack(feeds=[feed("A", 32), feed("B", 32)]), [dev(1, 1, 2, 3000, feed="A"), dev(2, 5, 2, 3000, feed="B")], NOW)
    assert r["powerLevel"] == "ok" and r["freeW"] == round(5888 * 0.9 - 3000) and r["strandedU"] == 0
    assert calc.fit([r], 2, 500)["fit"][0]["headroomW"] == round(5888 * 0.9 - 3000) - 500


def test_shared_mode_checks_each_branch():
    # Gate 2 F2: shared, 5800 W on A only -> A 98,5 %; a new A+B server adds half its watts to A
    r = calc.analyze_rack(rack(feeds=[feed("A", 32), feed("B", 32)], feedMode="shared"), [dev(1, 1, 2, 5800, feed="A")], NOW)
    assert r["freeW"] == round((5888 * 0.9 - 5800) / 0.5)
    assert calc.fit([r], 2, 2000)["rejected"][0]["reason"] == "Vượt điện"


def test_shared_single_branch_takes_whole_new_device():
    # Gate 2 (RD-6) F1: shared with one 32 A branch, 4000 W -> room 5888*0.9 - 4000 = 1299 W, a 2000 W server does not fit
    r = calc.analyze_rack(rack(feeds=[feed("A", 32)], feedMode="shared"), [dev(1, 1, 2, 4000)], NOW)
    assert r["freeW"] == round(5888 * 0.9 - 4000) and calc.fit([r], 2, 2000)["rejected"][0]["reason"] == "Vượt điện"
