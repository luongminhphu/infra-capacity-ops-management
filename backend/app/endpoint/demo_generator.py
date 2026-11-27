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
    eps.append({"endpointId": "ep-legacy-0001", "tenantId": "demo-tenant", "type": "server", "hostname": "old-srv-legacy",
                "osName": "Windows Server 2012 R2", "osPlatform": "windows", "health": "good", "healthServices": "good",
                "healthThreats": "good", "tamper": True, "products": ["endpointProtection"], "agentVersion": "2023.1.0.1",
                "isolation": None, "lastSeenAt": (now - dt.timedelta(days=2)).isoformat(), "ips": ["10.99.0.15"], "macs": [],
                "firstSeen": (now - dt.timedelta(days=40)).isoformat()})   # P05: in Sophos for 40 days, no VM
    alerts = [{"alertId": f"demo-{now:%Y%m%d}-{i}", "raisedAt": (now - dt.timedelta(hours=3 + i)).isoformat(), "severity": "high",
               "category": "malware", "type": "Event::Endpoint::Threat::Detected",
               "description": f"Phát hiện mã độc 'Troj/Agent-{i}' tại C:\\Users\\Public\\tmp{i}.exe — đã chặn",
               "endpointId": e["endpointId"], "hostname": e["hostname"]} for i, e in enumerate(eps[:3])]
    return {"tenants": 1, "endpoints": eps, "alerts": alerts}
