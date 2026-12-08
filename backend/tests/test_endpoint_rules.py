"""E-03: P06 / P07, P05 reason, I01 static noise filter, SLES as server OS."""
import datetime as dt
import json
from types import SimpleNamespace as NS

from app.shared.vm_scope import agent_scope
from app.correlation import index, rules

NOW = dt.datetime(2026, 11, 27, 8, 0)
DAY = dt.timedelta(days=1)


def ctx(**kw):
    c = index.Ctx(now=NOW)
    c.configured = {"virtualization": ["vc1"], "endpoint": ["sp"]}
    c.fam_ok = {"virtualization": True, "endpoint": True}
    c.cis = {1: {"id": 1, "name": "vm1", "attrs": {}}, 2: {"id": 2, "name": "vm2", "attrs": {}}}
    for k, v in kw.items():
        setattr(c, k, v)
    return c


def run(rid, c):
    return rules.RULES[rid].fn(c, dict(rules.RULES[rid].params))


def ep(eid="e1", host="web01", seen=NOW, first=NOW - 60 * DAY, typ="server"):
    return NS(endpoint_id=eid, hostname=host, last_seen_at=seen, first_seen=first, type=typ)


def m(state, by="", ci=None, cands=(), reason=""):
    return NS(state=state, matched_by=by, ci_id=ci, candidates=json.dumps(list(cands)), reason=reason)


def nic(kind, ref, ip, name=None):
    return NS(owner_kind=kind, owner_ref=ref, owner_name=name, source_key="vc1", ip=ip)


def test_p06_two_candidates():
    cands = [{"name": "a", "vcenterKey": "vc1", "score": 60}, {"name": "b", "vcenterKey": "vc1", "score": 60}]
    c = ctx(endpoints=[ep()], ep_match={"e1": m("ambiguous", cands=cands)})
    out = run("P06", c)
    assert len(out) == 1 and out[0].level == "warn" and "khớp 2 VM" in out[0].title and len(out[0].detail) == 2
    c.ep_match = {"e1": m("matched", "mac", 1)}
    assert run("P06", c) == []


def p07_ctx(vm_ip="10.1.1.6", seen=NOW, by="mac"):
    c = ctx(endpoints=[ep(seen=seen)], ep_match={"e1": m("matched", by, 1)}, endpoint_ci={"e1": 1})
    c.vm_name_ci = {("vc1", "vm1"): 1}
    c.nets = [nic("endpoint", "e1", "10.1.1.5"), nic("vm", "u1", vm_ip, "vm1")]
    return c


def test_p07_ip_mismatch_stale_and_overlap():
    assert len(run("P07", p07_ctx())) == 1
    assert run("P07", p07_ctx(seen=NOW - 8 * DAY)) == []         # stale agent
    assert run("P07", p07_ctx(vm_ip="10.1.1.5")) == []           # sets intersect
    assert run("P07", p07_ctx(by="ip")) == []                    # not matched by mac / hostname


def test_p05_reason_and_ambiguous_skipped():
    c = ctx(endpoints=[ep("e1"), ep("e2", "db01")],
            ep_match={"e1": m("none", reason="Không có tín hiệu MAC hoặc tên đủ tin cậy"), "e2": m("ambiguous")})
    out = run("P05", c)
    assert [f.subject for f in out] == ["e1"]
    assert out[0].detail[-1]["value"].startswith("Không có tín hiệu")


def test_i01_static_noise_dropped_real_conflict_kept():
    def b(ip, ci):
        return NS(ip=ip, ci_id=ci, role="guest", ended_at=None, first_seen=NOW - DAY, last_seen=NOW, source="virtualization",
                  source_key="vc1", label="x")
    c = ctx(bindings=[b("172.17.0.1", 1), b("172.17.0.1", 2), b("172.17.0.1", 3), b("10.0.0.9", 1), b("10.0.0.9", 2)])
    c.cis[3] = {"id": 3, "name": "vm3", "attrs": {}}
    assert [f.subject for f in run("I01", c)] == ["10.0.0.9"]


def test_sles_is_server_os():
    assert agent_scope({"vm": "app1", "guestFullName": "SLES 15"}) is None
