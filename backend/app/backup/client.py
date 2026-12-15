"""Read-only Veritas NetBackup REST API client.

Only GET endpoints are used (plus /login and /logout when a username/password is
configured instead of an API key), so the account needs nothing more than a
view-only RBAC role:

    GET /netbackup/admin/jobs               activity monitor (jobs)
    GET /netbackup/config/policies          policy list
    GET /netbackup/config/policies/{name}   policy detail (clients, schedules)
    GET /netbackup/storage/disk-pools       disk pool capacity

The parsers below are tolerant: attribute names that moved between NetBackup
releases (8.3 → 10.x) are read from several candidates, and anything missing
stays None instead of failing the whole sync.
"""
import datetime as dt
import json
import logging
import re
import os
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from ..config import NetBackupConfig
from ..shared.identity import nbu_client_key, short_name
from ..shared import netretry
from ..timeutil import to_vn_str

logger = logging.getLogger("vco.netbackup")

PAGE_LIMIT = 100
POLICY_WORKERS = 8          # parallel policy-detail GETs (read-only, small responses)
MAX_JOB_PAGES = 300      # 30 000 jobs per sync at most
MAX_POLICIES = 400

BACKUP_TYPES = {"BACKUP", "SNAPSHOT", "ARCHIVE", "DBBACKUP", "BACKUP_FROM_SNAPSHOT", "APP_STATE_CAPTURE"}
COPY_TYPES = {"DUPLICATION", "REPLICATION", "SNAPREPLICATE", "IMPORT", "SNAPIMPORT", "VAULT", "INDEX_FROM_SNAPSHOT"}
RESTORE_TYPES = {"RESTORE", "SNAPRESTORE", "INSTANT_RECOVERY"}


MAX_RESPONSE_BYTES = 64 * 1024 * 1024    # one response above this is refused (memory guard)
MAX_VOLUMES = 64                          # volumes kept per disk pool
TRY_LOG_TAIL = 20                         # last lines of a try-log kept besides WARNING+
TRY_LOG_MAX_BYTES = 8 * 1024              # per job
TRY_LOG_MAX_MESSAGE = 500


class NetBackupError(Exception):
    """Connection / authentication / permission problem, with a message an operator can act on.
    `status` = HTTP status when the server answered with an error."""

    def __init__(self, message: str = "", status: Optional[int] = None):
        super().__init__(message)
        self.status = status


def nbu_ssl_context(cfg: NetBackupConfig) -> ssl.SSLContext:
    """TLS context for one NetBackup primary server only — vCenter connections are untouched.

    * verify_ssl off → encrypted but unverified (NetBackup ships a self-signed CA).
    * verify_ssl on  → verify against ``cfg.ca_cert`` (the NetBackup CA, PEM) or the system
      trust store. The NetBackup internal CA has no keyUsage extension, which Python 3.13's
      default VERIFY_X509_STRICT rejects, so that flag is cleared; ``getattr`` keeps this
      working on older Pythons that do not define the constant.
    """
    if not cfg.verify_ssl:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx
    pem = (getattr(cfg, "ca_pem", "") or "").strip()
    if pem:
        try:
            ctx = ssl.create_default_context(cadata=pem)
        except ssl.SSLError as exc:
            raise NetBackupError(f"Chứng chỉ CA NetBackup không hợp lệ: {exc}") from exc
        ctx.verify_flags &= ~getattr(ssl, "VERIFY_X509_STRICT", 0)
        return ctx
    cafile = (cfg.ca_cert or "").strip() or None
    if cafile and not os.path.isfile(cafile):
        raise NetBackupError(f"Không tìm thấy file CA NetBackup: {cafile} (NETBACKUP_i_CA_CERT).")
    try:
        ctx = ssl.create_default_context(cafile=cafile)
    except ssl.SSLError as exc:
        raise NetBackupError(f"File CA NetBackup không hợp lệ ({cafile}): {exc}") from exc
    ctx.verify_flags &= ~getattr(ssl, "VERIFY_X509_STRICT", 0)
    return ctx


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def nb_time(value: dt.datetime) -> str:
    """NetBackup filter timestamp (UTC, millisecond precision)."""
    return value.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def parse_time(value: Any) -> Optional[dt.datetime]:
    """ISO-8601 from the API → naive UTC datetime (how every DateTime column is stored)."""
    if not value or not isinstance(value, str) or value.startswith("1970-01-01"):
        return None
    v = value.strip().replace("Z", "+00:00")
    try:
        t = dt.datetime.fromisoformat(v)
    except ValueError:
        try:
            t = dt.datetime.strptime(value[:19], "%Y-%m-%dT%H:%M:%S")
        except ValueError:
            return None
    if t.tzinfo is not None:
        t = t.astimezone(dt.timezone.utc).replace(tzinfo=None)
    return t


def client_key(name: Optional[str]) -> Optional[str]:
    """Normalised host name used to match NetBackup clients with VMs / policy clients:
    lower-case short name (FQDN domain dropped), IP addresses kept as-is (core: shared.identity)."""
    return nbu_client_key(name)


def _first(d: Dict[str, Any], *keys, default=None):
    for k in keys:
        if isinstance(d, dict) and d.get(k) not in (None, ""):
            return d[k]
    return default


def _num(v) -> Optional[float]:
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _int(v) -> Optional[int]:
    f = _num(v)
    return int(f) if f is not None else None


def job_category(job_type: Optional[str]) -> str:
    t = (job_type or "").upper()
    if t in BACKUP_TYPES:
        return "backup"
    if t in COPY_TYPES:
        return "copy"
    if t in RESTORE_TYPES:
        return "restore"
    return "other"


# ---------------------------------------------------------------------------
# Payload parsers (shared by the live client and the demo generator)
# ---------------------------------------------------------------------------
def parse_job(item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    a = item.get("attributes") or item
    job_id = _int(_first(a, "jobId", default=item.get("id")))
    if job_id is None:
        return None
    job_type = (_first(a, "jobType", default="") or "").upper()
    parent = _int(a.get("parentJobId"))
    start = parse_time(a.get("startTime"))
    end = parse_time(a.get("endTime"))
    elapsed = _num(a.get("elapsedTime"))
    if isinstance(a.get("elapsedTime"), str) and a["elapsedTime"].startswith("PT"):  # ISO duration in some releases
        elapsed = _iso_duration(a["elapsedTime"])
    if elapsed is None and start and end:
        elapsed = (end - start).total_seconds()
    state = (_first(a, "state", default="") or "").upper() or None
    status = _int(a.get("status"))
    if state in ("QUEUED", "ACTIVE", "WAITING_FOR_RETRY", "RE-QUEUED", "INCOMPLETE") and status == 0 and not end:
        status = None  # not finished yet
    return {
        "jobId": job_id,
        "parentJobId": parent if parent not in (0, job_id) else None,
        "jobType": job_type,
        "category": job_category(job_type),
        "policyName": _first(a, "policyName"),
        "policyType": _first(a, "policyType"),
        "scheduleName": _first(a, "scheduleName"),
        "scheduleType": _first(a, "scheduleType"),
        "clientName": _first(a, "clientName"),
        "state": state,
        "status": status,
        "startTime": start,
        "endTime": end,
        "elapsedSec": elapsed,
        "kbytes": _num(_first(a, "kilobytesTransferred", "kilobytesDataTransferred")),
        "files": _int(_first(a, "numberOfFiles")),
        "storageUnit": _first(a, "destinationStorageUnitName"),
        "mediaServer": _first(a, "destinationMediaServerName", "mediaServerName"),
    }


def _iso_duration(v: str) -> Optional[float]:
    import re
    m = re.match(r"^P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:([\d.]+)S)?$", v)
    if not m:
        return None
    d, h, mi, s = (float(x) if x else 0.0 for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def is_cumulative(text: Any) -> bool:
    """'Cumulative Incremental Backup' / 'CUMULATIVE_INCREMENTAL': restoring it needs only the Full before it."""
    return "CUMUL" in str(text or "").upper()


def vm_client_keys(v: Dict[str, Any]) -> List[str]:
    """Client keys a VM can be backed up under: VM name, guest hostname, IP (coverage, restore points, IP column)."""
    return [k for k in (client_key(v.get("vm")), client_key(v.get("guestHostname")), v.get("ipAddress")) if k]


def backup_kind(text: Any) -> str:
    """'Full Backup' / 'FULL' → FULL; 'Differential Incremental Backup' / 'CUMULATIVE_INCREMENTAL' → INCR; else OTHER."""
    t = str(text or "").upper().replace("_", " ")
    if "FULL" in t:
        return "FULL"
    if "INCREMENTAL" in t or "INCR" in t or "DIFF" in t or "CUMUL" in t:
        return "INCR"
    return "OTHER"


def parse_schedule(s: Dict[str, Any], retention: Optional[str] = None) -> Dict[str, Any]:
    """One policy schedule (generic schema). NetBackup: `backupType` = 'Full Backup' / 'Differential
    Incremental Backup' / …, `scheduleType` = 'Frequency' | 'Calendar' (older payloads put the backup
    type in `scheduleType`), `startWindow` = [{dayOfWeek 1 = Sunday … 7 = Saturday, startSeconds,
    durationSeconds}], `includeDates.recurringDaysOfWeek` = ['week:day', …] for calendar schedules."""
    raw_type = s.get("backupType") or s.get("scheduleType")
    sched_kind = str(s.get("scheduleType") or "")
    calendar = sched_kind.lower() == "calendar" or bool(((s.get("includeDates") or {}).get("recurringDaysOfWeek")))
    windows = []
    for w in s.get("startWindow") or []:
        if not isinstance(w, dict):
            continue
        dur = _int(w.get("durationSeconds")) or 0
        dow = _int(w.get("dayOfWeek"))
        if dur <= 0 or dow is None or not 1 <= dow <= 7:
            continue
        start = _int(w.get("startSeconds")) or 0
        windows.append({"day": (dow + 5) % 7, "startMin": start // 60, "durationMin": dur // 60})  # Sunday(1) → 6, Monday(2) → 0
    cal_days, cal_weeks = set(), set()
    for entry in ((s.get("includeDates") or {}).get("recurringDaysOfWeek") or []):
        try:
            parts = [int(x) for x in str(entry).split(":")]
        except ValueError:
            continue
        if 1 <= parts[-1] <= 7:
            cal_days.add((parts[-1] + 5) % 7)
            if len(parts) == 2 and 1 <= parts[0] <= 5:          # 'week:day' — 1:7 = first Saturday of the month
                cal_weeks.add((parts[0], (parts[-1] + 5) % 7))
    inc = s.get("includeDates") or {}
    month_days = sorted({int(x) for x in (inc.get("recurringDaysOfMonth") or []) if str(x).strip().isdigit() and 1 <= int(x) <= 31})
    dates = set()
    for x in inc.get("specificDates") or []:
        v = x.get("date") if isinstance(x, dict) else x
        m = re.match(r"^(\d{4}-\d{2}-\d{2})", str(v or ""))
        if m:
            dates.add(m.group(1))
    return {"name": s.get("scheduleName"), "type": backup_kind(raw_type), "backupType": raw_type,
            "kind": "Calendar" if calendar else "Frequency", "frequencySec": _int(s.get("frequencySeconds")),
            "retention": retention, "windows": windows, "calendarDays": sorted(cal_days), "calendarWeeks": sorted(cal_weeks),
            "monthDays": month_days, "lastDayOfMonth": bool(inc.get("lastDayOfMonth")), "specificDates": sorted(dates)}


def parse_policy(item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    attrs = item.get("attributes") or {}
    pol = attrs.get("policy") or attrs
    name = _first(pol, "policyName", default=item.get("id"))
    if not name:
        return None
    pa = pol.get("policyAttributes") or {}
    clients = [c.get("hostName") for c in (pol.get("clients") or []) if isinstance(c, dict) and c.get("hostName")]
    schedules = []
    for s in pol.get("schedules") or []:
        if not isinstance(s, dict):
            continue
        ret = None
        copies = ((s.get("backupCopies") or {}).get("copies") or [])
        rp = (copies[0].get("retentionPeriod") if copies and isinstance(copies[0], dict) else None) or s.get("retentionPeriod")
        if isinstance(rp, dict) and rp.get("value") is not None:
            ret = f"{rp.get('value')} {str(rp.get('unit', '')).lower()}".strip()
        schedules.append(parse_schedule(s, ret))
    sel = (pol.get("backupSelections") or {}).get("selections") or []
    active = pa.get("active")
    if active is None and "active" in pol:
        active = pol.get("active")
    return {
        "name": name,
        "policyType": _first(pol, "policyType"),
        "active": bool(active) if active is not None else None,
        "clients": clients,
        "schedules": schedules,
        "storage": _first(pa, "storage") or None,
        "selection": "; ".join(str(x) for x in sel)[:1000] if sel else None,
    }


def parse_disk_pool(item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    a = item.get("attributes") or item
    name = _first(a, "name", "diskPoolName", default=item.get("id"))
    if not name:
        return None
    vols = a.get("diskVolumes") or []
    total = _num(_first(a, "usableSizeBytes", "totalCapacityBytes", "rawSizeBytes"))
    free = _num(_first(a, "availableSpaceBytes", "freeCapacityBytes", "availableCapacityBytes", "freeSpaceBytes"))
    used = _num(_first(a, "usedCapacityBytes", "usedSpaceBytes"))
    if total is None and vols:  # sum the volumes when the pool total is not exposed
        tv = [_num(_first(v, "totalCapacityBytes", "usableSizeBytes", "rawSizeBytes")) for v in vols if isinstance(v, dict)]
        fv = [_num(_first(v, "freeCapacityBytes", "availableSpaceBytes")) for v in vols if isinstance(v, dict)]
        total = sum(x for x in tv if x is not None) or None
        free = sum(x for x in fv if x is not None) if any(x is not None for x in fv) else free
    if used is None and total is not None and free is not None:
        used = max(0.0, total - free)
    if free is None and total is not None and used is not None:
        free = max(0.0, total - used)
    volumes = [{"name": str(_first(v, "name", "diskVolumeName", default=""))[:255], "state": str(v.get("state") or "").upper()[:255] or None,
                "totalBytes": _num(_first(v, "totalCapacityBytes", "usableSizeBytes", "rawSizeBytes")),
                "freeBytes": _num(_first(v, "freeCapacityBytes", "freeSizeBytes", "availableSpaceBytes"))}
               for v in vols[:MAX_VOLUMES] if isinstance(v, dict)]   # explicit keys only: never cloudAttributes (proxy password)
    states = {str((v or {}).get("state", "")).upper() for v in vols if isinstance(v, dict)}
    state = "DOWN" if "DOWN" in states else (str(a.get("state")).upper() if a.get("state") else "UP")
    return {
        "name": name,
        "storageType": _first(a, "sType", "storageType", "diskPoolType"),
        "totalBytes": total, "usedBytes": used, "freeBytes": free,
        "highWaterPct": _num(_first(a, "highWaterMark", "highWatermark")),
        "state": state,
        "volumes": volumes,
    }


_SEVERITY_RANK = {"INFO": 0, "WARNING": 1, "ERROR": 2, "CRITICAL": 3}


def parse_try_log(item: Dict[str, Any], index: int = 0) -> Dict[str, Any]:
    """One try of a job from /admin/jobs/{id}/try-logs: header + trimmed log lines (every WARNING+ line and the last
    TRY_LOG_TAIL, in time order, "HH:MM:SS SEVERITY message", ≤ TRY_LOG_MAX_BYTES; over the cap the oldest INFO goes first,
    then the oldest of the lowest severity left, and the start is marked "…"). `index` = position in the response: tryNo
    falls back to index + 1 when NetBackup sends no valid tryNumber."""
    a = item.get("attributes") or item
    entries = [e for e in (a.get("tryLog") or []) if isinstance(e, dict)]
    keep = {i for i, e in enumerate(entries) if _SEVERITY_RANK.get(str(e.get("severity") or "").upper(), 0) >= 1}
    keep.update(range(max(0, len(entries) - TRY_LOG_TAIL), len(entries)))
    lines = []                                    # (severity rank, text)
    for i in sorted(keep):
        e = entries[i]
        t = parse_time(e.get("timestamp"))
        sev = str(e.get("severity") or "INFO").upper()
        lines.append((_SEVERITY_RANK.get(sev, 0),
                      f"{to_vn_str(t, '%H:%M:%S') if t else '--:--:--'} {sev} "
                      f"{' '.join(str(e.get('message') or '').split())[:TRY_LOG_MAX_MESSAGE]}"))
    size = sum(len(x[1].encode()) + 1 for x in lines)
    dropped = set()
    for k in sorted(range(len(lines)), key=lambda k: (lines[k][0], k)):    # lowest severity first, oldest first
        if size <= TRY_LOG_MAX_BYTES:
            break
        size -= len(lines[k][1].encode()) + 1
        dropped.add(k)
    out = [x[1] for k, x in enumerate(lines) if k not in dropped]
    if dropped:
        out.insert(0, "…")
    no = _int(a.get("tryNumber"))
    return {"tryNo": no if no is not None and no >= 1 else index + 1, "start": parse_time(a.get("tryStartTime")),
            "end": parse_time(a.get("tryEndTime")),
            "status": _int(a.get("tryStatusCode")), "message": str(a.get("tryStatusMessage") or "")[:TRY_LOG_MAX_MESSAGE] or None,
            "mediaServer": a.get("tryMediaServer"),
            "storageUnit": _first(a, "tryDestinationStorageUnit", "trySourceStorageUnit"), "lines": out}


def parse_storage_unit(item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Storage unit with its WORM (immutable) flags; NetBackup 9.x / 10.x attribute names, defensive."""
    a = item.get("attributes") or item
    name = _first(a, "name", "storageUnitName", default=item.get("id"))
    if not name:
        return None
    worm = any(bool(a.get(k)) for k in ("useWorm", "useWORM", "wormEnabled", "immutable")) or \
        str(_first(a, "wormMode", "wormLockMode", default="")).upper() in ("COMPLIANCE", "ENTERPRISE", "LOCKED")
    rel = (((item.get("relationships") or {}).get("diskPool") or {}).get("data") or {}) if isinstance(item.get("relationships"), dict) else {}
    pool = _first(a, "diskPoolName", "diskPool", "diskPoolId") or rel.get("id")      # name, or an id such as "PureDisk_<server>_<pool>"
    return {"name": str(name), "worm": worm, "diskPool": str(pool) if pool else None}


def parse_image(item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """One catalog image: client, time, expiration and the storage unit of each copy."""
    a = item.get("attributes") or item
    client = _first(a, "clientName", "client")
    t = parse_time(_first(a, "backupTime", "backupDate"))
    if not client or t is None:
        return None
    copies = []
    for c in a.get("copies") or a.get("imageCopies") or []:
        if isinstance(c, dict):
            copies.append({"copy": _int(_first(c, "copyNumber", "copyNo")) or len(copies) + 1,
                           "storageUnit": _first(c, "storageUnitName", "stuName", "storageUnit"),
                           "expiration": parse_time(_first(c, "expiration", "expirationTime"))})
    stype = _first(a, "scheduleType")
    return {"client": str(client), "clientKey": client_key(str(client)), "backupTime": t, "policy": _first(a, "policyName"),
            "backupId": _first(a, "backupId", default=item.get("id")), "schedule": _first(a, "scheduleName"),
            "kind": backup_kind(stype), "cumulative": is_cumulative(stype), "kbytes": _int(_first(a, "kilobytes", "kbytes")),
            "scheduleType": stype, "expiration": parse_time(_first(a, "expiration", "expirationTime")),
            "copies": copies or [{"copy": 1, "storageUnit": _first(a, "storageUnitName"), "expiration": parse_time(_first(a, "expiration"))}]}


# ---------------------------------------------------------------------------
# HTTP client
# ---------------------------------------------------------------------------
def _error_detail(exc: urllib.error.HTTPError) -> str:
    """NetBackup returns JSON errors; Tomcat-level rejections (e.g. a malformed URL) return HTML."""
    try:
        raw = exc.read() or b""
    except Exception:  # noqa: BLE001
        return ""
    try:
        payload = json.loads(raw)
        if isinstance(payload, dict):
            msg = payload.get("errorMessage") or payload.get("message") or ""
            if payload.get("errorCode") is not None and msg:
                msg = f"{msg} (errorCode {payload['errorCode']})"
            return str(msg)
    except ValueError:
        pass
    import re
    text = re.sub(r"<[^>]+>", " ", raw.decode("utf-8", "replace"))
    return re.sub(r"\s+", " ", text).strip()[:200]


def _jobs_after(item: Dict[str, Any]) -> Optional[str]:
    """Next page of /admin/jobs sorted -jobId: the jobs below the last one read."""
    jid = _int((item.get("attributes") or {}).get("jobId", item.get("id")))
    return f"jobId lt {jid}" if jid is not None else None


def _images_after(item: Dict[str, Any]) -> Optional[str]:
    """Next page of /catalog/images sorted -backupTime: 'le' keeps images sharing the last second (seen ones are skipped)."""
    t = parse_time((item.get("attributes") or {}).get("backupTime"))
    return f"backupTime le {nb_time(t)}" if t else None


class NetBackupClient:
    def __init__(self, cfg: NetBackupConfig):
        self.cfg = cfg
        self.base = f"https://{cfg.host}:{cfg.port}/netbackup"
        self.media_type = f"application/vnd.netbackup+json;version={cfg.api_version}"
        self.token: Optional[str] = cfg.api_key or None
        self._login_token = False
        self.ctx = nbu_ssl_context(cfg)
        # Paths whose last paginate() stopped at max_pages with more data left (REL-04).
        self.truncated: List[str] = []
        self.pages_read: Dict[str, int] = {}                  # path -> pages read by the last paginate() calls
        self.last_pagination: Dict[str, Dict[str, Any]] = {}  # path -> meta.pagination of the last page read

    # -- low level -------------------------------------------------------
    def _read(self, req) -> bytes:
        with urllib.request.urlopen(req, context=self.ctx, timeout=self.cfg.timeout) as resp:
            raw = resp.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES:
            raise NetBackupError(f"Phản hồi NetBackup vượt giới hạn {MAX_RESPONSE_BYTES // (1024 * 1024)} MB — bỏ qua để bảo vệ bộ nhớ.")
        return raw

    def _request(self, method: str, path: str, params: Optional[Dict[str, Any]] = None,
                 body: Optional[Dict[str, Any]] = None, extra_headers: Optional[Dict[str, str]] = None) -> Any:
        url = self.base + path
        if params:
            # Brackets in "page[limit]" must be percent-encoded: NetBackup's API runs on Tomcat,
            # which rejects a raw "[" / "]" in the request target with HTTP 400 (RFC 3986).
            url += "?" + urllib.parse.urlencode(params, safe=":',", quote_via=urllib.parse.quote)
        headers = {"Accept": self.media_type, "Content-Type": self.media_type}
        if self.token:
            headers["Authorization"] = self.token
        headers.update(extra_headers or {})
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            raw = netretry.call(lambda: self._read(req), method == "GET")
            return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            detail = _error_detail(exc)
            if exc.code == 401:
                if path == "/login":
                    raise NetBackupError(
                        f"Đăng nhập NetBackup thất bại (401{': ' + detail if detail else ''}) — kiểm tra mật khẩu và "
                        f"DOMAIN_TYPE={self.cfg.domain_type} / DOMAIN_NAME={self.cfg.domain_name or self.cfg.host} của user "
                        f"{self.cfg.username}.") from exc
                raise NetBackupError(f"NetBackup từ chối xác thực (401{': ' + detail if detail else ''}) — kiểm tra API key / "
                                     "tài khoản read-only.") from exc
            if exc.code == 403:
                raise NetBackupError(f"Tài khoản không có quyền đọc {path} (403) — bổ sung quyền View trong RBAC role.",
                                     status=403) from exc
            if exc.code == 406:
                raise NetBackupError(f"Phiên bản API {self.cfg.api_version} không được hỗ trợ (406) — chỉnh NETBACKUP_i_API_VERSION.") from exc
            raise NetBackupError(f"Lỗi API {exc.code} tại {path}: {detail or exc.reason or 'không có mô tả'}",
                                 status=exc.code) from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, ssl.SSLCertVerificationError):
                raise NetBackupError(
                    f"Chứng chỉ của {self.cfg.host} không được tin cậy ({exc.reason.verify_message}) — khai báo CA NetBackup "
                    "ở NETBACKUP_i_CA_CERT, kiểm tra HOST trùng tên trong chứng chỉ, hoặc đặt NETBACKUP_i_VERIFY_SSL=false.") from exc
            raise NetBackupError(f"Không kết nối được {self.cfg.host}:{self.cfg.port} — {exc.reason}") from exc
        except (TimeoutError, OSError) as exc:
            raise NetBackupError(f"Hết thời gian chờ / lỗi mạng tới {self.cfg.host}:{self.cfg.port} — {exc}") from exc

    def login(self) -> None:
        if self.token:
            return
        if not (self.cfg.username and self.cfg.password):
            raise NetBackupError("Chưa cấu hình NETBACKUP_i_API_KEY hoặc USERNAME/PASSWORD.")
        body = {"domainType": self.cfg.domain_type, "domainName": self.cfg.domain_name or self.cfg.host,
                "userName": self.cfg.username, "password": self.cfg.password}
        res = self._request("POST", "/login", body=body)
        self.token = res.get("token")
        if not self.token:
            raise NetBackupError("Đăng nhập NetBackup không trả về token.")
        self._login_token = True

    def logout(self) -> None:
        if self._login_token and self.token:
            try:
                self._request("POST", "/logout")
            except NetBackupError:
                pass
        self.token = self.cfg.api_key or None
        self._login_token = False

    def get(self, path: str, params: Optional[Dict[str, Any]] = None, headers: Optional[Dict[str, str]] = None) -> Any:
        return self._request("GET", path, params=params, extra_headers=headers)

    def paginate(self, path: str, params: Optional[Dict[str, Any]] = None, max_pages: int = MAX_JOB_PAGES,
                 keyset: Optional[Callable[[Dict[str, Any]], Optional[str]]] = None) -> Iterable[Dict[str, Any]]:
        """Every item of a list endpoint. NetBackup releases that return a cursor in meta.pagination.next
        (e.g. "448345") ignore page[offset] and answer the first page again: with `keyset` (last item of a
        page → extra filter, e.g. "jobId lt 448345") the next page is asked for by filter, which every
        release honours. Items already seen are skipped; a page with nothing new ends the read (warned)."""
        base = dict(params or {})
        offset, after, seen = 0, None, set()
        for _ in range(max_pages):
            q = dict(base)
            q["page[limit]"] = PAGE_LIMIT
            if after:
                q["filter"] = f"{base['filter']} and {after}" if base.get("filter") else after
            else:
                q["page[offset]"] = offset
            res = self.get(path, q)
            data = (res or {}).get("data") or []
            pag = ((res or {}).get("meta") or {}).get("pagination") or {}
            self.pages_read[path] = self.pages_read.get(path, 0) + 1
            self.last_pagination[path] = pag
            fresh = 0
            for it in data:
                key = it.get("id")
                if key is not None:
                    if key in seen:
                        continue
                    seen.add(key)
                fresh += 1
                yield it
            # Read until a page comes back short of the server's own page size (it may cap page[limit] below
            # ours) or empty. `count` / `next` are not trusted: their meaning differs between NetBackup releases.
            if not data or len(data) < (_int(pag.get("limit")) or PAGE_LIMIT):
                return
            nxt = keyset(data[-1]) if keyset else None
            if not fresh or (keyset and not nxt):
                logger.warning("NetBackup %s: %s returned no new item on page %d (pagination %s); older items not read",
                               self.cfg.key, path, self.pages_read[path], pag)
                self.truncated.append(path)
                return
            offset += len(data)
            after = nxt
        # Safety cap reached with pages left: the newest items were read, the oldest are missing.
        # Never silent — the caller turns it into a warning on the sync run.
        logger.warning("NetBackup %s: %s stopped at the %d-page limit (%d items); older items not read",
                       self.cfg.key, path, max_pages, max_pages * PAGE_LIMIT)
        self.truncated.append(path)

    # -- collection ------------------------------------------------------
    def probe_job(self, job_id: int, since: dt.datetime) -> Dict[str, Any]:
        """Read-only check of one job: GET /admin/jobs/{id}, then the list endpoint with the sync's own filter
        narrowed to that id. Tells 'the API never returns it' (RBAC / not found) from 'the sync filter drops it'."""
        out: Dict[str, Any] = {"direct": None, "directError": None, "inSyncFilter": None, "listError": None}
        try:
            res = self.get(f"/admin/jobs/{int(job_id)}")
            item = (res or {}).get("data") or res or {}
            out["direct"] = parse_job(item)
            out["rawStartTime"] = (item.get("attributes") or {}).get("startTime")
        except NetBackupError as exc:
            out["directError"] = str(exc)
        try:
            res = self.get("/admin/jobs", {"filter": f"startTime ge {nb_time(since)} and jobId eq {int(job_id)}"})
            out["inSyncFilter"] = bool((res or {}).get("data"))
            # first page exactly as the sync asks for it: how NetBackup paginates (page size, next, count)
            res = self.get("/admin/jobs", {"filter": f"startTime ge {nb_time(since)}", "sort": "-jobId",
                                           "page[limit]": PAGE_LIMIT, "page[offset]": 0})
            out["firstPage"] = {"items": len((res or {}).get("data") or []),
                                "pagination": ((res or {}).get("meta") or {}).get("pagination")}
        except NetBackupError as exc:
            out["listError"] = str(exc)
        return out

    def fetch_jobs(self, since: dt.datetime) -> List[Dict[str, Any]]:
        out = []
        for it in self.paginate("/admin/jobs", {"filter": f"startTime ge {nb_time(since)}", "sort": "-jobId"}, keyset=_jobs_after):
            j = parse_job(it)
            if j:
                out.append(j)
        logger.info("NetBackup %s: %d jobs since %s in %d pages (last pagination %s)", self.cfg.key, len(out), nb_time(since),
                    self.pages_read.get("/admin/jobs", 0), self.last_pagination.get("/admin/jobs"))
        return out

    def fetch_policies(self) -> List[Dict[str, Any]]:
        """Policy list, then each policy's detail (schedules, clients) — the details are
        independent GETs, fetched POLICY_WORKERS at a time instead of one by one."""
        from concurrent.futures import ThreadPoolExecutor

        hdr = {"X-NetBackup-Policy-Use-Generic-Schema": "true"}
        res = self.get("/config/policies", headers=hdr)
        items = ((res or {}).get("data") or [])[:MAX_POLICIES]

        def detail(it: Dict[str, Any]) -> Optional[Dict[str, Any]]:
            name = it.get("id") or ((it.get("attributes") or {}).get("policy") or {}).get("policyName")
            full = it
            if name:
                try:
                    full = (self.get(f"/config/policies/{urllib.parse.quote(str(name), safe='')}", headers=hdr) or {}).get("data") or it
                except NetBackupError as exc:
                    logger.warning("Policy %s detail unavailable: %s", name, exc)
            return parse_policy(full)

        with ThreadPoolExecutor(max_workers=POLICY_WORKERS) as pool:
            return [p for p in pool.map(detail, items) if p]

    def fetch_images(self, since: dt.datetime) -> List[Dict[str, Any]]:
        out = []
        for it in self.paginate("/catalog/images", {"filter": f"backupTime ge {nb_time(since)}", "sort": "-backupTime"},
                                keyset=_images_after):
            im = parse_image(it)
            if im:
                out.append(im)
        return out

    def fetch_storage_units(self) -> List[Dict[str, Any]]:
        res = self.get("/storage/storage-units")
        return [u for u in (parse_storage_unit(it) for it in ((res or {}).get("data") or [])) if u]

    def fetch_disk_pools(self) -> List[Dict[str, Any]]:
        res = self.get("/storage/disk-pools")
        return [p for p in (parse_disk_pool(it) for it in ((res or {}).get("data") or [])) if p]

    def fetch_try_logs(self, job_id: int) -> List[Dict[str, Any]]:
        """Tries of one job (read-only GET); NetBackupError.status 403 / 404 = no permission / release without try-logs."""
        res = self.get(f"/admin/jobs/{int(job_id)}/try-logs")
        data = (res or {}).get("data")
        if isinstance(data, dict):
            data = [data]
        if not isinstance(data, list):
            raise NetBackupError("Phản hồi try-log không đúng dạng")
        return [parse_try_log(it, n) for n, it in enumerate(data) if isinstance(it, dict)]


def collect_dr(cfg: NetBackupConfig, since: dt.datetime) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """(catalog images since `since`, storage units) — read-only GETs in their own session (ICO v2 G9d)."""
    c = NetBackupClient(cfg)
    c.login()
    try:
        return c.fetch_images(since), c.fetch_storage_units()
    finally:
        c.logout()


MAX_SERVICE_HOSTS = 10
SERVICE_BUDGET_SECONDS = 120
_UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


ESSENTIAL_SERVICES = ("bpcd", "vmd", "nbrmms", "nbsl", "nbsvcmon")      # services of a NetBackup media server (sample read, FX-2)


def parse_host_services(doc: Any) -> List[Dict[str, Any]]:
    """`GET /admin/hosts/{uuid}/services` → [{name, status (upper), startUp}] (strings cut to 64)."""
    items = doc.get("data") if isinstance(doc, dict) else None
    out = []
    for it in items if isinstance(items, list) else []:
        if not isinstance(it, dict):
            continue
        a = it.get("attributes") if isinstance(it.get("attributes"), dict) else {}
        name = str(it.get("id") or a.get("displayName") or "")[:64]
        if name:
            out.append({"name": name, "status": str(a.get("status") or "").upper()[:64], "startUp": str(a.get("startUp") or "")[:64]})
    return out


def _raise_own(exc: "NetBackupError") -> None:
    """A network / timeout error or 401 / 403 is ICO's own problem, not the host's: re-raise it."""
    if exc.status is None or exc.status in (401, 403):
        raise exc


def collect_host_services(cfg: NetBackupConfig, hosts: Dict[str, Optional[str]]) -> Dict[str, Dict[str, Any]]:
    """{short host name: {uuid, services | None, error | None, kind}} for at most MAX_SERVICE_HOSTS hosts — read-only GETs (/config/hosts only
    when a uuid is missing, then /admin/hosts/{uuid}/services) in their own session (FX-2). The uuid is checked before it goes in a path.
    kind: ok · unknown (404, host not listed, other answer — says nothing about the host) · unreachable (status >= 500, e.g. NBU 21).
    A network / timeout error or 401 / 403 is ICO's own problem: it is raised, nothing is stored. Hosts left when SERVICE_BUDGET_SECONDS
    runs out are missing from the result."""
    wanted = dict(list(hosts.items())[:MAX_SERVICE_HOSTS])
    started = time.monotonic()
    c = NetBackupClient(cfg)
    c.login()
    out: Dict[str, Dict[str, Any]] = {}

    def unknown(error: str, uuid: Optional[str] = None) -> Dict[str, Any]:
        return {"uuid": uuid, "services": None, "error": error[:300], "kind": "unknown"}
    try:
        ids = {h: u for h, u in wanted.items() if u and _UUID.fullmatch(u)}
        listing: Optional[str] = None
        if len(ids) < len(wanted):
            try:
                for it in (c.get("/config/hosts") or {}).get("hosts") or []:
                    if not isinstance(it, dict) or str(it.get("nbuHostType") or "").upper() == "CLIENT":
                        continue
                    u, short = it.get("uuid"), short_name(it.get("hostName"))
                    if short in wanted and short not in ids and isinstance(u, str) and _UUID.fullmatch(u):
                        ids[short] = u
            except NetBackupError as exc:
                _raise_own(exc)
                listing = str(exc)
        for h in wanted:
            if time.monotonic() - started > SERVICE_BUDGET_SECONDS:
                break
            if h not in ids:
                out[h] = unknown(listing or "Không thấy host trong /config/hosts")
                continue
            try:
                out[h] = {"uuid": ids[h], "services": parse_host_services(c.get(f"/admin/hosts/{ids[h]}/services")), "error": None, "kind": "ok"}
            except NetBackupError as exc:
                _raise_own(exc)
                if exc.status >= 500:
                    out[h] = {"uuid": ids[h], "services": None, "error": str(exc)[:300], "kind": "unreachable"}
                else:                                  # 404 = stale uuid: drop it so the next round asks /config/hosts again
                    out[h] = unknown(str(exc), ids[h] if exc.status != 404 else None)
    finally:
        c.logout()
    return out


def collect(cfg: NetBackupConfig, since: dt.datetime) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], List[str]]:
    """(jobs, policies, disk pools, warnings). Jobs are mandatory; policies and
    storage degrade to a warning so a partially-permissioned account still works."""
    c = NetBackupClient(cfg)
    warnings: List[str] = []
    c.login()
    try:
        jobs = c.fetch_jobs(since)
        policies: List[Dict[str, Any]] = []
        pools: List[Dict[str, Any]] = []
        try:
            policies = c.fetch_policies()
        except NetBackupError as exc:
            warnings.append(f"Policy: {exc}")
        try:
            pools = c.fetch_disk_pools()
        except NetBackupError as exc:
            warnings.append(f"Storage: {exc}")
    finally:
        c.logout()
    if "/admin/jobs" in c.truncated:
        warnings.insert(0, f"Job: chỉ đọc {MAX_JOB_PAGES * PAGE_LIMIT} job mới nhất (giới hạn {MAX_JOB_PAGES} trang); "
                           "các job cũ hơn trong khoảng đồng bộ chưa được đọc, RPO / tỉ lệ lỗi có thể thiếu.")
    return jobs, policies, pools, warnings


def probe_job(cfg: NetBackupConfig, job_id: int, since: dt.datetime) -> Dict[str, Any]:
    c = NetBackupClient(cfg)
    c.login()
    try:
        return c.probe_job(job_id, since)
    finally:
        c.logout()
