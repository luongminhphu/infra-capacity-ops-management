"""vCenter roles + permissions (N4), read in the same session as the inventory. Read-only: properties `roleList` /
`privilegeList` / `currentSession` plus exactly two AuthorizationManager calls — RetrieveAllPermissions and
HasPrivilegeOnEntities (the ICO session's own effective rights). Never add / remove / update a role or a permission.

Shape (demo_generator.collect_permissions returns the same):
  {user, roles[{id, name, label, privileges[]}],
   permissions[{principal, group, roleId, propagate, entity{moid, type, name, path, isRoot}}],
   icoExtra[str] | None,      # rights outside System.* the ICO session holds on the checked entities; None = not checkable
   icoNote str | None}        # why icoExtra is None
"""
import logging
import socket
import time
from typing import Any, Dict, List

from pyVmomi import vim

from .extras import _moid, _sa, retrieve_refs

logger = logging.getLogger(__name__)

BATCH = 100       # entities per HasPrivilegeOnEntities call
MAX_ENTITIES = 500  # entities (root excluded) checked for the ICO session's rights
CONTROL_PRIV = "System.View"  # positive control sent with the root
MAX_DEPTH = 10    # parent levels read when building a path


def _type(ref) -> str:
    return getattr(ref, "_wsdlName", None) or type(ref).__name__.rsplit(".", 1)[-1]


def _paths(content, refs: Dict[str, Any], root_moid: str) -> Dict[str, Dict[str, Any]]:
    """moid -> {name, path} for the refs, reading missing parents one level (one call) at a time."""
    props = retrieve_refs(content, list(refs.values()), vim.ManagedEntity, ["name", "parent"])
    for _ in range(MAX_DEPTH):
        missing = {}
        for p in props.values():
            par = p.get("parent")
            if par is not None and _moid(par) not in props:
                missing[_moid(par)] = par
        if not missing:
            break
        props.update(retrieve_refs(content, list(missing.values()), vim.ManagedEntity, ["name", "parent"]))
    out = {}
    for moid in refs:
        names, cur, seen = [], moid, set()
        while cur in props and cur not in seen and cur != root_moid:
            seen.add(cur)
            names.append(props[cur].get("name") or cur)
            cur = _moid(props[cur].get("parent"))
        out[moid] = {"name": (props.get(moid) or {}).get("name") or moid, "path": " / ".join(reversed(names))}
    return out


def _non_system(privs) -> List[str]:
    return [x for x in privs if not x.startswith("System.")]


def _has(am, session, refs: List[Any], priv_ids: List[str]) -> List[Any]:
    """HasPrivilegeOnEntities in batches; raises ValueError when fewer EntityPrivilege come back than entities sent."""
    out = []
    for i in range(0, len(refs), BATCH):
        chunk = refs[i:i + BATCH]
        got = list(am.HasPrivilegeOnEntities(entity=chunk, sessionId=session.key, privId=priv_ids) or [])
        if len(got) < len(chunk):
            raise ValueError("incomplete HasPrivilegeOnEntities answer")
        out.extend(got)
    return out


def _granted(eps) -> set:
    return {a.privId for ep in eps for a in (ep.privAvailability or []) if a.isGranted}


def _ico_extra(am, session, root, entities: List[Any], root_privs: List[str], entity_privs: List[str]):
    """(sorted non-System.* rights the session is granted, note). None when it cannot be checked (note says why)."""
    t0 = time.monotonic()
    if not root_privs:
        return None, "Không kiểm được quyền của tài khoản ICO"
    if len(entities) > MAX_ENTITIES:
        return None, f"Quá nhiều đối tượng có phân quyền để kiểm (> {MAX_ENTITIES})"
    try:
        eps = _has(am, session, [root], root_privs + [CONTROL_PRIV])
        granted = _granted(eps)
        if CONTROL_PRIV not in granted:   # positive control: a right every session has must come back granted
            return None, "Không kiểm được quyền của tài khoản ICO"
        granted.discard(CONTROL_PRIV)
        if entities and entity_privs:
            granted |= _granted(_has(am, session, entities, entity_privs))
        logger.info("Checked ICO session privileges: %d entities, %d privileges, %.1fs",
                    len(entities) + 1, len(root_privs), time.monotonic() - t0)
        return sorted(granted), None
    except (socket.timeout, TimeoutError, ConnectionError, OSError):
        raise
    except Exception:  # noqa: BLE001 — the roles / permissions are still worth keeping
        logger.warning("Could not check the effective privileges of the ICO session", exc_info=True)
        return None, "Không kiểm được quyền của tài khoản ICO"


def read(content) -> Dict[str, Any]:
    am = content.authorizationManager
    session = content.sessionManager.currentSession
    root = content.rootFolder
    roles = [{"id": r.roleId, "name": r.name, "label": _sa(r, "info", "label"), "privileges": list(r.privilege or [])}
             for r in am.roleList or []]
    perms = [p for p in (am.RetrieveAllPermissions() or []) if p.entity is not None]
    refs = {_moid(root): root}
    for p in perms:
        refs.setdefault(_moid(p.entity), p.entity)
    info = _paths(content, refs, _moid(root))
    permissions = [{"principal": p.principal, "group": bool(p.group), "roleId": p.roleId, "propagate": bool(p.propagate),
                    "entity": {"moid": _moid(p.entity), "type": _type(p.entity), "name": info[_moid(p.entity)]["name"],
                               "path": info[_moid(p.entity)]["path"], "isRoot": _moid(p.entity) == _moid(root)}}
                   for p in perms]
    root_privs = _non_system(x.privId for x in am.privilegeList or [])
    role_privs = {r["id"]: _non_system(r["privileges"]) for r in roles}
    entity_privs = sorted({q for p in perms for q in role_privs.get(p.roleId, [])})
    root_moid = _moid(root)
    cand = {m: r for m, r in refs.items() if m != root_moid
            and any(role_privs.get(p.roleId) for p in perms if _moid(p.entity) == m)}
    extra, note = _ico_extra(am, session, root, list(cand.values()), root_privs, entity_privs)
    return {"user": session.userName, "roles": roles, "permissions": permissions, "icoExtra": extra, "icoNote": note}
