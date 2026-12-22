from datetime import datetime, timezone

from app.dsfiles.rules import classify, split_path

NOW = datetime(2026, 12, 14, tzinfo=timezone.utc)
OLD = "2026-10-01T00:00:00Z"
G = 1024 ** 3


def f(folder, name, gib=1, mod=OLD):
    return {"folder": folder, "name": name, "sizeBytes": int(gib * G), "modified": mod}


def run(files, used=(), vmx=(), blocked=None, running=()):
    return classify({"files": files, "used": list(used), "vmxDirs": list(vmx), "runningDirs": list(running), "blocked": blocked}, NOW)


def kinds(r):
    return [(x["kind"], x["sizeGb"], x["path"]) for x in r["findings"]]


def test_split_path():
    assert split_path("[DS 01] vm/a.vmdk") == ("DS 01", "vm/a.vmdk")
    assert split_path("[ds]") == ("ds", "")
    assert split_path("foo") is None
    assert split_path("[a]b] x/y") == ("a]b", "x/y")


def test_orphan_vmdk_next_to_registered_vm():
    d = "[ds] vm/"
    files = [f(d, "vm.vmx", 0), f(d, "vm.vmdk", 0), f(d, "vm-flat.vmdk", 10),
             f(d, "old_1.vmdk", 0), f(d, "old_1-flat.vmdk", 80)]
    r = run(files, used=["[ds] vm/vm.vmdk"], vmx=["[ds] vm/"])
    assert kinds(r) == [("orphan_vmdk", 80.0, "[ds] vm/old_1.vmdk")]


def test_snapshot_delta_and_lone_files():
    d = "[ds] vm/"
    r = run([f(d, "vm-000002.vmdk", 0), f(d, "vm-000002-sesparse.vmdk", 6)], vmx=[d])
    assert kinds(r) == [("orphan_snapshot", 6.0, "[ds] vm/vm-000002.vmdk")]
    assert kinds(run([f(d, "a-flat.vmdk", 3)])) == [("orphan_vmdk", 3.0, "[ds] vm/a-flat.vmdk")]
    assert kinds(run([f(d, "a-delta.vmdk", 2)])) == [("orphan_snapshot", 2.0, "[ds] vm/a-delta.vmdk")]
    assert run([f(d, "a-ctk.vmdk", 1)])["findings"] == []
    r = run([f(d, "a.vmdk", 0), f(d, "a-flat.vmdk", 5), f(d, "a-rdmp.vmdk", 100)])
    assert r["findings"][0]["sizeGb"] == 5.0


def test_group_in_use_by_any_member():
    d = "[ds] vm/"
    files = [f(d, "a.vmdk", 0), f(d, "a-flat.vmdk", 9), f(d, "a-ctk.vmdk", 0)]
    assert run(files, used=["[ds] vm/a-ctk.vmdk"])["findings"] == []


def test_unregistered_vm():
    d = "[ds] ghost/"
    files = [f(d, "g.vmx", 0), f(d, "g.vmdk", 0), f(d, "g-flat.vmdk", 120)]
    r = run(files)
    assert kinds(r) == [("unregistered_vm", 120.0, "[ds] ghost/")]
    assert r["findings"][0]["files"] == 3
    assert kinds(run([f(d, "g.vmtx", 0), f(d, "g-flat.vmdk", 7)])) == [("unregistered_vm", 7.0, "[ds] ghost/")]
    assert run(files, used=["[ds] ghost/g.vmdk"], vmx=["[ds] ghost"])["findings"] == []


def test_in_use_elsewhere_skips_folder():
    d = "[ds] x/"
    base = [f(d, "x.vmdk", 0), f(d, "x-flat.vmdk", 5)]
    assert len(run(base)["findings"]) == 1
    for extra in (f(d, "n.log", 0, "2026-12-13T00:00:00Z"), f(d, "a.vswp"), f(d, "x.vmdk.lck"),
                  f(d, ".lck-0001"), f(d, "hbrdisk.RDID-1.vmdk"), f(d, "n.log", 0, None)):
        assert run(base + [extra])["findings"] == []


def test_excluded_by_ancestor():
    for folder in ("[ds] .sdd.sf/sub/", "[ds] vCLS-abc/", "[ds] a/.snapshot/"):
        assert run([f(folder, "x.vmdk", 0), f(folder, "x-flat.vmdk", 5)])["findings"] == []


def test_case_insensitive_and_blocked():
    d = "[DS] VM/"
    assert run([f(d, "A.vmdk", 0), f(d, "A-flat.vmdk", 5)], used=["[ds] vm/a.vmdk"])["findings"] == []
    r = run([f(d, "A-flat.vmdk", 5)], blocked="VM not connected")
    assert r == {"findings": [], "note": "VM not connected"}


def test_gate2_root_vmx_case_folders_and_is_used_by_group():
    from app.dsfiles.rules import is_used, used_index
    # a stray .vmx at the datastore root is not "the whole datastore is an unregistered VM": only disks are judged
    r = run([f("[ds]", "stray.vmx"), f("[ds]", "lost.vmdk"), f("[ds]", "lost-flat.vmdk", 5)])
    assert kinds(r) == [("orphan_vmdk", 6.0, "[ds] lost.vmdk")]
    # VM/ and vm/ share a key; the path printed is the file's own folder
    r = run([f("[ds] VM/", "a.vmx"), f("[ds] VM/", "a.vmdk"), f("[ds] vm/", "x.vmdk"), f("[ds] vm/", "x-flat.vmdk", 2)],
            used=["[ds] VM/a.vmx", "[ds] VM/a.vmdk"], vmx=["[ds] VM/"])
    assert kinds(r) == [("orphan_vmdk", 3.0, "[ds] vm/x.vmdk")]
    # in use when any member of the disk group is used, as in classify
    assert is_used("[ds] a/x.vmdk", "orphan_vmdk", used_index(["[ds] a/x-flat.vmdk"], []))
    assert not is_used("[ds] a/x.vmdk", "orphan_vmdk", used_index(["[ds] a/y-flat.vmdk"], []))


def test_running_vm_folder_is_judged_per_disk():
    d, new = "[ds] vm/", "2026-12-13T00:00:00Z"
    vm = [f(d, "vm.vmx", 0, new), f(d, "vm.vmdk", 0), f(d, "vm-flat.vmdk", 40), f(d, "vm-1a.vswp", 8, new), f(d, "vmware.log", 0, new),
          f(d, ".lck-01", 0, new), f(d, "hbr-persistent-state-RDID-1.psf", 0)]
    used = ["[ds] vm/vm.vmx", "[ds] vm/vm.vmdk"]
    stray = [f(d, "old_1.vmdk", 0), f(d, "old_1-flat.vmdk", 80), f(d, "vm-000002.vmdk", 0), f(d, "vm-000002-sesparse.vmdk", 6)]
    fresh = [f(d, "copy.vmdk", 0), f(d, "copy-flat.vmdk", 9, new), f(d, "nodate-flat.vmdk", 9, None)]
    fcd = [f(d, "pvc.vmdk", 0), f(d, "pvc-flat.vmdk", 9), f(d, "pvc-3c1f.vmfd", 0)]
    r = run(vm + stray + fresh + fcd, used=used, vmx=[d], running=[d])
    assert kinds(r) == [("orphan_vmdk", 80.0, "[ds] vm/old_1.vmdk"), ("orphan_snapshot", 6.0, "[ds] vm/vm-000002.vmdk")]
    assert r["skippedDirs"] == 0
    r = run(vm + stray + [f(d, "hbrdisk.RDID-1.vmdk")], used=used, vmx=[d], running=[d])         # replication target: left alone, but counted
    assert r["findings"] == [] and r["skippedDirs"] == 1
    for vmx in ([], [d]):       # VM unknown to ICO, or registered but off: swap / lock / fresh log = something else runs it
        r = run(vm + stray, used=used, vmx=vmx)
        assert r["findings"] == [] and r["skippedDirs"] == 1
    assert run([f("[ds] logs/", "a.log", 0, new)])["skippedDirs"] == 0              # no disk inside: nothing left out
