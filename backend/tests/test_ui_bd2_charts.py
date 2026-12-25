"""Pure views of the Backup and budget overview charts (backup.js, spend_report.js), run in node with real figures."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

VIEWS = Path(__file__).resolve().parents[2] / "frontend" / "js" / "views"
STUBS = """const uiNumber = (v, d) => String(d === undefined ? v : Number(v.toFixed(d))), srShort = (v) => v + ' đ', SR_CASH_MIN_PCT = 20;
const L = ['ok', 'warn', 'bad', 'crit'], uiLevelCmp = (a, b) => L.indexOf(b) - L.indexOf(a), fmtInt = String;
"""


def run(file, name, *cases, tail=""):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not on PATH")
    src = (VIEWS / file).read_text(encoding="utf-8")
    fn = re.search(rf"^function {name}\(.*?^}}", src, re.S | re.M).group(0)
    consts = "\n".join(re.findall(r"^const (?:BK_GROUP_ORDER|bkNightJobs|BK_LV_RANK|bkPoolBlind) .*$|^const bkPoolValue .*\n.*$", src, re.M))
    js = f"{STUBS}{consts}\n{fn}\nconsole.log(JSON.stringify({json.dumps(cases)}.map(a => {name}(...a{tail}))))"
    return json.loads(subprocess.run([node, "-e", js], capture_output=True, text=True, check=True).stdout)


def night(day, failed=None, success=10, **groups):
    return {"date": day, "success": success, "partial": 0, "failed": sum(groups.values()) if failed is None else failed, "byGroup": groups}


GROUPS = [{"group": g, "short": g.upper()} for g in ("client", "storage", "snapshot", "data", "config")] + [{"group": "other", "short": "Khác"}]


def fail_view(*nights):
    return run("backup.js", "bkFailView", [list(nights), GROUPS], tail=", (d) => d")[0]


def test_failures_top_three_causes_and_rest_add_up():
    v = fail_view(night("d1", client=3, data=1, config=1), night("d2", storage=16, client=1, snapshot=2, other=2))
    assert v["title"] == "Đêm d2 lỗi nhiều nhất: 21 job, 16 do STORAGE"
    assert [(s["label"], s["data"]) for s in v["series"]] == [("CLIENT", [3, 1]), ("STORAGE", [0, 16]), ("SNAPSHOT", [0, 2]), ("Khác", [2, 2])]
    assert [sum(c) for c in zip(*(s["data"] for s in v["series"]))] == v["totals"] == [5, 21]


def test_failures_unknown_cause_clean_empty_and_older_pod():
    assert fail_view(night("d1", other=4))["title"] == "Đêm d1 lỗi nhiều nhất: 4 job, 4 chưa rõ nguyên nhân"
    assert fail_view(night("d1", client=2, storage=2))["title"] == "Đêm d1 lỗi nhiều nhất: 4 job"
    assert fail_view(night("d1"), night("d2", success=0))["title"] == "Không có job lỗi trong 1 đêm có dữ liệu"
    assert fail_view(night("d1", success=0))["title"] == "Chưa có dữ liệu job trong kỳ này"
    old = {k: v for k, v in night("d1", failed=7).items() if k != "byGroup"}
    assert [s["label"] for s in fail_view(old)["series"]] == ["Lỗi"]


def pool(name, status, pct, days, reason=None):
    return {"name": name, "status": status, "usedPct": pct, "levelReason": reason, "fill": {"daysToHwm": days, "note": "không tăng"}}


def test_pools_worst_first_and_none_that_needs_a_look_is_hidden():
    pools = [pool("a", "ok", 70, 381), pool("b", "ok", None, None), pool("c", "warn", 88, 51, "đã dùng 88%"), pool("d", "crit", 44, 0, "đã chạm"), pool("e", "ok", 10, None)]
    rows = run("backup.js", "bkPoolRows", [pools])[0]
    assert [(r["name"], r["text"]) for r in rows] == [("d", "đã chạm"), ("c", "đã dùng 88%"), ("b", "chưa có số đo"), ("a", "còn 381 ngày tới ngưỡng dừng ghi")]
    rows = run("backup.js", "bkPoolRows", [[pool(str(i), "ok", 10, None) for i in range(4)] + [pools[1]]])[0]
    assert [r["name"] for r in rows] == ["b", "0", "1", "2"]
    one = [{**pools[1], "text": "chưa có số đo"}]
    assert run("backup.js", "bkPoolTitle", [one, one[0]], [pools[:2], pools[0]], [pools, {**pools[3], "text": "đã chạm"}], [[pools[2]], {**pools[2], "text": ""}]) == [
        "1 disk pool chưa có số đo", "1 disk pool an toàn, 1 disk pool chưa có số đo", "2 / 5 disk pool cần xem, gấp nhất d: đã chạm", "c"]
    assert len(run("backup.js", "bkPoolRows", [[pool(str(i), "crit", 99, 0, "x") for i in range(6)]])[0]) == 6


def col(key, paid=0, signed=0, unsigned=0):
    return {"key": key, "label": key, "paid": paid, "dueSigned": signed, "dueUnsigned": unsigned}


def ex(current, *cols, budget=1000, pct=50, over=(), years=None):
    have = {c["key"]: c for c in cols}
    keys = ["before", "m1", "m2", "m3", "after", "none"]
    return [{"totals": {"budget": budget}, "scheduleOverLines": [{"over": o} for o in over], "byYear": [{"budget": budget if years is None else years}],
             "cashflow": {"current": current, "columns": [have.get(k) or col(k) for k in keys], "coverage": {"pct": pct}}}]


def plan(*args, **kw):
    return run("spend_report.js", "srPlanView", ex(*args, **kw))[0]


def test_plan_runs_from_paid_to_everything_scheduled():
    v = plan("m2", col("before", paid=100, signed=20), col("m1", paid=200, unsigned=30), col("m2", paid=50, signed=40), col("m3", signed=60), col("none", unsigned=10))
    assert [(p["label"], p["paid"], p["plan"]) for p in v["points"]] == [
        ("before", 100, None), ("m1", 300, None), ("m2", 350, 350), ("m3", None, 500), ("Hết lịch", None, 510)]
    assert v["late"] == 50 and v["used"] == 510
    assert [s["value"] for s in v["steps"]] == [1000, 350, 120, 40, 490] and v["steps"][-1]["label"] == "Chưa có lịch"
    assert v["split"] == "Đã trả 35 % ngân sách, 49 % chưa có lịch" and not v["wider"] and not v["netted"]


def test_plan_over_budget_and_netted_lines():
    v = plan("m1", col("m1", paid=900), col("m2", signed=300))
    assert v["title"] == "Đã trả và còn lịch 1200 đ, vượt ngân sách 200 đ"
    assert (v["steps"][-1]["label"], v["steps"][-1]["lo"], v["steps"][-1]["hi"]) == ("Vượt ngân sách", -200, 0)
    v = plan("m1", col("m1", paid=100), over=[50], years=600)
    assert v["netted"].startswith("1 khoản có lịch vượt ngân sách 50 đ") and v["wider"]


def test_plan_edges_of_the_axis():
    last = plan("m3", col("m3", paid=100, signed=50))                          # today is the last column: the rest goes past it
    assert [(p["label"], p["plan"]) for p in last["points"]][-2:] == [("m3", 100), ("Hết lịch", 150)] and last["late"] == 0
    past = plan("after", col("m1", paid=100, signed=50))
    assert past["points"][-1]["plan"] == 150 and past["late"] == 50
    future = plan("before", col("m2", signed=70))
    assert [(p["label"], p["paid"], p["plan"]) for p in future["points"]] == [("before", 0, 0), ("m1", None, 0), ("m2", None, 70), ("m3", None, 70)]
    done = plan("m1", col("m1", paid=100))
    assert all(p["plan"] is None for p in done["points"])
    ahead = plan("m1", col("m1", paid=100), col("m3", paid=40))               # paid_at typed in the future
    assert ahead["points"][0]["paid"] == 140 and all(p["plan"] is None for p in ahead["points"])
    gone = plan("after", col("m2", paid=100), col("after", paid=300))          # a past year paid after its last month
    assert [(p["label"], p["paid"], p["plan"]) for p in gone["points"]] == [("m1", 0, None), ("m2", 100, None), ("m3", 100, None), ("after", 400, None)]
    undated = plan("m2", col("m1", paid=100), col("m3", signed=5), col("none", paid=20))
    assert [(p["paid"], p["plan"]) for p in undated["points"]] == [(100, None), (120, 120), (None, 125)]


def test_plan_is_silent_without_a_trustworthy_schedule():
    assert plan(None) is None and plan("m1", pct=19) is None and plan("m1", budget=0) is None
