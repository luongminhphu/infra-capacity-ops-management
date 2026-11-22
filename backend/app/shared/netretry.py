"""One retry for read-only GETs to a source when the failure is short-lived (reset / refused connection, 502 / 503 / 504
from a proxy or a restarting service). Timeouts are not retried: they would double a call already at its limit."""
import time
import urllib.error
from typing import Callable, TypeVar

T = TypeVar("T")

RETRY_WAIT_SECONDS = 2.0
TRANSIENT_STATUS = (502, 503, 504)


def transient(exc: BaseException) -> bool:
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code in TRANSIENT_STATUS
    return isinstance(exc, ConnectionError) or isinstance(getattr(exc, "reason", None), ConnectionError)


def call(fn: Callable[[], T], retry: bool) -> T:
    """fn(), tried once more after RETRY_WAIT_SECONDS when `retry` (a GET) and the failure is transient."""
    try:
        return fn()
    except OSError as exc:                    # URLError / HTTPError / resets are all OSError
        if not (retry and transient(exc)):
            raise
    time.sleep(RETRY_WAIT_SECONDS)
    return fn()
