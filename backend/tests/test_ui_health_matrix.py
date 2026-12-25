"""Health score matrix (frontend/js/views/health_score.js): hsMatrix run in node, and the ink of each step in tokens.css."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

FRONT = Path(__file__).resolve().parents[2] / "frontend"
WEIGHTS = {"capacity": 20, "contention": 15, "config": 10, "lifecycle": 15, "backup": 20, "hardware": 10, "incidents": 10}


def _matrix(rows, available):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not on PATH")
    fn = re.search(r"^function hsMatrix\(.*?^}", (FRONT / "js/views/health_score.js").read_text(encoding="utf-8"), re.S | re.M).group(0)
    out = subprocess.run([node, "-e", f"{fn}\nconsole.log(JSON.stringify(hsMatrix({json.dumps(rows)}, {json.dumps(available)}, {json.dumps(WEIGHTS)})))"],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def _row(**deductions):
    return {"components": [{"key": k, "label": k.upper(), "deduction": d} for k, d in deductions.items()]}


def test_steps_and_columns():
    from app.healthscore import calc
    available = ["capacity", "hardware", "incidents", "config"]      # backend order is not the column order
    events = lambda *lv: [{"source": "capacity", "level": x} for x in lv]      # noqa: E731
    rows = [calc.score(events(*lv), available) for lv in ([], ["warn"], ["bad"], ["crit"], ["crit", "crit"], ["warn"] * 6)]
    got = _matrix(rows, available)
    assert [c["key"] for c in got["cols"]] == ["capacity", "config", "hardware", "incidents"]
    assert got["cols"][0]["label"] == "Capacity & storage"
    assert [r[0]["step"] for r in got["rows"]] == [0, 1, 2, 3, 5, 3]      # 0 · 0,1 · 0,35 · 0,6 · 1 · 0,6 of the weight
    assert got["rows"][3][0]["deduction"] == rows[3]["components"][0]["deduction"] == 24.0
    assert got["rows"][0][1] == {"deduction": 0, "step": 0}


def test_missing_component_is_null():
    got = _matrix([_row(capacity=20, backup=0), _row(capacity=0.1)], ["backup", "capacity"])
    assert [c["key"] for c in got["cols"]] == ["capacity", "backup"]
    assert got["rows"][0][0] == {"deduction": 20, "step": 2}      # 20 of 50 rescaled = 0,4
    assert got["rows"][1] == [{"deduction": 0.1, "step": 1}, None]


def _ratio(a, b):
    def lum(h):
        c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        return sum(w * (v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4) for w, v in zip((0.2126, 0.7152, 0.0722), c))
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_step_ink_contrast(theme):
    css = (FRONT / "css/tokens.css").read_text(encoding="utf-8")
    block = re.search(r'\[data-theme="%s"\]\{(.*?)\n}' % theme, css, re.S).group(1)
    tok = dict(re.findall(r"--(chart-seq-(?:ink-)?\d):(#[0-9A-Fa-f]{6})", block))
    for n in range(1, 6):
        assert _ratio(tok[f"chart-seq-{n}"], tok[f"chart-seq-ink-{n}"]) >= 4.5, (theme, n)
