"""Frontend rules of the owner / security pages, run in node: lifecycle's heaviest item and the showback flow merge."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

VIEWS = Path(__file__).resolve().parents[2] / "frontend" / "js" / "views"
STUBS = "const uiNumber = String, fmtInt = String; const lcOverdueDays = (r) => r.days;\n"


def _fn(file, name):
    return re.search(rf"^function {name}\(.*?^}}", (VIEWS / file).read_text(encoding="utf-8"), re.S | re.M).group(0)


def _run(script):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not on PATH")
    return json.loads(subprocess.run([node, "-e", script], capture_output=True, text=True, check=True).stdout)


def test_lifecycle_heaviest_item():
    cert = {"kindLabel": "vCenter", "name": "vc1", "error": None, "daysLeft": -3, "level": "crit"}
    vmsa = [{"overdue": True, "level": "crit", "cvss": c, "days": n, "productLabel": "ESXi", "name": h, "vmsa": "VMSA-1"} for h, c, n in (("a", 7.5, 900), ("b", 9.8, 10), ("c", 9.8, 40))]
    life = {"daysLeft": -100, "level": "crit", "productLabel": "ESXi", "name": "h1", "version": "7.0"}
    cases = [{"certs": [cert], "vmsa": vmsa, "lifecycle": [life]},
             {"certs": [{**cert, "daysLeft": 20, "level": "warn"}], "vmsa": vmsa, "lifecycle": [life]},
             {"certs": [{**cert, "daysLeft": 20, "level": "warn"}], "vmsa": [], "lifecycle": [life]},
             {"certs": [], "vmsa": [{**vmsa[1], "overdue": False}], "lifecycle": [{**life, "daysLeft": 300, "level": "warn"}]},
             {"certs": [], "vmsa": [], "lifecycle": []}]
    out = _run(f"{STUBS}{_fn('lifecycle.js', 'lcWorst')}\nconsole.log(JSON.stringify({json.dumps(cases)}.map(lcWorst)))")
    assert [r and r["kind"] for r in out] == ["certs", "vmsa", "lifecycle", "vmsa", None]
    assert out[0]["text"] == "Chứng chỉ vCenter vc1 đã hết hạn 3 ngày."
    assert out[1]["text"].startswith("ESXi c chưa vá")      # highest CVSS first, then the most overdue
    assert out[3]["text"] == "ESXi b chưa vá VMSA-1 (CVSS 9.8)."      # its level is worse than an EoGS 300 days away
    assert out[2]["text"] == "ESXi h1 7.0 đã hết hỗ trợ chung (EoGS) 100 ngày."


def test_showback_flow_merges_small_systems():
    consts = "\n".join(re.findall(r"^const SB_(?:PARTS|TOP|NAMED|MIN_SHARE|UNASSIGNED|NO_DEPT) = .*$", (VIEWS / "showback.js").read_text(encoding="utf-8"), re.M))

    def vm(sid, total):
        system = None if sid is None else {"id": sid, "code": f"S{sid}", "name": "x", "department": "IT"}
        return {"system": system, "cost": {"cpu": total, "ram": 0, "disk": 0, "backup": 0, "license": 0, "total": total}}

    # 1000 in total, floor = 30: the 8 largest keep their name (8 = 20 < 30), 9 and 10 merge; a single small system never merges
    big = [vm(None, 470)] + [vm(i, 70) for i in range(1, 8)] + [vm(8, 20)]
    cases = [{"vms": big + [vm(9, 12), vm(10, 8)]}, {"vms": big + [vm(9, 20)]}, {"vms": [vm(None, 990), vm(1, 4), vm(2, 3), vm(3, 3)]}]
    out = _run(f"{consts}\n{_fn('showback.js', 'sbFlow')}\nconsole.log(JSON.stringify({json.dumps(cases)}.map(sbFlow)))")
    assert out[0]["nodes"]["s:other"] == "Khác (2 hệ thống)"
    assert ["p:cpu", "s:other", 20] in out[0]["links"] and ["p:cpu", "s:8", 20] in out[0]["links"]
    assert out[0]["nodes"]["s:none"] == "Chưa gán hệ thống" and out[0]["nodes"]["d:Chưa có phòng ban"] == "Chưa có phòng ban"
    assert "s:other" not in out[1]["nodes"] and "s:9" in out[1]["nodes"]
    assert "s:other" not in out[2]["nodes"] and "s:3" in out[2]["nodes"]
