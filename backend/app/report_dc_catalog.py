"""PDF "Danh mục thiết bị và tủ rack" (A4, HSC). Numbers come from dc_assets.catalog (same dict as the Excel); it carries no Opex
contract code, because the PDF is kept in the report archive that everyone may read.

  Tổng kết → 1 Cơ cấu theo loại → 2 Tủ rack → 3 Bản vẽ từng tủ (up to MAX_DRAWN racks) → Danh mục thiết bị"""
from typing import Any, Dict, List, Tuple

from .dc_assets import COVER_TEXT, age_text
from .pdf_kit import (COLORS, base_css, data_table, esc, exec_visual_css, html_to_pdf_bytes, level_pill, now_str, short_date, stat_tiles_html,
                      vn)
from .racks import calc, draw
from .racks.text import level_mark, miss_text, site_text
from .report_rack_elevation import rack_css, rack_page

MAX_DRAWN = draw.MAX_DETAIL                             # one page per rack; above it the report points to "Bản vẽ mặt tủ"
PER_ROW = 4                                        # small rack drawings side by side
PAGE_MM = 258                                      # printable height of an A4 page, a little under base_css
CAPTION_MM = 23                                    # name, level and three lines of numbers of a small rack


def _small(t: str) -> str:
    return f'<br><span class="small-note">{esc(t)}</span>'


def _css() -> str:
    c = COLORS
    widths = "".join(f".lst th:nth-child({i}) {{ width:{w}%; }} " for i, w in enumerate((14, 15, 14, 10, 12, 11, 10, 14), 1))
    return rack_css() + f"""
.grp {{ font-size:11px; margin:12px 0 4px; break-after:avoid; }} .grp span {{ color:{c['muted']}; }}
.lst table {{ table-layout:fixed; }} .lst td {{ overflow-wrap:anywhere; }} .lst .small-note {{ margin:0; }} {widths}
.nw {{ white-space:nowrap; }} .brk {{ break-before:page; }}
.bar {{ width:26mm; height:2.6mm; border-radius:1mm; background:{c['surface2']}; }} .bar div {{ height:2.6mm; border-radius:1mm; background:{c['primary']}; }}
table.minis {{ background:#fff; table-layout:fixed; break-inside:avoid; margin:0; }} table.minis td {{ border:0; padding:0 1mm; vertical-align:top; font-size:8px; line-height:1.5; color:{c['muted']}; }}
table.minis b {{ color:{c['ink']}; }} table.minis .nm {{ font-size:10px; white-space:nowrap; }} table.minis .lv {{ margin:0.4mm 0 1.4mm; }}
"""


def _types(d: Dict[str, Any], limit: str) -> str:
    top = max(t["devices"] for t in d["types"])
    rows = [[f'<span class="nw">{draw.icon(t["type"], 15)}&nbsp; <b>{esc(t["label"])}</b></span>', f"<b>{vn(t['devices'])}</b>",
             f'<div class="bar"><div style="width:{t["devices"] / top * 100:.0f}%"></div></div>', vn(t["u"]),
             esc(miss_text(vn(t["powerW"]), t["missingPower"])), vn(None if t["avgMonths"] is None else t["avgMonths"] / 12, 1),
             vn(t["ge5"]), vn(t["active"]), vn(t["expired"]), vn(t["none"] + t["planned"] + t["nocover"])] for t in d["types"]]
    return data_table(["Loại thiết bị", "Số lượng", "", "U chiếm", "Công suất (W)", "Tuổi TB (năm)", f"Từ {limit}", "Còn bảo hành", "Hết bảo hành",
                       "Chưa rõ"], rows, (1, 3, 4, 5, 6, 7, 8, 9))


def _mini(r: Dict[str, Any], u_mm: float, detail: bool) -> str:
    svg, _ = draw.rack_svg(r, calc.elevation(r, "front"), u_mm, numbers=False, detail=detail)
    name = r["name"] if len(r["name"]) <= 20 else r["name"][:19] + "…"
    kw = f"<b>{vn(r['totalW'] / 1000, 2)}" + (f" / {vn(r['powerKw'], 1)}" if r["powerKw"] else "") + "</b>"
    miss = f" · thiếu số {vn(r['missingPower'])} máy" if r["missingPower"] else ""
    place = r["place"] if len(r["place"]) <= 34 else r["place"][:33] + "…"
    return (f'<td><div class="nm"><b>{esc(name)}</b></div><div class="lv">{level_mark(r)}</div>{svg}<div style="margin-top:1mm">'
            f'U <b>{vn(r["usedU"])} / {vn(r["uCount"])}</b> · {vn(r["pctU"])} %<br>kW {kw}{miss}<br>{esc(place)}</div></td>')


def mini_rows(n_racks: int, n_types: int, u_count: int) -> List[List[Tuple[float, int]]]:
    """(height in mm, racks) of every row of small drawings, page by page, so each page is filled: the first page has what the
    summary and the type table leave, the next ones 2 or 3 rows. 5–6 racks share one row when their width allows its height."""
    first = PAGE_MM - 90 - 8.4 * n_types
    if n_racks <= PER_ROW or n_racks <= 6 and _u_mm(first, n_racks, u_count) < _u_wide(n_racks):
        return [[(first, max(n_racks, PER_ROW))]] if n_racks else []
    rows = -(-n_racks // PER_ROW)
    if rows == 2:
        return [[(first / 2, PER_ROW)] * 2]
    pages, left = [[(first, PER_ROW)]], rows - 1
    while left:
        k = min(left, 3) if left != 4 else 2
        pages.append([(PAGE_MM / k, PER_ROW)] * k)
        left -= k
    return pages


def _u_mm(height: float, per_row: int, u_count: int) -> float:
    return (height - CAPTION_MM - (4 if per_row > PER_ROW else 0)) / (u_count + draw.FRAME_U)


def _u_wide(per_row: int) -> float:
    """mm per U at which a small drawing is as wide as its cell."""
    return (177.6 / per_row - 2) * draw.U / (draw.W + 2 * draw.RAIL)


def _minis(racks: List[Dict[str, Any]], n_types: int) -> str:
    out, i = [], 0
    for page_no, page in enumerate(mini_rows(len(racks), n_types, max((r["uCount"] for r in racks), default=0))):
        for j, (h, per_row) in enumerate(page):
            row = racks[i:i + per_row]
            i += per_row
            u_mm = min(_u_wide(per_row), _u_mm(h, per_row, max(r["uCount"] for r in row)))
            cells = "".join(_mini(r, u_mm, len(racks) <= 6) for r in row) + "<td></td>" * (per_row - len(row))
            out.append(f'<table class="minis{" brk" if page_no and not j else ""}"><tr style="height:{h - 1:.1f}mm;background:#fff">{cells}</tr></table>')
    return "".join(out)


def _row(x: Dict[str, Any]) -> list:
    hw_end = x["hw"]["endDate"]
    where = f"<b>{esc(x['rackName'])}</b>" + _small(x["uText"]) if x["placed"] else "Chưa đặt tủ" + _small(x["siteCode"] or x["location"] or "—")
    qty = _small(f"Số lượng {vn(x['qty'])}" + (", cần tách dòng để vẽ" if x["placed"] else "")) if x["qty"] > 1 else ""
    level = level_pill(x["level"]) if not x["noData"] else '<span class="small-note">Thiếu ngày dùng</span>'
    return [f"<b>{esc(x['name'])}</b>" + qty, esc(x["brand"] or "—") + _small(x["model"] or "—"), esc(x["serial"] or "—") + _small(x["assetTag"] or "—"),
            where, esc(x["business"] or "—"), short_date(x["acquiredOn"]) + _small(x["ageText"]),
            (short_date(hw_end) if hw_end else "—") + _small(COVER_TEXT[x["cover"]]), level]


def _lists(d: Dict[str, Any]) -> str:
    head = ["Thiết bị", "Hãng · model", "Serial · mã tài sản", "Vị trí", "Hệ thống", "Mua · tuổi", "Bảo hành đến", "Đánh giá"]
    return "".join(f'<div class="grp">{draw.icon(t["type"], 14)}&nbsp; <b>{esc(t["label"])}</b> <span>· {vn(t["devices"])} thiết bị</span></div>'
                   + data_table(head, [_row(x) for x in d["items"] if x["draw"] == t["type"]]) for t in d["types"])


def render_html(d: Dict[str, Any], username: str) -> str:
    generated = now_str()
    k, racks, limit = d["kpis"], d["racks"], age_text(d["limitMonths"])
    headline = (f"{vn(k['devices'])} thiết bị và {vn(k['racks'])} tủ rack; {vn(k['ge5'])} thiết bị đã dùng từ {limit}, "
                f"{vn(k['expired'])} thiết bị hết hợp đồng bảo hành phần cứng." if k["devices"] else
                f"Chưa có thiết bị nào trong phạm vi này; {vn(k['racks'])} tủ rack.")
    tiles = stat_tiles_html([
        {"label": "Thiết bị", "value": vn(k["devices"]), "sub": f"{vn(len(d['types']))} loại, {vn(k['unplaced'])} chưa đặt tủ", "cls": "na"},
        {"label": "Tủ rack", "value": vn(k["racks"]), "sub": f"còn {vn(k['freeU'])} U trống", "cls": "na"},
        {"label": f"Dùng từ {limit}", "value": vn(k["ge5"]), "sub": f"{vn(k['unknownAge'])} thiết bị chưa có ngày dùng", "cls": "warn" if k["ge5"] else "ok"},
        {"label": "Hết bảo hành", "value": vn(k["expired"]), "sub": f"{vn(k['none'])} chưa ghép hợp đồng", "cls": "bad" if k["expired"] else "ok"}])
    drawn = bool(racks) and len(racks) <= MAX_DRAWN
    note = "" if drawn or not racks else (f'<div class="small-note">Báo cáo có trên {MAX_DRAWN} tủ nên chỉ in hình nhỏ; bản vẽ từng tủ xem báo cáo '
                                          '“Bản vẽ mặt tủ”.</div>')
    if k["partnerText"]:
        note += f'<div class="small-note">{esc(k["partnerText"])}</div>'
    pages = "".join(rack_page(r, title=f"3.{i}. ") for i, r in enumerate(racks, 1)) if drawn else ""
    missing = (f'<div class="small-note">{vn(d["noSite"])} thiết bị chưa xác định site không nằm trong báo cáo này.</div>' if d["noSite"] else "")
    level_note = ("Đánh giá ở mục này theo tuổi và bảo hành phần cứng, như trang Thiết bị. Hết bảo hành là hết hợp đồng bảo hành phần cứng ghi trong Opex; "
                  "Chưa rõ gồm chưa ghép hợp đồng, hợp đồng chưa bắt đầu và không mua bảo hành.")
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{base_css('Danh mục thiết bị và tủ rack', generated)}{exec_visual_css()}{_css()}</style></head><body>
<div class="cover-header"><div><div class="eyebrow">Infrastructure Capacity Ops · Trung tâm dữ liệu · {esc(generated.split(' ')[-1])}</div>
<div class="cover-title" style="margin-bottom:6px">Danh mục thiết bị và tủ rack</div>
<div class="meta-row"><span>Phạm vi: <b>{esc(site_text(d) or 'Tất cả site')}</b></span><span>Lập bởi: <b>{esc(username)}</b></span></div></div></div>
<div class="exec-brief {d['level']}"><div class="exec-brief-head">{level_pill(d['level'])}<span class="exec-brief-title">Tuổi và bảo hành</span></div>
<div class="exec-brief-headline">{esc(headline)}</div><div class="stat-row" style="margin-bottom:0">{tiles}</div></div>{missing}
<div class="section"><div class="section-title">1. Cơ cấu theo loại</div>{_types(d, limit) if d["types"] else '<div class="small-note">Chưa có thiết bị.</div>'}</div>
<div class="section"><div class="section-title">2. Tủ rack <span class="small-note">(mức theo U, điện và tải trọng)</span></div>
{_minis(racks, len(d["types"])) or '<div class="small-note">Chưa có tủ rack.</div>'}{note}</div>
{f'<div class="brk">{pages}</div>' if pages else ""}
<div class="section{' brk' if drawn else ''}"><div class="section-title">{4 if drawn else 3}. Danh mục thiết bị</div><div class="section-sub">{level_note}</div>
<div class="lst">{_lists(d) or '<div class="small-note">Chưa có thiết bị.</div>'}</div></div></body></html>"""


def build_pdf(d: Dict[str, Any], username: str) -> bytes:
    return html_to_pdf_bytes(render_html(d, username))
