"""Flex Appliance (N0b-1a): read-only whitelist, parsers, per-node store, demo."""
import base64
import datetime as dt
import json
import pathlib

import pytest

from app.database import SessionLocal, engine
from app.models import Base
from app.flex import FlexConfig, FlexError, client, collector, demo_generator
from app.flex.models import FlexComponent, FlexNode, FlexSourceState
from app.flex.parse import parse_hardware, parse_instance, parse_node, parse_storage
from app.storage.http import JsonClient

FX = pathlib.Path(__file__).parent / "fixtures"
ALL = json.loads((FX / "flex_hardware_all.json").read_text())
FAULTS = json.loads((FX / "flex_hardware_faults.json").read_text())
NODES = json.loads((FX / "flex_nodes.json").read_text())
CFG = FlexConfig(key="flex-t", name="Flex test", host="flex.test", token="tok-abc")
NOW = dt.datetime(2026, 12, 1, 8, 0)


class Sent(list):
    pass


@pytest.fixture
def sent(monkeypatch):
    s = Sent()
    seen = {}

    def fake(self, method, path, params=None, headers=None, body=None):
        if method != "GET" and not self.allow(method, path.split("?")[0]):
            raise FlexError("blocked")
        s.append((method, path, params, dict(self.headers)))
        return seen.get((path, tuple(sorted((params or {}).items()))), {}), {}
    monkeypatch.setattr(JsonClient, "request", fake)
    s.seen = seen
    return s


@pytest.mark.parametrize("path,params", [
    ("/v1/login", None), ("/v1/tokens/metrics", None), ("/v1/nodes/a%2Fb", None), ("/v1/nodes/a/b", None),
    ("/v1/nodes/n1/health/hardware", {"live": "1"}), ("/v1/nodes/n1/health/hardware", {"include": "foo"}),
    ("/v3/storage", {"include": "luns"}), ("/v1/nodes", {"x": "1"}), ("/v1/nodes/n1/health/services", {"live": "true"})])
def test_whitelist_refuses_without_sending(sent, path, params):
    with pytest.raises(FlexError):
        client.FlexClient(CFG).get(path, params)
    assert sent == []


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE"])
def test_non_get_refused(sent, method):
    with pytest.raises(FlexError):
        client.FlexClient(CFG).http.request(method, "/v1/nodes")
    assert sent == []


def test_header_and_proxy(sent):
    c = client.FlexClient(CFG)
    c.get("/v1/nodes/flex-n1/health/hardware", {"include": "all"})
    assert sent[0][3]["X-Auth-Token"] == "tok-abc"
    assert not any(type(h).__name__ == "ProxyHandler" for h in c.http.opener.handlers)  # env proxy ignored


def _jwt(exp):
    seg = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()  # noqa: E731
    return f"{seg({'alg': 'none'})}.{seg({'exp': exp})}.sig"


def test_token_expiry():
    assert client.token_expires_at(_jwt(1767225600)) == dt.datetime(2026, 1, 1)
    assert client.token_expires_at("not-a-jwt") is None


def test_parse_hardware():
    hw = parse_hardware(ALL, FAULTS)
    rows = {(r["enclosureKind"], r["type"], r["id"]): r for r in hw["components"]}
    assert len(hw["components"]) == 10
    assert rows[("appliance", "Power", "Power Supply 2")]["level"] == "crit"
    assert rows[("appliance", "Disk", "Disk 7")]["level"] == "bad"
    assert rows[("appliance", "Disk", "Disk 8")]["level"] == "ok" and rows[("appliance", "Disk", "Disk 8")]["state"] == "Optimal"
    no_props = rows[("appliance", "Disk", "Disk 9")]
    assert no_props["state"] is None and no_props["level"] == "ok" and no_props["props"] == {}
    assert rows[("appliance", "Disk", "Disk 7")]["props"] == {"Slot": "7"}
    assert hw["lastCached"] == dt.datetime(2026, 1, 1)
    assert all(r["level"] is None for r in parse_hardware(ALL, None)["components"])
    assert parse_hardware({}, {})["lastCached"] is None


def test_props_capped():
    doc = {"appliance": [{"id": "a", "types": [{"type": "Disk", "components": [
        {"id": "d", "properties": {"State": "OK", **{f"k{i}": "v" * 300 for i in range(40)}}}]}]}]}
    p = parse_hardware(doc, {})["components"][0]["props"]
    assert len(p) == 32 and len(p["k0"]) == 255


def test_parse_node_storage_instance():
    n = parse_node(NODES[0])
    assert (n["name"], n["serial"], n["ipmiIp"], n["ip"], n["firmware"]) == ("flex-n1", "SN1", "10.0.0.5", "10.0.0.4", None)
    assert parse_node({})["name"] is None
    assert client._items({"data": NODES}) == NODES and client._items({"items": NODES}) == NODES and client._items(NODES) == NODES
    s = parse_storage({"capacity": 10, "allocated": 4, "enclosures": [{"id": "1", "capacity": 5, "primary": True}]})
    assert s["capacity"] == 10 and s["available"] is None and s["enclosures"][0]["primary"] is True
    i = parse_instance({"id": "i", "application-name": "USSEngine", "display-version": "11", "version": "", "tenant-x": "secret",
                        "current-state": 0, "immutable-storage": True, "networks": [{"nic": "e", "ipaddress": "10.0.0.9"}],
                        "state": [{"node": "n1", "status": "ONLINE", "message": "Running"}],
                        "volumes": [{"id": "logs", "type": "log", "mnt_pnt": "/mnt/nblogs", "size": 262144000}]})
    assert i["application"] == "USSEngine" and i["version"] == "11" and i["nodes"] == ["n1"] and i["ips"] == ["10.0.0.9"]
    assert i["states"] == [{"node": "n1", "status": "ONLINE", "message": "Running"}] and i["immutable"] is True
    assert i["volumes"][0]["mount"] == "/mnt/nblogs" and i["volumes"][0]["sizeBytes"] == 268435456000 and "tenant-x" not in str(i)
    neg = parse_storage({"capacity": 82, "available": -517, "enclosures": [{"id": "a", "luns": [{"id": "l"}]}]})
    assert neg["available"] == -517 and neg["enclosures"][0] == {"id": "a", "capacity": None, "internal": False,
                                                                 "primary": None, "luns": 1}


def _wire(sent, hw=None):
    k = lambda p, q=None: (p, tuple(sorted((q or {}).items())))  # noqa: E731
    sent.seen[k("/v1/nodes")] = NODES
    sent.seen[k("/v3/storage", {"include": "enclosures"})] = {"capacity": 100}
    sent.seen[k("/v3/instances")] = []
    return k


def test_collect_ok_and_node_error_isolated(sent, monkeypatch):
    k = _wire(sent)
    sent.seen[k("/v1/nodes/flex-n1/health/hardware")] = FAULTS
    sent.seen[k("/v1/nodes/flex-n1/health/hardware", {"include": "all"})] = ALL
    real = JsonClient.request

    def boom(self, method, path, params=None, **kw):
        if "flex-n2" in path:
            raise FlexError("Lỗi API 500", status=500)
        return real(self, method, path, params, **kw)
    monkeypatch.setattr(JsonClient, "request", boom)
    d = client.collect(CFG)
    n1, n2 = d["nodes"]
    assert n1["hardware"] == ALL and n1["faults"] == FAULTS and n1["error"] is None
    assert n2["hardware"] is None and "500" in n2["error"]
    assert d["storage"]["capacity"] == 100 and d["tokenExpiresAt"] is None


@pytest.mark.parametrize("status,word", [(404, "5.0"), (403, "quyền")])
def test_collect_hardware_status(sent, monkeypatch, status, word):
    _wire(sent)
    real = JsonClient.request

    def f(self, method, path, params=None, **kw):
        if "health/hardware" in path:
            raise FlexError("x", status=status)
        return real(self, method, path, params, **kw)
    monkeypatch.setattr(JsonClient, "request", f)
    d = client.collect(CFG)
    assert len(d["nodes"]) == 2 and d["nodes"][0]["hardware"] is None and word in d["nodes"][0]["note"]
    assert d["nodes"][0]["error"] is None


GATHERING = json.loads((FX / "flex_hardware_gathering.json").read_text())


def test_hardware_error_body_2xx_and_http_error(sent, monkeypatch):
    k = _wire(sent)
    sent.seen[k("/v1/nodes/flex-n1/health/hardware")] = GATHERING
    sent.seen[k("/v1/nodes/flex-n1/health/hardware", {"include": "all"})] = GATHERING
    sent.seen[k("/v1/nodes/flex-n2/health/hardware")] = GATHERING
    sent.seen[k("/v1/nodes/flex-n2/health/hardware", {"include": "all"})] = GATHERING
    d = client.collect(CFG)
    for n in d["nodes"]:
        assert n["hardware"] is None and n["faults"] is None and n["error"] is None
        assert n["hwErrorCode"] == "V-476-0-30002" and "gathering data" in n["hwErrorMessage"]
        assert "support" not in n["hwErrorMessage"] and n["hwLastFailed"] == dt.datetime(2026, 1, 1)
        assert n["lastResponded"] == dt.datetime(2026, 1, 1, 1)
    real = JsonClient.request

    def http_err(self, method, path, params=None, **kw):
        if "health/hardware" in path:
            raise FlexError("x", status=503, detail=json.dumps(GATHERING))
        return real(self, method, path, params, **kw)
    monkeypatch.setattr(JsonClient, "request", http_err)
    n = client.collect(CFG)["nodes"][0]
    assert n["hwErrorCode"] == "V-476-0-30002" and n["error"] is None


def test_store_hardware_error_keeps_components():
    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        collector.store(db, CFG, _data(("g1",)), NOW)
        db.commit()
        err = _data(("g1",), hw=None, faults=None)
        err["nodes"][0].update(hwErrorCode="E1", hwErrorMessage="gathering", hwLastFailed=NOW, lastResponded=NOW)
        collector.store(db, CFG, err, NOW + dt.timedelta(hours=1))
        db.commit()
        row = db.query(FlexNode).filter_by(source_key=CFG.key, name="g1").one()
        assert (row.hw_error_code, row.hw_last_failed, row.last_responded) == ("E1", NOW, NOW)
        assert db.query(FlexComponent).filter_by(source_key=CFG.key, node="g1").count() == 10
        collector.store(db, CFG, _data(("g1",)), NOW + dt.timedelta(hours=2))
        db.commit()
        db.refresh(row)
        assert row.hw_error_code is None
    finally:
        db.close()


def _data(names=("n1",), hw=ALL, faults=FAULTS, error=None):
    return {"nodes": [{"name": n, "hardware": hw, "faults": faults, "error": error, "note": None} for n in names],
            "storage": {}, "instances": [], "note": None, "tokenExpiresAt": None}


def _comp_rows(db, node="n1"):
    return {(c.type, c.comp_id): c for c in db.query(FlexComponent).filter_by(source_key=CFG.key, node=node)}


def test_store_state_since_node_error_and_removal():
    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        collector.store(db, CFG, _data(("n1", "n2")), NOW)
        db.commit()
        t2 = NOW + dt.timedelta(hours=1)
        collector.store(db, CFG, _data(("n1", "n2")), t2)
        db.commit()
        rows = _comp_rows(db)
        assert db.query(FlexComponent).filter_by(source_key=CFG.key, node="n1").count() == 10 and rows[("Power", "Power Supply 2")].state_since is None
        # level change -> state_since moves
        collector.store(db, CFG, _data(("n1", "n2"), faults={"appliance": [], "rbods": []}), t2 + dt.timedelta(hours=1))
        db.commit()
        assert _comp_rows(db)[("Power", "Power Supply 2")].level == "ok"
        assert _comp_rows(db)[("Power", "Power Supply 2")].state_since == t2 + dt.timedelta(hours=1)
        # node error keeps old components; n2 disappears
        d = _data(("n1",), hw=None, faults=None, error="boom")
        collector.store(db, CFG, d, t2 + dt.timedelta(hours=2))
        db.commit()
        assert db.query(FlexComponent).filter_by(source_key=CFG.key, node="n1").count() == 10
        assert db.query(FlexNode).filter_by(source_key=CFG.key, name="n1").one().error == "boom"
        assert db.query(FlexNode).filter_by(source_key=CFG.key, name="n2").count() == 0
        assert _comp_rows(db, "n2") == {}
        assert db.get(FlexSourceState, CFG.key).last_ok_at is not None
    finally:
        db.close()


def test_demo_store_and_sync():
    Base.metadata.create_all(engine)
    cfg = FlexConfig(key="flex-demo", name="Demo", host="demo", demo=True)
    d = demo_generator.collect(cfg)
    hw = parse_hardware(d["nodes"][0]["hardware"], d["nodes"][0]["faults"])
    by = {(r["enclosureKind"], r["type"], r["id"]): r["level"] for r in hw["components"]}
    assert by[("appliance", "Power", "Power Supply 2")] == "crit" and by[("appliance", "Disk", "Disk 7")] == "bad"
    assert len(hw["components"]) == 6 + 2 + 12 + 4 + 3 + 24
    assert sum(1 for v in by.values() if v != "ok") == 2
    assert d["tokenExpiresAt"] is None and d["storage"]["allocated"] == 620 * 10 ** 12
    assert {i["application"] for i in d["instances"]} == {"NetBackupMaster", "NetBackupMedia", "USSEngine"}
    db = SessionLocal()
    try:
        assert collector.sync(db, cfg)["nodes"] == 1
        assert db.get(FlexSourceState, "flex-demo").last_error is None
    finally:
        db.close()


# ---- Gate 2 fixes (N0b-1b section 0) ----
def test_fault_row_missing_from_grid_becomes_its_own_row():
    doc = {"appliance": [{"id": "appliance", "types": [{"type": "Power", "components": [
        {"id": "PSU 9", "properties": {"State": "Failed"}}, {"id": "PSU 8", "properties": {"State": "Degraded"}}]}]}]}
    hw = parse_hardware({"appliance": [], "rbods": []}, doc)
    assert {(r["id"], r["level"]) for r in hw["components"]} == {("PSU 9", "crit"), ("PSU 8", "bad")}


@pytest.mark.parametrize("doc", [None, [], "x", {}, {"hostname": "n1", "last-cached": 1}])
def test_unreadable_grid_keeps_components_and_notes(doc):
    assert parse_hardware(doc, {})["components"] is None
    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        collector.store(db, CFG, _data(("u1",)), NOW)
        db.commit()
        collector.store(db, CFG, _data(("u1",), hw=doc if doc is not None else "x"), NOW + dt.timedelta(hours=1))
        db.commit()
        assert db.query(FlexComponent).filter_by(source_key=CFG.key, node="u1").count() == 10
        assert "không đọc được" in db.query(FlexNode).filter_by(source_key=CFG.key, name="u1").one().note
    finally:
        db.close()


def test_zero_nodes_is_an_error(sent):
    sent.seen[("/v1/nodes", ())] = []
    with pytest.raises(FlexError, match="0 node"):
        client.collect(CFG)


def test_parser_strings_fit_their_columns():
    big = "x" * 300
    n = parse_node({"name": big, "serial-number": big, "version": big, "firmware-version": big,
                    "bios-version": big, "ipaddress": big, "ipmi": {"ip-addresses": [big]}})
    cols = {"name": FlexNode.name, "serial": FlexNode.serial, "version": FlexNode.version,
            "firmware": FlexNode.firmware, "bios": FlexNode.bios, "ip": FlexNode.ip, "ipmiIp": FlexNode.ipmi_ip}
    assert all(0 < len(n[k]) <= c.type.length for k, c in cols.items())
    doc = {"appliance": [{"id": big, "types": [{"type": big, "components": [
        {"id": big, "properties": {"State": big, "Status": big}}]}]}]}
    r = parse_hardware(doc, {})["components"][0]
    ccols = {"enclosureId": FlexComponent.enclosure_id, "type": FlexComponent.type,
             "id": FlexComponent.comp_id, "state": FlexComponent.state, "status": FlexComponent.status}
    assert all(0 < len(r[k]) <= c.type.length for k, c in ccols.items())
    from app.flex.parse import hardware_error
    assert len(hardware_error({"errorCode": big})["hwErrorCode"]) <= FlexNode.hw_error_code.type.length


def test_403_with_error_body_is_no_permission(sent, monkeypatch):
    _wire(sent)
    real = JsonClient.request

    def f(self, method, path, params=None, **kw):
        if "health/hardware" in path:
            raise FlexError("x", status=403, detail=json.dumps(GATHERING))
        return real(self, method, path, params, **kw)
    monkeypatch.setattr(JsonClient, "request", f)
    n = client.collect(CFG)["nodes"][0]
    assert n["note"] == client.NO_PERMISSION_NOTE and n["error"] is None and "hwErrorCode" not in n


def test_storage_failure_keeps_old_capacity(sent, monkeypatch):
    _wire(sent)
    real = JsonClient.request

    def f(self, method, path, params=None, **kw):
        if path == "/v3/storage":
            raise FlexError("x", status=500)
        return real(self, method, path, params, **kw)
    monkeypatch.setattr(JsonClient, "request", f)
    d = client.collect(CFG)
    assert d["storage"] is None and "dung lượng" in d["note"]
    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        ok = _data(("s1",))
        ok["storage"] = {"capacity": 7}
        collector.store(db, CFG, ok, NOW)
        db.commit()
        d["nodes"] = ok["nodes"]
        collector.store(db, CFG, d, NOW + dt.timedelta(hours=1))
        db.commit()
        assert json.loads(db.get(FlexSourceState, CFG.key).storage_json) == {"capacity": 7}
    finally:
        db.close()


@pytest.mark.parametrize("path", ["/v1/nodes/../health/hardware", "/v1/nodes/./health/hardware", "/v1/nodes/.../health/hardware",
                                  "/v1/nodes/a..b"])
def test_dotted_node_names_refused(sent, path):
    with pytest.raises(FlexError):
        client.FlexClient(CFG).get(path)
    assert sent == []


def test_nul_and_millisecond_timestamps():
    assert parse_node({"name": "a\x00b"})["name"] == "ab"
    assert parse_hardware(ALL, None)["lastCached"] == dt.datetime(2026, 1, 1)
    assert parse_hardware({"appliance": [], "last-cached": 1767225600000}, None)["lastCached"] == dt.datetime(2026, 1, 1)


def test_state_since_unknown_for_first_seen_failures_and_kept_between_failing_levels():
    from app.flex.collector import _since
    t = NOW
    assert _since(None, "crit", t) is None and _since(None, "ok", t) == t
    assert _since(("ok", t), "bad", t + dt.timedelta(hours=1)) == t + dt.timedelta(hours=1)
    assert _since(("bad", t), "crit", t + dt.timedelta(hours=1)) == t and _since(("crit", None), "bad", t) is None


def test_failed_disk_of_a_returning_node_stays_unknown_and_is_current_only():
    from app.backup import diagnose
    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        for nodes, hours in ((("r1",), 0), ((), 1), (("r1",), 2)):
            collector.store(db, CFG, _data(nodes), NOW + dt.timedelta(hours=hours))
            db.commit()
        disk = _comp_rows(db, "r1")[("Disk", "Disk 7")]
        assert disk.state_since is None
        ev = diagnose._flex_evidence("storage", "n", [{"mediaServer": "m1", "endTime": NOW}], NOW, dt.timedelta(hours=2), [
            {"nbuKey": "n", "mediaHosts": {"m1"}, "node": "r1", "lastCached": None, "hwError": None,
             "components": [{"type": disk.type, "id": disk.comp_id, "state": disk.state, "level": disk.level, "since": disk.state_since}]}], False)
        assert [(e["confidence"], "không rõ thời điểm" in e["text"]) for e in ev] == [("current_only", True)]
    finally:
        db.close()


def test_token_never_reaches_stored_error_or_note(sent, monkeypatch):
    _wire(sent)
    real = JsonClient.request

    def leak(self, method, path, params=None, **kw):
        if "flex-n2" in path:
            raise FlexError("401 với tok-abc", status=500, detail="body tok-abc")
        if path == "/v3/instances":
            raise FlexError("tok-abc bị từ chối")
        return real(self, method, path, params, **kw)
    monkeypatch.setattr(JsonClient, "request", leak)
    d = client.collect(CFG)
    assert "tok-abc" not in str(d["nodes"][1]["error"]) and "***" in d["nodes"][1]["error"]
    assert "tok-abc" not in d["note"] and "***" in d["note"]


def test_connection_test_text_and_masking(sent, monkeypatch):
    _wire(sent)
    assert client.test(CFG).startswith("Kết nối tốt — Flex") and "2 node" in client.test(CFG)
    monkeypatch.setattr(JsonClient, "request", lambda self, *a, **k: (_ for _ in ()).throw(FlexError("sai tok-abc")))
    with pytest.raises(FlexError) as e:
        client.test(CFG)
    assert "tok-abc" not in str(e.value)


def test_token_expires_at_not_a_jwt():
    assert client.token_expires_at("khong-phai-jwt") is None and client.token_expires_at("") is None


def test_auth_error_names_expired_token_and_flex_message():
    now = dt.datetime(2026, 12, 11, 3)
    msg = client.auth_error(403, "/v1/nodes", json.dumps({"message": "Access denied"}), dt.datetime(2026, 12, 10, 1), now)
    assert "/v1/nodes (403)" in msg and "hết hạn lúc 08:00 10/12/2026" in msg and "“Access denied”" in msg
    msg = client.auth_error(401, "/v1/nodes", "<html>", dt.datetime(2027, 1, 1), now)
    assert "thu hồi" in msg and "Flex:" not in msg
    assert client.auth_error(500, "/v1/nodes", None, None, now) is None


def test_403_on_nodes_raises_flex_text(sent, monkeypatch):
    def f(self, method, path, params=None, **kw):
        raise FlexError("Tài khoản không có quyền đọc /v1/nodes (403)", status=403, detail='{"message":"tok-abc denied"}')
    monkeypatch.setattr(JsonClient, "request", f)
    with pytest.raises(FlexError) as e:
        client.collect(CFG)
    assert "Flex từ chối token" in str(e.value) and e.value.status == 403 and "tok-abc" not in str(e.value)
