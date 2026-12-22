"""Flex Appliance analysis per node (FX-1): failure groups of the last 14 Vietnam days, signals that go with them, 7-day trend and
recommendations. Pure functions; flex/service._analysis reads the database. Wording rule (NB-F1): hardware is evidence next to a
group, never its cause; the cause comes from backup.diagnose._cause on the CURRENT pool state, so confidence is at most current_only."""
import datetime as dt
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional

from ..backup import status_codes as sc
from ..backup.analysis import DEFAULT_HWM_PCT, fill_label
from ..backup.diagnose import FLEX_MAX, _cause, _scope, flex_type_matches, group_level
from ..shared.codes import fnv_code
from ..shared.levels import LEVEL_RANK
from ..shared.text import vn_num
from ..timeutil import to_vn_date, to_vn_str

DAYS, WEEK, MAX_CODES = 14, 7, 3
LIMITS = [
    "Job lỗi chưa trừ job chạy lại thành công (khác trang Chẩn đoán lỗi), nên số có thể cao hơn.",
    "Job lỗi xảy ra trước khi ICO ghép được media server không được đếm.",
    "Instance chạy HA có thể được liệt kê ở cả hai node.",
]
ACTIONS = {
    "Power": "Kiểm tra nguồn điện và dây cấp của bộ nguồn (PSU) báo lỗi; nhờ đội hạ tầng / hãng thay nếu vẫn lỗi.",
    "Fan": "Kiểm tra quạt báo lỗi và luồng gió của tủ rack; báo đội hạ tầng / hãng thay quạt nếu vẫn lỗi.",
    "Disk": "Xác định ổ đĩa báo lỗi trên Flex Console, kiểm tra trạng thái RAID / rebuild; báo hãng để thay ổ.",
    "Network": "Kiểm tra cáp, cổng switch và trạng thái liên kết của card mạng báo lỗi.",
    "Temperature": "Kiểm tra nhiệt độ phòng máy, luồng gió và quạt của node; báo đội hạ tầng nếu nhiệt độ vẫn cao.",
}
ACTIONS["PSU"] = ACTIONS["Power"]
FULL_ACTION = "Giải phóng dung lượng (image hết hạn, chính sách giữ) hoặc mở rộng pool; kiểm tra trạng thái pool trên NetBackup trước khi chạy lại job."
DOWN_ACTION = "Kiểm tra disk volume, media server và dịch vụ của storage server trên NetBackup; đưa pool về UP trước khi chạy lại job."
PLAN_ACTION = "Lên kế hoạch giải phóng hoặc mở rộng dung lượng pool trước ngày dự báo."
DIR = {"up": "Tăng", "flat": "Ổn định", "down": "Giảm"}
COMPONENT_DEFAULT = "Báo đội vận hành Flex / hãng để kiểm tra linh kiện này; ghi lại thời điểm bắt đầu lỗi."


def component_action(type_: str) -> str:
    t = (type_ or "").lower()
    return next((v for name, v in ACTIONS.items() if name.lower() in t), COMPONENT_DEFAULT)


def component_label(type_: str, comp_id: str) -> str:
    return comp_id if comp_id.lower().startswith(type_.lower()) else f"{type_} {comp_id}".strip()


def hw_error_action(code: str, since: Optional[str] = None) -> str:
    """One wording for "Flex cannot read its hardware health" (recommendation of the analysis and action of the issue deep dive)."""
    return (f"Báo đội vận hành Flex / hãng (mã {code}{f', từ {since}' if since else ''}); trong lúc này theo dõi quạt / nguồn / ổ đĩa bằng cách khác "
            "(đèn báo, Flex Console).")


def direction(last: int, prev: int) -> str:
    """D-FX-5: up = last >= max(1,5 x prev, prev + 5); down = last <= prev / 2 and at least 5 fewer; else flat."""
    if last >= max(1.5 * prev, prev + 5):
        return "up"
    return "down" if last <= 0.5 * prev and prev - last >= 5 else "flat"


def _pool_flags(p: Dict[str, Any]) -> Dict[str, bool]:
    """The one reading of a pool row: over its high-water mark, DOWN (any state that is not UP)."""
    return {"overHwm": (p.get("usedPct") or 0) >= (p.get("highWaterPct") or DEFAULT_HWM_PCT),
            "down": bool(p.get("state")) and p["state"].upper() != "UP"}


def _trend_text(t: Dict[str, Any]) -> str:
    if not t["direction"]:
        return f"Chưa đủ dữ liệu: thiếu {vn_num(len(t['missingDays']))} ngày đồng bộ trong 14 ngày."
    return f"7 ngày qua {vn_num(t['last7'])} job lỗi so với {vn_num(t['prev7'])} của 7 ngày trước — {DIR[t['direction']]}."


def _pool_text(p: Dict[str, Any]) -> str:
    hwm = p.get("highWaterPct") or DEFAULT_HWM_PCT
    at = f", đo lúc {to_vn_str(p['capturedAt'])}" if p.get("capturedAt") else ""
    used = "—" if p.get("usedPct") is None else f"{vn_num(p['usedPct'], 1)}%"
    return f"Pool {p['name']}: đã dùng {used}, ngưỡng high-water {vn_num(hwm, 0)}%, trạng thái {p.get('state') or 'không rõ'}{at}"


def _group(n: Dict[str, Any], group: str, scope: str, jobs: List[Dict[str, Any]], today: dt.date) -> Dict[str, Any]:
    last7 = [j for j in jobs if (today - j["day"]).days < WEEK]
    per_day = Counter(j["day"] for j in jobs)
    codes = Counter(j["status"] for j in jobs)
    top = codes.most_common(1)[0][0]
    pool = next((p for p in n["pools"] if p["name"] == n["unitPool"].get(scope)), None) if group == "storage" else None
    facts: Dict[str, Any] = {}
    if pool:
        facts = {"matched": True, "pool": pool["name"], "full": pool["overHwm"], "down": f"pool {pool['name']}" if pool["down"] else None}
    cause, conf = _cause(group, top, [], facts)
    ev: List[Dict[str, Any]] = []
    if pool:
        ev.append({"kind": "pool", "text": _pool_text(pool), "confidence": "current_only"})
    for c in n["components"]:
        if flex_type_matches(group, c["type"]) and len(ev) < FLEX_MAX:
            ev.append({"kind": "flex", "confidence": "current_only", "text": f"Node {n['node']}: {c['type']} {c['id']} {c['state']}"
                       " — bằng chứng hiện tại, không phải nguyên nhân đã chứng minh"})
    h = n.get("hwError")
    if h:
        since = f" từ {to_vn_str(h['since'])}" if h.get("since") else ""
        ev.append({"kind": "hwError", "confidence": "current_only",
                   "text": f"Node {n['node']}: không đọc được sức khoẻ phần cứng (mã {h['code']}){since} — lỗi phần cứng có thể không hiện"})
    clients7 = len({j["clientKey"] for j in last7})
    return {"id": fnv_code("FXG", n["nbuKey"], n["node"], group, scope), "group": group, "groupLabel": sc.GROUPS[group], "scope": scope,
            "jobs7": len(last7), "jobsPrev7": len(jobs) - len(last7), "clients7": clients7,
            "topCodes": [{"code": c, "desc": sc.describe(c), "jobs": k} for c, k in codes.most_common(MAX_CODES)],
            "peakDay": max(per_day, key=lambda d: (per_day[d], d)).isoformat(), "cause": cause,
            "confidence": "current_only" if conf == "matched" else "code_only", "evidence": ev,
            "level": group_level(len(last7), clients7) if last7 else "ok"}


def _recommendations(n: Dict[str, Any], groups: List[Dict[str, Any]], trend: Dict[str, Any]) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    add = lambda level, title, action, why: out.append({"level": level, "title": title, "action": action, "why": why})  # noqa: E731
    by_name = {p["name"]: p for p in n["pools"]}
    covered = set()
    for g in groups:
        pool = by_name.get(n["unitPool"].get(g["scope"])) if g["group"] == "storage" and g["confidence"] == "current_only" else None
        if pool and g["jobs7"]:                              # the cause was built on this pool's current state
            covered.add(pool["name"])
            add(g["level"], g["cause"], DOWN_ACTION if pool["down"] else FULL_ACTION,
                f"{g['jobs7']} job lỗi 7 ngày ở {g['scope']}; " + next(e["text"] for e in g["evidence"] if e["kind"] == "pool"))
        if g["group"] == "window" and g["jobs7"] and trend["direction"] is not None and direction(g["jobs7"], g["jobsPrev7"]) == "up":
            add("warn", f"Gợi ý xem xét lịch / cửa sổ backup các policy của {g['scope']}", sc.GROUP_ACTION["window"],
                f"Mã 196 / huỷ job: {g['jobs7']} job 7 ngày qua so với {g['jobsPrev7']} 7 ngày trước.")
    for p in n["pools"]:
        if p["name"] in covered or p["status"] == "ok":      # level = the admin's thresholds (storage_table), even without failed jobs here
            continue
        what = "DOWN" if p["down"] else "đã vượt ngưỡng high-water" if p["overHwm"] else "sắp chạm ngưỡng high-water"
        why = p.get("levelReason") or _pool_text(p)
        add(p["status"], f"Disk pool {p['name']} {what}", DOWN_ACTION if p["down"] else FULL_ACTION if p["overHwm"] else PLAN_ACTION,
            f"{why[:1].upper()}{why[1:]}." + ("" if "chạm ngưỡng" in why else f" Dự báo chạm ngưỡng: {fill_label(p.get('fill'))}."))
    for c in n["components"]:
        if c["level"] in ("bad", "crit"):
            since = f" từ {to_vn_str(c['since'])}" if c.get("since") else ""
            add(c["level"], f"{component_label(c['type'], c['id'])}: {c['state']}", component_action(c["type"]), f"Node {n['node']} báo {c['state']}{since}.")
    h = n.get("hwError")
    if h:
        add("bad", "Không đọc được sức khoẻ phần cứng", hw_error_action(h["code"]),
            f"Node {n['node']} trả mã {h['code']}; lỗi phần cứng có thể không được báo.")
    if trend["direction"] == "up":
        add("warn", "Số job lỗi trên node tăng", "Xem nhóm lỗi nhiều nhất ở trên và mở Chẩn đoán lỗi vào ngày đỉnh.",
            f"{trend['last7']} job lỗi 7 ngày qua so với {trend['prev7']} 7 ngày trước.")
    if n["instancesBad"]:
        add("warn", "Instance không ONLINE", "Kiểm tra trạng thái instance trên Flex Console; báo đội vận hành Flex nếu không tự về ONLINE.",
            "Instance: " + ", ".join(n["instancesBad"]) + ".")
    return sorted(out, key=lambda r: LEVEL_RANK[r["level"]])


def _node(n: Dict[str, Any], today: dt.date) -> Dict[str, Any]:
    n = {**n, "pools": [{**p, **_pool_flags(p)} for p in n["pools"]]}
    days = [today - dt.timedelta(days=k) for k in range(DAYS)]          # today first, 14 Vietnam days
    jobs = [{**j, "day": to_vn_date(j["endTime"])} for j in n["failed"]]
    jobs = [j for j in jobs if j["day"] in days]
    by_group: Dict[tuple, List[Dict[str, Any]]] = defaultdict(list)
    for j in jobs:
        g = sc.group_of(j["status"])
        by_group[(g, _scope(j, g))].append(j)
    groups = sorted((_group(n, g, s, js, today) for (g, s), js in by_group.items()), key=lambda g: (LEVEL_RANK[g["level"]], -g["jobs7"]))
    last7 = sum(g["jobs7"] for g in groups)
    missing = [d.isoformat() for d in sorted(days) if d not in n["syncDays"]]
    trend = {"last7": last7, "prev7": len(jobs) - last7, "direction": None if missing else direction(last7, len(jobs) - last7), "missingDays": missing}
    trend["text"] = _trend_text(trend)
    recs = _recommendations(n, groups, trend)
    return {"node": n["node"], "nbuKey": n["nbuKey"], "mediaServers": n["mediaServers"], "groups": groups, "trend": trend,
            "pools": n["pools"], "recommendations": recs}


def analyze(node_inputs: List[Dict[str, Any]], now: dt.datetime) -> Dict[str, Any]:
    """node_inputs: see flex/service._analysis. Result {nodes, limits}; day = Vietnam day of `now` and the 13 before it."""
    today = to_vn_date(now)
    return {"nodes": [_node(n, today) for n in node_inputs], "limits": list(LIMITS)}
