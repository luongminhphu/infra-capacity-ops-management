"""TV-2a: hosts a cluster could give back once every proposal of Dọn rác hệ thống is done (showback/host_saving)."""
import datetime as dt
import io

import pytest
from openpyxl import load_workbook

from app import excel_reclaim
from app.capacity import Policy
from app.models import ClusterAggregate, HostSnapshot, SnapshotRun, User
from app.scope import OwnerScope
from app.routers import showback as route
from app.showback import host_saving as hs
from tests.test_contention import db  # noqa: F401
from tests.test_vm_advice import demo  # noqa: F401

P = Policy()          # vCPU 6 : 1 on logical cores (HT 2), RAM 1 : 1
K = ("vc", "C")
ADMIN = User(username="a", is_admin=True)


def host(i, cores=20, ram=100, **more):
    return {"vcenterKey": "vc", "cluster": "C", "host": f"h{i}", "cores": cores, "ramGB": ram, "cpuSockets": 2, **more}


def vm(name, on, ram=10, vcpu=4, power=True, ds="shared"):
    return {"vcenterKey": "vc", "cluster": "C", "vm": name, "host": on, "ramGB": ram, "vcpu": vcpu, "isPoweredOn": power, "datastore": ds}


def world(n_vm=34, ram=10, hosts=None, rules=(), **more):
    """5 hosts of 100 GB. 34 VMs × 10 GB = 340 of 500 GB: 4 hosts left would be 85 % full."""
    hosts = hosts or [host(i) for i in range(5)]
    vms = [vm(f"v{i}", hosts[i % len(hosts)]["host"], ram) for i in range(n_vm)]
    facts = {("vc", "cluster", "C"): {"rules": list(rules)}, **{("vc", "vm", v["vm"]): {"stuck": []} for v in vms}}
    return hosts, vms, {"health": {}, "datastores": {("vc", "shared"): {"hostCount": 5}}, "facts": facts, "vsan": set(), "contended": {K: False},
                        "growth": {K: {"cpu": 0.0, "ram": 0.0}}, "most": {K: {"vcpu": 0, "ramGB": 0}}, "peak": {K: {"cores": 20.0, "ramGB": 150.0, "days": 30}}, **more}


def gone(*names):
    return {("vc", n): {"remove": True} for n in names}


def test_a_clean_up_that_frees_one_host_of_five():
    hosts, vms, x = world()
    r = hs.cluster(hosts, vms, gone("v0", "v1"), P, x)                      # 320 / 400 GB = 80 %, one more host lost 320 / 300 > 100 %
    assert r is None
    r = hs.cluster(hosts, vms, gone("v0", "v1", "v2", "v3"), P, x)           # 300 / 400 = 75 %, 300 / 300 = 100 %
    assert (r["why"], r["today"], r["after"], r["removeHosts"], r["ramPct"], r["cpuPct"]) == (None, 0, 1, ["h0"], 75.0, 12.5)
    assert r["licenceCores"] == 32 and r["removeVms"] == ["v0", "v1", "v2", "v3"] and r["resizeVms"] == []      # 2 CPUs × the floor of 16 cores
    cut = {("vc", f"v{i}"): {"ramGB": 5} for i in range(8)}
    r = hs.cluster(hosts, vms, cut, P, x)                                    # the same 40 GB from smaller VMs
    assert r["after"] == 1 and r["resizeVms"][0] == {"vm": "v0", "ramGB": 5} and r["removeVms"] == []


def test_nothing_to_say_without_a_proposal_on_a_running_vm():
    hosts, vms, x = world()
    assert hs.cluster(hosts, vms, {}, P, x) is None
    vms.append(vm("off", "h0", 100, power=False))
    assert hs.cluster(hosts, vms, gone("off"), P, x) is None
    assert hs.cluster(hosts[:2], vms, gone("v0"), P, x) is None              # two hosts: none can go


def test_already_spare_hosts_are_not_credited_to_the_clean_up():
    hosts, vms, x = world(n_vm=24)                                           # 240 GB: 4 hosts 60 %, 3 hosts 80 % but N+1 240 / 200
    assert hs.cluster(hosts, vms, gone("v0"), P, x) is None                  # one spare today, one after
    r = hs.cluster(hosts, vms, gone(*[f"v{i}" for i in range(4)]), P, x)     # 200 GB: 3 hosts 67 %, N+1 200 / 200
    assert (r["today"], r["after"], r["removeHosts"]) == (1, 2, ["h0", "h1"])


def test_real_load_and_growth_hold_hosts_back():
    cut = gone("v0", "v1", "v2", "v3")
    hosts, vms, x = world(peak={K: {"cores": 65.0, "ramGB": 150.0, "days": 30}})      # 65 of 80 cores left = 81 %
    assert hs.cluster(hosts, vms, cut, P, x) is None
    hosts, vms, x = world(growth={K: {"cpu": 0.0, "ram": 2.0}})                      # 300 × 1.02⁴ = 325 GB
    assert hs.cluster(hosts, vms, cut, P, x) is None


@pytest.mark.parametrize("change, why", [
    ({"health": {("vc", "h4"): {"maintenance": True, "connection": "connected"}}}, "bảo trì"),
    ({"vsan": {("vc", "h1")}}, "vSAN"),
    ({"contended": {}}, "chưa có số đo nghẽn"),
    ({"contended": {K: True}}, "đang nghẽn"),
    ({"peak": {}}, "10 ngày"),
    ({"peak": {K: {"cores": 20.0, "ramGB": 150.0, "days": 9}}}, "10 ngày"),
    ({"growth": {}}, "mức tăng"),
    ({"growth": {K: {"cpu": 1.0, "ram": None}}}, "mức tăng"),
    ({"facts": {}}, "luật DRS")])
def test_what_is_not_known_gives_a_reason_not_a_number(change, why):
    hosts, vms, x = world(**change)
    r = hs.cluster(hosts, vms, gone("v0", "v1", "v2", "v3"), P, x)
    assert why in r["why"] and "after" not in r


def test_hosts_that_cannot_be_emptied_stay():
    cut = gone("v0", "v1", "v2", "v3")
    hosts, vms, x = world()
    x["facts"][("vc", "vm", "v5")] = {"stuck": ["pci"]}                      # on h0
    del x["facts"][("vc", "vm", "v6")]                                       # on h1: not read is not free
    vms[7]["datastore"] = "local"                                            # on h2
    x["datastores"][("vc", "local")] = {"hostCount": 1}
    assert hs.cluster(hosts, vms, cut, P, x)["removeHosts"] == ["h3"]
    x["facts"][("vc", "cluster", "C")]["rules"] = [{"on": True, "kind": "should", "name": "r", "vms": [], "hosts": ["h3", "h4"]}]
    assert "chuyển hết VM" in hs.cluster(hosts, vms, cut, P, x)["why"]


def test_apart_rule_and_the_biggest_vm_need_their_hosts():
    cut = gone("v0", "v1", "v2", "v3")
    apart = {"on": True, "kind": "apart", "name": "db", "vms": ["v10", "v11", "v12", "v13"], "hosts": []}
    assert hs.cluster(*world(rules=[apart])[:2], cut, P, world(rules=[apart])[2]) is None      # 4 VMs apart need 4 hosts + 1
    assert hs.cluster(*world(rules=[{**apart, "on": False}])[:2], cut, P, world(rules=[{**apart, "on": False}])[2])["after"] == 1
    hosts, vms, x = world(hosts=[host(0, ram=60), host(1, ram=60), host(2, ram=60), host(3, ram=300)], n_vm=10)
    vms.append(vm("big", "h3", 80))
    x["facts"][("vc", "vm", "big")] = {"stuck": []}
    assert hs.cluster(hosts, vms, gone("v0", "v1", "v2", "v3", "v4", "v5"), P, x) is None      # 80 GB fits no host once h3 is lost


def test_vms_barred_from_hosts_keep_two_others():
    hosts, vms, x = world(n_vm=6)                                            # 7 VMs
    x["facts"][("vc", "vm", "extra")] = {"stuck": []}
    vms.append(vm("extra", "h0"))
    assert hs.cluster(hosts, vms, gone("v0"), P, x) is None                  # three can go, today as well
    vms = [{**v, "ramGB": 30} for v in vms]                                  # 210 GB: one can go today, two after 90 GB less
    cut = gone("v0", "v1", "v2")
    assert hs.cluster(hosts, vms, cut, P, x)["after"] == 2
    vms = [{**v, "ramGB": 20} for v in vms]                                  # 140 → 80 GB: two today, three after
    assert hs.cluster(hosts, vms, cut, P, x)["removeHosts"] == ["h0", "h1", "h2"]
    x["facts"][("vc", "cluster", "C")]["rules"] = [{"on": True, "kind": "mustNot", "name": "r", "vms": ["v4"], "hosts": ["h3", "h4"]}]
    r = hs.cluster(hosts, vms, cut, P, x)                                    # v4 may run on h0, h1, h2 only
    assert r is None


def test_vms_powered_off_for_a_while_still_count():
    hosts, vms, x = world(most={K: {"vcpu": 136, "ramGB": 380}})             # 340 GB on today, 380 last week
    assert hs.cluster(hosts, vms, gone("v0", "v1", "v2", "v3"), P, x) is None
    assert hs.cluster(hosts, vms, gone(*[f"v{i}" for i in range(8)]), P, x)["after"] == 1


def test_cuts_of_keeps_whole_vms_and_joins_cpu_with_ram():
    f = lambda n: {"vcenterKey": "vc", "entity": n}      # noqa: E731
    assert hs.cuts_of([("rightsize", f("a"), 4), ("idle", f("b"), None)], {("vc", "a"): 16, ("vc", "c"): 8}) == {
        ("vc", "a"): {"vcpu": 4, "ramGB": 16}, ("vc", "b"): {"remove": True}, ("vc", "c"): {"ramGB": 8}}


def test_history_gives_peak_and_growth(db):  # noqa: F811
    now = dt.datetime(2026, 12, 1, 3)
    for hours in [24 * d + 3 * h for d in range(12) for h in range(8)] + [24 * d for d in range(12, 40)]:      # old days: one read each
        day, at = hours // 24, now - dt.timedelta(hours=hours)
        run = SnapshotRun(vcenter_key="hsv", started_at=at, finished_at=at, status="ok", source="live")
        db.add(run)
        db.flush()
        for h, pct in (("a", 50 if day == 3 else 10), ("b", 30)):
            db.add(HostSnapshot(run_id=run.id, vcenter_key="hsv", cluster="C", host=h, cores=20, ram_gb=100, cpu_usage_pct_raw=pct, ram_usage_pct_raw=40, captured_at=at))
        db.add(HostSnapshot(run_id=run.id, vcenter_key="hsv", cluster="blind", host="c", cores=20, ram_gb=100, captured_at=at))
        db.add(ClusterAggregate(run_id=run.id, vcenter_key="hsv", cluster="C", used_vcpu=100, used_ram_gb=200 - day, captured_at=at))
    db.commit()
    peak = hs._peaks(db, ["hsv"], now)
    assert set(peak) == {("hsv", "C")} and peak[("hsv", "C")]["cores"] == pytest.approx(16) and peak[("hsv", "C")]["ramGB"] == pytest.approx(80)
    assert peak[("hsv", "C")]["days"] in (11, 12)
    growth, most = hs._growth(db, ["hsv"], now)
    g = growth[("hsv", "C")]
    assert most[("hsv", "C")] == {"vcpu": 100, "ramGB": 200}
    assert g["cpu"] == 0 and g["ram"] > 40                                    # 161 → 200 GB in 39 days


def test_page_and_excel_carry_it_and_the_owner_filter_hides_it(demo, monkeypatch):  # noqa: F811
    d = route._reclaim(demo, OwnerScope(), ADMIN)
    assert "cuts" not in d and set(d["hostSaving"]) == {"rows", "unsure"}
    assert route._reclaim(demo, OwnerScope(owners=["a@b.vn"]), ADMIN)["hostSaving"] is None
    assert route._reclaim(demo, OwnerScope(), User(username="f", app_role="finance"))["hostSaving"] is None      # no capacity access
    hosts, vms, x = world()
    row = hs.cluster(hosts, vms, gone("v0", "v1", "v2", "v3"), P, x)
    d["hostSaving"] = {"rows": [row], "unsure": [{"vcenterKey": "vc", "cluster": "D", "hosts": 4, "why": "cluster đang nghẽn"}]}
    ws = load_workbook(io.BytesIO(excel_reclaim.build_xlsx(d)))["Bớt host"]
    rows = [[c.value for c in r] for r in ws.iter_rows()]
    assert ["vc", "C", 5, 0, 1, "h0", 12.5, 75, 32, None] in rows and ["vc", "D", 4, None, None, None, None, None, None, "cluster đang nghẽn"] in rows
