"""Datastore file listing for the orphaned-file review (R2). Read-only, opt-in per vCenter (`VCenterConfig.ds_scan`).

Only call that touches datastore content: HostDatastoreBrowser.SearchDatastoreSubFolders_Task (needs Datastore.Browse),
waited for with PropertyCollector reads of the Task's own `info` — no task wait helper, no cancel, no second Task.
The "in use" set comes from the same session: vmPathName + layoutEx.file of the VMs.

Contract (shared with dsfiles/rules.py; vSphere strings are passed through raw):
  scan(...)      -> {"files": [{"folder": "[ds] a/b/", "name": "x-flat.vmdk", "sizeBytes": int, "modified": "ISO Z" | None}],
                     "used": ["[ds] a/b/x.vmdk", ...], "vmxDirs": ["[ds] a/", ...], "blocked": str | None}
  read_used(...) -> {ds_key: {"used": [...], "vmxDirs": [...], "blocked": str | None}}
`blocked` (not None) = the in-use set is not trustworthy, so no finding may come out of this datastore this round.
"""
import logging
import time
from typing import Any, Dict, List, Optional

from pyVmomi import vim, vmodl

from . import demo_generator
from .client import Disconnect, _connect, _retrieve
from .extras import _utc, retrieve_refs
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


def _fault_error(fault) -> DsScanError:
    fault = getattr(fault, "fault", fault)       # LocalizedMethodFault → the fault itself
    if isinstance(fault, vim.fault.NoPermission):
        return DsScanNoPermission("Thiếu quyền Datastore.Browse trên datastore này.")
    if isinstance(fault, vmodl.fault.ManagedObjectNotFound):
        return DsScanError("Datastore không còn tồn tại trên vCenter.")
    return DsScanError(f"vCenter báo lỗi khi duyệt datastore ({type(fault).__name__}).")


def _dir_of(path: str) -> str:
    return path[:path.rfind("/") + 1] if "/" in path else path


def _read_vms(content, ds_keys: List[str]) -> Dict[str, Dict[str, Any]]:
    """In-use set per datastore: one VM read for all of them, layoutEx only for VMs that can touch one of `ds_keys`."""
    vms = _retrieve(content, vim.VirtualMachine, ["summary.config.vmPathName", "runtime.connectionState", "datastore"])
    stores = _retrieve(content, vim.Datastore, ["name", "vm"])
    known = {v.get("name") for _o, v in stores.values()}
    paths = [str(p.get("summary.config.vmPathName") or "") for _o, p in vms.values()]
    vmx_dirs = sorted({_dir_of(p) for p in paths if p})
    all_paths = [p for p in paths if p]
    global_block: Optional[str] = None
    rel: Dict[str, List[str]] = {k: [] for k in ds_keys}          # ds_key → moIds of VMs that may sit on it
    for moid, (_obj, p) in vms.items():
        path = str(p.get("summary.config.vmPathName") or "")
        on = [d._moId for d in p.get("datastore") or []]
        sp = split_path(path)
        if str(p.get("runtime.connectionState")) != "connected" and not global_block and (not on or sp is None or sp[0] not in known):
            global_block = "Có VM không kết nối mà ICO không biết nằm trên datastore nào — bỏ qua cả vCenter lượt này."
        for k in ds_keys:
            if not on or k in on:
                rel[k].append(moid)
    need = sorted({m for ids in rel.values() for m in ids})
    layout: Dict[str, List[str]] = {}
    for i in range(0, len(need), LAYOUT_BATCH):
        got = retrieve_refs(content, [vms[m][0] for m in need[i:i + LAYOUT_BATCH]], vim.VirtualMachine, ["layoutEx.file"])
        for moid, p in got.items():
            layout[moid] = [f.name for f in p.get("layoutEx.file") or [] if getattr(f, "name", None)]
    out = {}
    for k in ds_keys:
        blocked = global_block
        # a VM the datastore lists but the VM read did not return (no Read right on its folder): its files would look orphaned
        if not blocked and any(v._moId not in vms for v in (stores.get(k, (None, {}))[1].get("vm") or [])):
            blocked = "Tài khoản ICO không thấy hết VM trên datastore này (thiếu quyền đọc một phần cây VM) — chưa thể xác định file đang dùng."
        for moid in rel[k]:
            if not blocked and (str(vms[moid][1].get("runtime.connectionState")) != "connected" or not layout.get(moid)):
                blocked = "Có VM trên datastore này không kết nối hoặc chưa đọc được danh sách file — chưa thể xác định file đang dùng."
        out[k] = {"used": sorted({*all_paths, *(n for m in rel[k] for n in layout.get(m, []))}),
                  "vmxDirs": vmx_dirs, "blocked": blocked}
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


def _wait(content, task, timeout: int) -> Any:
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
            raise _fault_error(info.error)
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
            raise _fault_error(exc) from exc
        result = _wait(content, task, timeout)
        files = [{"folder": r.folderPath, "name": f.path, "sizeBytes": int(f.fileSize or 0), "modified": _utc(f.modification)}
                 for r in result or [] for f in r.file or [] if not isinstance(f, vim.host.DatastoreBrowser.FolderInfo)]
        logger.info("Datastore scan %s: %d files", cfg.key, len(files))
        return {"files": files, **_read_vms(content, [ds_key])[ds_key]}
    finally:
        try:
            Disconnect(si)
        except Exception:  # noqa: BLE001
            pass
