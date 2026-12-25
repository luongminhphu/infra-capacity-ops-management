"""Rack & điện: one source of numbers for the page, the PDF and the Excel (N5-3). Reads dc_rack + the placed
dc_assets (declared power) and, per server (serial_key), the peak power read through OME (hw_power_state) and the PSU rating (hw_part_state)."""
import datetime as dt
import json
import re
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..dc_assets import category_labels, draw_kinds, exclude_components, is_component
from ..hardware.models import HwDeviceState, HwPartState, HwPowerState
from ..models import AuditLog, DcAsset, User, utcnow
from ..shared.identity import is_junk_serial, norm_serial
from ..shared.levels import worst
from ..shared.text import norm_text, parse_number
from ..timeutil import to_iso_utc, to_vn_date
from . import calc, text
from .models import DcCage, DcDeviceType, DcRack, DcRackFeed, DcRackItem, DcReservation, DcSite


def _name(a: DcAsset) -> str:
    return a.device_id or a.asset_tag or a.serial or f"#{a.id}"


class RackError(ValueError):
    """Invalid input (the router answers 422)."""


def parse_int(v: Any, label: str, lo: int, hi: int, required: bool = True) -> Optional[int]:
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
    s = db.get(DcSite, parse_int(v, "Site", *_ID))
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
    rows, cols = parse_int(d.get("rows", 1), "Số hàng", 1, 20), parse_int(d.get("cols", 1), "Số cột", 1, 30)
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
    cage = db.get(DcCage, parse_int(d.get("cageId"), "Khu vực", *_ID))
    if cage is None:
        raise RackError("Không có khu vực này.")
    row, col = parse_int(d.get("gridRow"), "Hàng", 1, cage.rows), parse_int(d.get("gridCol"), "Cột", 1, cage.cols)
    other = db.query(DcRack).filter(DcRack.cage_id == cage.id, DcRack.grid_row == row, DcRack.grid_col == col,
                                    DcRack.id != (r.id if r else -1)).first()
    if other:
        raise RackError(f"Ô Hàng {row} · Cột {col} của {cage.name} đã có tủ {other.name} — bỏ tủ đó ra khỏi ô trước.")
    return cage, row, col


def _rack_site(db: Session, raw: Dict[str, Any], d: Dict[str, Any], cage: Optional[DcCage]) -> Optional[int]:
    """The only place that decides rack.site_id: the cage's site when in a cage, else the merged body's siteId."""
    if cage is not None:
        sent = raw.get("siteId")
        if "siteId" in raw and (sent in (None, "") or parse_int(sent, "Site", *_ID) != cage.site_id):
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
             "notes": r.notes, "cageId": r.cage_id, "gridRow": r.grid_row, "gridCol": r.grid_col, "siteId": r.site_id,
             "feedMode": r.feed_mode, "maxKg": r.max_kg, **d}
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
    mode = d.get("feedMode") or "2n"
    if mode not in text.FEED_MODES:
        raise RackError("Kiểu nhánh điện phải là 2N hoặc dùng chung.")
    feeds = _feeds(d["feeds"]) if "feeds" in d else None
    mode_changed = r is not None and r.feed_mode != mode
    vals = dict(name=name, location=str(d.get("location") or "").strip()[:128] or None, feed_mode=mode,
                max_kg=parse_int(d.get("maxKg"), "Tải tối đa (kg)", 1, 5000, required=False),
                u_count=parse_int(d.get("uCount", 42), "Số U", 1, 60), power_kw=kw,
                warn_pct=parse_int(d.get("warnPct", 80), "Ngưỡng theo dõi (%)", 50, 95),
                notes=str(d.get("notes") or "").strip()[:500] or None, updated_by=username, site_id=site,
                cage_id=cage and cage.id, grid_row=row, grid_col=col)
    if r is None:
        r = DcRack(**vals)
        db.add(r)
    else:
        for k, v in vals.items():
            setattr(r, k, v)
    if feeds is not None or mode_changed:              # a new mode changes the kW of the stored branches too
        _store_feeds(db, r, feeds)
    return r


def _feeds(raw: Any) -> List[Dict[str, Any]]:
    """Validated branch rows of a body (A / B once each, at most two)."""
    if not isinstance(raw, list) or len(raw) > 2:
        raise RackError("Nhánh điện phải là danh sách tối đa 2 nhánh (A, B).")
    out, seen = [], set()
    for f in raw:
        if not isinstance(f, dict):
            raise RackError("Nhánh điện không hợp lệ.")
        name = f.get("name")
        if name not in text.FEED_NAMES:
            raise RackError("Tên nhánh điện phải là A hoặc B.")
        if name in seen:
            raise RackError(f"Nhánh {name} khai hai lần.")
        seen.add(name)
        ph = parse_int(f.get("phases", 1), f"Số pha nhánh {name}", 1, 3)
        if ph == 2:
            raise RackError(f"Số pha nhánh {name} phải là 1 hoặc 3.")
        v = parse_int(f.get("volts") or (400 if ph == 3 else 230), f"Điện áp nhánh {name} (V)", 100, 480)
        if ph == 3 and v < 300:
            raise RackError(f"Nhánh {name} 3 pha nhập điện áp dây, vd 400 V.")
        out.append(dict(name=name, breaker_a=parse_int(f.get("breakerA"), f"CB nhánh {name} (A)", 1, 400), volts=v, phases=ph,
                        derate_pct=parse_int(f.get("deratePct", 80), f"Hạ định mức nhánh {name} (%)", 50, 100),
                        notes=str(f.get("notes") or "").strip()[:200] or None))
    return out


def _store_feeds(db: Session, r: DcRack, feeds: Optional[List[Dict[str, Any]]]) -> None:
    """Upsert by branch name (never delete-all-then-insert: an old pod may read between), then write the effective kW to
    power_kw so an old pod that knows no branches still reads the right number (C-36). feeds None = keep the stored
    branches, only refresh power_kw."""
    db.flush()
    old = {f.name: f for f in db.query(DcRackFeed).filter(DcRackFeed.rack_id == r.id)}
    if feeds is None:
        feeds = [dict(breaker_a=f.breaker_a, volts=f.volts, phases=f.phases, derate_pct=f.derate_pct) for f in old.values()]
    else:
        for f in feeds:
            if f["name"] in old:
                for k, v in f.items():
                    setattr(old[f["name"]], k, v)
            else:
                db.add(DcRackFeed(rack_id=r.id, **f))
        for n, o in old.items():
            if n not in {f["name"] for f in feeds}:
                db.delete(o)
    if feeds:
        r.power_kw = calc.rack_kw([calc.feed_kw(f["breaker_a"], f["volts"], f["phases"], f["derate_pct"]) for f in feeds], r.feed_mode)


def _item_name(i: DcRackItem) -> str:
    name = i.label or text.KIND_TEXT.get(i.kind, i.kind)
    return f"{name} · {i.partner}" if i.kind == "partner" else name


def overflow_warnings(db: Session, r: DcRack) -> List[str]:
    """Devices and passive items whose last U is past the rack's U count (after lowering it): saved anyway, the admin fixes them."""
    rows = [(_name(a), a.u_start, a.u_height) for a in db.query(DcAsset).filter(
        DcAsset.rack_id == r.id, DcAsset.removed.is_(False), DcAsset.u_start.isnot(None), DcAsset.u_height.isnot(None))]
    rows += [(_item_name(i), i.u_start, i.u_height) for i in db.query(DcRackItem).filter(DcRackItem.rack_id == r.id)]
    return [f"{n} vượt rack {r.name} ({r.u_count} U): U cuối là {s + max(h, 1) - 1}." for n, s, h in rows if s + max(h, 1) - 1 > r.u_count]


def passive_items(db: Session, rack_id: int) -> List[DcRackItem]:
    """What a cloned rack takes over. Partner devices are someone else's machine: left out."""
    return db.query(DcRackItem).filter(DcRackItem.rack_id == rack_id, DcRackItem.kind != "partner").order_by(DcRackItem.id).all()


def copy_items(db: Session, items: List[DcRackItem], rack_id: int, username: str) -> None:
    """Copied by column, not via save_item: one past the new U count must not block the save, overflow_warnings reports it."""
    skip = {"id", "rack_id", "updated_by", "updated_at"}
    db.add_all(DcRackItem(rack_id=rack_id, updated_by=username,
                          **{c.key: getattr(i, c.key) for c in DcRackItem.__table__.columns if c.key not in skip}) for i in items)
    db.flush()


def delete_rack(db: Session, r: DcRack, username: Optional[str] = None, ip: Optional[str] = None) -> None:
    # do not rely on ON DELETE SET NULL (SQLite): devices lose their position, keep the declared power
    for a in db.query(DcAsset).filter(DcAsset.rack_id == r.id).all():
        a.rack_id = a.u_start = a.u_height = a.face = a.feed = None
        _place_audit(db, a, username, ip, via="rack.delete")          # DX-13: "taken out" on each device's timeline
    for m in (DcRackItem, DcRackFeed, DcReservation):            # SQLite: no FK cascade
        db.query(m).filter(m.rack_id == r.id).delete(synchronize_session=False)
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


def _feed(v: Any) -> Optional[str]:
    if v in ("", None):
        return None
    if v not in text.FEED_CHOICES:
        raise RackError("Nhánh điện của thiết bị phải là A, B hoặc AB.")
    return v


def save_item(db: Session, i: Optional[DcRackItem], rack: Optional[DcRack], d: Dict[str, Any], username: str):
    """Create (rack given) or update (rack None = the item's own) a passive item; returns (item, warnings)."""
    if i is not None:                                  # PUT: a missing key keeps the stored value
        d = {"kind": i.kind, "label": i.label, "uStart": i.u_start, "uHeight": i.u_height, "face": i.face, "notes": i.notes,
             "powerW": i.power_w, "feed": i.feed, "weightKg": i.weight_kg, "partner": i.partner, **d}
        rack = db.get(DcRack, i.rack_id)
    kind = d.get("kind")
    if not isinstance(kind, str) or kind not in text.KIND_TEXT:
        raise RackError("Loại thiết bị thụ động không hợp lệ.")
    partner = str(d.get("partner") or "").strip()[:128] or None
    if kind != "partner":                              # never taken from another kind's form; a stored name survives a kind change
        partner = i.partner if i is not None else None
    elif not partner:
        raise RackError("Thiếu tên đối tác.")
    face = _face(d.get("face"), text.DEFAULT_FACE[kind])
    h = parse_int(d.get("uHeight", 1), "Chiều cao (U)", 0, 10)
    s = parse_int(d.get("uStart"), "U bắt đầu", 1, rack.u_count)
    end = s + max(h, 1) - 1
    if end > rack.u_count:
        raise RackError(f"Thiết bị vượt rack {rack.name} ({rack.u_count} U): U cuối là {end}.")
    vals = dict(kind=kind, partner=partner, power_w=parse_int(d.get("powerW"), "Công suất (W)", 0, 100000, required=False), feed=_feed(d.get("feed")),
                weight_kg=parse_int(d.get("weightKg"), "Khối lượng (kg)", 0, 2000, required=False),
                label=str(d.get("label") or "").strip()[:64] or None, u_start=s, u_height=h, face=face,
                notes=str(d.get("notes") or "").strip()[:500] or None, updated_by=username)
    # a tab opened before this kind existed sends the first kind of its list
    lost = [f"Đã đổi từ Thiết bị đối tác sang {text.KIND_TEXT[kind]}: không còn ở tab Đối tác."] if i is not None and i.kind == "partner" != kind else []
    if i is None:
        i = DcRackItem(rack_id=rack.id, **vals)
        db.add(i)
    else:
        for k, v in vals.items():
            setattr(i, k, v)
    db.flush()
    return i, lost + _overlap_warnings(db, rack, s, h, face, f"i{i.id}")


def delete_item(db: Session, i: DcRackItem) -> None:
    db.delete(i)


def _kg(v: Any) -> Optional[Decimal]:
    if v in (None, ""):
        return None
    n = parse_number(v)
    if n is None:
        raise RackError("Khối lượng (kg) phải là số.")
    n = n.quantize(Decimal("0.1"), ROUND_HALF_UP)
    if not 0 <= n <= 2000:
        raise RackError("Khối lượng (kg) phải trong khoảng 0–2000.")
    return n


def save_type(db: Session, t: Optional[DcDeviceType], d: Dict[str, Any], username: str) -> DcDeviceType:
    if t is not None:                                  # PUT: a missing key keeps the stored value
        d = {"brand": t.brand, "model": t.model, "uHeight": t.u_height, "face": t.face, "ratedW": t.rated_w,
             "weightKg": t.weight_kg, "notes": t.notes, **d}
    model = str(d.get("model") or "").strip()[:128]
    key = norm_text(model)
    if not key:
        raise RackError("Thiếu model.")
    if db.query(DcDeviceType.id).filter(DcDeviceType.model_key == key, DcDeviceType.id != (t.id if t else -1)).first():
        raise RackError("Đã có mẫu cho model này.")
    vals = dict(brand=str(d.get("brand") or "").strip()[:64] or None, model=model, model_key=key,
                u_height=parse_int(d.get("uHeight", 1), "Chiều cao (U)", 0, 20), face=_face(d.get("face")),
                rated_w=parse_int(d.get("ratedW"), "W định mức một PSU", 0, 100000, required=False), weight_kg=_kg(d.get("weightKg")),
                notes=str(d.get("notes") or "").strip()[:500] or None, updated_by=username)
    if t is None:
        t = DcDeviceType(**vals)
        db.add(t)
    else:
        for k, v in vals.items():
            setattr(t, k, v)
    return t


def delete_type(db: Session, t: DcDeviceType) -> None:
    db.delete(t)


def types(db: Session) -> Dict[str, Any]:
    """Templates (+ number of listed devices of that model) and the models of listed devices that have no template yet."""
    groups: Dict[str, Dict[str, Any]] = {}
    for model, brand, serial_key in db.query(DcAsset.model, DcAsset.brand, DcAsset.serial_key).filter(
            DcAsset.removed.is_(False), DcAsset.model.isnot(None)):
        key = norm_text(model)
        if key:
            g = groups.setdefault(key, {"models": Counter(), "brands": Counter(), "tags": []})
            g["models"][model.strip()] += 1
            if brand and brand.strip():
                g["brands"][brand.strip()] += 1
            g["tags"].append(serial_key)
    rows = db.query(DcDeviceType).order_by(DcDeviceType.model).all()
    have = {t.model_key for t in rows}
    by_tag = _ome(db)["byTag"]
    sugg = []
    for key, g in groups.items():
        if key in have:
            continue
        model = g["models"].most_common(1)[0][0]
        sugg.append({"model": model, "brand": g["brands"].most_common(1)[0][0] if g["brands"] else None, "modelKey": key,
                     "assets": sum(g["models"].values()),
                     "ratedW": max((by_tag.get(k, {}).get("ratedW") or 0 for k in g["tags"] if k), default=0) or None,
                     "uHint": text.u_hint(model)})
    sugg.sort(key=lambda x: (-x["assets"], x["modelKey"]))
    return {"types": [{"id": t.id, "brand": t.brand, "model": t.model, "uHeight": t.u_height, "face": t.face, "ratedW": t.rated_w,
                       "weightKg": float(t.weight_kg) if t.weight_kg is not None else None, "notes": t.notes,
                       "assets": len(groups[t.model_key]["tags"]) if t.model_key in groups else 0} for t in rows],
            "suggestions": sugg}


def _place_audit(db: Session, a: DcAsset, username: Optional[str], ip: Optional[str], via: Optional[str] = None) -> None:
    """The one audit shape of a device position ("racks.place", "id" first): every path that moves a device writes it,
    the CI timeline (placement_points) reads only this."""
    d = {"id": a.id, "deviceId": a.device_id, "rackId": a.rack_id, "uStart": a.u_start, "uHeight": a.u_height, "face": a.face,
         "powerW": a.power_w, "feed": a.feed}
    if via:
        d["via"] = via
    db.add(AuditLog(username=username, action="racks.place", client_ip=ip, detail=json.dumps(d)))


def place(db: Session, a: DcAsset, d: Dict[str, Any], username: str, ip: Optional[str] = None,
          via: Optional[str] = None) -> List[str]:
    """Set or clear the position of one device and write its audit row; returns warnings (overlap is allowed so the admin
    can fix it step by step)."""
    warnings = _place(db, a, d, username)
    _place_audit(db, a, username, ip, via)
    return warnings


def _place(db: Session, a: DcAsset, d: Dict[str, Any], username: str) -> List[str]:
    has_power = "powerW" in d                    # a body without the key keeps the declared power; null clears it
    power = parse_int(d.get("powerW"), "Công suất khai (W)", 0, 100000, required=False)
    if d.get("rackId") in (None, ""):
        a.rack_id = a.u_start = a.u_height = a.face = a.feed = None
        a.updated_by = username
        if has_power:
            a.power_w = power
        return []
    rack = db.get(DcRack, parse_int(d.get("rackId"), "Rack", 1, 2**31 - 1))
    if rack is None:
        raise RackError("Không có rack này.")
    if (a.qty or 1) != 1:
        raise RackError("Thiết bị có số lượng > 1: tách thành từng dòng trước khi đặt vào rack.")
    face = _face(d["face"]) if "face" in d else (a.face if a.rack_id else None) or "full"   # face left by an old pod is not reused
    feed = _feed(d["feed"] if "feed" in d else a.feed if a.rack_id else None)     # like face: reused only while the device stays in a rack
    h = parse_int(d.get("uHeight"), "Chiều cao (U)", 0, 20)
    s = parse_int(d.get("uStart"), "U bắt đầu", 1, rack.u_count)
    end = s + max(h, 1) - 1
    if end > rack.u_count:
        raise RackError(f"Thiết bị vượt rack {rack.name} ({rack.u_count} U): U cuối là {end}.")
    warnings = _overlap_warnings(db, rack, s, h, face, f"a{a.id}")
    a.rack_id, a.u_start, a.u_height, a.updated_by = rack.id, s, h, username
    a.face, a.feed = None if face == "full" else face, feed
    if has_power:
        a.power_w = power
    return warnings


def _date(v: Any, label: str) -> dt.date:
    try:
        return dt.date.fromisoformat(str(v or "")[:10])
    except ValueError:
        raise RackError(f"{label} phải là ngày (yyyy-mm-dd).")


def save_reservation(db: Session, res: Optional[DcReservation], rack: Optional[DcRack], d: Dict[str, Any], username: str):
    """Create (rack given) or update (rack None = the reservation's own) a hold; returns (reservation, warnings).
    Two still-valid holds may not share U on the same face; a clash with a device is only a warning (C-30)."""
    if res is not None:                                # PUT: a missing key keeps the stored value
        d = {"uStart": res.u_start, "uHeight": res.u_height, "face": res.face, "powerW": res.power_w, "weightKg": res.weight_kg,
             "project": res.project, "holder": res.holder, "until": res.until, "notes": res.notes, **d}
        rack = db.get(DcRack, res.rack_id)
    project = str(d.get("project") or "").strip()[:128]
    if not project:
        raise RackError("Thiếu tên dự án.")
    until = _date(d.get("until"), "Hạn giữ chỗ")
    if res is None and until < to_vn_date(utcnow()):
        raise RackError("Hạn giữ chỗ phải từ hôm nay.")
    face = _face(d.get("face"))
    h = parse_int(d.get("uHeight", 1), "Chiều cao (U)", 0, 20)
    s = parse_int(d.get("uStart"), "U bắt đầu", 1, rack.u_count) if h else None
    if h and s + h - 1 > rack.u_count:
        raise RackError(f"Chỗ giữ vượt rack {rack.name} ({rack.u_count} U): U cuối là {s + h - 1}.")
    vals = dict(u_start=s, u_height=h, face=face, power_w=parse_int(d.get("powerW"), "Công suất giữ (W)", 0, 100000, required=False),
                weight_kg=parse_int(d.get("weightKg"), "Khối lượng giữ (kg)", 0, 5000, required=False), project=project,
                holder=str(d.get("holder") or "").strip()[:128] or None, until=until,
                notes=str(d.get("notes") or "").strip()[:500] or None, updated_by=username)
    if h and until >= to_vn_date(utcnow()):
        for o in db.query(DcReservation).filter(DcReservation.rack_id == rack.id, DcReservation.u_height > 0,
                                                DcReservation.until >= to_vn_date(utcnow()), DcReservation.id != (res.id if res else -1)):
            if o.u_start <= s + h - 1 and o.u_start + o.u_height - 1 >= s and calc.faces_clash(face, o.face):
                raise RackError(f"Chồng U với chỗ giữ của dự án {o.project} (U{o.u_start}–{o.u_start + o.u_height - 1}).")
    if res is None:
        res = DcReservation(rack_id=rack.id, created_by=username, **vals)
        db.add(res)
    else:
        for k, v in vals.items():
            setattr(res, k, v)
    db.flush()
    return res, _overlap_warnings(db, rack, s, h, face, f"r{res.id}")


def delete_reservation(db: Session, res: DcReservation) -> None:
    db.delete(res)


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


def _family_notes(db: Session, placed: List[Dict[str, Any]]) -> None:
    """RD-7: a placed parent lists its inner components in `note`; a placed child says which device it belongs to."""
    kids = db.query(DcAsset).filter(DcAsset.parent_id.isnot(None), DcAsset.removed.is_(False)).order_by(DcAsset.id).all()
    if not kids:
        return
    parents = {a.id: a for a in db.query(DcAsset).filter(DcAsset.id.in_({k.parent_id for k in kids}))}
    inner: Dict[int, List[str]] = {}
    for k in kids:
        if is_component(k, parents[k.parent_id].removed):
            inner.setdefault(k.parent_id, []).append(f"{k.slot} · SN {k.serial}" if k.serial else k.slot)
    owner = {k.id: k.parent_id for k in kids}
    for row in placed:
        if row["id"] in inner:
            extra = "Thành phần: " + ", ".join(inner[row["id"]])
        elif row["id"] in owner:
            extra = "Thuộc " + _name(parents[owner[row["id"]]])
        else:
            continue
        row["note"] = "; ".join(filter(None, (row.get("note"), extra)))


def report(db: Session, now: dt.datetime, site: Any = None) -> Dict[str, Any]:
    """site: None = every rack | "none" = racks without a site | site id. Everything is computed for all racks first
    (serial dedup of OME readings spans sites), then the rack list is cut."""
    ome = _ome(db)
    from ..hardware import service as hw_service
    hw = hw_service.by_tag(db, now, ome["devices"])
    type_w, kg = {}, {}
    for key, rated, weight in db.query(DcDeviceType.model_key, DcDeviceType.rated_w, DcDeviceType.weight_kg):
        if rated:
            type_w[key] = rated
        if weight is not None:
            kg[key] = float(weight)
    sites = {s.id: s for s in db.query(DcSite).order_by(DcSite.code)}
    cage_rows = {c.id: c for c in db.query(DcCage)}
    feeds: Dict[int, List[Dict[str, Any]]] = {}
    for f in db.query(DcRackFeed).order_by(DcRackFeed.name):
        feeds.setdefault(f.rack_id, []).append({"name": f.name, "breakerA": f.breaker_a, "volts": f.volts, "phases": f.phases,
                                                "deratePct": f.derate_pct, "notes": f.notes})
    racks = [{"id": r.id, "name": r.name, "location": r.location, "uCount": r.u_count, "powerKw": r.power_kw,
              "warnPct": r.warn_pct, "notes": r.notes, "siteId": r.site_id, "siteCode": sites[r.site_id].code if r.site_id in sites else None,
              "cageId": r.cage_id, "cageName": cage_rows[r.cage_id].name if r.cage_id else None, "gridRow": r.grid_row, "gridCol": r.grid_col,
              "feeds": feeds.get(r.id, []), "feedMode": r.feed_mode, "maxKg": r.max_kg,
              "check": r.checked_at and {"at": to_iso_utc(r.checked_at), "by": r.checked_by, "total": r.check_total, "found": r.check_found, "extra": r.check_extra}}
             for r in db.query(DcRack).order_by(DcRack.name)]
    labels = category_labels(db)
    draw = draw_kinds(db)
    placed, measured_on = [], {}                  # one server = one measurement: only the first row of a serial_key gets it
    for a in db.query(DcAsset).filter(DcAsset.rack_id.isnot(None)).order_by(DcAsset.id):
        name = _name(a)
        key = a.serial_key or ""
        mkey = norm_text(a.model or "")
        row = {"id": a.id, "uid": f"a{a.id}", "name": name, "rackId": a.rack_id, "face": a.face or "full",
               "uStart": a.u_start, "uHeight": a.u_height, "qty": a.qty or 1, "removed": bool(a.removed),
               "category": a.category, "categoryLabel": labels.get(a.category, a.category), "draw": draw(a), "brand": a.brand, "model": a.model, "serial": a.serial,
               "assetTag": a.asset_tag, "declaredW": a.power_w, "feed": a.feed,
               "weightKg": kg.get(mkey)}
        ome_row = ome["byTag"].get(key, {})
        if key and not a.removed and (a.qty or 1) == 1:
            if key in measured_on:
                row["note"] = f"trùng serial — số đo đã tính ở {measured_on[key]}"
                ome_row = {"ratedW": ome_row.get("ratedW")}
            else:
                measured_on[key] = name
                row["hw"] = hw["byTag"].get(key)      # like the power reading: the first row of a serial only (Gate 1)
        row.update(ome_row)
        tw = type_w.get(mkey)
        row["ratedSource"] = "ome" if row.get("ratedW") else "type" if tw else None
        if row["ratedSource"] == "type":
            row["ratedW"] = tw
        placed.append(row)
    _family_notes(db, placed)
    placed += [{"uid": f"i{i.id}", "itemId": i.id, "passive": True, "kind": i.kind, "draw": text.DRAW_AS.get(i.kind, i.kind), "name": _item_name(i), "category": "passive",
                "rackId": i.rack_id, "uStart": i.u_start, "uHeight": i.u_height, "face": i.face, "label": i.label, "notes": i.notes,
                "partner": i.partner, "declaredW": i.power_w, "feed": i.feed, "weightKg": i.weight_kg}
               for i in db.query(DcRackItem).order_by(DcRackItem.id)]
    for r in racks:
        r["place"] = text.place_text(r)
    today = to_vn_date(now)
    held = [{"id": h.id, "rackId": h.rack_id, "uStart": h.u_start, "uHeight": h.u_height, "face": h.face, "powerW": h.power_w,
             "weightKg": h.weight_kg, "project": h.project, "holder": h.holder, "until": h.until, "notes": h.notes,
             "updatedBy": h.updated_by} for h in db.query(DcReservation).order_by(DcReservation.until, DcReservation.id)]
    all_racks = calc.analyze(racks, placed, now, held, today)
    per_site, in_cage = Counter(r["siteId"] for r in all_racks), Counter(r["cageId"] for r in all_racks if r["cageId"])
    cut = site is not None
    shown = [r for r in all_racks if not cut or (r["siteId"] is None if site == "none" else r["siteId"] == site)]
    cages = [{"id": c.id, "siteId": c.site_id, "siteCode": sites[c.site_id].code, "name": c.name, "room": c.room, "rows": c.rows,
              "cols": c.cols, "notes": c.notes, "placed": in_cage[c.id]}
             for c in cage_rows.values() if site != "none" and (not cut or c.site_id == site)]
    cages.sort(key=lambda c: (c["siteCode"], c["name"]))
    out = {"racks": shown, "today": today, "hwAt": hw["at"], "hwWorst": worst("ok", *(f["level"] for r in shown for f in r["hw"]["faults"])), "generatedAt": now.isoformat(timespec="seconds"),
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
        unplaced = dict(exclude_components(db.query(DcAsset.category, func.count())
                                           .filter(DcAsset.rack_id.is_(None), DcAsset.removed.is_(False)))
                        .group_by(DcAsset.category).all())
        todo = [d for d in ome["devices"] if norm_serial(d.service_tag) not in keys]
        missing = [{"sourceKey": d.source_key, "deviceId": d.device_id, "name": d.name, "serviceTag": d.service_tag,
                    "model": d.model, "idracIp": d.idrac_ip, "removedAssetId": gone.get(norm_serial(d.service_tag))}
                   for d in todo if not is_junk_serial(d.service_tag)]
        out.update(omeMissing=missing, omeNoTag=len(todo) - len(missing), unplaced=unplaced)
    return {**out, "kpis": text.kpis(out), "worst": worst("ok", *(r["level"] for r in shown))}


def fit(db: Session, now: dt.datetime, u: int, w: int, site: Any = None, kg: Optional[float] = None) -> Dict[str, Any]:
    return {"u": u, "w": w, "kg": kg, **calc.fit(report(db, now, site)["racks"], u, w, kg)}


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
                         **pos) for n, kw, site, pos in (("DEMO-R01", 5.888, dc, dict(cage_id=cage.id, grid_row=1, grid_col=1, max_kg=900)),
                                                         ("DEMO-R02", 5.888, dc, dict(cage_id=cage.id, grid_row=1, grid_col=2)),
                                                         ("DEMO-R03", None, dr, {})))
    db.add_all([r1, r2, r3])
    db.flush()
    db.add_all(DcRackFeed(rack_id=r1.id, name=n, breaker_a=32, volts=230, phases=1, derate_pct=80) for n in "AB")
    db.add(DcRackFeed(rack_id=r2.id, name="A", breaker_a=32, volts=230, phases=1, derate_pct=80))
    db.add(DcReservation(rack_id=r1.id, u_start=30, u_height=2, face="full", power_w=800, weight_kg=40, project="Mở rộng core banking",
                         holder="Demo", until=to_vn_date(utcnow()) + dt.timedelta(days=30), created_by="demo", updated_by="demo"))
    spec = []                                     # (rack, device, serial, u_start, u_height, declared W)
    # a faulty server first (DX-3 Gate 1 F3): R01 then shows a hardware glyph on its face
    ome = db.query(HwDeviceState).order_by(HwDeviceState.status == "ok", HwDeviceState.device_id).limit(4).all()
    for i, d in enumerate(ome):
        spec.append((r1, d.name, d.service_tag, 1 + 2 * i, 2, 450))
    spec += [(r1, "demo-sw-core", "DEMOSW01", 40, 1, 300), (r1, "demo-pdu-a", "DEMOPDU1", 41, 0, 0)]
    spec += [(r2, f"demo-gpu-{i}", f"DEMOGPU{i}", 1 + 4 * i, 4, 1150) for i in range(5)]
    spec += [(r3, "demo-app-a", "DEMOAPPA", 10, 2, 400), (r3, "demo-app-b", "DEMOAPPB", 11, 2, 400)]
    model = {"demo-sw-core": "Nexus 93180YC-FX", "demo-pdu-a": "AP8853"}   # R01 matches device types -> kg is shown (Gate 2 F6)
    for rack, name, serial, s, h, w in spec:
        db.add(DcAsset(model=model.get(name, "PowerEdge R760") if rack is r1 else None, asset_key=f"demo:{rack.name}:{name}", category="network" if "sw" in name else "server", device_id=name,
                       brand="DEMO", serial=serial, serial_key=norm_serial(serial), qty=1, removed=False, rack_id=rack.id,
                       u_start=s, u_height=h, power_w=w, face="front" if name == "demo-sw-core" else None, updated_by="demo"))
    chassis = DcAsset(asset_key="demo:DEMO-R03:demo-stor-01", category="storage", device_id="demo-stor-01", brand="DEMO", serial="DEMOSTOR1",
                      serial_key=norm_serial("DEMOSTOR1"), qty=1, removed=False, rack_id=r3.id, u_start=20, u_height=2, power_w=600, updated_by="demo")
    db.add(chassis)
    db.flush()                                    # RD-7: storage = chassis + 2 controllers (no rack) + a shelf placed on its own
    db.add_all(DcAsset(asset_key=f"demo:DEMO-R03:{name}", category="storage", device_id=name, brand="DEMO", serial=sn, serial_key=norm_serial(sn),
                       qty=1, removed=False, parent_id=chassis.id, slot=slot, rack_id=rack, u_start=u, u_height=2 if rack else None,
                       power_w=300 if rack else None, updated_by="demo")
               for name, sn, slot, rack, u in (("demo-stor-01-ctl-a", "DEMOCTLA", "Controller A", None, None),
                                               ("demo-stor-01-ctl-b", "DEMOCTLB", "Controller B", None, None),
                                               ("demo-shelf-01", "DEMOSHELF1", None, r3.id, 22)))
    have = {k for (k,) in db.query(DcDeviceType.model_key)}
    db.add_all(DcDeviceType(brand=b, model=m, model_key=norm_text(m), u_height=u, face=f, rated_w=w, weight_kg=kg, updated_by="demo")
               for b, m, u, f, w, kg in (("Dell", "PowerEdge R760", 2, "full", 1400, Decimal("28.5")),
                                         ("Dell", "PowerEdge R660", 1, "full", 1100, Decimal("19")),
                                         ("Cisco", "Nexus 93180YC-FX", 1, "front", 650, Decimal("9")),
                                         ("APC", "AP8853", 0, "rear", 0, Decimal("5"))) if norm_text(m) not in have)
    db.add_all(DcRackItem(rack_id=r1.id, kind=k, label=lb, u_start=u, u_height=1, face=f, updated_by="demo")
               for k, lb, u, f in (("odf", "ODF-A", 42, "rear"), ("patch_panel", "PP-A", 40, "rear"),
                                   ("cable_mgmt", None, 39, "rear"), ("blank", None, 20, "front"), ("pdu", "PDU-NGANG-A", 38, "rear")))
    db.add(DcRackItem(rack_id=r1.id, kind="disk_shelf", label="demo-diskshelf-01", u_start=12, u_height=4, face="full", power_w=450, feed="AB",
                      weight_kg=45, updated_by="demo"))
    db.add(DcRackItem(rack_id=r3.id, kind="partner", label="demo-router-wan", partner="Đối tác DEMO", u_start=30, u_height=1, face="full",
                      power_w=150, updated_by="demo"))


# ---------------------------------------------------------------- DX-13: placement history from the audit log
def placement_points(db: Session, ci_id: int, limit: int) -> List[Dict[str, Any]]:
    """Put in / moved / taken out of a rack for the DC device(s) behind CI `ci_id` (the dc_asset CI itself, or the physical
    server / storage array it `records`), newest first, as CI timeline points. Source = the "racks.place" audit rows
    (_place_audit; kept per retention, no history table). Each device's rows are replayed oldest first and a point is made
    only when (rack, U) changes, so a save of power / feed alone is not a move. The title is only the place (transition
    place / move / unplace carries the verb, INC_TRANSITION on the web)."""
    from ..cmdb.models import Ci, CiLink
    ci = db.get(Ci, ci_id)
    if ci is None or ci.type not in ("dc_asset", "physical_server", "storage_array"):    # the only types a DC device records
        return []
    if ci.type == "dc_asset":
        keys = [ci.source_key]
    else:
        keys = [k for (k,) in db.query(Ci.source_key).join(CiLink, CiLink.from_ci == Ci.id)
                .filter(CiLink.to_ci == ci_id, CiLink.relation == "records", Ci.type == "dc_asset").limit(20)]
    ids = {i for (i,) in db.query(DcAsset.id).filter(DcAsset.asset_key.in_(keys))} if keys else set()
    if not ids:
        return []
    rows = (db.query(AuditLog.at, AuditLog.username, AuditLog.detail)
            .filter(AuditLog.action == "racks.place", or_(*[AuditLog.detail.like(f'{{"id": {i},%') for i in ids]))
            .order_by(AuditLog.at.desc(), AuditLog.id.desc()).limit(5000).all()[::-1])      # newest 5000, replayed oldest first
    events = []
    for at, who, raw in rows:
        try:
            d = json.loads(raw or "{}")
        except ValueError:
            continue
        if d.get("id") in ids:
            events.append((at, who, d["id"], (d.get("rackId"), d.get("uStart"), d.get("uHeight")), d.get("via")))
    rack_ids = {e[3][0] for e in events if e[3][0] is not None}
    names = dict(db.query(DcRack.id, DcRack.name).filter(DcRack.id.in_(rack_ids))) if rack_ids else {}
    gone = rack_ids - set(names)
    if gone:                                                  # a deleted rack: its name is in its delete audit
        for (raw,) in db.query(AuditLog.detail).filter(AuditLog.action == "racks.delete",
                                                        or_(*[AuditLog.detail.like(f'{{"id": {i},%') for i in gone])):
            d = json.loads(raw or "{}")
            names.setdefault(d.get("id"), d.get("name"))

    def where(p) -> Optional[str]:
        return None if p[0] is None else f"{names.get(p[0]) or f'tủ #{p[0]}'} {text.u_text({'uStart': p[1], 'uHeight': p[2]})}"

    nowhere = (None, None, None)
    now: Dict[int, Tuple] = {}                                # asset id → (rack id, uStart, uHeight) last seen
    out = []
    for at, who, aid, pos, via in events:
        old = now.get(aid, nowhere)
        now[aid] = pos
        if pos == old:
            continue                                          # same place: power / feed / face edit, or re-import
        a, b = where(old), where(pos)
        how = {"import": " · nhập Excel", "rack.delete": " (tủ bị xoá)"}.get(via, "")
        kind, title = ("unplace", a) if b is None else ("place", b) if a is None else ("move", f"{a} → {b}")
        out.append((at, who, aid, kind, title + how))
    out = out[::-1][:limit]
    if not out:
        return []
    who_names = dict(db.query(User.username, User.display_name).filter(User.username.in_({o[1] for o in out})))
    label = dict(db.query(DcAsset.id, DcAsset.device_id).filter(DcAsset.id.in_(ids))) if len(ids) > 1 else {}
    return [{"id": None, "at": to_iso_utc(at), "source": "dcim", "sourceLabel": "Vị trí vật lý", "ciId": ci_id,
             "incidentId": None, "level": "info", "transition": kind,
             "title": f"{label[aid]}: {title}" if label.get(aid) else title,       # several devices behind one CI: say which
             "detail": f"bởi {who_names.get(who) or who or 'hệ thống'}"} for at, who, aid, kind, title in out]
