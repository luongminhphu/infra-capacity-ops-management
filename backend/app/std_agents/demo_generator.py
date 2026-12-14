"""DEMO agent sources (rule 2): raw Fleet / PMP records for the demo-vCenter VMs, parsed by the real parsers, with the cases the
compliance matrix must show. Elastic: VMs with i % 9 == 4 missing, one offline for 10 days, one re-enrolled (old record offline,
new online), one degraded (ok with a note), one uninstalled record (dropped), one agent on a non-VM (ws-demo-01). PMP: VMs with i % 7 == 2 missing, one machine with installation_status 21 (dropped)."""
import datetime as dt
from typing import Any, Dict, List

from . import AgentSourceConfig, dedupe
from .fleet import parse_agent
from .pmp import parse_computer


def _demo_vms() -> List[Dict[str, Any]]:
    from ..config import get_settings
    from ..vcenter import demo_generator as vdemo
    out = []
    for vc in get_settings().vcenters():
        if vc.demo and getattr(vc, "platform", "vmware") == "vmware":
            out += vdemo.collect_inventory(vc)[1]
    return out


def _iso(d: dt.datetime) -> str:
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


def _fleet(vms: List[Dict[str, Any]], now: dt.datetime) -> List[Dict[str, Any]]:
    def rec(aid, name, ip, status, last):
        return {"id": aid, "status": status, "last_checkin": _iso(last), "policy_id": "policy-demo",
                "local_metadata": {"host": {"hostname": name, "ip": [f"{ip}/24", "fe80::1"], "mac": []},
                                   "os": {"full": "Windows Server 2022" if name.endswith("1") else "Ubuntu 22.04"},
                                   "elastic": {"agent": {"version": "8.14.3"}}}}
    raw = [rec(f"fa-{i:04d}", v["vm"], v["ipAddress"], "online", now - dt.timedelta(minutes=2))
           for i, v in enumerate(vms) if i % 9 != 4]
    if len(raw) > 1:
        raw[0].update(status="offline", last_checkin=_iso(now - dt.timedelta(days=10)))
        old = dict(raw[1], id="fa-old-0001", status="offline", last_checkin=_iso(now - dt.timedelta(days=30)))
        raw.append(old)                                                        # re-enrolled: same host name twice
    if len(raw) > 3:
        raw[2].update(status="degraded")                                       # unhealthy but checking in: ok with a note
        raw.append(dict(raw[3], id="fa-gone-0001", status="uninstalled"))      # dropped by the parser
    raw.append(rec("fa-ws-01", "ws-demo-01", "10.9.9.9", "online", now - dt.timedelta(minutes=5)))
    return raw


def _pmp(vms: List[Dict[str, Any]], now: dt.datetime) -> List[Dict[str, Any]]:
    ms = int((now - dt.datetime(1970, 1, 1)).total_seconds() * 1000)
    raw = [{"resource_id": str(5000 + i), "resource_name": v["vm"], "full_name": f"{v['vm']}.demo.local", "ip_address": v["ipAddress"],
            "mac_address": "", "os_name": "Windows Server 2019", "agent_version": "11.3.2", "installation_status": 22,
            "computer_live_status": 1, "agent_last_contact_time": ms - 120000}
           for i, v in enumerate(vms) if i % 7 != 2]
    if raw:
        raw.append(dict(raw[0], resource_id="5999", resource_name="pending-demo", full_name="", installation_status=21))
    return raw


def demo_workstations() -> List[Dict[str, Any]]:
    """Raw SDP /workstations rows: VMs with i % 6 == 1 missing, one scanned 40 days ago, one non-VM (ws-demo-02)."""
    now = dt.datetime.utcnow()

    def rec(i, name, ip, ago):
        ms = int((now - ago - dt.datetime(1970, 1, 1)).total_seconds() * 1000)
        return {"id": str(7000 + i), "name": name, "ip_address": ip, "operating_system": {"os": "Windows Server 2019"},
                "last_scan_time": {"value": str(ms)}}
    vms = [v for v in _demo_vms() if v.get("ipAddress")]
    raw = [rec(i, v["vm"], v["ipAddress"], dt.timedelta(hours=1)) for i, v in enumerate(vms) if i % 6 != 1]
    if raw:
        raw[0]["last_scan_time"] = rec(0, "", "", dt.timedelta(days=40))["last_scan_time"]
    raw.append(rec(9001, "ws-demo-02", "10.9.9.10", dt.timedelta(hours=2)))
    return raw


def collect(cfg: AgentSourceConfig) -> Dict[str, Any]:
    vms = [v for v in _demo_vms() if v.get("ipAddress")]
    now = dt.datetime.utcnow()
    if cfg.kind == "pmp":
        agents = [c for c in map(parse_computer, _pmp(vms, now)) if c]
    else:
        agents = dedupe([a for a in map(parse_agent, _fleet(vms, now)) if a])
    return {"version": None, "agents": agents}
