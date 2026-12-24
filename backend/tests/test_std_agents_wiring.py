"""Standard-agent sources wired into Settings: form validation / secrets, sync_everything, status group, SDP inventory, orphans."""
import datetime as dt

import pytest

from app import orphans, source_status
from app.collectors import scheduler
from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.itsm import ItsmConfig
from app.std_agents import AgentSourceError, collector
from app.std_agents.models import StdAgentHost, StdAgentSourceState

from test_spend_opex import admin, app_  # noqa: F401  (fixtures)

BASE = {"kind": "elastic", "key": "fl-t", "name": "HSOC", "host": "kibana.corp.local", "apiKey": "KEY-" + "x" * 20}


def _drop(admin, *ids):
    for i in ids:
        admin.delete(f"/api/admin/sources/{i}")


def test_create_demo_sources_settings_and_no_key_returned(app_, admin, monkeypatch):
    a = admin.post("/api/admin/sources", json={**BASE, "demo": True, "basePath": "/s/soc"})
    b = admin.post("/api/admin/sources", json={"kind": "pmp", "key": "pmp-t", "name": "PMP", "demo": True})
    assert a.status_code == 200 and b.status_code == 200, (a.text, b.text)
    assert "KEY-" not in a.text and a.json()["hasApiKey"] is True and a.json()["basePath"] == "/s/soc"
    assert (a.json()["port"], b.json()["port"]) == (443, 8383)
    assert "KEY-" not in admin.get("/api/admin/sources").text
    assert {c.key for c in get_settings().std_agents()} == {"fl-t", "pmp-t"}
    monkeypatch.setattr(scheduler, "SessionLocal", SessionLocal)
    monkeypatch.setattr("app.std_agents.demo_generator.demo_vms", lambda: [{"vm": f"vm-{i:02d}", "ipAddress": f"10.1.0.{i + 2}"} for i in range(10)])
    cfgs = [c for c in get_settings().std_agents()]
    for c in cfgs:
        assert scheduler._sync_std_agent_task(c)["ok"]
    with SessionLocal() as db:
        assert {k for (k,) in db.query(StdAgentHost.source_key).distinct()} >= {"fl-t", "pmp-t"}
        monkeypatch.setattr(source_status, "configured", lambda: [("std_agents", c.kind, c) for c in cfgs])
        items = source_status.status_all(db)
        assert {(i["familyLabel"], i["state"]) for i in items} == {("Agent tiêu chuẩn", "ok")}
    for r in (a, b):
        _drop(admin, r.json()["id"])
    with SessionLocal() as db:   # deleted source -> orphans
        found = {(o["family"], o["key"]) for o in orphans.scan(db)}
        assert {("std_agents", "fl-t"), ("std_agents", "pmp-t")} <= found
        orphans.purge(db, "std_agents", "fl-t")
        orphans.purge(db, "std_agents", "pmp-t")
        assert db.query(StdAgentHost).filter(StdAgentHost.source_key.in_(("fl-t", "pmp-t"))).count() == 0
        assert db.query(StdAgentSourceState).filter(StdAgentSourceState.source_key.in_(("fl-t", "pmp-t"))).count() == 0


@pytest.mark.parametrize("bad", [{"basePath": "/x?y"}, {"basePath": "/a/../b"}, {"host": "a/b"}, {"scheme": "ftp"}, {"apiKey": ""}])
def test_bad_input_refused(app_, admin, bad):
    r = admin.post("/api/admin/sources", json={**BASE, "key": "fl-bad", **bad})
    assert r.status_code in (400, 422), r.text


def test_sdp_inventory_rows_and_failure_isolated(monkeypatch):
    Base.metadata.create_all(engine)
    monkeypatch.setattr(scheduler, "SessionLocal", SessionLocal)
    cfg = ItsmConfig(key="sdp-t", name="SDP", host="sdp.test", demo=True)
    monkeypatch.setattr("app.itsm.collector.sync_itsm", lambda db, c, force=False: {"key": c.key, "ok": True})
    assert scheduler._sync_itsm_task(cfg, force=True)["ok"]
    with SessionLocal() as db:
        assert db.query(StdAgentHost).filter_by(source_key="sdp-t", kind="sdp").count() > 0
        # within 6 hours: not read again
        st = db.get(StdAgentSourceState, "sdp-t")
        st.last_ok_at = dt.datetime.utcnow()
        db.commit()
    monkeypatch.setattr(collector, "sync_sdp", lambda db, c: (_ for _ in ()).throw(AgentSourceError("boom")))
    with SessionLocal() as db:
        db.get(StdAgentSourceState, "sdp-t").last_ok_at = dt.datetime.utcnow() - dt.timedelta(hours=7)
        db.commit()
    assert scheduler._sync_itsm_task(cfg, force=True)["ok"]          # SDP inventory failure does not fail the request sync
    with SessionLocal() as db:   # std_agents family ignores the sdp rows; itsm family owns them
        keys = {(o["family"], o["key"]) for o in orphans.scan(db)}
        assert ("itsm", "sdp-t") in keys and ("std_agents", "sdp-t") not in keys
        orphans.purge(db, "itsm", "sdp-t")
        assert db.query(StdAgentHost).filter_by(source_key="sdp-t").count() == 0
        assert db.get(StdAgentSourceState, "sdp-t") is None


def test_sync_everything_runs_std_agent_sources(monkeypatch):
    from types import SimpleNamespace as NS
    seen = []
    monkeypatch.setattr(scheduler, "_sync_std_agent_task", lambda c: seen.append(c.key) or {"key": c.key, "ok": True})
    monkeypatch.setattr(scheduler, "deadline_seconds", lambda s: 30)
    none = lambda: []  # noqa: E731
    st = NS(vcenters=none, netbackups=none, storages=none, hardware=none, ipam=none, itsm=none, endpoint=none, monitoring=none, flex=none,
            std_agents=lambda: [NS(key="fl-x", kind="elastic"), NS(key="pmp-x", kind="pmp")], sync_concurrency=2)
    assert [r["key"] for r in scheduler.sync_everything(st)] == ["fl-x", "pmp-x"] and sorted(seen) == ["fl-x", "pmp-x"]


def test_same_key_across_agent_kinds_refused(app_, admin):
    """elastic / pmp / sdp share std_agent_host rows by key: a second kind with the same key would wipe the first one's agents."""
    assert admin.post("/api/admin/sources", json={**BASE, "key": "dup-ag", "demo": True}).status_code == 200
    r = admin.post("/api/admin/sources", json={"kind": "pmp", "key": "dup-ag", "name": "PMP", "demo": True})
    assert r.status_code == 409 and "nguồn agent khác" in r.json()["detail"]


def test_null_option_keeps_the_saved_one():
    """The on / off switch sends the whole row back, basePath: null included: null is "not sent", "" clears, an old "/None" reads as empty."""
    from app import sources
    from app.models import DataSource
    row = DataSource(kind="elastic", key="fl-t")
    sources.apply_input(row, {**BASE, "basePath": "/s/soc"}, creating=False)
    sources.apply_input(row, {**BASE, "basePath": None, "scheme": None}, creating=False)
    assert sources._opts(row)["basePath"] == "/s/soc"
    sources.apply_input(row, {**BASE, "basePath": ""}, creating=False)
    assert "basePath" not in sources._opts(row)
    row.options = '{"basePath": "/None"}'
    assert "basePath" not in sources._opts(row)
