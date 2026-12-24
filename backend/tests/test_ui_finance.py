"""Finance pages (UI9-8), run in node: the pre-submit warning of next year's plan and what a list filter remembers."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

VIEWS = Path(__file__).resolve().parents[2] / "frontend" / "js" / "views"


def _run(name, fn, code):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not on PATH")
    src = re.search(rf"^function {fn}\(.*?^}}", (VIEWS / name).read_text(encoding="utf-8"), re.S | re.M).group(0)
    return json.loads(subprocess.run([node, "-e", src + "\n" + code], capture_output=True, text=True, check=True).stdout)


def test_submit_check_counts_unpriced_and_excluded_lines():
    line = lambda title, amount, included=True, applied=None: {"title": title, "amountNet": amount, "included": included, "appliedCode": applied}
    plan = {"fiscalYear": 2027, "summary": {"total": 5000, "count": 6},
            "lines": [line("A", 0), line("B", 0), line("C", 0), line("D", 0), line("E", 0, False), line("F", 0, True, "CPX-1"), line("G", 100)]}
    msg = _run("spend_plan.js", "bpSubmitCheck",
               f"const BP_DEVICE = () => true, spMoney = v => v + ' đ';\nconsole.log(JSON.stringify(bpSubmitCheck({json.dumps(plan)})))")
    assert "tổng 5000 đ sau VAT, 6 dòng, 1 dòng bị loại." in msg
    assert "4 dòng chưa có giá dự toán (0 đ): A; B; C…" in msg


def test_list_filter_does_not_remember_search_text():
    saved = _run("spend.js", "spFilterSync",
                 "let saved; const uiSetHashParams = () => {}, spFilterPrefs = () => ({}), uiSetPref = (k, v) => { saved = v; };\n"
                 "spFilterSync('opex', {q: 'dell', status: 'active', ven: ''});\nconsole.log(saved)")
    assert saved == {"opex": "status=active"}
