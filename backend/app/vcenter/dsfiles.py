"""Datastore file listing for the orphaned-file review (R2). Read-only, opt-in per vCenter (`VCenterConfig.ds_scan`).

Only call that touches datastore content: HostDatastoreBrowser.SearchDatastoreSubFolders_Task (needs Datastore.Browse),
waited for with PropertyCollector reads of the Task's own `info` — no task wait helper, no cancel, no second Task.
The "in use" set comes from the same session: vmPathName + layoutEx.file + the disk backings (with their parents) of the VMs.
layoutEx is a cache of vCenter: it can miss a disk just attached or keep the old name of a renamed datastore.

Contract (shared with dsfiles/rules.py; vSphere strings are passed through raw):
  scan(...)      -> {"files": [{"folder": "[ds] a/b/", "name": "x-flat.vmdk", "sizeBytes": int, "modified": "ISO Z" | None}],
                     "used": ["[ds] a/b/x.vmdk", ...], "vmxDirs": ["[ds] a/", ...],
                     "runningDirs": [the vmxDirs of powered-on VMs], "blocked": str | None}
  read_used(...) -> {ds_key: {"used": [...], "vmxDirs": [...], "runningDirs": [...], "blocked": str | None}}
`blocked` (not None) = the in-use set is not trustworthy, so no finding may come out of this datastore this round.
"""
import logging
import re
import time
from typing import Any, Dict, List, Optional

from pyVmomi import vim, vmodl

from . import demo_generator
from .client import Disconnect, _connect, _retrieve, _moid, _safe_attr
from .config_facts import VM_DEVICE_PATH
from .extras import _utc, retrieve_refs
from .permissions import _type
from ..config import VCenterConfig
from ..dsfiles.rules import split_path

logger = logging.getLogger(__name__)

LAYOUT_BATCH = 200
POLL_START, POLL_MAX = 2.0, 10.0


class DsScanError(Exception):
    pass


class DsScanTimeout(DsScanError):
    pass


class DsScanNoPermission(DsScanError):
    pass


def _refused(fault, ds_key: str) -> str:
    """'<right> tại <object>' as vCenter names them (missingPrivileges from vSphere 7, else privilegeId / object); never a guess."""
    pairs = [(m.entity, m.privilegeIds) for m in _safe_attr(fault, "missingPrivileges") or []]
    if not pairs:
        pairs = [(_safe_attr(fault, "object"), [_safe_attr(fault, "privilegeId")])]
    out = []
    for obj, privs in pairs[:3]:        # the note is short; the first ones are enough to act on
        text = ", ".join([p for p in privs or [] if p][:3]) or "(vCenter không nêu tên quyền)"
        moid = _moid(obj)
        if moid:
            text += " tại datastore này" if moid == ds_key else f" tại {_type(obj)} {moid}"
        out.append(text)
    return "; ".join(out)


def _fault_error(fault, ds_key: str) -> DsScanError:
    fault = getattr(fault, "fault", fault)       # LocalizedMethodFault → the fault itself
    # NotAuthenticated subclasses NoPermission but is a session problem: no role change would fix it
    if isinstance(fault, vim.fault.NoPermission) and not isinstance(fault, vim.fault.NotAuthenticated):
        return DsScanNoPermission(_refused(fault, ds_key))
    if isinstance(fault, vmodl.fault.ManagedObjectNotFound):
        return DsScanError("Datastore không còn tồn tại trên vCenter.")
    return DsScanError(f"vCenter báo lỗi khi duyệt datastore ({type(fault).__name__}).")


def _dir_of(path: str) -> str:
    return path[:path.rfind("/") + 1] if "/" in path else path


def _disks(devices) -> List[List[str]]:
    """File chain of every virtual disk: [current file, parent, …]. Other devices (CD-ROM…) never hold a disk file."""
    out = []
    for d in devices:
        if not isinstance(d, vim.vm.device.VirtualDisk):
            continue
        chain, b = [], _safe_attr(d, "backing")
        while _safe_attr(b, "fileName"):
            chain.append(b.fileName)
            b = _safe_attr(b, "parent")
        if chain:
            out.append(chain)
    return out


def _relative(path: str) -> str:
    """Path inside the datastore; '[] /vmfs/volumes/<id>/a/b' (host lost the datastore) -> 'a/b'."""
    sp = split_path(path)
    return re.sub(r"^/vmfs/volumes/[^/]+/", "", sp[1] if sp else path)


def _own_paths(paths: List[str], names: List[str]) -> List[str]:
    """`paths` of one VM, plus the same file on each of its datastores when the name in the path is none of them
    (renamed / lost datastore): protecting too much only hides a candidate."""
    own = {n.lower() for n in names}
    stale = [p for p in paths if (split_path(p) or ("",))[0].lower() not in own]
    return [*paths, *(f"[{n}] {_relative(p)}" for p in stale for n in names)]


def _vm_block(vm: Dict[str, Any], files: List[str], chains: Optional[List[List[str]]]) -> Optional[str]:
    """Why the files of one VM cannot be trusted; None = they can."""
    if str(vm.get("runtime.connectionState")) != "connected" or not files or chains is None:
        return "Có VM trên datastore này không kết nối hoặc chưa đọc được danh sách file — chưa thể xác định file đang dùng."
    on_snapshot = [c for c in chains if len(c) > 1]
    if on_snapshot:
        # layoutEx misses the current file of a disk on a snapshot: it is stale, and only it knows the other snapshot branches
        listed = {_relative(f).lower() for f in files}
        if any(_relative(c[0]).lower() not in listed for c in on_snapshot):
            return (f"Danh sách file của VM {vm.get('summary.config.vmPathName')} trên vCenter đã cũ (thiếu đĩa snapshot đang gắn) "
                    "— chưa thể xác định file đang dùng.")
    return None


def _read_vms(content, ds_keys: List[str]) -> Dict[str, Dict[str, Any]]:
    """In-use set per datastore: one VM read for all of them, files + disks only for VMs that can touch one of `ds_keys`."""
    vms = _retrieve(content, vim.VirtualMachine, ["summary.config.vmPathName", "runtime.connectionState", "runtime.powerState", "datastore"])
    stores = _retrieve(content, vim.Datastore, ["name", "vm"])
    ds_names = {k: str(v.get("name") or "") for k, (_o, v) in stores.items()}
    vmx_paths: List[str] = []
    running = set()             # raw paths only: a mapped path may protect a file, never relax the rules of another folder
    names: Dict[str, List[str]] = {}                              # moId → names of the VM's own datastores
    global_block: Optional[str] = None
    rel: Dict[str, List[str]] = {k: [] for k in ds_keys}          # ds_key → moIds of VMs that may sit on it
    for moid, (_obj, p) in vms.items():
        path = str(p.get("summary.config.vmPathName") or "")
        on = [d._moId for d in p.get("datastore") or []]
        names[moid] = [ds_names[k] for k in on or ds_keys if ds_names.get(k)]
        if path:
            vmx_paths += _own_paths([path], names[moid])
            if str(p.get("runtime.powerState")) == "poweredOn":
                running.add(_dir_of(path))
        sp = split_path(path)
        if str(p.get("runtime.connectionState")) != "connected" and not global_block and (not on or sp is None or sp[0] not in ds_names.values()):
            global_block = "Có VM không kết nối mà ICO không biết nằm trên datastore nào — bỏ qua cả vCenter lượt này."
        for k in ds_keys:
            if not on or k in on:
                rel[k].append(moid)
    need = sorted({m for ids in rel.values() for m in ids})
    files: Dict[str, List[str]] = {}
    block: Dict[str, Optional[str]] = {}
    for i in range(0, len(need), LAYOUT_BATCH):
        batch = need[i:i + LAYOUT_BATCH]
        got = retrieve_refs(content, [vms[m][0] for m in batch], vim.VirtualMachine, ["layoutEx.file", VM_DEVICE_PATH])
        for m in batch:
            p = got.get(m) or {}
            layout = [f.name for f in p.get("layoutEx.file") or [] if getattr(f, "name", None)]
            chains = None if p.get(VM_DEVICE_PATH) is None else _disks(p[VM_DEVICE_PATH])
            block[m] = _vm_block(vms[m][1], layout, chains)
            files[m] = _own_paths([*layout, *(f for c in chains or [] for f in c)], names[m])
    vmx_dirs = sorted({_dir_of(p) for p in vmx_paths})
    out = {}
    for k in ds_keys:
        blocked = global_block
        # a VM the datastore lists but the VM read did not return (no Read right on its folder): its files would look orphaned
        if not blocked and any(v._moId not in vms for v in (stores.get(k, (None, {}))[1].get("vm") or [])):
            blocked = "Tài khoản ICO không thấy hết VM trên datastore này (thiếu quyền đọc một phần cây VM) — chưa thể xác định file đang dùng."
        blocked = blocked or next((block[m] for m in rel[k] if block[m]), None)
        out[k] = {"used": sorted({*vmx_paths, *(f for m in rel[k] for f in files[m])}),
                  "vmxDirs": vmx_dirs, "runningDirs": sorted(running), "blocked": blocked}
    return out


def read_used(cfg: VCenterConfig, ds_keys: List[str]) -> Dict[str, Dict[str, Any]]:
    if cfg.demo:
        return demo_generator.demo_used(cfg, ds_keys)
    si = _connect(cfg)
    try:
        return _read_vms(si.RetrieveContent(), list(ds_keys))
    finally:
        try:
            Disconnect(si)
        except Exception:  # noqa: BLE001
            pass


def _wait(content, task, timeout: int, ds_key: str) -> Any:
    """Poll the Task's `info` until it ends; on timeout just stop waiting (the Task is never cancelled; it finishes on its own)."""
    deadline, delay = time.monotonic() + timeout, POLL_START
    while True:
        info = (retrieve_refs(content, [task], vim.Task, ["info"]).get(task._moId) or {}).get("info")
        if info is None:
            raise DsScanError("Task duyệt datastore biến mất khỏi vCenter.")
        state = str(info.state)
        if state == "success":
            return info.result
        if state == "error":
            raise _fault_error(info.error, ds_key)
        if time.monotonic() + delay > deadline:
            raise DsScanTimeout(f"Duyệt datastore quá {timeout} giây — dừng chờ, datastore nghỉ đến chu kỳ sau.")
        time.sleep(delay)
        delay = min(POLL_MAX, delay * 1.5)


def scan(cfg: VCenterConfig, ds_key: str, timeout: int) -> Dict[str, Any]:
    if cfg.demo:
        return demo_generator.collect_files(cfg, ds_key)
    si = _connect(cfg)
    try:
        content = si.RetrieveContent()
        ds = vim.Datastore(ds_key, si._stub)
        got = retrieve_refs(content, [ds], vim.Datastore, ["name", "browser"]).get(ds_key) or {}
        if not got.get("name") or got.get("browser") is None:
            raise DsScanError("Datastore không còn tồn tại hoặc không có trình duyệt file.")
        details = vim.host.DatastoreBrowser.FileInfo.Details(fileType=True, fileSize=True, modification=True, fileOwner=False)
        spec = vim.host.DatastoreBrowser.SearchSpec(query=[vim.host.DatastoreBrowser.Query()], details=details)
        try:
            task = got["browser"].SearchDatastoreSubFolders_Task(datastorePath=f"[{got['name']}]", searchSpec=spec)
        except (vim.fault.NoPermission, vmodl.fault.ManagedObjectNotFound) as exc:
            raise _fault_error(exc, ds_key) from exc
        result = _wait(content, task, timeout, ds_key)
        files = [{"folder": r.folderPath, "name": f.path, "sizeBytes": int(f.fileSize or 0), "modified": _utc(f.modification)}
                 for r in result or [] for f in r.file or [] if not isinstance(f, vim.host.DatastoreBrowser.FolderInfo)]
        logger.info("Datastore scan %s: %d files", cfg.key, len(files))
        return {"files": files, **_read_vms(content, [ds_key])[ds_key]}
    finally:
        try:
            Disconnect(si)
        except Exception:  # noqa: BLE001
            pass
