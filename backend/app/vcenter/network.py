"""Virtual networking of one vCenter — vSwitch, distributed switch, port group, VLAN, physical NIC — read in the inventory session, read-only.

PropertyCollector reads, in batches; the one per-host call is HostNetworkSystem.QueryNetworkHint (right System.Read), which returns what the
physical switch announces over CDP / LLDP. Never UpdateNetworkConfig, Add* / Update* / Remove* of a vSwitch, port group or NIC.
Row shapes (demo_generator.collect_network returns the same):
  switches:   {host, kind std|dvs|none, name, mtu, version, hinted (neighbours read this round), uplinks: [{device, mac, mbps (0 = link down), driver, neighbor, neighborPort, proto}]}
              kind none = the physical NICs of the host no switch uses
  portgroups: {kind std|dvs, host ('' for dvs), name, switch, vlanType, vlanId, vlan, promiscuous, macChanges, forged, active[], standby[]}
`read` also writes portgroup / vswitch / vlanId / vlan / connected on the host "vnics" and VM "nics" of client.build_rows.
A VLAN set on one port of a distributed switch (override) is not read: the port group's VLAN is shown.
"""
import logging
import random
import time
from typing import Any, Dict, List, Optional, Tuple

from pyVmomi import vim

from ..shared.identity import norm_mac
from .client import MAX_NICS, _moid, _retrieve, _safe_attr
from .extras import retrieve_refs

logger = logging.getLogger(__name__)

HOST_PATHS = ["config.network.vswitch", "config.network.portgroup", "config.network.pnic", "config.network.proxySwitch",
              "configManager.networkSystem"]
HINT_BUDGET_SECONDS = 20
VLAN_TRUNK_ALL = 4095          # on a standard port group: every VLAN reaches the guest
Vlan = Tuple[str, Optional[int], str]      # (type, id, text)
_dvs = vim.dvs.VmwareDistributedVirtualSwitch


def access_vlan(vid: Any) -> Vlan:
    if vid is None:
        return "unknown", None, ""
    vid = int(vid)
    return ("none", None, "") if vid == 0 else ("trunk", None, "0-4094") if vid == VLAN_TRUNK_ALL else ("access", vid, str(vid))


def dvs_vlan(spec: Any) -> Vlan:
    if isinstance(spec, _dvs.VlanIdSpec):
        return access_vlan(spec.vlanId)
    if isinstance(spec, _dvs.TrunkVlanSpec):
        return "trunk", None, ",".join(str(r.start) if r.start == r.end else f"{r.start}-{r.end}" for r in spec.vlanId or [])
    if isinstance(spec, _dvs.PvlanSpec):
        return "pvlan", int(spec.pvlanId), str(spec.pvlanId)
    return "unknown", None, ""


def in_ranges(vlan: Optional[str], vid: int) -> bool:
    """Is `vid` inside a trunk text such as "10,20-30"?"""
    for part in (vlan or "").split(","):
        a, _, b = part.partition("-")
        if a and int(a) <= vid <= int(b or a):
            return True
    return False


def _uplink(p: Any, hint: Any) -> Dict[str, Any]:
    cdp, lldp = _safe_attr(hint, "connectedSwitchPort"), _safe_attr(hint, "lldpInfo")
    neighbor = port = proto = None
    if cdp is not None:
        neighbor, port, proto = _safe_attr(cdp, "systemName") or _safe_attr(cdp, "devId"), _safe_attr(cdp, "portId"), "CDP"
    elif lldp is not None:
        told = {str(_safe_attr(x, "key")): _safe_attr(x, "value") for x in _safe_attr(lldp, "parameter") or []}
        neighbor, port, proto = told.get("System Name") or _safe_attr(lldp, "chassisId"), _safe_attr(lldp, "portId"), "LLDP"
    return {"device": str(_safe_attr(p, "device") or "")[:32], "mac": norm_mac(_safe_attr(p, "mac")), "mbps": int(_safe_attr(p, "linkSpeed", "speedMb") or 0),
            "neighbor": str(neighbor)[:128] if neighbor else None,
            "neighborPort": str(port)[:64] if port else None, "proto": proto}


def _hints(props: Dict[str, Dict[str, Any]], hosts) -> Dict[str, Dict[str, Any]]:
    """host moId → {vmnic: PhysicalNic.NetworkHint} of the connected hosts, within the budget. Optional: an error skips that host, a call that
    ran out of time ends the round (the next host would wait as long). The order is random, so no host is always the one cut;
    a host that was not read keeps its neighbours (correlation/net.store_network)."""
    out: Dict[str, Dict[str, Any]] = {}
    end = time.monotonic() + HINT_BUDGET_SECONDS
    todo = list(props.items())
    random.shuffle(todo)
    for n, (moid, p) in enumerate(todo):
        system = p.get("configManager.networkSystem")
        if system is None or str(_safe_attr(hosts[moid][1].get("summary"), "runtime", "connectionState") or "") != "connected":
            continue
        if time.monotonic() > end:
            logger.info("Network hints: out of time after %d of %d hosts", n, len(props))
            break
        try:
            out[moid] = {str(_safe_attr(h, "device")): h for h in system.QueryNetworkHint() or []}
        except (TimeoutError, ConnectionError, OSError) as exc:
            logger.warning("Network hints stopped (%s)", type(exc).__name__)
            break
        except Exception as exc:  # noqa: BLE001 — the host does not answer this one: no neighbour shown
            logger.info("No network hint for one host (%s)", type(exc).__name__)
    return out


def _std_portgroup(pg: Any, host: str) -> Dict[str, Any]:
    kind, vid, text = access_vlan(_safe_attr(pg, "spec", "vlanId"))
    sec, order = _safe_attr(pg, "computedPolicy", "security"), _safe_attr(pg, "computedPolicy", "nicTeaming", "nicOrder")
    return {"kind": "std", "host": host, "name": str(_safe_attr(pg, "spec", "name") or ""), "switch": _safe_attr(pg, "spec", "vswitchName"),
            "vlanType": kind, "vlanId": vid, "vlan": text, "promiscuous": _safe_attr(sec, "allowPromiscuous"),
            "macChanges": _safe_attr(sec, "macChanges"), "forged": _safe_attr(sec, "forgedTransmits"),
            "active": list(_safe_attr(order, "activeNic") or []), "standby": list(_safe_attr(order, "standbyNic") or [])}


def _dvs_portgroup(props: Dict[str, Any], switches: Dict[str, str]) -> Dict[str, Any]:
    cfg = props.get("config")
    port = _safe_attr(cfg, "defaultPortConfig")
    kind, vid, text = ("nsx", None, "") if _safe_attr(cfg, "backingType") == "nsx" else dvs_vlan(_safe_attr(port, "vlan"))
    sec, order = _safe_attr(port, "securityPolicy"), _safe_attr(port, "uplinkTeamingPolicy", "uplinkPortOrder")
    return {"kind": "dvs", "host": "", "name": str(props.get("name") or ""), "switch": switches.get(_moid(_safe_attr(cfg, "distributedVirtualSwitch"))),
            "vlanType": kind, "vlanId": vid, "vlan": text, "promiscuous": _safe_attr(sec, "allowPromiscuous", "value"),
            "macChanges": _safe_attr(sec, "macChanges", "value"), "forged": _safe_attr(sec, "forgedTransmits", "value"),
            "active": list(_safe_attr(order, "activeUplinkPort") or []), "standby": list(_safe_attr(order, "standbyUplinkPort") or [])}


def _host_switches(host: str, p: Dict[str, Any], hints: Optional[Dict[str, Any]], versions: Dict[str, str]) -> List[Dict[str, Any]]:
    nics = {_safe_attr(n, "key"): _uplink(n, (hints or {}).get(str(_safe_attr(n, "device")))) for n in p.get("config.network.pnic") or []}
    out, used = [], set()
    for kind, name_at, items in (("std", "name", p.get("config.network.vswitch")), ("dvs", "dvsName", p.get("config.network.proxySwitch"))):
        for s in items or []:
            keys = [k for k in _safe_attr(s, "pnic") or [] if k in nics]
            used.update(keys)
            out.append({"host": host, "kind": kind, "name": str(_safe_attr(s, name_at) or ""), "mtu": _safe_attr(s, "mtu"),
                        "version": versions.get(str(_safe_attr(s, "dvsUuid"))) if kind == "dvs" else None, "uplinks": [nics[k] for k in keys]})
    spare = [n for k, n in nics.items() if k not in used]
    out += [{"host": host, "kind": "none", "name": "", "mtu": None, "version": None, "uplinks": spare}] if spare else []
    return [{**s, "hinted": hints is not None} for s in out]


def _card(d: Any, host: str, std: Dict[Tuple[str, str], Dict[str, Any]], dvs: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """Port group of one virtual network card."""
    b = _safe_attr(d, "backing")
    pg = dvs.get(str(_safe_attr(b, "port", "portgroupKey"))) or std.get((host, str(_safe_attr(b, "deviceName"))))
    return {"key": _safe_attr(d, "key"), "nic": str(_safe_attr(d, "deviceInfo", "label") or "")[:64] or None, "mac": norm_mac(_safe_attr(d, "macAddress")),
            "connected": _safe_attr(d, "connectable", "connected"), **_on(pg, _safe_attr(b, "deviceName"))}


def _on(pg: Optional[Dict[str, Any]], name: Any = None) -> Dict[str, Any]:
    """What a card shows of its port group; only the name when the port group itself was not found."""
    if pg is None:
        return {"portgroup": str(name)[:255] if name else None, "vswitch": None, "vlanType": None, "vlanId": None, "vlan": None}
    return {"portgroup": pg["name"], "vswitch": pg["switch"], **{k: pg[k] for k in ("vlanType", "vlanId", "vlan")}}


def merge_cards(nics: List[Dict[str, Any]], cards: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Guest NICs (VMware Tools: name, IPs) + virtual cards (hardware: port group), joined by device key, else MAC (a bond or bridge of the
    guest carries the MAC of its card). A card the guest does not report (powered off, no Tools) is added without an IP."""
    by_key, by_mac = {c["key"]: c for c in cards}, {c["mac"]: c for c in cards if c["mac"]}
    out, used = [], set()
    for n in nics:
        c = by_key.get(n.get("key")) or by_mac.get(n.get("mac"))
        if c:
            used.add(c["key"])
            n = {**n, **{k: v for k, v in c.items() if k not in ("nic", "mac", "key")}}
        out.append(n)
    return out + [{**c, "ips": []} for c in cards if c["key"] not in used][:MAX_NICS]


def read(content, hosts, host_info: Dict[str, Tuple[str, str]], vms, devices: Dict[str, Dict[str, Any]],
         host_rows: List[Dict[str, Any]], vm_rows: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """Switches and port groups; also completes the NICs of host_rows / vm_rows (rows in the order of `hosts` / `vms`, as build_rows made them)."""
    if vms and not devices:       # that read failed: nothing to say about the cards, so the previous round stays
        raise RuntimeError("virtual machine devices were not read")
    props = retrieve_refs(content, [o for o, _ in hosts.values()], vim.HostSystem, HOST_PATHS)
    dvs_o = _retrieve(content, vim.DistributedVirtualSwitch, ["name", "uuid", "summary.productInfo"])
    names = {moid: str(p.get("name") or "") for moid, (_, p) in dvs_o.items()}
    versions = {str(p.get("uuid")): _safe_attr(p.get("summary.productInfo"), "version") for _, p in dvs_o.values()}
    dvs = {str(p.get("key")): _dvs_portgroup(p, names)
           for _, p in _retrieve(content, vim.dvs.DistributedVirtualPortgroup, ["name", "key", "config"]).values()
           if not _safe_attr(p.get("config"), "uplink")}          # the uplink group of the switch carries no VM
    hints = _hints(props, hosts)
    switches: List[Dict[str, Any]] = []
    std: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for moid, p in props.items():
        host = host_info[moid][0] if moid in host_info else moid
        switches += _host_switches(host, p, hints.get(moid), versions)
        for pg in p.get("config.network.portgroup") or []:
            row = _std_portgroup(pg, host)
            std[(host, row["name"])] = row
    for moid, row in zip(hosts, host_rows):
        at = {str(_safe_attr(v, "device")): _safe_attr(v, "spec") for v in hosts[moid][1].get("config.network.vnic") or []}
        for n in row["vnics"]:
            spec = at.get(n["nic"])
            pg = dvs.get(str(_safe_attr(spec, "distributedVirtualPort", "portgroupKey"))) or std.get((row["host"], str(_safe_attr(spec, "portgroup"))))
            n.update(_on(pg, _safe_attr(spec, "portgroup")))
    for moid, row in zip(vms, vm_rows):
        cards = [_card(d, row["host"], std, dvs) for d in devices.get(moid, {}).get("config.hardware.device") or [] if isinstance(d, vim.vm.device.VirtualEthernetCard)]
        row["nics"] = merge_cards(row["nics"], cards)
    return {"switches": switches, "portgroups": list(std.values()) + list(dvs.values())}
