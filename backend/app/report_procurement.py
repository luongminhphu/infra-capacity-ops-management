"""PDF "Tờ trình kế hoạch mua sắm năm <năm>" (A4, Executive style: problem -> proposal).

  Trang 1: bìa + tổng kết (dự toán, "Cần báo giá", thẻ số theo nhóm) + biểu đồ theo hạng mục + cảnh báo
  Tiếp theo: mỗi hạng mục một khối (lý do bằng số, hình trước / sau của cụm, bảng dòng, gợi ý giá + nguồn)
  Phụ lục A: BOM host mở rộng; Phụ lục B: danh sách thiết bị
Numbers come from procurement.dossier.build (the same dict as the web page and the Excel).

Layout: every block has a planned height (mm); blocks are packed onto pages in order and each page shares its spare height out
over its blocks (row padding, bar rows, card height), so a page ends within ~3 mm of the bottom margin. Planned heights are an
upper bound, so a wrong estimate costs a little white space, never a page (tests/test_procurement_report.py measures the pages)."""
import re
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Tuple

from .bom import COST_CLASS_LABELS
from .pdf_kit import (COLORS, _base_css, _exec_visual_css, _now_str, _stat_tiles_html, bar_rows_html, esc, html_to_pdf_bytes,
                      level_pill, lines as n_lines, pad_cell, short_date, vn)
from .procurement.dossier import QUOTE_NEEDED, usable
from .report_pdf import _svg_mm, svg_as_is_to_be
from .report_spend import money_short
from .spend import budget_plan as bp
from .spend.service import money_vn
from .timeutil import parse_iso_to_vn_str

H = 263.0                # print area height: 297 - 16 - 18 mm
TARGET = H - 3.0         # a stretched page ends here
ROW = 6.2                # one-line table row
LINE = 3.6               # one more wrapped line
MAX_LINES, MAX_WHY, MAX_WARN, MAX_DEV, MAX_BOM = 10, 6, 12, 40, 40
_CLUSTER = re.compile(r"^(.+?): CPU ([\d.,]+) % → ([\d.,]+) %, RAM ([\d.,]+) % → ([\d.,]+) %, thêm (\d+) host\.$")


class Unit(NamedTuple):
    nat: float                                                  # planned height, mm (upper bound)
    draw: Callable[[float], str]                                # html given the spare height it was granted
    split: Optional[Callable[[float], Tuple[Any, Any]]] = None  # (part that fits in `room`, rest) or (None, self)


def _num(s: str) -> float:                                      # vi-VN "1.234,5" -> 1234.5
    return float(s.replace(".", "").replace(",", "."))


def _css() -> str:
    c = COLORS
    return f"""
td.num, th.num {{ text-align:right; white-space:nowrap; }}
td, th {{ overflow-wrap:anywhere; }}
.pc-sec {{ margin:0 0 3mm; }}
.pc-card {{ background:{c['surface']}; border:1px solid {c['border']}; border-left:4px solid {c['primary']}; border-radius:0 6px 6px 0;
  padding:3.5mm 4mm; margin-bottom:4mm; break-inside:avoid; }}
.pc-panel {{ background:{c['surface']}; border:1px solid {c['border']}; border-radius:6px; padding:1mm 4mm; }}
.pc-head {{ display:flex; justify-content:space-between; gap:10px; margin-bottom:2mm; }}
.pc-title {{ font-size:12px; font-weight:800; color:{c['ink']}; }}
.pc-money {{ font-size:9px; color:{c['muted']}; text-align:right; white-space:nowrap; }}
.pc-money b {{ font-size:12px; color:{c['ink']}; }}
.pc-why {{ margin:0 0 2mm; padding-left:4mm; font-size:9px; line-height:1.4; }}
.pc-why li {{ margin-bottom:.8mm; }}
.pc-card table {{ background:#fff; }}
.pc-need {{ background:{c['warn_bg']}; border-left:4px solid {c['warn']}; padding:2.5mm 4mm; margin:3mm 0 2mm; font-size:12px; font-weight:800; color:{c['ink']}; }}
.pc-need span {{ font-size:8.6px; font-weight:500; color:{c['muted']}; display:block; }}
.pc-warn {{ font-size:8.8px; line-height:1.4; padding:1.2mm 0; border-bottom:1px dashed {c['border']}; }}
.pc-tag {{ display:inline-block; border:1px solid {c['border']}; border-radius:3px; padding:0 5px; font-size:8px; font-weight:700; color:{c['ink']}; background:#fff; }}
"""


# ---------------------------------------------------------------- small tables
def _tbl(head: List[str], rows: List[List[str]], extra: float = 0.0, widths: Optional[List[str]] = None, num: Tuple[int, ...] = ()) -> str:
    pad = pad_cell(min(extra, 8.0 * len(rows)), len(rows)) if extra > 0 else ""
    th = "".join(f'<th class="{"num" if i in num else ""}"{f" style=width:{widths[i]}" if widths else ""}>{esc(h)}</th>' for i, h in enumerate(head))
    tr = "".join("<tr>" + "".join(f'<td class="{"num" if i in num else ""}"{pad}>{c}</td>' for i, c in enumerate(r)) + "</tr>" for r in rows)
    return f'<table style="table-layout:fixed"><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>'


def _row_mm(texts: List[Tuple[str, int]]) -> float:
    """Height of a row whose cells hold (text, characters per line)."""
    return ROW + LINE * (max(n_lines(t, w) for t, w in texts) - 1)


def _table_unit(title: str, sub: str, head: List[str], rows: List[List[str]], hts: List[float], widths: List[str],
                num: Tuple[int, ...] = (), first: bool = True) -> Unit:
    """A table that may continue on the next page (thead repeats); `title` only on its first part."""
    top = (7.5 + (4.5 if sub else 0)) if first else 0.0
    nat = top + 6.5 + sum(hts) + 3

    def draw(extra: float) -> str:
        t = (f'<div class="section-title">{esc(title)}</div>' + (f'<div class="section-sub">{esc(sub)}</div>' if sub else "")) if first else ""
        return f'<div class="pc-sec">{t}{_tbl(head, rows, extra, widths, num)}</div>'

    def split(room: float) -> Tuple[Any, Any]:
        k, used = 0, top + 6.5 + 3
        while k < len(rows) and used + hts[k] <= room:
            used, k = used + hts[k], k + 1
        while len(rows) - k < 2 and k > 2:                      # never leave a one-row rest
            k -= 1
        if k < 2 or len(rows) - k < 2:
            return None, None
        return (_table_unit(title, sub, head, rows[:k], hts[:k], widths, num, first),
                _table_unit(title, sub, head, rows[k:], hts[k:], widths, num, False))

    return Unit(nat, draw, split)


# ---------------------------------------------------------------- page 1
def _need_count(d: Dict[str, Any]) -> int:
    return sum(1 for it in d["items"] for l in it["lines"] if not usable(l["price"]))


def _header(d: Dict[str, Any], username: str) -> Unit:
    plan, tot, items = d["plan"], d["totals"], d["items"]
    net, gross = sum(i["amountNet"] for i in items), sum(i["amountGross"] for i in items)
    need = _need_count(d)
    warns = [(i["title"], w) for i in items for w in i["warnings"]]
    other = tot["total"] - gross
    level = "bad" if tot["overCap"] else ("warn" if need or warns or not items else "ok")
    if items:
        headline = f"Đề nghị duyệt {len(items)} hạng mục mua sắm, dự toán {money_vn(net)} trước VAT ({money_vn(gross)} sau VAT)."
    else:
        headline = "Kế hoạch chưa có dòng nào được đưa vào hồ sơ mua sắm."
    notes = []
    if not items:
        notes.append("Làm mới kế hoạch ở Ngân sách năm sau hoặc thêm dòng, rồi xuất lại tờ trình.")
    if tot["overCap"]:
        notes.append(f"Kế hoạch vượt trần ngân sách {money_vn(tot['overCap'])} (trần {money_vn(tot['cap'])}).")
    if other > 0:
        notes.append(f"Ngoài hồ sơ này: gia hạn Opex và khoản đã ghi nhận {money_vn(other)} sau VAT; tổng kế hoạch {money_vn(tot['total'])}.")
    if warns:
        notes.append(f"{len(warns)} cảnh báo về số liệu cần người lập kế hoạch xem lại (mục 2).")
    lst_mm = sum(n_lines(t, 120) * 3.6 + 1.5 for t in notes)
    lst = "".join(f'<li class="rec-sum-item"><span class="rec-num">{i}</span><span class="rec-sum-text">{esc(t)}</span></li>' for i, t in enumerate(notes, 1))
    tiles = [{"label": i["title"], "value": money_short(i["amountNet"]), "sub": f"{len(i['lines'])} dòng · trước VAT"} for i in items]
    tile_rows = "".join(f'<div class="stat-row">{_stat_tiles_html(tiles[k:k + 3], 3)}</div>' for k in range(0, len(tiles), 3))
    need_box = (f'<div class="pc-need">Cần báo giá: {need} dòng<span>Các dòng này chưa có giá đủ để dùng; xin báo giá nhà cung cấp trước khi duyệt.</span></div>'
                if need else "")
    # fixed part of the page-1 block (cover 24 + brief 36 + notes + tile rows + need box + section titles), measured on the demo
    warn_rows, warn_mm = [], 0.0
    for t, w in warns[:MAX_WARN]:                               # as many as fit in ~70 mm
        h = n_lines(f"{t}: {w}", 140) * 3.7 + 2.6
        if warn_rows and warn_mm + h > 70:
            break
        warn_rows.append((t, w))
        warn_mm += h
    fixed = 30 + 30 + lst_mm + 18 * -(-len(tiles) // 3) + (17 if need else 0) + 12 + 12 + max(warn_mm, 6.2) + (5 if len(warns) > len(warn_rows) else 0)
    nat = fixed + (9 * len(items) if items else 0)

    def draw(extra: float) -> str:
        row_mm = 9 + min(extra, 8 * len(items)) / max(len(items), 1)
        panel = extra + 9 * len(items) + 8
        bars = bar_rows_html([(i["title"], i["amountNet"] / max(net, 1), money_short(i["amountNet"]),
                               f"{len(i['lines'])} dòng · sau VAT {money_short(i['amountGross'])}") for i in items], row_mm) if items else \
            '<div class="small-note">Chưa có hạng mục.</div>'
        wl = "".join(f'<div class="pc-warn"><b>{esc(t)}:</b> {esc(w)}</div>' for t, w in warn_rows) or '<div class="small-note">Không có cảnh báo.</div>'
        more = f'<div class="small-note">Còn {len(warns) - len(warn_rows)} cảnh báo nữa trên trang hồ sơ.</div>' if len(warns) > len(warn_rows) else ""
        body = ('<div class="section"><div class="section-title">1. Dự toán theo hạng mục</div>'
                f'<div class="pc-panel" style="min-height:{panel:.1f}mm">{bars}</div></div>'
                f'<div class="section"><div class="section-title">2. Cảnh báo cần xử lý</div>{wl}{more}</div>') if items else ""   # empty plan: just the status
        return f"""
  <div class="cover-header"><div>
    <div class="eyebrow">Infrastructure Capacity Ops · Chi phí &amp; Hợp đồng</div>
    <div class="cover-title" style="margin-bottom:6px;">Tờ trình kế hoạch mua sắm năm {plan['fiscalYear']}</div>
    <div class="meta-row"><span>Mã: <b>{esc(plan['code'])}</b></span><span>Trạng thái: <b>{esc(plan['statusLabel'])}</b></span>
      <span>Xuất lúc: <b>{esc(parse_iso_to_vn_str(plan['generatedAt']))}</b></span><span>Lập bởi: <b>{esc(username)}</b></span>
      <span>Số tiền: <b>VND, trước VAT</b></span></div>
  </div></div>
  <div class="exec-brief {level}">
    <div class="exec-brief-head">{level_pill(level)}<span class="exec-brief-title">Tổng kết — đề xuất &amp; việc cần làm</span></div>
    <div class="exec-brief-headline">{esc(headline)}</div>
    {f'<ol class="rec-sum">{lst}</ol>' if lst else ''}
    {tile_rows}{need_box}
  </div>
  {body}"""
    return Unit(nat, draw)


# ---------------------------------------------------------------- item cards
def _figure(it: Dict[str, Any]) -> Tuple[List[str], str, str]:
    """(why bullets without the per-cluster ones, svg, small note): the CPU / RAM before -> after of each cluster (capacity item)."""
    rows, rest, added = [], [], []
    for w in it["why"]:
        m = _CLUSTER.match(w)
        if not m:
            rest.append(w)
            continue
        name, c0, c1, r0, r1, n = m.groups()
        rows += [{"label": f"{name} CPU", "now": _num(c0), "after": _num(c1)}, {"label": f"{name} RAM", "now": _num(r0), "after": _num(r1)}]
        added.append(f"{name} +{n} host")
    svg = svg_as_is_to_be({"kind": "computed", "rows": rows[:8]}, width=250, bar_h=8) if rows else ""
    return (rest if svg else it["why"]), svg, ", ".join(added[:4])


def _price_cell(l: Dict[str, Any]) -> str:
    p = l["price"]
    if usable(p):
        diff = "" if p["amountNet"] == l["amountNet"] else " (khác dòng kế hoạch)"
        return f'<b>Gợi ý {esc(money_vn(p["amountNet"]))}</b>{esc(diff)}<br><span class="small-note">{esc(p["source"])}</span>'
    ref = (f'<br><span class="small-note">Model hiện có: {esc(money_vn(p["amountNet"]))}</span>' if p and p.get("reference") and p["amountNet"]
           else (f'<br><span class="small-note">Mới có giá {p["priced"]} / {p["n"]} thiết bị</span>' if p and p.get("priced") else ""))
    return f'<span class="pc-tag">{esc(QUOTE_NEEDED)}</span>{ref}'


def _line_mm(l: Dict[str, Any]) -> float:
    """Planned height of one line row of a card (title + note in the first cell, price + source in the last)."""
    p = l["price"]
    left = n_lines(l["title"], 32) * LINE + (n_lines((l["note"] or "")[:200], 44) * 3.2 + 1.6 if l["note"] else 0)
    if usable(p):
        right = 2 * LINE + n_lines(p["source"], 44) * 3.2 + 1.6
    else:
        right = 5.0 + (3.2 + 1.6 if p and (p.get("reference") or p.get("priced")) else 0)
    return max(ROW, max(left, right) + 3.0)


def _card(i: int, it: Dict[str, Any], first: bool) -> Unit:
    cap_l, cap_w = MAX_LINES, MAX_WHY
    while True:
        why, svg, added = _figure(it)
        shown, hidden = it["lines"][:cap_l], it["lines"][cap_l:]
        why_shown = why[:cap_w]
        left = sum(n_lines(w, 78 if svg else 130) * 3.7 + 0.8 for w in why_shown) + (3.7 if len(why) > cap_w else 0)
        top = max(left, _svg_mm(svg) + (4.5 if added else 0)) + 3
        rows = [[f'<b>{esc(l["title"])}</b>' + (f'<br><span class="small-note">{esc(l["note"][:200])}</span>' if l["note"] else ""),
                 esc(bp.PRIORITY_LABELS.get(l["priority"], "")), esc(money_vn(l["amountNet"])), _price_cell(l)] for l in shown]
        hts = [_line_mm(l) for l in shown]
        if hidden:
            rows.append([f'<i>{len(hidden)} dòng còn lại</i>', "", esc(money_vn(sum(l["amountNet"] for l in hidden))), "xem trang hồ sơ"])
            hts.append(ROW)
        nat = 4 + 8 + top + 6.5 + sum(hts) + (10 if it["priceNote"] or it["price"] else 0) \
            + (13 if first else 0) + 7                           # 4 mm margin + 3 mm of estimate error
        if nat <= H - 4 or (cap_l <= 2 and cap_w <= 1):
            break
        cap_l, cap_w = max(cap_l - 2, 2), max(cap_w - 1, 1)

    def draw(extra: float) -> str:
        bullets = "".join(f"<li>{esc(w)}</li>" for w in why_shown) + (f"<li><i>{len(why) - cap_w} ý nữa trên trang hồ sơ</i></li>" if len(why) > cap_w else "")
        left_html = f'<ul class="pc-why">{bullets}</ul>' if bullets else '<div class="small-note">Chưa có lý do bằng số.</div>'
        if svg:
            fig = f'<div>{svg}<div class="small-note">{esc(added)}</div></div>'
            left_html = (f'<table style="table-layout:fixed;background:transparent"><tr><td style="width:58%;border:0;padding:0;vertical-align:top">{left_html}</td>'
                         f'<td style="width:42%;border:0;padding:0;vertical-align:top">{fig}</td></tr></table>')
        if it["price"]:
            price = (f'<div class="small-note" style="margin:2mm 0 0"><b>Tổng gợi ý giá:</b> {esc(money_vn(it["price"]["amountNet"]))} — '
                     f'{esc(it["price"]["source"])}</div>')
        else:
            price = f'<div style="margin:2mm 0 0"><span class="pc-tag">{esc(it["priceNote"] or QUOTE_NEEDED)}</span> <span class="small-note">gợi ý giá cho cả hạng mục</span></div>'
        head = "" if not first else '<div class="section-title" style="margin:4mm 0 3mm">3. Chi tiết từng hạng mục</div>'
        k = min(extra, 8.0 * len(rows))
        return (f'{head}<div class="pc-card" style="min-height:{nat - (13 if first else 0) - 7 + extra:.1f}mm"><div class="pc-head"><div class="pc-title">{i}. {esc(it["title"])}</div>'
                f'<div class="pc-money"><b>{esc(money_vn(it["amountNet"]))}</b> trước VAT<br>{esc(money_vn(it["amountGross"]))} sau VAT</div></div>'
                f'{left_html}{_tbl(["Dòng", "Ưu tiên", "Dự toán trước VAT", "Giá gợi ý / nguồn"], rows, k, ["34%", "11%", "19%", "36%"], (2,))}{price}</div>')
    return Unit(nat, draw)


# ---------------------------------------------------------------- appendices
def _bom_units(d: Dict[str, Any]) -> List[Unit]:
    bom = next((i["bom"] for i in d["items"] if i.get("bom")), None)
    if not bom:
        return []
    fx = f", tỷ giá {vn(bom['fxRate'])} đ/USD" + (f" (ngày {short_date(bom['fxDate'])})" if bom.get("fxDate") else "") if bom.get("fxRate") else ""
    sub = (f"Cấu hình chuẩn {bom['title']} · báo giá {bom['quoteCode']} · {bom['hosts']} host × {money_vn(bom['hostPerUnitVnd'])} = "
           f"{money_vn(bom['hostTotalVnd'])}{fx}.")
    rows, hts = [], []
    for ln in bom["lines"][:MAX_BOM]:
        cls = COST_CLASS_LABELS.get(ln["costClass"], ln["costClass"] or "") + ("" if ln["inHostPrice"] else " — tách khỏi giá host")
        rows.append([esc(ln["pn"] or "—"), esc(ln["desc"] or ""), esc(cls), esc(vn(ln["perHostVnd"])), esc(vn(ln["totalVnd"]))])
        hts.append(_row_mm([(ln["desc"] or "", 52), (cls, 26), (ln["pn"] or "", 20)]))
    if len(bom["lines"]) > MAX_BOM:
        rows.append(["", f"<i>{len(bom['lines']) - MAX_BOM} dòng còn lại — xem Excel</i>", "", "", ""])
        hts.append(ROW)
    rows += [["", f"<b>Giá một host / tổng {bom['hosts']} host (các dòng tính vào giá host)</b>", "", f"<b>{esc(vn(bom['hostPerUnitVnd']))}</b>",
              f"<b>{esc(vn(bom['hostTotalVnd']))}</b>"],
             ["", "<b>License / subscription / hỗ trợ tách riêng</b>", "", "", f"<b>{esc(vn(bom['licenseTotalVnd']))}</b>"]]
    hts += [ROW + LINE, ROW]
    return [_table_unit("Phụ lục A. BOM host mở rộng", sub, ["P/N", "Mô tả", "Loại", "Một host (đ)", f"{bom['hosts']} host (đ)"], rows, hts,
                        ["15%", "37%", "18%", "15%", "15%"], (3, 4))]


def device_rows(d: Dict[str, Any]) -> List[List[str]]:
    """[line title, serial, model, info] of every device listed by a line (replace / extend / warranty), for the PDF and the Excel."""
    out = []
    for it in d["items"]:
        for l in it["lines"]:
            for v in l.get("devices") or []:
                if "endDate" in v:
                    info = (f"Hết bảo hành Dell {short_date(v['endDate'])}" if v["endDate"] else "Chưa có hạn bảo hành Dell") + (f" · Opex đã trả {money_vn(v['paidUnitVnd'])}/năm" if v.get("paidUnitVnd") else "")
                elif "acquiredOn" in v:
                    info = f"Mua {short_date(v['acquiredOn'])} · {v['age']}" + (f" · SL {v['qty']}" if v.get("qty", 1) > 1 else "")
                else:
                    info = "—"
                out.append([l["title"], v.get("serial") or v.get("deviceId") or "—", v.get("model") or "—", info])
    return out


def _device_units(d: Dict[str, Any]) -> List[Unit]:
    devs = device_rows(d)
    if not devs:
        return []
    shown = devs[:MAX_DEV]
    rows = [[esc(a), esc(b), esc(c), esc(e)] for a, b, c, e in shown]
    hts = [_row_mm([(a, 36), (b, 20), (c, 28), (e, 36)]) for a, b, c, e in shown]
    if len(devs) > MAX_DEV:
        rows.append([f"<i>{len(devs) - MAX_DEV} thiết bị còn lại — xem sheet Thiết bị trong Excel hồ sơ</i>", "", "", ""])
        hts.append(ROW)
    return [_table_unit("Phụ lục B. Danh sách thiết bị", "Thiết bị thuộc các dòng thay thế, dùng tiếp và gia hạn bảo hành.",
                        ["Dòng kế hoạch", "Serial", "Model", "Thông tin"], rows, hts, ["30%", "17%", "23%", "30%"])]


# ---------------------------------------------------------------- pages
def _pack(units: List[Unit]) -> List[List[Unit]]:
    pages: List[List[Unit]] = [[]]
    used = 0.0
    for u in units:
        while u:
            if u.nat <= H - used or (not pages[-1] and not u.split):
                pages[-1].append(u)
                used += u.nat
                u = None
                continue
            part, rest = u.split(H - used) if u.split else (None, None)
            if part:
                pages[-1].append(part)
                u = rest
            if pages[-1]:
                pages.append([])
                used = 0.0
            elif not part:                                      # an empty page and still no fit: take it as it is
                pages[-1].append(u)
                u = None
    return pages


def render_html(d: Dict[str, Any], username: str) -> str:
    items = d["items"]
    units = [_header(d, username)] + [_card(i, it, i == 1) for i, it in enumerate(items, 1)] + _bom_units(d) + _device_units(d)
    pages = _pack(units)
    out = []
    for n, page in enumerate(pages):
        used = sum(u.nat for u in page)
        extra = max(TARGET - used, 0.0) if (n < len(pages) - 1 or len(pages) == 1) else 0.0
        out.append(f'<div style="{"page-break-before:always" if n else ""}">' + "".join(u.draw(extra * u.nat / used) for u in page) + "</div>")
    title = f"Tờ trình kế hoạch mua sắm {d['plan']['fiscalYear']}"
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{_base_css(title, _now_str())}{_exec_visual_css()}{_css()}</style></head>
<body>{"".join(out)}</body></html>"""


def build_pdf(d: Dict[str, Any], username: str) -> bytes:
    return html_to_pdf_bytes(render_html(d, username))
