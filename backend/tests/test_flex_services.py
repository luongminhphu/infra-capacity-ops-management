"""FX-2: NetBackup service state of the hosts that run on Flex + Flex appliance services (rules, parsers, whitelist, demo sync)."""
import datetime as dt
import json
import pathlib
from types import SimpleNamespace

import pytest

from app.backup import client as nbu
from app.backup import collector as nbu_collector
from app.config import NetBackupConfig, get_settings
from app.flex import FlexConfig, FlexError, client as flex_client, collector, parse, service
from app.flex.models import FlexNode, FlexSourceState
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
    p = service.nbu_service_state(_row(svcs, 2), NOW, primary=True)          # Q1: a primary has no sample yet
    assert p["level"] is None and "chưa có mẫu primary" in p["text"]
    assert service._nbu_reason(two)["stopped"] == ["nbrmms"]


def test_incomplete_or_odd_answer_is_not_ok():
    assert service.nbu_service_state(_row([{"name": "bpcd", "status": "RUNNING"}]), NOW)["level"] is None
    st = service.nbu_service_state(_row([]), NOW)
    assert st["level"] is None and "vmd" in st["text"]
    full = [{"name": n, "status": "RUNNING"} for n in service.ESSENTIAL_NBU]
    full[0]["status"] = "STARTING"
    assert "trạng thái lạ" in service.nbu_service_state(_row(full), NOW)["text"]
    full[0]["status"] = "RUNNING"
    assert service.nbu_service_state(_row(full), NOW)["level"] == "ok"
    old = service.nbu_service_state(_row(full, read=NOW - dt.timedelta(hours=25)), NOW)
    assert old["level"] == "ok" and old["text"].startswith("Dữ liệu cũ từ ")
    assert service.nbu_service_state(_row(full, read=None), NOW)["level"] is None


def test_error_rules_and_stale():
    doc = _load("nbu_host_services_status21.json")
    assert doc["errorCode"] == 21
    assert service.nbu_service_state(_row(error="socket open failed", streak=0, last_ok=None), NOW)["level"] is None
    assert service.nbu_service_state(_row(error="x", streak=2, last_ok=NOW - dt.timedelta(days=1)), NOW)["level"] == "bad"
    assert service.nbu_service_state(_row(error="x", streak=1, last_ok=NOW), NOW)["level"] is None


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


def _nbu_cfg():
    return NetBackupConfig(key=NBU, name="n", host="nbu.demo.local", port=1556, api_key="", username="", password="", domain_type="NT",
                           domain_name="", verify_ssl=False, api_version="10.0", demo=True)


def _wipe_nbu(db):
    for m in (NbuHostService, BackupJob, BackupPolicySnapshot, BackupStorageSnapshot, BackupTryLog, BackupSyncRun):
        db.query(m).filter(m.nbu_key == NBU).delete()
    db.commit()


def test_demo_sync_two_rounds(db, monkeypatch):
    real, cfg = get_settings(), _nbu_cfg()
    monkeypatch.setattr(service, "get_settings", lambda: SimpleNamespace(flex=real.flex, netbackups=lambda: [cfg]))
    try:
        for _ in range(2):
            nbu_collector.sync_netbackup(db, cfg, real)
        rows = {r.host: r for r in db.query(NbuHostService).filter(NbuHostService.nbu_key == NBU)}
        assert rows["nbu"].bad_streak == 0 and rows["media01"].bad_streak == 0
        s = _src(db)
        assert not any(i["kind"] == "nbuService" for i in s["issues"])           # F7: the demo has no standing crit
        states = s["nodes"][0]["nbuServices"]
        assert {x["host"]: x["level"] for x in states} == {"media01": "ok", "nbu": "ok"}
        assert s["nodes"][0]["applianceServices"]["services"][0]["name"] == "autosupport-client"
    finally:
        _wipe_nbu(db)


def test_host_keep_seven_days_and_incomplete_answer(db, monkeypatch):
    real, cfg = get_settings(), _nbu_cfg()
    monkeypatch.setattr(service, "get_settings", lambda: SimpleNamespace(flex=real.flex, netbackups=lambda: [cfg]))
    try:
        nbu_collector.sync_netbackup(db, cfg, real)
        monkeypatch.setattr(service, "nbu_service_hosts", lambda db_, key: ["nbu"])
        rows = {r.host: r for r in db.query(NbuHostService).filter(NbuHostService.nbu_key == NBU)}
        assert set(rows) == {"nbu", "media01"}
        now = dt.datetime(2026, 12, 15, 3, 0)
        rows["media01"].read_at = now - dt.timedelta(days=1)
        db.commit()
        nbu_collector._sync_host_services(db, cfg, now)
        assert db.query(NbuHostService).filter_by(nbu_key=NBU, host="media01").count() == 1       # F1: gone for 1 day
        db.query(NbuHostService).filter_by(nbu_key=NBU, host="media01").one().read_at = now - dt.timedelta(days=8)
        db.commit()
        nbu_collector._sync_host_services(db, cfg, now)
        assert db.query(NbuHostService).filter_by(nbu_key=NBU, host="media01").count() == 0       # 8 days: removed
        # F2: {"data": {"id": "x"}} is not "all fine"
        row = db.query(NbuHostService).filter_by(nbu_key=NBU, host="nbu").one()
        before = row.last_ok_at
        row.bad_streak = 1
        db.commit()
        monkeypatch.setattr(nbu_collector.demo_generator, "host_services_payload", lambda c, h: {x: {"data": {"id": "x"}} for x in h})
        nbu_collector._sync_host_services(db, cfg, now + dt.timedelta(minutes=5))
        db.refresh(row)
        assert row.last_ok_at == before and row.bad_streak == 0 and row.error is None
        st = service.nbu_service_state(row, now + dt.timedelta(minutes=5))
        assert st["level"] is None and st["text"].startswith("phản hồi thiếu dịch vụ thiết yếu")
    finally:
        _wipe_nbu(db)


def test_collector_error_kinds(db, monkeypatch):
    real, cfg = get_settings(), _nbu_cfg()
    monkeypatch.setattr(service, "get_settings", lambda: SimpleNamespace(flex=real.flex, netbackups=lambda: [cfg]))
    try:
        nbu_collector.sync_netbackup(db, cfg, real)
        monkeypatch.setattr(service, "nbu_service_hosts", lambda db_, key: ["nbu"])
        row = db.query(NbuHostService).filter_by(nbu_key=NBU, host="nbu").one()
        row.uuid, row.bad_streak, row.read_at = "11111111-2222-4333-8444-555555555555", 1, NOW - dt.timedelta(hours=1)
        db.commit()
        live = SimpleNamespace(key=NBU, demo=False)

        def boom(c, hosts):
            raise nbu.NetBackupError("Lỗi 403", status=403)
        monkeypatch.setattr(nbu_collector.nbu_client, "collect_host_services", boom)
        with pytest.raises(nbu.NetBackupError):                                   # F3: ICO's own permission problem changes nothing
            nbu_collector._sync_host_services(db, live, NOW)
        db.refresh(row)
        assert row.read_at == NOW - dt.timedelta(hours=1) and row.bad_streak == 1
        monkeypatch.setattr(nbu_collector.nbu_client, "collect_host_services",
                            lambda c, hosts: {"nbu": {"uuid": None, "services": None, "error": "404", "kind": "unknown"}})
        nbu_collector._sync_host_services(db, live, NOW)
        db.refresh(row)
        assert row.uuid is None and row.bad_streak == 0                           # uuid dropped, streak restarts
        monkeypatch.setattr(nbu_collector.nbu_client, "collect_host_services",
                            lambda c, hosts: {"nbu": {"uuid": None, "services": None, "error": "status 21", "kind": "unreachable"}})
        row.last_ok_at = NOW - dt.timedelta(days=1)
        nbu_collector._sync_host_services(db, live, NOW)
        db.refresh(row)
        assert row.bad_streak == 1
    finally:
        _wipe_nbu(db)


def test_collect_status_handling_and_budget(monkeypatch):
    u1, u2 = "11111111-2222-4333-8444-555555555551", "11111111-2222-4333-8444-555555555552"
    answers = {}

    def get(self, path, params=None, headers=None):
        a = answers[path]
        if isinstance(a, Exception):
            raise a
        return a
    monkeypatch.setattr(nbu.NetBackupClient, "get", get)
    monkeypatch.setattr(nbu.NetBackupClient, "login", lambda self: None)
    monkeypatch.setattr(nbu.NetBackupClient, "logout", lambda self: None)
    cfg = SimpleNamespace(host="x", port=1556, api_key="k", verify_ssl=False, ca_cert="", ca_pem="", timeout=5, api_version="10.0", key="k")
    p1, p2 = f"/admin/hosts/{u1}/services", f"/admin/hosts/{u2}/services"
    ok = _load("nbu_host_services_media.json")
    for status, kind, uuid in ((500, "unreachable", u1), (404, "unknown", None)):
        answers[p1] = nbu.NetBackupError("x", status=status)
        r = nbu.collect_host_services(cfg, {"a": u1})["a"]
        assert (r["kind"], r["uuid"], r["services"]) == (kind, uuid, None)
    for exc in (nbu.NetBackupError("x", status=403), nbu.NetBackupError("x", status=401), nbu.NetBackupError("timeout")):
        answers[p1] = exc
        with pytest.raises(nbu.NetBackupError):
            nbu.collect_host_services(cfg, {"a": u1})
    answers[p1], answers[p2] = ok, ok
    ticks = iter([0, 0, 1000, 1000])                                             # start, host a (in budget), host b (over budget)
    monkeypatch.setattr(nbu, "time", SimpleNamespace(monotonic=lambda: next(ticks)))
    out = nbu.collect_host_services(cfg, {"a": u1, "b": u2})
    assert set(out) == {"a"} and out["a"]["kind"] == "ok"
    monkeypatch.undo()
    # /config/hosts: a CLIENT entry is not a service host
    monkeypatch.setattr(nbu.NetBackupClient, "login", lambda self: None)
    monkeypatch.setattr(nbu.NetBackupClient, "logout", lambda self: None)
    monkeypatch.setattr(nbu.NetBackupClient, "get", lambda self, path, params=None, headers=None: {"hosts": [
        {"hostName": "media01.x", "uuid": u1, "nbuHostType": "CLIENT"}]} if path == "/config/hosts" else ok)
    assert nbu.collect_host_services(cfg, {"media01": None})["media01"]["kind"] == "unknown"


def test_instances_error_keeps_old_and_services_time_is_utc(db):
    cfg = FlexConfig(key=KEY, name="Flex test", host="", demo=True)
    before = db.get(FlexSourceState, KEY).instances_json
    assert before and before != "[]"
    data = collector.read(cfg)
    data["instances"] = None
    collector.store(db, cfg, data, NOW)
    db.commit()
    assert db.get(FlexSourceState, KEY).instances_json == before
    last = json.loads(db.query(FlexNode).filter_by(source_key=KEY).first().services_json)["lastChecked"]
    assert last.endswith("+00:00")                                               # F5: explicit UTC offset, not a naive string
