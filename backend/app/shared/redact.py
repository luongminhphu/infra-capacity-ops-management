"""Known secrets and the redaction of any text that is logged, stored or shown (logs, job_runs, MCP). Its own module so that
sources.py can register the passwords it decrypts without importing observability."""
import os
import re
import threading
from typing import List, Optional

from ..config import get_settings

_SECRET_ENV = re.compile(r"(PASSWORD|SECRET|TOKEN|API_KEY|APIKEY|PRIVATE_KEY)", re.I)
_PATTERNS = [
    (re.compile(r"eyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]{8,}"), "<jwt>"),
    (re.compile(r"\bico_mcp_[\w-]+"), "<ico-token>"),
    (re.compile(r"(?i)(bearer\s+)[\w\-.~+/=]{8,}"), r"\1<redacted>"),
    (re.compile(r"(?i)((?:password|passwd|pwd|secret|api[_-]?key|token|client_secret)[\"']?\s*[:=]\s*[\"']?)[^\s\"',;&}]+"),
     r"\1<redacted>"),
    (re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://[^:/\s@]+:)[^@\s/]+@"), r"\1<redacted>@"),
]
_lock = threading.RLock()
_secret_values: Optional[List[str]] = None


def _secrets() -> List[str]:
    global _secret_values
    if _secret_values is None:
        with _lock:          # a password registered during the first call must not be overwritten
            if _secret_values is None:
                s = get_settings()
                vals = {v for k, v in os.environ.items() if _SECRET_ENV.search(k) and v and len(v) >= 6}
                vals |= {v for v in (s.jwt_secret, s.admin_password, s.entra_client_secret) if v and len(v) >= 6}
                _secret_values = sorted(vals, key=len, reverse=True)
    return _secret_values


def register_secret(value: Optional[str]) -> None:
    """Secrets that are not environment variables (e.g. passwords saved in Settings)."""
    global _secret_values
    if value and len(value) >= 6 and value not in _secrets():
        with _lock:
            _secret_values = sorted(set(_secrets()) | {value}, key=len, reverse=True)


def redact(text: Optional[str]) -> str:
    if not text:
        return text or ""
    for v in _secrets():
        if v in text:
            text = text.replace(v, "<redacted>")
    for pat, repl in _PATTERNS:
        text = pat.sub(repl, text)
    return text
