"""Impact analysis on the CI graph (ICO v2 G1c): what depends on a CI (downstream) and what it depends on (upstream).

Dependency direction per relation: for "A hosted_on B" a failure of B hits A (A is downstream of B); for
"A protected_by B" (VM → backup client) the client loses its source when the VM fails (B downstream of A).
"records" / "covers" (DC asset, Opex) are documentation, not dependencies, and are not walked.

  physical_server → hypervisor_host → vm → backup_client;   storage_array → storage_volume → datastore → vm
  cluster → hypervisor_host (member_of)

Breadth-first, one query per level (chunked IN lists), cycle-safe (a node is visited once), at most MAX_NODES nodes.
"""
import json
from collections import defaultdict
from typing import Any, Dict, Hashable, Iterable, List, Optional, Set, Tuple

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from .models import Ci, CiLink

DEPENDS_ON_TARGET = ("hosted_on", "member_of", "runs_on", "stored_on", "backed_by", "on")   # from_ci depends on to_ci
DEPENDS_ON_SOURCE = ("protected_by",)                                                    # to_ci depends on from_ci
MAX_DEPTH = 4
MAX_NODES = 5000
MAX_ITEMS = 300
CHUNK = 500


def _edges(db: Session, frontier: List[int], down: bool, skip: Iterable[str] = ()) -> List[Tuple[int, int, str]]:
    """(from node, to node, confidence) one level further, in the walking direction; `skip` = relations left out."""
    skip = list(skip)
    out = []
    for i in range(0, len(frontier), CHUNK):
        part = frontier[i:i + CHUNK]
        if down:      # who depends on the frontier
            cond = or_(and_(CiLink.to_ci.in_(part), CiLink.relation.in_(DEPENDS_ON_TARGET)),
                       and_(CiLink.from_ci.in_(part), CiLink.relation.in_(DEPENDS_ON_SOURCE)))
        else:         # what the frontier depends on
            cond = or_(and_(CiLink.from_ci.in_(part), CiLink.relation.in_(DEPENDS_ON_TARGET)),
                       and_(CiLink.to_ci.in_(part), CiLink.relation.in_(DEPENDS_ON_SOURCE)))
        q = db.query(CiLink.from_ci, CiLink.to_ci, CiLink.relation, CiLink.confidence).filter(cond)
        for f, t, rel, conf in (q.filter(CiLink.relation.notin_(skip)) if skip else q):
            target_side = rel in DEPENDS_ON_TARGET
            src, dst = ((t, f) if target_side else (f, t)) if down else ((f, t) if target_side else (t, f))
            out.append((src, dst, conf))
    return out


class DependencyGraph:
    """Every dependency link in memory (one query), for callers that walk from many nodes: up[ci] = what it depends on, down[ci] =
    what depends on it, each {neighbour: weak}. A strong and a weak link between the same two CIs count as strong.
    `links` = filter of the links to walk (cmdb.models.primary_links / settled_datastores)."""

    def __init__(self, db: Session, links):
        self.up: Dict[int, Dict[int, bool]] = defaultdict(dict)
        self.down: Dict[int, Dict[int, bool]] = defaultdict(dict)
        for f, t, rel, conf in (db.query(CiLink.from_ci, CiLink.to_ci, CiLink.relation, CiLink.confidence)
                                .filter(CiLink.relation.in_(DEPENDS_ON_TARGET + DEPENDS_ON_SOURCE), links)):
            dep, on = (f, t) if rel in DEPENDS_ON_TARGET else (t, f)
            self.up[dep][on] = self.down[on][dep] = conf == "weak" and self.up[dep].get(on, True)

    @staticmethod
    def reach(ci_id: int, side: Dict[int, Dict[int, bool]], strong: bool = False) -> Dict[int, bool]:
        """{ci: reached through a weak link}, at most MAX_DEPTH levels, without the start; `strong` walks strong links only."""
        seen: Dict[int, bool] = {ci_id: False}
        frontier = [ci_id]
        for _ in range(MAX_DEPTH):
            nxt = []
            for c in frontier:
                for n, weak in side.get(c, {}).items():
                    if n not in seen and not (strong and weak):
                        seen[n] = seen[c] or weak
                        nxt.append(n)
            frontier = nxt
        seen.pop(ci_id)
        return seen


def reach(db: Session, ci_ids: Iterable[int], direction: str = "down", depth: int = MAX_DEPTH
          ) -> Tuple[Dict[int, Tuple[int, bool]], bool]:
    """Breadth-first closure from one or more roots: ({ci: (level, weak)} without the roots, truncated)."""
    down = direction != "up"
    depth = max(1, min(int(depth), MAX_DEPTH))
    roots = list(dict.fromkeys(ci_ids))
    seen: Dict[int, Tuple[int, bool]] = {i: (0, False) for i in roots}
    frontier, truncated = roots, False
    for level in range(1, depth + 1):
        if not frontier:
            break
        nxt = []
        for src, dst, conf in sorted(_edges(db, frontier, down)):
            if dst in seen or src not in seen:
                continue
            if len(seen) >= MAX_NODES + len(roots):
                truncated = True
                break
            seen[dst] = (level, seen[src][1] or conf == "weak")
            nxt.append(dst)
        frontier = [] if truncated else nxt
    return {i: v for i, v in seen.items() if i not in roots}, truncated


def reach_grouped(db: Session, roots: Dict[int, Set[Hashable]], depth: int = MAX_DEPTH, skip: Iterable[str] = (),
                  max_nodes: int = MAX_NODES) -> Tuple[Dict[int, Dict[Hashable, bool]], bool]:
    """Downstream closure that carries a set of labels from each root: ({ci: {label: weak}} roots included, truncated).
    A node reached from two labelled roots keeps both (a plain `reach` visits a node once and would drop one); weak = every
    path for that label has a weak link. One `_edges` query per level, only for the nodes whose labels changed."""
    depth = max(1, min(int(depth), MAX_DEPTH))
    labels: Dict[int, Dict[Hashable, bool]] = {ci: {lb: False for lb in lbs} for ci, lbs in roots.items()}
    frontier, truncated = list(labels), False
    for _ in range(depth):
        if not frontier or truncated:
            break
        snap = {n: dict(labels[n]) for n in frontier}       # labels as the level started: a node may also be a target in this level
        changed: Set[int] = set()
        for src, dst, conf in sorted(_edges(db, frontier, True, skip)):
            if dst not in labels:
                if len(labels) >= max_nodes + len(roots):
                    truncated = True
                    break
                labels[dst] = {}
            for lb, weak in snap[src].items():
                w = weak or conf == "weak"
                if lb not in labels[dst] or (labels[dst][lb] and not w):
                    labels[dst][lb] = w
                    changed.add(dst)
        frontier = sorted(changed)
    return labels, truncated


def walk(db: Session, ci_id: int, direction: str = "down", depth: int = MAX_DEPTH,
         hidden: Optional[Set[str]] = None, user=None) -> Dict[str, Any]:
    """{"direction", "depth", "total", "counts": {type: n}, "weak": n reached only through a weak link,
    "items": [{id, type, name, status, level, weak}] (first MAX_ITEMS by level), "truncated"}. Retired CIs and
    `hidden` types are left out of the result (they are still walked through: a hidden type is never a parent)."""
    down = direction != "up"
    depth = max(1, min(int(depth), MAX_DEPTH))
    seen, truncated = reach(db, [ci_id], direction, depth)
    ids = list(seen)
    rows: List[Ci] = []
    for i in range(0, len(ids), CHUNK):
        rows += db.query(Ci.id, Ci.type, Ci.name, Ci.status, Ci.attrs).filter(Ci.id.in_(ids[i:i + CHUNK])).all()
    hidden = hidden or set()
    items = [{"id": r.id, "type": r.type, "name": r.name, "status": r.status, "level": seen[r.id][0], "weak": seen[r.id][1],
              **({"vcenterKey": (json.loads(r.attrs or "{}").get("vcenterKey") or "")} if r.type == "vm" else {})}
             for r in rows if r.status == "active" and r.type not in hidden]
    items.sort(key=lambda x: (x["level"], x["type"], x["name"], x["id"]))
    counts: Dict[str, int] = {}
    for it in items:
        counts[it["type"]] = counts.get(it["type"], 0) + 1
    shown = items[:MAX_ITEMS]
    _decorate(db, user, shown)
    return {"direction": "down" if down else "up", "depth": depth, "total": len(items), "counts": counts,
            "weak": sum(1 for it in items if it["weak"]), "items": shown, "edges": _links(db, {ci_id} | {it["id"] for it in shown}),
            "truncated": truncated or len(items) > MAX_ITEMS}


def _links(db: Session, ids: Set[int]) -> List[Dict[str, Any]]:
    """Dependency links between the CIs of the result (root included): one query, ≤ MAX_ITEMS + 1 ids."""
    q = db.query(CiLink.from_ci, CiLink.to_ci, CiLink.relation, CiLink.confidence).filter(
        CiLink.from_ci.in_(ids), CiLink.to_ci.in_(ids), CiLink.relation.in_(DEPENDS_ON_TARGET + DEPENDS_ON_SOURCE))
    return [{"source": f, "target": t, "kind": rel, "weak": conf == "weak"} for f, t, rel, conf in q.order_by(CiLink.id)]


def _decorate(db: Session, user, items: List[Dict[str, Any]]) -> None:
    """VM ip (rule 9) and `state` = worst open event level of each CI that `user` may see (ok when none), both batched."""
    from .. import vm_ip
    from ..events.models import OpsEventOpen
    from ..events.service import _hidden_sources
    from ..shared.levels import worst
    if not items:
        return
    vms = [it for it in items if it["type"] == "vm"]
    if vms:
        idx = vm_ip.index(db)
        for it in vms:
            it["ip"] = vm_ip.ip_of(idx, it["name"], it.pop("vcenterKey", None))
    hidden = _hidden_sources(db, user)
    lv: Dict[int, List[str]] = {}
    for cid, level, src in db.query(OpsEventOpen.ci_id, OpsEventOpen.level, OpsEventOpen.source).filter(
            OpsEventOpen.ci_id.in_([it["id"] for it in items])):
        if src not in hidden:
            lv.setdefault(cid, []).append(level)
    for it in items:
        it["state"] = worst(*lv[it["id"]]) if it["id"] in lv else "ok"
