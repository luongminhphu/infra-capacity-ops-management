"""enGraphLayout (frontend/js/views/entity.js): left-to-right tree layout of the impact graph, run in a bare node vm."""
import json
import os
import shutil
import subprocess
import time

import pytest

ENTITY_JS = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "js", "views", "entity.js"))

RUNNER = r"""
const fs = require('fs'), vm = require('vm');
const src = fs.readFileSync(process.argv[process.argv.length - 1], 'utf8');
const m = src.match(/function enGraphLayout[\s\S]*?\n}\n/);
const ctx = vm.createContext({});
vm.runInContext(m[0] + ';globalThis.__f = enGraphLayout;', ctx);
const { root, items, edges } = JSON.parse(fs.readFileSync(0, 'utf8'));
const r = ctx.__f(root, items, edges);
process.stdout.write(JSON.stringify({ ...r, tree: [...r.tree] }));
"""


def _layout(root, items, edges):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not on PATH")
    p = subprocess.run([node, "-e", RUNNER, "--", ENTITY_JS], input=json.dumps(dict(root=root, items=items, edges=edges)).encode(),
                       capture_output=True, timeout=30)
    assert p.returncode == 0, p.stderr.decode()
    r = json.loads(p.stdout)
    r["tree"] = set(r["tree"])
    return r


def _item(i, t, name, level):
    return {"id": i, "type": t, "name": name, "level": level}


def _edge(s, t, weak=False):
    return {"source": s, "target": t, "kind": "x", "weak": weak}


def _fleet():
    items = [_item(2, "hypervisor_host", "esx1", 1)]
    edges = [_edge(2, 1)]
    for i in range(31):
        items.append(_item(100 + i, "vm", f"vm{i:02d}", 2))
        edges.append(_edge(100 + i, 2))
    for i in range(22):
        items.append(_item(200 + i, "backup_client", f"vm{i:02d}", 3))
        edges.append(_edge(100 + i, 200 + i))
    return items, edges


def test_fleet_rows_align():
    items, edges = _fleet()
    r = _layout(1, items, edges)
    pos, H, W = r["pos"], r["rowH"], r["colW"]
    assert r["rows"] == 31 and r["cols"] == 4
    for i in range(22):
        assert pos[str(200 + i)]["y"] == pos[str(100 + i)]["y"]
    vm_y = [pos[str(100 + i)]["y"] for i in range(31)]
    assert len(set(vm_y)) == 31
    assert all(b - a >= H for a, b in zip(sorted(vm_y), sorted(vm_y)[1:]))
    assert pos["2"]["y"] == pos["1"]["y"] == min(vm_y) == 0   # top-aligned: root, host and first VM share row 0
    assert len({(p["x"], p["y"]) for p in pos.values()}) == len(pos) == 55
    lvl = {1: 0, 2: 1}
    lvl.update({100 + i: 2 for i in range(31)})
    lvl.update({200 + i: 3 for i in range(22)})
    assert all(pos[str(k)]["x"] == v * W for k, v in lvl.items())


def test_vm_with_two_clients_sits_on_the_first():
    items = [_item(2, "vm", "a", 1), _item(3, "backup_client", "a", 2), _item(4, "backup_client", "b", 2)]
    r = _layout(1, items, [_edge(2, 1), _edge(2, 3), _edge(2, 4, True)])
    p = r["pos"]
    assert p["3"]["y"] != p["4"]["y"] and p["2"]["y"] == min(p["3"]["y"], p["4"]["y"])


def test_missing_parent_hangs_off_root_without_tree_edge():
    items = [_item(10 + i, "vm", f"v{i}", 2) for i in range(3)] + [_item(20 + i, "backup_client", f"v{i}", 3) for i in range(3)]
    edges = [_edge(10 + i, 20 + i) for i in range(3)]
    r = _layout(1, items, edges)
    assert len(r["pos"]) == 7
    assert not any(k.startswith("1-") or k.endswith("-1") for k in r["tree"])
    assert all(f"{10 + i}-{20 + i}" in r["tree"] for i in range(3))


def test_second_parent_edge_is_outside_tree():
    items = [_item(2, "hypervisor_host", "h", 1), _item(3, "datastore", "d1", 1), _item(4, "datastore", "d2", 1), _item(5, "vm", "v", 2)]
    r = _layout(1, items, [_edge(2, 1), _edge(3, 1), _edge(4, 1), _edge(5, 2), _edge(5, 3), _edge(5, 4)])
    assert len(r["pos"]) == 5 and len({(p["x"], p["y"]) for p in r["pos"].values()}) == 5
    in_tree = [k for k in r["tree"] if k.endswith("-5")]
    assert len(in_tree) == 1  # the other two VM edges are drawn but do not place anything


def test_cycles_and_duplicate_edges_terminate():
    items = [_item(2, "vm", "a", 1), _item(3, "vm", "b", 1), _item(4, "backup_client", "c", 2)]
    edges = [_edge(2, 1), _edge(1, 2), _edge(2, 3), _edge(3, 2), _edge(3, 4), _edge(4, 3), _edge(4, 2), _edge(2, 2)]
    r = _layout(1, items, edges)
    assert set(r["pos"]) == {"1", "2", "3", "4"}


def test_300_nodes_fast():
    items, edges = [], []
    for lvl in range(1, 5):
        for i in range(75):
            nid = lvl * 1000 + i
            items.append(_item(nid, "vm", f"n{lvl}-{i:02d}", lvl))
            edges.append(_edge(nid, 1 if lvl == 1 else (lvl - 1) * 1000 + i))
    t = time.time()
    r = _layout(1, items, edges)
    assert len(r["pos"]) == 301 and r["cols"] == 5 and r["rows"] == 75
    assert time.time() - t < 5   # includes node start-up
