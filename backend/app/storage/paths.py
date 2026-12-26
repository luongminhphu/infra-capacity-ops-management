"""Paths from an ESXi host to its LUNs (VC-5): which host is read when, what is kept, what counts as a problem.

`vcenter/paths.py` reads, this module decides. One row per host holds the current state only. Active and standby paths are alive, dead ones
are lost; disabled or unknown ones are neither. A state is reported once two reads at least CONFIRM apart saw it.
"""
import datetime as dt
import json
from typing import Any, Dict, Iterable, List, Optional, Tuple

from sqlalchemy.orm import Session

from ..models import DatastoreState, HostPathState
from ..shared.identity import norm_naa
from ..timeutil import iso_z, parse_iso_utc

EVERY = dt.timedelta(hours=6)         # a healthy host
WATCH = dt.timedelta(hours=1)         # a host with a confirmed problem (to see it end), or whose last read got no answer
CONFIRM = dt.timedelta(minutes=30)
KEEP = dt.timedelta(hours=24)         # an older reading says nothing about now
LOST, DEGRADED, SINGLE, UNUSED = "lost", "degraded", "single", "unused"
KINDS = (LOST, DEGRADED, SINGLE, UNUSED)


def lun_key(name: Any) -> str:
    """Same key for the canonicalName of a host's LUN and the diskName of a datastore's extent."""
    s = str(name or "").strip().lower()
    return norm_naa(s) if s.startswith("naa.") else s


def confirmed(since: Optional[str], at: Optional[dt.datetime]) -> bool:
    """Seen by two reads: `since` = the first one, `at` = the last one."""
    return bool(since and at) and at - parse_iso_utc(since) >= CONFIRM


def known(db: Session, vcenter_key: str, now: Optional[dt.datetime] = None) -> Dict[str, Optional[dt.datetime]]:
    """host → None when its turn has not come yet, else the time of its last try (the reader takes the oldest first).
    A host that is not in the answer was never read."""
    now = now or dt.datetime.utcnow()
    out: Dict[str, Optional[dt.datetime]] = {}
    for r in db.query(HostPathState).filter(HostPathState.vcenter_key == vcenter_key):
        bad = [x["since"] for x in json.loads(r.luns or "{}").values() if x.get("since")]
        failed = r.captured_at is None or r.tried_at > r.captured_at
        if bad and not failed and not all(confirmed(s, r.captured_at) for s in bad):
            wait = dt.timedelta(0)
        else:
            wait = WATCH if bad or failed else EVERY
        out[r.host] = r.tried_at if now - r.tried_at >= wait else None
    return out


def store(db: Session, vcenter_key: str, extras: Dict[str, Any], host_rows: Iterable[Dict[str, Any]], now: dt.datetime) -> None:
    """extras["paths"] = {host: {lun: {up, total, dead}} | None}: None = that host did not answer, its last reading stays. The whole key
    None = nothing could be read; absent (Proxmox, Nutanix) = no such state. Rows of hosts that left the inventory go. Caller commits."""
    data = extras.get("paths", {})
    rows = {r.host: r for r in db.query(HostPathState).filter(HostPathState.vcenter_key == vcenter_key)}
    here = {h["host"][:255] for h in host_rows} if "paths" in extras else set()
    for host, r in rows.items():
        if host not in here:
            db.delete(r)
    for host, luns in (data or {}).items():
        host = host[:255]
        if host not in here:
            continue
        r = rows.get(host)
        if r is None:
            r = HostPathState(vcenter_key=vcenter_key, host=host)
            db.add(r)
        r.tried_at = now
        if luns is None:
            continue
        old = json.loads(r.luns or "{}")
        for key, x in luns.items():
            if x["dead"] or x["up"] <= 1:
                x["since"] = (old.get(key) or {}).get("since") or x.get("since") or iso_z(now)
        r.luns, r.captured_at = json.dumps(luns, sort_keys=True), now


def carry_since(db: Session, vcenter_key: str, datastores: List[Dict[str, Any]], now: dt.datetime) -> Dict[str, Optional[str]]:
    """Datastore key → JSON of its hosts {on: [host], off: {host: {why, since}}}; `since` of a host still off for the same reason is carried
    from the stored row. None = the source does not tell. Called before the datastore rows are replaced."""
    old = {k: json.loads(h or "{}").get("off") or {} for k, h in db.query(DatastoreState.ds_key, DatastoreState.hosts)
           .filter(DatastoreState.vcenter_key == vcenter_key)}
    out: Dict[str, Optional[str]] = {}
    for d in datastores:
        hosts = d.get("hosts")
        if hosts is None:
            out[d["key"]] = None
            continue
        off = {}
        for host, x in hosts["off"].items():
            was = old.get(d["key"][:64], {}).get(host) or {}
            off[host] = {"why": x["why"], "since": (was.get("since") if was.get("why") == x["why"] else None) or x.get("since") or iso_z(now)}
        out[d["key"]] = json.dumps({"on": hosts["on"], "off": off}, ensure_ascii=False)
    return out


def current(db: Session, now: Optional[dt.datetime] = None, vcenter_key: Optional[str] = None,
            host: Optional[str] = None) -> Dict[Tuple[str, str], Dict[str, Any]]:
    """(vCenter key, host) → {at, luns} of every reading that is still worth something."""
    q = db.query(HostPathState).filter(HostPathState.captured_at >= (now or dt.datetime.utcnow()) - KEEP)
    if vcenter_key is not None:
        q = q.filter(HostPathState.vcenter_key == vcenter_key)
    if host is not None:
        q = q.filter(HostPathState.host == host)
    return {(r.vcenter_key, r.host): {"at": r.captured_at, "luns": json.loads(r.luns or "{}")} for r in q}


def used_luns(datastores: Iterable[DatastoreState]) -> Dict[Tuple[str, str], Dict[str, Any]]:
    """(vCenter key, LUN) → {name, hosts, vms} of the datastore on it."""
    out = {}
    for d in datastores:
        for n in json.loads(d.backing or "{}").get("naa") or []:
            out[(d.vcenter_key, lun_key(n))] = {"name": d.name, "hosts": d.host_count, "vms": d.vm_count}
    return out


def problems(vcenter_key: str, reading: Optional[Dict[str, Any]], used: Dict[Tuple[str, str], Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """Confirmed problems of one host by kind, the worst LUN first: LOST = a datastore's LUN with no path or a single one left,
    DEGRADED = some paths dead, SINGLE = one path and never more seen (shared datastores only: a boot LUN often has one),
    UNUSED = every path dead and no datastore on it (removed from the array without a detach, or an RDM)."""
    out: Dict[str, List[Dict[str, Any]]] = {}
    for key, x in ((reading or {}).get("luns") or {}).items():
        if not confirmed(x.get("since"), reading["at"]):
            continue
        ds = used.get((vcenter_key, key))
        if x["dead"]:
            kind = LOST if ds and x["up"] <= 1 else UNUSED if not ds and not x["up"] else DEGRADED
        elif x["up"] == 1 and ds and ds["hosts"] >= 2:
            kind = SINGLE
        else:
            continue
        out.setdefault(kind, []).append({"lun": key, "up": x["up"], "total": x["total"], "dead": x["dead"], "since": x["since"],
                                         "datastore": ds and ds["name"], "vms": ds and ds["vms"]})
    for rows in out.values():
        rows.sort(key=lambda r: (r["up"], r["datastore"] or "~", r["lun"]))
    return out


def lun_text(r: Dict[str, Any]) -> str:
    """'1/4 đường · datastore DS-01 (12 VM)'."""
    return f"{r['up']}/{r['total']} đường" + (f" · datastore {r['datastore']} ({r['vms']} VM)" if r.get("datastore") else " · không có datastore")
