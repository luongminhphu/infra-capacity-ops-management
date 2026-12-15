"""VCSA health and file-based backup schedule through the vSphere Automation REST API (ICO v2 G9d) — read-only.

Session: POST /api/session (Basic auth of the read-only account) → token in header vmware-api-session-id → GETs →
DELETE /api/session. Those two calls are the only non-GET requests (CLAUDE.md rule 1, ico-v2-plan.md §5); JsonClient refuses
everything else. Reads: /api/appliance/health/{system, storage, database, swap, load, mem} and
/api/appliance/recovery/backup/{schedules, job/details}. Needs vSphere 7.0 U2+ and the "read appliance" privilege."""
import base64
import datetime as dt
from contextlib import contextmanager
from types import SimpleNamespace as NS
from typing import Any, Dict, Optional

from ..storage import StorageError
from ..storage.http import JsonClient

SESSION = "/api/session"
HEALTH = ("system", "storage", "database", "swap", "load", "mem")


def allow(method: str, path: str) -> bool:
    """The only writes ICO may send to the VCSA: open and close its own API session."""
    return method in ("POST", "DELETE") and path == SESSION


def _time(v: Any) -> Optional[str]:
    if not v:
        return None
    try:
        t = dt.datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (t.astimezone(dt.timezone.utc).replace(tzinfo=None) if t.tzinfo else t).isoformat() + "Z"


def parse(health: Dict[str, Optional[str]], schedules: Any, jobs: Any) -> Dict[str, Any]:
    """Shape stored by dr/service.store_vcsa (demo returns the same)."""
    items = list(schedules.values()) if isinstance(schedules, dict) else list(schedules or [])
    enabled = [s for s in items if isinstance(s, dict) and (s.get("enable") or s.get("enabled"))]
    location = next((str((s.get("location") or "")) for s in enabled), None)
    runs = list(jobs.values()) if isinstance(jobs, dict) else list(jobs or [])
    runs = [j for j in runs if isinstance(j, dict)]
    runs.sort(key=lambda j: str(j.get("end_time") or j.get("start_time") or ""), reverse=True)
    last = runs[0] if runs else None
    ok = next((j for j in runs if str(j.get("status") or "").upper() == "SUCCEEDED"), None)
    msg = None
    if last and str(last.get("status") or "").upper() != "SUCCEEDED":
        m = (last.get("messages") or [{}])[0] if isinstance(last.get("messages"), list) else {}
        msg = str((m or {}).get("default_message") or last.get("status") or "")[:300] or None
    return {"health": {k: (str(v).lower() if v else None) for k, v in health.items()}, "schedules": len(enabled),
            "location": (location or "")[:255] or None,
            "lastJobAt": _time(last.get("end_time") or last.get("start_time")) if last else None,
            "lastJobStatus": (str(last.get("status") or "").upper() or None) if last else None, "lastJobMessage": msg,
            "lastSuccessAt": _time(ok.get("end_time")) if ok else None}


@contextmanager
def session(cfg, product: str = "vCenter (VCSA)"):
    """Open the read-only API session, yield the JsonClient (token header set), always DELETE the session."""
    conn = NS(host=cfg.host, port=cfg.port or 443, verify_ssl=cfg.verify_ssl, ca_pem=getattr(cfg, "ca_pem", ""), timeout=cfg.timeout or 30)
    http = JsonClient(conn, f"https://{cfg.host}:{cfg.port or 443}", product=product, api_hint="vSphere 7.0 U2 trở lên", allow=allow)
    basic = base64.b64encode(f"{cfg.username}:{cfg.password}".encode()).decode()
    token = http.request("POST", SESSION, headers={"Authorization": f"Basic {basic}"})[0]
    if not isinstance(token, str) or not token:
        raise StorageError("VCSA không trả về phiên API.")
    http.headers["vmware-api-session-id"] = token
    try:
        yield http
    finally:
        try:
            http.request("DELETE", SESSION)
        except StorageError:
            pass


def read(cfg) -> Dict[str, Any]:
    """Health + backup schedule / last jobs of one vCenter appliance. Raises StorageError (Vietnamese, no secret)."""
    with session(cfg) as http:
        health: Dict[str, Optional[str]] = {}
        for k in HEALTH:
            try:
                health[k] = http.get(f"/api/appliance/health/{k}")
            except StorageError:
                health[k] = None                 # one probe not readable: the others still count
        schedules = http.get("/api/appliance/recovery/backup/schedules")
        try:
            jobs = http.get("/api/appliance/recovery/backup/job/details")
        except StorageError:
            jobs = {}
        return parse(health, schedules, jobs)


def demo(cfg, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """vc1: healthy with a daily backup; any other demo vCenter: last backup job failed, storage yellow."""
    now = now or dt.datetime.utcnow()
    good = cfg.key.endswith("1")
    jobs = {"j2": {"status": "SUCCEEDED" if good else "FAILED", "end_time": (now - dt.timedelta(hours=9)).isoformat() + "Z",
                   "messages": [] if good else [{"default_message": "Không ghi được tới máy chủ SFTP sftp://backup.corp.local/vcsa"}]},
            "j1": {"status": "SUCCEEDED", "end_time": (now - dt.timedelta(days=1 if good else 9, hours=9)).isoformat() + "Z"}}
    return parse({k: ("yellow" if k == "storage" and not good else "green") for k in HEALTH},
                 {"default": {"enable": True, "location": "sftp://backup.corp.local/vcsa"}}, jobs)
