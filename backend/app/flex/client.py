"""Flex Appliance REST client — GET only, fixed path + parameter whitelist checked BEFORE anything is sent.
Refused (never reach the network): login / tokens / metrics / any other path, `live=` and unknown params, any non-GET."""
import base64
import datetime as dt
import json
import re
import urllib.parse
from typing import Any, Dict, Optional

from ..storage.http import JsonClient
from . import FlexConfig, FlexError

_NODE = r"(?P<n>[A-Za-z0-9._-]+)"
_ROUTES = (  # (path regex, allowed params)
    (re.compile(r"/v1/nodes"), ({},)),
    (re.compile(rf"/v1/nodes/{_NODE}"), ({},)),
    (re.compile(rf"/v1/nodes/{_NODE}/health/hardware"), ({}, {"include": "all"})),
    (re.compile(r"/v3/storage"), ({}, {"include": "enclosures"})),
    (re.compile(r"/v3/instances"), ({},)),
)
STALE_NOTE = "Flex < 5.0 không có API phần cứng (404) — nâng cấp lên 5.0 trở lên để xem phần cứng."
NO_PERMISSION_NOTE = "Token không có quyền đọc phần cứng (403) — dùng personal API token của tài khoản đủ quyền xem."


def check(path: str, params: Optional[Dict[str, Any]]) -> None:
    for rx, allowed in _ROUTES:
        if rx.fullmatch(path):
            if (params or {}) in allowed:
                return
            raise FlexError(f"Chặn tham số {sorted((params or {}))} cho {path}: ICO chỉ đọc Flex bằng tham số đã duyệt.")
    raise FlexError(f"Chặn đường dẫn {path[:80]!r}: ICO chỉ đọc dữ liệu Flex Appliance.")


class FlexClient:
    def __init__(self, cfg: FlexConfig):
        token = (cfg.token or "").strip()
        if not token:
            raise FlexError("Chưa có API token Flex.")
        if any(ord(c) < 32 or ord(c) == 127 for c in token):
            raise FlexError("API token Flex có ký tự điều khiển — dán lại token.")
        self.http = JsonClient(cfg, f"https://{cfg.host}:{cfg.port}/api", product="Flex Appliance",
                               api_hint="Flex Appliance REST", allow=lambda m, p: False, proxy=False)
        self.http.headers["X-Auth-Token"] = token

    def get(self, path: str, params: Optional[Dict[str, Any]] = None) -> Any:
        check(path, params)
        return self.http.get(path, params or None)


def token_expires_at(token: str) -> Optional[dt.datetime]:
    """`exp` of a JWT payload (signature not checked); None when the token is not a JWT."""
    try:
        seg = (token or "").split(".")[1]
        exp = json.loads(base64.urlsafe_b64decode(seg + "=" * (-len(seg) % 4))).get("exp")
        return dt.datetime.fromtimestamp(int(exp), dt.timezone.utc).replace(tzinfo=None)
    except Exception:  # noqa: BLE001 — anything wrong = unknown expiry
        return None


def _items(doc: Any) -> list:
    if isinstance(doc, dict):
        doc = next((doc[k] for k in ("data", "nodes", "items", "instances") if isinstance(doc.get(k), list)), [])
    return [x for x in doc if isinstance(x, dict)] if isinstance(doc, list) else []


def collect(cfg: FlexConfig) -> Dict[str, Any]:
    from .parse import hardware_error, parse_instance, parse_node, parse_storage
    cli = FlexClient(cfg)
    nodes = []
    for item in _items(cli.get("/v1/nodes")):
        node = parse_node(item)
        if not node["name"]:
            continue
        base = f"/v1/nodes/{urllib.parse.quote(node['name'], safe='')}/health/hardware"
        node.update(hardware=None, faults=None, note=None, error=None)
        try:
            node["faults"], node["hardware"] = (cli.get(base), cli.get(base, {"include": "all"}))
            err = hardware_error(node["faults"]) or hardware_error(node["hardware"])
            if err:
                node.update(err, faults=None, hardware=None)
        except FlexError as exc:
            node["faults"] = node["hardware"] = None
            try:
                err = hardware_error(json.loads(exc.detail or ""))
            except ValueError:
                err = None
            if err:
                node.update(err)
            elif exc.status == 404:
                node["note"] = STALE_NOTE
            elif exc.status == 403:
                node["note"] = NO_PERMISSION_NOTE
            else:
                node["error"] = str(exc)[:300]
        nodes.append(node)
    storage = parse_storage(cli.get("/v3/storage", {"include": "enclosures"}))
    try:
        instances = [parse_instance(i) for i in _items(cli.get("/v3/instances"))]
        note = None
    except FlexError as exc:
        instances, note = [], f"Không đọc được instance: {str(exc)[:200]}"
    return {"nodes": nodes, "storage": storage, "instances": instances, "note": note,
            "tokenExpiresAt": token_expires_at(cfg.token)}
