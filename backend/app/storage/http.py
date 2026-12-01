"""Small JSON client for the read-only REST APIs (storage arrays, Proxmox VE, Nutanix Prism): TLS (verify off /
system store / pasted CA), no redirects
(a redirect would carry the token / Basic credentials to another host), bounded response size, Vietnamese
errors that never contain the secret."""
import json
import ssl
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, Optional, Tuple

from ..shared import netretry
from . import StorageConfig, StorageError

MAX_BYTES = 32 * 1024 * 1024
ALLOWED_POSTS = ("/login", "/logout")          # Pure session endpoints only (read-only rule)


def default_allow(method: str, path: str) -> bool:
    """Writes allowed by default: POST to the Pure session endpoints only."""
    return method == "POST" and any(path.endswith(p) for p in ALLOWED_POSTS)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise StorageError(f"Máy chủ chuyển hướng ({code}) sang {urllib.parse.urlsplit(newurl).netloc or newurl} — "
                           "nhập đúng địa chỉ và cổng quản trị.")


def ssl_context(cfg: StorageConfig) -> ssl.SSLContext:
    if not cfg.verify_ssl:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx
    pem = (cfg.ca_pem or "").strip()
    try:
        ctx = ssl.create_default_context(cadata=pem) if pem else ssl.create_default_context()
    except ssl.SSLError as exc:
        raise StorageError(f"Chứng chỉ CA không hợp lệ: {exc}") from exc
    ctx.verify_flags &= ~getattr(ssl, "VERIFY_X509_STRICT", 0)
    return ctx


class JsonClient:
    """`product` / `api_hint` only word the error messages ("mảng lưu trữ" / "Purity / ONTAP" by default)."""

    def __init__(self, cfg: StorageConfig, base: str, product: str = "mảng lưu trữ", api_hint: str = "Purity / ONTAP",
                 allow: Callable[[str, str], bool] = default_allow, retries: bool = True, proxy: bool = True):
        """`allow(method, path)` decides which non-GET calls may leave (session login / logout only). retries: one more
        try of a GET after a short-lived network failure (shared/netretry). proxy=False ignores http(s)_proxy env."""
        self.cfg = cfg
        self.retries = retries
        self.allow = allow
        self.base = base.rstrip("/")
        self.product, self.api_hint = product, api_hint
        self.headers: Dict[str, str] = {"Accept": "application/json"}
        handlers = [urllib.request.HTTPSHandler(context=ssl_context(cfg)), _NoRedirect()]
        if not proxy:
            handlers.append(urllib.request.ProxyHandler({}))
        self.opener = urllib.request.build_opener(*handlers)

    def request(self, method: str, path: str, params: Optional[Dict[str, Any]] = None,
                headers: Optional[Dict[str, str]] = None, body: Optional[Dict[str, Any]] = None) -> Tuple[Any, Dict[str, str]]:
        if method != "GET" and not self.allow(method, path.split("?")[0]):
            raise StorageError(f"Chặn lời gọi {method} {path.split('?')[0]}: ICO chỉ đọc dữ liệu {self.product}.")
        url = path if path.startswith("https://") else self.base + path
        if params:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params, safe="=',|:<>*", quote_via=urllib.parse.quote)
        hdrs_out = {**self.headers, **(headers or {})}
        data = None
        if body is not None:                 # session login / Sophos XDR query body: never logged nor echoed in errors
            data = json.dumps(body).encode()
            hdrs_out["Content-Type"] = "application/json"
        elif method == "POST":
            data = b""
        req = urllib.request.Request(url, method=method, headers=hdrs_out, data=data)
        host = f"{self.cfg.host}:{self.cfg.port}"
        try:
            return netretry.call(lambda: self._open(req, path), method == "GET" and self.retries)
        except OSError as exc:
            raise self._error(exc, path, host) from exc

    def _open(self, req, path: str) -> Tuple[Any, Dict[str, str]]:
        with self.opener.open(req, timeout=self.cfg.timeout) as resp:
            raw = resp.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise StorageError(f"Phản hồi của {path} quá lớn (> 32 MB).")
            hdrs = {k.lower(): v for k, v in resp.headers.items()}
            try:
                return (json.loads(raw) if raw.strip() else {}), hdrs
            except ValueError as exc:
                raise StorageError(f"{path.split('?')[0]} trả về dữ liệu không phải JSON.") from exc

    def _error(self, exc: OSError, path: str, host: str) -> StorageError:
        p = path.split("?")[0]
        if isinstance(exc, urllib.error.HTTPError):
            try:
                detail = exc.read(4096).decode("utf-8", "replace") or None
            except Exception:  # noqa: BLE001 - body is a hint only
                detail = None
            return StorageError({401: f"{host} từ chối xác thực (401) — kiểm tra API token / user + mật khẩu chỉ đọc.",
                                 403: f"Tài khoản không có quyền đọc {p} (403) — gán role chỉ đọc đủ quyền xem.",
                                 404: f"Không có API {p} (404) — kiểm tra phiên bản {self.api_hint} hỗ trợ REST."}
                                .get(exc.code, f"Lỗi API {exc.code} tại {p}."), status=exc.code, detail=detail,
                                reason=str(exc.reason or "") or None)
        if isinstance(exc, urllib.error.URLError):
            if isinstance(exc.reason, ssl.SSLCertVerificationError):
                return StorageError(f"Chứng chỉ của {self.cfg.host} không được tin cậy ({exc.reason.verify_message}) — dán CA, "
                                    "kiểm tra tên máy trong chứng chỉ, hoặc tắt kiểm tra chứng chỉ.")
            return StorageError(f"Không kết nối được {host} — {exc.reason}")
        return StorageError(f"Hết thời gian chờ / lỗi mạng tới {host} — {exc}")

    def get(self, path: str, params: Optional[Dict[str, Any]] = None) -> Any:
        return self.request("GET", path, params)[0]
