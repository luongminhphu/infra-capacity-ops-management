"""Parity between backend/app/capacity.py and frontend/js/core.js (CLAUDE.md rule 3).

core.js is a browser script, so it is evaluated in Node's `vm` module with a
bare global (only TextEncoder). Its top level only declares constants and
functions, so no DOM is needed for the pure capacity helpers. All JS calls are
batched into a single `node` process per module to keep the suite fast.
"""
import json
import math
import os
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app import capacity  # noqa: E402
from app.capacity import Policy  # noqa: E402

CORE_JS = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "js", "core.js"))

# Reads core.js, evaluates it in a sandbox and answers a JSON list of calls on stdin.
# Non-finite numbers do not survive JSON, so they travel as {"$num": "NaN" | "Infinity" | "-Infinity"}.
RUNNER = r"""
const fs = require('fs');
const vm = require('vm');
const src = fs.readFileSync(process.argv[process.argv.length - 1], 'utf8');
const ctx = vm.createContext({ TextEncoder, console });
vm.runInContext(src + `
;globalThis.__ico = { appState, getStatusForPct, combineStatus, buildCapacityModel,
  buildHostRows, buildClusterRows, buildClusterGroups, buildComplianceFindings, getFilteredCompliance, buildDatastoreRows, findingCode, evaluateHaHeadroom, haHeadroomOf,
  clusterReclaimObj: () => Object.fromEntries(clusterReclaim()) };`, ctx, { filename: 'core.js' });
const api = ctx.__ico;
const dec = (v) => {
  if (Array.isArray(v)) return v.map(dec);
  if (v && typeof v === 'object') {
    if ('$num' in v) return Number(v.$num);
    const o = {}; for (const k of Object.keys(v)) o[k] = dec(v[k]); return o;
  }
  return v;
};
const enc = (v) => {
  if (typeof v === 'number' && !isFinite(v)) return { $num: String(v) };
  if (Array.isArray(v)) return v.map(enc);
  if (v && typeof v === 'object') { const o = {}; for (const k of Object.keys(v)) o[k] = enc(v[k]); return o; }
  return v;
};
const calls = dec(JSON.parse(fs.readFileSync(0, 'utf8')));
const out = calls.map(({ fn, args, policy, hosts, vms, filters, compliance }) => {
  if (filters) Object.assign(api.appState.filters, filters);
  if (compliance) Object.assign(api.appState.compliance, compliance);
  if (policy) Object.assign(api.appState.policy, policy);
  if (hosts) api.appState.hosts = hosts;
  if (vms) api.appState.vms = vms;
  return api[fn](...(args || []));
});
process.stdout.write(JSON.stringify(enc(out)));
"""


def _enc(v):
    if isinstance(v, float) and not math.isfinite(v):
        return {"$num": "NaN" if math.isnan(v) else ("Infinity" if v > 0 else "-Infinity")}
    if isinstance(v, (list, tuple)):
        return [_enc(x) for x in v]
    if isinstance(v, dict):
        return {k: _enc(x) for k, x in v.items()}
    return v


def _dec(v):
    if isinstance(v, list):
        return [_dec(x) for x in v]
    if isinstance(v, dict):
        if set(v) == {"$num"}:
            return float(v["$num"].replace("Infinity", "inf"))
        return {k: _dec(x) for k, x in v.items()}
    return v


def _run_js(calls):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not on PATH")
    proc = subprocess.run([node, "-e", RUNNER, "--", CORE_JS], input=json.dumps(_enc(calls)).encode("utf-8"),
                          capture_output=True, timeout=30)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    return _dec(json.loads(proc.stdout.decode("utf-8")))


def _num_equal(a, b):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        if math.isnan(a) or math.isnan(b):
            return math.isnan(a) and math.isnan(b)
        return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)
    return a == b


# --- fixtures --------------------------------------------------------------

def _host(name, cores, ram, cluster):
    return {"host": name, "cluster": cluster, "cores": cores, "ramGB": ram, "vcenterKey": "vc1"}


def _vm(name, host, cluster, vcpu, ram, on=True, prov=0.0, used=0.0, ds="DS1"):
    return {"vm": name, "host": host, "cluster": cluster, "vcpu": vcpu, "ramGB": ram, "isPoweredOn": on,
            "diskProvGB": prov, "diskUsedGB": used, "datastore": ds, "vcenterKey": "vc1"}


FIXTURES = {
    # Skill worked example: 50 % CPU, 87.9 % RAM.
    "worked_example": (
        [_host("esx01", 32, 512, "CL1"), _host("esx02", 32, 512, "CL1")],
        [_vm("a", "esx01", "CL1", 192, 450, prov=500, used=300), _vm("b", "esx02", "CL1", 192, 450, prov=500, used=420)],
        {"cpuOvercommitMax": 6, "ramOvercommitMax": 1.0, "htFactor": 2},
    ),
    # Powered-off VMs, uneven hosts, custom policy, two clusters.
    "mixed_power_two_clusters": (
        [_host("h1", 24, 384, "PROD"), _host("h2", 40, 768, "PROD"), _host("h3", 16, 256, "DR")],
        [_vm("v1", "h1", "PROD", 96, 300), _vm("v2", "h2", "PROD", 200, 700, on=False, prov=900, used=850),
         _vm("v3", "h2", "PROD", 130, 512.5, prov=100, used=10), _vm("v4", "h3", "DR", 70, 260)],
        {"cpuOvercommitMax": 4, "ramOvercommitMax": 1.2, "htFactor": 1},
    ),
    # Over threshold (crit) and exactly at the 100 % band.
    "over_and_exact": (
        [_host("x1", 10, 100, "HOT"), _host("x2", 10, 100, "HOT")],
        [_vm("big", "x1", "HOT", 121, 100), _vm("small", "x2", "HOT", 1, 99)],
        {"cpuOvercommitMax": 6, "ramOvercommitMax": 1.0, "htFactor": 2},
    ),
    # Zero capacity: everything NaN / NA, never Infinity.
    "zero_capacity": (
        [_host("z1", 0, 0, "EMPTY")],
        [_vm("orphan", "z1", "EMPTY", 4, 8)],
        {"cpuOvercommitMax": 6, "ramOvercommitMax": 1.0, "htFactor": 2},
    ),
}

STATUS_PCTS = [-1.0, 0.0, 49.99, 50.0, 79.999, 80.0, 80.0001, 89.99, 90.0, 99.99, 100.0, 100.0000001, 100.01, 150.0,
               float("nan"), float("inf"), float("-inf")]
STATUS_BANDS = [(80, 100), (50, 80), (80, 90)]

COMBOS = [["ok", "warn"], ["warn", "bad"], ["bad", "crit", "ok"], ["na", "ok"], ["na", "bad"], ["na", "na"], ["ok"]]
LABELS = {"crit": "VƯỢT NGƯỠNG", "bad": "CẢNH BÁO", "warn": "THEO DÕI", "ok": "AN TOÀN", "na": "NA"}

FINDING_TUPLES = [
    ("host_cpu", "CL-PROD", "esx01.lab.local", "vc1"),
    ("host_ram", "CL-PROD", "esx01.lab.local", ""),
    ("overcommit_cpu", "Cụm Hà Nội", "Cụm Hà Nội", ""),
    ("overcommit_ram", "CL|pipe", "x", None),
    ("vm_idle", "Cụm Đà Nẵng", "Máy chủ kế toán – bản sao", "vc-hn"),
    ("vm_off", None, None, None),
    ("vm_overprovision", "c", "VM 😀 emoji", "vc2"),
    ("brand_new_type", "c", "e", "v"),
]

MODEL_KEYS = ["hostCount", "vmCount", "poweredOnCount", "poweredOffCount", "totalCores", "totalLogicalCores",
              "htFactor", "totalRamGB", "provStorageGB", "usedStorageGB", "usedVcpu", "usedRamGB", "freeCores",
              "freeLogicalCores", "freeRamGB", "freeStorageGB", "cpuPct", "ramPct", "storagePct", "cpuOvercommit",
              "ramOvercommit"]


def _py_policy(p):
    return Policy(cpu_overcommit_max=p["cpuOvercommitMax"], ram_overcommit_max=p["ramOvercommitMax"],
                  ht_factor=p["htFactor"])


def _build_calls():
    calls, index = [], {}

    def add(key, call):
        index[key] = len(calls)
        calls.append(call)

    for band in STATUS_BANDS:
        for pct in STATUS_PCTS:
            add(("status", band, repr(pct)), {"fn": "getStatusForPct", "args": [pct, *band]})
    for combo in COMBOS:
        add(("combine", tuple(combo)), {"fn": "combineStatus", "args": [{"text": LABELS[c], "cls": c} for c in combo]})
    for name, (hosts, vms, pol) in FIXTURES.items():
        add(("model", name), {"fn": "buildCapacityModel", "args": [hosts, vms], "policy": pol})
        add(("hosts", name), {"fn": "buildHostRows", "policy": pol, "hosts": hosts, "vms": vms})
        add(("clusters", name), {"fn": "buildClusterRows", "policy": pol, "hosts": hosts, "vms": vms})
    for t in FINDING_TUPLES:
        add(("finding", t), {"fn": "findingCode", "args": list(t)})
    ds_vms = [_vm("d1", "h", "C", 1, 1, prov=100, used=75, ds="DS-75"),
              _vm("d2", "h", "C", 1, 1, prov=100, used=87, ds="DS-87"),
              _vm("d3", "h", "C", 1, 1, prov=100, used=95, ds="DS-95")]
    add(("datastores",), {"fn": "buildDatastoreRows", "hosts": [], "vms": ds_vms})
    return calls, index, ds_vms


@pytest.fixture(scope="module")
def js():
    calls, index, ds_vms = _build_calls()
    results = _run_js(calls)
    return {"get": lambda key: results[index[key]], "ds_vms": ds_vms}


# --- tests -----------------------------------------------------------------

@pytest.mark.parametrize("band", STATUS_BANDS)
def test_status_for_pct_grid_matches(js, band):
    for pct in STATUS_PCTS:
        assert js["get"](("status", band, repr(pct))) == capacity.get_status_for_pct(pct, *band), (pct, band)


def test_combine_status_matches(js):
    for combo in COMBOS:
        py = capacity.combine_status(*[{"text": LABELS[c], "cls": c} for c in combo])
        assert js["get"](("combine", tuple(combo))) == py, combo


@pytest.mark.parametrize("name", list(FIXTURES))
def test_capacity_model_matches(js, name):
    hosts, vms, pol = FIXTURES[name]
    py = capacity.build_capacity_model(hosts, vms, _py_policy(pol))
    got = js["get"](("model", name))
    for key in MODEL_KEYS:
        assert _num_equal(got[key], py[key]), (name, key, got[key], py[key])
        if isinstance(py[key], float):
            assert not math.isinf(py[key]) and not math.isinf(got[key]), (name, key)


@pytest.mark.parametrize("name", list(FIXTURES))
def test_host_rows_match(js, name):
    hosts, vms, pol = FIXTURES[name]
    py_rows = capacity.build_host_rows(hosts, vms, _py_policy(pol))
    js_rows = js["get"](("hosts", name))
    assert len(js_rows) == len(py_rows)
    for jr, pr in zip(js_rows, py_rows):
        for key in ("vcpuUsed", "ramUsedGB", "cpuOvercommit", "ramOvercommit", "cpuPct", "ramPct", "vmCount"):
            assert _num_equal(jr[key], pr[key]), (name, pr["host"], key, jr[key], pr[key])
        for key in ("cpuStatus", "ramStatus", "overall"):
            assert jr[key] == pr[key], (name, pr["host"], key)


@pytest.mark.parametrize("name", list(FIXTURES))
def test_cluster_rows_match(js, name):
    hosts, vms, pol = FIXTURES[name]
    py_rows = capacity.build_cluster_rows(hosts, vms, _py_policy(pol))
    js_rows = js["get"](("clusters", name))
    assert [r["name"] for r in js_rows] == [r["name"] for r in py_rows]
    for jr, pr in zip(js_rows, py_rows):
        assert (jr["hosts"], jr["vms"]) == (pr["hosts"], pr["vms"])
        for key in ("cpuStatus", "ramStatus", "overall"):
            assert jr[key] == pr[key], (name, pr["name"], key)
        for key in ("cpuPct", "ramPct", "cpuOvercommit", "ramOvercommit"):
            assert _num_equal(jr["model"][key], pr["model"][key]), (name, pr["name"], key)


def test_fixture_statuses_cover_every_level(js):
    # Guard against fixtures drifting into all-OK, which would make the parity tests weak.
    seen = set()
    for name in FIXTURES:
        for r in js["get"](("hosts", name)):
            seen.update({r["cpuStatus"]["cls"], r["ramStatus"]["cls"]})
    assert {"ok", "warn", "bad", "crit", "na"} <= seen


@pytest.mark.parametrize("t", FINDING_TUPLES)
def test_finding_code_matches(js, t):
    assert js["get"](("finding", t)) == capacity.finding_code(*t)


# Was a strict xfail: core.js used dsWarn 70 / dsHigh 85; aligned to capacity.py 80 / 90 (approved 16/11/2026).
def test_datastore_status_matches(js):
    py = {r["name"]: r["status"] for r in capacity.build_datastore_rows(js["ds_vms"])}
    got = {r["name"]: r["status"] for r in js["get"](("datastores",))}
    assert got == py


# --- (vCenter, cluster) grouping: same-named clusters on two vCenters are two clusters --------------------------------

def _two_vcenter_fixture():
    def h(name, vc, cluster="DR-CLUSTER"):
        row = {"host": name, "cluster": cluster, "cores": 32, "ramGB": 256}
        if vc is not None:
            row["vcenterKey"] = vc
        return row

    def v(name, vc, vcpu, ram, cluster="DR-CLUSTER", **kw):
        row = {"vm": name, "host": "x", "cluster": cluster, "vcpu": vcpu, "ramGB": ram, "isPoweredOn": True,
               "diskProvGB": 0, "diskUsedGB": 0, "datastore": "DS", "vcenterKey": vc, **kw}
        return row
    hosts = [h(f"a{i}", "vc1") for i in range(3)] + [h(f"b{i}", "vc2") for i in range(3)] \
        + [h("n1", None, "Cụm Đà Nẵng"), h("n2", "vc1", "Cụm Hà Nội")]
    vms = [v("big", "vc1", 1000, 400), v("mid", "vc1", 300, 400),
           v("light", "vc2", 100, 200, lastActivityDays=70, ipAddress="10.0.0.9"),
           v("dn", None, 8, 16, cluster="Cụm Đà Nẵng")]
    return hosts, vms


def test_cluster_groups_two_vcenters_numbers():
    hosts, vms = _two_vcenter_fixture()
    pol = Policy(cpu_overcommit_max=6, ram_overcommit_max=1.0, ht_factor=2)
    rows = capacity.build_cluster_rows(hosts, vms, pol)
    assert [(r["name"], r["vcenterKey"], r["label"], r["hosts"]) for r in rows] == [
        ("Cụm Hà Nội", "vc1", "Cụm Hà Nội", 1), ("Cụm Đà Nẵng", "", "Cụm Đà Nẵng", 1),
        ("DR-CLUSTER", "vc1", "DR-CLUSTER · vc1", 3), ("DR-CLUSTER", "vc2", "DR-CLUSTER · vc2", 3)]
    vc1, vc2 = rows[2], rows[3]
    assert vc1["model"]["cpuOvercommit"] == pytest.approx(1300 / 192)        # 6.7708 (merged 6 hosts would be 3.4)
    assert vc1["model"]["ramOvercommit"] == pytest.approx(800 / 768)
    assert vc2["model"]["cpuOvercommit"] == pytest.approx(100 / 192)
    ha = {r["label"]: r for r in capacity.evaluate_ha_headroom(hosts, vms, pol)}
    assert ha["DR-CLUSTER · vc1"]["cpuPctAfter"] == pytest.approx(1300 / 128 / 6 * 100)    # 169.27: lose one 32-core host
    assert ha["DR-CLUSTER · vc1"]["ramPctAfter"] == pytest.approx(800 / 512 * 100)        # 156.25
    assert not ha["DR-CLUSTER · vc1"]["survives"] and ha["DR-CLUSTER · vc2"]["survives"]
    codes = {f["code"] for f in capacity.build_compliance_findings(hosts, vms, pol) if f["type"] == "overcommit_cpu"}
    assert codes == {capacity.finding_code("overcommit_cpu", "DR-CLUSTER", "DR-CLUSTER", "vc1")}


def test_cluster_groups_match_js():
    hosts, vms = _two_vcenter_fixture()
    pol = {"cpuOvercommitMax": 6, "ramOvercommitMax": 1.0, "htFactor": 2}
    py_findings = capacity.build_compliance_findings(hosts, vms, _py_policy(pol))
    base = {"policy": pol, "hosts": hosts, "vms": vms}
    res = _run_js([{"fn": "buildClusterRows", **base}, {"fn": "buildComplianceFindings", **base},
                   {"fn": "buildClusterGroups", **base}]
                  + [{"fn": "findingCode", "args": [f["type"], f["cluster"], f["entity"], f.get("vcenterKey")]} for f in py_findings])
    js_rows, js_findings, js_groups, js_codes = res[0], res[1], res[2], res[3:]
    py_rows = capacity.build_cluster_rows(hosts, vms, _py_policy(pol))
    assert [(r["name"], r["vcenterKey"], r["label"], r["hosts"], r["vms"]) for r in js_rows] == \
        [(r["name"], r["vcenterKey"], r["label"], r["hosts"], r["vms"]) for r in py_rows]
    assert [(g["name"], g["vcenterKey"]) for g in js_groups] == [(n, vc) for vc, n, _h, _v in capacity.cluster_groups(hosts, vms)]
    shape = lambda f: (f["type"], f["severity"], f.get("level"), f["entity"], f["cluster"], f.get("vcenterKey") or "", f.get("ip") or "")  # noqa: E731
    assert [shape(f) for f in js_findings] == [shape(f) for f in py_findings]
    assert js_codes == [f["code"] for f in py_findings]
    assert any(f["type"] == "overcommit_cpu" and f["vcenterKey"] == "vc1" for f in js_findings)


# --- T-29: labels, IP search, host filter, NaN datastore order -------------------------------------------------------

def _finding_fixture():
    hosts = [{"host": "h1", "cluster": "C1", "cores": 8, "ramGB": 100, "vcenterKey": "vc1"},
             {"host": "h2", "cluster": "C2", "cores": 8, "ramGB": 100, "vcenterKey": "vc1"}]
    vms = [{"vm": "hot1", "host": "h1", "cluster": "C1", "vcpu": 100, "ramGB": 10, "isPoweredOn": True, "diskProvGB": 0,
            "diskUsedGB": 0, "datastore": "D", "vcenterKey": "vc1", "ipAddress": "10.9.8.7", "lastActivityDays": 200},
           {"vm": "hot2", "host": "h2", "cluster": "C2", "vcpu": 100, "ramGB": 10, "isPoweredOn": True, "diskProvGB": 0,
            "diskUsedGB": 0, "datastore": "D", "vcenterKey": "vc1", "ipAddress": "10.1.1.1", "lastActivityDays": 200}]
    return hosts, vms, {"cpuOvercommitMax": 6, "ramOvercommitMax": 1.0, "htFactor": 2}


def test_finding_labels_ip_search_and_host_filter_match():
    hosts, vms, pol = _finding_fixture()
    py = capacity.build_compliance_findings(hosts, vms, _py_policy(pol))
    base = {"policy": pol, "hosts": hosts, "vms": vms}
    reset = {"filters": {"cluster": "all", "host": "all"}, "compliance": {"severity": "all", "type": "all", "search": ""}}
    res = _run_js([{"fn": "buildComplianceFindings", **base},
                   {"fn": "getFilteredCompliance", **base, **reset, "compliance": {**reset["compliance"], "search": "10.9.8"}},
                   {"fn": "getFilteredCompliance", **base, "filters": {"cluster": "all", "host": "h1"}, "compliance": reset["compliance"]}])
    js_all, js_ip, js_host = res
    assert {f["typeLabel"] for f in py if f["type"].startswith("host_")} == {"Host CPU sát / vượt ngưỡng"}
    assert [f["typeLabel"] for f in js_all] == [f["typeLabel"] for f in py]
    assert [(f["code"], f["host"]) for f in js_all if f["type"] == "vm_idle"] == [(f["code"], f["host"]) for f in py if f["type"] == "vm_idle"]
    assert {f["entity"] for f in js_ip} == {"hot1"}
    assert {f["entity"] for f in js_host} == {"h1", "hot1"} | {f["entity"] for f in js_all if f["cluster"] == "C1" and f["type"].startswith("overcommit")}


def test_datastore_nan_sorts_last_like_python():
    ds_vms = [_vm("n", "h", "C", 1, 1, prov=0, used=0, ds="DS-NAN"), _vm("a", "h", "C", 1, 1, prov=100, used=0, ds="DS-0"),
              _vm("b", "h", "C", 1, 1, prov=100, used=50, ds="DS-50")]
    got = _run_js([{"fn": "buildDatastoreRows", "hosts": [], "vms": ds_vms}])[0]
    assert [r["name"] for r in got] == [r["name"] for r in capacity.build_datastore_rows(ds_vms)] == ["DS-50", "DS-0", "DS-NAN"]


# --- T-32: N+1 headroom + reclaim per cluster ---------------------------------------------------------------------------

def test_ha_headroom_matches_python():
    hosts, vms = _two_vcenter_fixture()
    # uneven hosts: the CPU loss and the RAM loss hit different hosts
    hosts += [{"host": "u1", "cluster": "UNEVEN", "cores": 64, "ramGB": 128, "vcenterKey": "vc1"},
              {"host": "u2", "cluster": "UNEVEN", "cores": 16, "ramGB": 1024, "vcenterKey": "vc1"},
              {"host": "u3", "cluster": "UNEVEN", "cores": 16, "ramGB": 128, "vcenterKey": "vc1"}]
    vms = vms + [dict(vms[0], vm="u-vm", cluster="UNEVEN", vcpu=300, ramGB=500)]
    pol = {"cpuOvercommitMax": 6, "ramOvercommitMax": 1.0, "htFactor": 2}
    py = capacity.evaluate_ha_headroom(hosts, vms, _py_policy(pol))
    js = _run_js([{"fn": "evaluateHaHeadroom", "policy": pol, "hosts": hosts, "vms": vms}])[0]
    assert [r["label"] for r in js] == [r["label"] for r in py] and len(py) == 5
    assert {r["eligible"] for r in py} == {True, False}
    for j, p in zip(js, py):
        assert set(j) == set(p), (j, p)
        for k in p:
            assert _num_equal(j[k], p[k]), (p["label"], k, j[k], p[k])
    un = next(r for r in js if r["cluster"] == "UNEVEN")
    assert un["cpuPctAfter"] == pytest.approx(300 / ((32 * 2)) / 6 * 100)   # lose the 64-core host: 32 cores left
    assert un["ramPctAfter"] == pytest.approx(500 / 256 * 100)                # lose the 1024 GB host: 256 GB left


def test_cluster_reclaim_matches_rightsize_rule():
    from app.capacity import right_vcpu
    hosts = [_host("h1", 32, 512, "C1"), _host("h2", 32, 512, "C1")]
    vms = [dict(_vm("off", "h1", "C1", 8, 32, on=False), powerOffDays=100),
           dict(_vm("idle", "h1", "C1", 4, 16), lastActivityDays=90, cpuBusyPct=1.0, cpuPeakPct=2.0, cpuDays=30),   # idle + low usage: counted once, whole VM
           dict(_vm("fat", "h2", "C1", 16, 64), cpuBusyPct=40.0, cpuPeakPct=50.0, cpuDays=14),
           dict(_vm("busy", "h2", "C1", 16, 64), cpuBusyPct=65.0, cpuPeakPct=66.0, cpuDays=30),
           dict(_vm("new", "h2", "C1", 16, 64), cpuBusyPct=1.0, cpuPeakPct=1.0, cpuDays=13),
           dict(_vm("unknown", "h2", "C1", 16, 64), cpuBusyPct=None, cpuPeakPct=None, cpuDays=None)]
    pol = {"cpuOvercommitMax": 6, "ramOvercommitMax": 1.0, "htFactor": 2}
    got = _run_js([{"fn": "clusterReclaimObj", "policy": pol, "hosts": hosts, "vms": vms}])[0]
    fat_after = right_vcpu(vms[2])
    assert fat_after == 10
    assert got == {"vc1\u0000C1": {"vcpu": 8 + 4 + (16 - fat_after), "ramGB": 32 + 16, "vms": 3}}
