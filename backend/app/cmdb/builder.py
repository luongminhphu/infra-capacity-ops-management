"""Rebuild the CI registry from what ICO already stores (latest inventory, storage, backup, DC assets, Opex).

Runs on the leader after each sync round (collectors/scheduler.py) — reads the database only, never a source.
Set-based: the whole desired graph is computed in memory, then registry.py writes the diff in a few bulk
statements per table (one short transaction each). Two builds in a row change nothing.

Types and identities (source_key):
  vm               instanceUuid (fallback "<vcenter>:<name>")          keys instance_uuid, short_name, fqdn, ip
  hypervisor_host  "<vcenter>:<host>"                                  keys fqdn, short_name, ip, serial, hw_uuid
  cluster          "<vcenter>:<cluster>"
  physical_server  usable_serial(serial) — placeholder serials never merge devices  (host serial / Dell OME device / DC asset server / Opex hardware warranty)
                                                                       keys serial, idrac_ip (OME)
  datastore        "<vcenter>:<ds_key>"                                keys naa
  storage_array    array source key;  storage_volume "<array>:<container>:<name>"   keys naa
  backup_client    "<nbu>:<client key>"                                key nbu_client
  dc_asset         dc_assets.asset_key                                 keys serial, asset_tag
  opex_item        Opex code                                           key opex_code
"""
import datetime as dt
import json
import logging
import threading
import time
from collections import defaultdict
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy import or_
from sqlalchemy.orm import Session

from .. import data_access, metrics
from ..config import get_settings
from ..models import utcnow
from ..shared.vm_scope import agent_scope
from ..std_agents import source_keys
from ..timeutil import to_vn_date
from ..shared.identity import nbu_client_key, norm_fqdn, norm_ip, norm_mac, norm_naa, norm_serial, short_name, usable_serial, vm_ident
from . import registry
from .models import SECONDARY, vc_key
from .registry import Identity

logger = logging.getLogger("vco.cmdb")

CLIENT_WINDOW_DAYS = 35          # backup clients: jobs of the last 35 days (monthly fulls) + active policy clients
MAX_CLIENTS = 20000
_lock = threading.Lock()         # one build per process (the scheduler and a test / admin call never overlap)


class Graph:
    """Desired state of one build: CIs, their keys and the links between them (by identity)."""

    def __init__(self) -> None:
        self.cis: Dict[Identity, Dict[str, Any]] = {}
        self.keys: Dict[Identity, Set[Tuple[str, str]]] = defaultdict(set)
        self.links: Dict[Tuple[Identity, Identity, str], Dict[str, Any]] = {}
        self.ep_match: Optional[Dict[Tuple[str, str], Dict[str, Any]]] = None   # endpoint → VM result (None = not computed)
        self.std_match: Dict[int, Dict[str, Any]] = {}                          # std_agent_host.id → match result
        self.vm_prep: Optional[List[Dict[str, Any]]] = None                     # endpoint/match.prepare_vms, shared by every agent match

    def ci(self, type_: str, source_kind: str, source_key: str, name: str, attrs: Optional[Dict[str, Any]] = None) -> Identity:
        ident = (type_, source_kind, str(source_key)[:255])
        cur = self.cis.get(ident)
        if cur is None:
            self.cis[ident] = {"name": name, "attrs": {k: v for k, v in (attrs or {}).items() if v not in (None, "")}}
        else:                                           # several sources describe the same CI (physical_server)
            for k, v in (attrs or {}).items():
                if v not in (None, "") and k not in cur["attrs"]:
                    cur["attrs"][k] = v
        return ident

    def key(self, ident: Identity, kind: str, value: Optional[str]) -> None:
        if value:
            self.keys[ident].add((kind, str(value)[:255]))

    def link(self, a: Identity, b: Identity, relation: str, source: str, confidence: str,
             attrs: Optional[Dict[str, Any]] = None, settle: bool = False) -> None:
        """settle: weak until the link has existed for registry.SETTLE, then strong."""
        if a == b:
            return
        lid = (a, b, relation)
        cur = self.links.get(lid)
        if cur is None or (cur["confidence"] == "weak" and confidence == "strong"):
            self.links[lid] = {"source": source, "confidence": confidence, "attrs": attrs or {}, "settle": settle}


def _physical(g: Graph, serial: Optional[str], origin: str, vendor: Optional[str] = None, model: Optional[str] = None) -> Optional[Identity]:
    sk = usable_serial(serial)
    if not sk:
        return None
    ident = g.ci("physical_server", "hardware", sk, sk, {"vendor": vendor, "model": model})
    origins = set(g.cis[ident]["attrs"].get("origins") or [])
    g.cis[ident]["attrs"]["origins"] = sorted(origins | {origin})
    g.key(ident, "serial", sk)
    return ident


def _name_keys(g: Graph, ident: Identity, name: Optional[str]) -> None:
    n = norm_fqdn(name)
    if not n:
        return
    ip = norm_ip(n)
    if ip:
        g.key(ident, "ip", ip)
        return
    g.key(ident, "short_name", short_name(n))
    if "." in n:
        g.key(ident, "fqdn", n)


# ---------------------------------------------------------------- sources
def _fresh_vcenters(db: Session, now: dt.datetime, days: int) -> Dict[str, str]:
    """Configured vCenter / Proxmox / Nutanix sources whose latest good run is recent enough: key → platform.
    A source down longer than the retire window stops refreshing its CIs, which then retire."""
    out = {}
    for cfg in get_settings().vcenters():
        run = data_access.latest_run_for_key(db, cfg.key, source="live")
        if run is not None and (run.finished_at or run.started_at or now) >= now - dt.timedelta(days=days):
            out[cfg.key] = getattr(cfg, "platform", "vmware") or "vmware"
    return out


def _datastores(db: Session, g: Graph, vcs: Dict[str, str]) -> Dict[Tuple[str, str], Identity]:
    """Datastore CIs + backed_by links to every array volume behind them (infra.py correlation). Returns (vcenter, name) → CI."""
    from .. import infra
    from ..storage import parent_name
    from ..models import DatastoreState, StorageVolumeState
    by_naa, by_nfs, ips, arrays = infra._correlation(db)       # configured arrays only, same matching as tab Storage
    vol_ci: Dict[Tuple[str, str, str], Identity] = {}
    for src, a in arrays.items():
        arr = g.ci("storage_array", "storage", src, a.name or src, {"vendor": a.vendor, "model": a.model})
        for ctl in json.loads(a.controllers or "[]"):     # controller / node serials (đợt E1)
            g.key(arr, "serial", usable_serial(ctl.get("serial")))
    for v in db.query(StorageVolumeState).filter(StorageVolumeState.source_key.in_(list(arrays) or [""])):
        ident = g.ci("storage_volume", "storage", f"{v.source_key}:{v.container or ''}:{v.name}", v.name,
                     {"array": arrays[v.source_key].name if v.source_key in arrays else v.source_key, "kind": v.kind,
                      "container": v.container})
        g.key(ident, "naa", norm_naa(v.naa))
        g.link(ident, ("storage_array", "storage", v.source_key), "on", "storage", "strong")
        vol_ci[(v.source_key, v.container or "", v.name)] = ident
    for (src, container, name), ident in vol_ci.items():      # ONTAP: a LUN lives in a FlexVol
        flexvol = vol_ci.get((src, container, parent_name(name)))
        if flexvol:
            g.link(ident, flexvol, "on", "storage", "strong", SECONDARY)
    by_name: Dict[Tuple[str, str], List[Identity]] = defaultdict(list)
    for r in db.query(DatastoreState).filter(DatastoreState.vcenter_key.in_(list(vcs) or [""])):
        ident = g.ci("datastore", "vcenter", vc_key(r.vcenter_key, r.ds_key), r.name,
                     {"vcenterKey": r.vcenter_key, "dsType": r.ds_type})
        b = json.loads(r.backing) if r.backing else {}
        naas = [n for n in (b.get("naa") or []) if n]
        for n in naas:
            g.key(ident, "naa", norm_naa(n))
        by_name[(r.vcenter_key, r.name)].append(ident)
        vols, _, how = infra._matches(r.backing, by_naa, by_nfs, ips) if arrays else ([], 0, None)
        for i, vol in enumerate(vols):
            g.link(ident, vol_ci[(vol.source_key, vol.container or "", vol.name)], "backed_by", "storage",
                   "weak" if how == "nfs_path" else "strong", {"matchedBy": how, **(SECONDARY if i else {})})
    return {k: v[0] for k, v in by_name.items() if len(v) == 1}       # a name used twice in one vCenter: no link


def _inventory(db: Session, g: Graph, vcs: Dict[str, str], ds_by_name: Dict[Tuple[str, str], Identity]
               ) -> Tuple[List[Dict[str, Any]], Dict[Tuple[str, str], Identity], Dict[Tuple[str, str], Identity]]:
    from ..models import VmDatastoreState
    hosts, vms, _ = data_access.get_latest_combined(db, list(vcs), include_import=False)
    host_ci: Dict[Tuple[str, str], Identity] = {}
    for h in hosts:
        vc = h.get("vcenterKey") or ""
        platform = vcs.get(vc, "vmware")
        ident = g.ci("hypervisor_host", "vcenter", vc_key(vc, h["host"]), h["host"],
                     {"vcenterKey": vc, "cluster": h.get("cluster"), "platform": platform, "vendor": h.get("vendor"),
                      "model": h.get("model")})
        _name_keys(g, ident, h["host"])
        g.key(ident, "serial", usable_serial(h.get("serial")))
        g.key(ident, "hw_uuid", str(h.get("hwUuid") or "").strip().lower()[:64])
        host_ci[(vc, h["host"])] = ident
        if h.get("cluster"):
            cl = g.ci("cluster", "vcenter", vc_key(vc, h["cluster"]), h["cluster"], {"vcenterKey": vc, "platform": platform})
            g.link(ident, cl, "member_of", "vcenter", "strong")
        phys = _physical(g, h.get("serial"), "host", h.get("vendor"), h.get("model"))
        if phys:
            g.link(ident, phys, "runs_on", "vcenter", "strong", {"matchedBy": "serial"})
    from ..std_agents.compliance import appliance_rules as load_rules
    appliance_rules = load_rules(db)                   # one read per build
    on_ds: Dict[Tuple[str, str], List[str]] = defaultdict(list)          # every datastore holding data of a VM (a VM row names one)
    for vc, uuid, name, ds_key in db.query(VmDatastoreState.vcenter_key, VmDatastoreState.instance_uuid, VmDatastoreState.vm, VmDatastoreState.ds_key).filter(
            VmDatastoreState.used_gb.isnot(None)):            # no figure = vCenter only named the datastore (may be an ISO)
        on_ds[(vc, vm_ident(uuid, name))].append(ds_key)
    vm_ci: Dict[Tuple[str, str], Identity] = {}
    used_uuid: Set[str] = set()
    for v in vms:
        vc = v.get("vcenterKey") or ""
        uuid = str(v.get("instanceUuid") or "").strip().lower()
        key = uuid if uuid and uuid not in used_uuid else f"{vc}:{uuid or v['vm']}"
        used_uuid.add(uuid)
        ident = g.ci("vm", "vcenter", key, v["vm"],
                     {"vcenterKey": vc, "cluster": v.get("cluster"), "host": v.get("host"), "platform": vcs.get(vc, "vmware"),
                      "powerOn": bool(v.get("isPoweredOn")), "vcpu": v.get("vcpu"), "ramGB": v.get("ramGB"),
                      # standard-agent matrix (std_agents/compliance.py): OS, why the VM is out of scope, template flag
                      "os": v.get("guestFullName") or v.get("guestId"),
                      "osText": " ".join(x for x in (v.get("guestFullName"), v.get("toolsGuestFullName"), v.get("guestId")) if x) or None,
                      "template": True if v.get("isTemplate") else None,
                      "agentScope": agent_scope(v, appliance_rules),
                      # owner sources (G2b), read by owners/rules.py
                      "folderPath": v.get("folderPath"), "resourcePool": v.get("resourcePool"),
                      "customAttrs": v.get("customAttrs") or None})
        g.key(ident, "instance_uuid", uuid)
        g.key(ident, "short_name", short_name(v["vm"]) if not norm_ip(v["vm"]) else None)
        _name_keys(g, ident, v.get("guestHostname"))
        g.key(ident, "ip", norm_ip(v.get("ipAddress")))
        vm_ci[(vc, v["vm"])] = ident
        if (vc, v.get("host")) in host_ci:
            g.link(ident, host_ci[(vc, v["host"])], "hosted_on", "vcenter", "strong")
        ds = ds_by_name.get((vc, v.get("datastore") or ""))
        if ds:
            g.link(ident, ds, "stored_on", "vcenter", "strong")
        for ds_key in on_ds.get((vc, vm_ident(uuid, v["vm"])), ()):      # `ds` keeps the plain strong link made above
            other = ("datastore", "vcenter", vc_key(vc, ds_key)[:255])
            if other in g.cis:
                g.link(ident, other, "stored_on", "vcenter", "weak", SECONDARY, settle=True)
    return vms, host_ci, vm_ci


def _backup(db: Session, g: Graph, now: dt.datetime, vms: List[Dict[str, Any]], vm_ci: Dict[Tuple[str, str], Identity]) -> None:
    from ..models import BackupJob, BackupPolicySnapshot, BackupSyncRun
    nbus = [c.key for c in get_settings().netbackups()]
    if not nbus:
        return
    names: Dict[Tuple[str, str], str] = {}
    since = now - dt.timedelta(days=CLIENT_WINDOW_DAYS)
    rows = (db.query(BackupJob.nbu_key, BackupJob.client_key, BackupJob.client_name)
            .filter(BackupJob.nbu_key.in_(nbus), BackupJob.start_time >= since, BackupJob.client_key.isnot(None))
            .distinct().limit(MAX_CLIENTS))
    for nbu, ck, name in rows:
        if not ck:
            continue
        cur = names.get((nbu, ck))
        if cur is None or (name and name < cur):           # deterministic display name: smallest spelling
            names[(nbu, ck)] = name or ck
    for nbu in nbus:
        run = (db.query(BackupSyncRun.id).filter(BackupSyncRun.nbu_key == nbu, BackupSyncRun.status == "ok",
                                                 BackupSyncRun.policy_count > 0)
               .order_by(BackupSyncRun.started_at.desc()).first())
        if run is None:
            continue
        for (clients, active) in db.query(BackupPolicySnapshot.clients_json, BackupPolicySnapshot.active).filter(
                BackupPolicySnapshot.run_id == run.id):
            if active is False:
                continue
            for c in json.loads(clients or "[]"):
                ck = nbu_client_key(c)
                if ck and (nbu, ck) not in names:
                    names[(nbu, ck)] = str(c)
    by_key: Dict[str, List[Identity]] = defaultdict(list)
    for (nbu, ck), name in sorted(names.items()):
        ident = g.ci("backup_client", "netbackup", f"{nbu}:{ck}", name, {"nbuKey": nbu})
        g.key(ident, "nbu_client", ck)
        by_key[ck].append(ident)
    if not by_key:
        return
    for v in vms:
        ident = vm_ci.get((v.get("vcenterKey") or "", v["vm"]))
        if ident is None:
            continue
        done: Set[Identity] = set()
        for value, how in ((nbu_client_key(v["vm"]), "vm_name"), (nbu_client_key(v.get("guestHostname")), "guest_hostname"),
                           (norm_ip(v.get("ipAddress")), "ip")):
            for client in by_key.get(value or "", []):
                if client not in done:
                    g.link(ident, client, "protected_by", "netbackup", "weak", {"matchedBy": how})
                    done.add(client)


def _hardware(db: Session, g: Graph, now: dt.datetime, days: int) -> None:
    """Dell OME servers (configured sources, synced within the retire window) → physical_server by service tag.
    A device matching no host is still a physical_server (bare-metal). The CI name stays the service tag (cards and
    links address physical servers by it); the OME device name is attrs.omeName."""
    from ..hardware.models import HwDeviceInventory, HwDeviceState
    keys = [c.key for c in get_settings().hardware()]
    if not keys:
        return
    inv = {(i.source_key, i.device_id): i for i in db.query(HwDeviceInventory).filter(HwDeviceInventory.source_key.in_(keys))}
    hosts_by_name: Dict[str, List[Identity]] = defaultdict(list)
    for ident, ks in g.keys.items():
        if ident[0] == "hypervisor_host":
            for kind, v in ks:
                if kind in ("short_name", "fqdn"):
                    hosts_by_name[f"{kind}:{v}"].append(ident)
    for d in db.query(HwDeviceState).filter(HwDeviceState.source_key.in_(keys),
                                            HwDeviceState.captured_at >= now - dt.timedelta(days=days)):
        ident = _physical(g, d.service_tag, "ome", "Dell Inc.", d.model)
        if ident is None:
            continue
        attrs = g.cis[ident]["attrs"]
        attrs.update({k: v for k, v in {"omeSource": d.source_key, "omeDeviceId": d.device_id, "omeName": d.name,
                                         "idracIp": d.idrac_ip, "hwStatus": d.status, "powerState": d.power_state}.items()
                      if v not in (None, "")})
        if not attrs.get("model") and d.model:
            attrs["model"] = d.model
        g.key(ident, "idrac_ip", norm_ip(d.idrac_ip))
        i = inv.get((d.source_key, d.device_id))
        if i is None:
            continue
        try:
            macs = json.loads(i.macs or "[]")
        except ValueError:
            macs = []
        for m in macs:
            g.key(ident, "mac", norm_mac(m))
        if i.os_name:
            attrs.setdefault("os", i.os_name)
        if i.os_hostname:
            attrs.setdefault("osHostname", i.os_hostname)
            _name_keys(g, ident, i.os_hostname)
            if "host" not in attrs.get("origins", []):
                # no serial match: the OS host name is a weak hint of the hypervisor host on this server
                n = norm_fqdn(i.os_hostname)
                cands = hosts_by_name.get(f"fqdn:{n}") or hosts_by_name.get(f"short_name:{short_name(n)}") or []
                if len(cands) == 1:
                    g.link(cands[0], ident, "runs_on", "hardware", "weak", {"matchedBy": "hostname"})


def _match_vm(v: Dict[str, Any], ident: Identity) -> Dict[str, Any]:
    """VM input of endpoint/match.match()."""
    return {"ciKey": ident, "vcenterKey": v.get("vcenterKey") or "", "name": v["vm"], "guestHostname": v.get("guestHostname"),
            "powered": bool(v.get("isPoweredOn")), "template": bool(v.get("isTemplate")), "ips": [v.get("ipAddress")], "macs": []}


def _vm_inputs(db: Session, vms: List[Dict[str, Any]], vm_ci: Dict[Tuple[str, str], Identity]) -> Dict[Identity, Dict[str, Any]]:
    """VM inputs of endpoint/match.match() by CI identity, with their extra addresses (net_iface of the hypervisor sources, not Sophos's own)."""
    from ..correlation.models import NetIface
    vm_in: Dict[Identity, Dict[str, Any]] = {}
    by_ref: Dict[Tuple[str, str], Dict[str, Any]] = {}      # (source key, instanceUuid | name) of net_iface → VM input
    for v in vms:
        ident = vm_ci.get((v.get("vcenterKey") or "", v["vm"]))
        if ident is not None:
            vm_in[ident] = by_ref[(v.get("vcenterKey") or "", str(v.get("instanceUuid") or v["vm"]).lower())] = _match_vm(v, ident)
    # an unplugged card (powered-off VM) does not count: a switched-off copy of a server keeps its MAC and would make the match ambiguous
    for src, ref, ip, mac in db.query(NetIface.source_key, NetIface.owner_ref, NetIface.ip, NetIface.mac).filter(
            NetIface.source_kind != "sophos", or_(NetIface.ip.isnot(None), NetIface.connected.is_(None), NetIface.connected.is_(True))):
        tgt = by_ref.get((src, str(ref).lower()))
        if tgt is not None:
            tgt["ips"].append(ip)
            tgt["macs"].append(mac)
    return vm_in


def _vm_prep(g: Graph, vm_in: Dict[Identity, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """VM inputs normalised once per build for the Sophos / agent / Zabbix matches (noise networks are the same for all)."""
    if g.vm_prep is None:
        from ..config import noise_networks
        from ..endpoint import match as ep_match
        g.vm_prep = ep_match.prepare_vms(list(vm_in.values()), noise_networks())
    return g.vm_prep


def _zabbix(db: Session, g: Graph, vm_in: Dict[Identity, Dict[str, Any]]) -> None:
    """Zabbix hosts → the same matcher as Sophos (several names per host, IP-only match allowed: main address interface).
    attrs.zabbix = which hosts watch the VM; availability is read from zbx_host when the card is built (it flips too
    often to live in the registry)."""
    from ..config import noise_networks
    from ..endpoint import match as ep_match
    from ..monitoring.models import ZbxHost
    keys = [c.key for c in get_settings().monitoring()]
    if not keys:
        return
    rows, hosts = db.query(ZbxHost).filter(ZbxHost.source_key.in_(keys)).order_by(ZbxHost.source_key, ZbxHost.hostid).all(), []
    for h in rows:
        ifaces = json.loads(h.ips_json or "[]")
        hosts.append({"sourceKey": h.source_key, "endpointId": h.hostid, "hostname": h.host, "ipOnly": True,
                      "names": [h.name, *(i.get("dns") for i in ifaces)], "macs": [h.mac] if h.mac else [],
                      # a disabled host's address is not proof of anything: only enabled hosts claim an IP
                      "ips": [i.get("ip") for i in ifaces if i.get("main") and i.get("useip")] if h.enabled else []})
    found: Dict[Identity, Dict[str, Any]] = {}
    res = ep_match.match(hosts, [], noise_cidrs=noise_networks(), prepared=_vm_prep(g, vm_in))
    for h in rows:
        r = res[(h.source_key, h.hostid)]
        if r["ciKey"] is None:
            continue
        z = found.setdefault(r["ciKey"], {"monitored": False, "hosts": [], "matchedBy": r["matchedBy"], "confidence": r["confidence"]})
        z["hosts"].append({"source": h.source_key, "hostid": h.hostid})
        # an address-only match to a host that reports unavailable may be a reused IP: not proof of monitoring
        z["monitored"] = z["monitored"] or bool(h.enabled and not (r["matchedBy"] == ["ip"] and h.available == "bad"))
        if r["confidence"] == "high" and z["confidence"] != "high":
            z["matchedBy"], z["confidence"] = r["matchedBy"], "high"
    for ident, z in found.items():
        if ident in g.cis:
            g.cis[ident]["attrs"]["zabbix"] = z


def _endpoint(db: Session, g: Graph, vm_ci: Dict[Tuple[str, str], Identity], vm_in: Dict[Identity, Dict[str, Any]],
              now: Optional[dt.datetime] = None) -> None:
    """Sophos Central endpoints (đợt E7) → endpoint/match.py scores them against the VMs. The result stays on `g.ep_match`
    (written to ep_vm_match by build_all); attrs.sophos on the VM CI keeps the newest agent of each matched VM (VM card)."""
    from ..config import noise_networks
    from ..correlation.models import NetIface
    from ..endpoint import match as ep_match
    from ..endpoint.models import EpEndpoint, EpVmPin
    from ..endpoint.service import is_stale
    from ..ipam.models import IpamHost
    keys = [c.key for c in get_settings().endpoint()]
    if not keys:
        return
    now = now or utcnow()
    ep_net: Dict[Tuple[str, str], Dict[str, List[Any]]] = defaultdict(lambda: {"ips": [], "macs": []})
    for src, ref, ip, mac in db.query(NetIface.source_key, NetIface.owner_ref, NetIface.ip, NetIface.mac).filter(NetIface.source_kind == "sophos"):
        ep_net[(src, ref)]["ips"].append(ip)
        ep_net[(src, ref)]["macs"].append(mac)
    eps, last_seen = [], {}
    for e in db.query(EpEndpoint).filter(EpEndpoint.source_key.in_(keys)):
        n = ep_net.get((e.source_key, e.endpoint_id), {})
        eps.append({"sourceKey": e.source_key, "endpointId": e.endpoint_id, "hostname": e.hostname, "type": e.type,
                    "stale": is_stale(e.last_seen_at, now), "ips": n.get("ips", []), "macs": n.get("macs", [])})
        last_seen[(e.source_key, e.endpoint_id)] = e
    ipam = {h.ip: h.hostname for h in db.query(IpamHost.ip, IpamHost.hostname).filter(IpamHost.hostname.isnot(None))}
    pins = {(p.source_key, p.endpoint_id): vm_ci.get((p.vcenter_key or "", p.vm_name))
            for p in db.query(EpVmPin).filter(EpVmPin.source_key.in_(keys))}
    g.ep_match = ep_match.match(eps, [], ipam, pins, noise_networks(), prepared=_vm_prep(g, vm_in))
    best: Dict[Identity, Tuple[Tuple[str, str, str], Dict[str, Any]]] = {}
    for key, r in g.ep_match.items():
        e = last_seen[key]
        if r["ciKey"] is None:
            continue
        rank = (e.last_seen_at.isoformat() if e.last_seen_at else "", e.source_key, e.endpoint_id)
        if r["ciKey"] not in best or rank > best[r["ciKey"]][0]:     # newest contact; ties by key → deterministic
            best[r["ciKey"]] = (rank, {"source": e.source_key, "endpointId": e.endpoint_id, "health": e.health,
                                       "tamper": e.tamper_protection, "matchedBy": r["matchedBy"], "confidence": r["confidence"],
                                       "score": r["score"], "lastSeen": rank[0] or None})
    for ident, (_rank, sophos) in best.items():
        if ident in g.cis:
            attrs = g.cis[ident]["attrs"]
            attrs["sophos"] = sophos
            attrs.setdefault("agents", {})["sophos"] = {"source": sophos["source"], "status": "online", "lastCheckin": sophos["lastSeen"],
                                                        "matchedBy": sophos["matchedBy"], "confidence": sophos["confidence"]}   # same shape as the other agents


def _std_agents(db: Session, g: Graph, vm_in: Dict[Identity, Dict[str, Any]], now: Optional[dt.datetime] = None) -> None:
    """Standard agents (HSOC / PMP / SDP hosts) → endpoint/match.match() against the VMs. attrs.agents[code] = the newest
    matched agent of that code; attrs.agentsUnknown = codes whose match is ambiguous for the VM (also Sophos, from g.ep_match)."""
    from ..config import noise_networks
    from ..endpoint import match as ep_match
    from ..std_agents.compliance import CODE_OF_KIND, LOST, STALE_DAYS
    from ..std_agents.models import StdAgentHost
    now = now or utcnow()
    kind_keys = {k: v for k, v in source_keys(get_settings()).items() if k != "sophos"}      # Sophos is matched by _endpoint
    keys = [k for ks in kind_keys.values() for k in ks]
    ambiguous: Dict[Identity, Set[str]] = defaultdict(set)
    for r in (g.ep_match or {}).values():
        if r["state"] == "ambiguous":
            for c in r["candidates"]:
                ambiguous[c["ciKey"]].add("sophos")
    if keys:
        rows = {(h.source_key, h.agent_id): h for h in db.query(StdAgentHost).filter(StdAgentHost.source_key.in_(keys))}
        hosts = [{"sourceKey": h.source_key, "endpointId": h.agent_id, "hostname": h.hostname, "names": [h.fqdn], "type": None,
                  "ips": json.loads(h.ips_json or "[]"), "macs": json.loads(h.macs_json or "[]"),
                  "stale": bool(h.last_checkin and h.last_checkin < now - dt.timedelta(days=STALE_DAYS[CODE_OF_KIND[h.kind]]))}
                 for h in sorted(rows.values(), key=lambda x: (x.source_key, x.agent_id))]
        best: Dict[Tuple[Identity, str], Tuple[Tuple[str, str, str], Dict[str, Any]]] = {}
        # one match() per kind: a MAC / IP shared by a Fleet and a PMP agent of the same VM must not count as a clash
        res: Dict[Tuple[str, str], Dict[str, Any]] = {}
        for kind in kind_keys:
            res.update(ep_match.match([x for x in hosts if rows[(x["sourceKey"], x["endpointId"])].kind == kind],
                                      [], noise_cidrs=noise_networks(), prepared=_vm_prep(g, vm_in)))
        for key, r in res.items():
            h, code = rows[key], CODE_OF_KIND[rows[key].kind]
            cands = json.dumps([c["name"] for c in r["candidates"] if c.get("name")][:5], ensure_ascii=False) if r["state"] == "ambiguous" else None
            if (r["state"], cands) != (h.match_state, h.match_candidates):          # unchanged rows are not rewritten
                g.std_match[h.id] = {**r, "matchCandidates": cands}
            if r["state"] == "ambiguous":
                for c in r["candidates"]:
                    ambiguous[c["ciKey"]].add(code)
            if r["ciKey"] is None:
                continue
            day = to_vn_date(h.last_checkin).isoformat() if h.last_checkin else ""      # VN day: attrs change at most once a day
            rank = (h.status not in LOST, day, h.source_key, h.agent_id)                # live before orphaned
            if (r["ciKey"], code) not in best or rank > best[(r["ciKey"], code)][0]:     # newest check-in; ties by key
                best[(r["ciKey"], code)] = (rank, {"source": h.source_key, "agentId": h.agent_id, "status": h.status,
                                                   "lastCheckin": day or None, "matchedBy": r["matchedBy"], "confidence": r["confidence"]})
        for (ident, code), (_rank, a) in best.items():
            if ident in g.cis:
                g.cis[ident]["attrs"].setdefault("agents", {})[code] = a
    for ident, codes in ambiguous.items():
        attrs = g.cis[ident]["attrs"] if ident in g.cis else None
        left = sorted(c for c in codes if attrs is not None and c not in attrs.get("agents", {}))
        if left:
            attrs["agentsUnknown"] = left


def _store_matches(db: Session, g: Graph, ids: Dict[Identity, int], now: dt.datetime) -> None:
    """Replace ep_vm_match of the configured Sophos sources (same transaction as the CI upsert)."""
    if g.ep_match is None:
        return
    try:
        with db.begin_nested():                         # a failure here must not break the CI build
            _write_matches(db, g, ids, now)
    except Exception:
        logger.exception("ep_vm_match not written")


def _store_std_matches(db: Session, g: Graph) -> None:
    """Write the match state on std_agent_host: one executemany UPDATE by id (a row a sync replaced meanwhile is skipped, not an error)."""
    if not g.std_match:
        return
    from sqlalchemy import bindparam, update
    from ..std_agents.models import StdAgentHost
    try:
        with db.begin_nested():
            db.execute(update(StdAgentHost.__table__).where(StdAgentHost.__table__.c.id == bindparam("hid")).values(match_state=bindparam("st"), match_candidates=bindparam("cand")),
                       [{"hid": i, "st": r["state"], "cand": r.get("matchCandidates")} for i, r in g.std_match.items()])
    except Exception:
        logger.exception("std_agent_host match not written")


def _write_matches(db: Session, g: Graph, ids: Dict[Identity, int], now: dt.datetime) -> None:
    from ..endpoint.models import EpVmMatch
    rows = []
    for (src, ep), r in g.ep_match.items():
        cands = [{"ciId": ids.get(c["ciKey"]), "name": c["name"], "vcenterKey": c["vcenterKey"], "score": c["score"], "signals": c["signals"]}
                 for c in r["candidates"]]
        rows.append({"source_key": src, "endpoint_id": ep, "ci_id": ids.get(r["ciKey"]), "state": r["state"],
                     "matched_by": ",".join(r["matchedBy"])[:64] or None, "confidence": r["confidence"], "score": r["score"],
                     "reason": (r["reason"] or "")[:255], "candidates": json.dumps(cands, ensure_ascii=False), "computed_at": now})
    db.query(EpVmMatch).filter(EpVmMatch.source_key.in_([c.key for c in get_settings().endpoint()])).delete(synchronize_session=False)
    db.bulk_insert_mappings(EpVmMatch, rows)


def _dc_assets(db: Session, g: Graph) -> None:
    from ..models import DcAsset
    arrays_by_serial = {v: i for i, ks in g.keys.items() if i[0] == "storage_array" for k, v in ks if k == "serial"}
    assets = db.query(DcAsset).filter(DcAsset.removed.is_(False)).all()
    ci, matched = {}, {}                              # asset id → CI / the storage array it matched
    for a in assets:
        ident = ci[a.id] = g.ci("dc_asset", "dc_asset", a.asset_key, a.device_id or a.serial or a.asset_key,
                                {"category": a.category, "brand": a.brand, "model": a.model, "location": a.location, "env": a.env})
        g.key(ident, "serial", usable_serial(a.serial_key or a.serial))
        g.key(ident, "asset_tag", norm_serial(a.asset_tag))
        g.key(ident, "asset_tag", norm_serial(a.asset_tag_prev))
        target = None
        if a.category == "server":
            target = _physical(g, a.serial_key or a.serial, "dc_asset", a.brand, a.model)
        elif a.category == "storage":
            target = matched[a.id] = arrays_by_serial.get(usable_serial(a.serial_key or a.serial))
        if target:
            g.link(ident, target, "records", "dc_asset", "strong", {"matchedBy": "serial"})
    for a in assets:                                  # RD-7: component —member_of→ parent; the parent inherits the record target
        parent = ci.get(a.parent_id)
        if parent is None:
            continue
        g.link(ci[a.id], parent, "member_of", "dc_asset", "strong", {"slot": a.slot})
        if matched.get(a.id) and not matched.get(a.parent_id):     # D46b: only a storage array is inherited
            g.link(parent, matched[a.id], "records", "dc_asset", "strong", {"matchedBy": "component serial"})
    _zabbix_devices(db, g, assets, ci)


def _zabbix_devices(db: Session, g: Graph, assets: List[Any], ci: Dict[int, Identity]) -> None:
    """attrs.zabbix on a dc_asset CI = the Zabbix switch / firewall devices that describe it (monitoring/devices.match — the one matcher
    the card, the "update the ledger" button and the reconciliation S01 / S16 read)."""
    from ..monitoring import devices
    from ..monitoring.models import ZbxDevice, ZbxHost
    keys = [c.key for c in get_settings().monitoring()]
    if not keys or not assets:
        return
    q = (db.query(ZbxDevice.source_key, ZbxDevice.hostid, ZbxDevice.serials_json, ZbxHost.host, ZbxHost.name)
         .outerjoin(ZbxHost, (ZbxHost.source_key == ZbxDevice.source_key) & (ZbxHost.hostid == ZbxDevice.hostid))
         .filter(ZbxDevice.source_key.in_(keys)))
    devs = [{"source": src, "hostid": hid, "host": host, "name": name, "serials": json.loads(sj or "[]")} for src, hid, sj, host, name in q]
    rows = [{"id": a.id, "category": a.category, "device_id": a.device_id, "serial_key": a.serial_key, "serial": a.serial,
             "removed": a.removed, "parent_id": a.parent_id} for a in assets]
    for aid, found in devices.match(rows, devs).items():
        g.cis[ci[aid]]["attrs"]["zabbix"] = found


def _opex(db: Session, g: Graph, host_ci: Dict[Tuple[str, str], Identity]) -> None:
    from ..spend.models import OpexAsset, OpexItem, SpendCategory
    rows = (db.query(OpexItem.code, OpexItem.title, OpexItem.status, OpexItem.end_date, SpendCategory.grp,
                     OpexAsset.serial, OpexAsset.vcenter_key, OpexAsset.host_name)
            .join(OpexAsset, OpexAsset.opex_id == OpexItem.id).join(SpendCategory, SpendCategory.id == OpexItem.category_id))
    by_vc_host: Dict[Tuple[str, str], Identity] = {}
    by_host: Dict[str, List[Identity]] = defaultdict(list)
    for (vc, host), ident in host_ci.items():
        by_vc_host[(vc, host.lower())] = ident
        by_host[host.lower()].append(ident)
    for code, title, status, end, grp, serial, vc, host in rows:
        ident = g.ci("opex_item", "opex", code, title or code,
                     {"code": code, "status": status, "endDate": end.isoformat() if end else None, "group": grp})
        g.key(ident, "opex_code", code)
        sk = usable_serial(serial)
        phys = ("physical_server", "hardware", sk) if sk else None
        if sk and (phys in g.cis or grp == "hw_warranty"):      # only hardware warranties create a server
            phys = _physical(g, sk, "opex")
        if phys in g.cis:
            g.link(ident, phys, "covers", "opex", "strong", {"matchedBy": "serial"})
        elif host:
            hn = host.strip().lower()
            hit = by_vc_host.get((vc, hn)) if vc else None
            if hit is None and not vc and len(by_host.get(hn, [])) == 1:       # no vCenter given: only when unambiguous
                hit = by_host[hn][0]
            if hit:
                g.link(ident, hit, "covers", "opex", "weak", {"matchedBy": "host_name"})


# ---------------------------------------------------------------- build
def collect(db: Session, now: dt.datetime, retire_days: int) -> Graph:
    g = Graph()
    vcs = _fresh_vcenters(db, now, retire_days)
    ds_by_name = _datastores(db, g, vcs)
    vms, host_ci, vm_ci = _inventory(db, g, vcs, ds_by_name)
    _backup(db, g, now, vms, vm_ci)
    cfg = get_settings()      # the VM inputs (one net_iface read) are only needed when a matching source is configured
    vm_in = _vm_inputs(db, vms, vm_ci) if source_keys(cfg) or cfg.monitoring() else {}
    _endpoint(db, g, vm_ci, vm_in, now)
    _std_agents(db, g, vm_in, now)
    _zabbix(db, g, vm_in)
    _hardware(db, g, now, retire_days)
    _dc_assets(db, g)
    _opex(db, g, host_ci)
    return g


def build_all(db: Session, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """Rebuild the registry; returns counters (also logged and recorded in metric_points kind "cmdb")."""
    with _lock:
        started = time.monotonic()
        now = now or utcnow()
        days = max(1, int(get_settings().cmdb_retire_days))
        g = collect(db, now, days)
        ids, ci_n = registry.upsert_cis(db, g.cis, now)
        _store_matches(db, g, ids, now)
        _store_std_matches(db, g)
        db.commit()
        key_n = registry.set_keys(db, {ids[i]: k for i, k in g.keys.items() if i in ids} |
                                  {cid: set() for i, cid in ids.items() if i not in g.keys})
        db.commit()
        links = {(ids[a], ids[b], rel): d for (a, b, rel), d in g.links.items() if a in ids and b in ids}
        link_n = registry.set_links(db, links, now)
        db.commit()
        retired = registry.retire_unseen(db, now, days)
        db.commit()
        from ..owners.service import invalidate_scope_cache
        invalidate_scope_cache()                        # VM names / uuids of the owner filter may have changed
        seconds = time.monotonic() - started
        out = {"cis": len(ids), "links": len(links), "ciInserted": ci_n["inserted"], "ciUpdated": ci_n["updated"],
               "keysInserted": key_n["inserted"], "keysDeleted": key_n["deleted"], "linksInserted": link_n["inserted"],
               "linksDeleted": link_n["deleted"], "retired": retired, "seconds": round(seconds, 3)}
        metrics.record(db, "cmdb", [("build", "seconds", seconds), ("build", "cis", len(ids)), ("build", "links", len(links))], at=now)
        db.commit()
        return out
