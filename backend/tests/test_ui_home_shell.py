"""Điều hành reasons and object-card grouping (frontend/js/views/executive.js, entity.js), run in node."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

VIEWS = Path(__file__).resolve().parents[2] / "frontend" / "js" / "views"


def _run(script):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not on PATH")
    return json.loads(subprocess.run([node, "-e", script], capture_output=True, text=True, check=True).stdout)


def test_lone_snapshot_never_leads():
    src = (VIEWS / "executive.js").read_text(encoding="utf-8")
    src += (VIEWS / "health_score.js").read_text(encoding="utf-8")
    fn = "\n".join(re.search(rf"^function {n}\(.*?^}}", src, re.S | re.M).group(0) for n in ("execWorstItems", "hsLeadIssue"))
    snap = {"level": "crit", "title": "1 snapshot", "page": "infra-snap"}
    alarm = {"level": "crit", "title": "Alarm datastore", "page": "infra-alarm"}
    cluster = lambda name, *issues: {"kind": "cluster", "x": {"name": name, "vcenterKey": "vc1", "components": [
        {"label": "K", "deduction": 10 - n, "issues": [i]} for n, i in enumerate(issues)]}}
    at = [cluster("only-snapshot", snap), cluster("snapshot-and-alarm", snap, alarm)]
    out = _run(f"""const UI_LEVEL = ['crit'], uiWorst = () => 'crit', uiEntityLink = () => '', hsTop = () => '', homeCleanTitle = (t) => t;
{fn}
console.log(JSON.stringify(execWorstItems({{ at: {json.dumps(at)}, parts: [] }}).map(i => [i.name, i.reason])))""")
    assert out == [["snapshot-and-alarm (vc1)", "K: Alarm datastore"], ["only-snapshot (vc1)", "K: 1 snapshot"]]


def test_every_area_from_watch_up_needs_action():
    src = (VIEWS / "entity.js").read_text(encoding="utf-8")
    fn = re.search(r"^const enAreaNeeds = .*$", src, re.M).group(0)
    areas = [{"key": "events", "lv": "bad"}, {"key": "score", "lv": "crit"}, {"key": "config", "lv": "warn"}, {"key": "backup", "lv": "ok"}, {"key": "impact"}]
    assert _run(f"{fn}\nconsole.log(JSON.stringify({json.dumps(areas)}.map(enAreaNeeds)))") == [True, True, True, False, False]
