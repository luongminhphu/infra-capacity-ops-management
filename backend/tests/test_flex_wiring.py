"""Flex Appliance as a Settings source (N0b-1b): form / secrets, test connection, sync via the API, status, metrics, orphans."""
import pytest

from app import orphans, source_status
from app.database import SessionLocal
from app.flex.models import FlexNode, FlexSourceState
from app.models import MetricPoint

from test_spend_opex import admin, app_  # noqa: F401  (fixtures)

BASE = {"kind": "flex", "key": "flex-t", "name": "Flex test", "host": "flex.corp.local", "apiKey": "TOKEN-" + "x" * 20}
DEMO = {"kind": "flex", "key": "flex-d", "name": "Flex demo", "demo": True}


def test_token_encrypted_and_never_returned(app_, admin):
    r = admin.post("/api/admin/sources", json=BASE)
    assert r.status_code == 200 and r.json()["hasApiKey"] is True and r.json()["port"] == 443 and "TOKEN-" not in r.text
    assert "TOKEN-" not in admin.get("/api/admin/sources").text
    assert admin.post("/api/admin/sources", json={**BASE, "key": "flex-n", "apiKey": ""}).status_code in (400, 422)
    admin.delete(f"/api/admin/sources/{r.json()['id']}")


@pytest.mark.parametrize("host", ["evil.com/x", "a@b.com", "flex host", "https://flex.local"])
def test_bad_host_refused(app_, admin, host):
    assert admin.post("/api/admin/sources", json={**BASE, "key": "flex-b", "host": host}).status_code in (400, 422)


def test_demo_source_test_sync_status_metrics_orphans(app_, admin):
    r = admin.post("/api/admin/sources", json=DEMO)
    assert r.status_code == 200
    sid = r.json()["id"]
    assert "DEMO" in admin.post("/api/admin/sources/test", json={**DEMO, "id": sid}).json()["message"]
    s = admin.post(f"/api/admin/sources/{sid}/sync")
    assert s.status_code == 200 and s.json()["ok"], s.text
    with SessionLocal() as db:
        assert db.query(FlexNode).filter_by(source_key="flex-d").count() == 1
        assert db.get(FlexSourceState, "flex-d").last_ok_at is not None
        assert {m for (m,) in db.query(MetricPoint.metric).filter_by(kind="flex", entity="flex-d")} == {"capacity", "allocated", "available"}
        item = next(i for i in source_status.status_all(db) if i["key"] == "flex-d")
        assert (item["kind"], item["kindLabel"], item["state"]) == ("flex", "Flex Appliance", "ok")
    admin.delete(f"/api/admin/sources/{sid}")
    with SessionLocal() as db:
        assert any(o["family"] == "flex" and o["key"] == "flex-d" for o in orphans.scan(db))
        orphans.purge(db, "flex", "flex-d")
        assert db.query(FlexNode).filter_by(source_key="flex-d").count() == 0


def test_real_test_connection_message_and_no_token(monkeypatch):
    from app import sources
    from app.flex import FlexConfig, FlexError
    from app.storage.http import JsonClient
    cfg = FlexConfig(key="k", name="n", host="h", token="SECRET-TOKEN")
    monkeypatch.setattr(JsonClient, "request", lambda self, *a, **k: ([{"name": "n1", "version": "6.0"}, {"name": "n2"}], {}))
    assert sources.test_connection(cfg, "flex") == "Kết nối tốt — Flex 6.0 · 2 node."

    def boom(self, *a, **k):
        raise FlexError("lỗi SECRET-TOKEN")
    monkeypatch.setattr(JsonClient, "request", boom)
    with pytest.raises(sources.SourceError) as e:
        sources.test_connection(cfg, "flex")
    assert "SECRET-TOKEN" not in str(e.value)


def test_netbackup_ui_source_syncs_and_flex_has_its_own_family(app_, admin):
    nbu = admin.post("/api/admin/sources", json={"kind": "netbackup", "key": "bk-same", "name": "NBU", "demo": True})
    assert nbu.status_code == 200, nbu.text
    flex = admin.post("/api/admin/sources", json={**DEMO, "key": "bk-same"})   # same code as the NBU source: no longer a clash
    assert flex.status_code == 200, flex.text
    s = admin.post(f"/api/admin/sources/{nbu.json()['id']}/sync")
    assert s.status_code == 200 and s.json()["ok"], s.text
    assert s.json()["status"]["family"] == "backup"
    with SessionLocal() as db:
        fams = {(i["family"], i["key"]) for i in source_status.status_all(db)}
        assert {("backup", "bk-same"), ("flex", "bk-same")} <= fams
        assert source_status.FAMILIES["flex"] == "Flex Appliance"
    admin.delete(f"/api/admin/sources/{nbu.json()['id']}")
    admin.delete(f"/api/admin/sources/{flex.json()['id']}")


def test_failed_flex_source_does_not_change_backup_family():
    items = [{"family": "backup", "state": "ok"}, {"family": "flex", "state": "error"}]
    fams = {f["family"]: f["state"] for f in source_status.summary(
        [{**i, "key": "k"} for i in items])["families"]}
    assert fams == {"backup": "ok", "flex": "error"}


def test_env_flex_skips_invalid_host(monkeypatch):
    from app.config import Settings
    monkeypatch.setenv("FLEX_1_HOST", "bad/host")
    monkeypatch.setenv("FLEX_2_HOST", "Flex.Corp.Local")
    got = Settings().env_flex()
    assert [(c.key, c.host) for c in got] == [("flex2", "flex.corp.local")]
