"""capStrip (frontend/js/views/capacity.js): the "lose one host" strip of the Capacity page, run in node on core.js numbers."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

JS = Path(__file__).resolve().parents[2] / "frontend" / "js"


def _src(file, *names):
    text = (JS / file).read_text(encoding="utf-8")
    one = r"^(?:function {0}\(.*\}}(?: *//.*)?|const {0} = .*)$"      # one-line function / const
    return "\n".join((re.search(one.format(n), text, re.M) or re.search(rf"^function {n}\(.*?^}}", text, re.S | re.M)).group(0) for n in names)


def _node(body):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not on PATH")
    code = "\n".join([
        "const fmtInt = (v) => String(Math.round(v)); const fmtPct = (v) => (isFinite(v) ? v.toFixed(1).replace('.', ',') + ' %' : 'NA');",
        _src("core.js", "getStatusForPct", "combineStatus", "cpuRamStatus", "buildCapacityModel", "haHeadroomOf", "clusterKey"),
        _src("ui.js", "UI_LEVEL_RANK", "uiLevelCmp", "uiWorst"),
        _src("views/capacity.js", "capHa", "capLost", "capLevel", "capPct", "capStrip", "capStripTitle"),
        body,
    ])
    return json.loads(subprocess.run([node, "-e", code], capture_output=True, text=True, check=True).stdout)


def _cluster(name, cpu, ram, level="ok", vc="vc1"):
    return {"name": name, "vcenterKey": vc, "label": name, "model": {"cpuPct": cpu, "ramPct": ram}, "overall": {"cls": level}}


def _ha(name, cpu, ram, vc="vc1"):
    survives = cpu <= 100 and ram <= 100
    return {"cluster": name, "vcenterKey": vc, "eligible": True, "cpuPctAfter": cpu, "ramPctAfter": ram, "survives": survives}


def _host(cluster, name, cpu, ram, vc="vc1"):
    return {"cluster": cluster, "vcenterKey": vc, "host": name, "cpuPct": cpu, "ramPct": ram}


def _strip(rows, ha, hosts):
    # json.dumps writes Python inf as the JS literal Infinity; on the way back it is read as the string "inf"
    return _node(f"const s = capStrip({json.dumps(rows)}, {json.dumps(ha)}, {json.dumps(hosts)});"
                 "console.log(JSON.stringify({...s, title: capStripTitle(s.items)}, (k, v) => (v === Infinity ? 'inf' : v)))")


def test_metric_pill_and_title():
    out = _strip([_cluster("A", 90, 40), _cluster("B", 30, 60, "ok")], [_ha("A", 120, 60), _ha("B", 40, 70)],
                 [_host("A", "a1", 95, 40), _host("A", "a2", 85, 40), _host("B", "b1", 30, 60)])
    a, b = out["items"]
    assert (a["name"], a["metric"], a["now"], a["after"], a["otherText"], a["level"], a["lost"]) == ("A", "CPU", 90, 120, "RAM 60,0 %", "crit", True)
    assert [h["pct"] for h in a["hosts"]] == [95, 85]
    assert (b["metric"], b["after"], b["level"], b["lost"]) == ("RAM", 70, "ok", False)
    assert out["axisMax"] == 120 and out["title"] == "1 cluster không chịu được mất 1 host, nặng nhất A (CPU 120,0 %)"


def test_infinity_single_host_and_edge():
    out = _strip([_cluster("one", 70, 82, "warn"), _cluster("full", 50, 60), _cluster("big", 130, 260, "crit")],
                 [{"cluster": "one", "vcenterKey": "vc1", "eligible": False}, _ha("full", float("inf"), 90), _ha("big", 150, 390)],
                 [_host("big", "h1", 100, 255)])
    items = {x["name"]: x for x in out["items"]}
    assert (items["full"]["metric"], items["full"]["after"], items["full"]["level"]) == ("CPU", "inf", "crit")
    assert (items["one"]["metric"], items["one"]["now"], items["one"]["after"], items["one"]["level"]) == ("RAM", 82, None, "warn")
    assert (items["big"]["now"], items["big"]["after"], out["axisMax"]) == (260, 390, 200)      # axis stops at 200, numbers stay real
    assert [x["name"] for x in out["items"]] == ["full", "big", "one"]


def test_no_pair_of_hosts_and_axis_floor():
    out = _strip([_cluster("one", 20, 30)], [], [])
    assert out["axisMax"] == 110 and out["title"] == "Không có cluster đủ 2 host để xét mất 1 host"
    assert _strip([_cluster("A", 20, 30)], [_ha("A", 30, 40)], [])["title"] == "Mọi cluster chịu được mất 1 host"


def test_same_name_on_two_vcenters_and_all_hosts_of_the_cluster():
    # the host filter narrows the rows to one cluster; its dots are still every host of that (vCenter, cluster)
    out = _strip([_cluster("P", 40, 50)], [_ha("P", 60, 75), _ha("P", 140, 140, "vc2")],
                 [_host("P", "p1", 40, 50), _host("P", "p2", 40, 50), _host("P", "q1", 90, 90, "vc2")])
    (p,) = out["items"]
    assert [h["host"] for h in p["hosts"]] == ["p1", "p2"] and p["level"] == "ok"


def test_pill_is_the_table_level():
    levels = _node("console.log(JSON.stringify([capLevel('bad', {eligible: true, survives: true, cpuPctAfter: 50, ramPctAfter: 85}),"
                   "capLevel('warn', {eligible: false}), capLevel('ok', undefined),"
                   "capLevel('ok', {eligible: true, survives: false, cpuPctAfter: NaN, ramPctAfter: 40})]))")
    assert levels == ["bad", "warn", "ok", "crit"]


def test_lost_helper_equals_the_old_crit_level():
    # !survives and capHa(...).level === 'crit' must agree on real haHeadroomOf output, thresholds of 0 (NaN) included
    out = _node("""
    const appState = { policy: {} }, out = [];
    for (const [cpuMax, ramMax] of [[4, 1], [0, 1], [4, 0], [0, 0]])
      for (const cores of [0, 16]) for (const ram of [0, 256]) for (const vcpu of [0, 8, 64, 200]) for (const used of [0, 200, 300]) {
        appState.policy = { cpuOvercommitMax: cpuMax, ramOvercommitMax: ramMax, htFactor: 2 };
        const h = haHeadroomOf([{ host: 'a', cores, ramGB: ram }, { host: 'b', cores, ramGB: ram }], [{ isPoweredOn: true, vcpu, ramGB: used, diskProvGB: 0, diskUsedGB: 0 }]);
        out.push([capLost([h]).length === 1, capHa(h).level === 'crit']);
      }
    console.log(JSON.stringify(out));""")
    assert len(out) == 192 and all(a == b for a, b in out) and any(a for a, _ in out) and not all(a for a, _ in out)
