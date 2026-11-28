"""Sophos Central API client, read-only (CLAUDE.md rule 1).

Flow: POST id.sophos.com token (the only non-GET call) → GET /whoami/v1 (tenant / organization / partner + data region)
→ GET {region}/endpoint/v1/endpoints (pages of 500, pageFromKey) + GET {region}/common/v1/alerts?from=<cursor>.
The token never goes to a host outside TOKEN_URL / GLOBAL_URL / a region matching REGION_RE (SSRF / token leak).
Installed software (once a day): POST {region}/xdr-query/v1/queries/runs runs a read-only XDR Data Lake query
(`windows_programs`), then GET status / results. Paths, body shape and column names are gathered in the XDR_* constants
below — chưa đối chiếu tài liệu Sophos (developer.sophos.com không tải được); chỉnh ở đây nếu tenant thật trả khác.
"""
import datetime as dt
import json
import logging
import re
import time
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
XDR_RUNS_PATH = "/xdr-query/v1/queries/runs"      # POST starts a query; GET {path}/{id} status; GET {path}/{id}/results
XDR_WINDOW_DAYS = 7
XDR_POLL_SECONDS = 3
XDR_PAGE_SIZE = 1000
# Constant SQL: nothing from data or configuration is interpolated into it.
XDR_SQL_PROGRAMS = ("SELECT DISTINCT meta_endpoint_id, meta_hostname, name, version, publisher FROM xdr_data "
                    "WHERE query_name = 'windows_programs' AND (name LIKE 'Microsoft SQL Server%' OR name LIKE 'Microsoft Office%' "
                    "OR name LIKE 'Microsoft 365%' OR name LIKE 'Microsoft Visio%' OR name LIKE 'Microsoft Project%')")
XDR_SQL_REPORTED = "SELECT DISTINCT meta_endpoint_id, meta_hostname FROM xdr_data WHERE query_name = 'windows_programs'"
XDR_FORBIDDEN_NOTE = "Tenant chưa có Sophos XDR hoặc credential chưa có quyền truy vấn Data Lake."
XDR_GONE_NOTE = "Run XDR không còn trên Sophos (404) — sẽ chạy lại ở lần đồng bộ sau."
XDR_ERROR_MAX = 300
XDR_TIMEOUT_NOTE = "Hết thời gian đọc phần mềm từ Sophos XDR."
HEALTH = {"good": "good", "suspicious": "suspicious", "bad": "bad"}


def allow(method: str, url: str) -> bool:
    """Write-shaped calls: the OAuth token request and starting an XDR Data Lake query (reads data, touches no device)."""
    if method != "POST":
        return False
    if url == TOKEN_URL:
        return True
    u = urllib.parse.urlsplit(url)
    return u.scheme == "https" and region_ok("https://" + u.netloc) and u.path == XDR_RUNS_PATH and not u.query and not u.fragment


def region_ok(url: Any) -> bool:
    return isinstance(url, str) and bool(REGION_RE.fullmatch(url.rstrip("/")))


def _error_text(body: Any) -> str:
    """Sophos' own error text from a response / status document, <= XDR_ERROR_MAX chars."""
    if not isinstance(body, dict):
        return ""
    for k in ("error", "message", "errors"):
        v = body.get(k)
        if v:
            return re.sub(r"\s+", " ", v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))[:XDR_ERROR_MAX]
    return ""


def _http_error_text(exc: BaseException) -> str:
    """Sophos' own error text from the body JsonClient already read (StorageError.detail)."""
    try:
        return _error_text(json.loads(getattr(exc, "detail", None) or "{}"))
    except ValueError:
        return ""


def _check_deadline(deadline: Optional[float]) -> None:
    if deadline is not None and time.monotonic() >= deadline:
        raise EndpointError(XDR_TIMEOUT_NOTE)


class Client:
    def __init__(self, cfg: EndpointConfig):
        self.cfg = cfg
        self.http = JsonClient(cfg, GLOBAL_URL, product="Sophos Central", api_hint="Sophos Central API", allow=allow)
        self.sleep = time.sleep                       # replaced in tests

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

    def _pages(self, url: str, tenant: str, params: Dict[str, Any], strict: bool = False,
               deadline: Optional[float] = None) -> List[Dict[str, Any]]:
        """strict (XDR): a deadline hit or MAX_PAGES with a nextKey left raises, so partial data is never stored."""
        items, key = [], None
        for _ in range(MAX_PAGES):
            _check_deadline(deadline)
            p = dict(params, **({"pageFromKey": key} if key else {}))
            r = self.get(url, p, {"X-Tenant-ID": tenant})
            items += r.get("items") or []
            key = (r.get("pages") or {}).get("nextKey")
            if not key:
                return items
        if strict:
            raise EndpointError("Kết quả Sophos XDR quá nhiều trang — dừng, không lưu dữ liệu thiếu.")
        return items

    def endpoints(self, tenant: str, region: str) -> List[Dict[str, Any]]:
        return self._pages(region + "/endpoint/v1/endpoints", tenant, {"pageSize": PAGE_SIZE, "view": "full"})

    def alerts(self, tenant: str, region: str, since: dt.datetime) -> List[Dict[str, Any]]:
        return self._pages(region + "/common/v1/alerts", tenant,
                           {"pageSize": ALERT_PAGE, "from": since.replace(microsecond=0).isoformat() + "Z"})

    def _xdr(self, tenant: str, region: str, sql: str, deadline: float) -> List[Dict[str, Any]]:
        """Run one Data Lake query and return its rows; `deadline` is a time.monotonic() value."""
        _check_deadline(deadline)
        hdr = {"X-Tenant-ID": tenant}
        now = dt.datetime.utcnow().replace(microsecond=0)
        body = {"adHocQuery": {"template": sql}, "from": (now - dt.timedelta(days=XDR_WINDOW_DAYS)).isoformat() + "Z",
                "to": now.isoformat() + "Z"}
        try:
            run = self.http.request("POST", region + XDR_RUNS_PATH, None, hdr, body)[0]
        except EndpointError as exc:
            if getattr(exc.__cause__, "code", None) in (403, 404):
                raise EndpointError(XDR_FORBIDDEN_NOTE) from exc
            detail = _http_error_text(exc)
            logger.warning("Sophos XDR query rejected: %s", detail or exc)
            raise EndpointError(f"Sophos từ chối truy vấn XDR: {detail or exc}") from exc
        rid = urllib.parse.quote(str(run.get("id") or ""), safe="")
        if not rid:
            raise EndpointError("Sophos XDR không trả mã truy vấn.")
        base = f"{region}{XDR_RUNS_PATH}/{rid}"
        try:
            while True:
                self.sleep(XDR_POLL_SECONDS)             # a query is never finished the instant it starts
                st = self.get(base, None, hdr)
                if st.get("status") == "finished":
                    break
                if time.monotonic() >= deadline:
                    raise EndpointError("Truy vấn Sophos XDR quá thời gian chờ.")
            if st.get("result") != "succeeded":
                detail = _error_text(st)
                logger.warning("Sophos XDR query %s: %s", st.get("result") or "unknown", detail)
                raise EndpointError(f"Truy vấn Sophos XDR không thành công ({st.get('result') or 'không rõ'})"
                                    + (f": {detail}" if detail else "."))
            return self._pages(base + "/results", tenant, {"pageSize": XDR_PAGE_SIZE}, strict=True, deadline=deadline)
        except EndpointError as exc:
            if getattr(exc.__cause__, "code", None) == 404:
                raise EndpointError(XDR_GONE_NOTE) from exc
            raise

    def software(self, tenant: str, region: str, deadline: float) -> List[Dict[str, Any]]:
        """Licensed programs (parsed) + one `_reported` row per endpoint that returned any windows_programs row."""
        return parse_software(self._xdr(tenant, region, XDR_SQL_PROGRAMS, deadline), self._xdr(tenant, region, XDR_SQL_REPORTED, deadline))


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


def _pick(row: Dict[str, Any], keys: Tuple[str, ...]) -> Any:
    return next((row[k] for k in keys if row.get(k) not in (None, "")), None)


SQL_ENGINE = re.compile(r"^Microsoft SQL Server (19|20)\d\d( R2)?( \((64|32)-bit\))?$", re.I)
# Suites only: components (Interop, MUI, Proofing, Viewer, runtimes, servers …) are free or licensed elsewhere.
OFFICE_SUITE = re.compile(r"^Microsoft (Office (Standard|Professional( Plus)?|ProPlus|Home and Business|LTSC|Mondo|365)\b"
                          r"|365 Apps for (enterprise|business)\b|365 - [a-z]{2}-[a-z]{2}\b)", re.I)
VP_SUITE = re.compile(r"^Microsoft (Visio|Project) (Standard|Professional|Plan|Online|- [a-z]{2}-[a-z]{2})\b", re.I)
NOT_A_SUITE = re.compile(r"\b(database engine|Interop|Viewer|MUI|Proof\w*|Language Pack|Validation|Compatibility|Web Apps|Server|"
                         r"Live Meeting|Communicator|Click-to-Run|Shared|OSM|Access Runtime)\b", re.I)


def classify_program(name: str) -> Optional[str]:
    """sql_server | office | visio | project for a licensed product, else None (SSMS, drivers, Express, components …)."""
    n = (name or "").strip()
    if SQL_ENGINE.match(n):
        return "sql_server"
    if NOT_A_SUITE.search(n):
        return None
    if OFFICE_SUITE.match(n):
        return "office"
    m = VP_SUITE.match(n)
    return m.group(1).lower() if m else None


def _endpoint_ref(row: Dict[str, Any]) -> Optional[Tuple[str, Optional[str]]]:
    eid = _txt(_pick(row, ("meta_endpoint_id", "endpoint_id", "ep_id")), 64)
    return (eid, _txt(_pick(row, ("meta_hostname", "hostname")))) if eid else None


def parse_program(row: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    ref, name = _endpoint_ref(row), _txt(row.get("name"))
    product = classify_program(name or "")
    if not ref or not product:
        return None
    return {"endpointId": ref[0], "hostname": ref[1], "name": name, "version": _txt(row.get("version"), 64),
            "publisher": _txt(row.get("publisher")), "product": product}


def parse_reported(row: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    ref = _endpoint_ref(row)
    return {"endpointId": ref[0], "hostname": ref[1], "name": None, "version": None, "publisher": None, "product": "_reported"} if ref else None


def parse_software(prog_rows: List[Dict[str, Any]], reported_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Raw XDR rows → licensed programs + one `_reported` row per endpoint that returned any windows_programs row."""
    return [x for x in (parse_program(r) for r in prog_rows) if x] + [x for x in (parse_reported(r) for r in reported_rows) if x]


def collect_software(cfg: EndpointConfig, budget: float = 120.0, ages: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """{"tenants": {tenant id: rows}, "errors": [message]} — a failing tenant is left out so its old rows stay.
    `ages` = {tenant id: captured_at of its stored rows}: the stalest tenant is read first, so a tight budget rotates."""
    deadline = time.monotonic() + budget
    c = Client(cfg)
    c.login()
    out: Dict[str, List[Dict[str, Any]]] = {}
    errors: List[str] = []
    ages = ages or {}
    for tid, region in sorted(c.tenants(), key=lambda t: ages.get(t[0]) or dt.datetime.min):
        try:
            out[tid] = c.software(tid, region, deadline)
        except EndpointError as exc:
            errors.append(str(exc))
        except Exception as exc:  # noqa: BLE001 — one tenant must not stop the others
            errors.append(f"Lỗi đọc Sophos XDR: {type(exc).__name__}")
    return {"tenants": out, "errors": list(dict.fromkeys(errors))}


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
