"""VP-3: what holds a vCPU cut back (contention/hold.py), the plan of one VM (showback/plan.py), which proposals relieve contention, and the
load before / after a cut (showback/cut_effect.py)."""
import datetime as dt
import json

import pytest
from sqlalchemy import event

from app import capacity, data_access, inbox
from app.baseline.models import CfgFactState
from app.contention import advice, hold, usage
from app.contention.models import ContentionState, VmCpuDay
from app.events.service import SOURCES as EVENT_SOURCES
from app.models import MetricPoint, VmSnapshot, VmSnapshotState
from app.showback import cut_effect, plan, reclaim, reclaim_track, service as showback
from app.showback.models import ReclaimItem, UnitPrice
from tests.test_contention import FULL, db  # noqa: F401
from tests.test_reclaim_track import D0, DAY, QUIET, vm, w  # noqa: F401
from tests.test_vm_advice import demo  # noqa: F401

NOW = dt.datetime(2026, 11, 30, 5, 0)
PRICES = {"vcpu": 100_000, "ram_gb": 20_000, "disk_gb": {"": 1_000}}


def _sync(db, now, facts=None, ram=64.0, loads=None, **perf):  # noqa: F811
    """One sync of VM "app" (16 vCPU, 12 % busy); perf = its counters."""
    row = {"vm": "app", "instanceUuid": "u1", "vcpu": 16, "ramGB": ram, "isPoweredOn": True}
    extras = {"perf": {"vms": [{"vm": "app", "instanceUuid": "u1", **perf}]}, "config": {"vms": [{"vm": "app", "facts": facts or {}}]}}
    day = (now + dt.timedelta(hours=7)).date()
    usage.update(db, "vc1", [row], loads or {"u1": {day: (FULL, 12.0, 0)}}, now, hold.now_held(db, "vc1", extras))
    hold.apply(db, "vc1", [row], extras, now)
    db.flush()
    return row


def _month(db, now=NOW, **perf):  # noqa: F811
    day = (now + dt.timedelta(hours=7)).date()
    return _sync(db, now, loads={"u1": {day - dt.timedelta(days=i): (FULL, 12.0, 0) for i in range(29, -1, -1)}}, **perf)


def test_cpu_limit_holds_the_cut_for_a_week(db):  # noqa: F811
    assert capacity.right_vcpu(_month(db, limitedPct=0.4)) == 8                          # under 1 %: noise
    assert _sync(db, NOW + DAY, limitedPct=6.0)["cpuHold"] is None                       # one day is not enough
    row = _sync(db, NOW + 2 * DAY, limitedPct=6.0)
    assert row["cpuHold"] == "bị CPU limit giữ lại ở 2 trong 7 ngày gần nhất" and capacity.right_vcpu(row) is None
    held = [_sync(db, NOW + i * DAY, limitedPct=0.0)["cpuHold"] is not None for i in range(3, 10)]
    assert held == [True] * 5 + [False] * 2                                              # the first marked day leaves the week on day 8


def test_ram_marks_need_three_syncs_in_a_row(db):  # noqa: F811
    assert _month(db, balloonMB=512.0)["cpuHold"] is None
    db.add(ContentionState(vcenter_key="vc1", kind="vm", name="app", balloon_polls=2))
    db.flush()
    assert _sync(db, NOW, balloonMB=512.0, limitedPct=0.0)["cpuHold"] == "balloon hoặc swap kéo dài trong 7 ngày gần nhất"
    assert db.query(VmCpuDay.held).filter(VmCpuDay.held.isnot(None)).all() == [(hold.RAM,)]


def test_configuration_and_storage_hold_the_cut(db):  # noqa: F811
    _month(db)
    assert _sync(db, NOW, {"cpuLimitMhz": 2000})["cpuHold"] == "VM đặt CPU limit 2.000 MHz, chưa đo được mức bị giữ lại"
    assert _sync(db, NOW, {"cpuLimitMhz": 2000}, limitedPct=0.0)["cpuHold"] is None       # measured: the limit does not bite
    assert _sync(db, NOW, {"memLimitMB": 32768})["cpuHold"] == "memory limit 32,0 GB thấp hơn RAM cấp"
    assert _sync(db, NOW, {"memLimitMB": 65536})["cpuHold"] is None
    for i in range(12):
        db.add(MetricPoint(kind="vm", entity="vc1:app", metric="latencyMs", at=NOW - dt.timedelta(hours=i), value=30.0 if i < 2 else 3.0))
    assert _sync(db, NOW)["cpuHold"] is None                                             # 2 slow readings: a backup hour
    for i in range(2):
        db.add(MetricPoint(kind="vm", entity="vc1:app", metric="latencyMs", at=NOW - dt.timedelta(hours=20 + i), value=25.0))
    assert _sync(db, NOW)["cpuHold"] == "độ trễ disk từ 20 ms ở 4 / 14 lần đo trong 7 ngày"


def test_limits_of_the_last_read_hold_when_this_read_failed(db):  # noqa: F811
    _month(db)
    db.add(CfgFactState(vcenter_key="vc1", scope="vm", entity="app", facts=json.dumps({"memLimitMB": 32768, "cpuHotAdd": False})))
    db.flush()
    assert _sync(db, NOW)["cpuHold"] == "memory limit 32,0 GB thấp hơn RAM cấp"
    assert _sync(db, NOW, {"cpuHotAdd": False})["cpuHold"] is None                       # read this time: the limit is gone


def test_vms_of_one_name_are_held_by_their_own_marks_only(db):  # noqa: F811
    rows = [{"vm": "app", "instanceUuid": u, "vcpu": 16, "ramGB": 64, "isPoweredOn": True, "cpuBusyPct": 5.0, "cpuPeakPct": 5.0, "cpuDays": 20} for u in ("a", "b")]
    hold.apply(db, "vc1", rows, {"config": {"vms": [{"vm": "app", "facts": {"memLimitMB": 1}}]}}, NOW)
    assert [r["cpuHold"] for r in rows] == [None, None]
    rows[0]["heldDays"] = [hold.LIMIT, hold.LIMIT]
    hold.apply(db, "vc1", rows, {}, NOW)
    assert rows[0]["cpuHold"].startswith("bị CPU limit") and rows[1]["cpuHold"] is None


# ---------------------------------------------------------------- the plan of one VM
V = {"vm": "app", "vcpu": 16, "ramGB": 64.0}


def _it(kind, saving, **more):
    return {"kind": kind, "saving": saving, "reason": "lý do", **more}


def test_plan_order_money_and_one_power_off():
    p = plan.steps(V, [_it("rightsize", 800_000, vcpuAfter=8), _it("snapshot", 50_000)],
                   [{"key": "cpu_limit", "action": "Gỡ hoặc nâng CPU limit của VM."}, {"key": "ram", "limited": True, "ramAfter": 80}, {"key": "pool_cpu", "action": "Nâng CPU limit của pool."},
                    {"key": "numa", "strength": "strong", "step": "Tắt CPU hot-add"}], PRICES)
    assert [(s["key"], s["off"], s.get("saving"), s.get("cost")) for s in p["steps"]] == [
        ("snapshot", False, 50_000, None), ("cpu_limit", False, None, None), ("pool_cpu", False, None, None), ("mem_limit", False, None, None),
        ("vcpu", True, 800_000, None), ("ram", True, None, 320_000)]                       # the vCPU cut already solves NUMA
    assert (p["saving"], p["cost"], p["off"]) == (850_000, 320_000, True)


def test_plan_of_a_vm_reclaimed_whole_is_one_step():
    p = plan.steps(V, [_it("idle", 1_540_000), _it("snapshot", 0)], [{"key": "cpu_limit", "action": "x"}], PRICES)
    assert [s["key"] for s in p["steps"]] == ["idle"] and p["saving"] == 1_540_000 and not p["off"]


def test_plan_without_prices_and_of_a_held_vm():
    p = plan.steps({**V, "cpuHold": "memory limit 32 GB thấp hơn RAM cấp"}, [_it("rightsize_ram", 0, ramAfter=40)], [], {})
    assert p["steps"] == [{"key": "ram", "text": "Giảm RAM 64 → 40 GB, sau khi owner xác nhận", "off": True}] and p["saving"] == 0
    assert p["note"].startswith("Chưa xét giảm vCPU: memory limit 32 GB")
    assert plan.steps(V, [], [], PRICES) is None


def test_helps_only_when_somebody_waits():
    rows = [_it("rightsize", 1, vm="big", vcenterKey="vc1"), _it("rightsize_ram", 1, vm="big", vcenterKey="vc1"), _it("snapshot", 1, vm="big", vcenterKey="vc1")]
    raw = {("vc1", "big"): {"host": "h1"}}
    reclaim.helps(rows, raw, {"cpu": {("vc1", "h1"): {"big", "a", "b"}}, "ram": {("vc1", "h1"): {"big"}}, "costop": {("vc1", "big"): 4.5}})
    assert [r.get("helps") for r in rows] == ["VM đang co-stop 4,5 %; 2 VM khác trên host h1 đang chờ CPU", None, None]


@pytest.fixture()
def priced(demo):  # noqa: F811
    fy = showback.fiscal_year(demo)
    demo.add_all([UnitPrice(fiscal_year=fy, item=i, amount=a) for i, a in (("vcpu", 100_000), ("ram_gb", 20_000), ("disk_gb", 1_000), ("backup_gb", 500))])
    off = demo.query(VmSnapshot).filter_by(is_powered_on=False).first()
    off.power_off_days = 200
    demo.add(VmSnapshotState(vcenter_key="vc1", vm=off.vm, snapshot_count=1, oldest_at=dt.datetime.utcnow() - 40 * DAY, size_gb=50.0))
    demo.commit()
    data_access.invalidate_run_cache()
    return demo


def test_cuts_without_a_price_are_counted_not_dropped_in_silence(priced, monkeypatch):
    # rows of the other sources (file / licence / datastore) are not "priced cuts" and must not lower the count
    monkeypatch.setattr(reclaim, "license_rows", lambda *a, **k: [{**dict.fromkeys(("ip", "vcenterKey", "cluster", "system", "owner"), None), "vm": "", "kind": "idle_license", "saving": 0, "reason": "", "code": f"L{i}"} for i in range(3)])
    full = reclaim.report(priced)
    cuts = sum(1 for r in full["items"] if r["kind"].startswith("rightsize"))
    priced.query(UnitPrice).filter(UnitPrice.item.in_(["vcpu", "ram_gb"])).delete()
    priced.commit()
    bare = reclaim.report(priced)
    assert cuts and full["unpricedCuts"] == 0 and bare["unpricedCuts"] == cuts and len(bare["items"]) == len(full["items"]) - cuts


def test_page_and_reclaim_give_the_same_money(priced):
    rep, rc = advice.report(priced), reclaim.report(priced)
    plans = {r["name"]: r["plan"] for r in rep["vms"] + rep["others"] if r["plan"]}
    want = {}
    for r in rc["items"]:
        if r["kind"] in ("decommission", "idle", "rightsize", "rightsize_ram", "snapshot"):
            want[r["vm"]] = want.get(r["vm"], 0) + r["saving"]
    assert want and {n: p["saving"] for n, p in plans.items() if p["saving"]} == {n: s for n, s in want.items() if s}
    assert any(len(p["steps"]) >= 2 for p in plans.values())
    whole, = rep["others"]
    paid = next(r for r in rc["items"] if r["kind"] == "snapshot" and r["vm"] == whole["name"])
    assert [s["key"] for s in whole["plan"]["steps"]] == ["decommission"] and paid["saving"] == 0 and paid["reason"].endswith("tiền đã tính trong thu hồi VM")
    assert all(r["reason"] and r["ip"] for r in rc["held"]) and rc["held"]
    assert not {r["vm"] for r in rc["held"]} & {r["vm"] for r in rc["items"] if r["kind"] in ("rightsize", "idle", "decommission")}
    # the VM card, which reads one VM only, says the same
    vms = {v["vm"]: v for v in data_access.get_latest_combined(priced, None)[1]}
    for r in [x for x in rep["vms"] if x["plan"]][:15] + rep["others"][:5]:
        assert advice.plan_for_vm(priced, vms[r["name"]], r.get("causes") or [], None) == r["plan"]


def test_queries_do_not_grow_with_the_vms(priced):
    seen = []
    listen = lambda *a: seen.append(a[2])  # noqa: E731
    event.listen(priced.get_bind(), "before_cursor_execute", listen)
    try:
        vms = len(advice.report(priced)["vms"])
    finally:
        event.remove(priced.get_bind(), "before_cursor_execute", listen)
    assert len(seen) < 60 < vms, (len(seen), vms)


# ---------------------------------------------------------------- before / after a cut
def _points(w, name, ready, days=7):  # noqa: F811
    for i in range(days * 4):
        w.db.add(MetricPoint(kind="vm", entity=f"vc1:{name}", metric="readyPct", at=w.now - dt.timedelta(hours=6 * i), value=ready))
    w.db.commit()


def _cut_vm(w, busy, days, n):  # noqa: F811
    w.day([vm(vcpu=8, cpu_busy_pct=busy, cpu_peak_pct=busy, cpu_days=days)], n=n)


def test_cut_is_compared_and_a_worse_vm_is_reported(w):  # noqa: F811
    w.day([vm(vcpu=16, **QUIET)])
    _points(w, "app", 1.0)
    _cut_vm(w, 95.0, 3, 4)
    it, = w.items()
    assert it.state == "done" and json.loads(it.perf)["before"] == {"busy": 3.0, "ram": None, "ready": 1.0, "costop": None}
    view = lambda: reclaim_track.cleaned(w.db, now=w.now)["items"][0]["effect"]  # noqa: E731
    assert view() == {"level": "none", "text": "Chờ đủ 7 ngày sau khi cắt"}
    _cut_vm(w, 95.0, 9, 5)                                                          # 9 days measured: the p90 is still the peak
    assert cut_effect.worse(w.db, w.now) == [] and view()["level"] == "none"
    _points(w, "app", 7.0)
    _cut_vm(w, 95.0, 10, 1)
    bad, = cut_effect.worse(w.db, w.now)
    assert (bad["vm"], bad["ip"]) == ("app", it.ip) and view()["level"] == "bad"
    assert bad["text"] == "VM xấu đi: CPU lúc bận 95 %. Trả lại cấu hình cũ (CPU lúc bận 3 → 95 %; CPU ready p95 1,0 → 7,0 %)"
    # half of the cut given back: compared again from that day
    w.day([vm(vcpu=12, cpu_busy_pct=60, cpu_peak_pct=60, cpu_days=1)])
    assert (it.qty_after, cut_effect.worse(w.db, w.now)) == (12, []) and "after" not in json.loads(it.perf)
    w.day([vm(vcpu=16, **QUIET)])
    assert it.state == "reverted"


def test_worse_ends_after_a_month_and_a_tight_host_is_no_bad_cut(w):  # noqa: F811
    w.day([vm(vcpu=16, **QUIET)])
    _points(w, "app", 1.0)
    _cut_vm(w, 40.0, 12, 8)
    _points(w, "app", 9.0)
    _cut_vm(w, 40.0, 12, 1)
    it, = w.items()
    assert cut_effect.view(it, w.now) == {"level": "ok", "text": "CPU lúc bận 3 → 40 %; CPU ready p95 1,0 → 9,0 %. Host đang chật, không phải do cắt"}
    _cut_vm(w, 95.0, 20, 1)
    assert len(cut_effect.worse(w.db, w.now)) == 1
    _cut_vm(w, 95.0, 30, 25)
    assert cut_effect.worse(w.db, w.now) == [] and cut_effect.view(it, w.now)["level"] == "none"      # still bad: never shown as fine


def test_a_held_proposal_stays_open_past_a_week(w):  # noqa: F811
    w.day([vm(vcpu=16, **QUIET)])
    first = w.items()[0].id
    w.day([vm(vcpu=16, cpu_hold="memory limit 32 GB thấp hơn RAM cấp", **QUIET)], n=20)
    assert [i.id for i in w.items()] == [first]
    _cut_vm(w, 40.0, 1, 4)                                                          # limit removed and vCPU cut in the same power-off
    assert [(i.id, i.state) for i in w.items()] == [(first, "done")]


def test_ram_partly_given_back_is_not_judged_again(w):  # noqa: F811
    it = ReclaimItem(kind="rightsize_ram", name="app", state="done", perf=json.dumps({"before": {"ram": 50.0}, "since": "2026-11-01T00:00:00Z", "worse": ["x"]}))
    cut_effect.resized(it, None)                                                    # the 30-day peak still holds the days at the smaller size
    assert json.loads(it.perf) == {"before": {"ram": 50.0}} and cut_effect.view(it, w.now)["level"] == "none"


def test_a_cut_put_back_before_it_counts_leaves_nothing(w):  # noqa: F811
    w.day([vm(vcpu=16, **QUIET)])
    _points(w, "app", 1.0)
    _cut_vm(w, 40.0, 1, 1)
    assert json.loads(w.items()[0].perf)["before"]["ready"] == 1.0
    w.day([vm(vcpu=16, **QUIET)])
    it, = w.items()
    assert it.state == "open" and json.loads(it.perf) == {"before": {"busy": 3.0, "ram": None}}


def test_ram_cut_is_judged_on_the_ram_in_the_guest(w):  # noqa: F811
    now = D0
    it = ReclaimItem(kind="rightsize_ram", vcenter_key="vc1", object_key="u", name="app", state="done", qty_before=64, qty_after=40, last_seen=now, proposed_at=now,
                     decided_at=now, perf=json.dumps({"before": {"ram": 50.0}, "since": (now - 8 * DAY).isoformat()}))
    w.db.add(it)
    w.db.flush()
    v = {"vm": "app", "ramGB": 40.0, "isPoweredOn": True, "cpuBusyPct": 99.0, "cpuDays": 30}
    for peak, worse in ((89.0, 0), (93.0, 1)):
        mem = {("vc1", "app"): {"peakPct": peak, "trendDays": 30, "totalGB": 40.0}}
        cut_effect.measure(w.db, [it], lambda _i: v, mem, now)
        assert len(cut_effect.worse(w.db, now)) == worse
    assert cut_effect.worse(w.db, now)[0]["text"].startswith("VM xấu đi: đỉnh RAM trong HĐH 93 %.")


def test_reclaim_source_opens_no_incident(w):  # noqa: F811
    from app import alert_rules
    assert "reclaim" not in EVENT_SOURCES and alert_rules.SOURCES["reclaim"][1:] == (False, "bad")
    assert inbox.reclaim_items(w.db) == []
