"""vSphere licenses (R3), read in the same session as the inventory. Read-only: the `licenseManager.licenses` property and
exactly one call, `licenseAssignmentManager.QueryAssignedLicenses()` (System.View; no Global.Licenses needed). Never call
any other LicenseManager / LicenseAssignmentManager method. The license key never leaves this module: only the last five
characters (`keyTail`) and `keyId` = editionKey:keyTail are returned; the raw key is neither stored nor logged.

Shape (demo_generator.collect_licenses returns the same):
  {licenses[{keyId, keyTail, name, editionKey, costUnit, total, used, expiresAt ISO UTC | None, eval}],
   assignments[{entityId, entityName, kind host | vcenter | other, keyId}]}
"""
import datetime as dt
import re
from typing import Any, Dict, Optional, Tuple

from ..timeutil import to_iso_utc


def key_ident(edition_key: Optional[str], raw_key: Optional[str]) -> Tuple[str, Optional[str], bool]:
    """(keyId, keyTail, eval). Works for full keys and for keys masked by vCenter (XXXXX-XXXXX-...-AB12C)."""
    key = re.sub(r"\s+", "", raw_key or "").upper()
    body = re.sub(r"[^A-Z0-9]", "", key)
    ed = edition_key or ""
    is_eval = ed == "eval" or not key or set(body) == {"0"}
    masked = not is_eval and set(body) <= {"X"}      # fully masked: no tail to tell keys of one edition apart
    tail = None if is_eval or masked else body[-5:]
    return f"{ed}:{'eval' if is_eval else 'masked' if masked else tail}", tail, is_eval


def _expiry(props) -> Optional[str]:
    for p in props or []:
        if getattr(p, "key", None) == "expirationDate":
            value = getattr(p, "value", None)
            return to_iso_utc(value) if isinstance(value, dt.datetime) else None
    return None


def read(content, host_names: Dict[str, Tuple[str, Any]]) -> Dict[str, Any]:
    """host_names: host moId -> (name, cluster). Raises on any vCenter fault (the caller keeps the previous data)."""
    lm = content.licenseManager
    lics: Dict[str, Dict[str, Any]] = {}
    for lic in lm.licenses or []:
        kid, tail, is_eval = key_ident(getattr(lic, "editionKey", None), getattr(lic, "licenseKey", None))
        exp = _expiry(getattr(lic, "properties", None))
        if kid in lics:     # fully masked keys of one edition (or a tail clash) share an id: add them up, earliest expiry
            prev = lics[kid]
            prev["total"] += int(getattr(lic, "total", 0) or 0)
            prev["used"] += int(getattr(lic, "used", 0) or 0)
            prev["expiresAt"] = min(filter(None, (prev["expiresAt"], exp)), default=None)
            continue
        lics[kid] = {"keyId": kid, "keyTail": tail, "name": getattr(lic, "name", None) or "",
                     "editionKey": getattr(lic, "editionKey", None) or "", "costUnit": getattr(lic, "costUnit", None) or "",
                     "total": int(getattr(lic, "total", 0) or 0), "used": int(getattr(lic, "used", 0) or 0),
                     "expiresAt": exp, "eval": is_eval}
    uuid = getattr(getattr(content, "about", None), "instanceUuid", None)
    assigns, done = [], set()
    for a in lm.licenseAssignmentManager.QueryAssignedLicenses() or []:
        scope = getattr(a, "scope", None)
        if scope and uuid and scope != uuid:    # Linked Mode: another vCenter's assets are read from that vCenter
            continue
        al = getattr(a, "assignedLicense", None)
        kid = key_ident(getattr(al, "editionKey", None), getattr(al, "licenseKey", None))[0]
        eid = getattr(a, "entityId", None) or ""
        if (eid, kid) in done:
            continue
        done.add((eid, kid))
        if uuid and eid == uuid:
            kind, name = "vcenter", getattr(a, "entityDisplayName", None) or eid
        elif eid in host_names:
            kind, name = "host", host_names[eid][0]
        else:
            kind, name = "other", getattr(a, "entityDisplayName", None) or eid
        assigns.append({"entityId": eid, "entityName": name, "kind": kind, "keyId": kid})
    return {"licenses": list(lics.values()), "assignments": assigns}
