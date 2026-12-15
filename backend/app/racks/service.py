"""Rack & điện: one source of numbers for the page, the PDF and the Excel (N5-3). Reads dc_rack + the placed
dc_assets (declared power) and, per server (serial_key), the peak power read through OME (hw_power_state) and the PSU rating (hw_part_state)."""
import datetime as dt
import re
from collections import Counter
from typing import Any, Dict, List, Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..hardware.models import HwDeviceState, HwPartState, HwPowerState
from ..models import DcAsset
from ..shared.identity import is_junk_serial, norm_serial
from ..shared.levels import worst
from . import calc, text
from .models import DcCage, DcRack, DcRackItem, DcSite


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


_SITE_CODE = re.compile(r"[A-Z0-9_-]{1,16}")
_ID = (1, 2**31 - 1)


def save_site(db: Session, s: Optional[DcSite], d: Dict[str, Any], username: str) -> DcSite:
    if s is not None:
        d = {"code": s.code, "name": s.name, "notes": s.notes, **d}
    code = str(d.get("code") or "").strip().upper()
    if not code:
        raise RackError("Thiếu mã site.")
    if not _SITE_CODE.fullmatch(code):
        raise RackError("Mã site chỉ gồm chữ, số, - và _ (tối đa 16 ký tự).")
    name = str(d.get("name") or "").strip()[:128]
    if not name:
        raise RackError("Thiếu tên site.")
    if db.query(DcSite.id).filter(DcSite.code == code, DcSite.id != (s.id if s else -1)).first():
        raise RackError("Đã có site cùng mã.")
    vals = dict(code=code, name=name, notes=str(d.get("notes") or "").strip()[:500] or None, updated_by=username)
    if s is None:
        s = DcSite(**vals)
        db.add(s)
    else:
        for k, v in vals.items():
            setattr(s, k, v)
    return s


def delete_site(db: Session, s: DcSite) -> None:
    n = db.query(func.count(DcCage.id)).filter(DcCage.site_id == s.id).scalar()
    m = db.query(func.count(DcRack.id)).filter(DcRack.site_id == s.id).scalar()
    if n or m:
        raise RackError(f"Site còn {n} khu vực / {m} tủ — chuyển trước khi xoá.")
    db.delete(s)


def parse_site(db: Session, raw: Optional[str]) -> Any:
    """Query value of ?site= : None (all) | "none" (not assigned) | id of an existing site."""
    raw = (raw or "").strip()
    if not raw:
        return None
    if raw == "none":
        return "none"
    return _site(db, raw).id


def _site(db: Session, v: Any) -> DcSite:
    s = db.get(DcSite, _int(v, "Site", *_ID))
    if s is None:
        raise RackError("Không có site này.")
    return s


def _in_site(col, site: Optional[int]):
    return col == site if site is not None else col.is_(None)


def save_cage(db: Session, c: Optional[DcCage], d: Dict[str, Any], username: str) -> DcCage:
    if c is not None:                                  # PUT: a missing key keeps the stored value
        d = {"name": c.name, "siteId": c.site_id, "room": c.room, "rows": c.rows, "cols": c.cols, "notes": c.notes, **d}
    name = str(d.get("name") or "").strip()[:64]
    if not name:
        raise RackError("Thiếu tên khu vực.")
    site = _site(db, d.get("siteId"))
    if db.query(DcCage.id).filter(DcCage.site_id == site.id, DcCage.name == name, DcCage.id != (c.id if c else -1)).first():
        raise RackError("Đã có khu vực cùng tên trong site này.")
    rows, cols = _int(d.get("rows", 1), "Số hàng", 1, 20), _int(d.get("cols", 1), "Số cột", 1, 30)
    if c is not None:
        out = db.query(DcRack).filter(DcRack.cage_id == c.id, or_(DcRack.grid_row > rows, DcRack.grid_col > cols)) \
            .order_by(DcRack.grid_row, DcRack.grid_col).all()
        if out:
            more = ", …" if len(out) > 5 else ""
            raise RackError("Còn tủ ngoài lưới mới: " + ", ".join(f"{r.name} (Hàng {r.grid_row} · Cột {r.grid_col})" for r in out[:5])
                            + f"{more} — chuyển hoặc bỏ các tủ này trước.")
        if site.id != c.site_id:                       # racks follow their cage; a name clash in the new site is an error
            names = [n for (n,) in db.query(DcRack.name).filter(DcRack.cage_id == c.id)]
            if names and db.query(DcRack.id).filter(DcRack.site_id == site.id, DcRack.name.in_(names)).first():
                raise RackError("Site mới đã có tủ trùng tên với tủ trong khu vực này.")
            db.query(DcRack).filter(DcRack.cage_id == c.id).update({"site_id": site.id}, synchronize_session=False)
    vals = dict(site_id=site.id, name=name, room=str(d.get("room") or "").strip()[:64] or None, rows=rows, cols=cols,
                notes=str(d.get("notes") or "").strip()[:500] or None, updated_by=username)
    if c is None:
        c = DcCage(**vals)
        db.add(c)
    else:
        for k, v in vals.items():
            setattr(c, k, v)
    return c


def delete_cage(db: Session, c: DcCage) -> None:
    # do not rely on ON DELETE SET NULL (SQLite): racks leave the grid but keep their site
    db.query(DcRack).filter(DcRack.cage_id == c.id).update(
        {"cage_id": None, "grid_row": None, "grid_col": None}, synchronize_session=False)
    db.delete(c)


def _slot(db: Session, r: Optional[DcRack], d: Dict[str, Any]) -> tuple:
    """(cage, row, col) named by the merged body, all None = not in a grid; a taken cell is an error."""
    if d.get("cageId") in (None, ""):
        return None, None, None
    cage = db.get(DcCage, _int(d.get("cageId"), "Khu vực", *_ID))
    if cage is None:
        raise RackError("Không có khu vực này.")
    row, col = _int(d.get("gridRow"), "Hàng", 1, cage.rows), _int(d.get("gridCol"), "Cột", 1, cage.cols)
    other = db.query(DcRack).filter(DcRack.cage_id == cage.id, DcRack.grid_row == row, DcRack.grid_col == col,
                                    DcRack.id != (r.id if r else -1)).first()
    if other:
        raise RackError(f"Ô Hàng {row} · Cột {col} của {cage.name} đã có tủ {other.name} — bỏ tủ đó ra khỏi ô trước.")
    return cage, row, col


def _rack_site(db: Session, raw: Dict[str, Any], d: Dict[str, Any], cage: Optional[DcCage]) -> Optional[int]:
    """The only place that decides rack.site_id: the cage's site when in a cage, else the merged body's siteId."""
    if cage is not None:
        sent = raw.get("siteId")
        if "siteId" in raw and (sent in (None, "") or _int(sent, "Site", *_ID) != cage.site_id):
            code = db.get(DcSite, cage.site_id).code
            raise RackError(f"Tủ đang trong khu vực {cage.name} của site {code} — bỏ khỏi ô trước khi đổi site.")
        return cage.site_id
    if d.get("siteId") in (None, ""):
        return None
    return _site(db, d["siteId"]).id


def save_rack(db: Session, r: Optional[DcRack], d: Dict[str, Any], username: str) -> DcRack:
    raw = d
    if r is not None:                                  # PUT: a missing key keeps the stored value
        d = {"name": r.name, "location": r.location, "uCount": r.u_count, "powerKw": r.power_kw, "warnPct": r.warn_pct,
             "notes": r.notes, "cageId": r.cage_id, "gridRow": r.grid_row, "gridCol": r.grid_col, "siteId": r.site_id, **d}
    name = str(d.get("name") or "").strip()[:64]
    if not name:
        raise RackError("Thiếu tên rack.")
    cage, row, col = _slot(db, r, d)
    site = _rack_site(db, raw, d, cage)
    if db.query(DcRack.id).filter(DcRack.name == name, _in_site(DcRack.site_id, site), DcRack.id != (r.id if r else -1)).first():
        raise RackError("Đã có rack cùng tên trong site này.")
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
                notes=str(d.get("notes") or "").strip()[:500] or None, updated_by=username, site_id=site,
                cage_id=cage and cage.id, grid_row=row, grid_col=col)
    if r is None:
        r = DcRack(**vals)
        db.add(r)
    else:
        for k, v in vals.items():
            setattr(r, k, v)
    return r


def _item_name(i: DcRackItem) -> str:
    return i.label or text.KIND_TEXT.get(i.kind, i.kind)


def overflow_warnings(db: Session, r: DcRack) -> List[str]:
    """Devices and passive items whose last U is past the rack's U count (after lowering it): saved anyway, the admin fixes them."""
    rows = [(_name(a), a.u_start, a.u_height) for a in db.query(DcAsset).filter(
        DcAsset.rack_id == r.id, DcAsset.removed.is_(False), DcAsset.u_start.isnot(None), DcAsset.u_height.isnot(None))]
    rows += [(_item_name(i), i.u_start, i.u_height) for i in db.query(DcRackItem).filter(DcRackItem.rack_id == r.id)]
    return [f"{n} vượt rack {r.name} ({r.u_count} U): U cuối là {s + max(h, 1) - 1}." for n, s, h in rows if s + max(h, 1) - 1 > r.u_count]


def delete_rack(db: Session, r: DcRack) -> None:
    # do not rely on ON DELETE SET NULL (SQLite): devices lose their position, keep the declared power
    db.query(DcAsset).filter(DcAsset.rack_id == r.id).update(
        {"rack_id": None, "u_start": None, "u_height": None, "face": None}, synchronize_session=False)
    db.query(DcRackItem).filter(DcRackItem.rack_id == r.id).delete(synchronize_session=False)   # SQLite: no FK cascade
    db.delete(r)


def _face(v: Any, default: str = "full") -> str:
    """Body value -> face; empty = `default`."""
    if v in (None, ""):
        return default
    if v not in text.FACES:
        raise RackError("Mặt gắn phải là trước, sau hoặc cả thân.")
    return v


def _overlap_warnings(db: Session, rack: DcRack, s: int, h: int, face: str, skip_uid: str) -> List[str]:
    """Clashes of U s..s+h-1 on `face` with devices and passive items of the rack (front + rear never clash; blanks count)."""
    if not h:
        return []
    end, out = s + h - 1, []
    others = [(f"a{o.id}", _name(o), o.u_start, o.u_height, o.face) for o in db.query(DcAsset).filter(
        DcAsset.rack_id == rack.id, DcAsset.removed.is_(False), DcAsset.u_height > 0, DcAsset.qty == 1)]
    others += [(f"i{i.id}", _item_name(i), i.u_start, i.u_height, i.face) for i in db.query(DcRackItem).filter(
        DcRackItem.rack_id == rack.id, DcRackItem.u_height > 0)]
    for uid, name, os_, oh, of in others:
        if uid != skip_uid and os_ is not None and os_ <= end and os_ + oh - 1 >= s and calc.faces_clash(face, of):
            out.append(f"Chồng U với {name} (U{os_}–{os_ + oh - 1}).")
    return out


def save_item(db: Session, i: Optional[DcRackItem], rack: Optional[DcRack], d: Dict[str, Any], username: str):
    """Create (rack given) or update (rack None = the item's own) a passive item; returns (item, warnings)."""
    if i is not None:                                  # PUT: a missing key keeps the stored value
        d = {"kind": i.kind, "label": i.label, "uStart": i.u_start, "uHeight": i.u_height, "face": i.face, "notes": i.notes, **d}
        rack = db.get(DcRack, i.rack_id)
    kind = d.get("kind")
    if not isinstance(kind, str) or kind not in text.KIND_TEXT:
        raise RackError("Loại thiết bị thụ động không hợp lệ.")
    face = _face(d.get("face"), text.DEFAULT_FACE[kind])
    h = _int(d.get("uHeight", 1), "Chiều cao (U)", 0, 10)
    s = _int(d.get("uStart"), "U bắt đầu", 1, rack.u_count)
    end = s + max(h, 1) - 1
    if end > rack.u_count:
        raise RackError(f"Thiết bị vượt rack {rack.name} ({rack.u_count} U): U cuối là {end}.")
    vals = dict(kind=kind, label=str(d.get("label") or "").strip()[:64] or None, u_start=s, u_height=h, face=face,
                notes=str(d.get("notes") or "").strip()[:500] or None, updated_by=username)
    if i is None:
        i = DcRackItem(rack_id=rack.id, **vals)
        db.add(i)
    else:
        for k, v in vals.items():
            setattr(i, k, v)
    db.flush()
    return i, _overlap_warnings(db, rack, s, h, face, f"i{i.id}")


def delete_item(db: Session, i: DcRackItem) -> None:
    db.delete(i)


def place(db: Session, a: DcAsset, d: Dict[str, Any], username: str) -> List[str]:
    """Set or clear the position of one device; returns warnings (overlap is allowed so the admin can fix it step by step)."""
    has_power = "powerW" in d                    # a body without the key keeps the declared power; null clears it
    power = _int(d.get("powerW"), "Công suất khai (W)", 0, 100000, required=False)
    if d.get("rackId") in (None, ""):
        a.rack_id = a.u_start = a.u_height = a.face = None
        a.updated_by = username
        if has_power:
            a.power_w = power
        return []
    rack = db.get(DcRack, _int(d.get("rackId"), "Rack", 1, 2**31 - 1))
    if rack is None:
        raise RackError("Không có rack này.")
    if (a.qty or 1) != 1:
        raise RackError("Thiết bị có số lượng > 1: tách thành từng dòng trước khi đặt vào rack.")
    face = _face(d["face"]) if "face" in d else (a.face if a.rack_id else None) or "full"   # face left by an old pod is not reused
    h = _int(d.get("uHeight"), "Chiều cao (U)", 0, 20)
    s = _int(d.get("uStart"), "U bắt đầu", 1, rack.u_count)
    end = s + max(h, 1) - 1
    if end > rack.u_count:
        raise RackError(f"Thiết bị vượt rack {rack.name} ({rack.u_count} U): U cuối là {end}.")
    warnings = _overlap_warnings(db, rack, s, h, face, f"a{a.id}")
    a.rack_id, a.u_start, a.u_height, a.updated_by = rack.id, s, h, username
    a.face = None if face == "full" else face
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


def report(db: Session, now: dt.datetime, site: Any = None) -> Dict[str, Any]:
    """site: None = every rack | "none" = racks without a site | site id. Everything is computed for all racks first
    (serial dedup of OME readings spans sites), then the rack list is cut."""
    ome = _ome(db)
    sites = {s.id: s for s in db.query(DcSite).order_by(DcSite.code)}
    cage_rows = {c.id: c for c in db.query(DcCage)}
    racks = [{"id": r.id, "name": r.name, "location": r.location, "uCount": r.u_count, "powerKw": r.power_kw,
              "warnPct": r.warn_pct, "notes": r.notes, "siteId": r.site_id, "siteCode": sites[r.site_id].code if r.site_id in sites else None,
              "cageId": r.cage_id, "cageName": cage_rows[r.cage_id].name if r.cage_id else None, "gridRow": r.grid_row, "gridCol": r.grid_col}
             for r in db.query(DcRack).order_by(DcRack.name)]
    placed, measured_on = [], {}                  # one server = one measurement: only the first row of a serial_key gets it
    for a in db.query(DcAsset).filter(DcAsset.rack_id.isnot(None)).order_by(DcAsset.id):
        name = _name(a)
        key = a.serial_key or ""
        row = {"id": a.id, "uid": f"a{a.id}", "name": name, "rackId": a.rack_id, "face": a.face or "full",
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
    placed += [{"uid": f"i{i.id}", "itemId": i.id, "passive": True, "kind": i.kind, "name": _item_name(i), "category": "passive",
                "rackId": i.rack_id, "uStart": i.u_start, "uHeight": i.u_height, "face": i.face, "label": i.label, "notes": i.notes}
               for i in db.query(DcRackItem).order_by(DcRackItem.id)]
    for r in racks:
        r["place"] = text.place_text(r)
    all_racks = calc.analyze(racks, placed, now)
    per_site, in_cage = Counter(r["siteId"] for r in all_racks), Counter(r["cageId"] for r in all_racks if r["cageId"])
    cut = site is not None
    shown = [r for r in all_racks if not cut or (r["siteId"] is None if site == "none" else r["siteId"] == site)]
    cages = [{"id": c.id, "siteId": c.site_id, "siteCode": sites[c.site_id].code, "name": c.name, "room": c.room, "rows": c.rows,
              "cols": c.cols, "notes": c.notes, "placed": in_cage[c.id]}
             for c in cage_rows.values() if site != "none" and (not cut or c.site_id == site)]
    cages.sort(key=lambda c: (c["siteCode"], c["name"]))
    out = {"racks": shown, "generatedAt": now.isoformat(timespec="seconds"),
           "sites": [{"id": s.id, "code": s.code, "name": s.name, "notes": s.notes, "racks": per_site[s.id]} for s in sites.values()],
           "site": None if not cut else {"id": None, "code": None, "name": "Chưa gán site"} if site == "none"
           else {"id": site, "code": sites[site].code, "name": sites[site].name},
           "cages": cages}
    if cut:                                       # these describe the whole organisation, not one site: not computed
        out.update(omeMissing=None, omeNoTag=None, unplaced=None)
    else:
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
        out.update(omeMissing=missing, omeNoTag=len(todo) - len(missing), unplaced=unplaced)
    return {**out, "kpis": text.kpis(out), "worst": worst("ok", *(r["level"] for r in shown))}


def fit(db: Session, now: dt.datetime, u: int, w: int, site: Any = None) -> Dict[str, Any]:
    return {"u": u, "w": w, **calc.fit(report(db, now, site)["racks"], u, w)}


def seed_demo(db: Session) -> None:
    """DEMO only (the caller checks every vCenter is demo): R01 healthy (OME servers), R02 power >= 90 %, R03 overlapping
    devices. Skipped when a rack exists, when demo devices were seeded before (admin deleted the racks) and when real
    devices are listed."""
    demo = DcAsset.asset_key.like("demo:%")
    if db.query(DcRack.id).first() or db.query(DcSite.id).first() or db.query(DcAsset.id).filter(demo).first() or db.query(DcAsset.id).filter(~demo).first():
        return
    from ..config import get_settings
    if any(c.demo for c in get_settings().hardware()) and not db.query(HwDeviceState.id).first():
        return                                    # wait for the first demo OME sync so R01 can use its servers
    dc, dr = DcSite(code="DC", name="Data Center DEMO", updated_by="demo"), DcSite(code="DR", name="DR DEMO", updated_by="demo")
    db.add_all([dc, dr])
    db.flush()
    cage = DcCage(site_id=dc.id, name="DEMO-CAGE-1", room="Phòng máy DEMO", rows=2, cols=4, updated_by="demo")
    db.add(cage)
    db.flush()
    r1, r2, r3 = (DcRack(name=n, location="Phòng máy DEMO", u_count=42, power_kw=kw, warn_pct=80, updated_by="demo", site_id=site.id,
                         **pos) for n, kw, site, pos in (("DEMO-R01", 8.0, dc, dict(cage_id=cage.id, grid_row=1, grid_col=1)),
                                                         ("DEMO-R02", 6.0, dc, dict(cage_id=cage.id, grid_row=1, grid_col=2)),
                                                         ("DEMO-R03", None, dr, {})))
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
                       u_start=s, u_height=h, power_w=w, face="front" if name == "demo-sw-core" else None, updated_by="demo"))
    db.add_all(DcRackItem(rack_id=r1.id, kind=k, label=lb, u_start=u, u_height=1, face=f, updated_by="demo")
               for k, lb, u, f in (("odf", "ODF-A", 42, "rear"), ("patch_panel", "PP-A", 40, "rear"),
                                   ("cable_mgmt", None, 39, "rear"), ("blank", None, 20, "front")))
