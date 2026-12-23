"""DD "Dán là điền": one pasted serial, or one pasted Excel row, → the cells of the "Thêm thiết bị" form. Read only.
The serial is looked up in serial_index (what every synced source reports, rebuilt each round) and in the live Opex contracts;
the ledger itself is read directly, because the index lags behind a device added a minute ago."""
import csv
import datetime as dt
import io
import re
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session

from . import dc_assets
from .cmdb.query import parse_attrs
from .correlation.models import SerialAlias, SerialIndex
from .correlation.rules import SOURCE_NAMES, norm_model
from .models import DcAsset
from .monitoring.devices import is_fresh
from .shared.identity import norm_ip, norm_serial, usable_serial
from .shared.text import norm_text
from .timeutil import to_iso_utc

MAX_TEXT = 20000
MAX_COLS = 60
ROW = "Nội dung dán"
_EXTERNAL = ("hardware", "virtualization", "storage", "monitoring", "ipam")      # order = which source is believed first
_CATEGORY = {"hardware": "server", "virtualization": "server", "storage": "storage", "monitoring": "network"}
_ARRAY_BRAND = {"pure": "Pure Storage", "netapp": "NetApp"}                       # storage rows carry the source kind
_COMPANY = re.compile(r",?\s+(inc|corp|corporation|ltd)\.?$", re.I)
_EXPONENT = re.compile(r"\d(?:[.,]\d+)?E\+\d+", re.I)
_ROW_FIELDS = {"acquired": "acquiredOn"}                                          # header field → form field, when they differ


def _rows(text: Any) -> List[List[str]]:
    if not isinstance(text, str) or len(text) > MAX_TEXT:
        raise dc_assets.ImportError_("Nội dung dán quá dài. Chỉ dán một serial hoặc một dòng Excel.")
    text = re.sub(r"\r\n?", "\n", text.replace("\x00", "")).strip("\n")
    quoting = csv.QUOTE_MINIMAL if text.count('"') % 2 == 0 else csv.QUOTE_NONE   # a lone quote is text, not an open cell
    rows = [[c.strip() for c in r] for r in csv.reader(io.StringIO(text), delimiter="\t", quoting=quoting)]
    rows = [r for r in rows if any(r)]
    if not rows:
        raise dc_assets.ImportError_("Dán một serial hoặc một dòng Excel.")
    if max(map(len, rows)) > MAX_COLS:
        raise dc_assets.ImportError_(f"Dòng có quá nhiều cột (tối đa {MAX_COLS}).")
    return rows


def _known_serials(db: Session, cells: List[str]) -> List[int]:
    """Positions of the cells that hold a serial some source or the ledger already knows."""
    keys = {i: k for i, c in enumerate(cells) if (k := usable_serial(c))}
    if not keys:
        return []
    wanted = set(keys.values())
    hit = {k for (k,) in db.query(SerialIndex.serial_key).filter(SerialIndex.serial_key.in_(wanted), SerialIndex.family.in_(_EXTERNAL))}
    hit |= {k for (k,) in db.query(SerialAlias.alias_key).filter(SerialAlias.alias_key.in_(wanted))}
    hit |= {k for (k,) in db.query(DcAsset.serial_key).filter(DcAsset.serial_key.in_(wanted))}
    return [i for i, k in keys.items() if k in hit]


def _remembered(columns: Any, cells: List[str], known: List[int]) -> Dict[str, int]:
    """field → position from the header pasted last time, {} when this row does not look like the same table."""
    if not isinstance(columns, list) or not len(cells) <= len(columns) <= MAX_COLS:
        return {}
    cols = {f: i for i, f in enumerate(columns) if isinstance(f, str) and f in dc_assets.ALIASES}
    sn = cols.get("serial", MAX_COLS)
    if sn >= len(cells) or not usable_serial(cells[sn]) or any(i != sn for i in known):
        return {}
    day = cols.get("acquired", MAX_COLS)
    return cols if day >= len(cells) or dc_assets.parse_date(cells[day])[1] else {}


def _read_row(db: Session, cells: List[str], cols: Dict[str, int], kinds: List[Dict[str, Any]]) -> Tuple[Dict[str, Any], List[str]]:
    """({form field: value} of the cells that hold something, notes)."""
    if "kind" in cols and "category" not in cols:
        cols = {**cols, "category": cols["kind"]}   # one type column: "Switch" names the kind, "Lưu trữ" only the group
    exact = dc_assets.category_map(dc_assets.categories(db))
    rec = dc_assets._record(cells, cols, "", exact, kinds, {})
    if rec is None:
        raise dc_assets.ImportError_("Dòng dán không có SN, asset tag, tên hay model.")
    given = {f for f, i in cols.items() if i < len(cells) and cells[i]}
    out = {_ROW_FIELDS.get(f, f): rec[_ROW_FIELDS.get(f, f)] for f in given if f not in ("category", "kind")}
    if out.get("acquiredOn"):
        out["acquiredOn"] = out["acquiredOn"].isoformat()
    if "category" in given and (rec["category"] != "other" or norm_text(cells[cols["category"]]) in exact):
        out["category"] = rec["category"]
    if rec["kind"]:
        out["kind"] = rec["kind"]
        if cols.get("category") == cols.get("kind") or "category" not in out:      # the group of the kind, not the form's default
            out["category"] = next(k["category"] for k in kinds if k["code"] == rec["kind"])
    if rec["removed"]:                              # "REMOVED" in the business column is a status, not a function
        out["removed"] = True
        out.pop("business", None)
    return {f: v for f, v in out.items() if v not in ("", None)}, rec["errors"]


def _host(label: Optional[str], sn: str) -> str:
    """A name fit for the ledger: first DNS label; not an IP, a bare number (Zabbix host id) or the serial itself."""
    label = (label or "").split(" · ")[0].strip()
    n = "" if norm_ip(label) else label.split(".")[0]
    return "" if n.isdigit() or norm_serial(n) == sn else n


def _same(field: str, a: Any, b: Any) -> bool:
    if field == "model":
        return norm_model(a) == norm_model(b)
    return norm_text(str(a)).replace(" ", "") == norm_text(str(b)).replace(" ", "")


def lookup(db: Session, text: Any, columns: Any, spend_ok: bool, today: dt.date, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """{values, from: {field: source}, others: what a source says differently, seen: where the serial appears, holder: the ledger
    device that already has it, notes, columns: field per position when a header was pasted, readBy}."""
    now = now or dt.datetime.utcnow()
    rows = _rows(text)
    h, cols = dc_assets._header(rows, dc_assets._PASTED_FIELD_OF)
    data = rows[h + 1:]
    if not data:
        raise dc_assets.ImportError_("Có dòng tiêu đề nhưng thiếu dòng thiết bị. Chọn cả hai dòng rồi dán lại.")
    if len(data) > 1:
        raise dc_assets.ImportError_(f"Có {len(data)} dòng, form này nhận một thiết bị. Dùng Nhận theo lô cho nhiều máy.")
    cells, notes = data[0], []
    kinds = dc_assets._prep_kinds(dc_assets.kinds(db))
    filled = [c for c in cells if c]
    row: Dict[str, Any] = {}
    read_by = "header" if h >= 0 else "serial"
    if h >= 0:
        row, notes = _read_row(db, cells, cols, kinds)
    elif len(filled) == 1:
        row = {"serial": filled[0]}
    else:
        known = _known_serials(db, cells)
        cols = _remembered(columns, cells, known)
        if cols:
            read_by = "remembered"
            row, notes = _read_row(db, cells, cols, kinds)
        elif len({usable_serial(cells[i]) for i in known}) == 1:
            row = {"serial": cells[known[0]]}
            notes = ["Chưa biết thứ tự cột nên chỉ dùng SN. Dán kèm dòng tiêu đề một lần để ICO đọc cả dòng."]
        else:
            raise dc_assets.ImportError_("Chưa biết thứ tự cột của dòng này. Dán kèm dòng tiêu đề (có cột SN) một lần, ICO nhớ cho lần sau.")
    serial = str(row.get("serial") or "")
    if _EXPONENT.fullmatch(serial):
        raise dc_assets.ImportError_(f"Excel đã rút gọn SN thành {serial}. Đổi cột SN sang kiểu Text rồi chép lại.")
    sn = usable_serial(serial)
    if serial and not sn:
        if read_by == "serial":
            raise dc_assets.ImportError_(f"SN “{serial[:40]}” không hợp lệ.")
        del row["serial"]                           # "N/A" in the SN column: the rest of the row still counts
        notes.append(f"Bỏ qua SN “{serial[:40]}” vì không hợp lệ.")
    out = {"values": {}, "from": {}, "others": [], "seen": [], "holder": None, "notes": notes, "readBy": read_by,
           "columns": [next((f for f, i in cols.items() if i == j), "") for j in range(max(cols.values()) + 1)] if h >= 0 else None}

    # ---- who already knows this serial
    found: List[Tuple[str, Any, str]] = []          # (field, value, source), most trusted first
    if sn:
        canon = (db.query(SerialAlias.canonical_key).filter(SerialAlias.alias_key == sn).scalar()) or sn
        keys = {sn, canon, *(k for (k,) in db.query(SerialAlias.alias_key).filter(SerialAlias.canonical_key == canon))}
        a = db.query(DcAsset).filter(DcAsset.serial_key.in_(keys)).order_by(DcAsset.removed, DcAsset.id).first()
        if a:
            out["holder"] = {"id": a.id, "name": a.device_id or a.asset_tag or a.serial, "removed": bool(a.removed)}
            return out                              # nothing filled: saving would make a second row of one machine
        seen = db.query(SerialIndex).filter(SerialIndex.serial_key == canon, SerialIndex.family.in_(_EXTERNAL)).all()
        seen.sort(key=lambda s: (_EXTERNAL.index(s.family), s.ref_id))
        out["seen"] = [{"source": SOURCE_NAMES[s.family], "label": s.label or "", "model": s.model or "", "ip": parse_attrs(s.attrs).get("ip") or "",
                        "fresh": is_fresh(s.last_seen, now), "lastSeen": to_iso_utc(s.last_seen)} for s in seen]
        devices = [s for s in seen if s.scope == "device" and is_fresh(s.last_seen, now)]
        if any(s.scope == "component" for s in seen) and not any(s.scope == "device" for s in seen):
            notes.append("SN này là của một linh kiện, không phải của máy.")
        found = _from_sources(devices, canon)
        links = [x for ls in dc_assets.opex_links(db, keys).values() for x in ls] if spend_ok else []
        out["seen"] += [{"source": SOURCE_NAMES["finance"], "label": f"{o['code']} · {o['title']}", "model": "", "ip": "", "fresh": True, "lastSeen": None}
                        for o in links]
        vendor = dc_assets.suggest_vendor(links, today)
        if vendor:
            found.append(("vendorId", vendor, SOURCE_NAMES["finance"]))
        built = db.query(func.max(SerialIndex.last_seen)).scalar()
        if not is_fresh(built, now):
            notes.append("Dữ liệu đối soát chưa được dựng trong 24 giờ qua nên kết quả từ các nguồn có thể thiếu.")

    typed = [(f, v, ROW) for f, v in row.items()]
    # columns remembered from another paste may not fit this row: there, a source that measured the machine wins
    order = [t for t in typed if t[0] == "serial"] + (found + typed if read_by == "remembered" else typed + found)
    for f, v, src in order:
        if f not in out["values"]:
            out["values"][f], out["from"][f] = v, src
        elif src != out["from"][f] and not _same(f, v, out["values"][f]) and not any(
                o["field"] == f and _same(f, v, o["value"]) for o in out["others"]):
            out["others"].append({"field": f, "value": v, "source": src})
    v = out["values"]
    if "category" in v and "kind" not in v:
        guess = dc_assets.suggest_kind(DcAsset(category=v["category"], business_function=v.get("business"), model=v.get("model"),
                                               device_id=v.get("deviceId")), kinds)
        if guess:
            v["kind"], out["from"]["kind"] = guess, "Từ khoá loại thiết bị"
    return out


def _from_sources(seen: List[SerialIndex], sn: str) -> List[Tuple[str, Any, str]]:
    out, names = [], {}
    one_ome = sum(s.family == "hardware" for s in seen) == 1
    for s in seen:
        fam, attrs = s.family, parse_attrs(s.attrs)
        if fam == "hardware" and not one_ome:
            continue                                # one tag on two OME devices: not known which one is the machine
        if fam == "hardware":
            brand = "Dell"
        elif fam == "storage":
            brand = _ARRAY_BRAND.get(attrs.get("vendor"))
        else:
            brand = _COMPANY.sub("", attrs.get("vendor") or "")
        stack = attrs.get("stack")                  # a stack has one model and one name, the master's
        for f, v in (("category", _CATEGORY.get(fam)), ("brand", brand), ("model", "" if stack else (s.model or "").strip()),
                     ("acquiredOn", attrs.get("shipDate"))):
            if v:
                out.append((f, v[:dc_assets._LIMITS.get(f, 255)], SOURCE_NAMES[fam]))
        name = "" if stack or fam == "storage" else _host(s.label, sn)      # an array's label names the array and a controller
        if name:
            names.setdefault(fam, name)
    # one name only: a host, its iDRAC and its management address are named differently on purpose
    best = next((f for f in ("virtualization", "ipam", "monitoring", "hardware") if f in names), None)
    return out + ([("deviceId", names[best], SOURCE_NAMES[best])] if best else [])
