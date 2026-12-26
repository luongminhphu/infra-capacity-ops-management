"""VP-2 "Vì sao VM chậm?": every cause with its figures, not measured ≠ 0, hotSince, groups shared with Dọn rác, the demo and its queries."""
import datetime as dt

import pytest
from sqlalchemy import event
from sqlalchemy.orm import sessionmaker

from app.contention import advice, diagnose, service
from app.contention import rules as R
from app.contention.models import ContentionState
from app.showback import reclaim
from app.storage import chain
from app.vcenter.perf import vm_key
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)

QUIET = {"readyPct": 0.5, "costopPct": 0.0, "limitedPct": 0.0, "balloonMB": 0.0, "swappedMB": 0.0, "latencyMs": 2.0, "dropPct": 0.0,
         "balloonPolls": 0, "swapPolls": 0, "dropPolls": 0}
VM = {"vm": "app", "vcpu": 8, "ramGB": 32.0, "isPoweredOn": True, "datastore": "DS1", "cpuBusyPct": 60.0, "cpuPeakPct": 70.0, "cpuDays": 30}


def _run(row=None, vm=None, **c):
    row = {**QUIET, **(row or {})}
    row["level"] = R.assess(row)[0]
    return diagnose.causes({"row": row, "vm": {**VM, **(vm or {})}, "host": {"cpuPct": 50.0}, **c})


def _keys(found):
    return [(x["key"], x["strength"]) for x in found]


def test_cpu_limit_is_not_blamed_on_the_host():
    got = _run({"readyPct": 12.0, "limitedPct": 9.0}, facts={"cpuLimitMhz": 4000}, host={"cpuPct": 95.0})
    assert _keys(got) == [("cpu_limit", "strong")]                                  # 12 − 9 = 3 % is left for the host
    assert got[0]["evidence"] == "Bị limit giữ lại 9,0 % thời gian, limit của VM 4.000 MHz"
    pool = _run({"readyPct": 12.0, "limitedPct": 2.0}, host={"cpuPct": 95.0})
    assert _keys(pool) == [("host_cpu", "strong"), ("cpu_limit", "possible")]
    assert "resource pool" in pool[1]["action"] and "CPU ready 10,0 % (đã trừ phần do limit)" in pool[0]["evidence"]
    # a limit is set and the counter is missing: neither is certain
    dark = _run({"readyPct": 12.0, "limitedPct": None}, facts={"cpuLimitMhz": 4000}, host={"cpuPct": 95.0})
    assert _keys(dark) == [("cpu_limit", "possible"), ("host_cpu", "possible")]


def test_limit_not_measured_is_not_zero():
    """A pool limit leaves nothing on the VM: without the counter the host is only a possible cause and no vCPU is added."""
    got = _run({"readyPct": 12.0, "limitedPct": None}, host={"cpuPct": 95.0})
    assert _keys(got) == [("host_cpu", "possible")] and "chưa tách được phần do limit" in got[0]["evidence"]
    assert "Chuyển VM" not in _run({"readyPct": 12.0}, host={"cpuPct": None})[0]["action"]


def test_costop_too_many_vcpu():
    cut = _run({"costopPct": 4.0}, {"vcpu": 16, "cpuBusyPct": 20.0, "cpuPeakPct": 25.0}, cut=8)
    assert _keys(cut) == [("too_many_vcpu", "strong")] and cut[0]["action"].startswith("Giảm 16 → 8 vCPU") and cut[0]["link"] == "owners/reclaim"
    assert _keys(_run({"costopPct": 4.0}, {"cpuDays": 6})) == [("too_many_vcpu", "possible")]
    busy = _run({"costopPct": 4.0})                       # 8 vCPU at 60 %: all needed, so the host is short
    assert _keys(busy) == [("host_cpu", "possible")]


def test_host_cpu_names_the_cuts():
    cuts = [{"vm": "big", "ip": "10.0.0.9", "vcpu": 16, "vcpuAfter": 8}]
    got = _run({"readyPct": 6.0}, host={"cpuPct": 80.0}, cuts=cuts)
    assert _keys(got) == [("host_cpu", "strong")] and "big (10.0.0.9) 16 → 8" in got[0]["action"]
    assert _keys(_run({"readyPct": 6.0}, host={"cpuPct": 79.0})) == [("host_cpu", "possible")]
    assert "shares" in _run({"readyPct": 6.0})[0]["action"]
    assert "CPU host không đo được" in _run({"readyPct": 6.0}, host={})[0]["evidence"]


def test_few_vcpu_and_new_size():
    assert [diagnose.more_vcpu(n, b) for n, b in ((4, 92.0), (4, 70.0), (4, 71.0), (2, 100.0), (1, 100.0), (8, None))] == [6, None, 6, 4, 2, None]
    ok = {"vm": {"vcpu": 4, "cpuBusyPct": 92.0, "cpuPeakPct": 95.0}, "hotDays": 5, "readyP95": 1.0}
    got = _run(**ok)
    assert _keys(got) == [("few_vcpu", "possible")] and got[0]["vcpuAfter"] == 6
    assert "NUMA node của host có 4 core" in _run(**ok, hostFacts={"numaCores": 4})[0]["action"]
    for change in ({"hotDays": 4}, {"readyP95": 5.0}, {"readyP95": None}, {"vm": {**ok["vm"], "cpuDays": 13}}, {"row": {"limitedPct": 1.0}},
                   {"row": {"limitedPct": None}, "facts": {"cpuLimitMhz": 1000}}):
        assert "few_vcpu" not in [x["key"] for x in _run(**{**ok, **change})]


def test_ram_signs_and_actions():
    host = _run({"balloonMB": 512.0, "balloonPolls": 3})
    assert _keys(host) == [("ram", "strong")] and host[0]["action"].startswith("Chuyển VM sang host còn RAM")
    limit = _run({"swappedMB": 64.0, "swapPolls": 4}, facts={"memLimitMB": 16384})
    assert _keys(limit) == [("ram", "strong")] and limit[0]["action"] == "Gỡ memory limit."
    assert limit[0]["evidence"] == "swap 64 MB (4 lần đồng bộ liên tiếp); memory limit 16,0 GB, thấp hơn RAM cấp 32 GB"
    assert _keys(_run(facts={"memLimitMB": 16384})) == [("ram", "possible")]
    assert _run(facts={"memLimitMB": 32768}) == [] and _run({"balloonMB": 512.0, "balloonPolls": 2}) == []
    guest = _run(mem={"peakPct": 95.0})
    assert _keys(guest) == [("ram", "possible")] and guest[0]["ramAfter"] == 38              # 32 × 95 / 80
    assert _run(mem={"peakPct": 89.9}) == []


def _hop(lun, vol=None, gap=5):
    return {"datastore": "DS1", "deviceMs": lun[0], "waitMs": lun[0], "queueMs": lun[1], "arrayMs": (vol or {}).get("latencyMs"), "arrayName": "FA-01", **chain.locate(lun, vol, gap)}


def test_storage_host_or_array():
    array = _run({"latencyMs": 25.0}, hops=[_hop([31.5, 0.3])])[0]
    assert (array["strength"], array["action"]) == ("strong", "Mảng hoặc đường SAN trả lời chậm: kiểm tra tải của mảng, cổng và switch SAN.")
    assert "LUN của DS1: thiết bị 31,5 ms, hàng đợi host 0,3 ms" in array["evidence"]
    queue = _run({"latencyMs": 25.0}, hops=[_hop([6.0, 24.5])])[0]
    assert "queue depth" in queue["action"] and "Mảng" not in queue["action"]
    assert "chưa tách được" in _run({"latencyMs": 25.0})[0]["evidence"]
    assert "chưa tách được đoạn chậm" in _run({"latencyMs": 25.0}, hops=[_hop([3.0, 0.1])])[0]["action"]
    assert _run({"latencyMs": 19.9}) == []


def test_storage_names_the_hop_the_array_measured():
    at_array = _run({"latencyMs": 40.0}, hops=[_hop([31.5, 3.0], {"latencyMs": 26.0})])[0]
    assert at_array["evidence"].endswith("mảng FA-01 đo 26,0 ms")
    assert "queue depth" in at_array["action"] and "Chậm tại mảng" in at_array["action"]            # both are said: the queue may only follow
    assert "giới hạn QoS" in _run({"latencyMs": 40.0}, hops=[_hop([31.5, 0.3], {"latencyMs": 0.6, "qosMs": 28.0})])[0]["action"]
    assert "Chậm giữa host và mảng" in _run({"latencyMs": 40.0}, hops=[_hop([31.5, 0.3], {"latencyMs": 0.6, "sanMs": 25.0})])[0]["action"]
    # a fast array without its own transfer time proves nothing about the path
    assert "Chưa tách được mảng hay đường kết nối" in _run({"latencyMs": 40.0}, hops=[_hop([31.5, 0.3], {"latencyMs": 0.6})])[0]["action"]


def test_snapshot_and_change_only_when_slow():
    ctx = {"snapshot": {"days": 26, "count": 2, "sizeGB": 40.0}, "facts": {"needsConsolidation": True},
           "changes": [{"at": "09:00 20/11", "label": "Đổi cấu hình VM", "user": "CORP\\an"}]}
    assert _run(**ctx) == []
    got = {x["key"]: x for x in _run({"latencyMs": 25.0}, **ctx)}
    assert got["snapshot"]["evidence"] == "2 snapshot, cũ nhất 26 ngày, 40,0 GB; vCenter báo disk cần gộp"
    assert got["change"]["evidence"] == "09:00 20/11 Đổi cấu hình VM (CORP\\an)" and got["change"]["strength"] == "possible"
    assert "snapshot" not in [x["key"] for x in _run({"latencyMs": 25.0}, snapshot={"days": 7, "count": 1, "sizeGB": 1.0})]


def test_net_drop_and_numa():
    assert _keys(_run({"dropPct": 0.1, "dropPolls": 3})) == [("net_drop", "strong")]
    assert _run({"dropPct": 0.1, "dropPolls": 2}) == []
    big, node = {"vcpu": 16, "cpuBusyPct": 90.0}, {"numaCores": 12}
    blind = _run(vm=big, hostFacts=node, facts={"cpuHotAdd": True, "hwVersion": 19})
    assert _keys(blind) == [("numa", "strong")] and blind[0]["action"].startswith("Tắt CPU hot-add")
    assert _run(vm=big, hostFacts=node, facts={"cpuHotAdd": True, "hwVersion": 20}) == []       # hardware 20 keeps vNUMA
    assert ("numa", "possible") in _keys(_run({"latencyMs": 25.0}, big, hostFacts=node))
    assert _run(vm=big, hostFacts={"numaCores": 16}, facts={"cpuHotAdd": True, "hwVersion": 19}) == []


def test_not_measured_is_named():
    c = {"row": {"readyPct": 1.0, "costopPct": 0.0, "balloonMB": 0.0, "swappedMB": 0.0, "level": "ok"}, "vm": VM}
    assert diagnose.causes(c) == []
    assert diagnose.unmeasured(c) == ["mức bị CPU limit giữ lại", "độ trễ disk", "gói mạng rớt", "CPU của host"]


def test_hot_since_only_when_seen_starting(db):  # noqa: F811
    def sync(minute, ready, name="db01"):
        now = dt.datetime(2026, 11, 21, 1, minute)
        service.store(db, "vc1", {"perf": {"vms": [{"vm": name, "readyPct": ready}], "hosts": []}}, now)
        return service.for_entity(db, "vm", name, "vc1")["hotSince"]

    assert sync(0, 12.0) is None                                   # already slow when first seen
    assert sync(10, 1.0) is None
    assert sync(20, 12.0) == sync(30, 12.0) == "2026-11-21T01:20:00Z"
    assert sync(40, 1.0) is None


def test_changes_before_slow_name_the_values_and_skip_notes(db):  # noqa: F811
    import json

    from app.events.models import ChangeLog
    from app.vcenter import vm_changes
    db.query(ChangeLog).delete()
    for n, d in enumerate(({"changes": [], "changeState": "other"}, {"changes": [{"key": "vcpu", "from": 8, "to": 4}], "changeState": "resource"})):
        db.add(ChangeLog(at=dt.datetime(2026, 11, 21, 1, 10 - n), vcenter_key="vc1", vc_event_id=n, kind="vm_reconfigured", object_type="vm", object_name="db01",
                         user_name="LAB\\an", message=vm_changes.describe(d), detail=json.dumps(d), handled=True))
    db.flush()
    got = advice._changes(db, {("vc1", "db01"): {"hotSince": "2026-11-21T01:20:00Z"}})
    assert got == {("vc1", "db01"): [{"at": "08:09 21/11", "label": "Đổi cấu hình VM: vCPU 8 → 4", "user": "LAB\\an"}]}
    db.rollback()


@pytest.fixture()
def demo(db):  # noqa: F811
    from app.collectors import scheduler
    from app.config import VCenterConfig, get_settings
    assert scheduler.sync_vcenter(db, VCenterConfig("vc1", "vc1", "demo", 443, "u", "p", False, demo=True), get_settings()).status == "ok"
    db.commit()
    return db


def test_demo_shows_every_cause(demo):
    rep = advice.report(demo)
    seen = {x["key"] for r in rep["vms"] for x in r["causes"]}
    assert seen == set(diagnose.LABELS)
    size = {g: sum(g in r["groups"] for r in rep["vms"]) for g in advice.GROUPS}
    assert size["slow"] == rep["summary"]["hotVms"] and size["short"] >= 3 and size["extra"] >= 1
    assert all(r["causes"] for r in rep["vms"] if "slow" in r["groups"])
    changed = next(r for r in rep["vms"] if any(x["key"] == "change" for x in r["causes"]))
    assert changed["hotSince"] and "Đổi cấu hình VM" in next(x for x in changed["causes"] if x["key"] == "change")["evidence"]
    # the same report without the diagnosis: same rows, order and levels
    plain = service.report(demo)
    assert [(r["name"], r["level"], r["reasons"]) for r in plain["vms"]] == [(r["name"], r["level"], r["reasons"]) for r in rep["vms"]]


def test_card_says_the_same_as_the_page(demo):
    from app import data_access
    vms = data_access.get_latest_combined(demo, None)[1]
    page = {r["name"]: r for r in advice.report(demo)["vms"]}
    for name in [n for n, r in page.items() if r["groups"]][:25]:
        v = next(v for v in vms if v["vm"] == name)
        card = advice.for_vm(demo, v, vms, None, chain.hops(demo, [v], inventory=vms)[(v["vcenterKey"], vm_key(v))])
        assert (card["causes"], card["groups"], card["cut"]) == (page[name]["causes"], page[name]["groups"], page[name]["cut"])


def test_cuts_are_the_ones_of_reclaim(demo):
    page = {r["name"]: r["cut"]["vcpuAfter"] for r in advice.report(demo)["vms"] if (r["cut"] or {}).get("vcpuAfter")}
    from app.showback.models import UnitPrice
    from app.showback import service as showback
    demo.add(UnitPrice(fiscal_year=showback.report(demo, with_basis=False)["year"], item="vcpu", amount=100000))
    demo.commit()
    rows = {r["vm"]: r["vcpuAfter"] for r in reclaim.report(demo)["items"] if r["kind"] == "rightsize"}
    assert page and page == rows


def test_queries_do_not_grow_with_the_vms(demo):
    def count(limit):
        s = sessionmaker(bind=demo.get_bind())()
        names = [r.name for r in s.query(ContentionState).filter_by(kind="vm").order_by(ContentionState.id).limit(1000)][:limit]
        s.query(ContentionState).filter(ContentionState.kind == "vm", ContentionState.name.notin_(names)).delete(synchronize_session=False)
        n = []
        listen = lambda *a: n.append(1)  # noqa: E731
        event.listen(s.get_bind(), "before_cursor_execute", listen)
        try:
            advice.report(s)
        finally:
            event.remove(s.get_bind(), "before_cursor_execute", listen)
            s.rollback()
            s.close()
        return len(n)

    count(80)                                                      # warm the run cache
    assert count(80) <= count(20) + 2


def test_two_vms_of_one_name_are_not_mixed(demo):
    row = {**QUIET, "name": "twin", "vcenterKey": "vc1", "host": "h", "level": "warn", "readyPct": 6.0, "hotSince": None}
    vms = [{**VM, "vm": "twin", "vcenterKey": "vc1", "host": "h", "vcpu": n, "cpuBusyPct": 5.0, "cpuPeakPct": 5.0} for n in (8, 16)]
    got = advice.diagnose_vms(demo, {("vc1", "twin"): row}, {}, vms, {})["vms"][("vc1", "twin")]
    assert _keys(got["causes"]) == [("host_cpu", "possible")] and got["cut"] is None and got["groups"] == ["slow"]
    # co-stop asks for the cut of the VM: the proposals of the two must not reach it either
    held = advice.diagnose_vms(demo, {("vc1", "twin"): {**row, "costopPct": 4.0, "vcpu": 16}}, {}, vms, {})
    assert held["vms"][("vc1", "twin")]["cut"] is None and held["picked"] == [] and held["ram"] == {}


def test_page_survives_two_vms_of_one_name(demo):
    s = demo.query(ContentionState).filter_by(kind="vm").first()
    demo.add(ContentionState(vcenter_key=s.vcenter_key, kind="vm", name=s.name, cluster=s.cluster, host=s.host, vcpu=4, ready_pct=12.0))
    demo.flush()
    pair = [r for r in advice.report(demo)["vms"] if (r["vcenterKey"], r["name"]) == (s.vcenter_key, s.name)]
    assert len(pair) == 2 and all(r["causes"] == [] and r["cut"] is None and "hai VM cùng tên" in r["unmeasured"][0] for r in pair)
