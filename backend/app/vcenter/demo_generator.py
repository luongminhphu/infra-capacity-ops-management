"""
Synthetic inventory generator used when a vCenter is configured with DEMO=true
(see .env.example). Lets the app be evaluated end-to-end — login, live "sync",
Executive/Technical views, compliance engine, historical trend — before real
vCenter credentials are wired in. Clearly surfaced in the UI as demo data.
"""
import datetime
import hashlib
import random
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

from ..config import VCenterConfig
from ..shared.identity import norm_naa
from ..timeutil import iso_z
from . import vm_changes

CLUSTER_PLAN = [
    # (cluster, hosts, cores/host, RAM GB/host, sockets, vendor/model, ESXi version/build, cpu model)
    ("PROD-CLUSTER-A", 6, 40, 512, 2, ("Dell Inc.", "PowerEdge R750"), ("8.0.2", "22380479"), "Intel(R) Xeon(R) Gold 6338 CPU @ 2.00GHz"),
    ("PROD-CLUSTER-B", 4, 32, 384, 2, ("Dell Inc.", "PowerEdge R740"), ("7.0.3", "21930508"), "Intel(R) Xeon(R) Gold 6226R CPU @ 2.90GHz"),
    ("DR-CLUSTER", 3, 24, 256, 2, ("HPE", "ProLiant DL380 Gen10"), ("7.0.3", "21930508"), "Intel(R) Xeon(R) Gold 5118 CPU @ 2.30GHz"),
]

# Guest OS mix (weight, guestId, configured guestFullName, Tools guestFullName, guestFamily)
GUEST_OS_PLAN = [
    (26, "windows2019srvNext_64Guest", "Microsoft Windows Server 2019 (64-bit)", "Microsoft Windows Server 2019 (64-bit)", "windowsGuest"),
    (16, "windows2022srvNext_64Guest", "Microsoft Windows Server 2022 (64-bit)", "Microsoft Windows Server 2022 (64-bit)", "windowsGuest"),
    (8, "windows9Server64Guest", "Microsoft Windows Server 2016 (64-bit)", "Microsoft Windows Server 2016 (64-bit)", "windowsGuest"),
    (4, "windows8Server64Guest", "Microsoft Windows Server 2012 R2 (64-bit)", "Microsoft Windows Server 2012 R2 (64-bit)", "windowsGuest"),
    (5, "windows9_64Guest", "Microsoft Windows 10 (64-bit)", "Microsoft Windows 10 (64-bit)", "windowsGuest"),
    (3, "windows11_64Guest", "Microsoft Windows 11 (64-bit)", "Microsoft Windows 11 (64-bit)", "windowsGuest"),
    (12, "rhel8_64Guest", "Red Hat Enterprise Linux 8 (64-bit)", "Red Hat Enterprise Linux 8.8 (Ootpa)", "linuxGuest"),
    (10, "ubuntu64Guest", "Ubuntu Linux (64-bit)", "Ubuntu 22.04.3 LTS", "linuxGuest"),
    (4, "oracleLinux8_64Guest", "Oracle Linux 8 (64-bit)", "Oracle Linux Server 8.9", "linuxGuest"),
    (4, "vmwarePhoton64Guest", "VMware Photon OS (64-bit)", "VMware Photon OS (64-bit)", "linuxGuest"),
    (3, "other4xLinux64Guest", "Other 4.x or later Linux (64-bit)", None, None),
    (2, "otherGuest64", "Other (64-bit)", None, None),
    (3, "windows2019srvNext_64Guest", "Microsoft Windows Server 2019 (64-bit)", None, None),  # tools not running → config evidence only
]


def _seeded_random(key: str) -> random.Random:
    seed = int(hashlib.sha256(key.encode()).hexdigest(), 16) % (2 ** 32)
    return random.Random(seed)


# Dell service tags are 7 characters from digits + consonant-heavy letters (no vowels → no words).
_TAG_ALPHABET = "0123456789BCDFGHJKLMNPQRSTVWXYZ"


def demo_service_tag(host_name: str) -> str:
    """Stable 7-character Dell-style service tag for a demo host (derived from the name only, so it does
    not consume the inventory's random stream). DC-asset / Opex demo rows can reuse it for a serial match."""
    n = int(hashlib.sha256(f"svctag/{host_name}".encode()).hexdigest(), 16)
    out = []
    for _ in range(7):
        n, r = divmod(n, len(_TAG_ALPHABET))
        out.append(_TAG_ALPHABET[r])
    return "".join(out)


def demo_host_identity(vcenter_key: str, platform: str, vendor: str, host_name: str) -> Dict[str, Any]:
    """serial / hwUuid as each platform's collector reports them: vCenter → service tag (Dell) or
    serial (HPE) + BIOS uuid; Nutanix → node serial, no uuid; Proxmox → nothing."""
    if platform == "proxmox":
        return {"serial": None, "hwUuid": None}
    tag = demo_service_tag(host_name)
    serial = tag if str(vendor).startswith("Dell") else f"CZJ{tag}"     # HPE serials: 10 characters "CZJ…"
    if platform == "nutanix":
        return {"serial": f"NX{tag}", "hwUuid": None}
    return {"serial": serial, "hwUuid": str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{vcenter_key}/host/{host_name}"))}


# Owner sources of the demo (G2b): folder per project (weight, folder, System attribute, Owner attribute).
# About 1 VM in 4 also carries the "System" / "Owner" custom attributes; ~8 % stay in "Discovered virtual machine".
DEMO_PROJECTS = [
    (24, "/Projects/CoreBanking/App", "Core Banking", "lead.corebanking@hsc.example"),
    (10, "/Projects/CoreBanking/DB", "Core Banking", "lead.corebanking@hsc.example"),
    (14, "/Projects/Payments/Gateway", "Thanh toán", "lead.payments@hsc.example"),
    (8, "/Projects/Payments/Batch", "Thanh toán", "lead.payments@hsc.example"),
    (14, "/Projects/Web", "Website", "lead.web@hsc.example"),
    (12, "/Projects/DataWarehouse", "Kho dữ liệu", "lead.dwh@hsc.example"),
    (10, "/Shared/Internal", "Ứng dụng nội bộ", "lead.internal@hsc.example"),
    (8, "/Discovered virtual machine", None, None),
]
DEMO_POOLS = {"/Projects/DataWarehouse": "RP-Analytics", "/Projects/Web": "RP-Web"}


def demo_owner_sources(vcenter_key: str, vm_name: str, platform: str, infra_vm: bool) -> Dict[str, Any]:
    """folderPath / resourcePool / customAttrs of a demo VM, stable per name (own hash: the seeded inventory
    stream is not touched). Proxmox / Nutanix have no vCenter folders or custom attributes."""
    if platform != "vmware":
        return {"folderPath": None, "resourcePool": None, "customAttrs": {}}
    if infra_vm:
        return {"folderPath": "/Infrastructure/VMware", "resourcePool": None, "customAttrs": {}}
    h = int(hashlib.sha256(f"owner/{vcenter_key}/{vm_name}".encode()).hexdigest(), 16)
    pick, total = h % 100, 0
    for weight, folder, system, owner in DEMO_PROJECTS:
        total += weight
        if pick < total:
            break
    attrs: Dict[str, str] = {}
    if system and (h >> 8) % 4 == 0:
        attrs["System"] = system
    if owner and (h >> 12) % 5 == 0:
        attrs["Owner"] = owner
    return {"folderPath": folder, "resourcePool": DEMO_POOLS.get(folder), "customAttrs": attrs}


def collect_inventory(cfg: VCenterConfig) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    rnd = _seeded_random(cfg.key)
    # Slow time-based drift so repeated polls show gentle organic growth in the
    # trend charts instead of static flat lines.
    drift = (time.time() / 86400.0) % 30  # 0..30 "day" cycle

    host_rows: List[Dict[str, Any]] = []
    vm_rows: List[Dict[str, Any]] = []

    os_weights = [g[0] for g in GUEST_OS_PLAN]
    platform = getattr(cfg, "platform", "vmware")
    tag = {"proxmox": "pve", "nutanix": "ahv"}.get(platform, "esx")
    for cluster, host_count, cores_per_host, ram_per_host_gb, sockets, (vendor, model), (esxi_ver, esxi_build), cpu_model in CLUSTER_PLAN:
        if platform == "proxmox":
            esxi_ver, esxi_build = "Proxmox VE 8.2.4", "faa83925c9641325"
        elif platform == "nutanix":
            (vendor, model), (esxi_ver, esxi_build) = ("Nutanix", "NX-3170-G8"), ("AHV 10.0 · AOS 6.10", "6.10")
        for hi in range(host_count):
            host_name = f"{cfg.key}-{cluster}-{tag}{hi + 1:02d}"
            host_rows.append({
                "cluster": cluster,
                "host": host_name,
                "cores": float(cores_per_host),
                "cpuMhz": 2400.0,
                "ramGB": float(ram_per_host_gb),
                "cpuUsagePctRaw": round(20 + rnd.random() * 40, 1),
                "ramUsagePctRaw": round(25 + rnd.random() * 45, 1),
                "status": "connected",
                "vendor": vendor, "model": model, "esxiVersion": esxi_ver, "esxiBuild": esxi_build,
                "cpuModel": cpu_model, "cpuSockets": sockets, "cpuThreads": cores_per_host * 2,
                "clusterHa": True, "clusterDrs": cluster != "DR-CLUSTER",
                **demo_host_identity(cfg.key, platform, vendor, host_name),
            })

        vm_count = int(host_count * rnd.uniform(6, 10))
        for vi in range(vm_count):
            host_name = f"{cfg.key}-{cluster}-{tag}{rnd.randint(1, host_count):02d}"
            is_on = rnd.random() > 0.08
            vcpu = rnd.choice([2, 2, 4, 4, 4, 8, 8, 16])
            ram_gb = rnd.choice([4, 8, 8, 16, 16, 32, 64])
            # Allocation (vCPU/RAM) stays fixed per VM like a real vCenter — any change
            # there is a genuine resize. The slow drift only nudges *usage* so trend
            # charts still move gently between polls.
            growth = 1 + (drift / 30.0) * 0.15  # up to +15% usage growth over the cycle
            cpu_usage = max(0.5, rnd.gauss(18, 14) * growth) if is_on else 0
            idle_days = round(rnd.uniform(0, 75), 1) if is_on and cpu_usage < 8 else None
            power_off_days = round(rnd.uniform(1, 180), 1) if not is_on else None
            prov_gb = round(ram_gb * rnd.uniform(2, 6), 1)
            vm_name = f"{cfg.key}-{cluster.lower()}-vm-{vi + 1:03d}"
            _, guest_id, guest_full, tools_full, tools_family = rnd.choices(GUEST_OS_PLAN, weights=os_weights)[0]
            tools_running = is_on and tools_full is not None
            if guest_id == "vmwarePhoton64Guest":
                vm_name = f"{cfg.key}-{cluster.lower()}-{rnd.choice(['vcsa', 'vrops', 'nsx-mgr', 'vrli'])}-{vi + 1:02d}"
            vm_rows.append({
                "cluster": cluster,
                "host": host_name,
                "vm": vm_name,
                # Stable per VM (not per cluster/host) like vCenter's instanceUuid.
                "instanceUuid": str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{cfg.key}/{vm_name}")),
                "powerState": "Powered On" if is_on else "Powered Off",
                "isPoweredOn": is_on,
                "ipAddress": f"10.{rnd.randint(10,60)}.{rnd.randint(0,255)}.{rnd.randint(2,254)}",
                "vcpu": float(vcpu),
                "ramGB": float(ram_gb),
                "diskProvGB": prov_gb,
                "diskUsedGB": round(prov_gb * rnd.uniform(0.3, 0.85), 1),
                "datastore": f"DS-{cluster}-{rnd.randint(1,3):02d}",
                "datastoreCount": 1,
                "cpuUsagePctRaw": round(cpu_usage, 1) if is_on else 0.0,
                "ramUsagePctRaw": round(min(98.0, max(2, rnd.gauss(35, 15) * growth)), 1) if is_on else 0.0,
                "lastActivityDays": idle_days,
                "powerOffDays": power_off_days,
                "guestId": guest_id,
                "guestFullName": guest_full,
                "toolsGuestFullName": tools_full if tools_running else None,
                "toolsGuestFamily": tools_family if tools_running else None,
                "toolsStatus": "guestToolsRunning" if tools_running else ("guestToolsNotRunning" if is_on else "guestToolsNotRunning"),
                "guestHostname": (vm_name.upper() if tools_running else None),
                **demo_owner_sources(cfg.key, vm_name, platform, guest_id == "vmwarePhoton64Guest"),
            })

    demo_net(cfg.key, host_rows, vm_rows)
    return host_rows, vm_rows


DEMO_IDRAC_CLASH = "10.30.10.11"        # first demo iDRAC (hardware/demo_generator): also a guest IP → finding I02


def _demo_mac(seed: str) -> str:
    h = hashlib.sha1(seed.encode()).hexdigest()
    return "00:50:56:" + ":".join(h[i:i + 2] for i in (0, 2, 4))


def demo_net(vc_key: str, host_rows: List[Dict[str, Any]], vm_rows: List[Dict[str, Any]]) -> None:
    """NICs the way vcenter/client.vm_nics / host_vnics report them. VM: primary NIC = ipAddress, every 10th VM a
    second NIC; on purpose (correlation demo): the 2nd powered-on VM also holds the 1st one's IP (I01) and the 3rd
    holds the first iDRAC address (I02). Host: vmk0 management + vmk1 vMotion (the 2nd host has another MTU: X14)."""
    for i, h in enumerate(host_rows):
        n = int(hashlib.sha1(f"{vc_key}/{h['host']}".encode()).hexdigest()[:4], 16)
        h["vnics"] = [{"nic": "vmk0", "mac": _demo_mac(f"{h['host']}/vmk0"), "ip": f"10.10.{n % 200}.{10 + i % 240}", "mtu": 1500, "roles": ["management"]},
                      {"nic": "vmk1", "mac": _demo_mac(f"{h['host']}/vmk1"), "ip": f"10.11.{n % 200}.{10 + i % 240}", "mtu": 1500 if i == 1 else 9000, "roles": ["vmotion"]}]
    on = [v for v in vm_rows if v["isPoweredOn"]]
    for i, v in enumerate(vm_rows):
        nics = [{"nic": "VM Network", "mac": _demo_mac(v["instanceUuid"]), "ips": [v["ipAddress"]] if v["isPoweredOn"] else []}]
        if i % 10 == 9:
            nics.append({"nic": "Backup Network", "mac": _demo_mac(v["instanceUuid"] + "/2"),
                         "ips": [f"172.16.{i % 250}.{20 + i % 200}"] if v["isPoweredOn"] else []})
        v["nics"] = nics
    if len(on) >= 3 and vc_key == "vc1":
        on[1]["nics"].append({"nic": "Clone Network", "mac": _demo_mac(on[1]["instanceUuid"] + "/c"), "ips": [on[0]["ipAddress"]]})
        on[2]["nics"].append({"nic": "Mgmt Network", "mac": _demo_mac(on[2]["instanceUuid"] + "/m"), "ips": [DEMO_IDRAC_CLASH]})


def collect_network(host_rows: List[Dict[str, Any]], vm_rows: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """vcenter/network.read shape, and the port group / VLAN on the cards of demo_net. Each host: vSwitch0 (management, vMotion) + dvSwitch-PROD
    (VMs) + one spare NIC. VLAN 100 = the demo IPAM's server VLAN; on purpose every 12th VM sits in VLAN 110 (differs from the IPAM), "Clone
    Network" is a trunk, the first host has one link down (X13) and the 3rd lacks "PG-LEGACY-40", which the first VM of the 1st host uses (X12)."""
    from .network import _on, access_vlan
    pg = lambda kind, host, name, switch, vlan, **kw: {"kind": kind, "host": host, "name": name, "switch": switch,      # noqa: E731
                                                      **dict(zip(("vlanType", "vlanId", "vlan"), vlan)), "promiscuous": False, "macChanges": False, "forged": False,
                                                      "active": ["Uplink 1", "Uplink 2"], "standby": [], **kw}
    dvs = {p["name"]: p for p in (pg("dvs", "", "PG-SERVER-100", "dvSwitch-PROD", access_vlan(100)), pg("dvs", "", "PG-SERVER-110", "dvSwitch-PROD", access_vlan(110)),
                                  pg("dvs", "", "PG-BACKUP-20", "dvSwitch-PROD", access_vlan(20)), pg("dvs", "", "PG-MGMT-30", "dvSwitch-PROD", access_vlan(30)),
                                  pg("dvs", "", "PG-TRUNK", "dvSwitch-PROD", ("trunk", None, "100-199"), promiscuous=True, forged=True))}
    switches, std = [], []
    for i, h in enumerate(host_rows):
        nic = lambda n, mbps=25000: {"device": f"vmnic{n}", "mac": _demo_mac(f"{h['host']}/vmnic{n}"), "mbps": mbps,      # noqa: E731
                                     **({"neighbor": f"SW-DC-{'AB'[n % 2]}{1 + i // 10}", "neighborPort": f"Ethernet1/{1 + (i * 2 + n) % 48}", "proto": "LLDP"}
                                        if mbps else {"neighbor": None, "neighborPort": None, "proto": None})}
        switches += [{"host": h["host"], "kind": "std", "name": "vSwitch0", "mtu": 1500, "version": None, "hinted": True, "uplinks": [nic(0), nic(1)]},
                     {"host": h["host"], "kind": "dvs", "name": "dvSwitch-PROD", "mtu": 9000, "version": "7.0.3", "hinted": True, "uplinks": [nic(2), nic(3, 0 if i == 0 else 25000)]},
                     {"host": h["host"], "kind": "none", "name": "", "mtu": None, "version": None, "hinted": True, "uplinks": [nic(4, 0)]}]
        own = [pg("std", h["host"], name, "vSwitch0", access_vlan(v), active=["vmnic0"], standby=["vmnic1"]) for name, v in (("Management Network", 10), ("vMotion", 11))]
        std += own + ([] if i == 2 else [pg("std", h["host"], "PG-LEGACY-40", "vSwitch0", access_vlan(40), active=["vmnic0"], standby=["vmnic1"])])
        for n, p in zip(h["vnics"], own):
            n.update(_on(p))
    by_nic = {"Backup Network": "PG-BACKUP-20", "Clone Network": "PG-TRUNK", "Mgmt Network": "PG-MGMT-30"}
    for i, v in enumerate(vm_rows):
        for n in v["nics"]:
            n.update(_on(dvs[by_nic.get(n["nic"]) or ("PG-SERVER-110" if i % 12 == 5 else "PG-SERVER-100")]), connected=v["isPoweredOn"])
    legacy = next((v for i, v in enumerate(vm_rows) if v["isPoweredOn"] and v["host"] == host_rows[0]["host"] and i % 12 != 5), None) if host_rows else None
    if legacy:
        legacy["nics"][0].update(_on(next(p for p in std if p["name"] == "PG-LEGACY-40")))
    return {"switches": switches, "portgroups": std + list(dvs.values())}


# ---------------------------------------------------------------- operational extras (vcenter/extras.py shape)
DEMO_NFS_HOST = "10.20.0.11"            # data LIF of the demo NetApp SVM


def demo_backing(vc_key: str, ds_name: str, ds_type: str) -> Dict[str, Any]:
    """Storage correlation keys of a demo datastore, built the way the arrays expose them (storage/demo_generator
    builds the matching volumes): VMFS on Pure → naa.624a9370 + serial, on NetApp → naa.600a0980 + hex(serial)."""
    h = hashlib.sha1(f"{vc_key}/{ds_name}".encode()).hexdigest()
    if ds_type == "NFS":
        return {"naa": [], "nfsHost": DEMO_NFS_HOST, "nfsPath": "/" + ds_name.lower().replace("-", "_")}
    if int(h[-1], 16) % 3:                       # ~2/3 on Pure, 1/3 on NetApp
        return {"naa": ["naa.624a9370" + h[:24]], "nfsHost": None, "nfsPath": None}
    return {"naa": ["naa.600a0980" + h[:12].upper().encode().hex()], "nfsHost": None, "nfsPath": None}


def _demo_ds_key(i: int) -> str:
    """Demo datastore key by position in the sorted name list (shared by collect_extras and the file scan)."""
    return f"datastore-{1000 + i}"


def _demo_ds_type(i: int) -> str:
    return "NFS" if i % 4 == 3 else "VMFS"


def _demo_vm_datastores(cfg: VCenterConfig, vm_rows: List[Dict[str, Any]], by_ds: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """VM → datastore rows (vcenter/extras.vm_datastores shape). About 1 VM in 7 (by name) also has a disk on a second datastore of
    its cluster, on the other vendor when there is one; sets its datastoreCount and the datastore's VM count."""
    names = sorted(by_ds)
    keys = {n: _demo_ds_key(i) for i, n in enumerate(names)}
    vendor = {n: (demo_backing(cfg.key, n, _demo_ds_type(i))["naa"] or ["nfs"])[0][:12] for i, n in enumerate(names)}
    out = []
    for v in vm_rows:
        first, used = v["datastore"], v["diskUsedGB"]
        h = int(hashlib.sha256(f"ds2/{cfg.key}/{v['vm']}".encode()).hexdigest(), 16)
        others = [n for n in names if n != first and by_ds[n]["cluster"] == v["cluster"]]
        others = [n for n in others if vendor[n] != vendor[first]] or others
        hops = [(first, used)]
        if h % 7 == 0 and others:
            second = others[(h >> 8) % len(others)]
            hops = [(first, used * 0.7), (second, used * 0.3)]
            by_ds[second]["vms"] += 1
        v["datastoreCount"] = len(hops)
        out += [{"vm": v["vm"], "instanceUuid": v.get("instanceUuid"), "key": keys[n], "usedGB": round(gb, 1)} for n, gb in hops]
    return out


def collect_paths(host_rows: List[Dict[str, Any]], datastores: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Every host sees every VMFS LUN of its cluster over 4 paths; also fills each datastore's `hosts`. The story, in the first
    cluster of 3+ hosts with VMs on VMFS: its third host lost half the paths (one LUN three of four), its last one lacks a mount."""
    since = iso_z(datetime.datetime.utcnow() - datetime.timedelta(hours=2))
    of: Dict[str, List[str]] = {}
    for h in host_rows:
        of.setdefault(h["cluster"], []).append(h["host"])
    luns: Dict[str, List[str]] = {}
    for d in datastores:
        d["hosts"] = {"on": sorted(n for c in d["clusters"] for n in of.get(c, [])), "off": {}}
        if d["type"] == "VMFS":
            for c in d["clusters"]:
                luns.setdefault(c, []).extend(norm_naa(n) for n in d["naa"])
    out = {n: {k: {"up": 4, "total": 4, "dead": 0} for k in luns.get(c, [])} for c, names in of.items() for n in names}
    story, names = next(((d, names) for c, names in of.items() if len(names) >= 3
                         for d in datastores if d["type"] == "VMFS" and d["vmCount"] and c in d["clusters"]), (None, []))
    if story:
        for i, key in enumerate(sorted(out[names[2]])):
            out[names[2]][key] = {"up": 1 if i == 0 else 2, "total": 4, "dead": 3 if i == 0 else 2, "since": since}
        other = names[-1] if len(names) > 3 else names[0]
        story["hosts"]["on"].remove(other)
        story["hosts"]["off"][other] = {"why": "notMounted", "since": since}
        story["hostCount"] -= 1
    return out


def collect_extras(cfg: VCenterConfig, host_rows: List[Dict[str, Any]], vm_rows: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """Datastores sized from the demo VMs (one nearly full and growing, one at the watch level), VM snapshots
    of various ages (incl. short-lived backup snapshots), a few triggered alarms and two hosts with sensor issues."""
    import datetime as _dt
    rnd = _seeded_random(cfg.key + "/extras")
    drift = (time.time() / 86400.0) % 30
    now = _dt.datetime.utcnow().replace(microsecond=0)
    iso = lambda t: t.isoformat() + "Z"  # noqa: E731
    by_ds: Dict[str, Dict[str, Any]] = {}
    for v in vm_rows:
        d = by_ds.setdefault(v["datastore"], {"used": 0.0, "prov": 0.0, "vms": 0, "cluster": v["cluster"]})
        d["used"] += v["diskUsedGB"]
        d["prov"] += v["diskProvGB"]
        d["vms"] += 1
    hosts_by_cluster: Dict[str, int] = {}
    for h in host_rows:
        hosts_by_cluster[h["cluster"]] = hosts_by_cluster.get(h["cluster"], 0) + 1
    vmware = getattr(cfg, "platform", "vmware") == "vmware"
    vm_datastores = _demo_vm_datastores(cfg, vm_rows, by_ds) if vmware else None
    datastores = []
    order = sorted(by_ds, key=lambda n: -by_ds[n]["used"])          # the busiest datastores carry the story
    full_name, watch_name = (order + [None, None])[:2]
    for i, (name, d) in enumerate(sorted(by_ds.items())):
        # target fill: the busiest datastore nearly full and growing with the drift cycle, the next at ~86 %
        fill = 0.905 + drift * 0.0015 if name == full_name else 0.86 if name == watch_name else rnd.uniform(0.45, 0.78)
        cap = round(d["used"] / fill, 1)
        ds_type = _demo_ds_type(i)
        datastores.append({
            "key": _demo_ds_key(i), "name": name, "type": ds_type, **demo_backing(cfg.key, name, ds_type),
            "capacityGB": cap, "freeGB": round(max(0.0, cap - d["used"]), 1), "uncommittedGB": round(max(0.0, d["prov"] - d["used"]), 1),
            "accessible": True, "maintenance": "normal", "clusters": [d["cluster"]],
            "hostCount": hosts_by_cluster.get(d["cluster"], 0), "vmCount": d["vms"],
        })
    if datastores:              # a spare LUN left after a migration: Dọn rác hệ thống → Datastore không còn VM
        c = datastores[0]["clusters"][0]
        name = f"DS-{c}-SPARE"
        datastores.append({"key": "datastore-1999", "name": name, "type": "VMFS", **demo_backing(cfg.key, name, "VMFS"),
                           "capacityGB": 2048.0, "freeGB": 2046.4, "uncommittedGB": 0.0, "accessible": True, "maintenance": "normal",
                           "clusters": [c], "hostCount": hosts_by_cluster.get(c, 0), "vmCount": 0})
    snapshots = []
    for v in vm_rows:
        if rnd.random() > 0.09:
            continue
        kind = rnd.random()
        if kind < 0.3:      # backup software snapshot, minutes old
            items = [{"name": "NBU_SNAPSHOT " + v["vm"], "createdAt": iso(now - _dt.timedelta(minutes=rnd.randint(5, 90))),
                      "description": "NetBackup snapshot", "quiesced": True, "depth": 0}]
        else:
            n = 1 if kind < 0.75 else rnd.randint(2, 4)
            age0 = rnd.choice([0.6, 2.5, 5, 12, 26, 48])
            items = [{"name": f"truoc-nang-cap-{k + 1}", "createdAt": iso(now - _dt.timedelta(days=age0 - k * 0.4)),
                      "description": "Snapshot trước khi vá" if k == 0 else "", "quiesced": False, "depth": k} for k in range(n)]
        times = sorted(i["createdAt"] for i in items)
        snapshots.append({"vm": v["vm"], "instanceUuid": v.get("instanceUuid"), "cluster": v["cluster"], "host": v.get("host"),
                          "count": len(items), "oldestAt": times[0], "newestAt": times[-1],
                          "sizeGB": round(v["diskUsedGB"] * rnd.uniform(0.02, 0.6), 1), "items": items})
    host_paths = collect_paths(host_rows, datastores) if vmware else {}
    full = next((x for x in datastores if x["name"] == full_name), None)
    alarms = []
    for h in host_rows:
        if any(x["dead"] for x in host_paths.get(h["host"], {}).values()):
            alarms.append({"key": "alarm-host-path", "entityType": "host", "entity": h["host"], "cluster": h["cluster"],
                           "alarm": "Cannot connect to storage", "status": "yellow", "at": iso(now - _dt.timedelta(hours=2)),
                           "acknowledged": False})
    if full:
        alarms.append({"key": "alarm-ds-1", "entityType": "datastore", "entity": full["name"], "cluster": full["clusters"][0],
                       "alarm": "Datastore usage on disk", "status": "red", "at": iso(now - _dt.timedelta(hours=5)), "acknowledged": False})
    if host_rows:
        h = host_rows[min(1, len(host_rows) - 1)]
        alarms.append({"key": "alarm-host-1", "entityType": "host", "entity": h["host"], "cluster": h["cluster"],
                       "alarm": "Host memory usage", "status": "yellow", "at": iso(now - _dt.timedelta(hours=30)), "acknowledged": False})
        h2 = host_rows[-1]
        alarms.append({"key": "alarm-host-2", "entityType": "host", "entity": h2["host"], "cluster": h2["cluster"],
                       "alarm": "Host hardware power status", "status": "red", "at": iso(now - _dt.timedelta(hours=2)), "acknowledged": False})
    if vm_rows:
        v = vm_rows[3 % len(vm_rows)]
        alarms.append({"key": "alarm-vm-1", "entityType": "vm", "entity": v["vm"], "cluster": v["cluster"],
                       "alarm": "Virtual machine CPU usage", "status": "yellow", "at": iso(now - _dt.timedelta(minutes=40)), "acknowledged": True})
    health = []
    for idx, h in enumerate(host_rows):
        issues = []
        if idx == len(host_rows) - 1:
            issues.append({"kind": "power", "name": "Power Supply 2 Status: Failure detected", "state": "red", "reading": None})
        if idx == 2:
            issues.append({"kind": "fan", "name": "Fan 4 RPM", "state": "yellow", "reading": 1680})
        health.append({"host": h["host"], "cluster": h["cluster"],
                       "overallStatus": "red" if any(i["state"] == "red" for i in issues) else "yellow" if issues else "green",
                       "connection": "connected", "maintenance": False, "issues": issues})
    # same fields as a real read (entity moId + vim type + vCenter instance UUID → vSphere Client link)
    vim_type = {"host": "HostSystem", "vm": "VirtualMachine", "datastore": "Datastore", "cluster": "ClusterComputeResource"}
    for i, a in enumerate(alarms):
        a["entityMoid"] = f"{a['entityType']}-{1001 + i}"
        a["vimType"] = vim_type.get(a["entityType"])
    agent = ({"agent": {"read": sum(1 for v in vm_rows if v["isPoweredOn"]), "missing": 0, "cut": 0, "denied": False}}
             if getattr(cfg, "platform", "vmware") == "proxmox" else {})
    spbm = ("ok" if cfg.key.endswith("1") else "noPermission") if vmware else None      # other vCenters: no permission, no facts
    access = ({"permissions": collect_permissions(cfg, host_rows, vm_rows), "licenses": collect_licenses(cfg, host_rows),
               "network": collect_network(host_rows, vm_rows), "paths": host_paths}
              if vmware else {})
    return {"datastores": datastores, "snapshots": snapshots, "alarms": alarms, "health": health, **agent, **access,
            "vmDatastores": vm_datastores,
            "vcenterUuid": _vc_uuid(cfg), "config": collect_config(host_rows, vm_rows, spbm),
            "product": {"version": "7.0.3", "build": "21477706", "fullName": "VMware vCenter Server 7.0.3 build-21477706"},
            "perf": {**collect_perf(cfg, host_rows, vm_rows, vm_datastores), "cpu": collect_cpu(vm_rows) if vmware else {}}}


# One VM per cause of "Vì sao VM chậm?" (contention/diagnose.py): position among the powered-on VMs → case. The other causes come
# from the general pattern of collect_perf (co-stop, latency) and collect_extras (snapshots).
DEMO_SLOW = {4: "cpuLimit", 30: "memLimit", 38: "netDrop", 55: "busyHost", 69: "numa", 72: "changed", 42: "iopsLimit", 71: "iopsLoose", 60: "poolCpu", 53: "poolRam"}
DEMO_IOPS = {"iopsLimit": 500, "iopsLoose": 5000}        # IOPS limit of their disk: the first VM runs at it, the second is only slow


def _demo_slow(vm_rows: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    on = [v for v in vm_rows if v.get("isPoweredOn")]
    out = {case: on[i] for i, case in DEMO_SLOW.items() if i < len(on)}
    big = next((v for i, v in enumerate(on[:30]) if i >= 4 and i % 9 != 5 and (v.get("vcpu") or 0) >= 4), None)
    peers = [v for i, v in enumerate(on) if i not in DEMO_SLOW and v["cluster"] == out["poolCpu"]["cluster"]] if "poolCpu" in out else []
    out.update({f"poolCpu{n}": v for n, v in enumerate(peers[-2:], 2)})          # one pool behind three VMs (contention/roots.py)
    return {**out, "cpuLimit": big} if big else out              # the limit also holds back a vCPU cut: needs 4 vCPU and 30 days of CPU


def _demo_changed_at(now: datetime.datetime) -> datetime.datetime:
    """The last daily reconfiguration (collect_events) of the "changed" VM, at least an hour ago."""
    day, at = 86400, 60 * 600
    t = now.replace(tzinfo=datetime.timezone.utc).timestamp() - 3600
    return datetime.datetime.fromtimestamp((t - at) // day * day + at, datetime.timezone.utc).replace(tzinfo=None)


def collect_perf(cfg: VCenterConfig, host_rows: List[Dict[str, Any]], vm_rows: List[Dict[str, Any]],
                 vm_datastores: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Contention counters (vcenter/perf.py shape): most VMs quiet, a few with CPU ready / co-stop, balloon, swap or disk latency.
    Stable per VM, with a small wave so the charts move from one sync to the next."""
    import math
    wave = 0.5 + 0.5 * math.sin(time.time() / 3600.0)
    slow = {v["vm"]: case for case, v in _demo_slow(vm_rows).items()}
    vms = []
    for i, v in enumerate(v for v in vm_rows if v.get("isPoweredOn")):
        case = slow.get(v["vm"])
        held = case == "cpuLimit" or (case or "").startswith("poolCpu")          # by a CPU limit, its own or that of its pool
        hot = i % 17 == 4 or case == "numa" or held
        vms.append({"vm": v["vm"], "instanceUuid": v.get("instanceUuid"), "cluster": v["cluster"], "host": v.get("host"), "vcpu": v.get("vcpu"),
                    "readyPct": round(13.5 if i % 41 == 9 else (7.5 + 6 * wave) if hot else 0.4 + (i % 5) * 0.35, 2),
                    "costopPct": round(4.2 + 2 * wave, 2) if hot and (v.get("vcpu") or 0) >= 8 else round(0.1 * (i % 3), 2),
                    "balloonMB": 512.0 if i % 23 == 7 else 0.0, "swappedMB": 128.0 if i % 31 == 11 else 0.0,
                    "latencyMs": round(28 + 30 * wave, 1) if i % 29 == 13 else round(2 + (i % 7) * 0.8, 1),
                    "limitedPct": round(6.3 + wave, 2) if held else 0.0,
                    "activeMB": round(float(v.get("ramGB") or 0) * 1024 * (0.1 + (i % 6) * 0.08), 1),
                    "dropPct": 0.6 if case == "netDrop" else 0.0})
        vms[-1].update({"memLimit": {"balloonPolls": 2}, "poolRam": {"balloonPolls": 2}, "netDrop": {"dropPolls": 2},        # the first sync already is the third in a row
                        "changed": {"hotSince": _demo_changed_at(datetime.datetime.utcnow()) + datetime.timedelta(hours=1)}}.get(case, {}))
    busy = next((v["host"] for v in vm_rows if slow.get(v["vm"]) == "busyHost"), None)
    # LUNs of the VMFS datastores: slow at the array on the first one that holds a slow VM, queued in the host on the others
    lagging = [v["datastore"] for v, p in zip((v for v in vm_rows if v.get("isPoweredOn")), vms) if p["latencyMs"] >= 20]
    luns: Dict[str, Dict[str, List[float]]] = {}
    for i, name in enumerate(sorted({v["datastore"] for v in vm_rows})):
        for naa in demo_backing(cfg.key, name, _demo_ds_type(i))["naa"]:
            ms = [31.5, 0.3] if name in lagging[:1] else [6.0, 24.5] if name in lagging else [round(1.5 + i % 4, 1), 0.1]
            luns.setdefault(next(v["cluster"] for v in vm_rows if v["datastore"] == name), {})[norm_naa(naa)] = ms
    hosts = [{"host": h["host"], "cluster": h["cluster"], "balloonMB": 0.0, "latencyMs": round(3 + (i % 4) * 1.5, 1),
              "cpuPct": 87.5 if h["host"] == busy else h.get("cpuUsagePctRaw"), "luns": luns.get(h["cluster"], {})}
             for i, h in enumerate(host_rows)]
    load = None if vm_datastores is None else _demo_load(cfg, vm_rows, vms, vm_datastores, lagging[:1], slow)
    return {"vms": vms, "hosts": hosts, "cut": 0, "load": load, "loadWhole": sorted({r["ds"] for r in load or []})}


def _demo_load(cfg: VCenterConfig, vm_rows: List[Dict[str, Any]], perf_rows: List[Dict[str, Any]], vm_datastores: List[Dict[str, Any]],
               lagging: List[str], cases: Dict[str, str]) -> List[Dict[str, Any]]:
    """Load per VM × datastore (perf.py `load`). Two stories: on the slow volume another VM floods it, and on an NFS datastore one
    VM alone waits (that VM's `latencyMs` in `perf_rows` is raised when it is not already)."""
    from .perf import vm_key
    names = sorted({v["datastore"] for v in vm_rows})
    ds_name = {_demo_ds_key(i): n for i, n in enumerate(names)}
    nfs = {_demo_ds_key(i) for i, n in enumerate(names) if _demo_ds_type(i) == "NFS" and n not in lagging}
    on = {r["vm"]: r for r in perf_rows}
    pairs = [(on[p["vm"]], p["key"]) for p in vm_datastores if p["vm"] in on]
    noisy = next(((r["vm"], ds) for r, ds in pairs if ds_name[ds] in lagging and r["latencyMs"] < 20 and r["vm"] not in cases), None)
    # an already slow VM first, then one that is flagged anyway: the level counts stay the same
    waits = min((p for p in pairs if p[1] in nfs and p[0]["vm"] not in cases), default=None,
                key=lambda p: (p[0]["latencyMs"] < 20, p[0]["readyPct"] < 5))
    if waits:
        waits[0]["latencyMs"] = max(waits[0]["latencyMs"], 28.0)
    at_limit = next((vm for vm, case in cases.items() if case == "iopsLimit"), None)
    out = []
    for r, ds in pairs:
        h = int(hashlib.sha256(f"load/{cfg.key}/{r['vm']}/{ds}".encode()).hexdigest(), 16)
        iops, mbps, ms = 20 + h % 281, 0.2 + (h >> 16) % 79 / 10, 1 + (h >> 32) % 41 / 10
        if waits and ds == waits[1]:
            ms = 28.0 if r is waits[0] else 2 + (h >> 32) % 21 / 10
        elif ds_name[ds] in lagging:
            ms = 29 + (h >> 32) % 21 / 10
            if noisy == (r["vm"], ds):
                iops, mbps = 5200, 260
            elif r["latencyMs"] >= 20:                       # the VM that waits longest: this volume has its inbox item (LK-4b)
                ms = 55.0
        if r["vm"] == at_limit:
            iops, mbps = 490, 7.6
        out.append({"key": vm_key(r), "ds": ds, "iops": float(iops), "mbps": round(float(mbps), 2), "latencyMs": round(ms, 2)})
    return out


def collect_cpu(vm_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """The last 30 days of CPU load (perf.day_loads shape, one entry per VM), so the demo has right-sizing figures from the first
    sync. Every 9th VM was created 6 days ago; every 10th runs a nightly job on all of its vCPUs,
    every 30th is short of vCPU through the working day; the VM with a CPU limit was held back on every day (contention/hold.py)."""
    import datetime as _dt
    from ..timeutil import to_vn_date
    from .perf import vm_key
    today = to_vn_date(_dt.datetime.utcnow())
    out = {}
    slow = {v["vm"]: case for case, v in _demo_slow(vm_rows).items()}
    for i, v in enumerate(v for v in vm_rows if v.get("isPoweredOn")):
        h = int(hashlib.sha256(vm_key(v).encode()).hexdigest(), 16)
        case = slow.get(v["vm"])
        base = 8 if case in ("cpuLimit", "memLimit") else 92 if i % 10 == 3 else 6 + h % 65        # low only because it is held back
        hot = 0b111111 << 18 if i % 30 == 3 else 0
        held = (1,) if case == "cpuLimit" else ()
        out[vm_key(v)] = {today - _dt.timedelta(days=d): ((1 << 48) - 1, round(base + (h >> d) % 8, 1), hot, *held) for d in range(1, 7 if i % 9 == 5 else 30)}
    return out


def _vc_uuid(cfg: VCenterConfig) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{cfg.key}/vcenter"))


def collect_licenses(cfg: VCenterConfig, host_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """vSphere licenses (vcenter/licenses.py shape): Enterprise Plus (shared by both demo vCenters, same total / used), an unused
    Standard key, a key expiring in 20 days and an evaluation key assigned to one host (the first demo vCenter's last host)."""
    import datetime as _dt
    from ..timeutil import to_iso_utc
    from .licenses import key_ident
    expires = to_iso_utc(_dt.datetime.utcnow().replace(microsecond=0) + _dt.timedelta(days=20))
    # (edition, raw key, name, total, used, expiresAt)
    spec = [("esx.vsphere8EnterprisePlus.cpuPackageCoreLimited", "XXXXX-XXXXX-XXXXX-XXXXX-AB12C", "vSphere 8 Enterprise Plus", 512, 384, None),
            ("esx.vsphere8Standard.cpuPackageCoreLimited", "XXXXX-XXXXX-XXXXX-XXXXX-CD34E", "vSphere 8 Standard", 64, 0, None),
            ("esx.vsphere7EnterprisePlus.cpuPackageCoreLimited", "XXXXX-XXXXX-XXXXX-XXXXX-EF56G", "vSphere 7 Enterprise Plus", 128, 96, expires),
            ("eval", "00000-00000-00000-00000-00000", "Evaluation Mode", 0, 0, None)]
    lics = [{"keyId": kid, "keyTail": tail, "name": name, "editionKey": ed, "costUnit": "" if is_eval else "core",
             "total": total, "used": used, "expiresAt": exp, "eval": is_eval}
            for ed, raw, name, total, used, exp in spec for kid, tail, is_eval in [key_ident(ed, raw)]]
    ent_id, ev_id = lics[0]["keyId"], lics[3]["keyId"]
    hosts = [h["host"] for h in host_rows]
    eval_host = hosts[-1] if cfg.key.endswith("1") and len(hosts) > 1 else None
    assigns = [{"entityId": f"host-{21 + i}", "entityName": h, "kind": "host", "keyId": ev_id if h == eval_host else ent_id}
               for i, h in enumerate(hosts)]
    assigns.append({"entityId": _vc_uuid(cfg), "entityName": cfg.key, "kind": "vcenter", "keyId": ent_id})
    return {"licenses": lics, "assignments": assigns}


def collect_permissions(cfg: VCenterConfig, host_rows: List[Dict[str, Any]], vm_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Roles + permissions (vcenter/permissions.py shape): built-in roles, three custom roles (VM operator and Backup
    Operator = tier B, one with Authorization.ModifyPermissions = tier A), solution user / group / ICO account on the
    root, an AD user with Admin on a cluster, an AD group, a tier-A user on the root and a NoAccess entry. The second
    demo vCenter's ICO session also holds a right outside System.* (finding V01). With datastore scanning on (R2) the ICO
    account gets a Read-Only + Datastore.Browse role instead of ReadOnly (allowed, no V01)."""
    users = [u for u in DEMO_USERS if "\\" in u] or [DEMO_USERS[0]]
    first = host_rows[0] if host_rows else {}
    cluster = first.get("cluster") or "PROD-CLUSTER-A"
    host = first.get("host") or "esxi-01.demo.local"
    vm = (vm_rows[0]["vm"] if vm_rows else "demo-vm-01")
    dc = "DC-HSC"
    base = int(hashlib.sha256(f"{cfg.key}/perm".encode()).hexdigest(), 16)
    uid = str(uuid.UUID(int=base % (1 << 128)))
    vm_ops = ["VirtualMachine.Interact.PowerOn", "VirtualMachine.Interact.PowerOff", "VirtualMachine.State.CreateSnapshot",
              "VirtualMachine.Config.Settings"]
    roles = [
        {"id": -1, "name": "Admin", "privileges": ["System.Anonymous", "System.View", "System.Read",
                                                                          "Authorization.ModifyPermissions", "Authorization.ModifyRoles"]},
        {"id": -2, "name": "ReadOnly", "privileges": ["System.Anonymous", "System.View", "System.Read"]},
        {"id": -3, "name": "View", "privileges": ["System.Anonymous", "System.View"]},
        {"id": -5, "name": "NoAccess", "privileges": []},
        {"id": -6, "name": "NoCryptoAdmin",
         "privileges": ["System.Anonymous", "System.View", "System.Read", "Authorization.ModifyPermissions"]},
        {"id": 1001, "name": "VM-Operator", "privileges": ["System.Anonymous", "System.View", "System.Read", *vm_ops]},
        {"id": 1002, "name": "Backup Operator",
         "privileges": ["System.Anonymous", "System.View", "System.Read", "VirtualMachine.Provisioning.GetVmFiles",
                        "VirtualMachine.State.CreateSnapshot", "VirtualMachine.State.RemoveSnapshot"]},
        {"id": 1003, "name": "Security-Admin",
         "privileges": ["System.Anonymous", "System.View", "System.Read", "Authorization.ModifyPermissions", "Authorization.ReassignRolePermissions"]},
        {"id": 1004, "name": "ICO-ReadOnly-Browse",
         "privileges": ["System.Anonymous", "System.View", "System.Read", "Datastore.Browse", "StorageProfile.View"]},
    ]
    browse = bool(getattr(cfg, "ds_scan", False))

    def ent(moid, typ, path, root=False):
        return {"moid": moid, "type": typ, "path": path, "isRoot": root}

    root = ent("group-d1", "Folder", "", True)
    permissions = [
        {"principal": f"VSPHERE.LOCAL\\vpxd-extension-{uid}", "group": False, "roleId": -1, "propagate": True, "entity": root},
        {"principal": "VSPHERE.LOCAL\\Administrators", "group": True, "roleId": -1, "propagate": True, "entity": root},
        {"principal": "VSPHERE.LOCAL\\infra.mon", "group": False, "roleId": 1004 if browse else -2, "propagate": True, "entity": root},
        {"principal": users[0], "group": False, "roleId": -1, "propagate": True,
         "entity": ent("domain-c8", "ClusterComputeResource", f"{dc} / host / {cluster}")},
        {"principal": "CORP\\VM-Operators", "group": True, "roleId": 1001, "propagate": True,
         "entity": ent("datacenter-3", "Datacenter", dc)},
        {"principal": users[-1], "group": False, "roleId": 1003, "propagate": True, "entity": root},
        {"principal": "CORP\\Contractors", "group": True, "roleId": -5, "propagate": False,
         "entity": ent("vm-101", "VirtualMachine", f"{dc} / vm / {vm}")},
        {"principal": "CORP\\Backup-Svc", "group": False, "roleId": 1002, "propagate": False,
         "entity": ent("host-21", "HostSystem", f"{dc} / host / {cluster} / {host}")},
    ]
    return {"user": "VSPHERE.LOCAL\\infra.mon", "roles": roles, "permissions": permissions,
            "icoExtra": (["Datastore.Browse"] if browse else []) + ["StorageProfile.View", "VcIntegrity.lifecycleSoftwareSpecification.Read"] + (["VirtualMachine.Interact.PowerOn"] if cfg.key.endswith("2") else []),
            "icoNote": None}


def _demo_disks(v: Dict[str, Any], ds_key: str, case: Optional[str]) -> List[Dict[str, Any]]:
    """Virtual disks (vcenter/config_facts.py shape): two per VM from 100 GB, one below. By the end of the name: -012 / -018 hold an independent
    disk (the demo NetBackup also backs -012 up with a SQL policy), -024 a physical RDM. The VMs with an IOPS limit have a single disk."""
    size, name = float(v.get("diskProvGB") or 0), v["vm"]
    disk = lambda n, gb, **kw: {"name": f"Hard disk {n}", "gb": round(gb, 1), "type": "thin", "ds": ds_key, **kw}  # noqa: E731
    if case in DEMO_IOPS:
        return [disk(1, size, iopsLimit=DEMO_IOPS[case])]
    extra = {"mode": "independent_persistent", "type": "eager"} if name.endswith(("-vm-012", "-vm-018")) else {"type": "rdmPhysical"} if name.endswith("-vm-024") else {}
    return [disk(1, size * 0.4), disk(2, size * 0.6, **extra)] if size >= 100 or extra else [disk(1, size)]


def _demo_drs_rules(cluster: str, drs: bool, host_rows, vm_rows, now) -> List[Dict[str, Any]]:
    """Two rules a cluster: two VMs of one host to be kept apart (broken since yesterday where DRS is off, switched off elsewhere) and a VM
    bound to one host by a must rule."""
    on: Dict[str, List[str]] = {}
    for v in vm_rows:
        if v["cluster"] == cluster and v.get("isPoweredOn") and v.get("host"):
            on.setdefault(v["host"], []).append(v["vm"])
    hosts = [h["host"] for h in host_rows if h["cluster"] == cluster]
    crowded = next((h for h in hosts if len(on.get(h, [])) > 2), None)
    if len(hosts) < 2 or crowded is None:
        return []
    pair, bound = on[crowded][:2], on[crowded][2]
    broken = {} if drs else {"broken": True, "where": {crowded: pair}, "crowded": False, "since": (now - datetime.timedelta(days=1)).isoformat()}
    return [{"key": 1, "name": "tach-app", "kind": "apart", "on": not drs, "vms": pair, "hosts": [], **broken},
            {"key": 2, "name": "license-host", "kind": "must", "on": True, "vms": [bound], "hosts": [crowded], "broken": False}]


def collect_config(host_rows: List[Dict[str, Any]], vm_rows: List[Dict[str, Any]], spbm: Optional[str] = "ok") -> Dict[str, List[Dict[str, Any]]]:
    """Configuration facts (vcenter/config_facts.py shape) with fixed deviations: SSH on one host, ESXi Shell on another,
    lockdown off, no NTP, no syslog, one cluster with a different ESXi build, HA admission control off, DRS off,
    old VMware Tools / hardware version and a mounted ISO on a few VMs. `spbm` (R4): None = platform without SPBM (no block, no
    facts), "ok" = storage policy deviations, "noPermission" = block without facts."""
    now = datetime.datetime.now(datetime.timezone.utc)
    hosts = []
    first_cluster = host_rows[0]["cluster"] if host_rows else None
    last_of_first = max((i for i, h in enumerate(host_rows) if h["cluster"] == first_cluster), default=-1)
    for i, h in enumerate(host_rows):
        hosts.append({"host": h["host"], "cluster": h["cluster"], "facts": {
            "sshRunning": i == 0, "sshPolicy": "on" if i == 0 else "off", "shellRunning": i == 1, "shellPolicy": "off",
            "lockdown": "lockdownDisabled" if i in (0, 2) else "lockdownNormal",
            "ntpServers": [] if i == 3 else ["ntp1.corp.local", "ntp2.corp.local"], "ntpRunning": i != 3,
            "syslogHost": "" if i == 4 else "udp://syslog.corp.local:514",
            "build": "21424296" if i == last_of_first else str(h.get("esxiBuild") or "24022510"), "version": h.get("esxiVersion"),
            "numaCores": int((h.get("cores") or 0) // (h.get("cpuSockets") or 2)) or None}})
    clusters = []
    for i, c in enumerate(dict.fromkeys(h["cluster"] for h in host_rows)):
        clusters.append({"cluster": c, "facts": {"ha": True, "admissionControl": i != 0, "drs": i != 1,
                                                 "drsBehavior": "partiallyAutomated" if i == 1 else "fullyAutomated",
                                                 "rules": _demo_drs_rules(c, i != 1, host_rows, vm_rows, now)}})
        peers = [h for h in host_rows if h["cluster"] == c]
        if i == 2 and len(peers) > 1 and all(h.get("ramGB") and h.get("cores") for h in peers):       # 10 % kept: less than the largest host
            share = lambda k: round(max(h[k] for h in peers) * 100 / sum(h[k] for h in peers), 1)  # noqa: E731
            clusters[-1]["facts"]["haReserve"] = {"cpuPct": 10, "ramPct": 10, "hostCpuPct": share("cores"), "hostRamPct": share("ramGB")}
    vms = []
    slow = {v["vm"]: case for case, v in _demo_slow(vm_rows).items()}
    ds_keys = {n: _demo_ds_key(i) for i, n in enumerate(sorted({v.get("datastore") or "" for v in vm_rows}))}
    for i, v in enumerate(vm_rows):
        on = bool(v.get("isPoweredOn"))
        vms.append({"vm": v["vm"], "cluster": v["cluster"], "facts": {
            "poweredOn": on, "toolsStatus": "guestToolsNeedUpgrade" if i % 7 == 3 else "guestToolsCurrent",
            "hwVersion": 13 if i % 11 == 5 else 19, "isos": ["[DS01] iso/rhel-9.4.iso"] if on and i % 13 == 6 else []}})
        case = slow.get(v["vm"])
        if spbm:
            vms[-1]["facts"]["disks"] = _demo_disks(v, ds_keys[v.get("datastore") or ""], case)
        if on:
            vms[-1]["facts"].update({"cpuHotAdd": case == "numa" or i % 5 == 0, **{
                "cpuLimit": {"cpuLimitMhz": 2000}, "memLimit": {"memLimitMB": int((v.get("ramGB") or 0) * 512)},
                "changed": {"needsConsolidation": True}}.get(case, {}),
                "stuck": {12: ["pci"], 22: ["vgpu"], 32: ["scsiPhysical"]}.get(i % 60, []), "haOff": i % 37 == 9,
                **({"drsMode": "manual"} if i % 53 == 15 else {}),
                "pools": {**dict.fromkeys(("poolCpu", "poolCpu2", "poolCpu3"), [{"name": "RP-Web", "cpuLimitMhz": 20000, "cpuUsedMhz": 19400}]),
                          "poolRam": [{"name": "RP-Analytics", "memLimitMB": 131072, "memUsedMB": 127900}]}.get(case, [])})
        if spbm == "ok" and (i % 17 == 4 or i % 19 == 7):
            bad = i % 17 == 4
            vms[-1]["facts"].update({
                "policyCompliance": "nonCompliant" if bad else "outOfDate",
                "storagePolicies": ["vSAN Default Storage Policy" if bad else "Gold - Pure"],
                "policyCheckedAt": (now - datetime.timedelta(days=3)).isoformat(), "policyReadAt": now.isoformat()})
    out = {"hosts": hosts, "clusters": clusters, "vms": vms}
    if spbm:
        out["spbm"] = {"status": spbm, "cut": 0}
    return out


DEMO_USERS = ("administrator@vsphere.local", "CORP\\nguyen.van.a", "CORP\\tran.thi.b", "svc-veeam@vsphere.local")


def _demo_resize(old, new) -> Dict[str, Any]:
    return {"changes": [{"key": "vcpu", "from": int(old), "to": int(new)}], "changeState": "resource"}


def collect_events(cfg: VCenterConfig, host_rows: List[Dict[str, Any]], vm_rows: List[Dict[str, Any]], since, until) -> List[Dict[str, Any]]:
    """vCenter events in (since, until], same shape as vcenter/events.parse: per 10-minute bucket a seeded handful of power /
    reconfigure / migrate / maintenance events, and once a day an HA story (host failed → its VMs restarted elsewhere) to show
    incident grouping. Stable per bucket (same ids on every read), so overlapping windows never double-count."""
    import datetime as _dt
    if not vm_rows or not host_rows:
        return []
    since = max(since, until - _dt.timedelta(hours=24))
    step = 600
    slow = _demo_slow(vm_rows)
    out: List[Dict[str, Any]] = []
    for b in range(int(since.replace(tzinfo=_dt.timezone.utc).timestamp()) // step + 1,
                   int(until.replace(tzinfo=_dt.timezone.utc).timestamp()) // step + 1):
        rnd = _seeded_random(f"{cfg.key}/ev/{b}")
        t0 = _dt.datetime.fromtimestamp(b * step, _dt.timezone.utc).replace(tzinfo=None)

        def ev(n, kind, etype, otype, oname, user=None, msg="", **detail):
            msg = vm_changes.describe(detail) if "changeState" in detail else msg
            out.append({"id": b * 10 + n, "at": t0 + _dt.timedelta(seconds=37 * n), "kind": kind, "eventType": etype, "userName": user,
                        "objectType": otype, "objectName": oname, "message": msg, "detail": {"eventType": etype, **detail}})
        if b % 144 == 41:                                           # once a day: one HA failover
            h = rnd.choice(host_rows)
            moved = [v for v in vm_rows if v.get("host") == h["host"]][:2]
            ev(0, "ha_host_failed", "DasHostFailedEvent", "host", h["host"], msg=f"vSphere HA phát hiện host {h['host']} lỗi")
            for n, v in enumerate(moved, 1):
                ev(n, "ha_vm_restarted", "VmRestartedOnAlternateHostEvent", "vm", v["vm"],
                   msg=f"vSphere HA đã khởi động lại {v['vm']} trên host khác", host=h["host"])
            continue
        if b % 144 == 60 and "changed" in slow:                     # once a day: before the VM of DEMO_SLOW got slow (_demo_changed_at)
            v = slow["changed"]
            ev(7, "vm_reconfigured", "VmReconfiguredEvent", "vm", v["vm"], DEMO_USERS[1], **_demo_resize(2, v["vcpu"]))
        if b % 144 == 97:                                           # once a day: a VM cloned / deployed by a person
            v = rnd.choice(vm_rows)
            etype = rnd.choice(("VmClonedEvent", "VmDeployedEvent"))
            ev(5, "vm_created", etype, "vm", v["vm"], rnd.choice(DEMO_USERS), f"Đã tạo VM {v['vm']} ({etype})")
        for n in range(rnd.choice((0, 0, 1, 1, 2))):
            v, user = rnd.choice(vm_rows), rnd.choice(DEMO_USERS)
            kind = rnd.choice(("vm_powered_off", "vm_powered_on", "vm_reconfigured", "vm_migrated", "vm_migrated"))
            if kind == "vm_reconfigured":
                ev(n, kind, "VmReconfiguredEvent", "vm", v["vm"], user, **(
                    {"changes": [{"key": "disk", "op": "add", "gb": 100.0}], "changeState": "resource"} if b % 5 == 0
                    else {"changes": [], "changeState": "other"} if b % 5 == 1 else _demo_resize(v["vcpu"], v["vcpu"] + 2)))
            elif kind == "vm_migrated":
                to = rnd.choice([h for h in host_rows if h["cluster"] == v["cluster"]] or host_rows)["host"]
                ev(n, kind, "DrsVmMigratedEvent", "vm", v["vm"], None, f"DRS di chuyển {v['vm']} sang {to}",
                   fromHost=v.get("host"), toHost=to)
            else:
                ev(n, kind, "VmPoweredOffEvent" if kind == "vm_powered_off" else "VmPoweredOnEvent", "vm", v["vm"], user,
                   f"{v['vm']} {'đã tắt' if kind == 'vm_powered_off' else 'đã bật'}")
    return [x for x in out if since < x["at"] <= until]


# ---------------------------------------------------------------- datastore files (vcenter/dsfiles.py shape, R2)
_GB = 1024 ** 3


def _demo_ds_vms(cfg: VCenterConfig) -> Dict[str, Tuple[str, List[Dict[str, Any]]]]:
    """ds_key → (datastore name, VM rows) with the same keys collect_extras assigns (sorted names, datastore-1000…)."""
    by_ds: Dict[str, List[Dict[str, Any]]] = {}
    for v in collect_inventory(cfg)[1]:
        by_ds.setdefault(v["datastore"], []).append(v)
    return {_demo_ds_key(i): (n, by_ds[n]) for i, n in enumerate(sorted(by_ds))}


def _demo_vm_files(ds: str, v: Dict[str, Any], swap: bool) -> List[Tuple[str, str, int]]:
    d, b = f"[{ds}] {v['vm']}/", v["vm"]
    files = [(d, f"{b}.vmx", 3100), (d, f"{b}.vmdk", 640), (d, f"{b}-flat.vmdk", int(v["diskProvGB"] * _GB)), (d, f"{b}.nvram", 8684)]
    if v["vm"].endswith("1"):                          # running on a snapshot, with change tracking
        files += [(d, f"{b}-000001.vmdk", 420), (d, f"{b}-000001-sesparse.vmdk", _GB), (d, f"{b}-ctk.vmdk", 4 * 1024 ** 2)]
    if swap:
        files.append((d, f"{b}-{hashlib.sha1(b.encode()).hexdigest()[:8]}.vswp", int(v["ramGB"] * _GB)))
    return files


def demo_used(cfg: VCenterConfig, ds_keys: List[str]) -> Dict[str, Dict[str, Any]]:
    return _used(_demo_ds_vms(cfg), ds_keys)


def _used(layout: Dict[str, Tuple[str, List[Dict[str, Any]]]], ds_keys: List[str]) -> Dict[str, Dict[str, Any]]:
    all_vms = [(n, v) for n, vms in layout.values() for v in vms]
    vmx = [f"[{n}] {v['vm']}/{v['vm']}.vmx" for n, v in all_vms]
    dirs = sorted({p[:p.rfind("/") + 1] for p in vmx})
    running = sorted(f"[{n}] {v['vm']}/" for n, v in all_vms if v["isPoweredOn"])
    out = {}
    for k in ds_keys:
        n, vms = layout.get(k, (None, []))
        files = [f"{d}{f}" for v in vms for d, f, _s in _demo_vm_files(n, v, v["isPoweredOn"])]
        out[k] = {"used": sorted({*vmx, *files}), "vmxDirs": dirs, "runningDirs": running, "blocked": None}
    return out


def collect_files(cfg: VCenterConfig, ds_key: str) -> Dict[str, Any]:
    """Files of one demo datastore: every VM's own files (all in `used`) plus the orphan story: a leftover disk and a
    snapshot delta inside registered VM folders, an unregistered VM folder, a copy in progress (1 day old), housekeeping
    folders and a folder with a live .vswp. The stray files sit in folders of running VMs (swap file, log of today). Dates are today minus 40…200 days, stable per datastore key."""
    import datetime as _dt
    layout = _demo_ds_vms(cfg)
    name, vms = layout.get(ds_key, (None, []))
    res = _used(layout, [ds_key])[ds_key]
    if not vms:
        return {"files": [], **res}
    now = _dt.datetime.utcnow().replace(microsecond=0)
    rnd = _seeded_random(f"{cfg.key}/files/{ds_key}")
    iso = lambda days: (now - _dt.timedelta(days=days)).isoformat() + "Z"  # noqa: E731
    ordered = sorted(vms, key=lambda v: (not v["isPoweredOn"], v["vm"]))      # running VMs host the stray files
    v1, v2 = ordered[0], ordered[1 % len(ordered)]
    rows: List[Tuple[str, str, int, str]] = []
    for v in vms:
        age = rnd.randint(10, 60)
        rows += [(d, f, s, iso(age)) for d, f, s in _demo_vm_files(name, v, v["isPoweredOn"])]
        if v["isPoweredOn"]:
            rows.append((f"[{name}] {v['vm']}/", "vmware.log", 200_000, iso(0)))
    d1, d2, old = f"[{name}] {v1['vm']}/", f"[{name}] {v2['vm']}/", lambda: iso(rnd.randint(40, 200))
    rows += [(d1, "old-disk_1.vmdk", 580, old()), (d1, "old-disk_1-flat.vmdk", 80 * _GB, old()),
             (d2, f"{v2['vm']}-000002.vmdk", 420, old()), (d2, f"{v2['vm']}-000002-sesparse.vmdk", 6 * _GB, old())]
    r, t = f"[{name}] retired-app01/", old()
    rows += [(r, "retired-app01.vmx", 3000, t), (r, "retired-app01.vmdk", 600, t), (r, "retired-app01-flat.vmdk", 120 * _GB, t)]
    rows.append((f"[{name}] copy-in-progress/", "copy-in-progress.vmdk", 10 * _GB, iso(1)))
    rows += [(f"[{name}] .sdd.sf/", "fixed-name.sf", 4096, old()), (f"[{name}] .vSphere-HA/", "FDM-heartbeat", 4096, old())]
    o, t = f"[{name}] vm-old-running/", old()
    rows += [(o, "vm-old-running.vmx", 3000, t), (o, "vm-old-running.vmdk", 600, t), (o, "vm-old-running-1a2b3c4d.vswp", 8 * _GB, t)]
    return {"files": [{"folder": d, "name": f, "sizeBytes": s, "modified": m} for d, f, s, m in rows], **res}


def collect_vlcm(cfg: VCenterConfig) -> Dict[str, Any]:
    """vLCM compliance in the shape of vlcm.read (the vAPI JSON goes through the real parser). vc…2: no permission."""
    from . import vlcm
    host_rows, _ = collect_inventory(cfg)
    names = list(dict.fromkeys(h["cluster"] for h in host_rows))
    scan = (datetime.datetime.utcnow() - datetime.timedelta(days=1)).isoformat() + "Z"
    denied, ok = cfg.key.endswith("2"), "COMPLIANT"
    clusters: List[Dict[str, Any]] = []
    for ci, cname in enumerate(names):
        moid = f"domain-c{8 + ci}"
        rows = [h for h in host_rows if h["cluster"] == cname]
        row: Dict[str, Any] = {"moid": moid, "name": cname, "result": "denied" if denied else "ok", "hosts": []}
        clusters.append(row)
        if denied:
            continue
        if ci == 1:
            row["result"] = "noResult"
            continue
        hosts: Dict[str, Any] = {}
        info = {f"host-{ci}{i}": {"name": h["host"]} for i, h in enumerate(rows)}
        unavailable: List[str] = []
        for i, h in enumerate(rows):
            hid, build = f"host-{ci}{i}", int(h["esxiBuild"])
            tgt = f"8.0.3-0.0.{build + 1000}" if ci == 0 and i == 0 else f"8.0.3-0.0.{build}"
            base_ok, hsp_ok = not (ci == 0 and i == 0), not (ci == 0 and i == 1)
            if ci == 0 and i == 3:
                unavailable.append(hid)
                continue
            hosts[hid] = {
                "status": "INCOMPATIBLE" if ci == 0 and i == 2 else ok if base_ok and hsp_ok else "NON_COMPLIANT",
                "impact": "NO_IMPACT" if base_ok and hsp_ok else "MAINTENANCE_MODE_REQUIRED", "scan_time": scan,
                "base_image": {"status": ok if base_ok else "NON_COMPLIANT", "current": {"version": f"8.0.3-0.0.{build}"}, "target": {"version": tgt}},
                "add_on": {"status": ok}, "components": {}, "solutions": {},
                **({"hardware_support": {"com.dell.hsm": {"status": "NON_COMPLIANT", "current": {"pkg": "com.dell.hsm", "version": "DEL.802.0.0-1.0"},
                                                          "target": {"pkg": "com.dell.hsm", "version": "DEL.803.0.0-1.1"}}}} if not hsp_ok else {}),
            }
        payload = {"status": ok if all(x["status"] == ok for x in hosts.values()) else "NON_COMPLIANT", "scan_time": scan,
                   "hosts": hosts, "host_info": info, "unavailable_hosts": unavailable}
        row["hosts"] = vlcm.parse_cluster(payload)
    return {"status": "noPermission" if denied else "ok", "error": None, "clusters": clusters, "skipped": 0}


def demo_vms() -> List[Dict[str, Any]]:
    """VM rows of every demo VMware vCenter — what the other demo sources (monitoring, agents, endpoint) match against."""
    from ..config import get_settings
    out = []
    for vc in get_settings().vcenters():
        if vc.demo and getattr(vc, "platform", "vmware") == "vmware":
            out += collect_inventory(vc)[1]
    return out
