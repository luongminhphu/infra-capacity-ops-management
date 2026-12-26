"""Data Center devices (Tài sản → Thiết bị Data Center): import from the Excel asset list, age against the
Green policy (≥ 5 years in use) and correlation by serial number with the Opex items that cover the device
(HW warranty, license / firmware renewal — spend `opex_assets.serial`).

Excel layout (one sheet per device group, e.g. DC-Server / DC-Storage / DC-Network): a header row with
SN plus some of No. / BUSINESS FUNCTION / QTY / Type / Env / ID / BRAND / MODEL / ASSET TAG / ACQUISITION DATE /
LOCATION; merged "business function" cells (empty below the first row) carry down; a "REMOVED" business
function marks the device and the rows under it as removed. Uptime columns are recomputed from the
acquisition date, never read.
"""
import datetime as dt
import json
import logging
import re
from collections import Counter, defaultdict
from decimal import Decimal
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from sqlalchemy import func, or_
from sqlalchemy.orm import Session, aliased

from .shared.levels import LEVEL_RANK, LEVEL_TEXT
from .models import AppSetting, DcAsset, DcAssetKind
from .racks.models import DcRack, DcSite
from .spend.models import CapexAsset, SpendVendor
from .racks.text import slot_text
from .shared.identity import is_junk_serial, norm_serial, usable_serial
from .spend.fiscal import add_months
from .shared.text import norm_text
from .shared.xlsx_io import XlsxError, read_rows

logger = logging.getLogger(__name__)

BUILTIN_CATEGORIES = (("server", "Máy chủ"), ("storage", "Lưu trữ"), ("network", "Mạng"), ("office", "Văn phòng"), ("other", "Khác"))
CATEGORY_PREFIX = "dc.asset_category."          # app_settings: one row per admin-defined group, value = its name
RESERVED_CODES = {c for c, _ in BUILTIN_CATEGORIES} | {"passive"}     # "passive" = the rack's passive items
_CAT_CODE_RX = re.compile(r"[a-z0-9_]{1,16}")
MAX_SHEETS = 20
MAX_ROWS = 5000                 # per sheet
MAX_TOTAL = 10000
REPLACE_ASSET = "Thiết bị Data Center cần thay thế"   # frozen device list of a "replace" plan line (the dossier reads it; no Opex is created)
EXTEND_ASSET = "Thiết bị Data Center dùng tiếp"   # description of each device on the Opex of an "extend" plan line
HEADER_SCAN = 15

# Normalised header text (shared.text.norm_text) → field. Exact match only: a header like "UPTIME (YEAR)"
# or the "Green Policy" summary block beside the table must not be taken for a field.
ALIASES: Dict[str, Tuple[str, ...]] = {
    "business": ("business function", "business", "chuc nang", "nhom chuc nang", "he thong", "nghiep vu"),
    "qty": ("qty", "so luong", "quantity"),
    "bizType": ("type", "loai", "phan loai"),
    "env": ("env", "environment", "moi truong"),
    "deviceId": ("id", "hostname", "host name", "device", "device name", "ten thiet bi", "ten may", "name"),
    "brand": ("brand", "hang", "hang san xuat", "vendor", "manufacturer"),
    "model": ("model", "model name", "dong may"),
    "serial": ("sn", "s n", "serial", "serial number", "serial no", "so serial", "service tag"),
    "assetTag": ("asset tag", "ma tai san", "asset code", "asset", "tag"),
    "acquired": ("acquisition date", "purchase date", "ngay mua", "ngay dua vao su dung", "install date", "ngay lap dat", "ngay nhap"),
    "location": ("location", "vi tri", "dia diem", "site"),
    "notes": ("note", "notes", "ghi chu", "remark", "remarks"),
    "category": ("category", "nhom thiet bi", "loai thiet bi"),
    "kind": ("device type", "kind", "ma loai"),
}
_FIELD_OF = {a: f for f, aliases in ALIASES.items() for a in aliases}
# Headers of ICO's own list (excel_dc_list.py). Only for a pasted row, never for a file: there they would rename, regroup or move
# the devices of a customer's sheet at the next import.
_PASTED_FIELD_OF = {**_FIELD_OF, "thiet bi": "deviceId", "nhom": "category", "loai thiet bi": "kind", "site": "site",
                    "ngay dua vao dung": "acquired", "dua vao dung": "acquired"}
_REMOVED = {"removed", "da thanh ly", "thanh ly", "decommissioned", "retired", "da go"}
_CARRY = ("business", "bizType", "env")          # merged cells: empty below the first row of the group
_LIMITS = {"business": 128, "bizType": 32, "env": 16, "deviceId": 255, "brand": 64, "model": 128, "serial": 128,
           "assetTag": 64, "location": 128, "notes": 500}


class ImportError_(ValueError):
    pass


class KindInUse(ImportError_):
    """A kind still assigned to devices cannot be deleted (the API answers 409)."""


# ---------------------------------------------------------------- RD-7: inner components (controller of a chassis)
def is_component(a: DcAsset, parent_removed: bool) -> bool:
    """The one definition: has a parent and a slot, the parent is not decommissioned and the device has no rack position
    (a placed child, e.g. a disk shelf, is a device of its own)."""
    return bool(a.parent_id and a.slot and not parent_removed and a.rack_id is None)


def exclude_components(q):
    """SQL form of `not is_component` for a query on DcAsset."""
    p = aliased(DcAsset)
    return q.outerjoin(p, p.id == DcAsset.parent_id).filter(
        DcAsset.parent_id.is_(None) | DcAsset.slot.is_(None) | p.removed.is_(True) | DcAsset.rack_id.isnot(None))


# ---------------------------------------------------------------- normalisation
serial_key = norm_serial     # legacy name kept for existing callers ("71FHKZ3 " = "71fhkz3")


def _text(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)                                    # numeric serials (NetApp 952248001227) read as numbers
    if isinstance(v, (dt.datetime, dt.date)):
        return v.strftime("%d/%m/%Y")
    return re.sub(r"\s+", " ", str(v)).strip()


def parse_date(v: Any) -> Tuple[Optional[dt.date], bool]:
    """(date, ok). Excel dates, serial day numbers, dd/mm/yyyy, yyyy-mm-dd. Empty → (None, True)."""
    if v is None or v == "":
        return None, True
    if isinstance(v, dt.datetime):
        return v.date(), True
    if isinstance(v, dt.date):
        return v, True
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        if 20000 <= v <= 80000:                       # 1954 … 2119 as Excel day numbers
            return dt.date(1899, 12, 30) + dt.timedelta(days=int(v)), True
        return None, False
    s = str(v).strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d.%m.%Y", "%m/%Y"):
        try:
            return dt.datetime.strptime(s, fmt).date(), True
        except ValueError:
            continue
    return None, False


def _qty(v: Any) -> int:
    try:
        n = int(float(v))
    except (TypeError, ValueError):
        return 1
    return min(max(n, 1), 100000)


def category_map(cats: Optional[List[Dict[str, Any]]] = None) -> Dict[str, str]:
    """norm_text(name / code) → group code, built once per import (default: the built-in groups)."""
    return {n: c["code"] for c in (cats or _builtin_categories()) for n in (norm_text(c["name"]), norm_text(c["code"]))}


def category_of(sheet: str, value: str = "", exact: Optional[Dict[str, str]] = None) -> str:
    """Group of a row: the cell, then the sheet name; each is tried as a group name / code, then by the old keyword rules."""
    exact = exact if exact is not None else category_map()
    for n in (norm_text(value), norm_text(sheet)):
        if not n:
            continue
        if n in exact:
            return exact[n]
        if any(w in n for w in ("server", "may chu", "compute", "host")):
            return "server"
        if any(w in n for w in ("storage", "luu tru", "san", "backup", "tape")):
            return "storage"
        if any(w in n for w in ("network", "mang", "switch", "router", "firewall", "wifi")):
            return "network"
    return "other"


def asset_key(category: str, serial: str, tag: str, device: str) -> str:
    if tag:
        return ("tag:" + _norm_code(tag))[:255]
    return f"sn:{category}:{serial_key(serial)}:{norm_text(device)}"[:255]


# ---------------------------------------------------------------- Excel
def _header(rows: List[List[Any]], fields: Dict[str, str] = _FIELD_OF) -> Tuple[int, Dict[str, int]]:
    """(row index, field → column) of the first row within HEADER_SCAN that names SN and two more fields."""
    for i, row in enumerate(rows[:HEADER_SCAN]):
        cols: Dict[str, int] = {}
        gap = False
        for j, cell in enumerate(row):
            n = norm_text(_text(cell))
            if not n:
                gap = gap or len(cols) >= 3           # a blank header after the table: summary block follows
                continue
            if gap:
                break
            f = fields.get(n)
            if f and f not in cols:
                cols[f] = j
        if "site" in cols:
            cols.setdefault("location", cols.pop("site"))
        if "serial" in cols and len(cols) >= 3:
            return i, cols
    return -1, {}


def _record(row: List[Any], cols: Dict[str, int], sheet: str, exact: Dict[str, str], kinds: List[Dict[str, Any]],
            carry: Dict[str, str]) -> Optional[Dict[str, Any]]:
    """One device row read by its header (`cols`), its problems in `errors`; None = a blank / total line. `carry` = the merged
    cells of the rows above, updated here."""
    get = lambda f: row[cols[f]] if f in cols and cols[f] < len(row) else None  # noqa: E731
    vals = {f: _text(get(f)) for f in cols if f not in ("acquired", "qty")}
    if not any(vals.get(f) for f in ("serial", "assetTag", "deviceId", "model")):
        return None
    for k in _CARRY:
        if vals.get(k):
            carry[k] = vals[k]
        else:
            vals[k] = carry.get(k, "")
    acquired, ok = parse_date(get("acquired"))
    rec = {"sheet": sheet[:64], "removed": norm_text(vals.get("business", "")) in _REMOVED, "acquiredOn": acquired,
           "qty": _qty(get("qty")) if "qty" in cols else 1}
    for f, lim in _LIMITS.items():
        rec[f] = (vals.get(f) or "")[:lim]
    rec["category"] = category_of(sheet, vals.get("category", ""), exact)
    rec["kind"] = next((k for k in (match_kind(vals.get(f, ""), rec["category"], kinds) for f in ("kind", "category")) if k), "")
    rec["serialKey"] = serial_key(rec["serial"])
    rec["errors"] = []
    if not ok:
        rec["errors"].append(f"Ngày “{_text(get('acquired'))[:40]}” không đọc được (dd/mm/yyyy)")
    rec["key"] = asset_key(rec["category"], rec["serial"], rec["assetTag"], rec["deviceId"])
    return rec


def parse(data: bytes, kinds: Optional[List[Dict[str, Any]]] = None, cats: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Rows of every sheet that has an asset table. Raises ImportError_ for an unreadable / empty file.
    `kinds` = the catalogue the "Loại thiết bị" / "Device type" cell is matched against (default: DEFAULT_KINDS);
    `cats` = the device groups (default: the built-in ones)."""
    kinds = _prep_kinds(kinds or DEFAULT_KINDS)
    exact = category_map(cats)
    try:
        sheets = read_rows(data, max_sheets=MAX_SHEETS, max_rows=MAX_ROWS, max_cols=40)
    except XlsxError as exc:
        raise ImportError_(str(exc))
    out_rows: List[Dict[str, Any]] = []
    errors: List[Dict[str, Any]] = []
    used: List[Dict[str, Any]] = []
    for title, rows in sheets:
        h, cols = _header(rows)
        if h < 0:
            continue
        carry = {k: "" for k in _CARRY}
        n = 0
        for i in range(h + 1, len(rows)):
            row = rows[i]
            rec = _record(row, cols, title, exact, kinds, carry)
            if rec is None:
                continue                              # blank / total line
            rec["row"] = i + 1
            if not rec["serialKey"] and not rec["assetTag"]:
                rec["errors"].append("Thiếu SN và asset tag")
            out_rows.append(rec)
            n += 1
            if len(out_rows) >= MAX_TOTAL:
                break
        used.append({"name": title, "category": category_of(title, "", exact), "rows": n})
        if len(out_rows) >= MAX_TOTAL:
            break
    if not used:
        raise ImportError_("Không tìm thấy bảng thiết bị: cần một dòng tiêu đề có cột SN (Serial) và các cột như ID, BRAND, MODEL, ASSET TAG.")
    # An asset tag typed on two devices (copy-paste in the list): those rows fall back to SN + ID as identity
    # so neither device is lost, and the tag is reported. Same identity still twice: the later row is refused.
    # Same serial under different tags: warning.
    tag_rows: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in out_rows:
        if r["assetTag"] and not r["errors"]:
            tag_rows[r["key"]].append(r)
    dup_tags = []
    for rs in tag_rows.values():
        if len(rs) > 1 and len({x["serialKey"] for x in rs}) == len(rs) and all(x["serialKey"] for x in rs):
            for x in rs:
                x["key"] = asset_key(x["category"], x["serial"], "", x["deviceId"])
            dup_tags.append({"assetTag": rs[0]["assetTag"], "rows": [f"{x['sheet']} dòng {x['row']} ({x['deviceId'] or x['serial']})" for x in rs]})
    first: Dict[str, Dict[str, Any]] = {}
    by_serial: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in out_rows:
        if r["errors"] and "Thiếu SN và asset tag" in r["errors"]:
            continue
        if r["key"] in first:
            f = first[r["key"]]
            r["errors"].append(f"Trùng {'asset tag' if r['assetTag'] else 'SN + ID'} với {f['sheet']} dòng {f['row']}")
            continue
        first[r["key"]] = r
        if r["serialKey"]:
            by_serial[r["serialKey"]].append(r)
    for r in out_rows:
        if r["errors"]:
            errors.append({"sheet": r["sheet"], "row": r["row"], "deviceId": r["deviceId"], "serial": r["serial"], "errors": r["errors"]})
    warnings = [{"serial": rs[0]["serial"], "rows": [f"{x['sheet']} dòng {x['row']} ({x['deviceId'] or x['assetTag']})" for x in rs]}
                for rs in by_serial.values() if len(rs) > 1]
    return {"rows": [r for r in out_rows if not r["errors"]], "errors": errors, "duplicateSerials": warnings,
            "duplicateTags": dup_tags, "sheets": used}


# ---------------------------------------------------------------- write
_COLS = {"category": "category", "business": "business_function", "bizType": "biz_type", "env": "env", "deviceId": "device_id",
         "brand": "brand", "model": "model", "serial": "serial", "serialKey": "serial_key", "assetTag": "asset_tag",
         "acquiredOn": "acquired_on", "location": "location", "qty": "qty", "removed": "removed", "notes": "notes", "sheet": "sheet"}


_PLACEMENT = ("rack_id", "u_start", "u_height", "power_w", "face", "feed")     # written by routers/racks.py only, never part of _COLS
_CARRIED = _PLACEMENT + ("parent_id", "slot", "vendor_id")                     # moved to the renamed row by a re-import


def _values(r: Dict[str, Any]) -> Dict[str, Any]:
    return {col: (r[f] if r[f] != "" else None) if isinstance(r[f], str) else r[f] for f, col in _COLS.items()}


def _norm_code(s: Any) -> str:
    return re.sub(r"\s+", "", str(s or "").upper())


def plan(db: Session, parsed: Dict[str, Any], mark_missing: bool) -> Dict[str, Any]:
    """Match each file row to a device: by asset_key (the import identity, never recomputed), else by the current
    asset tag when exactly one unmatched device has it (a tag generated in ICO survives the next import of an old file)."""
    every = db.query(DcAsset).all()
    cats = {s["category"] for s in parsed["sheets"]} | {r["category"] for r in parsed["rows"]}    # the file's own groups (before D12)
    by_key = {a.asset_key: a for a in every}
    by_tag, by_prev = defaultdict(list), defaultdict(list)
    for a in every:
        if a.asset_tag:
            by_tag[_norm_code(a.asset_tag)].append(a)
        if a.asset_tag_prev:
            by_prev[_norm_code(a.asset_tag_prev)].append(a)
    owners = _owners(every)
    matched: Dict[int, DcAsset] = {}
    used = set()
    for r in parsed["rows"]:
        if r["key"] in by_key:
            matched[id(r)] = by_key[r["key"]]
            used.add(by_key[r["key"]].id)
    for index in (by_tag, by_prev):                 # current tag first, then the tag the device had before ICO re-coded it
        for r in parsed["rows"]:
            if id(r) in matched or not r["assetTag"]:
                continue
            free = [a for a in index.get(_norm_code(r["assetTag"]), [])
                    if a.id not in used and not (r["serialKey"] and a.serial_key and r["serialKey"] != a.serial_key)]
            if len(free) == 1:
                matched[id(r)] = free[0]
                used.add(free[0].id)
    # Same SN + name, the device's identity not a tag (or the row has none): the file names another group, or the
    # row still carries a code that ICO replaced and whose old value was cleared.
    by_sn_name = defaultdict(list)
    for a in every:
        if a.id not in used and a.serial_key:
            by_sn_name[(a.serial_key, norm_text(a.device_id))].append(a)
    for r in parsed["rows"]:
        if id(r) in matched or not usable_serial(r["serialKey"]):
            continue
        free = [a for a in by_sn_name.get((r["serialKey"], norm_text(r["deviceId"])), [])
                if a.id not in used and (not r["assetTag"] or a.asset_key.startswith("sn:"))]
        if len(free) == 1:
            matched[id(r)] = free[0]
            used.add(free[0].id)
    new, upd, same, conflicts, kept = [], [], [], [], []
    in_file = {r["serialKey"] for r in parsed["rows"] if r["serialKey"]}
    for r in parsed["rows"]:
        a = matched.get(id(r))
        if a is not None:
            if a.disposed_on and not r["removed"]:
                r["removed"] = True                 # disposed in ICO: an older list still showing it does not revive it
            if r["category"] == "other":
                r["category"] = a.category          # a file that does not name the group does not undo the one chosen in ICO
            first_tag = a.asset_key[4:] if a.asset_key.startswith("tag:") else None
            if not r["assetTag"] or _norm_code(r["assetTag"]) in (_norm_code(a.asset_tag_prev), first_tag):
                r["assetTag"] = a.asset_tag or ""   # blank cell / the tag before ICO re-coded it / the import identity: keep the ICO tag
            elif a.asset_tag and a.asset_key.startswith("sn:") and _norm_code(r["assetTag"]) != _norm_code(a.asset_tag):
                # no tag identity: the file's code may be one ICO replaced and whose old value was cleared → keep, and say so
                kept.append({"sheet": r["sheet"], "row": r["row"], "deviceId": r["deviceId"], "fileTag": r["assetTag"], "tag": a.asset_tag})
                r["assetTag"] = a.asset_tag
            if not r["serial"] and a.serial_key not in in_file:     # a blank cell keeps what ICO holds, unless another row now has that SN
                r["serial"], r["serialKey"] = a.serial or "", a.serial_key or ""
            r["brand"], r["model"] = r["brand"] or a.brand or "", r["model"] or a.model or ""
            r["acquiredOn"] = r["acquiredOn"] or a.acquired_on
        vals = _values(r)
        changed = r["assetTag"] and not (a and _norm_code(r["assetTag"]) == _norm_code(a.asset_tag))
        hit = code_taken(owners, r["assetTag"], a.id if a else None) if changed else None
        if hit:                                     # a new code of another device (current / previous / identity): never a second holder;
            # a tag two devices already share (old lists) is left as it is
            conflicts.append({"sheet": r["sheet"], "row": r["row"], "deviceId": r["deviceId"], "assetTag": r["assetTag"],
                              "owner": hit.device_id or hit.asset_tag})
            continue
        if a is None:
            new.append(r)
        elif any(getattr(a, c) != v for c, v in vals.items()) or (r["kind"] and r["kind"] != a.kind):
            upd.append(r)
        else:
            same.append(r)
    missing = [a for a in every if a.id not in used and not a.removed and a.category in cats and a.sheet]
    # N5 (F5): a re-import that renames a device (new key, same serial) moves its rack position to the new row
    old_by_serial = defaultdict(list)
    for a in missing:
        old_by_serial[a.serial_key].append(a)
    new_serials = Counter(r["serialKey"] for r in new if r["serialKey"])
    parents = {i for (i,) in db.query(DcAsset.parent_id).filter(DcAsset.parent_id.in_([a.id for a in missing])).distinct()} if missing else set()
    in_capex = {i for (i,) in db.query(CapexAsset.asset_id).filter(CapexAsset.asset_id.in_([a.id for a in missing])).distinct()} if missing else set()
    carry = []
    for r in new:
        olds = old_by_serial[r["serialKey"]] if r["serialKey"] else []
        o = olds[0] if len(olds) == 1 else None
        if o and new_serials[r["serialKey"]] == 1 and (
                any(x is not None for x in (o.rack_id, o.power_w, o.parent_id, o.vendor_id)) or o.id in parents or o.id in in_capex):
            carry.append((r, o))
    return {"new": new, "update": upd, "same": same, "missing": missing, "markMissing": mark_missing, "matched": matched,
            "carry": carry, "conflicts": conflicts, "kept": kept}


def public_plan(parsed: Dict[str, Any], p: Dict[str, Any]) -> Dict[str, Any]:
    action = {id(r): "new" for r in p["new"]} | {id(r): "update" for r in p["update"]}
    errors = parsed["errors"] + [{"sheet": c["sheet"], "row": c["row"], "deviceId": c["deviceId"], "serial": "",
                                  "errors": [f"Asset tag trùng mã (cũ) của {c['owner']}"]} for c in p["conflicts"]] \
        + [{"sheet": k["sheet"], "row": k["row"], "deviceId": k["deviceId"], "serial": "",
            "errors": [f"Giữ mã {k['tag']} của ICO, file ghi {k['fileTag']}: nếu file đúng thì sửa ở form thiết bị"]} for k in p["kept"]]
    sample = [{"sheet": r["sheet"], "row": r["row"], "category": r["category"], "deviceId": r["deviceId"], "brand": r["brand"],
               "model": r["model"], "serial": r["serial"], "assetTag": r["assetTag"],
               "acquiredOn": r["acquiredOn"].isoformat() if r["acquiredOn"] else None, "removed": r["removed"],
               "action": action.get(id(r), "same")} for r in parsed["rows"]][:300]
    return {"sheets": parsed["sheets"], "counts": {"rows": len(parsed["rows"]), "new": len(p["new"]), "update": len(p["update"]),
            "same": len(p["same"]), "errors": len(errors), "missing": len(p["missing"]),
            "carryPlacement": len(p["carry"])},
            "rows": sample, "errors": errors[:200], "duplicateSerials": parsed["duplicateSerials"][:100],
            "duplicateTags": parsed["duplicateTags"][:100],
            "missing": [{"deviceId": a.device_id, "serial": a.serial, "assetTag": a.asset_tag} for a in p["missing"][:100]]}


def _repoint_capex(db: Session, old_id: int, new_id: int) -> None:
    """DX-6 (D9): the Capex links of a renamed device follow its new row (a link the new row already has is dropped)."""
    have = {(pid, role) for pid, role in db.query(CapexAsset.project_id, CapexAsset.role).filter(CapexAsset.asset_id == new_id)}
    for row in db.query(CapexAsset).filter(CapexAsset.asset_id == old_id).all():
        if (row.project_id, row.role) in have:
            db.delete(row)
        else:
            row.asset_id = new_id


def apply(db: Session, p: Dict[str, Any], username: str) -> Dict[str, int]:
    now = dt.datetime.utcnow()
    created = {}
    for r in p["new"]:
        created[r["key"]] = DcAsset(asset_key=r["key"], imported_at=now, updated_by=username, kind=r["kind"] or None, **_values(r))
        db.add(created[r["key"]])
    for r, old in p["carry"]:
        new_row = created[r["key"]]
        for c in _CARRIED:
            setattr(new_row, c, getattr(old, c))
            setattr(old, c, None)               # also without "mark missing": no phantom overlap from the old row
        db.flush()                              # new_row.id, and a child carried earlier, must be in the table for the repoint
        db.query(DcAsset).filter(DcAsset.parent_id == old.id).update({"parent_id": new_row.id}, synchronize_session="fetch")
        _repoint_capex(db, old.id, new_row.id)
    for r in p["update"]:
        a = p["matched"][id(r)]
        for c, v in _values(r).items():
            setattr(a, c, v)
        if r["kind"]:
            a.kind = r["kind"]
        a.imported_at, a.updated_by = now, username
    removed = 0
    if p["markMissing"]:
        for a in p["missing"]:
            a.removed, a.imported_at, a.updated_by = True, now, username
            removed += 1
    return {"new": len(p["new"]), "update": len(p["update"]), "same": len(p["same"]), "removed": removed}


# ---------------------------------------------------------------- age + coverage
def months_between(start: dt.date, today: dt.date) -> int:
    m = (today.year - start.year) * 12 + today.month - start.month
    if today.day < start.day:
        m -= 1
    return max(m, 0)


def age_text(months: Optional[int]) -> str:
    if months is None:
        return "—"
    y, m = divmod(months, 12)
    return f"{y} năm {m} tháng" if y and m else (f"{y} năm" if y else f"{m} tháng")


def age_bucket(months: Optional[int], limit: int) -> str:
    if months is None:
        return "unknown"
    if months <= 36:
        return "le3"
    return "ge5" if months >= limit else "3to5"


def opex_links(db: Session, keys: Iterable[str]) -> Dict[str, List[Dict[str, Any]]]:
    """serial key → Opex items whose device list has that serial (any spelling: spaces, case)."""
    from .spend.models import OpexAsset, OpexItem, SpendCategory, SpendVendor
    wanted = set(k for k in keys if k)
    out: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    if not wanted:
        return out
    q = (db.query(OpexAsset.serial, OpexItem, SpendCategory.grp, SpendCategory.name, SpendVendor.name)
         .join(OpexItem, OpexItem.id == OpexAsset.opex_id)
         .join(SpendCategory, SpendCategory.id == OpexItem.category_id)
         .outerjoin(SpendVendor, SpendVendor.id == OpexItem.vendor_id))
    for serial, o, grp, cat_name, vendor in q:
        k = serial_key(serial)
        if k in wanted and not any(x["id"] == o.id for x in out[k]):
            out[k].append({"id": o.id, "code": o.code, "title": o.title, "grp": grp, "category": cat_name, "vendor": vendor or "—",
                           "start": o.start_date, "end": o.end_date, "status": o.status, "contractRef": o.contract_ref, "amountGross": o.amount_gross,
                           "fiscalYear": o.fiscal_year, "vendorId": o.vendor_id})
    return out


LIVE_OPEX = ("active", "renewed")   # Opex statuses whose own term is in force (renewed = old term still running until its end)


def is_live(o: Dict[str, Any], today: dt.date) -> bool:
    """An `opex_links` item whose own term is in force today."""
    return o["status"] in LIVE_OPEX and o["start"] <= today <= o["end"]


def active_vendor_ids(links: List[Dict[str, Any]], today: dt.date, grps: Optional[Tuple[str, ...]] = None) -> set:
    """Vendors of the Opex items in force today (optionally only the given groups)."""
    return {o["vendorId"] for o in links if o.get("vendorId") and is_live(o, today) and (grps is None or o["grp"] in grps)}


def suggest_vendor(links: List[Dict[str, Any]], today: dt.date) -> Optional[int]:
    """The one vendor of the live hardware-warranty items, else of the live licence items; ambiguous (> 1) = None."""
    for g in ("hw_warranty", "license"):
        ids = active_vendor_ids(links, today, (g,))
        if ids:
            return next(iter(ids)) if len(ids) == 1 else None
    return None


def coverage(items: List[Dict[str, Any]], today: dt.date) -> Dict[str, Any]:
    """State of a group of Opex items for one device: active (covers today) / planned / expired / none."""
    live = [o for o in items if o["status"] != "stopped"]
    act = [o for o in live if o["start"] <= today <= o["end"]]
    if act:
        best = max(act, key=lambda o: o["end"])
        return {"state": "active", "end": best["end"], "item": best}
    fut = [o for o in live if o["start"] > today]
    if fut:
        best = min(fut, key=lambda o: o["start"])
        return {"state": "planned", "end": best["end"], "item": best}
    if items:
        best = max(items, key=lambda o: o["end"])
        return {"state": "expired", "end": best["end"], "item": best}
    return {"state": "none", "end": None, "item": None}


def evaluate(a: DcAsset, links: List[Dict[str, Any]], today: dt.date, limit: int, warn: int) -> Dict[str, Any]:
    months = months_between(a.acquired_on, today) if a.acquired_on else None
    hw = coverage([o for o in links if o["grp"] == "hw_warranty"], today)
    lic = coverage([o for o in links if o["grp"] == "license"], today)
    level, reasons = "ok", []

    def worse(lv: str) -> None:
        nonlocal level
        if LEVEL_RANK[lv] < LEVEL_RANK[level]:
            level = lv

    if a.removed:
        return {"months": months, "level": "ok", "reasons": [], "hw": hw, "lic": lic, "noData": False}
    kept = extended_until(a, today)
    if a.decision == "nocover" and kept is not None:
        # Kept on purpose without a warranty / license contract: no age or coverage signal until the review date.
        reasons.append("Không mua bảo hành" + (f" đến {kept.strftime('%m/%Y')}" if kept != dt.date.max else "")
                       + (f" — {DECISION_REASONS[a.decision_reason].lower()}" if a.decision_reason in DECISION_REASONS else ""))
        return {"months": months, "level": "ok", "reasons": reasons, "hw": hw, "lic": lic, "noData": False}
    if months is None:
        reasons.append("Thiếu ngày đưa vào sử dụng")
    elif months >= limit:
        # Kept in use on purpose (over budget, still good …) and still under HW warranty: THEO DÕI until review.
        worse("warn" if kept is not None and hw["state"] == "active" else "bad")
        reasons.append(f"Đã dùng {age_text(months)} (≥ {age_text(limit)})")
        if kept is not None:
            reasons.append("Dùng tiếp" + (f" đến {kept.strftime('%m/%Y')}" if kept != dt.date.max else "")
                           + (f" — {DECISION_REASONS[a.decision_reason].lower()}" if a.decision_reason in DECISION_REASONS else ""))
        elif a.decision == "replace":
            reasons.append("Đã quyết định thay thế")
        if hw["state"] != "active":
            worse("crit")
            reasons.append("Không còn bảo hành phần cứng" if hw["state"] == "expired" else
                           "Chưa ghép hợp đồng bảo hành phần cứng" if hw["state"] == "none" else "Bảo hành mới chưa bắt đầu")
    elif months >= warn:
        worse("warn")
        reasons.append(f"Đủ {age_text(limit)} vào {add_months(a.acquired_on, limit).strftime('%m/%Y')}")
    if hw["state"] == "expired" and months is not None and months < limit:
        worse("warn")
        reasons.append(f"Hết bảo hành phần cứng từ {hw['end'].strftime('%d/%m/%Y')}")
    if lic["state"] == "expired":
        worse("warn")
        reasons.append(f"Hết hạn license / firmware từ {lic['end'].strftime('%d/%m/%Y')}")
    # No start date and nothing else wrong: "ok" would claim a verdict nobody could give (level and Inbox stay as they were).
    return {"months": months, "level": level, "reasons": reasons, "hw": hw, "lic": lic, "noData": months is None and level == "ok"}


def _host_names(db: Session) -> Dict[str, Tuple[str, str]]:
    """short host name (lower) → (host name as collected, vcenterKey), for a link to the host card."""
    sp = db.begin_nested()
    try:
        from .services.entities import _latest
        hosts, _ = _latest(db)
        sp.commit()
    except Exception:  # noqa: BLE001 — inventory unavailable: no links, the list still works
        sp.rollback()
        logger.warning("Host names unavailable", exc_info=True)
        return {}
    return {str(h.get("host") or "").split(".")[0].lower(): (h["host"], h.get("vcenterKey") or "") for h in hosts if h.get("host")}


def _cov_public(c: Dict[str, Any], detail: bool) -> Dict[str, Any]:
    it = c["item"]
    out = {"state": c["state"], "endDate": c["end"].isoformat() if c["end"] else None}
    if detail and it:
        out.update(opexId=it["id"], code=it["code"], title=it["title"], vendor=it["vendor"], contractRef=it["contractRef"])
    return out


def row_name(x: Dict[str, Any]) -> str:
    """The name of a device on a line of a list or report; `x` = a row of `listing`."""
    return x["deviceId"] or x["assetTag"] or x["serial"] or f"#{x['id']}"


def listing(db: Session, today: dt.date, limit: int, warn: int, opex_detail: bool) -> Dict[str, Any]:
    assets = db.query(DcAsset).order_by(DcAsset.category, DcAsset.business_function, DcAsset.device_id).all()
    links = opex_links(db, (a.serial_key for a in assets))
    hosts = _host_names(db)
    kind_list = _prep_kinds(kinds(db))
    kind_name = {k["code"]: k for k in kind_list}
    labels = category_labels(db)
    sites, racks, by_name = site_ctx(db)
    rack_names = dict(db.query(DcRack.id, DcRack.name))
    removed_ids = {a.id for a in assets if a.removed}
    from .spend.capex import replacements
    swaps = replacements(db)                        # DX-6: other devices only, never a Capex code
    items = []
    vendors = db.query(SpendVendor.id, SpendVendor.name, SpendVendor.active).all() if opex_detail else []
    names = {v.id: v.name for v in vendors}
    summary = {"total": 0, "removed": 0, "transferred": 0, "noCover": 0, "ge5": 0, "3to5": 0, "le3": 0, "unknown": 0, "crit": 0, "bad": 0, "warn": 0,
               "hwActive": 0, "hwNone": 0, "hwExpired": 0, "licActive": 0, "linked": 0, "live": 0, "noData": 0}
    for a in assets:
        lk = links.get(a.serial_key or "", [])
        suggested = None if a.kind else suggest_kind(a, kind_list)
        ev = evaluate(a, lk, today, limit, warn)
        bucket = age_bucket(ev["months"], limit)
        comp = is_component(a, a.parent_id in removed_ids)
        kept = extended_until(a, today)
        if comp:                                    # D51: age / warranty follow the parent; not a device of its own in the totals
            ev = {**ev, "level": "ok", "reasons": ["Tuổi, bảo hành theo thiết bị cha"], "noData": False}
        elif a.removed:
            summary["removed"] += 1
            summary["transferred"] += bool(a.disposed_on) and a.exit_kind == "transfer"
        else:
            summary["total"] += a.qty or 1
            summary[bucket] += a.qty or 1
            summary["live"] += 1
            summary["noData"] += ev["noData"]
            if ev["level"] != "ok":
                summary[ev["level"]] += 1
            summary["hwActive" if ev["hw"]["state"] == "active" else "hwExpired" if ev["hw"]["state"] == "expired" else "hwNone"] += 1
            summary["licActive"] += ev["lic"]["state"] == "active"
            summary["linked"] += bool(lk)
            summary["noCover"] += a.decision == "nocover" and kept is not None
        hv = hosts.get((a.device_id or "").split(".")[0].lower()) if a.category == "server" else None
        site_code, site_from = site_code_of(a, sites, racks, by_name)
        items.append({
            "siteId": a.site_id, "siteCode": site_code, "siteFrom": site_from,
            "rackId": a.rack_id, "rackName": rack_names.get(a.rack_id), "uStart": a.u_start, "uHeight": a.u_height, "face": a.face,
            "rackText": f"{rack_names.get(a.rack_id)} · {slot_text({'uStart': a.u_start, 'uHeight': a.u_height, 'face': a.face})}"
            if a.rack_id else None,
            "powerW": a.power_w,
            "id": a.id, "category": a.category, "categoryLabel": labels.get(a.category, a.category), "business": a.business_function,
            "bizType": a.biz_type, "env": a.env, "deviceId": a.device_id, "brand": a.brand, "model": a.model, "serial": a.serial,
            "assetTag": a.asset_tag, "acquiredOn": a.acquired_on.isoformat() if a.acquired_on else None, "location": a.location,
            "qty": a.qty, "removed": a.removed, "notes": a.notes, "sheet": a.sheet, "manual": not a.sheet,
            "parentId": a.parent_id, "slot": a.slot, "component": comp,
            "kind": a.kind, "kindName": kind_name[a.kind]["name"] if a.kind in kind_name else None,
            "kindGroup": kind_name[a.kind]["grp"] if a.kind in kind_name else None, "assetTagPrev": a.asset_tag_prev,
            "suggestedKind": suggested, "draw": draw_kind(a.kind or suggested, a.category, kind_name),
            "updatedBy": a.updated_by, "decision": decision_public(a),
            "kept": kept is not None, "keptUntil": kept.isoformat() if kept is not None and kept != dt.date.max else None,
            "disposedOn": a.disposed_on.isoformat() if a.disposed_on else None,
            "ageMonths": ev["months"], "ageText": age_text(ev["months"]), "ageBucket": bucket,
            "limitDate": add_months(a.acquired_on, limit).isoformat() if a.acquired_on else None,
            "level": ev["level"], "reasons": ev["reasons"], "noData": ev["noData"],
            "levelText": (EXIT_DONE.get(a.exit_kind or "dispose", "Đã thanh lý") if a.disposed_on else "Đã thanh lý")
            if a.removed else "Thành phần" if comp else LEVEL_TEXT[ev["level"]],
            "exitKind": (a.exit_kind or "dispose") if a.disposed_on else None,
            "hw": _cov_public(ev["hw"], opex_detail), "license": _cov_public(ev["lic"], opex_detail),
            "host": hv[0] if hv else None, "vcenterKey": hv[1] if hv else None,
            **swaps.get(a.id, {"replacedBy": [], "replaces": []}),
        })
        if opex_detail:
            vid, act = a.vendor_id, active_vendor_ids(lk, today)
            sug = None if vid or a.removed or comp else suggest_vendor(lk, today)
            items[-1].update(vendorId=vid, vendorName=names.get(vid),
                             suggestedVendor={"id": sug, "name": names.get(sug)} if sug else None,
                             vendorMismatch=", ".join(sorted(names[i] for i in act if i in names)) if vid and act and vid not in act else None)
    items.sort(key=lambda x: (x["removed"], LEVEL_RANK[x["level"]], -(x["ageMonths"] or -1)))
    summary["level"] = fleet_level(summary)
    return {"items": items, "summary": summary, "limitMonths": limit, "warnMonths": warn, "opexDetail": opex_detail,
            "today": today.isoformat(),
            "vendors": [{"id": v.id, "name": v.name, "active": v.active} for v in vendors] if opex_detail else None}


# ---------------------------------------------------------------- devices past the age limit: report + recommendation
HW_STATE_TEXT = {"active": "Còn hiệu lực", "planned": "Chưa bắt đầu", "expired": "Đã hết hạn", "none": "Chưa ghép hợp đồng"}
PRIORITY_TEXT = {"must": "Bắt buộc", "should": "Nên có", "review": "Xem lại khi đến hạn"}
_PRIORITY_RANK = {"must": 0, "should": 1, "review": 2}


def _dmy(iso: Optional[str]) -> str:
    return dt.date.fromisoformat(iso).strftime("%d/%m/%Y") if iso else ""


def recommend(item: Dict[str, Any], today: dt.date) -> Dict[str, str]:
    """Recommendation for one `listing()` item past the age limit → {priority, priorityText, action, text}.
    Same rule as `plan_suggestions`: "must" whenever there is no HW warranty in force today (hw state != active, "planned"
    included — `evaluate` makes it VƯỢT NGƯỠNG too), "should" otherwise. A kept device (extend / nocover) before its review
    date is "review", unless extend lacks a warranty.
    action = what has to be decided (dc_aged_mail.ACTIONS): "none" and a live Dell warranty are "verify", not "replace"."""
    hw, hw_end = item["hw"]["state"], item["hw"]["endDate"]
    d = item.get("decision") or {}
    dec = d.get("decision")
    why = f" — {d['reasonLabel'].lower()}" if d.get("reasonLabel") else ""
    until = f" đến {item['keptUntil'][5:7]}/{item['keptUntil'][:4]}" if item.get("keptUntil") else ""
    tail = {"expired": f"hết bảo hành từ {_dmy(hw_end)}", "none": "chưa ghép hợp đồng bảo hành",
            "planned": "bảo hành mới chưa bắt đầu", "active": f"còn bảo hành đến {_dmy(hw_end)}"}[hw]
    kept = item.get("kept") and dec in KEEP_DECISIONS
    dell = item.get("dellEnd")
    dell = dell if hw != "active" and dell and dell >= today.isoformat() else None
    prio = "review" if kept and (dec == "nocover" or hw == "active") else "must" if hw != "active" else "should"
    if kept and dec == "nocover":
        action = "keep"
        text = f"Dùng tiếp, không mua bảo hành{until}{why}; xem lại khi đến hạn"
    elif kept:
        action = "keep" if hw in ("active", "planned") else "verify" if dell or hw == "none" else "warranty"
        text = f"Dùng tiếp{until}{why}; xem lại khi đến hạn" if hw == "active" else f"Dùng tiếp{until} — " + {
            "keep": tail, "verify": "đối chiếu bảo hành trước khi mua / gia hạn", "warranty": "cần mua / gia hạn bảo hành phần cứng"}[action]
    elif dec == "replace":
        action = "replace"
        text = f"Thay thế (đã quyết định); {tail}"
    elif dec in KEEP_DECISIONS:            # review date passed
        action = "decide"
        text = f"Quá hạn xem lại từ {_dmy(d.get('until'))} — quyết định lại; {tail}"
    elif hw == "expired" and dell:
        action, text = "verify", f"Đối chiếu bảo hành trước khi thay thế (hết bảo hành từ {_dmy(hw_end)})"
    else:
        action = {"active": "plan", "expired": "replace", "none": "verify", "planned": "plan"}[hw]
        text = {"active": f"Lên kế hoạch thay thế trước khi hết bảo hành {_dmy(hw_end)}, hoặc quyết định dùng tiếp",
                "expired": f"Thay thế, đưa vào Kế hoạch năm sau (hết bảo hành từ {_dmy(hw_end)})",
                "none": "Ghép hợp đồng bảo hành hoặc thay thế", "planned": "Bảo hành mới chưa bắt đầu — lên kế hoạch thay thế"}[hw]
    if dell:
        text += f". Dell còn bảo hành đến {_dmy(dell)}, chưa ghép Opex"
    return {"priority": prio, "priorityText": PRIORITY_TEXT[prio], "action": action, "text": text}


def aged_report(db: Session, today: dt.date, limit: int, warn: int, opex_detail: bool) -> Dict[str, Any]:
    """One source of numbers for the "devices in use past the age limit" PDF / Excel: every device that is not
    disposed, not a component and has age ≥ limit, with the recommendation. Counts are by quantity."""
    from .hardware.warranty import dell_coverage
    lst = listing(db, today, limit, warn, opex_detail)
    rows = [x for x in lst["items"] if not x["removed"] and not x["component"] and x["ageMonths"] is not None and x["ageMonths"] >= limit]
    keys = [norm_serial(x["serial"]) for x in rows]
    dell = dell_coverage(db, set(keys) - {""})
    for x, key in zip(rows, keys):
        c = dell.get(key)
        x["dellEnd"] = c["end"].isoformat() if c else None
        x["recommend"] = recommend(x, today)
    rows.sort(key=lambda x: (_PRIORITY_RANK[x["recommend"]["priority"]], -x["ageMonths"], x["deviceId"] or ""))
    q = lambda x: x["qty"] or 1  # noqa: E731
    kp = {"devices": sum(map(q, rows)), "rows": len(rows), "noHw": sum(q(x) for x in rows if x["hw"]["state"] != "active"),
          "oldestMonths": max((x["ageMonths"] for x in rows), default=None)}
    for p in PRIORITY_TEXT:
        kp[p] = sum(q(x) for x in rows if x["recommend"]["priority"] == p)
    cats: Dict[str, Dict[str, Any]] = {}
    for x in rows:
        c = cats.setdefault(x["category"], {"category": x["category"], "label": x["categoryLabel"], "devices": 0, "must": 0, "should": 0,
                                            "review": 0, "oldestMonths": 0})
        c["devices"] += q(x)
        c[x["recommend"]["priority"]] += q(x)
        c["oldestMonths"] = max(c["oldestMonths"], x["ageMonths"])
    return {"today": lst["today"], "limitMonths": limit, "opexDetail": opex_detail, "items": rows, "unknown": lst["summary"]["unknown"],
            "kpis": kp, "byCategory": sorted(cats.values(), key=lambda c: -c["devices"])}


# ---------------------------------------------------------------- catalogue: devices + racks
COVER_TEXT = {**HW_STATE_TEXT, "nocover": "Không mua bảo hành"}


def cover_of(x: Dict[str, Any]) -> str:
    """Hardware warranty state of a `listing` row (key of COVER_TEXT): kept on purpose without a warranty ≠ expired."""
    return "nocover" if x["kept"] and (x["decision"] or {}).get("decision") == "nocover" and x["hw"]["state"] != "active" else x["hw"]["state"]


def catalog(db: Session, now: dt.datetime, limit: int, warn: int, site: Any = None) -> Dict[str, Any]:
    """One source of numbers for "Danh mục thiết bị và tủ rack" (PDF / Excel): `listing` rows in use joined with the racks of
    `racks.service.report` (`site` as there). A placed device belongs to the site of its rack, the others to their `siteCode`, so
    the sites and "none" add up to the whole list. Counts are by quantity. Never carries Opex contract codes."""
    from .racks import draw, service as rack_service
    from .racks.text import partner_text, u_text
    rep = rack_service.report(db, now, site)
    lst = listing(db, rep["today"], limit, warn, False)
    rack_code = {rid: code for rid, code in db.query(DcRack.id, DcSite.code).outerjoin(DcSite, DcSite.id == DcRack.site_id)}
    power = {d["uid"]: d["powerW"] for r in rep["racks"] for d in r["devices"]}
    by_code = rep["site"] and rep["site"]["code"]
    rows, no_site = [], 0
    for x in lst["items"]:
        if x["removed"] or x["component"]:
            continue
        qty = x["qty"] = x["qty"] or 1
        placed = x["rackId"] is not None
        if placed:
            x["siteCode"] = rack_code[x["rackId"]]
        unknown = x["siteCode"] is None
        no_site += qty if unknown else 0
        if site == "none" and not unknown or isinstance(site, int) and x["siteCode"] != by_code:
            continue
        x.update(name=row_name(x), placed=placed, uText=u_text(x),
                 powerW=power.get(f"a{x['id']}", x["powerW"]),
                 cover=cover_of(x))
        rows.append(x)
    order = list(draw.TYPES)
    rows.sort(key=lambda x: (order.index(x["draw"]), not x["placed"], x["rackName"] or "", -(x["uStart"] or 0), x["name"]))
    q = lambda xs: sum(x["qty"] for x in xs)  # noqa: E731
    types = []
    for t in order:
        xs = [x for x in rows if x["draw"] == t]
        if not xs:
            continue
        aged = [x for x in xs if x["ageMonths"] is not None]
        types.append({"type": t, "label": draw.TYPES[t][0], "devices": q(xs), "u": sum(x["uHeight"] or 0 for x in xs if f"a{x['id']}" in power),   # as the racks: a lot is not drawn
                      
                      "powerW": sum((x["powerW"] or 0) * x["qty"] for x in xs), "missingPower": q(x for x in xs if x["powerW"] is None),
                      "avgMonths": sum(x["ageMonths"] * x["qty"] for x in aged) / q(aged) if aged else None,
                      "ge5": q(x for x in xs if x["ageBucket"] == "ge5"), "unknownAge": q(x for x in xs if x["ageMonths"] is None),
                      **{c: q(x for x in xs if x["cover"] == c) for c in COVER_TEXT}})
    live = {"crit": sum(x["level"] == "crit" for x in rows), "ge5": sum(t["ge5"] for t in types), "warn": sum(x["level"] == "warn" for x in rows),
            "noData": sum(x["noData"] for x in rows), "live": len(rows)}
    return {"today": rep["today"], "limitMonths": limit, "site": rep["site"], "racks": rep["racks"], "items": rows, "types": types,
            "level": fleet_level(live), "noSite": no_site if isinstance(site, int) else 0,
            "kpis": {"devices": q(rows), "racks": rep["kpis"]["racks"], "freeU": rep["kpis"]["freeU"], "ge5": live["ge5"], "partnerText": partner_text(rep["kpis"]),
                     "unplaced": q(x for x in rows if not x["placed"]), "unknownAge": sum(t["unknownAge"] for t in types),
                     **{c: sum(t[c] for t in types) for c in COVER_TEXT}}}


# ---------------------------------------------------------------- lifecycle decision (thay thế / dùng tiếp)
DECISIONS = {"replace": "Thay thế", "extend": "Dùng tiếp, gia hạn Opex", "nocover": "Dùng tiếp, không mua bảo hành"}
KEEP_DECISIONS = ("extend", "nocover")          # kept in use instead of replaced
# Leaving the Data Center (removed from alerts and plans, with a date); stored in disposed_on + exit_kind.
EXITS = {"dispose": "Thanh lý", "transfer": "Luân chuyển cho HN"}
WIPES = {"overwrite": "Ghi đè dữ liệu", "degauss": "Khử từ", "destroy": "Phá huỷ ổ đĩa", "none": "Không có ổ lưu dữ liệu"}
EXIT_DONE = {"dispose": "Đã thanh lý", "transfer": "Đã luân chuyển HN"}
DECISION_REASONS = {"budget": "Vượt ngân sách", "good": "Thiết bị còn tốt", "support": "Hãng còn hỗ trợ",
                    "project": "Chờ dự án / chuyển đổi khác", "other": "Lý do khác"}


def extended_until(a: DcAsset, on: dt.date) -> Optional[dt.date]:
    """The review date when the device is kept in use ("extend" / "nocover") on day `on`, else None.
    No review date = kept until changed: date.max."""
    if a.decision not in KEEP_DECISIONS:
        return None
    until = a.decision_until or dt.date.max
    return until if until >= on else None


def kept_without_cover(a: DcAsset, on: dt.date) -> bool:
    """Kept in use on purpose without a hardware warranty on day `on`."""
    return a.decision == "nocover" and extended_until(a, on) is not None


def decision_public(a: DcAsset) -> Optional[Dict[str, Any]]:
    if a.disposed_on:
        kind = a.exit_kind if a.exit_kind in EXITS else "dispose"
        return {"decision": kind, "label": EXITS[kind], "reason": None, "reasonLabel": "", "note": a.decision_note,
                "until": a.disposed_on.isoformat(), "by": a.decision_by,
                "at": a.decision_at.isoformat() if a.decision_at else None,
                "wipedOn": a.wiped_on.isoformat() if a.wiped_on else None, "wipeMethod": a.wipe_method, "wipeRef": a.wipe_ref,
                "wipeLabel": WIPES.get(a.wipe_method)}
    if not a.decision:
        return None
    return {"decision": a.decision, "label": DECISIONS[a.decision], "reason": a.decision_reason,
            "reasonLabel": DECISION_REASONS.get(a.decision_reason or "", ""), "note": a.decision_note,
            "until": a.decision_until.isoformat() if a.decision_until else None, "by": a.decision_by,
            "at": a.decision_at.isoformat() if a.decision_at else None}


def _clear_exit(a: DcAsset) -> None:
    a.disposed_on = a.exit_kind = a.wiped_on = a.wipe_method = a.wipe_ref = None


def _wipe(d: Dict[str, Any], today: dt.date) -> Tuple[Optional[dt.date], Optional[str], Optional[str]]:
    """(day, method, minutes) of the data wipe; all None = not recorded yet."""
    method = d.get("wipeMethod") or None
    if method is None:
        return None, None, None
    if method not in WIPES:
        raise ImportError_("Cách xoá dữ liệu không hợp lệ.")
    if method == "none":
        return None, method, None
    on, ok = parse_date(d.get("wipedOn"))
    if not ok or on is None or on > today:
        raise ImportError_("Ngày xoá dữ liệu không hợp lệ hoặc ở tương lai.")
    ref = _text(d.get("wipeRef"))[:255]
    if not ref:
        raise ImportError_("Cần số biên bản xoá dữ liệu.")
    return on, method, ref


def set_decision(db: Session, assets: List[DcAsset], d: Dict[str, Any], username: str) -> int:
    """Record the decision for the devices (None / "" clears it). Keeping a device needs a reason. "dispose"
    (Thanh lý) and "transfer" (Luân chuyển cho HN) mark the devices removed on `until` (default today); any other
    choice brings such a device back into use."""
    decision = d.get("decision") or None
    if decision not in (None, *EXITS, *DECISIONS):
        raise ImportError_("Quyết định không hợp lệ.")
    reason = d.get("reason") or None
    if decision in KEEP_DECISIONS and reason not in DECISION_REASONS:
        raise ImportError_("Chọn lý do dùng tiếp (vượt ngân sách, còn tốt …).")
    until, ok = parse_date(d.get("until"))
    if not ok:
        raise ImportError_("Ngày xem lại không hợp lệ.")
    note = _text(d.get("note"))[:500] or None
    now = dt.datetime.utcnow()
    if decision in EXITS:
        from .spend.fiscal import today_vn
        wipe = _wipe(d, today_vn()) if "wipeMethod" in d else None      # not sent = a record already there stays
        for a in assets:
            a.removed, a.disposed_on, a.exit_kind = True, until or today_vn(), decision
            if wipe:
                a.wiped_on, a.wipe_method, a.wipe_ref = wipe
            a.decision = a.decision_reason = a.decision_until = None
            a.decision_note, a.decision_by, a.decision_at = note, username, now
        return len(assets)
    for a in assets:
        if a.disposed_on:                           # undo a disposal / transfer made in ICO
            a.removed = False
            _clear_exit(a)
        a.decision = decision
        a.decision_reason = reason if decision else None
        a.decision_note = note if decision else None
        a.decision_until = until if decision in KEEP_DECISIONS else None
        a.decision_by, a.decision_at = (username, now) if decision else (None, None)
    return len(assets)


def group_of(db: Session, asset_id: int, year_end: dt.date, limit: Optional[int] = None) -> List[DcAsset]:
    """Devices of the plan line whose sourceId is `asset_id`: same category + business function, in use for
    `limit` months by `year_end`, not removed."""
    from .config import get_settings
    limit = limit or get_settings().asset_age_limit_months
    a = db.get(DcAsset, asset_id)
    if a is None:
        return []
    biz = (a.business_function or "").strip()
    return [x for x in exclude_components(db.query(DcAsset).filter(DcAsset.category == a.category, DcAsset.removed.is_(False),
                                                                   DcAsset.acquired_on.isnot(None)))
            if (x.business_function or "").strip() == biz and add_months(x.acquired_on, limit) <= year_end]


# ---------------------------------------------------------------- budget plan (Kế hoạch năm sau)
CATEGORY_CODES = {"server": "HW_SERVER", "storage": "HW_STORAGE", "network": "HW_NETWORK"}
_DETAIL_MAX = 1000


def _clip(s: str) -> str:
    return s if len(s) <= _DETAIL_MAX else s[:_DETAIL_MAX - 1] + "…"


def _models(assets: List[DcAsset]) -> Dict[str, int]:
    models: Dict[str, int] = defaultdict(int)
    for a in assets:
        models[f"{a.brand or ''} {a.model or ''}".strip() or "—"] += a.qty or 1
    return dict(sorted(models.items(), key=lambda x: (-x[1], x[0])))


def plan_suggestions(db: Session, year_start: dt.date, year_end: dt.date,
                     limit: Optional[int] = None) -> List[Dict[str, Any]]:
    """Suggestions of Kế hoạch năm sau from the Data Center devices in use for at least `limit` months by the end
    of the fiscal year, one line per (category, business function); sourceId = smallest device id of the group.

    * replace (Capex) — devices to replace. Priority must when one is already past the limit at the start of
      the year without an active HW warranty. Start = when the first device reaches the limit (or its review
      date when it was kept in use until inside the year).
    * extend (Opex) — devices kept in use the whole year ("Dùng tiếp": over budget, still good …) that have no
      HW warranty Opex to renew; those with one get the usual Gia hạn line from that Opex.
    No price is known: the amount is typed in the plan."""
    from .config import get_settings
    from .spend.fiscal import today_vn
    from .spend.models import SpendCategory
    limit = limit or get_settings().asset_age_limit_months
    rows = [a for a in exclude_components(db.query(DcAsset).filter(DcAsset.removed.is_(False), DcAsset.acquired_on.isnot(None)))
            if add_months(a.acquired_on, limit) <= year_end]
    if not rows:
        return []
    cats = [c for c in db.query(SpendCategory).filter(SpendCategory.active.is_(True)).order_by(SpendCategory.sort_order, SpendCategory.id)]
    if not cats:
        return []
    by_code = {c.code: c.id for c in cats}
    fallback = by_code.get("OTHER", cats[0].id)
    today = today_vn()
    labels = category_labels(db)
    links = opex_links(db, (a.serial_key for a in rows))
    hw_items = lambda a: [o for o in links.get(a.serial_key or "", []) if o["grp"] == "hw_warranty"]  # noqa: E731
    replace: Dict[Tuple[str, str], List[Tuple[DcAsset, dt.date]]] = defaultdict(list)
    extend: Dict[Tuple[str, str], List[DcAsset]] = defaultdict(list)
    for a in rows:
        key = (a.category, (a.business_function or "").strip())
        due = add_months(a.acquired_on, limit)
        kept = extended_until(a, year_start)
        if kept is not None and kept >= year_end:
            if a.decision == "extend" and not any(o["status"] != "stopped" for o in hw_items(a)):
                extend[key].append(a)                # kept all year, nothing to renew: plan a new warranty Opex
            continue
        if kept is not None:                         # kept until a date inside the year: replace after it
            due = max(due, kept + dt.timedelta(days=1))
        replace[key].append((a, due))
    out = []
    for (cat, business), pairs in replace.items():
        pairs.sort(key=lambda p: (p[1], p[0].device_id or ""))
        assets = [a for a, _ in pairs]
        n = sum(a.qty or 1 for a in assets)
        must = any(d <= year_start and coverage(hw_items(a), today)["state"] != "active" for a, d in pairs)
        parts = []
        for a, d in pairs:
            when = f"đến hạn {d.strftime('%m/%Y')}" if d > year_start else age_text(months_between(a.acquired_on, year_start))
            parts.append(f"{a.device_id or a.asset_tag or a.serial} (SN {a.serial or '—'}, {when})")
        models = _models(assets)
        detail = ", ".join(f"{q} × {m}" for m, q in models.items()) + f". Dùng từ {age_text(limit)}: " + "; ".join(parts)
        what = f"{n} × {next(iter(models))}" if len(models) == 1 else f"{n} thiết bị {labels.get(cat, cat).lower()}"
        out.append({"kind": "capex", "source": "replace", "sourceId": min(a.id for a in assets), "sourceCode": f"{n} thiết bị",
                    "categoryId": by_code.get(CATEGORY_CODES.get(cat, ""), fallback), "vendorId": None, "costCenterId": None,
                    "title": (f"Thay thế {what}" + (f" — {business}" if business else ""))[:255],
                    "startDate": min(max(pairs[0][1], year_start), year_end), "terms": 1, "baseNet": 0,
                    "vatPct": Decimal(10), "detail": _clip(detail), "priority": "must" if must else "should",
                    "planAssets": [{"serial": a.serial, "description": REPLACE_ASSET, "assetId": a.id} for a in assets]})
    for (cat, business), assets in extend.items():
        assets.sort(key=lambda a: (a.acquired_on, a.device_id or ""))
        n = sum(a.qty or 1 for a in assets)
        reasons = sorted({DECISION_REASONS.get(a.decision_reason or "", "") for a in assets} - {""})
        parts = [f"{a.device_id or a.asset_tag or a.serial} (SN {a.serial or '—'}, "
                 f"{age_text(months_between(a.acquired_on, year_start))})" for a in assets]
        detail = (", ".join(f"{q} × {m}" for m, q in _models(assets).items()) + ". Không thay"
                  + (f" ({', '.join(reasons).lower()})" if reasons else "") + ", chưa có Opex bảo hành: " + "; ".join(parts))
        out.append({"kind": "opex", "source": "extend", "sourceId": min(a.id for a in assets), "sourceCode": f"{n} thiết bị",
                    "categoryId": by_code.get(CATEGORY_CODES.get(cat, ""), fallback), "vendorId": None, "costCenterId": None,
                    "title": (f"Gia hạn bảo hành {n} thiết bị {labels.get(cat, cat).lower()} dùng tiếp"
                              + (f" — {business}" if business else ""))[:255],
                    "startDate": year_start, "terms": 1, "baseNet": 0, "vatPct": Decimal(10), "detail": _clip(detail),
                    "priority": "must",
                    "planAssets": [{"serial": a.serial, "description": EXTEND_ASSET} for a in assets if a.serial]})
    out.sort(key=lambda s: (s["source"], s["priority"] != "must", s["startDate"], s["title"]))
    return out


def plan_line_asset_ids(db: Session, lines: Iterable[Any]) -> Tuple[Dict[int, List[int]], Dict[int, int]]:
    """DX-6 (D2): devices of plan lines from their frozen `plan_assets`, one dc_assets query for all lines.
    An element's `assetId` wins while the device still exists, unless that row is decommissioned and its usable serial
    has exactly one live row (re-import rename); otherwise its usable serial, preferring live devices — none or several
    left = not matched. Returns ({line id: [asset id]}, {line id: elements not matched})."""
    parsed = {l.id: json.loads(l.plan_assets) for l in lines if l.plan_assets}
    ids = {e["assetId"] for els in parsed.values() for e in els if isinstance(e.get("assetId"), int)}
    keys = {k for els in parsed.values() for e in els if (k := usable_serial(e.get("serial")))}
    found = db.query(DcAsset.id, DcAsset.serial_key, DcAsset.removed).filter(or_(DcAsset.id.in_(ids or [-1]), DcAsset.serial_key.in_(keys or [""]))).all()
    removed = {i: bool(r) for i, _k, r in found}
    by_key: Dict[str, List[int]] = defaultdict(list)
    for i, k, r in found:
        by_key[k].append(i)
    out: Dict[int, List[int]] = {}
    skipped: Dict[int, int] = {}
    for lid, els in parsed.items():
        got: List[int] = []
        for e in els:
            cands = by_key.get(usable_serial(e.get("serial")), [])
            live = [i for i in cands if not removed[i]]
            hit = e.get("assetId") if e.get("assetId") in removed else None
            if hit is None or (removed[hit] and len(live) == 1):
                # a re-import rename keeps the old row as removed: follow the one live row with the same serial
                live = live or cands
                hit = live[0] if len(live) == 1 else hit
            if hit is None:
                skipped[lid] = skipped.get(lid, 0) + 1
            elif hit not in got:
                got.append(hit)
        out[lid] = got
    return out, skipped


def extend_serials(db: Session, asset_id: int, year_start: dt.date, year_end: dt.date) -> List[str]:
    """Serials of an "extend" plan line saved before plan_assets existed (recomputed at apply time)."""
    return [a.serial for a in group_of(db, asset_id, year_end)
            if a.serial and a.decision == "extend" and (extended_until(a, year_start) or dt.date.min) >= year_end]


# ---------------------------------------------------------------- device groups (Nhóm thiết bị)
def _builtin_categories() -> List[Dict[str, Any]]:
    return [{"code": c, "name": n, "builtin": True} for c, n in BUILTIN_CATEGORIES]


def categories(db: Session) -> List[Dict[str, Any]]:
    """Built-in groups in display order, then the admin-defined ones by name."""
    rows = [r for r in db.query(AppSetting).filter(AppSetting.key.startswith(CATEGORY_PREFIX, autoescape=True))]
    custom = sorted(({"code": r.key[len(CATEGORY_PREFIX):], "name": r.value or r.key[len(CATEGORY_PREFIX):], "builtin": False} for r in rows),
                    key=lambda c: (norm_text(c["name"]), c["code"]))
    return _builtin_categories() + custom


def category_labels(db: Session) -> Dict[str, str]:
    return {c["code"]: c["name"] for c in categories(db)}


def save_category(db: Session, code: str, name: str, create: bool) -> Dict[str, Any]:
    code = _text(code).lower()
    if not _CAT_CODE_RX.fullmatch(code):
        raise ImportError_("Mã nhóm gồm 1–16 ký tự a–z, 0–9, _.")
    if code in RESERVED_CODES:
        raise ImportError_("Mã này dành cho nhóm dựng sẵn, chọn mã khác." if create else "Không sửa được nhóm dựng sẵn.")
    name = _text(name)
    if not 1 <= len(name) <= 64:
        raise ImportError_("Tên nhóm dài 1–64 ký tự.")
    taken = {c["code"]: norm_text(c["name"]) for c in categories(db)}
    if create and code in taken:
        raise ImportError_(f"Nhóm {code} đã có.")
    if not create and code not in taken:
        raise ImportError_("Không có nhóm thiết bị này.")
    if any(c != code and (norm_text(name) in (n, norm_text(c)) or norm_text(code) == n) for c, n in taken.items()):
        raise ImportError_("Đã có nhóm trùng tên hoặc mã.")
    db.merge(AppSetting(key=CATEGORY_PREFIX + code, value=name))
    db.flush()
    return {"code": code, "name": name, "builtin": False}


def delete_category(db: Session, code: str) -> None:
    code = _text(code).lower()
    if code in RESERVED_CODES:
        raise ImportError_("Không xoá được nhóm dựng sẵn.")
    row = db.get(AppSetting, CATEGORY_PREFIX + code)
    if row is None:
        raise ImportError_("Không có nhóm thiết bị này.")
    n, k = db.query(DcAsset).filter(DcAsset.category == code).count(), db.query(DcAssetKind).filter(DcAssetKind.category == code).count()
    if n or k:
        raise KindInUse(f"Nhóm đang dùng cho {n} thiết bị và {k} loại thiết bị.")
    db.delete(row)
    db.flush()


def clear_prev_tags(db: Session, username: str, asset_id: Optional[int] = None) -> List[List[Any]]:
    """Drop the old code (asset_tag_prev) of one device or of all; returns [id, device, old code] for the audit."""
    q = db.query(DcAsset).filter(DcAsset.asset_tag_prev.isnot(None), DcAsset.asset_tag_prev != "")
    if asset_id is not None:
        q = q.filter(DcAsset.id == asset_id)
    cleared = []
    for a in q.order_by(DcAsset.id):
        cleared.append([a.id, a.device_id, a.asset_tag_prev])
        a.asset_tag_prev, a.updated_by = None, username
    return cleared


# ---------------------------------------------------------------- device kinds (Loại thiết bị)
_KIND_SEED = (
    ("LB", "Load Balancer", "NET", "network", "load balance,load balancer,lb,f5"),
    ("RT", "Router", "NET", "network", "router"),
    ("SW", "Switch", "NET", "network", "switch,layer 2,layer 3,l2,l3"),
    ("FW", "Firewall", "SEC", "network", "firewall,fw"),
    ("SR", "Server", "SYS", "server", "server,may chu"),
    ("ST", "Storage", "SYS", "storage", "storage,luu tru,san,nas"),
    ("AP", "Access Point", "NET", "network", "access point,ap,wap,wifi,ap wifi"),
    ("WC", "Wireless Controller", "NET", "network", "wireless controller,wlc"),
    ("AC", "Access Control", "SEC", "other", "access control,kiem soat ra vao"),
)
DEFAULT_KINDS = [{"code": c, "name": n, "grp": g, "category": cat, "keywords": kw.split(","), "sort": i}
                 for i, (c, n, g, cat, kw) in enumerate(_KIND_SEED)]
_CODE_RX = re.compile(r"[A-Z0-9]{1,8}")


def kind_dict(k: DcAssetKind) -> Dict[str, Any]:
    return {"code": k.code, "name": k.name, "grp": k.grp, "category": k.category,
            "keywords": [x for x in (k.keywords or "").split(",") if x], "sort": k.sort}


def kinds(db: Session) -> List[Dict[str, Any]]:
    rows = db.query(DcAssetKind).order_by(DcAssetKind.sort, DcAssetKind.code).all()
    return [kind_dict(k) for k in rows] if rows else [dict(k) for k in DEFAULT_KINDS]


def ensure_kinds(db: Session) -> None:
    """Copy the defaults into an empty table (same transaction as the first write, so no pod races a seed)."""
    if db.query(DcAssetKind.id).first() is None:
        for k in DEFAULT_KINDS:
            db.add(DcAssetKind(**{**k, "keywords": ",".join(k["keywords"])}))
        db.flush()


def save_kind(db: Session, code: str, d: Dict[str, Any], username: str, create: bool) -> DcAssetKind:
    code = _text(code).upper()
    if not _CODE_RX.fullmatch(code):
        raise ImportError_("Mã loại gồm 1–8 ký tự A–Z, 0–9.")
    name, grp = _text(d.get("name")), _text(d.get("grp")).upper()
    if not 1 <= len(name) <= 64:
        raise ImportError_("Tên loại dài 1–64 ký tự.")
    if not _CODE_RX.fullmatch(grp):
        raise ImportError_("Mã nhóm gồm 1–8 ký tự A–Z, 0–9.")
    raw = d.get("keywords") or ""
    words = raw if isinstance(raw, list) else str(raw).split(",")
    keywords = ",".join(w for w in (_text(x) for x in words) if w)
    if len(keywords) > 255:
        raise ImportError_("Từ khoá quá dài (tối đa 255 ký tự).")
    ensure_kinds(db)
    k = db.query(DcAssetKind).filter(DcAssetKind.code == code).first()
    if d.get("category") not in category_labels(db) and not (k is not None and d.get("category") == k.category):   # orphan group stays
        raise ImportError_("Chọn nhóm thiết bị.")
    if create and k is not None:
        raise ImportError_(f"Loại {code} đã có.")
    if not create and k is None:
        raise ImportError_("Không có loại thiết bị này.")
    if k is None:
        k = DcAssetKind(code=code)
        db.add(k)
    k.name, k.grp, k.category, k.keywords, k.updated_by = name, grp, d["category"], keywords or None, username
    try:
        k.sort = max(-9999, min(9999, int(d["sort"])))
    except (KeyError, TypeError, ValueError):
        k.sort = k.sort or 0
    return k


def delete_kind(db: Session, code: str) -> None:
    ensure_kinds(db)
    k = db.query(DcAssetKind).filter(DcAssetKind.code == _text(code).upper()).first()
    if k is None:
        raise ImportError_("Không có loại thiết bị này.")
    n = db.query(DcAsset).filter(DcAsset.kind == k.code).count()
    if n:
        raise KindInUse(f"Loại {k.code} đang dùng cho {n} thiết bị.")
    db.delete(k)
    db.flush()


def _phrases(k: Dict[str, Any]) -> List[str]:
    return [f" {p} " for p in (norm_text(x) for x in (k["code"], k["name"], *k["keywords"])) if p]


def _prep_kinds(kind_list: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Copy of the catalogue with each kind's word phrases normalised once (`_phrases`, internal; never sent to the API)."""
    return [{**k, "_phrases": _phrases(k)} for k in kind_list]


def match_kind(text: str, category: str, kind_list: List[Dict[str, Any]]) -> Optional[str]:
    """Kind whose code / name / keyword occurs in `text` as a run of whole words ("SAP App" has no "ap"). Several
    kinds: the ones of `category` win; still more than one → None."""
    padded = f" {norm_text(text)} "                     # norm_text: words of a-z0-9, one space between
    hits = [k for k in kind_list if any(p in padded for p in (k.get("_phrases") or _phrases(k)))]
    hits = [k for k in hits if k["category"] == category] or hits
    return hits[0]["code"] if len(hits) == 1 else None


_NOT_A_BOX = {"pdu", "ups", "kvm", "odf"}


def suggest_kind(a: Any, kind_list: List[Dict[str, Any]]) -> Optional[str]:
    """Kind for a device without one: business function, then model, then ID by keyword; else the group (server / storage)."""
    for text in (a.business_function, a.model, a.device_id):
        k = match_kind(text or "", a.category, kind_list)
        if k:
            return k
    if _NOT_A_BOX & set(norm_text(f"{a.device_id or ''} {a.model or ''}").split()):
        return None      # filed under "server" but no server: the group says nothing
    fallback = {"server": "SR", "storage": "ST"}.get(a.category)
    return fallback if fallback and any(k["code"] == fallback for k in kind_list) else None


DRAW_OF_KIND = {"SR": "server", "ST": "storage", "SW": "network", "RT": "router", "LB": "lb", "FW": "firewall"}


def draw_kind(code: Optional[str], category: Optional[str], by_code: Dict[str, Dict[str, Any]]) -> str:
    """Drawing / report type of a device (racks.draw.TYPES) from its kind, else the suggested one, else its group. Display only,
    never stored. A kind the admin added follows its group: security + network = firewall."""
    if code in DRAW_OF_KIND:
        return DRAW_OF_KIND[code]
    k = by_code.get(code or "") or {}
    category = k.get("category") or category
    if k.get("grp") == "SEC" and category == "network":
        return "firewall"
    return category if category in ("server", "storage", "network") else "other"


def draw_kinds(db: Session) -> Callable[[DcAsset], str]:
    """`draw_kind` of a DcAsset, with the kind catalogue read once."""
    kind_list = _prep_kinds(kinds(db))
    by_code = {k["code"]: k for k in kind_list}
    return lambda a: draw_kind(a.kind or suggest_kind(a, kind_list), a.category, by_code)


def kind_evidence(a: Any, kind_list: List[Dict[str, Any]]) -> Tuple[str, bool]:
    """(text, weak): where `suggest_kind`'s answer for `a` comes from. Weak = the device name only, or two fields pointing to different kinds."""
    names = {k["code"]: k for k in kind_list}
    hits = []
    for label, text in (("chức năng", a.business_function), ("model", a.model), ("tên máy", a.device_id)):
        code = match_kind(text or "", a.category, kind_list)
        if code:
            padded = f" {norm_text(text)} "
            word = next(p.strip() for p in (names[code].get("_phrases") or _phrases(names[code])) if p in padded)
            hits.append((label, code, word))
    if not hits:
        return "Theo nhóm thiết bị, không khớp từ khoá", False
    label, code, word = hits[0]
    other = next((h for h in hits[1:] if h[1] != code), None)
    tail = f"; {other[0]} lại gợi ý {names[other[1]]['name']}" if other else ""
    return f"Từ khoá “{word}” ở {label}{tail}", label == "tên máy" or bool(other)


def kind_suggestions(db: Session) -> List[Tuple[DcAsset, str, str, bool]]:
    """(device, suggested kind, evidence, weak) for every device in use that has no kind yet."""
    kind_list = _prep_kinds(kinds(db))
    rows = db.query(DcAsset).filter(DcAsset.removed.is_(False), (DcAsset.kind.is_(None)) | (DcAsset.kind == "")).order_by(DcAsset.id)
    return [(a, k, *kind_evidence(a, kind_list)) for a in rows if (k := suggest_kind(a, kind_list))]


def vendor_suggestions(db: Session, today: dt.date) -> List[Tuple[DcAsset, int]]:
    """(device, suggested vendor id) for every device in use, not an inner component, that has no vendor yet."""
    rows = exclude_components(db.query(DcAsset).filter(DcAsset.removed.is_(False), DcAsset.vendor_id.is_(None))).order_by(DcAsset.id).all()
    links = opex_links(db, (a.serial_key for a in rows))
    return [(a, v) for a in rows if (v := suggest_vendor(links.get(a.serial_key or "", []), today))]


# ---------------------------------------------------------------- asset code template
DEFAULT_TEMPLATE = "{site}-{group}-{year}-{type}-{sn4}"
TEMPLATE_KEY = "dc.asset_code.template"
_TOKEN_RX = re.compile(r"\{([^{}]*)\}")
_NAMED = ("site", "group", "type", "year", "now")


def get_template(db: Session) -> str:
    row = db.get(AppSetting, TEMPLATE_KEY)
    try:                                    # a restored / hand-edited setting may be invalid: fall back, never 500
        return validate_template(row.value) if row and row.value else DEFAULT_TEMPLATE
    except ImportError_:
        return DEFAULT_TEMPLATE


def set_template(db: Session, tpl: str) -> None:
    """Store the template; empty = back to DEFAULT_TEMPLATE. Caller commits."""
    row = db.get(AppSetting, TEMPLATE_KEY)
    if not tpl:
        if row:
            db.delete(row)
    elif row:
        row.value = tpl
    else:
        db.add(AppSetting(key=TEMPLATE_KEY, value=tpl))


def validate_template(t: Any) -> str:
    t = str(t or "")
    if not t or len(t) > 255:
        raise ImportError_("Mẫu mã dài 1–255 ký tự.")
    tokens = _TOKEN_RX.findall(t)
    if not tokens:
        raise ImportError_("Mẫu mã cần ít nhất một thành phần như {site}, {type}, {sn4}.")
    for x in tokens:
        if x not in _NAMED and not re.fullmatch(r"sn(10|[1-9])", x):
            raise ImportError_(f"Thành phần {{{x}}} không hợp lệ (dùng site, group, type, year, now, sn1…sn10).")
    if re.search(r"[^A-Za-z0-9\-_./ ]", _TOKEN_RX.sub("", t)):
        raise ImportError_("Ngoài thành phần chỉ dùng chữ, số và - _ . / khoảng trắng.")
    return t


def render(template: str, facts: Dict[str, Any]) -> Tuple[Optional[str], List[str]]:
    """(code, missing): facts = site, group, type, year (None → now), now, serial. Missing parts → no code."""
    missing: List[str] = []
    serial = usable_serial(facts.get("serial"))

    def part(m: "re.Match[str]") -> str:
        t = m.group(1)
        if t == "year":
            v, label = facts.get("year") or facts.get("now"), "năm"
        elif t == "now":
            v, label = facts.get("now"), "năm"
        elif t in ("group", "type"):
            v, label = facts.get(t), "loại thiết bị"
        elif t == "site":
            v, label = facts.get("site"), "địa điểm (Site)"
        else:
            n = int(t[2:])
            v, label = serial[-n:] if len(serial) >= n else None, "SN"
        if v in (None, ""):
            if label not in missing:
                missing.append(label)
            return ""
        return str(v)
    code = _TOKEN_RX.sub(part, template).upper()
    if missing:
        return None, missing
    return (code, []) if len(code) <= 64 else (None, ["độ dài"])


def site_name_index(sites: Iterable[DcSite]) -> Dict[str, str]:
    """norm_text(code | name) → site code, for matching the free-text Location; a key shared by two sites is dropped."""
    out: Dict[str, Optional[str]] = {}
    for s in sites:
        for key in {norm_text(s.code), norm_text(s.name)} - {""}:
            out[key] = s.code if out.get(key, s.code) == s.code else None
    return {k: v for k, v in out.items() if v}


def fleet_level(s: Dict[str, Any]) -> str:
    """Level of the whole list (verdict of Thiết bị, Trung tâm dữ liệu → Tổng quan): ≥ limit without hardware warranty = crit,
    ≥ limit = bad, near the limit / warranty ending = warn; most devices without a start date = at least warn (not "safe")."""
    lv = "crit" if s["crit"] else "bad" if s["ge5"] else "warn" if s["warn"] else "ok"
    return "warn" if lv == "ok" and s["noData"] * 2 > s["live"] else lv


def site_ctx(db: Session) -> Tuple[Dict[int, DcSite], Dict[int, Optional[int]], Dict[str, str]]:
    """(sites by id, rack id → site id, site name index): what `site_code_of` reads."""
    sites = {s.id: s for s in db.query(DcSite)}
    return sites, dict(db.query(DcRack.id, DcRack.site_id)), site_name_index(sites.values())


def site_code_of(a: DcAsset, sites_by_id: Dict[int, DcSite], rack_site_by_id: Dict[int, Optional[int]],
                 sites_by_name: Optional[Dict[str, str]] = None) -> Tuple[Optional[str], Optional[str]]:
    """(site code, source): rack site > the site saved on the device > Location equal to a site code / name."""
    site = sites_by_id.get(rack_site_by_id.get(a.rack_id)) if a.rack_id else None
    if site:
        return site.code, "rack"
    site = sites_by_id.get(a.site_id) if a.site_id else None
    if site:
        return site.code, "device"
    code = (sites_by_name or {}).get(norm_text(a.location))
    return (code, "location") if code else (None, None)


def _owners(assets: Iterable[DcAsset]) -> Dict[str, List[DcAsset]]:
    """normalised code → devices that hold it as current tag, previous tag or the tag part of asset_key."""
    out: Dict[str, List[DcAsset]] = defaultdict(list)
    for a in assets:
        names = {_norm_code(a.asset_tag), _norm_code(a.asset_tag_prev), a.asset_key[4:] if a.asset_key.startswith("tag:") else ""}
        for n in names - {""}:
            out[n].append(a)
    return out


def code_taken(index: Dict[str, List[DcAsset]], code: str, except_id: Optional[int]) -> Optional[DcAsset]:
    """The other device (removed ones too) that already holds `code` — current tag, previous tag or identity — else None."""
    return next((a for a in index.get(_norm_code(code), []) if a.id != except_id), None)


def _holders(db: Session, *codes: str, suffixed: bool = False) -> Dict[str, List[DcAsset]]:
    """`_owners` of just the devices that may hold one of `codes` — or, with `suffixed`, any `code…` of the one code, such as `code-2`
    (one query, not the whole table; LIKE wildcards in a tag only widen the candidate set)."""
    cs = [_norm_code(c) for c in codes]
    # shortcut: SQL strips plain spaces only and upper() is ASCII-only on SQLite; stored tags are single-spaced
    # (`_text`) and a non-ASCII tag also matches through its asset_key — revisit if tags with tabs / accents clash.
    flat = lambda col: func.upper(func.replace(col, " ", ""))  # noqa: E731
    hit = (lambda col, pre="": col.like(f"{pre}{cs[0]}%")) if suffixed else (lambda col, pre="": col.in_([pre + c for c in cs]))
    q = db.query(DcAsset).filter(or_(hit(flat(DcAsset.asset_tag)), hit(flat(DcAsset.asset_tag_prev)), hit(DcAsset.asset_key, "tag:")))
    return _owners(q)


def next_free_code(owners: Dict[str, List[DcAsset]], code: str, except_id: Optional[int], lot: Iterable[str] = ()) -> Optional[str]:
    """`code`, else `code-2`, `code-3` … — the first one nobody holds (`lot` = normalised codes already handed out);
    None when the suffix pushes it past 64 characters."""
    n = 1
    while True:
        cand = code if n == 1 else f"{code}-{n}"
        if len(cand) > 64:
            return None
        if _norm_code(cand) not in lot and not code_taken(owners, cand, except_id):
            return cand
        n += 1


def _facts(k: Optional[Dict[str, Any]], site: Optional[str], acquired: Optional[dt.date], today: dt.date, serial: Any) -> Dict[str, Any]:
    return {"site": site, "group": k and k["grp"], "type": k and k["code"], "year": acquired.year if acquired else None,
            "now": today.year, "serial": serial}


def make_code(db: Session, data: Dict[str, Any], today: dt.date) -> Dict[str, Any]:
    """Asset code for one device from the form (nothing written). Site: rack > the form's `siteCode` (even blank
    replaces the saved one) > the site saved on the device > Location. Raises ImportError_ for bad input."""
    tpl = validate_template(data["template"]) if data.get("template") else get_template(db)
    acquired, ok = parse_date(data.get("acquiredOn"))
    if not ok:
        raise ImportError_("Ngày đưa vào dùng không hợp lệ (dd/mm/yyyy).")
    sites, rack_site, by_name = site_ctx(db)
    asset = db.get(DcAsset, int(data["id"])) if str(data.get("id") or "").isascii() and str(data.get("id") or "").isdecimal() else None
    probe = DcAsset(rack_id=asset.rack_id if asset else None,
                    site_id=None if "siteCode" in data or not asset else asset.site_id,
                    location=str(data.get("location") or "") if not asset or "location" in data else asset.location)
    site, site_from = site_code_of(probe, sites, rack_site, by_name)
    if site_from != "rack" and data.get("siteCode"):
        site = str(data["siteCode"]).strip().upper()
        if site not in {s.code for s in sites.values()}:
            raise ImportError_("Mã địa điểm (Site) không có trong danh mục.")
        site_from = "form"
    k = next((x for x in kinds(db) if x["code"] == str(data.get("kind") or "").upper()), None)
    code, missing = render(tpl, _facts(k, site, acquired, today, data.get("serial")))
    suffixed = False
    if code:
        base, code = code, next_free_code(_holders(db, code, suffixed=True), code, asset.id if asset else None)
        if code is None:
            missing = ["độ dài"]
        suffixed = code is not None and code != base
    return {"code": code, "missing": missing, "site": site, "siteFrom": site_from, "suffixed": suffixed}


def recode_plan(db: Session, template: str, today: dt.date) -> Dict[str, Any]:
    """Preview of the bulk re-code: devices still in use whose tag differs from the template result. A suffix
    already issued (`-2`) counts as the same; a code held by another device gets `-2`, `-3` … in id order."""
    validate_template(template)
    by_kind = {k["code"]: k for k in kinds(db)}
    sites, racks, by_name = site_ctx(db)
    assets = db.query(DcAsset).order_by(DcAsset.id).all()
    owners, lot = _owners(assets), set()
    changes, skipped, same = [], [], 0
    for a in assets:
        if a.removed:
            continue
        k = by_kind.get(a.kind)
        code, missing = render(template, _facts(k, site_code_of(a, sites, racks, by_name)[0], a.acquired_on, today, a.serial_key or a.serial))
        if code is None:
            skipped.append({"id": a.id, "deviceId": a.device_id, "reason": "Thiếu " + ", ".join(missing)})
            continue
        base, cur = _norm_code(code), _norm_code(a.asset_tag)
        if cur == base or re.fullmatch(re.escape(base) + r"-\d+", cur):
            same += 1
            continue
        cand = next_free_code(owners, code, a.id, lot)
        if cand is None:
            skipped.append({"id": a.id, "deviceId": a.device_id, "reason": "Mã dài quá 64 ký tự"})
            continue
        lot.add(_norm_code(cand))
        changes.append({"id": a.id, "deviceId": a.device_id, "serial": a.serial, "old": a.asset_tag, "new": cand})
    return {"changes": changes, "skipped": skipped, "same": same}


def recode_apply(db: Session, plan_: Dict[str, Any], username: str) -> int:
    """Write the new tags. asset_key stays (import identity); the first tag is kept once in asset_tag_prev."""
    by_id = {a.id: a for a in db.query(DcAsset).filter(DcAsset.id.in_([c["id"] for c in plan_["changes"]]))} if plan_["changes"] else {}
    for c in plan_["changes"]:
        a = by_id[c["id"]]
        if a.asset_tag and a.asset_tag_prev is None:
            a.asset_tag_prev = a.asset_tag
        a.asset_tag, a.updated_by = c["new"], username
    return len(by_id)


# ---------------------------------------------------------------- manual entry (one device at a time)
def save_manual(db: Session, a: Optional[DcAsset], d: Dict[str, Any], username: str) -> DcAsset:
    """Create (a is None) or edit one device. Same rules as an imported row; the identity follows the asset
    tag (or SN + ID) and must stay unique. A device typed by hand has no sheet: an import with "mark missing"
    never removes it."""
    def txt(f: str, required: bool = False) -> str:
        v = _text(d.get(f))[:_LIMITS.get(f, 255)]
        if required and not v:
            raise ImportError_(f"Thiếu {_LABELS[f]}.")
        return v
    cat = str(d.get("category") or "")
    if cat not in category_labels(db) and cat != (a.category if a else None):   # an orphan group (after a restore) stays editable
        raise ImportError_("Chọn nhóm thiết bị.")
    acquired = _acquired(d.get("acquiredOn"))
    rec = {f: txt(f) for f in _LIMITS}
    rec["deviceId"] = txt("deviceId", required=True)
    if not serial_key(rec["serial"]) and not rec["assetTag"]:
        raise ImportError_("Nhập SN hoặc asset tag.")
    rec.update(category=cat, acquiredOn=acquired, qty=_qty(d.get("qty") or 1), removed=bool(d.get("removed")),
               serialKey=serial_key(rec["serial"]), sheet=a.sheet if a else None)
    if rec["assetTag"]:
        hit = code_taken(_holders(db, rec["assetTag"]), rec["assetTag"], a.id if a else None)
        if hit:
            raise ImportError_("Đã có thiết bị cùng asset tag." if _norm_code(hit.asset_tag) == _norm_code(rec["assetTag"])
                               else f"Trùng mã cũ của {hit.device_id or hit.asset_tag}.")
    vals = _values(rec)
    link = {}                                       # parentId / slot / kind: a missing key keeps the stored value
    if "parentId" in d:
        link["parent_id"] = _parent_id(db, a, d["parentId"])
    if "slot" in d:
        link["slot"] = _text(d["slot"])[:32] or None
    if "siteId" in d:
        link["site_id"] = _ref_id(db, DcSite, d["siteId"])
    if "kind" in d:
        link["kind"] = _kind_code(db, d["kind"])
    if "vendorId" in d:
        link["vendor_id"] = _ref_id(db, SpendVendor, d["vendorId"])
    # An untagged device keeps the group segment of its key: changing the group in the form must not change the CI.
    key_cat = a.asset_key.split(":", 2)[1] if a is not None and a.asset_key.startswith("sn:") else cat
    key = asset_key(key_cat, rec["serial"], rec["assetTag"], rec["deviceId"])
    if not rec["assetTag"] and db.query(DcAsset.id).filter(DcAsset.asset_key == key, DcAsset.id != (a.id if a else None)).first():
        raise ImportError_("Đã có thiết bị cùng SN và tên.")
    if a is None:                                   # identity: a tag key is set once; an untagged device follows its current SN + name
        a = DcAsset(asset_key=key, imported_at=dt.datetime.utcnow(), updated_by=username, **vals, **link)
        db.add(a)
    else:
        for c, v in link.items():
            setattr(a, c, v)
        if a.asset_tag and a.asset_tag_prev is None and _norm_code(a.asset_tag) != _norm_code(rec["assetTag"]):
            a.asset_tag_prev = a.asset_tag
        for c, v in vals.items():
            setattr(a, c, v)
        a.imported_at, a.updated_by = dt.datetime.utcnow(), username
        if not rec["assetTag"]:
            a.asset_key = key
        if not a.removed:
            _clear_exit(a)      # put back into use from the edit form
    return a


def _parent_id(db: Session, a: Optional[DcAsset], v: Any) -> Optional[int]:
    """Validated parent id (one level only); None / "" detaches."""
    if v in (None, ""):
        return None
    pid = _int_id(v)
    if pid is None:
        raise ImportError_("Thiết bị cha không hợp lệ.")
    if a is not None and pid == a.parent_id:
        return pid                                  # unchanged: keep the link even when the parent was decommissioned since
    if a is not None and pid == a.id:
        raise ImportError_("Thiết bị không thể thuộc chính nó.")
    p = db.get(DcAsset, pid)
    if p is None:
        raise ImportError_("Không có thiết bị cha này.")
    if p.parent_id:
        raise ImportError_("Thiết bị cha đã thuộc thiết bị khác (chỉ một tầng).")
    if p.removed:
        raise ImportError_("Thiết bị cha đã thanh lý.")
    if a is not None and db.query(DcAsset.id).filter(DcAsset.parent_id == a.id).first():
        raise ImportError_("Thiết bị đang có thành phần nên không thể thuộc thiết bị khác.")
    return pid


_LABELS = {"deviceId": "tên thiết bị (ID)", "serial": "SN", "assetTag": "asset tag"}


def _int_id(v: Any) -> Optional[int]:
    """An int (not bool) or a digit string that fits an INTEGER id column; None when it is not one."""
    if isinstance(v, bool) or not isinstance(v, (int, str)) or not str(v).strip().isdecimal() or len(str(v).strip()) > 10 \
            or int(v) > 2 ** 31 - 1:                # INTEGER column: a bigger id cannot exist
        return None
    return int(v)


_REF_MSG = {DcSite: "Địa điểm (Site) không có trong danh mục.", SpendVendor: "Nhà cung cấp không tồn tại."}


def _ref_id(db: Session, model, v: Any) -> Optional[int]:
    """Validated id of a catalogue row (site / supplier); None / "" = none. SQLite tests do not enforce FKs: this is the guard."""
    if v in (None, ""):
        return None
    rid = _int_id(v)
    if rid is None or not db.get(model, rid):
        raise ImportError_(_REF_MSG[model])
    return rid


def _kind_code(db: Session, v: Any) -> Optional[str]:
    k = _text(v).upper()
    if k and k not in {x["code"] for x in kinds(db)}:
        raise ImportError_("Loại thiết bị không có trong danh mục.")
    return k or None


def _acquired(v: Any) -> Optional[dt.date]:
    d, ok = parse_date(v)
    if not ok:
        raise ImportError_("Ngày đưa vào dùng không hợp lệ (dd/mm/yyyy).")
    if d and d > dt.date.today() + dt.timedelta(days=366):
        raise ImportError_("Ngày đưa vào dùng ở quá xa trong tương lai.")
    return d


# ---------------------------------------------------------------- NB: receive a lot of one model (serial list)
RECEIVE_MAX = 200
_RECEIVE_COMMON = ("category", "kind", "brand", "model", "siteId", "location", "vendorId", "acquiredOn", "env", "business",
                   "bizType", "notes")


def receive_plan(db: Session, common: Any, rows: Any, gen_tag: bool, today: dt.date) -> Dict[str, Any]:
    """Preview of receiving a lot, nothing written: a status per row. The register is read once whatever the number of rows.
    Raises ImportError_ when the lot itself is wrong (shared fields, row shape)."""
    if not isinstance(common, dict):
        raise ImportError_("Thiếu thông tin chung của lô.")
    if not isinstance(rows, list) or not 1 <= len(rows) <= RECEIVE_MAX or not all(
            isinstance(r, dict) and all(r.get(f) is None or isinstance(r[f], str) for f in ("serial", "deviceId", "assetTag")) for r in rows):
        raise ImportError_(f"Danh sách phải có từ 1 đến {RECEIVE_MAX} dòng, mỗi dòng gồm serial (và tên, asset tag nếu có).")
    cat = str(common.get("category") or "")
    if cat not in category_labels(db):
        raise ImportError_("Chọn nhóm thiết bị.")
    kind = _kind_code(db, common.get("kind"))
    site_id = _ref_id(db, DcSite, common.get("siteId"))
    _ref_id(db, SpendVendor, common.get("vendorId"))
    acquired = _acquired(common.get("acquiredOn"))
    for f in _RECEIVE_COMMON:
        if f in _LIMITS and len(_text(common.get(f))) > _LIMITS[f]:
            raise ImportError_(f"Trường chung “{f}” dài quá {_LIMITS[f]} ký tự.")

    given = [{f: _text(r.get(f)) for f in ("serial", "deviceId", "assetTag")} for r in rows]
    serials = Counter(serial_key(r["serial"]) for r in given)
    tags = Counter(_norm_code(r["assetTag"]) for r in given if r["assetTag"])
    names = Counter(norm_text(r["deviceId"] or r["serial"]) for r in given)
    every = db.query(DcAsset).all()
    owners = _owners(every)
    by_serial: Dict[str, DcAsset] = {}
    for a in sorted(every, key=lambda x: not x.removed):        # a device in use wins over a decommissioned one
        by_serial[serial_key(a.serial_key or a.serial)] = a
    live_names = {norm_text(a.device_id) for a in every if not a.removed} - {""}
    if gen_tag:
        template = get_template(db)
        k = next((x for x in kinds(db) if x["code"] == kind), None)
        sites, rack_site, by_name = site_ctx(db)
        site = site_code_of(DcAsset(site_id=site_id, location=_text(common.get("location"))), sites, rack_site, by_name)[0]
    lot = set(tags)

    out = []
    for r in given:
        serial, tag, sk = r["serial"], r["assetTag"], serial_key(r["serial"])
        name = r["deviceId"] or serial
        errs: List[str] = []
        warns: List[str] = []
        for f, v in (("serial", serial), ("deviceId", name), ("assetTag", tag)):
            if len(v) > _LIMITS[f]:
                errs.append(f"{_LABELS[f]} dài quá {_LIMITS[f]} ký tự.")
        if is_junk_serial(sk):
            errs.append("SN trống hoặc không hợp lệ.")
        elif serials[sk] > 1:
            errs.append("SN bị trùng trong lô.")
        elif sk in by_serial:
            a = by_serial[sk]
            holder = a.device_id or a.asset_tag or a.serial
            errs.append(f"SN thuộc thiết bị đã thanh lý {holder}: mở thiết bị cũ để đưa về dùng, không nhập lại." if a.removed
                        else f"SN đã có trong sổ: {holder}.")
        if tag:
            hit = code_taken(owners, tag, None)
            if tags[_norm_code(tag)] > 1:
                errs.append("Asset tag bị trùng trong lô.")
            elif hit:
                errs.append(f"Asset tag đã thuộc {hit.device_id or hit.asset_tag}.")
        if names[norm_text(name)] > 1:
            warns.append("Tên thiết bị trùng trong lô.")
        if norm_text(name) in live_names:
            warns.append("Tên trùng một thiết bị đang dùng.")
        if gen_tag and not tag and not errs:
            code, missing = render(template, _facts(k, site, acquired, today, sk))
            if code:
                code, missing = next_free_code(owners, code, None, lot), ["độ dài"]
            if code:
                tag = code
                lot.add(_norm_code(code))
            else:
                warns.append("Chưa sinh được mã tài sản: thiếu " + ", ".join(missing) + ".")
        out.append({"serial": serial, "deviceId": name, "assetTag": tag, "status": "error" if errs else "ok",
                    "messages": errs, "warnings": warns})
    return {"rows": out, "errors": sum(r["status"] == "error" for r in out)}


def receive_apply(db: Session, common: Dict[str, Any], plan_: Dict[str, Any], username: str) -> List[DcAsset]:
    """Create the devices of a clean plan (flushed, not committed)."""
    shared = {f: common[f] for f in _RECEIVE_COMMON if f in common}
    out = []
    for r in plan_["rows"]:
        # shortcut: save_manual stays the one rule set, at a few queries per row (≤ RECEIVE_MAX); batch it if lots grow
        out.append(save_manual(db, None, {**shared, "serial": r["serial"], "deviceId": r["deviceId"], "assetTag": r["assetTag"],
                                          "qty": 1, "removed": False}, username))
        db.flush()
    return out


# ---------------------------------------------------------------- bulk edit (one value set applied to many devices)
BULK_MAX_IDS = 2000
BULK_COLS = {"category": "category", "business": "business_function", "env": "env", "bizType": "biz_type", "brand": "brand",
             "kind": "kind", "siteId": "site_id", "vendorId": "vendor_id", "acquiredOn": "acquired_on", "location": "location", "notes": "notes"}
BULK_FIELD = {c: f for f, c in BULK_COLS.items()}
_BULK_TEXT = ("business", "env", "bizType", "brand", "location")


def bulk_ids(raw: Any, most: int = BULK_MAX_IDS) -> List[int]:
    """Validated unique ids (1..`most` entries; an int, not bool, or a digit string). Never truncates silently."""
    if not isinstance(raw, list) or not 1 <= len(raw) <= most:
        raise ImportError_(f"Chọn từ 1 đến {most} thiết bị.")
    out = [_int_id(v) for v in raw]
    if None in out:
        raise ImportError_("Danh sách thiết bị có giá trị không hợp lệ.")
    return list(dict.fromkeys(out))


def bulk_values(db: Session, fields: Any, notes_mode: str = "append") -> Dict[str, Any]:
    """Validate the enabled fields once and return {column: value}. A notes value is the text to append in
    "append" mode. Raises ImportError_ (Vietnamese message)."""
    if not isinstance(fields, dict) or not fields:
        raise ImportError_("Bật ít nhất một trường cần sửa.")
    unknown = sorted(set(fields) - set(BULK_COLS))
    if unknown:
        raise ImportError_(f"Trường không được sửa hàng loạt: {', '.join(unknown)}.")
    out: Dict[str, Any] = {}
    for f, v in fields.items():
        col = BULK_COLS[f]
        if f == "category":
            if str(v or "") not in category_labels(db):
                raise ImportError_("Chọn nhóm thiết bị.")
            out[col] = str(v)
        elif f in _BULK_TEXT:
            out[col] = _text(v)[:_LIMITS[f]] or None
        elif f == "kind":
            out[col] = _kind_code(db, v)
        elif f == "siteId":
            out[col] = _ref_id(db, DcSite, v)
        elif f == "vendorId":
            out[col] = _ref_id(db, SpendVendor, v)
        elif f == "acquiredOn":
            out[col] = _acquired(v)
            if out[col] is None:
                raise ImportError_("Ngày đưa vào dùng không được để trống khi sửa hàng loạt.")
        else:                                       # notes
            t = _text(v)
            if len(t) > _LIMITS["notes"]:
                raise ImportError_(f"Ghi chú tối đa {_LIMITS['notes']} ký tự.")
            if notes_mode == "append" and not t:
                raise ImportError_("Nhập đoạn ghi chú cần thêm.")
            out[col] = t or None
    return out


def bulk_diff(assets: Iterable[DcAsset], vals: Dict[str, Any], notes_mode: str = "append") -> List[Dict[str, Any]]:
    """Pure: per device the columns whose new value differs. Devices without a change are left out."""
    out, too_long = [], []
    for a in assets:
        changes: Dict[str, List[Any]] = {}
        for col, new in vals.items():
            old = getattr(a, col)
            if col == "notes" and notes_mode == "append":
                o = old or ""
                if o == new or o.endswith("; " + new):
                    continue                        # pressing Apply twice must not append twice
                new = f"{o}; {new}" if o else new
                if len(new) > _LIMITS["notes"]:
                    too_long.append(a.device_id or a.asset_tag or str(a.id))
                    continue
            if (old or None) == (new or None):
                continue
            changes[BULK_FIELD[col]] = [old, new]
        if changes:
            out.append({"id": a.id, "deviceId": a.device_id, "assetTag": a.asset_tag, "removed": bool(a.removed), "changes": changes})
    if too_long:
        more = f" và {len(too_long) - 5} máy khác" if len(too_long) > 5 else ""
        raise ImportError_(f"Ghi chú vượt {_LIMITS['notes']} ký tự ở: {', '.join(too_long[:5])}{more}.")
    return out


def bulk_warnings(diff: List[Dict[str, Any]], assets_by_id: Dict[int, DcAsset], today: dt.date, limit: int) -> Dict[str, int]:
    """Number of devices touched by each side effect the preview must name."""
    w = {"plan": 0, "rackSite": 0, "cmdbGroup": 0, "recode": 0, "component": 0}
    for d in diff:
        a, ch = assets_by_id[d["id"]], d["changes"]
        if not d["removed"] and a.parent_id is None and ch.keys() & {"category", "business", "acquiredOn"}:
            dates = ch.get("acquiredOn", [a.acquired_on])
            # estimate: a plan year can end up to ~24 months ahead (plan_suggestions uses the plan's year_end)
            w["plan"] += any(x and months_between(x, today) >= limit - 24 for x in dates)
        w["component"] += "acquiredOn" in ch and a.parent_id is not None
        w["rackSite"] += "siteId" in ch and a.rack_id is not None
        w["cmdbGroup"] += any(x in ("server", "storage") for x in ch.get("category", ()))
        w["recode"] += bool(ch.keys() & {"kind", "siteId", "acquiredOn"} and a.asset_tag)
    return w


def bulk_apply(assets_by_id: Dict[int, DcAsset], diff: List[Dict[str, Any]], username: str) -> None:
    """Write a diff from bulk_diff. Identity (asset_key), imported_at and disposed_on stay as they are."""
    for d in diff:
        a = assets_by_id[d["id"]]
        for f, (_, new) in d["changes"].items():
            setattr(a, BULK_COLS[f], new)
        a.updated_by = username
