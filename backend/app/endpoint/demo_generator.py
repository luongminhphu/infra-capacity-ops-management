"""DEMO Sophos Central: one agent per powered-on server VM of the demo vCenters (same hostname / IPs / MACs), with the
cases the correlation page must show (P01–P05) and three high alerts. Same shape as sophos.collect."""
import datetime as dt
import hashlib
from typing import Any, Dict, List, Optional

from . import EndpointConfig

APPLIANCE = ("vcsa", "nsx", "vrops", "vrli")


def _demo_vms() -> List[Dict[str, Any]]:
    from ..config import get_settings
    from ..vcenter import demo_generator as vdemo
    out = []
    for vc in get_settings().vcenters():
        if vc.demo and getattr(vc, "platform", "vmware") == "vmware":
            out += vdemo.collect_inventory(vc)[1]
    return out


def collect(cfg: EndpointConfig, alerts_since: Optional[dt.datetime] = None, vms: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    now = dt.datetime.utcnow().replace(microsecond=0)
    vms = _demo_vms() if vms is None else vms
    servers = [v for v in vms if v["isPoweredOn"] and not any(a in v["vm"] for a in APPLIANCE)]
    eps = []
    for i, v in enumerate(servers):
        h = int(hashlib.sha1(v["vm"].encode()).hexdigest()[:4], 16)
        if i % 10 == 9:                                   # ~10 % without agent → P01
            continue
        nics = v.get("nics") or []
        eps.append({"endpointId": f"ep-{hashlib.sha1((cfg.key + str(v.get('instanceUuid') or v['vm'])).encode()).hexdigest()[:12]}", "tenantId": "demo-tenant",
                    "type": "server", "hostname": v.get("guestHostname") or v["vm"],
                    "osName": v.get("guestFullName") or "Windows Server 2022", "osPlatform": "windows" if "win" in str(v.get("guestId") or "").lower() else "linux",
                    "health": "good", "healthServices": "good", "healthThreats": "good", "tamper": True,
                    "products": ["endpointProtection", "interceptX"], "agentVersion": "2024.3.1.2", "isolation": None,
                    "lastSeenAt": (now - dt.timedelta(minutes=h % 50)).isoformat(),
                    "ips": [ip for n in nics for ip in n.get("ips") or []][:4], "macs": [n["mac"] for n in nics if n.get("mac")][:4]})
    if len(eps) >= 5:
        eps[0]["health"] = eps[1]["health"] = "bad"                       # P02 × 2
        eps[0]["healthThreats"] = "bad"
        eps[2]["tamper"] = False                                          # P03
        eps[3]["lastSeenAt"] = (now - dt.timedelta(days=20)).isoformat()  # P04
        eps[4]["ips"] = ["10.77.0.9"]                                     # IP differs from vCenter (P07), still matched by MAC / name
    for e in eps[5:8]:                                                    # k8s workers: shared docker IP + MAC, real MAC of their own
        e["ips"] = (e["ips"] + ["172.17.0.1"])[:4]
        e["macs"] = (e["macs"] + ["02:42:ac:11:00:02"])[:4]
    bare = [v for v in servers if not any(v["vm"] == (e["hostname"]) or v.get("guestHostname") == e["hostname"] for e in eps)]
    if len(bare) >= 2:                                                    # one agent whose MACs belong to two VMs → ambiguous
        eps.append({"endpointId": "ep-demo-twin", "tenantId": "demo-tenant", "type": "server", "hostname": "demo-twin-agent",
                    "osName": "Windows Server 2019", "osPlatform": "windows", "health": "good", "healthServices": "good",
                    "healthThreats": "good", "tamper": True, "products": ["endpointProtection"], "agentVersion": "2024.3.1.2",
                    "isolation": None, "lastSeenAt": (now - dt.timedelta(minutes=5)).isoformat(), "ips": [],
                    "macs": [n["mac"] for v in bare[:2] for n in (v.get("nics") or [])[:1] if n.get("mac")]})
    eps.append({"endpointId": "ep-legacy-0001", "tenantId": "demo-tenant", "type": "server", "hostname": "old-srv-legacy",
                "osName": "Windows Server 2012 R2", "osPlatform": "windows", "health": "good", "healthServices": "good",
                "healthThreats": "good", "tamper": True, "products": ["endpointProtection"], "agentVersion": "2023.1.0.1",
                "isolation": None, "lastSeenAt": (now - dt.timedelta(days=2)).isoformat(), "ips": ["10.99.0.15"], "macs": [],
                "firstSeen": (now - dt.timedelta(days=40)).isoformat()})   # P05: in Sophos for 40 days, no VM
    eps += [{"endpointId": f"ep-demo-pc-{n}", "tenantId": "demo-tenant", "type": "computer", "hostname": host, "osName": os_name,
             "osPlatform": plat, "health": "good", "healthServices": "good", "healthThreats": "good", "tamper": True,
             "products": ["endpointProtection"], "agentVersion": "2024.3.1.2", "isolation": None,
             "lastSeenAt": (now - dt.timedelta(minutes=30 * (i + 1))).isoformat(), "ips": [f"10.50.1.{11 + i}"],
             "macs": [f"00:1b:21:aa:00:{11 + i:02x}"]}                      # workstations: no VM behind them
            for i, (n, host, os_name, plat) in enumerate([("win11", "hsc-pc-011", "Windows 11 Pro", "windows"),
                                                          ("win10", "hsc-pc-012", "Windows 10 Pro", "windows"),
                                                          ("mac", "hsc-mac-013", "macOS Sonoma", "macOS")])]
    def alert(i, e):                                  # first one is still active (crit), the others were stopped (warn)
        live = i == 0
        return {"alertId": f"demo-{now:%Y%m%d}-{i}", "raisedAt": (now - dt.timedelta(hours=3 + i)).isoformat(), "severity": "high",
                "category": "malware", "type": "Event::Endpoint::Threat::Detected" if live else "Event::Endpoint::Threat::CleanedUp",
                "description": f"Phát hiện mã độc 'Troj/Agent-{i}' tại C:\\Users\\Public\\tmp{i}.exe — " + ("chưa xử lý được" if live else "đã chặn"),
                "endpointId": e["endpointId"], "hostname": e["hostname"]}
    alerts = [alert(i, e) for i, e in enumerate(eps[:3])]
    return {"tenants": 1, "endpoints": eps, "alerts": alerts}


def software(cfg: EndpointConfig, eps: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Same shape as sophos.collect_software. Raw XDR rows go through the real parser, so the negative cases (SSMS, ODBC,
    Express) are dropped exactly as in production. Every Windows endpoint reports, except the legacy server."""
    eps = collect(cfg)["endpoints"] if eps is None else eps
    from . import sophos
    win = [e for e in eps if e["osPlatform"] == "windows"]
    servers = [e for e in win if e["type"] == "server" and e["endpointId"] != "ep-legacy-0001"]
    raw: List[Dict[str, Any]] = []

    def row(e, name, version="", publisher="Microsoft Corporation"):
        raw.append({"meta_endpoint_id": e["endpointId"], "meta_hostname": e["hostname"], "name": name, "version": version, "publisher": publisher})
    for i, e in enumerate(servers[:5]):
        if i < 3:
            row(e, "Microsoft SQL Server 2019 (64-bit)", "15.0.2000.5")
            row(e, "SQL Server Management Studio", "18.9.1")
            row(e, "Microsoft ODBC Driver 17 for SQL Server", "17.10.1.1")
        elif i == 3:
            row(e, "Microsoft SQL Server 2017 (64-bit)", "14.0.1000.169")
            row(e, "SQL Server 2017 Express", "14.0.1000.169")
        else:
            row(e, "SQL Server Management Studio", "19.1")          # SSMS alone is not a licensed engine
    for e in win:
        if e["type"] == "computer":
            row(e, "Microsoft 365 Apps for enterprise - en-us", "16.0.17328.20162")
    reported = [{"meta_endpoint_id": e["endpointId"], "meta_hostname": e["hostname"]} for e in win if e["endpointId"] != "ep-legacy-0001"]
    return {"tenants": {"demo-tenant": sophos.parse_software(raw, reported)}, "errors": []}
