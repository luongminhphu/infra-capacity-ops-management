"""UI11 part 7 (owners, security, reclaim): page rules of the frontend, run in node."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

VIEWS = Path(__file__).resolve().parents[2] / "frontend" / "js" / "views"
STUBS = """const fmtInt = String, sbMoney = (v) => `${v} đ`, esc = (s) => String(s);
const uiVerdict = (level, meta, sentence, points) => ({ level, sentence, points });
"""


def _src(file):
    return (VIEWS / file).read_text(encoding="utf-8")


def _fn(file, name):
    return re.search(rf"^function {name}\(.*?^}}", _src(file), re.S | re.M).group(0)


def _run(script):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not on PATH")
    return json.loads(subprocess.run([node, "-e", script], capture_output=True, text=True, check=True).stdout)


def test_reclaim_verdict_names_the_first_thing_to_do():
    consts = re.search(r"^const RC_NEXT = .*?};", _src("showback.js"), re.S | re.M).group(0)
    data = {"year": 2026, "pricesMissing": True, "unpricedCuts": 49, "total": {"count": 11, "saving": 0},
            "byKind": {"snapshot": {"label": "Xoá snapshot cũ", "count": 8, "saving": 0}, "idle": {"label": "x", "count": 3, "saving": 0}}}
    out = _run(f"{STUBS}{consts}\n{_fn('showback.js', 'rcKindOrder')}\n{_fn('showback.js', 'rcVerdict')}\n"
               f"console.log(JSON.stringify(rcVerdict({json.dumps(data)}, true)))")
    assert out["sentence"] == ("11 đề xuất dọn rác, chưa tính được tiền vì chưa có đơn giá 2026. "
                               "Làm trước: xác nhận rồi xoá snapshot cũ trên vCenter (8 đề xuất).")
    assert out["points"] == ["49 đề xuất giảm vCPU / RAM chưa hiện trong danh sách vì chưa có đơn giá."]


def test_suggestion_button_says_how_many_vms_it_takes():
    s = {"systemId": 1, "code": "SYS-0001", "name": "Core", "vms": 4}
    items = [{"ciId": 7, "suggest": s}, {"ciId": 8, "suggest": s}, {"ciId": 9, "suggest": None}]
    many, one = _run(f"{STUBS}{_fn('owners.js', 'osHintHtml')}\n{re.search(r'^function osEvidence.*$', _src('owners.js'), re.M).group(0)}\nconst it = {json.dumps(items)};\n"
                     "console.log(JSON.stringify([osHintHtml(it[0], it), osHintHtml(it[0], [it[0]])]))")
    assert "Gán 2 VM cùng gợi ý" in many and 'data-os-one="7"' in many
    assert "Gán theo gợi ý" in one and "data-os-one" not in one


def test_only_strong_suggestion_groups_are_ticked_first():
    def vm(i, sys, folder, vms, tie=False):
        return {"ciId": i, "vcenterKey": "vc1", "folderPath": folder, "suggest": {"systemId": sys, "vms": vms, "of": vms, "tie": tie}}
    items = [vm(1, 1, "/a", 1), vm(2, 1, "/a", 1), vm(3, 2, "/b", 3), vm(4, 3, "/c", 4, True), {"ciId": 5, "suggest": None}]
    out = _run(f"{STUBS}{_fn('owners.js', 'osSuggestGroups')}\nconsole.log(JSON.stringify(osSuggestGroups({json.dumps(items)}).map(g => [g.ids, g.sure])))")
    assert out == [[[3], True], [[1, 2], False], [[4], False]]


def test_open_review_dialog_prefills_the_first_period_not_opened_yet():
    lists = [{"nextLabel": "2026-H2", "startMonths": [1, 7], "items": items}
             for items in ([], [{"periodLabel": "2026-H2"}], [{"periodLabel": "2026-H2", "children": [{"periodLabel": "2027-H1"}]}])]
    out = _run(f"{_fn('owners.js', 'rvNextFree')}\nconsole.log(JSON.stringify({json.dumps(lists)}.map(rvNextFree)))")
    assert out == ["2026-H2", "2027-H1", "2027-H2"]
