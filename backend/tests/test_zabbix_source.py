"""Zabbix as a Settings source: form validation / secrets, scheduler, status group, VM matching, builder, VM card block."""
import json
from types import SimpleNamespace as NS

import pytest

from app import source_status, sources
from app.cmdb.builder import Graph, _vm_inputs, _zabbix
from app.collectors import scheduler
from app.database import Base, SessionLocal, engine
from app.endpoint.match import match
from app.models import DataSource
from app.monitoring import MonitoringConfig, service
from app.monitoring.models import ZbxHost, ZbxSourceState

from test_spend_opex import admin, app_  # noqa: F401  (fixtures)

BASE = {"kind": "zabbix", "key": "zbx-t", "name": "Zabbix", "host": "zbx.corp.local", "apiKey": "TOKEN-" + "x" * 20}


def test_source_saves_token_encrypted_and_never_returns_it(app_, admin):
    r = admin.post("/api/admin/sources", json=BASE)
    assert r.status_code == 200 and r.json()["hasApiKey"] is True and "TOKEN-" not in r.text
    assert (r.json()["port"], r.json()["scheme"], r.json()["apiPath"]) == (443, "https", "/api_jsonrpc.php")
    with SessionLocal() as db:
        row = db.query(DataSource).filter_by(key="zbx-t").one()
        assert "TOKEN-" not in (row.api_key_enc or "") and sources.to_config(row).api_token == BASE["apiKey"]
    assert "TOKEN-" not in admin.get("/api/admin/sources").text
    admin.delete(f"/api/admin/sources/{r.json()['id']}")


def test_http_gets_port_80_and_bad_input_refused(app_, admin):
    ok = admin.post("/api/admin/sources", json={**BASE, "key": "zbx-h", "scheme": "http"})
    assert ok.status_code == 200 and (ok.json()["scheme"], ok.json()["port"]) == ("http", 80)
    admin.delete(f"/api/admin/sources/{ok.json()['id']}")
    for bad in ({"scheme": "ftp"}, {"apiPath": "api?x=1"}, {"apiKey": ""}):
        assert admin.post("/api/admin/sources", json={**BASE, "key": "zbx-b", **bad}).status_code in (400, 422)


def test_scheduler_sync_demo_and_status_group(monkeypatch):
    Base.metadata.create_all(engine)
    cfg = MonitoringConfig(key="zbx-demo", name="Zabbix demo", host="d", demo=True)
    monkeypatch.setattr(scheduler, "SessionLocal", SessionLocal)
    monkeypatch.setattr("app.monitoring.demo_generator._demo_vms", lambda: [{"vm": f"vm-{i:02d}", "ipAddress": f"10.1.0.{i + 2}"} for i in range(10)])
    out = scheduler._sync_monitoring_task(cfg)
    assert out["ok"] and out["hosts"] > 5
    monkeypatch.setattr(source_status, "configured", lambda: [("monitoring", "zabbix", cfg)])
    with SessionLocal() as db:
        item = source_status.status_all(db)[0]
        assert (item["family"], item["familyLabel"], item["state"]) == ("monitoring", "Giám sát (Zabbix)", "ok")
        assert source_status.summary([item])["families"][0]["label"] == "Giám sát (Zabbix)"
        db.query(ZbxHost).filter_by(source_key="zbx-demo").delete()
        db.query(ZbxSourceState).filter_by(source_key="zbx-demo").delete()
        db.commit()


# ---- matching
def host(i, name, ips=(), names=(), ip_only=True):
    return {"sourceKey": "z", "endpointId": i, "hostname": name, "names": list(names), "ips": list(ips), "macs": [], "ipOnly": ip_only}


def vm(k, name, ips=()):
    return {"ciKey": k, "vcenterKey": "vc", "name": name, "guestHostname": "", "powered": True, "template": False, "ips": list(ips), "macs": []}


def test_match_by_name_ip_only_medium_vip_refused_discovery_by_name():
    vms = [vm("a", "app01", ["10.0.0.1"]), vm("b", "db01", ["10.0.0.2"]), vm("c", "web01", ["10.0.0.3"]), vm("d", "mail01", ["10.0.0.4"])]
    hosts = [host("1", "app01", ["10.0.0.1"]),                                            # name + IP
             host("2", "zbx-db-x", ["10.0.0.2"]),                                         # IP only
             host("3", "vip", ["10.0.0.3"]), host("4", "vip2", ["10.0.0.3"]),             # same IP on two Zabbix hosts
             host("5", "discovered-77", [], names=["mail01"])]                            # discovery host: visible name = VM name
    r = match(hosts, vms)
    assert (r[("z", "1")]["ciKey"], r[("z", "1")]["matchedBy"]) == ("a", ["hostname", "ip"])
    assert (r[("z", "2")]["ciKey"], r[("z", "2")]["confidence"], r[("z", "2")]["matchedBy"]) == ("b", "medium", ["ip"])
    assert r[("z", "3")]["ciKey"] is None and r[("z", "4")]["ciKey"] is None
    assert r[("z", "5")]["ciKey"] == "d"


def test_ip_only_needs_the_flag_and_unique_vm_ip():
    vms = [vm("a", "app01", ["10.0.0.1"])]
    assert match([host("1", "other", ["10.0.0.1"], ip_only=False)], vms)[("z", "1")]["ciKey"] is None     # Sophos path unchanged
    vms2 = vms + [vm("b", "app02", ["10.0.0.1"])]
    assert match([host("1", "other", ["10.0.0.1"])], vms2)[("z", "1")]["ciKey"] is None                  # two VMs share the IP


def test_full_name_match_is_high():
    r = match([{**host("1", "app01.corp.local"), "ips": []}], [{**vm("a", "app01"), "guestHostname": "app01.corp.local"}])
    assert (r[("z", "1")]["ciKey"], r[("z", "1")]["confidence"]) == ("a", "high")


# ---- builder + card block
def test_builder_attrs_and_card_block(monkeypatch):
    Base.metadata.create_all(engine)
    monkeypatch.setattr("app.cmdb.builder.get_settings", lambda: NS(monitoring=lambda: [NS(key="zbx-b")]))
    g = Graph()
    vms = [{"vm": "app01", "vcenterKey": "vc1", "ipAddress": "10.0.0.1", "isPoweredOn": True},
           {"vm": "db01", "vcenterKey": "vc1", "ipAddress": "10.0.0.2", "isPoweredOn": True}]
    vm_ci = {("vc1", "app01"): g.ci("vm", "vcenter", "u1", "app01"), ("vc1", "db01"): g.ci("vm", "vcenter", "u2", "db01")}
    iface = json.dumps([{"ip": "10.0.0.1", "dns": "", "useip": True, "main": True, "available": "unknown"}])
    with SessionLocal() as db:
        db.query(ZbxHost).filter_by(source_key="zbx-b").delete()
        db.add_all([ZbxHost(source_key="zbx-b", hostid="1", host="app01", name="app01", enabled=False, ips_json=iface, available="unknown"),
                    ZbxHost(source_key="zbx-b", hostid="2", host="discovered-2", name="app01", enabled=True, discovered=True, maintenance=True,
                            ips_json="[]", available="bad")])
        db.commit()
        _zabbix(db, g, _vm_inputs(db, vms, vm_ci))
        z = g.cis[vm_ci[("vc1", "app01")]]["attrs"]["zabbix"]
        assert z["monitored"] is True and z["confidence"] == "medium"
        assert sorted(h["hostid"] for h in z["hosts"]) == ["1", "2"] and "available" not in z
        assert "zabbix" not in g.cis[vm_ci[("vc1", "db01")]]["attrs"]
        block = service.vm_block(db, z)
        assert {h["host"]: (h["enabled"], h["maintenance"], h["discovered"], h["available"]) for h in block["hosts"]} == {
            "app01": (False, False, False, "unknown"), "discovered-2": (True, True, True, "bad")}
        assert service.vm_block(db, None) is None
        db.query(ZbxHost).filter_by(source_key="zbx-b").delete()
        db.commit()


# ---- V-00 (Gate 2 fixes)
def _run(monkeypatch, vms, zrows, nics=()):
    from app.correlation.models import NetIface
    Base.metadata.create_all(engine)
    monkeypatch.setattr("app.cmdb.builder.get_settings", lambda: NS(monitoring=lambda: [NS(key="zbx-v")]))
    g = Graph()
    vm_ci = {("vc1", v["vm"]): g.ci("vm", "vcenter", "u-" + v["vm"], v["vm"]) for v in vms}
    with SessionLocal() as db:
        db.query(ZbxHost).filter_by(source_key="zbx-v").delete()
        db.query(NetIface).filter_by(source_key="vc1").delete()
        db.add_all([ZbxHost(source_key="zbx-v", ips_json=json.dumps([{"ip": ip, "dns": "", "useip": True, "main": True}] if ip else []),
                            **{"enabled": True, "available": "unknown", **kw}) for ip, kw in zrows])
        db.add_all([NetIface(source_kind="vcenter", source_key="vc1", owner_kind="vm", owner_ref=n, role="guest", ip=ip, mac=None) for n, ip in nics])
        db.commit()
        _zabbix(db, g, _vm_inputs(db, vms, vm_ci))
        db.query(ZbxHost).filter_by(source_key="zbx-v").delete()
        db.query(NetIface).filter_by(source_key="vc1").delete()
        db.commit()
    return {n: g.cis[i]["attrs"].get("zabbix") for (_, n), i in vm_ci.items()}


def _vm(n, ip):
    return {"vm": n, "vcenterKey": "vc1", "ipAddress": ip, "isPoweredOn": True}


def test_reused_ip_of_bad_host_is_not_monitored_and_disabled_host_does_not_block(monkeypatch):
    r = _run(monkeypatch, [_vm("app01", "10.1.0.1"), _vm("db01", "10.1.0.2")],
             [("10.1.0.1", {"hostid": "1", "host": "old-x", "name": "old-x", "available": "bad"}),
              ("10.1.0.2", {"hostid": "2", "host": "gone", "name": "gone", "enabled": False}),
              ("10.1.0.2", {"hostid": "3", "host": "zbx-db", "name": "zbx-db"})])
    assert r["app01"]["monitored"] is False and r["app01"]["matchedBy"] == ["ip"]
    assert r["db01"]["monitored"] is True and [h["hostid"] for h in r["db01"]["hosts"]] == ["3"]


def test_secondary_ip_from_net_iface_matches(monkeypatch):
    r = _run(monkeypatch, [_vm("app01", "10.1.0.1")], [("10.9.9.9", {"hostid": "1", "host": "zbx-x", "name": "zbx-x"})],
             nics=[("app01", "10.9.9.9")])
    assert r["app01"]["hosts"] == [{"source": "zbx-v", "hostid": "1"}]


def test_name_hit_on_off_vm_with_ip_of_running_vm_is_ambiguous():
    off = {**vm("a", "app01", []), "powered": False}
    r = match([host("1", "app01", ["10.0.0.5"])], [off, vm("b", "other", ["10.0.0.5"])])
    assert r[("z", "1")]["state"] == "ambiguous" and r[("z", "1")]["ciKey"] is None


def test_port_80_only_for_zabbix_http(app_, admin):
    for kind, scheme, port in (("zabbix", " HTTP ", 80), ("zabbix", "https", 443)):
        r = admin.post("/api/admin/sources", json={**BASE, "key": "zbx-p", "scheme": scheme})
        assert r.status_code == 200 and r.json()["port"] == port
        admin.delete(f"/api/admin/sources/{r.json()['id']}")
