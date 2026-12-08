"""Kibana Fleet API — read-only client and parser. GET /api/fleet/agents only (under cfg.base_path), header
`Authorization: ApiKey <key>`. Errors never contain the key."""
import datetime as dt
from typing import Any, Dict, List, Optional

from ..shared.identity import short_name
from ..storage.http import JsonClient
from . import AgentSourceConfig, AgentSourceError, norm_ips, norm_macs

PATH = "/api/fleet/agents"
PER_PAGE = 500
MAX_AGENTS = 10000            # Fleet refuses page * perPage > 10 000


def _clean(msg: str, cfg: AgentSourceConfig) -> str:
    return (msg.replace(cfg.api_key, "***") if cfg.api_key else msg)[:300]


def _path(cfg: AgentSourceConfig) -> str:
    base = (cfg.base_path or "").strip().strip("/")
    return (f"/{base}" if base else "") + PATH


def _get(cfg: AgentSourceConfig, path: str, params: Dict[str, Any]) -> Any:
    if path != _path(cfg):
        raise AgentSourceError(f"Chặn đường dẫn {path[:80]!r}: ICO chỉ đọc danh sách agent Fleet.")
    key = (cfg.api_key or "").strip()
    if not key:
        raise AgentSourceError("Chưa có API key Fleet.")
    if any(ord(c) < 32 or ord(c) == 127 for c in key):
        raise AgentSourceError("API key Fleet có ký tự điều khiển — dán lại key.")
    scheme = "http" if cfg.scheme == "http" else "https"
    client = JsonClient(cfg, f"{scheme}://{cfg.host}:{cfg.port}", product="Kibana Fleet", api_hint="Kibana Fleet",
                        allow=lambda m, p: False, proxy=False)
    try:
        res, _ = client.request("GET", path, params, headers={"Authorization": f"ApiKey {key}", "kbn-xsrf": "ico"})
    except AgentSourceError as exc:
        raise AgentSourceError(_clean(str(exc), cfg), status=exc.status) from None
    if not isinstance(res, dict):
        raise AgentSourceError("Fleet trả về dữ liệu không đúng dạng.")
    return res


def _text(v: Any, n: int = 255) -> Optional[str]:
    t = str(v).strip() if isinstance(v, (str, int)) else ""
    return t[:n] or None


def _utc(v: Any) -> Optional[dt.datetime]:
    try:
        d = dt.datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d.astimezone(dt.timezone.utc).replace(tzinfo=None) if d.tzinfo else d


def parse_agent(item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """None for an unenrolled agent or an item without id."""
    if not isinstance(item, dict) or not item.get("id") or item.get("status") == "unenrolled" or item.get("unenrolled_at"):
        return None
    meta = item.get("local_metadata") if isinstance(item.get("local_metadata"), dict) else {}
    host = meta.get("host") if isinstance(meta.get("host"), dict) else {}
    os_ = meta.get("os") if isinstance(meta.get("os"), dict) else {}
    agent = (meta.get("elastic") or {}).get("agent") if isinstance(meta.get("elastic"), dict) else None
    ver = (agent or {}).get("version") if isinstance(agent, dict) else None
    if not ver and isinstance(item.get("agent"), dict):
        ver = item["agent"].get("version")
    name = _text(host.get("hostname")) or _text(host.get("name"))
    return {"agentId": str(item["id"])[:128], "hostname": name, "fqdn": name if name and "." in name else None,
            "ips": norm_ips(host.get("ip")), "macs": norm_macs(host.get("mac")),
            "os": _text(os_.get("full")) or _text(os_.get("name")), "version": _text(ver, 32),
            "status": _text(item.get("status"), 16) or "unknown", "lastCheckin": _utc(item.get("last_checkin")),
            "policyId": _text(item.get("policy_id"), 128)}


def _dedupe(agents: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Re-enrolled machine = several records with one host name: keep the newest check-in."""
    best: Dict[str, Dict[str, Any]] = {}
    for a in agents:
        k = short_name(a["hostname"]) or a["agentId"]
        cur = best.get(k)
        if cur is None or (a["lastCheckin"] or dt.datetime.min) > (cur["lastCheckin"] or dt.datetime.min):
            best[k] = a
    return list(best.values())


def collect(cfg: AgentSourceConfig) -> Dict[str, Any]:
    path, agents, seen, page = _path(cfg), [], 0, 1
    while True:
        if page * PER_PAGE > MAX_AGENTS:
            raise AgentSourceError(f"Fleet có quá {MAX_AGENTS:,} agent".replace(",", ".") + " — API không phân trang tiếp được.")
        res = _get(cfg, path, {"page": page, "perPage": PER_PAGE, "showInactive": "true"})
        items = res.get("items") if isinstance(res.get("items"), list) else []
        agents += [a for a in map(parse_agent, items) if a]
        seen += len(items)
        if not items or seen >= int(res.get("total") or 0):
            break
        page += 1
    return {"version": None, "agents": _dedupe(agents)}


def test(cfg: AgentSourceConfig) -> Dict[str, Any]:
    res = _get(cfg, _path(cfg), {"page": 1, "perPage": 1})
    return {"version": None, "agents": int(res.get("total") or 0)}
