"""Impact analysis on the CI graph (ICO v2 G1c): what depends on a CI (downstream) and what it depends on (upstream).

Dependency direction per relation: for "A hosted_on B" a failure of B hits A (A is downstream of B); for
"A protected_by B" (VM → backup client) the client loses its source when the VM fails (B downstream of A).
"records" / "covers" (DC asset, Opex) are documentation, not dependencies, and are not walked.

  physical_server → hypervisor_host → vm → backup_client;   storage_array → storage_volume → datastore → vm
  cluster → hypervisor_host (member_of)

Breadth-first, one query per level (chunked IN lists), cycle-safe (a node is visited once), at most MAX_NODES nodes.
"""
import json
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from .models import Ci, CiLink

DEPENDS_ON_TARGET = ("hosted_on", "member_of", "runs_on", "stored_on", "backed_by", "on")   # from_ci depends on to_ci
DEPENDS_ON_SOURCE = ("protected_by",)                                                    # to_ci depends on from_ci
MAX_DEPTH = 4
MAX_NODES = 5000
MAX_ITEMS = 300
CHUNK = 500


def _edges(db: Session, frontier: List[int], down: bool) -> List[Tuple[int, int, str]]:
    """(from node, to node, confidence) one level further, in the walking direction."""
    out = []
    for i in range(0, len(frontier), CHUNK):
        part = frontier[i:i + CHUNK]
        if down:      # who depends on the frontier
            cond = or_(and_(CiLink.to_ci.in_(part), CiLink.relation.in_(DEPENDS_ON_TARGET)),
                       and_(CiLink.from_ci.in_(part), CiLink.relation.in_(DEPENDS_ON_SOURCE)))
        else:         # what the frontier depends on
            cond = or_(and_(CiLink.from_ci.in_(part), CiLink.relation.in_(DEPENDS_ON_TARGET)),
                       and_(CiLink.to_ci.in_(part), CiLink.relation.in_(DEPENDS_ON_SOURCE)))
        for f, t, rel, conf in db.query(CiLink.from_ci, CiLink.to_ci, CiLink.relation, CiLink.confidence).filter(cond):
            target_side = rel in DEPENDS_ON_TARGET
            src, dst = ((t, f) if target_side else (f, t)) if down else ((f, t) if target_side else (t, f))
            out.append((src, dst, conf))
    return out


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


def walk(db: Session, ci_id: int, direction: str = "down", depth: int = MAX_DEPTH,
         hidden: Optional[Set[str]] = None) -> Dict[str, Any]:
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
    _decorate(db, shown)
    return {"direction": "down" if down else "up", "depth": depth, "total": len(items), "counts": counts,
            "weak": sum(1 for it in items if it["weak"]), "items": shown, "edges": _links(db, {ci_id} | {it["id"] for it in shown}),
            "truncated": truncated or len(items) > MAX_ITEMS}


def _links(db: Session, ids: Set[int]) -> List[Dict[str, Any]]:
    """Dependency links between the CIs of the result (root included): one query, ≤ MAX_ITEMS + 1 ids."""
    q = db.query(CiLink.from_ci, CiLink.to_ci, CiLink.relation, CiLink.confidence).filter(
        CiLink.from_ci.in_(ids), CiLink.to_ci.in_(ids), CiLink.relation.in_(DEPENDS_ON_TARGET + DEPENDS_ON_SOURCE))
    return [{"source": f, "target": t, "kind": rel, "weak": conf == "weak"} for f, t, rel, conf in q.order_by(CiLink.id)]


def _decorate(db: Session, items: List[Dict[str, Any]]) -> None:
    """VM ip (rule 9) and `state` = worst open event level of each CI (ok when none), both batched."""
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
    hidden = _hidden_sources(db)
    lv: Dict[int, List[str]] = {}
    for cid, level, src in db.query(OpsEventOpen.ci_id, OpsEventOpen.level, OpsEventOpen.source).filter(
            OpsEventOpen.ci_id.in_([it["id"] for it in items])):
        if src not in hidden:
            lv.setdefault(cid, []).append(level)
    for it in items:
        it["state"] = worst(*lv[it["id"]]) if it["id"] in lv else "ok"
