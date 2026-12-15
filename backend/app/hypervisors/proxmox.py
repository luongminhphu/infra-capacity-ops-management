"""Proxmox VE (read-only REST API /api2/json, port 8006).

Authentication: an API token — header `Authorization: PVEAPIToken=<user>@<realm>!<token id>=<secret>`. The token
holds the built-in role **PVEAuditor** on path `/` (read-only); "Privilege Separation" may stay on. No ticket
login (POST) is ever made: every call is a GET.

Guest agent (opt-in per source, off by default): IP / OS / hostname of running QEMU VMs through
`GET …/qemu/{vmid}/agent/{network-get-interfaces,get-osinfo,get-host-name}` and, always, the IP of running LXC
containers through `GET …/lxc/{vmid}/interfaces` (`VM.Audit`). The agent calls need an extra privilege on `/vms`:
PVE 9+ `VM.GuestAgent.Audit` (read-only agent commands); PVE <= 8 only `VM.Monitor`, which ALSO allows running commands
inside the guest — grant it knowingly. Every other agent command (exec, file-read / file-write, set-user-password,
shutdown, fsfreeze…) is refused in `ProxmoxClient.get`, the single choke point that whitelists every path.

Reads, all in one pass per poll:
  /version                              product version (connection test)
  /cluster/status                       cluster name (single-node install: the source name)
  /nodes                                node list: online state, CPU / memory usage
  /nodes/{node}/status                  CPU model / sockets / cores / threads / MHz, memory, pve-manager version
  /cluster/resources?type=vm            every QEMU VM and LXC container (one call, no per-VM request)
  /cluster/resources?type=storage       storages (shared ones once, local ones per node)
  /nodes/{node}/{qemu|lxc}/{vmid}/config  disks of a VM → VM count per storage (`VM.Audit`); each VM is re-read at most
                                        every DISK_EVERY_S, within a per-round budget, the rest from the last reading.
                                        Not `/storage/{s}/content`: PVE silently hides guest volumes there without VM.Config.Disk.
"""
import dataclasses
import ipaddress
import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait
from typing import Any, Dict, List, Optional, Tuple

from ..config import get_settings
from ..shared.identity import ip_for_identity, norm_mac
from ..storage import StorageError
from ..storage.http import JsonClient
from ..vcenter.client import MAX_IPS_PER_NIC, MAX_NICS
from . import GIB, health_row, http_view, num

logger = logging.getLogger(__name__)
TOKEN_ID = re.compile(r"^[^@\s!]+@[^@\s!]+![A-Za-z0-9_.-]+$")
AGENT_PATHS = ("network-get-interfaces", "get-osinfo", "get-host-name")     # the only QEMU agent commands ever sent
AGENT_TIMEOUT = 10          # seconds per agent call (the budget is checked before each one)
AGENT_THREADS = 8
_N = r"/nodes/[A-Za-z0-9-]+"
_ALLOWED = tuple((re.compile(x), params) for x, params in (    # (path, query parameters it may carry)
    (r"/version", ()), (r"/cluster/status", ()), (r"/nodes", ()), (r"/cluster/resources", ("type",)), (_N + r"/status", ()),
    (_N + r"/qemu/\d+/agent/(?:" + "|".join(AGENT_PATHS) + ")", ()), (_N + r"/lxc/\d+/interfaces", ()),
    (_N + r"/(?:qemu|lxc)/\d+/config", ())))


class ProxmoxClient:
    def __init__(self, cfg, timeout: Optional[int] = None):
        token_id = (cfg.username or "").strip()
        if not TOKEN_ID.match(token_id) or not cfg.password:
            raise StorageError("Cần API token Proxmox: Token ID dạng user@realm!tên-token và Secret của token.")
        view = http_view(cfg)
        if timeout:
            view = dataclasses.replace(view, timeout=timeout)
        # allow → False: no POST of any kind (the API token needs no login); retries off for the short agent client
        self.http = JsonClient(view, f"https://{cfg.host}:{cfg.port}/api2/json", product="Proxmox VE",
                               api_hint="Proxmox VE (6.2+)", allow=lambda m, p: False, retries=not timeout)
        self.http.headers["Authorization"] = f"PVEAPIToken={token_id}={cfg.password}"

    def get(self, path: str, params: Optional[Dict[str, Any]] = None) -> Any:
        if not any(r.fullmatch(path) and set(params or ()) <= set(ok) for r, ok in _ALLOWED):   # rule 1: read-only whitelist
            raise StorageError(f"Chặn lời gọi GET {path.split('?')[0]}: ICO chỉ đọc các đường dẫn đã khai báo của Proxmox VE.")
        body, _ = self.http.request("GET", path, params)
        return (body or {}).get("data")


def _cluster_name(status: List[Dict[str, Any]], fallback: str) -> str:
    for s in status or []:
        if s.get("type") == "cluster" and s.get("name"):
            return str(s["name"])
    return fallback


def _skip_nic(name: Any) -> bool:
    n = str(name or "").lower()
    return n == "lo" or n.startswith("loopback")


def _nics(rows: List[Tuple[Any, Any, List[Any]]]) -> Dict[str, Any]:
    """[(name, mac, raw ips)] → {ipAddress, nics} like vcenter vm_nics; ipAddress = first IPv4, else first IPv6."""
    nics = []
    for name, mac, raw in rows[:MAX_NICS]:
        if _skip_nic(name):
            continue
        ips = list(dict.fromkeys(i for i in (ip_for_identity(str(x).split("/")[0]) for x in raw) if i))[:MAX_IPS_PER_NIC]
        mac = norm_mac(mac)
        if mac or ips:
            nics.append({"nic": str(name or "")[:64] or None, "mac": mac, "ips": ips})
    ips = [i for n in nics for i in n["ips"]]
    first = next((i for i in ips if ipaddress.ip_address(i).version == 4), None) or (ips[0] if ips else None)
    return {"ipAddress": first, "nics": nics}


def parse_agent_net(payload: Any) -> Dict[str, Any]:
    """network-get-interfaces `data` ({"result": [{name, hardware-address, ip-addresses: [{ip-address}]}]})."""
    res = (payload or {}).get("result") if isinstance(payload, dict) else None
    return _nics([(i.get("name"), i.get("hardware-address"), [a.get("ip-address") for a in i.get("ip-addresses") or []])
                  for i in res or [] if isinstance(i, dict)])


def parse_lxc_net(payload: Any) -> Dict[str, Any]:
    """lxc/{vmid}/interfaces `data` ([{name, hwaddr, inet: "10.0.0.5/24", inet6}])."""
    return _nics([(i.get("name"), i.get("hwaddr"), [i.get("inet"), i.get("inet6")])
                  for i in payload or [] if isinstance(i, dict)])


def parse_agent_os(payload: Any) -> Dict[str, Any]:
    """get-osinfo `data` → fields os_classify reads (VMware-Tools shaped, C-143); guestId / guestFullName stay as they are."""
    r = (payload or {}).get("result") if isinstance(payload, dict) else None
    if not isinstance(r, dict) or not (r.get("id") or r.get("pretty-name") or r.get("name")):
        return {}
    name = str(r.get("pretty-name") or " ".join(str(x) for x in (r.get("name"), r.get("version")) if x) or "").strip()
    return {"toolsStatus": "guestToolsRunning", "toolsGuestFullName": name[:255] or None,
            "toolsGuestFamily": "windowsGuest" if r.get("id") == "mswindows" else "linuxGuest"}


def parse_agent_hostname(payload: Any) -> Optional[str]:
    r = (payload or {}).get("result") if isinstance(payload, dict) else None
    return (str(r.get("host-name") or "").strip()[:255] or None) if isinstance(r, dict) else None


def _outcome(exc: StorageError) -> str:
    """denied (403) | missing (agent not running / no such API) | stale (timeout, busy node: keep the last reading)."""
    if exc.status == 500 and re.search(r"timeout|guest-ping", f"{exc.reason or ''} {exc.detail or ''}", re.I):
        return "stale"                                       # agent busy, not absent: keep the cached reading
    return "denied" if exc.status == 403 else "missing" if exc.status in (404, 500, 501, 595) else "stale"


def _read_vm(c, v: Dict[str, Any], deadline: float, denied: threading.Event) -> Tuple[str, Dict[str, Any]]:
    """One running VM → (outcome, fields). The deadline is checked before EACH call; a failed network read skips the rest."""
    kind, vmid = str(v["instanceUuid"]).split("/")
    base = f"/nodes/{v['host']}/{kind}/{int(vmid)}"
    if kind == "qemu" and denied.is_set():
        return "denied", {}
    out: Dict[str, Any] = {}
    cmds = [(f"{base}/interfaces", parse_lxc_net)] if kind == "lxc" else [
        (f"{base}/agent/{k}", f) for k, f in (("network-get-interfaces", parse_agent_net), ("get-osinfo", parse_agent_os),
                                              ("get-host-name", lambda p: {"guestHostname": parse_agent_hostname(p)}))]
    for i, (path, parse_fn) in enumerate(cmds):
        if time.monotonic() >= deadline:
            return ("stale", {}) if i == 0 else ("ok", out)
        try:
            out.update(parse_fn(c.get(path)))
        except StorageError as exc:
            res = _outcome(exc)
            if i == 0:
                if res == "denied" and kind == "qemu":
                    denied.set()
                return (res if kind == "qemu" or res != "denied" else "stale"), {}
    return "ok", out


# Last good reading per VM, in this process only. shortcut: a leader change / restart loses it for one round (accepted).
FIELDS = ("ipAddress", "nics", "toolsStatus", "toolsGuestFullName", "toolsGuestFamily", "guestHostname")
_LAST: Dict[Tuple[str, str], Dict[str, Tuple[float, Any]]] = {}      # (source key, instanceUuid) → field → (monotonic, value)
_LAST_LOCK = threading.Lock()


def _remember(key: str, v: Dict[str, Any], fields: Dict[str, Any]) -> None:
    now = time.monotonic()
    with _LAST_LOCK:
        slot = _LAST.setdefault((key, v["instanceUuid"]), {})
        for f in FIELDS:
            if fields.get(f):
                slot[f] = (now, fields[f])


def _fill(key: str, v: Dict[str, Any], keep_s: float, only: Optional[set] = None) -> None:
    """Fill the fields still None from the cache (reading cut / timed out / partial), when not older than keep_s."""
    now = time.monotonic()
    with _LAST_LOCK:
        slot = dict(_LAST.get((key, v["instanceUuid"])) or {})
    for f, (ts, val) in slot.items():
        if v.get(f) is None and (only is None or f in only) and now - ts <= keep_s:
            v[f] = val


def enrich(c, vms: List[Dict[str, Any]], agent: bool, max_vms: int, budget: float, turn: int = 0, key: str = "",
           keep_hours: float = 24) -> Dict[str, Any]:
    """Fill IP / NICs / OS / hostname of running VMs in place (LXC always, QEMU when `agent`). What a VM could not give
    THIS round (budget, timeout, busy node, partial read — not "no agent" / denied) is filled from the last good reading
    if younger than `keep_hours`. Never raises: a failure of a per-VM call only costs that VM."""
    keep_s = keep_hours * 3600
    with _LAST_LOCK:                                        # VMs gone from the cluster (or a reused vmid) leave the cache
        live = {v["instanceUuid"] for v in vms}
        for k in [k for k in _LAST if k[0] == key and k[1] not in live]:
            del _LAST[k]
    todo = [v for v in vms if v.get("isPoweredOn") and (agent or str(v["instanceUuid"]).startswith("lxc/"))]
    stats = {"read": 0, "missing": 0, "cut": 0, "denied": False}
    if not todo:
        return stats
    k = turn % len(todo)
    todo = todo[k:] + todo[:k]                              # rotate: the part a budget cuts off is not always the same
    stats["cut"] = max(0, len(todo) - max_vms)
    for v in todo[max_vms:]:
        _fill(key, v, keep_s)
    todo = todo[:max_vms]
    denied = threading.Event()
    deadline = time.monotonic() + budget
    pool = ThreadPoolExecutor(max_workers=AGENT_THREADS)
    futures = {pool.submit(_read_vm, c, v, deadline, denied): v for v in todo}
    done, _ = wait(futures, timeout=budget + AGENT_TIMEOUT)
    pool.shutdown(wait=False, cancel_futures=True)
    for f, v in futures.items():
        res, fields = f.result() if f in done and not f.exception() else ("stale", {})
        if res == "ok":
            v.update(fields)
            _remember(key, v, fields)
            _fill(key, v, keep_s, {f for f in FIELDS if f not in fields})
            stats["read"] += 1
        elif res == "missing":
            stats["missing"] += 1
        else:
            if res == "stale":
                _fill(key, v, keep_s)
            stats["cut"] += 1
    stats["denied"] = denied.is_set()
    if stats["denied"]:
        logger.warning("Proxmox guest agent: token lacks the agent read privilege (VM.GuestAgent.Audit / VM.Monitor)")
    return stats


DISK_KEY = re.compile(r"rootfs|vmstate|(?:scsi|sata|ide|virtio|efidisk|tpmstate|unused|mp)\d+")
VOLUME = re.compile(r"(?:file=|volume=)?([A-Za-z][A-Za-z0-9_.-]*):\S")   # "storage:volume", optionally key=value form
DISK_EVERY_S = 6 * 3600     # a VM's disk layout is re-read at most this often
DISK_RETRY_S = 900          # a failed read is retried after this, behind the VMs already due
DISK_MAX = 300              # config reads per round
DISK_BUDGET_S = 30.0
# (source key, instanceUuid) → (monotonic when due again, storages of the last good read or None). Per process: another
# pod / a restart starts empty and counts fewer VMs for a few rounds. shortcut: in-memory, persist if counts must survive restarts.
_DISKS: Dict[Tuple[str, str], Tuple[float, Optional[Tuple[str, ...]]]] = {}
_DISKS_LOCK = threading.Lock()


def parse_disks(config: Any) -> Tuple[str, ...]:
    """Storage names holding a VM's volumes from its config: `scsi0: ceph-vm:vm-101-disk-0,size=32G`, `rootfs: local-lvm:…`,
    old `file=…` / `volume=…` forms. A CD-ROM with an ISO or cloud-init volume counts (storage maintenance hits the VM, like
    vCenter `Datastore.vm`); `none`, bind mounts (`/host/path,mp=…`) and pass-through devices (`/dev/…`) hold no volume."""
    if not isinstance(config, dict):
        return ()
    out = set()
    for k, v in config.items():
        if DISK_KEY.fullmatch(str(k)) and isinstance(v, str):
            out.update(m.group(1) for m in map(VOLUME.match, v.split(",")[:2]) if m)
    return tuple(sorted(out))


def read_disks(c, resources: List[Dict[str, Any]], key: str, online: Optional[set] = None, now: Optional[float] = None) -> Dict[str, Tuple[str, ...]]:
    """instanceUuid → storages, for every non-template VM: the oldest (or never read) readings first, up to DISK_MAX within
    DISK_BUDGET_S, VMs of an offline node skipped; the rest keep their last reading (none yet → not counted). Never raises."""
    now = time.monotonic() if now is None else now
    vms = {f"{r.get('type')}/{r.get('vmid')}": r for r in resources or []
           if r.get("type") in ("qemu", "lxc") and not int(num(r.get("template"))) and r.get("node")}
    with _DISKS_LOCK:
        for k in [k for k in _DISKS if k[0] == key and k[1] not in vms]:   # gone VMs leave the cache
            del _DISKS[k]
        last = {u: _DISKS.get((key, u)) for u in vms}
    due = sorted((u for u in vms if (online is None or vms[u]["node"] in online) and (last[u] is None or last[u][0] <= now)),
                 key=lambda u: last[u][0] if last[u] else 0.0)     # never tried, then the longest overdue

    def tried(u: str, got: Optional[Tuple[str, ...]]) -> None:
        with _DISKS_LOCK:     # a failure keeps the last good reading and is due again after DISK_RETRY_S
            _DISKS[(key, u)] = (now + DISK_EVERY_S, got) if got is not None else (now + DISK_RETRY_S, (last[u] or (0, None))[1])

    stats = {"read": 0, "cut": 0, "failed": 0, "denied": False}
    deadline = time.monotonic() + DISK_BUDGET_S
    for u in due[:DISK_MAX]:
        if time.monotonic() >= deadline:
            break
        r = vms[u]
        try:
            got = parse_disks(c.get(f"/nodes/{r['node']}/{r['type']}/{int(num(r.get('vmid')))}/config"))
        except StorageError as exc:
            tried(u, None)
            stats["failed"] += 1
            if exc.status == 403:
                stats["denied"] = True
                break
            if exc.status is None:              # timeout / connection: the next calls would wait as long
                break
            continue
        tried(u, got)
        stats["read"] += 1
    stats["cut"] = len(due) - stats["read"] - stats["failed"]
    if stats["cut"] or stats["failed"]:
        logger.warning("Proxmox %s: VM disks read %d, cut %d, failed %d (denied=%s); the rest keep their last reading",
                       key, stats["read"], stats["cut"], stats["failed"], stats["denied"])
    with _DISKS_LOCK:
        return {u: got for u in vms if (got := (_DISKS.get((key, u)) or (0, None))[1]) is not None}


def _ds_key(storage: Any, node: Any, shared: bool) -> str:
    return f"shared/{storage}" if shared else f"{node}/{storage}"


def parse(cluster: str, nodes: List[Dict[str, Any]], node_status: Dict[str, Dict[str, Any]],
          resources: List[Dict[str, Any]], storages: List[Dict[str, Any]],
          disks: Optional[Dict[str, Any]] = None) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
    """Pure: API payloads → (host_rows, vm_rows, extras). `disks`: instanceUuid → storage names holding its disks (read_disks)."""
    hosts, health = [], []
    for n in sorted(nodes or [], key=lambda x: str(x.get("node"))):
        name = str(n.get("node") or "")
        online = n.get("status") == "online"
        st = node_status.get(name) or {}
        ci = st.get("cpuinfo") or {}
        sockets = int(num(ci.get("sockets"))) or None
        per_socket = num(ci.get("cores"))
        cores = per_socket * (sockets or 1) if per_socket else num(n.get("maxcpu"))
        mem_total = num((st.get("memory") or {}).get("total")) or num(n.get("maxmem"))
        mem_used = num((st.get("memory") or {}).get("used")) or num(n.get("mem"))
        version = str(st.get("pveversion") or "")
        hosts.append({
            "cluster": cluster, "host": name, "cores": float(cores), "cpuMhz": num(ci.get("mhz")),
            "ramGB": round(mem_total / GIB, 2),
            "cpuUsagePctRaw": round(num(n.get("cpu")) * 100, 1) if online and n.get("cpu") is not None else None,
            "ramUsagePctRaw": round(mem_used / mem_total * 100, 1) if online and mem_total else None,
            "status": "connected" if online else "disconnected",
            "vendor": None, "model": None,
            # "pve-manager/8.2.4/faa83925c9641325" → 8.2.4; kept in the ESXi version column (hypervisor version)
            "esxiVersion": ("Proxmox VE " + version.split("/")[1]) if version.count("/") >= 1 else (version or None),
            "esxiBuild": version.split("/")[2] if version.count("/") >= 2 else None,
            "cpuModel": ci.get("model"), "cpuSockets": sockets,
            "cpuThreads": int(num(ci.get("cpus"))) or int(num(n.get("maxcpu"))) or None,
            "clusterHa": None, "clusterDrs": None,
            # The Proxmox API exposes no hardware serial / SMBIOS uuid to an audit token → no hardware key.
            "serial": None, "hwUuid": None,
        })
        health.append(health_row(name, cluster, online, "Node offline", "connected" if online else "disconnected"))
    vms, ds_vm = [], {}
    shared = {str(s.get("storage")) for s in storages or [] if int(num(s.get("shared")))}
    for r in resources or []:
        if r.get("type") not in ("qemu", "lxc") or int(num(r.get("template"))):
            continue
        for name in (disks or {}).get(f"{r.get('type')}/{r.get('vmid')}", ()):
            k = _ds_key(name, r.get("node"), name in shared)
            ds_vm[k] = ds_vm.get(k, 0) + 1
        on = r.get("status") == "running"
        maxmem, maxdisk = num(r.get("maxmem")), num(r.get("maxdisk"))
        # QEMU reports disk usage only through the guest agent (0 otherwise): use the provisioned size then.
        used = num(r.get("disk")) if (r.get("type") == "lxc" or num(r.get("disk")) > 0) else maxdisk
        vms.append({
            "cluster": cluster, "host": r.get("node"), "vm": r.get("name") or f"{r.get('type')}-{r.get('vmid')}",
            "instanceUuid": f"{r.get('type')}/{r.get('vmid')}",          # unique in a Proxmox cluster, kept on migration
            "powerState": "Powered On" if on else "Powered Off", "isPoweredOn": on, "ipAddress": None,
            "vcpu": num(r.get("maxcpu")), "ramGB": round(maxmem / GIB, 2),
            "diskProvGB": round(maxdisk / GIB, 2), "diskUsedGB": round(used / GIB, 2), "datastore": "UNKNOWN",
            "cpuUsagePctRaw": round(num(r.get("cpu")) * 100, 1) if on and r.get("cpu") is not None else None,
            "ramUsagePctRaw": round(num(r.get("mem")) / maxmem * 100, 1) if on and maxmem else None,
            "lastActivityDays": None, "powerOffDays": None,
            "guestId": "lxc" if r.get("type") == "lxc" else None, "guestFullName": None, "toolsGuestFullName": None,
            "toolsGuestFamily": None, "toolsStatus": None, "guestHostname": None,
        })
    ds_rows, seen = [], {}
    for s in storages or []:
        if s.get("status") not in (None, "available"):
            continue
        shared = bool(int(num(s.get("shared"))))
        key = _ds_key(s.get("storage"), s.get("node"), shared)
        if key in seen:
            seen[key]["hostCount"] += 1
            continue
        cap, used = num(s.get("maxdisk")) / GIB, num(s.get("disk")) / GIB
        row = {"key": key[:64], "name": str(s.get("storage")) if shared else f"{s.get('storage')} ({s.get('node')})",
               "type": str(s.get("plugintype") or "")[:16], "capacityGB": round(cap, 2), "freeGB": round(max(cap - used, 0), 2),
               "uncommittedGB": 0, "accessible": True, "maintenance": "normal", "clusters": [cluster], "hostCount": 1,
               "vmCount": ds_vm.get(key, 0), "naa": [], "nfsHost": None, "nfsPath": None}
        seen[key] = row
        ds_rows.append(row)
    return hosts, vms, {"datastores": ds_rows, "snapshots": [], "alarms": [], "health": health}


def collect(cfg) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
    c = ProxmoxClient(cfg)
    cluster = _cluster_name(c.get("/cluster/status") or [], cfg.name)
    nodes = c.get("/nodes") or []
    status = {}
    for n in nodes:
        if n.get("status") == "online":
            try:
                status[n["node"]] = c.get(f"/nodes/{n['node']}/status") or {}
            except StorageError:           # one node unreadable: its row keeps the /nodes figures
                logger.warning("Proxmox %s: status of node %s unreadable", cfg.key, n.get("node"), exc_info=True)
    resources = c.get("/cluster/resources", {"type": "vm"}) or []
    storages = c.get("/cluster/resources", {"type": "storage"}) or []
    short = ProxmoxClient(cfg, timeout=AGENT_TIMEOUT)      # per-VM reads: short timeout, no retries
    disks = read_disks(short, resources, cfg.key, {n.get("node") for n in nodes if n.get("status") == "online"})
    hosts, vms, extras = parse(cluster, nodes, status, resources, storages, disks)
    st = get_settings()
    extras["agent"] = enrich(short, vms, bool(getattr(cfg, "agent", False)),
                             st.proxmox_agent_max_vms, st.proxmox_agent_budget_seconds, int(time.time() // 60), cfg.key,
                             st.proxmox_agent_keep_hours)
    return hosts, vms, extras


def test(cfg) -> str:
    c = ProxmoxClient(cfg)
    v = c.get("/version") or {}
    nodes = c.get("/nodes") or []
    cluster = _cluster_name(c.get("/cluster/status") or [], cfg.name)
    msg = (f"Kết nối thành công: Proxmox VE {v.get('version', '?')} · cụm {cluster} · "
           f"{sum(1 for n in nodes if n.get('status') == 'online')}/{len(nodes)} node online.")
    if not getattr(cfg, "agent", False):
        return msg
    sample = next((r for r in c.get("/cluster/resources", {"type": "vm"}) or []
                   if r.get("type") == "qemu" and r.get("status") == "running" and not int(num(r.get("template")))), None)
    if sample is None:
        return msg + " Guest agent: chưa có VM QEMU đang chạy để thử."
    try:
        ProxmoxClient(cfg, timeout=AGENT_TIMEOUT).get(f"/nodes/{sample['node']}/qemu/{int(sample['vmid'])}/agent/get-host-name")
        return msg + " Guest agent: đọc được."
    except StorageError as exc:
        why = {"denied": "thiếu quyền đọc guest agent (PVE 9+: VM.GuestAgent.Audit; PVE ≤ 8: VM.Monitor, cho phép cả chạy lệnh trong guest)",
               "missing": "VM mẫu không chạy QEMU guest agent"}.get(_outcome(exc), "không đọc được VM mẫu")
        return f"{msg} Guest agent: {why}."
