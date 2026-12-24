"""uiMoneyParse (frontend/js/ui.js): amounts pasted into a money box, run in node."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

UI_JS = Path(__file__).resolve().parents[2] / "frontend" / "js" / "ui.js"
CASES = {
    "1.200.000.000": "1200000000", "1.200.000.000 đ": "1200000000", "1.200.000,00": "1200000", "1,200,000.00 VND": "1200000",
    " 435 600 000 ₫": "435600000", "1.200.000 VNĐ": "1200000", "1.200.000 vnđ": "1200000", "1.200": "1200", "1,200": "1200", "007": "7", "0": "0",
    "1.25": None, "1.200.000,50": None, "1.20.000": None, "1.200,000": None, "-5": None, "1,2 tỷ": None, "abc": None, "": None,
}


def test_money_paste():
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not on PATH")
    fn = re.search(r"^function uiMoneyParse\(.*?^}", UI_JS.read_text(encoding="utf-8"), re.S | re.M).group(0)
    out = subprocess.run([node, "-e", f"{fn}\nconsole.log(JSON.stringify({json.dumps(list(CASES))}.map(uiMoneyParse)))"],
                         capture_output=True, text=True, check=True).stdout
    assert dict(zip(CASES, json.loads(out))) == CASES
