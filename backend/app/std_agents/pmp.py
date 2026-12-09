"""ManageEngine Patch Manager Plus API 1.4 (on-prem; same API as Endpoint Central) — read-only client and parser.
GET /api/1.4/som/computers only, header `Authorization: <authtoken>` pasted by the admin (no /desktop/authentication call)."""
from typing import Any, Dict, Optional

from ..itsm.sdp import _ms, ms_to_dt
from . import AgentSourceConfig, AgentSourceError, clean, get_json, int_or_0, norm_ips, norm_macs, text as _text

PATH = "/api/1.4/som/computers"
PAGE_LIMIT = 500
MAX_COMPUTERS = 50000
INSTALLED = 22                # installation_status: som/computers also lists discovered but not installed machines
_LIVE = {1: "online", 2: "offline"}


def _get(cfg: AgentSourceConfig, path: str, params: Dict[str, Any]) -> Dict[str, Any]:
    if path != PATH:
        raise AgentSourceError(f"Chặn đường dẫn {path[:80]!r}: ICO chỉ đọc danh sách máy của Patch Manager Plus.")
    res = get_json(cfg, path, params, "Patch Manager Plus", "authtoken Patch Manager Plus", "token", lambda k: {"Authorization": k})
    if str(res.get("status", "")).lower() == "error":      # the API answers HTTP 200 with an error body
        raise AgentSourceError("Patch Manager Plus báo lỗi: " + clean(str(res.get("error_description") or res.get("error_code") or ""), cfg.api_key))
    return res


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
            "lastCheckin": ms_to_dt(_ms(item.get("agent_last_contact_time"))), "policyId": None}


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
