"""N2-1: pure rollout maths."""
import datetime as dt

import pytest

from app.capacity import Policy
from app.prechange import calc as pc
from app.rollout import calc as rc

TODAY = dt.date(2026, 12, 11)
VMSA = [
    {"vmsa": "VMSA-2025-0004", "cvss": 9.3, "product": "esxi", "version": "8.0", "fixedBuild": 24585383},
    {"vmsa": "VMSA-2025-0010", "cvss": 7.1, "product": "esxi", "version": "8.0", "fixedBuild": 24674346},
    {"vmsa": "VMSA-2024-0001", "cvss": 8.0, "product": "esxi", "version": "7.0", "fixedBuild": 23307199},
    {"vmsa": "VMSA-2025-0020", "cvss": 6.0, "product": "esxi", "version": "9.0", "fixedBuild": 100},
]
EOGS = [{"product": "esxi", "version": "7.0", "eogs": dt.date(2025, 10, 2), "eotg": None},
        {"product": "esxi", "version": "8.0", "eogs": dt.date(2029, 10, 11), "eotg": None}]


def H(name, ram=512, cluster="c1", ha=True, drs=True, **kw):
    return {"vcenterKey": "vc", "host": name, "cluster": cluster, "cores": 32, "ramGB": ram, "clusterHa": ha, "clusterDrs": drs,
            "esxiVersion": "8.0.3", "esxiBuild": "24000000", **kw}


def V(name, host, ram=16, cluster="c1"):
    return {"vcenterKey": "vc", "vm": name, "host": host, "cluster": cluster, "isPoweredOn": True, "ramGB": ram, "vcpu": 2, "datastore": "ds1"}


def test_vmsa_two_open_same_line_takes_highest_build():
    n = rc.host_needs(H("a"), "esxi", VMSA, EOGS, [], TODAY)
    assert [r["kind"] for r in n["reasons"]] == ["vmsa", "vmsa"]
    assert n["reasons"][0]["text"] == "VMSA-2025-0004 (CVSS 9,3) — vá tới build 24585383"
    assert n["target"]["esxi"] == {"line": "8.0", "build": 24674346}


def test_eogs_line_goes_to_target_line():
    h = H("a", esxiVersion="7.0.3", esxiBuild="22000000")
    n = rc.host_needs(h, "esxi", VMSA, EOGS, [], TODAY, target_line="8.0")
    assert {r["kind"] for r in n["reasons"]} == {"vmsa", "eogs"}
    assert "ESXi 7.0 hết hỗ trợ 02/10/2025" in [r["text"] for r in n["reasons"]]
    assert n["target"]["esxi"] == {"line": "8.0", "build": 24674346}
    assert rc.host_needs(h, "esxi", VMSA, EOGS, [], TODAY)["target"]["esxi"]["line"] is None
    # patched 8.0 host and firmware-only scope: nothing to do
    assert rc.host_needs(H("b", esxiBuild="24674346"), "esxi", VMSA, EOGS, [], TODAY)["reasons"] == []
    assert rc.host_needs(H("a"), "firmware", VMSA, EOGS, [], TODAY)["reasons"] == []


def test_firmware_two_upgrade_one_ok():
    def f(dev, comp, comp_state):
        return {"sourceKey": "ome", "deviceId": dev, "component": comp, "version": "1.0", "baselineVersion": "2.0", "compliance": comp_state, "capturedAt": 1}
    n = rc.host_needs(H("a", esxiBuild="24674346"), "both", VMSA, EOGS, [f(1, "BIOS", "upgrade"), f(1, "iDRAC", "upgrade"), f(1, "NIC", "ok")], TODAY)
    assert n["target"]["firmware"] == [{"sourceKey": "ome", "deviceId": 1, "component": "BIOS", "from": "1.0", "target": "2.0"},
                                       {"sourceKey": "ome", "deviceId": 1, "component": "iDRAC", "from": "1.0", "target": "2.0"}]
    assert n["target"]["esxi"] is None and len(n["reasons"]) == 2


def test_group_and_order():
    assert rc.group_key(H("a")) == ("vc", "c1") and rc.group_key(H("a", cluster=None)) == ("vc", "host:a")
    hs = [H("c"), H("a"), H("b"), H("d")]
    impact = {("vc", "a"): {"crit": 1, "vms": 5}, ("vc", "b"): {"crit": 3, "vms": 9}, ("vc", "c"): {"crit": 3, "vms": 2}}
    assert [h["host"] for h in rc.order_hosts(hs, impact)] == ["d", "c", "b", "a"]


def _cluster(load_vms_per_host, n=4, **kw):
    hosts = [H(f"h{i}", **kw) for i in range(n)]
    vms = [V(f"v{i}-{j}", f"h{i}", ram=load_vms_per_host[1]) for i in range(n) for j in range(load_vms_per_host[0])]
    return hosts, vms


def test_safe_parallel():
    pol = Policy()
    hosts, vms = _cluster((4, 16))              # 256 GB of 2048 -> 3 out still leaves 512 GB
    assert rc.safe_parallel(hosts, hosts, vms, {}, pol, False, {}) == (3, [])
    hosts, vms = _cluster((12, 24))             # 1152 GB: 1 out leaves 1536 (75 %), 2 out leaves 1024 (over)
    k, rs = rc.safe_parallel(hosts, hosts, vms, {}, pol, False, {})
    assert k == 1 and rs == []
    hosts, vms = _cluster((20, 24))             # 1920 GB: even 1 out leaves 1536
    k, rs = rc.safe_parallel(hosts, hosts, vms, {}, pol, False, {})
    assert k == 1 and rs[0]["level"] == "bad"
    hosts, vms = _cluster((4, 16))
    k, rs = rc.safe_parallel(hosts, hosts, vms, {}, pol, True, {})
    assert k == 1 and "vSAN" in rs[0]["text"]
    hosts, vms = _cluster((4, 16), ha=False)
    assert rc.safe_parallel(hosts, hosts, vms, {}, pol, False, {})[0] == 1
    assert rc.safe_parallel(hosts[:1], hosts, vms, {}, pol, False, {}) == (1, [])
    hosts, vms = _cluster((4, 16))
    assert rc.safe_parallel(hosts, hosts, vms, {}, pol, False, {("vc", "ds1"): {"hostCount": 1}})[0] == 1


P = {"startDate": dt.date(2026, 12, 15), "weekdays": [1, 3], "startTime": "22:00", "endTime": "02:00", "minutesPerHost": 90,
     "maxPerNight": 4, "pilot": True}     # 2026-12-15 is a Tuesday


def test_schedule_pilot_and_nights():
    ga = ("vc", "A"), [H(f"a{i}", cluster="A") for i in range(3)], 1
    gb = ("vc", "B"), [H(f"b{i}", cluster="B") for i in range(3)], 1
    out = rc.schedule([ga, gb], P)
    nights = {}
    for r in out:
        nights.setdefault(r["wave"], []).append(r)
    assert [len(nights[w]) for w in sorted(nights)] == [1, 4, 1]
    assert nights[1][0]["host"]["host"] == "a0" and nights[1][0]["night"] == dt.date(2026, 12, 15)
    assert nights[2][0]["night"] == dt.date(2026, 12, 17) and nights[3][0]["night"] == dt.date(2026, 12, 22)
    # 22:00 VN = 15:00Z; slot 2 = 23:30 VN = 16:30Z; ends 90 min later
    a1, a2 = [r for r in nights[2] if r["group"] == ("vc", "A")]
    assert a1["startsAt"] == dt.datetime(2026, 12, 17, 15, 0) and a2["startsAt"] == dt.datetime(2026, 12, 17, 16, 30)
    assert a2["endsAt"] == dt.datetime(2026, 12, 17, 18, 0)


def test_schedule_after_midnight_utc_and_parallel():
    g = ("vc", "A"), [H(f"a{i}", cluster="A") for i in range(4)], 2
    out = rc.schedule([g], {**P, "pilot": False, "startTime": "23:00", "minutesPerHost": 90, "endTime": "04:00"})
    assert len(out) == 4 and {r["wave"] for r in out} == {1}
    assert [r["startsAt"] for r in out] == [dt.datetime(2026, 12, 15, 16, 0)] * 2 + [dt.datetime(2026, 12, 15, 17, 30)] * 2
    out = rc.schedule([(("vc", "A"), [H("x", cluster="A")], 1)], {**P, "pilot": False, "startTime": "23:00", "minutesPerHost": 60, "endTime": "03:00"})
    assert out[0]["startsAt"] == dt.datetime(2026, 12, 15, 16, 0)
    # 00:30 VN of the next day = 17:30Z of the night's date
    out = rc.schedule([(("vc", "A"), [H(f"x{i}", cluster="A") for i in range(2)], 1)],
                      {**P, "pilot": False, "startTime": "23:00", "minutesPerHost": 90, "endTime": "03:00"})
    assert out[1]["startsAt"] == dt.datetime(2026, 12, 15, 17, 30) and out[1]["startsAt"] + dt.timedelta(hours=7) == dt.datetime(2026, 12, 16, 0, 30)


def test_schedule_errors():
    g = [(("vc", "A"), [H("a")], 1)]
    for bad in ({"endTime": "22:00"}, {"minutesPerHost": 300}, {"weekdays": []}):
        with pytest.raises(ValueError):
            rc.schedule(g, {**P, **bad})


def test_wave_capacity():
    pol = Policy()
    hosts, vms = _cluster((20, 24))
    rs = rc.wave_capacity(hosts[:2], hosts, vms, {}, pol)
    assert any(r["level"] in ("bad", "crit") and r["text"].startswith("Cluster c1: ") for r in rs)
    hosts, vms = _cluster((4, 16))
    assert not [r for r in rc.wave_capacity(hosts[:2], hosts, vms, {}, pol) if r["level"] in ("bad", "crit")]
    assert rc.wave_capacity([H("solo", cluster=None)], hosts, vms, {}, pol)[0]["level"] == "warn"


def test_target_hosts_names():
    hs = [H("a"), H("b"), H("c")]
    assert [h["host"] for h in pc.target_hosts({"type": "host", "name": "a", "names": ["a", "c"]}, hs)] == ["a", "c"]
    assert [h["host"] for h in pc.target_hosts({"type": "host", "name": "b"}, hs)] == ["b"]


STARTED = dt.datetime(2026, 12, 15, 15, 0)
LATER = dt.datetime(2026, 12, 16)
FW = {"sourceKey": "ome", "deviceId": 1, "component": "BIOS"}


def _it(esxi=None, fw=None):
    return {"startsAt": STARTED, "target": {"esxi": esxi, "firmware": fw or []}}


def _fw(version="2.0", compliance="ok", at=LATER):
    return [{**FW, "version": version, "compliance": compliance, "capturedAt": at}]


def test_item_status_esxi():
    it = _it({"line": "8.0", "build": 100})
    assert rc.item_status(it, {"esxiVersion": "8.0.3", "esxiBuild": "100"}, [], True)["state"] == "done"
    assert rc.item_status(it, {"esxiVersion": "8.0.3", "esxiBuild": "99"}, [], True)["state"] == "pending"
    assert rc.item_status(it, {"esxiVersion": "7.0.3", "esxiBuild": "999"}, [], True)["state"] == "pending"
    assert rc.item_status(it, None, [], True)["state"] == "unconfirmed"
    assert rc.item_status(it, {"esxiVersion": "8.0.3", "esxiBuild": "abc"}, [], True)["state"] == "unconfirmed"
    assert rc.item_status(_it({"line": None, "build": None}), {"esxiVersion": "8.0.3"}, [], True)["state"] == "unconfirmed"
    assert rc.item_status(_it({"line": "8.0", "build": None}), {"esxiVersion": "8.0.3", "esxiBuild": None}, [], True)["state"] == "done"


def test_item_status_firmware():
    t = [{**FW, "from": "1.0", "target": "2.0"}]
    it = _it(fw=t)
    assert rc.item_status(it, None, _fw(), True)["state"] == "done"
    assert rc.item_status(it, None, _fw("1.0"), True)["state"] == "pending"
    assert rc.item_status(it, None, _fw("1.5", "upgrade"), True)["state"] == "pending"
    assert rc.item_status(it, None, [], True)["state"] == "unconfirmed"
    assert rc.item_status(it, None, _fw(compliance=None), True)["state"] == "unconfirmed"
    assert rc.item_status(it, None, _fw(), False)["state"] == "unconfirmed"
    assert rc.item_status(it, None, _fw(at=dt.datetime(2026, 12, 15)), True)["state"] == "unconfirmed"
    both = _it({"line": "8.0", "build": 100}, t)
    assert rc.item_status(both, {"esxiVersion": "8.0", "esxiBuild": "1"}, [], True)["state"] == "pending"   # pending beats unconfirmed


def test_new_reasons():
    h = H("a", esxiVersion="7.0.3", esxiBuild="22000000")
    fw = [{**FW, "version": "1.0", "baselineVersion": "2.0", "compliance": "upgrade"}]
    now = rc.host_needs(h, "both", VMSA, EOGS, fw, TODAY, target_line="8.0")
    assert rc.new_reasons(now["target"], now) == []
    saved = {"esxi": {"line": "8.0", "build": 100}, "firmware": []}
    assert [r["key"] for r in rc.new_reasons(saved, now)] == ["vmsa:VMSA-2024-0001", "fw:ome|1|BIOS"]


# ---- R5: vLCM compliance as reasons
SCAN = dt.datetime(2026, 12, 14, 18, 0)       # 15/12/2026 01:00 VN → the VN date is the next day
VL = {"status": "NON_COMPLIANT", "baseStatus": "NON_COMPLIANT", "baseCur": "8.0.3-24000000", "baseTgt": "8.0.3-24674346", "addonStatus": None,
      "addonCur": None, "addonTgt": None, "hspStatus": "NON_COMPLIANT", "hspCur": "1.0", "hspTgt": "2.0", "compBad": 0,
      "commit": "c1", "scanTime": SCAN}


def _vl(**kw):
    return {**VL, **kw}


def test_host_needs_vlcm_image_and_hsp_by_scope():
    h = H("a", esxiBuild="24000000")
    esxi = rc.host_needs(h, "esxi", [], [], [], TODAY, vlcm=VL)
    assert [r["key"] for r in esxi["reasons"]] == ["vlcm:image:8.0.3-24674346"]
    assert esxi["reasons"][0]["text"] == "Lệch image vLCM: ESXi 8.0.3-24000000 → 8.0.3-24674346 (kiểm lúc 15/12/2026)"
    assert esxi["target"]["vlcm"] == {"image": "8.0.3-24674346", "commit": "c1"}
    fw = rc.host_needs(h, "firmware", [], [], [], TODAY, vlcm=VL)
    assert [r["key"] for r in fw["reasons"]] == ["vlcm:hsp:2.0"]
    assert fw["reasons"][0]["text"] == "Gói hỗ trợ phần cứng (HSP) 1.0 → 2.0 (kiểm lúc 15/12/2026)"
    both = rc.host_needs(h, "both", [], [], [], TODAY, vlcm=_vl(addonStatus="NON_COMPLIANT", addonCur="a1", addonTgt="a2", compBad=3))
    assert both["reasons"][0]["text"].startswith("Lệch image vLCM: ESXi 8.0.3-24000000 → 8.0.3-24674346; add-on a1 → a2; 3 thành phần (kiểm lúc")
    assert rc.vlcm_keys(both["target"]["vlcm"]) == ["vlcm:image:8.0.3-24674346", "vlcm:hsp:2.0"]
    assert rc.target_text(both["target"]) == "vLCM: image 8.0.3-24674346, HSP 2.0"


def test_host_needs_vlcm_ignored_cases():
    h = H("a", esxiBuild="24000000")
    old = rc.host_needs(h, "both", VMSA, EOGS, [], TODAY, "8.0")
    assert rc.host_needs(h, "both", VMSA, EOGS, [], TODAY, "8.0", vlcm=None) == old and "vlcm" not in old["target"]
    assert rc.host_needs(H("a", esxiBuild="24674346"), "esxi", [], [], [], TODAY, vlcm=VL)["reasons"] == []          # build moved since the scan
    for st in ("INCOMPATIBLE", "UNAVAILABLE", "COMPLIANT"):
        assert rc.host_needs(h, "both", [], [], [], TODAY, vlcm=_vl(status=st))["reasons"] == []
    only_other = rc.host_needs(h, "both", [], [], [], TODAY, vlcm=_vl(baseStatus="COMPLIANT", hspStatus="COMPLIANT"))
    assert only_other["reasons"] == [] and "vlcm" not in only_other["target"]
    assert rc.host_needs(h, "both", [], [], [], TODAY, vlcm=_vl(baseStatus="COMPLIANT", compBad=1))["reasons"][0]["key"].startswith("vlcm:image:")


def _vit(part="image", commit="c1"):
    return {"startsAt": STARTED, "target": {"esxi": None, "firmware": [], "vlcm": {part: "X", "commit": commit}}}


def test_item_status_vlcm():
    ok = {"status": "COMPLIANT", "baseStatus": "COMPLIANT", "addonStatus": None, "compBad": 0, "hspStatus": "COMPLIANT", "hspTgt": "2.0",
          "commit": "c1", "scanTime": LATER}
    it = _vit()
    assert rc.item_status(it, None, [], True, ok) == {"state": "done", "reasons": []}
    assert "ICO chưa có kết quả" in rc.item_status(it, None, [], True, None)["reasons"][0]
    assert rc.item_status(it, None, [], True, {**ok, "scanTime": None})["state"] == "unconfirmed"
    stale = rc.item_status(it, None, [], True, {**ok, "scanTime": STARTED - dt.timedelta(hours=1)})
    assert stale["state"] == "unconfirmed" and "Check compliance" in stale["reasons"][0]
    assert rc.item_status(it, None, [], True, {**ok, "status": "UNAVAILABLE"})["state"] == "unconfirmed"
    assert rc.item_status(it, None, [], True, {**ok, "compBad": 1}) == {"state": "pending", "reasons": ["Image vLCM còn lệch"]}
    old_lag = {**ok, "compBad": 1, "scanTime": STARTED - dt.timedelta(days=3)}                     # still lagging before the slot = work to do
    assert rc.item_status(it, None, [], True, old_lag)["state"] == "pending"
    assert rc.item_status(it, None, [], True, {**ok, "baseStatus": "INCOMPATIBLE"})["state"] == "pending"
    hsp = _vit("hsp")
    assert rc.item_status(hsp, None, [], True, ok)["state"] == "done"
    assert rc.item_status(hsp, None, [], True, {**ok, "hspStatus": "NON_COMPLIANT"})["reasons"] == ["Gói hỗ trợ phần cứng (HSP) còn lệch"]
    assert rc.item_status(hsp, None, [], True, {**ok, "hspStatus": None, "hspTgt": None})["state"] == "done"
    changed = rc.item_status(it, None, [], True, {**ok, "compBad": 1, "commit": "c2"})
    assert changed["reasons"] == ["Image vLCM còn lệch (image đã đổi sau khi lập kế hoạch)"]
    assert rc.item_status(_it(), None, [], True)["state"] == "done"                                           # empty target: as before


def test_new_reasons_vlcm_by_key():
    h = H("a", esxiBuild="24000000")
    now = rc.host_needs(h, "both", [], [], [], TODAY, vlcm=VL)
    assert rc.new_reasons(now["target"], now) == []
    assert [r["key"] for r in rc.new_reasons({"esxi": None, "firmware": [], "vlcm": {"image": "8.0.3-24674346"}}, now)] == ["vlcm:hsp:2.0"]
    assert len(rc.new_reasons({"esxi": None, "firmware": []}, now)) == 2


def test_vlcm_build_and_stale_flag():
    assert rc._vlcm_build("8.0.3-0.35.24280767") == 24280767 and rc._vlcm_build("8.0.3") is None and rc._vlcm_build(None) is None
    lag = {"status": "NON_COMPLIANT", "baseStatus": "NON_COMPLIANT", "baseCur": "8.0.3-0.0.111111", "baseTgt": None, "compBad": 0}
    moved = rc.host_needs(H("a", esxiBuild="222222"), "esxi", [], [], [], TODAY, vlcm=lag)
    assert moved["reasons"] == [] and moved["vlcmStale"] is True                    # build moved after the scan: dropped, counted
    kept = rc.host_needs(H("a", esxiBuild="111111"), "esxi", [], [], [], TODAY, vlcm=lag)
    assert kept["vlcmStale"] is False and kept["reasons"][0]["key"] == "vlcm:image:—"   # no target version: no "None" in the key
    short = rc.host_needs(H("a", esxiBuild="222222"), "esxi", [], [], [], TODAY, vlcm={**lag, "baseCur": "8.0.3"})
    assert short["reasons"] and not short["vlcmStale"]                               # "8.0.3" carries no build: not compared
