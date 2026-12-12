"""Rack & điện: one source of numbers for the page, the PDF and the Excel (N5-3). Reads dc_rack + the placed
dc_assets (declared power) and, per server (serial_key), the peak power read through OME (hw_power_state) and the PSU rating (hw_part_state)."""
import datetime as dt
import re
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..hardware.models import HwDeviceState, HwPartState, HwPowerState
from ..models import DcAsset
from ..shared.identity import norm_serial
from . import calc
from .models import DcRack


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


def delete_rack(db: Session, r: DcRack) -> None:
    # do not rely on ON DELETE SET NULL (SQLite): devices lose their position, keep the declared power
    db.query(DcAsset).filter(DcAsset.rack_id == r.id).update(
        {"rack_id": None, "u_start": None, "u_height": None}, synchronize_session=False)
    db.delete(r)


def place(db: Session, a: DcAsset, d: Dict[str, Any], username: str) -> List[str]:
    """Set or clear the position of one device; returns warnings (overlap is allowed so the admin can fix it step by step)."""
    power = _int(d.get("powerW"), "Công suất khai (W)", 0, 100000, required=False)
    if d.get("rackId") in (None, ""):
        a.rack_id = a.u_start = a.u_height = None
        a.power_w, a.updated_by = power, username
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
                warnings.append(f"Chồng U với {o.device_id} (U{o.u_start}–{o.u_start + o.u_height - 1}).")
    a.rack_id, a.u_start, a.u_height, a.power_w, a.updated_by = rack.id, s, h, power, username
    return warnings


def _rated(detail: Optional[str]) -> Optional[int]:
    # shortcut: parses "1400 W", the text hardware/ome.py writes itself; anything else is None, upgrade by storing a number column
    m = re.match(r"\s*(\d+(?:[.,]\d+)?)\s*W\b", detail or "")
    return int(float(m.group(1).replace(",", "."))) if m else None


def _ome(db: Session) -> Dict[str, Any]:
    """OME devices + per normalised service tag: newest peak power (iDRAC via OME) and biggest PSU rating, each read once."""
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
        if pw and pw.max_w is not None and pw.measured_at and (not cur.get("measuredAt") or pw.measured_at > cur["measuredAt"]):
            cur["measuredW"], cur["measuredAt"] = pw.max_w, pw.measured_at
    return {"devices": devs, "byTag": by_tag}


def report(db: Session, now: dt.datetime, rack_id: Optional[int] = None) -> Dict[str, Any]:
    ome = _ome(db)
    racks_q = db.query(DcRack).order_by(DcRack.name)
    if rack_id is not None:
        racks_q = racks_q.filter(DcRack.id == rack_id)
    racks = [{"id": r.id, "name": r.name, "location": r.location, "uCount": r.u_count, "powerKw": r.power_kw,
              "warnPct": r.warn_pct, "notes": r.notes} for r in racks_q]
    placed = []
    for a in db.query(DcAsset).filter(DcAsset.rack_id.in_([r["id"] for r in racks] or [-1])):
        placed.append({"id": a.id, "name": a.device_id or a.asset_tag or a.serial or f"#{a.id}", "rackId": a.rack_id,
                       "uStart": a.u_start, "uHeight": a.u_height, "qty": a.qty or 1, "removed": bool(a.removed),
                       "category": a.category, "brand": a.brand, "model": a.model, "serial": a.serial,
                       "assetTag": a.asset_tag, "declaredW": a.power_w, **ome["byTag"].get(a.serial_key or "", {})})
    keys = {k for (k,) in db.query(DcAsset.serial_key).filter(DcAsset.serial_key.isnot(None)) if k}
    unplaced = dict(db.query(DcAsset.category, func.count()).filter(DcAsset.rack_id.is_(None), DcAsset.removed.is_(False))
                    .group_by(DcAsset.category).all())
    missing = [{"sourceKey": d.source_key, "deviceId": d.device_id, "name": d.name, "serviceTag": d.service_tag,
                "model": d.model, "idracIp": d.idrac_ip}
               for d in ome["devices"] if norm_serial(d.service_tag) not in keys]
    return {"racks": calc.analyze(racks, placed, now), "omeMissing": missing, "unplaced": unplaced,
            "generatedAt": now.isoformat(timespec="seconds")}


def fit(db: Session, now: dt.datetime, u: int, w: int) -> Dict[str, Any]:
    return {"u": u, "w": w, **calc.fit(report(db, now)["racks"], u, w)}


def seed_demo(db: Session) -> None:
    """DEMO only, while no rack exists: R01 healthy (OME servers), R02 power >= 90 %, R03 overlapping devices."""
    if db.query(DcRack.id).first():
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
