import re
from pathlib import Path
import pytest
from types import SimpleNamespace as NS

from app.config import VCenterConfig
from app.vcenter import demo_generator, permissions


def ref(moid, typ):
    return NS(_moId=moid, _wsdlName=typ)


ROOT = ref("group-d1", "Folder")
DC = ref("datacenter-3", "Datacenter")
HOSTF = ref("group-h4", "Folder")
CL = ref("domain-c8", "ClusterComputeResource")


def eps(entity, granted):
    return [NS(entity=e, privAvailability=[NS(privId=q, isGranted=q in granted) for q in ids]) for e in entity] \
        if (ids := eps.ids) else []


def make_has(granted, seen=None, drop=0):
    def has(entity, sessionId, privId):
        if seen is not None:
            seen.append((len(entity), sessionId, list(privId)))
        eps.ids = privId
        return eps(entity, granted)[drop:]
    return has


def fake(monkeypatch, has_priv, perms=None, privs=None):
    props = {"group-d1": {"name": "Datacenters"}, "datacenter-3": {"name": "DC", "parent": ROOT},
             "group-h4": {"name": "host", "parent": DC}, "domain-c8": {"name": "Cl", "parent": HOSTF}}
    calls = []

    def retrieve(content, refs, t, paths):
        calls.append([r._moId for r in refs])
        return {r._moId: props[r._moId] for r in refs}
    monkeypatch.setattr(permissions, "retrieve_refs", retrieve)
    if perms is None:
        perms = [NS(principal="CORP\\a", group=False, roleId=1001, propagate=True, entity=CL),
                 NS(principal="CORP\\g", group=True, roleId=-2, propagate=False, entity=ROOT)]
    am = NS(roleList=[NS(roleId=-2, name="ReadOnly", info=NS(label="Read-only"), privilege=["System.View"]),
                      NS(roleId=1001, name="Op", info=NS(label="Op"), privilege=["System.View", "VirtualMachine.Interact.PowerOn"])],
            privilegeList=[NS(privId=x) for x in (privs if privs is not None else
                           ["System.View", "VirtualMachine.Interact.PowerOn", "Global.Settings"])],
            RetrieveAllPermissions=lambda: perms, HasPrivilegeOnEntities=has_priv)
    content = NS(authorizationManager=am, rootFolder=ROOT, sessionManager=NS(currentSession=NS(userName="ico", key="k")))
    return content, calls


def test_read_shape_paths_and_ico_extra(monkeypatch):
    seen = []
    content, calls = fake(monkeypatch, make_has({"System.View", "VirtualMachine.Interact.PowerOn"}, seen))
    out = permissions.read(content)
    assert out["user"] == "ico" and out["icoExtra"] == ["VirtualMachine.Interact.PowerOn"] and out["icoNote"] is None
    assert seen == [(1, "k", ["VirtualMachine.Interact.PowerOn", "Global.Settings", "System.View"]),
                    (1, "k", ["VirtualMachine.Interact.PowerOn"])]
    assert out["roles"][0] == {"id": -2, "name": "ReadOnly", "privileges": ["System.View"]}
    cl, root = out["permissions"]
    assert cl["entity"] == {"moid": "domain-c8", "type": "ClusterComputeResource", "path": "DC / host / Cl", "isRoot": False}
    assert root["entity"]["path"] == "" and root["entity"]["isRoot"] and root["group"] and not root["propagate"]
    assert len(calls) == 3      # entities, then the parent levels (host folder, DC)


def test_ico_extra_empty_only_when_checked(monkeypatch):
    content, _ = fake(monkeypatch, make_has({"System.View"}))
    out = permissions.read(content)
    assert out["icoExtra"] == [] and out["icoNote"] is None


def test_none_cases(monkeypatch):
    def boom(**kw):
        raise RuntimeError("denied")
    content, _ = fake(monkeypatch, boom)
    out = permissions.read(content)
    assert out["icoExtra"] is None and out["icoNote"] and len(out["permissions"]) == 2
    content, _ = fake(monkeypatch, make_has({"System.View"}), privs=["System.View"])          # no non-System privilege
    assert permissions.read(content)["icoExtra"] is None
    content, _ = fake(monkeypatch, make_has({"VirtualMachine.Interact.PowerOn"}))             # control not granted
    assert permissions.read(content)["icoExtra"] is None
    content, _ = fake(monkeypatch, make_has({"System.View"}, drop=1))                          # short answer
    assert permissions.read(content)["icoExtra"] is None


def test_timeout_is_reraised(monkeypatch):
    def slow(**kw):
        raise TimeoutError("t")
    content, _ = fake(monkeypatch, slow)
    with pytest.raises(TimeoutError):
        permissions.read(content)


def test_entity_cap_and_none_entity(monkeypatch):
    many = [ref(f"vm-{i}", "VirtualMachine") for i in range(permissions.MAX_ENTITIES + 1)]
    perms = [NS(principal="p", group=False, roleId=1001, propagate=False, entity=e) for e in many]
    monkeypatch.setattr(permissions, "_paths", lambda c, refs, r: {m: m for m in refs})
    content, _ = fake(monkeypatch, make_has({"System.View"}), perms=perms)
    out = permissions.read(content)
    assert out["icoExtra"] is None and "500" in out["icoNote"]
    perms = [NS(principal="p", group=False, roleId=1001, propagate=False, entity=None),
             NS(principal="g", group=True, roleId=-2, propagate=False, entity=ROOT)]
    content, _ = fake(monkeypatch, make_has({"System.View"}), perms=perms)
    out = permissions.read(content)
    assert len(out["permissions"]) == 1 and out["icoExtra"] == []


def test_only_read_methods_on_authorization_manager():
    from pyVmomi import vim
    app = Path(permissions.__file__).parents[1]
    bad = ("AddAuthorizationRole", "RemoveAuthorizationRole", "UpdateAuthorizationRole", "SetEntityPermissions",
           "RemoveEntityPermission", "ResetEntityPermissions", "MergePermissions")
    for f in app.rglob("*.py"):
        assert not re.search(r"\.(%s)\(" % "|".join(bad), f.read_text(encoding="utf-8")), f
    src = Path(permissions.__file__).read_text(encoding="utf-8")
    called = {n for n in vim.AuthorizationManager._methodInfo if re.search(r"\.%s\(" % re.escape(n), src)}
    assert called == {"RetrieveAllPermissions", "HasPrivilegeOnEntities"}


def test_demo_cases_and_sync_path():
    cfg1 = VCenterConfig("vc1", "A", "demo", 443, "u", "p", False, demo=True)
    cfg2 = VCenterConfig("vc2", "B", "demo", 443, "u", "p", False, demo=True)
    hosts, vms = demo_generator.collect_inventory(cfg1)
    ex = demo_generator.collect_extras(cfg1, hosts, vms)["permissions"]
    vl = "VcIntegrity.lifecycleSoftwareSpecification.Read"
    assert ex["icoExtra"] == ["StorageProfile.View", vl]
    assert demo_generator.collect_extras(cfg2, hosts, vms)["permissions"]["icoExtra"] == ["StorageProfile.View", vl, "VirtualMachine.Interact.PowerOn"]
    roles = {r["id"]: r for r in ex["roles"]}
    assert {-1, -2, -3, -5, -6} <= set(roles)
    assert any(p.startswith("Authorization.ModifyPermissions") for r in roles.values() if r["id"] > 0 for p in r["privileges"])
    perms = ex["permissions"]
    assert any(p["principal"].startswith("VSPHERE.LOCAL\\vpxd-extension-") and p["roleId"] == -1 for p in perms)
    assert any(p["principal"] == "VSPHERE.LOCAL\\infra.mon" and p["roleId"] == -2 and p["propagate"] for p in perms)
    assert any(p["roleId"] == -5 for p in perms)
    assert any(p["roleId"] == -1 and not p["group"] and p["entity"]["type"] == "ClusterComputeResource"
               and hosts[0]["cluster"] in p["entity"]["path"] for p in perms)
    assert all(p["roleId"] in roles for p in perms)
