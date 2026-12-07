"""spShare / spSplit (frontend/js/views/spend.js) give the same amounts as spend/payments.share / split."""
import json
import os
import re
import shutil
import subprocess
import sys
from decimal import Decimal

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.spend import payments  # noqa: E402

SPEND_JS = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "js", "views", "spend.js"))

# spend.js is a browser script: only the pure helpers are cut out of it and run in a bare vm context.
RUNNER = r"""
const fs = require('fs'), vm = require('vm');
const src = fs.readFileSync(process.argv[process.argv.length - 1], 'utf8');
const m = src.match(/function spShare[\s\S]*?\n}\nfunction spSplit[\s\S]*?\n}\n/);
const ctx = vm.createContext({});
vm.runInContext(m[0] + ';globalThis.__f = { spShare, spSplit };', ctx);
const calls = JSON.parse(fs.readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(calls.map(([v, w]) => ctx.__f.spSplit(v, w))));
"""

CASES = [
    (1_000_000, ["30", "70"]),
    (999_999_999, ["33.33", "33.33", "33.34"]),
    (1, ["50", "50"]),
    (10_000_001, ["1", "1", "1"]),
    (999_999_999_999_999, ["1", "99"]),
    (999_999_999_999_999, ["33.33", "66.67"]),
    (123_456_789, ["12.5", "37.5", "50"]),
    (7_777_777, ["0.01", "99.99"]),
    (1_000_003, ["45.45", "54.55"]),
]


def test_split_parity():
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not on PATH")
    assert re.search(r"function spSplit", open(SPEND_JS, encoding="utf-8").read())
    proc = subprocess.run([node, "-e", RUNNER, "--", SPEND_JS], input=json.dumps([[v, [float(w) for w in ws]] for v, ws in CASES]).encode(),
                          capture_output=True, timeout=30)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    got = json.loads(proc.stdout)
    for (v, ws), g in zip(CASES, got):
        want = payments.split(v, [Decimal(w) for w in ws])
        assert g == want, (v, ws, g, want)
        assert sum(g) == v
