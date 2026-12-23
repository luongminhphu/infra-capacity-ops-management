"""KT rack stock-take: the codes scanned in front of a rack against the devices the ledger puts in it. compare() only reads;
save() writes the last result on the rack (when, who, seen / expected, elsewhere) and one audit row. No device is moved."""
import json
import re
from collections import defaultdict
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..correlation.models import SerialAlias, SerialIndex
from ..correlation.rules import SOURCE_NAMES
from ..dc_assets import _holders, _norm_code, is_component
from ..dc_lookup import EXTERNAL
from ..models import AuditLog, DcAsset, utcnow
from ..shared.identity import usable_serial
from .models import DcRack
from .service import RackError, _name
from .text import u_text

MAX_CODES = 500
MAX_CODE = 256
MAX_PARTS = 20
MIN_PART = 6                                      # a model or a year typed in an SN box ("R740") must not match a field of a QR
_SPLIT = re.compile(r"[^A-Za-z0-9-]+")


def _parts(code: str) -> List[str]:
    """Serials a code may carry: itself, then the fields of a QR text / URL, each also without the "S" data identifier (HPE, Cisco labels)."""
    whole, out = usable_serial(code), []
    for k in map(usable_serial, [code, *_SPLIT.split(code)[:MAX_PARTS]]):
        out += [k, usable_serial(k[1:]) if k[:1] == "S" else ""]
    return [k for k in dict.fromkeys(out) if k and (k == whole or len(k) >= MIN_PART)]


def _clean(codes: Any, ticked: Any) -> Tuple[List[str], Set[int]]:
    if not isinstance(codes, list) or len(codes) > MAX_CODES or not all(isinstance(c, str) and len(c) <= MAX_CODE for c in codes):
        raise RackError(f"Danh sách mã không hợp lệ (tối đa {MAX_CODES} mã, mỗi mã {MAX_CODE} ký tự).")
    if not isinstance(ticked, list) or len(ticked) > MAX_CODES or not all(type(i) is int for i in ticked):
        raise RackError("Danh sách đánh dấu tay không hợp lệ.")
    return list(dict.fromkeys(c for c in (c.replace("\x00", "").strip() for c in codes) if c)), set(ticked)


def _by_serial(db: Session, serials: Set[str]) -> Dict[str, List[DcAsset]]:
    """Devices by any serial key of theirs, aliases included."""
    alias = {a: c for a, c in db.query(SerialAlias.alias_key, SerialAlias.canonical_key)
             .filter(or_(SerialAlias.alias_key.in_(serials), SerialAlias.canonical_key.in_(serials)))}
    out = defaultdict(list)
    for a in db.query(DcAsset).filter(DcAsset.serial_key.in_(serials | set(alias) | set(alias.values()))).order_by(DcAsset.id):
        out[alias.get(a.serial_key, a.serial_key)].append(a)
    return {s: out[alias.get(s, s)] for s in serials if alias.get(s, s) in out}


def compare(db: Session, rack: DcRack, codes: Any, ticked: Any) -> Dict[str, Any]:
    """{expected: devices of the rack with state found / missing, extra: known devices that belong elsewhere, unknown: codes that are
    nobody's in the ledger, totals}. `unknown[].seen` = a source reports that serial; without it the code is usually another barcode
    of a label (part number, MAC), so it is listed but never counted."""
    codes, ticked = _clean(codes, ticked)
    parts = {c: _parts(c) for c in codes}
    by_serial, by_tag = _by_serial(db, {k for ks in parts.values() for k in ks}), _holders(db, *codes)
    here = db.query(DcAsset).filter(DcAsset.rack_id == rack.id, DcAsset.removed.is_(False)).order_by(DcAsset.u_start, DcAsset.id).all()
    ids = {a.id for a in here}
    hits = {}                                      # code → its devices, live ones first
    for c in codes:
        found = by_serial.get(usable_serial(c)) or by_tag.get(_norm_code(c)) or next((by_serial[k] for k in parts[c] if k in by_serial), [])
        hits[c] = [a for a in found if not a.removed] or found
    parent_ids = {a.parent_id for found in hits.values() for a in found if a.parent_id}
    parents = {a.id: a for a in db.query(DcAsset).filter(DcAsset.id.in_(parent_ids))} if parent_ids else {}
    racks = dict(db.query(DcRack.id, DcRack.name))

    seen_by: Dict[int, str] = {}                   # device of this rack → the code that showed it
    extra: Dict[int, Dict[str, Any]] = {}
    unknown = []
    for c in codes:
        found = [parents[a.parent_id] if a.parent_id in parents and is_component(a, parents[a.parent_id].removed) else a for a in hits[c]]
        found = list({a.id: a for a in found}.values())       # both controllers of one chassis are the chassis
        if not found:
            unknown.append({"code": c, "seen": None})
        elif len(found) > 1:                       # one code on several live devices: which one is standing here is not known
            unknown.append({"code": c, "seen": "Trùng trong sổ: " + ", ".join(_name(a) for a in found[:5]), "duplicate": True})
        elif found[0].id in ids:
            seen_by.setdefault(found[0].id, c)
        else:
            a = found[0]
            where = ("Đã thanh lý" if a.removed else "Chưa đặt vào tủ nào" if a.rack_id is None
                     else f"{racks.get(a.rack_id) or '—'} {u_text({'uStart': a.u_start, 'uHeight': a.u_height})}")
            extra.setdefault(a.id, {"id": a.id, "name": _name(a), "model": a.model, "serial": a.serial, "code": c, "where": where,
                                    "canPlace": not a.removed and (a.qty or 1) == 1,
                                    "uHeight": a.u_height, "face": a.face or "full", "feed": a.feed, "declaredW": a.power_w})
    _sources(db, [u for u in unknown if not u["seen"]], parts)
    expected = [{"id": a.id, "name": _name(a), "model": a.model, "serial": a.serial, "uText": u_text({"uStart": a.u_start, "uHeight": a.u_height}),
                 "code": seen_by.get(a.id), "ticked": a.id in ticked and a.id not in seen_by,
                 "state": "found" if a.id in seen_by or a.id in ticked else "missing"} for a in here]
    return {"expected": expected, "extra": list(extra.values()), "unknown": unknown,
            "total": len(expected), "found": sum(e["state"] == "found" for e in expected),
            "extraCount": len(extra) + sum(bool(u["seen"]) for u in unknown)}


def _sources(db: Session, unknown: List[Dict[str, Any]], parts: Dict[str, List[str]]) -> None:
    """Say which synced source knows the serial of a code the ledger does not."""
    keys = {k for u in unknown for k in parts[u["code"]]}
    if not keys:
        return
    label = {}
    for s in db.query(SerialIndex).filter(SerialIndex.serial_key.in_(keys), SerialIndex.family.in_(EXTERNAL), SerialIndex.scope == "device").order_by(SerialIndex.id):
        label.setdefault(s.serial_key, f"{SOURCE_NAMES.get(s.family, s.family)}: {s.label or s.model or s.serial_key}")
    for u in unknown:
        hit = next((k for k in parts[u["code"]] if k in label), None)
        if hit:
            u.update(seen=label[hit], serial=hit)


def save(db: Session, rack: DcRack, codes: Any, ticked: Any, username: str, ip: Optional[str] = None) -> Dict[str, Any]:
    r = compare(db, rack, codes, ticked)
    rack.checked_at, rack.checked_by = utcnow(), username
    rack.check_total, rack.check_found, rack.check_extra = r["total"], r["found"], r["extraCount"]
    db.add(AuditLog(username=username, action="racks.check", client_ip=ip, detail=json.dumps({
        "rackId": rack.id, "rack": rack.name, "total": r["total"], "found": r["found"], "ticked": [e["id"] for e in r["expected"] if e["ticked"]],
        "missing": [{"id": e["id"], "name": e["name"]} for e in r["expected"] if e["state"] == "missing"],
        "extra": [{"id": e["id"], "name": e["name"], "where": e["where"]} for e in r["extra"]],
        "unknown": [u["code"] for u in r["unknown"] if u["seen"]]}, ensure_ascii=False)))
    return r
