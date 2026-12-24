"""Kiểm kê → Tổng hợp tài sản (licensing/summary.build): exact numbers on a private SQLite database, plus the
entitlement validation of the extended products."""
import datetime as dt
import json

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import data_access, vm_ip
from app.cmdb.models import Ci, CiLink
from app.config import Settings
from app.database import Base, SessionLocal
from app.endpoint import EndpointConfig
from app.endpoint.models import EpEndpoint, EpSoftware, EpVmMatch
from app.licensing import assess as A
from app.licensing import summary
from app.std_agents import compliance
from app.licensing.inventory import _entitlements, _load_inventory, _rules
from app.models import LicenseEntitlement

from test_spend_opex import _login, admin, app_, editor  # noqa: F401  (fixtures)

NOW = dt.datetime(2026, 11, 28, 8, 0)
TODAY = NOW.date()
WS = "Microsoft Windows Server 2022 (64-bit)"
WIN10 = "Microsoft Windows 10 (64-bit)"
RHEL = "Red Hat Enterprise Linux 9 (64-bit)"


def _host(name, cores, sockets, platform="vmware", vc="vc1"):
    return {"vcenterKey": vc, "cluster": "CL1", "host": name, "cores": cores, "cpuSockets": sockets, "cpuThreads": cores * 2,
            "ramGB": 512, "clusterHa": True, "clusterDrs": True, "platform": platform}


def _vm(name, guest, vcpu=4, on=True, ip=None):
    return {"vcenterKey": "vc1", "cluster": "CL1", "host": "esx1", "vm": name, "isPoweredOn": on, "vcpu": vcpu, "ramGB": 16,
            "toolsGuestFullName": guest, "toolsStatus": "guestToolsRunning", "ipAddress": ip,
            "toolsGuestFamily": "windowsGuest" if "Windows" in guest else "linuxGuest"}


HOSTS = [_host("esx1", 48, 2), _host("esx2", 48, 2), _host("pve1", 16, 1, platform="proxmox", vc="pve")]
VMS = [_vm("sql01", WS, 2), _vm("sql02", WS, 5), _vm("sql03", WS, 8), _vm("app01", RHEL, ip="10.0.0.9"), _vm("web01", WS),
       _vm("off01", WS, on=False), _vm("cli01", WIN10)]


def _ep(eid, type_, platform="windows", seen=NOW - dt.timedelta(hours=2), host=None):
    return EpEndpoint(source_key="sophos1", endpoint_id=eid, type=type_, hostname=host or eid.upper(), os_platform=platform,
                      health="good", last_seen_at=seen, captured_at=NOW)


@pytest.fixture()
def env(tmp_path, monkeypatch):
    eng = create_engine(f"sqlite:///{tmp_path / 'sum.db'}")
    Base.metadata.create_all(eng)
    db = sessionmaker(bind=eng)()
    monkeypatch.setattr(data_access, "get_latest_combined", lambda *a, **k: ([dict(h) for h in HOSTS], [dict(v) for v in VMS],
                                                                              [{"vcenterKey": "vc1", "source": "live", "finishedAt": "x"}]))
    monkeypatch.setattr(Settings, "endpoint", lambda self: [EndpointConfig(key="sophos1", name="S", demo=True)])
    monkeypatch.setattr(Settings, "hardware", lambda self: [])
    vm_ip.invalidate()
    stale = NOW - dt.timedelta(days=30)
    db.add_all([_ep("ep-sql01", "server"), _ep("ep-sql02", "server"), _ep("ep-sql03", "server"), _ep("ep-web01", "server"),
                _ep("ep-phys1", "server"), _ep("ep-oldsrv", "server", seen=stale),
                _ep("ep-pc1", "computer"), _ep("ep-pc2", "computer"), _ep("ep-pc3", "computer", seen=stale),
                _ep("ep-mac", "computer", platform="macos")])
    for eid in ("ep-sql01", "ep-sql02", "ep-sql03", "ep-phys1", "ep-oldsrv"):
        db.add(EpSoftware(source_key="sophos1", endpoint_id=eid, product="sql_server", name="Microsoft SQL Server 2019 (64-bit)", captured_at=NOW))
    for n in ("Microsoft 365 Apps", "Microsoft Office Professional Plus 2019"):          # two rows, one machine
        db.add(EpSoftware(source_key="sophos1", endpoint_id="ep-pc2", product="office", name=n, captured_at=NOW))
    db.add(EpSoftware(source_key="sophos1", endpoint_id="ep-sql01", product="sql_server", name="Microsoft SQL Server 2017 (64-bit)", captured_at=NOW))
    for eid in ("ep-sql01", "ep-sql02", "ep-sql03", "ep-phys1", "ep-pc2", "ep-oldsrv"):
        db.add(EpSoftware(source_key="sophos1", endpoint_id=eid, product="_reported", captured_at=NOW))
    monkeypatch.setattr(compliance, "agent_sources", lambda _db, _now, _st=None: {a["code"]: {"configured": a["code"] == "sophos", "ok": True}
                                                                           for a in compliance.AGENTS})      # the Sophos column of the matrix (D14)
    seen = {"source": "s", "status": "online", "lastCheckin": NOW.isoformat()}
    for vm, eid in (("sql01", "ep-sql01"), ("sql02", "ep-sql02"), ("sql03", "ep-sql03"), ("web01", "ep-web01"), ("cli01", "ep-pc1"), ("app01", None)):
        extra = {"agentScope": "Máy trạm"} if vm == "cli01" else {}
        ci = Ci(type="vm", name=vm, source_kind="vcenter", source_key=f"vc1:{vm}", first_seen=NOW - dt.timedelta(days=60), last_seen=NOW,
                attrs=json.dumps({"vcenterKey": "vc1", "powerOn": True, **extra, **({"agents": {"sophos": seen}} if eid else {})}))
        db.add(ci)
        db.flush()
        if eid:
            db.add(EpVmMatch(source_key="sophos1", endpoint_id=eid, ci_id=ci.id, state="matched", matched_by="hostname", score=40,
                             candidates="[]", computed_at=NOW))      # the CI build's result: the agent ↔ VM map the summary reads
    host_ci = [Ci(type="hypervisor_host", name=n, source_kind="vcenter", source_key=f"vc1:{n}") for n in ("esx1", "esx2")]
    phys = [Ci(type="physical_server", name=n, source_kind="hardware", source_key=n, attrs=json.dumps(a)) for n, a in (
        ("SN1", {"vendor": "Dell"}), ("SN2", {"vendor": "Dell"}), ("SN3", {"vendor": "HPE", "os": "Windows Server 2019"}))]
    db.add_all(host_ci + phys)
    db.flush()
    db.add_all([CiLink(from_ci=h.id, to_ci=p.id, relation="runs_on", source="vcenter", confidence="strong") for h, p in zip(host_ci, phys)])
    db.commit()
    yield db
    db.close()
    eng.dispose()
    vm_ip.invalidate()


def _ent(db, product, qty, metric="device", kind="owned", valid_to=None):
    db.add(LicenseEntitlement(product=product, metric=metric, quantity=qty, kind=kind, currency="VND", valid_to=valid_to))
    db.commit()


def _line(res, product):
    return next(r for r in res["licenses"] if r["product"] == product)


def test_hardware_virtual_endpoint_numbers(env):
    res = summary.build(env, True, TODAY, NOW)
    ps = res["hardware"]["physicalServers"]
    assert (ps["total"], ps["virtualization"], ps["bareMetal"], ps["bareMetalWindows"]) == (3, 2, 1, 1)
    assert ps["byVendor"] == [{"name": "Dell", "count": 2}, {"name": "HPE", "count": 1}]
    assert res["hardware"]["hosts"] == {"vmware": {"count": 2, "sockets": 4, "cores": 96}, "proxmox": {"count": 1, "sockets": 1, "cores": 16}}
    v = res["virtual"]
    assert (v["total"], v["poweredOn"], v["poweredOff"]) == (7, 6, 1)
    e = res["endpoint"]
    assert (e["alive"], e["stale"], e["serverVms"], e["protected"], e["coveragePct"], e["unmatchedServers"]) == (8, 2, 5, 4, 80.0, 1)
    assert e["missing"] == [{"vm": "app01", "vcenterKey": "vc1", "ip": "10.0.0.9", "category": "linux"}]
    sw = res["software"]
    assert (sw["available"], sw["reported"], sw["windowsEndpoints"]) == (True, 5, 7)     # ep-oldsrv (stale) is not counted
    assert sw["products"] == {"sql_server": 4, "office": 1, "visio": 0, "project": 0}


def test_license_lines_demand_and_gaps(env):
    res = summary.build(env, True, TODAY, NOW)
    assert [r["product"] for r in res["licenses"]] == ["vmware", "ws_std", "ws_dc", "sophos_server", "sophos_computer", "win_client",
                                                       "sql", "office", "visio", "project"]
    ss = _line(res, "sophos_server")                                     # 5 server VMs, app01 has no agent, ep-phys1 matches no VM
    assert (ss["demand"], ss["demandMax"]) == (5, 6) and ss["confidence"] == "medium"
    assert "1 agent server chưa ghép được VM — có thể trùng VM đang thiếu agent." in ss["gaps"]
    assert _line(res, "sophos_computer")["demand"] == 3                  # pc1, pc2, mac (pc3 is stale)
    wc = _line(res, "win_client")
    assert wc["demand"] == 1 and "1 VM Windows client (VDI) không tính." in wc["gaps"]   # pc1 is matched to a VM
    sql = _line(res, "sql")
    assert sql["demand"] == 4 + 6 + 8 and sql["confidence"] == "low"     # 2 → 4, 5 → 6, 8 → 8 vCPU; ep-oldsrv stale
    assert "1 máy vật lý chưa có số core." in sql["gaps"]
    assert any("edition" in g for g in sql["gaps"])
    assert "SQL Server trên Linux không có trong dữ liệu windows_programs" in sql["gaps"]
    # ep-sql01 has SQL 2017 + 2019 rows: one machine, 2 vCPU → 4 cores counted once (4 + 6 + 8 above)
    assert _line(res, "office")["demand"] == 1 and _line(res, "office")["entitled"] is None
    assert any("16 core" in g for g in _line(res, "ws_std")["gaps"])


def test_vmware_and_windows_server_match_assess(env):
    res = summary.build(env, True, TODAY, NOW)
    hosts, classified, _ = _load_inventory(env, "all")
    ref = A.assess(hosts, classified, _rules(env), [], {})
    assert _line(res, "vmware")["demand"] == ref["vmware"]["demandCores"] == 96       # the Proxmox host is not VMware demand
    for p, ed in (("ws_std", "standard"), ("ws_dc", "datacenter")):
        assert (_line(res, p)["demand"], _line(res, p)["status"]) == (ref["windowsServer"][ed]["demandCores"], ref["windowsServer"][ed]["status"])


def test_entitlements_of_new_products(env):
    _ent(env, "sql_std", 4, "core")
    _ent(env, "sql_ent", 2, "pack2")                                       # 2 × 2 = 4 cores
    _ent(env, "sql_std", 100, "core", valid_to=dt.datetime(2020, 1, 1))    # expired: ignored
    _ent(env, "sophos_server", 6)
    _ent(env, "win_client", 0, kind="none")
    res = summary.build(env, True, TODAY, NOW)
    sql = _line(res, "sql")
    assert (sql["entitled"], sql["shortfall"], sql["status"]) == (8, 10, "shortfall")
    assert "1 dòng quyền sử dụng đã hết hạn nên không tính." in sql["gaps"]
    ss = _line(res, "sophos_server")
    assert (ss["entitled"], ss["shortfall"], ss["shortfallMax"], ss["status"]) == (6, 0, 0, "ok")
    assert (_line(res, "win_client")["entitled"], _line(res, "win_client")["shortfall"]) == (0, 1)
    assert _line(res, "sophos_computer")["status"] == "no_entitlement" and _line(res, "sophos_computer")["shortfall"] is None


def test_license_off_hides_entitlement_side(env):
    _ent(env, "sophos_server", 6)
    res = summary.build(env, False, TODAY, NOW)
    for r in res["licenses"]:
        assert (r["entitled"], r["shortfall"], r["status"]) == (None, None, None)
    assert _line(res, "sophos_server")["demand"] == 5
    for r in res["licenses"]:
        assert not any("entitlement" in g.lower() or "quyền sử dụng" in g for g in r["gaps"])


def test_assess_never_receives_extra_products(env):
    _ent(env, "sophos_server", 6)
    _ent(env, "vvf", 10, "core")
    hosts, classified, _ = _load_inventory(env, "all")
    res = A.assess(hosts, classified, _rules(env), _entitlements(env), {})
    assert [e["product"] for e in res["entitlementsUsed"]] == ["vvf"]
    assert {e["product"] for e in _entitlements(env)} == {"vvf", "sophos_server"}


def test_sophos_server_range_status(env):
    _ent(env, "sophos_server", 5)
    ss = _line(summary.build(env, True, TODAY, NOW), "sophos_server")
    assert (ss["demand"], ss["demandMax"], ss["shortfall"], ss["shortfallMax"], ss["status"]) == (5, 6, 0, 1, "insufficient_data")


def test_sophos_server_agent_on_vm_outside_target_counts_in_both_ends(env):
    off = Ci(type="vm", name="off01", source_kind="vcenter", source_key="vc1:off01",
             attrs=json.dumps({"vcenterKey": "vc1", "sophos": {"endpointId": "ep-phys1"}}))           # powered-off VM
    env.add(off)
    env.flush()
    env.add(EpVmMatch(source_key="sophos1", endpoint_id="ep-phys1", ci_id=off.id, state="matched", matched_by="mac", score=100,
                      candidates="[]", computed_at=NOW))
    env.commit()
    ss = _line(summary.build(env, True, TODAY, NOW), "sophos_server")
    assert (ss["demand"], ss["demandMax"]) == (6, None) and "(1)" in ss["basis"]    # no longer a range


def test_sophos_server_low_confidence_when_unmatched_exceeds_bare_metal(env):
    env.add(_ep("ep-x", "server"))
    env.commit()
    ss = _line(summary.build(env, True, TODAY, NOW), "sophos_server")       # 2 unmatched, 1 missing VM, 1 bare-metal server
    assert (ss["demand"], ss["demandMax"], ss["confidence"]) == (6, 7, "low")


def test_sql_without_software_data_and_insufficient_data(env):
    env.query(EpSoftware).delete()
    env.commit()
    _ent(env, "sql_std", 100, "core")
    sql = _line(summary.build(env, True, TODAY, NOW), "sql")
    assert (sql["demand"], sql["shortfall"], sql["status"]) == (None, None, None)
    assert "Chưa có dữ liệu phần mềm (Sophos XDR)." in sql["gaps"]


def test_sql_status_insufficient_data_when_coverage_partial(env):
    _ent(env, "sql_std", 100, "core")                                       # enough cores, but 1 physical SQL machine + 5 of 7 reported
    assert _line(summary.build(env, True, TODAY, NOW), "sql")["status"] == "insufficient_data"
    env.query(EpSoftware).filter(EpSoftware.endpoint_id.in_(["ep-phys1", "ep-sql01"]), EpSoftware.product == "sql_server").delete(synchronize_session=False)
    env.commit()
    _ent(env, "sql_std", 1, "core")
    assert _line(summary.build(env, True, TODAY, NOW), "sql")["status"] == "insufficient_data"   # still reported 5 < 7 windows endpoints


def test_empty_ci_and_retired_host_and_ws_gap(env):
    env.query(CiLink).delete()
    env.query(Ci).delete()
    env.commit()
    res = summary.build(env, True, TODAY, NOW)
    assert res["hardware"]["physicalServers"]["total"] == 0
    assert res["endpoint"]["unmatchedServers"] == 5 and res["endpoint"]["protected"] == 0
    ss = _line(res, "sophos_server")
    assert (ss["demand"], ss["demandMax"]) == (5 + max(0, 5 - 5), 10)      # 5 server VMs all missing an agent, 5 unmatched agents


def test_retired_host_does_not_make_server_virtualised(env):
    env.query(Ci).filter(Ci.name == "esx1").update({"status": "retired"})
    env.commit()
    ps = summary.build(env, True, TODAY, NOW)["hardware"]["physicalServers"]
    assert (ps["virtualization"], ps["bareMetal"]) == (1, 2)


def test_ws_gap_mentions_dell_ome_only_when_bare_metal(env):
    res = summary.build(env, True, TODAY, NOW)
    assert "Máy chủ vật lý chạy Windows chỉ nhận biết được qua Dell OME." in _line(res, "ws_std")["gaps"]


# ---- router validation (global test database) ----

def _post(client, **kw):
    return client.post("/api/licensing/entitlements", json={"product": "sql_std", "metric": "core", "quantity": 4, **kw})


def test_entitlement_validation_and_allowed_metrics(admin):
    assert _post(admin, metric="pack16").status_code == 400                       # SQL is core / pack2 only
    assert _post(admin, metric="device").status_code == 400
    assert _post(admin, product="sophos_server", metric="core").status_code == 400
    assert _post(admin, product="sophos_server", metric="device", scopeVcenter="vc1").status_code == 400
    assert _post(admin, product="ws_std", metric="cpu").status_code == 400         # unchanged rule
    assert _post(admin, product="vmware_cpu_legacy", metric="core").status_code == 400
    ok = _post(admin, product="sophos_server", metric="device", quantity=10)
    assert ok.status_code == 200
    got = admin.get("/api/licensing/entitlements").json()
    assert got["allowedMetrics"]["sql_std"] == ["core", "pack2"] and got["allowedMetrics"]["sophos_computer"] == ["device"]
    assert "sophos_server" in got["products"]
    assert admin.delete(f"/api/licensing/entitlements/{ok.json()['id']}").status_code == 200
    db = SessionLocal()
    try:
        assert not db.query(LicenseEntitlement).filter_by(product="sophos_server").count()
    finally:
        db.close()


def test_pending_when_no_agent_is_matched(env):
    env.query(EpVmMatch).delete()
    env.commit()
    res = summary.build(env, True, TODAY, NOW)
    e = res["endpoint"]
    assert (e["alive"], e["pending"], e["pendingAgents"], e["pendingLabel"]) == (8, True, 8, "chờ ghép agent ↔ VM")
    assert (e["coveragePct"], e["missing"], e["protected"]) == (None, [], None)
    gap = "Chờ ghép agent ↔ VM (lần dựng sổ CI kế tiếp)."
    ss = _line(res, "sophos_server")
    assert gap in ss["gaps"] and ss["confidence"] == "low"
    assert ss["demandMax"] is not None and ss["demandMax"] > ss["demand"]     # still a range, not the double-counted maximum
    assert gap in _line(res, "win_client")["gaps"]
    assert _line(res, "sql")["demand"] is None


def test_not_pending_with_matches_keeps_numbers(env):
    e = summary.build(env, True, TODAY, NOW)["endpoint"]
    assert (e["pending"], e["pendingAgents"], e["coveragePct"]) == (False, 3, 80.0)    # ep-phys1, ep-mac, ep-pc2 have no row


def test_sophos_partial_pending_reads_wait_match(env, monkeypatch):
    # one of two Sophos sources unmatched: matches exist (all_pending False) but the column is pending, not "source down"
    monkeypatch.setattr(compliance, "agent_sources", lambda _db, _now, _st=None: {
        a["code"]: {"configured": a["code"] == "sophos", "ok": a["code"] != "sophos", **({"reason": compliance.PENDING} if a["code"] == "sophos" else {})}
        for a in compliance.AGENTS})
    e = summary.build(env, True, TODAY, NOW)["endpoint"]
    assert (e["pending"], e["pendingLabel"], e["coveragePct"]) == (True, "chờ ghép agent ↔ VM", None)
    assert "Chờ ghép agent ↔ VM (lần dựng sổ CI kế tiếp)." in _line(summary.build(env, True, TODAY, NOW), "sophos_server")["gaps"]


def test_not_synced_source_is_pending(env):
    env.query(EpEndpoint).delete()
    env.commit()
    e = summary.build(env, True, TODAY, NOW)["endpoint"]
    assert (e["pending"], e["pendingLabel"], e["coveragePct"], e["missing"]) == (True, "chưa đồng bộ", None, [])


def test_no_entitlement_hides_shortfall_and_ws_uses_max(env):
    res = summary.build(env, True, TODAY, NOW)
    hosts, classified, _ = _load_inventory(env, "all")
    ref = A.assess(hosts, classified, _rules(env), [], {})["windowsServer"]["standard"]
    std = _line(res, "ws_std")
    assert std["status"] == "no_entitlement"
    assert (std["shortfall"], std["shortfallMax"]) == (None, None)
    assert (std["demand"], std["demandMax"]) == (ref["demandCores"], ref["demandCoresMax"] if ref["demandCoresMax"] != ref["demandCores"] else None)
    assert _line(res, "vmware")["shortfall"] is None
    _ent(env, "ws_std", 8, "core")
    std = _line(summary.build(env, True, TODAY, NOW), "ws_std")
    assert std["status"] != "no_entitlement"
    assert std["shortfall"] == max(0, ref["demandCores"] - 8) and std["shortfallMax"] == max(0, ref["demandCoresMax"] - 8)


def test_sophos_not_declared_is_not_zero_percent(env, monkeypatch):
    monkeypatch.setattr(Settings, "endpoint", lambda self: [])
    res = summary.build(env, True, TODAY, NOW)
    ep = res["endpoint"]
    assert (ep["protected"], ep["coveragePct"], ep["missing"], ep["coverageSub"]) == (None, None, [], "Chưa khai nguồn Sophos")
    ss = _line(res, "sophos_server")
    assert ss["confidence"] == "low"
    assert "Chưa có nguồn Sophos — nhu cầu là ước tính từ số VM máy chủ." in ss["gaps"]


# ---- summary.items: every list has the same total as the number build() shows ----

def test_items_total_equals_build_number_for_every_group(env):
    res = summary.build(env, True, TODAY, NOW)
    ps, v, e = res["hardware"]["physicalServers"], res["virtual"], res["endpoint"]
    cat = next(c for c, b in v["byCategory"].items() if b["count"])
    win = next(iter(v["windowsVersions"]))
    expect = [("phys:all", ps["total"]), ("phys:virt", ps["virtualization"]), ("phys:bare", ps["bareMetal"]),
              ("phys:bare_win", ps["bareMetalWindows"]), ("host:vmware", res["hardware"]["hosts"]["vmware"]["count"]),
              ("host:proxmox", res["hardware"]["hosts"]["proxmox"]["count"]), ("storage", None),
              ("vm:all", v["total"]), ("vm:on", v["poweredOn"]), ("vm:off", v["poweredOff"]), (f"os:{cat}", v["byCategory"][cat]["count"]),
              (f"winver:{win}", v["windowsVersions"][win]), ("sw:sql_server", 4), ("sw:office", 1)]
    for g, n in expect:
        if g == "storage":
            continue
        r = summary.items(env, g, now=NOW)
        assert r["total"] == n and len(r["rows"]) == n and r["total"] > 0, g
        assert all("name" in row and "entity" in row for row in r["rows"])
    env.add(Ci(type="storage_array", name="arr1", source_kind="storage", source_key="arr1"))
    env.commit()
    assert summary.items(env, "storage", now=NOW)["total"] == summary.build(env, True, TODAY, NOW)["hardware"]["storageArrays"] == 1
    for t, p, a, s in ((x["type"], x["platform"], x["alive"], x["stale"]) for x in e["byTypePlatform"]):
        assert summary.items(env, "ep", t, p, "alive", now=NOW)["total"] == a
        assert summary.items(env, "ep", t, p, "stale", now=NOW)["total"] == s
    assert any(x["stale"] for x in e["byTypePlatform"])
    alive = summary.items(env, "ep", "server", "windows", "alive", NOW)["rows"]
    stale = summary.items(env, "ep", "server", "windows", "stale", NOW)["rows"]
    assert not any(r["stale"] for r in alive) and all(r["stale"] for r in stale)
    assert "EP-SQL01" in {r["name"] for r in alive} and [r["name"] for r in stale] == ["EP-OLDSRV"]


def test_items_matched_agent_rows_carry_vm_ip(env):
    VMS[0]["ipAddress"] = "10.0.0.1"                                         # sql01 (module data, restored below)
    try:
        vm_ip.invalidate()
        for r in (summary.items(env, "ep", "server", "windows", "alive", NOW)["rows"], summary.items(env, "sw:sql_server", now=NOW)["rows"]):
            row = next(x for x in r if x["vm"] == "sql01")
            assert row["ip"] == "10.0.0.1" and row["vcenterKey"] == "vc1" and row["entity"]["name"] == "sql01"
            unmatched = next(x for x in r if not x["vm"])
            assert not unmatched.get("ip") and unmatched["vcenterKey"] is None and unmatched["entity"] is None
    finally:
        VMS[0]["ipAddress"] = None
        vm_ip.invalidate()


def test_items_vm_rows_carry_ip_and_entity(env):
    rows = {r["name"]: r for r in summary.items(env, "vm:all", now=NOW)["rows"]}
    assert rows["app01"]["ip"] == "10.0.0.9" and rows["app01"]["entity"] == {"type": "vm", "name": "app01", "vc": "vc1"}
    assert summary.items(env, "linuxver:" + rows["app01"]["os"], now=NOW)["total"] == 1


def test_items_bad_group_is_422(admin):
    for q in ("group=nope", "group=sw:_reported", "group=ep", "group=ep&type=server&platform=windows", "group=ep&type=server&platform=windows&state=x",
              "group=os:zzz", "group=winver:"):
        assert admin.get(f"/api/licensing/summary/items?{q}").status_code == 422, q
    assert admin.get("/api/licensing/summary/items?group=phys:all").status_code == 200
