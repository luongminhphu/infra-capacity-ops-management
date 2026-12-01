"""DEMO Zabbix (rule 2): one host per demo-vCenter VM (name + IP), parsed by the real parser, with the cases the
reconciliation must show: some VMs missing, one disabled host, one discovery host (flags 4, name = VM name), one bad
interface, one active-agent-only host (availability unknown), one VIP host carrying the IP of an unmonitored VM, one host with serial / MAC."""
from typing import Any, Dict, List

from . import MonitoringConfig
from .zabbix import parse_host


def _demo_vms() -> List[Dict[str, Any]]:
    from ..config import get_settings
    from ..vcenter import demo_generator as vdemo
    out = []
    for vc in get_settings().vcenters():
        if vc.demo and getattr(vc, "platform", "vmware") == "vmware":
            out += vdemo.collect_inventory(vc)[1]
    return out


def _iface(ip: str, available: str = "1", itype: str = "1") -> Dict[str, Any]:
    return {"interfaceid": "0", "ip": ip, "dns": "", "useip": "1", "main": "1", "type": itype, "available": available}


def collect(cfg: MonitoringConfig) -> Dict[str, Any]:
    vms = [v for v in _demo_vms() if v.get("ipAddress")]
    raw: List[Dict[str, Any]] = []
    dropped = None
    for i, v in enumerate(vms):
        if i % 8 == 7:
            dropped = dropped or v                                    # VM not monitored
            continue
        raw.append({"hostid": str(10000 + i), "host": v["vm"], "name": v["vm"], "status": "0", "flags": "0", "maintenance_status": "0",
                    "interfaces": [_iface(v["ipAddress"])], "hostgroups": [{"name": "Linux servers"}],
                    "inventory": {"serialno_a": "", "macaddress_a": ""}})
    if raw:
        raw[0]["status"] = "1"                                        # disabled host
        raw[0]["hostgroups"] = [{"name": "Windows servers"}]
    if len(raw) > 3:
        raw[1]["interfaces"] = [_iface(raw[1]["interfaces"][0]["ip"], available="2")]   # unreachable interface
        raw[2]["interfaces"] = [_iface(raw[2]["interfaces"][0]["ip"], available="0")]   # active agent only
        raw[3].update(flags="4", host=f"discovered-{raw[3]['hostid']}")                 # vCenter discovery host, name = VM name
    if len(raw) > 4:
        raw[4]["inventory"] = {"serialno_a": "SN-DEMO-0001", "macaddress_a": "00:50:56:00:de:01"}
    if dropped:
        raw.append({"hostid": "19999", "host": "vip-demo", "name": "vip-demo", "status": "0", "flags": "0", "maintenance_status": "0",
                    "interfaces": [_iface(dropped["ipAddress"])], "hostgroups": [{"name": "VIP"}], "inventory": []})
    return {"version": "7.0.5", "hosts": [parse_host(r) for r in raw]}
