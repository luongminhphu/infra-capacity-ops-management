"""DEMO Zabbix (rule 2): one host per demo-vCenter VM (name + IP), parsed by the real parser, with the cases the
reconciliation must show: some VMs missing, one disabled host, one discovery host (flags 4, name = VM name), one bad
interface, one active-agent-only host (availability unknown), one VIP host carrying the IP of an unmonitored VM, one host with serial / MAC."""
import random
import time
from typing import Any, Dict, List

from . import MonitoringConfig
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
    return {"version": "7.0.5", "hosts": [parse_host(r) for r in raw]}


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
