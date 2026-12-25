"""UI11 part 1: IPs beside the VMs an inbox item names (rule 9), and the Điều hành headline."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from app import vm_ip
from app.routers.home import _add_ips


def test_inbox_lines_naming_a_vm_carry_its_ip(monkeypatch):
    idx = {("", "vc1-vm-001"): "10.0.0.1", ("", "vc1-vm-002"): "10.0.0.2", ("vc2", "vc1-vm-001"): "10.2.0.1"}
    monkeypatch.setattr(vm_ip, "index", lambda db: idx)
    source = {"title": "Job 7 · vc1-vm-002.", "entity": {"type": "vm", "name": "x"}}
    items = [{"title": "VC1-VM-001: 2 cảnh báo Sophos", "events": [source, {"title": "vc1-vm-001", "entity": {"vc": "vc2"}}]},
             {"title": "vc1-vm-001 và vc1-vm-002", "events": [{"title": "Ổ đĩa vc1-vm-001 (10.0.0.1)"}]}]
    _add_ips(None, items)
    assert items[0]["ip"] == "10.0.0.1" and [e["ip"] for e in items[0]["events"]] == ["10.0.0.2", "10.2.0.1"]
    assert "ip" not in items[1] and "ip" not in items[1]["events"][0]      # two VMs in one title; IP already written
    assert "ip" not in source                                             # the cached event is not written to
    plain = [{"title": "2 VM chưa có backup", "detail": "vc1-vm-001, vc1-vm-002 → Thêm policy.", "events": []}]
    _add_ips(None, plain)
    assert plain[0]["detail"] == "vc1-vm-001 (10.0.0.1), vc1-vm-002 (10.0.0.2) → Thêm policy."
    text = "Đã dùng 91,3 % (1.234,5 GB / 2.000,0 GB),còn 3 ngày → mở rộng, hoặc dời."      # decimal commas stay as written
    figures = [{"title": "Datastore ds-01", "detail": text, "events": []}]
    _add_ips(None, figures)
    assert figures[0]["detail"] == text


def test_headline_is_the_decision_and_the_figures_follow():
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not on PATH")
    src = (Path(__file__).resolve().parents[2] / "frontend" / "js" / "views" / "executive.js").read_text(encoding="utf-8")
    parts = [re.search(p, src, re.S | re.M).group(0) for p in (r"^const execPct = .*?$", r"^function execHeadline\(.*?^}")]
    out = subprocess.run([node, "-e", "const fmtNum = (v) => String(Math.round(v)), uiNumber = String, uiLevelWord = () => 'vượt ngưỡng';\n" + "\n".join(parts) + """
console.log(JSON.stringify(execHeadline([{name: 'DR (vc1)', lost: true, cpu: 44, ram: 135}, {name: 'B'}], 'crit', 'crit',
  [{decision: 'Bổ sung host dự phòng cho 2 cluster.'}], 1)))"""], capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == ["Cần duyệt: bổ sung host dự phòng cho 2 cluster.",
                               "2 mục vượt ngưỡng, nặng nhất DR (vc1) (mất 1 host: CPU 44\u00a0%, RAM 135\u00a0% so với ngưỡng)."]
