"""Storage policy (SPBM / PBM) compliance, read-only (R4).

PBM is a separate SOAP service on the same vCenter (`/pbm/sdk`). It authenticates with the SOAP header `vcSessionCookie`
= the inventory session id. Only five read calls may leave this module (ALLOWED, checked before anything is serialized);
the forbidden ones are every `PbmCheck*` (they start a compliance run), `PbmFetchComplianceResult`, property reads (`Fetch`),
create / update / delete / apply. The session id is never logged or returned.
"""
from __future__ import annotations

import logging
import time
from http.client import HTTPException
from typing import Any, Dict, Optional

from pyVmomi import SoapStubAdapter, pbm, vim, vmodl

from ..models import utcnow
from ..timeutil import parse_iso_utc, to_iso_utc

logger = logging.getLogger(__name__)

ALLOWED = {
    ("PbmServiceInstance", "PbmRetrieveServiceContent"),
    ("PbmProfileProfileManager", "PbmQueryProfile"),
    ("PbmProfileProfileManager", "PbmRetrieveContent"),
    ("PbmComplianceManager", "PbmQueryByRollupComplianceStatus"),
    ("PbmComplianceManager", "PbmFetchRollupComplianceResult"),
}
BATCH = 100
STATUSES = ("nonCompliant", "outOfDate")      # first wins when a VM has both


class _ReadOnlyPbmStub(SoapStubAdapter):
    def InvokeMethod(self, mo, info, args, outerStub=None):
        if (getattr(mo, "_wsdlName", type(mo).__name__), info.wsdlName) not in ALLOWED:
            raise PermissionError(f"PBM call not allowed: {info.wsdlName}")
        return super().InvokeMethod(mo, info, args, outerStub)


def _open(si, timeout: float) -> _ReadOnlyPbmStub:
    vim_stub = si._stub
    sid = vim_stub.GetSessionId()
    if not sid:
        raise RuntimeError("no vCenter session id")
    host, _, port = vim_stub.host.rpartition(":")
    # requestContext on the stub (never the thread-local GetRequestContext, shared with the vim calls)
    return _ReadOnlyPbmStub(host=host, port=int(port), path="/pbm/sdk", version="pbm.version.version11",
                            sslContext=vim_stub.schemeArgs.get("context"), requestContext={"vcSessionCookie": sid},
                            sessionId=sid, poolSize=1, httpConnectionTimeout=min(timeout, 20))


def _denied(exc: BaseException) -> bool:
    """The account lacks StorageProfile.View (NotAuthenticated is ICO's own session problem: an error, not a permission)."""
    fault = getattr(getattr(exc, "faultCause", None), "fault", None)
    perm = lambda x: isinstance(x, (vim.fault.NoPermission, vmodl.fault.SecurityError)) and not isinstance(x, vim.fault.NotAuthenticated)  # noqa: E731 — NotAuthenticated subclasses NoPermission
    return perm(exc) or perm(fault) or (isinstance(exc, HTTPException) and str(exc).startswith("403"))


def _vm_key(ref) -> Optional[str]:
    """moid from a VM ref, or from a disk ref `vm-1:2000`."""
    if getattr(ref, "objectType", None) not in ("virtualMachine", "virtualDiskId", "virtualMachineAndDisks"):
        return None
    return str(ref.key or "").split(":")[0] or None


def _policy_names(pm) -> Dict[str, str]:
    try:
        ids = pm.PbmQueryProfile(resourceType=pbm.profile.ResourceType(resourceType="STORAGE"), profileCategory="REQUIREMENT")
        return {p.profileId.uniqueId: str(p.name or "") for p in pm.PbmRetrieveContent(profileIds=ids)} if ids else {}
    except (OSError, HTTPException):
        raise                      # the service is down / slow: stop the whole read
    except Exception:  # noqa: BLE001 — names are a nicety; the facts do not need them
        return {}


def _fetch(cm, refs: list, uuid: str, out: Dict[str, Dict[str, Any]], names: Dict[str, str], split: bool = True) -> None:
    try:
        res = cm.PbmFetchRollupComplianceResult(entity=[pbm.ServerObjectRef(objectType="virtualMachine", key=m, serverUuid=uuid)
                                                       for m in refs])
    except Exception as exc:  # noqa: BLE001
        if _denied(exc) or isinstance(exc, (OSError, HTTPException, PermissionError)):    # timeouts / service down: stop
            raise
        if split and len(refs) > 1:                                         # one bad VM must not hide the batch: halve once
            half = len(refs) // 2
            _fetch(cm, refs[:half], uuid, out, names, False)
            _fetch(cm, refs[half:], uuid, out, names, False)
        return
    for r in res or []:
        moid = str(getattr(r.entity, "key", "") or "")
        if moid not in out:
            continue
        pols = sorted({(names.get(c.profile.uniqueId) or c.profile.uniqueId)[:80] for c in r.result or [] if c.profile})[:5]
        out[moid]["storagePolicies"] = pols
        t = r.oldestCheckTime
        if t:
            out[moid]["policyCheckedAt"] = to_iso_utc(parse_iso_utc(t))


def read(si, content, vms: Dict[str, Any], budget: float = 60, timeout: float = 20) -> Dict[str, Any]:
    """{"status": ok | noPermission | error, "facts": {moid: {...}}, "cut": n}; never raises."""
    res: Dict[str, Any] = {"status": "ok", "facts": {}, "cut": 0}
    stub = None
    try:
        started = time.monotonic()     # one deadline for every call, not only the Fetch loop
        stub = _open(si, timeout)
        spbm_content = pbm.ServiceInstance("ServiceInstance", stub).PbmRetrieveServiceContent()
        pm, cm = spbm_content.profileManager, spbm_content.complianceManager
        bad: Dict[str, str] = {}
        for status in STATUSES:
            for ref in cm.PbmQueryByRollupComplianceStatus(status=status) or []:
                moid = _vm_key(ref)
                if moid in vms:
                    bad.setdefault(moid, status)
        now = to_iso_utc(utcnow())
        facts = res["facts"] = {m: {"policyCompliance": s, "policyReadAt": now} for m, s in bad.items()}
        if facts:
            names, uuid = _policy_names(pm), content.about.instanceUuid
            todo = sorted(facts)
            for i in range(0, len(todo), BATCH):
                if time.monotonic() - started >= budget:
                    res["cut"] = len(todo) - i
                    break
                _fetch(cm, todo[i:i + BATCH], uuid, facts, names)
    except Exception as exc:  # noqa: BLE001 — PBM is a separate service: its failure (timeout included) must never lose the inventory
        denied = _denied(exc)
        logger.info("SPBM: no permission to read storage policy compliance") if denied else logger.warning("SPBM read failed: %s", type(exc).__name__)
        res.update(status="noPermission" if denied else "error", facts={})
    finally:
        if stub is not None:
            stub.DropConnections()
    return res
