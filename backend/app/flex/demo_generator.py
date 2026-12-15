"""Demo Flex Appliance (DEMO mode, rule 2): one 5360 node with a failed PSU and a degraded disk, one shelf of 24 healthy
disks, storage 1 PB / 620 TB allocated, NetBackup primary / media / MSDP instances. Same shape as client.collect
(raw hardware documents, parsed by flex/parse.py)."""
import time
from typing import Any, Dict, List

from . import FlexConfig
from .parse import parse_instance, parse_node, parse_services, parse_storage

NODE = "flex-demo-n1"
TB = 10 ** 12


def _comp(cid: str, state: str, status: str = "Present", **props: str) -> Dict[str, Any]:
    return {"id": cid, "properties": {"State": state, "Status": status, **props}}


def _types() -> List[Dict[str, Any]]:
    return [
        {"type": "Fan", "components": [_comp(f"System Fan {i}", "OK") for i in range(1, 7)]},
        {"type": "Power", "components": [_comp("Power Supply 1", "OK"), _comp("Power Supply 2", "Failed", "Not Present")]},
        {"type": "Disk", "components": [_comp(f"Disk {i}", "Degraded" if i == 7 else "OK", Slot=str(i)) for i in range(1, 13)]},
        {"type": "Network", "components": [_comp(f"NIC {i}", "OK", Speed="25000") for i in range(1, 5)]},
        {"type": "Temperature", "components": [_comp(f"Temp {i}", "OK", Reading=str(30 + i)) for i in range(1, 4)]},
    ]


def _hardware(only_faults: bool, cached: float) -> Dict[str, Any]:
    def keep(types):
        out = [{"type": t["type"], "components": [c for c in t["components"] if c["properties"]["State"] != "OK"]}
               for t in types]
        return [t for t in out if t["components"]]
    shelf = [{"type": "Disk", "components": [_comp(f"Disk {i}", "OK", Slot=str(i)) for i in range(1, 25)]}]
    appliance = [{"id": "appliance", "properties": {"shelfId": "0"}, "types": keep(_types()) if only_faults else _types()}]
    rbods = [{"id": "1", "properties": {"shelfId": "1"}, "types": keep(shelf) if only_faults else shelf}]
    return {"hostname": NODE, "last-cached": cached, "last-responded": cached,
            "appliance": appliance, "rbods": [r for r in rbods if r["types"]], "ebods": [], "jbods": []}


def collect(cfg: FlexConfig) -> Dict[str, Any]:
    cached = time.time() - 300
    node = parse_node({"name": NODE, "serial-number": "DEMOFLEX5360", "state": "RUNNING", "version": "6.0", "ipaddress": "10.250.0.11",
                       "firmware-version": "-", "bios-version": "BIOS-2.1", "ipmi": {"ip-addresses": ["10.250.0.21"]}})
    node.update(hardware=_hardware(False, cached), faults=_hardware(True, cached), note=None, error=None,
                services=parse_services({"local-svc": [{"service-name": "autosupport-client", "state": 2, "description": "AutoSupport monitor"}],
                                         "enabled": True, "last-checked": cached}))
    storage = parse_storage({"capacity": 1000 * TB, "reserved": 40 * TB, "allocated": 620 * TB, "available": 340 * TB,
                             "enclosures": [{"id": "0", "capacity": 500 * TB, "internal": True, "primary": True},
                                            {"id": "1", "capacity": 500 * TB, "internal": False, "primary": False}]})
    def inst(i, host, app, typ, ip, immutable=False):
        return {"id": f"i-{i}", "name": host.split(".")[0], "hostname": host, "application-name": app, "type": typ,
                "version": "11.0", "display-version": "", "current-state": 0, "immutable-storage": immutable,
                "state": [{"node": NODE, "status": "ONLINE", "message": "Running"}],
                "networks": [{"nic": "eth1", "ipaddress": ip}],
                "volumes": [{"id": "logs", "type": "log", "name": "Log storage", "mnt_pnt": "/mnt/nblogs", "size": 262144000,
                             "immutable": False},
                            {"id": "msdpdata", "type": "data", "name": "Data storage", "mnt_pnt": "/mnt/msdp",
                             "size": 600 * 10 ** 6, "immutable": immutable}]}
    inst = [inst(1, "nbu.demo.local", "NetBackupMaster", "NetBackup Primary Server", "10.250.0.31"),
            inst(2, "media01.demo.local", "NetBackupMedia", "NetBackup Media Server", "10.250.0.32"),
            inst(3, "uss01.demo.local", "USSEngine", "NetBackup WORM Storage Server", "10.250.0.33", True)]
    return {"nodes": [node], "storage": storage, "instances": [parse_instance(i) for i in inst], "note": None,
            "tokenExpiresAt": None}


