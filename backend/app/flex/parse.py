"""Pure parsers for Flex Appliance JSON. Tolerant: any missing field becomes None / empty (no sample JSON from a real
appliance yet — spec schema only, .vibe/ref/flex-api-spike.md §1)."""
import datetime as dt
from typing import Any, Dict, List, Optional, Set, Tuple

CRIT_STATES = frozenset({"failed", "critical", "offline", "error"})
KINDS = ("appliance", "rbods", "ebods", "jbods")
MAX_PROPS, MAX_TEXT = 32, 255


def _s(v: Any, n: int = MAX_TEXT) -> Optional[str]:
    return (str(v).strip()[:n] or None) if isinstance(v, (str, int, float)) and not isinstance(v, bool) else None


def _known(v: Any) -> Optional[str]:
    t = _s(v)
    return None if t == "-" else t           # Flex prints "-" for unknown values


def _int(v: Any) -> Optional[int]:
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def _kib(v: Any) -> Optional[int]:
    """Volume size is in KiB (confirmed on the Flex Console: 262144000 = 250 GiB)."""
    n = _int(v)
    return None if n is None else n * 1024


def _ts(v: Any) -> Optional[dt.datetime]:
    try:
        return dt.datetime.fromtimestamp(float(v), dt.timezone.utc).replace(tzinfo=None)
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def _list(v: Any) -> List[Dict[str, Any]]:
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def parse_node(item: Dict[str, Any]) -> Dict[str, Any]:
    ipmi = item.get("ipmi")
    ips = ipmi.get("ip-addresses") if isinstance(ipmi, dict) else None
    return {"name": _s(item.get("name")), "serial": _s(item.get("serial-number")), "state": _s(item.get("state")),
            "version": _known(item.get("version")), "firmware": _known(item.get("firmware-version")),
            "bios": _known(item.get("bios-version")), "ip": _known(item.get("ipaddress")), "ipmiIp": _s(ips[0]) if isinstance(ips, list) and ips else None}


def _components(doc: Any) -> List[Tuple[Dict[str, Any], Dict[str, Any]]]:
    """(enclosure-less row seed, raw component) for every component of every enclosure."""
    out = []
    if not isinstance(doc, dict):
        return out
    for kind in KINDS:
        for enc in _list(doc.get(kind)):
            eprops = enc.get("properties") if isinstance(enc.get("properties"), dict) else {}
            for t in _list(enc.get("types")):
                for c in _list(t.get("components")):
                    out.append(({"enclosureKind": kind, "enclosureId": _s(enc.get("id")) or "",
                                 "shelfId": _s(eprops.get("shelfId")), "type": _s(t.get("type")) or ""}, c))
    return out


def _key(row: Dict[str, Any]) -> Tuple[str, str, str, str]:
    return row["enclosureKind"], row["enclosureId"], row["type"], row["id"]


def _props(raw: Any) -> Dict[str, str]:
    if not isinstance(raw, dict):
        return {}
    out: Dict[str, str] = {}
    for k, v in raw.items():
        if str(k).lower() in ("state", "status") or isinstance(v, (dict, list)) or v is None:
            continue
        if len(out) >= MAX_PROPS:
            break
        out[str(k)[:MAX_TEXT]] = str(v)[:MAX_TEXT]
    return out


def _rows(doc: Any) -> List[Dict[str, Any]]:
    rows = []
    for seed, c in _components(doc):
        p = c.get("properties") if isinstance(c.get("properties"), dict) else {}
        rows.append({**seed, "id": _s(c.get("id")) or "", "state": _s(p.get("State")), "status": _s(p.get("Status")),
                     "props": _props(p)})
    return rows


def parse_hardware(all_doc: Any, fault_doc: Any) -> Dict[str, Any]:
    """Grid from the `include=all` document; level from the fault document (no `include`) only (NB-F2): in the fault set
    -> crit (failed / critical / offline / error) or bad; outside -> ok; fault_doc None (unread) -> level None."""
    faulty: Optional[Set[Tuple[str, str, str, str]]] = None if fault_doc is None else {_key(r) for r in _rows(fault_doc)}
    rows = _rows(all_doc)
    for r in rows:
        if faulty is None:
            r["level"] = None
        elif _key(r) not in faulty:
            r["level"] = "ok"
        else:
            r["level"] = "crit" if (r["state"] or "").lower() in CRIT_STATES else "bad"
    d = all_doc if isinstance(all_doc, dict) else {}
    return {"components": rows, "lastCached": _ts(d.get("last-cached")), "lastResponded": _ts(d.get("last-responded"))}


def hardware_error(doc: Any) -> Optional[Dict[str, Any]]:
    """`health/hardware` answers {"errorCode", "errorMessage", ...} while the appliance is still gathering data. The
    advice text after "If this error remains" is dropped: ICO never suggests a write / CLI command."""
    if not isinstance(doc, dict) or not doc.get("errorCode") or any(k in doc for k in KINDS):
        return None
    msg = str(doc.get("errorMessage") or "").split("If this error remains")[0].strip()
    return {"hwErrorCode": _s(doc.get("errorCode"), 64), "hwErrorMessage": msg[:500] or None,
            "hwLastFailed": _ts(doc.get("last-failed")), "lastResponded": _ts(doc.get("last-responded"))}


def parse_storage(doc: Any) -> Dict[str, Any]:
    d = doc if isinstance(doc, dict) else {}
    return {"capacity": _int(d.get("capacity")), "reserved": _int(d.get("reserved")), "allocated": _int(d.get("allocated")),
            "available": _int(d.get("available")),
            "enclosures": [{"id": _s(e.get("id")), "capacity": _int(e.get("capacity")), "internal": e.get("internal") is True,
                            "primary": e.get("primary") if isinstance(e.get("primary"), bool) else None,
                            "luns": len(_list(e.get("luns")))} for e in _list(d.get("enclosures"))]}


def parse_instance(item: Dict[str, Any]) -> Dict[str, Any]:
    """Only the listed fields are kept (the real payload also carries name servers, tenant, security, add-ons ...)."""
    states = _list(item.get("state"))
    vols = [{"id": _s(v.get("id")), "type": _s(v.get("type")), "name": _s(v.get("name")), "mount": _s(v.get("mnt_pnt")),
             "size": _int(v.get("size")), "sizeBytes": _kib(v.get("size")), "immutable": v.get("immutable") is True} for v in _list(item.get("volumes"))]
    return {"id": _s(item.get("id")), "name": _s(item.get("name")), "hostname": _s(item.get("hostname")),
            "application": _s(item.get("application-name")), "type": _s(item.get("type")),
            "version": _s(item.get("version")) or _s(item.get("display-version")),
            "currentState": _int(item.get("current-state")), "immutable": item.get("immutable-storage") is True,
            "nodes": sorted({n for n in (_s(s.get("node")) for s in states) if n}),
            "states": [{"node": _s(s.get("node")), "status": _s(s.get("status")), "message": _s(s.get("message"), 200)}
                       for s in states],
            "ips": [i for i in (_s(n.get("ipaddress")) for n in _list(item.get("networks"))) if i], "volumes": vols}
