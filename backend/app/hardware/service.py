"""Read side of the hardware data (ICO v2 G4c): the Phần cứng page (list → detail), the OME block of the physical
server card, and the numbers of the PDF / Excel "Sức khoẻ phần cứng" — one function each, so the page, the PDF and
the Excel can never disagree.

Overall level of a server = worst of: OME rollup status, a disk predicting failure (VƯỢT NGƯỠNG), a failed / degraded
part (its level), firmware behind the OME baseline (THEO DÕI). Hosts / systems / VMs come from the CI registry
(physical_server ← runs_on host ← hosted_on VM → system). Set-based queries only (no per-server loop over the DB).
"""
import datetime as dt
import ipaddress
import json
import re
from collections import defaultdict
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..shared.levels import LEVEL_RANK, LEVEL_TEXT, worst
from .. import vm_ip
from .models import (
    HwAlert, HwComponentHealth, HwDeviceInventory, HwDeviceState, HwDiskState, HwFirmwareState, HwPartState, HwSourceState,
    HwWarranty,
)

POWER_TEXT = {"on": "Đang bật", "off": "Đang tắt", "powering_on": "Đang bật lên", "powering_off": "Đang tắt", "unknown": "Không rõ"}
PART_KIND = {"raid": "RAID controller", "psu": "Bộ nguồn", "memory": "RAM"}
SUBSYSTEM_TEXT = {"PowerSupply": "Bộ nguồn", "Fan": "Quạt", "Memory": "RAM", "Storage": "Lưu trữ", "Battery": "Pin", "Temperature": "Nhiệt độ",
                  "Processor": "CPU", "Voltage": "Điện áp", "Intrusion": "Mở nắp máy", "Network": "Mạng"}   # unknown names keep OME's own
COMPLIANCE_TEXT = {"ok": "Đúng baseline", "upgrade": "Cũ hơn baseline", "downgrade": "Mới hơn baseline", "unknown": "Không rõ"}
MAX_VMS = 300


def idrac_url(ip: Optional[str]) -> Optional[str]:
    """https://<ip> only for a valid IP address (never a name or anything else coming from OME)."""
    try:
        a = ipaddress.ip_address(str(ip or "").strip())
    except ValueError:
        return None
    return f"https://[{a}]" if a.version == 6 else f"https://{a}"


def _keys() -> List[str]:
    from ..config import get_settings
    return [c.key for c in get_settings().hardware()]


def _iso(v) -> Optional[str]:
    if v is None:
        return None
    return v.isoformat() + ("Z" if isinstance(v, dt.datetime) else "")


def topology(db: Session, tags: List[str]) -> Dict[str, Dict[str, Any]]:
    """Service tag → {ciId, hosts, vms, systems} through the CI registry."""
    from ..cmdb.models import Ci, CiLink
    from ..owners.models import System, SystemMember
    out: Dict[str, Dict[str, Any]] = {}
    if not tags:
        return out
    phys = {}
    for cid, tag in db.query(Ci.id, Ci.source_key).filter(Ci.type == "physical_server", Ci.source_key.in_(tags)):
        phys[cid] = tag
        out[tag] = {"ciId": cid, "hosts": [], "vms": [], "systems": []}
    if not phys:
        return out
    host_tag: Dict[int, str] = {}
    rows =(db.query(Ci, CiLink.to_ci, CiLink.confidence).join(CiLink, CiLink.from_ci == Ci.id)
            .filter(CiLink.relation == "runs_on", CiLink.to_ci.in_(list(phys)), Ci.status == "active").all())
    for h, to, conf in rows:
        a = json.loads(h.attrs or "{}")
        host_tag[h.id] = phys[to]
        out[phys[to]]["hosts"].append({"name": h.name, "vcenterKey": a.get("vcenterKey") or "", "cluster": a.get("cluster"),
                                       "matchedBy": "serial" if conf == "strong" else "hostname"})
    vm_tag: Dict[int, str] = {}
    if host_tag:
        for v, to in (db.query(Ci, CiLink.to_ci).join(CiLink, CiLink.from_ci == Ci.id)
                      .filter(CiLink.relation == "hosted_on", CiLink.to_ci.in_(list(host_tag)), Ci.status == "active")):
            a = json.loads(v.attrs or "{}")
            tag = host_tag[to]
            vm_tag[v.id] = tag
            out[tag]["vms"].append({"ciId": v.id, "name": v.name, "vcenterKey": a.get("vcenterKey") or "", "powerOn": bool(a.get("powerOn")),
                                    "instanceUuid": v.source_key if ":" not in v.source_key else "", "system": None})
    if vm_tag:
        sysmap: Dict[int, Dict[str, Any]] = {}
        for vm_id, s in (db.query(SystemMember.ci_id, System).join(System, System.id == SystemMember.system_id)
                         .filter(SystemMember.ci_id.in_(list(vm_tag)))):
            sysmap[vm_id] = {"id": s.id, "code": s.code, "name": s.name, "criticality": s.criticality, "ownerEmail": s.owner_email}
        for tag, d in out.items():
            seen = {}
            for v in d["vms"]:
                s = sysmap.get(v["ciId"])
                if s:
                    v["system"] = s["code"]
                    seen[s["code"]] = s
            d["systems"] = sorted(seen.values(), key=lambda s: (s["criticality"], s["code"]))
    for d in out.values():
        d["hosts"].sort(key=lambda h: (h["vcenterKey"], h["name"]))
        d["vms"].sort(key=lambda v: (not v["powerOn"], v["name"]))
    return out


def _warranty(db: Session, devs: List[HwDeviceState], today: dt.date, opex_detail: bool) -> Dict[str, Dict[str, Any]]:
    from .. import dc_assets
    from . import warranty as w
    tags = [d.service_tag for d in devs if d.service_tag]
    dell = w.dell_coverage(db, tags)
    opex = w._opex(db, tags)
    crit = w.critical_systems(db, tags)
    out = {}
    for t in tags:
        cov = dc_assets.coverage(opex.get(t) or [], today)
        dl = dell.get(t)
        case = w.classify(dl, cov, crit.get(t), today)
        o = cov.get("item")
        out[t] = {"dellEnd": dl["end"].isoformat() if dl else None, "dellService": dl.get("level") if dl else None,
                  "daysLeft": (dl["end"] - today).days if dl else None,
                  "opexState": cov["state"], "opexEnd": o["end"].isoformat() if o else None,
                  "opexCode": o["code"] if (o and opex_detail) else None, "opexTitle": o["title"] if (o and opex_detail) else None,
                  "case": case, "caseLabel": w.CASES[case][1] if case else None, "caseLevel": w.CASES[case][2] if case else None,
                  "code": w.code(case, t) if case else None}
    return out


# Common Dell messages said in Vietnamese in the reason line; the vendor's own text stays in the subsystem table and the alerts.
OME_TEXT = [(re.compile(pat, re.I), vi) for pat, vi in (
    (r"Power supply (\S+) is not receiving input power\.?", r"nguồn \1 không có điện vào"),
    (r"Fan (\S+) RPM is less than the lower (?:warning|critical) threshold\.?", r"quạt \1 quay dưới ngưỡng"),
    (r"Power supply redundancy is (?:lost|degraded)\.?", "mất dự phòng nguồn"),
)]


def ome_text(detail: str) -> str:
    for pat, vi in OME_TEXT:
        detail = pat.sub(vi, detail)
    return detail


def health(db: Session, only: Optional[tuple] = None, devs: Optional[List[HwDeviceState]] = None) -> Dict[tuple, Dict[str, Any]]:
    """(source_key, device_id) → {serviceTag, level, reasons, disksPredictive, fwBehind, fwChecked, baselineConfigured} of every
    server of the configured OME sources: the one level rule (Phần cứng page, PDF / Excel, rack faces). only=(source, device):
    that server; devs: the caller already read them (same scope)."""
    keys = _keys()

    def scoped(q, M):
        q = q.filter(M.source_key.in_(keys or [""]))
        return q.filter(M.source_key == only[0], M.device_id == only[1]) if only else q
    if devs is None:
        devs = scoped(db.query(HwDeviceState), HwDeviceState).all()
    issues: Dict[tuple, List[tuple]] = defaultdict(list)            # (source, device) → [(level, text)]
    for h in scoped(db.query(HwComponentHealth), HwComponentHealth).filter(HwComponentHealth.status != "ok"):
        issues[(h.source_key, h.device_id)].append((h.status, f"{SUBSYSTEM_TEXT.get(h.subsystem, h.subsystem)}: {ome_text(h.detail) if h.detail else LEVEL_TEXT[h.status].lower()}"))
    for p in scoped(db.query(HwPartState), HwPartState).filter(HwPartState.status.in_(("bad", "crit"))):
        issues[(p.source_key, p.device_id)].append((p.status, f"{PART_KIND.get(p.kind, p.kind)} {p.name.removesuffix(' Status')} lỗi"))
    predictive: Dict[tuple, int] = defaultdict(int)
    for x in scoped(db.query(HwDiskState), HwDiskState).filter(HwDiskState.predictive_failure.is_(True)):
        predictive[(x.source_key, x.device_id)] += 1
    fw_total: Dict[tuple, int] = defaultdict(int)
    fw_behind: Dict[tuple, int] = defaultdict(int)
    for f in scoped(db.query(HwFirmwareState.source_key, HwFirmwareState.device_id, HwFirmwareState.compliance),
                    HwFirmwareState).filter(HwFirmwareState.compliance.isnot(None)):
        fw_total[(f[0], f[1])] += 1
        if f[2] in ("upgrade", "downgrade"):
            fw_behind[(f[0], f[1])] += 1
    baseline = {k: v for k, v in db.query(HwSourceState.source_key, HwSourceState.baseline_configured)
                .filter(HwSourceState.source_key.in_(keys or [""]))}
    out = {}
    for d in devs:
        k = (d.source_key, d.device_id)
        reasons = []
        level = d.status
        for lv, txt in issues.get(k, []):
            level = worst(level, lv) if lv in LEVEL_RANK else level
            reasons.append(txt)
        if predictive.get(k):
            level = "crit"
            reasons.append(f"{predictive[k]} ổ đĩa dự báo hỏng")
        if fw_behind.get(k):
            level = worst(level, "warn")
            reasons.append(f"{fw_behind[k]} firmware lệch baseline")
        if d.status != "ok":      # OME's own rollup last: the parts above name the fault
            reasons.append(d.status_reason and f"OME: {d.status_reason}" or f"Trạng thái OME {LEVEL_TEXT[d.status]}")
        out[k] = {"serviceTag": d.service_tag, "level": level, "reasons": list(dict.fromkeys(reasons)), "disksPredictive": predictive.get(k, 0),
                  "fwBehind": fw_behind.get(k, 0), "fwChecked": fw_total.get(k, 0), "baselineConfigured": baseline.get(d.source_key)}
    return out


ALERT_DAYS = 7                          # OME alerts shown: this window, these levels (Inbox hardware item, rack faces)
ALERT_LEVELS = ("warn", "bad", "crit")


def by_tag(db: Session, now: dt.datetime, devs: List[HwDeviceState]) -> Dict[str, Any]:
    """Rack faces (DX-3): norm service tag → the worst server with it {level, reasons (≤ 3), alerts (ALERT_LEVELS OME alerts of
    the last ALERT_DAYS days), sourceKey, deviceId}; `at` = oldest last read among the configured sources read at least once
    (None: none read yet). devs: OME devices already read by the caller (any source; only the configured ones count)."""
    from ..shared.identity import norm_serial
    from sqlalchemy import func
    keys = _keys()
    hw = health(db, devs=[d for d in devs if d.source_key in keys])
    since = now - dt.timedelta(days=ALERT_DAYS)
    by_dev: Dict[tuple, int] = defaultdict(int)
    by_src_tag: Dict[tuple, int] = defaultdict(int)
    for src, dev, tag, n in (db.query(HwAlert.source_key, HwAlert.device_id, HwAlert.service_tag, func.count())
                             .filter(HwAlert.source_key.in_(keys or [""]), HwAlert.at >= since, HwAlert.severity.in_(ALERT_LEVELS))
                             .group_by(HwAlert.source_key, HwAlert.device_id, HwAlert.service_tag)):
        if dev is not None:
            by_dev[(src, dev)] += n
        elif tag:
            by_src_tag[(src, norm_serial(tag))] += n
    tags: Dict[str, Dict[str, Any]] = {}
    for (src, dev), h in hw.items():
        tag = norm_serial(h["serviceTag"])
        if not tag:
            continue
        row = {"level": h["level"], "reasons": h["reasons"][:3],
               "alerts": by_dev.get((src, dev), 0) + by_src_tag.get((src, tag), 0), "sourceKey": src, "deviceId": dev}
        cur = tags.get(tag)
        if cur is None or LEVEL_RANK[row["level"]] < LEVEL_RANK[cur["level"]]:
            tags[tag] = row
    reads = [a for (a,) in db.query(HwSourceState.captured_at).filter(HwSourceState.source_key.in_(keys or [""])) if a]
    return {"byTag": tags, "at": _iso(min(reads)) if reads else None}


def listing(db: Session, today: dt.date, osc=None, status: Optional[str] = None, model: Optional[str] = None,
            warranty_days: Optional[int] = None, opex_detail: bool = False, only: Optional[tuple] = None) -> Dict[str, Any]:
    """only=(source_key, device_id): that one server (detail page) — the same rules, without reading the fleet."""
    keys = _keys()

    def scoped(q, M):
        q = q.filter(M.source_key.in_(keys or [""]))
        return q.filter(M.source_key == only[0], M.device_id == only[1]) if only else q
    devs = scoped(db.query(HwDeviceState), HwDeviceState).order_by(HwDeviceState.name, HwDeviceState.device_id).all()
    hw = health(db, only, devs)
    tags = sorted({d.service_tag for d in devs if d.service_tag})
    topo = topology(db, tags)
    war = _warranty(db, devs, today, opex_detail)
    resolved = osc.resolve(db) if osc is not None and osc.active else None
    from ..scope import in_vm_scope
    items, models = [], defaultdict(int)
    for d in devs:
        k = (d.source_key, d.device_id)
        t = topo.get(d.service_tag or "") or {"ciId": None, "hosts": [], "vms": [], "systems": []}
        if resolved is not None and not any(in_vm_scope(resolved, {"vcenterKey": v["vcenterKey"], "vm": v["name"],
                                                                    "instanceUuid": v["instanceUuid"]}) for v in t["vms"]):
            continue
        h = hw[k]
        w = war.get(d.service_tag or "") or {}
        models[d.model or "—"] += 1
        items.append({
            "sourceKey": d.source_key, "deviceId": d.device_id, "serviceTag": d.service_tag, "name": d.name, "model": d.model,
            "idracIp": d.idrac_ip, "idracUrl": idrac_url(d.idrac_ip), "powerState": d.power_state,
            "powerText": POWER_TEXT.get(d.power_state, d.power_state), "omeStatus": d.status, "connection": d.connection,
            "lastInventoryAt": _iso(d.last_inventory_at), "level": h["level"], "levelText": LEVEL_TEXT[h["level"]],
            "reasons": h["reasons"], "disksPredictive": h["disksPredictive"],
            "firmware": {"behind": h["fwBehind"], "checked": h["fwChecked"], "baselineConfigured": h["baselineConfigured"]},
            "warranty": w, "ciId": t["ciId"], "hosts": t["hosts"], "systems": t["systems"],
            "vmCount": len(t["vms"]), "vmOn": sum(1 for v in t["vms"] if v["powerOn"])})
    total = len(items)
    if status:
        items = [i for i in items if i["level"] == status]
    if model:
        items = [i for i in items if (i["model"] or "—") == model]
    if warranty_days is not None:
        items = [i for i in items if i["warranty"].get("daysLeft") is not None and i["warranty"]["daysLeft"] <= warranty_days]
    items.sort(key=lambda i: (LEVEL_RANK[i["level"]], i["name"]))
    by_level = {lv: sum(1 for i in items if i["level"] == lv) for lv in ("crit", "bad", "warn", "ok")}
    summary = {"servers": len(items), "inScope": total, "byLevel": by_level,
               "disksPredictive": sum(i["disksPredictive"] for i in items),
               "firmwareBehind": sum(1 for i in items if i["firmware"]["behind"]),
               "warrantyExpired": sum(1 for i in items if (i["warranty"].get("daysLeft") is not None and i["warranty"]["daysLeft"] < 0)),
               "warrantyExpiring90": sum(1 for i in items if i["warranty"].get("daysLeft") is not None and 0 <= i["warranty"]["daysLeft"] <= 90),
               "noOpex": sum(1 for i in items if i["warranty"].get("case") == "no_opex"),
               "noWarrantyData": sum(1 for i in items if i["warranty"].get("dellEnd") is None),
               "vmsOn": sum(i["vmOn"] for i in items)}
    st = db.query(HwSourceState).filter(HwSourceState.source_key.in_(keys or [""])).all()
    sources = [{"key": s.source_key, "name": s.name, "devices": s.device_count, "capturedAt": _iso(s.captured_at),
                "inventoryAt": _iso(s.inventory_at), "warrantyAt": _iso(s.warranty_at), "baselineConfigured": s.baseline_configured,
                "lastError": s.last_error, "lastErrorAt": _iso(s.last_error_at), "lastWarning": s.last_warning} for s in st]
    from ..config import get_settings
    have = {s.source_key for s in st}
    sources += [{"key": c.key, "name": c.name or c.key, "devices": None, "capturedAt": None, "never": True}
                for c in get_settings().hardware() if c.key not in have]
    return {"configured": bool(keys), "sources": sources, "summary": summary, "models": sorted(models), "opexDetail": opex_detail,
            "filters": {"status": status, "model": model, "warrantyDays": warranty_days}, "items": items}


def detail(db: Session, source_key: str, device_id: int, today: dt.date, opex_detail: bool) -> Dict[str, Any]:
    if source_key not in _keys():
        raise HTTPException(404, "Không có máy chủ này.")
    d = db.query(HwDeviceState).filter_by(source_key=source_key, device_id=device_id).first()
    if d is None:
        raise HTTPException(404, "Không có máy chủ này.")
    base = next(iter(listing(db, today, opex_detail=opex_detail, only=(source_key, device_id))["items"]), None)
    k = {"source_key": source_key, "device_id": device_id}
    inv = db.query(HwDeviceInventory).filter_by(**k).first()
    t = topology(db, [d.service_tag] if d.service_tag else []).get(d.service_tag or "") or {"vms": []}
    subs = [{"subsystem": h.subsystem, "subsystemText": SUBSYSTEM_TEXT.get(h.subsystem, h.subsystem), "status": h.status, "levelText": LEVEL_TEXT[h.status], "detail": h.detail}
            for h in db.query(HwComponentHealth).filter_by(**k).order_by(HwComponentHealth.subsystem)]
    disks = [{"slot": x.slot, "model": x.model, "serial": x.serial, "media": x.media, "sizeGB": x.size_gb, "status": x.status,
              "levelText": LEVEL_TEXT[x.status], "predictiveFailure": x.predictive_failure}
             for x in db.query(HwDiskState).filter_by(**k).order_by(HwDiskState.slot)]
    parts = [{"kind": p.kind, "kindText": PART_KIND.get(p.kind, p.kind), "name": p.name, "model": p.model, "serial": p.serial,
              "detail": p.detail, "status": p.status, "levelText": LEVEL_TEXT[p.status]}
             for p in db.query(HwPartState).filter_by(**k).order_by(HwPartState.kind, HwPartState.name)]
    fw = [{"component": f.component, "version": f.version, "baselineVersion": f.baseline_version, "compliance": f.compliance,
           "complianceText": COMPLIANCE_TEXT.get(f.compliance) if f.compliance else "Không có baseline"}
          for f in db.query(HwFirmwareState).filter_by(**k).order_by(HwFirmwareState.component)]
    warr = [{"serviceLevel": w.service_level, "start": _iso(w.start_date), "end": _iso(w.end_date)}
            for w in db.query(HwWarranty).filter_by(source_key=source_key, service_tag=d.service_tag or "")
            .order_by(HwWarranty.end_date.desc())]
    alerts = [{"at": _iso(a.at), "severity": a.severity, "category": a.category, "messageId": a.message_id, "message": a.message,
               "status": a.status}
              for a in db.query(HwAlert).filter(HwAlert.source_key == source_key,
                                               (HwAlert.device_id == device_id) | (HwAlert.service_tag == d.service_tag))
              .order_by(HwAlert.at.desc()).limit(20)]
    st = db.query(HwSourceState).filter_by(source_key=source_key).first()
    return {**(base or {}), "os": inv.os_name if inv else None, "osHostname": inv.os_hostname if inv else None,
            "macs": json.loads(inv.macs) if inv and inv.macs else [], "subsystems": subs, "disks": disks, "parts": parts,
            "firmwareRows": fw, "warranties": warr, "alerts": alerts,
            "vms": vm_ip.attach(db, [{k2: v[k2] for k2 in ("name", "vcenterKey", "powerOn", "system")} for v in t["vms"][:MAX_VMS]],
                               vm_key="name"),
            "vmsTruncated": len(t["vms"]) > MAX_VMS,
            "source": {"key": source_key, "name": st.name if st else source_key, "capturedAt": _iso(st.captured_at) if st else None,
                       "inventoryAt": _iso(st.inventory_at) if st else None, "baselineConfigured": st.baseline_configured if st else None}}


def card_block(db: Session, service_tag: str, today: dt.date, opex_detail: bool, brief: bool = False) -> Optional[Dict[str, Any]]:
    """OME part of the physical server card (G1c): None when no configured OME source reports this tag."""
    d = (db.query(HwDeviceState).filter(HwDeviceState.source_key.in_(_keys() or [""]), HwDeviceState.service_tag == service_tag)
         .order_by(HwDeviceState.source_key).first())
    if d is None:
        return None
    if brief:                           # level + reasons only (VM card, DC device profile): the listing rules, not the detail page
        h = health(db, (d.source_key, d.device_id), [d]).get((d.source_key, d.device_id))
        return {"sourceKey": d.source_key, "deviceId": d.device_id, "name": d.name, "model": d.model,
                "level": h["level"] if h else None, "reasons": h["reasons"] if h else []}
    full = detail(db, d.source_key, d.device_id, today, opex_detail)
    keep = ("sourceKey", "deviceId", "name", "model", "idracIp", "idracUrl", "powerText", "level", "levelText", "reasons",
            "disksPredictive", "firmware", "warranty", "lastInventoryAt", "os", "osHostname", "subsystems")
    return {k: full.get(k) for k in keep}


def firmware_rows(db: Session, keys: List[tuple]) -> List[Dict[str, Any]]:
    """Every firmware row of the given servers (Excel sheet "Firmware"), one query."""
    want = set(keys)
    if not want:
        return []
    names = {(d.source_key, d.device_id): (d.name, d.service_tag) for d in db.query(HwDeviceState)
             .filter(HwDeviceState.source_key.in_({k[0] for k in want}))}
    out = []
    for f in (db.query(HwFirmwareState).filter(HwFirmwareState.source_key.in_({k[0] for k in want}))
              .order_by(HwFirmwareState.source_key, HwFirmwareState.device_id, HwFirmwareState.component)):
        k = (f.source_key, f.device_id)
        if k not in want:
            continue
        name, tag = names.get(k, (str(f.device_id), None))
        out.append({"server": name, "serviceTag": tag, "component": f.component, "version": f.version,
                    "baselineVersion": f.baseline_version,
                    "complianceText": COMPLIANCE_TEXT.get(f.compliance) if f.compliance else "Không có baseline"})
    return out
