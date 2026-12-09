"""Inbox source "agents" (B-01): HSOC / PMP / SDP column level + never-matched column."""
import datetime as dt
from types import SimpleNamespace as NS

from app.std_agents import AgentSourceConfig, collector, compliance
from app.std_agents.models import StdAgentHost

from test_agent_compliance import NOW, _agent, _ci
from test_agent_compliance import db as _db_fixture

db = _db_fixture            # same fixture, re-exported for this module


def _only(**on):
    return {a["code"]: {"configured": on.get(a["code"], False), "ok": True} for a in compliance.AGENTS}


def _hsoc_rows(db, ok, total=10):
    for i in range(total):
        _ci(db, f"vm-{i:02d}", {"hsoc": _agent()} if i < ok else None)
    db.commit()


def test_hsoc_80_percent_is_bad_and_alert_key_ignores_pct(db, monkeypatch):
    monkeypatch.setattr(compliance, "agent_sources", lambda _db, _now, _st=None: _only(hsoc=True))
    _hsoc_rows(db, 8)
    (it,) = compliance.inbox_items(db, NOW)
    assert (it["source"], it["level"], it["page"]) == ("agents", "bad", "ops-conform")
    assert it["title"] == "HSOC: 80,0 % VM đạt" and it["detail"] == "Thiếu 2 · Mất liên lạc 0 VM trên 10 VM cần agent"
    key = it["alertKey"]
    _ci(db, "vm-extra")
    db.commit()
    (it2,) = compliance.inbox_items(db, NOW)         # 8 / 11 = 72,7 %
    assert it2["alertKey"] == key and it2["key"] == it["key"]      # same level: "Xong" holds while the counts move


def test_sophos_low_makes_no_agents_item(db, monkeypatch):
    monkeypatch.setattr(compliance, "agent_sources", lambda _db, _now, _st=None: _only(sophos=True))
    for i in range(4):
        _ci(db, f"vm-{i}")
    db.commit()
    assert compliance.inbox_items(db, NOW) == []


def _pending_setup(db, monkeypatch, hours):
    cfg = AgentSourceConfig(key="ag-p", name="p", host="d", kind="elastic")
    collector.store(db, cfg, {"agents": [{"agentId": "1", "hostname": "h1", "ips": [], "macs": [], "status": "online"}]}, NOW)
    db.query(StdAgentHost).update({"first_seen": NOW - dt.timedelta(hours=hours)})
    db.commit()
    monkeypatch.setattr(compliance, "get_settings", lambda: NS(std_agents=lambda: [cfg], itsm=lambda: [], endpoint=lambda: []))
    monkeypatch.setattr("app.source_status.status_all", lambda _db, _now: [
        {"kind": "elastic", "family": "std_agents", "state": "ok"}])


def test_pending_column_item_only_after_6_hours(db, monkeypatch):
    _pending_setup(db, monkeypatch, 7)
    (it,) = compliance.inbox_items(db, NOW)
    assert it["level"] == "bad" and it["title"] == "HSOC: chưa ghép agent với VM" and it["alertKey"] == "agents|hsoc|pending"
    _pending_setup(db, monkeypatch, 1)
    assert compliance.inbox_items(db, NOW) == []


def _two_sources(db, monkeypatch, hours):
    """Two Fleet sources of one kind: ag-a matched, ag-b (read `hours` ago) never matched."""
    cfgs = [AgentSourceConfig(key=k, name=k, host="d", kind="elastic") for k in ("ag-a", "ag-b")]
    for c in cfgs:
        collector.store(db, c, {"agents": [{"agentId": "1", "hostname": "h1", "ips": [], "macs": [], "status": "online"}]}, NOW)
    db.query(StdAgentHost).filter(StdAgentHost.source_key == "ag-a").update({"match_state": "matched"})
    db.query(StdAgentHost).filter(StdAgentHost.source_key == "ag-b").update({"first_seen": NOW - dt.timedelta(hours=hours)})
    db.commit()
    monkeypatch.setattr(compliance, "get_settings", lambda: NS(std_agents=lambda: cfgs, itsm=lambda: [], endpoint=lambda: []))
    monkeypatch.setattr("app.source_status.status_all", lambda _db, _now: [
        {"kind": "elastic", "family": "std_agents", "state": "ok"}] * 2)


def test_pending_per_source_uses_unmatched_source_first_seen(db, monkeypatch):
    _two_sources(db, monkeypatch, 7)
    src = compliance.agent_sources(db, NOW)["hsoc"]
    assert src["reason"] == compliance.PENDING and src["pendingKeys"] == ["ag-b"] and src["pendingSince"] == NOW - dt.timedelta(hours=7)
    (it,) = compliance.inbox_items(db, NOW)
    assert it["title"] == "HSOC: chưa ghép agent với VM"
    _two_sources(db, monkeypatch, 1)
    assert compliance.inbox_items(db, NOW) == []


def test_failed_source_makes_no_item(db, monkeypatch):
    src = _only(hsoc=True)
    src["hsoc"]["ok"] = False
    monkeypatch.setattr(compliance, "agent_sources", lambda _db, _now, _st=None: src)
    _hsoc_rows(db, 2)
    assert compliance.inbox_items(db, NOW) == []
