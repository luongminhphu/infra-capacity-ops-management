"""Sophos Central API client, read-only (CLAUDE.md rule 1).

Flow: POST id.sophos.com token (the only non-GET call) → GET /whoami/v1 (tenant / organization / partner + data region)
→ GET {region}/endpoint/v1/endpoints (pages of 500, pageFromKey) + GET {region}/common/v1/alerts?from=<cursor>.
The token never goes to a host outside TOKEN_URL / GLOBAL_URL / a region matching REGION_RE (SSRF / token leak).
"""
import datetime as dt
import json
import logging
import re
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from ..shared.identity import ip_for_identity, norm_mac
from ..storage.http import JsonClient
from . import EndpointConfig, EndpointError

logger = logging.getLogger(__name__)

TOKEN_URL = "https://id.sophos.com/api/v2/oauth2/token"
GLOBAL_URL = "https://api.central.sophos.com"
REGION_RE = re.compile(r"^https://api-[a-z0-9]{2,12}\.central\.sophos\.com$")
PAGE_SIZE = 500
ALERT_PAGE = 100
MAX_PAGES = 200                       # 100 000 endpoints / tenant: stop rather than loop on a broken nextKey
FIRST_ALERT_DAYS = 7
HEALTH = {"good": "good", "suspicious": "suspicious", "bad": "bad"}


def allow(method: str, url: str) -> bool:
    """The only write-shaped call: the OAuth token request."""
    return method == "POST" and url == TOKEN_URL


def region_ok(url: Any) -> bool:
    return isinstance(url, str) and bool(REGION_RE.match(url.rstrip("/")))


class Client:
    def __init__(self, cfg: EndpointConfig):
        self.cfg = cfg
        self.http = JsonClient(cfg, GLOBAL_URL, product="Sophos Central", api_hint="Sophos Central API", allow=allow)

    def login(self) -> None:
        if not allow("POST", TOKEN_URL):            # pragma: no cover — documents the rule at the call site
            raise EndpointError("Chặn lời gọi lấy token.")
        body = urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": self.cfg.username,
                                       "client_secret": self.cfg.password, "scope": "token"}).encode()
        req = urllib.request.Request(TOKEN_URL, data=body, method="POST",
                                     headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"})
        try:
            with self.http.opener.open(req, timeout=self.cfg.timeout) as resp:
                data = json.loads(resp.read(1024 * 1024) or b"{}")
        except OSError as exc:
            err = self.http._error(exc, "/api/v2/oauth2/token", "id.sophos.com")
            if getattr(exc, "code", None) in (400, 401):
                err = EndpointError("Sophos từ chối Client ID / Client Secret — tạo lại credential (Service Principal Read-Only).")
            raise err from exc
        except ValueError as exc:
            raise EndpointError("id.sophos.com trả về dữ liệu không phải JSON.") from exc
        token = data.get("access_token")
        if not token:
            raise EndpointError("Sophos không trả access token.")
        self.http.headers["Authorization"] = f"Bearer {token}"

    def get(self, url: str, params: Optional[Dict[str, Any]] = None, headers: Optional[Dict[str, str]] = None) -> Any:
        return self.http.request("GET", url, params, headers)[0]

    def tenants(self) -> List[Tuple[str, str]]:
        """[(tenant id, data region URL)] — one for a tenant credential, every tenant of an organization / partner."""
        who = self.get(GLOBAL_URL + "/whoami/v1")
        kind, wid = who.get("idType"), who.get("id")
        if kind == "tenant":
            region = (who.get("apiHosts") or {}).get("dataRegion")
            if not region_ok(region):
                raise EndpointError("Sophos trả vùng dữ liệu không hợp lệ — dừng, không gửi token tới máy chủ lạ.")
            return [(wid, region.rstrip("/"))]
        if kind not in ("organization", "partner"):
            raise EndpointError(f"Loại tài khoản Sophos không hỗ trợ: {kind}.")
        hdr = {"X-Organization-ID" if kind == "organization" else "X-Partner-ID": wid}
        out, page = [], 1
        while page <= MAX_PAGES:
            r = self.get(f"{GLOBAL_URL}/{kind}/v1/tenants", {"pageTotal": "true", "page": page}, hdr)
            for t in r.get("items") or []:
                if region_ok(t.get("apiHost")):
                    out.append((t["id"], t["apiHost"].rstrip("/")))
                else:
                    logger.warning("Sophos tenant %s skipped: unexpected apiHost", t.get("id"))
            if page >= int((r.get("pages") or {}).get("total") or 1):
                break
            page += 1
        return out

    def _pages(self, url: str, tenant: str, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        items, key = [], None
        for _ in range(MAX_PAGES):
            p = dict(params, **({"pageFromKey": key} if key else {}))
            r = self.get(url, p, {"X-Tenant-ID": tenant})
            items += r.get("items") or []
            key = (r.get("pages") or {}).get("nextKey")
            if not key:
                break
        return items

    def endpoints(self, tenant: str, region: str) -> List[Dict[str, Any]]:
        return self._pages(region + "/endpoint/v1/endpoints", tenant, {"pageSize": PAGE_SIZE, "view": "full"})

    def alerts(self, tenant: str, region: str, since: dt.datetime) -> List[Dict[str, Any]]:
        return self._pages(region + "/common/v1/alerts", tenant,
                           {"pageSize": ALERT_PAGE, "from": since.replace(microsecond=0).isoformat() + "Z"})


# ---------------------------------------------------------------- parsers (pure)
def _time(v: Any) -> Optional[str]:
    if not v:
        return None
    try:
        t = dt.datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t.astimezone(dt.timezone.utc).replace(tzinfo=None).isoformat()


def _txt(v: Any, n: int = 255) -> Optional[str]:
    s = str(v).strip() if v is not None else ""
    return s[:n] or None


def parse_endpoint(e: Dict[str, Any], tenant: str) -> Optional[Dict[str, Any]]:
    if not e.get("id"):
        return None
    health = e.get("health") or {}
    products = [p.get("code") for p in e.get("assignedProducts") or [] if p.get("code")]
    version = next((p.get("version") for p in e.get("assignedProducts") or [] if p.get("code") == "endpointProtection"), None)
    ips = [i for i in (ip_for_identity(x) for x in (e.get("ipv4Addresses") or []) + (e.get("ipv6Addresses") or [])) if i]
    macs = [m for m in (norm_mac(x) for x in e.get("macAddresses") or []) if m]
    return {"endpointId": str(e["id"])[:64], "tenantId": tenant, "type": _txt(e.get("type"), 16), "hostname": _txt(e.get("hostname")),
            "osName": _txt((e.get("os") or {}).get("name")), "osPlatform": _txt((e.get("os") or {}).get("platform"), 32),
            "health": HEALTH.get(str(health.get("overall") or "").lower(), "unknown"),
            "healthServices": _txt((health.get("services") or {}).get("status"), 12),
            "healthThreats": _txt((health.get("threats") or {}).get("status"), 12),
            "tamper": e.get("tamperProtectionEnabled") if isinstance(e.get("tamperProtectionEnabled"), bool) else None,
            "products": products, "agentVersion": _txt(version, 64), "isolation": _txt((e.get("isolation") or {}).get("status"), 16),
            "lastSeenAt": _time(e.get("lastSeenAt")), "ips": list(dict.fromkeys(ips))[:8], "macs": list(dict.fromkeys(macs))[:8]}


def parse_alert(a: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    sev = str(a.get("severity") or "").lower()
    at = _time(a.get("raisedAt"))
    if not a.get("id") or sev not in ("high", "medium", "low") or not at:
        return None
    agent = a.get("managedAgent") or {}
    return {"alertId": str(a["id"])[:64], "raisedAt": at, "severity": sev, "category": _txt(a.get("category"), 64),
            "type": _txt(a.get("type"), 128), "description": _txt(a.get("description"), 2000),
            "endpointId": _txt(agent.get("id"), 64), "hostname": _txt(agent.get("name"))}


def collect(cfg: EndpointConfig, alerts_since: Optional[dt.datetime] = None) -> Dict[str, Any]:
    c = Client(cfg)
    c.login()
    since = alerts_since or dt.datetime.utcnow() - dt.timedelta(days=FIRST_ALERT_DAYS)
    eps, als = [], []
    tenants = c.tenants()
    for tid, region in tenants:
        eps += [x for x in (parse_endpoint(e, tid) for e in c.endpoints(tid, region)) if x]
        als += [x for x in (parse_alert(a) for a in c.alerts(tid, region, since)) if x]
    return {"tenants": len(tenants), "endpoints": eps, "alerts": als}


def test(cfg: EndpointConfig) -> str:
    c = Client(cfg)
    c.login()
    tenants = c.tenants()
    return f"Kết nối thành công: Sophos Central · {len(tenants)} tenant."
