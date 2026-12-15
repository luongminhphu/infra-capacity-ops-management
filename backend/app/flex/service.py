"""Flex Appliance page data (N0b-2a): the one number source of Backup → Flex Appliance. Reads the database only (flex/collector.py
stores it): hardware grid per node, capacity (+ 30-day trend / full-date forecast, NetBackup disk pools of the same domain),
insights, issues and the deep dive of one issue. Wording rule (NB-F1): jobs that failed at the same time are shown next to an
issue as "Job lỗi cùng thời gian" with the baseline, never as a proven cause."""
import datetime as dt
import logging
import json
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional

from sqlalchemy import exists, func, or_
from sqlalchemy.orm import Session, aliased

from .. import metrics, source_status, vm_ip
from ..backup import analysis, status_codes as sc
from ..backup.service import _owner_client_keys, thresholds
from ..config import get_settings
from ..events.models import OpsEvent
from ..models import BackupJob, BackupStorageSnapshot, BackupSyncRun, NbuHostService
from ..outage.models import OutageStorageUnit
from ..shared.codes import fnv_code
from ..shared.identity import short_name
from ..shared.levels import LEVEL_RANK, worst
from ..shared.text import vn_num
from ..timeutil import to_vn_date, to_vn_str, vn_to_utc
from .analyze import DAYS, LIMITS, analyze, component_action, component_label, hw_error_action
from .models import FlexComponent, FlexNode, FlexSourceState

logger = logging.getLogger(__name__)
STALE_HOURS = 2
HW_OLD_DAYS = 7                    # same cut as inbox.flex_items: a hardware error older than a week is VƯỢT NGƯỠNG
TREND_DAYS, TREND_POINTS = 30, 120
BASELINE_DAYS, JOB_WINDOW_DAYS, SAMPLE_JOBS = 14, 7, 50
CAPACITY_NOTE = "Flex chỉ cho biết dung lượng cấp phát, không cho biết phần đã dùng của volume."
MEDIA_APPS = ("NetBackupMaster", "NetBackupMedia")
ESSENTIAL_NBU = ("bpcd", "vmd", "nbrmms", "nbsl", "nbsvcmon")      # services of a NetBackup media server (sample read, FX-2)
NBU_SERVICE_STALE = dt.timedelta(hours=24)
NBU_MISSING = "Thiếu dịch vụ trong phản hồi: "       # nbu_host_service.error when the answer lacks an essential service (set by backup/collector)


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


def _type(i: Dict[str, Any]) -> str:
    return i["ref"].split("|")[2]            # component refs are "kind|enclosure|type|id"


def _issue(src: str, node: str, r: Dict[str, Any]) -> Dict[str, Any]:
    return {"id": fnv_code("FLX", src, node, r["kind"], r["ref"]), "node": node,
            **{k: r[k] for k in ("kind", "ref", "level", "title", "summary", "since", "stopped") if k in r}}


def nbu_service_state(row: Any, now: dt.datetime, primary: bool = False) -> Dict[str, Any]:
    """Level of one NetBackup host's service read (`nbu_host_service` row): all 5 essential services present and RUNNING → ok; one STOPPED on
    2 reads in a row → crit (a primary has no sample yet: no level); was readable, now status >= 500 on 2 reads in a row → bad; missing
    names / odd status / never readable → no level; data older than 24 h keeps its level with a prefix."""
    out = {"host": row.host, "level": None, "stopped": [], "text": "", "readAt": row.read_at, "lastOkAt": row.last_ok_at, "error": row.error}
    streak = row.bad_streak or 0
    if row.read_at is None:
        out["text"] = "chưa đọc"
        return out
    if row.error and not row.error.startswith(NBU_MISSING):
        if row.last_ok_at is None:
            out["text"] = f"chưa đọc được: {row.error}"
        elif streak >= 2:
            out.update(level="bad", text=f"Primary không nối được {row.host} từ {to_vn_str(row.last_ok_at)}")
        else:
            out["text"] = "lỗi đọc lần đầu, chờ lượt sau"
    else:
        svcs = {x.get("name"): x.get("status") for x in _json(row.services_json, [])}
        missing = [n for n in ESSENTIAL_NBU if n not in svcs]
        odd = [f"{n}={svcs[n]}" for n in ESSENTIAL_NBU if n in svcs and svcs[n] not in ("RUNNING", "STOPPED")]
        out["stopped"] = [n for n in ESSENTIAL_NBU if svcs.get(n) == "STOPPED"]
        if missing:
            out["text"] = "phản hồi thiếu dịch vụ thiết yếu: " + ", ".join(missing)
        elif odd:
            out["text"] = "trạng thái lạ: " + ", ".join(odd)
        elif not out["stopped"]:
            out.update(level="ok", text="các dịch vụ thiết yếu đang chạy")
        elif primary:
            out["text"] = "dịch vụ dừng: " + ", ".join(out["stopped"]) + " (chưa có mẫu primary, chưa gán mức)"
        elif streak >= 2:
            out.update(level="crit", text="dừng: " + ", ".join(out["stopped"]))
        else:
            out["text"] = "dịch vụ thiết yếu dừng, lần đọc đầu, chờ lượt sau"
    if now - row.read_at > NBU_SERVICE_STALE:
        out["text"] = f"Dữ liệu cũ từ {to_vn_str(row.read_at)}: " + out["text"]
    return out


def _nbu_reason(s: Dict[str, Any]) -> Dict[str, Any]:
    if s["level"] == "crit":
        t = f"Dịch vụ NetBackup dừng trên {s['host']}: " + ", ".join(s["stopped"])
        return {"level": "crit", "kind": "nbuService", "ref": s["host"], "title": t, "summary": t + ".", "since": None, "stopped": s["stopped"]}
    return {"level": "bad", "kind": "nbuService", "ref": s["host"], "title": f"Không đọc được dịch vụ NetBackup trên {s['host']}",
            "summary": s["text"] + ".", "since": s["lastOkAt"]}


def node_reasons(n: FlexNode, comps: List[FlexComponent], now: dt.datetime, nbu: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """Why a node is not AN TOÀN, one row per reason: {level, kind component | hwError | stale, ref, title, summary, since} (+ `comp` for
    a component). The one rule for this page and inbox.flex_items; a failed read alone is not a reason (it flaps). `nbu` = nbu_service_state
    of the NetBackup hosts on this node (kind nbuService, ref = host)."""
    out: List[Dict[str, Any]] = [_nbu_reason(s) for s in nbu or [] if s["level"] in ("bad", "crit")]
    for c in comps:
        if c.level in ("bad", "crit"):
            out.append({"level": c.level, "kind": "component", "ref": f"{c.enclosure_kind}|{c.enclosure_id}|{c.type}|{c.comp_id}",
                        "title": f"{component_label(c.type, c.comp_id)}: {state_text(c)}", "summary": f"{component_label(c.type, c.comp_id)} ở trạng thái {state_text(c)}.",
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


def _node_out(n: FlexNode, comps: List[FlexComponent], now: dt.datetime, nbu: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """One node with its hardware grouped by enclosure → type, and the issues its data gives."""
    encl: Dict[tuple, Dict[str, List[Dict[str, Any]]]] = {}
    for c in comps:
        encl.setdefault((c.enclosure_kind, c.enclosure_id), {}).setdefault(c.type, []).append({
            "id": c.comp_id, "state": c.state, "status": c.status, "level": c.level, "since": c.state_since,
            "props": _json(c.props_json, {})})
    reasons = node_reasons(n, comps, now, nbu)
    issues = [_issue(n.source_key, n.name, r) for r in reasons]
    hw = {"code": n.hw_error_code, "message": n.hw_error_message, "lastFailed": n.hw_last_failed} if n.hw_error_code else None
    return {"name": n.name, "serial": n.serial, "version": n.version, "firmware": n.firmware, "bios": n.bios, "ipmiIp": n.ipmi_ip,
            "ip": n.ip, "lastCached": n.last_cached, "lastResponded": n.last_responded, "polledAt": n.polled_at,
            "stale": any(r["kind"] == "stale" for r in reasons),
            "hwError": hw, "error": n.error, "note": n.note,
            "level": worst("ok", *(i["level"] for i in issues)),
            "enclosures": [{"kind": k, "id": e, "types": [{"type": t, "components": cs} for t, cs in types.items()]}
                           for (k, e), types in encl.items()],
            "nbuServices": nbu or [], "applianceServices": _json(n.services_json, {}) or None,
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


def nbu_service_hosts(db: Session, nbu_key: str) -> List[str]:
    """Short hostnames of the master / media instances (on any Flex source linked to this NetBackup source) whose services ICO reads."""
    cfgs = get_settings().flex()
    insts = {r.source_key: _json(r.instances_json, []) for r in db.query(FlexSourceState).filter(FlexSourceState.source_key.in_([c.key for c in cfgs]))}
    return sorted({short_name(i["hostname"]) for c in cfgs if getattr(_nbu_cfg(insts.get(c.key, []))[0], "key", None) == nbu_key
                   for i in insts.get(c.key, []) if i.get("application") in MEDIA_APPS and i.get("hostname")})


def nbu_states_by_node(db: Session, sources: List[str], now: dt.datetime) -> Dict[tuple, List[Dict[str, Any]]]:
    """{(flex source key, node): [nbu_service_state of the NetBackup hosts on that node]} — one query on nbu_host_service for all sources;
    the host of a NetBackupMaster instance is read as a primary."""
    insts = {r.source_key: _json(r.instances_json, []) for r in db.query(FlexSourceState).filter(FlexSourceState.source_key.in_(sources))}
    nbu_of = {k: getattr(_nbu_cfg(v)[0], "key", None) for k, v in insts.items()}
    keys = {k for k in nbu_of.values() if k}
    if not keys:
        return {}
    rows = {(r.nbu_key, r.host): r for r in db.query(NbuHostService).filter(NbuHostService.nbu_key.in_(keys))}
    out: Dict[tuple, List[Dict[str, Any]]] = {}
    for k, v in insts.items():
        for node in {nd for i in v for nd in i.get("nodes") or []}:
            masters = {short_name(i["hostname"]) for i in v if i.get("application") == "NetBackupMaster" and i.get("hostname")}
            found = [nbu_service_state(rows[(nbu_of[k], h)], now, h in masters)
                     for h in sorted(_media_hosts(v, node)) if (nbu_of[k], h) in rows] if nbu_of[k] else []
            if found:
                out[(k, node)] = found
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


def _nbu_pools(cfg: Any, masters: List[Dict[str, Any]], latest: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Disk pools of the NetBackup primary that runs on this appliance (`latest` = analysis.latest_pools, read once per source)."""
    if cfg is None:
        host = masters[0]["hostname"] if masters else "máy chủ primary của appliance"
        return {"nbuKey": None, "nbuPools": None, "nbuNote": f"Chưa ghép được NetBackup: thêm nguồn NetBackup có host = {host}"}
    return {"nbuKey": cfg.key, "nbuNote": None, "nbuPools": [
        {"name": p["name"], "type": p["storageType"], "totalBytes": p["totalBytes"], "usedBytes": p["usedBytes"],
         "usedPct": round(p["usedBytes"] / p["totalBytes"] * 100, 1) if p["totalBytes"] and p["usedBytes"] is not None else None,
         "highWaterPct": p["highWaterPct"], "state": p["state"], "capturedAt": p["capturedAt"]} for p in latest]}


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


def _failed_leaf_jobs(db: Session, key: str, hosts: set, since: dt.datetime, start_from: Optional[dt.datetime] = None) -> List[Any]:
    """Failed backup leaf jobs (nobody has them as parent) that ended from `since` on media servers whose short name is in `hosts`; rows
    (end_time, status, storage_unit, media_server, client_key, client_name, policy_name). `start_from` = earliest start (default `since` − 2 days)."""
    J, child = BackupJob, aliased(BackupJob)
    q = (db.query(J.end_time, J.status, J.storage_unit, J.media_server, J.client_key, J.client_name, J.policy_name)
         .filter(J.nbu_key == key, J.start_time >= (start_from or since - dt.timedelta(days=2)), J.end_time >= since, J.category == "backup",
                 J.status.isnot(None), J.status.notin_((0, 1)),                                              # failed (status_codes.outcome)
                 or_(*[func.lower(J.media_server).like(h + "%") for h in hosts]),                           # prefix prefilter, exact short name below
                 ~exists().where(child.nbu_key == J.nbu_key, child.parent_job_id == J.job_id)))
    return [r for r in q if short_name(r.media_server) in hosts]


def _analysis(db: Session, src: Dict[str, Any], now: dt.datetime, latest: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Per-node analysis (flex/analyze.py) of a built source: one query each for failed jobs, the storage units in use, good reads,
    pool history, unit → pool; `latest` = the primary's latest pool read; nodes without a media server are left out."""
    key = src["nbuKey"]
    hosts = {n["name"]: _media_hosts(src["instances"], n["name"]) for n in src["nodes"]}
    hosts = {n: h for n, h in hosts.items() if h}
    if not hosts:
        return {"nodes": [], "limits": list(LIMITS)}
    all_hosts = set().union(*hosts.values())
    today = to_vn_date(now)
    start = vn_to_utc(today - dt.timedelta(days=DAYS - 1))
    J = BackupJob
    failed = _failed_leaf_jobs(db, key, all_hosts, start)
    on_media = or_(*[func.lower(J.media_server).like(h + "%") for h in all_hosts])
    stus = [(u, short_name(m)) for u, m in (db.query(J.storage_unit, J.media_server).distinct()
                                            .filter(J.nbu_key == key, J.start_time >= now - dt.timedelta(days=JOB_WINDOW_DAYS), J.storage_unit.isnot(None), on_media))
            if short_name(m) in all_hosts]
    pool_of = dict(db.query(OutageStorageUnit.name, OutageStorageUnit.disk_pool).filter(
        OutageStorageUnit.nbu_key == key, OutageStorageUnit.name.in_({u for u, _ in stus}), OutageStorageUnit.disk_pool.isnot(None)))
    sync_days = {to_vn_date(t) for (t,) in db.query(BackupSyncRun.started_at).filter(BackupSyncRun.nbu_key == key, BackupSyncRun.status == "ok", BackupSyncRun.started_at >= start)}
    wanted = set(pool_of.values())
    pools = []
    if wanted:
        history = [analysis._storage_dict(r) for r in db.query(BackupStorageSnapshot).filter(
            BackupStorageSnapshot.nbu_key == key, BackupStorageSnapshot.name.in_(wanted), BackupStorageSnapshot.captured_at >= now - dt.timedelta(days=31))]
        pools = analysis.storage_table([p for p in latest if p["name"] in wanted], history, thresholds(db), now)[0]
    inputs = []
    for n in src["nodes"]:
        if n["name"] not in hosts:
            continue
        unit_pool = {u: pool_of[u] for u, m in stus if m in hosts[n["name"]] and u in pool_of}
        node_pools = set(unit_pool.values())
        inputs.append({
            "node": n["name"], "nbuKey": key, "mediaServers": sorted(hosts[n["name"]]), "syncDays": sync_days, "unitPool": unit_pool,
            "failed": [{"endTime": r.end_time, "status": r.status, "storageUnit": r.storage_unit, "mediaServer": r.media_server, "clientKey": r.client_key or r.client_name}
                       for r in failed if short_name(r.media_server) in hosts[n["name"]]],
            "components": [{"type": t["type"], "id": c["id"], "state": c["state"] or c["status"] or "lỗi", "level": c["level"], "since": c["since"]}
                           for e in n["enclosures"] for t in e["types"] for c in t["components"] if c["level"] not in (None, "ok")],
            "hwError": {"code": n["hwError"]["code"], "since": n["hwError"]["lastFailed"]} if n["hwError"] else None,
            "pools": [p for p in pools if p["name"] in node_pools],
            "instancesBad": [i.get("name") or "" for i in src["instances"]
                             if n["name"] in (i.get("nodes") or []) and any((s.get("status") or "").upper() != "ONLINE" for s in i.get("states") or [])]})
    return analyze(inputs, now)


def _source(db: Session, cfg: Any, now: dt.datetime, full: bool = True) -> Dict[str, Any]:
    """One source for the page. full=False (the issue deep dive) skips what only the page shows: trend, disk pools, insights."""
    key = cfg.key
    st = db.get(FlexSourceState, key)
    comps: Dict[str, List[FlexComponent]] = defaultdict(list)
    for c in db.query(FlexComponent).filter_by(source_key=key).order_by(FlexComponent.id):
        comps[c.node].append(c)
    nbu = nbu_states_by_node(db, [key], now)
    nodes = [_node_out(n, comps.get(n.name, []), now, nbu.get((key, n.name))) for n in db.query(FlexNode).filter_by(source_key=key).order_by(FlexNode.name)]
    instances = _json(st.instances_json if st else None, [])
    cap = _capacity(db, key, st, instances, now, full)
    nbu_cfg, masters = _nbu_cfg(instances)
    latest = analysis.latest_pools(db, nbu_cfg.key) if full and nbu_cfg else []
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
           **(_nbu_pools(nbu_cfg, masters, latest) if full else {"nbuKey": getattr(nbu_cfg, "key", None)}), "issues": issues}
    out["level"] = worst("ok", *(i["level"] for i in issues), *(["warn"] if state in ("error", "stale") else []))
    if full:
        out["insights"] = sorted(_insights(out, now), key=lambda x: LEVEL_RANK.get(x["level"], 9))
        try:
            out["analysis"] = _analysis(db, out, now, latest) if out["nbuKey"] else None
        except Exception as exc:  # noqa: BLE001 — the analysis is extra: a bad row must not take the hardware page / PDF / Excel down
            logger.warning("Flex analysis failed for %s: %s", key, type(exc).__name__)
            out["analysis"] = None
    return out


def report(db: Session, source: Optional[str] = None) -> Dict[str, Any]:
    now = dt.datetime.utcnow()
    return {"sources": [_source(db, c, now) for c in get_settings().flex() if source in (None, "", c.key)], "generatedAt": now}


# ---------------------------------------------------------------- deep dive of one issue
def _actions(i: Dict[str, Any]) -> List[str]:
    k = i["kind"]
    if k == "component":
        return [component_action(_type(i))]
    if k == "hwError":
        return [hw_error_action(i["ref"], _day(i["since"]) or None)]
    if k == "capacity":
        return ["Kiểm tra volume, instance cấp phát lớn; xin thêm dung lượng hoặc giải phóng trước khi tạo / nới instance mới.",
                "Xem disk pool NetBackup cùng domain để biết phần đã dùng thật."]
    if k == "nbuService":
        if i["level"] == "crit":
            return [f"Đội NetBackup kiểm tra và khởi động lại dịch vụ {', '.join(i['stopped'])} trên {i['ref']}; xem log nbsvcmon."]
        return [f"Kiểm tra instance {i['ref']} còn chạy trên Flex Console và mạng / firewall từ primary tới host (cổng 1556)."]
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
    J = BackupJob
    has_history = db.query(exists().where(J.nbu_key == s["nbuKey"], J.start_time <= base_from)).scalar()
    owner = _owner_client_keys(db, osc)
    jobs = [r for r in _failed_leaf_jobs(db, s["nbuKey"], hosts, base_from, base_from) if owner is None or r.client_key in owner]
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
