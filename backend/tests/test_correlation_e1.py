"""Đợt E1: canonical keys (junk serial, identity IP, virtual MAC), every NIC from vCenter, net_iface replace per source."""
import datetime as dt
import types

from app.cmdb.builder import Graph, _physical
from app.correlation import net
from app.correlation.models import NetIface
from app.database import SessionLocal
from app.shared.identity import ip_for_identity, is_junk_serial, usable_serial
from app.storage import netapp, pure
from app.vcenter.client import host_vnics, vm_nics
from test_spend_opex import app_  # noqa: F401  (fixture: app started, schema created)


def test_junk_serials():
    for v in ("To Be Filled By O.E.M.", "Default string", "0000000", "N/A", "123", "", None, "System Serial Number"):
        assert is_junk_serial(v), v
    for v in ("7FHKZ53", "CZJ1234567", "PCHFL1A2B3C"):
        assert not is_junk_serial(v) and usable_serial(v) == v
    assert usable_serial("  7fhkz53 ") == "7FHKZ53"


def test_identity_ip():
    assert ip_for_identity("10.1.2.3") == "10.1.2.3"
    assert ip_for_identity("2001:db8::1") == "2001:db8::1"
    for v in ("169.254.10.1", "fe80::1", "127.0.0.1", "0.0.0.0", "224.0.0.5", "::1", "abc", None):
        assert ip_for_identity(v) is None, v


def _o(**kw):
    return types.SimpleNamespace(**kw)


def test_vm_nics_from_guest_net():
    guest_net = [
        _o(network="VM Network", macAddress="00:50:56:AA:00:01", deviceConfigId=4000,
           ipConfig=_o(ipAddress=[_o(ipAddress="10.1.2.3"), _o(ipAddress="fe80::250:56ff:feaa:1")])),
        _o(network="Backup", macAddress="00:50:56:AA:00:02", deviceConfigId=4001, ipConfig=None, ipAddress=["172.16.0.9"]),
        _o(network=None, macAddress=None, deviceConfigId=4002, ipConfig=None, ipAddress=[]),        # empty → dropped
    ]
    assert vm_nics(guest_net) == [
        {"nic": "VM Network", "mac": "00:50:56:aa:00:01", "ips": ["10.1.2.3"], "key": 4000},             # link-local dropped
        {"nic": "Backup", "mac": "00:50:56:aa:00:02", "ips": ["172.16.0.9"], "key": 4001}]
    many = [_o(network=f"n{i}", macAddress=f"00:50:56:00:00:{i:02x}", ipConfig=None, ipAddress=[]) for i in range(20)]
    assert len(vm_nics(many)) == 8
    many.append(_o(network="PG-1", macAddress="00:50:56:00:01:00", deviceConfigId=4000, ipConfig=None, ipAddress=["10.1.2.4"]))
    assert vm_nics(many)[0]["nic"] == "PG-1"            # a real card is never cut by the interfaces a container host makes


def test_host_vnics_roles():
    vnics = [_o(device="vmk0", spec=_o(ip=_o(ipAddress="10.10.0.21"), mac="00:50:56:6a:00:01")),
             _o(device="vmk1", spec=_o(ip=_o(ipAddress="10.11.0.21"), mac="00:50:56:6a:00:02", mtu=9000))]
    cfg = [_o(nicType="management", selectedVnic=["management.key-vim.host.VirtualNic-vmk0"]),
           _o(nicType="vmotion", selectedVnic=["vmotion.key-vim.host.VirtualNic-vmk1"])]
    assert host_vnics(vnics, cfg) == [
        {"nic": "vmk0", "mac": "00:50:56:6a:00:01", "ip": "10.10.0.21", "mtu": None, "roles": ["management"]},
        {"nic": "vmk1", "mac": "00:50:56:6a:00:02", "ip": "10.11.0.21", "mtu": 9000, "roles": ["vmotion"]}]


def test_junk_serial_never_makes_a_physical_server():
    g = Graph()
    assert _physical(g, "To Be Filled By O.E.M.", "host") is None
    assert _physical(g, "TOBEFILLEDBYOEM", "host") is None
    assert _physical(g, "7FHKZ53", "host") is not None
    assert [i for i in g.cis if i[0] == "physical_server"] == [("physical_server", "hardware", "7FHKZ53")]


def test_storage_controller_serials():
    p = pure.parse([{"name": "fa1"}], [], [{"name": "CT0", "model": "FA-X70R3", "mode": "primary"}],
                   [{"name": "CT0", "type": "controller", "serial": "PCHFL0001"}, {"name": "CH0", "type": "chassis", "serial": "PCHFL9"}],
                   [], [])
    assert p["array"]["controllers"][0]["serial"] == "PCHFL0001"
    n = netapp.parse({}, [{"name": "n1", "model": "AFF-A400", "state": "up", "serial_number": "721234000123"}], [], [], [], [], [], [])
    assert n["array"]["controllers"][0]["serial"] == "721234000123"


def test_net_rows_and_replace_per_source(app_):
    hosts = [{"host": "esx01", "vnics": [{"nic": "vmk0", "mac": "00:50:56:6a:00:01", "ip": "10.10.0.21", "roles": ["management"]}]}]
    vms = [{"vm": "app01", "instanceUuid": "u-1", "ipAddress": "10.1.2.3",
            "nics": [{"nic": "VM Network", "mac": "00:50:56:aa:00:01", "ips": ["10.1.2.3", "10.1.2.4"]}]},
           {"vm": "old01", "instanceUuid": None, "ipAddress": "10.1.9.9"}]             # no "nics": primary IP only
    rows = net.from_inventory(hosts, vms)
    assert [(r["owner_kind"], r["owner_ref"], r["role"], r["ip"]) for r in rows] == [
        ("host", "esx01", "mgmt", "10.10.0.21"), ("vm", "u-1", "guest", "10.1.2.3"), ("vm", "u-1", "guest", "10.1.2.4"),
        ("vm", "old01", "guest", "10.1.9.9")]
    now = dt.datetime(2026, 11, 27, 8, 0)
    with SessionLocal() as db:
        db.query(NetIface).filter(NetIface.source_key.in_(["e1a", "e1b"])).delete(synchronize_session=False)
        net.store(db, "vcenter", "e1a", rows, now)
        net.store(db, "vcenter", "e1b", rows[:1], now)
        db.commit()
        net.store(db, "vcenter", "e1a", rows[:2], now)          # next sync replaces
        net.store(db, "vcenter", "e1b", None, now)              # source not read: kept
        db.commit()
        assert db.query(NetIface).filter_by(source_key="e1a").count() == 2
        assert db.query(NetIface).filter_by(source_key="e1b").count() == 1


def test_net_store_is_set_based_for_mixed_rows():
    from sqlalchemy import create_engine, event
    from sqlalchemy.orm import sessionmaker
    from app.correlation import net
    from app.database import Base
    eng = create_engine("sqlite://")
    Base.metadata.create_all(eng)
    stmts = []
    event.listen(eng, "before_cursor_execute", lambda *a: stmts.append(a[2]) if a[2].lstrip().upper().startswith("INSERT") else None)
    db = sessionmaker(bind=eng)()
    rows = [{"owner_kind": "vm", "owner_ref": f"u{i}", "owner_name": f"vm{i}", "role": "guest", "nic": None,
             **({"ip": f"10.0.0.{i % 250}"} if i % 2 else {}), **({"mac": f"aabbccdd{i:04x}"} if i % 3 else {})} for i in range(300)]
    assert net.store(db, "vcenter", "vc1", rows, dt.datetime(2026, 11, 1)) == 300
    db.commit()
    assert len(stmts) <= 3
    assert db.query(net.NetIface).count() == 300
