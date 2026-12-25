"""execProjection (frontend/js/views/executive.js): headline and projection of the RAM trend, run in node."""
import datetime as dt
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

JS = Path(__file__).resolve().parents[2] / "frontend" / "js" / "views" / "executive.js"
LAST = dt.date(2026, 12, 25)


def trend(days, cpu=20.0, ram=60.0):
    """`days` calendar days ending on LAST (first and last only: the span is what counts)."""
    row = {"usedVcpu": cpu, "totalLogicalCores": 100, "usedRamGB": ram, "totalRamGB": 100}
    return [{"date": str(LAST - dt.timedelta(days=days - 1)), **row}, {"date": str(LAST), **row}]


def fc(pct=60.0, days=200):
    return {"available": True, "ram": {"currentPct": pct, "daysTo100Pct": days}}


def run(*cases):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not on PATH")
    fn = re.search(r"^function execProjection\(.*?^}", JS.read_text(encoding="utf-8"), re.S | re.M).group(0)
    out = subprocess.run([node, "-e", f"const uiNumber = (v) => String(v);\n{fn}\nconsole.log(JSON.stringify({json.dumps(cases)}.map(a => execProjection(...a))))"],
                         capture_output=True, text=True, check=True, env={"TZ": "America/New_York"}).stdout
    return json.loads(out)


def test_history_and_horizon():
    short, enough, m11, m13 = run([trend(29), fc(), False], [trend(30), fc(), False],
                                  [trend(60), fc(days=335), False], [trend(60), fc(days=396), False])
    assert "chưa đủ lịch sử" in short["title"] and not short["open"] and len(short["points"]) == 2
    assert enough["open"] and enough["points"][-1] == {"x": enough["points"][1]["x"] + 200, "date": "2027-07-13", "cpu": None, "ram": None, "proj": 100}
    assert enough["points"][1]["proj"] == 60 and "chạm 100 % khoảng 07/2027" in enough["title"]
    assert "11/2027" in m11["title"] and m11["open"]
    assert "chưa chạm 100 % trong 12 tháng" in m13["title"] and not m13["open"] and len(m13["points"]) == 2


def test_full_flat_and_cpu_above_100():
    full, flat, cpu = run([trend(60, ram=104), fc(104.0, None), False], [trend(60), fc(60.0, None), False],
                          [trend(60, cpu=200), fc(), False])
    assert "đã cấp 104 %" in full["title"] and full["open"] and full["axisMax"] == 110 and len(full["points"]) == 2
    assert "đi ngang hoặc giảm" in flat["title"] and not flat["open"] and all(p["proj"] is None for p in flat["points"])
    assert cpu["axisMax"] == 110 and not cpu["cpuDrawn"] and "CPU đã cấp 200 %" in cpu["note"]      # said, not drawn: the RAM line stays readable
    over, sparse, undef = run([trend(60, cpu=133), fc(), False], [trend(46), {"available": False}, False],
                              [trend(60), {"ram": {"currentPct": 60}}, False])
    assert over["axisMax"] == 140 and over["cpuDrawn"] and "chưa đủ số đo" in sparse["title"] and "đi ngang" in undef["title"]


def test_scoped_and_no_data():
    scoped, failed, one = run([trend(60), fc(), True], [None, None, False], [trend(60)[:1], {"available": False}, False])
    assert scoped["title"].startswith("Toàn bộ vCenter: RAM") and not scoped["open"]
    assert failed["empty"] == "Không tải được lịch sử." and failed["points"] == []
    assert "hiện có 1." in one["empty"] and not one["open"]
