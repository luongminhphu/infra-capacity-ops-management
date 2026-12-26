"""vCenter events for the change log and incident grouping (ICO v2 G6) — READ ONLY.

eventManager.QueryEvents(filter) over the window cursor → now, only the event types below. vCenter returns at most
MAX_PER_QUERY events per call: a full answer means the window may hold more, so it is split in two and both halves are
read again (down to MIN_WINDOW). Same pyVmomi session as the inventory (client.collect_inventory_full)."""
import datetime as dt
import logging
from typing import Any, Dict, List, Optional, Tuple

from . import vm_changes

logger = logging.getLogger(__name__)

# AlarmStatusChangedEvent is left out on purpose: alarms are read with the inventory, and their status events would outnumber all others.
KIND_OF = {
    "VmCreatedEvent": "vm_created", "VmClonedEvent": "vm_created", "VmDeployedEvent": "vm_created",
    "VmRegisteredEvent": "vm_created", "VmRemovedEvent": "vm_removed", "VmReconfiguredEvent": "vm_reconfigured",
    "VmRelocatedEvent": "vm_migrated", "DrsVmMigratedEvent": "vm_migrated", "VmMigratedEvent": "vm_migrated",
    "VmPoweredOffEvent": "vm_powered_off", "VmPoweredOnEvent": "vm_powered_on", "DrsVmPoweredOnEvent": "vm_powered_on",
    "HostConnectionLostEvent": "host_connection_lost", "EnteringMaintenanceModeEvent": "host_maintenance_enter",
    "ExitMaintenanceModeEvent": "host_maintenance_exit", "VmRestartedOnAlternateHostEvent": "ha_vm_restarted",
    "DasHostFailedEvent": "ha_host_failed",
}
MAX_PER_QUERY = 1000
MIN_WINDOW = dt.timedelta(seconds=10)
FIRST_LOOKBACK = dt.timedelta(hours=24)        # no cursor yet: read the last day only
MAX_EVENTS = 20000                              # one sync never stores more: the cursor stops where reading stopped


def _utc(t) -> Optional[dt.datetime]:
    if t is None:
        return None
    return t.astimezone(dt.timezone.utc).replace(tzinfo=None) if t.tzinfo else t


def _name(arg) -> Optional[str]:
    return getattr(arg, "name", None) if arg is not None else None


def parse(ev: Any) -> Optional[Dict[str, Any]]:
    """One pyVmomi event → {id, at, kind, eventType, userName, objectType, objectName, message, detail}."""
    etype = type(ev).__name__.rsplit(".", 1)[-1]            # pyVmomi: "vim.event.VmReconfiguredEvent"
    kind = KIND_OF.get(etype)
    if kind is None:
        return None
    vm, host = _name(getattr(ev, "vm", None)), _name(getattr(ev, "failedHost", None) or getattr(ev, "host", None))
    detail: Dict[str, Any] = {"eventType": etype}
    if host:
        detail["host"] = host
    otype, oname = ("vm", vm) if vm else ("host", host)
    if kind == "vm_migrated":                   # migrated / relocated events: `host` is the new host, sourceHost the old one
        detail.update({k: v for k, v in (("fromHost", _name(getattr(ev, "sourceHost", None))), ("toHost", host)) if v})
    if kind == "vm_reconfigured":               # its own sentence quotes extraConfig values (cloud-init, passwords): never kept
        try:
            detail.update(vm_changes.read(ev))
        except Exception:                       # one odd event must not stop the log: the cursor would wait on it for ever
            logger.warning("vCenter event %s: configuration change not read", getattr(ev, "key", None), exc_info=True)
            detail.update({"changes": [], "changeState": vm_changes.UNKNOWN})
        message = vm_changes.describe(detail)
    else:
        message = (getattr(ev, "fullFormattedMessage", None) or "")
    return {"id": int(getattr(ev, "key", 0) or 0), "at": _utc(getattr(ev, "createdTime", None)), "kind": kind, "eventType": etype,
            "userName": (getattr(ev, "userName", None) or None), "objectType": otype, "objectName": oname,
            "message": message[:1000], "detail": detail}


def read(content, since: dt.datetime, until: dt.datetime) -> Tuple[List[Dict[str, Any]], dt.datetime]:
    """Watched events in (since, until] (naive UTC), oldest first, and the time up to which every window was read: `until`,
    or earlier when MAX_EVENTS stopped the read (the next sync continues from there, nothing is skipped)."""
    from pyVmomi import vim
    out: List[Dict[str, Any]] = []
    reached = since

    def window(b: dt.datetime, e: dt.datetime) -> None:
        nonlocal reached
        if len(out) >= MAX_EVENTS:
            return
        spec = vim.event.EventFilterSpec(eventTypeId=list(KIND_OF),
                                         time=vim.event.EventFilterSpec.ByTime(beginTime=b.replace(tzinfo=dt.timezone.utc),
                                                                               endTime=e.replace(tzinfo=dt.timezone.utc)))
        got = content.eventManager.QueryEvents(spec) or []
        if len(got) >= MAX_PER_QUERY and e - b > MIN_WINDOW:       # full page: there may be more → split the window
            mid = b + (e - b) / 2
            window(b, mid)
            window(mid, e)
            return
        if len(got) >= MAX_PER_QUERY:
            logger.warning("vCenter events %s → %s: %s events in one minimal window, the rest of it is not read", b, e, len(got))
        out.extend(x for x in (parse(ev) for ev in got) if x and x["at"])
        reached = e
    window(since, until)
    uniq = {(x["id"], x["at"]): x for x in out}                      # the two halves share their boundary second
    return sorted(uniq.values(), key=lambda x: (x["at"], x["id"])), reached
