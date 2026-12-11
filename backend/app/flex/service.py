"""Flex Appliance page data (N0b-2a): the one number source of Backup → Flex Appliance. Reads the database only (flex/collector.py
stores it): hardware grid per node, capacity (+ 30-day trend / full-date forecast, NetBackup disk pools of the same domain),
insights, issues and the deep dive of one issue. Wording rule (NB-F1): jobs that failed at the same time are shown next to an
issue as "Job lỗi cùng thời gian" with the baseline, never as a proven cause."""
import datetime as dt
import json
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional

from sqlalchemy import exists, func, or_
from sqlalchemy.orm import Session, aliased

from .. import metrics, source_status, vm_ip
from ..backup import analysis, status_codes as sc
from ..backup.service import _owner_client_keys
from ..config import get_settings
from ..events.models import OpsEvent
from ..models import BackupJob
from ..shared.codes import fnv_code
from ..shared.identity import short_name
from ..shared.levels import LEVEL_RANK, worst
from ..shared.text import vn_num
from ..timeutil import to_vn_date, to_vn_str
from .models import FlexComponent, FlexNode, FlexSourceState

STALE_HOURS = 2
HW_OLD_DAYS = 7                    # same cut as inbox.flex_items: a hardware error older than a week is VƯỢT NGƯỠNG
TREND_DAYS, TREND_POINTS = 30, 120
BASELINE_DAYS, JOB_WINDOW_DAYS, SAMPLE_JOBS = 14, 7, 50
CAPACITY_NOTE = "Flex chỉ cho biết dung lượng cấp phát, không cho biết phần đã dùng của volume."
MEDIA_APPS = ("NetBackupMaster", "NetBackupMedia")


def capacity_level(alloc_pct: Optional[float], available: Optional[float]) -> str:
    """Allocated share of the physical capacity → level; one rule for this page and inbox.flex_items."""
    if alloc_pct is None:
        return "ok"
    if alloc_pct >= 100 or (available is not None and available < 0):
        return "crit"
    return "bad" if alloc_pct >= 90 else "warn" if alloc_pct >= 80 else "ok"


def state_text(c: Any) -> str:
    return c.state or c.status or "lỗi"


def _json(text: Optional[str], default: Any) -> Any:
    try:
        v = json.loads(text or "")
    except ValueError:
        return default
    return v if isinstance(v, type(default)) else default


def fmt_num(v: Optional[float], digits: int = 1) -> str:
    return "—" if v is None else vn_num(v, digits)


def fmt_bytes(v: float) -> str:
    """Binary units (1024), like the page's uiBytes and backup/analysis: "1.234,5 GB" / "12,3 TB"; a negative value keeps its sign."""
    a = abs(v)
    text = f"{fmt_num(a / 1024 ** 4)} TB" if a >= 1024 ** 4 else f"{fmt_num(a / 1024 ** 3)} GB"
    return ("−" if v < 0 else "") + text


def node_key(source: str, node: str) -> str:
    """Event / alert key of one node in the inbox and the event store (OpsEvent.event_key)."""
    from ..inbox import _key
    return _key("flex", source, node)


def capacity_key(source: str) -> str:
    from ..inbox import _key
    return _key("flexcap", source)


def _day(t: Optional[dt.datetime]) -> str:
    return to_vn_str(t, "%d/%m/%Y") if t else ""


def _label(type_: str, comp_id: str) -> str:
    return comp_id if comp_id.lower().startswith(type_.lower()) else f"{type_} {comp_id}".strip()


def _type(i: Dict[str, Any]) -> str:
    return i["ref"].split("|")[2]            # component refs are "kind|enclosure|type|id"


def _issue(src: str, node: str, r: Dict[str, Any]) -> Dict[str, Any]:
    return {"id": fnv_code("FLX", src, node, r["kind"], r["ref"]), "node": node,
            **{k: r[k] for k in ("kind", "ref", "level", "title", "summary", "since")}}


def node_reasons(n: FlexNode, comps: List[FlexComponent], now: dt.datetime) -> List[Dict[str, Any]]:
    """Why a node is not AN TOÀN, one row per reason: {level, kind component | hwError | stale, ref, title, summary, since} (+ `comp` for
    a component). The one rule for this page and inbox.flex_items; a failed read alone is not a reason (it flaps)."""
    out: List[Dict[str, Any]] = []
    for c in comps:
        if c.level in ("bad", "crit"):
            out.append({"level": c.level, "kind": "component", "ref": f"{c.enclosure_kind}|{c.enclosure_id}|{c.type}|{c.comp_id}",
                        "title": f"{_label(c.type, c.comp_id)}: {state_text(c)}", "summary": f"{_label(c.type, c.comp_id)} ở trạng thái {state_text(c)}.",
                        "since": c.state_since, "comp": c})
    if n.hw_error_code:
        old = n.hw_last_failed is not None and now - n.hw_last_failed > dt.timedelta(days=HW_OLD_DAYS)
        since = f" từ {_day(n.hw_last_failed)}" if n.hw_last_failed else ""
        out.append({"level": "crit" if old else "bad", "kind": "hwError", "ref": n.hw_error_code, "title": "Không đọc được sức khoẻ phần cứng",
                    "summary": f"Flex báo {n.hw_error_code}{since}; lỗi quạt / nguồn / ổ đĩa không được báo trong thời gian này.", "since": n.hw_last_failed})
    if n.last_cached and (n.polled_at or now) - n.last_cached > dt.timedelta(hours=STALE_HOURS):
        out.append({"level": "warn", "kind": "stale", "ref": "cache", "title": "Dữ liệu phần cứng cũ",
                    "summary": f"Dữ liệu phần cứng cũ từ {to_vn_str(n.last_cached)}; trạng thái linh kiện có thể đã đổi.", "since": n.last_cached})
    return out


def capacity_of(st: Optional[FlexSourceState]) -> Optional[Dict[str, Any]]:
    """Physical / allocated capacity of a source from its stored /v3/storage read, with the level (None = no usable numbers)."""
    s = _json(st.storage_json if st else None, {})
    total, alloc, avail = s.get("capacity"), s.get("allocated"), s.get("available")
    if not total or alloc is None:
        return None
    pct = round(alloc / total * 100, 1)
    return {"total": total, "allocated": alloc, "available": avail, "reserved": s.get("reserved"), "pct": pct,
            "level": capacity_level(pct, avail), "enclosures": s.get("enclosures") or []}


def _node_out(n: FlexNode, comps: List[FlexComponent], now: dt.datetime) -> Dict[str, Any]:
    """One node with its hardware grouped by enclosure → type, and the issues its data gives."""
    encl: Dict[tuple, Dict[str, List[Dict[str, Any]]]] = {}
    for c in comps:
        encl.setdefault((c.enclosure_kind, c.enclosure_id), {}).setdefault(c.type, []).append({
            "id": c.comp_id, "state": c.state, "status": c.status, "level": c.level, "since": c.state_since,
            "props": _json(c.props_json, {})})
    reasons = node_reasons(n, comps, now)
    issues = [_issue(n.source_key, n.name, r) for r in reasons]
    hw = {"code": n.hw_error_code, "message": n.hw_error_message, "lastFailed": n.hw_last_failed} if n.hw_error_code else None
    return {"name": n.name, "serial": n.serial, "version": n.version, "firmware": n.firmware, "bios": n.bios, "ipmiIp": n.ipmi_ip,
            "ip": n.ip, "lastCached": n.last_cached, "lastResponded": n.last_responded, "polledAt": n.polled_at,
            "stale": any(r["kind"] == "stale" for r in reasons),
            "hwError": hw, "error": n.error, "note": n.note,
            "level": worst("ok", *(i["level"] for i in issues)),
            "enclosures": [{"kind": k, "id": e, "types": [{"type": t, "components": cs} for t, cs in types.items()]}
                           for (k, e), types in encl.items()],
            "issues": issues}


def _trend(db: Session, key: str, total: Optional[int], now: dt.datetime) -> Dict[str, Any]:
    pts = metrics.series(db, "flex", [key], "allocated", now - dt.timedelta(days=TREND_DAYS), now)[key]
    fc = metrics.linear_forecast(pts, total) if total and pts else None
    step = max(1, len(pts) // TREND_POINTS)
    return {"points": [{"at": t, "allocatedBytes": v} for t, v in pts[::step] + ([pts[-1]] if pts and (len(pts) - 1) % step else [])],
            "perDayBytes": fc["perDay"] if fc else None, "daysToFull": fc["daysToLimit"] if fc else None}


def _capacity(db: Session, key: str, st: Optional[FlexSourceState], instances: List[Dict[str, Any]], now: dt.datetime,
              trend: bool) -> Optional[Dict[str, Any]]:
    c = capacity_of(st)
    if c is None:
        return None
    return {"totalBytes": c["total"], "allocatedBytes": c["allocated"], "reservedBytes": c["reserved"], "availableBytes": c["available"],
            "allocatedPct": c["pct"], "level": c["level"], "enclosures": c["enclosures"],
            "trend": _trend(db, key, c["total"], now) if trend else None,
            "volumes": [{"instance": i.get("name"), "type": v.get("type"), "name": v.get("name"), "mount": v.get("mount"),
                         "sizeBytes": v.get("sizeBytes"), "immutable": bool(v.get("immutable"))}
                        for i in instances for v in i.get("volumes") or []],
            "note": CAPACITY_NOTE}


def _nbu_cfg(instances: List[Dict[str, Any]]) -> tuple:
    """(NetBackup source, master hostnames): the source whose host is the NetBackupMaster instance's."""
    masters = [i for i in instances if i.get("application") == "NetBackupMaster" and i.get("hostname")]
    names = {short_name(i["hostname"]) for i in masters}
    return next((c for c in get_settings().netbackups() if short_name(c.host) in names), None), masters


def _media_hosts(instances: List[Dict[str, Any]], node: str) -> set:
    """Short hostnames of the media servers (master / media instances) that run on this node."""
    return {short_name(i["hostname"]) for i in instances if i.get("application") in MEDIA_APPS and i.get("hostname") and node in (i.get("nodes") or [])}


def nbu_links(db: Session) -> List[Dict[str, Any]]:
    """Flex node ↔ NetBackup source for every Flex source that matches one: [{source, nbuKey, node: FlexNode, mediaHosts}]."""
    cfgs = get_settings().flex()
    if not cfgs:
        return []
    keys = [c.key for c in cfgs]
    insts = {r.source_key: _json(r.instances_json, []) for r in db.query(FlexSourceState).filter(FlexSourceState.source_key.in_(keys))}
    nodes: Dict[str, List[FlexNode]] = defaultdict(list)
    for n in db.query(FlexNode).filter(FlexNode.source_key.in_(keys)):
        nodes[n.source_key].append(n)
    out = []
    for c in cfgs:
        cfg, _ = _nbu_cfg(insts.get(c.key, []))
        if cfg is not None:
            out += [{"source": c.key, "nbuKey": cfg.key, "node": n, "mediaHosts": _media_hosts(insts[c.key], n.name)} for n in nodes[c.key]]
    return out


def diagnose_hw(db: Session) -> List[Dict[str, Any]]:
    """Plain per-node hardware state for backup/diagnose.py (NB-F1): one read of the Flex tables per request. Nodes without a media server are left out."""
    links = [l for l in nbu_links(db) if l["mediaHosts"]]
    comps: Dict[tuple, List[Dict[str, Any]]] = defaultdict(list)
    if links:
        for c in db.query(FlexComponent).filter(FlexComponent.source_key.in_({l["source"] for l in links}),
                                                FlexComponent.level.isnot(None), FlexComponent.level != "ok"):
            comps[(c.source_key, c.node)].append({"type": c.type, "id": c.comp_id, "state": state_text(c), "level": c.level, "since": c.state_since})
    return [{"nbuKey": l["nbuKey"], "mediaHosts": l["mediaHosts"], "node": l["node"].name, "lastCached": l["node"].last_cached,
             "hwError": {"code": l["node"].hw_error_code, "since": l["node"].hw_last_failed} if l["node"].hw_error_code else None,
             "components": comps.get((l["source"], l["node"].name), [])} for l in links]


def _nbu_pools(db: Session, instances: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Disk pools of the NetBackup primary that runs on this appliance (latest pool read only)."""
    cfg, masters = _nbu_cfg(instances)
    if cfg is None:
        host = masters[0]["hostname"] if masters else "máy chủ primary của appliance"
        return {"nbuKey": None, "nbuPools": None, "nbuNote": f"Chưa ghép được NetBackup: thêm nguồn NetBackup có host = {host}"}
    return {"nbuKey": cfg.key, "nbuNote": None, "nbuPools": [
        {"name": p["name"], "type": p["storageType"], "totalBytes": p["totalBytes"], "usedBytes": p["usedBytes"],
         "usedPct": round(p["usedBytes"] / p["totalBytes"] * 100, 1) if p["totalBytes"] and p["usedBytes"] is not None else None,
         "highWaterPct": p["highWaterPct"], "state": p["state"], "capturedAt": p["capturedAt"]} for p in analysis.latest_pools(db, cfg.key)]}


def _insights(src: Dict[str, Any], now: dt.datetime) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    add = lambda level, text: out.append({"level": level, "text": text})  # noqa: E731
    if src["state"] == "error":
        add("bad", f"Lần đọc gần nhất của nguồn lỗi: {(src['lastError'] or '')[:200]}")
    hw_level: Dict[str, str] = {}
    by_node: Dict[str, Dict[str, List[Dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    for i in src["issues"]:
        if i["kind"] == "hwError":
            hw_level[i["node"]] = i["level"]
        elif i["kind"] == "component":
            by_node[i["node"]][_type(i)].append(i)
    for n in src["nodes"]:
        if n["hwError"]:
            h = n["hwError"]
            since = f" từ {_day(h['lastFailed'])}" if h["lastFailed"] else ""
            add(hw_level[n["name"]],
                f"Node {n['name']} không đọc được sức khoẻ phần cứng (mã {h['code']}){since}: lỗi quạt / nguồn / ổ đĩa không được báo trong thời gian này.")
        for t, items in by_node[n["name"]].items():
            add(worst(*(i["level"] for i in items)), f"Node {n['name']}: {len(items)} linh kiện {t} lỗi — " + "; ".join(i["title"] for i in items[:4]) + ".")
        if n["stale"]:
            add("warn", f"Node {n['name']}: dữ liệu phần cứng cũ từ {to_vn_str(n['lastCached'])}.")
        if n["version"] and n["version"].split(".")[0].isdigit() and int(n["version"].split(".")[0]) < 5:
            add("info", f"Node {n['name']} chạy Flex {n['version']} (< 5.0): API có thể thiếu trường, dữ liệu hiển thị không đầy đủ.")
    c = src["capacity"]
    if c:
        if c["level"] != "ok":
            add(c["level"], f"Cấp phát {fmt_num(c['allocatedPct'])} % dung lượng vật lý"
                + (f", còn trống {fmt_bytes(c['availableBytes'])}" if c["availableBytes"] is not None else "") + ".")
        d = c["trend"]["daysToFull"]
        if d is not None and c["level"] != "crit":
            add("bad" if d <= 30 else "warn" if d <= 90 else "ok", f"Dự báo cấp phát đầy sau khoảng {fmt_num(d, 0)} ngày (+{fmt_bytes(c['trend']['perDayBytes'])} / ngày).")
    for i in src["instances"]:
        bad = [s for s in i.get("states") or [] if (s.get("status") or "").upper() != "ONLINE"]
        if bad:
            add("warn", f"Instance {i.get('name')}: {', '.join(f'{s.get('node')} {s.get('status')}' for s in bad)}.")
    exp = src["tokenExpiresAt"]
    if exp and exp - now <= dt.timedelta(days=14):
        add("warn", "Token API Flex " + (f"hết hạn {_day(exp)}." if exp > now else "đã hết hạn.") + " Tạo token mới ở Flex Console rồi cập nhật nguồn.")
    return out or [{"level": "ok", "text": "Không phát hiện vấn đề ở phần cứng và dung lượng."}]


def _source(db: Session, cfg: Any, now: dt.datetime, full: bool = True) -> Dict[str, Any]:
    """One source for the page. full=False (the issue deep dive) skips what only the page shows: trend, disk pools, insights."""
    key = cfg.key
    st = db.get(FlexSourceState, key)
    comps: Dict[str, List[FlexComponent]] = defaultdict(list)
    for c in db.query(FlexComponent).filter_by(source_key=key).order_by(FlexComponent.id):
        comps[c.node].append(c)
    nodes = [_node_out(n, comps.get(n.name, []), now) for n in db.query(FlexNode).filter_by(source_key=key).order_by(FlexNode.name)]
    instances = _json(st.instances_json if st else None, [])
    cap = _capacity(db, key, st, instances, now, full)
    issues = [i for n in nodes for i in n.pop("issues")]
    if cap and cap["level"] != "ok":
        issues.append(_issue(key, "", {"kind": "capacity", "ref": "allocated", "level": cap["level"], "title": "Dung lượng cấp phát",
                                       "summary": f"Cấp phát {fmt_num(cap['allocatedPct'])} % dung lượng vật lý.", "since": None}))
    for i in instances:
        bad = [s for s in i.get("states") or [] if (s.get("status") or "").upper() != "ONLINE"]
        if bad:
            issues.append(_issue(key, "", {"kind": "instance", "ref": i.get("id") or i.get("name") or "", "level": "warn",
                                           "title": f"Instance {i.get('name')} không ONLINE", "since": None,
                                           "summary": "; ".join(f"{s.get('node')}: {s.get('status')} {s.get('message') or ''}".strip() for s in bad)}))
    issues.sort(key=lambda i: (LEVEL_RANK[i["level"]], i["title"]))
    state = source_status.state_of(st.last_ok_at if st else None, st.last_error_at if st and st.last_error else None, now, source_status.stale_after())
    out = {"key": key, "name": cfg.name or key, "state": state,
           "lastOkAt": st.last_ok_at if st else None, "lastError": st.last_error if st else None, "note": st.note if st else None,
           "tokenExpiresAt": st.token_expires_at if st else None, "nodes": nodes, "capacity": cap, "instances": instances,
           **(_nbu_pools(db, instances) if full else {"nbuKey": getattr(_nbu_cfg(instances)[0], "key", None)}), "issues": issues}
    out["level"] = worst("ok", *(i["level"] for i in issues), *(["warn"] if state in ("error", "stale") else []))
    if full:
        out["insights"] = sorted(_insights(out, now), key=lambda x: LEVEL_RANK.get(x["level"], 9))
    return out


def report(db: Session, source: Optional[str] = None) -> Dict[str, Any]:
    now = dt.datetime.utcnow()
    return {"sources": [_source(db, c, now) for c in get_settings().flex() if source in (None, "", c.key)], "generatedAt": now}


# ---------------------------------------------------------------- deep dive of one issue
ACTIONS = {
    "Power": "Kiểm tra nguồn điện và dây cấp của bộ nguồn (PSU) báo lỗi; nhờ đội hạ tầng / hãng thay nếu vẫn lỗi.",
    "Fan": "Kiểm tra quạt báo lỗi và luồng gió của tủ rack; báo đội hạ tầng / hãng thay quạt nếu vẫn lỗi.",
    "Disk": "Xác định ổ đĩa báo lỗi trên Flex Console, kiểm tra trạng thái RAID / rebuild; báo hãng để thay ổ.",
    "Network": "Kiểm tra cáp, cổng switch và trạng thái liên kết của card mạng báo lỗi.",
    "Temperature": "Kiểm tra nhiệt độ phòng máy, luồng gió và quạt của node; báo đội hạ tầng nếu nhiệt độ vẫn cao.",
}
ACTIONS["PSU"] = ACTIONS["Power"]
COMPONENT_DEFAULT = "Báo đội vận hành Flex / hãng để kiểm tra linh kiện này; ghi lại thời điểm bắt đầu lỗi."


def _actions(i: Dict[str, Any]) -> List[str]:
    k = i["kind"]
    if k == "component":
        t = _type(i).lower()
        return [next((v for name, v in ACTIONS.items() if name.lower() in t), COMPONENT_DEFAULT)]
    if k == "hwError":
        return [f"Báo đội vận hành Flex / hãng (mã {i['ref']}, từ {_day(i['since']) or 'chưa rõ'}).",
                "Trong thời gian này theo dõi quạt / nguồn / ổ đĩa bằng cách khác (đèn báo, Flex Console)."]
    if k == "capacity":
        return ["Kiểm tra volume, instance cấp phát lớn; xin thêm dung lượng hoặc giải phóng trước khi tạo / nới instance mới.",
                "Xem disk pool NetBackup cùng domain để biết phần đã dùng thật."]
    if k == "stale":
        return ["Chờ lần đọc kế tiếp; nếu vẫn cũ, kiểm tra kết nối và token của nguồn ở Cài đặt → Nguồn dữ liệu."]
    return ["Kiểm tra trạng thái instance trên Flex Console; báo đội vận hành Flex nếu instance không tự về ONLINE."]


def _timeline(db: Session, i: Dict[str, Any], src: str) -> List[Dict[str, Any]]:
    if i["kind"] == "instance":
        return []
    ek = capacity_key(src) if i["kind"] == "capacity" else node_key(src, i["node"])
    rows = db.query(OpsEvent).filter(OpsEvent.source == "flex", OpsEvent.event_key == ek).order_by(OpsEvent.at.desc()).limit(50)
    return [{"at": e.at, "level": e.level, "transition": e.transition, "title": e.title, "detail": e.detail} for e in reversed(rows.all())]


def _measures(i: Dict[str, Any], s: Dict[str, Any], node: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if i["kind"] == "component" and node:
        ref = i["ref"].split("|")
        c = next((c for e in node["enclosures"] if (e["kind"], e["id"]) == tuple(ref[:2]) for t in e["types"] if t["type"] == ref[2]
                  for c in t["components"] if c["id"] == ref[3]), None)
        if c:
            out += [{"label": "Trạng thái (State)", "value": c["state"]}, {"label": "Status", "value": c["status"]},
                    {"label": "Từ", "value": c["since"]}] + [{"label": k, "value": v} for k, v in c["props"].items()]
    elif i["kind"] == "hwError" and node and node["hwError"]:
        h = node["hwError"]
        out += [{"label": "Mã lỗi", "value": h["code"]}, {"label": "Thông điệp", "value": h["message"]},
                {"label": "Lỗi gần nhất", "value": h["lastFailed"]}, {"label": "Phản hồi gần nhất", "value": node["lastResponded"]}]
    elif i["kind"] == "stale" and node:
        out += [{"label": "Dữ liệu phần cứng lúc", "value": node["lastCached"]}, {"label": "Đọc lần cuối", "value": node["polledAt"]}]
    elif i["kind"] == "capacity" and s["capacity"]:
        c = s["capacity"]
        out += [{"label": "Dung lượng vật lý", "value": c["totalBytes"], "unit": "bytes"}, {"label": "Đã cấp phát", "value": c["allocatedBytes"], "unit": "bytes"},
                {"label": "Còn trống", "value": c["availableBytes"], "unit": "bytes"}, {"label": "Dự trữ", "value": c["reservedBytes"], "unit": "bytes"}]
    return [m for m in out if m["value"] not in (None, "")]


def _concurrent_jobs(db: Session, s: Dict[str, Any], node: Dict[str, Any], since: dt.datetime, now: dt.datetime, osc) -> Optional[Dict[str, Any]]:
    """Failed leaf jobs on this node's media servers from `since` − 1 h (at most JOB_WINDOW_DAYS back), per Vietnam day vs the mean of
    the 14 days before that start; no baseline (None) when the NetBackup history does not reach back that far."""
    hosts = _media_hosts(s["instances"], node["name"])
    if not s["nbuKey"] or not hosts:
        return None
    start = max(since - dt.timedelta(hours=1), now - dt.timedelta(days=JOB_WINDOW_DAYS))
    base_from = start - dt.timedelta(days=BASELINE_DAYS)
    J, child = BackupJob, aliased(BackupJob)
    has_history = db.query(exists().where(J.nbu_key == s["nbuKey"], J.start_time <= base_from)).scalar()
    owner = _owner_client_keys(db, osc)
    q = (db.query(J.end_time, J.client_name, J.client_key, J.policy_name, J.status, J.media_server)
         .filter(J.nbu_key == s["nbuKey"], J.start_time >= base_from, J.end_time >= base_from, J.category == "backup",
                 J.status.isnot(None), J.status.notin_((0, 1)),                       # failed (status_codes.outcome)
                 or_(*[func.lower(J.media_server).like(h + "%") for h in hosts]),    # prefix prefilter, exact short name below
                 ~exists().where(child.nbu_key == J.nbu_key, child.parent_job_id == J.job_id)))      # leaf: nobody has it as parent
    jobs = [r for r in q if short_name(r.media_server) in hosts and (owner is None or r.client_key in owner)]
    now_jobs = sorted((j for j in jobs if j.end_time >= start), key=lambda j: j.end_time, reverse=True)
    base = sum(1 for j in jobs if j.end_time < start)
    by_day = Counter(to_vn_date(j.end_time).isoformat() for j in now_jobs)
    sample = [{"endTime": j.end_time, "client": j.client_name, "policy": j.policy_name, "status": j.status,
               "statusText": sc.describe(j.status), "mediaServer": j.media_server} for j in now_jobs[:SAMPLE_JOBS]]
    vm_ip.attach(db, sample, vm_key="client", vc_key=None)
    return {"label": "Job lỗi cùng thời gian", "mediaServers": sorted(hosts), "from": start, "total": len(now_jobs),
            "byDay": [{"day": d, "failed": n} for d, n in sorted(by_day.items())],
            "baselinePerDay": round(base / BASELINE_DAYS, 1) if has_history else None,
            "sampleJobs": sample, "ownerScope": osc.describe(db) if owner is not None else ""}


def issue(db: Session, source: str, issue_id: str, osc=None) -> Optional[Dict[str, Any]]:
    now = dt.datetime.utcnow()
    cfg = next((c for c in get_settings().flex() if c.key == source), None)
    if cfg is None:
        return None
    s = _source(db, cfg, now, full=False)
    i = next((x for x in s["issues"] if x["id"] == issue_id), None)
    if i is None:
        return None
    node = next((n for n in s["nodes"] if n["name"] == i["node"]), None)
    node_level = i["kind"] in ("component", "hwError")
    return {"issue": i, "node": i["node"] or None, "timeline": _timeline(db, i, source),
            "measures": _measures(i, s, node), "actions": _actions(i),
            "concurrentJobs": _concurrent_jobs(db, s, node, i["since"], now, osc) if node_level and node and i["since"] else None,
            "limits": "Lỗi linh kiện đã hết không còn dấu: dòng thời gian chỉ gồm các lần ICO đã thấy; số liệu theo node."}
