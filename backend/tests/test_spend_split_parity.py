"""spShare / spSplit / spInstalmentAmount (frontend/js/views/spend.js) give the same amounts as spend/payments.share / split and
the instalment API."""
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

from test_spend_opex import _opex, admin, app_, editor  # noqa: E402,F401  (fixtures)

SPEND_JS = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "js", "views", "spend.js"))

# spend.js is a browser script: only the pure helpers are cut out of it and run in a bare vm context.
RUNNER = r"""
const fs = require('fs'), vm = require('vm');
const src = fs.readFileSync(process.argv[process.argv.length - 1], 'utf8');
const m = src.match(/function spShare[\s\S]*?\n}\nfunction spSplit[\s\S]*?\n}\n[\s\S]*?function spInstalmentAmount[\s\S]*?\n}\n/);
const ctx = vm.createContext({});
vm.runInContext(m[0] + ';globalThis.__f = { spShare, spSplit, spInstalmentAmount };', ctx);
const calls = JSON.parse(fs.readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(calls.map(([fn, ...a]) => ctx.__f[fn](...a))));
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


def _js(calls):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not on PATH")
    assert re.search(r"function spInstalmentAmount", open(SPEND_JS, encoding="utf-8").read())
    proc = subprocess.run([node, "-e", RUNNER, "--", SPEND_JS], input=json.dumps(calls).encode(), capture_output=True, timeout=30)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    return json.loads(proc.stdout)


def test_split_parity():
    got = _js([["spSplit", v, [float(w) for w in ws]] for v, ws in CASES])
    for (v, ws), g in zip(CASES, got):
        want = payments.split(v, [Decimal(w) for w in ws])
        assert g == want, (v, ws, g, want)
        assert sum(g) == v


# --- instalment form vs. the real API -----------------------------------------------------------------------------------------
def _contract(editor, net):
    o = editor.post("/api/spend/opex", json=_opex(assets=[], amountNet=net)).json()
    return editor.post("/api/spend/contracts", json={"title": "HĐ", "opexCode": o["code"]}).json()


def _pay(c, *parts):
    return "/".join([f"/api/spend/contracts/{c['code']}/payments", *map(str, parts)])


def _others(items, skip=None):
    return [{"percent": i["percent"], "amount": i["amount"]} for i in items if i["id"] != skip]


# (net before VAT, existing instalment bodies, index of the instalment to (re)save or None for a new one, its percent)
SCENARIOS = [
    (909_090_914, [{"percent": 50}], None, 50),                                   # 1.000.000.005 split 50 / 50
    (1_000_000_000, [{"percent": 30}, {"percent": 40}, {"percent": 30}], 1, 40),    # edit the middle one of 30 / 40 / 30
    (1_000_000_000, [{"percent": 30}, {"percent": 40}, {"percent": 30}], 2, 30),    # edit the one that completes 100 %
    (1_000_000_000, [{"percent": 30}, {"amount": 500_000_001}], None, 70),         # another instalment has no percent
    (1_000_000_000, [{"percent": 30}], None, 30),
]


@pytest.mark.parametrize("net, existing, idx, pct", SCENARIOS)
def test_instalment_amount_parity(editor, net, existing, idx, pct):
    c = _contract(editor, net)
    for i, body in enumerate(existing):
        d = editor.post(_pay(c), json={"title": f"Đợt {i}", **body}).json()
    items = d["items"]
    value = d["contractValue"]
    target = items[idx] if idx is not None else None
    other = _others(items, target and target["id"])
    want = _js([["spInstalmentAmount", value, pct, other]])[0]
    if target:
        r = editor.put(_pay(c, target["id"]), json={"title": "x", "percent": pct, "rowVersion": target["rowVersion"]})
        got = next(i for i in r.json()["items"] if i["id"] == target["id"])["amount"]
    else:
        r = editor.post(_pay(c), json={"title": "x", "percent": pct})
        got = r.json()["items"][-1]["amount"]
    assert r.status_code == 200, r.text
    assert got == want, (got, want)


def test_instalment_amount_without_value_is_null():
    assert _js([["spInstalmentAmount", None, 30, []], ["spInstalmentAmount", 0, 30, []], ["spInstalmentAmount", 100, None, []]]) == [None] * 3


def test_negative_remainder_is_rejected(editor):
    c = _contract(editor, 1_000_000_000)                                       # 1,1 tỷ
    editor.post(_pay(c), json={"title": "A", "percent": 60, "amount": 1_200_000_000})   # stored amount above the contract value
    r = editor.post(_pay(c), json={"title": "B", "percent": 40})
    assert r.status_code == 400 and r.json()["field"] == "percent", r.text
    assert _js([["spInstalmentAmount", 1_100_000_000, 40, [{"percent": 60, "amount": 1_000_000_000}]]])[0] == 100_000_000
    assert _js([["spInstalmentAmount", 1_100_000_000, 40, [{"percent": 60, "amount": 1_200_000_000}]]])[0] < 0


def test_edit_keeps_stored_amount_when_only_title_changes(editor):
    c = _contract(editor, 1_000_000_000)
    d = editor.post(_pay(c), json={"title": "A", "percent": 30, "amount": 300_000_500}).json()
    p = d["items"][0]
    assert p["amount"] == 300_000_500
    # body exactly as the edit form sends it when only the title changed (percent and amount both filled in)
    r = editor.put(_pay(c, p["id"]), json={"title": "B", "percent": p["percent"], "amount": p["amount"], "dueDate": None,
                                          "condition": "", "note": "", "rowVersion": p["rowVersion"]})
    assert r.status_code == 200, r.text
    assert r.json()["items"][0]["amount"] == 300_000_500 and r.json()["items"][0]["title"] == "B"
