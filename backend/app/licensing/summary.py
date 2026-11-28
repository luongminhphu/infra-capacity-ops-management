"""Kiểm kê → Tổng hợp tài sản: one source of numbers for the page, PDF and Excel.

Hardware / virtual / endpoint / installed software / license demand of the whole organisation (no vCenter or owner
filter). VMware and Windows Server come from assess() unchanged (called once); the other demand lines are derived here."""
import datetime as dt
from collections import Counter
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..cmdb.models import Ci, CiLink
from ..cmdb.query import parse_attrs
from ..config import get_settings
from ..endpoint import service as ep_service
from ..endpoint.models import EpEndpoint, EpSoftware, EpSourceState
from ..hardware.models import HwDeviceState
from ..models import DcAsset
from ..timeutil import to_iso_utc
from . import assess as assess_mod
from . import os_classify
from .inventory import _entitlements, _load_inventory, _rules

SERVER_CATEGORIES = ("windows_server", "linux")
SQL_MIN_CORES = 4


def _ceil_even(n: float) -> int:
    n = int(-(-n // 1))
    return n + n % 2


def _top(counter: Counter, n: int = 10) -> List[Dict[str, Any]]:
    return [{"name": k, "count": c} for k, c in counter.most_common(n)]


def _hardware(db: Session, hosts: List[Dict[str, Any]]) -> Dict[str, Any]:
    phys = db.query(Ci.id, Ci.attrs).filter(Ci.type == "physical_server", Ci.status == "active").all()
    virt_ids = {r[0] for r in db.query(CiLink.to_ci).join(Ci, Ci.id == CiLink.from_ci).filter(
        CiLink.relation == "runs_on", Ci.status == "active")}               # a retired host no longer makes the server virtualised
    vendors: Counter = Counter()
    virt = bare = bare_win = 0
    for cid, raw in phys:
        a = parse_attrs(raw)
        vendors[a.get("vendor") or "—"] += 1
        if cid in virt_ids:
            virt += 1
        else:
            bare += 1
            bare_win += "windows" in str(a.get("os") or "").lower()
    plat: Dict[str, Dict[str, int]] = {}
    for h in hosts:
        p = plat.setdefault(h.get("platform") or "vmware", {"count": 0, "sockets": 0, "cores": 0})
        p["count"] += 1
        p["sockets"] += int(h.get("cpuSockets") or 0)
        p["cores"] += int(h.get("cores") or 0)
    ome_keys = [c.key for c in get_settings().hardware()]
    dc = {c: [int(n), int(q or 0)] for c, n, q in db.query(DcAsset.category, func.count(), func.sum(DcAsset.qty)).filter(
        DcAsset.removed.is_(False)).group_by(DcAsset.category)}
    return {"physicalServers": {"total": len(phys), "virtualization": virt, "bareMetal": bare, "bareMetalWindows": bare_win,
                                "byVendor": _top(vendors)},
            "hosts": plat,
            "storageArrays": db.query(func.count(Ci.id)).filter(Ci.type == "storage_array", Ci.status == "active").scalar() or 0,
            "ome": {"configured": bool(ome_keys),
                    "devices": db.query(func.count(HwDeviceState.id)).filter(HwDeviceState.source_key.in_(ome_keys or [""])).scalar() or 0},
            "dcAssets": {c: {"devices": n, "units": q} for c, (n, q) in sorted(dc.items())}}     # reference only, never summed in


def _entitled(ents: List[Dict[str, Any]], products: tuple, today: dt.date) -> Dict[str, Any]:
    """Units owned for one comparison line: owned and not expired (device = quantity, core = quantity × pack size)."""
    rows = [e for e in ents if e["product"] in products]
    owned = [e for e in rows if (e["kind"] or "owned") == "owned"]
    live = [e for e in owned if not (e["validTo"] and e["validTo"][:10] < today.isoformat())]
    units = sum(float(e["quantity"] or 0) * (assess_mod.METRIC_CORES.get(e["metric"], 1)) for e in live)
    return {"units": units, "has": bool(live) or any(e["kind"] == "none" for e in rows), "expired": len(owned) - len(live)}


def _line_of(lic: List[Dict[str, Any]], product: str) -> Dict[str, Any]:
    return next(r for r in lic if r["product"] == product)


def build(db: Session, license_on: bool, today: Optional[dt.date] = None, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    now = now or dt.datetime.utcnow()
    today = today or now.date()
    hosts, classified, meta = _load_inventory(db, "all")
    ents = _entitlements(db)
    result = assess_mod.assess(hosts, classified, _rules(db), [e for e in ents if e["product"] not in assess_mod.EXTRA_PRODUCTS], {})

    hw = _hardware(db, hosts)

    # ---- virtual ----
    on = sum(1 for v in classified if v.get("isPoweredOn"))
    osum = os_classify.summarize(classified)
    linux = Counter(v["os"]["osVersion"] for v in classified if v["os"]["category"] == "linux" and v["os"].get("osVersion"))
    virtual = {"total": len(classified), "poweredOn": on, "poweredOff": len(classified) - on, "byCategory": osum["byCategory"],
               "windowsVersions": osum["windowsVersions"], "linuxVersions": _top(linux)}

    # ---- endpoint ----
    keys = [c.key for c in get_settings().endpoint()]
    cutoff = now - dt.timedelta(days=ep_service.STALE_DAYS)
    eps = db.query(EpEndpoint.source_key, EpEndpoint.endpoint_id, EpEndpoint.type, EpEndpoint.hostname, EpEndpoint.os_platform,
                   EpEndpoint.last_seen_at).filter(EpEndpoint.source_key.in_(keys or [""])).all()
    alive, by_tp = [], {}
    for e in eps:
        up = bool(e.last_seen_at and e.last_seen_at >= cutoff)
        if up:
            alive.append(e)
        by_tp.setdefault((e.type or "—", (e.os_platform or "—").lower()), [0, 0])[0 if up else 1] += 1
    alive_ids = {e.endpoint_id for e in alive}
    vm_of = {k: v for k, v in ep_service._vm_cis(db).items() if k in alive_ids}
    matched = {(v["vcenterKey"], v["name"]) for v in vm_of.values()}
    srv_vms = [v for v in classified if v.get("isPoweredOn") and v["os"]["category"] in SERVER_CATEGORIES]
    missing = [{"vm": v["vm"], "vcenterKey": v.get("vcenterKey"), "ip": v.get("ipAddress"), "category": v["os"]["category"]}
               for v in srv_vms if (v.get("vcenterKey") or "", v["vm"]) not in matched]
    protected = len(srv_vms) - len(missing)
    unmatched_srv = [e for e in alive if e.type == "server" and e.endpoint_id not in vm_of]
    endpoint = {"configured": bool(keys), "alive": len(alive), "stale": len(eps) - len(alive),
                "byTypePlatform": [{"type": t, "platform": p, "alive": a, "stale": s} for (t, p), (a, s) in sorted(by_tp.items())],
                "serverVms": len(srv_vms), "protected": protected, "missing": missing,
                "coveragePct": round(protected * 100 / len(srv_vms), 1) if srv_vms else None,
                "unmatchedServers": len(unmatched_srv)}

    # ---- software (only endpoints still alive: rows of removed agents are orphans) ----
    sw_rows = db.query(EpSoftware.source_key, EpSoftware.endpoint_id, EpSoftware.product, func.max(EpSoftware.captured_at)).filter(
        EpSoftware.source_key.in_(keys or [""])).group_by(EpSoftware.source_key, EpSoftware.endpoint_id, EpSoftware.product).all()
    alive_pairs = {(e.source_key, e.endpoint_id) for e in alive}
    sw_rows = [r for r in sw_rows if (r[0], r[1]) in alive_pairs]
    ids_of: Dict[str, set] = {}
    for _k, eid, product, _at in sw_rows:
        ids_of.setdefault(product, set()).add(eid)
    states = db.query(EpSourceState).filter(EpSourceState.source_key.in_(keys or [""])).all()
    notes = [s.software_note for s in states if s.software_note]
    captured = max((r[3] for r in sw_rows), default=None)
    software = {"available": bool(sw_rows), "capturedAt": to_iso_utc(captured), "note": "; ".join(notes) or None,
                "reported": len(ids_of.get("_reported", ())),
                "windowsEndpoints": sum(1 for e in alive if (e.os_platform or "").lower() == "windows"),
                "products": {p: len(ids_of.get(p, ())) for p in ("sql_server", "office", "visio", "project")}}

    # ---- license lines ----
    imports = sum(1 for v in srv_vms if not v.get("vcenterKey"))
    gaps_import = [f"{imports} VM nhập tay không có CI nên chưa ghép được agent."] if imports else []
    comps = [e for e in alive if e.type == "computer"]
    comp_win = [e for e in comps if (e.os_platform or "").lower() == "windows"]
    dup = sum(1 for n, c in Counter((e.hostname or "").lower() for e in comp_win if e.hostname).items() if c > 1)
    vcpu_of = {(v.get("vcenterKey") or "", v["vm"]): v.get("vcpu") or 0 for v in classified}
    sql_ids = ids_of.get("sql_server", set())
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
    ss_min = len(srv_vms) + extra + max(0, unm - len(missing))
    ss_max = len(srv_vms) + extra + unm

    def line(product, label, unit, demand, ent_products, basis, confidence, gaps, demand_max=None):
        rng = demand is not None and demand_max is not None and demand_max != demand
        row = {"product": product, "label": label, "unit": unit, "demand": demand, "demandMax": demand_max if rng else None,
               "entitled": None, "shortfall": None, "shortfallMax": None, "status": None, "basis": basis, "confidence": confidence, "gaps": gaps}
        if ent_products and license_on and demand is not None:
            e = _entitled(ents, ent_products, today)
            row["entitled"], row["shortfall"] = e["units"], max(0, demand - e["units"])
            if rng:
                row["shortfallMax"] = max(0, demand_max - e["units"])
            row["status"] = assess_mod._status(demand, demand_max if rng else demand, e["units"], e["has"])
            if e["expired"]:
                gaps.append(f"{e['expired']} dòng quyền sử dụng đã hết hạn nên không tính.")
        return row

    lic: List[Dict[str, Any]] = []
    vmw, std, dc = result["vmware"], result["windowsServer"]["standard"], result["windowsServer"]["datacenter"]
    lic.append({"product": "vmware", "label": "VMware per-core", "unit": "core", "demand": vmw["demandCores"], "entitled": vmw["entitledCores"],
                "shortfall": vmw["shortfallCores"], "status": vmw["status"], "confidence": "high" if not vmw["dataGaps"] else "medium",
                "basis": "Σ core vật lý mọi host ESXi, sàn 16 core / CPU.", "gaps": list(vmw["dataGaps"])}
               | {"demandMax": None, "shortfallMax": None})
    if vmw.get("legacy"):
        lg = vmw["legacy"]
        lic[0]["gaps"].append(f"Có license VMware per-CPU (perpetual): nhu cầu {lg['demandCpuLicenses']} CPU, đang có {lg['entitled']:g} CPU — chưa quy đổi sang core.")
    for p, label, o in (("ws_std", "Windows Server Standard", std), ("ws_dc", "Windows Server Datacenter", dc)):
        lic.append({"product": p, "label": label, "unit": "core", "demand": o["demandCores"], "demandMax": None, "entitled": o["entitledCores"],
                    "shortfall": o["shortfallCores"], "shortfallMax": None, "status": o["status"], "confidence": "medium",
                    "basis": "Theo từng cluster: mọi host có thể chạy mọi VM Windows Server.",
                    "gaps": [*result["windowsServer"]["dataGaps"], *ws_gap]})
    lic.append(line("sophos_server", "Sophos Intercept X for Server", "máy", ss_min, ("sophos_server",),
                    "Mục tiêu: mọi VM máy chủ bật (Windows Server + Linux) được bảo vệ, cộng agent server ghép VM ngoài nhóm đó"
                    f" ({extra}) và agent server chưa ghép VM ({unm}, khoảng min–max).",
                    "low" if unm > hwp["bareMetal"] else "medium",
                    [*gaps_import, *([f"{unm} agent server chưa ghép được VM — có thể trùng VM đang thiếu agent."] if unm else [])],
                    demand_max=ss_max))
    lic.append(line("sophos_computer", "Sophos Intercept X (máy trạm)", "máy", len(comps), ("sophos_computer",),
                    f"Agent computer còn hoạt động (thấy trong {ep_service.STALE_DAYS} ngày).", "high", []))
    lic.append(line("win_client", "Windows client (máy trạm)", "máy", sum(1 for e in comp_win if e.endpoint_id not in vm_of),
                    ("win_client",), "Agent computer Windows còn hoạt động, chưa ghép VM.", "low" if dup else "medium",
                    ([f"{dup} tên máy trùng nhiều agent."] if dup else []) + ([f"{client_vms} VM Windows client (VDI) không tính."] if client_vms else [])))
    lic.append(line("sql", "SQL Server (chưa rõ edition)", "core", sql_cores if software["available"] else None, ("sql_std", "sql_ent"),
                    f"Mỗi máy có SQL Server engine trên VM: chẵn lên(max({SQL_MIN_CORES}, vCPU)).", "low",
                    ["Không đọc được edition (Standard / Enterprise): so với tổng quyền sql_std + sql_ent.",
                     "SQL Server trên Linux không có trong dữ liệu windows_programs",
                     *([f"{sql_phys} máy vật lý chưa có số core."] if sql_phys else []), *no_sw]))
    for p, label in (("office", "Microsoft Office / 365 Apps"), ("visio", "Microsoft Visio"), ("project", "Microsoft Project")):
        lic.append(line(p, label, "máy", software["products"][p] if software["available"] else None, (), "Số máy có cài đặt, chỉ để tham khảo.",
                        "medium", list(no_sw)))
    sql = _line_of(lic, "sql")
    if license_on and software["available"] and sql["status"] not in (None, "shortfall") and (
            sql_phys or software["reported"] < software["windowsEndpoints"]):
        sql["status"] = "insufficient_data"
    if not license_on:
        for r in lic:
            r["entitled"] = r["shortfall"] = r["shortfallMax"] = r["status"] = None
            r["gaps"] = [g for g in r["gaps"] if not any(w in g.lower() for w in ("entitlement", "quyền sử dụng"))]

    return {"generatedAt": to_iso_utc(now), "licenseOn": license_on, "hardware": hw, "virtual": virtual,
            "endpoint": endpoint, "software": software, "licenses": lic,
            "sources": {"vcenter": meta.get("runs"), "endpoint": to_iso_utc(max((s.captured_at for s in states if s.captured_at), default=None))}}
