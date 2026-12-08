"""Đợt E7: Sophos Central read-only client (token POST only, no token to a foreign host, secret never in logs / errors),
parsers, collector (first_seen kept, alerts once), endpoint ↔ VM matching, rules P01–P05, source settings."""
import datetime as dt
import io
import logging
import urllib.error
from types import SimpleNamespace as NS

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.correlation import index, rules
from app.database import Base
from app.endpoint import EndpointConfig, EndpointError, collector, sophos
from app.endpoint.models import EpAlert, EpEndpoint

SECRET = "s3cr3t-client-secret-value"
NOW = dt.datetime(2026, 11, 27, 8, 0)
DAY = dt.timedelta(days=1)


def cfg():
    return EndpointConfig(key="sophos1", name="Sophos", username="client-id", password=SECRET)


def test_only_the_token_request_may_write():
    assert sophos.allow("POST", sophos.TOKEN_URL)
    assert not sophos.allow("POST", "https://api-eu02.central.sophos.com/endpoint/v1/endpoints/x/isolation")
    assert not sophos.allow("PUT", "https://api-eu02.central.sophos.com/endpoint/v1/endpoints/x/tamper-protection")
    c = sophos.Client(cfg())
    with pytest.raises(EndpointError, match="chỉ đọc"):
        c.http.request("POST", "https://api-eu02.central.sophos.com/common/v1/alerts/1/actions")


def test_region_must_be_a_sophos_host():
    assert sophos.region_ok("https://api-eu02.central.sophos.com") and sophos.region_ok("https://api-us01.central.sophos.com/")
    for bad in ("https://evil.example.com", "http://api-eu02.central.sophos.com", "https://api-eu02.central.sophos.com.evil.io",
                "https://api.central.sophos.com.attacker", None):
        assert not sophos.region_ok(bad), bad


def test_tenant_with_foreign_region_stops_before_any_call(monkeypatch):
    c = sophos.Client(cfg())
    calls = []

    def fake_get(url, params=None, headers=None):
        calls.append(url)
        return {"id": "t1", "idType": "tenant", "apiHosts": {"dataRegion": "https://evil.example.com"}}
    monkeypatch.setattr(c, "get", fake_get)
    with pytest.raises(EndpointError, match="vùng dữ liệu không hợp lệ"):
        c.tenants()
    assert calls == ["https://api.central.sophos.com/whoami/v1"]


def test_pages_follow_next_key(monkeypatch):
    c = sophos.Client(cfg())
    pages = {None: {"items": [{"id": "a"}], "pages": {"nextKey": "k2"}}, "k2": {"items": [{"id": "b"}], "pages": {}}}
    seen = []

    def fake_get(url, params=None, headers=None):
        seen.append((params.get("pageFromKey"), headers))
        return pages[params.get("pageFromKey")]
    monkeypatch.setattr(c, "get", fake_get)
    assert [e["id"] for e in c.endpoints("t1", "https://api-eu02.central.sophos.com")] == ["a", "b"]
    assert seen == [(None, {"X-Tenant-ID": "t1"}), ("k2", {"X-Tenant-ID": "t1"})]


def test_rejected_credentials_never_echo_the_secret(monkeypatch, caplog):
    c = sophos.Client(cfg())

    def refuse(req, timeout=None):
        assert SECRET in req.data.decode()                 # sent once, to id.sophos.com only
        assert req.full_url == sophos.TOKEN_URL
        raise urllib.error.HTTPError(req.full_url, 401, "unauthorized", {}, io.BytesIO(b"{}"))
    monkeypatch.setattr(c.http.opener, "open", refuse)
    caplog.set_level(logging.DEBUG)
    with pytest.raises(EndpointError) as err:
        c.login()
    assert SECRET not in str(err.value) and SECRET not in caplog.text
    assert "Client ID / Client Secret" in str(err.value)


def test_parsers():
    e = sophos.parse_endpoint({"id": "e1", "type": "server", "hostname": "APP01", "health": {"overall": "suspicious",
                               "services": {"status": "bad"}, "threats": {"status": "good"}},
                               "tamperProtectionEnabled": False, "os": {"name": "Windows Server 2022", "platform": "windows"},
                               "assignedProducts": [{"code": "endpointProtection", "version": "2024.3.1"}],
                               "ipv4Addresses": ["10.1.2.3", "169.254.1.1"], "macAddresses": ["00-50-56-AA-00-01"],
                               "lastSeenAt": "2026-11-27T07:00:00.000Z"}, "t1")
    assert (e["health"], e["tamper"], e["agentVersion"], e["ips"], e["macs"], e["lastSeenAt"]) == (
        "suspicious", False, "2024.3.1", ["10.1.2.3"], ["00:50:56:aa:00:01"], "2026-11-27T07:00:00")
    a = sophos.parse_alert({"id": "x1", "severity": "HIGH", "raisedAt": "2026-11-27T01:02:03Z", "description": "Malware",
                            "managedAgent": {"id": "e1", "name": "APP01"}})
    assert (a["severity"], a["raisedAt"], a["endpointId"]) == ("high", "2026-11-27T01:02:03", "e1")
    assert sophos.parse_alert({"id": "x2", "severity": "info", "raisedAt": "2026-11-27T01:02:03Z"}) is None


@pytest.fixture()
def db(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 'ep.db'}")
    Base.metadata.create_all(eng)
    s = sessionmaker(bind=eng)()
    yield s
    s.close()
    eng.dispose()


def test_store_keeps_first_seen_and_reads_alerts_once(db):
    data = {"tenants": 1, "endpoints": [{"endpointId": "e1", "hostname": "app01", "health": "good", "ips": ["10.1.2.3"],
                                         "macs": ["00:50:56:aa:00:01"]}],
            "alerts": [{"alertId": "a1", "raisedAt": "2026-11-27T01:00:00", "severity": "high", "endpointId": "e1"}]}
    collector.store(db, cfg(), data, NOW)
    db.commit()
    row = collector.store(db, cfg(), data, NOW + DAY)
    db.commit()
    assert db.query(EpEndpoint).one().first_seen == NOW
    assert db.query(EpAlert).count() == 1 and row.alert_cursor == dt.datetime(2026, 11, 27, 1, 0)
    from app.correlation.models import NetIface
    assert sorted((n.ip or "", n.mac or "") for n in db.query(NetIface).filter_by(source_kind="sophos")) == [
        ("", "00:50:56:aa:00:01"), ("10.1.2.3", "")]


def test_demo_has_every_case():
    vms = [{"vm": f"app-{i:02d}", "isPoweredOn": True, "guestHostname": f"APP-{i:02d}", "guestId": "windows2019srv_64Guest",
            "nics": [{"mac": f"00:50:56:00:00:{i:02x}", "ips": [f"10.0.0.{i}"]}]} for i in range(20)]
    d = __import__("app.endpoint.demo_generator", fromlist=["collect"]).collect(cfg(), vms=vms)
    eps = d["endpoints"]
    assert len(eps) == 18 + 1 + 1 + 3                          # every 10th VM without agent (P01) + one orphan (P05) + one twin agent + 3 computers
    assert [e["health"] for e in eps].count("bad") == 2 and [e["tamper"] for e in eps].count(False) == 1
    assert len(d["alerts"]) == 3


def ep(eid, host="app01", health="good", tamper=True, last=NOW, first=NOW - 60 * DAY, typ="server"):
    return NS(endpoint_id=eid, hostname=host, health=health, health_services="good", health_threats="good", tamper_protection=tamper,
              last_seen_at=last, first_seen=first, type=typ)


def ctx(**kw):
    c = index.Ctx(now=NOW)
    c.configured = {"virtualization": ["vc1"], "endpoint": ["sophos1"]}
    c.fam_ok = {"virtualization": True, "endpoint": True}
    for k, v in kw.items():
        setattr(c, k, v)
    return c


def run(rid, c, **params):
    return rules.RULES[rid].fn(c, {**rules.RULES[rid].params, **params})


def test_p01_reports_the_missing_sophos_cells_crit_for_critical_system():
    vms = [{"vm": "app01", "instanceUuid": "U1", "isPoweredOn": True, "guestFullName": "Microsoft Windows Server 2022", "ipAddress": "10.0.0.1"},
           {"vm": "db01", "instanceUuid": "U2", "isPoweredOn": True, "guestFullName": "Red Hat Enterprise Linux 9"}]
    cis = {1: {"name": "app01"}, 2: {"name": "db01"}}
    c = ctx(vms=vms, cis=cis, uuid_ci={"u1": 1, "u2": 2}, sophos_missing={1},         # which VMs are missing = compliance.sophos_missing
            systems={1: {"code": "SYS-0001", "name": "Core", "criticality": 1, "hasOwner": True}})
    got = run("P01", c)
    assert [(f.ci_id, f.level) for f in got] == [(1, "crit")] and "app01 (10.0.0.1)" in got[0].title
    assert run("P01", ctx(sophos_missing={2}, vms=vms, cis=cis, uuid_ci={"u1": 1, "u2": 2}))[0].level == "bad"
    assert run("P01", ctx(sophos_missing={7}, cis={7: {"name": "gone"}}))[0].title.startswith("VM gone (không có IP)")
    assert run("P01", ctx(sophos_missing=None)) is None                                # not loaded: paused, findings kept
    assert run("P01", ctx(sophos_missing={1}, configured={"virtualization": ["vc1"]})) == []   # no Sophos source


def test_p02_to_p05():
    c = ctx(endpoints=[ep("e1", health="bad"), ep("e2", health="suspicious"), ep("e3", tamper=False),
                       ep("e4", last=NOW - 8 * DAY), ep("e5", last=NOW - 6 * DAY), ep("e6", first=NOW - 31 * DAY),
                       ep("e7", first=NOW - 29 * DAY)],
            endpoint_ci={"e1": 1, "e2": 2, "e3": 3, "e4": 4, "e5": 5}, cis={i: {"attrs": {"powerOn": True}} for i in range(1, 6)})
    assert [(f.subject, f.level) for f in run("P02", c)] == [("e1", "bad"), ("e2", "warn")]
    assert [f.subject for f in run("P03", c)] == ["e3"]
    assert [f.subject for f in run("P04", c)] == ["e4"]
    assert [f.subject for f in run("P05", c)] == ["e6"]                       # e7 only 29 days: not yet


def test_builder_matches_by_mac_then_refuses_ambiguous_names(db, monkeypatch):
    from app.cmdb.builder import Graph, _endpoint, _vm_inputs
    from app.correlation.models import NetIface
    monkeypatch.setattr("app.cmdb.builder.get_settings", lambda: NS(endpoint=lambda: [NS(key="sophos1")]))
    vms = [{"vm": "app01", "vcenterKey": "vc1", "instanceUuid": "U1"}, {"vm": "app01", "vcenterKey": "vc2", "instanceUuid": "U2"}]
    g = Graph()
    vm_ci = {("vc1", "app01"): g.ci("vm", "vcenter", "u1", "app01"), ("vc2", "app01"): g.ci("vm", "vcenter", "u2", "app01")}
    db.add_all([EpEndpoint(source_key="sophos1", endpoint_id="e1", hostname="app01", health="good", products="[]", first_seen=NOW),
                EpEndpoint(source_key="sophos1", endpoint_id="e2", hostname="app01", health="good", products="[]", first_seen=NOW),
                NetIface(source_kind="vcenter", source_key="vc2", owner_kind="vm", owner_ref="U2", role="guest", mac="00:50:56:00:00:02",
                         captured_at=NOW),
                NetIface(source_kind="sophos", source_key="sophos1", owner_kind="endpoint", owner_ref="e1", role="guest",
                         mac="00:50:56:00:00:02", captured_at=NOW)])
    db.commit()
    _endpoint(db, g, vm_ci, _vm_inputs(db, vms, vm_ci))
    assert g.cis[vm_ci[("vc2", "app01")]]["attrs"]["sophos"]["matchedBy"][0] == "mac"
    assert "sophos" not in g.cis[vm_ci[("vc1", "app01")]]["attrs"]           # e2: name matches two VMs → no link


def test_source_always_uses_the_sophos_address(app_, admin):
    base = {"kind": "sophos", "key": "sophos-t", "name": "Sophos", "port": 443, "username": "cid", "password": "x" * 20}
    ok = admin.post("/api/admin/sources", json={**base, "host": "evil.example.com", "port": 8443})
    assert ok.status_code == 200 and ok.json().get("hasPassword") is True and "x" * 20 not in ok.text
    assert (ok.json()["host"], ok.json()["port"]) == ("api.central.sophos.com", 443)     # fixed: never another host
    admin.delete(f"/api/admin/sources/{ok.json()['id']}")


from test_spend_opex import admin, app_  # noqa: E402,F401  (fixtures)
