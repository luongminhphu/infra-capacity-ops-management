"""Biên bản kiểm kê tài sản Data Center (KK): a sheet to print, fill in by hand and sign (ITD / ADM / FAD). `build` is the one source of the
PDF (here) and the Excel (excel_dc_inventory.py). No warranty, Opex or level on it (owner, 25/12/2026)."""
import datetime as dt
import io
import re
from typing import Any, Dict, List, Optional, Tuple

from .dc_assets import row_name
from .pdf_kit import COLORS, base_css, esc, html_to_pdf_bytes, now_str, vn
from .racks.text import u_text

TITLE = "Biên bản kiểm kê tài sản Data Center"
PARTIES = ("Đại diện IT (ITD)", "Đại diện Hành Chánh (ADM)", "Đại diện Kế Toán (FAD)")
RESULTS = ("Khớp", "Lệch", "Không thấy")
# (title, width in % of the sheet, key of a line; None = filled in by hand)
COLS = (("STT", 3.5, "no"), ("Mã tài sản", 11.5, "assetTag"), ("Thiết bị", 11, "name"), ("Hãng · model", 12.5, "product"), ("Serial", 10.5, "serial"),
        ("Địa điểm", 5.5, "site"), ("Vị trí đặt", 10.5, "place"), ("SL", 3, "qty"), ("Kết quả", 8, None), ("Ghi chú", 24, None))
QTY_AT, RESULT_AT = 8, 9                            # their places in COLS, from 1 (the totals row, the drop-down)
EXTRA_TITLE, EXTRA_ROWS = "Tài sản có thực tế nhưng không có trong sổ", 3
EXTRA_COLS = (("Mã tài sản", 15), ("Thiết bị", 19), ("Serial", 16), ("Địa điểm", 8), ("Vị trí đặt", 16), ("Ghi chú", 26))
OWNER = "Chủ sở hữu tài sản"
OWNER_NOTE = "(dòng nào khác thì ghi ở Ghi chú)"
ISO_NOTE = "Dùng để rà soát danh mục tài sản theo ISO/IEC 27001:2022, Phụ lục A 5.9."
NO_SITE = "Chưa rõ"
TOP_MM, BOTTOM_MM, LINE_MM = 13, 14, 7              # page margins; one ruled line of "Kết luận"


def _place(x: Dict[str, Any], parent: Optional[Dict[str, Any]]) -> str:
    if parent:
        return f"Trong {row_name(parent)}" + (f" · {x['slot']}" if x["slot"] else "")
    if x["rackId"]:
        return x["rackName"] + (f" · {u_text(x)}" if x["uStart"] is not None else "")
    return "" if x["siteFrom"] == "location" else x["location"] or ""       # the location is only the site's name: left for the pen


def _natural(s: Optional[str]) -> list:
    return [(0, int(p), "") if p.isdecimal() else (1, 0, p) for p in re.split(r"(\d+)", (s or "").lower()) if p]


def build(d: Dict[str, Any], ids: set, filters: str, period: str, date: Optional[dt.date], by: str) -> Dict[str, Any]:
    """`d` = the whole dc_assets.listing. Every device of `ids` still in use is one line: by site, rack, U from the top; an inner component
    follows its parent's place even when the parent itself is not in `ids`."""
    live = {x["id"]: x for x in d["items"] if not x["removed"]}
    picked = []
    for x in live.values():
        if x["id"] in ids:
            parent = live.get(x["parentId"]) if x["component"] else None
            at = parent or x
            key = (not at["siteCode"], at["siteCode"] or "", not at["rackId"], _natural(at["rackName"]), -(at["uStart"] or 0), _natural(row_name(at)), at["id"],
                   bool(parent), _natural(x["slot"]), x["id"])
            picked.append((key, at["siteCode"] or NO_SITE, _place(x, parent), x))
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for no, (_, site, place, x) in enumerate(sorted(picked, key=lambda p: p[0]), 1):
        groups.setdefault(site, []).append({"no": no, "id": x["id"], "assetTag": x["assetTag"], "name": row_name(x), "serial": x["serial"], "site": site, "place": place,
                                            "product": " · ".join(filter(None, (x["brand"], x["model"]))), "qty": x["qty"] or 1})
    n, qty, parts = len(picked), sum(x["qty"] for xs in groups.values() for x in xs), sum(p[3]["component"] for p in picked)
    size = f"{vn(n)} dòng, tổng số lượng {vn(qty)}"
    scope = f"{'Kiểm kê một phần: ' if n < len(live) else 'Toàn bộ sổ: '}{size}" + (f" (gồm {vn(parts)} thành phần trong)" if parts else "") \
        + (f", trên {vn(len(live))} dòng đang dùng của sổ" if n < len(live) else "")
    today = f"{dt.date.fromisoformat(d['today']):%d/%m/%Y}"
    return {"groups": groups, "rows": n, "qty": qty, "sites": ", ".join(groups), "scope": scope, "filters": filters, "period": period, "by": by,
            "date": f"{date:%d/%m/%Y}" if date else "", "today": today,
            # the signatures often have a page of their own: it says which list they belong to
            "confirm": f"Ba bên xác nhận biên bản kiểm kê{f' {period}' if period else ''}, số liệu sổ tính đến {today}, gồm {size}."}


def _css() -> str:
    c, line = COLORS, f"0.6px solid {COLORS['faint']}"
    return f"""@page {{ size:A4 landscape; margin:{TOP_MM}mm 12mm {BOTTOM_MM}mm; @top-left {{ content:none; }} @top-right {{ content:none; }} }}
tbody tr:nth-child(even) {{ background:none; }} td {{ background:none; }}
.form-hd td, .meta td {{ border:0; padding:0; }} .form-hd {{ margin-bottom:3mm; }} .form-hd .cover-logo {{ max-height:16mm; max-width:52mm; }} .form-hd h1 {{ font-size:20px; text-align:center; color:{c['primary_dark']}; }}
.form-hd .sub {{ text-align:center; font-size:12px; color:{c['muted']}; }} .form-hd .code {{ font-size:10px; line-height:1.9; white-space:nowrap; }}
.meta {{ margin-bottom:3mm; font-size:11px; }} .meta td {{ padding:0.8mm 4mm 0.8mm 0; width:50%; vertical-align:top; overflow-wrap:anywhere; }}
.inv {{ table-layout:fixed; font-size:10.6px; line-height:1.3; }} .inv th, .inv td {{ border:{line}; padding:1.2mm 1.4mm; overflow-wrap:anywhere; }}
.inv th {{ color:{c['ink']}; font-size:9.8px; text-align:center; vertical-align:middle; }} .inv td {{ height:8.5mm; }} .inv .c {{ text-align:center; }}
.inv .g {{ break-after:avoid; }} .inv .g td {{ height:auto; background:{c['surface2']}; font-weight:700; }} .inv .t td {{ font-weight:700; }}
.inv .ck {{ font-size:9px; line-height:1.35; padding:0.7mm 1.4mm; }} .bx {{ display:inline-block; width:2.3mm; height:2.3mm; border:0.7px solid {c['ink']}; margin-right:1.2mm; vertical-align:-0.2mm; }}
.h {{ font-size:11px; font-weight:700; margin:4mm 0 1.5mm; break-after:avoid; }} .line {{ border-bottom:0.6px dotted {c['faint']}; height:{LINE_MM}mm; }}
.end {{ break-inside:avoid; padding-top:4mm; font-size:11px; }} .sig {{ margin-top:3mm; table-layout:fixed; }} .sig td {{ border:{line}; text-align:center; vertical-align:top; padding:2.5mm; font-size:11.5px; }}
.sig i {{ color:{c['muted']}; font-size:10px; }} .sig .nm {{ margin-top:22mm; text-align:left; font-size:10.5px; line-height:1.8; }}"""


def marks(doc: Dict[str, Any]) -> Tuple[Tuple[str, Optional[str]], ...]:
    """Top right of the form, PDF and Excel: from the register; the number of this very form is written by hand."""
    return ("Mã biểu mẫu", doc["code"]), ("Phiên bản", doc["version"]), ("Số biên bản", None)


def _head(cols) -> str:
    return "<thead><tr>" + "".join(f'<th style="width:{c[1]}%">{esc(c[0])}</th>' for c in cols) + "</tr></thead>"


def _blank(label: str, n: int) -> str:
    return f"{esc(label)}: {'.' * n}"


def render_html(d: Dict[str, Any], doc: Dict[str, Any], lines: int = 2) -> str:
    checks = "<br>".join(f'<span class="bx"></span>{r}' for r in RESULTS)
    tail = f'<td class="ck">{checks}</td><td></td></tr>'
    body = []
    for site, xs in d["groups"].items():
        body.append(f'<tr class="g"><td colspan="{len(COLS)}">Địa điểm {esc(site)} · {vn(len(xs))} dòng</td></tr>')
        body += ["<tr>" + "".join(f'<td{" class=c" if k in ("no", "site", "qty") else ""}>{esc(vn(x[k]) if k in ("no", "qty") else x[k] or "")}</td>' for _, _, k in COLS if k) + tail
                 for x in xs]
    counts = " &nbsp; ".join(_blank(r, 12) for r in (*RESULTS, "Ngoài sổ"))
    sig = "".join(f'<td><b>{p}</b><br><i>Ký, ghi rõ họ tên</i><div class="nm">{_blank("Họ tên", 44)}<br>Ngày: ........ / ........ / ............</div></td>' for p in PARTIES)
    img = f'<img class="cover-logo" src="{esc(doc["logo"])}" alt="Logo"/>' if doc["logo"] else ""
    meta = lambda k, v, n=60: f"{k}: <b>{esc(v)}</b>" if v else _blank(k, n)  # noqa: E731
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{base_css('', now_str(), doc)}{_css()}</style></head><body>
<table class="form-hd"><tr><td style="width:22%">{img}</td><td><h1>{TITLE}</h1><div class="sub">{meta("Kỳ kiểm kê", d["period"])}</div></td>
<td style="width:22%" class="code">{"<br>".join(meta(k, v, 26) for k, v in marks(doc))}</td></tr></table>
<table class="meta"><tr><td>{meta("Ngày kiểm kê", d["date"])}</td><td>{meta("Số liệu sổ tính đến", d["today"])}</td></tr>
<tr><td>{meta("Địa điểm", d["sites"])}</td><td>{meta("Phạm vi", d["scope"])}</td></tr>
<tr><td>{meta("Người lập", d["by"])}</td><td>{_blank(OWNER, 50)} <span class="small-note">{OWNER_NOTE}</span></td></tr>
{f'<tr><td colspan="2">{meta("Bộ lọc", d["filters"])}</td></tr>' if d["filters"] else ""}</table>
<table class="inv">{_head(COLS)}<tbody>{"".join(body)}<tr class="t"><td colspan="{QTY_AT - 1}" style="text-align:right">Tổng cộng</td><td class="c">{vn(d["qty"])}</td><td></td><td></td></tr></tbody></table>
<div class="h">{EXTRA_TITLE}</div><table class="inv">{_head(EXTRA_COLS)}<tbody>{("<tr>" + "<td></td>" * len(EXTRA_COLS) + "</tr>") * EXTRA_ROWS}</tbody></table>
<div class="h">Kết luận và kiến nghị</div>{'<div class="line"></div>' * lines}
<div class="end">{esc(d["confirm"])} &nbsp; {counts}<table class="sig"><tr>{sig}</tr></table><div class="small-note">{ISO_NOTE}</div></div></body></html>"""


def _measure(pdf: bytes) -> Tuple[int, float]:
    """Pages, and the empty height (mm) at the foot of the page before the signatures (of the only page when there is one)."""
    import pdfplumber
    with pdfplumber.open(io.BytesIO(pdf)) as doc:
        page = doc.pages[max(0, len(doc.pages) - 2)]
        foot = float(page.height) - BOTTOM_MM * 72 / 25.4
        return len(doc.pages), (foot - max(o["bottom"] for kind in ("chars", "rects", "lines", "curves") for o in getattr(page, kind) if o["bottom"] <= foot + 1)) / 72 * 25.4


def build_pdf(d: Dict[str, Any], doc: Dict[str, Any]) -> bytes:
    """`doc` = documents.service.frame("dc-inventory").
    The signature block never breaks, so it may leave the page before it short: that room becomes ruled lines under "Kết luận"
    (never blank asset rows, which could be filled in after signing)."""
    pdf = html_to_pdf_bytes(render_html(d, doc))
    pages, gap = _measure(pdf)
    more = int(gap // LINE_MM)
    if more <= 2:
        return pdf
    filled = html_to_pdf_bytes(render_html(d, doc, 2 + more))
    return filled if _measure(filled)[0] == pages else pdf        # the room came from a tall asset row: lines at the end only push the signatures away
