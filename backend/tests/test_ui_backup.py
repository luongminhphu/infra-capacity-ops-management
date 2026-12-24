"""Pure helpers of the Backup pages (frontend/js/views/backup*.js), run in node."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

VIEWS = Path(__file__).resolve().parents[2] / "frontend" / "js" / "views"


def _const(file, name):
    """A top-level `const name = ...;` or `function name(...) {...}` of a view."""
    src = (VIEWS / file).read_text(encoding="utf-8")
    for rx in (rf"^function {name}\(.*?^}}", rf"^const {name} = [^\n]*;(?: *//[^\n]*)?$", rf"^const {name} = .*?^}}\)?;"):
        m = re.search(rx, src, re.M if "[^" in rx else re.S | re.M)
        if m:
            return m.group(0)
    raise AssertionError(name)


def test_cell_labels_and_state_gloss():
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not on PATH")
    code = "\n".join([
        "const esc = (s) => s;",
        _const("backup.js", "bkCells"),
        _const("backup_appliance.js", "BKA_STATE_VI"), _const("backup_appliance.js", "bkaGloss"),
        """console.log(JSON.stringify([
          bkCells('<tr><td>x</td><td class="num">1</td></tr>', ['Tên', 'Số']),
          bkaGloss('PSU 2: Failed, Not Present'), bkaGloss('Failed (Lỗi)')]));"""])
    out = json.loads(subprocess.run([node, "-e", code], capture_output=True, text=True, check=True).stdout)
    assert out == ['<tr><td>x</td><td data-label="Số" class="num">1</td></tr>',
                   "PSU 2: Failed (Lỗi), Not Present (Không có mặt)", "Failed (Lỗi)"]
