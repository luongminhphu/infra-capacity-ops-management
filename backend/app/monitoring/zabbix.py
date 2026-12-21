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
import time
from typing import Any, Dict, List, Optional, Tuple

from ..shared.identity import norm_mac, norm_serial
from ..storage.http import JsonClient
from . import MonitoringConfig, MonitoringError
from .devices import PLAIN_SEARCH, VALUEMAP_SEARCH, parse_device

READ_METHODS = frozenset({"apiinfo.version", "host.get", "item.get", "trend.get"})
BATCH = 500
MAX_HOSTS = 50000
HOST_FIELDS = ["hostid", "host", "name", "status", "flags", "maintenance_status"]
IFACE_FIELDS = ["interfaceid", "ip", "dns", "useip", "main", "type", "available"]
INVENTORY_FIELDS = ["serialno_a", "macaddress_a"]
ITEM_FIELDS = ["itemid", "hostid", "key_", "lastvalue", "lastclock"]
TREND_FIELDS = ["itemid", "clock", "num", "value_max"]
TREND_BATCH = 50
MAX_DEVICE_ITEMS = 50000
DEVICE_BATCH = 20
TREND_DAYS = 30
ITEM_KEY_SEARCH = ["vfs.fs.size[", "vfs.fs.dependent.size[", "vm.memory.util", "vm.memory.size[total]"]
_AVAIL = {"1": "ok", "2": "bad"}
_FS_KEY = re.compile(r"^vfs\.fs\.(?:dependent\.)?size\[(.*)\]$", re.S)
_SKIP_FS = ("/boot", "/snap/")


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


def _split_params(text: str) -> List[str]:
    """Zabbix key parameters: commas split unless inside double quotes (\\" escapes a quote)."""
    out, cur, quoted, i = [], "", False, 0
    while i < len(text):
        c = text[i]
        if quoted and c == "\\" and text[i + 1:i + 2] == '"':
            cur += '"'
            i += 1
        elif c == '"':
            quoted = not quoted
        elif c == "," and not quoted:
            out.append(cur.strip())
            cur = ""
        else:
            cur += c
        i += 1
    return out + [cur.strip()]


def parse_item_key(key: Any) -> Optional[Tuple[str, str, str]]:
    """(kind, fs, metric) of an item key we read, else None. kind fs: metric pused | total; kind mem: pused | total."""
    key = str(key or "").strip()
    if key in ("vm.memory.utilization", "vm.memory.util", "vm.memory.utilization[]", "vm.memory.util[]"):
        return ("mem", "", "pused")
    if key == "vm.memory.size[total]":
        return ("mem", "", "total")
    m = _FS_KEY.match(key)
    if not m:
        return None
    params = _split_params(m.group(1))
    fs, metric = params[0], params[1] if len(params) > 1 else ""
    if metric not in ("pused", "total") or not fs or fs.startswith("{#") or fs.startswith(_SKIP_FS):
        return None
    return ("fs", fs[:255], metric)


def _num(v: Any) -> Optional[float]:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def parse_items(raw: List[Any]) -> List[Dict[str, Any]]:
    """item.get rows → items we read (value / epoch None when the item never got a value: lastclock 0 or empty)."""
    out = []
    for r in raw:
        if not isinstance(r, dict) or r.get("hostid") in (None, "") or r.get("itemid") in (None, ""):
            continue
        parsed = parse_item_key(r.get("key_"))
        if not parsed:
            continue
        clock = int(_num(r.get("lastclock")) or 0)
        value = _num(r.get("lastvalue")) if clock else None
        out.append({"hostid": str(r["hostid"]), "itemid": str(r["itemid"]), "kind": parsed[0], "fs": parsed[1], "metric": parsed[2],
                    "value": value, "measuredAt": clock if value is not None else None})
    return out


def collect_items(cfg: MonitoringConfig, version: Tuple[int, int], hostids: List[str]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for i in range(0, len(hostids), BATCH):
        params = {"output": ITEM_FIELDS, "hostids": hostids[i:i + BATCH], "monitored": True,
                  "filter": {"status": "0", "state": "0"}, "search": {"key_": ITEM_KEY_SEARCH},
                  "searchByAny": True, "startSearch": True}
        result = call(cfg, "item.get", params, version)
        if not isinstance(result, list):
            raise MonitoringError("Zabbix trả về danh sách item không đúng dạng.")
        out += parse_items(result)
    return out


def summarize_trend(points: List[Dict[str, Any]], now_ts: float) -> Dict[str, Any]:
    """Trend rows {clock, num, value_avg, value_max} → peakPct (max of value_max), trendDays (UTC days with samples) and
    slopePctDay (least squares of the daily max over the day number, None under 7 days). Rows older than TREND_DAYS are ignored."""
    daily: Dict[int, float] = {}
    for p in points or []:
        clock, vmax = _num(p.get("clock")), _num(p.get("value_max"))
        if clock is None or vmax is None or (_num(p.get("num")) or 0) <= 0 or clock < now_ts - TREND_DAYS * 86400:
            continue
        day = int(clock // 86400)
        daily[day] = max(daily.get(day, vmax), vmax)
    if not daily:
        return {"peakPct": None, "trendDays": None, "slopePctDay": None}
    slope = None
    if len(daily) >= 7:
        xs, ys = list(daily), list(daily.values())
        mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
        den = sum((x - mx) ** 2 for x in xs)
        slope = round(sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den, 3) if den else None
    return {"peakPct": round(max(daily.values()), 2), "trendDays": len(daily), "slopePctDay": slope}


def collect_trends(cfg: MonitoringConfig, version: Tuple[int, int], itemids: List[str], budget_s: float, max_items: int,
                   clock=time.monotonic) -> Tuple[Dict[str, Dict[str, Any]], Optional[str]]:
    """trend.get of the given item ids (callers pass only pused items), 50 per call → ({itemid: summary}, error text | None).
    The item cap, the time budget or the first failed call stops the round; the ids left out are the cut."""
    deadline = clock() + budget_s
    now = time.time()
    ids = list(itemids)
    ids = ids[:max(0, max_items)]
    out: Dict[str, Dict[str, Any]] = {}
    for i in range(0, len(ids), TREND_BATCH):
        if clock() > deadline:
            break
        batch = ids[i:i + TREND_BATCH]
        try:
            result = call(cfg, "trend.get", {"output": TREND_FIELDS, "itemids": batch, "time_from": int(now - TREND_DAYS * 86400)}, version)
            if not isinstance(result, list):
                raise MonitoringError("Zabbix trả về dữ liệu trend không đúng dạng.")
        except MonitoringError as exc:   # any trend failure (timeout, 5xx, method not allowed) stops the round, items still count
            return out, f"trend.get: {exc}"[:300]
        grouped: Dict[str, List[Dict[str, Any]]] = {x: [] for x in batch}
        for p in result:
            if isinstance(p, dict) and str(p.get("itemid")) in grouped:
                grouped[str(p["itemid"])].append(p)
        out.update({k: summarize_trend(v, now) for k, v in grouped.items()})
    return out, None


def collect_metrics(cfg: MonitoringConfig, version: Tuple[int, int], hostids: List[str], want_trend: bool, need_trend) -> Dict[str, Any]:
    """Items of `hostids` (+ 30-day trend summaries of the pused items `need_trend` accepts, when want_trend).
    {"items": [...], "trends": {itemid: summary}, "cut": number of items left unread}."""
    from ..config import get_settings
    st = get_settings()
    items = collect_items(cfg, version, hostids)
    trends: Dict[str, Dict[str, Any]] = {}
    cut, error = 0, None
    if want_trend:
        ids = [i["itemid"] for i in items if i["metric"] == "pused" and need_trend(i)]
        trends, error = collect_trends(cfg, version, ids, st.zabbix_trend_budget_seconds, st.zabbix_trend_max_items)
        cut = len(ids) - len(trends)
    return {"items": items, "trends": trends, "cut": cut, "trendError": error}


def collect_devices(cfg: MonitoringConfig, version: Tuple[int, int], hostids: List[str]) -> Dict[str, Dict[str, Any]]:
    """Hardware items of the network device hosts → {hostid: parse_device(items)}. Two item.get per batch: sensor / cluster keys
    with their valuemap, every other key without it (keeps the response small)."""
    by_host: Dict[str, List[Dict[str, Any]]] = {h: [] for h in hostids}
    total = 0
    for i in range(0, len(hostids), DEVICE_BATCH):
        for keys, valuemap in ((VALUEMAP_SEARCH, True), (PLAIN_SEARCH, False)):
            params = {"output": ITEM_FIELDS + ["name", "value_type", "state"], "hostids": hostids[i:i + DEVICE_BATCH], "monitored": True,
                      "filter": {"status": "0"}, "search": {"key_": keys}, "searchByAny": True, "startSearch": True}
            if valuemap:
                params["selectValueMap"] = ["mappings"]
            result = call(cfg, "item.get", params, version)
            if not isinstance(result, list):
                raise MonitoringError("Zabbix trả về danh sách item thiết bị không đúng dạng.")
            total += len(result)
            if total > MAX_DEVICE_ITEMS:
                raise MonitoringError(f"Item thiết bị vượt giới hạn {MAX_DEVICE_ITEMS} — thu hẹp nhóm host thiết bị.")
            for r in result:
                if isinstance(r, dict) and str(r.get("hostid")) in by_host:
                    by_host[str(r["hostid"])].append(r)
    return {h: parse_device(items) for h, items in by_host.items()}
