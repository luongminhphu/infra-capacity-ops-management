"""PDF "Bản vẽ mặt tủ" (A4, HSC): one page per rack — front face, device labels, rear face — drawn by racks.draw from
racks.calc.elevation; numbers from racks.service.report (one source)."""
from typing import Any, Dict, List, Optional

from .pdf_kit import COLORS, base_css, esc, html_to_pdf_bytes, now_str, vn as _vn
from .racks import calc, draw
from .racks.text import btu_text, kg_text, level_mark, redundancy_text

_NOTE_CHARS = 165                                  # characters of one 8.5 px note line across the page


def rack_css() -> str:
    c = COLORS
    return f"""
.rack-page + .rack-page {{ break-before:page; page-break-before:always; }}
.rack-title {{ font-size:14px; font-weight:700; color:{c['ink']}; }}
.rack-meta {{ font-size:9px; color:{c['muted']}; margin:3px 0 6px; }}
table.rack-kpi {{ background:#fff; margin-bottom:2mm; }} table.rack-kpi td {{ border:0; padding:0 3mm 0 0; width:25%; font-size:8px; color:{c['muted']}; vertical-align:top; }}
table.rack-kpi b {{ display:block; font-size:11.5px; color:{c['ink']}; }}
table.rack-kpi i {{ display:block; height:1.4mm; margin-top:0.8mm; border-radius:1mm; background:{c['track_bg']}; }}
table.rack-kpi i i {{ margin:0; background:{c['primary']}; }}
.face-head {{ font-size:9px; font-weight:700; color:{c['ink']}; margin-bottom:1mm; }}
.lg {{ white-space:nowrap; margin-right:7px; }}
.extra {{ font-size:8.5px; color:{c['ink']}; margin-top:4px; }}
.extra.legend {{ margin:0 0 9px; }}
"""


def _kpi(label: str, value: str, pct: Optional[float] = None) -> str:
    bar = "" if pct is None else f'<i><i style="width:{max(0, min(100, pct)):.0f}%"></i></i>'
    return f"<td>{esc(label)}<b>{esc(value)}</b>{bar}</td>"


def _kpis(r: Dict[str, Any]) -> str:
    kw = f"{_vn(r['totalW'] / 1000, 2)}" + (f" / {_vn(r['powerKw'], 1)} kW" if r.get("powerKw") else " kW")
    miss = f" · thiếu số của {_vn(r['missingPower'])} thiết bị" if r["missingPower"] else ""
    return ('<table class="rack-kpi"><tr>' + _kpi("U đã dùng", f"{_vn(r['usedU'])} / {_vn(r['uCount'])} U", r["pctU"])
            + _kpi("Công suất" + miss, kw, r["pctPower"])
            + _kpi("Tải trọng", kg_text(r) + (f" / {_vn(r['maxKg'])}" if r.get("maxKg") else "") + " kg", r["pctKg"])
            + _kpi("Nhiệt", f"{btu_text(r)} BTU/h") + "</tr></table>")


def rack_page(r: Dict[str, Any], title: str = "", first: bool = False, detail: bool = True) -> str:
    """One rack on one page; `title` = escaped HTML before the rack name, `first` = the page also carries the cover header."""
    els = [calc.elevation(r, f) for f in ("front", "rear")]
    extra = list(dict.fromkeys(els[0]["extra"] + els[1]["extra"]))
    notes: List[str] = []
    if no_u := list(dict.fromkeys(els[0]["noU"] + els[1]["noU"])):
        notes.append(f"<b>Không chiếm U:</b> {esc(', '.join(no_u))}")
    if extra:
        notes.append(f"<b>Chưa vẽ được:</b> {esc('; '.join(extra))}")
    # mm the drawing gets: a page is filled to >= 85 % and a 60 U rack with its notes still fits one A4 page
    lines = sum(-(-len(x) // _NOTE_CHARS) for x in notes) + bool(notes)
    feeds = "" if not r["feedsOut"] else f" · Dự phòng A/B: {esc(redundancy_text(r))}"
    body, cut = draw.rack_faces(r, els, (178 if first else 216) - 3.6 * lines, detail)
    if cut:
        notes.append(f"<b>Tên đầy đủ:</b> {esc('; '.join(cut))}")
        body, _ = draw.rack_faces(r, els, (178 if first else 216) - 3.6 * (lines + 1 + -(-len(notes[-1]) // _NOTE_CHARS)), detail)
    return (f'<div class="rack-page"><div class="rack-title">{title}{esc(r["name"])} {level_mark(r)}{" " + esc(r["why"]) if r["why"] else ""}</div>'
            f'<div class="rack-meta">{esc(r["place"])}{feeds}</div>{_kpis(r)}{body}'
            + "".join(f'<div class="extra">{n}</div>' for n in notes) + "</div>")


def legend() -> str:
    shown = [(k, t[0]) for k, t in draw.TYPES.items()] + [("passive", "Thụ động, tấm che")]
    return ('<div class="extra legend">' + " ".join(f'<span class="lg">{draw.icon(k, 10)} {esc(t)}</span>' for k, t in shown)
            + '<span class="lg">Khung nét đứt: Giữ chỗ</span></div>')


def build(data: Dict[str, Any], site_label: str = "", rack_id: Optional[int] = None) -> bytes:
    generated = now_str()
    racks = [r for r in data["racks"] if rack_id is None or r["id"] == rack_id]
    body = "".join(rack_page(r, first=i == 0, detail=len(racks) <= draw.MAX_DETAIL) for i, r in enumerate(racks)) or '<div class="small-note">Không có rack nào để vẽ.</div>'
    html = (f'<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{base_css("Bản vẽ mặt tủ", generated)}{rack_css()}</style></head><body>'
            f'<div class="cover-header"><div><div class="eyebrow">Infrastructure Capacity Ops · Kiểm kê · {esc(generated.split(" ")[-1])}</div>'
            f'<div class="cover-title" style="margin-bottom:6px;">Bản vẽ mặt tủ</div>'
            f'<div class="meta-row"><span>Rack: <b>{_vn(len(racks))}</b></span>{f"<span><b>{esc(site_label)}</b></span>" if site_label else ""}</div></div></div>'
            f'{legend()}{body}</body></html>')
    return html_to_pdf_bytes(html)
