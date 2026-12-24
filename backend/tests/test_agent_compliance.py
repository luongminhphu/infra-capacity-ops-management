"""Standard-agent compliance: agent_scope (vCLS), matrix + per-agent % (PLAN D6 / D11 / D13), builder ↔ demo agent sources."""
import datetime as dt
import json
from types import SimpleNamespace as NS

import pytest

from app import report_agents
from app.cmdb import builder
from app.cmdb.builder import Graph, _std_agents, _vm_inputs
from app.cmdb.models import Ci
from app.database import Base, SessionLocal, engine
from app.shared.vm_scope import agent_scope
from app.std_agents import AgentSourceConfig, collector, compliance, demo_generator, source_keys
from app.std_agents.models import StdAgentExemption, StdAgentHost, StdAgentSourceState

NOW = dt.datetime(2026, 12, 8, 9, 0, 0)
OLD = NOW - dt.timedelta(days=60)


@pytest.fixture()
def db():
    Base.metadata.create_all(engine)
    s = SessionLocal()
    for m in (StdAgentExemption, StdAgentHost, StdAgentSourceState, Ci):
        s.query(m).delete()
    s.commit()
    yield s
    for m in (StdAgentExemption, StdAgentHost, StdAgentSourceState, Ci):
        s.query(m).delete()
    s.commit()
    s.close()


def test_agent_scope_vcls():
    assert agent_scope({"vm": "vCLS-1a2b", "guestFullName": "Other 3.x Linux (64-bit)"})
    assert agent_scope({"vm": "app-vcls-01", "guestFullName": "Ubuntu Linux"}) is None      # only a name prefix marks vCLS
    assert agent_scope({"vm": "vcsa01", "guestFullName": "Windows Server 2019"})   # vendor appliance word
    assert agent_scope({"vm": "x", "guestFullName": "VMware Photon OS (64-bit)"})
    assert agent_scope({"vm": "app1", "guestFullName": "SLES 15"}) is None
    assert agent_scope({"vm": "db1", "guestId": "windows2019srv_64Guest"}) is None


def _sources(ok=True, **override):
    base = {a["code"]: {"configured": True, "ok": ok} for a in compliance.AGENTS}
    for k, v in override.items():
        base[k] = {**base[k], **v}
    return base


def _ci(db, name, agents=None, first_seen=None, **attrs):
    attrs = {"powerOn": True, "vcenterKey": "vc1", "cluster": "PRD", "os": "Windows Server 2019", **attrs}
    if agents is not None:
        attrs["agents"] = agents
    ci = Ci(type="vm", name=name, source_kind="vcenter", source_key=name, first_seen=first_seen or OLD, last_seen=NOW,
            attrs=json.dumps(attrs))
    db.add(ci)
    db.flush()
    return ci


def _cell(code, a, now=NOW):
    return compliance.cell_state(code, {"agents": {code: a}}, True, None, False, now, "")


def _agent(days_ago=0, status="online", conf="high"):
    return {"source": "s", "agentId": "a", "status": status, "lastCheckin": (NOW - dt.timedelta(days=days_ago)).isoformat(),
            "matchedBy": ["mac"], "confidence": conf}


def _build(db, monkeypatch, sources, **kw):
    monkeypatch.setattr(compliance, "agent_sources", lambda _db, _now, _st=None: sources)
    return compliance.build(db, None, NOW, **kw)


def test_matrix_hsoc_7_of_9_is_bad(db, monkeypatch):
    cis = [_ci(db, f"vm-{i:02d}", {"hsoc": _agent()}) for i in range(7)]
    stale = _ci(db, "vm-07", {"hsoc": _agent(days_ago=10)})
    miss = _ci(db, "vm-08")
    ex = _ci(db, "vm-09")
    appl = _ci(db, "vcls-1", agentScope="Appliance / HĐH ngoài phạm vi")
    db.add(StdAgentExemption(ci_id=ex.id, agent="hsoc", reason="Máy cách ly", created_by="admin", expires_on=NOW.date()))
    db.commit()
    r = _build(db, monkeypatch, {**_sources(), **{c: {"configured": False, "ok": True} for c in ("sophos", "pmp", "sdp")}})
    s = {x["code"]: x for x in r["stats"]}["hsoc"]
    assert (s["ok"], s["stale"], s["missing"], s["exempt"], s["na"]) == (7, 1, 1, 1, 1)
    assert s["den"] == 9 and s["pct"] == 77.8 and s["level"] == "bad"
    assert {x["code"]: x["configured"] for x in r["stats"]}["pmp"] is False and {x["code"]: x for x in r["stats"]}["pmp"]["pct"] is None
    by = {x["name"]: x for x in r["rows"]}
    assert all(c["state"] == "na" for c in by["vcls-1"]["cells"].values()) and by["vcls-1"]["applicable"] == 0
    assert by["vm-09"]["cells"]["hsoc"]["state"] == "exempt" and by["vm-09"]["cells"]["hsoc"]["detail"]["reason"] == "Máy cách ly"
    assert r["total"]["vms"] == 10 and r["total"]["full"] == 8 and r["total"]["den"] == 10 and r["total"]["pct"] == 80.0
    assert [x["name"] for x in r["rows"][:2]] == ["vm-07", "vm-08"]                 # most gaps first
    assert "80,0\u00a0% VM có đủ 1 agent" in r["conclusion"] and "Thấp nhất: HSOC 77,8\u00a0% (1 VM thiếu, 1 mất liên lạc)" in r["conclusion"]
    assert r["worst"] == "hsoc" and cis and stale and miss and appl


def test_expired_exemption_ignored_new_vm_na_by_name_flag(db, monkeypatch):
    a = _ci(db, "vm-a", {"hsoc": _agent(conf="medium")})
    b = _ci(db, "vm-b")
    _ci(db, "vm-new", first_seen=NOW - dt.timedelta(days=3))
    db.add(StdAgentExemption(ci_id=b.id, agent="hsoc", reason="x", expires_on=NOW.date() - dt.timedelta(days=1)))
    db.commit()
    r = _build(db, monkeypatch, {**_sources(), **{c: {"configured": False, "ok": True} for c in ("sophos", "pmp", "sdp")}})
    by = {x["name"]: x["cells"]["hsoc"] for x in r["rows"]}
    assert by["vm-new"]["state"] == "na" and by["vm-b"]["state"] == "missing"
    assert by["vm-a"]["state"] == "ok" and by["vm-a"]["weak"] is True and a
    assert {x["code"]: x for x in r["stats"]}["hsoc"]["weak"] == 1


def test_ambiguous_missing_unknown_and_unconfigured_column(db, monkeypatch):
    _ci(db, "vm-a", {"hsoc": _agent(), "pmp": _agent()})
    _ci(db, "vm-b", {"hsoc": _agent()}, agentsUnknown=["pmp", "sophos"])
    _ci(db, "vm-c", {"hsoc": _agent()})
    r = _build(db, monkeypatch, _sources(pmp={"ok": False}, sdp={"configured": False}, sophos={"ok": True}))
    st = {x["code"]: x for x in r["stats"]}
    assert (st["pmp"]["ok"], st["pmp"]["unknown"]) == (1, 2) and st["pmp"]["pct"] is None   # source down: not 100 %
    assert st["pmp"]["sourceOk"] is False and st["pmp"]["level"] is None
    assert "Chưa xác định Patch Mgmt" in r["conclusion"]
    assert st["sdp"]["configured"] is False and st["sdp"]["na"] == 3
    assert st["sophos"]["unknown"] == 1 and st["sophos"]["missing"] == 2          # vm-b: ambiguous, not missing
    assert st["hsoc"]["pct"] == 100.0 and st["hsoc"]["level"] == "ok"


def test_levels():
    assert [compliance.level_of(x) for x in (100, 95, 94.9, 85, 84.9, 70, 69.9, None)] == ["ok", "ok", "warn", "warn", "bad", "bad", "crit", None]


# ---- builder + demo sources
def test_builder_matches_demo_agents(db, monkeypatch):
    vms = [{"vm": f"vm-{i:02d}", "vcenterKey": "vc1", "ipAddress": f"10.1.0.{i + 2}", "isPoweredOn": True,
            "guestFullName": "Windows Server 2019"} for i in range(10)]
    monkeypatch.setattr(demo_generator, "demo_vms", lambda: vms)
    for kind, key in (("elastic", "ag-e"), ("pmp", "ag-p")):
        collector.sync(db, AgentSourceConfig(key=key, name=key, host="d", demo=True, kind=kind))
    from app.itsm import ItsmConfig
    collector.sync_sdp(db, ItsmConfig("sdp-d", "SDP demo", "d", demo=True))
    monkeypatch.setattr(builder, "get_settings", lambda: NS(
        std_agents=lambda: [NS(key="ag-e", kind="elastic"), NS(key="ag-p", kind="pmp")], itsm=lambda: [NS(key="sdp-d")], endpoint=lambda: []))
    g = Graph()
    vm_ci = {("vc1", v["vm"]): g.ci("vm", "vcenter", "u" + v["vm"], v["vm"]) for v in vms}
    _std_agents(db, g, _vm_inputs(db, vms, vm_ci), dt.datetime.utcnow())
    got = {v["vm"]: g.cis[vm_ci[("vc1", v["vm"])]]["attrs"].get("agents", {}) for v in vms}
    assert [n for n, a in got.items() if "hsoc" not in a] == ["vm-04"]                         # i % 9 == 4
    assert [n for n, a in got.items() if "pmp" not in a] == ["vm-02", "vm-09"]                 # i % 7 == 2
    assert [n for n, a in got.items() if "sdp" not in a] == ["vm-01", "vm-07"]                 # i % 6 == 1
    a = got["vm-03"]["hsoc"]
    assert a["source"] == "ag-e" and a["status"] == "online" and a["lastCheckin"] and a["confidence"] in ("high", "medium")
    assert not any("agentsUnknown" in g.cis[i]["attrs"] for i in vm_ci.values())


def test_builder_ambiguous_agent_marks_agents_unknown(db, monkeypatch):
    vms = [{"vm": n, "vcenterKey": "vc1", "ipAddress": ip, "isPoweredOn": True} for n, ip in (("web01", "10.0.0.1"), ("web01", "10.0.0.2"))]
    vms[1]["vcenterKey"] = "vc2"                                                              # same short name in two vCenters
    db.add(StdAgentHost(source_key="ag-e", kind="elastic", agent_id="a1", hostname="web01", ips_json="[]", macs_json="[]",
                        status="online", last_checkin=dt.datetime.utcnow()))
    db.commit()
    monkeypatch.setattr(builder, "get_settings", lambda: NS(std_agents=lambda: [NS(key="ag-e", kind="elastic")], itsm=lambda: [], endpoint=lambda: []))
    g = Graph()
    vm_ci = {(v["vcenterKey"], v["vm"]): g.ci("vm", "vcenter", "u" + v["vcenterKey"], v["vm"]) for v in vms}
    g.ep_match = {("sx", "e1"): {"state": "ambiguous", "ciKey": None, "candidates": [{"ciKey": i} for i in vm_ci.values()]}}
    _std_agents(db, g, _vm_inputs(db, vms, vm_ci))
    for i in vm_ci.values():
        assert g.cis[i]["attrs"]["agentsUnknown"] == ["hsoc", "sophos"] and "agents" not in g.cis[i]["attrs"]


def test_ambiguous_candidates_survive_sync_and_clear_when_matched(db, monkeypatch):
    vms = [{"vm": "web01", "vcenterKey": k, "ipAddress": ip, "isPoweredOn": True} for k, ip in (("vc1", "10.0.0.1"), ("vc2", "10.0.0.2"))]
    cfg = AgentSourceConfig(key="ag-e", name="e", host="d", kind="elastic")
    data = {"agents": [{"agentId": "a1", "hostname": "web01", "ips": [], "macs": [], "status": "online",
                        "lastCheckin": dt.datetime.utcnow()}]}
    collector.store(db, cfg, data, NOW)
    db.commit()
    monkeypatch.setattr(builder, "get_settings", lambda: NS(std_agents=lambda: [NS(key="ag-e", kind="elastic")], itsm=lambda: [], endpoint=lambda: []))

    def build():
        g = Graph()
        vm_ci = {(v["vcenterKey"], v["vm"]): g.ci("vm", "vcenter", "u" + v["vcenterKey"], v["vm"]) for v in vms}
        _std_agents(db, g, _vm_inputs(db, vms, vm_ci))
        builder._store_std_matches(db, g)
        db.commit()

    build()
    h = db.query(StdAgentHost).one()
    assert h.match_state == "ambiguous" and json.loads(h.match_candidates) == ["web01", "web01"]
    monkeypatch.setattr(compliance, "get_settings", lambda: NS(std_agents=lambda: [NS(key="ag-e", kind="elastic")], endpoint=lambda: [], itsm=lambda: []))
    assert compliance._reverse(db, ["hsoc"])[0][0]["candidates"] == ["web01", "web01"]
    collector.store(db, cfg, data, NOW)                                       # a sync replaces the row: candidates are carried over
    db.commit()
    assert json.loads(db.query(StdAgentHost).one().match_candidates) == ["web01", "web01"]
    build()
    assert db.query(StdAgentHost).one().match_state == "ambiguous"
    vms.pop()                                                                 # one VM left: now matched, candidates cleared
    build()
    h = db.query(StdAgentHost).one()
    assert (h.match_state, h.match_candidates) == ("matched", None)


def test_fresh_install_does_not_mark_every_vm_new(db, monkeypatch):
    """All CIs seen for the first time 2 days ago (ICO just installed): no cell is N/A for being new."""
    _ci(db, "vm-x", first_seen=NOW - dt.timedelta(days=2))
    _ci(db, "vm-y", {"hsoc": _agent()}, first_seen=NOW - dt.timedelta(days=2))
    r = _build(db, monkeypatch, {**_sources(), **{c: {"configured": False, "ok": True} for c in ("sophos", "pmp", "sdp")}})
    by = {x["name"]: x["cells"]["hsoc"]["state"] for x in r["rows"]}
    assert by == {"vm-x": "missing", "vm-y": "ok"}


NO_OTHERS = {c: {"configured": False, "ok": True} for c in ("sophos", "pmp", "sdp")}


def test_same_mac_in_fleet_and_pmp_matches_the_right_vm_of_two_same_name_vms(db, monkeypatch):
    from app.correlation.models import NetIface
    vms = [{"vm": "app01", "vcenterKey": k, "instanceUuid": u, "ipAddress": None, "isPoweredOn": True} for k, u in (("vcA", "ua"), ("vcB", "ub"))]
    for k, u, mac in (("vcA", "ua", "00:50:56:aa:aa:aa"), ("vcB", "ub", "00:50:56:bb:bb:bb")):
        db.add(NetIface(source_kind="vcenter", source_key=k, owner_kind="vm", owner_ref=u, role="guest", mac=mac, ip=None))
    now = dt.datetime(2026, 12, 1, 18, 0)                  # 02/12 01:00 VN
    for key, kind in (("ag-e", "elastic"), ("ag-p", "pmp")):
        db.add(StdAgentHost(source_key=key, kind=kind, agent_id="a1", hostname="app01", ips_json="[]",
                            macs_json='["00:50:56:aa:aa:aa"]', status="online", last_checkin=now))
    db.commit()
    monkeypatch.setattr(builder, "get_settings", lambda: NS(
        std_agents=lambda: [NS(key="ag-e", kind="elastic"), NS(key="ag-p", kind="pmp")], itsm=lambda: [], endpoint=lambda: []))
    g = Graph()
    vm_ci = {(v["vcenterKey"], v["vm"]): g.ci("vm", "vcenter", "u" + v["vcenterKey"], v["vm"]) for v in vms}
    _std_agents(db, g, _vm_inputs(db, vms, vm_ci), now)
    a = g.cis[vm_ci[("vcA", "app01")]]["attrs"]["agents"]
    assert {c: (x["confidence"], "mac" in x["matchedBy"]) for c, x in a.items()} == {"hsoc": ("high", True), "pmp": ("high", True)}
    assert a["hsoc"]["lastCheckin"] == "2026-12-02"                # VN day, not the UTC 01/12
    assert "agents" not in g.cis[vm_ci[("vcB", "app01")]]["attrs"]


def test_sdp_column_follows_inventory_state_not_tickets(db, monkeypatch):
    from app import source_status
    monkeypatch.setattr(source_status, "status_all", lambda _db, _now=None: [])
    monkeypatch.setattr(compliance, "get_settings", lambda: NS(itsm=lambda: [NS(key="sdp-1")], std_agents=lambda: [], endpoint=lambda: []))
    assert compliance.agent_sources(db, NOW)["sdp"] == {"configured": True, "ok": False}            # no inventory read yet
    db.add(StdAgentSourceState(source_key="sdp-1", kind="sdp", name="SDP", last_ok_at=NOW - dt.timedelta(hours=2)))
    db.commit()
    assert compliance.agent_sources(db, NOW)["sdp"] == {"configured": True, "ok": True}
    assert compliance.agent_sources(db, NOW + dt.timedelta(hours=20))["sdp"]["ok"] is False          # older than 18 h


def test_failed_source_only_turns_non_ok_cells_unknown(db, monkeypatch):
    _ci(db, "vm-ok", {"hsoc": _agent(), "pmp": _agent()})
    _ci(db, "vm-gap", {"hsoc": _agent(days_ago=10)})                                              # stale hsoc + pmp unknown
    _ci(db, "vm-unk", {"hsoc": _agent()})                                                         # pmp unknown only
    r = _build(db, monkeypatch, {**NO_OTHERS, "hsoc": {"configured": True, "ok": True}, "pmp": {"configured": True, "ok": False}})
    by = {x["name"]: x["cells"]["pmp"]["state"] for x in r["rows"]}
    assert by == {"vm-ok": "ok", "vm-gap": "unknown", "vm-unk": "unknown"}
    assert r["total"]["den"] == 3 and r["total"]["full"] == 2              # PMP (source down) is left out: only the hsoc cells decide


def test_fleet_updating_is_ok_without_note_and_checkin_compared_by_date(db, monkeypatch):
    _ci(db, "vm-u", {"hsoc": {**_agent(), "status": "updating"}})
    _ci(db, "vm-d", {"hsoc": {**_agent(days_ago=7), "lastCheckin": (NOW - dt.timedelta(days=7)).date().isoformat()}})
    _ci(db, "vm-o", {"hsoc": {**_agent(days_ago=8), "lastCheckin": (NOW - dt.timedelta(days=8)).date().isoformat()}})
    r = _build(db, monkeypatch, {**_sources(), **NO_OTHERS})
    assert {x["name"]: x["cells"]["hsoc"]["state"] for x in r["rows"]} == {"vm-u": "ok", "vm-d": "ok", "vm-o": "stale"}


def test_vm_not_in_latest_build_is_left_out(db, monkeypatch):
    _ci(db, "vm-now")
    gone = _ci(db, "vm-gone")
    gone.last_seen = NOW - dt.timedelta(days=3)
    db.commit()
    r = _build(db, monkeypatch, {**_sources(), **NO_OTHERS})
    assert [x["name"] for x in r["rows"]] == ["vm-now"]


def test_reverse_check_lists_unmatched_agents_and_counts(db, monkeypatch):
    """D15: workstation / ambiguous / none agents are listed with a Vietnamese reason; matched and pending ones are not."""
    def host(aid, name, state, **kw):
        return StdAgentHost(source_key="ag-e", kind="elastic", agent_id=aid, hostname=name, ips_json=json.dumps(kw.get("ips", [])),
                            macs_json="[]", status="online", last_checkin=NOW - dt.timedelta(days=30), match_state=state)
    db.add_all([host("1", "web01", "matched"), host("2", "ws-demo-01", "workstation", ips=["10.9.9.9"]),
                host("3", "db-x", "ambiguous"), host("4", "ghost", "none"), host("5", "fresh", None)])
    db.add(StdAgentHost(source_key="gone", kind="elastic", agent_id="9", hostname="removed-src", ips_json="[]", macs_json="[]",
                        match_state="none"))                                    # source no longer configured: not counted
    _ci(db, "web01", {"hsoc": _agent()})
    db.commit()
    monkeypatch.setattr(compliance, "get_settings", lambda: NS(std_agents=lambda: [NS(key="ag-e", kind="elastic")],
                                                              endpoint=lambda: [], itsm=lambda: []))
    srcs = {**_sources(), **{c: {"configured": False, "ok": True} for c in ("sophos", "pmp", "sdp")}}
    off = _build(db, monkeypatch, srcs)                                    # the reverse view is opt-in (F4)
    assert off["unmatched"] == [] and off["stats"][0]["agentsTotal"] is None and off["stats"][0]["agentsPending"] is None
    r = _build(db, monkeypatch, srcs, reverse=True)
    got = {u["hostname"]: (u["reason"], u["agent"]) for u in r["unmatched"]}
    assert got == {"db-x": ("Trùng nhiều VM", "hsoc"), "ghost": ("Không thấy VM theo tên / IP / MAC", "hsoc")}       # workstation is not listed
    hs = next(s for s in r["stats"] if s["code"] == "hsoc")
    assert (hs["agentsTotal"], hs["agentsMatched"], hs["agentsUnmatched"], hs["agentsWorkstation"], hs["agentsPending"]) == (5, 1, 2, 1, 1)
    assert r["unmatched"][0]["lastCheckin"]                                                   # stale agents stay listed


def test_reverse_check_empty_under_owner_scope(db, monkeypatch):
    db.add(StdAgentHost(source_key="ag-e", kind="elastic", agent_id="1", hostname="ws", ips_json="[]", macs_json="[]",
                        match_state="workstation"))
    db.commit()
    monkeypatch.setattr(compliance, "agent_sources", lambda _db, _now, _st=None: _sources())
    monkeypatch.setattr("app.correlation.service.scope_ci_ids", lambda _db, _osc: set())
    r = compliance.build(db, None, NOW, reverse=True)
    assert r["unmatched"] == [] and r["stats"][0]["agentsTotal"] is None


def test_builder_stores_std_match_in_one_bulk_update(db):
    db.add_all([StdAgentHost(source_key="ag-e", kind="elastic", agent_id=str(i), hostname=f"h{i}", ips_json="[]", macs_json="[]")
                for i in (1, 2)])
    db.commit()
    a, b = (h.id for h in db.query(StdAgentHost).order_by(StdAgentHost.id))
    g = Graph()
    g.std_match = {a: {"state": "matched", "reason": "", "ciKey": ("vm", "vcenter", "u1")},
                   b: {"state": "workstation", "reason": "x", "ciKey": None}}
    g.std_match[b + 1000] = {"state": "none", "reason": "", "ciKey": None}                     # a row a sync replaced meanwhile: skipped
    builder._store_std_matches(db, g)
    db.commit()
    assert {h.id: h.match_state for h in db.query(StdAgentHost)} == {a: "matched", b: "workstation"}


def test_sync_carries_match_state_over(db):
    cfg = AgentSourceConfig(key="ag-e", name="e", host="d", kind="elastic")
    data = {"agents": [{"agentId": "1", "hostname": "h1", "ips": [], "macs": [], "status": "online"},
                       {"agentId": "2", "hostname": "h2", "ips": [], "macs": [], "status": "online"}]}
    collector.store(db, cfg, data, NOW)
    db.query(StdAgentHost).filter_by(agent_id="1").update({"match_state": "matched"})
    db.commit()
    collector.store(db, cfg, data, NOW)
    db.commit()
    assert {h.agent_id: h.match_state for h in db.query(StdAgentHost)} == {"1": "matched", "2": None}


def test_default_appliance_words_match_name_tokens_not_substrings():
    from app.shared.vm_scope import agent_scope
    for n in ("mariadb-prod-01", "home-portal", "chrome-ci", "welcome-web", "variable-app"):
        assert agent_scope({"vm": n, "guestFullName": "Ubuntu Linux 22.04"}) is None, n
    for n in ("vcsa01", "nsx-mgr-01", "VCENTER_prod", "ome.corp", "aria-ops", "esxi01", "nbu-appliance-1", "vrops01"):
        assert agent_scope({"vm": n, "guestFullName": "Ubuntu Linux 22.04"}) == "Appliance VMware (mặc định)", n


def test_rule_counts_matched_per_rule(db):
    _ci(db, "f5-lb01")
    _ci(db, "f5-lb02")
    _ci(db, "vcsa01")
    _ci(db, "app01")
    db.commit()
    assert compliance.rule_counts(db, [{"match": "name_prefix", "value": "f5-", "reason": "LB"},
                                        {"match": "name_contains", "value": "01", "reason": "x"}]) == (1, [2, 3], 4)
    assert compliance.check_rule({"match": "name_contains", "value": '"' * 100, "reason": '\\' * 40}) is False


def test_rule_counts_reads_full_os_text(db):
    _ci(db, "app01", os=None, osText="Ubuntu Linux 22.04")      # only the tools string names a server OS: already in scope
    _ci(db, "box01", os=None)                                  # no OS text at all: out of scope, so an include rule brings it in
    db.commit()
    rules = [{"match": "name_contains", "value": "01", "reason": "r", "action": "include"}]
    assert compliance.rule_counts(db, rules)[1:] == ([1], 2)


def test_include_rule_beats_default_exclude_and_os():
    from app.shared.vm_scope import agent_scope
    inc = {"match": "name_exact", "value": "nsx-app", "reason": "Ứng dụng thật", "action": "include"}
    exc = {"match": "name_prefix", "value": "nsx", "reason": "x", "action": "exclude"}
    lin = {"guestFullName": "Ubuntu Linux"}
    assert agent_scope({"vm": "NSX-app", **lin}) == "Appliance VMware (mặc định)"
    assert agent_scope({"vm": "NSX-app", **lin}, [exc, inc]) is None               # beats default word + exclude rule
    assert agent_scope({"vm": "nsx-app", "guestFullName": "VMware Photon"}, [inc]) is None
    assert agent_scope({"vm": "nsx-app", "guestFullName": "Cisco IOS"}, [inc]) is None       # beats OS outside the server list
    assert agent_scope({"vm": "nsx-app2", **lin}, [inc]) == "Appliance VMware (mặc định)"    # name_exact is not a substring
    assert agent_scope({"vm": "webapp01", **lin}, [{"match": "name_exact", "value": "app", "reason": "r", "action": "exclude"}]) is None
    assert agent_scope({"vm": "app", **lin}, [{"match": "name_exact", "value": "app", "reason": "r"}]) == "Appliance: r"   # no action = exclude


def test_include_rule_counts_only_vms_brought_into_scope(db):
    _ci(db, "nsx-app")
    _ci(db, "app01")
    _ci(db, "vcsa-like-app")
    db.commit()
    rules = [{"match": "name_contains", "value": "app", "reason": "r", "action": "include"},
             {"match": "name_exact", "value": "app01", "reason": "r", "action": "exclude"}]
    _, per, total = compliance.rule_counts(db, rules)
    assert (per, total) == ([3, 1], 3)       # nsx-app + vcsa-like-app (default words) + app01 (the exclude rule) would all enter scope
    assert compliance.rule_counts(db, rules[:1])[1] == [2]          # without that exclude rule app01 is already in scope
    assert compliance.check_rule({"match": "name_contains", "value": "x" * 100, "reason": "y" * 80, "action": "include"}) is True


# ---- A-03e: appliance rules + "all" exemption
def test_appliance_rules_name_prefix_os_and_defaults():
    from app.shared.vm_scope import agent_scope
    rules = [{"match": "name_prefix", "value": "F5-", "reason": "Bộ cân bằng tải"}, {"match": "os_contains", "value": "BSD", "reason": "BSD"},
             {"match": "name_contains", "value": "-fw", "reason": "Tường lửa"}]
    win = {"guestFullName": "Windows Server 2019"}
    assert agent_scope({"vm": "f5-lb01", **win}, rules) == "Appliance: Bộ cân bằng tải"
    assert agent_scope({"vm": "x-f5-lb01", **win}, rules) is None
    assert agent_scope({"vm": "edge-fw1", **win}, rules) == "Appliance: Tường lửa"
    assert agent_scope({"vm": "n1", "guestFullName": "FreeBSD 13"}, rules) == "Appliance: BSD"
    assert agent_scope({"vm": "vcsa01", **win}, []) == "Appliance VMware (mặc định)"          # defaults work with no rules
    assert agent_scope({"vm": "vcls-1", **win}) == "Appliance VMware (mặc định)"
    assert agent_scope({"vm": "ws1", "guestFullName": "Windows 11"}) is None


def test_appliance_rules_roundtrip_and_builder_scope(db):
    rules = [{"match": "name_prefix", "value": "f5-", "reason": "LB"}, {"match": "os_contains", "value": "bsd", "reason": "BSD"}]
    compliance.save_appliance_rules(db, rules)
    db.commit()
    assert compliance.appliance_rules(db) == [{**r, "action": "exclude"} for r in rules]      # rows saved without action read as exclude
    compliance.save_appliance_rules(db, [])
    db.commit()
    assert compliance.appliance_rules(db) == []


def test_matrix_rule_appliance_and_all_exemption_are_na_not_in_denominator(db, monkeypatch):
    from app.shared.vm_scope import agent_scope
    rules = [{"match": "name_prefix", "value": "f5-", "reason": "LB"}]
    lb = _ci(db, "f5-lb01", agentScope=agent_scope({"vm": "f5-lb01", "guestFullName": "Linux"}, rules))
    marked = _ci(db, "nas01")
    _ci(db, "vm-1", {"hsoc": _agent()})
    db.add(StdAgentExemption(ci_id=marked.id, agent="all", reason="Thiết bị lưu trữ", created_by="admin"))
    db.commit()
    srcs = {**_sources(), **{c: {"configured": c in ("hsoc", "sophos"), "ok": True} for c in ("pmp", "sdp")}}
    r = _build(db, monkeypatch, srcs)
    by = {x["name"]: x for x in r["rows"]}
    for n, why in (("f5-lb01", "Appliance: LB"), ("nas01", "Appliance: Thiết bị lưu trữ")):
        assert all(c["state"] == "na" for c in by[n]["cells"].values()) and by[n]["applicable"] == 0
    assert by["nas01"]["cells"]["hsoc"]["detail"]["reason"] == "Appliance: Thiết bị lưu trữ"
    assert by["f5-lb01"]["cells"]["sophos"]["detail"]["reason"] == "Appliance: LB"
    assert {x["code"]: x for x in r["stats"]}["hsoc"]["den"] == 1 and {x["code"]: x for x in r["stats"]}["hsoc"]["exempt"] == 0
    assert lb.id not in compliance.sophos_missing(db, NOW, srcs) and marked.id not in compliance.sophos_missing(db, NOW, srcs)
    assert r["total"]["den"] == 1


def test_never_matched_column_is_pending_not_missing(db, monkeypatch):
    """First sync before the CI registry is rebuilt: 2 HSOC agents, none matched yet → column unknown with the pending note,
    never "0 % / every VM missing"; once one agent carries a match state the column is read normally."""
    cfg = AgentSourceConfig(key="ag-p", name="p", host="d", kind="elastic")
    collector.store(db, cfg, {"agents": [{"agentId": str(i), "hostname": f"h{i}", "ips": [], "macs": [], "status": "online"}
                                         for i in (1, 2)]}, NOW)
    db.commit()
    monkeypatch.setattr(compliance, "get_settings", lambda: NS(std_agents=lambda: [cfg], itsm=lambda: [], endpoint=lambda: []))
    out = {a["code"]: {"configured": a["code"] == "hsoc", "ok": True} for a in compliance.AGENTS}
    compliance._pending(db, out, source_keys(compliance.get_settings()))
    assert out["hsoc"] == {"configured": True, "ok": False, "reason": compliance.PENDING, "pendingKeys": ["ag-p"], "pendingSince": NOW}
    assert out["pmp"] == {"configured": False, "ok": True}
    cell = compliance.cell_state("hsoc", {"powerOn": True}, False, None, False, NOW, compliance.PENDING)
    assert (cell["state"], cell["detail"]["reason"]) == ("unknown", compliance.PENDING)
    db.query(StdAgentHost).filter_by(agent_id="1").update({"match_state": "none"})
    db.commit()
    out = {"hsoc": {"configured": True, "ok": True}, "sophos": {"configured": False, "ok": True}}
    compliance._pending(db, out, source_keys(compliance.get_settings()))
    assert out["hsoc"] == {"configured": True, "ok": True}


def test_pending_ignores_rows_of_removed_source_and_does_not_hide_errors(db, monkeypatch):
    """Orphan rows of a removed source that carry a match state must not cancel the pending state of the current source;
    a column already in error keeps its error (no pending note); sophos_missing is None (P01 paused) while Sophos is pending."""
    from types import SimpleNamespace
    from app.endpoint.models import EpEndpoint
    cfg = AgentSourceConfig(key="ag-new", name="n", host="d", kind="elastic")
    collector.store(db, cfg, {"agents": [{"agentId": "1", "hostname": "h1", "ips": [], "macs": [], "status": "online"}]}, NOW)
    db.add(StdAgentHost(kind="elastic", source_key="ag-old", agent_id="9", hostname="old", match_state="matched"))
    db.commit()
    real = SimpleNamespace(std_agents=lambda: [cfg], itsm=lambda: [], endpoint=lambda: [SimpleNamespace(key="sp1")])
    monkeypatch.setattr(compliance, "get_settings", lambda: real)
    out = {a["code"]: {"configured": a["code"] in ("hsoc", "sophos"), "ok": True} for a in compliance.AGENTS}
    compliance._pending(db, out, source_keys(compliance.get_settings()))
    assert out["hsoc"] == {"configured": True, "ok": False, "reason": compliance.PENDING, "pendingKeys": ["ag-new"], "pendingSince": NOW}
    out = {a["code"]: {"configured": a["code"] == "hsoc", "ok": False} for a in compliance.AGENTS}
    compliance._pending(db, out, source_keys(compliance.get_settings()))
    assert out["hsoc"] == {"configured": True, "ok": False}
    db.add(EpEndpoint(source_key="sp1", endpoint_id="e1", hostname="e1"))
    db.commit()
    srcs = {a["code"]: {"configured": a["code"] == "sophos", "ok": True} for a in compliance.AGENTS}
    compliance._pending(db, srcs, source_keys(compliance.get_settings()))
    assert srcs["sophos"]["reason"] == compliance.PENDING
    assert compliance.sophos_missing(db, NOW, srcs) is None
    db.query(EpEndpoint).filter(EpEndpoint.source_key == "sp1").delete()      # shared test DB: later files seed sp1 / e1
    db.commit()


def test_sdp_record_without_scan_date_counts_as_present():
    """A VM in the SDP inventory without a scan time (found via the vCenter probe) is ok; an old scan or another agent without check-in is stale."""
    old = (NOW - dt.timedelta(days=40)).isoformat()
    cell = lambda code, a: _cell(code, a)["state"]   # noqa: E731
    assert cell("sdp", {"status": "online", "lastCheckin": None}) == "ok"
    assert cell("sdp", {"status": "online", "lastCheckin": old}) == "stale"
    assert cell("hsoc", {"status": "online", "lastCheckin": None}) == "stale"


def test_contact_age_decides_and_source_state_is_a_note():
    """Fleet degraded / error / offline and PMP offline within STALE_DAYS stay ok with a note; orphaned is never ok (AG)."""
    cell = _cell
    for status, note in (("degraded", "Agent báo lỗi (degraded)"), ("error", "Agent báo lỗi (error)"), ("offline", "Offline lúc đồng bộ")):
        c = cell("hsoc", _agent(status=status))
        assert (c["state"], c["detail"]["note"]) == ("ok", note)
    assert cell("pmp", _agent(days_ago=3, status="offline"))["state"] == "ok"
    assert cell("hsoc", _agent(status="weird"))["detail"]["note"] == "Trạng thái nguồn không rõ"
    assert cell("hsoc", _agent())["detail"]["note"] is None
    c = cell("hsoc", _agent(status="orphaned"))
    assert (c["state"], c["detail"]["note"]) == ("stale", "Agent mồ côi (orphaned)")
    assert cell("hsoc", _agent(days_ago=10, status="degraded"))["state"] == "stale"
    assert "degraded" in report_agents.state_text(cell("hsoc", _agent(status="degraded")))


def test_contact_age_compared_by_vietnam_date():
    """now = 08/12 17:30 UTC = 09/12 VN → oldest ok VN day = 02/12. 01/12 16:00 UTC is 01/12 23:00 VN → stale (the UTC date said ok);
    01/12 18:00 UTC is 02/12 01:00 VN → ok."""
    now = dt.datetime(2026, 12, 8, 17, 30)
    cell = lambda code, last: _cell(code, {"status": "online", "lastCheckin": last}, now)["state"]   # noqa: E731
    assert cell("sophos", "2026-12-01T18:00:00") == "ok"
    assert cell("sophos", "2026-12-01T16:00:00") == "stale"
    assert cell("hsoc", "2026-12-02") == "ok" and cell("hsoc", "2026-12-01") == "stale"      # builder stores the VN day


def test_demo_fleet_has_degraded_and_drops_uninstalled():
    from app.std_agents import fleet
    raw = demo_generator._fleet([{"vm": f"vm{i}", "ipAddress": f"10.0.0.{i}"} for i in range(6)], NOW)
    parsed = [a for a in map(fleet.parse_agent, raw) if a]
    assert any(a["status"] == "degraded" for a in parsed) and "fa-gone-0001" not in {a["agentId"] for a in parsed}
