"""NICs / IPs of the hypervisor inventory → net_iface (replaced per source, in the transaction of the sync)."""
import datetime as dt
from typing import Any, Dict, Iterable, List, Optional

from sqlalchemy.orm import Session

from ..shared.identity import ip_for_identity, norm_mac
from .models import NetIface

_ROLE = {"management": "mgmt", "vmotion": "vmotion", "vsan": "vsan"}


def from_inventory(host_rows: Iterable[Dict[str, Any]], vm_rows: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Rows of net_iface from host "vnics" / VM "nics" (vcenter/client, hypervisors, demo). A VM without "nics"
    (platform that does not report them) still gives its primary ipAddress."""
    out: List[Dict[str, Any]] = []
    for h in host_rows:
        for n in h.get("vnics") or []:
            role = next((_ROLE[r] for r in n.get("roles") or [] if r in _ROLE), "other")
            out.append({"owner_kind": "host", "owner_ref": h["host"], "owner_name": h["host"], "role": role,
                        "nic": n.get("nic"), "ip": ip_for_identity(n.get("ip")), "mac": norm_mac(n.get("mac"))})
    for v in vm_rows:
        ref = v.get("instanceUuid") or v["vm"]
        nics = v.get("nics")
        if nics is None:
            nics = [{"nic": None, "mac": None, "ips": [v.get("ipAddress")]}]
        for n in nics:
            ips = [i for i in (ip_for_identity(x) for x in n.get("ips") or []) if i] or [None]
            for ip in ips:
                if ip or n.get("mac"):
                    out.append({"owner_kind": "vm", "owner_ref": ref, "owner_name": v["vm"], "role": "guest",
                                "nic": n.get("nic"), "ip": ip, "mac": norm_mac(n.get("mac"))})
    return out


def store(db: Session, source_kind: str, source_key: str, rows: Optional[List[Dict[str, Any]]], now: dt.datetime) -> int:
    """Replace the rows of one source; None keeps the previous ones (source not read). Caller commits."""
    if rows is None:
        return 0
    db.query(NetIface).filter(NetIface.source_kind == source_kind, NetIface.source_key == source_key).delete(
        synchronize_session=False)
    db.bulk_insert_mappings(NetIface, [{**r, "ip": r.get("ip"), "mac": r.get("mac"), "owner_ref": str(r["owner_ref"])[:255],
                                        "owner_name": (r.get("owner_name") or "")[:255] or None,
                                        "nic": (r.get("nic") or "")[:64] or None,
                                        "source_kind": source_kind, "source_key": source_key, "captured_at": now}
                                       for r in rows], render_nulls=True)   # None kept → one executemany batch
    return len(rows)
