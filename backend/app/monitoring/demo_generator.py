"""DEMO Zabbix (rule 2): one host per demo-vCenter VM (name + IP), parsed by the real parser, with the cases the
reconciliation must show: some VMs missing, one disabled host, one discovery host (flags 4, name = VM name), one bad
interface, one active-agent-only host (availability unknown), one VIP host carrying the IP of an unmonitored VM, one host with serial / MAC."""
import random
import time
from typing import Any, Dict, List

from . import MonitoringConfig
from .devices import parse_device
from .zabbix import parse_host, parse_items, summarize_trend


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
                    "interfaces": [_iface(v["ipAddress"])], "hostgroups": [{"name": "Windows servers" if i % 6 == 5 else "Linux servers"}],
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
    for hostid, name, group, ip in (("19101", "demo-sw-core", "Network switchs", "10.250.0.11"), ("19102", "demo-sw-tor", "Network switchs", "10.250.0.12"),
                                    ("19103", "demo-fw-01", "Firewall devices", "10.250.0.1")):
        raw.append({"hostid": hostid, "host": name, "name": name, "status": "0", "flags": "0", "maintenance_status": "0",
                    "interfaces": [_iface(ip, itype="2")], "hostgroups": [{"name": group}], "inventory": []})
    return {"version": "7.0.5", "hosts": [parse_host(r) for r in raw]}


_ENV = {"valuemap": {"name": "CiscoEnvMonState", "mappings": [{"type": "0", "value": "1", "newvalue": "normal"},
                                                              {"type": "0", "value": "3", "newvalue": "critical"}]}}
_IF = {"valuemap": {"name": "ifOperStatus", "mappings": [{"type": "0", "value": "1", "newvalue": "up"}, {"type": "0", "value": "2", "newvalue": "down"}]}}


def _switch_items(hostid: str, serials: List[str], model: str, ports: int, up: int, psu_fault: bool = False) -> List[Dict[str, Any]]:
    """Raw item.get rows of a Catalyst-like switch (stack of len(serials) members) in the shape of the real template."""
    clock = str(int(time.time()) - 60)
    out: List[Dict[str, Any]] = []

    def add(key: str, name: str, value: Any, extra: Dict[str, Any] = None) -> None:
        out.append({"itemid": f"{hostid}{len(out):03d}", "hostid": hostid, "key_": key, "name": name, "lastvalue": str(value),
                    "lastclock": clock, "value_type": "3", "state": "0", **(extra or {"valuemap": []})})

    add("system.hw.model", "Hardware model name", model)
    add("system.sw.os[sysDescr.0]", "Operating system", "17.9.4")
    add("system.objectid[sysObjectID.0]", "System object ID", "SNMPv2-SMI::enterprises.9.1.2494")
    if len(serials) == 1:
        add("system.hw.serialnumber", "Hardware serial number", serials[0])
    for n, sn in enumerate(serials, 1):
        if len(serials) > 1:
            add(f"system.hw.serialnumber[entPhysicalSerialNum.{n}000]", f"Switch {n}: Hardware serial number", sn)
        for p, letter in enumerate("AB"):
            bad = psu_fault and n == len(serials) and letter == "B"
            add(f"sensor.psu.status[ciscoEnvMonSupplyState.{n}0{p}]", f"Switch {n} - Power Supply {letter}, Normal: Power supply status",
                3 if bad else 1, _ENV)
        add(f"sensor.fan.status[ciscoEnvMonFanState.{n}1]", f"Switch {n} - FAN - T1 1, Normal: Fan status", 1, _ENV)
    for k in range(ports):
        add(f"net.if.status[ifOperStatus.{k + 1}]", f"Interface Gi1/0/{k + 1}(): Operational status", 1 if k < up else 2, _IF)
        add(f"net.if.speed[ifHighSpeed.{k + 1}]", f"Interface Gi1/0/{k + 1}(): Speed", 10_000_000_000 if k < 4 else 1_000_000_000)
        add(f"net.if.type[ifType.{k + 1}]", f"Interface Gi1/0/{k + 1}(): Interface type", 6)
    return out


def _firewall_items(hostid: str) -> List[Dict[str, Any]]:
    clock = str(int(time.time()) - 60)
    rows = [("model", "Device Model", "M570"), ("watchguard.system.firmware", "Device Firmware", "12.10.2"),
            ("system.objectid", "System object ID", ".1.3.6.1.4.1.3097.1.5.68")]
    rows += [(f"net.if.status[{4100 + k}]", f"Interface eth{k}: Operational status", "up" if k < 3 else "down") for k in range(6)]
    rows += [(f"net.if.speed[{4100 + k}]", f"Interface eth{k}: Speed", 1_000_000_000) for k in range(6)]
    return [{"itemid": f"{hostid}{i:03d}", "hostid": hostid, "key_": k, "name": n, "lastvalue": v, "lastclock": clock, "value_type": "4",
             "state": "0", "valuemap": []} for i, (k, n, v) in enumerate(rows)]


def collect_devices(cfg: MonitoringConfig, hosts: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """DEMO item.get of the device hosts: raw rows through the real parser. demo-sw-core = 2-member stack with a failed PSU."""
    plans = {"demo-sw-core": lambda h: _switch_items(h, ["DEMOSW01", "DEMOSW02"], "C9300-24T", 24, 18, psu_fault=True),
             "demo-sw-tor": lambda h: _switch_items(h, ["DEMOSW03"], "C9300-48P", 48, 30),
             "demo-fw-01": _firewall_items}
    return {h["hostid"]: parse_device(plans[h["host"]](h["hostid"])) for h in hosts if h["host"] in plans}


GB = 1024 ** 3


def _fs_plan(j: int, windows: bool) -> List[Dict[str, Any]]:
    """Partitions of the j-th enabled host: (fs, pct now, total GB, trend slope %/day, 30-day trend days, age of the sample in days)."""
    names = ["C:", "D:"] if windows else ["/", "/var"]
    first = {1: (97, 100, 0.1), 2: (92, 40, 0.1), 3: (87, 100, 0.1), 4: (82, 200, 0.8), 5: (92, 2000, 0.05), 6: (96, 100, 0.1)}.get(
        j % 12, (45 + j % 20, 100, 0.0))
    plans = [dict(fs=names[0], pct=first[0], total=first[1], slope=first[2], days=30, age=2 if j % 12 == 6 else 0),
             dict(fs=names[1], pct=35 + j % 15, total=200, slope=0.0, days=30, age=0)]
    return plans


def collect_metrics(cfg: MonitoringConfig, hosts: List[Dict[str, Any]], want_trend: bool) -> Dict[str, Any]:
    """DEMO item.get / trend.get: raw rows through the real parsers. Cases: partitions >= 95 / 90–95 / 85–90 %, below 85 % but
    filling in <= 30 days, a big partition at 92 % with >= 50 GB free, a stale sample, low-RAM VMs (30-day peak 20–35 %), one VM
    whose total RAM differs > 10 % from the vCenter RAM, one VM with < 28 days of trend. Deterministic per hostid."""
    ram = {v["vm"]: float(v.get("ramGB") or 0) for v in _demo_vms()}
    now = int(time.time())
    raw_items: List[Dict[str, Any]] = []
    spec: Dict[str, Dict[str, Any]] = {}

    def add(hostid: str, key: str, pct: Any, total: Any, age: int, slope: float, days: int, rnd: random.Random, spread: float) -> None:
        iid = f"{hostid}{len(raw_items):03d}"
        raw_items.append({"itemid": iid, "hostid": hostid, "key_": key, "lastvalue": str(pct), "lastclock": str(now - age * 86400 - 60),
                          "value_type": "0", "trends": "365d"})
        spec[iid] = {"pct": pct, "slope": slope, "days": days, "rnd": rnd, "spread": spread}
        if total is not None:
            raw_items.append({"itemid": f"{iid}t", "hostid": hostid, "key_": "vm.memory.size[total]" if key.startswith("vm.") else key.replace("pused", "total"),
                              "lastvalue": str(total), "lastclock": str(now - 60), "value_type": "3", "trends": "0"})

    for j, h in enumerate(h for h in hosts if h["enabled"]):
        rnd = random.Random(int(h["hostid"]))
        windows = "Windows servers" in h["groups"]
        for p in _fs_plan(j, windows):
            add(h["hostid"], f'vfs.fs.size[{p["fs"]},pused]', p["pct"], int(p["total"] * GB), p["age"], p["slope"], p["days"], rnd, 1.0)
        if j % 12 == 0:                       # a boot partition and an unknown key: both ignored by the parser
            raw_items.append({"itemid": f'{h["hostid"]}b', "hostid": h["hostid"], "key_": "vfs.fs.size[/boot,pused]", "lastvalue": "88",
                              "lastclock": str(now), "value_type": "0", "trends": "365d"})
        gb = ram.get(h["name"] or "", 0.0)
        if gb and j % 3 == 0:                 # low RAM use
            total = gb * GB * (1.3 if j % 12 == 3 else 1.0)
            add(h["hostid"], "vm.memory.util" if windows else "vm.memory.utilization", round(18 + rnd.random() * 10, 1), int(total),
                0, 0.0, 20 if j % 12 == 9 else 30, rnd, 6.0)
        elif gb:
            add(h["hostid"], "vm.memory.util" if windows else "vm.memory.utilization", round(60 + rnd.random() * 25, 1), int(gb * GB),
                0, 0.0, 30, rnd, 6.0)
    items = parse_items(raw_items)
    trends: Dict[str, Dict[str, Any]] = {}
    if want_trend:
        day0 = now // 86400
        for it in items:
            sp = spec.get(it["itemid"])
            if it["metric"] != "pused" or not sp:
                continue
            pts = []
            for k in range(sp["days"]):
                age = sp["days"] - 1 - k
                base = sp["pct"] - sp["slope"] * age
                pts.append({"clock": str((day0 - age) * 86400 + 43200), "num": "60", "value_avg": str(round(base, 2)),
                            "value_max": str(round(min(100.0, base + sp["rnd"].random() * sp["spread"]), 2))})
            trends[it["itemid"]] = summarize_trend(pts, now)
    return {"items": items, "trends": trends, "cut": 0}
