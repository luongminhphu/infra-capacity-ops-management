"""FX-2: NetBackup service state of the hosts that run on Flex + Flex appliance services (rules, parsers, whitelist, demo sync)."""
import datetime as dt
import json
import pathlib
from types import SimpleNamespace

import pytest

from app.backup import client as nbu
from app.backup import collector as nbu_collector
from app.config import NetBackupConfig, get_settings
from app.flex import FlexError, client as flex_client, parse, service
from app.flex.models import FlexNode
from app.models import (BackupJob, BackupPolicySnapshot, BackupStorageSnapshot, BackupSyncRun, BackupTryLog,
                        NbuHostService)
from test_flex_service import KEY, NBU, db, _src  # noqa: F401
from test_spend_opex import admin, app_  # noqa: F401  (fixtures)

FIX = pathlib.Path(__file__).parent / "fixtures"
NOW = dt.datetime(2026, 12, 15, 3, 0)


def _load(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def _row(services=None, streak=0, error=None, last_ok=NOW, read=NOW):
    return SimpleNamespace(host="nbu-media", read_at=read, last_ok_at=last_ok, error=error, bad_streak=streak,
                           services_json=json.dumps(services) if services is not None else None)


def test_parse_media_sample_and_state_ok():
    svcs = nbu.parse_host_services(_load("nbu_host_services_media.json"))
    assert len(svcs) == 18 and sum(s["status"] == "RUNNING" for s in svcs) == 7
    st = service.nbu_service_state(_row(svcs), NOW)
    assert st["level"] == "ok" and st["stopped"] == []


def test_stopped_essential_needs_two_reads():
    svcs = [{**s, "status": "STOPPED"} if s["name"] == "nbrmms" else s for s in nbu.parse_host_services(_load("nbu_host_services_media.json"))]
    one, two = service.nbu_service_state(_row(svcs, 1), NOW), service.nbu_service_state(_row(svcs, 2), NOW)
    assert one["level"] is None and "chờ lượt sau" in one["text"]
    assert two["level"] == "crit" and two["stopped"] == ["nbrmms"]


def test_error_rules_and_stale():
    doc = _load("nbu_host_services_status21.json")
    assert doc["errorCode"] == 21
    assert service.nbu_service_state(_row(error="socket open failed", streak=0, last_ok=None), NOW)["level"] is None
    assert service.nbu_service_state(_row(error="x", streak=2, last_ok=NOW - dt.timedelta(days=1)), NOW)["level"] == "bad"
    assert service.nbu_service_state(_row(error="x", streak=1, last_ok=NOW), NOW)["level"] is None
    assert service.nbu_service_state(_row([], 0, read=NOW - dt.timedelta(hours=25)), NOW)["level"] is None


def test_collect_drops_bad_uuid(monkeypatch):
    calls = []
    docs = {"/config/hosts": _load("nbu_config_hosts.json"), "/admin/hosts/11111111-2222-4333-8444-555555555555/services": _load("nbu_host_services_media.json")}

    def get(self, path, params=None, headers=None):
        calls.append(path)
        if path not in docs:
            raise nbu.NetBackupError("Lỗi API 500", status=500)
        return docs[path]
    monkeypatch.setattr(nbu.NetBackupClient, "get", get)
    monkeypatch.setattr(nbu.NetBackupClient, "login", lambda self: None)
    cfg = SimpleNamespace(host="x", port=1556, api_key="k", verify_ssl=False, ca_cert="", ca_pem="", timeout=5, api_version="10.0")
    out = nbu.collect_host_services(cfg, {"nbu-media": None, "bad-uuid": None, "nbu-worm": "../../config/policies"})
    assert len(out["nbu-media"]["services"]) == 18 and out["bad-uuid"]["error"]
    assert out["bad-uuid"]["services"] is None and "Không thấy host" in out["bad-uuid"]["error"]
    assert not any(".." in c for c in calls) and "/config/hosts" in calls


def test_flex_whitelist_and_parse_services():
    flex_client.check("/v1/nodes/x/health/services", {})
    with pytest.raises(FlexError):
        flex_client.check("/v1/nodes/x/health/services", {"live": "true"})
    p = parse.parse_services(_load("flex_health_services.json"))
    assert p["enabled"] is True and p["services"] == [{"name": "autosupport-client", "state": 2, "description": p["services"][0]["description"]}]
    assert p["lastChecked"] is not None


def test_hardware_30002_reason():
    n = FlexNode(source_key=KEY, name="n1")
    n.hw_error_code, n.hw_last_failed = "V-476-0-30002", dt.datetime(2026, 12, 15) - dt.timedelta(days=8)
    assert parse.hardware_error(_load("flex_health_hardware_30002.json"))["hwErrorCode"] == "V-476-0-30002"
    r = service.node_reasons(n, [], dt.datetime(2026, 12, 15))
    assert [(x["kind"], x["level"]) for x in r] == [("hwError", "crit")]


def test_demo_sync_two_rounds(db, monkeypatch):
    real = get_settings()
    cfg = NetBackupConfig(key=NBU, name="n", host="nbu.demo.local", port=1556, api_key="", username="", password="", domain_type="NT",
                          domain_name="", verify_ssl=False, api_version="10.0", demo=True)
    monkeypatch.setattr(service, "get_settings", lambda: SimpleNamespace(flex=real.flex, netbackups=lambda: [cfg]))
    try:
        for _ in range(2):
            nbu_collector.sync_netbackup(db, cfg, real)
        rows = {r.host: r for r in db.query(NbuHostService).filter(NbuHostService.nbu_key == NBU)}
        assert rows["nbu"].bad_streak == 0 and rows["media01"].bad_streak == 2
        s = _src(db)
        assert any(i["kind"] == "nbuService" and i["level"] == "crit" and "nbrmms" in i["title"] for i in s["issues"])
        assert s["nodes"][0]["nbuServices"] and s["nodes"][0]["applianceServices"]["services"][0]["name"] == "autosupport-client"
    finally:
        for m in (NbuHostService, BackupJob, BackupPolicySnapshot, BackupStorageSnapshot, BackupTryLog, BackupSyncRun):
            db.query(m).filter(m.nbu_key == NBU).delete()
        db.commit()
