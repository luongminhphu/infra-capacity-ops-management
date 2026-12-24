"""itsmGuess (review dialog prefill): numbers are taken only when a quantity is stated exactly once."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

JS = Path(__file__).resolve().parents[2] / "frontend/js/views/itsm.js"


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_guess_reads_only_unambiguous_quantities():
    fn = re.search(r"^function itsmGuess.*?^}$", JS.read_text(encoding="utf-8"), re.S | re.M).group(0)
    texts = ["2 VM Ubuntu 22.04 8 vCPU, 8GB RAM, ổ 200GB", "Tăng từ 4 vCPU lên 8 vCPU, RAM: 16 GB", "Xin cấp máy chủ mới"]
    out = subprocess.run(["node", "-e", f"{fn}\nconsole.log(JSON.stringify({json.dumps(texts)}.map(itsmGuess)))"],
                         capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == [{"qty": "2", "vcpu": "8", "ram_gb": "8", "disk_gb": "200"}, {"ram_gb": "16"}, {}]
