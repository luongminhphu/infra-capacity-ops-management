"""TV-1: one resource pool behind many slow VMs (contention/roots)."""
from app.contention import advice, roots
from app.contention.models import ContentionState
from app.scope import OwnerScope
from tests.test_vm_advice import db, demo  # noqa: F401


def vm(cause=None, cluster="C"):
    return {"cluster": cluster, "causes": [{"key": cause}] if cause else []}


def pool(name="web", used=9_500, limit=10_000):
    return {"name": name, "cpuLimitMhz": limit, "cpuUsedMhz": used}


def world(slow, total, pools=None):
    keys = [("vc", f"v{i}") for i in range(total)]
    return {k: vm("pool_cpu" if i < slow else None) for i, k in enumerate(keys)}, {k: {"pools": pools or [pool()]} for k in keys}


def test_three_vms_and_a_fifth_of_the_pool():
    r, = roots.pools(*world(3, 15))
    assert (r["kind"], r["name"], r["cluster"], r["count"], r["total"], r["vms"]) == ("pool_cpu", "web", "C", 3, 15, ["v0", "v1", "v2"])
    assert "3 / 15 VM" in r["text"] and "9.500 / 10.000 MHz" in r["text"]
    assert roots.pools(*world(3, 16)) == [] and roots.pools(*world(2, 4)) == []


def test_the_pool_the_vm_names_is_the_root():
    r, = roots.pools(*world(4, 5, [pool("parent", 50_000, 100_000), pool("child")]))
    assert r["name"] == "child"
    vms, facts = world(4, 4)
    for i, k in enumerate(vms):                              # two pools of one name, told apart by their limit
        facts[k] = {"pools": [pool(limit=10_000 if i < 2 else 10_100)]}
    assert roots.pools(vms, facts) == []


def test_not_read_or_another_cause_is_no_root():
    vms, facts = world(4, 4)
    assert roots.pools(vms, {}) == [] and roots.pools({k: vm("host_cpu") for k in vms}, facts) == []
    assert roots.pools({k: vm("pool_ram") for k in vms}, facts) == []


def test_report_names_the_pool_and_hides_it_under_the_owner_filter(demo, monkeypatch):  # noqa: F811
    rows = demo.query(ContentionState).filter_by(kind="vm").limit(4).all()
    for s in rows:
        s.limited_pct, s.ready_pct, s.vcenter_key = 12.0, 13.0, rows[0].vcenter_key
    demo.commit()
    mine, real = {(s.vcenter_key, "vm", s.name) for s in rows}, advice.baseline.by_name
    monkeypatch.setattr(advice.baseline, "by_name", lambda *a, **k: {**real(*a, **k), **{key: {"pools": [pool()]} for key in mine}})
    assert [(r["name"], r["count"], r["total"]) for r in advice.report(demo)["roots"]] == [("web", 4, 4)]
    assert advice.report(demo, OwnerScope(owners=["a@b.vn"]))["roots"] == []
