"""Paths from an ESXi host to its LUNs (VC-5): which host is read when, what is kept, what counts as a problem.

`vcenter/paths.py` reads, this module decides. One row per host holds the current state only. Active and standby paths are alive, dead ones
are lost; disabled or unknown ones are neither. A state is reported once two reads at least CONFIRM apart saw it.
"""
import datetime as dt
import json
from typing import Any, Collection, Dict, Iterable, List, Optional, Tuple

from sqlalchemy.orm import Session

from ..models import DatastoreState, HostPathState
from ..shared.identity import norm_naa
from ..timeutil import iso_z, parse_iso_utc

EVERY = dt.timedelta(hours=6)         # a healthy host
WATCH = dt.timedelta(hours=1)         # a host with a confirmed problem (to see it end), or whose last read got no answer
CONFIRM = dt.timedelta(minutes=30)
KEEP = dt.timedelta(hours=24)         # an older reading says nothing about now
LOST, DEGRADED, SINGLE, UNUSED = "lost", "degraded", "single", "unused"
LEVEL = {LOST: "bad", DEGRADED: "warn", SINGLE: "warn", UNUSED: "warn"}      # worst kind first
NOT_MOUNTED = ("notMounted", "unmounted")      # why a host cannot use a datastore; any other reason = mounted but out of reach


def lun_key(name: Any) -> str:
    """Same key for the canonicalName of a host's LUN and the diskName of a datastore's extent."""
    s = str(name or "").strip().lower()
    return norm_naa(s) if s.startswith("naa.") else s


def confirmed(since: Optional[str], at: Optional[dt.datetime]) -> bool:
    """Seen by two reads: `since` = the first one, `at` = the last one."""
    return bool(since and at) and at - parse_iso_utc(since) >= CONFIRM


def known(db: Session, vcenter_key: str, now: Optional[dt.datetime] = None) -> Dict[str, Optional[Tuple[bool, dt.datetime]]]:
    """host → None when its turn has not come yet, else (did its last try fail, when that was). A host that is not in the answer was
    never read. Only dead paths bring a host back early: many healthy hosts have a LUN with a single path."""
    now = now or dt.datetime.utcnow()
    out: Dict[str, Optional[Tuple[bool, dt.datetime]]] = {}
    for r in db.query(HostPathState).filter(HostPathState.vcenter_key == vcenter_key):
        bad = [x.get("low") or x["since"] for x in json.loads(r.luns or "{}").values() if x["dead"]]
        failed = r.captured_at is None or r.tried_at > r.captured_at
        if bad and not failed and not all(confirmed(s, r.captured_at) for s in bad):
            wait = dt.timedelta(0)
        else:
            wait = WATCH if bad or failed else EVERY
        out[r.host] = (failed, r.tried_at) if now - r.tried_at >= wait else None
    return out


def store(db: Session, vcenter_key: str, extras: Dict[str, Any], host_rows: Iterable[Dict[str, Any]], now: dt.datetime) -> None:
    """extras["paths"] = {host: {lun: {up, total, dead}} | None}: None = that host did not answer, its last reading stays. The whole key
    None = nothing could be read; absent (Proxmox, Nutanix) = no such state. Rows of hosts that left the inventory go. Caller commits.
    `since` = first read with a dead path (or with a single, healthy one), `low` = first read with a dead path and one alive at most:
    a LUN that gets worse is confirmed anew."""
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
            was, first = old.get(key) or {}, x.pop("since", None) or iso_z(now)
            if x["dead"] or x["up"] <= 1:
                x["since"] = (was.get("since") if bool(was.get("dead")) == bool(x["dead"]) else None) or first
            if x["dead"] and x["up"] <= 1:
                x["low"] = was.get("low") or first
        r.luns, r.captured_at = json.dumps(luns, sort_keys=True), now


def carry_since(db: Session, vcenter_key: str, datastores: List[Dict[str, Any]], now: dt.datetime,
                health: Iterable[Dict[str, Any]] = ()) -> Dict[str, Optional[str]]:
    """Datastore key → JSON of its hosts {on: [host], off: {host: {why, since}}}; `since` of a host still off in the same way is carried
    from the stored row. A host that is disconnected or in maintenance gets no `since`: the clock starts when it is back.
    None = the source does not tell. Called before the datastore rows are replaced."""
    away = {h["host"] for h in health if (h.get("connection") or "connected") != "connected" or h.get("maintenance")}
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
            same = (was.get("why") in NOT_MOUNTED) == (x["why"] in NOT_MOUNTED)
            off[host] = {"why": x["why"], "since": None if host in away else (was.get("since") if same else None) or x.get("since") or iso_z(now)}
        out[d["key"]] = json.dumps({"on": hosts["on"], "off": off}, ensure_ascii=False)
    return out


def current(db: Session, now: Optional[dt.datetime] = None, hosts: Optional[Collection[str]] = None) -> Dict[Tuple[str, str], Dict[str, Any]]:
    """(vCenter key, host) → {at, luns} of every reading that is still worth something; `hosts` = only hosts of these names."""
    q = db.query(HostPathState).filter(HostPathState.captured_at >= (now or dt.datetime.utcnow()) - KEEP)
    if hosts is not None:
        q = q.filter(HostPathState.host.in_(hosts))
    return {(r.vcenter_key, r.host): {"at": r.captured_at, "luns": json.loads(r.luns or "{}")} for r in q}


USED_COLS = (DatastoreState.vcenter_key, DatastoreState.name, DatastoreState.backing, DatastoreState.host_count, DatastoreState.vm_count)


def used_luns(datastores: Iterable[Any]) -> Dict[Tuple[str, str], Dict[str, Any]]:
    """(vCenter key, LUN) → {name, hosts, vms} of the datastore on it, from rows of USED_COLS or whole ones."""
    out = {}
    for d in datastores:
        for n in json.loads(d.backing or "{}").get("naa") or []:
            out[(d.vcenter_key, lun_key(n))] = {"name": d.name, "hosts": d.host_count, "vms": d.vm_count}
    return out


def problems(vcenter_key: str, reading: Optional[Dict[str, Any]], used: Dict[Tuple[str, str], Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """Confirmed problems of one host by kind, the worst kind and LUN first: LOST = a datastore's LUN with no path or a single one left,
    DEGRADED = some paths dead, SINGLE = one path and never more seen (shared datastores only: a boot LUN often has one),
    UNUSED = every path dead and no datastore on it (removed from the array without a detach, or an RDM)."""
    out: Dict[str, List[Dict[str, Any]]] = {kind: [] for kind in LEVEL}
    for key, x in ((reading or {}).get("luns") or {}).items():
        if not confirmed(x.get("since"), reading["at"]):
            continue
        ds = used.get((vcenter_key, key))
        if x["dead"]:
            kind = DEGRADED if not confirmed(x.get("low"), reading["at"]) else LOST if ds else DEGRADED if x["up"] else UNUSED
        elif x["up"] == 1 and ds and ds["hosts"] >= 2:
            kind = SINGLE
        else:
            continue
        out[kind].append({"kind": kind, "level": LEVEL[kind], "lun": key, "up": x["up"], "total": x["total"],
                          "datastore": ds and ds["name"], "vms": ds and ds["vms"]})
    for rows in out.values():
        rows.sort(key=lambda r: (r["up"], r["datastore"] or "~", r["lun"]))
    return {kind: rows for kind, rows in out.items() if rows}


def lun_text(r: Dict[str, Any]) -> str:
    """'1/4 đường · datastore DS-01 (12 VM)'."""
    return f"{r['up']}/{r['total']} đường" + (f" · datastore {r['datastore']} ({r['vms']} VM)" if r.get("datastore") else " · không có datastore")
