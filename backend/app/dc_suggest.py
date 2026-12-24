"""Suggestions that fill cells of the Data Center device ledger, derived on demand (nothing is stored) from the kind
keywords, the live Opex contracts, Zabbix and Dell OME. One `build` for the page and the write; one `write`."""
import datetime as dt
import json
from collections import Counter
from typing import Any, Dict, Iterable, List, Optional, Tuple

from sqlalchemy.orm import Session

from . import dc_assets, dc_profile
from .correlation.rules import norm_model
from .hardware.models import HwDeviceState, HwSourceState, HwWarranty
from .models import DcAsset
from .monitoring import devices as zdev
from .racks.models import DcDeviceType
from .shared.identity import norm_serial, usable_serial
from .shared.text import norm_text
from .spend.models import SpendVendor

FIELDS = {"kind": "Loại thiết bị", "vendorId": "Nhà cung cấp", "serial": "Số serial", "model": "Model", "brand": "Hãng",
          "acquiredOn": "Ngày đưa vào dùng"}
_COL = {f: dc_assets.BULK_COLS.get(f, f) for f in FIELDS}
_SOURCE_TEXT = {"opex": "Hợp đồng Opex đang hiệu lực", "zabbix": "Zabbix", "ome": "Dell OME"}


def current(a: DcAsset, field: str) -> Any:
    """The stored value in the form the API carries it (date = ISO, supplier = id, empty = None)."""
    v = getattr(a, _COL[field])
    if field == "acquiredOn":
        return v.isoformat() if v else None
    return None if v == "" else v


def dismissed_of(a: DcAsset) -> Dict[str, List[Any]]:
    return json.loads(a.suggest_dismissed or "{}")


def _name(a: Any) -> str:
    return a.device_id or a.asset_tag or f"#{a.id}"


def _ome(db: Session, assets: List[DcAsset], now: dt.datetime) -> Iterable[Tuple[DcAsset, str, str]]:
    """(device, field, new) from Dell OME: exactly one live ledger row and exactly one OME device carry the service tag,
    and the OME source synced successfully within the freshness window."""
    by_id = {a.id: a for a in assets}
    live = [(a, usable_serial(a.serial_key or a.serial)) for a in assets if not a.removed]
    rows_per_tag = Counter(sn for _, sn in live if sn)
    fresh = [s.source_key for s in db.query(HwSourceState) if zdev.is_fresh(s.last_ok_at, now)]
    ome: Dict[str, List[Any]] = {}
    for d in db.query(HwDeviceState.service_tag, HwDeviceState.source_key, HwDeviceState.model):
        if d.service_tag:
            ome.setdefault(norm_serial(d.service_tag), []).append(d)
    ship: Dict[str, dt.date] = {}
    for tag, day in db.query(HwWarranty.service_tag, HwWarranty.ship_date).filter(
            HwWarranty.source_key.in_(fresh), HwWarranty.ship_date.isnot(None)):
        ship[norm_serial(tag)] = min(day, ship.get(norm_serial(tag), day))
    for a, sn in live:
        parent = by_id.get(a.parent_id)
        if not sn or rows_per_tag[sn] != 1 or dc_assets.is_component(a, bool(parent and parent.removed)):
            continue
        hits = ome.get(sn) or []
        if len(hits) != 1 or hits[0].source_key not in fresh:
            continue
        model = (hits[0].model or "").strip()[:dc_assets._LIMITS["model"]]
        if model and norm_model(model) != norm_model(a.model):
            yield a, "model", model
        if not (a.brand or "").strip():
            yield a, "brand", "Dell"
        if a.acquired_on is None and sn in ship:
            yield a, "acquiredOn", ship[sn].isoformat()


def build(db: Session, today: dt.date, spend_ok: bool, now: Optional[dt.datetime] = None) -> List[Dict[str, Any]]:
    """Every suggested cell. The number of queries does not depend on the number of devices."""
    now = now or dt.datetime.utcnow()
    assets = db.query(DcAsset).all()
    by_id = {a.id: a for a in assets}
    found: Dict[Tuple[int, str, Any], List[str]] = {}

    def add(a: DcAsset, field: str, new: Any, source: str) -> None:
        if field == "serial" and a.asset_key.startswith("sn:"):
            return                                          # the SN is part of that row's identity
        srcs = found.setdefault((a.id, field, new), [])
        if source not in srcs:
            srcs.append(source)

    evidence: Dict[int, Tuple[str, bool]] = {}
    for a, k, text_, weak in dc_assets.kind_suggestions(db):
        add(a, "kind", k, "keyword")
        evidence[a.id] = (text_, weak)
    if spend_ok:
        for a, v in dc_assets.vendor_suggestions(db, today):
            add(a, "vendorId", v, "opex")
    zbx = dc_profile._zabbix_devices(db, assets)
    for aid, (matches, devs) in zbx.items():
        for p in dc_profile._proposals(by_id[aid], matches, devs, now):
            add(by_id[aid], p["field"], p["new"], "zabbix")
    for a, field, new in _ome(db, assets, now):
        add(a, field, new, "ome")

    kind_names = {k["code"]: k["name"] for k in dc_assets.kinds(db)}
    vendor_names = dict(db.query(SpendVendor.id, SpendVendor.name)) if spend_ok else {}
    templates = {k for (k,) in db.query(DcDeviceType.model_key)}

    def text(field: str, v: Any) -> str:
        if v is None:
            return ""
        if field == "kind":
            return kind_names.get(v, v)
        if field == "vendorId":
            return vendor_names.get(v, f"#{v}")
        if field == "acquiredOn":
            return dc_assets._dmy(v)
        return str(v)

    gone = {k for k in found if k[2] in dismissed_of(by_id[k[0]]).get(k[1], [])}
    values = Counter(k[:2] for k in found if k not in gone)
    sn_holder = {a.serial_key: a for a in assets if not a.removed and usable_serial(a.serial_key)}
    order = list(FIELDS)
    out = []
    for (aid, field, new), srcs in sorted(found.items(), key=lambda x: (x[0][0], order.index(x[0][1]))):
        a = by_id[aid]
        old = current(a, field)
        dismissed = (aid, field, new) in gone
        conflict = values[(aid, field)] > (0 if dismissed else 1)       # a dismissed value no longer disputes the other one
        holder = sn_holder.get(dc_assets.serial_key(new)) if field == "serial" else None
        note = ""
        if conflict:
            note = "Các nguồn cho giá trị khác nhau"
        elif holder and holder.id != aid:
            note = f"SN đang thuộc thiết bị {_name(holder)}"
        elif field == "model" and old and norm_text(old) in templates and norm_text(new) not in templates:
            note = "Model mới không còn khớp mẫu thiết bị"
        elif field == "kind" and evidence.get(aid, ("", False))[1]:
            note = "Bằng chứng yếu, cần xem riêng"
        elif field in ("model", "serial", "brand") and old:
            note = "Ghi đè giá trị đang có"
        out.append({"id": aid, "deviceId": a.device_id, "assetTag": a.asset_tag, "serial": a.serial, "field": field,
                    "label": FIELDS[field], "old": old, "new": new, "oldText": text(field, old), "newText": text(field, new),
                    "sources": srcs,
                    "sourceText": "Ngày giao hàng Dell" if field == "acquiredOn" else evidence[aid][0] if field == "kind" and aid in evidence
                    else ", ".join(_SOURCE_TEXT[s] for s in srcs),
                    "selectable": not note, "note": note,
                    "dismissed": dismissed})
    return out


def write(db: Session, changes: List[Tuple[DcAsset, str, Any]], username: str) -> None:
    """Write cells [(device, field, new)] — apply, undo and apply-measured. asset_key and imported_at stay. Raises
    ImportError_ when a changed SN ends up on two devices in use (checked after the whole lot, so a swap passes).
    The caller commits, and rolls back on any error."""
    if any(f == "kind" and new for _, f, new in changes):
        dc_assets.ensure_kinds(db)
    serials = []
    for a, field, new in changes:
        setattr(a, _COL[field], dt.date.fromisoformat(new) if field == "acquiredOn" and new else new)
        if field == "serial":
            a.serial_key = dc_assets.serial_key(new) or None
            serials.append(a)
        a.updated_by = username
    wanted = {usable_serial(a.serial_key) for a in serials} - {""}
    if not wanted:
        return
    db.flush()
    holders = db.query(DcAsset.id, DcAsset.serial_key, DcAsset.device_id, DcAsset.asset_tag).filter(
        DcAsset.removed.is_(False), DcAsset.serial_key.in_(wanted)).all()
    for a in serials:
        other = next((h for h in holders if h.serial_key == a.serial_key and h.id != a.id), None)
        if other and not a.removed:
            raise dc_assets.ImportError_(f"SN {a.serial} đang thuộc thiết bị {_name(other)}.")
