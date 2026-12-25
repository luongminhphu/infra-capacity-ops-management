"""RD-3: bulk device placement from Excel. One `run` serves preview (caller rolls back) and commit; every row goes through
service.place (same U / qty / overlap rules as the single form). Indexes are loaded once; the place loop is the only per-row DB work."""
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from ..dc_assets import _text, exclude_components
from ..models import DcAsset
from ..shared.identity import norm_serial
from ..shared.text import norm_text
from ..shared.xlsx_io import XlsxError, read_rows
from . import service
from .models import DcDeviceType, DcRack, DcSite
from .text import FACE_TEXT, u_text

SHEET = "Vị trí"
MAX_ROWS = 500
HEAD = ["Mã ICO", "Tên / ID", "Serial", "Asset tag", "Model", "Site", "Rack", "U bắt đầu", "Cao (U)", "Mặt", "Công suất khai (W)", "Nhánh"]
_FIELDS = dict(zip((norm_text(h) for h in HEAD), ("id", "name", "serial", "tag", "model", "site", "rack", "u", "h", "face", "w", "feed")))
_FEED_IN = {"a": "A", "b": "B", "a b": "AB", "ab": "AB"}     # norm_text turns "A+B" into "a b"
_FACE_IN = {**{norm_text(t): f for f, t in FACE_TEXT.items()}, **{f: f for f in FACE_TEXT}}


_LABEL = {"id": "Mã ICO", "tag": "Asset tag", "serial": "Serial", "name": "Tên"}


class ImportError_(ValueError):
    """The file cannot be used as a whole (router answers 422)."""


def _unplaced(db: Session) -> List[DcAsset]:
    q = db.query(DcAsset).filter(DcAsset.removed.is_(False), DcAsset.rack_id.is_(None), DcAsset.qty == 1)
    return exclude_components(q).order_by(DcAsset.device_id, DcAsset.id).all()


def template(db: Session) -> bytes:
    from openpyxl import Workbook
    from .. import excel_style as xs
    from ..documents.service import frame
    types = {t.model_key: t for t in db.query(DcDeviceType)}
    wb = Workbook()
    ws = wb.active
    ws.title = SHEET
    rows = []
    for a in _unplaced(db):
        t = types.get(norm_text(a.model))
        rows.append([a.id, a.device_id, a.serial, a.asset_tag, a.model, None, None, None, t.u_height if t else None,
                     FACE_TEXT[t.face] if t else None, None, None])
    xs._write_rows(ws, 1, HEAD, rows)
    xs._widths(ws, {c: w for c, w in zip("ABCDEFGHIJKL", (10, 28, 20, 16, 26, 10, 14, 12, 10, 10, 18, 10))})
    g = wb.create_sheet("Hướng dẫn")
    sites = {s.id: s for s in db.query(DcSite)}
    qty_many = db.query(DcAsset).filter(DcAsset.removed.is_(False), DcAsset.qty > 1).count()
    guide = [["Điền Rack (và U bắt đầu) cho từng thiết bị cần đặt; dòng để trống Rack bị bỏ qua."],
             ["Mặt: Trước / Sau / Cả thân. Trống Cao (U) hoặc Mặt: lấy theo mẫu thiết bị của model."],
             ["Nhánh (tuỳ chọn): A, B hoặc A+B; trống = giữ nhánh đã khai."],
             ["Site: mã site. Để trống thì tìm tên tủ trên mọi site (trùng giữa các site thì phải ghi Site)."],
             ["Thiết bị nhận diện theo Mã ICO, rồi Asset tag, Serial, Tên / ID (cột đầu tiên có giá trị)."],
             [f"{qty_many} thiết bị có số lượng > 1 không có trong file: tách thành từng dòng ở danh sách thiết bị trước khi đặt."],
             []]
    xs._write_rows(g, 1, ["Hướng dẫn"], guide)
    r = xs._write_rows(g, len(guide) + 3, ["Mã site", "Tên site"], [[s.code, s.name] for s in sites.values()])
    xs._write_rows(g, r + 2, ["Site", "Tên tủ", "Số U"],
                   [[sites[k.site_id].code if k.site_id in sites else "", k.name, k.u_count] for k in db.query(DcRack).order_by(DcRack.name)])
    xs._widths(g, {"A": 90, "B": 30, "C": 10})
    return xs.to_bytes(wb, frame(None))


def parse(data: bytes) -> List[Dict[str, Any]]:
    """Rows of the "Vị trí" sheet that have a Rack: [{row, id, name, ...}] (text cells)."""
    try:
        sheets = read_rows(data)
    except XlsxError as exc:
        raise ImportError_(str(exc)) from None
    rows = next((r for n, r in sheets if norm_text(n) == norm_text(SHEET)), None)
    if rows is None:
        raise ImportError_(f"Không có sheet “{SHEET}”. Dùng file mẫu tải từ ICO.")
    head = next((i for i, r in enumerate(rows) if any(_text(c) for c in r)), None)
    cols = {} if head is None else {_FIELDS[k]: i for i, c in enumerate(rows[head]) if (k := norm_text(_text(c))) in _FIELDS}
    if "rack" not in cols:
        raise ImportError_("Thiếu cột Rack. Dùng file mẫu tải từ ICO.")
    out, used = [], 0
    for n, r in enumerate(rows[head + 1:], head + 2):
        d = {f: _text(r[i]) if i < len(r) else "" for f, i in cols.items()}
        if not any(d.values()):
            continue
        used += 1
        if used > MAX_ROWS:
            raise ImportError_(f"File có hơn {MAX_ROWS} dòng dữ liệu: chia nhỏ rồi nhập từng phần.")
        if d["rack"]:
            out.append({"row": n, **{f: d.get(f, "") for f in _FIELDS.values()}})
    return out


def run(db: Session, rows: List[Dict[str, Any]], username: str, allow_move: bool) -> Dict[str, Any]:
    assets = db.query(DcAsset).filter(DcAsset.removed.is_(False)).all()
    by_id = {a.id: a for a in assets}
    idx: Dict[str, Dict[str, List[DcAsset]]] = {k: defaultdict(list) for k in ("tag", "serial", "name")}
    for a in assets:
        tag, prev = norm_text(a.asset_tag or ""), norm_text(a.asset_tag_prev or "")
        for k, v in (("tag", tag), ("tag", prev if prev != tag else ""), ("serial", a.serial_key or ""),
                     ("name", norm_text(a.device_id or ""))):
            if v:
                idx[k][v].append(a)
    serial_n = Counter(a.serial_key for a in assets if a.serial_key)
    types = {t.model_key: t for t in db.query(DcDeviceType)}
    sites = {s.id: s for s in db.query(DcSite)}
    racks = db.query(DcRack).all()
    rack_name = {k.id: k.name for k in racks}
    by_site, by_name = defaultdict(list), defaultdict(list)
    for k in racks:
        by_name[norm_text(k.name)].append(k)
        s = sites.get(k.site_id)
        if s:
            by_site[(norm_text(s.code), norm_text(k.name))].append(k)
            if norm_text(s.name) != norm_text(s.code):
                by_site[(norm_text(s.name), norm_text(k.name))].append(k)

    def find(r) -> Any:
        """(asset, None) or (None, error): the first identity with a value decides; the other ones must agree."""
        keys = [("id", r["id"]), ("tag", norm_text(r["tag"])), ("serial", norm_serial(r["serial"])),
                ("name", norm_text(r["name"]))]
        keys = [(k, v) for k, v in keys if v]
        if not keys:
            return None, "Thiếu Mã ICO, Asset tag, Serial hoặc Tên."
        def hits(k, v) -> List[DcAsset]:
            if k == "id":
                a = by_id.get(int(v)) if v.isdecimal() and int(v) < 2**31 else None
                return [a] if a else []
            return idx[k].get(v, [])
        k0, v0 = keys[0]
        h = hits(k0, v0)
        if len(h) != 1:
            return None, f"{'Không tìm thấy' if not h else 'Nhiều thiết bị khớp'} {_LABEL[k0]} “{r[k0]}”."
        if any(h[0] not in hits(k, v) for k, v in keys[1:]):
            return None, "Mã / serial / tên không cùng một thiết bị."
        return h[0], None

    found = [find(r) for r in rows]
    times = Counter(a.id for a, _ in found if a)
    out, counts = [], Counter(place=0, move=0, same=0, skipped=0, error=0, warn=0)
    for r, (a, err) in zip(rows, found):
        item = {"row": r["row"], "device": None, "deviceId": a.id if a else None, "rack": r["rack"], "uText": "", "face": None,
                "status": "error", "reason": None, "warnings": [], "fromText": ""}
        out.append(item)
        if a:
            item["device"] = a.device_id or a.asset_tag or a.serial or f"#{a.id}"
            if a.rack_id:
                item["fromText"] = f"{rack_name.get(a.rack_id, '?')} {u_text({"uStart": a.u_start or 0, "uHeight": a.u_height or 0})}"
            if times[a.id] > 1:
                err = "Thiết bị xuất hiện ở nhiều dòng trong file."
        if not err:
            try:
                err = _place_row(db, r, a, item, types, by_site, by_name, serial_n, allow_move, username)
            except service.RackError as exc:
                err = str(exc)
        if err:
            item["status"], item["reason"] = "error", err
        counts[item["status"]] += 1
        counts["warn"] += bool(item["warnings"])
    return {"rows": out, "counts": dict(counts)}


def _place_row(db, r, a, item, types, by_site, by_name, serial_n, allow_move, username) -> Optional[str]:
    """Fills `item`; returns an error text or None."""
    name = norm_text(r["rack"])
    if r["site"]:
        cand = by_site.get((norm_text(r["site"]), name), [])
        miss = f"Không có tủ “{r['rack']}” ở site “{r['site']}”."
    else:
        cand = by_name.get(name, [])
        miss = f"Không có tủ “{r['rack']}”."
    cand = list({k.id: k for k in cand}.values())
    if len(cand) > 1:
        return "Ghi Site: tên tủ có ở nhiều site."
    if not cand:
        return miss
    rack = cand[0]
    t = types.get(norm_text(a.model or ""))
    has = a.rack_id is not None
    s = service.parse_int(r["u"], "U bắt đầu", 1, rack.u_count)
    h = service.parse_int(r["h"], "Cao (U)", 0, 20, required=False)
    if h is None:
        h = a.u_height if has else t.u_height if t else None
        if h is None:
            return "Thiếu Cao (U), chưa có mẫu cho model."
    if not r["face"]:
        f = (a.face or "full") if has else t.face if t else "full"
    elif (f := _FACE_IN.get(norm_text(r["face"]))) is None:
        return "Mặt phải là Trước, Sau hoặc Cả thân."
    w = service.parse_int(r["w"], "Công suất khai (W)", 0, 100000, required=False)
    if r["feed"] and (feed := _FEED_IN.get(norm_text(r["feed"]))) is None:
        return "Nhánh phải là A, B hoặc A+B."
    item["uText"], item["face"] = u_text({"uStart": s, "uHeight": h}), f
    if has and (a.rack_id, a.u_start, a.u_height, a.face or "full") == (rack.id, s, h, f) and (w is None or w == a.power_w) \
            and (not r["feed"] or feed == a.feed):
        item["status"] = "same"
        return None
    if has and not allow_move:
        item["status"], item["reason"] = "skipped", "Bỏ qua: dời chỗ chưa được bật."
        return None
    body = {"rackId": rack.id, "uStart": s, "uHeight": h, "face": f, **({"powerW": w} if w is not None else {}),
            **({"feed": feed} if r["feed"] else {})}
    item["warnings"] = service.place(db, a, body, username, via="import")
    if a.serial_key and serial_n[a.serial_key] > 1:
        item["warnings"].append("Serial trùng với thiết bị khác đang dùng.")
    db.flush()
    item["status"] = "move" if has else "place"
    return None
