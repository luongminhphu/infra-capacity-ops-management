"""Rack & điện: one source of numbers for the page, the PDF and the Excel (N5-3). Reads dc_rack + the placed
dc_assets (declared power) and, per server (serial_key), the peak power read through OME (hw_power_state) and the PSU rating (hw_part_state)."""
import datetime as dt
import re
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..hardware.models import HwDeviceState, HwPartState, HwPowerState
from ..models import DcAsset
from ..shared.identity import is_junk_serial, norm_serial
from ..shared.levels import worst
from . import calc, text
from .models import DcRack


def _name(a: DcAsset) -> str:
    return a.device_id or a.asset_tag or a.serial or f"#{a.id}"


class RackError(ValueError):
    """Invalid input (the router answers 422)."""


def _int(v: Any, label: str, lo: int, hi: int, required: bool = True) -> Optional[int]:
    if v in (None, ""):
        if required:
            raise RackError(f"Thiếu {label}.")
        return None
    try:
        n = int(v)
    except (TypeError, ValueError):
        raise RackError(f"{label} phải là số nguyên.")
    if not lo <= n <= hi:
        raise RackError(f"{label} phải trong khoảng {lo}–{hi}.")
    return n


def save_rack(db: Session, r: Optional[DcRack], d: Dict[str, Any], username: str) -> DcRack:
    if r is not None:                                  # PUT: a missing key keeps the stored value
        d = {"name": r.name, "location": r.location, "uCount": r.u_count, "powerKw": r.power_kw, "warnPct": r.warn_pct,
             "notes": r.notes, **d}
    name = str(d.get("name") or "").strip()[:64]
    if not name:
        raise RackError("Thiếu tên rack.")
    if db.query(DcRack.id).filter(DcRack.name == name, DcRack.id != (r.id if r else -1)).first():
        raise RackError("Đã có rack cùng tên.")
    kw = d.get("powerKw")
    if kw in (None, ""):
        kw = None
    else:
        try:
            kw = float(kw)
        except (TypeError, ValueError):
            raise RackError("Công suất dùng được (kW) phải là số.")
        if not 0 < kw <= 1000:
            raise RackError("Công suất dùng được (kW) phải trong khoảng 0–1000.")
    vals = dict(name=name, location=str(d.get("location") or "").strip()[:128] or None,
                u_count=_int(d.get("uCount", 42), "Số U", 1, 60), power_kw=kw,
                warn_pct=_int(d.get("warnPct", 80), "Ngưỡng theo dõi (%)", 50, 95),
                notes=str(d.get("notes") or "").strip()[:500] or None, updated_by=username)
    if r is None:
        r = DcRack(**vals)
        db.add(r)
    else:
        for k, v in vals.items():
            setattr(r, k, v)
    return r


def overflow_warnings(db: Session, r: DcRack) -> List[str]:
    """Devices whose last U is past the rack's U count (after lowering it): saved anyway, the admin fixes them."""
    return [f"{_name(a)} vượt rack {r.name} ({r.u_count} U): U cuối là {a.u_start + max(a.u_height, 1) - 1}."
            for a in db.query(DcAsset).filter(DcAsset.rack_id == r.id, DcAsset.removed.is_(False), DcAsset.u_start.isnot(None),
                                              DcAsset.u_height.isnot(None))
            if a.u_start + max(a.u_height, 1) - 1 > r.u_count]


def delete_rack(db: Session, r: DcRack) -> None:
    # do not rely on ON DELETE SET NULL (SQLite): devices lose their position, keep the declared power
    db.query(DcAsset).filter(DcAsset.rack_id == r.id).update(
        {"rack_id": None, "u_start": None, "u_height": None}, synchronize_session=False)
    db.delete(r)


def place(db: Session, a: DcAsset, d: Dict[str, Any], username: str) -> List[str]:
    """Set or clear the position of one device; returns warnings (overlap is allowed so the admin can fix it step by step)."""
    has_power = "powerW" in d                    # a body without the key keeps the declared power; null clears it
    power = _int(d.get("powerW"), "Công suất khai (W)", 0, 100000, required=False)
    if d.get("rackId") in (None, ""):
        a.rack_id = a.u_start = a.u_height = None
        a.updated_by = username
        if has_power:
            a.power_w = power
        return []
    rack = db.get(DcRack, _int(d.get("rackId"), "Rack", 1, 2**31 - 1))
    if rack is None:
        raise RackError("Không có rack này.")
    if (a.qty or 1) != 1:
        raise RackError("Thiết bị có số lượng > 1: tách thành từng dòng trước khi đặt vào rack.")
    h = _int(d.get("uHeight"), "Chiều cao (U)", 0, 20)
    s = _int(d.get("uStart"), "U bắt đầu", 1, rack.u_count)
    end = s + max(h, 1) - 1
    if end > rack.u_count:
        raise RackError(f"Thiết bị vượt rack {rack.name} ({rack.u_count} U): U cuối là {end}.")
    warnings = []
    if h:
        for o in db.query(DcAsset).filter(DcAsset.rack_id == rack.id, DcAsset.id != a.id, DcAsset.removed.is_(False),
                                          DcAsset.u_height > 0, DcAsset.qty == 1):
            if o.u_start is not None and o.u_start <= end and o.u_start + o.u_height - 1 >= s:
                warnings.append(f"Chồng U với {_name(o)} (U{o.u_start}–{o.u_start + o.u_height - 1}).")
    a.rack_id, a.u_start, a.u_height, a.updated_by = rack.id, s, h, username
    if has_power:
        a.power_w = power
    return warnings


def _rated(detail: Optional[str]) -> Optional[int]:
    # shortcut: parses "1400 W", the text hardware/ome.py writes itself; anything else is None, upgrade by storing a number column
    m = re.match(r"\s*(\d+(?:[.,]\d+)?)\s*W\b", detail or "")
    return int(float(m.group(1).replace(",", "."))) if m else None


def _ome(db: Session) -> Dict[str, Any]:
    """OME devices + per normalised service tag: newest power read through iDRAC (current / avg / peak / window start) and
    biggest PSU rating, each read once."""
    devs = db.query(HwDeviceState).all()
    rated: Dict[Any, int] = {}
    for p in db.query(HwPartState).filter(HwPartState.kind == "psu"):
        w = _rated(p.detail)
        if w:
            rated[(p.source_key, p.device_id)] = max(rated.get((p.source_key, p.device_id), 0), w)
    power = {(p.source_key, p.device_id): p for p in db.query(HwPowerState)}
    by_tag: Dict[str, Dict[str, Any]] = {}
    for d in devs:
        tag = norm_serial(d.service_tag)
        if not tag:
            continue
        pw, cur = power.get((d.source_key, d.device_id)), by_tag.setdefault(tag, {})
        cur["ratedW"] = max(cur.get("ratedW") or 0, rated.get((d.source_key, d.device_id)) or 0) or None
        if pw and pw.measured_at and (not cur.get("measuredAt") or pw.measured_at > cur["measuredAt"]):
            cur.update(currentW=pw.current_w, avgW=pw.avg_w, peakW=pw.max_w, sinceAt=pw.since_at, measuredAt=pw.measured_at)
    return {"devices": devs, "byTag": by_tag}


def report(db: Session, now: dt.datetime) -> Dict[str, Any]:
    ome = _ome(db)
    racks = [{"id": r.id, "name": r.name, "location": r.location, "uCount": r.u_count, "powerKw": r.power_kw,
              "warnPct": r.warn_pct, "notes": r.notes} for r in db.query(DcRack).order_by(DcRack.name)]
    placed, measured_on = [], {}                  # one server = one measurement: only the first row of a serial_key gets it
    for a in db.query(DcAsset).filter(DcAsset.rack_id.isnot(None)).order_by(DcAsset.id):
        name = _name(a)
        key = a.serial_key or ""
        row = {"id": a.id, "name": name, "rackId": a.rack_id,
               "uStart": a.u_start, "uHeight": a.u_height, "qty": a.qty or 1, "removed": bool(a.removed),
               "category": a.category, "brand": a.brand, "model": a.model, "serial": a.serial,
               "assetTag": a.asset_tag, "declaredW": a.power_w}
        ome_row = ome["byTag"].get(key, {})
        if key and not a.removed and (a.qty or 1) == 1:
            if key in measured_on:
                row["note"] = f"trùng serial — số đo đã tính ở {measured_on[key]}"
                ome_row = {"ratedW": ome_row.get("ratedW")}
            else:
                measured_on[key] = name
        placed.append({**row, **ome_row})
    keys, gone = set(), {}                        # serial_key of listed devices / of decommissioned ones (first id)
    for k, i, removed in db.query(DcAsset.serial_key, DcAsset.id, DcAsset.removed).filter(DcAsset.serial_key.isnot(None)).order_by(DcAsset.id):
        if k and removed:
            gone.setdefault(k, i)
        elif k:
            keys.add(k)
    unplaced = dict(db.query(DcAsset.category, func.count()).filter(DcAsset.rack_id.is_(None), DcAsset.removed.is_(False))
                    .group_by(DcAsset.category).all())
    todo = [d for d in ome["devices"] if norm_serial(d.service_tag) not in keys]
    missing = [{"sourceKey": d.source_key, "deviceId": d.device_id, "name": d.name, "serviceTag": d.service_tag,
                "model": d.model, "idracIp": d.idrac_ip, "removedAssetId": gone.get(norm_serial(d.service_tag))}
               for d in todo if not is_junk_serial(d.service_tag)]
    out = {"racks": calc.analyze(racks, placed, now), "omeMissing": missing, "omeNoTag": len(todo) - len(missing),
           "unplaced": unplaced, "generatedAt": now.isoformat(timespec="seconds")}
    return {**out, "kpis": text.kpis(out), "worst": worst("ok", *(r["level"] for r in out["racks"]))}


def fit(db: Session, now: dt.datetime, u: int, w: int) -> Dict[str, Any]:
    return {"u": u, "w": w, **calc.fit(report(db, now)["racks"], u, w)}


def seed_demo(db: Session) -> None:
    """DEMO only (the caller checks every vCenter is demo): R01 healthy (OME servers), R02 power >= 90 %, R03 overlapping
    devices. Skipped when a rack exists, when demo devices were seeded before (admin deleted the racks) and when real
    devices are listed."""
    demo = DcAsset.asset_key.like("demo:%")
    if db.query(DcRack.id).first() or db.query(DcAsset.id).filter(demo).first() or db.query(DcAsset.id).filter(~demo).first():
        return
    from ..config import get_settings
    if any(c.demo for c in get_settings().hardware()) and not db.query(HwDeviceState.id).first():
        return                                    # wait for the first demo OME sync so R01 can use its servers
    r1, r2, r3 = (DcRack(name=n, location="Phòng máy DEMO", u_count=42, power_kw=kw, warn_pct=80, updated_by="demo")
                  for n, kw in (("DEMO-R01", 8.0), ("DEMO-R02", 6.0), ("DEMO-R03", None)))
    db.add_all([r1, r2, r3])
    db.flush()
    spec = []                                     # (rack, device, serial, u_start, u_height, declared W)
    ome = db.query(HwDeviceState).order_by(HwDeviceState.device_id).limit(4).all()
    for i, d in enumerate(ome):
        spec.append((r1, d.name, d.service_tag, 1 + 2 * i, 2, 450))
    spec += [(r1, "demo-sw-core", "DEMOSW01", 40, 1, 300), (r1, "demo-pdu-a", "DEMOPDU1", 41, 0, 0)]
    spec += [(r2, f"demo-gpu-{i}", f"DEMOGPU{i}", 1 + 4 * i, 4, 1150) for i in range(5)]
    spec += [(r3, "demo-app-a", "DEMOAPPA", 10, 2, 400), (r3, "demo-app-b", "DEMOAPPB", 11, 2, 400)]
    for rack, name, serial, s, h, w in spec:
        db.add(DcAsset(asset_key=f"demo:{rack.name}:{name}", category="network" if "sw" in name else "server", device_id=name,
                       brand="DEMO", serial=serial, serial_key=norm_serial(serial), qty=1, removed=False, rack_id=rack.id,
                       u_start=s, u_height=h, power_w=w, updated_by="demo"))
