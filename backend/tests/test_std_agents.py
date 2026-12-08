"""Fleet / PMP clients (GET-only, path whitelist, no key in errors), parsers, collector (first_seen, empty keeps data), demo."""
import datetime as dt
import json
import os

import pytest

from app.database import Base, SessionLocal, engine
from app.std_agents import AgentSourceConfig, AgentSourceError, collector, demo_generator, fleet, pmp
from app.std_agents.models import StdAgentHost, StdAgentSourceState
from app.storage.http import JsonClient

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


def fx(name):
    with open(os.path.join(FIX, name)) as f:
        return json.load(f)


def cfg(kind="elastic", **kw):
    return AgentSourceConfig(key="ag-t", name="Agent test", host="ag.test", api_key="SECRET-KEY", kind=kind, **kw)


class Fake:
    """Replaces JsonClient._open: records (method, url, headers) and answers with pages built by `answer(url)`."""

    def __init__(self, monkeypatch, answer):
        self.sent, self.answer = [], answer
        monkeypatch.setattr(JsonClient, "_open", lambda s, req, path: self._open(req))

    def _open(self, req):
        self.sent.append((req.get_method(), req.full_url, {k.lower(): v for k, v in req.header_items()}))
        return self.answer(req.full_url), {}


def test_parse_agent_fixture():
    items = fx("fleet_agents.json")["items"]
    a = fleet.parse_agent(items[0])
    assert a["hostname"] == "srv-a01.corp.local" and a["fqdn"] == "srv-a01.corp.local"
    assert a["ips"] == ["10.1.2.3", "fd00::5"] and a["macs"] == ["00:50:56:aa:bb:01"]
    assert a["version"] == "8.14.3" and a["os"] == "Ubuntu 22.04.4 LTS" and a["lastCheckin"] == dt.datetime(2026, 12, 1, 8)
    b = fleet.parse_agent(items[1])
    assert b["hostname"] == "srv-a02" and b["ips"] == ["10.1.2.4"] and b["version"] == "8.13.0"
    assert fleet.parse_agent(items[2]) is None and fleet.parse_agent(items[3]) is None


def test_fleet_collect_dedupes_reenrolled(monkeypatch):
    f = Fake(monkeypatch, lambda url: fx("fleet_agents.json"))
    data = fleet.collect(cfg(base_path="s/soc/"))
    assert {a["agentId"] for a in data["agents"]} == {"a-001", "a-002"}          # a-005 = older re-enroll of srv-a01
    method, url, hdr = f.sent[0]
    assert method == "GET" and "/s/soc/api/fleet/agents?" in url and "perPage=500" in url and "showInactive=true" in url
    assert hdr["authorization"] == "ApiKey SECRET-KEY"


def test_fleet_dedupe_keeps_newest():
    mk = lambda i, h, d: {"agentId": i, "hostname": h, "lastCheckin": d}  # noqa: E731
    out = fleet._dedupe([mk("old", "SRV-A01", dt.datetime(2026, 11, 1)), mk("new", "srv-a01.corp", dt.datetime(2026, 12, 1))])
    assert [a["agentId"] for a in out] == ["new"]


def test_fleet_pagination_and_limit(monkeypatch):
    def page(url):
        n = int(url.split("page=")[1].split("&")[0])
        return {"items": [{"id": f"x{n}-{i}", "status": "online", "local_metadata": {"host": {"hostname": f"h{n}-{i}"}}} for i in range(500)],
                "total": 20000}
    f = Fake(monkeypatch, page)
    with pytest.raises(AgentSourceError, match="quá 10.000"):
        fleet.collect(cfg())
    assert len(f.sent) == 20
    f2 = Fake(monkeypatch, lambda url: {"items": [], "total": 0})
    assert fleet.collect(cfg())["agents"] == [] and len(f2.sent) == 1
    f3 = Fake(monkeypatch, lambda url: {"items": [{"id": "z", "status": "online"}], "total": 1})
    assert fleet.test(cfg()) == {"version": None, "agents": 1} and "perPage=1" in f3.sent[0][1]


def test_pmp_parse_computers():
    items = fx("pmp_computers.json")["message_response"]["computers"]
    a = pmp.parse_computer(items[0])
    assert a["agentId"] == "101" and a["hostname"] == "srv-a01" and a["fqdn"] == "srv-a01.corp.local"
    assert a["ips"] == ["10.1.2.3", "10.1.2.9"] and a["macs"] == ["00:50:56:aa:bb:01", "00:50:56:aa:bb:09"]
    assert a["status"] == "online" and a["lastCheckin"] is not None
    assert a["lastCheckin"] == dt.datetime.fromtimestamp(1796112000, dt.timezone.utc).replace(tzinfo=None)
    b = pmp.parse_computer(items[1])
    assert b["status"] == "offline" and b["lastCheckin"] is None and b["fqdn"] is None
    assert pmp.parse_computer(items[2]) is None and pmp.parse_computer({}) is None


def test_pmp_collect_paths_and_error_body(monkeypatch):
    f = Fake(monkeypatch, lambda url: fx("pmp_computers.json"))
    data = pmp.collect(cfg("pmp"))
    assert [a["agentId"] for a in data["agents"]] == ["101", "102"]
    method, url, hdr = f.sent[0]
    assert method == "GET" and "/api/1.4/som/computers?" in url and hdr["authorization"] == "SECRET-KEY"
    Fake(monkeypatch, lambda url: {"status": "error", "error_description": "bad SECRET-KEY " + "x" * 400})
    with pytest.raises(AgentSourceError) as e:
        pmp.collect(cfg("pmp"))
    assert "SECRET-KEY" not in str(e.value) and len(str(e.value)) < 400


@pytest.mark.parametrize("mod,kind", [(fleet, "elastic"), (pmp, "pmp")])
def test_unknown_path_and_methods_blocked(monkeypatch, mod, kind):
    f = Fake(monkeypatch, lambda url: {})
    with pytest.raises(AgentSourceError, match="Chặn"):
        mod._get(cfg(kind), "/api/fleet/setup", {})
    assert f.sent == []
    client = JsonClient(cfg(kind), "https://ag.test", allow=lambda m, p: False, proxy=False)
    for m in ("POST", "PUT", "DELETE"):
        with pytest.raises(AgentSourceError, match="Chặn"):
            client.request(m, mod.PATH)
    assert f.sent == []


@pytest.mark.parametrize("mod,kind", [(fleet, "elastic"), (pmp, "pmp")])
def test_key_control_chars_and_http_error_hide_key(monkeypatch, mod, kind):
    c = cfg(kind)
    c.api_key = "bad\nkey"
    with pytest.raises(AgentSourceError, match="ký tự điều khiển"):
        mod.test(c)
    import urllib.error

    def boom(s, req, path):
        raise urllib.error.URLError("refused SECRET-KEY")
    monkeypatch.setattr(JsonClient, "_open", boom)
    with pytest.raises(AgentSourceError) as e:
        mod.test(cfg(kind))
    assert "SECRET-KEY" not in str(e.value)


@pytest.fixture()
def db():
    Base.metadata.create_all(engine)
    with SessionLocal() as s:
        s.query(StdAgentHost).delete()
        s.query(StdAgentSourceState).delete()
        s.commit()
        yield s


def test_collector_keeps_first_seen_and_old_data_when_empty(monkeypatch, db):
    answer = {"v": fx("fleet_agents.json")}
    Fake(monkeypatch, lambda url: answer["v"])
    c = cfg()
    assert collector.sync(db, c)["agents"] == 2
    old = dt.datetime(2020, 1, 1)
    db.query(StdAgentHost).update({"first_seen": old})
    db.commit()
    collector.sync(db, c)
    assert {h.first_seen for h in db.query(StdAgentHost)} == {old}
    assert db.get(StdAgentSourceState, "ag-t").agent_count == 2
    answer["v"] = {"items": [], "total": 0}
    with pytest.raises(AgentSourceError, match="không trả agent"):
        collector.sync(db, c)
    assert db.query(StdAgentHost).count() == 2 and db.get(StdAgentSourceState, "ag-t").last_error


def test_demo_cases(monkeypatch, db):
    vms = [{"vm": f"vm-{i:02d}", "ipAddress": f"10.1.0.{i + 2}"} for i in range(20)]
    monkeypatch.setattr(demo_generator, "_demo_vms", lambda: vms)
    ag = demo_generator.collect(AgentSourceConfig(key="d", name="d", host="d", demo=True))["agents"]
    names = {a["hostname"] for a in ag}
    assert {"vm-04", "vm-13"}.isdisjoint(names) and "ws-demo-01" in names and len(ag) == 18 + 1    # 2 missing + non-VM, re-enroll deduped
    assert sum(a["status"] == "offline" for a in ag) == 1
    assert [a for a in ag if a["hostname"] == "vm-01"][0]["status"] == "online"
    pm = demo_generator.collect(AgentSourceConfig(key="p", name="p", host="d", demo=True, kind="pmp"))["agents"]
    assert len(pm) == 20 - 3 and "pending-demo" not in {a["hostname"] for a in pm}                  # i % 7 == 2 → 2, 9, 16
    c = AgentSourceConfig(key="d", name="d", host="d", demo=True)
    collector.sync(db, c)
    assert db.query(StdAgentHost).filter_by(source_key="d").count() == 19
