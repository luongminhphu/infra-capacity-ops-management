"""Đợt E3: reconciliation rules with concrete numbers (one positive + one negative case each) and the finding lifecycle."""
import datetime as dt
from types import SimpleNamespace as NS

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.correlation import engine, index, rules
from app.correlation.index import _row
from app.correlation.models import XcheckFinding
from app.database import Base

NOW = dt.datetime(2026, 11, 27, 8, 0)
DAY = dt.timedelta(days=1)


def ctx(**kw):
    c = index.Ctx(now=NOW)
    c.configured = {"virtualization": ["vc1"], "hardware": ["ome1"]}
    c.ok = {("virtualization", "vc1"), ("hardware", "ome1")}
    c.fam_ok = {"virtualization": True, "hardware": True, "asset": True, "finance": True}
    for k, v in kw.items():
        setattr(c, k, v)
    return c


def run(rid, c, **params):
    return rules.RULES[rid].fn(c, {**rules.RULES[rid].params, **params})


def host(sk, name="esx01", model="PowerEdge R750", ci=None):
    return _row(sk, "device", "virtualization", "vc1", "host", f"vc1:{name}", name, model, ci)


def dc(sk, ref="DC-1", removed=False, category="server", model="R750", acquired=None):
    return _row(sk, "device", "asset", "DC", "dc_asset", ref, ref, model, None, category=category, removed=removed or None,
                acquiredOn=acquired)


def binding(ip, ci, role="guest", ended=None, first=NOW - 40 * DAY, last=NOW, source="virtualization", label="x"):
    return NS(ip=ip, ci_id=ci, role=role, ended_at=ended, first_seen=first, last_seen=last, source=source, source_key="vc1",
              label=label)


def test_s01_running_not_in_asset_sheet():
    c = ctx(serials=[host("7FHKZ53"), host("9QWXY63", "esx02"), dc("9QWXY63")], dc=[object()])
    assert [f.subject for f in run("S01", c)] == ["7FHKZ53"]
    assert run("S01", ctx(serials=[host("7FHKZ53")], dc=[])) is None          # no asset sheet → cannot judge


def test_s02_asset_unseen_for_31_days_but_not_29():
    sk = ("ABC1234", "dc_asset", "DC-1")
    c = ctx(serials=[dc("ABC1234")], db_first={sk: NOW - 60 * DAY}, db_running_last={"ABC1234": NOW - 31 * DAY})
    assert [f.rule for f in run("S02", c)] == ["S02"]
    c.db_running_last = {"ABC1234": NOW - 29 * DAY}
    assert run("S02", c) == []
    c.fam_ok["hardware"] = False                                              # OME down: do not accuse the asset
    c.db_running_last = {}
    assert run("S02", c) == []


def test_s03_removed_but_running_is_crit():
    f = run("S03", ctx(serials=[host("7FHKZ53"), dc("7FHKZ53", removed=True)]))
    assert [(x.subject, x.level) for x in f] == [("7FHKZ53", "crit")]
    assert run("S03", ctx(serials=[host("7FHKZ53"), dc("7FHKZ53")])) == []


def test_s04_model_mismatch_ignores_vendor_words():
    assert run("S04", ctx(serials=[host("7FHKZ53", model="PowerEdge R750"), dc("7FHKZ53", model="Dell R750")])) == []
    f = run("S04", ctx(serials=[host("7FHKZ53", model="PowerEdge R750"), dc("7FHKZ53", model="R740")]))
    assert len(f) == 1 and "R740" in f[0].title


def test_s05_one_serial_two_hosts():
    f = run("S05", ctx(serials=[host("7FHKZ53", "esx01"), host("7FHKZ53", "esx02")]))
    assert [(x.level, "(vCenter)" in x.title) for x in f] == [("bad", True)]
    assert run("S05", ctx(serials=[host("7FHKZ53")])) == []


def _opex(sk, end="2027-12-31", group="hw_warranty", host_name=None):
    return _row(sk, "device", "finance", "opex", "opex_asset", f"OPX-1:{sk}", "OPX-2026-0001", None, None, group=group,
                end=end, hostName=host_name)


def test_s06_paid_warranty_for_unknown_machine_only_when_every_source_ok():
    c = ctx(serials=[_opex("GHOST01"), _opex("7FHKZ53"), host("7FHKZ53")])
    assert [f.subject for f in run("S06", c)] == ["GHOST01"]
    assert run("S06", ctx(serials=[_opex("GHOST01", end="2025-01-01")])) == []        # expired Opex: not paying any more
    c.fam_ok["hardware"] = False
    assert run("S06", c) is None                                                      # paused, open findings kept


def test_s07_opex_host_differs():
    f = run("S07", ctx(serials=[host("7FHKZ53", "esx01.corp.local"), _opex("7FHKZ53", host_name="esx09")]))
    assert len(f) == 1 and "esx09" in f[0].title
    assert run("S07", ctx(serials=[host("7FHKZ53", "esx01.corp.local"), _opex("7FHKZ53", host_name="ESX01")])) == []


def test_s08_placeholder_serial_of_an_ok_source():
    c = ctx(junk=[{"source": "virtualization", "sourceKey": "vc1", "ref": "esx07", "label": "esx07", "value": "TOBEFILLEDBYOEM"}])
    assert [f.subject for f in run("S08", c)] == ["vc1:esx07"]
    c.ok = set()
    assert run("S08", c) == []


def test_s09_acquired_vs_ship_date_91_days():
    ome = _row("7FHKZ53", "device", "hardware", "ome1", "ome_device", "ome1:1", "x", "R750", None, shipDate="2023-01-01")
    assert [f.level for f in run("S09", ctx(serials=[ome, dc("7FHKZ53", acquired="2023-04-02")]))] == ["info"]   # 91 days
    assert run("S09", ctx(serials=[ome, dc("7FHKZ53", acquired="2023-03-31")])) == []                         # 89 days


def test_s14_predictive_disk_under_warranty():
    disk = _row("WBN0ABCD", "component", "hardware", "ome1", "ome_disk", "ome1:1:0", "Ổ 0:1:1", "SSD", 42, predictive=True)
    c = ctx(serials=[disk], serial_ci={"7FHKZ53": 42}, dell={"7FHKZ53": {"end": dt.date(2028, 3, 1)}})
    f = run("S14", c)
    assert [(x.level, x.ci_id) for x in f] == [("crit", 42)] and "01/03/2028" in f[0].title
    c.dell = {"7FHKZ53": {"end": dt.date(2026, 1, 1)}}
    assert run("S14", c) == []


def test_s15_component_moved_recently():
    c = ctx(db_components={"MEM01": [(1, NOW - 100 * DAY), (2, NOW - 3 * DAY)]})
    assert [f.rule for f in run("S15", c)] == ["S15"]
    c.db_components = {"MEM01": [(1, NOW - 100 * DAY), (2, NOW - 30 * DAY)]}
    assert run("S15", c) == []


def test_i01_two_cis_same_ip_but_not_two_nics_of_one_vm():
    c = ctx(bindings=[binding("10.1.2.3", 1), binding("10.1.2.3", 2)])
    assert [(f.subject, f.level) for f in run("I01", c)] == [("10.1.2.3", "bad")]
    assert run("I01", ctx(bindings=[binding("10.1.2.3", 1), binding("10.1.2.3", 1, role="mgmt")])) == []
    assert run("I01", ctx(bindings=[binding("10.1.2.3", 1), binding("10.1.2.3", 9, role="backup")])) == []   # client = VM IP


def test_i02_idrac_equals_guest_ip():
    c = ctx(bindings=[binding("10.30.10.11", 5, role="idrac", source="hardware"), binding("10.30.10.11", 6)])
    assert [f.rule for f in run("I02", c)] == ["I02"]


def test_i03_ip_changed_owner_6_days_ago_not_8():
    c = ctx(bindings=[binding("10.0.0.5", 1, ended=NOW - 6 * DAY), binding("10.0.0.5", 2)])
    assert [f.ci_id for f in run("I03", c)] == [2]
    c.bindings[0].ended_at = NOW - 8 * DAY
    assert run("I03", c) == []


def test_i04_backup_client_ip_now_on_another_vm():
    c = ctx(bindings=[binding("10.0.0.7", 1, ended=NOW - 5 * DAY), binding("10.0.0.7", 2),
                      binding("10.0.0.7", 9, role="backup", source="backup")])
    assert [f.subject for f in run("I04", c)] == ["10.0.0.7"]


def test_i05_vm_on_with_tools_but_no_ip():
    c = ctx(vms=[{"vm": "a", "instanceUuid": "U1", "isPoweredOn": True, "toolsStatus": "guestToolsRunning"},
                 {"vm": "b", "instanceUuid": "U2", "isPoweredOn": True, "toolsStatus": "guestToolsNotRunning"}],
            uuid_ci={"u1": 1, "u2": 2}, bindings=[])
    assert [f.ci_id for f in run("I05", c)] == [1]


def test_i07_backup_client_matching_two_vms():
    c = ctx(links=[(1, 9, "protected_by", "weak"), (2, 9, "protected_by", "weak"), (3, 8, "protected_by", "weak")])
    assert [f.ci_id for f in run("I07", c)] == [9]


def _ipam(ip, hostname=None, serial=None, mac=None, alive=None):
    return NS(ip=ip, hostname=hostname, serial=serial, mac=mac, alive=alive)


def test_i08_used_inside_ipam_network_but_not_declared():
    c = ctx(ipam_hosts=[_ipam("10.1.2.9")], ipam_nets=[NS(cidr="10.1.2.0/24")],
            bindings=[binding("10.1.2.3", 1), binding("10.9.9.9", 2), binding("10.1.2.9", None, role="declared", source="ipam")])
    assert [f.subject for f in run("I08", c)] == ["10.1.2.3"]                  # 10.9.9.9 is outside every network: I12


def test_i09_declared_unused_31_days():
    c = ctx(ipam_hosts=[_ipam("10.1.2.9", alive="down")],
            bindings=[binding("10.1.2.9", None, role="declared", source="ipam", first=NOW - 60 * DAY),
                      binding("10.1.2.9", 3, ended=NOW - 31 * DAY, last=NOW - 31 * DAY)])
    assert [f.subject for f in run("I09", c)] == ["10.1.2.9"]
    c.bindings[1].ended_at = c.bindings[1].last_seen = NOW - 29 * DAY
    assert run("I09", c) == []


def test_i10_and_i11_ipam_name_serial_mac():
    c = ctx(ipam_hosts=[_ipam("10.30.10.11", hostname="idrac-old.corp", serial="OLD0001")],
            cis={5: {"name": "7FHKZ53", "attrs": {"omeName": "idrac-7fhkz53"}}}, serial_ci={"7FHKZ53": 5},
            bindings=[binding("10.30.10.11", 5, role="idrac", source="hardware")])
    assert [f.subject for f in run("I10", c)] == ["10.30.10.11"]
    assert [f.subject for f in run("I11", c)] == ["10.30.10.11|serial"]
    c.ipam_hosts = [_ipam("10.30.10.11", hostname="idrac-7fhkz53", serial="7FHKZ53")]
    assert run("I10", c) == [] and run("I11", c) == []


def test_i12_outside_every_network():
    c = ctx(ipam_nets=[NS(cidr="10.1.0.0/16")], bindings=[binding("10.1.2.3", 1), binding("172.16.0.1", 2)])
    assert [f.subject for f in run("I12", c)] == ["172.16.0.1"]


def _graph():
    # VM 11, 12, 13 on host 21 → server 31; VM 14 on host 22 → server 32
    links = [(11, 21, "hosted_on", "strong"), (12, 21, "hosted_on", "strong"), (13, 21, "hosted_on", "strong"),
             (14, 22, "hosted_on", "strong"), (21, 31, "runs_on", "strong"), (22, 32, "runs_on", "strong")]
    cis = {i: {"name": f"ci{i}", "attrs": {"powerOn": True}} for i in (11, 12, 13, 14, 21, 22, 31, 32)}
    return links, cis


def test_x01_failed_server_runs_critical_system():
    c = ctx(critical={"7FHKZ53": {"systems": [{"code": "SYS-0001", "name": "Core", "criticality": 1}], "vms": 3}},
            hw_status={"7FHKZ53": "crit"}, serial_ci={"7FHKZ53": 31})
    assert [(f.level, f.ci_id) for f in run("X01", c)] == [("crit", 31)]
    c.hw_status = {"7FHKZ53": "bad"}
    assert run("X01", c) == []


def test_x02_three_of_four_vms_on_one_server_is_75_percent():
    links, cis = _graph()
    sys1 = {"code": "SYS-0001", "name": "Core", "criticality": 1, "hasOwner": True}
    c = ctx(links=links, cis=cis, systems={11: sys1, 12: sys1, 13: sys1, 14: sys1})
    f = run("X02", c)
    assert len(f) == 1 and "3/4" in f[0].title and f[0].ci_id == 31
    assert run("X02", c, pct=80) == []
    c.systems = {11: sys1, 12: sys1}                                    # both VMs of the system on one server
    assert "2/2" in run("X02", c)[0].title
    c.systems = {11: sys1, 14: sys1}                                    # one on each of two servers: nothing better to do
    assert run("X02", c) == []
    assert run("X02", c, pct=30) == []


def test_x03_server_without_any_owner():
    links, cis = _graph()
    c = ctx(links=links, cis=cis, systems={14: {"code": "S", "name": "n", "criticality": 3, "hasOwner": True}})
    assert [f.ci_id for f in run("X03", c)] == [31]


# ---------------------------------------------------------------- lifecycle
@pytest.fixture()
def db(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 'xr.db'}")
    Base.metadata.create_all(eng)
    s = sessionmaker(bind=eng)()
    yield s
    s.close()
    eng.dispose()


def F(sub="10.1.2.3"):
    return rules.Finding("I01", "ip", sub, "bad", f"IP {sub} trùng")


def test_finding_lifecycle_resolve_reopen_pause_ignore(db):
    f = F()
    assert engine.store(db, {f.code: f}, set(), NOW)["new"] == 1
    assert engine.store(db, {}, {"I01"}, NOW + DAY)["resolved"] == 0           # rule paused: stays open
    assert engine.store(db, {}, set(), NOW + 2 * DAY)["resolved"] == 1
    assert engine.store(db, {f.code: f}, set(), NOW + 3 * DAY)["reopened"] == 1  # same code reopened
    row = db.query(XcheckFinding).one()
    assert row.state == "open" and row.code == f.code and row.code.startswith("I01-") and len(row.code) == 9
    row.state, row.ignored_until = "ignored", NOW + 10 * DAY
    db.commit()
    engine.store(db, {f.code: f}, set(), NOW + 5 * DAY)
    assert db.query(XcheckFinding).one().state == "ignored"
    engine.store(db, {f.code: f}, set(), NOW + 11 * DAY)                        # ignore expired → open again
    assert db.query(XcheckFinding).one().state == "open"


def test_codes_are_stable_and_warranty_codes_unchanged():
    from app.hardware import warranty
    assert F().code == F().code and F().code != F("10.1.2.4").code
    assert warranty.code("no_opex", "7FHKZ53").startswith("WNOP-") and len(warranty.code("no_opex", "7FHKZ53")) == 10


def test_settings_roundtrip(db):
    cfg = engine.save_config(db, {"S02": {"on": False, "days": 45}, "I01": {"days": 99}, "ZZZ": {"on": False}})
    assert cfg["S02"] == {"on": False, "days": 45} and cfg["I01"] == {"on": True}
    assert engine.config(db)["S02"]["days"] == 45
    found, paused, off = engine.evaluate(ctx(), engine.config(db))
    assert "S02" in off and "S02" not in paused


# ---------------------------------------------------------------- X06 (VM created / removed without a ServiceDesk request)
def _x06(changes, links=None, backfilled=True, itsm=True, **params):
    c = ctx(vm_changes=changes, itsm_links=links or {}, itsm_backfilled=backfilled,
            cis={7: {"id": 7, "type": "vm", "name": "app01", "attrs": {"vcenterKey": "vc1"}}},
            vms=[{"vm": "app01", "vcenterKey": "vc1", "ipAddress": "10.0.0.7"}])
    c.configured["itsm"] = ["sdp1"] if itsm else []
    return run("X06", c, **params)


T = NOW - 3 * DAY


def test_x06_created_with_and_without_request():
    assert _x06([(7, "vm_created", T, "ops", "app01")], {7: [("new_vm", T - DAY, None)]}) == []
    got = _x06([(7, "vm_created", T, "ops", "app01")], {7: [("resize", T - DAY, None)]})
    assert [(f.subject, f.ci_id) for f in got] == [(f"7|vm_created|{T:%Y-%m-%d}", 7)]
    assert "10.0.0.7" in got[0].title and "app01" in got[0].title
    assert len(_x06([(7, "vm_created", T, "ops", "app01")])) == 1                 # weak links are not loaded: no link at all


def test_x06_removed_window_and_grace():
    ok = {7: [("decommission", T - 2 * DAY, T - DAY)]}
    assert _x06([(7, "vm_removed", T, "ops", "app01")], ok) == []
    late = {7: [("decommission", T - 40 * DAY, T - 25 * DAY)]}                    # removed 22 days after resolved
    assert len(_x06([(7, "vm_removed", T, "ops", "app01")], late)) == 1
    assert "đã xoá" in _x06([(99, "vm_removed", T, "ops", "gone")])[0].title


def test_x06_skips_system_and_vcls_and_old():
    assert _x06([(7, "vm_created", T, None, "app01"), (7, "vm_created", T, "ops", "vCLS-123"),
                 (7, "vm_created", NOW - 40 * DAY, "ops", "app01")]) == []


def test_x06_not_configured_and_backfilling():
    assert _x06([(7, "vm_created", T, "ops", "app01")], itsm=False) == []
    assert _x06([(7, "vm_created", T, "ops", "app01")], backfilled=False) is None


def test_x06_code_changes_with_newest_day():
    a = _x06([(7, "vm_created", T, "ops", "app01")])[0]
    b = _x06([(7, "vm_created", T, "ops", "app01"), (7, "vm_created", T + DAY, "ops", "app01")])[0]
    assert a.code != b.code and b.subject.endswith((T + DAY).strftime("%Y-%m-%d"))


def test_x06_load_itsm_from_db(db):
    from app.events.models import ChangeLog
    from app.itsm.models import ItsmRequest, ItsmRequestCi, ItsmSourceState
    db.add_all([ItsmSourceState(source_key="sdp1", name="SDP", backfill_done=True),
                ItsmSourceState(source_key="gone", name="Removed", backfill_done=False)])
    for i, ci in enumerate((1, 2, 3), 1):
        db.add(ChangeLog(at=T, vcenter_key="vc1", vc_event_id=i, ci_id=ci, kind="vm_created", user_name="ops", object_name=f"vm{ci}"))
    db.add(ItsmRequest(id=10, source_key="sdp1", req_id="R1", kind="new_vm", created_at=T - DAY))
    db.add_all([ItsmRequestCi(request_id=10, line_no=1, ci_id=1, match="strong", matched_by="name"),
                ItsmRequestCi(request_id=10, line_no=2, ci_id=2, match="weak", matched_by="short_name")])
    db.commit()
    c = ctx()
    c.configured["itsm"] = ["sdp1"]
    index._load_itsm(db, c)
    assert c.itsm_backfilled is True                         # the removed source is ignored
    got = run("X06", c)
    assert sorted(f.ci_id for f in got) == [2, 3]            # strong link covers ci 1; weak does not cover ci 2


def test_x06_title_removed_and_vn_date():
    c = ctx(vm_changes=[(7, "vm_created", dt.datetime(2026, 11, 20, 18, 0), "ops", "app01")], itsm_links={},
            cis={7: {"id": 7, "type": "vm", "name": "app01", "attrs": {"vcenterKey": "vc1"}}}, vms=[])
    c.configured["itsm"] = ["sdp1"]
    t = run("X06", c)[0]
    assert "đã xoá" in t.title and "21/11/2026" in t.title and t.subject.endswith("2026-11-20")


def test_x06_days_clamped():
    got = _x06([(7, "vm_created", NOW - 120 * DAY, "ops", "app01")], days=365)
    assert got == []


def test_appeared_ignores_reregistration(db):
    from app.events.models import ChangeLog
    from app.itsm.link import appeared
    db.add(ChangeLog(at=T, vcenter_key="vc1", vc_event_id=1, ci_id=1, kind="vm_created", detail='{"eventType": "VmRegisteredEvent"}'))
    db.add(ChangeLog(at=T + DAY, vcenter_key="vc1", vc_event_id=2, ci_id=1, kind="vm_created", detail='{"eventType": "VmClonedEvent"}'))
    db.commit()
    assert appeared(db, {1: ("vc1", "vm1")}, [1]) == {1: T + DAY}


def test_every_rule_is_allowed_by_the_check_constraint():
    from app.correlation.models import FINDING_RULES
    assert set(rules.RULES) <= set(FINDING_RULES)


def test_x06_finding_is_stored_by_the_engine(db):
    c = ctx(vm_changes=[(7, "vm_created", T, "ops", "app01")], itsm_links={}, itsm_backfilled=True,
            cis={7: {"id": 7, "type": "vm", "name": "app01", "attrs": {"vcenterKey": "vc1"}}},
            vms=[{"vm": "app01", "vcenterKey": "vc1", "ipAddress": "10.0.0.7"}])
    c.configured["itsm"] = ["sdp1"]
    c.fam_ok["itsm"] = True
    found, _paused, _off = engine.evaluate(c, {"X06": {"on": True, **rules.RULES["X06"].params}})
    assert [f.rule for f in found.values()] == ["X06"]
    assert engine.store(db, found, set(), NOW)["new"] == 1               # no CHECK violation / rollback
    assert db.query(XcheckFinding).one().rule == "X06"
