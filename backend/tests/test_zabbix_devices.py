"""Zabbix network devices (ZX-1): item parser on real (masked) fixtures, level tokens, item.get params, collector, DEMO."""
import json
import pathlib

import pytest
from test_spend_opex import admin, app_  # noqa: F401  (fixtures)

from app.database import Base, SessionLocal, engine
from app.monitoring import MonitoringConfig, MonitoringError, collector, zabbix
from app.monitoring import devices
from app.monitoring.devices import level_of, parse_device
from app.monitoring.models import ZbxDevice, ZbxHost, ZbxItemState, ZbxSourceState

FIX = pathlib.Path(__file__).parent / "fixtures"


def dev(name):
    return parse_device(json.loads((FIX / f"zabbix_items_{name}.json").read_text()))


def cfg(**kw):
    return MonitoringConfig(key="zbx-dev", name="Zabbix", host="zbx.test", api_token="SECRET-TOKEN", **kw)


def test_c9300_stack():
    d = dev("c9300")
    assert (d["vendor"], d["model"], d["firmware"]) == ("Cisco", "C9300-24T", "16.6.3")
    assert d["serials"] == [{"serial": "FOCC09C79C6", "member": 1}, {"serial": "FOC311E31B8", "member": 2}]
    psu = [c for c in d["components"] if c["kind"] == "psu"]
    assert len(psu) == 4 and {c["level"] for c in psu} == {"ok"} and d["level"] == "ok" and len(d["components"]) == 16
    assert d["ports"] == {"total": 25, "up": 5, "down": 20, "bySpeed": {"1G": 5}} and d["unknownN"] == 0


def test_c9500_text_status_no_serial():
    d = dev("c9500")
    assert d["serials"] == [] and d["model"] is None and d["level"] is None and d["vendor"] == "Cisco"
    assert d["ports"] == {"total": 29, "up": 11, "down": 18, "bySpeed": {"1G": 3, "10G": 7, "25G": 1}}   # Vl / VLAN- / Po / Bl left out; was 32 with 20G


def test_watchguard_and_sophos():
    w = dev("watchguard")
    assert (w["model"], w["firmware"], w["vendor"]) == ("M570", "12.5.1.B601804", "WatchGuard")
    assert w["ports"]["total"] == 16 and w["ports"]["up"] == 5 and w["level"] == "ok"
    s = dev("sophos")
    assert (s["firmware"], s["model"], s["vendor"]) == ("22.0.3 MR-3-Build576", None, "Sophos")   # applianceModel has state 1: dropped
    assert s["serials"] == [{"serial": "FOC8149ED1D", "member": None}] and s["ports"] == {"total": 11, "up": 11, "down": 0, "bySpeed": {"1G": 5, "10G": 6}}   # was 36: LAG / sub-interface / ipsec dropped


@pytest.mark.parametrize("text,want", [("notFunctioning", "crit"), ("normal", "ok"), ("abnormal", "unknown"), ("below-min", "warn"),
                                       ("Not Present", None), ("critical", "crit"), ("", "unknown"), ("normally", "unknown")])
def test_level_of_exact_tokens(text, want):
    assert level_of(text) == want


def test_parse_device_skips_unsupported_and_junk_serial():
    items = [{"key_": "system.hw.serialnumber", "name": "x", "lastvalue": "N/A", "lastclock": "5", "state": "0"},
             {"key_": "system.hw.model", "name": "x", "lastvalue": "M1", "lastclock": "0", "state": "0"},
             {"key_": "sensor.fan.status[a.1]", "name": "Switch 1 - FAN", "lastvalue": "weird", "lastclock": "5", "state": "0", "valuemap": []}]
    d = parse_device(items)
    assert d["serials"] == [] and d["model"] is None and d["components"] == [] and d["unknownN"] == 1 and d["level"] is None


def test_collect_devices_params(monkeypatch):
    sent = []

    def fake(c, method, params, version=None):
        sent.append((method, params))
        return json.loads((FIX / "zabbix_items_c9300.json").read_text())

    monkeypatch.setattr(zabbix, "call", fake)
    got = zabbix.collect_devices(cfg(), (7, 0), ["10001"])
    (m1, a), (m2, b) = sent
    assert m1 == m2 == "item.get" and m1 in zabbix.READ_METHODS and a["selectValueMap"] == ["mappings"] and "selectValueMap" not in b
    assert a["search"]["key_"] == devices.VALUEMAP_SEARCH and b["search"]["key_"] == devices.PLAIN_SEARCH
    assert "sensor." not in devices.PLAIN_SEARCH + devices.VALUEMAP_SEARCH
    assert "extend" not in json.dumps(sent) and got["10001"]["model"] == "C9300-24T"
    assert zabbix.READ_METHODS == {"apiinfo.version", "host.get", "item.get", "trend.get"}


def test_collect_devices_batches_of_20_and_cap(monkeypatch):
    sizes = []
    monkeypatch.setattr(zabbix, "call", lambda c, m, p, v=None: sizes.append(len(p["hostids"])) or [])
    zabbix.collect_devices(cfg(), (7, 0), [str(i) for i in range(45)])
    assert sizes == [20, 20, 20, 20, 5, 5]
    monkeypatch.setattr(zabbix, "MAX_DEVICE_ITEMS", 3)
    monkeypatch.setattr(zabbix, "call", lambda c, m, p, v=None: [{"hostid": "1"}] * 4)
    with pytest.raises(MonitoringError):
        zabbix.collect_devices(cfg(), (7, 0), ["1"])


def test_numeric_port_status_and_measured_at_from_sensors():
    it = lambda k, n, v, t: {"key_": k, "name": n, "lastvalue": v, "lastclock": str(t), "state": "0"}   # noqa: E731
    d = parse_device([it("net.if.status[ifOperStatus.1]", "Interface Gi1/0/1(): Operational status", "1", 900),
                      it("net.if.type[ifType.1]", "Interface Gi1/0/1(): Interface type", "6", 900),
                      it("net.if.status[ifOperStatus.2]", "Interface Gi1/0/2(): Operational status", "2", 900),
                      it("net.if.type[ifType.2]", "Interface Gi1/0/2(): Interface type", "6", 900),
                      it("net.if.status[ifOperStatus.3]", "Interface Po1(): Operational status", "1", 900),
                      it("net.if.type[ifType.3]", "Interface Po1(): Interface type", "161", 900),
                      it("sensor.psu.status[x.1]", "Switch 1 - PSU", "normal", 500)])
    assert d["ports"] == {"total": 2, "up": 1, "down": 1, "bySpeed": {}} and d["measuredAt"] == 500
    assert parse_device([it("system.hw.model", "m", "M1", 700)])["measuredAt"] == 700


def _demo(monkeypatch, groups=None):
    Base.metadata.create_all(engine)
    monkeypatch.setattr("app.monitoring.demo_generator._demo_vms", lambda: [{"vm": f"vm-{i}", "ipAddress": f"10.1.0.{i + 2}", "ramGB": 8.0} for i in range(10)])
    c = cfg(demo=True, device_groups=("Network switchs", "Firewall devices") if groups is None else groups)
    c.key = "zbx-dev-demo"
    return c


def _clean(c):
    with SessionLocal() as db:
        for m in (ZbxDevice, ZbxItemState, ZbxHost, ZbxSourceState):
            db.query(m).filter_by(source_key=c.key).delete()
        db.commit()


def test_demo_sync_stores_devices(monkeypatch):
    c = _demo(monkeypatch)
    try:
        with SessionLocal() as db:
            collector.sync(db, c)
            rows = {r.hostid: r for r in db.query(ZbxDevice).filter_by(source_key=c.key)}
            st = db.get(ZbxSourceState, c.key)
        core = rows["19101"]
        assert [s["serial"] for s in json.loads(core.serials_json)] == ["DEMOSW01", "DEMOSW02"] and core.level == "crit" and core.model == "C9300-24T"
        assert json.loads(core.ports_json)["total"] == 24 and json.loads(core.ports_json)["up"] == 18
        assert json.loads(rows["19102"].serials_json)[0]["serial"] == "DEMOSW03" and rows["19103"].model == "M570" and rows["19103"].vendor == "WatchGuard"
        assert json.loads(rows["19103"].serials_json) == [] and len(rows) == 3 and st.devices_at and not st.devices_note
    finally:
        _clean(c)


def test_no_device_groups_no_rows(monkeypatch):
    c = _demo(monkeypatch, groups=())
    try:
        with SessionLocal() as db:
            collector.sync(db, c)
            assert db.query(ZbxDevice).filter_by(source_key=c.key).count() == 0
    finally:
        _clean(c)


def test_devices_failure_keeps_old_rows(monkeypatch):
    c = _demo(monkeypatch)
    try:
        with SessionLocal() as db:
            collector.sync(db, c)

            def boom(*a):
                raise MonitoringError("Zabbix báo lỗi: timeout")

            monkeypatch.setattr(collector, "read_devices", boom)
            assert collector.sync(db, c)["ok"]
            assert db.query(ZbxDevice).filter_by(source_key=c.key).count() == 3
            assert "timeout" in db.get(ZbxSourceState, c.key).devices_note
    finally:
        _clean(c)


# ---------------------------------------------------------------- ZX-2: ledger ↔ Zabbix device match, S01 / S16
def _a(i, did, serial=None, cat="network", removed=False):
    return {"id": i, "category": cat, "device_id": did, "serial_key": serial, "serial": serial, "removed": removed, "parent_id": None}


def _d(hostid, serials, host="x", name="", source="z1"):
    return {"source": source, "hostid": hostid, "host": host, "name": name,
            "serials": [{"serial": s, "member": m} for s, m in serials]}


def test_match_stack_serial_one_row_per_member():
    got = devices.match([_a(1, "sw-a", "FOC2145X0A1"), _a(2, "sw-b", "FOC2145X0A2"), _a(3, "sw-c", "FOC2145X0A3")], [_d("9", [("FOC2145X0A1", 1), ("FOC2145X0A2", 2)])])
    assert got == {1: [{"source": "z1", "hostid": "9", "member": 1, "matchedBy": "serial"}],
                   2: [{"source": "z1", "hostid": "9", "member": 2, "matchedBy": "serial"}]}
    assert devices.match([_a(1, "sw-a", "FOC2145X0A1")], [_d("9", [("FOC2145X0A1", 1), ("FOC2145X0A2", 2)])]).keys() == {1}      # only one member in the ledger


def test_match_name_only_when_unique_and_no_serial_hit():
    assert devices.match([_a(1, "core-sw.corp.local", "OLD")], [_d("9", [("NEW", None)], host="CORE-SW")]) == {
        1: [{"source": "z1", "hostid": "9", "member": None, "matchedBy": "name"}]}
    assert devices.match([_a(1, "core-sw"), _a(2, "core-sw.x")], [_d("9", [], host="core-sw")]) == {}      # two ledger rows share the name
    assert devices.match([_a(1, "core-sw")], [_d("9", [], host="core-sw"), _d("10", [], name="core-sw")]) == {}   # two devices name one row
    assert devices.match([_a(1, "core-sw", cat="server")], [_d("9", [], host="core-sw")]) == {}      # not a network row
    assert devices.match([_a(1, "core-sw", "FOC2145X0A1"), _a(2, "other")], [_d("9", [("FOC2145X0A1", None)], host="other")]) == {
        1: [{"source": "z1", "hostid": "9", "member": None, "matchedBy": "serial"}]}                  # a serial hit never falls back to name
    assert devices.match([_a(1, "core-sw", "FOC2145X0A1", removed=True)], [_d("9", [("FOC2145X0A1", None)], host="core-sw")]) == {}


def test_match_sysname_counts():
    assert devices.match([_a(1, "fw-edge")], [_d("9", [], host="zbx-17", name="FW-EDGE.corp")]).keys() == {1}


def _builder_db(tmp_path):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    eng = create_engine(f"sqlite:///{tmp_path / 'zx.db'}")
    Base.metadata.create_all(eng)
    return sessionmaker(bind=eng)()


def test_builder_writes_attrs_zabbix(tmp_path, monkeypatch):
    from types import SimpleNamespace as NS
    from app.cmdb import builder
    from app.models import DcAsset
    db = _builder_db(tmp_path)
    db.add_all([DcAsset(asset_key="a1", category="network", device_id="sw-1", serial="FOC2145X0A1", serial_key="FOC2145X0A1", qty=1, removed=False),
                DcAsset(asset_key="a2", category="network", device_id="sw-2", serial="FOC2145X0A2", serial_key="FOC2145X0A2", qty=1, removed=False),
                DcAsset(asset_key="a3", category="network", device_id="edge-fw", qty=1, removed=False)])
    db.add_all([ZbxHost(source_key="z1", hostid="9", host="stack-1", name="Stack", groups_json="[]", ips_json="[]"),
                ZbxHost(source_key="z1", hostid="10", host="EDGE-FW", name="fw", groups_json="[]", ips_json="[]"),
                ZbxDevice(source_key="z1", hostid="9", serials_json=json.dumps([{"serial": "FOC2145X0A1", "member": 1}, {"serial": "FOC2145X0A2", "member": 2}])),
                ZbxDevice(source_key="z1", hostid="10", serials_json=json.dumps([{"serial": "FWXSERIAL001", "member": None}]))])
    db.commit()
    monkeypatch.setattr(builder, "get_settings", lambda: NS(monitoring=lambda: [NS(key="z1")]))
    g = builder.Graph()
    builder._dc_assets(db, g)
    z = {i[2]: c["attrs"].get("zabbix") for i, c in g.cis.items()}
    assert z["a1"] == [{"source": "z1", "hostid": "9", "member": 1, "matchedBy": "serial"}]
    assert z["a2"] == [{"source": "z1", "hostid": "9", "member": 2, "matchedBy": "serial"}]
    assert z["a3"] == [{"source": "z1", "hostid": "10", "member": None, "matchedBy": "name"}]
    monkeypatch.setattr(builder, "get_settings", lambda: NS(monitoring=lambda: []))
    g = builder.Graph()
    builder._dc_assets(db, g)
    assert all("zabbix" not in c["attrs"] for c in g.cis.values())


def _ctx(dc_rows, zbx_rows, cis, age_hours=1, removed=False):
    import datetime as dt
    from types import SimpleNamespace as NS
    from app.correlation import index
    c = index.Ctx(now=dt.datetime(2026, 12, 21))
    c.dc = [NS(sheet="DC", asset_key=k, device_id=did, serial=sk, serial_key=sk, model=None, category="network", brand=None, removed=removed,
               acquired_on=None, asset_tag=None, location=None) for k, did, sk in dc_rows]
    c.zbx = [(NS(source_key="z1", hostid=h, serials_json=json.dumps([{"serial": s, "member": m} for s, m in ss]), model="M", vendor="Cisco",
                 measured_at=c.now - dt.timedelta(hours=age_hours)), name) for h, name, ss in zbx_rows]
    c.cis = {i: {"id": i, "type": "dc_asset", "key": k, "name": k, "attrs": {"zabbix": z} if z else {}} for i, (k, z) in cis.items()}
    c.ci_by = {("dc_asset", k): i for i, (k, _z) in cis.items()}
    c.serials, c.junk = index.serial_rows(c)
    return c


def test_s01_zbx_serials_and_name_matched_skipped():
    from app.correlation import rules
    z = lambda by: [{"source": "z1", "hostid": "19102", "member": None, "matchedBy": by}]      # noqa: E731
    # demo: DEMOSW01 in the ledger (serial), DEMOSW02 (2nd stack member) is not
    c = _ctx([("a1", "demo-sw-core", "DEMOSW01")], [("19101", "demo-sw-core", [("DEMOSW01", 1), ("DEMOSW02", 2)])], {1: ("a1", [
        {"source": "z1", "hostid": "19101", "member": 1, "matchedBy": "serial"}])})
    assert [f.subject for f in rules.RULES["S01"].fn(c, {})] == ["DEMOSW02"]
    assert [(r["ref_id"], r["label"]) for r in c.serials if r["ref_type"] == "zbx_device"] == [
        ("z1:19101:1", "demo-sw-core · thành viên 1"), ("z1:19101:2", "demo-sw-core · thành viên 2")]
    # a device the ledger names (different serial) is S16's business, not S01's
    c = _ctx([("a2", "sw-tor", "FOC2145OLD1")], [("19102", "sw-tor", [("FOC2145NEW1", None)])], {2: ("a2", z("name"))})
    assert rules.RULES["S01"].fn(c, {}) == []
    f = rules.RULES["S16"].fn(c, {})
    assert [(x.rule, x.subject_kind, x.subject, x.ci_id) for x in f] == [("S16", "ci", "2", 2)] and "sổ ghi FOC2145OLD1, Zabbix đo FOC2145NEW1" in f[0].title
    # same serial, or empty ledger serial → no S16
    assert rules.RULES["S16"].fn(_ctx([("a2", "sw-tor", "FOC2145NEW1")], [("19102", "sw-tor", [("FOC2145NEW1", None)])], {2: ("a2", z("name"))}), {}) == []
    assert rules.RULES["S16"].fn(_ctx([("a2", "sw-tor", None)], [("19102", "sw-tor", [("FOC2145NEW1", None)])], {2: ("a2", z("name"))}), {}) == []


def test_blank_ledger_serial_name_matched_stack_goes_to_s01():
    """C-19: S16 cannot report a ledger row without serial, so S01 keeps both stack serials."""
    from app.correlation import rules
    c = _ctx([("a2", "sw-core", None)], [("19102", "sw-core", [("FOC2145AAA1", 1), ("FOC2145BBB2", 2)])],
             {2: ("a2", [{"source": "z1", "hostid": "19102", "member": None, "matchedBy": "name"}])})
    assert sorted(f.subject for f in rules.RULES["S01"].fn(c, {})) == ["FOC2145AAA1", "FOC2145BBB2"]


def test_stale_zabbix_serial_is_not_running():
    """C-18: a serial Zabbix last read > 24 h ago does not make a removed device "running" (S03) nor an unknown one (S01)."""
    from app.correlation import rules
    dev = [("19101", "sw-old", [("FOC2145X0A1", None)])]
    cis = {1: ("a1", [{"source": "z1", "hostid": "19101", "member": None, "matchedBy": "serial"}])}
    assert [f.level for f in rules.RULES["S03"].fn(_ctx([("a1", "sw-old", "FOC2145X0A1")], dev, cis, removed=True), {})] == ["crit"]
    assert rules.RULES["S03"].fn(_ctx([("a1", "sw-old", "FOC2145X0A1")], dev, cis, age_hours=30, removed=True), {}) == []
    assert rules.RULES["S01"].fn(_ctx([("a9", "other", "FOC2145ZZZ9")], dev, {9: ("a9", None)}, age_hours=30), {}) == []


def test_match_component_row_never_names_device():
    """C-20: a child row (RD-7) sharing the parent's device_id does not make the name ambiguous."""
    rows = [{"id": 1, "device_id": "fw-01", "category": "network"}, {"id": 2, "device_id": "fw-01", "category": "network", "parent_id": 1}]
    got = devices.match(rows, [{"source": "z1", "hostid": "1", "host": "fw-01", "name": "fw-01", "serials": []}])
    assert list(got) == [1] and got[1][0]["matchedBy"] == "name"


def test_s04_s05_ignore_zbx_and_families_named():
    from app.correlation import rules
    z = [{"source": "z1", "hostid": "19101", "member": 1, "matchedBy": "serial"}]
    c = _ctx([("a1", "sw", "FOC2145X0A1")], [("19101", "sw", [("FOC2145X0A1", 1)])], {1: ("a1", z)})
    c.dc[0].model = "C9300"
    assert rules.RULES["S04"].fn(c, {}) == [] and rules.RULES["S05"].fn(c, {}) == []
    assert {r["family"] for r in c.serials} <= set(rules.SOURCE_NAMES)      # a family without a name would KeyError in S01 / S03 / S04


def _sync_with(monkeypatch, c, groups_hosts, parsed):
    """collector._sync_devices with fake device reads; returns (rows by hostid, state)."""
    monkeypatch.setattr(collector, "read_devices", lambda *a: parsed)
    with SessionLocal() as db:
        collector._sync_devices(db, c, {"version": "7.0", "hosts": groups_hosts}, __import__("datetime").datetime(2026, 12, 21))
        return {r.hostid: r for r in db.query(ZbxDevice).filter_by(source_key=c.key)}, db.get(ZbxSourceState, c.key)


def test_second_round_keeps_identity_and_missing_group_keeps_rows(monkeypatch):
    c = _demo(monkeypatch)
    hosts = [{"hostid": "1", "enabled": True, "groups": ["Network switchs"]}]
    full = {"1": {"model": "C9300", "vendor": "Cisco", "firmware": "16.6", "serials": [{"serial": "FOC1", "member": 1}], "components": [],
                  "level": None, "ports": {"total": 24, "up": 3, "down": 21, "bySpeed": {}}, "unknownN": 0, "measuredAt": 100}}
    thin = {"1": {"model": None, "vendor": None, "firmware": None, "serials": [], "components": [{"kind": "psu", "member": 1, "name": "P", "level": "ok", "text": "normal"}],
                  "level": "ok", "ports": {"total": 0, "up": 0, "down": 0, "bySpeed": {}}, "unknownN": 0, "measuredAt": 200}}
    try:
        with SessionLocal() as db:
            db.add(ZbxSourceState(source_key=c.key, name="z"))
            db.commit()
        _sync_with(monkeypatch, c, hosts, full)
        rows, st = _sync_with(monkeypatch, c, hosts, thin)
        r = rows["1"]
        assert (r.model, r.vendor, r.firmware) == ("C9300", "Cisco", "16.6") and json.loads(r.serials_json)[0]["serial"] == "FOC1"
        assert json.loads(r.ports_json)["total"] == 24 and r.level == "ok" and json.loads(r.components_json)[0]["kind"] == "psu"
        at = st.devices_at
        rows, st = _sync_with(monkeypatch, c, [{"hostid": "1", "enabled": True, "groups": ["Other"]}], {})
        assert rows["1"].model == "C9300" and st.devices_at == at and st.devices_note.startswith("Không host nào thuộc nhóm thiết bị đã khai: Network switchs")
    finally:
        _clean(c)


# ---------------------------------------------------------------- ZX-3: measured block + apply-measured
def _p(asset, matches, devs):
    return {x["field"]: (x["old"], x["new"]) for x in devices.proposals(asset, matches, devs)}


def _mm(by="name", member=None, hostid="9"):
    return [{"source": "z1", "hostid": hostid, "member": member, "matchedBy": by}]


def _pd(serials, model="C9300-24T", vendor="Cisco", hostid="9"):
    return [{"source": "z1", "hostid": hostid, "model": model, "vendor": vendor, "serials": [{"serial": s, "member": m} for s, m in serials]}]


def test_proposals():
    led = {"serial": "OLD1", "model": "C9300 24T", "brand": ""}
    # name match + different serial → serial; same model (punctuation / case) → none; empty brand → vendor
    assert _p(led, _mm(), _pd([("NEW1", None)])) == {"serial": ("OLD1", "NEW1"), "brand": ("", "Cisco")}
    assert _p({**led, "serial": " new1"}, _mm(), _pd([("NEW1", None)])) == {"brand": ("", "Cisco")}         # equal after norm_serial
    # stack: the matched member's serial; a serial-matched row with a ledger serial keeps it
    assert _p({**led, "serial": ""}, _mm("serial", 2), _pd([("A1", 1), ("A2", 2)]))["serial"] == ("", "A2")
    assert "serial" not in _p(led, _mm("serial", 2), _pd([("A1", 1), ("A2", 2)]))
    # two serials and no member → no serial proposal; two devices → nothing
    assert "serial" not in _p(led, _mm(), _pd([("A1", 1), ("A2", 2)]))
    assert devices.proposals(led, _mm() + _mm(hostid="10"), _pd([("N", None)]) + _pd([("M", None)], hostid="10")) == []
    # model differs; brand already set stays
    assert _p({"serial": "N", "model": "C9500", "brand": "Cisco Systems"}, _mm("serial"), _pd([("N", None)])) == {"model": ("C9500", "C9300-24T")}
    # C-27: a stack member row never gets the master's model
    assert "model" not in _p({"serial": "A2", "model": "C9300-48P", "brand": "Cisco"}, _mm("serial", 2), _pd([("A1", 1), ("A2", 2)]))


def _seed(member=None):
    from app.cmdb.models import Ci
    from app.models import DcAsset
    with SessionLocal() as db:
        a = DcAsset(asset_key="tag:ZX3", category="network", device_id="sw-zx3", serial="OLD1", serial_key="OLD1", model="C9500", brand="Cisco")
        db.add(a)
        db.add(ZbxSourceState(source_key="z1", name="Zabbix HSC"))
        db.add(ZbxHost(source_key="z1", hostid="9", host="SW-ZX3"))
        db.add(ZbxDevice(source_key="z1", hostid="9", vendor="Cisco", model="C9300-24T", serials_json=json.dumps([{"serial": "NEW1", "member": None}]),
                         components_json=json.dumps([{"kind": "psu", "member": 1, "name": "PSU 1", "level": "ok", "text": "normal"},
                                                     {"kind": "fan", "member": 1, "name": "Fan 1", "level": "crit", "text": "faulty"}]),
                         ports_json=json.dumps({"total": 24, "up": 3, "down": 21, "bySpeed": {"1G": 3}}), level="crit",
                         measured_at=__import__("datetime").datetime.utcnow()))
        db.add(Ci(type="dc_asset", name="sw-zx3", source_kind="dc_asset", source_key="tag:ZX3", attrs=json.dumps({"zabbix": _mm("name")}),
                  first_seen=__import__("datetime").datetime.utcnow(), last_seen=__import__("datetime").datetime.utcnow()))
        db.commit()
        return a.id


def _unseed():
    from app.cmdb.models import Ci
    from app.models import AuditLog, DcAsset
    with SessionLocal() as db:
        db.query(Ci).filter(Ci.source_key == "tag:ZX3").delete()
        db.query(DcAsset).filter(DcAsset.asset_key == "tag:ZX3").delete()
        db.query(ZbxDevice).filter_by(source_key="z1").delete()
        db.query(ZbxHost).filter_by(source_key="z1").delete()
        db.query(ZbxSourceState).filter_by(source_key="z1").delete()
        db.query(AuditLog).filter(AuditLog.action == "dc_assets.apply_measured").delete()
        db.commit()


def test_profile_measured_and_apply(app_, admin):  # noqa: F811
    from test_spend_opex import _login
    from app.models import AuditLog, DcAsset
    Base.metadata.create_all(engine)
    aid = _seed()
    try:
        p = admin.get(f"/api/assets/dc/{aid}/profile").json()["measured"]
        d = p["devices"][0]
        assert (d["host"], d["sourceName"], d["matchedBy"], d["level"], d["stale"]) == ("SW-ZX3", "Zabbix HSC", "name", "crit", False)
        assert [c["name"] for c in d["components"]] == ["Fan 1", "PSU 1"] and d["ports"]["up"] == 3 and d["measuredAt"].endswith("+00:00")
        assert {x["field"] for x in p["proposals"]} == {"serial", "model"} and p["canApply"] is True
        assert _login(app_, "viewer1").get(f"/api/assets/dc/{aid}/profile").json()["measured"]["canApply"] is False
        assert _login(app_, "editor1").post(f"/api/assets/dc/{aid}/apply-measured", json={"fields": ["serial"]}).status_code == 403
        url = f"/api/assets/dc/{aid}/apply-measured"
        # C-26: a value other than the one the admin saw → 409 (also with no `expect`)
        assert admin.post(url, json={"fields": ["serial"]}).status_code == 409
        assert admin.post(url, json={"fields": ["serial"], "expect": {"serial": "NEW0"}}).status_code == 409
        r = admin.post(url, json={"fields": ["serial", "asset_key", "x"], "expect": {"serial": "NEW1"}, "serial": "EVIL", "values": {"serial": "EVIL"}})
        assert r.status_code == 200 and r.json() == {"updated": ["serial"]}
        with SessionLocal() as db:
            a = db.get(DcAsset, aid)
            assert (a.serial, a.serial_key, a.asset_key, a.model) == ("NEW1", "NEW1", "tag:ZX3", "C9500")
            assert json.loads(db.query(AuditLog).filter_by(action="dc_assets.apply_measured").one().detail)["fields"] == {"serial": ["OLD1", "NEW1"]}
        assert admin.post(url, json={"fields": ["serial"], "expect": {"serial": "NEW1"}}).status_code == 409      # nothing left to apply
        assert admin.post(url, json={"fields": ["asset_key"]}).status_code == 400
        assert admin.post(f"/api/assets/dc/{aid}/apply-measured", json={"fields": "serial"}).status_code == 400
        assert admin.post("/api/assets/dc/987654/apply-measured", json={"fields": ["serial"]}).status_code == 404
    finally:
        _unseed()


def test_profile_measured_none_and_stale(app_, admin):  # noqa: F811
    import datetime as dt
    from app.models import DcAsset
    Base.metadata.create_all(engine)
    aid = _seed()
    try:
        with SessionLocal() as db:
            db.get(DcAsset, aid)
            db.query(ZbxDevice).filter_by(source_key="z1").update({"measured_at": dt.datetime.utcnow() - dt.timedelta(hours=30)})
            db.commit()
        m = admin.get(f"/api/assets/dc/{aid}/profile").json()["measured"]
        d = m["devices"][0]
        assert d["stale"] is True and d["level"] is None
        # C-25: an old reading proposes nothing and cannot be applied
        assert m["proposals"] == []
        assert admin.post(f"/api/assets/dc/{aid}/apply-measured", json={"fields": ["serial"], "expect": {"serial": "NEW1"}}).status_code == 409
    finally:
        _unseed()
    with SessionLocal() as db:
        db.add(DcAsset(asset_key="tag:ZX3b", category="network", device_id="x", serial="S", serial_key="S"))
        db.commit()
    try:
        with SessionLocal() as db:
            bid = db.query(DcAsset.id).filter_by(asset_key="tag:ZX3b").scalar()
        assert admin.get(f"/api/assets/dc/{bid}/profile").json()["measured"] is None
    finally:
        with SessionLocal() as db:
            db.query(DcAsset).filter(DcAsset.asset_key == "tag:ZX3b").delete()
            db.commit()
