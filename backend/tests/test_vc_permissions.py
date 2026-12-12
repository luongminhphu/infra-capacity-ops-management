import re
from pathlib import Path
from types import SimpleNamespace as NS

from app.config import VCenterConfig
from app.vcenter import demo_generator, permissions


def ref(moid, typ):
    return NS(_moId=moid, _wsdlName=typ)


ROOT = ref("group-d1", "Folder")
DC = ref("datacenter-3", "Datacenter")
HOSTF = ref("group-h4", "Folder")
CL = ref("domain-c8", "ClusterComputeResource")


def fake(monkeypatch, has_priv):
    props = {"group-d1": {"name": "Datacenters"}, "datacenter-3": {"name": "DC", "parent": ROOT},
             "group-h4": {"name": "host", "parent": DC}, "domain-c8": {"name": "Cl", "parent": HOSTF}}
    calls = []

    def retrieve(content, refs, t, paths):
        calls.append([r._moId for r in refs])
        return {r._moId: props[r._moId] for r in refs}
    monkeypatch.setattr(permissions, "retrieve_refs", retrieve)
    am = NS(roleList=[NS(roleId=-2, name="ReadOnly", info=NS(label="Read-only"), privilege=["System.View"])],
            privilegeList=[NS(privId="System.View"), NS(privId="VirtualMachine.Interact.PowerOn"), NS(privId="Global.Settings")],
            RetrieveAllPermissions=lambda: [NS(principal="CORP\\a", group=False, roleId=-2, propagate=True, entity=CL),
                                            NS(principal="CORP\\g", group=True, roleId=-2, propagate=False, entity=ROOT)],
            HasPrivilegeOnEntities=has_priv)
    content = NS(authorizationManager=am, rootFolder=ROOT, sessionManager=NS(currentSession=NS(userName="ico", key="k")))
    return content, calls


def test_read_shape_paths_and_ico_extra(monkeypatch):
    seen = []

    def has(entity, sessionId, privId):
        seen.append((len(entity), sessionId, privId))
        return [NS(entity=entity[0], privAvailability=[NS(privId="VirtualMachine.Interact.PowerOn", isGranted=True),
                                                       NS(privId="Global.Settings", isGranted=False)])]
    content, calls = fake(monkeypatch, has)
    out = permissions.read(content)
    assert out["user"] == "ico" and out["icoExtra"] == ["VirtualMachine.Interact.PowerOn"]
    assert seen == [(2, "k", ["VirtualMachine.Interact.PowerOn", "Global.Settings"])]
    assert out["roles"] == [{"id": -2, "name": "ReadOnly", "label": "Read-only", "privileges": ["System.View"]}]
    cl, root = out["permissions"]
    assert cl["entity"] == {"moid": "domain-c8", "type": "ClusterComputeResource", "name": "Cl", "path": "DC / host / Cl", "isRoot": False}
    assert root["entity"]["path"] == "" and root["entity"]["isRoot"] and root["group"] and not root["propagate"]
    assert len(calls) == 3      # entities, then the parent levels (host folder, DC)


def test_ico_extra_none_when_check_fails(monkeypatch):
    def boom(**kw):
        raise RuntimeError("denied")
    content, _ = fake(monkeypatch, boom)
    out = permissions.read(content)
    assert out["icoExtra"] is None and len(out["permissions"]) == 2


def test_only_read_methods_on_authorization_manager():
    src = (Path(permissions.__file__)).read_text(encoding="utf-8")
    called = set(re.findall(r"\bam\.([A-Za-z]+)\(", src)) | set(re.findall(r"authorizationManager\.([A-Za-z]+)\(", src))
    assert called <= {"RetrieveAllPermissions", "HasPrivilegeOnEntities"}
    for bad in ("AddAuthorizationRole", "RemoveAuthorizationRole", "UpdateAuthorizationRole", "SetEntityPermissions",
                "RemoveEntityPermission", "ResetEntityPermissions", "MergePermissions"):
        assert bad not in src


def test_demo_cases_and_sync_path():
    cfg1 = VCenterConfig("vc1", "A", "demo", 443, "u", "p", False, demo=True)
    cfg2 = VCenterConfig("vc2", "B", "demo", 443, "u", "p", False, demo=True)
    hosts, vms = demo_generator.collect_inventory(cfg1)
    ex = demo_generator.collect_extras(cfg1, hosts, vms)["permissions"]
    assert ex["icoExtra"] == []
    assert demo_generator.collect_extras(cfg2, hosts, vms)["permissions"]["icoExtra"] == ["VirtualMachine.Interact.PowerOn"]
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
