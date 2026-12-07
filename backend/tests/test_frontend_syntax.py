"""Every frontend script parses (no build step, so a syntax error only shows in the browser)."""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2] / "frontend" / "js"
NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="node not installed")
@pytest.mark.parametrize("path", sorted(p for p in ROOT.rglob("*.js") if "vendor" not in p.parts), ids=lambda p: p.name)
def test_script_parses(path):
    r = subprocess.run([NODE, "--check", str(path)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-800:]
