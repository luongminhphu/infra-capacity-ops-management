"""Standard-agent sources, read-only: Elastic Fleet (Kibana, HSOC) and ManageEngine Patch Manager Plus (on-prem). Sources are
added in Cài đặt → Nguồn dữ liệu; the API key / authtoken is encrypted with secrets_box and never returned.

Read-only rule (CLAUDE.md rule 1): GET only, to one whitelisted path per product (fleet.PATH, pmp.PATH). Nothing is enrolled,
unenrolled, upgraded, patched or scanned; no login call (the admin pastes a ready-made key / authtoken)."""
import datetime as dt
import re
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional

from ..shared.identity import ip_for_identity, is_noise_mac, norm_fqdn, norm_mac
from ..storage import StorageError as AgentSourceError
from ..storage.http import JsonClient  # same error family: the scheduler shows its message as is

__all__ = ["AgentSourceConfig", "AgentSourceError", "dedupe", "norm_ips", "norm_macs", "int_or_0", "clean", "text", "get_json", "source_keys"]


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


def clean(msg: str, secret: str) -> str:
    """Error text without the credential, capped."""
    return (msg.replace(secret, "***") if secret else msg)[:300]


def text(v: Any, n: int = 255) -> Optional[str]:
    """Printable text of a string / int field, stripped and capped; None when empty or another type."""
    t = "".join(c for c in str(v) if c.isprintable()).strip() if isinstance(v, (str, int)) else ""
    return t[:n] or None


def get_json(cfg: AgentSourceConfig, path: str, params: Dict[str, Any], product: str, what: str, noun: str, auth) -> Dict[str, Any]:
    """The one GET of the agent clients (read-only: `allow` refuses every method, JsonClient.request sends GET itself). The caller has
    already checked `path` against its own whitelist. `auth(key)` builds the credential header from the pasted key / token."""
    key = (cfg.api_key or "").strip()
    if not key:
        raise AgentSourceError(f"Chưa có {what}.")
    if not all(0x21 <= ord(c) <= 0x7E for c in key):
        raise AgentSourceError(f"{what[:1].upper()}{what[1:]} có ký tự điều khiển hoặc ngoài ASCII — dán lại {noun}.")
    scheme = "http" if cfg.scheme == "http" else "https"
    client = JsonClient(cfg, f"{scheme}://{cfg.host}:{cfg.port}", product=product, api_hint=product, allow=lambda m, p: False, proxy=False)
    try:
        res, _ = client.request("GET", path, params, headers=auth(key))
    except AgentSourceError as exc:
        raise AgentSourceError(clean(f"{exc} {getattr(exc, 'detail', None) or ''}".strip(), cfg.api_key), status=exc.status) from None
    if not isinstance(res, dict):
        raise AgentSourceError(f"{product} trả về dữ liệu không đúng dạng.")
    return res


def source_keys(settings) -> Dict[str, List[str]]:
    """Configured source keys by agent kind: elastic / pmp / sophos / sdp (the ServiceDesk Plus sources); kinds without a source are absent."""
    out: Dict[str, List[str]] = {"sophos": [c.key for c in settings.endpoint()], "sdp": [c.key for c in settings.itsm()]}
    for c in settings.std_agents():
        out.setdefault(c.kind, []).append(c.key)
    return {kind: keys for kind, keys in out.items() if keys}
