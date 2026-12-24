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
    src = JS.read_text(encoding="utf-8")
    fn = re.search(r"^function itsmGuess.*?^}$", src, re.S | re.M).group(0)
    full = {"qty": "2", "vcpu": "8", "ram_gb": "8", "disk_gb": "200"}
    cases = [("2 VM Ubuntu 22.04 8 vCPU, 8GB RAM, ổ 200GB", full), ("Tăng từ 4 vCPU lên 8 vCPU, RAM: 16 GB", {}), ("Xin cấp máy chủ mới", {}),
             ("RAM: 16 GB\nDisk: 200 GB", {"ram_gb": "16", "disk_gb": "200"}),      # labels first, one per line
             ("16 GB\nRAM\n200 GB\nDisk", {}),                                      # a number never joins the next line's label
             ("Tổng 64GB RAM cho 4 VM", {}), ("1.5GB RAM", {}), ("8GB RAM 200GB, ổ C 100GB", {}),
             ("VM1: 8GB RAM\nVM2: 16GB RAM", {}), ("2 ổ 100GB", {}),
             ("Windows Server 2022 VM, 8 vCPU, 16GB RAM", {"vcpu": "8", "ram_gb": "16"}), ("Hỗ trợ 24/7 VM", {}), ("Total 64GB RAM cho 4 VM", {}),
             ("Tong 64GB RAM", {}), ("8 vCPU, 16GB RAM, 2x100GB SSD", {}), ("vCPU: 2-4", {}), ("vCPU: 8.5", {}), ("vCPU: 8", {"vcpu": "8"})]
    out = subprocess.run(["node", "-e", f"{fn}\nconsole.log(JSON.stringify({json.dumps([c for c, _ in cases])}.map(itsmGuess)))"],
                         capture_output=True, text=True, check=True).stdout
    assert dict(zip([c for c, _ in cases], json.loads(out))) == dict(cases)
