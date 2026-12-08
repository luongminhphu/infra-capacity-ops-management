"""Standard-agent sources, read-only: Elastic Fleet (Kibana, HSOC) and ManageEngine Patch Manager Plus (on-prem). Sources are
added in Cài đặt → Nguồn dữ liệu; the API key / authtoken is encrypted with secrets_box and never returned.

Read-only rule (CLAUDE.md rule 1): GET only, to one whitelisted path per product (fleet.PATH, pmp.PATH). Nothing is enrolled,
unenrolled, upgraded, patched or scanned; no login call (the admin pastes a ready-made key / authtoken)."""
import datetime as dt
import re
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List

from ..shared.identity import ip_for_identity, is_noise_mac, norm_fqdn, norm_mac
from ..storage import StorageError as AgentSourceError  # same error family: the scheduler shows its message as is

KINDS = ("elastic", "pmp", "sdp")
KIND_LABELS = {"elastic": "Elastic Fleet (HSOC)", "pmp": "ManageEngine Patch Manager Plus",
               "sdp": "ManageEngine ServiceDesk Plus"}

__all__ = ["AgentSourceConfig", "AgentSourceError", "KINDS", "KIND_LABELS", "dedupe", "norm_ips", "norm_macs", "int_or_0"]


@dataclass
class AgentSourceConfig:
    key: str
    name: str
    host: str
    port: int = 443
    scheme: str = "https"
    api_key: str = ""
    verify_ssl: bool = False
    ca_pem: str = ""
    demo: bool = False
    timeout: int = 60
    base_path: str = ""          # Kibana prefix (space "/s/soc" or server.basePath); ignored by PMP
    kind: str = "elastic"
    origin: str = "ui"


def _items(v: Any) -> Iterable[Any]:
    if isinstance(v, str):
        return re.split(r"[,;\s]+", v)
    return v if isinstance(v, (list, tuple)) else []


def norm_ips(v: Any) -> List[str]:
    """Usable addresses (loopback / link-local dropped) from a list or a separated string; "10.1.2.3/24" loses its prefix."""
    out: List[str] = []
    for x in _items(v):
        ip = ip_for_identity(str(x).split("/")[0])
        if ip and ip not in out:
            out.append(ip)
    return out


def norm_macs(v: Any) -> List[str]:
    out: List[str] = []
    for x in _items(v):
        m = norm_mac(x)
        if m and not is_noise_mac(m) and m not in out:
            out.append(m)
    return out


def int_or_0(v: Any) -> int:
    """Integer value of an API count; 0 when missing or not a number."""
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def dedupe(agents: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Re-enrolled machine = records with one full host name and (a shared MAC or a side without MAC): keep the newest check-in.
    Same name with different MACs (e.g. "localhost") or different domains stay separate."""
    kept: Dict[str, List[Dict[str, Any]]] = {}
    for a in sorted(agents, key=lambda x: x["lastCheckin"] or dt.datetime.min, reverse=True):
        group = kept.setdefault(norm_fqdn(a["hostname"]) or a["agentId"], [])
        if not any(not a["macs"] or not b["macs"] or set(a["macs"]) & set(b["macs"]) for b in group):
            group.append(a)
    return [a for g in kept.values() for a in g]
