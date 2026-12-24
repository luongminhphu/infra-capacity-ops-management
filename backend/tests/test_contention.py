"""ICO v2 G9c: contention — ready / co-stop formula, levels, sustained balloon / swap, cluster share, the QueryPerf reader (batches,
cut by limit, counter ids), store + metrics history, inbox items; CPU load per day for right-sizing (usage.py)."""
import datetime as dt
from types import SimpleNamespace as NS

from pyVmomi import vim

from app.capacity import right_vcpu
from app.contention import rules as R, service, usage
from app.contention.models import ContentionState, VmCpuDay
from app.models import MetricPoint
from app.vcenter import perf
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)


def test_ready_formula_and_units():
    assert perf.ready_pct(1600, 4) == 2.0                 # 1 600 ms in a 20 s sample on 4 vCPU = 2 %
    assert perf.ready_pct(2000, 1) == 10.0 and perf.ready_pct(100, 0) is None
    assert perf.to_row({"ready": 3200, "costop": 800, "balloon": 524288, "swapped": 0, "latency": 23.44}, 8) == \
        {"readyPct": 2.0, "costopPct": 0.5, "balloonMB": 512.0, "swappedMB": 0.0, "latencyMs": 23.4}


def test_levels_and_sustained_memory():
    assert R.assess({"readyPct": 4.9}) == ("ok", [])
    assert R.assess({"readyPct": 5.0}) == ("warn", ["CPU ready 5%"])
    assert R.assess({"readyPct": 12.5, "costopPct": 3.1, "latencyMs": 55}) == ("bad", ["CPU ready 12,5%", "độ trễ disk 55 ms", "co-stop 3,1%"])
    assert R.assess({"balloonMB": 512, "balloonPolls": 2})[0] == "ok"            # not yet sustained
    assert R.assess({"balloonMB": 512, "balloonPolls": 3}) == ("warn", ["balloon 512 MB (3 lần liên tiếp)"])
    assert R.assess({"swappedMB": 64, "swapPolls": 3})[0] == "bad"


def test_percentile_and_cluster_figures():
    assert R.percentile([], 95) is None and R.percentile([3.0], 95) == 3.0
    assert R.percentile([float(i) for i in range(1, 11)], 95) == 10.0 and R.percentile([float(i) for i in range(1, 21)], 95) == 19.0
    vms = [{"cluster": "A", "readyPct": r, "costopPct": c} for r, c in ((1.0, 0.0), (5.0, 1.0), (9.0, 2.0), (2.0, 0.5))]
    vms += [{"cluster": "B", "readyPct": None, "costopPct": None}, {"cluster": None, "readyPct": 50.0}]
    assert R.cluster_figures(vms) == {"A": {"readyP95": 9.0, "costopP95": 2.0, "contendedPct": 50.0}, "B": {}}


def test_cluster_share():
    vms = [{"vcenterKey": "vc1", "cluster": "PRD", "level": "warn" if i < 2 else "ok", "readyPct": 6 if i < 2 else 1} for i in range(10)]
    vms += [{"vcenterKey": "vc1", "cluster": "DEV", "level": "warn" if i < 1 else "ok", "readyPct": 1} for i in range(10)]
    c = {x["cluster"]: x for x in R.clusters(vms)}
    assert (c["PRD"]["level"], c["PRD"]["sharePct"], c["PRD"]["readyAvg"]) == ("bad", 20.0, 2.0)   # exactly 20 % → CẢNH BÁO
    assert (c["DEV"]["level"], c["DEV"]["sharePct"]) == ("ok", 10.0)


CPU_AT = dt.datetime(2026, 11, 21, 16, 30, tzinfo=dt.timezone.utc)       # 23:30 in Vietnam


LUNS = {"naa.624A9370aa": {7: [30, 34], 8: [0, 1], 9: [50]}, "naa.600a0980bb": {7: [1], 8: [0], 9: [0]}, "mpx.vmhba32": {7: [90], 8: [9], 9: [5]}}


class _PM:
    """PerformanceManager stand-in: counter list + QueryPerf answering each entity with fixed samples."""
    def __init__(self):
        self.calls = []
        names = [("cpu", "ready", "summation", 1), ("cpu", "costop", "summation", 2), ("mem", "vmmemctl", "average", 3),
                 ("mem", "swapped", "average", 4), ("disk", "maxTotalLatency", "latest", 5), ("cpu", "usage", "average", 6),
                 ("disk", "deviceLatency", "average", 7), ("disk", "kernelLatency", "average", 8), ("disk", "commandsAveraged", "average", 9),
                 ("cpu", "maxlimited", "summation", 10), ("net", "droppedRx", "summation", 11), ("net", "packetsRx", "summation", 12)]
        self.perfCounter = [NS(key=k, groupInfo=NS(key=g), nameInfo=NS(key=n), rollupType=r) for g, n, r, k in names]

    def QueryPerf(self, querySpec):
        self.calls.append(len(querySpec))
        if querySpec[0].metricId[0].instance == "*":
            assert {type(s.entity) for s in querySpec} == {vim.HostSystem}
            return [NS(entity=s.entity, sampleInfo=[], value=[NS(id=NS(counterId=c, instance=lun), value=v) for lun, vals in LUNS.items()
                                                              for c, v in vals.items()]) for s in querySpec]
        out = []
        for s in querySpec:
            vals = {1: [1600, 1600], 2: [0], 3: [0], 4: [0], 5: [10, 30], 6: [2500] * 180, 10: [800], 11: [3], 12: [997]}
            out.append(NS(entity=s.entity, sampleInfo=[NS(timestamp=CPU_AT + dt.timedelta(seconds=20 * i)) for i in range(s.maxSample)], value=[NS(id=NS(counterId=m.counterId), value=vals[m.counterId]) for m in s.metricId]))
        return out


def test_reader_batches_cut_and_counters():
    pm = _PM()
    vms = {f"vm-{i}": (vim.VirtualMachine(f"vm-{i}"), {"summary": NS(runtime=NS(powerState="poweredOn" if i != 3 else "poweredOff",
                                                                                host=vim.HostSystem("host-1")),
                                                                    config=NS(name=f"app{i:03d}", numCpu=4 if i % 2 else 8))})
           for i in range(120)}
    hosts = {"host-1": (vim.HostSystem("host-1"), {"name": "esx01"})}
    res = perf.read(NS(perfManager=pm), hosts, vms, {"host-1": ("esx01", "PRD")}, max_vms=100)
    assert pm.calls == [50, 50, 1, 40, 40, 20, 1, 50, 50]   # 2 VM batches of 50 + hosts + the counters that say why + LUNs of the host + the CPU hour; one call per batch, not per VM
    assert len(res["cpu"]) == 100 and res["cpu"]["name:app000"] == {      # 2 500 = 25 %; the hour crosses midnight
        dt.date(2026, 11, 21): (1 << 47, 25.0, 0), dt.date(2026, 11, 22): (1, 25.0, 0)}
    assert (len(res["vms"]), res["cut"]) == (100, 19)    # 119 powered on, largest vCPU first, 19 cut and reported
    assert all(v["vcpu"] == 8 for v in res["vms"][:59]) and res["vms"][0]["readyPct"] == 1.0     # 1 600 ms on 8 vCPU = 1 %
    assert res["vms"][0]["limitedPct"] == 0.5 and res["vms"][0]["dropPct"] == 0.3 and "activeMB" not in res["vms"][0]    # not returned = not in the row
    # only the LUN with I/O; the idle LUN and the boot card are left out
    assert res["hosts"] == [{"host": "esx01", "cluster": "PRD", "balloonMB": 0.0, "latencyMs": 20.0, "cpuPct": 25.0, "luns": {"624a9370aa": [32.0, 0.5]}}]


def test_dropped_packets_need_traffic():
    assert perf.to_row({"dropRx": 1, "packetsRx": 99}, 2) == {"dropPct": 0.0}                  # 4 500 packets in 15 minutes
    assert perf.to_row({"dropRx": 1, "packetsRx": 999, "dropTx": 40, "packetsTx": 960}, 2) == {"dropPct": 4.0}
    assert perf.to_row({"dropRx": 5}, 2) == {}


def test_store_history_and_inbox(db, monkeypatch):  # noqa: F811
    from app import inbox
    monkeypatch.setattr("app.vm_ip.attach", lambda _db, rows, **_k: rows)
    hot = {"vm": "db01", "cluster": "PRD", "host": "esx01", "vcpu": 8, "readyPct": 12.0, "costopPct": 1.0, "balloonMB": 0.0,
           "swappedMB": 256.0, "latencyMs": 5.0}
    quiet = [{"vm": f"app{i}", "cluster": "PRD", "host": "esx01", "vcpu": 2, "readyPct": 0.5, "costopPct": 0.0, "balloonMB": 0.0,
              "swappedMB": 0.0, "latencyMs": 2.0} for i in range(9)]
    t0 = dt.datetime(2026, 11, 21, 1, 0)
    for k in range(3):
        n = service.store(db, "vc1", {"perf": {"vms": [hot] + quiet, "hosts": [{"host": "esx01", "cluster": "PRD", "latencyMs": 4.0, "balloonMB": 0}]}},
                          t0 + dt.timedelta(minutes=15 * k))
        db.commit()
    assert n == 11
    assert db.query(MetricPoint).filter_by(kind="vm").count() == 3 * 10 * 3     # 3 points per VM and sync
    s = db.query(ContentionState).filter_by(name="db01").one()
    assert s.swap_polls == 3
    rep = service.report(db)
    assert (rep["vms"][0]["name"], rep["vms"][0]["level"]) == ("db01", "bad")
    assert rep["clusters"][0]["sharePct"] == 10.0 and rep["summary"]["badVms"] == 1
    assert rep["summary"]["level"] == "bad"
    h = service.history(db, "vm", "db01", "vc1", 7, now=t0 + dt.timedelta(hours=1))
    assert [p[1] for p in h["readyPct"]] == [12.0, 12.0, 12.0]
    assert service.store(db, "vc1", {"perf": None}) == 0 and db.query(ContentionState).count() == 11    # read error: kept
    cl = {m: v for m, v in db.query(MetricPoint.metric, MetricPoint.value).filter_by(kind="cluster", entity="vc1:PRD", at=t0)}
    assert cl == {"readyP95": 12.0, "costopP95": 1.0, "contendedPct": 10.0}
    hm = service.heatmap(db, "readyP95", 7, now=t0 + dt.timedelta(hours=1))
    assert hm["clusters"] == [{"key": "vc1:PRD", "name": "PRD", "vcenter": "vc1"}] and len(hm["hours"]) == 3
    assert hm["values"] == [[0, j, 12.0] for j in range(3)] and hm["thresholds"] == {"warn": 5.0, "bad": 10.0} and hm["unit"] == "%"
    items = inbox.contention_items(db)
    assert [i["title"] for i in items] == ["VM db01: nghẽn tài nguyên"]
    assert "CPU ready 12%" in items[0]["detail"] and "swap 256 MB (3 lần liên tiếp)" in items[0]["detail"]


def test_day_loads_busiest_half_hour():
    at = dt.datetime(2026, 11, 21, 2, 0, tzinfo=dt.timezone.utc)          # 09:00 in Vietnam
    hour = [(at + dt.timedelta(seconds=20 * i), 5.0 if i < 90 else 80.0) for i in range(180)]
    assert perf.day_loads(hour) == {dt.date(2026, 11, 21): (0b11 << 18, 80.0, 1 << 19)}
    assert perf.day_loads(hour[:119]) == {dt.date(2026, 11, 21): (1 << 18, 5.0, 0)}   # 29 samples of 09:30 are not enough


FULL, D0 = (1 << 48) - 1, dt.date(2026, 11, 1)


def _days(db, n, load, vcpu=16, vm="app"):  # noqa: F811
    row = {}
    for i in range(n):
        row = {"vm": vm, "instanceUuid": None, "vcpu": vcpu}
        usage.update(db, "vc1", [row], {f"name:{vm}": {D0 + dt.timedelta(days=i): (*load(i), 0)}},
                     dt.datetime(2026, 11, 1, 5, 0) + dt.timedelta(days=i))
        db.flush()
    return row["cpuBusyPct"], row["cpuPeakPct"], row["cpuDays"]


def test_usage_figures_over_the_month(db):  # noqa: F811
    assert _days(db, 30, lambda i: (FULL, 90.0 if i >= 27 else 12.0)) == (12.0, 90.0, 30)     # 3 month-end days: only the peak
    assert _days(db, 30, lambda i: (FULL, 85.0 if i % 5 == 0 else 5.0), vm="weekly") == (85.0, 85.0, 30)   # 1 day in 5 does count
    assert _days(db, 20, lambda i: (0x333333333333, 5.0), vm="slow")[2] == 0              # polled every 2 hours: 24 half-hours


def test_usage_merge_resize_and_failed_read(db):  # noqa: F811
    now, day = dt.datetime(2026, 11, 20, 5, 0), dt.date(2026, 11, 20)

    def sync(vcpu, loads, name="a"):
        row = {"vm": name, "instanceUuid": "u1", "vcpu": vcpu}
        usage.update(db, "vc1", [row], loads, now)
        db.flush()
        return row.get("cpuBusyPct"), row.get("cpuPeakPct"), row.get("cpuDays")

    assert sync(8, {}) == (None, None, None)                                  # never measured
    assert sync(8, {"u1": {day: (0b011, 30.0, 0b001)}}) == (30.0, 30.0, 0)
    assert sync(8, {"u1": {day: (0b110, 20.0, 0b100)}}, name="renamed") == (30.0, 30.0, 0)
    assert db.query(VmCpuDay.slots, VmCpuDay.busy_pct, VmCpuDay.hot_slots).one() == (0b111, 30.0, 0b101)
    assert sync(8, {}) == (30.0, 30.0, 0)                                     # counters not read: the table still answers
    assert sync(0, {"u1": {day: (1, 99.0, 0)}}) == (None, None, None)            # configuration not readable
    assert sync(4, {}) == (None, None, 0)                                     # resized: collecting again
    assert sync(4, {"u1": {day: (0b1000, 50.0, 0)}}) == (50.0, 50.0, 0)
    assert db.query(VmCpuDay.vcpu, VmCpuDay.slots).one() == (4, 0b1000)
    now += dt.timedelta(days=46)
    sync(4, {})
    assert db.query(VmCpuDay).count() == 0


def test_usage_cut_taken_back_starts_again(db):  # noqa: F811
    from app.capacity import right_vcpu
    now = dt.datetime(2026, 11, 1, 5, 0)
    for i in range(24):
        vcpu, busy = (16, 12.0) if i < 20 else (8, 95.0) if i < 23 else (16, 47.5)
        row = {"vm": "a", "instanceUuid": "u1", "vcpu": vcpu, "isPoweredOn": True}
        usage.update(db, "vc1", [row], {"u1": {D0 + dt.timedelta(days=i): (FULL, busy, 0)}}, now + dt.timedelta(days=i))
        if i == 19:
            assert right_vcpu(row) == 8
    assert (row["cpuBusyPct"], row["cpuDays"], right_vcpu(row)) == (47.5, 1, None)


def test_usage_two_vms_of_one_name(db):  # noqa: F811
    rows = [{"vm": "app", "instanceUuid": u, "vcpu": 8} for u in ("u1", "u2")]
    day = dt.date(2026, 11, 20)
    usage.update(db, "vc1", rows, {"u1": {day: (1, 10.0, 0)}, "u2": {day: (1, 90.0, 0)}}, dt.datetime(2026, 11, 20, 5, 0))
    assert [r["cpuPeakPct"] for r in rows] == [10.0, 90.0]


def test_usage_vm_off_every_night(db):  # noqa: F811
    """On 07:00-19:00 in Vietnam, polled every 15 minutes: the nights count as measured at no load."""
    row, t = {}, dt.datetime(2026, 11, 1, 0, 0)
    for i in range(16 * 96):
        local, on = t + dt.timedelta(hours=7), 7 <= (t + dt.timedelta(hours=7)).hour < 19
        row = {"vm": "a", "instanceUuid": "u1", "vcpu": 8, "isPoweredOn": on,
               "powerOffDays": None if on else ((local.hour - 19) % 24 * 60 + local.minute) / 1440}
        slot = local.hour * 2 + local.minute // 30
        usage.update(db, "vc1", [row], {"u1": {local.date(): (1 << slot, 20.0, 0)}} if on else {}, t)
        db.flush()
        t += dt.timedelta(minutes=15)
    assert row["cpuDays"] == 15 and row["cpuBusyPct"] == 20.0


def test_off_slots_only_the_time_off():
    now = dt.datetime(2026, 11, 20, 1, 40)                     # 08:40 in Vietnam
    assert usage.off_slots(0.02, now) == {}                    # half an hour off, no whole half-hour of it past
    assert usage.off_slots(0.05, now) == {dt.date(2026, 11, 20): (0b11 << 15, 0.0, 0)}      # since 07:28: 07:30 and 08:00


def test_usage_long_time_off_is_not_measured_load(db):  # noqa: F811
    """2 days at 40 %, off for 28 days, on again: still 2 days measured, no cut proposed. Hours never read say nothing either."""
    t, row = dt.datetime(2026, 10, 1, 5, 0), {}

    def sync(on, off_days=0.0, loads=None):
        row.clear()
        row.update({"vm": "dr", "instanceUuid": "u", "vcpu": 16, "isPoweredOn": on, "powerOffDays": off_days})
        usage.update(db, "vc1", [row], loads or {}, t)
        db.flush()
    for _ in range(2):
        sync(True, loads={"u": {(t + dt.timedelta(hours=7)).date(): ((1 << 48) - 1, 40.0, 0)}})
        t += dt.timedelta(days=1)
    for h in range(27 * 24):
        sync(False, (h + 1) / 24)
        t += dt.timedelta(hours=1)
    sync(True)
    assert (row["cpuDays"], row["cpuBusyPct"], right_vcpu(row)) == (2, 40.0, None)
