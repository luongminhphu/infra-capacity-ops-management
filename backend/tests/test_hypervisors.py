"""Proxmox VE and Nutanix AHV sources: read-only collectors, normalised rows, Settings, demo sync, licensing."""
import pytest

from app import sources
from app.config import VCenterConfig, get_settings
from app.database import SessionLocal
from app.hypervisors import nutanix, proxmox
from app.licensing.assess import host_license_row
from app.models import DataSource, HostSnapshot, SnapshotRun, VmSnapshot
from app.storage import StorageError
from app.storage.http import JsonClient

from test_sources import client  # noqa: F401  (fixture)

GIB = 1024 ** 3


def _cfg(platform="proxmox", **kw):
    base = dict(key="pve-dc1", name="PVE DC1", host="pve01.corp.example", port=8006, username="ico@pve!monitor",
                password="11111111-2222-3333-4444-555555555555", verify_ssl=False, platform=platform)
    base.update(kw)
    return VCenterConfig(**base)


# ---------------------------------------------------------------- Proxmox VE
PVE_NODES = [{"node": "pve01", "status": "online", "cpu": 0.25, "maxcpu": 64, "mem": 200 * GIB, "maxmem": 512 * GIB},
             {"node": "pve02", "status": "offline", "maxcpu": 64, "maxmem": 512 * GIB}]
PVE_STATUS = {"pve01": {"cpuinfo": {"cores": 16, "sockets": 2, "cpus": 64, "mhz": "2800.000", "model": "Intel(R) Xeon(R) Gold 6342"},
                        "memory": {"total": 512 * GIB, "used": 256 * GIB}, "pveversion": "pve-manager/8.2.4/faa83925c9641325"}}
PVE_RES = [
    {"type": "qemu", "vmid": 101, "name": "app01", "node": "pve01", "status": "running", "maxcpu": 4, "cpu": 0.5,
     "maxmem": 8 * GIB, "mem": 4 * GIB, "maxdisk": 100 * GIB, "disk": 0, "template": 0},
    {"type": "lxc", "vmid": 200, "name": "dns01", "node": "pve01", "status": "stopped", "maxcpu": 2,
     "maxmem": 2 * GIB, "maxdisk": 20 * GIB, "disk": 5 * GIB},
    {"type": "qemu", "vmid": 9000, "name": "tpl-ubuntu", "node": "pve01", "status": "stopped", "template": 1},
]
PVE_STORAGE = [
    {"storage": "ceph-vm", "node": "pve01", "shared": 1, "status": "available", "maxdisk": 10240 * GIB, "disk": 4096 * GIB, "plugintype": "rbd"},
    {"storage": "ceph-vm", "node": "pve02", "shared": 1, "status": "available", "maxdisk": 10240 * GIB, "disk": 4096 * GIB, "plugintype": "rbd"},
    {"storage": "local-lvm", "node": "pve01", "shared": 0, "status": "available", "maxdisk": 900 * GIB, "disk": 300 * GIB, "plugintype": "lvmthin"},
]


def test_proxmox_parse_hosts_vms_storage():
    hosts, vms, ex = proxmox.parse("PVE-PROD", PVE_NODES, PVE_STATUS, PVE_RES, PVE_STORAGE)
    h1, h2 = hosts
    assert (h1["cluster"], h1["host"], h1["cores"], h1["cpuSockets"], h1["cpuThreads"], h1["cpuMhz"], h1["ramGB"]) == \
        ("PVE-PROD", "pve01", 32.0, 2, 64, 2800.0, 512.0)
    assert (h1["cpuUsagePctRaw"], h1["ramUsagePctRaw"], h1["status"]) == (25.0, 50.0, "connected")
    assert (h1["esxiVersion"], h1["esxiBuild"]) == ("Proxmox VE 8.2.4", "faa83925c9641325")
    assert (h2["status"], h2["cores"], h2["cpuUsagePctRaw"]) == ("disconnected", 64.0, None)       # offline: /nodes figures
    assert [v["vm"] for v in vms] == ["app01", "dns01"]                                           # template skipped
    app, dns = vms
    assert (app["instanceUuid"], app["vcpu"], app["ramGB"], app["diskProvGB"], app["diskUsedGB"], app["cpuUsagePctRaw"],
            app["ramUsagePctRaw"], app["isPoweredOn"]) == ("qemu/101", 4.0, 8.0, 100.0, 100.0, 50.0, 50.0, True)
    assert (dns["diskUsedGB"], dns["isPoweredOn"], dns["guestId"], dns["cpuUsagePctRaw"]) == (5.0, False, "lxc", None)
    ds = {d["key"]: d for d in ex["datastores"]}
    assert ds["shared/ceph-vm"]["hostCount"] == 2 and ds["shared/ceph-vm"]["capacityGB"] == 10240.0
    assert ds["shared/ceph-vm"]["freeGB"] == 6144.0 and ds["pve01/local-lvm"]["name"] == "local-lvm (pve01)"
    assert [x["overallStatus"] for x in ex["health"]] == ["green", "red"]


def test_proxmox_client_is_get_only_with_api_token(monkeypatch):
    calls = []

    def fake(self, method, path, params=None, headers=None):
        calls.append((method, path, dict(params or {}), self.headers.get("Authorization")))
        data = {"/version": {"version": "8.2.4"}, "/cluster/status": [{"type": "cluster", "name": "PVE-PROD"}],
                "/nodes": PVE_NODES, "/nodes/pve01/status": PVE_STATUS["pve01"], **PVE_CONFIG}
        if path == "/cluster/resources":
            return {"data": PVE_RES if params["type"] == "vm" else PVE_STORAGE}, {}
        return {"data": data[path]}, {}
    monkeypatch.setattr(JsonClient, "request", fake)
    hosts, vms, ex = proxmox.collect(_cfg())
    assert len(hosts) == 2 and len(vms) == 2 and hosts[0]["cluster"] == "PVE-PROD"
    assert {d["key"]: d["vmCount"] for d in ex["datastores"]} == {"shared/ceph-vm": 1, "pve01/local-lvm": 2}
    assert {m for m, *_ in calls} == {"GET"}
    assert calls[0][3] == "PVEAPIToken=ico@pve!monitor=11111111-2222-3333-4444-555555555555"
    assert [p for _, p, *_ in calls].count("/cluster/resources") == 2
    assert sorted(p for _, p, *_ in calls if p.endswith("/config")) == sorted(PVE_CONFIG)  # one config per VM, no template
    calls.clear()
    proxmox.collect(_cfg())
    assert not [p for _, p, *_ in calls if p.endswith("/config")]                      # re-read only after DISK_EVERY_S
    assert "pve02" not in " ".join(p for _, p, *_ in calls)                            # offline node not queried
    assert proxmox.test(_cfg()).startswith("Kết nối thành công: Proxmox VE 8.2.4 · cụm PVE-PROD · 1/2 node online")
    with pytest.raises(StorageError, match="Token ID dạng"):
        proxmox.ProxmoxClient(_cfg(username="root@pam"))


def test_json_client_still_refuses_writes_for_hypervisors():
    from app.hypervisors import http_view
    c = JsonClient(http_view(_cfg()), "https://pve01.corp.example:8006/api2/json", product="Proxmox VE")
    with pytest.raises(StorageError, match="ICO chỉ đọc dữ liệu Proxmox VE"):
        c.request("POST", "/nodes/pve01/qemu/101/status/stop")


PVE_CONFIG = {
    "/nodes/pve01/qemu/101/config": {"scsi0": "ceph-vm:vm-101-disk-0,size=32G", "scsi1": "local-lvm:vm-101-disk-1,size=68G",
                                     "efidisk0": "ceph-vm:vm-101-disk-2,size=1M", "ide2": "local:iso/ubuntu.iso,media=cdrom",
                                     "net0": "virtio=AA:BB:CC:DD:EE:FF,bridge=vmbr0", "boot": "order=scsi0"},
    "/nodes/pve01/lxc/200/config": {"rootfs": "local-lvm:vm-200-disk-0,size=20G", "mp0": "/srv/data,mp=/data", "ostype": "debian"},
}


def test_proxmox_parse_disks():
    assert proxmox.parse_disks(PVE_CONFIG["/nodes/pve01/qemu/101/config"]) == ("ceph-vm", "local", "local-lvm")   # ISO counts, like vCenter
    assert proxmox.parse_disks(PVE_CONFIG["/nodes/pve01/lxc/200/config"]) == ("local-lvm",)
    assert proxmox.parse_disks({"ide2": "none,media=cdrom", "scsi0": "/dev/disk/by-path/pci-0000:00:1f.2-ata-1,size=1T",
                                "unused0": "nfs1:101/vm-101-disk-3.qcow2", "sata0": 5, "scsihw": "virtio-scsi-pci", "scsi": "x:y",
                                "hostpci0": "0000:01:00.0", "ide3": "ceph-vm:vm-101-cloudinit,media=cdrom"}) == ("ceph-vm", "nfs1")
    assert proxmox.parse_disks({"virtio0": "cache=writeback,file=nfs2:1/vm-1-disk-0.raw", "rootfs": "volume=zfs1:subvol-1-disk-0,size=8G",
                                "vmstate": "ceph-vm:vm-1-state-x"}) == ("ceph-vm", "nfs2", "zfs1")
    assert proxmox.parse_disks(None) == () and proxmox.parse_disks([]) == ()


def test_proxmox_vm_count_per_storage():
    disks = {"qemu/101": ("ceph-vm", "local-lvm"), "lxc/200": ("local-lvm",), "qemu/9000": ("ceph-vm",), "qemu/555": ("ceph-vm",)}
    _, vms, ex = proxmox.parse("PVE-PROD", PVE_NODES, PVE_STATUS, PVE_RES, PVE_STORAGE, disks)
    assert {d["key"]: d["vmCount"] for d in ex["datastores"]} == {"shared/ceph-vm": 1, "pve01/local-lvm": 2}   # template / gone vmid not counted
    assert {v["datastore"] for v in vms} == {"UNKNOWN"}                                    # VM datastore left as is (owner, 15/12)
    assert all(d["vmCount"] == 0 for d in proxmox.parse("PVE-PROD", PVE_NODES, PVE_STATUS, PVE_RES, PVE_STORAGE)[2]["datastores"])


class _FakeClient:
    def __init__(self, fail=None):
        self.calls, self.fail = [], fail or {}

    def get(self, path, params=None):
        self.calls.append(path)
        if path in self.fail:
            raise self.fail[path]
        return PVE_CONFIG.get(path, PVE_CONFIG["/nodes/pve01/qemu/101/config"] if "/qemu/" in path else {})


def test_proxmox_read_disks_order_and_cache(monkeypatch):
    res = PVE_RES + [{"type": "qemu", "vmid": 102, "node": "pve02", "template": 0}]
    c = _FakeClient({"/nodes/pve01/lxc/200/config": StorageError("x", status=500)})
    got = proxmox.read_disks(c, res, "k", online={"pve01"}, now=1000.0)
    assert got == {"qemu/101": ("ceph-vm", "local", "local-lvm")}             # failed VM not counted, offline node skipped
    assert "/nodes/pve02/qemu/102/config" not in c.calls and "/nodes/pve01/qemu/9000/config" not in c.calls
    c = _FakeClient()
    assert proxmox.read_disks(c, res, "k", online={"pve01"}, now=1001.0) == {"qemu/101": ("ceph-vm", "local", "local-lvm")}
    assert c.calls == []                                                       # failed one waits DISK_RETRY_S
    assert "lxc/200" in proxmox.read_disks(c, res, "k", online={"pve01"}, now=1000.0 + proxmox.DISK_RETRY_S)
    assert c.calls == ["/nodes/pve01/lxc/200/config"]
    monkeypatch.setattr(proxmox, "DISK_MAX", 1)
    c = _FakeClient()
    proxmox.read_disks(c, res, "k", online={"pve01"}, now=1000.0 + proxmox.DISK_EVERY_S + 5)
    assert c.calls == ["/nodes/pve01/qemu/101/config"]                         # oldest first, capped
    assert proxmox.read_disks(_FakeClient(), res[:1], "k", now=0.0) == {"qemu/101": ("ceph-vm", "local", "local-lvm")}   # gone VMs leave
    assert ("k", "lxc/200") not in proxmox._DISKS


def test_proxmox_read_disks_failing_vm_does_not_block_the_rest():
    res = [{"type": "qemu", "vmid": n, "node": "pve01"} for n in (100, 101)]
    bad = {"/nodes/pve01/qemu/100/config": StorageError("timeout")}            # no HTTP status: stop the round
    c = _FakeClient(bad)
    assert proxmox.read_disks(c, res, "k", now=0.0) == {} and c.calls == ["/nodes/pve01/qemu/100/config"]
    c = _FakeClient(bad)
    assert proxmox.read_disks(c, res, "k", now=300.0) == {"qemu/101": ("ceph-vm", "local", "local-lvm")}
    assert c.calls == ["/nodes/pve01/qemu/101/config"]                         # the failing VM went to the back
    c = _FakeClient({"/nodes/pve01/qemu/100/config": StorageError("x", status=403)})
    proxmox._DISKS.clear()
    proxmox.read_disks(c, res, "k", now=0.0)
    assert c.calls == ["/nodes/pve01/qemu/100/config"]                         # 403: stop


def test_proxmox_read_disks_budget(monkeypatch):
    ticks = iter([0.0, 0.0, proxmox.DISK_BUDGET_S + 1])                        # deadline set, first VM read, then out of time
    monkeypatch.setattr(proxmox.time, "monotonic", lambda: next(ticks))
    c = _FakeClient()
    got = proxmox.read_disks(c, [{"type": "qemu", "vmid": n, "node": "pve01"} for n in (100, 101)], "k", now=0.0)
    assert c.calls == ["/nodes/pve01/qemu/100/config"] and list(got) == ["qemu/100"]


def test_proxmox_client_refuses_config_params_and_other_paths(monkeypatch):
    monkeypatch.setattr(JsonClient, "request", lambda self, m, p, params=None, headers=None: ({"data": {}}, {}))
    c = proxmox.ProxmoxClient(_cfg())
    assert c.get("/nodes/pve01/qemu/101/config") == {}
    for path, params in (("/nodes/pve01/qemu/101/config", {"current": 1}), ("/nodes/pve01/qemu/101/config/x", None),
                         ("/nodes/pve01/storage/local/content", None), ("/nodes/pve01/qemu/abc/config", None)):
        with pytest.raises(StorageError, match="Chặn lời gọi GET"):
            c.get(path, params)


# ---------------------------------------------------------------- Nutanix
NTX_CLUSTER = {"name": "NTX-PROD", "version": "6.10"}
NTX_HOSTS = [{"name": "ntx-01", "uuid": "h1", "num_cpu_cores": 48, "num_cpu_sockets": 2, "num_cpu_threads": 96,
              "cpu_frequency_in_hz": 2600000000, "memory_capacity_in_bytes": 768 * GIB, "cpu_model": "Intel Xeon Gold 6342",
              "hypervisor_full_name": "AHV 10.0", "block_model_name": "NX-3170-G8", "state": "NORMAL",
              "stats": {"hypervisor_cpu_usage_ppm": "312500", "hypervisor_memory_usage_ppm": "650000"}},
             {"name": "ntx-02", "uuid": "h2", "num_cpu_cores": 48, "num_cpu_sockets": 2, "num_cpu_threads": 96,
              "memory_capacity_in_bytes": 768 * GIB, "state": "MAINTENANCE", "stats": {}}]
NTX_VMS = [{"name": "db01", "uuid": "v1", "num_vcpus": 2, "num_cores_per_vcpu": 4, "memory_mb": 32768, "power_state": "on",
            "host_uuid": "h1", "vm_nics": [{"ip_address": "10.0.0.11"}],
            "vm_disk_info": [{"is_cdrom": True, "size": 5 * GIB}, {"is_cdrom": False, "size": 200 * GIB, "storage_container_uuid": "c1"},
                             {"is_cdrom": False, "size": 300 * GIB, "storage_container_uuid": "c1"}]},
           {"name": "off01", "uuid": "v2", "num_vcpus": 1, "num_cores_per_vcpu": 2, "memory_mb": 4096, "power_state": "off", "host_uuid": None}]
NTX_CT = [{"name": "default-container", "storage_container_uuid": "c1",
           "usage_stats": {"storage.user_capacity_bytes": str(20480 * GIB), "storage.user_usage_bytes": str(8192 * GIB)}}]


def test_nutanix_parse():
    hosts, vms, ex = nutanix.parse(NTX_CLUSTER, NTX_HOSTS, NTX_VMS, NTX_CT)
    h1, h2 = hosts
    assert (h1["cluster"], h1["cores"], h1["cpuSockets"], h1["cpuThreads"], h1["cpuMhz"], h1["ramGB"]) == ("NTX-PROD", 48.0, 2, 96, 2600.0, 768.0)
    assert (h1["cpuUsagePctRaw"], h1["ramUsagePctRaw"], h1["vendor"], h1["model"], h1["esxiVersion"]) == \
        (31.2, 65.0, "Nutanix", "NX-3170-G8", "AHV 10.0")
    assert h2["status"] == "maintenance" and h2["cpuUsagePctRaw"] is None and h2["esxiVersion"] == "AHV · AOS 6.10"
    db, off = vms
    assert (db["vcpu"], db["ramGB"], db["diskProvGB"], db["datastore"], db["host"], db["ipAddress"], db["isPoweredOn"]) == \
        (8.0, 32.0, 500.0, "default-container", "ntx-01", "10.0.0.11", True)
    assert (off["vcpu"], off["host"], off["datastore"], off["isPoweredOn"]) == (2.0, None, "UNKNOWN", False)
    d = ex["datastores"][0]
    assert (d["capacityGB"], d["freeGB"], d["vmCount"], d["hostCount"]) == (20480.0, 12288.0, 1, 2)
    assert [x["overallStatus"] for x in ex["health"]] == ["green", "red"]


def test_nutanix_pages_vms_with_get(monkeypatch):
    calls = []
    many = [{"name": f"vm{i}", "uuid": f"u{i}", "num_vcpus": 1, "num_cores_per_vcpu": 1, "memory_mb": 1024, "power_state": "on"}
            for i in range(nutanix.PAGE + 20)]

    def fake(self, method, path, params=None, headers=None):
        calls.append((method, path, dict(params or {})))
        if path == "/vms/":
            off = params["offset"]
            return {"entities": many[off:off + params["length"]], "metadata": {"grand_total_entities": len(many)}}, {}
        return ({"entities": NTX_HOSTS} if path == "/hosts/" else {"entities": NTX_CT} if path == "/storage_containers/"
                else NTX_CLUSTER), {}
    monkeypatch.setattr(JsonClient, "request", fake)
    hosts, vms, _ = nutanix.collect(_cfg("nutanix", port=9440, username="ico_ro", password="pw"))
    assert len(vms) == nutanix.PAGE + 20 and len(hosts) == 2
    assert {m for m, *_ in calls} == {"GET"}
    assert [c[2].get("offset") for c in calls if c[1] == "/vms/"] == [0, nutanix.PAGE]
    with pytest.raises(StorageError, match="role Viewer"):
        nutanix.PrismClient(_cfg("nutanix", username="", password=""))


# ---------------------------------------------------------------- Settings, demo sync, licensing
def _pve(**kw):
    return {"kind": "proxmox", "key": "pve-dc1", "name": "Proxmox DC1", "host": "pve01.corp.example",
            "username": "ico@pve!monitor", "password": "token-secret-123", "verifySsl": False, **kw}


@pytest.fixture()
def clean_runs():
    yield
    db = SessionLocal()
    runs = [r.id for r in db.query(SnapshotRun.id).filter(SnapshotRun.vcenter_key.in_(("pve-demo", "ntx-demo")))]
    for m in (HostSnapshot, VmSnapshot):
        db.query(m).filter(m.run_id.in_(runs or [-1])).delete(synchronize_session=False)
    from app.models import ClusterAggregate, ComplianceFindingSnapshot
    for m in (ClusterAggregate, ComplianceFindingSnapshot):
        db.query(m).filter(m.run_id.in_(runs or [-1])).delete(synchronize_session=False)
    db.query(SnapshotRun).filter(SnapshotRun.id.in_(runs or [-1])).delete(synchronize_session=False)
    db.commit()
    db.close()


def test_sources_api_for_proxmox_and_nutanix(client):
    r = client.post("/api/admin/sources", json=_pve(username="root@pam"))
    assert r.status_code == 400 and "user@realm!tên-token" in r.json()["detail"]
    assert client.post("/api/admin/sources", json=_pve(password="")).json()["detail"].startswith("Cần Token ID và Secret")
    created = client.post("/api/admin/sources", json=_pve()).json()
    assert created["port"] == 8006 and created["hasPassword"] is True and "token-secret-123" not in str(created)
    n = client.post("/api/admin/sources", json={"kind": "nutanix", "key": "ntx-dc1", "name": "Nutanix DC1", "host": "10.0.0.50",
                                               "username": "ico_ro", "password": "pw-123"}).json()
    assert n["port"] == 9440
    # one history family: the same key cannot be used by a vCenter and a Proxmox source
    r = client.post("/api/admin/sources", json={"kind": "vcenter", "key": "pve-dc1", "name": "x", "host": "vc.corp.example",
                                               "username": "a", "password": "b"})
    assert r.status_code == 409 and "nền tảng ảo hoá khác" in r.json()["detail"]
    platforms = {c.key: c.platform for c in get_settings().vcenters()}
    assert platforms["pve-dc1"] == "proxmox" and platforms["ntx-dc1"] == "nutanix"
    assert sources.platform_of("pve-dc1") == "proxmox" and sources.platform_of("import") is None
    vc = {v["key"]: v for v in client.get("/api/vcenters").json()}
    assert vc["pve-dc1"]["platform"] == "proxmox"


def test_demo_proxmox_sync_feeds_capacity_and_skips_vmware_license(client, clean_runs):
    from app.collectors import scheduler
    from app import data_access
    client.post("/api/admin/sources", json=_pve(key="pve-demo", demo=True, username="", password=""))
    cfg = next(c for c in get_settings().vcenters() if c.key == "pve-demo")
    db = SessionLocal()
    try:
        run = scheduler.sync_vcenter(db, cfg)
        assert run.status == "ok" and run.host_count > 0
        hosts, vms, _ = data_access.get_latest_combined(db, ["pve-demo"], include_import=False)
    finally:
        db.close()
    assert hosts and all(h["platform"] == "proxmox" and "-pve" in h["host"] for h in hosts)
    assert all(h["esxiVersion"] == "Proxmox VE 8.2.4" for h in hosts) and vms
    row = host_license_row({**hosts[0], "cores": 32, "cpuSockets": 2}, {"min_cores_per_proc": 8, "min_cores_per_host": 16},
                           {"min_cores_per_cpu": 16}, {"cores_per_cpu_license": 32})
    assert (row["vmwareCores"], row["vmwareLegacyCpuLicenses"], row["wsLicensableCores"]) == (0, None, 32)
    assert "not_vmware" in row["flags"]
    vmw = host_license_row({**hosts[0], "platform": "vmware", "cores": 32, "cpuSockets": 2},
                           {"min_cores_per_proc": 8, "min_cores_per_host": 16}, {"min_cores_per_cpu": 16}, None)
    assert vmw["vmwareCores"] == 32


def test_collector_errors_are_recorded_like_vcenter_failures(client, monkeypatch, clean_runs):
    from app.collectors import scheduler
    from app.vcenter.client import VCenterConnectionError
    monkeypatch.setattr(proxmox, "collect", lambda cfg: (_ for _ in ()).throw(StorageError("pve01:8006 từ chối xác thực (401)")))
    cfg = _cfg(key="pve-demo", name="PVE lỗi")
    db = SessionLocal()
    try:
        with pytest.raises(VCenterConnectionError, match="Không đọc được Proxmox VE 'PVE lỗi'.*401"):
            scheduler.sync_vcenter(db, cfg)
        assert db.query(SnapshotRun).filter_by(vcenter_key="pve-demo", status="error").count() == 1
    finally:
        db.close()


# ---------------------------------------------------------------- Proxmox guest agent (T-36)
def _fx(name):
    import json
    from pathlib import Path
    return json.loads((Path(__file__).parent / "fixtures" / name).read_text())["data"]


def test_parse_agent_net_os_and_lxc():
    from app.licensing.os_classify import classify_vm
    net = proxmox.parse_agent_net(_fx("proxmox_agent_net.json"))
    assert net["ipAddress"] == "10.20.30.40"
    assert net["nics"] == [{"nic": "eth0", "mac": "bc:24:11:aa:bb:cc", "ips": ["2001:db8::10", "10.20.30.40"]}]
    win = proxmox.parse_agent_os(_fx("proxmox_agent_os_windows.json"))
    assert (win["toolsGuestFullName"], win["toolsGuestFamily"], win["toolsStatus"]) == \
        ("Windows Server 2022 Standard", "windowsGuest", "guestToolsRunning")
    assert classify_vm({"vm": "x", **win})["category"] == "windows_server"
    only_id = proxmox.parse_agent_os({"result": {"id": "mswindows"}})        # no pretty-name: Windows, edition unknown
    assert "Windows" in classify_vm({"vm": "x", **only_id})["note"]
    deb = proxmox.parse_agent_os(_fx("proxmox_agent_os_debian.json"))
    assert classify_vm({"vm": "x", **deb})["category"] == "linux"
    lxc = proxmox.parse_lxc_net(_fx("proxmox_lxc_interfaces.json"))
    assert lxc["ipAddress"] == "10.0.0.5" and lxc["nics"][0]["mac"] == "bc:24:11:11:22:33"
    assert proxmox.parse_agent_hostname({"result": {"host-name": "WIN01"}}) == "WIN01"


def test_client_whitelist_refuses_other_agent_commands(monkeypatch):
    sent = []
    monkeypatch.setattr(JsonClient, "request", lambda self, m, p, params=None, headers=None: sent.append((m, p)) or ({"data": {}}, {}))
    c = proxmox.ProxmoxClient(_cfg())
    for bad in ("/nodes/n/qemu/1/agent/file-read", "/nodes/n/qemu/1/agent/exec", "/nodes/n/qemu/x/agent/get-osinfo",
                "/nodes/n;x/qemu/1/agent/get-osinfo", "/nodes/n/qemu/1/status/stop"):
        with pytest.raises(StorageError, match="Chặn"):
            c.get(bad)
    assert sent == []
    c.get("/nodes/pve01/qemu/101/agent/get-osinfo")
    assert sent == [("GET", "/nodes/pve01/qemu/101/agent/get-osinfo")]
    assert c.http.allow("POST", "/access/ticket") is False        # no POST at all, not even a login


class _FakeAgent:
    """Records every path; `fail` maps a path suffix to a StorageError status (0 = timeout, no HTTP status)."""
    def __init__(self, fail=None):
        self.calls, self.fail = [], fail or {}

    def get(self, path):
        self.calls.append(path)
        for suffix, status in self.fail.items():
            if path.endswith(suffix):
                raise StorageError("x", status=status or None)
        if path.endswith("network-get-interfaces"):
            return _fx("proxmox_agent_net.json")
        if path.endswith("get-osinfo"):
            return _fx("proxmox_agent_os_windows.json")
        if path.endswith("get-host-name"):
            return {"result": {"host-name": "WIN01"}}
        return _fx("proxmox_lxc_interfaces.json")


def _vms(n=3, lxc=False):
    return [{"vm": f"v{i}", "host": "pve01", "instanceUuid": f"{'lxc' if lxc else 'qemu'}/{100 + i}", "isPoweredOn": True,
             "ipAddress": None} for i in range(n)]


def test_enrich_reads_agent_missing_denied_and_budget():
    vms, c = _vms(1), _FakeAgent()
    st = proxmox.enrich(c, vms, True, 500, 60)
    assert st == {"read": 1, "missing": 0, "cut": 0, "denied": False}
    assert (vms[0]["ipAddress"], vms[0]["guestHostname"], vms[0]["toolsGuestFamily"]) == ("10.20.30.40", "WIN01", "windowsGuest")
    # agent not running (500): silently missing, no further call for that VM
    vms, c = _vms(1), _FakeAgent({"network-get-interfaces": 500})
    assert proxmox.enrich(c, vms, True, 500, 60) == {"read": 0, "missing": 1, "cut": 0, "denied": False}
    assert len(c.calls) == 1 and not vms[0].get("agentStale")
    # 403: denied, the rest of the QEMU branch is not read (single worker order may race: at most the in-flight ones were sent)
    vms, c = _vms(40), _FakeAgent({"network-get-interfaces": 403})
    st = proxmox.enrich(c, vms, True, 500, 60)
    assert st["denied"] is True and st["read"] == 0 and len(c.calls) < 40 and st["cut"] == 40 and all(v["ipAddress"] is None and "agentStale" not in v for v in vms)
    # timeout (no status): cut, nothing cached → stays None
    proxmox._LAST.clear()
    vms, c = _vms(1), _FakeAgent({"network-get-interfaces": 0})
    assert proxmox.enrich(c, vms, True, 500, 60)["cut"] == 1 and vms[0]["ipAddress"] is None
    # budget 0 → every VM cut, nothing sent; agent switch off → QEMU untouched, LXC read
    vms, c = _vms(5), _FakeAgent()
    assert proxmox.enrich(c, vms, True, 500, 0) == {"read": 0, "missing": 0, "cut": 5, "denied": False} and c.calls == []
    vms, c = _vms(2) + _vms(1, lxc=True), _FakeAgent()
    assert proxmox.enrich(c, vms, False, 500, 60)["read"] == 1 and c.calls == ["/nodes/pve01/lxc/100/interfaces"]
    # max VMs: the overflow is cut
    assert proxmox.enrich(_FakeAgent(), _vms(5), True, 2, 60)["cut"] == 3


def test_collect_survives_agent_timeout_and_only_gets(monkeypatch):
    calls = []

    def fake(self, method, path, params=None, headers=None):
        calls.append((method, path))
        if "/agent/" in path:
            raise StorageError("timeout")
        data = {"/cluster/status": [{"type": "cluster", "name": "P"}], "/nodes": PVE_NODES, "/nodes/pve01/status": PVE_STATUS["pve01"], **PVE_CONFIG}
        return {"data": (PVE_RES if params["type"] == "vm" else PVE_STORAGE) if path == "/cluster/resources" else data[path]}, {}
    monkeypatch.setattr(JsonClient, "request", fake)
    hosts, vms, extras = proxmox.collect(_cfg(agent=True))
    assert len(vms) == 2 and extras["agent"] == {"read": 0, "missing": 0, "cut": 1, "denied": False}
    assert "agentStale" not in vms[0] and {m for m, _ in calls} == {"GET"}
    _, _, off = proxmox.collect(_cfg())                                      # switch off (default): no agent call at all
    assert off["agent"]["cut"] == 0 and sum("/agent/" in p for _, p in calls) == 1


@pytest.fixture(autouse=True)
def _empty_agent_cache():
    proxmox._LAST.clear()
    proxmox._DISKS.clear()
    yield
    proxmox._LAST.clear()
    proxmox._DISKS.clear()


def test_last_good_reading_fills_what_a_round_could_not_read():
    key = "pve-keep"
    two = {"result": [{"name": "eth0", "hardware-address": "BC:24:11:AA:BB:CC",
                       "ip-addresses": [{"ip-address": "10.20.30.40"}, {"ip-address": "10.20.30.41"}]}]}

    class C(_FakeAgent):
        def get(self, path):
            if path.endswith("network-get-interfaces") and "network-get-interfaces" not in self.fail:
                return two
            return super().get(path)

    def run(fail=None):
        vms = _vms(1)
        return vms, proxmox.enrich(C(fail), vms, True, 500, 60, key=key)
    vms, st = run()                                                           # round 1: complete
    assert st["read"] == 1 and vms[0]["nics"][0]["ips"] == ["10.20.30.40", "10.20.30.41"]
    vms, st = run({"network-get-interfaces": 0})                              # round 2: timeout → everything from cache
    assert st["cut"] == 1 and vms[0]["ipAddress"] == "10.20.30.40" and vms[0]["nics"][0]["mac"] == "bc:24:11:aa:bb:cc"
    assert len(vms[0]["nics"][0]["ips"]) == 2 and vms[0]["guestHostname"] == "WIN01" and "agentStale" not in vms[0]
    vms, st = run({"get-osinfo": 500})                                        # partial: fresh IP, OS from cache
    assert st["read"] == 1 and vms[0]["toolsGuestFullName"] == "Windows Server 2022 Standard"
    proxmox._LAST[(key, "qemu/100")] = {f: (ts - 25 * 3600, val) for f, (ts, val) in proxmox._LAST[(key, "qemu/100")].items()}
    vms, st = run({"network-get-interfaces": 0})                              # older than 24 h → not used
    assert vms[0]["ipAddress"] is None and vms[0].get("nics") is None
    vms, st = run({"network-get-interfaces": 403})                            # denied: no cache either
    assert vms[0]["ipAddress"] is None and st["denied"] is True
    proxmox.enrich(_FakeAgent(), [], True, 500, 60, key=key)                  # the VM left the cluster
    assert (key, "qemu/100") not in proxmox._LAST


def test_500_busy_agent_is_stale_and_uses_cache_but_not_running_is_missing():
    busy = StorageError("x", status=500, detail="VM 101 qmp command 'guest-network-get-interfaces' failed - got timeout")
    off = StorageError("x", status=500, detail="QEMU guest agent is not running")
    assert proxmox._outcome(busy) == "stale" and proxmox._outcome(off) == "missing"
    assert proxmox._outcome(StorageError("x", status=500)) == "missing"
    key = "pve-busy"

    class C(_FakeAgent):
        err = None

        def get(self, path):
            if self.err and path.endswith("network-get-interfaces"):
                raise self.err
            return super().get(path)
    vms = _vms(1)
    proxmox.enrich(C(), vms, True, 500, 60, key=key)
    ip = vms[0]["ipAddress"]
    assert ip
    c = C()
    c.err = busy
    vms = _vms(1)
    st = proxmox.enrich(c, vms, True, 500, 60, key=key)
    assert vms[0]["ipAddress"] == ip and st["missing"] == 0
    c.err = off
    vms = _vms(1)
    st = proxmox.enrich(c, vms, True, 500, 60, key=key)
    assert st["missing"] == 1 and vms[0]["ipAddress"] is None


def test_busy_agent_text_in_reason_phrase_counts_as_stale():
    """Older PVE put the error in the HTTP reason phrase, body {"data":null}: still read as a busy agent."""
    import io
    import urllib.error
    from types import SimpleNamespace
    err = urllib.error.HTTPError("https://pve/x", 500, "VM 101 qmp command 'guest-ping' failed - got timeout", {}, io.BytesIO(b'{"data":null}'))
    exc = JsonClient._error(SimpleNamespace(cfg=SimpleNamespace(host="pve"), api_hint=""), err, "/x", "pve")
    assert (exc.status, exc.detail) == (500, '{"data":null}') and "got timeout" in exc.reason
    assert proxmox._outcome(exc) == "stale"


def test_sophos_reads_its_error_text_from_the_body_jsonclient_kept():
    """JsonClient reads the HTTP error body once; Sophos parses it from StorageError.detail (re-reading the stream gives nothing)."""
    import io
    import urllib.error
    from types import SimpleNamespace
    from app.endpoint import sophos
    err = urllib.error.HTTPError("https://x/y", 400, "Bad Request", {}, io.BytesIO(b'{"error":"BadRequest","message":"query too wide"}'))
    exc = JsonClient._error(SimpleNamespace(cfg=SimpleNamespace(host="x"), api_hint=""), err, "/y", "x")
    assert sophos._http_error_text(exc) == "BadRequest"
