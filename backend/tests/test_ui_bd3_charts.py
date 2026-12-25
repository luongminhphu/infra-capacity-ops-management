"""Charts of the last 10 pages (BD-3): the pure rules behind the drawings, run in node. "Not measured" must never look like 0 or like safe."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

JS = Path(__file__).resolve().parents[2] / "frontend" / "js"


def _src(file, *names):
    text = (JS / file).read_text(encoding="utf-8")
    return "\n".join(re.search(rf"^(?:function {n}\(.*?^}}|const {n} = [^\n]*)", text, re.S | re.M).group(0) for n in names)


def _run(src, expr):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not on PATH")
    # NaN / Infinity have no JSON form: sent back as text
    js = f"{src}\nconsole.log(JSON.stringify({expr}, (k, v) => typeof v === 'number' && !Number.isFinite(v) ? String(v) : v))"
    return json.loads(subprocess.run([node, "-e", js], capture_output=True, text=True, check=True).stdout)


def test_meter_unknown_is_an_empty_rail():
    none, over, zero_max = _run(_src("ui.js", "uiMeter"), "[uiMeter(null, [80]), uiMeter(150, [null, 80]), uiMeter(5, [], 0)]")
    assert "<span" not in none and "left:80%" in none
    assert "width:100%" in over and over.count("<i") == 1
    assert "width:0%" in zero_max


def test_dp_track_marks():
    single, nan, back = _run(_src("ui.js", "uiDpTrack"), "[uiDpTrack(200, 50, null), uiDpTrack(200, NaN, Infinity), uiDpTrack(200, 100, 50, { line: 70 })]")
    assert "dp-seg" not in single and "dp-after" not in single and 'dp-now" style="left:25%' in single
    assert "dp-now" not in nan and "dp-seg" not in nan and 'dp-after" style="left:100%' in nan
    assert 'dp-seg" style="left:25%;width:25%' in back and 'dp-line" style="left:35%' in back


def test_kpi_line_leaves_out_months_before_the_first_record():
    out = _run(_src("views/sla.js", "kpiLine"), "[kpiLine([null, 82, 91], false), kpiLine([0, 0, 4, 0, 9], true), kpiLine([0, 4], false), kpiLine([0, 0], true), kpiLine([null, 5], false)]")
    assert out[0] == {"shown": [None, 82, 91], "lo": 82, "hi": 91}
    assert out[1] == {"shown": [None, None, 4, 0, 9], "lo": 0, "hi": 9}      # a 0 after the first incident is a real 0
    assert out[2]["lo"] == 0
    assert out[3] is None and out[4] is None


def test_sla_budget_follows_the_level():
    rows = [{"downtimeMinutes": 60, "availability": 99.861, "target": 99.9}, {"downtimeMinutes": 43.3, "availability": 99.9, "target": 99.9}]
    period = {"start": "2026-11-01T00:00:00Z", "end": "2026-12-01T00:00:00Z"}      # 43.200 minutes
    a, b = _run(_src("views/sla.js", "slaBudget"), f"{json.dumps(rows)}.map(r => slaBudget(r, {json.dumps(period)}))")
    assert round(a["allowed"], 1) == 43.2 and round(a["over"], 1) == 16.8
    assert b["over"] == 0      # both figures are rounded: the level is on target, so nothing is "over"


def test_trend_is_flat_only_when_measured_and_under_the_threshold():
    def s(*v):
        return [[f"t{i}", x] for i, x in enumerate(v)]
    warn = {"readyPct": 5, "costopPct": 3, "latencyMs": 20}
    cases = [({"readyPct": s(0.2, 0.4), "costopPct": s(0, 0.1)}, ["readyPct", "costopPct"]), ({"readyPct": s(0.2, 0.4), "costopPct": s(0, 2)}, ["readyPct", "costopPct"]),
             ({"readyPct": s(6, 6.1)}, ["readyPct"]), ({"latencyMs": []}, ["latencyMs"]), ({"latencyMs": s(3)}, ["latencyMs"]),
             ({"balloonMB": s(0, 0)}, ["balloonMB"]), ({"balloonMB": s(512, 512)}, ["balloonMB"])]
    out = _run(_src("views/contention.js", "ctnTrend"), f"{json.dumps(cases)}.map(([h, k]) => ctnTrend(h, k, {json.dumps(warn)}))")
    assert out[0]["flat"] == [["readyPct", 0.2, 0.4], ["costopPct", 0, 0.1]]
    assert out[1]["flat"] is None and out[2]["flat"] is None      # one line moves; steady but over the threshold
    assert out[3] is None and out[4] is None      # nothing measured is not "unchanged"
    assert out[5]["flat"] and out[6]["flat"] is None      # a lasting balloon is itself the finding


def test_trend_is_not_folded_against_the_current_reading():
    flat = {"readyPct": [["t1", 0.4], ["t2", 0.6]], "balloonMB": [["t1", 0], ["t2", 0]]}      # hourly / daily averages
    out = _run(_src("views/contention.js", "ctnTrend"), f"[['readyPct', {{readyPct: 12}}], ['readyPct', {{readyPct: 1}}], ['balloonMB', {{balloonMB: 64}}]].map(([k, now]) => ctnTrend({json.dumps(flat)}, [k], {{readyPct: 5}}, now).flat)")
    assert out == [None, [["readyPct", 0.4, 0.6]], None]


def test_trend_lines_share_one_time_axis():
    h = {"readyPct": [["t1", 1], ["t2", 9]], "costopPct": [["t2", 4], ["t3", 5]]}
    out = _run(_src("views/contention.js", "ctnTrend"), f"ctnTrend({json.dumps(h)}, ['readyPct', 'costopPct'], {{readyPct: 5, costopPct: 3}})")
    assert out["times"] == ["t1", "t2", "t3"]
    assert [x["data"] for x in out["lines"]] == [[1, 9, None], [None, 4, 5]]


def test_plan_strip_order_and_missing_capacity():
    def c(name, nodes, cpu, ram, observed=1):
        return {"name": name, "nodes": nodes, "cpuPct": cpu, "ramPct": ram, "cpuPctNow": cpu and cpu / 2, "ramPctNow": ram and ram / 2, "organic": {"observedVcpu": observed}}
    fc = {"clusters": [c("none", 0, None, None), c("full", 0, 75, 60), c("n1", 1, 40, 50, None), c("two", 2, 130, 90)]}
    out = _run(_src("ui.js", "uiDpMax") + "\n" + _src("views/itsm.js", "itsmStrip"), f"itsmStrip({json.dumps(fc)})")
    assert [x["c"]["name"] for x in out["items"]] == ["two", "n1", "full", "none"]      # hosts to add first: the order of the verdict
    assert [(x["metric"], x["now"], x["after"]) for x in out["items"][:3]] == [("CPU", 65, 130), ("RAM", 25, 50), ("CPU", 37.5, 75)]
    assert out["items"][3]["after"] == "NaN" and out["items"][1]["grown"] is False
    assert out["axisMax"] == 130


def test_ransomware_matrix_never_colours_the_unmeasured():
    def sysm(name, level, score, *cells, no_vms=False):
        return {"name": name, "level": level, "score": score, "noVms": no_vms,
                "components": [{"key": f"k{i}", "label": f"L{i}", "state": "measured" if isinstance(p, (int, float)) else p, "p": p if isinstance(p, (int, float)) else None} for i, p in enumerate(cells)]}
    rows = [sysm("ok", "ok", 100, 1, 0.996), sysm("empty", None, None, "unmeasured", "unmeasured", no_vms=True), sysm("blind", None, None, "unmeasured", "na"), sysm("bad", "crit", 20, 0, 0.4)]
    out = _run(_src("views/ransomware.js", "rwMatrix"), f"rwMatrix({json.dumps(rows)})")
    assert [r["s"]["name"] for r in out["rows"]] == ["bad", "blind", "ok"] and out["blind"] == 1      # not measured stands above AN TOÀN
    assert [[x.get("step") for x in r["cells"]] for r in out["rows"]] == [[5, 3], [None, None], [0, 1]]
    assert _run("const uiNumber = String;\n" + _src("views/ransomware.js", "rwPct"), "[0.996, 1, 0.58].map(rwPct)") == ["99\u00a0%", "100\u00a0%", "58\u00a0%"]


def test_license_meter():
    src = "const licNoEnt = (o) => o.none;\n" + _src("ui.js", "uiMeter") + "\n" + _src("views/licensing_assess.js", "licMeter")
    none, zero, short, span = _run(src, "[licMeter({none: true}, 0, 100), licMeter({}, 0, 0), licMeter({}, 50, 100), licMeter({}, 100, 40, 80)]")
    assert none == "" and zero == ""
    assert "width:50%" in short and "left:100%" in short
    assert "left:40%" in span and "left:80%" in span and "width:100%" in span      # a range shows both ends


def test_sizing_scores_recommended_first():
    def r(name, rank, rec=False, no_fit=()):
        return {"profile": {"name": name}, "rank": rank, "recommended": rec, "advisory": {"scores": {}, "scoreTotal": 80, "numa": {"noFit": list(no_fit)}}}
    rows = [r("a", 1), r("b", 2), r("c", 3), r("d", 4, True, ["vm1"])]
    out = _run("const szNum = String;\n" + _src("views/sizing_result.js", "szNoFit", "szPicked", "szScored", "szScoreName"), f"szScored({json.dumps(rows)}).map(szScoreName)")
    assert out == ["a (80)", "b (80)", "c (80)", "d (80)"]      # its largest VM does not fit one NUMA node: neither first nor starred
    rows[3]["advisory"]["numa"]["noFit"] = []
    out = _run("const szNum = String;\n" + _src("views/sizing_result.js", "szNoFit", "szPicked", "szScored", "szScoreName"), f"szScored({json.dumps(rows)}).map(szScoreName)")
    assert out[0] == "d ★ (80)"
