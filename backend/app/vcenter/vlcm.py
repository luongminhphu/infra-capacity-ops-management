"""vLCM image compliance (last scan result) of every cluster of one vCenter, through the vSphere Automation REST API (R5) — read-only.

Reads only GET /api/vcenter/cluster and GET /api/esx/settings/clusters/<domain-c…>/software/compliance (needs
VcIntegrity.lifecycleSoftwareSpecification.Read). Never runs a scan / check / apply / stage / draft call (CLAUDE.md rule 1):
every path goes through `_get` → `check`, no query string is ever sent. The session is shared with appliance.py."""
import logging
import re
import time
from typing import Any, Dict, List, Optional

from ..storage import StorageError
from . import appliance

log = logging.getLogger(__name__)

CLUSTERS = "/api/vcenter/cluster"
COMPLIANCE = "/api/esx/settings/clusters/{}/software/compliance"
CLUSTER_ID = re.compile(r"domain-c[0-9]+")
_COMPLIANCE_PATH = re.compile(r"/api/esx/settings/clusters/domain-c[0-9]+/software/compliance")
BAD = ("NON_COMPLIANT", "INCOMPATIBLE")


def check(path: str) -> bool:
    """True only for the two read paths; query strings, escapes, newlines and non-ASCII digits are refused."""
    return path.isascii() and (path == CLUSTERS or _COMPLIANCE_PATH.fullmatch(path) is not None)


def _get(http, path: str) -> Any:
    if not check(path):
        raise StorageError(f"Chặn lời gọi GET {path.split('?')[0][:120]}: ICO chỉ đọc kết quả tuân thủ image vLCM.")
    return http.get(path)


def _map(v: Any) -> Dict[str, Any]:
    """vAPI Map as an object or as [{key, value}]."""
    if isinstance(v, dict):
        return v
    if isinstance(v, list):
        return {str(i["key"]): i.get("value") for i in v if isinstance(i, dict) and "key" in i}
    return {}


def _set(v: Any) -> List[str]:
    return [str(x) for x in v] if isinstance(v, (list, tuple, set)) else []


def _s(v: Any) -> Optional[str]:
    return str(v) if v not in (None, "") else None


def _d(v: Any) -> Dict[str, Any]:
    return v if isinstance(v, dict) else {}


def _ver(v: Any) -> Optional[str]:
    return _s(_d(v).get("version"))


def _addon(v: Any) -> Optional[str]:
    v = _d(v)
    return _s(f"{v['name']} {v['version']}") if v.get("name") and v.get("version") else None


def _host(host: str, h: Dict[str, Any], scan: Optional[str]) -> Dict[str, Any]:
    base, addon = _d(h.get("base_image")), _d(h.get("add_on"))
    hsm = next((_d(x) for x in _map(h.get("hardware_support")).values() if _d(x).get("target")), {})
    return {"host": host, "status": _s(h.get("status")), "impact": _s(h.get("impact")),
            "baseStatus": _s(base.get("status")), "baseCur": _ver(base.get("current")), "baseTgt": _ver(base.get("target")),
            "addonStatus": _s(addon.get("status")), "addonCur": _addon(addon.get("current")), "addonTgt": _addon(addon.get("target")),
            "hspStatus": _s(hsm.get("status")), "hspCur": _ver(hsm.get("current")), "hspTgt": _ver(hsm.get("target")),
            "compBad": sum(1 for c in _map(h.get("components")).values() if _d(c).get("status") in BAD),
            "commit": _s(h.get("commit")), "scanTime": appliance._time(h.get("scan_time")) or scan}


def parse_cluster(payload: Any) -> List[Dict[str, Any]]:
    """One host dict per host of the cluster compliance result (camelCase; vlcm/service cuts strings to the column width)."""
    p = _d(payload)
    info = _map(p.get("host_info"))
    scan = appliance._time(p.get("scan_time"))
    hosts = _map(p.get("hosts"))
    name = lambda hid: _s(_d(info.get(hid)).get("name"))  # noqa: E731
    out = [_host(name(hid), _d(h), scan) for hid, h in hosts.items() if name(hid)]
    out += [{**_host(name(hid), {}, scan), "status": "UNAVAILABLE"} for hid in _set(p.get("unavailable_hosts")) if name(hid) and hid not in hosts]
    return out


def _fail(status: str, exc: Exception) -> Dict[str, Any]:
    return {"status": status, "error": (str(exc) if isinstance(exc, StorageError) else type(exc).__name__)[:300], "clusters": [], "skipped": 0}


def read(cfg, prefer=(), budget: float = 60.0) -> Dict[str, Any]:
    """Never raises. `prefer` = cluster moids, least recently read first; never-read clusters go before them."""
    try:
        deadline = time.monotonic() + budget
        with appliance.session(cfg, product="vCenter (vLCM)") as http:
            try:
                listed = _get(http, CLUSTERS)
            except StorageError as exc:
                if exc.status == 403:
                    return _fail("noPermission", exc)
                raise
            found = [(str(c.get("cluster") or ""), str(c.get("name") or "")) for c in listed if isinstance(c, dict)] if isinstance(listed, list) else []
            valid = [(m, n) for m, n in found if CLUSTER_ID.fullmatch(m)]
            rank = {m: i for i, m in enumerate(prefer)}
            valid.sort(key=lambda c: rank.get(c[0], -1))          # stable: unread first (API order), then prefer order
            clusters, stop = [], False
            for moid, name in valid:
                row: Dict[str, Any] = {"moid": moid, "name": name, "result": "ok", "hosts": []}
                if stop or time.monotonic() >= deadline:
                    row["result"] = "cut"
                else:
                    try:
                        payload = _get(http, COMPLIANCE.format(moid))
                    except StorageError as exc:
                        row["result"] = {404: "noResult", 403: "denied"}.get(exc.status, "error")
                        stop = exc.status is None      # no HTTP answer (timeout, connection): the next cluster would wait as long
                    else:
                        try:
                            row["hosts"] = parse_cluster(payload)
                        except Exception as exc:  # noqa: BLE001 - one odd payload never loses the other clusters
                            log.warning("vLCM parse failed: %s", type(exc).__name__)
                            row["result"] = "error"
                clusters.append(row)
        tried = [c["result"] for c in clusters if c["result"] != "cut"]
        status = "noPermission" if tried and all(r == "denied" for r in tried) else "ok"
        return {"status": status, "error": None, "clusters": clusters, "skipped": len(found) - len(valid)}
    except Exception as exc:  # noqa: BLE001 - the caller keeps the old data on any failure
        log.warning("vLCM read failed: %s", type(exc).__name__)
        return _fail("error", exc)
