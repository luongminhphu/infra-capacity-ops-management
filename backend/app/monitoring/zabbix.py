"""Zabbix API (JSON-RPC, api_jsonrpc.php) — read-only client and parser.

Every Zabbix call is a POST, so the HTTP method proves nothing: `call` is the ONLY way out and sends just the methods in
READ_METHODS (exact `str` match, checked before anything is built or sent). Refused, among others: user.login /
user.logout (API token only), script.execute, event.acknowledge, configuration.export / import, task.create,
history.clear, any *.create / *.update / *.delete / *.massadd. JsonClient additionally allows only POST to cfg.api_path.

Auth: apiinfo.version goes without credentials. Zabbix >= 6.4: header `Authorization: Bearer <token>`; 5.4 – 6.3: `auth`
field of the body; < 5.4 has no API tokens. Errors never contain the token. host.get always names its output fields
(never "extend") so nothing beyond the listed fields leaves Zabbix.
"""
import re
from typing import Any, Dict, List, Optional, Tuple

from ..shared.identity import norm_mac, norm_serial
from ..storage.http import JsonClient
from . import MonitoringConfig, MonitoringError

READ_METHODS = frozenset({"apiinfo.version", "host.get"})
BATCH = 500
MAX_HOSTS = 50000
HOST_FIELDS = ["hostid", "host", "name", "status", "flags", "maintenance_status"]
IFACE_FIELDS = ["interfaceid", "ip", "dns", "useip", "main", "type", "available"]
INVENTORY_FIELDS = ["serialno_a", "macaddress_a"]
_AVAIL = {"1": "ok", "2": "bad"}


def parse_version(text: Any) -> Tuple[int, int]:
    m = re.match(r"\s*(\d+)\.(\d+)", str(text or ""))
    if not m:
        raise MonitoringError(f"Không đọc được phiên bản Zabbix từ «{str(text)[:40]}».")
    return int(m.group(1)), int(m.group(2))


def _clean(msg: str, cfg: MonitoringConfig) -> str:
    if cfg.api_token:
        msg = msg.replace(cfg.api_token, "***")
    return msg[:300]


def call(cfg: MonitoringConfig, method: str, params: Dict[str, Any], version: Optional[Tuple[int, int]] = None) -> Any:
    """One JSON-RPC call. `version` (major, minor) skips the apiinfo.version round trip for authenticated methods."""
    if type(method) is not str or method not in READ_METHODS:
        raise MonitoringError(f"Chặn method {str(method)[:60]!r}: ICO chỉ đọc dữ liệu Zabbix.")
    if not isinstance(params, dict):
        raise MonitoringError("Tham số Zabbix phải là một object.")
    token = (cfg.api_token or "").strip()
    if any(ord(c) < 32 or ord(c) == 127 for c in token):
        raise MonitoringError("API token Zabbix có ký tự điều khiển — dán lại token.")
    body: Dict[str, Any] = {"jsonrpc": "2.0", "method": method, "params": params, "id": 1}
    headers: Dict[str, str] = {}
    if method != "apiinfo.version":
        if not token:
            raise MonitoringError("Chưa có API token Zabbix.")
        if version is None:
            version = parse_version(call(cfg, "apiinfo.version", {}))
        if version < (5, 4):
            raise MonitoringError("Zabbix < 5.4 không có API token — nâng cấp hoặc dùng bản 6.0 trở lên.")
        if version >= (6, 4):
            headers["Authorization"] = f"Bearer {token}"
        else:
            body["auth"] = token
    path = "/" + (cfg.api_path or "").strip().lstrip("/")
    scheme = "http" if cfg.scheme == "http" else "https"
    client = JsonClient(cfg, f"{scheme}://{cfg.host}:{cfg.port}", product="Zabbix", api_hint="Zabbix",
                        allow=lambda m, p: m == "POST" and p == path, retries=False, proxy=False)
    res, _ = client.request("POST", path, headers=headers, body=body)
    if not isinstance(res, dict):
        raise MonitoringError("Zabbix trả về dữ liệu không đúng dạng JSON-RPC.")
    err = res.get("error")
    if err:
        msg = _clean(f"{(err or {}).get('message', '')} {(err or {}).get('data', '')}".strip() if isinstance(err, dict) else str(err), cfg)
        if "not authorized" in msg.lower():
            msg += " — kiểm tra API token và quyền nhóm host; máy chủ web có thể đang nuốt header Authorization."
        raise MonitoringError(f"Zabbix báo lỗi: {msg}")
    return res.get("result")


def _rows(result: Any) -> List[Dict[str, Any]]:
    """host.get result: must be a list; non-dict items and items without hostid are skipped."""
    if not isinstance(result, list):
        raise MonitoringError("Zabbix trả về danh sách host không đúng dạng.")
    return [h for h in result if isinstance(h, dict) and h.get("hostid") not in (None, "")]


def _text(v: Any, n: int = 255) -> Optional[str]:
    t = str(v).strip() if isinstance(v, (str, int)) else ""
    return t[:n] or None


def parse_host(raw: Dict[str, Any]) -> Dict[str, Any]:
    ifaces = []
    for i in (x for x in raw.get("interfaces") or [] if isinstance(x, dict)):
        ifaces.append({"ip": _text(i.get("ip"), 64), "dns": _text(i.get("dns")), "useip": str(i.get("useip")) == "1",
                       "main": str(i.get("main")) == "1", "type": _text(i.get("type"), 4),
                       "available": _AVAIL.get(str(i.get("available")), "unknown")})
    states = {i["available"] for i in ifaces}
    inv = raw.get("inventory")
    inv = inv if isinstance(inv, dict) else {}                      # Zabbix sends [] when the host has no inventory
    groups = raw.get("hostgroups") if raw.get("hostgroups") is not None else raw.get("groups")
    return {"hostid": str(raw.get("hostid")), "host": _text(raw.get("host")), "name": _text(raw.get("name")),
            "enabled": str(raw.get("status")) == "0", "maintenance": str(raw.get("maintenance_status")) == "1",
            "discovered": str(raw.get("flags")) == "4",
            "groups": sorted({g["name"][:255] for g in groups or [] if isinstance(g, dict) and g.get("name")}),
            "interfaces": ifaces, "available": "bad" if "bad" in states else "ok" if "ok" in states else "unknown",
            "serial": norm_serial(inv.get("serialno_a")) or None, "mac": norm_mac(inv.get("macaddress_a")) or None}


def _detail_params(version: Tuple[int, int], ids: List[str]) -> Dict[str, Any]:
    groups = "selectHostGroups" if version >= (6, 2) else "selectGroups"
    return {"output": HOST_FIELDS, "hostids": ids, "selectInterfaces": IFACE_FIELDS, "selectInventory": INVENTORY_FIELDS,
            groups: ["name"]}


def collect(cfg: MonitoringConfig) -> Dict[str, Any]:
    version_text = call(cfg, "apiinfo.version", {})
    version = parse_version(version_text)
    ids = [str(h["hostid"]) for h in _rows(call(cfg, "host.get", {"output": ["hostid"]}, version))]
    if not ids:
        raise MonitoringError("Token không thấy host nào — kiểm tra quyền nhóm host của user API.")
    if len(ids) > MAX_HOSTS:
        raise MonitoringError(f"Zabbix có {len(ids)} host, vượt giới hạn {MAX_HOSTS}.")
    hosts = []
    for i in range(0, len(ids), BATCH):
        hosts += [parse_host(raw) for raw in _rows(call(cfg, "host.get", _detail_params(version, ids[i:i + BATCH]), version))]
    if not hosts:
        raise MonitoringError("Zabbix không trả chi tiết host nào — giữ dữ liệu cũ.")
    return {"version": str(version_text)[:32], "hosts": hosts}


def test(cfg: MonitoringConfig) -> Dict[str, Any]:
    """Connection test: version + one host."""
    version_text = call(cfg, "apiinfo.version", {})
    if not _rows(call(cfg, "host.get", {"output": ["hostid"], "limit": 1}, parse_version(version_text))):
        raise MonitoringError("Token không thấy host nào — kiểm tra quyền nhóm host của user API.")
    return {"version": str(version_text)[:32]}
