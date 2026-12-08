"""Kibana Fleet API — read-only client and parser. GET /api/fleet/agents only (under cfg.base_path), header
`Authorization: ApiKey <key>`. Errors never contain the key."""
import datetime as dt
import re
from typing import Any, Dict, Optional

from ..storage.http import JsonClient
from . import AgentSourceConfig, AgentSourceError, dedupe, int_or_0, norm_ips, norm_macs

PATH = "/api/fleet/agents"
PER_PAGE = 500
MAX_AGENTS = 10000            # Fleet refuses page * perPage > 10 000


def _clean(msg: str, cfg: AgentSourceConfig) -> str:
    return (msg.replace(cfg.api_key, "***") if cfg.api_key else msg)[:300]


_BASE_RE = re.compile(r"[A-Za-z0-9._~-]+(/[A-Za-z0-9._~-]+)*")


def _path(cfg: AgentSourceConfig) -> str:
    base = (cfg.base_path or "").strip().strip("/")
    if base and (not _BASE_RE.fullmatch(base) or any(p in (".", "..") for p in base.split("/"))):
        raise AgentSourceError("Đường dẫn gốc Kibana không hợp lệ.")
    return (f"/{base}" if base else "") + PATH


def _get(cfg: AgentSourceConfig, path: str, params: Dict[str, Any]) -> Any:
    if path != _path(cfg):
        raise AgentSourceError(f"Chặn đường dẫn {path[:80]!r}: ICO chỉ đọc danh sách agent Fleet.")
    key = (cfg.api_key or "").strip()
    if not key:
        raise AgentSourceError("Chưa có API key Fleet.")
    if not all(0x21 <= ord(c) <= 0x7E for c in key):
        raise AgentSourceError("API key Fleet có ký tự điều khiển hoặc ngoài ASCII — dán lại key.")
    scheme = "http" if cfg.scheme == "http" else "https"
    client = JsonClient(cfg, f"{scheme}://{cfg.host}:{cfg.port}", product="Kibana Fleet", api_hint="Kibana Fleet",
                        allow=lambda m, p: False, proxy=False)
    try:
        res, _ = client.request("GET", path, params, headers={"Authorization": f"ApiKey {key}"})
    except AgentSourceError as exc:
        raise AgentSourceError(_clean(f"{exc} {getattr(exc, 'detail', None) or ''}".strip(), cfg), status=exc.status) from None
    if not isinstance(res, dict):
        raise AgentSourceError("Fleet trả về dữ liệu không đúng dạng.")
    return res


def _text(v: Any, n: int = 255) -> Optional[str]:
    t = "".join(c for c in str(v) if c.isprintable()).strip() if isinstance(v, (str, int)) else ""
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


def collect(cfg: AgentSourceConfig) -> Dict[str, Any]:
    path, agents, seen, page = _path(cfg), [], 0, 1
    while True:
        if page * PER_PAGE > MAX_AGENTS:
            raise AgentSourceError(f"Fleet có quá {MAX_AGENTS:,} agent".replace(",", ".") + " — API không phân trang tiếp được.")
        res = _get(cfg, path, {"page": page, "perPage": PER_PAGE, "showInactive": "true"})
        items = res.get("items") if isinstance(res.get("items"), list) else []
        agents += [a for a in map(parse_agent, items) if a]
        seen += len(items)
        total = int_or_0(res.get("total"))
        if len(items) < PER_PAGE or (total > 0 and seen >= total):
            break
        page += 1
    return {"version": None, "agents": dedupe(agents), "raw": seen}


def test(cfg: AgentSourceConfig) -> Dict[str, Any]:
    res = _get(cfg, _path(cfg), {"page": 1, "perPage": 1})
    return {"version": None, "agents": int_or_0(res.get("total"))}
