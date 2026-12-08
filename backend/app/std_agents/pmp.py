"""ManageEngine Patch Manager Plus API 1.4 (on-prem; same API as Endpoint Central) — read-only client and parser.
GET /api/1.4/som/computers only, header `Authorization: <authtoken>` pasted by the admin (no /desktop/authentication call)."""
import datetime as dt
from typing import Any, Dict, Optional

from ..storage.http import JsonClient
from . import AgentSourceConfig, AgentSourceError, int_or_0, norm_ips, norm_macs

PATH = "/api/1.4/som/computers"
PAGE_LIMIT = 500
MAX_COMPUTERS = 50000
INSTALLED = 22                # installation_status: som/computers also lists discovered but not installed machines
_LIVE = {1: "online", 2: "offline"}


def _clean(msg: str, cfg: AgentSourceConfig) -> str:
    return (msg.replace(cfg.api_key, "***") if cfg.api_key else msg)[:300]


def _get(cfg: AgentSourceConfig, path: str, params: Dict[str, Any]) -> Dict[str, Any]:
    if path != PATH:
        raise AgentSourceError(f"Chặn đường dẫn {path[:80]!r}: ICO chỉ đọc danh sách máy của Patch Manager Plus.")
    token = (cfg.api_key or "").strip()
    if not token:
        raise AgentSourceError("Chưa có authtoken Patch Manager Plus.")
    if not all(0x21 <= ord(c) <= 0x7E for c in token):
        raise AgentSourceError("Authtoken Patch Manager Plus có ký tự điều khiển hoặc ngoài ASCII — dán lại token.")
    scheme = "http" if cfg.scheme == "http" else "https"
    client = JsonClient(cfg, f"{scheme}://{cfg.host}:{cfg.port}", product="Patch Manager Plus", api_hint="Patch Manager Plus",
                        allow=lambda m, p: False, proxy=False)
    try:
        res, _ = client.request("GET", path, params, headers={"Authorization": token})
    except AgentSourceError as exc:
        raise AgentSourceError(_clean(f"{exc} {getattr(exc, 'detail', None) or ''}".strip(), cfg), status=exc.status) from None
    if not isinstance(res, dict):
        raise AgentSourceError("Patch Manager Plus trả về dữ liệu không đúng dạng.")
    if str(res.get("status", "")).lower() == "error":      # the API answers HTTP 200 with an error body
        raise AgentSourceError("Patch Manager Plus báo lỗi: " + _clean(str(res.get("error_description") or res.get("error_code") or ""), cfg))
    return res


def _text(v: Any, n: int = 255) -> Optional[str]:
    t = "".join(c for c in str(v) if c.isprintable()).strip() if isinstance(v, (str, int)) else ""
    return t[:n] or None


def _epoch_ms(v: Any) -> Optional[dt.datetime]:
    try:
        ms = int(v)
        return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).replace(tzinfo=None) if ms > 0 else None
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def parse_computer(item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """None for a machine whose agent is not installed (installation_status != 22) or an item without resource_id."""
    if not isinstance(item, dict) or item.get("resource_id") in (None, ""):
        return None
    try:
        if int(item.get("installation_status")) != INSTALLED:
            return None
    except (TypeError, ValueError):
        return None
    try:
        live = _LIVE.get(int(item.get("computer_live_status")), "unknown")
    except (TypeError, ValueError):
        live = "unknown"
    full = _text(item.get("full_name"))
    return {"agentId": str(item["resource_id"])[:128], "hostname": _text(item.get("resource_name")) or full,
            "fqdn": full if full and "." in full else None, "ips": norm_ips(item.get("ip_address")),
            "macs": norm_macs(item.get("mac_address")), "os": _text(item.get("os_name")),
            "version": _text(item.get("agent_version"), 32), "status": live,
            "lastCheckin": _epoch_ms(item.get("agent_last_contact_time")), "policyId": None}


def collect(cfg: AgentSourceConfig) -> Dict[str, Any]:
    out, seen, page = [], 0, 1
    while True:
        res = _get(cfg, PATH, {"page": page, "pagelimit": PAGE_LIMIT})
        body = res.get("message_response") if isinstance(res.get("message_response"), dict) else {}
        items = body.get("computers") if isinstance(body.get("computers"), list) else []
        out += [c for c in map(parse_computer, items) if c]
        seen += len(items)
        total = int_or_0(body.get("total"))
        if len(items) < PAGE_LIMIT or (total > 0 and seen >= total):
            break
        if seen >= MAX_COMPUTERS:
            raise AgentSourceError(f"Patch Manager Plus có hơn {MAX_COMPUTERS} máy — vượt giới hạn.")
        page += 1
    return {"version": None, "agents": out, "raw": seen}


def test(cfg: AgentSourceConfig) -> Dict[str, Any]:
    res = _get(cfg, PATH, {"page": 1, "pagelimit": 1})
    body = res.get("message_response") if isinstance(res.get("message_response"), dict) else {}
    return {"version": None, "agents": int_or_0(body.get("total"))}
