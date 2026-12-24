"""capVerdict (frontend/js/views/capacity.js): the Capacity headline names the heaviest thing in scope, run in node."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

JS = Path(__file__).resolve().parents[2] / "frontend" / "js"
STUBS = """const fmtInt = (v) => String(Math.round(v)); const fmtPct = (v) => (isFinite(v) ? v.toFixed(1).replace('.', ',') + ' %' : 'NA');
const findingLevel = (f) => f.level || { critical: 'crit', warning: 'warn', info: 'info' }[f.severity];
"""
HOSTS = [{"host": "esx01", "vcenterKey": "vc1", "cpuPct": 30, "ramPct": 135.4}, {"host": "esx02", "vcenterKey": "vc1", "cpuPct": 40, "ramPct": 104.2}]
RAM = [{"type": "host_ram", "level": "crit", "entity": h["host"], "vcenterKey": "vc1", "cluster": "DR"} for h in HOSTS]
OK_TOTAL = {"level": "ok", "cpuPct": 32, "ramPct": 61}


def _run(cases):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not on PATH")
    fn = re.search(r"^function capVerdict\(.*?^}", (JS / "views" / "capacity.js").read_text(encoding="utf-8"), re.S | re.M).group(0)
    out = subprocess.run([node, "-e", f"{STUBS}{fn}\nconsole.log(JSON.stringify({json.dumps(cases)}.map(capVerdict)))"],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def test_capacity_verdict():
    base = {"findings": [], "hosts": HOSTS, "ha": [], "clusters": [], "total": OK_TOTAL}
    ok, hot, n1, idle = _run([
        base,
        {**base, "findings": RAM, "ha": [{"label": "DR · vc1", "level": "crit", "cpuPct": 43.8, "ramPct": 135.4}],
         "clusters": [{"label": "DR · vc1", "level": "warn", "cpuPct": 29, "ramPct": 90.3}]},
        {**base, "ha": [{"label": "A", "level": "warn", "cpuPct": 43.8, "ramPct": 99.5}]},
        {**base, "findings": [{"type": "vm_off", "severity": "critical", "entity": "old-01", "vcenterKey": "vc1", "cluster": "DR"},
                              {"type": "vm_overprovision", "severity": "info", "entity": "big", "vcenterKey": "vc1", "cluster": "DR"}]},
    ])
    assert ok["level"] == "ok" and ok["points"] == [] and "mất 1 host" not in ok["sentence"]      # N+1 was not worked out here
    n1_ok, na, ds = _run([{**base, "ha": [{"label": "A", "level": "ok", "cpuPct": 40, "ramPct": 50}]}, {**base, "total": {**OK_TOTAL, "level": "na"}},
                          {**base, "total": {**OK_TOTAL, "dsLevel": "crit", "dsPct": 101}}])
    assert n1_ok["sentence"].endswith("kể cả khi mất 1 host.") and na["level"] == "na"
    assert ds["level"] == "crit" and ds["sentence"] == "Storage đã dùng 101,0 % dung lượng cấp phát."
    # one idea leads (hosts over the limit); "lose one host" and the warning cluster are points, the AN TOÀN total is not mentioned
    assert hot["level"] == "crit"
    assert hot["sentence"] == "2 host vượt ngưỡng RAM, cao nhất esx01 135,4 %."
    assert hot["points"] == ["1 cluster không chịu được mất 1 host (DR · vc1 RAM 135,4 %).", "1 cluster sát ngưỡng (DR · vc1 RAM 90,3 %)."]
    assert n1["level"] == "warn" and n1["sentence"] == "1 cluster sát ngưỡng nếu mất 1 host (A RAM 99,5 %)."
    assert idle["level"] == "crit" and idle["sentence"] == "1 VM tắt hoặc không dùng quá lâu (old-01)."
