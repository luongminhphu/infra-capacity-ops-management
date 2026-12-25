"""UI11 P2: ICO's capacity level beside a datastore usage alarm, and Hiệu suất VM follows the cluster carried over from Capacity; run in node."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

VIEWS = Path(__file__).resolve().parents[2] / "frontend" / "js" / "views"


def _js(name: str, pattern: str) -> str:
    return re.search(pattern, (VIEWS / name).read_text(encoding="utf-8"), re.S | re.M).group(0)


def _node(code: str):
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    out = subprocess.run([node, "-e", code], capture_output=True, text=True, check=True, timeout=30)
    return json.loads(out.stdout)


def test_usage_alarm_takes_the_datastore_level_other_alarms_keep_their_own():
    fn = _js("infra.js", r"^const infraAlarmDs = .*?;$")
    rows = [{"entityType": "datastore", "alarm": "Datastore usage on disk", "vcenterKey": "v1", "entity": "DS1"},
            {"entityType": "datastore", "alarm": "Cannot connect to storage", "vcenterKey": "v1", "entity": "DS1"},
            {"entityType": "datastore", "alarm": "Datastore usage on disk", "vcenterKey": "v2", "entity": "DS1"}]
    got = _node(f"const infraState={{data:{{datastores:[{{vcenterKey:'v1',name:'DS1',level:'bad'}}]}}}};{fn}\n"
                f"console.log(JSON.stringify({json.dumps(rows)}.map(a=>(infraAlarmDs(a)||{{level:null}}).level)))")
    assert got == ["bad", None, None]


def test_contention_report_is_narrowed_to_vcenter_and_cluster():
    scope = _js("../scope_filter.js", r"^const scopeNow = .*?;$") + "\n" + _js("contention.js", r"^const ctnScope = .*?^};")
    scoped = _js("contention.js", r"^function ctnScoped\(.*?^}")
    data = {"vms": [{"vcenterKey": "v1", "cluster": "A", "host": "h1", "level": "bad"}, {"vcenterKey": "v1", "cluster": "B", "host": "h2", "level": "warn"},
                    {"vcenterKey": "v2", "cluster": "A", "host": "h3", "level": "ok"}],
            "hosts": [{"vcenterKey": "v1", "cluster": "A", "name": "h1", "level": "ok"}], "clusters": [], "others": [], "summary": {}}
    got = _node("let currentVcenterFilter='v1'; const appState={filters:{cluster:'A',host:'all'}};"
                "const uiWorst=(...l)=>l.includes('bad')?'bad':l.includes('warn')?'warn':'ok';"
                f"{scope}\n{scoped}\nconsole.log(JSON.stringify(ctnScoped({json.dumps(data)}).summary))")
    assert (got["level"], got["vms"], got["hotVms"], got["hosts"]) == ("bad", 1, 1, 1)
