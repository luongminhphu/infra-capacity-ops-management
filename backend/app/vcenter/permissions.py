"""vCenter roles + permissions (N4), read in the same session as the inventory. Read-only: properties `roleList` /
`privilegeList` / `currentSession` plus exactly two AuthorizationManager calls — RetrieveAllPermissions and
HasPrivilegeOnEntities (the ICO session's own effective rights). Never add / remove / update a role or a permission.

Shape (demo_generator.collect_permissions returns the same):
  {user, roles[{id, name, label, privileges[]}],
   permissions[{principal, group, roleId, propagate, entity{moid, type, name, path, isRoot}}],
   icoExtra[str] | None}      # rights outside System.* the ICO session holds on any checked entity; None = not checkable
"""
import logging
from typing import Any, Dict, List

from pyVmomi import vim

from .extras import _moid, _sa, retrieve_refs

logger = logging.getLogger(__name__)

BATCH = 100       # entities per HasPrivilegeOnEntities call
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


def _ico_extra(am, session, refs: List[Any], priv_ids: List[str]):
    """Sorted names of the non-System.* rights the session is granted on the entities; None when it cannot be checked."""
    if not priv_ids or not refs:
        return []
    try:
        granted = set()
        for i in range(0, len(refs), BATCH):
            for ep in am.HasPrivilegeOnEntities(entity=refs[i:i + BATCH], sessionId=session.key, privId=priv_ids) or []:
                granted.update(a.privId for a in (ep.privAvailability or []) if a.isGranted)
        return sorted(granted)
    except Exception:  # noqa: BLE001 — the roles / permissions are still worth keeping
        logger.warning("Could not check the effective privileges of the ICO session", exc_info=True)
        return None


def read(content) -> Dict[str, Any]:
    am = content.authorizationManager
    session = content.sessionManager.currentSession
    root = content.rootFolder
    roles = [{"id": r.roleId, "name": r.name, "label": _sa(r, "info", "label"), "privileges": list(r.privilege or [])}
             for r in am.roleList or []]
    perms = list(am.RetrieveAllPermissions() or [])
    refs = {_moid(root): root}
    for p in perms:
        refs.setdefault(_moid(p.entity), p.entity)
    info = _paths(content, refs, _moid(root))
    permissions = [{"principal": p.principal, "group": bool(p.group), "roleId": p.roleId, "propagate": bool(p.propagate),
                    "entity": {"moid": _moid(p.entity), "type": _type(p.entity), "name": info[_moid(p.entity)]["name"],
                               "path": info[_moid(p.entity)]["path"], "isRoot": _moid(p.entity) == _moid(root)}}
                   for p in perms]
    priv_ids = [x.privId for x in (am.privilegeList or []) if not x.privId.startswith("System.")]
    return {"user": session.userName, "roles": roles, "permissions": permissions,
            "icoExtra": _ico_extra(am, session, list(refs.values()), priv_ids)}
