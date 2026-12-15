"""N4-2: vCenter access rules — tiers, principal kinds, V01–V04, review validity (183 days, first_seen, grant hash)."""
import datetime as dt

import pytest

from app.vcaccess import rules as R

TODAY = dt.date(2026, 12, 12)
FIRST = dt.datetime(2026, 1, 1)


@pytest.mark.parametrize("rid,privs,want", [
    (-1, ["System.View"], "A"), (-6, [], "A"), (-2, ["System.Read"], None), (-5, [], None),
    (1000, ["System.Anonymous", "System.Read"], None), (1001, ["VirtualMachine.Interact.PowerOn"], "B"),
    (1002, ["System.View", "Authorization.ModifyPermissions"], "A"), (1003, ["Global.Licenses"], "A"),
    (1004, ["Datastore.Browse"], "B"), (1005, ["System.View", "StorageProfile.View"], None),
    (1006, ["System.View", "StorageProfile.View", "VirtualMachine.Interact.PowerOn"], "B"), (-9, ["Extension.Register"], "A"),
])
def test_tier(rid, privs, want):
    assert R.tier(rid, privs) == want


def test_sensitive_sorted():
    assert R.sensitive(["VirtualMachine.Config.Settings", "Extension.Register", "Authorization.ModifyRoles"]) == [
        "Authorization.ModifyRoles", "Extension.Register"]


@pytest.mark.parametrize("principal,group,want", [
    ("VSPHERE.LOCAL\\infra.mon", False, "ico"), ("infra.mon@vsphere.local", False, "ico"),
    ("VSPHERE.LOCAL\\vpxd-extension-1b2c3d4e-1111-2222-3333-444455556666", False, "builtin"), ("vpxd-abc@vsphere.local", False, "person"),
    ("machine-ops@vsphere.local", False, "person"), ("vpxd-1b2c3d4e-1111-2222-3333-444455556666@vsphere.local", False, "builtin"),
    ("VSPHERE.LOCAL\\vCLSAdmin", False, "builtin"),
    ("vsphere.local\\Administrators", True, "builtin"), ("CORP\\Administrators", True, "person"),
    ("CORP\\alice", False, "person"), ("VSPHERE.LOCAL\\Administrators", False, "person"),
])
def test_kind(principal, group, want):
    assert R.kind(principal, group, "VSPHERE.LOCAL\\infra.mon") == want


def test_grant_hash_changes_with_role_privileges_or_propagate():
    a = R.grant_hash(1001, True, ["B", "A"])
    assert a == R.grant_hash(1001, True, ["A", "B"]) and len(a) == 16
    assert a != R.grant_hash(1001, False, ["A", "B"]) and a != R.grant_hash(1001, True, ["A", "B", "C"])


def _row(i=1, kind="person", tier="B", sens=(), principal="CORP\\alice", group=False, h="h1", first=FIRST):
    return {"id": i, "vcenterKey": "vc1", "principal": principal, "principalKey": principal.lower(), "isGroup": group, "kind": kind,
            "roleId": 1001, "roleName": "R", "tier": tier, "entityMoid": "group-d1", "entityPath": "", "grantHash": h,
            "firstSeen": first, "sensitive": list(sens)}


def _rev(at, h="h1"):
    return {"vcenterKey": "vc1", "principalKey": "corp\\alice", "isGroup": False, "roleId": 1001, "entityMoid": "group-d1",
            "grantHash": h, "reviewedAt": at}


def _find(rows, reviews=(), ico=()):
    idx = R.review_index(reviews)
    return R.findings([{**r, "review": R.review_status(r, idx, TODAY)} for r in rows], list(ico))


def _rules(rows, reviews=(), ico=()):
    return sorted((f["rule"], f["level"]) for f in _find(rows, reviews, ico))


def test_v03_expires_after_183_days():
    ok = dt.datetime.combine(TODAY - dt.timedelta(days=183), dt.time(8))
    old = dt.datetime.combine(TODAY - dt.timedelta(days=184), dt.time(8))
    assert _rules([_row()], [_rev(ok)]) == []
    assert _rules([_row()], [_rev(old)]) == [("V03", "warn")]
    assert _rules([_row()]) == [("V03", "warn")]


def test_review_before_first_seen_or_other_hash_is_invalid():
    first = dt.datetime(2026, 12, 1, 12)
    assert _rules([_row(first=first)], [_rev(dt.datetime(2026, 12, 1, 11))]) == [("V03", "warn")]
    assert _rules([_row(first=first)], [_rev(dt.datetime(2026, 12, 2))]) == []
    assert _rules([_row(first=first)], [_rev(dt.datetime(2026, 12, 2), h="old")]) == [("V03", "warn")]


def test_v01_v02_v04_and_builtin():
    ico = [{"vcenterKey": "vc1", "icoUser": "u", "icoExtra": ["VirtualMachine.Interact.PowerOn"]}]
    assert _rules([], ico=ico) == [("V01", "bad")]
    assert _rules([], ico=[{"vcenterKey": "vc1", "icoUser": "u", "icoExtra": None}]) == []
    assert _rules([], ico=[{"vcenterKey": "vc1", "icoUser": "u", "icoExtra": []}]) == []
    admin = _row(tier="A", sens=["Authorization.ModifyPermissions"], principal="VSPHERE.LOCAL\\bob")
    assert _rules([admin]) == [("V02", "warn"), ("V03", "warn"), ("V04", None)]
    grp = _row(tier="A", sens=["Authorization.ModifyRoles"], principal="CORP\\admins", group=True)
    assert _rules([grp], [{**_rev(dt.datetime(2026, 12, 1)), "principalKey": "corp\\admins", "isGroup": True}]) == []
    assert _rules([_row(kind="builtin", tier="A", sens=["Authorization.ModifyRoles"])]) == []     # builtin: never V02 / V03
    assert len({f["code"] for f in _find([admin])}) == 3


def test_v01_from_ico_row_even_when_extra_unknown():
    ico_row = _row(kind="ico", tier="B", principal="VSPHERE.LOCAL\\infra.mon")
    f = _find([ico_row], ico=[{"vcenterKey": "vc1", "icoUser": "u", "icoExtra": None}])
    assert [(x["rule"], x["level"]) for x in f] == [("V01", "bad")] and "R tại group-d1" in f[0]["detail"]


def test_v02_for_admin_role_without_listed_rights():
    r = {**_row(tier="A"), "roleId": -1}
    assert ("V02", "warn") in _rules([r])


def test_builtin_group_expires_but_no_v03_builtin_user_never():
    old = dt.datetime.combine(TODAY - dt.timedelta(days=200), dt.time(8))
    rev = lambda p, g: {**_rev(old), "principalKey": p, "isGroup": g}
    grp = _row(kind="builtin", tier="A", principal="vsphere.local\\Administrators", group=True)
    usr = _row(kind="builtin", tier="A", principal="vsphere.local\\vclsadmin")
    assert R.review_status(grp, R.review_index([rev(grp["principalKey"], True)]), TODAY)["status"] == "expired"
    assert R.review_status(usr, R.review_index([rev(usr["principalKey"], False)]), TODAY)["status"] == "confirmed"
    assert _rules([grp, usr]) == []


def test_datastore_browse_allowed_only_when_scanning_is_on():
    assert R.ico_allowed(["System.Read", "Datastore.Browse"], R.SCAN_RIGHTS)
    assert not R.ico_allowed(["Datastore.Browse", "Datastore.DeleteFile"], R.SCAN_RIGHTS)
    ico_row = {**_row(kind="ico", principal="VSPHERE.LOCAL\\infra.mon"), "browseOnly": True}
    on = {"vcenterKey": "vc1", "icoUser": "u", "icoExtra": ["Datastore.Browse"], "dsScan": True}
    off = {**on, "dsScan": False}
    assert _rules([ico_row], ico=[on]) == []
    assert _rules([ico_row], ico=[off]) == [("V01", "bad")]
    assert _rules([], ico=[{**on, "icoExtra": ["Datastore.Browse", "VirtualMachine.Interact.PowerOn"]}]) == [("V01", "bad")]
    assert _rules([{**ico_row, "browseOnly": False}], ico=[on]) == [("V01", "bad")]   # role has more than Browse
    # a person holding the same role is still tier B and must be confirmed
    assert R.tier(1001, ["System.Read", "Datastore.Browse"]) == "B"
    assert _rules([{**_row(), "browseOnly": True}], ico=[on]) == [("V03", "warn")]


def test_storage_profile_view_is_always_allowed_for_ico():
    view = {"vcenterKey": "vc1", "icoUser": "u", "icoExtra": ["StorageProfile.View"], "dsScan": False}
    assert _rules([], ico=[view]) == []                                                       # scan off, View alone: no V01
    both = {**view, "icoExtra": ["Datastore.Browse", "StorageProfile.View"]}
    assert _rules([], ico=[{**view, "icoExtra": ["VcIntegrity.lifecycleSoftwareSpecification.Read"]}]) == []   # vLCM read (R5)
    assert _rules([], ico=[{**both, "dsScan": True}]) == []
    assert _rules([], ico=[both]) == [("V01", "bad")]                                          # scan off: Browse counts
    assert R.ico_allowed(["System.Read", "Datastore.Browse", "StorageProfile.View"], R.ICO_ROLE_OK)
    row = {**_row(kind="ico", principal="VSPHERE.LOCAL\\infra.mon"), "browseOnly": True}
    assert _rules([row], ico=[{**both, "dsScan": True}]) == []
    assert _rules([row], ico=[both]) == [("V01", "bad")]
