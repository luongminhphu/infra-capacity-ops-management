"""Everything ICO knows an end date for and somebody has to renew: Opex items, license entitlements, Dell warranties (OME),
vSphere license keys. One reader for the daily reminders and Lịch hạn; reads the database only.

Not reminded (`muted`): objects muted with "Bỏ qua nhắc" (renewal_mute), servers kept without a warranty or taken out in the
Data Center list, and a hardware-warranty Opex whose devices are all like that.
"""
import datetime as dt
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional
from urllib.parse import quote

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..features import get_features, is_on
from ..shared.text import vn_g
from ..timeutil import to_iso_utc, to_vn_date
from .models import OpexAsset, OpexItem, RenewalMute, RenewalReminderLog, SpendCategory

SOURCE_LABELS = {"opex": "Opex", "entitlement": "License", "dell": "Bảo hành Dell", "vsphere": "License vSphere"}
NO_COVER, LEFT_DC = "Không mua bảo hành", "Thiết bị đã rời Data Center"


@dataclass
class Due:
    source: str
    ref: str
    title: str
    detail: str
    end_date: dt.date
    page: str
    query: str = ""
    muted: Optional[Dict[str, Any]] = None      # {reason, by, at, endDate}; follows the Data Center list (_device_mute)
    item: Optional[OpexItem] = None
    name: str = ""                             # device name, when it has one


def mutes(db: Session, source: str) -> Dict[str, Dict[str, Any]]:
    """ref → mute of one source, as shown on screen."""
    return {m.ref: {"reason": m.reason, "by": m.muted_by, "at": to_iso_utc(m.muted_at),
                    "endDate": m.end_date and m.end_date.isoformat()}
            for m in db.query(RenewalMute).filter(RenewalMute.source == source)}


def forget(db: Session, source: str, refs: Iterable[str]) -> None:
    """Drop the mute and reminder log of deleted objects: SQLite can give their id to a new one."""
    for model in (RenewalReminderLog, RenewalMute):
        db.query(model).filter(model.source == source, model.ref.in_(list(refs))).delete(synchronize_session=False)


def _device_mute(reason: str) -> Dict[str, Any]:
    return {"reason": reason, "by": None, "at": None, "endDate": None}


def _no_renewal(db: Session, keys: Iterable[str], today: dt.date) -> Dict[str, str]:
    """Serial keys of the Data Center list whose every device is out of use or kept without a warranty → why."""
    from ..dc_assets import kept_without_cover
    from ..models import DcAsset
    keep, drop = set(), {}
    for a in db.query(DcAsset).filter(DcAsset.serial_key.in_(set(keys) or [""])):
        if kept_without_cover(a, today):
            drop[a.serial_key] = NO_COVER
        elif a.removed:
            drop.setdefault(a.serial_key, LEFT_DC)
        else:
            keep.add(a.serial_key)
    return {k: why for k, why in drop.items() if k not in keep}


def opex_mutes(db: Session, ids: Iterable[int], today: dt.date) -> Dict[str, Dict[str, Any]]:
    """Muted Opex among `ids`: by hand, or a hardware-warranty item whose devices all need no renewal."""
    from ..dc_assets import serial_key
    out: Dict[str, Dict[str, Any]] = {}
    serials: Dict[int, List[str]] = defaultdict(list)
    for oid, sn in (db.query(OpexAsset.opex_id, OpexAsset.serial).join(OpexItem, OpexItem.id == OpexAsset.opex_id)
                    .join(SpendCategory, SpendCategory.id == OpexItem.category_id)
                    .filter(SpendCategory.grp == "hw_warranty", OpexAsset.opex_id.in_(list(ids) or [-1]))):
        serials[oid].append(serial_key(sn) or "")
    done = _no_renewal(db, (k for v in serials.values() for k in v if k), today) if serials else {}
    for oid, keys in serials.items():
        if all(k in done for k in keys):         # an unknown or empty serial still needs its reminder
            whys = {done[k] for k in keys}
            out[str(oid)] = _device_mute(LEFT_DC if whys == {LEFT_DC} else NO_COVER)
    return {**out, **mutes(db, "opex")}


def _entitlements(db: Session, since: dt.date, until: dt.date) -> List[Due]:
    from ..licensing.assess import PRODUCT_LABEL
    from ..models import LicenseEntitlement as E
    rows = db.query(E).filter(E.kind == "owned", E.valid_to >= dt.datetime.combine(since, dt.time()),
                              E.valid_to < dt.datetime.combine(until + dt.timedelta(days=1), dt.time()))
    return [Due("entitlement", str(e.id), f"License {PRODUCT_LABEL.get(e.product, e.product)}",
                f"{vn_g(e.quantity)} {e.metric} · {e.scope_cluster or e.scope_vcenter or 'toàn bộ'}", e.valid_to.date(), "lic-assess")
            for e in rows]


def _vsphere(db: Session, since: dt.date, until: dt.date) -> List[Due]:
    """Keys in use only; one row per key however many vCenters hold it, earliest expiry."""
    from ..config import get_settings
    from ..vclicense.models import VcLicenseState as K
    vcs = [c.key for c in get_settings().vmware_vcenters()]
    out = []
    for kid, tail, name, exp in (db.query(K.key_id, func.max(K.key_tail), func.max(K.name), func.min(K.expires_at))
                                 .filter(K.vcenter_key.in_(vcs or [""]), K.is_eval.is_(False), K.expires_at.isnot(None), K.used > 0)
                                 .group_by(K.key_id)):
        end = to_vn_date(exp)
        if since <= end <= until:
            out.append(Due("vsphere", kid, f"License {name}" if name else f"License vSphere {kid}", f"key …{tail}" if tail else "nhiều key bị vCenter che",
                           end, "lic-assess"))
    return out


def _dell(db: Session, since: dt.date, until: dt.date, today: dt.date) -> List[Due]:
    """Servers still seen by a configured OME whose longest Dell warranty ends in the window and no Opex carries further."""
    from ..hardware import warranty
    devs = warranty.servers(db)
    ends = {t: w["end"] for t, w in warranty.dell_coverage(db, devs).items() if since <= w["end"] <= until}
    if not ends:
        return []
    opex = warranty._opex(db, ends)
    covered = {t for t, end in ends.items() if any(o["status"] != "stopped" and o["end"] >= end for o in opex.get(t) or [])}
    done = _no_renewal(db, ends, today)
    return [Due("dell", t, f"Bảo hành Dell {t}", " · ".join(x for x in (devs[t].name, devs[t].model) if x), end, "dc-assets", f"q={quote(t)}",
                _device_mute(done[t]) if t in done else None, name=devs[t].name or "")
            for t, end in ends.items() if t not in covered]


def _opex(db: Session, since: dt.date, until: dt.date, today: dt.date) -> List[Due]:
    items = db.query(OpexItem).filter(OpexItem.status == "active", OpexItem.end_date >= since, OpexItem.end_date <= until).all()
    muted = opex_mutes(db, [o.id for o in items], today) if items else {}
    return [Due("opex", str(o.id), f"{o.code} — {o.title}", "", o.end_date, "spend-opex", f"code={o.code}", muted.get(str(o.id)), o)
            for o in items]


def due(db: Session, today: dt.date, until: dt.date, since: dt.date, sources: Iterable[str]) -> List[Due]:
    """Objects of `sources` ending between since and until. Muted ones are included and marked; the caller drops them."""
    lic = is_on(get_features(db), "license")
    out: List[Due] = []
    for s in sources:
        if s in ("entitlement", "vsphere") and not lic:
            continue
        rows = (_opex(db, since, until, today) if s == "opex" else _dell(db, since, until, today) if s == "dell"
                else _entitlements(db, since, until) if s == "entitlement" else _vsphere(db, since, until))
        if rows and s != "opex":                 # opex_mutes already read them
            by_hand = mutes(db, s)
            for d in rows:
                d.muted = by_hand.get(d.ref) or d.muted
        out += rows
    return sorted(out, key=lambda d: (d.end_date, d.source, d.title))
