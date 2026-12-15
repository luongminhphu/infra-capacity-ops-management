"""PDF "Bản vẽ mặt tủ" (A4, HSC): one page per rack, front and rear face side by side, one table row per U, devices as
rowspan blocks. Drawing data comes from racks.calc.elevation; numbers from racks.service.report (one source)."""
from typing import Any, Dict, Optional

from .pdf_kit import COLORS, base_css, esc, html_to_pdf_bytes, level_pill as _pill, now_str, vn as _vn
from .racks import calc
from .racks.text import btu_text, kg_text, redundancy_text

_STYLE = {"device": ("surface2", "ink"), "passive": ("surface", "muted"), "blank": ("divider", "faint"),
          "body": ("surface", "faint"), "reservation": (None, "primary")}
_KIND_TEXT = {"device": "Thiết bị", "passive": "Thụ động", "blank": "Tấm che", "body": "Thiết bị cả thân (mặt trước)", "reservation": "Giữ chỗ"}


def _css() -> str:
    c = COLORS
    cells = "".join(f".k-{k} {{ background:{c[bg] if bg else 'repeating-linear-gradient(135deg,#fff 0,#fff 3px,' + c['divider'] + ' 3px,' + c['divider'] + ' 4px)'};"
                    f" color:{c[fg]}; }}" for k, (bg, fg) in _STYLE.items())
    return f"""
.rack-page + .rack-page {{ break-before:page; page-break-before:always; }}
.rack-title {{ font-size:14px; font-weight:700; color:{c['ink']}; border-left:3px solid {c['primary']}; padding-left:8px; }}
.rack-meta {{ font-size:9px; color:{c['muted']}; margin:3px 0 8px 11px; }}
table.faces {{ width:100%; border-collapse:separate; border-spacing:6px 0; }} table.faces > tbody > tr > td {{ width:50%; vertical-align:top; padding:0; }}
.face-head {{ font-size:10px; font-weight:700; color:{c['ink']}; margin-bottom:3px; }}
table.elev {{ width:100%; border-collapse:collapse; table-layout:fixed; font-size:7px; }}
table.elev td {{ border:0.5px solid {c['border']}; padding:0 3px; overflow:hidden; white-space:nowrap; }}
table.elev td.u {{ width:7mm; text-align:right; color:{c['faint']}; background:#fff; }}
{cells}
.lg {{ display:inline-block; padding:0 5px; border:0.5px solid {c['border']}; margin-right:2px; }}
.extra {{ font-size:8.5px; color:{c['ink']}; margin:6px 0 0 11px; }}
"""


def _face(rack: Dict[str, Any], face: str) -> str:
    el = calc.elevation(rack, face)
    rows, h = [], min(4.1, 200 / max(rack["uCount"], 1))   # mm per U: a 60 U rack still fits one A4 page (Gate 2 F4)
    for r in el["rows"]:
        b = r["block"]
        cell = ("" if r["covered"] else f'<td class="k-{b["kind"]}" rowspan="{b["span"]}">{esc(b["name"])}</td>' if b else "<td></td>")
        rows.append(f'<tr style="height:{h:.2f}mm"><td class="u">{r["u"]}</td>{cell}</tr>')
    title = "Mặt trước" if face == "front" else "Mặt sau"
    return f'<div class="face-head">{title}</div><table class="elev"><tbody>{"".join(rows)}</tbody></table>', el["extra"], el["noU"]


def _page(r: Dict[str, Any]) -> str:
    (front, ex_f, nu_f), (rear, ex_r, nu_r) = _face(r, "front"), _face(r, "rear")
    extra, no_u = list(dict.fromkeys(ex_f + ex_r)), list(dict.fromkeys(nu_f + nu_r))
    kw = f"{_vn(r['totalW'] / 1000, 2)} kW" + (f" / {_vn(r['powerKw'], 1)} kW dùng được" if r.get("powerKw") else "")
    kg = f"kg: {kg_text(r)}" + (f" / {_vn(r['maxKg'], 0)}" if r.get("maxKg") else "")
    feeds = "" if not r["feedsOut"] else f" · Dự phòng A/B: {esc(redundancy_text(r))}"
    return (f'<div class="rack-page"><div class="rack-title">{esc(r["name"])} {_pill(r["level"])}</div>'
            f'<div class="rack-meta">{esc(r["place"])} · U dùng {_vn(r["usedU"])} / {_vn(r["uCount"])} · {kw} · {kg} · BTU/h: {btu_text(r)}{feeds}</div>'
            f'<table class="faces"><tbody><tr><td>{front}</td><td>{rear}</td></tr></tbody></table>'
            + ('<div class="extra"><b>Không chiếm U:</b> ' + esc(", ".join(no_u)) + "</div>" if no_u else "")
            + ('<div class="extra"><b>Chưa vẽ được:</b><br>' + "<br>".join(esc(x) for x in extra) + "</div>" if extra else "")
            + '<div class="extra">Chú thích: ' + " ".join(f'<span class="lg k-{k}">{esc(t)}</span>' for k, t in _KIND_TEXT.items()) + "</div></div>")


def build(data: Dict[str, Any], site_label: str = "", rack_id: Optional[int] = None) -> bytes:
    generated = now_str()
    racks = [r for r in data["racks"] if rack_id is None or r["id"] == rack_id]
    body = "".join(_page(r) for r in racks) or '<div class="small-note">Không có rack nào để vẽ.</div>'
    html = (f'<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{base_css("Bản vẽ mặt tủ", generated)}{_css()}</style></head><body>'
            f'<div class="cover-header"><div><div class="eyebrow">Infrastructure Capacity Ops · Kiểm kê · {esc(generated.split(" ")[-1])}</div>'
            f'<div class="cover-title" style="margin-bottom:6px;">Bản vẽ mặt tủ</div>'
            f'<div class="meta-row"><span>Rack: <b>{_vn(len(racks))}</b></span>{f"<span><b>{esc(site_label)}</b></span>" if site_label else ""}</div></div></div>'
            f'{body}</body></html>')
    return html_to_pdf_bytes(html)
