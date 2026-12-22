"""Pure rules: datastore scan (D-R2-11) -> orphan candidates. No I/O."""
import re
from datetime import datetime, timedelta, timezone
from fnmatch import fnmatchcase

RECENT_DAYS = 7
EXCLUDED_DIRS = (
    ".sdd.sf", ".vsphere-ha", ".dvsdata", ".naa.*", ".locker", ".iorm.sf", ".vmkdump", "vmkdump",
    "contentlib-*", "fcd", "catalog", "kubevols", "hbr*", ".vmware-hbr", "vcls*", "scratch",
    ".snapshot", ".zfs", "lost+found",
)
_GROUP = re.compile(r"^(?P<base>.+?)(?P<suf>-flat|-delta|-sesparse|-ctk|-digest|-rdm|-rdmp)?\.vmdk$", re.I)
_SNAP_BASE = re.compile(r"-\d{6}$")
_GIB = 1024 ** 3


def split_path(p):
    """'[ds] a/b' -> ('ds', 'a/b'); '[ds]' -> ('ds', ''); not bracketed -> None."""
    if not isinstance(p, str) or not p.startswith("["):
        return None
    i = p.find("] ", 1)
    if i > 0:
        return p[1:i], p[i + 2:]
    return (p[1:-1], "") if p.endswith("]") and len(p) > 2 else None


def _key(p):
    sp = split_path(p)
    return None if sp is None else (sp[0].lower(), sp[1].strip("/").lower())


def _file_key(dkey, name):
    return dkey[0], f"{dkey[1]}/{name.lower()}" if dkey[1] else name.lower()


def _prefix(folder):
    pre = folder.rstrip("/")
    return pre + "/" if split_path(pre)[1] else pre.rstrip() + " "


def _when(s):
    try:
        d = datetime.fromisoformat(s)
    except (TypeError, ValueError):
        return None     # unknown age counts as recent: the folder is skipped
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _excluded(dkey):
    return any(fnmatchcase(seg, pat) for seg in dkey[1].split("/") for pat in EXCLUDED_DIRS)


def _recent(items, now):
    cutoff = now - timedelta(days=RECENT_DAYS)
    return any(f["mod"] is None or f["mod"] >= cutoff for f in items)


def _in_use_elsewhere(items, now, running):
    """Signs of a user ICO does not know. The folder of a VM ICO sees running always has a swap file, locks and
    a fresh log: there only replication files count, and age is judged per disk."""
    names = [f["name"].lower() for f in items]
    if running:
        return any(n.startswith("hbr") and not n.startswith("hbr-persistent-state") for n in names)
    return _recent(items, now) or any(n.endswith((".vswp", ".lck")) or n.startswith((".lck-", "hbr")) for n in names)


def _size(items):
    return sum(f["size"] for f in items if not re.search(r"-rdmp?\.vmdk$", f["name"], re.I))


def _finding(path, kind, items):
    mods = [f["mod"] for f in items if f["mod"]]
    return {"path": path, "kind": kind, "sizeGb": round(_size(items) / _GIB, 2),
            "modifiedAt": max(mods) if mods else None, "files": len(items)}


def classify(scan, now):
    if scan.get("blocked"):
        return {"findings": [], "note": scan["blocked"]}
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    used = {k for k in map(_key, scan.get("used") or []) if k}
    vmx_dirs = {k for k in map(_key, scan.get("vmxDirs") or []) if k}
    running = {k for k in map(_key, scan.get("runningDirs") or []) if k}
    dirs = {}
    for f in scan.get("files") or []:
        k = _key(f["folder"])
        if k:
            dirs.setdefault(k, []).append(
                {"name": f["name"], "size": int(f.get("sizeBytes") or 0), "mod": _when(f.get("modified")),
                 "folder": f["folder"]})
    out, skipped = [], 0
    for dkey, items in dirs.items():
        if _excluded(dkey):
            continue
        if _in_use_elsewhere(items, now, dkey in running):
            skipped += any(_GROUP.match(f["name"]) for f in items)
            continue
        # a stray .vmx at the datastore root is not a VM folder: only its disks are judged
        if dkey[1] and any(f["name"].lower().endswith((".vmx", ".vmtx")) for f in items):
            if dkey not in vmx_dirs and not any(_file_key(dkey, f["name"]) in used for f in items):
                out.append(_finding(_prefix(items[0]["folder"]), "unregistered_vm", items))
                continue
        groups = {}
        for f in items:
            m = _GROUP.match(f["name"])
            if m:
                groups.setdefault(m["base"].lower(), []).append((m["suf"] or "", f))
        fcd = [n for n in (f["name"].lower() for f in items) if n.endswith(".vmfd")]     # sidecar of a First Class Disk
        for gbase, members in groups.items():
            group = [f for _, f in members]
            if (any(_file_key(dkey, f["name"]) in used for f in group) or _recent(group, now)
                    or any(n.startswith(gbase) for n in fcd)):
                continue
            sufs = {s.lower(): f for s, f in members}
            if "" in sufs:
                base = _GROUP.match(sufs[""]["name"])["base"]
                kind, main = ("orphan_snapshot" if _SNAP_BASE.search(base) else "orphan_vmdk"), sufs[""]
            elif "-flat" in sufs:
                kind, main = "orphan_vmdk", sufs["-flat"]
            elif "-delta" in sufs or "-sesparse" in sufs:
                kind, main = "orphan_snapshot", sufs.get("-delta") or sufs["-sesparse"]
            else:
                continue
            # path from the file's own folder: VM/ and vm/ are one key here but two folders on a case-sensitive datastore
            out.append(_finding(_prefix(main["folder"]) + main["name"], kind, group))
    out.sort(key=lambda x: -x["sizeGb"])
    return {"findings": out, "note": None, "skippedDirs": skipped}


def used_index(used, vmx_dirs):
    """In-use sets of one datastore read, built once for many is_used() calls: (used keys, .vmx dir keys, disk group keys)."""
    ukeys = {x for x in map(_key, used or []) if x}
    return ukeys, {x for x in map(_key, vmx_dirs or []) if x}, {g for g in map(_group_key, ukeys) if g}


def is_used(path, kind, index):
    """True when a stored finding is in use now: a registered VM owns its descriptor (or, for a folder, its .vmx dir / any file)."""
    k = _key(path)
    if k is None:
        return False
    ukeys, vmx_keys, groups = index
    if kind == "unregistered_vm":
        return k in vmx_keys or any(u[0] == k[0] and u[1].startswith(k[1] + "/") for u in ukeys)
    group = _group_key(k)       # any member of the disk group in use (descriptor, -flat, -ctk…), as in classify
    return k in ukeys or (group is not None and group in groups)


def _group_key(k):
    d, _, name = k[1].rpartition("/")
    m = _GROUP.match(name)
    return (k[0], d, m["base"].lower()) if m else None
