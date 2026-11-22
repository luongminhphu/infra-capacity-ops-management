"""Throttle password guessing (audit SEC-04 / SEC2-01).

Counters live in PostgreSQL (table login_failure), shared by every web pod: scaling out does not multiply the
allowed guessing rate.

- per (client IP, username): after FREE_FAILURES wrong passwords within WINDOW, each new attempt
  waits an exponentially growing lockout (60 s, 120 s, ... up to MAX_LOCK);
- per client IP: at most IP_FAILURES wrong attempts per WINDOW, whatever the names tried.

A success clears the (IP, username) counter. Only failures are counted, so a user who types the
right password is never slowed down by the throttle itself.
"""
import time
from typing import Optional

from fastapi import HTTPException, Request

from .database import SessionLocal
from .models import LoginFailure

WINDOW = 15 * 60
FREE_FAILURES = 5
BASE_LOCK = 60
MAX_LOCK = 15 * 60
IP_FAILURES = 30


def _name(name: str) -> str:
    return (name or "").strip().lower()[:255]


def client_ip(request: Optional[Request]) -> str:
    """The TCP peer. X-Forwarded-For is not trusted here: anyone can send it (SEC2-09)."""
    return (request.client.host if request is not None and request.client else "")[:64]


def retry_after(ip: str, name: str, now: Optional[float] = None) -> int:
    """Seconds the caller must wait before the next attempt; 0 = allowed."""
    now = time.time() if now is None else now
    with SessionLocal() as db:
        ip_at = [a for (a,) in db.query(LoginFailure.at).filter(LoginFailure.ip == ip, LoginFailure.at > now - WINDOW)
                 .order_by(LoginFailure.at)]
        pair = [a for (a,) in db.query(LoginFailure.at).filter(LoginFailure.ip == ip, LoginFailure.name == _name(name),
                                                                LoginFailure.at > now - WINDOW).order_by(LoginFailure.at)]
    wait = 0
    if len(pair) >= FREE_FAILURES:
        lock = min(MAX_LOCK, BASE_LOCK * 2 ** (len(pair) - FREE_FAILURES))
        wait = max(wait, int(pair[-1] + lock - now) + 1)
    if len(ip_at) >= IP_FAILURES:
        wait = max(wait, int(ip_at[0] + WINDOW - now) + 1)
    return max(0, wait)


def check(ip: str, name: str) -> None:
    wait = retry_after(ip, name)
    if wait:
        raise HTTPException(429, f"Đăng nhập sai quá nhiều lần. Thử lại sau {wait} giây.",
                            headers={"Retry-After": str(wait)})


def failed(ip: str, name: str, now: Optional[float] = None) -> None:
    now = time.time() if now is None else now
    with SessionLocal() as db:
        db.query(LoginFailure).filter(LoginFailure.ip == ip, LoginFailure.at <= now - WINDOW).delete(synchronize_session=False)
        db.add(LoginFailure(ip=ip, name=_name(name), at=now))
        db.commit()


def succeeded(ip: str, name: str) -> None:
    with SessionLocal() as db:
        db.query(LoginFailure).filter(LoginFailure.ip == ip, LoginFailure.name == _name(name)).delete(synchronize_session=False)
        db.commit()


def reset() -> None:
    """Tests only."""
    with SessionLocal() as db:
        db.query(LoginFailure).delete()
        db.commit()
