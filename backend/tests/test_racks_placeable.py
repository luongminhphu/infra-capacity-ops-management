"""rkPlaceable (frontend/js/views/racks.js): devices offered by "Đặt thiết bị vào tủ rack" for a rack's site, run in a bare node vm."""
import json
import os
import shutil
import subprocess

import pytest

RACKS_JS = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "js", "views", "racks.js"))
RUNNER = r"""
const fs = require('fs'), vm = require('vm');
const src = fs.readFileSync(process.argv[process.argv.length - 1], 'utf8');
const ctx = vm.createContext({});
vm.runInContext(src.match(/function rkPlaceable[\s\S]*?\n}\n/)[0] + ';globalThis.__f = rkPlaceable;', ctx);
const { items, site, withUnknown } = JSON.parse(fs.readFileSync(0, 'utf8'));
const r = ctx.__f(items, site, withUnknown);
process.stdout.write(JSON.stringify([r.rows.map(a => a.id), r.unknown, r.office]));
"""


def _run(site, with_unknown=False):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not on PATH")
    base = {"category": "network", "qty": 1, "siteCode": "AB"}
    items = [dict(base, id=i, **kw) for i, kw in enumerate([
        {}, {"siteCode": "DC"}, {"siteCode": "DR"}, {"siteCode": None},                 # 0-3: one per site, 3 = no site
        {"category": "office"}, {"kind": "AP"}, {"kind": None, "suggestedKind": "AP"},  # 4-6: never go into a rack
        {"kind": "SW", "suggestedKind": "AP"},                                          # 7: the declared kind wins
        {"rackId": 9}, {"removed": True}, {"component": True}, {"qty": 2},              # 8-11: not free to place
        {"category": "office", "siteCode": None},                                       # 12: not counted as "no site"
        {"category": "server", "suggestedKind": "AP"}])]                                # 13: "CB-AP-01" = application server
    p = subprocess.run([node, "-e", RUNNER, "--", RACKS_JS], input=json.dumps(dict(items=items, site=site, withUnknown=with_unknown)).encode(),
                       capture_output=True, timeout=30)
    assert p.returncode == 0, p.stderr.decode()
    return json.loads(p.stdout)


@pytest.mark.parametrize("site,ids", [("AB", [0, 7, 13]), ("DC", [1]), ("DR", [2]), ("HN", [])])
def test_only_devices_of_the_rack_site(site, ids):
    assert _run(site) == [ids, 1, 3 if site == "AB" else 0]


def test_undeclared_site_on_request_only():
    assert _run("DC", True) == [[1, 3], 1, 0]


def test_rack_without_site_takes_every_site():
    assert _run(None) == [[0, 1, 2, 3, 7, 13], 0, 4]
