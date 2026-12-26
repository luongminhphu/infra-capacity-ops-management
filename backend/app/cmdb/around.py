"""What surrounds one CI, for the relation map of "Tra IP" (GET /api/ci/{id}/around): the systems and owners it serves, its VMs,
the hardware chain (host → physical server → DC asset and rack), the storage chain (datastore → volume → array), its backup
clients and its network. Any CI type may be the centre, so every node of the map can be opened the same way.

The VMs of the centre come first, everything else hangs on them. Explicit relations only, one batched query per relation."""
from collections import Counter
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from sqlalchemy.orm import Session

from ..access import can
from ..models import User
from ..shared.levels import LEVEL_RANK
from . import query as cq
from .impact import _decorate
from .models import Ci, CiLink
from .registry import chunks

MAX_SHOWN = 200                 # nodes / chains per branch in the answer; the totals are always complete
FACTS = ("vcenterKey", "cluster", "vendor", "model", "dsType", "kind", "array", "powerOn", "brand", "location")

Chain = Tuple[int, ...]


class _Walk:
    """Loads links and keeps every active CI met on the way (`nodes`)."""

    def __init__(self, db: Session, centre: Ci, hidden: Set[str]):
        self.db, self.hidden = db, hidden
        self.nodes: Dict[int, Any] = {centre.id: centre}
        self.weak: Set[Tuple[int, int]] = set()      # links matched by name
        self.loose: Set[int] = set()                 # CIs first met through such links only

    def step(self, relation: str, ids: Iterable[int], up: bool, types: Tuple[str, ...]) -> List[Tuple[int, int]]:
        """(known id, other id) over `relation`: up = from the known CI to what it stands on, else to what stands on it."""
        types = tuple(t for t in types if t not in self.hidden)
        known, other = (CiLink.from_ci, CiLink.to_ci) if up else (CiLink.to_ci, CiLink.from_ci)
        out, new, strong = [], set(), set()
        for part in chunks(sorted(set(ids))) if types else ():
            for k, conf, c in (self.db.query(known, CiLink.confidence, Ci).join(Ci, Ci.id == other)
                               .filter(CiLink.relation == relation, known.in_(part), Ci.status == "active", Ci.type.in_(types))):
                if c.id not in self.nodes:
                    new.add(c.id)
                self.nodes[c.id] = c
                if conf == "weak":
                    self.weak.add((k, c.id))
                else:
                    strong.add(c.id)
                out.append((k, c.id))
        self.loose |= new - strong
        return out

    def weak_ids(self, chain: Chain) -> List[int]:
        """Nodes of a chain matched by name: to the one before it, the first to whatever led here."""
        return [x for p, x in zip((None,) + chain, chain) if (x in self.loose if p is None else (p, x) in self.weak or (x, p) in self.weak)]


def _index(pairs: List[Tuple[int, int]]) -> Dict[int, List[int]]:
    out: Dict[int, List[int]] = {}
    for a, b in pairs:
        out.setdefault(a, []).append(b)
    return out


def _chains(roots: Iterable[int], *steps: Dict[int, List[int]]) -> List[Chain]:
    """Every way from a root through the steps; a chain stops where a step has nothing."""
    out: List[Chain] = [(r,) for r in roots]
    for n, step in enumerate(steps, 1):
        out = [c + (x,) for c in out if len(c) == n for x in step.get(c[-1], ())] + [c for c in out if len(c) < n or not step.get(c[-1])]
    return out


def around(db: Session, user: User, ci_id: int) -> Dict[str, Any]:
    from ..correlation.service import ci_network
    hidden = cq.hidden_types(db, user)
    c = cq.visible_ci(db, user, ci_id, hidden)
    w = _Walk(db, c, hidden)
    targets = lambda pairs: list(dict.fromkeys(b for _a, b in pairs))      # noqa: E731

    # 1. the VMs of the centre, and the part of the hardware / storage chain that is fixed by it
    hosts: Optional[List[int]] = None
    stores: Optional[List[int]] = None
    vols: Optional[List[int]] = None
    vms: List[int] = []
    kind, root = c.type, [c.id] if c.status == "active" else []      # a retired CI keeps old links: nothing current hangs on them
    if kind == "dc_asset":                       # stands for the server or the array it records
        root = targets(w.step("records", root, True, ("physical_server", "storage_array")))
        kind = w.nodes[root[0]].type if root else ""
    if kind == "vm":
        vms = root
    elif kind == "backup_client":
        vms = targets(w.step("protected_by", root, False, ("vm",)))
    elif kind in ("hypervisor_host", "cluster", "physical_server"):
        hosts = root if kind == "hypervisor_host" else targets(w.step("member_of" if kind == "cluster" else "runs_on", root, False, ("hypervisor_host",)))
        vms = targets(w.step("hosted_on", hosts, False, ("vm",)))
    elif kind in ("datastore", "storage_volume", "storage_array"):
        if kind == "datastore":
            stores = root
        else:
            vols = targets(w.step("on", root, False, ("storage_volume",)))
            vols = root + vols if kind == "storage_volume" else vols      # a FlexVol and the LUNs inside it
            stores = targets(w.step("backed_by", vols, False, ("datastore",)))
        vms = targets(w.step("stored_on", stores, False, ("vm",)))

    # 2. what those VMs stand on
    hosted, stored = w.step("hosted_on", vms, True, ("hypervisor_host",)), w.step("stored_on", vms, True, ("datastore",))
    per_host, per_store = Counter(h for _v, h in hosted), Counter(d for _v, d in stored)
    hosts = hosts if hosts is not None else targets(hosted)
    stores = stores if stores is not None else targets(stored)
    runs = w.step("runs_on", hosts, True, ("physical_server",))
    servers = targets(runs) + (root if kind == "physical_server" else [])
    fixed = None if vols is None else set(vols)
    backed = [(d, v) for d, v in w.step("backed_by", stores, True, ("storage_volume",)) if fixed is None or v in fixed]
    on = w.step("on", targets(backed) + (vols or []), True, ("storage_array",))
    arrays = root if kind == "storage_array" else []
    recs = w.step("records", servers + arrays, False, ("dc_asset",))
    clients = w.step("protected_by", vms, True, ("backup_client",)) if kind != "backup_client" else []
    clusters = targets(w.step("member_of", hosts, True, ("cluster",))) if kind in ("hypervisor_host", "physical_server") else []

    hardware = _chains(hosts, _index(runs), _index(recs)) if hosts else _chains(servers, _index(recs))
    hardware += _chains(arrays, _index(recs))
    linked = {v for _d, v in backed}
    storage = _chains(stores, _index(backed), _index(on)) + _chains([v for v in vols or [] if v not in linked], _index(on))

    nodes = {i: {"id": i, "type": n.type, "name": n.name, **{k: v for k, v in cq.parse_attrs(n.attrs).items() if k in FACTS and v not in (None, "")}}
             for i, n in w.nodes.items()}
    for n in nodes.values():
        n.setdefault("vcenterKey", "")
    vc = {i: n["vcenterKey"] for i, n in nodes.items()}
    _decorate(db, user, list(nodes.values()))
    for i, n in nodes.items():
        n["vcenterKey"] = vc[i]                  # _decorate takes it from the VMs
    _racks(db, w, nodes)

    rank = lambda i: LEVEL_RANK.get(nodes[i]["state"], 9)      # noqa: E731
    def branch(chains: Iterable[Chain], count: Optional[Counter] = None) -> Dict[str, Any]:
        """Chains without the centre itself, worst first."""
        cut = list(dict.fromkeys(tuple(i for i in ch if i != c.id) for ch in chains))
        cut = sorted((ch for ch in cut if ch), key=lambda ch: (min(map(rank, ch)), -(count[ch[0]] if count else 0), nodes[ch[0]]["name"].lower()))
        return {"total": len(cut), "paths": [{"ids": list(ch), "weak": w.weak_ids(ch),
                                              **({"vms": count[ch[0]]} if count and ch[0] in count else {})} for ch in cut[:MAX_SHOWN]]}

    many = c.type != "vm"
    out = {"ci": {**nodes[c.id], "status": c.status},
           "systems": _systems(db, vms) if can(user, "owners") else None,
           "vms": branch((v,) for v in vms) if many else None,
           "clusters": branch((x,) for x in clusters),
           "hardware": branch(hardware, per_host if many else None),
           "storage": branch(storage, per_store if many else None),
           "backup": branch((x,) for _v, x in clients) if "backup_client" not in hidden else None,
           "network": ci_network(db, user, c.id) if can(user, "inventory") else None}
    used = {c.id} | {i for b in ("vms", "clusters", "hardware", "storage", "backup") if out[b] for p in out[b]["paths"] for i in p["ids"]}
    out["nodes"] = {i: nodes[i] for i in used}
    return out


def _systems(db: Session, vms: List[int]) -> Dict[str, Any]:
    """Systems of the VMs with their owner, most critical first, and how many VMs no system claims. A retired system still counts:
    the VM card shows it too."""
    from ..owners.models import System, SystemMember
    from ..owners.service import out as system_out
    found: Dict[int, Any] = {}
    n: Counter = Counter()
    for part in chunks(vms):
        for s in db.query(System).join(SystemMember, SystemMember.system_id == System.id).filter(SystemMember.ci_id.in_(part)).with_entities(System, SystemMember.ci_id):
            found[s[0].id] = s[0]
            n[s[0].id] += 1
    keep = ("id", "code", "name", "ownerEmail", "ownerName", "deputyEmail", "criticality", "criticalityLabel")
    items = [{**{k: v for k, v in system_out(s).items() if k in keep}, "vms": n[i]} for i, s in found.items()]
    items.sort(key=lambda s: (s["criticality"], -s["vms"], s["code"]))
    return {"items": items[:MAX_SHOWN], "total": len(items), "unassigned": len(vms) - sum(n.values()), "vms": len(vms)}


def _racks(db: Session, w: _Walk, nodes: Dict[int, Dict[str, Any]]) -> None:
    """`rack` = "A01 · U12–13" on the DC asset nodes that are placed."""
    from ..models import DcAsset
    from ..racks.models import DcRack
    from ..racks.text import u_text
    keys = {n.source_key: i for i, n in w.nodes.items() if n.type == "dc_asset"}
    for part in chunks(list(keys)):
        for key, u, height, rack in (db.query(DcAsset.asset_key, DcAsset.u_start, DcAsset.u_height, DcRack.name)
                                     .join(DcRack, DcRack.id == DcAsset.rack_id).filter(DcAsset.asset_key.in_(part))):
            nodes[keys[key]]["rack"] = f"{rack} · {u_text({'uStart': u, 'uHeight': height})}"
