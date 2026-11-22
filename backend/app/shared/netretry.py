"""One retry for read-only GETs to a source when the failure is short-lived (reset / refused connection, 502 / 503 / 504
from a proxy or a restarting service). Timeouts are not retried: they would double a call already at its limit."""
import urllib.error

RETRY_WAIT_SECONDS = 2.0
TRANSIENT_STATUS = (502, 503, 504)


def transient(exc: BaseException) -> bool:
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code in TRANSIENT_STATUS
    return isinstance(exc, ConnectionError) or isinstance(getattr(exc, "reason", None), ConnectionError)
