"""Flex Appliance REST client — GET only, fixed path + parameter whitelist checked BEFORE anything is sent.
Refused (never reach the network): login / tokens / metrics / any other path, `live=` and unknown params, any non-GET."""
import datetime as dt
import json
import re
import urllib.parse
from typing import Any, Dict, Optional

from jose import jwt

from ..storage.http import JsonClient
from . import FlexConfig, FlexError

_NODE = r"(?P<n>[A-Za-z0-9._-]+)"
_ROUTES = (  # (path regex, allowed params)
    (re.compile(r"/v1/nodes"), ({},)),
    (re.compile(rf"/v1/nodes/{_NODE}"), ({},)),
    (re.compile(rf"/v1/nodes/{_NODE}/health/hardware"), ({}, {"include": "all"})),
    (re.compile(rf"/v1/nodes/{_NODE}/health/services"), ({},)),       # never `live=` (FX-2)
    (re.compile(r"/v3/storage"), ({}, {"include": "enclosures"})),
    (re.compile(r"/v3/instances"), ({},)),
)
STALE_NOTE = "Flex < 5.0 không có API phần cứng (404) — nâng cấp lên 5.0 trở lên để xem phần cứng."
NO_PERMISSION_NOTE = "Token không có quyền đọc phần cứng (403) — dùng personal API token của tài khoản đủ quyền xem."


def check(path: str, params: Optional[Dict[str, Any]]) -> None:
    for rx, allowed in _ROUTES:
        m = rx.fullmatch(path)
        if m:
            name = m.groupdict().get("n")
            if name is not None and (name.strip(".") == "" or ".." in name):
                raise FlexError(f"Chặn tên node {name[:40]!r}.")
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
        self._token = token

    def get(self, path: str, params: Optional[Dict[str, Any]] = None) -> Any:
        check(path, params)
        try:
            return self.http.get(path, params or None)
        except FlexError as exc:     # an error text must never carry the token (it is stored and shown)
            mask = lambda t: None if t is None else t.replace(self._token, "***")  # noqa: E731
            msg = auth_error(exc.status, path, mask(exc.detail), token_expires_at(self._token)) or mask(str(exc))
            raise FlexError(msg, status=exc.status, detail=mask(exc.detail), reason=mask(exc.reason)) from None


def auth_error(status: Optional[int], path: str, detail: Optional[str], expires: Optional[dt.datetime],
               now: Optional[dt.datetime] = None) -> Optional[str]:
    """Flex-specific text for 401 / 403 (the shared storage text speaks of roles, which says nothing about a Flex token)."""
    if status not in (401, 403):
        return None
    from ..timeutil import to_vn_str
    now = now or dt.datetime.utcnow()
    why = (f"token đã hết hạn lúc {to_vn_str(expires)}" if expires and expires <= now
           else "token là predefined token (Metrics / Support), bị thu hồi, sai, hoặc tài khoản tạo token không có quyền xem appliance")
    flex_msg = ""
    try:
        doc = json.loads(detail or "")
        text = next((doc[k] for k in ("message", "errorMessage", "error", "detail") if isinstance(doc.get(k), str)), "")
        flex_msg = f" Flex: “{text[:160]}”." if text else ""
    except (ValueError, AttributeError):
        pass
    return (f"Flex từ chối token khi đọc {path} ({status}) — {why}.{flex_msg} Tạo personal API token mới trên "
            "Flex Appliance Console bằng tài khoản có quyền xem rồi dán lại ở Cài đặt → Kết nối nguồn dữ liệu.")


def token_expires_at(token: str) -> Optional[dt.datetime]:
    """`exp` of a JWT payload (signature not checked); None when the token is not a JWT."""
    try:
        exp = jwt.get_unverified_claims(token or "").get("exp")
        return dt.datetime.fromtimestamp(int(exp), dt.timezone.utc).replace(tzinfo=None)
    except Exception:  # noqa: BLE001 — anything wrong = unknown expiry
        return None


def _items(doc: Any) -> list:
    if isinstance(doc, dict):
        doc = next((doc[k] for k in ("data", "nodes", "items", "instances") if isinstance(doc.get(k), list)), [])
    return [x for x in doc if isinstance(x, dict)] if isinstance(doc, list) else []


def collect(cfg: FlexConfig) -> Dict[str, Any]:
    from .parse import hardware_error, parse_instance, parse_node, parse_services, parse_storage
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
            err = None
            if exc.status == 404:
                node["note"] = STALE_NOTE
            elif exc.status == 403:
                node["note"] = NO_PERMISSION_NOTE
            else:
                if exc.status is None or exc.status >= 500 or exc.status < 300:
                    try:
                        err = hardware_error(json.loads(exc.detail or ""))
                    except ValueError:
                        err = None
                if err:
                    node.update(err)
                else:
                    node["error"] = str(exc)[:300]
        try:
            node["services"] = parse_services(cli.get(base[:-len("hardware")] + "services"))
        except FlexError:
            node["services"] = None
        nodes.append(node)
    if not nodes:
        raise FlexError("Flex trả 0 node — giữ dữ liệu lần trước.")
    notes = []
    try:
        storage = parse_storage(cli.get("/v3/storage", {"include": "enclosures"}))
    except FlexError as exc:
        storage = None
        notes.append(f"Không đọc được dung lượng: {str(exc)[:200]}")
    try:
        instances = [parse_instance(i) for i in _items(cli.get("/v3/instances"))]
    except FlexError as exc:
        instances = None                      # None = keep the previous read (store)
        notes.append(f"Không đọc được instance: {str(exc)[:200]}")
    note = " ".join(notes) or None
    return {"nodes": nodes, "storage": storage, "instances": instances, "note": note,
            "tokenExpiresAt": token_expires_at(cfg.token)}


def test(cfg: FlexConfig) -> str:
    """Connection test for Cài đặt → Nguồn dữ liệu: reads /v1/nodes only. Raises FlexError (token already masked)."""
    nodes = _items(FlexClient(cfg).get("/v1/nodes"))
    version = next((n.get("version") for n in nodes if n.get("version") and n.get("version") != "-"), "?")
    return f"Kết nối tốt — Flex {version} · {len(nodes)} node."
