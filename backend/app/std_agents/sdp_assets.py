"""ServiceDesk Plus workstation inventory (agent scan) as standard-agent rows. Read-only: SdpClient.list_workstations (GET only).
SDP field names are tolerant guesses (several candidates per value) — verify against a real /api/v3/workstations response."""
from typing import Any, Dict, Optional

from ..itsm import ItsmConfig, ItsmError, sdp
from . import dedupe, norm_ips, norm_macs

MAX_ROWS = 50000


def _joined(w: Dict[str, Any], key: str) -> str:
    """Top-level value plus every adapter's, as one separated string (values may themselves hold several entries)."""
    nics = w.get("network_adapters") if isinstance(w.get("network_adapters"), list) else []
    return ",".join(str(v) for v in [w.get(key)] + [n.get(key) for n in nics if isinstance(n, dict)] if v)


def parse_workstation(w: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Same shape as fleet.parse_agent; None for a row without id or name."""
    if not isinstance(w, dict) or not w.get("id") or not sdp._name(w.get("name")):
        return None
    name = sdp._name(w["name"])[:255]
    os_ = w.get("operating_system")
    os_ = (os_.get("os") if isinstance(os_, dict) and "os" in os_ else os_) or w.get("os")
    seen = sdp.ms_to_dt(sdp._ms(w.get("last_scan_time")) or sdp._ms(w.get("last_successful_scan")))
    return {"agentId": str(w["id"])[:128], "hostname": name, "fqdn": name if "." in name else None,
            "ips": norm_ips(_joined(w, "ip_address")),
            "macs": norm_macs(_joined(w, "mac_address")),
            "os": (sdp._name(os_) or "")[:255] or None, "version": None,
            # in the SDP inventory = present; VMs found via the vCenter probe carry no scan time
            "status": "online", "lastCheckin": seen, "policyId": None}


def collect(cfg: ItsmConfig) -> Dict[str, Any]:
    c, agents, start, raw = sdp.client(cfg), [], 1, 0
    while True:
        rows, more = c.list_workstations(start)
        agents += [a for a in map(parse_workstation, rows) if a]
        start += len(rows)
        raw += len(rows)
        if start > MAX_ROWS:
            raise ItsmError(f"ServiceDesk Plus có quá {MAX_ROWS:,} máy".replace(",", ".") + " — dừng đọc.")
        if not more or not rows:
            break
    return {"version": None, "agents": dedupe(agents), "raw": raw}
