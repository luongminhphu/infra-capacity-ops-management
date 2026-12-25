"""Kiểm kê → Tổng hợp tài sản: one source of numbers for the page, PDF and Excel.

Hardware / virtual / endpoint / installed software / license demand of the whole organisation (no vCenter or owner
filter). VMware and Windows Server come from assess() unchanged (called once); the other demand lines are derived here."""
import datetime as dt
from collections import Counter
from typing import Any, Dict, List, Optional

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from .. import dc_assets, vm_ip
from ..cmdb.models import Ci, CiLink
from ..cmdb.query import parse_attrs
from ..config import get_settings
from ..endpoint import service as ep_service
from ..endpoint.models import EpEndpoint, EpSoftware, EpSourceState
from ..hardware.models import HwDeviceState
from ..models import DcAsset
from ..std_agents import compliance
from ..timeutil import to_iso_utc
from . import assess as assess_mod
from . import os_classify
from .inventory import _entitlements, _load_inventory, _rules

SERVER_CATEGORIES = ("windows_server", "linux")
SQL_MIN_CORES = 4
NOT_SYNCED = "chưa đồng bộ"
WAIT_MATCH = "chờ ghép agent ↔ VM"
DOWN = "nguồn Sophos không đồng bộ được"
GAP_PENDING = "Chờ ghép agent ↔ VM (lần dựng sổ CI kế tiếp)."


def _ceil_even(n: float) -> int:
    n = int(-(-n // 1))
    return n + n % 2


def _top(counter: Counter, n: int = 10) -> List[Dict[str, Any]]:
    return [{"name": k, "count": c} for k, c in counter.most_common(n)]


def _phys_rows(db: Session) -> List[Dict[str, Any]]:
    """Active physical_server CIs with the virtualisation flags the page counts."""
    phys = db.query(Ci.id, Ci.name, Ci.attrs).filter(Ci.type == "physical_server", Ci.status == "active").order_by(Ci.name).all()
    virt_ids = {r[0] for r in db.query(CiLink.to_ci).join(Ci, Ci.id == CiLink.from_ci).filter(
        CiLink.relation == "runs_on", Ci.status == "active")}               # a retired host no longer makes the server virtualised
    out = []
    for cid, name, raw in phys:
        a = parse_attrs(raw)
        virt = cid in virt_ids
        out.append({"id": cid, "name": name, "a": a, "virt": virt, "bareWin": not virt and "windows" in str(a.get("os") or "").lower()})
    return out


def _storage_q(db: Session):
    return db.query(Ci.id, Ci.name).filter(Ci.type == "storage_array", Ci.status == "active")


def _pick_vms(classified: List[Dict[str, Any]], kind: str, arg: Optional[str] = None) -> List[Dict[str, Any]]:
    """VMs behind one number: on / off / all, os:<category>, winver:<name>, linuxver:<name> (same predicates as os_classify.summarize)."""
    if kind == "on":
        return [v for v in classified if v.get("isPoweredOn")]
    if kind == "off":
        return [v for v in classified if not v.get("isPoweredOn")]
    if kind == "os":
        return [v for v in classified if v["os"]["category"] == arg]
    if kind == "winver":
        return [v for v in classified if v["os"]["category"] in ("windows_server", "windows_client") and v["os"].get("osVersion") == arg]
    if kind == "linuxver":
        return [v for v in classified if v["os"]["category"] == "linux" and v["os"].get("osVersion") == arg]
    return list(classified)


def _ep_conds(keys: List[str], now: dt.datetime):
    """(cutoff, in_src, alive_cond): one definition of 'agent still in contact' for counts and lists."""
    cutoff = now - dt.timedelta(days=ep_service.STALE_DAYS)
    return (cutoff, EpEndpoint.source_key.in_(keys or [""]),
            or_(EpEndpoint.last_seen_at.is_(None), EpEndpoint.last_seen_at >= cutoff))      # same rule as ep_service.is_stale


def _live_sw(db: Session, in_src, alive_cond):
    """Software rows joined to live endpoints in SQL: rows of removed / stale agents are orphans."""
    return db.query(EpSoftware).join(EpEndpoint, and_(EpEndpoint.source_key == EpSoftware.source_key,
                                                      EpEndpoint.endpoint_id == EpSoftware.endpoint_id)).filter(in_src, alive_cond)


def _hardware(db: Session, hosts: List[Dict[str, Any]]) -> Dict[str, Any]:
    phys = _phys_rows(db)
    vendors: Counter = Counter(r["a"].get("vendor") or "—" for r in phys)
    virt = sum(1 for r in phys if r["virt"])
    bare = len(phys) - virt
    bare_win = sum(1 for r in phys if r["bareWin"])
    plat: Dict[str, Dict[str, int]] = {}
    for h in hosts:
        p = plat.setdefault(h.get("platform") or "vmware", {"count": 0, "sockets": 0, "cores": 0})
        p["count"] += 1
        p["sockets"] += int(h.get("cpuSockets") or 0)
        p["cores"] += int(h.get("cores") or 0)
    ome_keys = [c.key for c in get_settings().hardware()]
    dc = {c: [int(n), int(q or 0)] for c, n, q in db.query(DcAsset.category, func.count(), func.sum(DcAsset.qty)).filter(
        DcAsset.removed.is_(False)).group_by(DcAsset.category)}
    dc_labels = dc_assets.category_labels(db)
    return {"physicalServers": {"total": len(phys), "virtualization": virt, "bareMetal": bare, "bareMetalWindows": bare_win,
                                "byVendor": _top(vendors)},
            "hosts": plat,
            "storageArrays": _storage_q(db).count(),
            "ome": {"configured": bool(ome_keys),
                    "devices": db.query(func.count(HwDeviceState.id)).filter(HwDeviceState.source_key.in_(ome_keys or [""])).scalar() or 0},
            "dcAssets": {c: {"label": dc_labels.get(c, c), "devices": n, "units": q} for c, (n, q) in sorted(dc.items())}}     # reference only, never summed in


def _entitled(ents: List[Dict[str, Any]], products: tuple, today: dt.date) -> Dict[str, Any]:
    """Units owned for one comparison line: owned and not expired (device = quantity, core = quantity × pack size)."""
    rows = [e for e in ents if e["product"] in products]
    owned = [e for e in rows if e["kind"] == "owned"]
    live = [e for e in owned if not (e["validTo"] and e["validTo"][:10] < today.isoformat())]
    units = sum(assess_mod._ent_cores(e) for e in live)
    return {"units": units, "has": bool(live) or any(e["kind"] == "none" for e in rows), "expired": len(owned) - len(live)}


def build(db: Session, license_on: bool, today: Optional[dt.date] = None, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    now = now or dt.datetime.utcnow()
    today = today or now.date()
    hosts, classified, meta = _load_inventory(db, "all")
    ents = _entitlements(db)
    result = assess_mod.assess(hosts, classified, _rules(db), ents, {})

    hw = _hardware(db, hosts)

    # ---- virtual ----
    on = len(_pick_vms(classified, "on"))
    osum = os_classify.summarize(classified)
    linux = Counter(v["os"]["osVersion"] for v in classified if v["os"]["category"] == "linux" and v["os"].get("osVersion"))
    virtual = {"total": len(classified), "poweredOn": on, "poweredOff": len(classified) - on, "byCategory": osum["byCategory"],
               "windowsVersions": osum["windowsVersions"], "linuxVersions": _top(linux)}

    # ---- endpoint (only agents still in contact are loaded; stale ones are counted in SQL) ----
    keys = [c.key for c in get_settings().endpoint()]
    cutoff, in_src, alive_cond = _ep_conds(keys, now)
    alive = db.query(EpEndpoint.source_key, EpEndpoint.endpoint_id, EpEndpoint.type, EpEndpoint.hostname, EpEndpoint.os_platform).filter(
        in_src, alive_cond).all()
    by_tp: Dict[Any, List[int]] = {}
    for e in alive:
        by_tp.setdefault((e.type or "—", (e.os_platform or "—").lower()), [0, 0])[0] += 1
    stale = 0
    for t, p, n in db.query(EpEndpoint.type, func.lower(EpEndpoint.os_platform), func.count()).filter(
            in_src, EpEndpoint.last_seen_at < cutoff).group_by(EpEndpoint.type, func.lower(EpEndpoint.os_platform)):
        by_tp.setdefault((t or "—", p or "—"), [0, 0])[1] += n
        stale += n
    alive_ids = {e.endpoint_id for e in alive}
    ep_matches = ep_service.matches(db, keys)
    vm_of = {eid: m["vm"] for (_src, eid), m in ep_matches.items() if eid in alive_ids and m.get("vm")}
    all_pending, pending_agents = ep_service.match_pending(ep_matches, alive_ids)
    not_synced = bool(keys) and not alive and not stale
    # nothing matched yet (or nothing read yet) → coverage would read 0 % for a wrong reason; every agent stale is a real 0 %
    sources = compliance.agent_sources(db, now)
    pending = not_synced or all_pending or sources["sophos"].get("reason") == compliance.PENDING
    matched = {(v["vcenterKey"], v["name"]) for v in vm_of.values()}
    srv_vms = [v for v in classified if v.get("isPoweredOn") and v["os"]["category"] in SERVER_CATEGORIES]
    unmatched_vms = [{"vm": v["vm"], "vcenterKey": v.get("vcenterKey"), "ip": v.get("ipAddress"), "category": v["os"]["category"]}
                     for v in srv_vms if (v.get("vcenterKey") or "", v["vm"]) not in matched]
    no_src = not keys                                    # Sophos not declared at all: nothing to measure, not 0 %
    # D14: "VM without Sophos" = the Sophos column of the compliance matrix (whole organisation), the same number as the Endpoint page
    sp, miss = compliance.sophos_column(db, now, sources)
    shown = not (pending or no_src or not sp["sourceOk"])
    vm_of_key = {(v.get("vcenterKey") or "", v["vm"]): v for v in classified}
    missing = []
    for r in miss if shown else []:
        v = vm_of_key.get((r["vcenterKey"] or "", r["name"])) or {}
        missing.append({"vm": r["name"], "vcenterKey": r["vcenterKey"], "ip": v.get("ipAddress"), "category": (v.get("os") or {}).get("category")})
    protected = sp["ok"] + sp["stale"] if shown else None
    unmatched_srv = [e for e in alive if e.type == "server" and e.endpoint_id not in vm_of]
    endpoint = {"configured": bool(keys), "alive": len(alive), "stale": stale,
                "byTypePlatform": [{"type": t, "platform": p, "alive": a, "stale": s} for (t, p), (a, s) in sorted(by_tp.items())],
                "serverVms": len(srv_vms), "protected": protected, "missing": missing,
                "coveragePct": sp["pct"] if shown else None,
                "unmatchedServers": len(unmatched_srv), "pending": not shown and not no_src, "pendingAgents": pending_agents,
                "pendingLabel": (NOT_SYNCED if not_synced else WAIT_MATCH if pending else DOWN) if not shown and not no_src else None,
                "coverageSub": "Chưa khai nguồn Sophos" if no_src else None if not shown else f"{len(missing)} VM máy chủ đang bật chưa có agent"
                + (f" · {pending_agents} agent chờ ghép" if pending_agents else "")}

    # ---- software ----
    live_sw = _live_sw(db, in_src, alive_cond)
    counts = {p: (n, at) for p, n, at in live_sw.with_entities(
        EpSoftware.product, func.count(func.distinct(EpSoftware.endpoint_id)), func.max(EpSoftware.captured_at)).group_by(EpSoftware.product)}
    sql_ids = {i for (i,) in live_sw.filter(EpSoftware.product == "sql_server").with_entities(EpSoftware.endpoint_id).distinct()}
    states = db.query(EpSourceState).filter(EpSourceState.source_key.in_(keys or [""])).all()
    notes = [s.software_note for s in states if s.software_note]
    software = {"available": bool(counts), "capturedAt": to_iso_utc(max((at for _n, at in counts.values()), default=None)),
                "note": "; ".join(notes) or None, "reported": counts.get("_reported", (0,))[0],
                "windowsEndpoints": sum(1 for e in alive if (e.os_platform or "").lower() == "windows"),
                "products": {p: counts.get(p, (0,))[0] for p in ("sql_server", "office", "visio", "project")}}

    # ---- license lines ----
    imports = sum(1 for v in srv_vms if not v.get("vcenterKey"))
    gaps_import = [f"{imports} VM nhập tay không có CI nên chưa ghép được agent."] if imports else []
    comps = [e for e in alive if e.type == "computer"]
    comp_win = [e for e in comps if (e.os_platform or "").lower() == "windows"]
    dup = sum(1 for n, c in Counter((e.hostname or "").lower() for e in comp_win if e.hostname).items() if c > 1)
    vcpu_of = {(v.get("vcenterKey") or "", v["vm"]): v.get("vcpu") or 0 for v in classified}
    sql_vm = [vm_of[i] for i in sql_ids if i in vm_of]
    sql_phys = len(sql_ids) - len(sql_vm)
    sql_cores = sum(_ceil_even(max(SQL_MIN_CORES, float(vcpu_of.get((v["vcenterKey"], v["name"]), 0)))) for v in sql_vm)
    client_vms = sum(1 for v in classified if v.get("isPoweredOn") and v["os"]["category"] == "windows_client")
    hwp = hw["physicalServers"]
    ws_gap = ([f"{hwp['bareMetalWindows']} máy chủ vật lý chạy Windows trực tiếp chưa tính (≥ 16 core / máy)."] if hwp["bareMetalWindows"] else []) + \
        (["Máy chủ vật lý chạy Windows chỉ nhận biết được qua Dell OME."] if hwp["bareMetal"] else [])
    no_sw = [] if software["available"] else ["Chưa có dữ liệu phần mềm (Sophos XDR)."]
    # Sophos Server target = every powered-on server VM protected. Unmatched server agents may be the same machine as a VM
    # that is missing an agent (CI link not built yet) → a range; agents matched to a VM outside the target count in both ends.
    srv_keys = {(v.get("vcenterKey") or "", v["vm"]) for v in srv_vms}
    extra = sum(1 for e in alive if e.type == "server" and e.endpoint_id in vm_of
                and (vm_of[e.endpoint_id]["vcenterKey"], vm_of[e.endpoint_id]["name"]) not in srv_keys)
    unm = len(unmatched_srv)
    ss_min = len(srv_vms) + extra + max(0, unm - len(unmatched_vms))
    ss_max = len(srv_vms) + extra + unm

    def line(product, label, unit, demand, basis, confidence, gaps, demand_max=None, ent_products=(), given=None, needs_match=False):
        """One license line; `given` = entitlement figures assess() already computed, else compared here to `ent_products`.
        `needs_match`: the demand depends on agent ↔ VM matching, so while that is pending it carries the gap and low confidence."""
        if needs_match and pending:
            gaps, confidence = [GAP_PENDING, *gaps], "low"
        rng = demand is not None and demand_max is not None and demand_max != demand
        row = {"product": product, "label": label, "unit": unit, "demand": demand, "demandMax": demand_max if rng else None,
               "entitled": None, "shortfall": None, "shortfallMax": None, "status": None, "basis": basis, "confidence": confidence,
               "gaps": [assess_mod.display_text(g) for g in gaps]}
        if not license_on:
            row["gaps"] = [g for g in row["gaps"] if not any(w in g.lower() for w in ("entitlement", "quyền sử dụng"))]
        elif given:
            row.update(given)
        elif ent_products and demand is not None:
            e = _entitled(ents, ent_products, today)
            row["entitled"], row["shortfall"] = e["units"], max(0, demand - e["units"])
            if rng:
                row["shortfallMax"] = max(0, demand_max - e["units"])
            row["status"] = assess_mod._status(demand, demand_max if rng else demand, e["units"], e["has"])
            if e["expired"]:
                row["gaps"].append(f"{e['expired']} dòng quyền sử dụng đã hết hạn nên không tính.")
        if row["status"] == "no_entitlement":        # nothing entered yet → "missing" is not a fact
            row["shortfall"] = row["shortfallMax"] = None
        return row

    vmw, std, dc = result["vmware"], result["windowsServer"]["standard"], result["windowsServer"]["datacenter"]
    vmw_gaps = list(vmw["dataGaps"])
    if vmw.get("legacy"):
        lg = vmw["legacy"]
        vmw_gaps.append(f"Có license VMware per-CPU (perpetual): nhu cầu {lg['demandCpuLicenses']} CPU, đang có {lg['entitled']:g} CPU — chưa quy đổi sang core.")
    lic: List[Dict[str, Any]] = [line(
        "vmware", "VMware per-core", "core", vmw["demandCores"], "Σ core vật lý mọi host ESXi, sàn 16 core / CPU.",
        "high" if not vmw["dataGaps"] else "medium", vmw_gaps,
        given={"entitled": vmw["entitledCores"], "shortfall": vmw["shortfallCores"], "status": vmw["status"]})]
    for p, label, o in (("ws_std", "Windows Server Standard", std), ("ws_dc", "Windows Server Datacenter", dc)):
        lic.append(line(p, label, "core", o["demandCores"], "Theo từng cluster: mọi host có thể chạy mọi VM Windows Server.", "medium",
                        [*result["windowsServer"]["dataGaps"], *ws_gap], demand_max=o["demandCoresMax"],
                        given={"entitled": o["entitledCores"], "shortfall": o["shortfallCores"],
                               "shortfallMax": o["shortfallCoresMax"], "status": o["status"]}))
    lic.append(line("sophos_server", "Sophos Intercept X for Server", "máy", ss_min,
                    "Mục tiêu: mọi VM máy chủ bật (Windows Server + Linux) được bảo vệ, cộng agent server ghép VM ngoài nhóm đó"
                    f" ({extra}) và agent server chưa ghép VM ({unm}, khoảng min–max).",
                    "low" if unm > hwp["bareMetal"] or no_src else "medium",
                    [*(["Chưa có nguồn Sophos — nhu cầu là ước tính từ số VM máy chủ."] if no_src else []), *gaps_import, *([f"{unm} agent server chưa ghép được VM — có thể trùng VM đang thiếu agent."] if unm else [])],
                    demand_max=ss_max, ent_products=("sophos_server",), needs_match=True))
    lic.append(line("sophos_computer", "Sophos Intercept X (máy trạm)", "máy", len(comps),
                    f"Agent computer còn hoạt động (thấy trong {ep_service.STALE_DAYS} ngày).", "high", [], ent_products=("sophos_computer",)))
    lic.append(line("win_client", "Windows client (máy trạm)", "máy", sum(1 for e in comp_win if e.endpoint_id not in vm_of),
                    "Agent computer Windows còn hoạt động, chưa ghép VM.", "low" if dup else "medium",
                    ([f"{dup} tên máy trùng nhiều agent."] if dup else []) + ([f"{client_vms} VM Windows client (VDI) không tính."] if client_vms else []),
                    ent_products=("win_client",), needs_match=True))
    sql = line("sql", "SQL Server (chưa rõ edition)", "core", sql_cores if software["available"] and not pending else None,
               f"Mỗi máy có SQL Server engine trên VM tính theo vCPU, tối thiểu {SQL_MIN_CORES} core mỗi máy, làm tròn lên số chẵn.", "low",
               ["Không đọc được edition (Standard / Enterprise): so với tổng quyền sql_std + sql_ent.",
                "SQL Server trên Linux không có trong dữ liệu windows_programs",
                *([f"{sql_phys} máy vật lý chưa có số core."] if sql_phys else []), *no_sw], ent_products=("sql_std", "sql_ent"), needs_match=True)
    if sql["status"] not in (None, "shortfall") and software["available"] and (sql_phys or software["reported"] < software["windowsEndpoints"]):
        sql["status"] = "insufficient_data"
    lic.append(sql)
    for p, label in (("office", "Microsoft Office / 365 Apps"), ("visio", "Microsoft Visio"), ("project", "Microsoft Project")):
        lic.append(line(p, label, "máy", software["products"][p] if software["available"] else None,
                        "Số máy có cài đặt, chỉ để tham khảo.", "medium", no_sw))

    return {"generatedAt": to_iso_utc(now), "licenseOn": license_on, "hardware": hw, "virtual": virtual,
            "endpoint": endpoint, "software": software, "licenses": lic,
            "sources": {"vcenter": meta.get("runs"), "endpoint": to_iso_utc(max((s.captured_at for s in states if s.captured_at), default=None))}}


def undeclared(row: Dict[str, Any]) -> bool:
    """D6: a compared line with nothing entered ("Đang có 0" would read as owning none). Display only."""
    return row["entitled"] == 0 and row["shortfall"] is None


# ---- the objects behind one number of the page (same helpers as build, so list and number cannot drift) ----
MAX_ROWS = 5000
SW_PRODUCTS = ("sql_server", "office", "visio", "project")
_PHYS_LABEL = {"all": "Máy chủ vật lý", "virt": "Máy chủ vật lý chạy ảo hoá", "bare": "Máy chủ vật lý chạy trực tiếp",
               "bare_win": "Máy chủ vật lý chạy Windows trực tiếp"}
_VM_LABEL = {"all": "Máy ảo", "on": "Máy ảo đang bật", "off": "Máy ảo đang tắt"}


def _cols(*pairs: str) -> List[Dict[str, str]]:
    return [{"key": k, "label": lbl} for k, lbl in (p.split("=", 1) for p in pairs)]


COLS_VM = _cols("name=Tên", "ip=IP", "vcenterKey=vCenter", "cluster=Cluster", "os=Hệ điều hành", "power=Bật / tắt")
COLS_HOST = _cols("name=Tên", "vcenter=vCenter", "cluster=Cluster", "platform=Nền tảng", "sockets=Socket", "cores=Core")
COLS_CI = _cols("name=Tên", "omeName=Tên OME", "vendor=Hãng", "model=Model", "os=Hệ điều hành")
COLS_EP = _cols("name=Tên", "type=Loại", "platform=Nền tảng", "os=Hệ điều hành", "lastSeen=Thấy lần cuối", "stale=Mất liên lạc", "vm=VM", "ip=IP")
COLS_SW = _cols("name=Tên", "vm=VM", "ip=IP", "product=Phần mềm")


def _ci_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [{"name": r["name"], "entity": {"type": "ci", "id": r["id"]}, "omeName": r["a"].get("omeName"), "vendor": r["a"].get("vendor"),
             "model": r["a"].get("model"), "os": r["a"].get("os")} for r in rows]


def _vm_rows(vms: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    o = lambda v: v["os"].get("osVersion") or v["os"]["category"]       # noqa: E731
    return [{"name": v["vm"], "entity": {"type": "vm", "name": v["vm"], "vc": v["vcenterKey"]} if v.get("vcenterKey") else None,   # manual VM: no card
             "ip": v.get("ipAddress"), "vcenterKey": v.get("vcenterKey"), "cluster": v.get("cluster"), "os": o(v), "osCategory": v["os"]["category"],
             "power": "Bật" if v.get("isPoweredOn") else "Tắt"} for v in vms]


def _vm_ref(vm: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Matched-VM fields of an endpoint row (entity, vm, vcenterKey); all None while the agent has no VM."""
    return {"entity": {"type": "vm", "name": vm["name"], "vc": vm["vcenterKey"]} if vm else None,
            "vm": vm["name"] if vm else None, "vcenterKey": vm["vcenterKey"] if vm else None}


def _ep_items(db: Session, type_: str, platform: str, state: str, now: dt.datetime) -> Dict[str, Any]:
    keys = [c.key for c in get_settings().endpoint()]
    cutoff, in_src, alive_cond = _ep_conds(keys, now)
    q = db.query(EpEndpoint).filter(in_src, alive_cond if state == "alive" else EpEndpoint.last_seen_at < cutoff)    # same split as build()
    q = q.filter(or_(EpEndpoint.type.is_(None), EpEndpoint.type == "") if type_ == "—" else EpEndpoint.type == type_)
    q = q.filter(or_(EpEndpoint.os_platform.is_(None), EpEndpoint.os_platform == "") if platform == "—"
                 else func.lower(EpEndpoint.os_platform) == platform.lower())
    total = q.count()
    matches = ep_service.matches(db, keys)
    rows = []
    for e in q.order_by(EpEndpoint.hostname).limit(MAX_ROWS):
        vm = (matches.get((e.source_key, e.endpoint_id)) or {}).get("vm")
        rows.append({"name": e.hostname or e.endpoint_id, **_vm_ref(vm), "type": e.type, "platform": e.os_platform, "os": e.os_name,
                     "lastSeen": to_iso_utc(e.last_seen_at), "stale": state == "stale"})
    vm_ip.attach(db, rows, vm_key="vm", vc_key="vcenterKey", only=lambda r: r.get("vm"))
    return {"label": f"Agent Sophos {'hoạt động' if state == 'alive' else 'mất liên lạc'} · {type_} · {platform}", "total": total,
            "rows": rows, "columns": COLS_EP}


def items(db: Session, group: str, type_: Optional[str] = None, platform: Optional[str] = None,
          state: Optional[str] = None, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """Objects behind one number of build(): `group` = phys:* / host:<platform> / storage / vm:* / os:* / winver:* / linuxver:* / ep / sw:<product>.
    Raises ValueError (Vietnamese message) for an unknown group or a missing parameter."""
    now = now or dt.datetime.utcnow()
    kind, _, arg = group.partition(":")
    out: Dict[str, Any]
    if kind == "phys" and arg in _PHYS_LABEL:
        rows = [r for r in _phys_rows(db) if arg == "all" or (arg == "virt" and r["virt"]) or (arg == "bare" and not r["virt"])
                or (arg == "bare_win" and r["bareWin"])]
        out = {"label": _PHYS_LABEL[arg], "total": len(rows), "rows": _ci_rows(rows[:MAX_ROWS]), "columns": COLS_CI}
    elif kind == "storage" and not arg:
        rows = _storage_q(db).order_by(Ci.name).all()
        out = {"label": "Mảng storage", "total": len(rows),
               "rows": [{"name": n, "entity": {"type": "ci", "id": i}} for i, n in rows[:MAX_ROWS]], "columns": _cols("name=Tên")}
    elif kind == "host" and arg:
        hosts = [h for h in _load_inventory(db, "all")[0] if (h.get("platform") or "vmware") == arg]
        out = {"label": f"Host {arg}", "total": len(hosts), "columns": COLS_HOST,
               "rows": [{"name": h["host"], "entity": {"type": "host", "name": h["host"], "vc": h["vcenterKey"]} if h.get("vcenterKey") else None, "vcenter": h.get("vcenterKey"),
                         "cluster": h.get("cluster"), "platform": h.get("platform") or "vmware", "sockets": int(h.get("cpuSockets") or 0),
                         "cores": int(h.get("cores") or 0)} for h in hosts[:MAX_ROWS]]}
    elif (kind == "vm" and arg in _VM_LABEL) or (kind == "os" and arg in os_classify.CATEGORIES) or (kind in ("winver", "linuxver") and arg):
        vms = _pick_vms(_load_inventory(db, "all")[1], arg if kind == "vm" else kind, arg)
        label = _VM_LABEL.get(arg) if kind == "vm" else f"Máy ảo {arg}"
        out = {"label": label, "total": len(vms), "rows": _vm_rows(vms[:MAX_ROWS]), "columns": COLS_VM}
    elif kind == "ep" and not arg:
        if type_ is None or platform is None or state not in ("alive", "stale"):
            raise ValueError("Thiếu tham số type, platform hoặc state (alive / stale) cho nhóm agent endpoint.")
        out = _ep_items(db, type_, platform, state, now)
    elif kind == "sw" and arg in SW_PRODUCTS:
        keys = [c.key for c in get_settings().endpoint()]
        _cut, in_src, alive_cond = _ep_conds(keys, now)
        found = _live_sw(db, in_src, alive_cond).filter(EpSoftware.product == arg).with_entities(
            EpEndpoint.source_key, EpEndpoint.endpoint_id, EpEndpoint.hostname).distinct().order_by(EpEndpoint.hostname).all()
        matches = ep_service.matches(db, keys)
        rows = []
        for src, eid, host in found[:MAX_ROWS]:
            vm = (matches.get((src, eid)) or {}).get("vm")
            rows.append({"name": host or eid, **_vm_ref(vm), "product": arg})
        vm_ip.attach(db, rows, vm_key="vm", vc_key="vcenterKey", only=lambda r: r.get("vm"))
        out = {"label": f"Máy có cài {arg}", "total": len({eid for _s, eid, _h in found}), "rows": rows, "columns": COLS_SW}
    else:
        raise ValueError(f"Nhóm không hợp lệ: {group}")
    return {"group": group, "limit": MAX_ROWS, **out}
