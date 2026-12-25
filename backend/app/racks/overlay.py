"""Sơ đồ phòng (DX-4): per-rack counts for the overlay lenses Tuổi / Bảo hành / Sự cố / Owner. One source of numbers: age and
warranty come from `dc_assets.evaluate` (the Thiết bị page), incidents and owners from the CI graph (`impact.reach_grouped`),
read from the DB only. A rack is a label on the roots (what its devices record), so a VM fed from two racks counts in both."""
import datetime as dt
from collections import defaultdict
from typing import Any, Dict, List, Set, Tuple

from sqlalchemy.orm import Session

from ..cmdb.impact import reach_grouped
from ..cmdb.models import Ci, CiLink
from ..cmdb.registry import chunks
from ..dc_assets import age_text, evaluate, extended_until, opex_links
from ..events.service import open_on
from ..models import DcAsset
from ..owners.service import systems_of_vms
from ..shared.levels import worst
from . import service
from .models import DcRack

ROOT_KIND = {"physical_server": "server", "storage_array": "storage"}     # what a device records → how its rack reaches the VMs
INCIDENT_TYPES = ("dc_asset", "physical_server", "storage_array", "hypervisor_host")
TOP_SYSTEMS = 3
MAX_NODES = 20000            # one walk carries every rack of the site (host + volumes + datastores + VMs), not one CI as `impact.reach`


def _empty_age() -> Dict[str, Any]:
    return {"level": None, "maxMonths": None, "maxAgeText": "—", "over": 0, "noDate": 0, "n": 0}


def _empty_warranty() -> Dict[str, Any]:
    return {"level": "ok", "expired": 0, "none": 0, "planned": 0, "active": 0, "n": 0}


def _devices(db: Session, rack_ids: List[int]) -> Tuple[List[DcAsset], Dict[str, int]]:
    """Live devices placed in the racks + {asset key: rack id} of them and of their live components (parent_id)."""
    devs = db.query(DcAsset).filter(DcAsset.rack_id.in_(rack_ids), DcAsset.removed.is_(False)).all()
    rack_of = {a.id: a.rack_id for a in devs}
    key_rack = {a.asset_key: a.rack_id for a in devs}
    for part in chunks(list(rack_of)):
        # a component placed in a rack of its own is a device there (dc_assets.is_component), not part of the parent's rack
        key_rack.update({k: rack_of[p] for k, p in db.query(DcAsset.asset_key, DcAsset.parent_id).filter(
            DcAsset.parent_id.in_(part), DcAsset.rack_id.is_(None), DcAsset.removed.is_(False))})
    return devs, key_rack


def _roots(db: Session, key_rack: Dict[str, int]) -> Tuple[Dict[int, Set[Tuple[int, str]]], Dict[int, Set[int]]]:
    """({root CI: {(rack, kind)}}, {rack: dc_asset CI ids}) — the CIs each rack's devices (and their components) record."""
    dc_rack: Dict[int, int] = {}
    for part in chunks(list(key_rack)):
        dc_rack.update({i: key_rack[k] for i, k in db.query(Ci.id, Ci.source_key).filter(Ci.type == "dc_asset", Ci.source_key.in_(part))})
    roots: Dict[int, Set[Tuple[int, str]]] = defaultdict(set)
    for part in chunks(list(dc_rack)):
        found = db.query(CiLink.from_ci, Ci.id, Ci.type).join(Ci, Ci.id == CiLink.to_ci).filter(
            CiLink.relation == "records", CiLink.from_ci.in_(part), Ci.status == "active", Ci.type.in_(list(ROOT_KIND)))
        for f, to, type_ in found:
            roots[to].add((dc_rack[f], ROOT_KIND[type_]))
    dc_ids: Dict[int, Set[int]] = defaultdict(set)
    for ci, rack in dc_rack.items():
        dc_ids[rack].add(ci)
    return roots, dc_ids


def _age_warranty(db: Session, devs: List[DcAsset], today: dt.date, limit: int, warn: int) -> Dict[int, Dict[str, Dict[str, Any]]]:
    links = opex_links(db, (a.serial_key for a in devs))
    age: Dict[int, Dict[str, Any]] = defaultdict(_empty_age)
    war: Dict[int, Dict[str, Any]] = defaultdict(_empty_warranty)
    for a in devs:
        ev = evaluate(a, links.get(a.serial_key or "", []), today, limit, warn)
        g, months = age[a.rack_id], ev["months"]
        g["n"] += 1
        if not ev["noData"]:                        # no start date: no verdict (as the Thiết bị page), level stays None if all are so
            g["level"] = worst(g["level"] or "ok", ev["level"])
        g["over"] += months is not None and months >= limit
        g["noDate"] += months is None
        if months is not None and (g["maxMonths"] is None or months > g["maxMonths"]):
            g["maxMonths"], g["maxAgeText"] = months, age_text(months)
        if a.decision == "nocover" and extended_until(a, today) is not None:        # kept on purpose without a warranty
            continue
        w, state = war[a.rack_id], ev["hw"]["state"]
        w["n"] += 1
        w[state] += 1
        if state != "active":
            w["level"] = worst(w["level"], ev["level"])
    for w in war.values():
        if w["none"] and w["level"] == "ok":        # no contract matched is unknown, not covered
            w["level"] = None
    return {"age": age, "warranty": war}


def _incidents(db: Session, reached: Dict[int, Dict[Any, bool]], types: Dict[int, str], dc_ids: Dict[int, Set[int]],
               rack_ids: List[int]) -> Dict[int, Dict[str, Any]]:
    """Open incidents + open events not already in one of them, per rack, from one `open_on` over every rack's CIs."""
    on: Dict[int, Set[int]] = defaultdict(set)                  # CI → racks that carry it
    for ci, labs in reached.items():
        if types.get(ci) in INCIDENT_TYPES:
            on[ci] |= {rack for rack, _ in labs}
    for rack, ids in dc_ids.items():
        for ci in ids:
            on[ci].add(rack)
    found = open_on(db, list(on))
    incs: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    for r in found["incidents"]:
        for rack in on.get(r["ciId"], set()) | on.get(r["rootCiId"], set()):
            incs[rack].append(r)
    evs: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    for r in found["events"]:
        for rack in on.get(r["ciId"], set()):
            evs[rack].append(r)
    out = {}
    for rack in rack_ids:
        shown = {r["id"] for r in incs[rack]}
        rest = [r for r in evs[rack] if r["incidentId"] not in shown]
        levels = [r["level"] for r in incs[rack] + rest]
        out[rack] = {"level": worst(*levels) if levels else None, "count": len(levels), "incidents": len(incs[rack]), "events": len(rest)}
    return out


def _owners(db: Session, reached: Dict[int, Dict[Any, bool]], types: Dict[int, str], rack_ids: List[int]) -> Dict[int, Dict[str, Any]]:
    vm_ids = [ci for ci in reached if types.get(ci) == "vm"]
    of_vm = systems_of_vms(db, vm_ids)
    systems = {s["id"]: s for s in of_vm.values()}
    member = {vm: s["id"] for vm, s in of_vm.items()}
    vms: Dict[int, Set[int]] = defaultdict(set)
    via: Dict[int, Dict[int, Dict[str, bool]]] = defaultdict(lambda: defaultdict(dict))     # rack → system → {kind: weak}
    for vm in vm_ids:
        for (rack, kind), weak in reached[vm].items():
            vms[rack].add(vm)
            if vm in member:
                ways = via[rack][member[vm]]
                ways[kind] = weak and ways.get(kind, True)
    out = {}
    for rack in rack_ids:
        rows = via[rack]
        ranked = sorted(rows, key=lambda sid: ("server" not in rows[sid], systems[sid]["criticality"], systems[sid]["name"].lower()))
        out[rack] = {"systemsServer": sum("server" in w for w in rows.values()), "systemsStorage": sum("storage" in w for w in rows.values()),
                     "systems": len(rows),
                     "top": [{k: systems[s][k] for k in ("code", "name", "criticality", "criticalityLabel")} for s in ranked[:TOP_SYSTEMS]],
                     "vms": len(vms[rack]), "weakSystems": sum(all(w.values()) for w in rows.values())}
    return out


def build(db: Session, today: dt.date, site: Any, limit: int, warn: int) -> Dict[str, Any]:
    """site: None = every rack | "none" = racks without a site | site id (as `service.parse_site`). Keys of "racks" are rack ids."""
    q = db.query(DcRack.id)
    if site is not None:
        q = q.filter(service._in_site(DcRack.site_id, None if site == "none" else site))
    rack_ids = [i for (i,) in q.order_by(DcRack.id)]
    devs, key_rack = _devices(db, rack_ids) if rack_ids else ([], {})
    roots, dc_ids = _roots(db, key_rack)
    # protected_by (VM → backup) leads to no rack-level fact and would only eat the node budget
    reached, truncated = reach_grouped(db, roots, skip=("protected_by",), max_nodes=MAX_NODES) if roots else ({}, False)
    types: Dict[int, str] = {}
    for part in chunks(list(reached)):
        types.update({i: t for i, t in db.query(Ci.id, Ci.type).filter(Ci.id.in_(part), Ci.status == "active")})
    reached = {ci: labs for ci, labs in reached.items() if ci in types}          # retired CIs were walked through, they count for nothing
    aw = _age_warranty(db, devs, today, limit, warn)
    inc, own = _incidents(db, reached, types, dc_ids, rack_ids), _owners(db, reached, types, rack_ids)
    racks = {r: {"age": aw["age"].get(r) or _empty_age(), "warranty": aw["warranty"].get(r) or _empty_warranty(), "incidents": inc[r], "owner": own[r]}
             for r in rack_ids}
    return {"racks": racks, "truncated": truncated, "today": today.isoformat()}
