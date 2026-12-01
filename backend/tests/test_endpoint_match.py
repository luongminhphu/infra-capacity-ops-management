from app.endpoint.match import ip_mismatch, match
from app.shared.identity import is_noise_ip, is_noise_mac

NOISE = ["172.17.0.0/16"]


def ep(i, host="", ips=(), macs=(), stale=False, type="server"):
    return {"sourceKey": "s", "endpointId": i, "hostname": host, "type": type, "stale": stale, "ips": list(ips), "macs": list(macs)}


def vm(k, name, ips=(), macs=(), powered=True, vc="vc1", guest="", template=False):
    return {"ciKey": k, "vcenterKey": vc, "name": name, "guestHostname": guest, "powered": powered, "template": template,
            "ips": list(ips), "macs": list(macs)}


def run(eps, vms, **kw):
    kw.setdefault("noise_cidrs", NOISE)
    return match(eps, vms, **kw)


def test_noise():
    assert is_noise_mac("02:42:ac:11:00:02") and is_noise_mac("01:00:5e:00:00:01") and is_noise_mac("00:00:5e:00:01:0a")
    assert is_noise_mac("00:00:00:00:00:00")
    assert not is_noise_mac("52:54:00:12:34:56")
    assert is_noise_ip("172.17.0.1", [__import__("ipaddress").ip_network("172.17.0.0/16")])
    assert is_noise_ip("127.0.0.1") and is_noise_ip("169.254.1.1") and not is_noise_ip("10.1.1.5")


def test_k8s_workers_same_noise_ip_and_mac():
    eps = [ep(f"w{i}", f"k8s-w{i}", ["172.17.0.1"], ["02:42:ac:11:00:02", f"00:50:56:00:00:0{i}"]) for i in (1, 2, 3)]
    vms = [vm(f"c{i}", f"k8s-w{i}", ["172.17.0.1"], ["02:42:ac:11:00:02", f"00:50:56:00:00:0{i}"]) for i in (1, 2, 3)]
    r = run(eps, vms)
    for i in (1, 2, 3):
        x = r[("s", f"w{i}")]
        assert (x["state"], x["ciKey"], x["matchedBy"], x["score"]) == ("matched", f"c{i}", ["mac", "hostname"], 140)


def test_duplicate_name_prefers_powered_vm():
    r = run([ep("a", "app01", ["10.1.1.5"])], [vm("on", "app01", ["10.1.1.5"], vc="vc1"), vm("off", "app01", powered=False, vc="vc2")])
    x = r[("s", "a")]
    assert (x["state"], x["ciKey"], x["score"]) == ("matched", "on", 70)
    assert [c["ciKey"] for c in x["candidates"]] == ["on"]


def test_two_powered_same_name_ambiguous():
    r = run([ep("a", "app01")], [vm("v1", "app01", vc="vc1"), vm("v2", "app01", vc="vc2")])
    x = r[("s", "a")]
    assert x["state"] == "ambiguous" and len(x["candidates"]) == 2 and {c["score"] for c in x["candidates"]} == {40}


def test_ip_only_is_none():
    r = run([ep("a", "other", ["10.1.1.5", "10.1.1.6"])], [vm("v", "app01", ["10.1.1.5", "10.1.1.6"])])
    assert r[("s", "a")]["state"] == "none" and r[("s", "a")]["ciKey"] is None


def test_unique_name_only_matched_medium():
    x = run([ep("a", "app01")], [vm("v", "app01"), vm("w", "db01")])[("s", "a")]
    assert (x["state"], x["ciKey"], x["confidence"], x["score"]) == ("matched", "v", "medium", 40)


def test_kvm_mac_identifies():
    x = run([ep("a", "zzz", macs=["52:54:00:12:34:56"])], [vm("v", "app01", macs=["52:54:00:12:34:56"])])[("s", "a")]
    assert (x["state"], x["matchedBy"], x["confidence"]) == ("matched", ["mac"], "high")


def test_fqdn_high():
    x = run([ep("a", "app01.corp.local")], [vm("v", "vmname", guest="app01.corp.local")])[("s", "a")]
    assert (x["state"], x["score"], x["confidence"]) == ("matched", 60, "high")


def test_workstation_and_computer_match():
    assert run([ep("a", "pc01", type="computer")], [vm("v", "app01")])[("s", "a")]["state"] == "workstation"
    x = run([ep("a", "win10-01", type="computer")], [vm("v", "WIN10-01")])[("s", "a")]
    assert x["state"] == "matched" and x["ciKey"] == "v"


def test_pin_overrides_and_missing_pin():
    eps, vms = [ep("a", "app01")], [vm("v", "app01"), vm("p", "other")]
    x = run(eps, vms, pins={("s", "a"): "p"})[("s", "a")]
    assert (x["state"], x["ciKey"]) == ("pinned", "p")
    x = run(eps, vms, pins={("s", "a"): "gone"})[("s", "a")]
    assert x["state"] == "none" and x["reason"] == "VM đã ghim không còn"


def test_stale_ip_only_none():
    r = run([ep("a", "other", ["10.1.1.5", "10.1.1.6"], stale=True)], [vm("v", "app01", ["10.1.1.5", "10.1.1.6"])])
    assert r[("s", "a")]["state"] == "none"


def test_ipam_adds_only_for_vm_own_ip():
    ipam = {"10.1.1.5": "app01"}
    x = run([ep("a", "app01", ["10.1.1.5"])], [vm("v", "app01", ["10.1.1.5"])], ipam=ipam)[("s", "a")]
    assert x["score"] == 90 and x["matchedBy"] == ["hostname", "ip", "ipam"]
    x = run([ep("a", "app01", ["10.1.1.5"])], [vm("v", "app01", ["10.1.1.9"])], ipam=ipam)[("s", "a")]
    assert x["score"] == 40


def test_ip_mismatch():
    e, v = ep("a", "app01", ["10.1.1.5"]), vm("v", "app01", ["10.1.1.6"])
    assert ip_mismatch(e, v, ["hostname"], NOISE)
    assert not ip_mismatch({**e, "stale": True}, v, ["hostname"], NOISE)
    assert not ip_mismatch(e, vm("v", "app01", ["10.1.1.5", "10.1.1.6"]), ["hostname"], NOISE)
    assert not ip_mismatch(e, v, ["ip"], NOISE)


def test_scale_3000_endpoints_x_8000_vms_under_a_second():
    import time
    vms = [vm(f"k{i}", f"srv{i:05d}", [f"10.{i // 250 % 250}.{i % 250}.1"], [f"00:50:56:{i >> 16 & 255:02x}:{i >> 8 & 255:02x}:{i & 255:02x}"]) for i in range(8000)]
    eps = [ep(f"e{i}", f"srv{i * 2:05d}", [], [f"00:50:56:00:{(i * 2) >> 8 & 255:02x}:{(i * 2) & 255:02x}"]) for i in range(3000)]
    t = time.perf_counter()
    out = run(eps, vms)
    assert time.perf_counter() - t < 1 and sum(r["state"] == "matched" for r in out.values()) == 3000
