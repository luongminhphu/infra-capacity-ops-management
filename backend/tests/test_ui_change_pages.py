"""Pure helpers of the incident / maintenance / rollout pages, run in node."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

VIEWS = Path(__file__).resolve().parents[2] / "frontend" / "js" / "views"


def _fn(file, name):
    src = (VIEWS / file).read_text(encoding="utf-8")
    return re.search(rf"^(?:function {name}\(.*?^}}|const {name} = [^\n]*)", src, re.S | re.M).group(0)


def _run(code):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not on PATH")
    out = subprocess.run([node, "-e", code], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def test_sla_months_and_rollout_waves():
    code = "\n".join([_fn("sla.js", "mwSlaMonths"), _fn("rollout.js", "roMarkable"), _fn("rollout.js", "roNextWave")]) + """
const now = Date.parse('2026-12-24T00:00:00Z');
const wave = (w, to, ...states) => ({ w, to, g: states.map(state => ({ state })) });
const items = [{ manualState: 'planned', state: 'done' }, { manualState: 'planned', state: 'pending' }, { manualState: 'skipped', state: 'skipped' }];
console.log(JSON.stringify([
  mwSlaMonths([['2026-12-01T15:00:00Z', '2026-12-01T16:00:00Z']], now),
  mwSlaMonths([['2026-12-30T15:00:00Z', '2026-12-30T16:00:00Z']], now),
  mwSlaMonths([['2026-11-30T16:00:00Z', '2026-11-30T18:00:00Z']], now),
  roNextWave([wave(1, '2026-12-20', 'done'), wave(2, '2026-12-23', 'pending'), wave(3, '2026-12-26', 'pending')], '2026-12-24'),
  roNextWave([wave(1, '2026-12-20', 'done'), wave(2, '2026-12-23', 'pending')], '2026-12-24'),
  roNextWave([wave(1, '2026-12-20', 'done')], '2026-12-24'),
  roMarkable(items, 'skipped').length, roMarkable(items, 'planned').length,
]));"""
    assert _run(code) == [["12/2026"], [], ["11/2026", "12/2026"], 3, 2, 1, 1, 1]


def test_change_summary():
    code = _fn("incidents.js", "chgSummary") + """
const uiNumber = String;
const c = (kindLabel, user, object, ip, followedByIncident) => ({ kindLabel, user, object, ip, followedByIncident });
console.log(JSON.stringify(chgSummary([c('Bật VM', 'a', 'vm-1', '10.0.0.1', true), c('Bật VM', 'a', 'vm-1', '10.0.0.1'), c('Tắt VM', 'b', 'vm-2')], false)));"""
    assert _run(code) == {"bad": 1, "text": "3 thay đổi, 1 có sự cố trong 24 giờ sau; nhiều nhất: Bật VM (2).",
                           "points": ["Người thao tác nhiều nhất: a (2)", "Đối tượng đổi nhiều nhất: vm-1 (10.0.0.1), 2 lần"]}
