"""Paths from every ESXi host to its LUNs (VC-5): two host properties, read in small batches because `scsiLun` is large.

Read-only (PropertyCollector only). Which host is due, what is kept and what counts as a problem: storage/paths.py.
"""
import datetime as dt
import logging
import socket
import time
from typing import Any, Dict, Optional, Tuple

from pyVmomi import vim

from ..storage.paths import lun_key
from . import readonly
from .client import _safe_attr
from .extras import retrieve_refs

logger = logging.getLogger(__name__)

PROPS = ["config.storageDevice.multipathInfo", "config.storageDevice.scsiLun"]
BATCH = 5
# transports that leave the box (FCoE is a subclass of FibreChannel): a disk behind a local RAID controller often says localDisk = False
REMOTE = (vim.host.FibreChannelTargetTransport, vim.host.InternetScsiTargetTransport,
          vim.host.RdmaTargetTransport, vim.host.TcpTargetTransport)


def parse(multipath: Any, scsi_luns: Any) -> Dict[str, Dict[str, int]]:
    """{LUN: {up, total, dead}} of the shared disks of one host; disabled / unknown paths are neither up nor dead."""
    disks = {d.key: d for d in scsi_luns or []}
    out: Dict[str, Dict[str, int]] = {}
    for unit in _safe_attr(multipath, "lun") or []:
        disk, paths = disks.get(unit.lun), unit.path or []
        if disk is None or not paths or disk.lunType != "disk" or any("off" in s for s in disk.operationalState or []):
            continue
        local, transports = getattr(disk, "localDisk", None), [p.transport for p in paths if p.transport]
        if local or not any(isinstance(t, REMOTE) for t in transports) and (transports or local is None):      # no transport told: dead paths may lack it
            continue
        states = [p.state or p.pathState for p in paths]
        out[lun_key(disk.canonicalName)] = {"up": sum(s in ("active", "standby") for s in states), "total": len(states),
                                            "dead": states.count("dead")}
    return out


def read(content: Any, hosts: Dict[str, Tuple[Any, Dict[str, Any]]], names: Dict[str, tuple],
         known: Dict[str, Optional[Tuple[bool, dt.datetime]]], budget: float = 60) -> Dict[str, Optional[Dict[str, Any]]]:
    """{host name: parse() | None (that host did not answer)} of the hosts that are due, the longest untried first; those
    that failed last time come last, one by one, so one bad host does not keep its neighbours unread. A dead link or a spent budget (checked
    between two calls) returns what was read: the hosts left over come first next round."""
    due = []
    for moid, (obj, props) in hosts.items():
        name = names[moid][0]
        last = known.get(name[:255], (False, dt.datetime.min))
        if last is not None and _safe_attr(props.get("summary"), "runtime", "connectionState") == "connected":
            due.append((last, name, moid, obj))
    due.sort(key=lambda d: d[:2])
    out: Dict[str, Optional[Dict[str, Any]]] = {}
    started = time.monotonic()
    good = [d for d in due if not d[0][0]]
    for batch in [good[i:i + BATCH] for i in range(0, len(good), BATCH)] + [[d] for d in due[len(good):]]:
        if time.monotonic() - started >= budget:
            break
        try:
            got = retrieve_refs(content, [obj for *_, obj in batch], vim.HostSystem, PROPS)
            for _, name, moid, _obj in batch:
                multipath, luns = (got.get(moid, {}).get(p) for p in PROPS)
                out[name] = None if multipath is None or luns is None else parse(multipath, luns)
        except (socket.timeout, TimeoutError, ConnectionError, OSError):
            logger.warning("Connection lost while reading storage paths", exc_info=True)
            out.update({name: None for _, name, *_ in batch})
            break
        except readonly.ReadOnlyViolation:
            raise
        except Exception:  # noqa: BLE001 — one bad batch must not cost the others
            logger.warning("Could not read storage paths of %d hosts", len(batch), exc_info=True)
            out.update({name: None for _, name, *_ in batch})
    done = sum(v is not None for v in out.values())
    logger.log(logging.WARNING if due and not done else logging.INFO, "Storage paths: %d hosts read of %d due in %.1fs", done, len(due),
               time.monotonic() - started)
    return out
