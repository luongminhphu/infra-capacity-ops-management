"""Zabbix client (read-only whitelist, auth by version, no "extend"), parser, collector (first_seen, empty keeps data), demo."""
import datetime as dt
import json
import os

import pytest

from app.database import Base, SessionLocal, engine
from app.monitoring import MonitoringConfig, MonitoringError, collector, demo_generator, zabbix
from app.monitoring.models import ZbxHost, ZbxSourceState
from app.storage.http import JsonClient

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


def fx(name):
    with open(os.path.join(FIX, name)) as f:
        return json.load(f)


def cfg(**kw):
    return MonitoringConfig(key="zbx-t", name="Zabbix test", host="zbx.test", api_token="SECRET-TOKEN", **kw)


class Fake:
    """Replaces JsonClient._open: records (headers, body) of each request, answers by method."""

    def __init__(self, monkeypatch, version, hosts):
        self.sent, self.version, self.hosts = [], version, hosts
        monkeypatch.setattr(JsonClient, "_open", lambda s, req, path: self._open(req))

    def _open(self, req):
        body = json.loads(req.data)
        self.sent.append(({k.lower(): v for k, v in req.header_items()}, body))
        m, p = body["method"], body["params"]
        if m == "apiinfo.version":
            return {"jsonrpc": "2.0", "result": self.version, "id": 1}, {}
        if p.get("output") == ["hostid"]:
            return {"result": [{"hostid": h["hostid"]} for h in self.hosts][: p.get("limit", 10 ** 9)]}, {}
        return {"result": [h for h in self.hosts if h["hostid"] in p["hostids"]]}, {}


@pytest.mark.parametrize("method", ["host.update", "Host.get", "host.get ", 123, "user.login"])
def test_method_outside_whitelist_never_sent(monkeypatch, method):
    f = Fake(monkeypatch, "7.0.0", [])
    with pytest.raises(MonitoringError):
        zabbix.call(cfg(), method, {})
    assert f.sent == []


def test_params_must_be_dict(monkeypatch):
    f = Fake(monkeypatch, "7.0.0", [])
    with pytest.raises(MonitoringError):
        zabbix.call(cfg(), "host.get", ["x"])
    assert f.sent == []


@pytest.mark.parametrize("version,bearer", [("6.0.30", False), ("6.4.10", True), ("7.0.0alpha1", True), ("7.2.1", True)])
def test_auth_by_version(monkeypatch, version, bearer):
    hosts = fx("zabbix_hosts_70.json")
    f = Fake(monkeypatch, version, hosts)
    data = zabbix.collect(cfg())
    assert len(data["hosts"]) == 1
    first_hdr, first_body = f.sent[0]
    assert first_body["method"] == "apiinfo.version" and "authorization" not in first_hdr and "auth" not in first_body
    for hdr, body in f.sent[1:]:
        assert ("authorization" in hdr and hdr["authorization"] == "Bearer SECRET-TOKEN") == bearer
        assert ("auth" in body) == (not bearer)
        assert "extend" not in json.dumps(body)
    detail = f.sent[-1][1]["params"]
    assert ("selectHostGroups" in detail) == (version >= "6.2") and ("selectGroups" in detail) == (version < "6.2")


def test_old_version_refused(monkeypatch):
    Fake(monkeypatch, "5.0.1", [])
    with pytest.raises(MonitoringError, match="5.4"):
        zabbix.collect(cfg())


def test_jsonrpc_error_hides_token(monkeypatch):
    monkeypatch.setattr(JsonClient, "_open", lambda s, req, path: ({"error": {"message": "Not authorized", "data": "SECRET-TOKEN " + "x" * 400}}, {}))
    with pytest.raises(MonitoringError) as e:
        zabbix.call(cfg(), "apiinfo.version", {})
    assert "SECRET-TOKEN" not in str(e.value) and "Authorization" in str(e.value) and len(str(e.value)) < 500


def test_client_allow_only_post_to_api_path(monkeypatch):
    seen = {}
    monkeypatch.setattr(JsonClient, "_open", lambda s, req, path: seen.update(url=req.full_url, m=req.get_method()) or ({"result": "7.0.0"}, {}))
    zabbix.call(cfg(scheme="http", port=80), "apiinfo.version", {})
    assert seen == {"url": "http://zbx.test:80/api_jsonrpc.php", "m": "POST"}


def test_parse_host_fixture():
    a, b = (zabbix.parse_host(r) for r in fx("zabbix_hosts_60.json"))
    assert a["enabled"] and not a["discovered"] and a["groups"] == ["Linux servers", "Web"] and a["available"] == "ok"
    assert a["serial"] and a["mac"] == "00:50:56:aa:bb:cc"
    assert not b["enabled"] and b["discovered"] and b["maintenance"] and b["available"] == "bad" and b["serial"] is None
    assert b["interfaces"][0]["dns"] == "db-01.corp.local" and not b["interfaces"][0]["useip"]
    assert zabbix.parse_host(fx("zabbix_hosts_70.json")[0])["available"] == "unknown"


@pytest.fixture()
def db():
    Base.metadata.create_all(engine)
    with SessionLocal() as s:
        s.query(ZbxHost).delete()
        s.query(ZbxSourceState).delete()
        s.commit()
        yield s


def test_collector_keeps_first_seen_and_old_data_when_empty(monkeypatch, db):
    f = Fake(monkeypatch, "6.0.1", fx("zabbix_hosts_60.json"))
    c = cfg()
    assert collector.sync(db, c)["hosts"] == 2
    old = dt.datetime(2020, 1, 1)
    db.query(ZbxHost).update({"first_seen": old})
    db.commit()
    collector.sync(db, c)
    assert {h.first_seen for h in db.query(ZbxHost)} == {old}
    assert db.get(ZbxSourceState, "zbx-t").version == "6.0.1" and db.get(ZbxSourceState, "zbx-t").host_count == 2
    f.hosts = []
    with pytest.raises(MonitoringError, match="không thấy host"):
        collector.sync(db, c)
    db.expire_all()
    assert db.query(ZbxHost).count() == 2 and "không thấy host" in db.get(ZbxSourceState, "zbx-t").last_error


def test_test_connection_empty_is_error(monkeypatch):
    Fake(monkeypatch, "7.0.0", [])
    with pytest.raises(MonitoringError, match="không thấy host"):
        zabbix.test(cfg())


def test_demo_cases(monkeypatch, db):
    vms = [{"vm": f"vm-{i:02d}", "ipAddress": f"10.1.0.{i + 2}"} for i in range(20)]
    monkeypatch.setattr(demo_generator, "_demo_vms", lambda: vms)
    c = MonitoringConfig(key="d", name="d", host="d", demo=True)
    hosts = demo_generator.collect(c)["hosts"]
    assert len(hosts) == 18 + 1 + 3                                # 2 of 20 VMs unmonitored + VIP + 3 network devices
    assert sum(not h["enabled"] for h in hosts) == 1 and sum(h["discovered"] and h["name"] != h["host"] for h in hosts) == 1
    assert {"bad", "unknown", "ok"} <= {h["available"] for h in hosts}
    assert [h for h in hosts if h["host"] == "vip-demo"][0]["interfaces"][0]["ip"] == "10.1.0.9"
    collector.sync(db, c)
    assert db.query(ZbxHost).filter_by(source_key="d").count() == 22


# --- Gate 2 fixes (Z-01b) ---
import http.server
import threading


def _server(handler_cls):
    srv = http.server.HTTPServer(("127.0.0.1", 0), handler_cls)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _handler(hits, status=200, location=None):
    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            hits.append(self.path)
            self.send_response(status)
            if location:
                self.send_header("Location", location)
            body = b'{"jsonrpc":"2.0","result":"7.0.0","id":1}'
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    return H


def test_env_proxy_ignored(monkeypatch):
    proxy_hits, target_hits = [], []
    proxy, target = _server(_handler(proxy_hits)), _server(_handler(target_hits))
    try:
        for k in ("no_proxy", "NO_PROXY"):
            monkeypatch.delenv(k, raising=False)
        monkeypatch.setenv("http_proxy", f"http://127.0.0.1:{proxy.server_port}")
        c = MonitoringConfig(key="p", name="p", host="127.0.0.1", port=target.server_port, scheme="http", api_token="T")
        assert zabbix.call(c, "apiinfo.version", {}) == "7.0.0"
        assert target_hits == ["/api_jsonrpc.php"] and proxy_hits == []
    finally:
        proxy.shutdown()
        target.shutdown()


def test_redirect_not_followed(monkeypatch):
    other_hits, hits = [], []
    other = _server(_handler(other_hits))
    srv = _server(_handler(hits, 307, f"http://127.0.0.1:{other.server_port}/x"))
    try:
        c = MonitoringConfig(key="r", name="r", host="127.0.0.1", port=srv.server_port, scheme="http", api_token="T")
        with pytest.raises(Exception, match="chuyển hướng"):
            zabbix.call(c, "apiinfo.version", {})
        assert other_hits == []
    finally:
        other.shutdown()
        srv.shutdown()


def test_client_refuses_other_path_and_method():
    client = JsonClient(cfg(), "https://zbx.test:443", product="Zabbix", allow=lambda m, p: m == "POST" and p == "/api_jsonrpc.php", retries=False, proxy=False)
    for m, p in (("POST", "/other.php"), ("PUT", "/api_jsonrpc.php"), ("DELETE", "/api_jsonrpc.php")):
        with pytest.raises(Exception, match="Chặn"):
            client.request(m, p, body={})


def test_old_version_sends_no_token(monkeypatch):
    f = Fake(monkeypatch, "5.0.1", [])
    with pytest.raises(MonitoringError):
        zabbix.collect(cfg())
    assert len(f.sent) == 1 and f.sent[0][1]["method"] == "apiinfo.version" and "SECRET-TOKEN" not in json.dumps(f.sent)


def test_62_uses_auth_field_and_hostgroups(monkeypatch):
    f = Fake(monkeypatch, "6.2.0", fx("zabbix_hosts_70.json"))
    zabbix.collect(cfg())
    hdr, body = f.sent[-1]
    assert body["auth"] == "SECRET-TOKEN" and "authorization" not in hdr and "selectHostGroups" in body["params"]


def test_empty_detail_batches_is_error(monkeypatch):
    f = Fake(monkeypatch, "7.0.0", fx("zabbix_hosts_70.json"))
    monkeypatch.setattr(f, "_open", lambda req: ({"jsonrpc": "2.0", "result": "7.0.0"}, {}) if json.loads(req.data)["method"] == "apiinfo.version"
                        else ({"result": [{"hostid": "1"}] if json.loads(req.data)["params"].get("output") == ["hostid"] else []}, {}))
    with pytest.raises(MonitoringError, match="chi tiết"):
        zabbix.collect(cfg())


def test_odd_data_skipped_or_rejected(monkeypatch):
    good = fx("zabbix_hosts_70.json")[0]
    f = Fake(monkeypatch, "7.0.0", [good, "str", None, 5, {"host": "no-id"}, {**good, "hostid": "77", "interfaces": ["x", None]}])
    monkeypatch.setattr(f, "_open", lambda req: ({"result": "7.0.0"}, {}) if json.loads(req.data)["method"] == "apiinfo.version" else
                        ({"result": f.hosts if json.loads(req.data)["params"].get("output") != ["hostid"] else [{"hostid": h["hostid"]} for h in f.hosts if isinstance(h, dict) and "hostid" in h]}, {}))
    assert {h["hostid"] for h in zabbix.collect(cfg())["hosts"]} == {good["hostid"], "77"}
    for bad in ({"a": 1}, "oops", 5):
        f2 = Fake(monkeypatch, "7.0.0", [])
        monkeypatch.setattr(f2, "_open", lambda req, bad=bad: ({"result": "7.0.0"}, {}) if json.loads(req.data)["method"] == "apiinfo.version" else ({"result": bad}, {}))
        with pytest.raises(MonitoringError, match="không đúng dạng"):
            zabbix.collect(cfg())


def test_token_whitespace_and_control_chars(monkeypatch):
    f = Fake(monkeypatch, "7.0.0", fx("zabbix_hosts_70.json"))
    zabbix.collect(MonitoringConfig(key="t", name="t", host="zbx.test", api_token="  TOK\n "))
    assert f.sent[-1][0]["authorization"] == "Bearer TOK"
    f.sent.clear()
    with pytest.raises(MonitoringError, match="điều khiển"):
        zabbix.call(MonitoringConfig(key="t", name="t", host="zbx.test", api_token="TO\nK"), "apiinfo.version", {})
    assert f.sent == []


def test_demo_vip_and_serial(monkeypatch):
    vms = [{"vm": f"vm-{i:02d}", "ipAddress": f"10.1.0.{i + 2}"} for i in range(20)]
    monkeypatch.setattr(demo_generator, "_demo_vms", lambda: vms)
    hosts = demo_generator.collect(MonitoringConfig(key="d", name="d", host="d", demo=True))["hosts"]
    monitored = {h["interfaces"][0]["ip"] for h in hosts if h["host"] != "vip-demo"}
    vip_ip = [h for h in hosts if h["host"] == "vip-demo"][0]["interfaces"][0]["ip"]
    assert vip_ip == "10.1.0.9" and vip_ip not in monitored          # VM index 7 is the unmonitored one
    assert sum(bool(h["serial"] and h["mac"]) for h in hosts) == 1
