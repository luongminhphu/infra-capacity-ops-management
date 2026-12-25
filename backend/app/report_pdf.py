"""
A4 PDF report generation (Executive + Technical Detail views) for VMware
Capacity Ops Management.

Renders an HTML+CSS document with WeasyPrint. Reuses the same capacity /
compliance calculations as the dashboard and CSV export (see capacity.py) so
numbers in the PDF always match the live UI. No external chart images —
utilization bars and the VM power-state donut are drawn as inline SVG so the
report has zero network dependencies and renders identically every time.
"""
import contextvars
import datetime as dt
import html
import itertools
import math
import re
from typing import Any, Dict, List, Optional, Tuple

from weasyprint import HTML
from weasyprint.urls import URLFetcher

from . import capacity
from .shared import workers
from .shared.identity import short_name
from .shared.levels import LEVEL_RANK, LEVEL_TEXT
from .shared.text import vn_num
from .timeutil import now_vn_str, parse_iso_to_vn_str

_SVG_UID = itertools.count()

# ---------------------------------------------------------------------------
# Cool-tone print palette (unified with the in-app dashboard's slate-blue
# theme, but flattened to light-background print colors for legibility on
# paper / PDF viewers).
# ---------------------------------------------------------------------------
COLORS = {
    # HSC Design System on white paper (design-system/ico/MASTER.md, light theme roles).
    # Text pairs pass WCAG AA on white: ink 13.6, muted 6.51, faint 5.07, ok 5.44, bad 6.03, crit 8.37.
    "ink": "#0B2D5C",
    "muted": "#465F83",
    "faint": "#597090",
    "border": "#CED5DE",
    "divider": "#E7EAEF",
    "surface": "#F4F6F8",
    "surface2": "#EDF1F5",
    # Headline blue = HSC sb40 (6.59 on white); logo blue kept for marks / rules.
    "primary": "#165AB8",
    "primary_dark": "#074B9B",
    "accent": "#147E8F",
    "ok": "#187A2C",
    "ok_bg": "#E4F4E7",
    # sy10 is 4.40 on white: use for marks and >= 14 px bold numbers only; pill labels are ink.
    "warn": "#8F7611",
    "warn_bg": "#FFF3B8",
    "bad": "#B82E37",
    "bad_bg": "#F6E6E7",
    "crit": "#8F282D",
    "crit_bg": "#F2E5E6",
    # VƯỢT NGƯỠNG pill is a solid block (white on sr40 = 6.03), same as the web.
    "crit_solid": "#B82E37",
    "na": "#597090",
    "na_bg": "#F0F2F5",
    # Unfilled 100 % track behind gauges / bar cells: visibly darker than surface2
    # so the full extent reads at a glance.
    "track_bg": "#CED5DE",
    # Chart series validated with the dataviz validator (light): sb40, sc40, sm50; then neutral.
    "series1": "#165AB8",
    "series2": "#23A4B8",
    "series3": "#B729FE",
    "series_other": "#898C8F",
}

STATUS_COLOR = {"ok": ("ok", "ok_bg"), "warn": ("warn", "warn_bg"), "bad": ("bad", "bad_bg"),
                "crit": ("crit", "crit_bg"), "na": ("na", "na_bg")}

SEVERITY_COLOR = {"critical": ("crit", "crit_bg"), "warning": ("warn", "warn_bg"), "info": ("primary", "surface2")}
SEVERITY_LABEL_VI = {"critical": "Vượt ngưỡng", "warning": "Theo dõi", "info": "Thông tin"}   # words of the 4-level glyphs (rule 6)

# Canonical list of compliance-finding types, mirrored from capacity.build_compliance_findings().
# Used to validate/label the optional report-export type filter (?types=... on /api/reports/pdf).
ALL_FINDING_TYPES = ["host_cpu", "host_ram", "overcommit_cpu", "overcommit_ram", "vm_idle", "vm_off", "vm_overprovision"]


def _finite(v) -> bool:
    return v is not None and isinstance(v, (int, float)) and math.isfinite(v)


def esc(v: Any) -> str:
    if v is None:
        return ""
    return html.escape(str(v))


def fmt_num(v, decimals: int = 1, suffix: str = "") -> str:
    if not _finite(v):
        return "—"
    try:
        return f"{vn_num(v, decimals)}{suffix}"
    except Exception:
        return "—"


def fmt_int(v) -> str:
    if v is None:
        return "—"
    try:
        return vn_num(int(round(v)))
    except Exception:
        return "—"


def fmt_pct(v, decimals: int = 1) -> str:
    if not _finite(v):
        return "—"
    return f"{vn_num(v, decimals)}%"


# Status glyphs (lucide paths) — the 4 levels differ by shape and weight, not by hue alone,
# so a black-and-white print still reads (MASTER.md §Trạng thái).
_STATUS_GLYPH = {
    "ok": '<circle cx="12" cy="12" r="10"/><path d="m9 12 2 2 4-4"/>',
    "warn": '<path d="M2.06 12.35a1 1 0 0 1 0-.7 10.75 10.75 0 0 1 19.88 0 1 1 0 0 1 0 .7 10.75 10.75 0 0 1-19.88 0"/><circle cx="12" cy="12" r="3"/>',
    "bad": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
    "crit": '<path d="M2.59 16.73A2 2 0 0 1 2 15.31V8.69a2 2 0 0 1 .59-1.41l4.69-4.69A2 2 0 0 1 8.69 2h6.62a2 2 0 0 1 1.41.59l4.69 4.69A2 2 0 0 1 22 8.69v6.62a2 2 0 0 1-.59 1.41l-4.69 4.69a2 2 0 0 1-1.41.59H8.69a2 2 0 0 1-1.41-.59z"/><path d="m15 9-6 6"/><path d="m9 9 6 6"/>',
    "na": '<circle cx="12" cy="12" r="9" stroke-dasharray="3 3.3"/>',
}


def status_pill(status: Optional[Dict[str, str]]) -> str:
    """Status mark: label in ink, hue in the glyph + tint; crit is a solid block with white text."""
    if not status:
        status = {"text": "NA", "cls": "na"}
    cls = status.get("cls", "na")
    if cls not in _STATUS_GLYPH:
        cls = "na"
    fg_key, bg_key = STATUS_COLOR.get(cls, STATUS_COLOR["na"])
    text_color, glyph_color, bg = COLORS["ink"], COLORS[fg_key], COLORS[bg_key]
    extra = ""
    if cls == "crit":
        text_color = glyph_color = "#FFFFFF"
        bg = COLORS["crit_solid"]
    elif cls == "ok":
        bg = "#FFFFFF"
        extra = f"border-color:{COLORS['border']};"
    elif cls == "warn":
        glyph_color = COLORS["ink"]
    elif cls == "bad":
        extra = f"border-left:2px solid {COLORS['bad']};"
    glyph = (f'<svg width="8" height="8" viewBox="0 0 24 24" fill="none" stroke="{glyph_color}" stroke-width="2.6" '
             f'stroke-linecap="round" stroke-linejoin="round" style="vertical-align:-1px;margin-right:3px">'
             f'{_STATUS_GLYPH[cls]}</svg>')
    return (f'<span class="pill" style="color:{text_color};background:{bg};border-color:{bg};{extra}">'
            f'{glyph}{esc(status.get("text", "NA"))}</span>')


def svg_bullet(pct: Optional[float], width: int = 92, height: int = 8) -> str:
    """Bullet bar on a 0–120 % scale with notches at 80 % (THEO DÕI) and 100 % (limit) — same mark as
    the web's uiBullet. Fill is the series color; the status is said by the pill next to it."""
    w = 0.0 if not _finite(pct) else max(0.0, min(float(pct), 120.0)) / 120.0 * width
    n80, n100 = width * 80 / 120, width * 100 / 120
    return (f'<svg width="{width}" height="{height + 4}" viewBox="0 0 {width} {height + 4}" style="vertical-align:middle">'
            f'<rect x="0" y="2" width="{width}" height="{height}" rx="1.5" fill="{COLORS["surface2"]}" stroke="{COLORS["border"]}" stroke-width=".6"/>'
            f'<rect x="0" y="2" width="{w:.1f}" height="{height}" rx="1.5" fill="{COLORS["series1"]}"/>'
            f'<rect x="{n80 - .6:.1f}" y="0" width="1.2" height="{height + 4}" fill="{COLORS["faint"]}"/>'
            f'<rect x="{n100 - .8:.1f}" y="0" width="1.6" height="{height + 4}" fill="{COLORS["ink"]}"/></svg>')


def bar_cell(pct: Optional[float], cls: str = "ok", width_px: int = 108, height_px: int = 15, max_scale: float = 100.0) -> str:
    """Progress-bar cell whose fill width is always a FAITHFUL proportion of
    `pct / max_scale` -- two different percentages never render as the same
    bar length. `max_scale` defaults to 100 because every current call site
    passes an already-computed 0-100 percentage (of an overcommit threshold
    or of allocated storage); pass a different value only for a metric that
    is genuinely NOT a plain percentage.

    The label is drawn INSIDE the colored fill (solid white, centered) only
    when the true fill is wide enough to hold it without inflating the bar;
    otherwise it is drawn just to the right of the fill in muted ink, on the
    plain track -- the same fallback `svg_ranked_bar_chart` uses -- so a
    small percentage still reads as a visually short bar instead of being
    artificially widened to fit its own text.
    """
    fg_key, _ = STATUS_COLOR.get(cls, STATUS_COLOR["na"])
    color = COLORS[fg_key]
    clamped = 0.0 if not _finite(pct) else max(0.0, min(max_scale, pct))
    fill_w = max(0.0, min(1.0, clamped / max_scale)) * width_px
    r = height_px / 2.0
    font_size = round(height_px * 0.6, 1)
    label = fmt_pct(pct)
    text_y = round(height_px / 2.0 + font_size * 0.35, 1)
    label_w_est = len(label) * font_size * 0.62 + 10
    fill_w_draw = max(height_px if fill_w > 0.5 else 0.0, fill_w)
    parts = [
        f'<svg width="{width_px}" height="{height_px}" viewBox="0 0 {width_px} {height_px}" '
        f'style="display:block;vertical-align:middle;">',
        f'<rect x="0" y="0" width="{width_px}" height="{height_px}" rx="{r:.1f}" fill="{COLORS["track_bg"]}"/>',
        f'<rect x="0" y="0" width="{fill_w_draw:.1f}" height="{height_px}" rx="{r:.1f}" fill="{color}"/>',
    ]
    if fill_w_draw >= label_w_est:
        cx = fill_w_draw / 2.0
        parts.append(f'<text x="{cx:.1f}" y="{text_y}" text-anchor="middle" font-family="Inter, Noto Sans, sans-serif" '
                     f'font-size="{font_size}" font-weight="700" fill="#ffffff">{esc(label)}</text>')
    else:
        lx = min(width_px - 2, fill_w_draw + 4)
        parts.append(f'<text x="{lx:.1f}" y="{text_y}" text-anchor="start" font-family="Inter, Noto Sans, sans-serif" '
                     f'font-size="{font_size}" font-weight="700" fill="{COLORS["muted"]}">{esc(label)}</text>')
    if _finite(pct) and pct > max_scale:
        # Fill is clamped to the cell's full width above -- mark genuine
        # over-threshold values with a small notch near the right edge so
        # "at the cap" and "over the cap" don't look identical.
        nx = width_px - 7
        parts.append(f'<path d="M {nx:.1f} {height_px*0.28:.1f} L {nx+4.5:.1f} {height_px/2:.1f} L {nx:.1f} {height_px*0.72:.1f}" '
                     f'stroke="#ffffff" stroke-width="1.6" fill="none" stroke-linecap="round" stroke-linejoin="round">'
                     f'<title>V\u01b0\u1ee3t ng\u01b0\u1ee1ng c\u1ea5u h\u00ecnh</title></path>')
    parts.append('</svg>')
    return "".join(parts)


def svg_donut(segments: List[Dict[str, Any]], size: int = 120, hole: float = 0.62,
              center_label: Optional[str] = None, center_sub: Optional[str] = None) -> str:
    """segments: [{label, value, color}] — color is a hex string.

    When `center_label` is given (e.g. a total count or headline %), it is
    drawn centered in the donut hole so the chart carries its own headline
    number instead of relying purely on an external legend."""
    total = sum(max(0.0, s.get("value", 0) or 0) for s in segments) or 1.0
    r = size / 2
    cx = cy = r
    stroke_w = r * (1 - hole)
    radius = r - stroke_w / 2
    circumference = 2 * math.pi * radius
    offset = 0.0
    # Faint full-circle track behind the segments so an all-zero / single
    # segment donut still reads as a complete ring rather than a lone arc.
    arcs = [f'<circle cx="{cx}" cy="{cy}" r="{radius}" fill="none" stroke="{COLORS["surface2"]}" stroke-width="{stroke_w}"/>']
    for s in segments:
        val = max(0.0, s.get("value", 0) or 0)
        frac = val / total
        dash = frac * circumference
        gap = circumference - dash
        arcs.append(
            f'<circle cx="{cx}" cy="{cy}" r="{radius}" fill="none" stroke="{s.get("color", "#999")}" '
            f'stroke-width="{stroke_w}" stroke-dasharray="{dash:.2f} {gap:.2f}" '
            f'stroke-dashoffset="{-offset:.2f}" transform="rotate(-90 {cx} {cy})"/>'
        )
        offset += dash
    center = ""
    if center_label is not None:
        label_y = cy + (2 if not center_sub else -2)
        center += (f'<text x="{cx}" y="{label_y:.1f}" text-anchor="middle" font-family="Inter, Noto Sans, sans-serif" '
                   f'font-size="{size*0.16:.1f}" font-weight="800" fill="{COLORS["ink"]}">{esc(center_label)}</text>')
        if center_sub:
            center += (f'<text x="{cx}" y="{cy+size*0.14:.1f}" text-anchor="middle" font-family="Inter, Noto Sans, sans-serif" '
                       f'font-size="{size*0.075:.1f}" fill="{COLORS["muted"]}">{esc(center_sub)}</text>')
    return f'<svg width="{size}" height="{size}" viewBox="0 0 {size} {size}" font-family="Inter, Noto Sans, sans-serif">{"".join(arcs)}{center}</svg>'


GAUGE_ZONES_CPU_RAM = ((0.0, 80.0, "ok"), (80.0, 100.0, "warn"))


def svg_gauge(pct: Optional[float], color: str, size: int = 132, max_scale: float = 100.0,
              label_top: Optional[str] = None, caption: Optional[str] = None,
              zones=GAUGE_ZONES_CPU_RAM) -> str:
    """Semicircular gauge whose track is split into tinted *zones* (safe /
    watch / over) so a reader sees not only the current value but also how
    far it sits from the warning band -- the arc sweep is proportional to
    `pct` (capped at `max_scale`) and drawn in the status `color`.

    The drawn arc always sweeps at most 180 degrees (from the 9-o'clock point
    to some point along the top half of the circle), so it is always the
    *minor* arc between its two endpoints -- the SVG large-arc-flag must
    therefore always be 0 (a previous version flipped it above 50% and the
    arc rendered as a broken fragment outside the viewBox)."""
    w = float(size)
    stroke_w = w * 0.105
    r = w / 2 - stroke_w / 2 - 4
    cx, cy = w / 2, w / 2 + 2
    h = w / 2 + stroke_w / 2 + (30 if (label_top or caption) else 14)

    def polar(deg: float):
        rad = math.radians(deg)
        return cx + r * math.cos(rad), cy - r * math.sin(rad)

    def arc(from_frac: float, to_frac: float, stroke: str, width: float, opacity: float = 1.0, cap: str = "butt") -> str:
        a0 = 180 - 180 * max(0.0, min(1.0, from_frac))
        a1 = 180 - 180 * max(0.0, min(1.0, to_frac))
        xa, ya = polar(a0)
        xb, yb = polar(a1)
        return (f'<path d="M {xa:.1f} {ya:.1f} A {r:.1f} {r:.1f} 0 0 1 {xb:.1f} {yb:.1f}" fill="none" stroke="{stroke}" '
                f'stroke-width="{width:.1f}" stroke-opacity="{opacity}" stroke-linecap="{cap}"/>')

    parts = [f'<svg width="{w:.0f}" height="{h:.0f}" viewBox="0 0 {w:.0f} {h:.0f}" font-family="Inter, Noto Sans, sans-serif">']
    # Zone bands (light tints) underneath, so they read as "background".
    for lo, hi, cls in zones:
        fg_key, _ = STATUS_COLOR.get(cls, STATUS_COLOR["na"])
        parts.append(arc(lo / max_scale, hi / max_scale, COLORS[fg_key], stroke_w, opacity=0.22))
    # Zone boundary ticks.
    for lo, hi, cls in zones[1:]:
        deg = 180 - 180 * (lo / max_scale)
        xi, yi = cx + (r - stroke_w / 2 - 1) * math.cos(math.radians(deg)), cy - (r - stroke_w / 2 - 1) * math.sin(math.radians(deg))
        xo, yo = cx + (r + stroke_w / 2 + 1) * math.cos(math.radians(deg)), cy - (r + stroke_w / 2 + 1) * math.sin(math.radians(deg))
        parts.append(f'<line x1="{xi:.1f}" y1="{yi:.1f}" x2="{xo:.1f}" y2="{yo:.1f}" stroke="{COLORS["muted"]}" stroke-width="1"/>')
    clamped = 0.0 if not _finite(pct) else max(0.0, min(max_scale, pct))
    frac = clamped / max_scale
    if frac > 0.008:
        parts.append(arc(0.0, frac, color, stroke_w * 0.72, cap="round"))
        xe, ye = polar(180 - 180 * frac)
        parts.append(f'<circle cx="{xe:.1f}" cy="{ye:.1f}" r="{stroke_w*0.42:.1f}" fill="#ffffff" stroke="{color}" stroke-width="2"/>')
    label = fmt_pct(pct, 0)
    parts.append(f'<text x="{cx:.1f}" y="{cy-2:.1f}" text-anchor="middle" font-size="{w*0.175:.1f}" font-weight="800" fill="{COLORS["ink"]}">{label}</text>')
    if caption:
        parts.append(f'<text x="{cx:.1f}" y="{cy+9:.1f}" text-anchor="middle" font-size="7.2" fill="{COLORS["muted"]}">{esc(caption)}</text>')
    # Scale end labels.
    x0, y0 = polar(180)
    x1, y1 = polar(0)
    parts.append(f'<text x="{x0:.1f}" y="{y0+stroke_w/2+9:.1f}" text-anchor="middle" font-size="6.8" fill="{COLORS["faint"]}">0%</text>')
    parts.append(f'<text x="{x1:.1f}" y="{y1+stroke_w/2+9:.1f}" text-anchor="middle" font-size="6.8" fill="{COLORS["faint"]}">{max_scale:.0f}%</text>')
    if label_top:
        parts.append(f'<text x="{cx:.1f}" y="{h-4:.1f}" text-anchor="middle" font-size="8.5" font-weight="700" fill="{COLORS["muted"]}">{esc(label_top)}</text>')
    parts.append('</svg>')
    return "".join(parts)


def _nice_ceiling(v: float) -> float:
    """Round `v` up to a 'nice' axis maximum (…, 50, 60, 80, 100, 120, 150, 200, …)."""
    if not _finite(v) or v <= 0:
        return 100.0
    mag = 10 ** math.floor(math.log10(v))
    for m in (1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if m * mag >= v:
            return m * mag
    return 10 * mag


def _wrap_label(label: str, max_chars: int, max_lines: int = 2) -> List[str]:
    """Split a cluster/host name into up to `max_lines` lines on natural
    separators ('-', '_', ' ', '.') so chart category labels stay legible
    instead of being truncated to 'PROD-CLUSTE…'."""
    label = str(label)
    if len(label) <= max_chars:
        return [label]
    tokens = re.split(r"(?<=[-_ .])", label)
    lines, cur = [], ""
    for tok in tokens:
        if cur and len(cur) + len(tok) > max_chars:
            lines.append(cur)
            cur = tok
        else:
            cur += tok
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = (lines[-1][:max_chars - 1] + "…") if len(lines[-1]) > max_chars - 1 else lines[-1] + "…"
    return [ln.strip() for ln in lines if ln.strip()] or [label[:max_chars - 1] + "…"]


def svg_bar_chart(labels: List[str], series: List[Dict[str, Any]], width: int = 720, height: int = 220,
                   max_value: Optional[float] = None, threshold: Optional[float] = None,
                   threshold_label: str = "Ngưỡng", unit: str = "", show_values: bool = True) -> str:
    """series: [{name, color, values}] grouped vertical bars, one group per label.

    Axis scale is derived from the data (a 'nice' ceiling just above the
    tallest bar / the threshold) so bars fill the plot instead of huddling
    at the bottom of a fixed 0-140 range; an optional dashed `threshold`
    line (e.g. 100% of the overcommit policy) gives the bars a reference,
    and each bar carries its own value label so no legend lookup is needed."""
    if not labels:
        return '<div style="color:#597090;font-size:11px;padding:8px 0;">Không có dữ liệu.</div>'
    n_groups = len(labels)
    label_chars = max(6, int((width - 60) / n_groups / 5.2))
    wrapped = [_wrap_label(lb, label_chars) for lb in labels]
    label_lines = max(len(w) for w in wrapped)
    pad_l, pad_r, pad_t, pad_b = 36, 10, 14, 10 + 10 * label_lines
    if threshold is not None:
        pad_r = max(pad_r, 58)
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b
    all_vals = [v for s in series for v in s["values"] if _finite(v)]
    data_max = max(all_vals) if all_vals else 0.0
    if max_value is not None:
        mx = max_value
    else:
        target = max(data_max * 1.15, (threshold or 0) * 1.1, 10.0)
        mx = _nice_ceiling(target)
    mx = mx if mx > 0 else 1.0
    n_series = max(1, len(series))
    group_w = plot_w / n_groups
    bar_gap = group_w * 0.28
    bar_w = (group_w - bar_gap) / n_series
    inner_gap = min(3.0, bar_w * 0.12)

    def y_of(v: float) -> float:
        return pad_t + plot_h * (1 - max(0.0, min(1.0, v / mx)))

    parts = [f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="Inter, Noto Sans, sans-serif">']
    # Soft plot background so the chart reads as one visual block.
    parts.append(f'<rect x="{pad_l}" y="{pad_t}" width="{plot_w:.1f}" height="{plot_h:.1f}" rx="4" fill="{COLORS["surface2"]}"/>')
    steps = 4
    for i in range(steps + 1):
        frac = i / steps
        y = pad_t + plot_h * (1 - frac)
        val = mx * frac
        parts.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{width-pad_r}" y2="{y:.1f}" stroke="#ffffff" stroke-width="1.2"/>')
        parts.append(f'<text x="{pad_l-5}" y="{y+3:.1f}" text-anchor="end" font-size="7.8" fill="{COLORS["muted"]}">{val:.0f}{esc(unit)}</text>')
    if threshold is not None and 0 < threshold <= mx:
        ty = y_of(threshold)
        parts.append(f'<line x1="{pad_l}" y1="{ty:.1f}" x2="{width-pad_r}" y2="{ty:.1f}" stroke="{COLORS["crit"]}" stroke-width="1.2" stroke-dasharray="4 3"/>')
        parts.append(f'<text x="{width-pad_r+4}" y="{ty+3:.1f}" text-anchor="start" font-size="7" font-weight="700" fill="{COLORS["crit"]}">{esc(threshold_label)} {threshold:.0f}{esc(unit)}</text>')
    for gi, label in enumerate(labels):
        gx = pad_l + gi * group_w + bar_gap / 2
        for si, srs in enumerate(series):
            v = srs["values"][gi] if gi < len(srs["values"]) else 0
            v = v if _finite(v) else 0
            bh = max(0.0, min(1.0, v / mx)) * plot_h
            bx = gx + si * bar_w + inner_gap / 2
            bw = max(2.0, bar_w - inner_gap)
            by = pad_t + plot_h - bh
            over = threshold is not None and v > threshold
            fill = COLORS["crit"] if over else srs["color"]
            if bh > 0:
                parts.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="2.5" fill="{fill}"/>')
            if show_values:
                vy = by - 3 if bh > 0 else pad_t + plot_h - 3
                parts.append(f'<text x="{bx+bw/2:.1f}" y="{vy:.1f}" text-anchor="middle" font-size="7.4" font-weight="700" fill="{COLORS["ink"]}">{v:.0f}{esc(unit)}</text>')
        lx = pad_l + gi * group_w + group_w / 2
        for li, line in enumerate(wrapped[gi]):
            parts.append(f'<text x="{lx:.1f}" y="{pad_t+plot_h+10+li*9.5:.1f}" text-anchor="middle" font-size="7.6" font-weight="600" fill="{COLORS["muted"]}">{esc(line)}</text>')
    parts.append('</svg>')
    return "".join(parts)


def svg_ranked_bar_chart(rows: List[Dict[str, Any]], width: int = 330, height: Optional[int] = None,
                          max_scale: float = 100.0, name_max_len: int = 13, top_n: int = 10) -> str:
    """Generic horizontal ranked bar chart: one row per entity (cluster/host/
    datastore), sorted descending by `pct`. The bar is colored by risk status
    (`cls`) and the % label is embedded INSIDE the colored fill (right-aligned)
    when the fill is wide enough, matching the same "label inside the bar"
    treatment as `bar_cell()`; falls back to just outside the fill for very
    short bars so the number never gets clipped or overlaps a badge.

    `rows`: [{"name": str, "pct": float, "cls": "ok"|"warn"|"bad"|"crit"|"na",
              "badge": Optional[int], "badge_crit": bool, "badge_title": str}]
    """
    rows = [r for r in rows if _finite(r.get("pct"))]
    if not rows:
        return '<div style="color:#597090;font-size:11px;padding:8px 0;">Không có dữ liệu.</div>'
    rows = sorted(rows, key=lambda r: r["pct"], reverse=True)[:top_n]

    row_h = 20
    # Reserve enough left padding for the row-name column so long labels
    # (e.g. datastore names truncated at a longer `name_max_len`) never draw
    # past x=0, where inline SVG gets clipped by its own viewBox in
    # WeasyPrint -- that clipping previously ate the first few characters
    # off long names instead of showing the truncation ellipsis.
    pad_l, pad_r, pad_t = max(78, round(name_max_len * 4.8) + 14), 34, 4
    has_badge = any(r.get("badge") for r in rows)
    if has_badge:
        pad_r = 58
    height = height if height is not None else pad_t + len(rows) * row_h + 6
    plot_w = width - pad_l - pad_r

    parts = [f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="Inter, Noto Sans, sans-serif">']
    for i, r in enumerate(rows):
        pct = r["pct"]
        cls = r.get("cls", "na")
        fg_key, _ = STATUS_COLOR.get(cls, STATUS_COLOR["na"])
        y = pad_t + i * row_h
        bar_y = y + 3
        bar_h = row_h - 8
        clamped = max(0.0, min(max_scale, pct))
        bar_w = clamped / max_scale * plot_w
        name = str(r.get("name", ""))
        if len(name) > name_max_len:
            # Middle-ellipsis so the distinguishing suffix (e.g. "-esx07",
            # "-ds02") survives truncation instead of the shared prefix.
            tail = max(5, min(8, name_max_len // 3))
            name = name[:name_max_len - tail - 1] + "…" + name[-tail:]
        label = fmt_pct(pct, 0)
        parts.append(f'<text x="{pad_l-6}" y="{bar_y+bar_h/2+3:.1f}" text-anchor="end" font-size="8.3" fill="{COLORS["ink"]}">{esc(name)}</text>')
        parts.append(f'<rect x="{pad_l}" y="{bar_y:.1f}" width="{plot_w:.1f}" height="{bar_h}" rx="{bar_h/2:.1f}" fill="{COLORS["track_bg"]}"/>')
        fill_w = max(bar_h, bar_w)
        parts.append(f'<rect x="{pad_l}" y="{bar_y:.1f}" width="{fill_w:.1f}" height="{bar_h}" rx="{bar_h/2:.1f}" fill="{COLORS[fg_key]}"/>')
        if bar_w >= 20:
            lx = pad_l + fill_w - 5
            parts.append(f'<text x="{lx:.1f}" y="{bar_y+bar_h/2+2.9:.1f}" text-anchor="end" font-size="7.6" font-weight="700" fill="#ffffff">{label}</text>')
        else:
            lx = pad_l + fill_w + 5
            parts.append(f'<text x="{lx:.1f}" y="{bar_y+bar_h/2+2.9:.1f}" text-anchor="start" font-size="7.6" font-weight="700" fill="{COLORS["muted"]}">{label}</text>')
        if pct > max_scale:
            # Genuine over-threshold value (e.g. "vượt ngưỡng" CPU/RAM) --
            # the fill itself is clamped to the bar's full width above, so
            # add a small chevron just past the bar end as a distinct
            # visual cue that this one is off the top of the scale.
            ov_x = pad_l + plot_w + 4
            ov_y = bar_y + bar_h / 2
            parts.append(f'<path d="M {ov_x:.1f} {ov_y-4:.1f} L {ov_x+5:.1f} {ov_y:.1f} L {ov_x:.1f} {ov_y+4:.1f} Z" fill="{COLORS[fg_key]}"><title>Vượt ngưỡng cấu hình</title></path>')
        badge_n = r.get("badge")
        if badge_n:
            badge_title = r.get("badge_title", "")
            badge_color = COLORS["crit"] if r.get("badge_crit") else COLORS["warn"]
            bx = pad_l + plot_w + (30 if pct > max_scale else 22)
            parts.append(f'<circle cx="{bx}" cy="{bar_y+bar_h/2:.1f}" r="7" fill="{badge_color}"><title>{esc(badge_title)}</title></circle>')
            parts.append(f'<text x="{bx}" y="{bar_y+bar_h/2+2.8:.1f}" text-anchor="middle" font-size="7.5" font-weight="700" fill="#ffffff">{badge_n}<title>{esc(badge_title)}</title></text>')
    parts.append('</svg>')
    return "".join(parts)


# ---------------------------------------------------------------------------
# Shared page chrome
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Snapshot-history section (CPU/RAM change over the last 3/6/12 months) and
# the VM added/removed appendix. Both consume the dicts produced by
# app.history so the PDF always agrees with the web panel.
# ---------------------------------------------------------------------------
# HSC series validated for white paper (dataviz validator): 3 hues, then neutral; never status colors.
HISTORY_SERIES_COLORS = ["#165AB8", "#23A4B8", "#B729FE", "#898C8F", "#074B9B", "#147E8F", "#7BA5E0", "#A38613"]


def _fmt_short_date(iso: Optional[str]) -> str:
    if not iso:
        return "—"
    try:
        return dt.date.fromisoformat(iso[:10]).strftime("%d/%m/%Y")
    except ValueError:
        return iso


def _fmt_delta(v: Optional[float], decimals: int = 1, unit: str = "") -> str:
    if not _finite(v):
        return "—"
    sign = "+" if v > 0 else ("−" if v < 0 else "±")
    return f"{sign}{vn_num(abs(v), decimals)}{unit}"


def _delta_color(v: Optional[float]) -> str:
    if not _finite(v) or abs(v) < 0.05:
        return COLORS["muted"]
    return COLORS["warn"] if v > 0 else COLORS["ok"]


def svg_line_chart(dates: List[str], series: List[Dict[str, Any]], width: int = 320, height: int = 170,
                   threshold: Optional[float] = 100.0, threshold_label: str = "Ngưỡng", unit: str = "%",
                   y_min: Optional[float] = None, y_max: Optional[float] = None, label_left: bool = False) -> str:
    """series: [{name, color, values (aligned to dates, None = gap), dashed}].

    Same visual language as svg_bar_chart: soft plot background, white grid
    lines, 'nice' auto scale that always shows the threshold, dashed red
    threshold line, sparse dd/mm date labels and a value tag on the latest
    point of every solid line so the reader sees "now" without a legend.

    Optional: `y_min` / `y_max` fix the scale (default 0 → nice ceiling); `label_left` prints the threshold
    label at the left end so it never lands on the value tag of the latest point."""
    if not dates or len(dates) < 2:
        return '<div style="color:#597090;font-size:9px;padding:8px 0;">Chưa đủ dữ liệu lịch sử.</div>'
    pad_l, pad_r, pad_t, pad_b = 32, 8, 14, 20
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b
    all_vals = [v for srs in series for v in srs["values"] if _finite(v)]
    data_max = max(all_vals) if all_vals else 0.0
    target = max(data_max * 1.15, (threshold or 0) * 1.1, 10.0)
    mx = _nice_ceiling(target) or 1.0
    lo = 0.0
    if y_min is not None:
        lo, mx = y_min, (y_max if y_max is not None else mx)
    n = len(dates)

    def x_of(i: int) -> float:
        return pad_l + plot_w * (i / (n - 1))

    def y_of(v: float) -> float:
        return pad_t + plot_h * (1 - max(0.0, min(1.0, (v - lo) / (mx - lo))))

    parts = [f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="Inter, Noto Sans, sans-serif">']
    parts.append(f'<rect x="{pad_l}" y="{pad_t}" width="{plot_w:.1f}" height="{plot_h:.1f}" rx="4" fill="{COLORS["surface2"]}"/>')
    steps = 4
    for i in range(steps + 1):
        frac = i / steps
        y = pad_t + plot_h * (1 - frac)
        parts.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{width-pad_r}" y2="{y:.1f}" stroke="#ffffff" stroke-width="1.2"/>')
        parts.append(f'<text x="{pad_l-4}" y="{y+3:.1f}" text-anchor="end" font-size="7.4" fill="{COLORS["muted"]}">{lo + (mx - lo) * frac:.0f}{esc(unit)}</text>')
    if threshold is not None and lo < threshold <= mx:
        ty = y_of(threshold)
        parts.append(f'<line x1="{pad_l}" y1="{ty:.1f}" x2="{width-pad_r}" y2="{ty:.1f}" stroke="{COLORS["crit"]}" stroke-width="1.1" stroke-dasharray="4 3"/>')
        tx, anchor = (pad_l + 4, "start") if label_left else (width - pad_r - 2, "end")
        parts.append(f'<text x="{tx}" y="{ty-3:.1f}" text-anchor="{anchor}" font-size="6.8" font-weight="700" fill="{COLORS["crit"]}">{esc(threshold_label)} {threshold:.0f}{esc(unit)}</text>')
    n_labels = min(6, n)
    label_idx = sorted({int(round(i * (n - 1) / (n_labels - 1))) for i in range(n_labels)}) if n_labels > 1 else [0]
    for i in label_idx:
        x = x_of(i)
        anchor = "start" if i == 0 else ("end" if i == n - 1 else "middle")
        parts.append(f'<line x1="{x:.1f}" y1="{pad_t+plot_h:.1f}" x2="{x:.1f}" y2="{pad_t+plot_h+3:.1f}" stroke="{COLORS["border"]}" stroke-width="1"/>')
        parts.append(f'<text x="{x:.1f}" y="{pad_t+plot_h+12:.1f}" text-anchor="{anchor}" font-size="7.2" fill="{COLORS["muted"]}">{esc(_fmt_short_date(dates[i])[:5])}</text>')
    end_labels: List[Tuple[float, float, str, str]] = []
    for srs in series:
        pts = [(x_of(i), y_of(v)) for i, v in enumerate(srs["values"]) if _finite(v)]
        if len(pts) < 2:
            continue
        d = " ".join(f'{"M" if k == 0 else "L"} {x:.1f} {y:.1f}' for k, (x, y) in enumerate(pts))
        dash = ' stroke-dasharray="5 3"' if srs.get("dashed") else ""
        parts.append(f'<path d="{d}" fill="none" stroke="{srs["color"]}" stroke-width="{1.4 if srs.get("dashed") else 1.9}" stroke-linejoin="round" stroke-linecap="round"{dash}/>')
        if not srs.get("dashed"):
            xe, ye = pts[-1]
            last_val = [v for v in srs["values"] if _finite(v)][-1]
            parts.append(f'<circle cx="{xe:.1f}" cy="{ye:.1f}" r="2.4" fill="#ffffff" stroke="{srs["color"]}" stroke-width="1.6"/>')
            end_labels.append((ye, xe, f"{last_val:.0f}{unit}", srs["color"]))
    # End-value tags: place from the top down, skipping any that would
    # collide with an already-placed tag (lines that end close together are
    # still readable from the table below).
    last_y = -100.0
    for ye, xe, text, color in sorted(end_labels):
        if ye - last_y < 8.5:
            continue
        parts.append(f'<text x="{xe-4:.1f}" y="{ye-4:.1f}" text-anchor="end" font-size="6.8" font-weight="700" fill="{color}">{esc(text)}</text>')
        last_y = ye
    parts.append("</svg>")
    return "".join(parts)


def _history_legend_html(history: Dict[str, Any]) -> str:
    items = []
    groups = history.get("groups", [])
    for i, g in enumerate(groups):
        color = HISTORY_SERIES_COLORS[i % len(HISTORY_SERIES_COLORS)]
        items.append(f'<span><span class="dot" style="background:{color};"></span>{esc(g["label"])}</span>')
    if len(groups) != 1:
        items.append(f'<span><span class="dot" style="background:{COLORS["ink"]};height:2px;width:12px;border-radius:0;"></span>{esc(history["overall"].get("label") or "Toàn bộ")} (đường đứt)</span>')
    return f'<div class="legend" style="margin-top:4px;">{"".join(items)}</div>'


def _history_series(history: Dict[str, Any], field: str, max_points: int = 60) -> Tuple[List[str], List[Dict[str, Any]]]:
    from . import history as history_mod
    overall = history_mod.downsample(history["overall"]["series"], max_points)
    dates = [p["date"] for p in overall]
    groups = history.get("groups", [])
    series = []
    for i, g in enumerate(groups):
        lookup = {p["date"]: p.get(field) for p in g["series"]}
        series.append({"name": g["label"], "color": HISTORY_SERIES_COLORS[i % len(HISTORY_SERIES_COLORS)],
                       "values": [lookup.get(d) for d in dates]})
    if len(groups) != 1:
        series.append({"name": history["overall"].get("label") or "Toàn bộ", "color": COLORS["ink"], "dashed": True, "values": [p.get(field) for p in overall]})
    return dates, series


HISTORY_MIN_DAYS = 30          # shorter than this: no forecast, no "no need to invest"


def history_days(history: Dict[str, Any]) -> int:
    s = history["overall"]["summary"]
    return (dt.date.fromisoformat(s["lastDate"]) - dt.date.fromisoformat(s["firstDate"])).days + 1


def _history_insights(history: Dict[str, Any], n1_lost: int = 0) -> List[str]:
    """Two or three plain-language sentences a manager can act on. `n1_lost`: clusters that cannot lose one host today."""
    s = history["overall"]["summary"]
    days = history_days(history)
    if days < HISTORY_MIN_DAYS:
        return [f"Mới có {days} ngày dữ liệu, chưa đủ để dự báo."]
    d = s.get("delta", {})
    months = history["months"]
    out: List[str] = []
    cpu_d, ram_d = d.get("cpuPct"), d.get("ramPct")
    vm_d, host_d = d.get("vmCount"), d.get("hostCount")
    out.append(
        f"Trong {months} tháng, mức dùng so với ngưỡng overcommit thay đổi <b>{_fmt_delta(cpu_d, 1, ' điểm')}</b> ở CPU "
        f"({fmt_num(s['first'].get('cpuPct'))}% → {fmt_num(s['last'].get('cpuPct'))}%) và <b>{_fmt_delta(ram_d, 1, ' điểm')}</b> ở RAM "
        f"({fmt_num(s['first'].get('ramPct'))}% → {fmt_num(s['last'].get('ramPct'))}%); số VM {_fmt_delta(vm_d, 0)} "
        f"({fmt_int(s['first'].get('vmCount'))} → {fmt_int(s['last'].get('vmCount'))}), số host {_fmt_delta(host_d, 0)}.")
    if (ram_d or 0) >= (cpu_d or 0):
        binding_label, binding_delta, binding_last = "RAM", ram_d, s["last"].get("ramPct")
    else:
        binding_label, binding_delta, binding_last = "CPU", cpu_d, s["last"].get("cpuPct")
    if _finite(binding_delta) and binding_delta > 0.3 and _finite(binding_last) and binding_last < 100:
        pace = binding_delta / months
        eta = (100 - binding_last) / pace
        eta_txt = f"khoảng {eta:.0f} tháng" if eta < 60 else "trên 5 năm"
        out.append(f"Nếu giữ đúng tốc độ {months} tháng vừa qua ({vn_num(pace, 1)} điểm/tháng), <b>{binding_label}</b> sẽ chạm 100% ngưỡng sau <b>{eta_txt}</b> — cần đối chiếu với kế hoạch ngân sách và thời gian mua sắm.")
    elif _finite(binding_delta) and binding_delta <= 0.3 and n1_lost:
        out.append("Mức sử dụng đi ngang hoặc giảm trong kỳ, nhưng <b>vẫn có cluster không chịu được mất 1 host</b> — xử lý trước khi kết luận về đầu tư.")
    elif _finite(binding_delta) and binding_delta <= 0.3:
        out.append("Mức sử dụng đi ngang hoặc giảm trong kỳ — chưa tạo áp lực đầu tư thêm; ưu tiên tối ưu và thu hồi tài nguyên nhàn rỗi.")
    groups = [g["summary"] for g in history.get("groups", []) if g["summary"].get("points")]
    if len(groups) > 1:
        fastest = max(groups, key=lambda g: max(g["delta"].get("cpuPct") or 0, g["delta"].get("ramPct") or 0))
        fd = fastest["delta"]
        top_metric = "RAM" if (fd.get("ramPct") or 0) >= (fd.get("cpuPct") or 0) else "CPU"
        top_val = fd.get("ramPct") if top_metric == "RAM" else fd.get("cpuPct")
        if _finite(top_val) and top_val > 0.3:
            gword = "Cluster" if history.get("groupBy") == "cluster" else "vCenter"
            out.append(f"Tăng nhanh nhất là {gword.lower()} <b>{esc(fastest['label'])}</b> ({top_metric} {_fmt_delta(top_val, 1, ' điểm')}, VM {_fmt_delta(fd.get('vmCount'), 0)}) — ưu tiên xem xét bổ sung tài nguyên hoặc cân bằng tải.")
    return out


def _history_table_html(history: Dict[str, Any], group_label: str) -> str:
    rows = [g["summary"] for g in history.get("groups", []) if g["summary"].get("points")]
    total = None
    if len(history.get("groups", [])) != 1:
        total = dict(history["overall"]["summary"])
        total["label"] = history["overall"].get("label") or "Toàn bộ"

    def _row(sm: Dict[str, Any], bold: bool = False) -> str:
        d = sm.get("delta", {})
        style = f' style="background:{COLORS["surface2"]};font-weight:700;"' if bold else ""
        return (f'<tr{style}><td><b>{esc(sm["label"])}</b></td>'
                f'<td>{fmt_num(sm["first"].get("cpuPct"))}% → <b>{fmt_num(sm["last"].get("cpuPct"))}%</b></td>'
                f'<td style="color:{_delta_color(d.get("cpuPct"))};font-weight:700;">{_fmt_delta(d.get("cpuPct"), 1, " đ")}</td>'
                f'<td>{fmt_num(sm["first"].get("ramPct"))}% → <b>{fmt_num(sm["last"].get("ramPct"))}%</b></td>'
                f'<td style="color:{_delta_color(d.get("ramPct"))};font-weight:700;">{_fmt_delta(d.get("ramPct"), 1, " đ")}</td>'
                f'<td>{fmt_num(sm.get("peakCpuPct"), 0)}% / {fmt_num(sm.get("peakRamPct"), 0)}%</td>'
                f'<td>{fmt_int(sm["first"].get("hostCount"))} → {fmt_int(sm["last"].get("hostCount"))} ({_fmt_delta(d.get("hostCount"), 0)})</td>'
                f'<td>{fmt_int(sm["first"].get("vmCount"))} → {fmt_int(sm["last"].get("vmCount"))} ({_fmt_delta(d.get("vmCount"), 0)})</td></tr>')

    body = "".join(_row(r) for r in rows) + (_row(total, True) if total else "")
    return (f'<table style="margin-top:8px;"><thead><tr><th>{esc(group_label)}</th><th>CPU đầu kỳ → nay</th><th>Δ CPU</th>'
            f'<th>RAM đầu kỳ → nay</th><th>Δ RAM</th><th>Đỉnh CPU / RAM</th><th>Hosts</th><th>VMs</th></tr></thead><tbody>{body}</tbody></table>')


def _history_section_html(history: Dict[str, Any], vm_changes: Optional[Dict[str, Any]] = None, n1_lost: int = 0) -> str:
    """Technical report section 'Biến động tài nguyên N tháng gần nhất' (caller checks `history["available"]`)."""
    months = history.get("months", 12)
    title = f"Biến động tài nguyên {months} tháng gần nhất"
    group_label = "Cluster" if history.get("groupBy") == "cluster" else "vCenter"
    s = history["overall"]["summary"]
    cpu_dates, cpu_series = _history_series(history, "cpuPct")
    ram_dates, ram_series = _history_series(history, "ramPct")
    insight_html = "".join(f"<div style=\"margin-bottom:3px;\">{t}</div>" for t in _history_insights(history, n1_lost))
    vm_line = ""
    if vm_changes and vm_changes.get("available"):
        a, r = vm_changes["addedTotals"], vm_changes["removedTotals"]
        vm_line = (f'<div class="small-note" style="margin-top:6px;">Biến động VM trong kỳ: <b style="color:{COLORS["ok"]};">+{a["count"]} thêm mới</b> '
                   f'({fmt_int(a["vcpu"])} vCPU · {fmt_int(a["ramGB"])} GB RAM) · <b style="color:{COLORS["warn"]};">−{r["count"]} loại bỏ</b> '
                   f'({fmt_int(r["vcpu"])} vCPU · {fmt_int(r["ramGB"])} GB RAM){esc(_vm_changes_excluded_note(vm_changes))} — danh sách chi tiết ở Phụ lục C.</div>')
    scope_clusters = history.get("clusters")
    scope_txt = ""
    if scope_clusters is not None:
        shown = ", ".join(scope_clusters[:4]) + (f" và {len(scope_clusters) - 4} cluster khác" if len(scope_clusters) > 4 else "")
        scope_txt = f" Phạm vi: cluster {shown}." if scope_clusters else " Phạm vi: không có cluster nào được chọn."
    sub = (f"Mỗi {group_label.lower()} được theo dõi như một nhóm dự án độc lập. "
           f"So sánh {_fmt_short_date(s.get('firstDate'))} → {_fmt_short_date(s.get('lastDate'))} qua {fmt_int(history.get('pointCount'))} ngày có snapshot; "
           f"% tính theo ngưỡng overcommit đang áp dụng, nên 100% = chạm chính sách, không phải hết tài nguyên vật lý.{scope_txt}")
    cpu_chart = svg_line_chart(cpu_dates, cpu_series, width=318, height=168)
    ram_chart = svg_line_chart(ram_dates, ram_series, width=318, height=168)
    return (
        '<div class="section">'
        f'<div class="section-title">{esc(title)}</div>'
        f'<div class="section-sub">{esc(sub)}</div>'
        '<div class="chart-row">'
        f'<div class="chart-card soft"><div class="chart-card-title">CPU — % ngưỡng overcommit theo {esc(group_label)}</div>{cpu_chart}</div>'
        f'<div class="chart-card soft"><div class="chart-card-title">RAM — % ngưỡng overcommit theo {esc(group_label)}</div>{ram_chart}</div>'
        '</div>'
        f'{_history_legend_html(history)}'
        f'{_history_table_html(history, group_label)}'
        f'<div class="insight-box" style="margin-top:8px;">{insight_html}{vm_line}</div>'
        '</div>')


EMPTY_CLUSTER_ROW = '<tr><td colspan="12" style="color:#597090;">Không có cluster nào trong phạm vi.</td></tr>'


def _vm_changes_excluded_note(vm_changes: Dict[str, Any]) -> str:
    """One short clause for the history summary lines: how many rows were
    recognised as moves / renames (not counted) and how many genuine resizes."""
    bits = []
    ex = int(vm_changes.get("excludedFalsePositives") or 0)
    mt, rt, rs = vm_changes.get("movedTotals") or {}, vm_changes.get("renamedTotals") or {}, vm_changes.get("resizedTotals") or {}
    if ex:
        parts = []
        if mt.get("count"):
            parts.append(f'{fmt_int(mt["count"])} VM di chuyển')
        if rt.get("vms"):
            parts.append(f'{fmt_int(rt["vms"])} VM đổi tên')
        if rt.get("clusters"):
            parts.append(f'{fmt_int(rt["clusters"])} cluster đổi tên')
        if rt.get("hosts"):
            parts.append(f'{fmt_int(rt["hosts"])} host đổi tên')
        bits.append("đã loại " + ", ".join(parts) + " khỏi thêm mới/loại bỏ vì không thay đổi tài nguyên")
    if rs.get("count"):
        bits.append(f'{fmt_int(rs["count"])} VM đổi cấu hình ({fmt_signed(rs.get("deltaVcpu"))} vCPU · {fmt_signed(rs.get("deltaRamGB"))} GB RAM)')
    return ("; " + "; ".join(bits)) if bits else ""


def fmt_signed(v: Any) -> str:
    try:
        n = float(v or 0)
    except (TypeError, ValueError):
        return "—"
    return f"{'+' if n > 0 else ''}{fmt_int(n)}"


def _vm_changes_appendix_html(vm_changes: Optional[Dict[str, Any]]) -> str:
    """Appendix C — VM inventory changes per cluster (and per host when the
    report scope is narrowed by host): genuine add / remove, plus the moves,
    renames and resizes that were recognised and kept out of those counts."""
    months = (vm_changes or {}).get("months", 12)
    title = f"Phụ lục C — VM thêm mới / loại bỏ trong {months} tháng gần nhất"
    if not vm_changes or not vm_changes.get("available"):
        return ('<div class="section"><div class="section-title">' + esc(title) + '</div>'
                '<div class="assumption-note">Chưa đủ snapshot trong khoảng thời gian này để so sánh danh sách VM (cần ít nhất 2 lần đồng bộ thành công).</div></div>')

    def _date(v: Optional[str]) -> str:
        return parse_iso_to_vn_str(v, "%d/%m/%Y") if v else "—"

    def _pill(r: Dict[str, Any]) -> str:
        if r.get("isPoweredOn"):
            # power state is a fact, not a status: neutral tag (MASTER.md §3)
            return f'<span class="pill" style="color:{COLORS["ink"]};border-color:{COLORS["border"]};background:#FFFFFF;">Powered On</span>'
        return f'<span class="pill" style="color:{COLORS["muted"]};border-color:{COLORS["border"]};background:{COLORS["surface2"]};">{esc(r.get("powerState") or "Powered Off")}</span>'

    def _grouped(items: List[Dict[str, Any]], cols: int, render_row) -> str:
        if not items:
            return f'<tr><td colspan="{cols}" style="color:#597090;">Không có VM nào.</td></tr>'
        out = []
        current_cluster = object()
        for r in items:
            # Group header per cluster so each project team's changes read as one block.
            if r.get("cluster") != current_cluster:
                current_cluster = r.get("cluster")
                n = sum(1 for x in items if x.get("cluster") == current_cluster)
                out.append(f'<tr class="group-row"><td colspan="{cols}"><b>Cluster {esc(current_cluster or "—")}</b> · {n} VM</td></tr>')
            out.append(render_row(r))
        return "".join(out)

    def _row_add_rm(date_field: str):
        def _r(r: Dict[str, Any]) -> str:
            return (f'<tr><td><b>{esc(r.get("vm"))}</b></td><td>{esc(r.get("ipAddress") or "—")}</td><td>{esc(r.get("vcenterLabel"))}</td><td>{esc(r.get("cluster") or "—")}</td>'
                    f'<td>{esc(r.get("host") or "—")}</td><td>{_pill(r)}</td><td>{fmt_int(r.get("vcpu"))}</td><td>{fmt_num(r.get("ramGB"), 0)}</td>'
                    f'<td>{esc(_date(r.get(date_field)))}</td></tr>')
        return _r

    def _row_moved(r: Dict[str, Any]) -> str:
        kind = "Giữa cluster" if r.get("kind") == "cluster" else "Giữa host (vMotion)"
        return (f'<tr><td><b>{esc(r.get("vm"))}</b></td><td>{esc(r.get("ipAddress") or "—")}</td><td>{esc(r.get("vcenterLabel"))}</td><td>{esc(kind)}</td>'
                f'<td>{esc(r.get("fromCluster") or "—")} → {esc(r.get("toCluster") or "—")}</td>'
                f'<td>{esc(r.get("fromHost") or "—")} → {esc(r.get("toHost") or "—")}</td>'
                f'<td>{_pill(r)}</td><td>{fmt_int(r.get("vcpu"))}</td><td>{fmt_num(r.get("ramGB"), 0)}</td></tr>')

    def _row_renamed(r: Dict[str, Any]) -> str:
        how = "cùng instanceUuid" if r.get("matchedBy") == "uuid" else "suy luận: cùng cluster, IP, vCPU, RAM"
        return (f'<tr><td>{esc(r.get("fromName"))}</td><td><b>{esc(r.get("toName"))}</b></td><td>{esc(r.get("ipAddress") or "—")}</td><td>{esc(r.get("vcenterLabel"))}</td>'
                f'<td>{esc(r.get("cluster") or "—")}</td><td>{esc(r.get("host") or "—")}</td>'
                f'<td>{fmt_int(r.get("vcpu"))}</td><td>{fmt_num(r.get("ramGB"), 0)}</td><td style="color:{COLORS["muted"]};">{esc(how)}</td></tr>')

    def _delta(v: Any) -> str:
        n = float(v or 0)
        color = COLORS["warn"] if n > 0 else (COLORS["ok"] if n < 0 else COLORS["muted"])
        return f'<span style="color:{color};font-weight:700;">{fmt_signed(n)}</span>'

    def _row_resized(r: Dict[str, Any]) -> str:
        return (f'<tr><td><b>{esc(r.get("vm"))}</b></td><td>{esc(r.get("ipAddress") or "—")}</td><td>{esc(r.get("vcenterLabel"))}</td><td>{esc(r.get("cluster") or "—")}</td>'
                f'<td>{esc(r.get("host") or "—")}</td><td>{_pill(r)}</td>'
                f'<td>{fmt_int(r.get("vcpuBefore"))} → {fmt_int(r.get("vcpuAfter"))} ({_delta(r.get("deltaVcpu"))})</td>'
                f'<td>{fmt_num(r.get("ramBefore"), 0)} → {fmt_num(r.get("ramAfter"), 0)} ({_delta(r.get("deltaRamGB"))})</td></tr>')

    a, rm = vm_changes["addedTotals"], vm_changes["removedTotals"]
    mv = vm_changes.get("movedTotals") or {"count": 0, "cluster": 0, "host": 0, "vcpu": 0, "ramGB": 0}
    rs = vm_changes.get("resizedTotals") or {"count": 0, "deltaVcpu": 0, "deltaRamGB": 0, "up": 0, "down": 0}
    rn = vm_changes.get("renamedTotals") or {"vms": 0, "clusters": 0, "hosts": 0}
    moved_rows = vm_changes.get("moved", [])
    renamed_rows = vm_changes.get("renamedVms", [])
    resized_rows = vm_changes.get("resized", [])
    sc_clusters, sc_hosts = vm_changes.get("clusters"), vm_changes.get("hosts")
    scope_bits = []
    if sc_clusters is not None:
        scope_bits.append(("cluster " + ", ".join(sc_clusters)) if sc_clusters else "không có cluster nào được chọn")
    if sc_hosts is not None:
        shown = ", ".join(sc_hosts[:4]) + (f" và {len(sc_hosts) - 4} host khác" if len(sc_hosts) > 4 else "")
        scope_bits.append(("host " + shown) if sc_hosts else "không có host nào được chọn")
    scope_note = (" Phạm vi: " + "; ".join(scope_bits) + ".") if scope_bits else ""
    runs_note = "; ".join(
        f'{sc["vcenterLabel"]}: {_date(sc.get("baselineAt"))} → {_date(sc.get("currentAt"))}'
        for sc in vm_changes.get("scopes", []) if sc.get("available"))
    identity = vm_changes.get("identity") or "name"
    identity_txt = {
        "uuid": "theo instanceUuid của vCenter (định danh ổn định, không đổi khi rename/vMotion/migrate)",
        "name": "theo tên VM (snapshot chưa có instanceUuid — sẽ tự chuyển sang UUID khi các snapshot mới đủ dữ liệu)",
        "mixed": "theo instanceUuid khi có, tên VM cho các snapshot cũ chưa có UUID",
    }.get(identity, identity)

    def _net(v: Any) -> str:
        v = int(v or 0)
        color = COLORS["ok"] if v > 0 else (COLORS["warn"] if v < 0 else COLORS["muted"])
        return f'<span style="color:{color};font-weight:700;">{"+" if v > 0 else ""}{v}</span>'

    def _cluster_cell(b: Dict[str, Any]) -> str:
        name = f'<b>{esc(b["cluster"])}</b>'
        if b.get("renamedFrom"):
            name += f'<br/><span style="color:{COLORS["muted"]};font-size:7.5px;">trước: {esc(b["renamedFrom"])}</span>'
        return name

    cluster_rows = "".join(
        f'<tr><td>{_cluster_cell(b)}</td><td>{esc(b["vcenterLabel"])}</td>'
        f'<td>{fmt_int(b["baselineVmCount"])}</td><td>{fmt_int(b["currentVmCount"])}</td><td>{_net(b["netVm"])}</td>'
        f'<td style="color:{COLORS["ok"]};font-weight:700;">+{fmt_int(b["added"])}</td><td>{fmt_int(b["addedVcpu"])} / {fmt_int(b["addedRamGB"])}</td>'
        f'<td style="color:{COLORS["warn"]};font-weight:700;">−{fmt_int(b["removed"])}</td><td>{fmt_int(b["removedVcpu"])} / {fmt_int(b["removedRamGB"])}</td>'
        f'<td>{fmt_int(b.get("movedIn"))} / {fmt_int(b.get("movedOut"))}</td><td>{fmt_int(b.get("renamed"))}</td>'
        f'<td>{fmt_int(b.get("resized"))}: {fmt_signed(b.get("resizedVcpuDelta"))} / {fmt_signed(b.get("resizedRamDelta"))}</td></tr>'
        for b in vm_changes.get("clusterSummary", []))
    cluster_table = (
        '<table class="appendix-table summary"><thead><tr><th>Cluster</th><th>vCenter</th><th>VM đầu kỳ</th><th>VM hiện tại</th><th>Chênh lệch</th>'
        '<th>Thêm mới</th><th>vCPU / GB RAM thêm</th><th>Loại bỏ</th><th>vCPU / GB RAM bỏ</th><th>Chuyển vào / ra</th><th>Đổi tên VM</th><th>Đổi cấu hình: Δ vCPU / Δ GB</th></tr></thead>'
        f'<tbody>{cluster_rows or EMPTY_CLUSTER_ROW}</tbody></table>')

    host_table = ""
    if vm_changes.get("hostSummary"):
        host_rows = "".join(
            f'<tr><td><b>{esc(b["host"])}</b></td><td>{esc(b["cluster"])}</td><td>{esc(b["vcenterLabel"])}</td>'
            f'<td>{fmt_int(b["baselineVmCount"])}</td><td>{fmt_int(b["currentVmCount"])}</td><td>{_net(b["netVm"])}</td>'
            f'<td style="color:{COLORS["ok"]};font-weight:700;">+{fmt_int(b["added"])}</td><td>{fmt_int(b["addedVcpu"])} / {fmt_int(b["addedRamGB"])}</td>'
            f'<td style="color:{COLORS["warn"]};font-weight:700;">−{fmt_int(b["removed"])}</td><td>{fmt_int(b["removedVcpu"])} / {fmt_int(b["removedRamGB"])}</td>'
            f'<td>{fmt_int(b.get("movedIn"))} / {fmt_int(b.get("movedOut"))}</td></tr>'
            for b in vm_changes["hostSummary"])
        host_table = (
            '<div class="section-title" style="font-size:10.5px;border-left:none;padding-left:0;margin-top:12px;">Theo host (phạm vi host đã chọn)</div>'
            '<table class="appendix-table summary"><thead><tr><th>Host</th><th>Cluster</th><th>vCenter</th><th>VM đầu kỳ</th><th>VM hiện tại</th><th>Chênh lệch</th>'
            '<th>Thêm mới</th><th>vCPU / GB RAM thêm</th><th>Loại bỏ</th><th>vCPU / GB RAM bỏ</th><th>Chuyển vào / ra (vMotion, migrate)</th></tr></thead>'
            f'<tbody>{host_rows}</tbody></table>')

    # Renamed clusters / hosts: one compact note so the reader knows why the
    # old name is absent from the tables.
    rename_note = ""
    rc, rh = vm_changes.get("renamedClusters", []), vm_changes.get("renamedHosts", [])
    if rc or rh:
        items = [f'Cluster <b>{esc(r["from"])}</b> → <b>{esc(r["to"])}</b> ({esc(r["vcenterLabel"])}; trùng {int(round((r.get("overlap") or 0) * 100))}% {"host" if r.get("matchedBy") == "host" else "VM"})' for r in rc]
        items += [f'Host <b>{esc(r["from"])}</b> → <b>{esc(r["to"])}</b> (cluster {esc(r["cluster"])}, {esc(r["vcenterLabel"])}; trùng {int(round((r.get("overlap") or 0) * 100))}% VM)' for r in rh]
        rename_note = ('<div class="assumption-note" style="margin-top:6px;"><b>Đổi tên cluster/host được nhận diện trong kỳ</b> — số liệu đầu kỳ đã được gộp về tên hiện tại, '
                       'không tính là loại bỏ/thêm mới: ' + "; ".join(items) + '.</div>')

    excluded = int(vm_changes.get("excludedFalsePositives") or 0)
    excluded_txt = (f' Kỳ này đã loại <b>{fmt_int(excluded)}</b> trường hợp như vậy khỏi số thêm mới/loại bỏ.' if excluded else
                    ' Kỳ này không phát hiện trường hợp nào như vậy.')

    header_add_rm = ("<tr><th>VM</th><th>IP</th><th>vCenter</th><th>Cluster</th><th>Host</th><th>Trạng thái</th><th>vCPU</th><th>RAM (GB)</th>"
                     "<th style=\"white-space:nowrap;\">{}</th></tr>")
    sub_title_style = 'style="font-size:10.5px;border-left:none;padding-left:0;margin-top:12px;"'
    return (
        '<div class="section">'
        f'<div class="section-title">{esc(title)}</div>'
        '<div class="section-sub">So sánh danh sách VM của từng cluster giữa snapshot đầu kỳ và snapshot mới nhất, đối chiếu '
        f'{esc(identity_txt)}.'
        f'{esc(scope_note)}<br/>Snapshot đối chiếu — {esc(runs_note)}.</div>'
        '<div class="assumption-note"><b>Điều kiện nhận diện.</b> '
        '<b>Thêm mới</b> = định danh VM chưa có ở bất kỳ cluster/host nào của vCenter tại đầu kỳ. '
        '<b>Loại bỏ</b> = định danh VM không còn ở bất kỳ cluster/host nào của vCenter hiện tại. '
        'Các trường hợp sau <b>không</b> tính là thêm mới/loại bỏ vì không phát sinh hay giảm tài nguyên: '
        '(1) vMotion giữa host trong cùng cluster; (2) migrate VM từ cluster này sang cluster khác — ghi nhận ở C.3; '
        '(3) đổi tên cluster/host — nhận diện khi cluster/host biến mất và cluster/host mới xuất hiện có ≥ 50% host (hoặc VM) trùng nhau, số liệu đầu kỳ được gộp về tên hiện tại; '
        '(4) đổi tên VM — cùng instanceUuid, hoặc khi chưa có UUID: cùng cluster, IP, vCPU và RAM — ghi nhận ở C.4. '
        'VM đổi cấu hình vCPU/RAM (C.5) được tách riêng vì có làm thay đổi tài nguyên đã cấp.'
        f'{excluded_txt}</div>'
        f'{rename_note}'
        '<div class="section-title" ' + sub_title_style + '>Tổng hợp theo cluster</div>'
        f'{cluster_table}{host_table}'
        f'<div class="section-title" {sub_title_style}>C.1 VM thêm mới ({fmt_int(a["count"])} VM · {fmt_int(a["vcpu"])} vCPU · {fmt_int(a["ramGB"])} GB RAM · {fmt_int(a["poweredOn"])} đang bật)</div>'
        f'<table class="appendix-table"><thead>{header_add_rm.format("Xuất hiện từ")}</thead><tbody>{_grouped(vm_changes.get("added", []), 9, _row_add_rm("firstSeen"))}</tbody></table>'
        f'<div class="section-title" {sub_title_style}>C.2 VM đã loại bỏ ({fmt_int(rm["count"])} VM · {fmt_int(rm["vcpu"])} vCPU · {fmt_int(rm["ramGB"])} GB RAM)</div>'
        f'<table class="appendix-table"><thead>{header_add_rm.format("Thấy lần cuối")}</thead><tbody>{_grouped(vm_changes.get("removed", []), 9, _row_add_rm("lastSeen"))}</tbody></table>'
        f'<div class="section-title" {sub_title_style}>C.3 VM di chuyển — không tính thêm mới/loại bỏ ({fmt_int(mv["count"])} VM: {fmt_int(mv.get("cluster"))} giữa cluster · {fmt_int(mv.get("host"))} giữa host · {fmt_int(mv["vcpu"])} vCPU · {fmt_int(mv["ramGB"])} GB RAM)</div>'
        '<table class="appendix-table moved"><thead><tr><th>VM</th><th>IP</th><th>vCenter</th><th>Loại</th><th>Cluster (từ → đến)</th><th>Host (từ → đến)</th><th>Trạng thái</th><th>vCPU</th><th>RAM (GB)</th></tr></thead>'
        f'<tbody>{_grouped(moved_rows, 9, _row_moved)}</tbody></table>'
        f'<div class="section-title" {sub_title_style}>C.4 VM đổi tên — không tính thêm mới/loại bỏ ({fmt_int(rn.get("vms"))} VM)</div>'
        '<table class="appendix-table renamed"><thead><tr><th>Tên cũ</th><th>Tên mới</th><th>IP</th><th>vCenter</th><th>Cluster</th><th>Host</th><th>vCPU</th><th>RAM (GB)</th><th>Căn cứ</th></tr></thead>'
        f'<tbody>{_grouped(renamed_rows, 9, _row_renamed)}</tbody></table>'
        f'<div class="section-title" {sub_title_style}>C.5 VM đổi cấu hình vCPU/RAM ({fmt_int(rs["count"])} VM · {fmt_int(rs.get("up"))} tăng · {fmt_int(rs.get("down"))} giảm · tổng {fmt_signed(rs.get("deltaVcpu"))} vCPU · {fmt_signed(rs.get("deltaRamGB"))} GB RAM)</div>'
        '<table class="appendix-table resized"><thead><tr><th>VM</th><th>IP</th><th>vCenter</th><th>Cluster</th><th>Host</th><th>Trạng thái</th><th>vCPU (đầu kỳ → nay)</th><th>RAM GB (đầu kỳ → nay)</th></tr></thead>'
        f'<tbody>{_grouped(resized_rows, 8, _row_resized)}</tbody></table>'
        '</div>')


def css_text(text: str) -> str:
    """User text inside a CSS string (@page header): quotes / backslash, and `<` `>` + newlines as CSS hex escapes so `</style>` in a
    customer name cannot leave the <style> element (SEC2-07)."""
    out = str(text or "").replace("\\", "\\\\").replace('"', '\\"')
    for ch, rep_ in (("<", "\\3C "), (">", "\\3E "), ("\n", " "), ("\r", " "), ("\f", " ")):
        out = out.replace(ch, rep_)
    return out


_FOOT = "font-family:'Inter','Noto Sans',sans-serif; font-size:8.5px;"


def _base_css(report_title: str, generated_at: str, doc: Dict[str, Any]) -> str:
    """Page boxes and shared styles. `doc` = documents.service.frame(key): the code runs at the head of every page after the first
    (which has `report_head`), the classification at the foot of every page."""
    short = report_title if len(report_title) <= 90 else report_title[:89].rstrip() + "…"      # one line of the page margin
    run = css_text(" · ".join(x for x in (short, doc["code"]) if x))
    return f"""
@page {{
  size: A4;
  margin: 16mm 14mm 18mm 14mm;
  @top-right {{ content: "{run}"; {_FOOT} color:{COLORS['faint']}; }}
  @bottom-left {{ content: "Tạo từ ICO lúc {generated_at}"; {_FOOT} color:{COLORS['faint']}; }}
  @bottom-center {{ content: "{css_text(doc['classification'])}"; {_FOOT} font-weight:700; color:{COLORS['ink']}; }}
  @bottom-right {{ content: "Trang " counter(page) " / " counter(pages); {_FOOT} color:{COLORS['faint']}; }}
}}
@page :first {{ @top-right {{ content: none; }} }}
table.hd {{ table-layout:fixed; margin-bottom:3mm; border-bottom:1.5px solid {COLORS['primary_dark']}; }}
.hd td {{ border:0; padding:0 0 2.5mm; background:none; vertical-align:middle; }}
.hd .cover-logo {{ max-height:14mm; max-width:40mm; }}
.hd h1 {{ font-size:19px; line-height:1.2; text-align:center; color:{COLORS['primary_dark']}; }}
.hd .sub {{ font-size:11px; text-align:center; color:{COLORS['muted']}; margin-top:1mm; }}
.hd .code {{ font-size:9px; line-height:1.7; padding-left:3mm; overflow-wrap:anywhere; }}
.dots {{ color:{COLORS['faint']}; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; font-family:'Inter','Noto Sans',sans-serif; color:{COLORS['ink']}; font-size:10.3px; line-height:1.5; }}
h1,h2,h3,h4 {{ font-family:'Inter','Noto Sans',sans-serif; font-weight:700; color:{COLORS['ink']}; margin:0; }}
.meta-row {{ display:flex; gap:18px; font-size:9px; color:{COLORS['muted']}; margin-bottom:16px; flex-wrap:wrap; }}
.meta-row b {{ color:{COLORS['ink']}; }}
.section {{ margin-top:16px; }}
.section-title {{ font-size:13px; font-weight:700; color:{COLORS['primary_dark']}; margin-bottom:8px; break-after:avoid; page-break-after:avoid; }}
.section-sub {{ font-size:9px; color:{COLORS['muted']}; margin:-4px 0 8px; }}
.kpi-grid {{ display:flex; gap:8px; margin-bottom:4px; }}
.kpi-card {{ flex:1; background:{COLORS['surface']}; border:1px solid {COLORS['border']}; border-radius:6px; padding:9px 11px; }}
.kpi-label {{ font-size:8px;   color:{COLORS['muted']}; font-weight:700; margin-bottom:4px; }}
.kpi-value {{ font-size:16px; font-weight:800; color:{COLORS['ink']}; }}
.kpi-sub {{ font-size:8.5px; color:{COLORS['muted']}; margin-top:3px; }}
table {{ width:100%; border-collapse:collapse; font-size:9px; }}
thead {{ display:table-header-group; }}
tr {{ break-inside:avoid; }}
.kpi-grid, .kpi-card, .gauge-row, .gauge-card, .chart-card, .insight-box, .assumption-note, .small-note, .legend, .section-sub, svg {{ break-inside:avoid; }}
th {{ text-align:left; background:{COLORS['surface2']}; color:{COLORS['muted']}; font-size:7.8px;   font-weight:700; padding:5px 6px; border-bottom:1px solid {COLORS['border']}; }}
td {{ padding:4.5px 6px; border-bottom:1px solid {COLORS['divider']}; vertical-align:middle; }}
tbody tr:nth-child(even) {{ background:#F7F8FA; }}
.pill {{ display:inline-block; padding:1.5px 7px; border-radius:3px; font-size:8px; font-weight:700; border:1px solid; white-space:nowrap; }}
.insight-box {{ background:{COLORS['surface']}; border:1px solid {COLORS['border']}; border-left:3px solid {COLORS['accent']}; border-radius:0 6px 6px 0; padding:9px 12px; margin-bottom:8px; font-size:9.5px; }}
.insight-box b {{ color:{COLORS['primary_dark']}; }}
.insight-box.risk {{ border-left-color:{COLORS['crit']}; }}
.two-col {{ display:flex; gap:14px; }}
.two-col > div {{ flex:1; }}
.legend {{ display:flex; gap:12px; flex-wrap:wrap; font-size:8.5px; color:{COLORS['muted']}; margin-top:6px; }}
.legend .dot {{ width:7px; height:7px; border-radius:2px; display:inline-block; margin-right:4px; vertical-align:middle; }}
.small-note {{ font-size:8px; color:{COLORS['faint']}; margin-top:6px; }}
.chip {{ display:inline-block; padding:1px 6px; border-radius:99px; background:{COLORS['surface2']}; color:{COLORS['muted']}; font-size:8px; font-weight:600; margin-right:4px; }}
.cover-logo {{ object-fit:contain; }}
.gauge-row {{ display:flex; gap:6px; margin-bottom:10px; }}
.gauge-card {{ flex:1; background:{COLORS['surface']}; border:1px solid {COLORS['border']}; border-radius:6px; padding:8px 4px 4px; text-align:center; }}
.chart-row {{ display:flex; gap:14px; align-items:flex-start; }}
.chart-card {{ flex:1; background:{COLORS['surface']}; border:1px solid {COLORS['border']}; border-radius:6px; padding:10px 12px; }}
.chart-card-title {{ font-size:9.5px; font-weight:700; color:{COLORS['ink']}; margin-bottom:4px; }}
.priority-pill {{ display:inline-block; padding:1.5px 7px; border-radius:3px; font-size:7.8px; font-weight:700; white-space:nowrap; }}
.priority-cao {{ background:{COLORS['crit_bg']}; color:{COLORS['crit']}; }}
.priority-tb {{ background:{COLORS['warn_bg']}; color:{COLORS['warn']}; }}
.priority-thap {{ background:{COLORS['ok_bg']}; color:{COLORS['ok']}; }}
.priority-info {{ background:{COLORS['surface2']}; color:{COLORS['primary_dark']}; }}
.assumption-note {{ background:{COLORS['surface2']}; border:1px dashed {COLORS['border']}; border-radius:5px; padding:6px 10px; font-size:8px; color:{COLORS['muted']}; margin-top:8px; }}
.radar-legend-item {{ display:flex; align-items:center; gap:5px; font-size:8.3px; color:{COLORS['ink']}; margin-bottom:3px; }}
.radar-swatch {{ width:9px; height:9px; border-radius:2px; display:inline-block; flex:none; }}
.exec-brief {{ border:0; border-left:4px solid {COLORS['border']}; border-radius:0; padding:2px 0 2px 12px; margin:2px 0 8px; background:#FFFFFF; }}
.exec-brief.ok {{ border-left-color:{COLORS['ok']}; }}
.exec-brief.warn {{ border-left-color:{COLORS['warn']}; }}
.exec-brief.bad {{ border-left-color:{COLORS['bad']}; }}
.exec-brief.crit {{ border-left-color:{COLORS['crit_solid']}; }}
.exec-brief.na {{ border-left-color:{COLORS['border']}; background:#FFFFFF; }}
.exec-brief-head {{ display:flex; align-items:center; gap:8px; margin-bottom:4px; }}
.exec-brief-title {{ font-size:8.5px; font-weight:500; color:{COLORS['muted']}; }}
.exec-brief-headline {{ font-size:15px; font-weight:600; letter-spacing:-.01em; color:{COLORS['ink']}; line-height:1.3; margin-bottom:7px; }}
.brief-list {{ margin:0 0 6px 0; padding-left:16px; font-size:9.6px; line-height:1.5; }}
.brief-list li {{ margin-bottom:2px; }}
.cluster-bullets {{ width:100%; border-collapse:collapse; font-size:8.6px; }}
.cluster-bullets th {{ background:transparent; padding:2px 4px; font-size:7.6px; }}
.cluster-bullets .cb-name {{ max-width:92px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-size:8px; }}
.cluster-bullets td {{ padding:3px 4px; border-bottom:1px solid {COLORS['divider']}; vertical-align:middle; }}
.exec-brief-decision {{ font-size:9.6px; padding-top:6px; border-top:1px dashed {COLORS['border']}; color:{COLORS['ink']}; }}
.exec-brief-decision b {{ color:{COLORS['primary_dark']}; }}
.rec-card {{ border:1px solid {COLORS['border']}; border-left:4px solid {COLORS['primary']}; border-radius:0 7px 7px 0; padding:8px 11px 7px; margin-bottom:7px; background:{COLORS['surface']}; break-inside:avoid; }}
.rec-card.prio-cao {{ border-left-color:{COLORS['crit']}; background:#F6E6E7; }}
.rec-card.prio-tb {{ border-left-color:{COLORS['warn']}; background:#FFF3B8; }}
.rec-card.tone-opportunity {{ border-left-color:{COLORS['accent']}; background:#E2F1F4; }}
.rec-card.tone-ok {{ border-left-color:{COLORS['ok']}; background:#E4F4E7; }}
.rec-head {{ display:flex; align-items:center; gap:7px; margin-bottom:5px; }}
.rec-num {{ flex:none; width:16px; height:16px; border-radius:50%; background:{COLORS['ink']}; color:#fff; font-size:8.5px; font-weight:800; text-align:center; line-height:16px; }}
.rec-title {{ flex:1; font-size:10.6px; font-weight:700; color:{COLORS['ink']}; }}
.rec-grid {{ display:flex; gap:10px; font-size:8.9px; line-height:1.45; color:{COLORS['ink']}; }}
.rec-cell {{ flex:1; background:rgba(255,255,255,.7); border:1px solid {COLORS['divider']}; border-radius:5px; padding:5px 7px; }}
.rec-label {{ font-size:7.4px; font-weight:700;   color:{COLORS['muted']}; margin-bottom:2px; }}
.rec-decision {{ margin-top:5px; font-size:9px; color:{COLORS['ink']}; }}
.rec-decision b {{ color:{COLORS['primary_dark']}; }}
.rec-refs {{ margin-top:4px; padding-top:4px; border-top:1px dashed {COLORS['divider']}; font-size:8px; color:{COLORS['muted']}; line-height:1.55; }}
.rec-refs b {{ color:{COLORS['primary_dark']}; margin-right:3px; }}
.ref-item {{ display:inline-block; margin:0 8px 1px 0; color:{COLORS['ink']}; }}
.ref-item.muted {{ color:{COLORS['muted']}; font-style:italic; }}
.ref-code {{ font-family:'DejaVu Sans Mono', monospace; font-weight:700; font-size:7.5px; padding:0 4px; border-radius:3px; background:{COLORS['surface2']}; border:1px solid {COLORS['divider']}; color:{COLORS['primary_dark']}; }}
.ref-note {{ margin-top:2px; color:{COLORS['muted']}; }}
.ref-codes-inline {{ margin-top:2px; font-size:7.5px; color:{COLORS['muted']}; font-family:'DejaVu Sans Mono', monospace; }}
td.code-cell {{ font-family:'DejaVu Sans Mono', monospace; font-size:7.5px; font-weight:700; color:{COLORS['primary_dark']}; white-space:nowrap; }}
.sign-box {{ display:inline-block; width:64px; height:16px; border:1px dashed {COLORS['border']}; border-radius:3px; }}
.gauge-card.ok {{ background:#E4F4E7; }}
.gauge-card.warn {{ background:#FFF3B8; }}
.gauge-card.bad {{ background:#F6E6E7; }}
.gauge-card.crit {{ background:#F2E5E6; }}
.gauge-card.na {{ background:{COLORS['surface2']}; }}
.gauge-caption {{ font-size:8.3px; color:{COLORS['muted']}; margin-top:1px; }}
.chart-card.soft {{ background:{COLORS['surface']}; }}
.appendix-table td:nth-child(-n+3), .appendix-table td:nth-child(n+5) {{ white-space:nowrap; }}
.appendix-table td:nth-child(4) {{ word-break:break-all; }}
.appendix-table.moved td:nth-child(4), .appendix-table.moved td:nth-child(5),
.appendix-table.renamed td:nth-child(5), .appendix-table.renamed td:nth-child(8),
.appendix-table.summary td:nth-child(1) {{ white-space:normal; word-break:break-all; }}
.appendix-table.summary th, .appendix-table.summary td {{ font-size:7.6px; }}
.appendix-table tr.group-row td {{ background:{COLORS['surface2']}; white-space:normal; padding:3px 6px; font-size:8.6px; }}
.appendix-table td:last-child {{ white-space:normal; }}
.stat-ico {{ vertical-align:-2px; margin-right:3px; }}
.stat-row {{ display:flex; gap:6px; margin:5px 0 6px; }}
.stat-tile {{ flex:1; background:#ffffff; border:1px solid {COLORS['border']}; border-radius:6px; padding:5px 8px 4px; }}
.stat-label {{ font-size:7px; font-weight:700;   color:{COLORS['muted']}; }}
.stat-value {{ font-size:13.5px; font-weight:800; color:{COLORS['ink']}; line-height:1.25; margin-top:1px; }}
.stat-sub {{ font-size:7.3px; color:{COLORS['muted']}; margin-top:1px; }}
"""


def report_head(doc: Dict[str, Any], title: str, sub: str = "", logo: Optional[str] = None) -> str:
    """First-page head of every report: company logo, title, document code and version. `title` / `sub` are HTML (already escaped);
    `logo` given for this very file wins over the common one. A code nobody gave yet is a dotted line to fill in."""
    logo = logo or doc["logo"]
    blank = lambda v: f"<b>{esc(v)}</b>" if v else f'<span class="dots">{"." * 22}</span>'  # noqa: E731
    mark = f'Mã tài liệu: {blank(doc["code"])}<br>Phiên bản: {blank(doc["version"])}' if doc["numbered"] else ""
    img = f'<img class="cover-logo" src="{esc(logo)}" alt="logo"/>' if logo else ""
    return (f'<table class="hd"><tr><td style="width:24%">{img}</td><td><h1>{title}</h1>{f"<div class=sub>{sub}</div>" if sub else ""}</td>'
            f'<td class="code" style="width:24%">{mark}</td></tr></table>')


def _now_str() -> str:
    # Container clocks commonly run in UTC; PDF reports are read by staff in
    # Vietnam, so the "generated at" stamp is rendered in Vietnam local time.
    return now_vn_str()


def _overall_status(model: Dict[str, Any]) -> Dict[str, str]:
    cpu_status = capacity.get_status_for_pct(model.get("cpuPct"), 80, 100)
    ram_status = capacity.get_status_for_pct(model.get("ramPct"), 80, 100)
    return capacity.combine_status(cpu_status, ram_status)


def _severity_counts(findings: List[Dict[str, Any]]) -> Dict[str, int]:
    out = {"critical": 0, "warning": 0, "info": 0}
    for f in findings:
        out[f.get("severity", "info")] = out.get(f.get("severity", "info"), 0) + 1
    return out


PRIORITY_LABEL_VI = {"cao": "Ưu tiên cao", "tb": "Ưu tiên trung bình", "thap": "Ưu tiên thấp", "info": "Thông tin"}
PRIORITY_ORDER = {"cao": 0, "tb": 1, "thap": 2, "info": 3}


def _quarter_label(months_ahead: Optional[float]) -> str:
    """'Q3/2027'-style label for a point `months_ahead` months from now."""
    if months_ahead is None or not _finite(months_ahead):
        return ""
    today = dt.date.today()
    total = today.year * 12 + (today.month - 1) + int(round(months_ahead))
    y, m = divmod(total, 12)
    return f"Q{m // 3 + 1}/{y}"


def _runway_phrase(months: Optional[float]) -> str:
    if months is None:
        return "chưa xác định được (mức dùng rất thấp hoặc không tăng)"
    if months <= 0.05:
        return "đã chạm giới hạn"
    if months < 1:
        return "chưa tới 1 tháng"
    if months > 36:
        return "hơn 3 năm"
    return f"khoảng {months:.0f} tháng (≈ {_quarter_label(months)})"


def _scenario_months(growth: Dict[str, Any], key: str, growth_pct: float = 10.0) -> Optional[float]:
    for sc in growth.get(key, {}).get("scenarios", []):
        if abs(sc.get("growthPct", -1) - growth_pct) < 1e-6:
            return sc.get("months")
    return None


# Plain-language labels of finding types for the executive audience (capacity.py typeLabel keeps the technical term).
EXEC_TYPE_LABEL = {
    "vm_idle": "VM không hoạt động", "vm_off": "VM tắt lâu", "vm_overprovision": "VM cấp dư CPU",
    "host_cpu": "Máy chủ dùng CPU cao", "host_ram": "Máy chủ dùng RAM cao",
    "overcommit_cpu": "Cluster chia sẻ CPU quá mức", "overcommit_ram": "Cluster chia sẻ RAM quá mức",
}


def exec_type_label(finding: Dict[str, Any]) -> str:
    return EXEC_TYPE_LABEL.get(finding.get("type")) or finding.get("typeLabel") or ""


def _reclaimable_from_findings(findings: List[Dict[str, Any]], vms: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Sum the vCPU / RAM of VMs flagged idle or powered-off long term. VMs are matched on
    (vCenter, name) so a same-named VM on another vCenter is not counted; `on` / `off` split the
    total by power state (only powered-on VMs sit inside the 'in use' figure)."""
    keys = {(f.get("vcenterKey") or "", f.get("entity")) for f in findings if f.get("type") in ("vm_idle", "vm_off")}
    out = {k: {"count": 0, "vcpu": 0.0, "ramGB": 0.0, "diskGB": 0.0} for k in ("on", "off")}
    for v in vms:
        if (v.get("vcenterKey") or "", v.get("vm")) in keys:
            b = out["on" if v.get("isPoweredOn") else "off"]
            b["count"] += 1
            b["vcpu"] += v.get("vcpu", 0) or 0
            b["ramGB"] += v.get("ramGB", 0) or 0
            b["diskGB"] += v.get("diskProvGB", 0) or 0
    return {**{k: out["on"][k] + out["off"][k] for k in ("count", "vcpu", "ramGB")}, **out}


def _one_name(title: str) -> str:
    """Keep at most one cluster name in a recommendation title: '(A, B, C)' -> '(A…)', ': A, B …' -> ': A…'."""
    title = re.sub(r"\(([^,)]+),[^)]*\)", r"(\1…)", title)
    return re.sub(r"(: [^,…]+?)\s*(?:,|…).*$", r"\1…", title)


def _worst_pct(m: Dict[str, Any], suffix: str = "Pct") -> float:
    """The worse (higher) of CPU / RAM % in a model or N+1 row (`suffix` "PctAfter" for the latter)."""
    return max(_pct_key(m.get("cpu" + suffix)), _pct_key(m.get("ram" + suffix)))


def _spare_hosts(groups: Dict[Tuple[str, str], Tuple[list, list]], keys: List[Tuple[str, str]]) -> List[Dict[str, Any]]:
    """One assumed host per (vCenter, cluster) key, sized as the average host of that cluster."""
    out = []
    for key in keys:
        hs = groups.get(key, ([], []))[0]
        if hs:
            out.append({"host": "(giả định)", "cluster": key[1], "vcenterKey": key[0],
                        "cores": sum(h.get("cores", 0) or 0 for h in hs) / len(hs), "ramGB": sum(h.get("ramGB", 0) or 0 for h in hs) / len(hs)})
    return out


SAFE_PCT = 79.0     # extra capacity is sized to land just under the 80 % watch line (80 % itself is THEO DÕI)


def _spares_until_safe(hosts: List[Dict[str, Any]], vms: List[Dict[str, Any]], one: List[Dict[str, Any]],
                       policy: capacity.Policy, pct_of) -> Tuple[int, float, bool]:
    """Smallest k (1..10) of the assumed hosts `one` (added k times) that brings `pct_of(model)` below 80 %.
    Returns (k, % after, reached); when 10 are not enough: (10, % after 10, False)."""
    pct = float("nan")
    for k in range(1, 11):
        pct = pct_of(capacity.build_capacity_model(hosts + one * k, vms, policy))
        if _finite(pct) and pct < 80:
            return k, pct, True
    return 10, pct, False


def ha_spare_fit(groups: Dict[Tuple[str, str], Tuple[list, list]], rows: List[Dict[str, Any]],
                 policy: capacity.Policy) -> Dict[Tuple[str, str], Tuple[Optional[int], Dict[str, Any]]]:
    """For every failing N+1 row: smallest k (1..10) of assumed average hosts so the cluster survives losing its largest host
    AND the worse of CPU / RAM after that loss is under 80 % (the 'after' figure must be AN TOÀN). (k or None, N+1 row after).
    One source for the Executive proposal and the Technical work list."""
    fits = {}
    for r in rows:
        key = (r.get("vcenterKey") or "", r["cluster"])
        if key not in groups:
            continue
        c_hosts, c_vms = groups[key]
        extra = _spare_hosts(groups, [key])
        for k in range(1, 11):
            after = capacity.evaluate_ha_headroom(c_hosts + extra * k, c_vms, policy)[0]
            if after.get("survives") and _worst_pct(after, "PctAfter") < 80:
                break
        fits[key] = (k if after.get("survives") and _worst_pct(after, "PctAfter") < 80 else None, after)
    return fits


def _k_range(ks: List[int]) -> str:
    lo, hi = min(ks), max(ks)
    return str(lo) if lo == hi else f"{lo}–{hi}"


def _visual_rows(rows: List[Tuple[str, Optional[float], Optional[float]]], caption: str) -> Optional[Dict[str, Any]]:
    """`visual` of kind "computed": (label, % now, % after) rows, only finite ones; None when nothing is left."""
    keep = [{"label": lbl, "now": now, "after": after} for lbl, now, after in rows if _finite(now) and _finite(after) and now >= 0 and after >= 0]
    return {"kind": "computed", "rows": keep, "caption": caption} if keep else None


def _approve_all(model: Dict[str, Any], hosts: Optional[List[Dict[str, Any]]], vms: List[Dict[str, Any]], policy: capacity.Policy,
                 ha_rows: List[Dict[str, Any]], groups: Dict[Tuple[str, str], Tuple[list, list]],
                 plan_k: Dict[Tuple[str, str], int], plan_extra: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """'Nếu duyệt tất cả đề xuất': the whole fleet now vs after every purchase proposal is done at once (same assumed hosts and
    extra cores / RAM as the proposals; a cluster named by several proposals gets the largest k). None without hosts or purchases."""
    if not hosts or not (plan_k or plan_extra):
        return None
    new_hosts = hosts + plan_extra + [h for key, k in plan_k.items() for h in _spare_hosts(groups, [key]) * k]
    after = capacity.build_capacity_model(new_hosts, vms, policy)
    ha_now = [r for r in ha_rows if r.get("eligible")]
    ha_after = [r for r in capacity.evaluate_ha_headroom(new_hosts, vms, policy) if r.get("eligible")]
    rows = [("CPU", model.get("cpuPct"), after.get("cpuPct")), ("RAM", model.get("ramPct"), after.get("ramPct"))]
    if ha_now and ha_after:
        rows.append(("Khi mất máy chủ lớn nhất (cluster xấu nhất)", max(_worst_pct(r, "PctAfter") for r in ha_now), max(_worst_pct(r, "PctAfter") for r in ha_after)))
    hosts_added = sum(plan_k.values())
    cores = sum(h.get("cores", 0) for h in plan_extra)
    ram = sum(h.get("ramGB", 0) for h in plan_extra)
    parts = ([f"{fmt_int(hosts_added)} máy chủ cỡ trung bình"] if hosts_added else []) + ([f"+{vn_num(cores, 0)} core vật lý"] if cores else []) \
        + ([f"+{fmt_int(ram)} GB RAM"] if ram else [])
    return {"visual": _visual_rows(rows, "Giả định: làm xong mọi đề xuất mua thêm ở trên."), "summary": "Cần thêm " + ", ".join(parts) + ".",
            "haOk": (sum(1 for r in ha_now if r.get("survives")), sum(1 for r in ha_after if r.get("survives")), len(ha_now))}


def _management_brief(model: Dict[str, Any], cluster_rows: List[Dict[str, Any]], findings: List[Dict[str, Any]],
                      policy: capacity.Policy, vms: List[Dict[str, Any]],
                      headroom: Dict[str, Any], growth: Dict[str, Any], ha_rows: List[Dict[str, Any]],
                      hosts: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Plain-language management brief: a 30-second summary, a ranked list of
    recommendations (what it means → what we propose → what happens if we
    wait → the decision requested), and the derived decision register.
    Written for leadership review, not for operators: business impact,
    risk and timing first (wording: .vibe/tasks/R-01-copy.md). Each proposal may carry `visual`
    (see `svg_as_is_to_be`); the 'after' numbers are recomputed with `capacity` on assumed hardware, so
    they need `hosts` (without it only the host-free visuals are produced)."""
    include_storage = bool(getattr(policy, "include_storage", False))
    cpu_pct, ram_pct, storage_pct = model.get("cpuPct"), model.get("ramPct"), model.get("storagePct")
    sev = _severity_counts(findings)
    recs: List[Dict[str, Any]] = []

    # --- binding resource & runway (10 %/quarter = "moderate" scenario) ---
    cpu_m, ram_m = _scenario_months(growth, "cpu"), _scenario_months(growth, "ram")
    binding = "RAM" if (_finite(ram_pct) and (not _finite(cpu_pct) or ram_pct >= cpu_pct)) else "CPU"
    binding_pct = ram_pct if binding == "RAM" else cpu_pct
    binding_months = ram_m if binding == "RAM" else cpu_m
    binding_fit = headroom["ram"]["vmsFit"] if binding == "RAM" else headroom["cpu"]["vmsFit"]

    # --- overall health headline ---
    worst = max(cpu_pct if _finite(cpu_pct) else 0, ram_pct if _finite(ram_pct) else 0)
    # Same status vocabulary/thresholds as the "Trạng thái tổng thể" pill
    # (_overall_status) so the brief never contradicts the header badge.
    overall = _overall_status(model)
    health_cls, health_word = overall["cls"], overall["text"]
    if health_cls == "crit":
        headline = f"{binding} đã vượt giới hạn cho phép. Cần duyệt mở rộng ngay trong quý này."
    elif health_cls == "bad":
        headline = f"{binding} đã chạm giới hạn ({binding_pct:.0f}%). Cần duyệt kế hoạch mở rộng trong quý này."
    elif health_cls == "warn":
        headline = f"Vẫn an toàn, nhưng {binding} đã dùng {binding_pct:.0f}% giới hạn. Nên đưa mở rộng vào ngân sách kỳ tới."
    else:
        headline = "Hạ tầng ổn định, còn chỗ. Kỳ này chưa cần mua thêm máy chủ."

    # --- HA ---
    ha_eligible = [r for r in ha_rows if r.get("eligible")]
    ha_fail = [r for r in ha_eligible if not r.get("survives")]

    # --- reclaim opportunity ---
    reclaim = _reclaimable_from_findings(findings, vms)
    rec_on = reclaim["on"]                      # only powered-on VMs hold CPU / RAM that can be given back
    avg_host_ram = (model["totalRamGB"] / model["hostCount"]) if model.get("hostCount") else 0
    host_equiv = (rec_on["ramGB"] / (avg_host_ram * policy.ram_overcommit_max)) if avg_host_ram > 0 and policy.ram_overcommit_max > 0 else 0

    # --- concrete extra capacity needed for clusters over policy ---
    actions = _technical_headroom_actions(cluster_rows, policy)
    extra_cores = sum(a["extraPhysCores"] for a in actions)
    extra_ram = sum(a["extraRamGB"] for a in actions)

    def refs_from(items: List[Dict[str, Any]], limit: int = 8) -> Dict[str, Any]:
        """Reconciliation references for a recommendation: finding codes with
        the object and the measured value, so a reader can trace each headline
        number to a concrete row in the findings tables (Executive + Technical)."""
        items = sorted(items, key=lambda f: ({"critical": 0, "warning": 1, "info": 2}.get(f.get("severity"), 3),
                                             str(f.get("cluster") or ""), str(f.get("entity") or "")))
        return {"total": len(items),
                "items": [{"code": f.get("code"), "entity": f.get("entity"), "cluster": f.get("cluster"),
                           "vcenterKey": f.get("vcenterKey") or "", "typeLabel": f.get("typeLabel"),
                           "metric": f.get("metric"), "severity": f.get("severity")} for f in items[:limit]]}

    def add(priority, title, meaning, action, impact, decision, timeframe, tone="risk", refs=None, ref_note=None, needs=False, visual=None):
        if refs and refs.get("total", 0) > 6 and priority in ("thap", "info"):
            refs = {**refs, "items": refs["items"][:6], "compact": True}
        recs.append({"priority": priority, "title": title, "meaning": meaning, "action": action,
                     "impact": impact, "decision": decision, "timeframe": timeframe, "tone": tone,
                     "refs": refs or {"total": 0, "items": []}, "refNote": ref_note or "", "needsDecision": needs, "visual": visual})

    by_type = lambda *types: [f for f in findings if f.get("type") in types]
    risky = [c for c in cluster_rows if c["overall"]["cls"] in ("bad", "crit")]
    risky3 = ", ".join(c["label"] for c in risky[:3])
    groups = {(vc, name): (c_hosts, c_vms) for vc, name, c_hosts, c_vms in capacity.cluster_groups(hosts, vms)} if hosts else {}
    cl_key = lambda c: (c.get("vcenterKey") or "", c["name"])                       # noqa: E731
    spare = lambda keys: _spare_hosts(groups, keys)                                 # noqa: E731
    plan_k: Dict[Tuple[str, str], int] = {}             # cluster -> assumed hosts to add (max over the proposals), for "Nếu duyệt tất cả"
    plan_extra: List[Dict[str, Any]] = []               # whole-fleet cores / RAM of the "over the limit" proposals

    def plan(keys, k):
        for key in keys:
            plan_k[key] = max(plan_k.get(key, 0), k)

    # 1) Over policy right now
    over_keys: set = set()
    for label, pct, oc, oc_max, key in (("CPU", cpu_pct, model.get("cpuOvercommit"), policy.cpu_overcommit_max, "cpu"),
                                        ("RAM", ram_pct, model.get("ramOvercommit"), policy.ram_overcommit_max, "ram")):
        if not _finite(pct):
            continue
        if pct >= 100:
            need = (f"khoảng +{extra_cores:.0f} core vật lý" if key == "cpu" and extra_cores > 0.5 else
                    f"khoảng +{vn_num(extra_ram)} GB RAM" if key == "ram" and extra_ram > 0.5 else "máy chủ")
            extra = extra_cores if key == "cpu" else extra_ram
            v_over, short = None, ""
            if hosts and extra > 0.5:
                plan_extra.append({"host": "", "cores": extra} if key == "cpu" else {"host": "", "ramGB": extra})
                after = capacity.build_capacity_model(hosts + [plan_extra[-1]], vms, policy)[f"{key}Pct"]
                v_over = _visual_rows([(label, pct, after)], "Giả định: thêm " + (f"{vn_num(extra, 0)} core vật lý." if key == "cpu" else f"{fmt_int(extra)} GB RAM."))
                if _finite(after) and after >= 80:      # per-cluster sizing leaves the total above the watch line
                    short = f" Chưa đủ: toàn hạ tầng vẫn ở {after:.0f}% giới hạn."
            add("cao", f"{label} vượt giới hạn cho phép",
                f"Máy ảo đang dùng {label} gấp {vn_num(oc, 2)} lần phần cứng, quá mức tối đa {vn_num(oc_max, 1)} lần.",
                f"Bổ sung {need}" + (f" cho {risky3}" if risky3 else "") + f" để về dưới 80% giới hạn.{short} Trong lúc chờ mua: thu hồi VM không dùng, dời bớt VM sang cluster còn chỗ.",
                "Ứng dụng có thể chậm giờ cao điểm. Hỏng 1 máy chủ sẽ không còn chỗ chạy lại.",
                f"Bổ sung ngân sách {label}.", "Quý này",
                refs=refs_from(by_type(f"overcommit_{key}", f"host_{key}")), needs=True, visual=v_over,
                ref_note=f"Cluster / máy chủ đang vượt giới hạn {label}")
            over_keys |= {(f.get("cluster"), f.get("vcenterKey") or "") for f in by_type(f"overcommit_{key}", f"host_{key}")}
        elif pct >= 80:
            months = cpu_m if key == "cpu" else ram_m
            order_by = _quarter_label(max(months - 3, 0)) if months is not None and _finite(months) else ""
            v_near, k_near = None, ""
            near_keys = [cl_key(c) for c in cluster_rows if _finite(c["model"][f"{key}Pct"]) and c["model"][f"{key}Pct"] >= 80]
            if hosts and near_keys:
                k, after, ok = _spares_until_safe(hosts, vms, spare(near_keys), policy, lambda m, key=key: m[f"{key}Pct"])
                plan(near_keys, k)
                v_near = _visual_rows([(label, pct, after)], f"Giả định: thêm {k} máy chủ cỡ trung bình cho mỗi cluster đã dùng từ 80% giới hạn.")
                k_near = (f" Dự kiến thêm {k} máy chủ cho mỗi cluster đã dùng từ 80%." if ok else
                          f" Chưa đủ: thêm {k} máy chủ mỗi cluster vẫn ở {after:.0f}% giới hạn. Cần thiết kế lại.")
            add("tb", f"{label} đã dùng {pct:.0f}% giới hạn, chạm mức tối đa sau {_runway_phrase(months)}",
                f"Với mức tăng 10% mỗi quý, {label} sẽ hết chỗ sau {_runway_phrase(months)}.",
                f"Đưa {label} vào ngân sách kỳ tới. Chủ hệ thống chuẩn bị cấu hình và báo giá" + (f" trước {order_by}." if order_by else ".") + k_near,
                "Mua sắm và lắp đặt mất 8–12 tuần. Mua muộn thì phải chạy quá tải trong lúc chờ.",
                f"Mở rộng {label} trong ngân sách kỳ tới.", "1–2 quý tới",
                refs=refs_from(by_type(f"overcommit_{key}", f"host_{key}")), needs=True, visual=v_near,
                ref_note=f"Cluster / máy chủ đang tiến gần giới hạn {label}")

    # 2) Storage (only when assessed)
    if include_storage and _finite(storage_pct) and storage_pct >= 90:
        add("cao", f"Storage đã dùng {storage_pct:.0f}% dung lượng, sắp đầy",
            f"Các datastore đã dùng {storage_pct:.0f}% dung lượng cấp.",
            "Dọn snapshot cũ và rà VM cấp thừa trong 2 tuần. Nếu vẫn thiếu thì mua thêm dung lượng.",
            "Datastore đầy sẽ làm VM dừng bất ngờ.",
            "Bổ sung dung lượng nếu sau khi dọn vẫn thiếu.", "Quý này", needs=True)

    # 3) Risky clusters (skipped when R-over / R-ha already name exactly this set of clusters)
    risky_keys = {(c["name"], c["vcenterKey"]) for c in risky}
    ha_fail_keys = {(r["cluster"], r.get("vcenterKey") or "") for r in ha_fail}
    if risky and risky_keys != over_keys and risky_keys != ha_fail_keys:
        names = ", ".join(c["label"] for c in risky[:5])
        v_cl, k_cl = None, ""
        if hosts:
            fits = {cl_key(c): _spares_until_safe(*groups[cl_key(c)], spare([cl_key(c)]), policy, _worst_pct) for c in risky[:3] if cl_key(c) in groups}
            if fits:
                ks = [f[0] for f in fits.values()]
                for key, f in fits.items():
                    plan([key], f[0])
                v_cl = _visual_rows([(c["label"], _worst_pct(c["model"]), fits[cl_key(c)][1]) for c in risky[:3] if cl_key(c) in fits],
                                    f"Giả định: thêm {_k_range(ks)} máy chủ cỡ trung bình của cluster.")
                unfit = [c["label"] for c in risky[:3] if cl_key(c) in fits and not fits[cl_key(c)][2]]
                k_cl = (f" Dự kiến thêm {_k_range(ks)} host mỗi cluster." if not unfit else
                        f" Chưa đủ: thêm 10 host vẫn chưa về dưới 80% giới hạn ở {', '.join(unfit)}. Cần thiết kế lại.")
        add("cao" if any(c["overall"]["cls"] == "crit" for c in risky) else "tb",
            f"{len(risky)} cluster đang quá tải: {', '.join(c['label'] for c in risky[:3])}" + (" …" if len(risky) > 3 else ""),
            f"Các cluster {names} đã ở mức cảnh báo trở lên. Các cluster khác vẫn an toàn.",
            f"Ưu tiên host mới cho {risky3}, hoặc dời bớt VM sang cluster còn chỗ.{k_cl}",
            "Ứng dụng trên các cluster này dễ chậm hơn phần còn lại.",
            f"Ưu tiên host cho {len(risky)} cluster quá tải.", "Quý này",
            refs=refs_from([f for f in by_type("overcommit_cpu", "overcommit_ram", "host_cpu", "host_ram")
                            if (f.get("cluster"), f.get("vcenterKey") or "") in risky_keys]),
            needs=True, ref_note="Cluster: " + names, visual=v_cl)

    # 4) HA / N+1
    if ha_eligible and ha_fail:
        names = ", ".join(r["label"] for r in ha_fail[:6])
        v_ha = None
        names3 = ", ".join(r["label"] for r in ha_fail[:3])
        add_hosts = "Bổ sung 1 host dự phòng cho mỗi cluster: " + names3 + "."
        if hosts:
            fits = ha_spare_fit(groups, ha_fail, policy)    # (vCenter, cluster) -> (k or None, row after)
            ok_ks = [f[0] for f in fits.values() if f[0]]
            for key, f in fits.items():
                if f[0]:
                    plan([key], f[0])
            lost = [r["label"] for r in ha_fail if fits.get((r.get("vcenterKey") or "", r["cluster"]), (1,))[0] is None]
            if fits:
                parts = []
                if ok_ks:
                    parts.append(f"Bổ sung {_k_range(ok_ks)} host dự phòng cho " + ("mỗi cluster: " if len(ok_ks) > 1 else "cluster: ")
                                 + ", ".join(r["label"] for r in ha_fail[:3] if fits.get((r.get("vcenterKey") or "", r["cluster"]), (None,))[0]) + ".")
                if lost:
                    parts.append(f"Cần thiết kế lại cluster (thêm hơn 10 host không đủ): {', '.join(lost[:3])}.")
                add_hosts = " ".join(parts)
                if not lost:
                    v_ha = _visual_rows([(r["label"], _worst_pct(r, "PctAfter"), _worst_pct(fits[(r.get("vcenterKey") or "", r["cluster"])][1], "PctAfter"))
                                         for r in ha_fail[:3]], f"Giả định: thêm {_k_range(ok_ks)} máy chủ cỡ trung bình rồi mất máy chủ lớn nhất của cluster.")
        add("cao", f"{len(ha_fail)}/{len(ha_eligible)} cluster không đáp ứng dự phòng khi mất một host ({', '.join(r['label'] for r in ha_fail[:3])})",
            f"Nếu 1 host trong cluster {names} hỏng hoặc bảo trì, các host còn lại không đủ chỗ cho mọi VM.",
            f"{add_hosts} Hoặc giảm tải bằng thu hồi / dời VM để đủ chỗ khi mất một host.",
            "Chỉ một sự cố phần cứng cũng có thể làm gián đoạn dịch vụ.",
            f"Bổ sung host dự phòng cho {len(ha_fail)} cluster.", "Trong 1 quý", needs=True, visual=v_ha,
            ref_note="Cluster: " + names + " — chi tiết ở phần \"Dự phòng khi mất một host (N+1)\" của Báo cáo Kỹ thuật")

    # 5) Critical operational findings
    if sev["critical"] > 0:
        crit = [f for f in findings if f.get("severity") == "critical"]
        kinds = sorted({exec_type_label(f) for f in crit if exec_type_label(f)})
        add("tb", f"{sev['critical']} điểm vượt ngưỡng chờ xử lý",
            f"Gồm: {'; '.join(kinds[:4])}. Phần lớn xử lý bằng thao tác vận hành, không cần mua sắm.",
            f"Chủ hệ thống xử lý {sev['critical']} điểm theo mã tra cứu, báo kết quả kỳ tới.",
            "Để lâu sẽ thành rủi ro hiệu năng và chi phí.",
            "Theo dõi tiến độ xử lý.", "2–4 tuần", tone="neutral",
            refs=refs_from(crit, limit=10),
            visual={"kind": "target", "now": sev["critical"], "caption": f"Mục tiêu: xử lý hết {fmt_int(sev['critical'])} điểm vượt ngưỡng."})

    # 6) Reclaim opportunity (powered-on VMs only; powered-off ones are a separate line, see _reclaimable_from_findings)
    if rec_on["count"] >= 3:
        v_rec = _visual_rows([(lbl, used / lim * 100, max(0.0, used - rec) / lim * 100)
                              for lbl, used, rec, lim in (("CPU ảo", model["usedVcpu"], rec_on["vcpu"], model["totalLogicalCores"] * policy.cpu_overcommit_max),
                                                          ("RAM", model["usedRamGB"], rec_on["ramGB"], model["totalRamGB"] * policy.ram_overcommit_max)) if lim > 0],
                             f"Giả định: tắt và thu hồi {fmt_int(rec_on['count'])} VM không hoạt động.")
        equiv = f" — bằng khoảng {vn_num(host_equiv, 1)} máy chủ" if host_equiv >= 0.3 else ""
        add("thap", f"{rec_on['count']} VM không dùng vẫn giữ {fmt_int(rec_on['vcpu'])} CPU ảo và {fmt_int(rec_on['ramGB'])} GB RAM",
            f"Các VM này không hoạt động{equiv}.",
            f"Gửi danh sách {rec_on['count']} VM cho chủ ứng dụng xác nhận trong 2 tuần, rồi tắt và thu hồi. "
            f"Giải phóng {fmt_int(rec_on['vcpu'])} CPU ảo, {fmt_int(rec_on['ramGB'])} GB RAM" + (f" (≈ {vn_num(host_equiv, 1)} máy chủ)." if host_equiv >= 0.3 else "."),
            "Vẫn tốn license, backup cho thứ không dùng, và phải mua sớm hơn cần thiết.",
            "Thu hồi VM không dùng.", "Trong 1 tháng", tone="opportunity", needs=True, visual=v_rec,
            refs=refs_from(by_type("vm_idle", "vm_off")))

    # 7) Over-provisioned VMs
    overprov = [f for f in findings if f.get("type") == "vm_overprovision"]
    if len(overprov) >= 3:
        add("thap", f"{len(overprov)} VM được cấp nhiều hơn mức dùng thật",
            "Các VM này được cấp nhiều CPU ảo nhưng dùng rất ít, làm hạ tầng trông đầy hơn thực tế.",
            f"Cùng chủ ứng dụng giảm CPU ảo cho {len(overprov)} VM dùng ít. Không tốn chi phí.",
            "Có thể phải mua sắm sớm hơn nhu cầu thật.",
            "Giảm cấu hình VM cấp dư.", "1–2 tháng", tone="opportunity",
            refs=refs_from(overprov))

    # 8) Healthy → say so, with a forward date (only when nothing high-priority is open)
    if worst < 80 and not any(r["priority"] == "cao" for r in recs):
        add("info", "Còn chỗ, chưa cần mua thêm máy chủ",
            f"CPU ({fmt_pct(cpu_pct, 0)}) và RAM ({fmt_pct(ram_pct, 0)}) còn xa giới hạn. Còn chứa thêm khoảng {fmt_int(binding_fit) if binding_fit is not None else '—'} VM cỡ trung bình.",
            f"Theo dõi theo quý. Xem lại sau {_runway_phrase(binding_months)} ({binding}).",
            "Chưa có rủi ro đáng kể.",
            "Chưa cần đầu tư kỳ này.", "Quý sau", tone="ok")

    recs.sort(key=lambda r: PRIORITY_ORDER.get(r["priority"], 9))
    recs = recs[:6]

    # Overall status may be fine while one cluster is over policy or has lost
    # N+1; the headline must not contradict a high-priority request below it.
    high = [r for r in recs if r["priority"] == "cao"]
    if high and health_cls in ("ok", "warn"):
        lead = "Cần theo dõi, và cần xử lý: " if health_cls == "warn" else f"Nhìn chung {health_word.lower()}, nhưng cần xử lý: "
        headline = lead + _one_name(high[0]["title"].rstrip(".")) + (f" và {len(high) - 1} việc khác" if len(high) > 1 else "") + "."

    # --- 30-second summary bullets ---
    storage_part = f", Storage {fmt_pct(storage_pct, 0)}" if include_storage and _finite(storage_pct) else ""
    points = [f"Capacity: {health_word}. CPU dùng {fmt_pct(cpu_pct, 0)}, RAM dùng {fmt_pct(ram_pct, 0)}{storage_part} giới hạn cho phép."]
    if binding_fit is not None:
        points.append(f"Còn chứa thêm khoảng {fmt_int(binding_fit)} VM cỡ trung bình. {binding} sẽ hết trước.")
    points.append(f"Nếu nhu cầu tăng 10% mỗi quý, {binding} chạm giới hạn sau {_runway_phrase(binding_months)}.")
    if ha_eligible:
        points.append(f"{len(ha_eligible) - len(ha_fail)}/{len(ha_eligible)} cluster đáp ứng dự phòng khi mất một host."
                      + (f" Chưa đạt: {', '.join(r['label'] for r in ha_fail[:4])}." if ha_fail else ""))
    if rec_on["count"] >= 3:
        points.append(f"Thu hồi {rec_on['count']} VM không hoạt động sẽ trả lại {fmt_int(rec_on['vcpu'])} CPU ảo và {fmt_int(rec_on['ramGB'])} GB RAM.")

    decisions = [r for r in recs if r["needsDecision"]]
    if decisions:
        decision_line = f"{len(decisions)} đề xuất cần lãnh đạo cho ý kiến: " + "; ".join(d["decision"].rstrip(". ") for d in decisions[:3]) + "."
    else:
        decision_line = "Kỳ này không có đề xuất cần cho ý kiến. Việc còn lại do chủ hệ thống từng cluster xử lý."

    # --- number tiles for the PDF conclusion box (no prose) ---
    def months_short(m):
        if m is None:
            return "không tăng"
        if m <= 0.05:
            return "đã chạm"
        if m > 36:
            return "hơn 3 năm"
        return f"~{m:.0f} tháng"
    equiv_part = f"≈ {vn_num(host_equiv, 1)} máy chủ · " if host_equiv >= 0.3 else ""
    stats = [
        {"label": "Còn chứa thêm", "value": ("Đã vượt giới hạn" if binding_fit < 0 or (_finite(binding_pct) and binding_pct >= 100) else f"~{fmt_int(binding_fit)} VM") if binding_fit is not None else "—",
         "sub": f"{binding} hết trước", "cls": "na"},
        {"label": "Chạm giới hạn", "value": months_short(binding_months),
         "sub": (f"≈ {_quarter_label(binding_months)} · giả định tăng 10%/quý" if binding_months and 0.05 < binding_months <= 36
                 else "giả định tăng 10%/quý"),
         "cls": _months_cls(binding_months) if binding_months is not None else "na"},
        ({"label": "Dự phòng khi mất một host",
          "value": f"{len(ha_fail)}/{len(ha_eligible)} chưa đạt" if ha_fail else f"{len(ha_eligible)}/{len(ha_eligible)} cluster đạt",
          "sub": ((f"{len(ha_eligible) - len(ha_fail)} cluster còn lại đạt" if len(ha_fail) < len(ha_eligible) else "chưa cluster nào đạt")
                  if ha_fail else "đủ chỗ cho mọi VM"),
          "cls": "crit" if ha_fail else "ok"} if ha_eligible else
         {"label": "Dự phòng khi mất một host", "value": "—", "sub": "không có cluster từ 2 host", "cls": "na"}),
        {"label": "Thu hồi được", "value": f"{fmt_int(rec_on['count'])} VM",
         "sub": f"{equiv_part}{fmt_int(rec_on['vcpu'])} CPU ảo · {fmt_int(rec_on['ramGB'])} GB RAM",
         "cls": "ok" if rec_on["count"] >= 3 else "na"},
    ]

    return {"health_cls": health_cls, "health_word": health_word, "headline": headline, "points": points,
            "decision_line": decision_line, "recommendations": recs, "binding": binding, "stats": stats,
            "approveAll": _approve_all(model, hosts, vms, policy, ha_rows, groups, plan_k, plan_extra)}


def build_management_brief(hosts: List[Dict[str, Any]], vms: List[Dict[str, Any]],
                           policy: capacity.Policy) -> Dict[str, Any]:
    """Compute the management brief (headline, key points, recommendations,
    decision register) as plain JSON for the web Executive View, using the
    exact same logic as the Executive PDF so both surfaces agree."""
    model = capacity.build_capacity_model(hosts, vms, policy)
    cluster_rows = capacity.build_cluster_rows(hosts, vms, policy)
    findings = capacity.build_compliance_findings(hosts, vms, policy)
    headroom = capacity.estimate_capacity_headroom(model, vms, policy)
    growth = capacity.estimate_growth_scenarios(model)
    ha_rows = capacity.evaluate_ha_headroom(hosts, vms, policy)
    brief = _management_brief(model, cluster_rows, findings, policy, vms, headroom, growth, ha_rows, hosts)
    brief["overall"] = _overall_status(model)
    brief["include_storage"] = bool(getattr(policy, "include_storage", False))
    brief["generated_at"] = _now_str()
    brief["counts"] = {"hosts": len(hosts), "vms": len(vms), **_severity_counts(findings)}
    # One capacity line for Trang chủ: overcommit alone is not "safe" with a host / cluster over its limit or a cluster that cannot
    # lose a host. Idle and powered-off VMs are clean-up work, not capacity.
    lost, cls = capacity.n1_lost(ha_rows), brief["overall"]["cls"]
    over = sum(1 for f in findings if f["severity"] == "critical" and f["type"].startswith(("host_", "overcommit_")))
    brief["capacityReason"] = " · ".join(filter(None, [
        f"{lost} cluster không chịu được mất 1 host" if lost else "",
        f"{over} mục host / overcommit vượt ngưỡng" if over else ""])) or ("chưa đủ dữ liệu" if cls == "na" else f"overcommit {brief['overall']['text'].lower()}")
    for i, rec in enumerate(brief["recommendations"], start=1):
        rec["index"] = i
        rec["priority_label"] = PRIORITY_LABEL_VI.get(rec["priority"], rec["priority"])
    return brief


# ---------------------------------------------------------------------------
# Forward-looking capacity planning content (forecast, headroom, HA/DR check)
# shared by both the Executive and Technical reports.
# ---------------------------------------------------------------------------
METRIC_LABEL_VI = {"cpu": "CPU", "ram": "RAM", "storage": "Storage"}

def _fmt_months(months: Optional[float]) -> str:
    if months is None:
        return "Ch\u01b0a x\u00e1c \u0111\u1ecbnh (t\u1ed1c \u0111\u1ed9 t\u0103ng tr\u01b0\u1edfng gi\u1ea3 \u0111\u1ecbnh b\u1eb1ng 0 ho\u1eb7c \u00e2m)"
    if months <= 0.05:
        return "\u0110\u00e3 \u0111\u1ea1t/v\u01b0\u1ee3t ng\u01b0\u1ee1ng ngay t\u1ea1i th\u1eddi \u0111i\u1ec3m b\u00e1o c\u00e1o"
    if months > 36:
        return "> 36 th\u00e1ng"
    if months < 1:
        return "< 1 th\u00e1ng"
    return f"~{months:.0f} th\u00e1ng"


def _growth_scenario_rows_html(growth: Dict[str, Any], include_storage: bool = True) -> str:
    rows = []
    for key in (("cpu", "ram", "storage") if include_storage else ("cpu", "ram")):
        g = growth.get(key, {})
        cur = g.get("currentPct")
        cells = "".join(
            f'<td>{_fmt_months(sc["months"])}</td>' for sc in g.get("scenarios", [])
        )
        rows.append(f"""
      <tr>
        <td><b>{METRIC_LABEL_VI[key]}</b></td>
        <td>{fmt_pct(cur)}</td>
        {cells}
      </tr>""")
    return "".join(rows)


def _technical_headroom_actions(cluster_rows: List[Dict[str, Any]], policy: capacity.Policy,
                                ha_rows: Optional[List[Dict[str, Any]]] = None,
                                hosts: Optional[List[Dict[str, Any]]] = None, vms: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """Per-cluster work list: extra cores / RAM (to land under 80 % of the limit, `SAFE_PCT`) for clusters at or above the limit and one
    spare hosts for every cluster that fails N+1 (`haFail`, priority cao, due within a quarter; `haK` = hosts to add, from `ha_spare_fit`
    like the Executive proposal, None = 10 are not enough; absent without `hosts` / `vms`), worst first."""
    ht_factor = max(1.0, policy.ht_factor or 2.0)
    ha_fail = {(r.get("vcenterKey") or "", r.get("cluster")) for r in (ha_rows or []) if r.get("eligible") and not r.get("survives")}
    fits = ha_spare_fit({(vc, name): (h, v) for vc, name, h, v in capacity.cluster_groups(hosts, vms)},
                        [r for r in (ha_rows or []) if r.get("eligible") and not r.get("survives")], policy) if hosts and vms is not None else {}
    out = []
    for c in cluster_rows:
        m = c["model"]
        cpu_pct, ram_pct = m.get("cpuPct"), m.get("ramPct")
        worst = max(cpu_pct if _finite(cpu_pct) else -1, ram_pct if _finite(ram_pct) else -1)
        fail = (c.get("vcenterKey") or "", c["name"]) in ha_fail
        if worst < 80 and not fail:
            continue
        extra_logical_cores = 0.0
        if _finite(cpu_pct) and cpu_pct >= 100 and policy.cpu_overcommit_max > 0:
            extra_logical_cores = max(0.0, m["usedVcpu"] / (policy.cpu_overcommit_max * SAFE_PCT / 100) - m["totalLogicalCores"])
        extra_ram_gb = 0.0
        if _finite(ram_pct) and ram_pct >= 100 and policy.ram_overcommit_max > 0:
            extra_ram_gb = max(0.0, m["usedRamGB"] / (policy.ram_overcommit_max * SAFE_PCT / 100) - m["totalRamGB"])
        priority = "cao" if worst >= 100 or fail else ("tb" if worst >= 90 else "thap")
        out.append({
            "cluster": c["label"], "cpuPct": cpu_pct, "ramPct": ram_pct,
            "extraPhysCores": extra_logical_cores / ht_factor, "extraRamGB": extra_ram_gb,
            "priority": priority, "haFail": fail,
            **({"haK": fits[(c.get("vcenterKey") or "", c["name"])][0]} if (c.get("vcenterKey") or "", c["name"]) in fits else {}),
        })
    return sorted(out, key=lambda r: max(r["cpuPct"] if _finite(r["cpuPct"]) else -1, r["ramPct"] if _finite(r["ramPct"]) else -1), reverse=True)


# ---------------------------------------------------------------------------
# Executive report
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Executive report — compact two-page layout helpers
# ---------------------------------------------------------------------------
SHEET_MM = 262          # one A4 sheet of the Executive report: 297 - 16 (top) - 18 (bottom) margin, less 1 mm so it never spills a page


def _exec_compact_css() -> str:
    """Executive report: three A4 pages. Page 1 = summary + cluster blocks + timeline (leaves room for the optional
    AI box); page 2 = proposal cards; page 3 = usage, 12-month trend, owner work."""
    return f"""
body.exec-compact {{ font-size:9.4px; line-height:1.42; }}
body.exec-compact .section {{ margin-top:9px; }}
body.exec-compact .section-title {{ font-size:11.5px; margin-bottom:4px; }}
body.exec-compact .section-sub {{ font-size:8.2px; margin:-2px 0 5px; }}
body.exec-compact .exec-brief {{ padding:1px 0 1px 10px; margin-bottom:6px; }}
body.exec-compact .exec-brief-headline {{ font-size:15px; margin-bottom:4px; }}
body.exec-compact .exec-brief-decision {{ font-size:9px; }}
body.exec-compact .stat-row {{ margin:0 0 4px; }}
body.exec-compact .stat-tile {{ padding:5px 8px 4px; }}
body.exec-compact table {{ font-size:8.3px; }}
body.exec-compact th {{ font-size:7.2px; padding:3.5px 5px; }}
body.exec-compact td {{ padding:3px 5px; }}
body.exec-compact .small-note {{ font-size:7.6px; margin-top:3px; }}
body.exec-compact .legend {{ font-size:7.4px; margin-top:2px !important; gap:4px 10px; }}
body.exec-compact .chart-card-title {{ font-size:8.2px; margin-bottom:2px; }}
.sheet {{ height:{SHEET_MM}mm; overflow:hidden; }}
.sheet-2, .sheet-3 {{ break-before:page; page-break-before:always; }}
.cb-row {{ display:flex; gap:6px; margin-bottom:6px; }}
.cb {{ flex:0 0 30.3%; width:30.3%; padding:0 7px; display:flex; flex-direction:column; justify-content:center; }}
.panel {{ border:1px solid {COLORS['border']}; border-radius:6px; padding:6px 9px; background:#fff; }}
.dc-grid {{ display:block; }}
.dc-card {{ display:flex; align-items:center; margin-bottom:6px; width:100%; box-sizing:border-box; border:1px solid {COLORS['border']}; border-left:4px solid {COLORS['primary']}; border-radius:0 6px 6px 0; padding:5px 8px 5px; break-inside:avoid; background:#fff; }}
.dc-card > .dc-row {{ width:100%; }}
.dc-card.prio-cao {{ border-left-color:{COLORS['crit_solid']}; }}
.dc-card.prio-tb {{ border-left-color:{COLORS['warn']}; }}
.dc-card.prio-thap {{ border-left-color:{COLORS['ok']}; }}
.dc-row {{ display:flex; gap:12px; align-items:center; }}
.dc-main {{ flex:1 1 60%; min-width:0; }}
.dc-fig {{ flex:0 0 38%; min-width:0; }}
.dc-title {{ font-size:9.4px; font-weight:700; line-height:1.3; margin-bottom:2px; }}
.dc-line {{ font-size:8.2px; margin-bottom:1.5px; }}
.dc-line b {{ color:{COLORS['muted']}; font-weight:600; margin-right:3px; }}
.dc-sign {{ display:flex; align-items:center; gap:6px; margin-top:3px; font-size:7.4px; color:{COLORS['muted']}; }}
.dc-sign .box {{ flex:1; height:17px; border:1px dashed {COLORS['border']}; border-radius:3px; }}
.xo-row {{ display:flex; gap:10px; align-items:center; }}
.xo-legend {{ font-size:8px; color:{COLORS['muted']}; }}
.xo-legend div {{ white-space:nowrap; margin:1.5px 0; }}
.xo-legend b {{ color:{COLORS['ink']}; font-size:9px; }}
"""


# ---------------------------------------------------------------------------
# Operations (management) report — visual-first helpers
# ---------------------------------------------------------------------------
def _months_cls(months: Optional[float]) -> str:
    if months is None:
        return "na"
    if months <= 6:
        return "crit"
    if months <= 12:
        return "warn"
    return "ok"


# ---------------------------------------------------------------------------
# Report figures (R-02): cluster blocks, capacity timeline, usage stack, N+1 before/after, host heat map.
# Every level is shown as glyph + label or a number, never colour alone.
# ---------------------------------------------------------------------------
_FONT = 'font-family="Inter, Noto Sans, sans-serif"'


def _level_glyph(cls: str, size: int = 9) -> str:
    cls = cls if cls in _STATUS_GLYPH else "na"
    fg = COLORS["ink"] if cls == "warn" else COLORS[STATUS_COLOR[cls][0]]
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{fg}" stroke-width="2.6" '
            f'stroke-linecap="round" stroke-linejoin="round" style="vertical-align:-1px">{_STATUS_GLYPH[cls]}</svg>')


COMPACT_MAX = 14      # rows of the compact cluster list on the Executive report


def _pct_key(v: Any) -> float:
    return float(v) if _finite(v) else -1.0


def pick_cluster_blocks(cluster_rows: List[Dict[str, Any]], ha_rows: List[Dict[str, Any]], cap: int = 9) -> Dict[str, Any]:
    """Choose which clusters get their own block: every cluster above AN TOÀN or failing N+1 (worst first),
    topped up to `cap` with the busiest safe ones; the remaining safe clusters collapse per vCenter (a group of
    one is drawn as a block). `compact` = more problem clusters than `cap`: rows only, at most COMPACT_MAX,
    `more` = clusters not shown."""
    ha = {(r.get("vcenterKey") or "", r.get("cluster")): r for r in ha_rows if r.get("eligible")}
    ha_fail = {k for k, r in ha.items() if not r.get("survives")}
    items = []
    for c in cluster_rows:
        m = c["model"]
        key = (c.get("vcenterKey") or "", c["name"])
        fail = key in ha_fail
        items.append({"label": c["label"], "name": c["name"], "vcenterKey": c.get("vcenterKey") or "", "hosts": c["hosts"],
                      "vms": c["vms"], "cpuPct": m["cpuPct"], "ramPct": m["ramPct"], "cls": c["overall"]["cls"],
                      "haFail": fail, "haAfter": _worst_pct(ha[key], "PctAfter") if key in ha else None, "maxPct": max(_pct_key(m["cpuPct"]), _pct_key(m["ramPct"]))})
    rank = lambda i: min(LEVEL_RANK.get(i["cls"], 3), 1 if i["haFail"] else 3)     # noqa: E731  N+1 failure counts as CẢNH BÁO at least
    bad = sorted([i for i in items if i["cls"] != "ok" or i["haFail"]], key=lambda i: (rank(i), -i["maxPct"]))
    ok = sorted([i for i in items if not (i["cls"] != "ok" or i["haFail"])], key=lambda i: -i["maxPct"])
    if len(bad) > cap:
        return {"blocks": bad[:COMPACT_MAX], "rest": [], "compact": True, "more": len(items) - COMPACT_MAX}
    blocks, tail = bad + ok[:cap - len(bad)], ok[cap - len(bad):]
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for i in tail:
        groups.setdefault(i["vcenterKey"], []).append(i)
    rest = []
    for vc, g in groups.items():
        if len(g) == 1:
            blocks.append(g[0])
        else:
            rest.append({"vcenterKey": vc, "count": len(g), "maxPct": max(i["maxPct"] for i in g)})
    return {"blocks": blocks, "rest": rest, "compact": False, "more": 0}


CB_PER_ROW = 3


def _pad(extra_mm: float) -> str:
    """CSS that adds `extra_mm` of height around a box's content (half above, half below): how a page shares out the room it has left."""
    return f"padding-top:{max(extra_mm, 0) / 2 + 1.3:.1f}mm;padding-bottom:{max(extra_mm, 0) / 2 + 1.3:.1f}mm;"


def cluster_blocks_html(picked: Dict[str, Any], extra_mm: float = 0.0) -> str:
    """Cluster blocks, three per row (`extra_mm` more height per block, as padding, so page 1 can use the space it has left): name, hosts · VMs, CPU / RAM bars with %,
    the worse of CPU / RAM after losing the largest host, level pill, N+1 note. `compact` = a plain list."""
    if not picked["blocks"]:
        return '<div class="small-note">Không có cluster nào trong phạm vi.</div>'
    box = f'border:1px solid {COLORS["border"]};border-radius:4px;background:#fff;'
    cells = []
    for b in picked["blocks"]:
        pill = status_pill({"text": LEVEL_TEXT.get(b["cls"], "NA"), "cls": b["cls"]})
        if picked["compact"]:
            cells.append(f'<div style="{box}padding:3px 6px;width:100%;box-sizing:border-box"><b>{esc(b["label"])}</b> {pill} '
                         f'<span class="num">CPU {fmt_pct(b["cpuPct"], 0)} · RAM {fmt_pct(b["ramPct"], 0)}</span>'
                         + (f' <b style="color:{COLORS["crit"]}">Không đáp ứng dự phòng khi mất một host</b>' if b["haFail"] else "") + '</div>')
            continue
        bars = "".join(f'<div style="white-space:nowrap">{lbl} {svg_bullet(b[k], width=96, height=9)} <span class="num">{fmt_pct(b[k], 0)}</span></div>'
                       for lbl, k in (("CPU", "cpuPct"), ("RAM", "ramPct")))
        loss = (f'<div class="small-note" style="margin:0">Mất 1 host: {fmt_pct(b["haAfter"], 0)} giới hạn</div>' if b.get("haAfter") is not None else "")
        warn = (f'<div style="color:{COLORS["crit"]};font-weight:700">Không đáp ứng dự phòng khi mất một host</div>' if b["haFail"] else "")
        cells.append(f'<div class="cb" style="{box}{_pad(extra_mm)}"><div><b>{esc(b["label"])}</b></div>'
                     f'<div class="small-note" style="margin:0">{fmt_int(b["hosts"])} máy chủ · {fmt_int(b["vms"])} VM</div>{bars}{loss}<div>{pill}</div>{warn}</div>')
    if not picked["compact"]:
        for r in picked["rest"]:
            vc = f" ({esc(r['vcenterKey'])})" if r["vcenterKey"] else ""
            cells.append(f'<div class="cb" style="{box}background:{COLORS["surface"]};{_pad(extra_mm)}">'
                         f'+{fmt_int(r["count"])} cluster an toàn khác{vc}<div class="small-note">cao nhất {fmt_pct(r["maxPct"], 0)}</div></div>')
    more = (f'<div class="small-note">+{fmt_int(picked["more"])} cluster khác ở Báo cáo Kỹ thuật</div>' if picked["more"] > 0 else "")
    if picked["compact"]:
        return f'<div style="display:flex;flex-wrap:wrap;gap:6px">{"".join(cells)}</div>{more}'
    rows = "".join(f'<div class="cb-row">{"".join(cells[i:i + CB_PER_ROW])}</div>' for i in range(0, len(cells), CB_PER_ROW))
    return f'{rows}{more}'


def svg_capacity_timeline(growth: Dict[str, Any], binding: str, now_label: str = "", width: int = 640, max_months: int = 36) -> str:
    """When the binding resource reaches its limit under 3 growth assumptions, on a 0–36 month axis with
    quarter labels. Marks: today, order deadline (limit − 3 months, purchase + install), limit.
    Reached / never → a sentence instead of a chart."""
    key = binding.lower()
    mid = _scenario_months(growth, key)
    if mid is not None and mid <= 0.05:
        return f'<div class="small-note"><b>{esc(binding)} đã chạm giới hạn. Cần mở rộng ngay.</b></div>'
    scenarios = [(sc.get("growthPct"), sc.get("months")) for sc in growth.get(key, {}).get("scenarios", [])]
    if mid is None or not scenarios:
        return '<div class="small-note">Nhu cầu không tăng theo giả định — chưa có mốc chạm giới hạn.</div>'
    names = {5: "Tăng chậm (5%/quý)", 10: "Tăng vừa (10%/quý)", 20: "Tăng nhanh (20%/quý)"}
    pad_l, pad_r, pad_t, row_h = 120, 70, 42, 20
    plot_w = width - pad_l - pad_r
    height = pad_t + row_h * len(scenarios) + 26
    x_of = lambda m: pad_l + min(max(m, 0.0), max_months) / max_months * plot_w     # noqa: E731
    p = [f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" {_FONT}>',
         f'<rect x="{pad_l}" y="{pad_t - 6}" width="{plot_w}" height="{row_h * len(scenarios) + 6}" fill="{COLORS["surface2"]}" rx="3"/>']
    for m in range(0, max_months + 1, 6):
        x = x_of(m)
        p.append(f'<line x1="{x:.1f}" y1="{pad_t - 6}" x2="{x:.1f}" y2="{pad_t + row_h * len(scenarios)}" stroke="#ffffff" stroke-width="1"/>')
        p.append(f'<text x="{x:.1f}" y="{height - 14}" text-anchor="middle" font-size="7" fill="{COLORS["muted"]}">{m} tháng</text>')
        p.append(f'<text x="{x:.1f}" y="{height - 5}" text-anchor="middle" font-size="7" font-weight="700" fill="{COLORS["ink"]}">{esc(_quarter_label(m))}</text>')
    mid_row = next((i for i, (g, _m) in enumerate(sorted(scenarios, key=lambda s: s[0] or 0)) if int(g or 0) == 10), 0)
    marks = [(0.0, "Hôm nay" + (f" ({now_label})" if now_label else ""), COLORS["ink"])]
    if mid <= max_months:
        marks += [(max(0.0, mid - 3), "Đã quá hạn đặt hàng" if mid <= 3 else "Hạn đặt hàng", COLORS["warn"]), (mid, "Chạm giới hạn", COLORS["crit"])]
    for i, (m, txt, col) in enumerate(marks):
        x = x_of(m)
        y = 9 + i * 10                # one label row per mark, so labels never overlap
        # the marks are derived from the 10 %/quarter scenario: the dashed line is drawn on that row only
        p.append(f'<line x1="{x:.1f}" y1="{pad_t + mid_row * row_h}" x2="{x:.1f}" y2="{pad_t + (mid_row + 1) * row_h}" stroke="{col}" stroke-width="1.4" stroke-dasharray="3 2"/>')
        p.append(f'<text x="{x + 3:.1f}" y="{y}" font-size="7.4" font-weight="700" fill="{COLORS["ink"]}">{esc(txt)}</text>')
    for i, (g, months) in enumerate(sorted(scenarios, key=lambda s: s[0] or 0)):
        y = pad_t + i * row_h
        p.append(f'<text x="{pad_l - 6}" y="{y + 9}" text-anchor="end" font-size="7.6" fill="{COLORS["ink"]}">{esc(names.get(int(g or 0), f"Tăng {g:.0f}%/quý"))}</text>')
        if months is None:
            p.append(f'<text x="{pad_l + 4}" y="{y + 9}" font-size="7.4" fill="{COLORS["muted"]}">không tăng</text>')
            continue
        fg = COLORS[STATUS_COLOR[_months_cls(months)][0]]
        w = max(2.0, x_of(months) - pad_l)
        p.append(f'<rect x="{pad_l}" y="{y + 2}" width="{w:.1f}" height="9" rx="2" fill="{fg}"/>')
        txt = "đã chạm" if months <= 0.05 else "sau 3 năm" if months > max_months else f"~{months:.0f} tháng"
        p.append(f'<text x="{pad_l + w + 4:.1f}" y="{y + 10}" font-size="7.6" font-weight="700" fill="{COLORS["ink"]}">{esc(txt)}</text>')
    p.append('</svg>')
    return "".join(p)


def usage_stack_numbers(model: Dict[str, Any], reclaim_on: Dict[str, Any], policy: capacity.Policy) -> Dict[str, Dict[str, float]]:
    """Per resource: limit (capacity under the policy), used, reclaimable (inside used, powered-on VMs only), free = limit − used."""
    out = {}
    for key, limit, used, rec in (
            ("cpu", model["totalLogicalCores"] * policy.cpu_overcommit_max, model["usedVcpu"], reclaim_on.get("vcpu", 0)),
            ("ram", model["totalRamGB"] * policy.ram_overcommit_max, model["usedRamGB"], reclaim_on.get("ramGB", 0))):
        out[key] = {"limit": limit, "used": used, "reclaim": min(rec or 0, used), "free": max(0.0, limit - used)}
    return out


def svg_usage_stack(model: Dict[str, Any], reclaim_on: Dict[str, Any], policy: capacity.Policy, width: int = 640) -> str:
    """Two stacked bars (CPU ảo, RAM): in use (reclaimable share hatched inside it) + free = limit. Over the limit: the 100 % mark is drawn."""
    nums = usage_stack_numbers(model, reclaim_on, policy)
    uid = next(_SVG_UID)
    pad_l, bar_h, row_h = 60, 14, 38
    plot_w = width - pad_l - 10
    p = [f'<svg width="{width}" height="{row_h * 2 + 4}" viewBox="0 0 {width} {row_h * 2 + 4}" {_FONT}>',
         f'<defs><pattern id="hatch{uid}" width="4" height="4" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
         f'<rect width="4" height="4" fill="{COLORS["series1"]}"/><rect width="1.6" height="4" fill="#ffffff"/></pattern></defs>']
    for i, (key, label, unit) in enumerate((("cpu", "CPU ảo", " CPU ảo"), ("ram", "RAM", " GB"))):
        n = nums[key]
        y = i * row_h + 4
        scale = max(n["limit"], n["used"]) or 1.0
        wu, wr, wl = (n["used"] / scale * plot_w, n["reclaim"] / scale * plot_w, n["limit"] / scale * plot_w)
        p.append(f'<text x="{pad_l - 6}" y="{y + 11}" text-anchor="end" font-size="8.4" font-weight="700" fill="{COLORS["ink"]}">{label}</text>')
        p.append(f'<rect x="{pad_l}" y="{y}" width="{wl:.1f}" height="{bar_h}" rx="2" fill="{COLORS["surface2"]}" stroke="{COLORS["border"]}" stroke-width=".6"/>')
        p.append(f'<rect x="{pad_l}" y="{y}" width="{wu:.1f}" height="{bar_h}" rx="2" fill="{COLORS["series1"]}"/>')
        if wr > 0.5:
            p.append(f'<rect x="{pad_l + wu - wr:.1f}" y="{y}" width="{wr:.1f}" height="{bar_h}" fill="url(#hatch{uid})" stroke="{COLORS["ink"]}" stroke-width=".8"/>')
        p.append(f'<line x1="{pad_l + wl:.1f}" y1="{y - 2}" x2="{pad_l + wl:.1f}" y2="{y + bar_h + 2}" stroke="{COLORS["ink"]}" stroke-width="1.6"/>')
        f = lambda v: fmt_int(v) + unit                                                # noqa: E731
        room = f'Vượt {f(n["used"] - n["limit"])}' if n["used"] > n["limit"] else f'Còn trống {f(n["free"])}'
        p.append(f'<text x="{pad_l}" y="{y + bar_h + 11}" font-size="7.6" fill="{COLORS["ink"]}">'
                 f'Đang dùng {f(n["used"])} · Thu hồi được {f(n["reclaim"])} (nằm trong đang dùng) · {room} · Giới hạn {f(n["limit"])}</text>')
    p.append('</svg>')
    return "".join(p)


def ha_with_now(ha_rows: List[Dict[str, Any]], cluster_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Add cpuPctNow / ramPctNow (current load) to the N+1 rows so svg_ha_before_after can show before and after."""
    now = {(c.get("vcenterKey") or "", c["name"]): c["model"] for c in cluster_rows}
    return [{**r, "cpuPctNow": now.get((r.get("vcenterKey") or "", r.get("cluster")), {}).get("cpuPct"),
             "ramPctNow": now.get((r.get("vcenterKey") or "", r.get("cluster")), {}).get("ramPct")} for r in ha_rows]


def svg_ha_before_after(ha_rows: List[Dict[str, Any]], width: int = 640) -> str:
    """Per cluster (≥ 2 hosts), for the resource that binds after losing the largest host: light bar = now,
    dark bar = after the loss, mark at 100 %. The verdict is also written (Đạt / Không đạt)."""
    rows = [r for r in ha_rows if r.get("eligible")]
    if not rows:
        return '<div class="small-note">Không có cluster nào từ 2 host để kiểm tra.</div>'
    pad_l, pad_r, row_h, scale_max = 150, 100, 22, 150.0
    plot_w = width - pad_l - pad_r
    x_of = lambda v: pad_l + max(0.0, min(v, scale_max)) / scale_max * plot_w          # noqa: E731
    height = row_h * len(rows) + 12
    p = [f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" {_FONT}>',
         f'<line x1="{x_of(100):.1f}" y1="0" x2="{x_of(100):.1f}" y2="{height - 8}" stroke="{COLORS["ink"]}" stroke-width="1.4"/>',
         f'<text x="{x_of(100):.1f}" y="{height - 1}" text-anchor="middle" font-size="7" font-weight="700" fill="{COLORS["ink"]}">100%</text>']
    for i, r in enumerate(rows):
        y = i * row_h + 2
        res = "cpu" if _pct_key(r.get("cpuPctAfter")) >= _pct_key(r.get("ramPctAfter")) else "ram"
        after, now = r.get(f"{res}PctAfter"), r.get(f"{res}PctNow")
        ok = bool(r.get("survives"))
        p.append(f'<text x="{pad_l - 6}" y="{y + 11}" text-anchor="end" font-size="7.8" fill="{COLORS["ink"]}">{esc(r["label"])} · {res.upper()}</text>')
        if _finite(now):
            p.append(f'<rect x="{pad_l}" y="{y}" width="{x_of(now) - pad_l:.1f}" height="8" rx="2" fill="{COLORS["series1"]}" opacity=".35"/>')
        if _finite(after):
            p.append(f'<rect x="{pad_l}" y="{y + 9}" width="{x_of(after) - pad_l:.1f}" height="8" rx="2" fill="{COLORS["ok"] if ok else COLORS["crit"]}"/>')
        p.append(f'<text x="{pad_l + plot_w + 6}" y="{y + 15}" font-size="7.6" font-weight="700" fill="{COLORS["ink"]}">'
                 f'{esc(fmt_pct(now, 0))} → {esc(fmt_pct(after, 0))} {"Đạt" if ok else "Không đạt"}</text>')
    p.append('</svg>')
    return "".join(p)


def _ha_chunks_html(rows: List[Dict[str, Any]], per: int = 6) -> str:
    """N+1 figure of the Technical report in blocks of `per` clusters, so a page can end between two blocks instead of leaving a gap."""
    eligible = [r for r in rows if r.get("eligible")]
    if len(eligible) <= per:
        return svg_ha_before_after(rows)
    return "".join(f'<div style="break-inside:avoid">{svg_ha_before_after(eligible[i:i + per])}</div>' for i in range(0, len(eligible), per))


def host_heatmap_html(hosts_rows: List[Dict[str, Any]]) -> str:
    """Grid of host cells per cluster: short host name, CPU % · RAM %, level glyph; legend of the 4 levels."""
    if not hosts_rows:
        return '<div class="small-note">Không có host nào trong phạm vi.</div>'
    groups: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for h in hosts_rows:
        groups.setdefault((h.get("cluster") or "—", h.get("vcenterKey") or ""), []).append(h)
    out = []
    for (cluster, vc), hs in sorted(groups.items()):
        cells = []
        for h in sorted(hs, key=lambda h: (LEVEL_RANK.get(h["overall"]["cls"], 3), str(h.get("host")))):
            cls = h["overall"]["cls"] if h["overall"]["cls"] in _STATUS_GLYPH else "na"
            bg = COLORS["crit_solid"] if cls == "crit" else COLORS[STATUS_COLOR[cls][1]]
            fg = "#FFFFFF" if cls == "crit" else COLORS["ink"]
            cells.append(f'<div style="background:{bg};color:{fg};border:1px solid {COLORS["border"]};border-radius:3px;padding:2px 4px;'
                         f'display:inline-block;vertical-align:top;width:24%;margin:0 .6% 3px 0;box-sizing:border-box;overflow-wrap:anywhere;font-size:7.4px;line-height:1.4">'
                         f'<b>{esc(short_name(h.get("host")) or h.get("host"))}</b><br/>CPU {fmt_pct(h.get("cpuPct"), 0)} · RAM {fmt_pct(h.get("ramPct"), 0)} '
                         f'{_level_glyph(cls, 8) if cls != "crit" else "(VƯỢT NGƯỠNG)"}</div>')
        out.append(f'<div class="heat-cl"><b style="break-after:avoid">{esc(cluster)}</b>' + (f' <span class="small-note">{esc(vc)}</span>' if vc else "")
                   + f'<div style="font-size:0;margin-top:2px">{"".join(cells)}</div></div>')      # inline-block cells: a flex grid does not break across pages
    legend = " &nbsp; ".join(f'{_level_glyph(c)} {esc(LEVEL_TEXT[c])}' for c in ("ok", "warn", "bad", "crit"))
    return f'{"".join(out)}<div class="small-note">{legend}</div>'


def _stat_tiles_html(stats: List[Dict[str, Any]], limit: int = 5) -> str:
    tiles = ""
    for t in stats[:limit]:
        cls = t.get("cls") or "na"
        tfg, _ = STATUS_COLOR.get(cls, STATUS_COLOR["na"])
        tiles += (f'<div class="stat-tile"><div class="stat-label">{esc(t["label"])}</div>'
                  f'<div class="stat-value" style="color:{COLORS[tfg] if cls != "na" else COLORS["ink"]};">{esc(t["value"])}</div>'
                  f'<div class="stat-sub">{esc(t.get("sub") or "")}</div></div>')
    return tiles


# Small single-colour line icons for the Executive stat tiles (lucide, ISC licence; same stroke style as _STATUS_GLYPH).
_STAT_ICONS = {
    "server": '<rect width="20" height="8" x="2" y="2" rx="2"/><rect width="20" height="8" x="2" y="14" rx="2"/><path d="M6 6h.01M6 18h.01"/>',
    "gauge": '<path d="m12 14 4-4"/><path d="M3.34 19a10 10 0 1 1 17.32 0"/>',
    "shield": '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="m9 12 2 2 4-4"/>',
    "recycle": '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/>',
}


def _exec_tiles_html(stats: List[Dict[str, Any]]) -> str:
    """The four number tiles of the Executive report (order of `_management_brief` stats), each with a small icon."""
    tiles = ""
    for t, ico in zip(stats, ("server", "gauge", "shield", "recycle")):
        cls = t.get("cls") or "na"
        col = COLORS[STATUS_COLOR.get(cls, STATUS_COLOR["na"])[0]] if cls != "na" else COLORS["ink"]
        svg = (f'<svg class="stat-ico" width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="{COLORS["primary"]}" stroke-width="2.2" '
               f'stroke-linecap="round" stroke-linejoin="round">{_STAT_ICONS[ico]}</svg>')
        tiles += (f'<div class="stat-tile"><div class="stat-label">{svg}{esc(t["label"])}</div>'
                  f'<div class="stat-value" style="color:{col};">{esc(t["value"])}</div><div class="stat-sub">{esc(t.get("sub") or "")}</div></div>')
    return f'<div class="stat-row">{tiles}</div>'


def svg_as_is_to_be(visual: Optional[Dict[str, Any]], width: int = 260, bar_h: int = 9, better: str = "low",
                    labels: Optional[Any] = None, unit: Optional[str] = None) -> str:
    """Before / after figure of one proposal. `visual` = {"kind": "computed", "rows": [{"label", "now", "after"}]} (% of
    the limit, two bars per row 'Hiện tại' / 'Sau khi thực hiện' on one scale, mark at 100 %) or {"kind": "target",
    "now": n} (count n -> 0, 'Hiện tại' / 'Mục tiêu'). Every bar carries its number; level = glyph + word. Anything else -> ''.
    `better` (or `visual["better"]`) "low" = a share of a limit, lower is better (Capacity); "high" = a share of a goal, higher is
    better (coverage, success rate): bars on a 0-100 scale, level from the shortfall to the goal (under 5 points AN TOÀN, 5-20 THEO DÕI,
    20-50 CẢNH BÁO, more VƯỢT NGƯỠNG), mark at `visual["target"]` (default 100) labelled 'mục tiêu'.
    `labels` (or `visual["labels"]`) = the two bar names, default 'Hiện tại' / 'Sau khi thực hiện' ('Mục tiêu' for kind target).
    `unit` (or `visual["unit"]`) for kind computed: '%' (default, above) or a quantity — 'core', 'host', 'đ' (money text), anything else
    is printed after the number: bars on one scale up to the larger value, no 100 % mark, no level (a quantity has no threshold): the two
    bars take the series colours and carry the number only; the left margin widens to the longer bar name.
    Optional, default unchanged: a row's `nowCls` / `afterCls` fix the level of its bars (callers with their own thresholds), `afterLabel`
    renames its second bar, `visual["mark"]` / `["markLabel"]` move the line of a low-is-better figure (default 100, 'giới hạn 100%'),
    `visual["nowCls"]` is the level of the 'Hiện tại' bar of a target figure (default VƯỢT NGƯỠNG)."""
    kind = (visual or {}).get("kind")
    high = (visual or {}).get("better", better) == "high"
    labels = labels or (visual or {}).get("labels")
    unit = unit or (visual or {}).get("unit") or "%"
    qty = False
    if kind == "target" and _finite(visual.get("now")) and visual["now"] > 0:
        rows, names, fmt, limit = [("", visual["now"], 0, visual.get("nowCls"), None, None)], labels or ("Hiện tại", "Mục tiêu"), fmt_int, False
        scale = float(visual["now"])
    elif kind == "computed" and visual.get("rows"):
        rows = [(r.get("label") or "", r["now"], r["after"], r.get("nowCls"), r.get("afterCls"), r.get("afterLabel")) for r in visual["rows"]]
        names = labels or ("Hiện tại", "Sau khi thực hiện")
        if unit == "%":
            fmt, limit = (lambda v: fmt_pct(v, 0)), True
            scale = 100.0 if high else max(120.0, *(max(r[1], r[2]) for r in rows))
        else:
            from .shared.money import money_txt
            fmt = money_txt if unit == "đ" else (lambda v: f"{fmt_int(v)} {unit}")
            limit, qty = False, True
            scale = float(max(max(r[1], r[2]) for r in rows))
            if scale <= 0:
                return ""
    else:
        return ""
    goal = float(visual.get("target") or 100) if high else float(visual.get("mark") or 100)
    pad_l, pad_r = (max(66, int(3.75 * max(len(x) for x in names)) + 8), 58) if qty else (66, 94)
    plot_w = width - pad_l - pad_r
    x_of = lambda v: pad_l + max(0.0, v) / scale * plot_w                     # noqa: E731
    lh = 11 if any(r[0] for r in rows) else 0
    block = lh + 2 * (bar_h + 3) + 6 + (bar_h - 9)
    height = block * len(rows) + (9 if limit else 0)
    p = [f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" {_FONT}>']
    if limit:
        p.append(f'<line x1="{x_of(goal):.1f}" y1="0" x2="{x_of(goal):.1f}" y2="{height - 8}" stroke="{COLORS["ink"]}" stroke-width="1.4"/>'
                 f'<text x="{x_of(goal):.1f}" y="{height - 1}" text-anchor="middle" font-size="6.8" font-weight="700" fill="{COLORS["ink"]}">'
                 f'{"mục tiêu" if high else esc(visual.get("markLabel") or "giới hạn 100%")}</text>')
    for i, (label, now, after, now_cls, after_cls, after_name) in enumerate(rows):
        y0 = i * block
        if label:
            p.append(f'<text x="0" y="{y0 + 8}" font-size="7.6" font-weight="700" fill="{COLORS["ink"]}">{esc(label)}</text>')
        for j, (name, v) in enumerate(zip((names[0], after_name or names[1]), (now, after))):
            y = y0 + lh + j * (bar_h + 3)
            if qty:                                     # a quantity has no level: series colours, the number only
                col, w = COLORS["series1" if j == 0 else "series2"], max(1.5, x_of(v) - pad_l) if v > 0 else 0
                p.append(f'<text x="{pad_l - 5}" y="{y + 7.5}" text-anchor="end" font-size="6.8" fill="{COLORS["muted"]}">{esc(name)}</text>'
                         f'<rect x="{pad_l}" y="{y}" width="{plot_w}" height="{bar_h}" rx="2" fill="{COLORS["surface2"]}"/>'
                         + (f'<rect x="{pad_l}" y="{y}" width="{w:.1f}" height="{bar_h}" rx="2" fill="{col}"/>' if w else "")
                         + f'<text x="{max(x_of(v), pad_l) + 4:.1f}" y="{y + 7.5}" font-size="7.4" font-weight="700" fill="{COLORS["ink"]}">{esc(fmt(v))}</text>')
                continue
            if (now_cls, after_cls)[j]:                 # level fixed by the caller (same thresholds as its tiles)
                cls = (now_cls, after_cls)[j]
            elif not limit:
                cls = "crit" if v else "ok"
            elif high:
                gap = goal - v
                cls = "ok" if gap < 5 else "warn" if gap < 20 else "bad" if gap < 50 else "crit"
            else:
                cls = capacity.get_status_for_pct(v, 80, 100)["cls"]
            col = COLORS[STATUS_COLOR[cls][0]]
            w = max(1.5, x_of(v) - pad_l) if v > 0 else 0
            fg = COLORS["ink"] if cls == "warn" else col
            p.append(f'<text x="{pad_l - 5}" y="{y + 7.5}" text-anchor="end" font-size="6.8" fill="{COLORS["muted"]}">{esc(name)}</text>'
                     f'<rect x="{pad_l}" y="{y}" width="{plot_w}" height="{bar_h}" rx="2" fill="{COLORS["surface2"]}"/>'
                     + (f'<rect x="{pad_l}" y="{y}" width="{w:.1f}" height="{bar_h}" rx="2" fill="{col}"/>' if w else "")
                     + f'<g transform="translate({max(x_of(v), pad_l) + 4:.1f},{y - .5:.1f}) scale(.4)" fill="none" stroke="{fg}" stroke-width="2.6" '
                       f'stroke-linecap="round" stroke-linejoin="round">{_STATUS_GLYPH[cls]}</g>'
                       f'<text x="{max(x_of(v), pad_l) + 16:.1f}" y="{y + 7.5}" font-size="7.4" font-weight="700" fill="{COLORS["ink"]}">{esc(fmt(v))} '
                       f'<tspan font-size="6.2" font-weight="600">{esc(LEVEL_TEXT[cls])}</tspan></text>')
    p.append('</svg>')
    return "".join(p)


def proposal_card_html(r: Dict[str, Any], extra_mm: float = 0.0, bar_h: int = 9, labels: Optional[Dict[str, Optional[str]]] = None) -> str:
    """One proposal as a full-width card: text on the left (~60 %), before / after figure on the right (~40 %, `r["visual"]`, see
    `svg_as_is_to_be`; without a figure the text takes the whole width). Keys: priority, title, meaning, impact, action, timeframe,
    needsDecision (information cards: label 'Để theo dõi', no opinion box). `labels` (or `r["labels"]`) renames the text lines
    (keys meaning / impact / action / timeframe; None drops the line). The card is `extra_mm` taller than its content (content centred) so the page can share out the room it has left."""
    sign = '<div class="dc-sign"><span>Ý kiến</span><span class="box"></span></div>' if r["needsDecision"] else ""
    prio = esc(PRIORITY_LABEL_VI.get(r["priority"], "")) if r["needsDecision"] else "Để theo dõi"
    visual = r.get("visual")
    fig = svg_as_is_to_be(visual, bar_h=bar_h)
    side = f'<div class="dc-fig">{fig}<div class="small-note">{esc(visual.get("caption") or "")}</div></div>' if fig else ""
    style = f' style="{_pad(extra_mm)}"' if extra_mm else ""
    lab = {"meaning": "Tình hình", "impact": "Ảnh hưởng nếu chưa xử lý", "action": "Đề xuất thực hiện", "timeframe": "Thời hạn",
           **(labels or r.get("labels") or {})}
    lines = "".join(f'<div class="dc-line"><b>{esc(lab[k])}:</b>{esc(r.get(k) or "")}</div>' for k in lab if lab[k] is not None)
    return (f'<div class="dc-card prio-{esc(r["priority"])}"{style}><div class="dc-row"><div class="dc-main">'
            f'<div class="dc-title">{esc(r["title"])} <span class="priority-pill priority-{esc(r["priority"] if r["needsDecision"] else "info")}">{prio}</span></div>'
            f'{lines}{sign}</div>{side}</div></div>')


def _exec_decision_cards_html(recs: List[Dict[str, Any]], limit: int = 4, extra_mm: float = 0.0, bar_h: int = 9) -> str:
    """The proposal cards of the Executive report (at most `limit`, the rest is counted)."""
    if not recs:
        return '<div class="small-note">Kỳ này không có đề xuất cần cho ý kiến.</div>'
    more = len(recs) - limit
    note = f'<div class="small-note">Còn {more} đề xuất ở Báo cáo Kỹ thuật.</div>' if more > 0 else ""
    return f'<div class="dc-grid">{"".join(proposal_card_html(r, extra_mm, bar_h) for r in recs[:limit])}</div>{note}'


def _exec_trend_html(history: Optional[Dict[str, Any]], chart_h: int = 100) -> str:
    """'12 tháng qua' (or '{n} ngày qua' when the data spans < 300 days): two short line charts; hidden without history."""
    if not history or not history.get("available"):
        return ""
    s = history["overall"]["summary"]
    cpu_dates, cpu_series = _history_series(history, "cpuPct")
    ram_dates, ram_series = _history_series(history, "ramPct")
    try:
        days = (dt.date.fromisoformat(s["lastDate"][:10]) - dt.date.fromisoformat(s["firstDate"][:10])).days
    except (KeyError, TypeError, ValueError):
        days = int(history.get("pointCount") or 0)
    title = "12 tháng qua" if days >= 300 else f"{fmt_int(days)} ngày qua"
    sub = (f"{_fmt_short_date(s.get('firstDate'))} → {_fmt_short_date(s.get('lastDate'))} · {fmt_int(history.get('pointCount'))} ngày dữ liệu · "
           f"100% = giới hạn cho phép.")
    chart = lambda d, srs: svg_line_chart(d, srs, width=320, height=chart_h, threshold_label="Giới hạn")      # noqa: E731
    return (f'<div class="section"><div class="section-title">{esc(title)}</div>'
            f'<div class="section-sub">{esc(sub)}</div>'
            '<div class="chart-row" style="gap:8px;">'
            f'<div class="chart-card soft" style="padding:4px 6px;"><div class="chart-card-title">CPU đã dùng (% giới hạn)</div>{chart(cpu_dates, cpu_series)}</div>'
            f'<div class="chart-card soft" style="padding:4px 6px;"><div class="chart-card-title">RAM đã dùng (% giới hạn)</div>{chart(ram_dates, ram_series)}</div>'
            f'</div>{_history_legend_html(history)}</div>')


def _exec_owner_html(findings: List[Dict[str, Any]], limit: int = 5) -> str:
    """'Việc của chủ hệ thống': severity donut + the first `limit` findings (worst level first; within a level hosts / clusters before
    VMs): code · object (+ IP) · cluster · type."""
    if not findings:
        return '<div class="small-note">Không có điểm cần xử lý.</div>'
    sev = _severity_counts(findings)
    colors = {"critical": COLORS["crit"], "warning": COLORS["warn"], "info": COLORS["primary"]}
    ring = svg_donut([{"label": SEVERITY_LABEL_VI[k], "value": sev[k], "color": colors[k]} for k in colors], size=84, hole=0.64,
                     center_label=fmt_int(len(findings)), center_sub="điểm")
    leg = "".join(f'<div><span style="display:inline-block;width:7px;height:7px;border-radius:50%;background:{colors[k]};margin-right:4px"></span>'
                  f'<b>{fmt_int(sev[k])}</b> {esc(SEVERITY_LABEL_VI[k])}</div>' for k in colors)
    chart = f'<div class="xo-row" style="margin-bottom:4px">{ring}<div><div class="dc-title">{fmt_int(len(findings))} điểm cần xử lý</div><div class="xo-legend">{leg}</div></div></div>'
    top = sorted(findings, key=lambda f: ({"critical": 0, "warning": 1, "info": 2}.get(f.get("severity"), 3), str(f.get("type") or "").startswith("vm_"),
                                          str(f.get("cluster") or ""), str(f.get("entity") or "")))[:limit]
    def sub(t) -> str:
        return f'<div class="small-note" style="margin:0">{esc(t)}</div>' if t else ""
    rows = "".join(f'<tr><td class="code-cell">{esc(f.get("code"))}</td>'
                   f'<td style="overflow-wrap:anywhere"><b>{esc(f.get("entity"))}</b>{sub("IP " + f["ip"] if f.get("ip") else "")}</td>'
                   f'<td style="overflow-wrap:anywhere">{esc(f.get("cluster") or "—")}{sub(f.get("vcenterKey"))}</td>'
                   f'<td>{esc(exec_type_label(f))}</td></tr>' for f in top)
    more = len(findings) - len(top)
    note = f'<div class="small-note">Còn {fmt_int(more)} điểm ở Báo cáo Kỹ thuật. Chủ hệ thống xử lý theo mã tra cứu.</div>' if more > 0 else \
           '<div class="small-note">Chủ hệ thống xử lý theo mã tra cứu.</div>'
    return (f'{chart}<table><thead><tr><th style="width:56px">Mã tra cứu</th><th>Đối tượng</th><th>Cluster</th><th>Loại</th></tr></thead>'
            f'<tbody>{rows}</tbody></table>{note}')


def _exec_visual_css() -> str:
    return f"""
.exec-brief .stat-tile {{ background:{COLORS['surface']}; }}
.decision-table td {{ vertical-align:top; }}
.decision-table .rec-num {{ display:inline-block; width:14px; height:14px; line-height:14px; border-radius:50%; background:{COLORS['primary']}; color:#fff; font-size:7.6px; font-weight:700; text-align:center; }}
.decision-table .decision-action {{ color:{COLORS['muted']}; font-size:7.8px; margin-top:1px; line-height:1.4; }}
.decision-table .decision-action b {{ color:{COLORS['ink']}; font-weight:600; }}
.decision-table tr.tone-risk td:first-child {{ border-left:3px solid {COLORS['crit']}; }}
.decision-table tr.tone-opportunity td:first-child {{ border-left:3px solid {COLORS['ok']}; }}
.decision-table tr.tone-neutral td:first-child {{ border-left:3px solid {COLORS['warn']}; }}
.decision-table tr.tone-ok td:first-child {{ border-left:3px solid {COLORS['primary']}; }}
.rec-sum {{ list-style:none; margin:2px 0 6px; padding:0; }}
.rec-sum-item {{ display:flex; align-items:flex-start; gap:6px; padding:2.5px 0; border-bottom:1px dashed {COLORS['border']}; font-size:8.6px; line-height:1.4; }}
.rec-sum-item:last-child {{ border-bottom:none; }}
.rec-sum-item .rec-num {{ flex:0 0 14px; width:14px; height:14px; line-height:14px; border-radius:50%; background:{COLORS['primary']}; color:#fff; font-size:7.6px; font-weight:700; text-align:center; margin-top:1px; }}
.rec-sum-item .priority-pill {{ flex:0 0 96px; text-align:center; margin-top:1px; }}
.rec-sum-text {{ flex:1; color:{COLORS['ink']}; }}
.rec-sum-time {{ color:{COLORS['muted']}; font-size:7.6px; white-space:nowrap; }}
.donut-legend {{ display:block; font-size:8px; color:{COLORS['muted']}; }}
.donut-leg {{ display:block; white-space:nowrap; margin:2px 0; }}
.donut-leg .dot {{ display:inline-block; width:8px; height:8px; border-radius:50%; margin-right:5px; vertical-align:middle; }}
.donut-leg b {{ color:{COLORS['ink']}; font-size:9px; }}
body.exec-compact .chart-card-title {{ font-size:8.2px; }}
"""


def _svg_mm(svg: str) -> float:
    """Height in mm of an inline svg (its `height` attribute is in CSS px)."""
    m = re.search(r'height="([\d.]+)"', svg)
    return float(m.group(1)) * 25.4 / 96 if m else 0.0


# Heights (mm) the layout plans with. Cards, cluster rows and charts then stretch into what is left (see `.sheet`), so a wrong
# estimate costs some white space, never a page; `tests/test_capacity_report.py` measures every page of the matrix.
_HEAD_MM = 56.0         # cover + summary + four tiles + storage line
_SEC_MM = 12.0          # section title + sub line + gap
_CARD_MM = 46.0         # a proposal card when there is none to measure
_BLOCK_MM, _BLOCK_MAX_MM = 24.0, 50.0       # a cluster block at its natural height / the tallest a row of blocks gets
_ALL_MM = 62.0                              # 'Nếu duyệt tất cả đề xuất'
_CARD_GROW_MM = 70.0                        # most a card grows beyond its natural height
_SAFE_MM = 5.0                              # slack so an under-estimate never opens a 4th page
_AI_BASE_MM, _AI_LINE_MM, _AI_CHARS = 19.0, 3.4, 150       # measured: 29 mm for 3 one-line items, 50 mm for 9


def _card_mm(r: Dict[str, Any]) -> float:
    """Estimated natural height (mm) of a proposal card: wrapped text lines (~80 characters per line beside a figure, ~140 without)
    or the figure, whichever is taller, plus padding and the opinion box."""
    fig = svg_as_is_to_be(r.get("visual"))
    cpl = 80 if fig else 140
    lines = -(-len(r["title"]) // (cpl - 15)) + sum(-(-(len(lbl) + len(r[k])) // cpl) for lbl, k in
                                                      (("Tình hình:", "meaning"), ("Ảnh hưởng nếu chưa xử lý:", "impact"),
                                                       ("Đề xuất thực hiện:", "action"), ("Thời hạn:", "timeframe")))
    text = lines * 3.3 + (6.5 if r["needsDecision"] else 0)
    return max(text, _svg_mm(fig) + 5 if fig else 0) + 3


def _ai_box_mm(box: Optional[str]) -> float:
    """Estimated height of the optional 'Tổng kết (AI soạn)' box (box_html): header + headline, then one line per ~150 characters of every
    list item; the one-line 'AI không chạy' note is small."""
    if not box:
        return 0.0
    if "exec-brief" not in box:
        return 9.0
    items = re.findall(r"<li>(.*?)</li>", box, flags=re.S)
    return _AI_BASE_MM + _AI_LINE_MM * sum(-(-len(re.sub(r"<[^>]+>", "", i)) // _AI_CHARS) or 1 for i in items)


def _tile(title: str, body: str, extra_mm: float = 0.0, sub: str = "", note: str = "") -> str:
    """A titled, bordered panel of the Executive report; `extra_mm` of height is added around the body (centred)."""
    sub = f'<div class="section-sub">{esc(sub)}</div>' if sub else ""
    return (f'<div class="section"><div class="section-title">{esc(title)}</div>{sub}'
            f'<div class="panel" style="{_pad(extra_mm)}">{body}</div>{note}</div>')


def _share(free: float, caps: List[float]) -> List[float]:
    """Split `free` mm equally between items, none beyond its cap; whatever the caps cannot take stays unused."""
    out, live = [0.0] * len(caps), [i for i, c in enumerate(caps) if c > 0]
    while free > 0.1 and live:
        each = free / len(live)
        for i in list(live):
            add = min(each, caps[i] - out[i])
            out[i] += add
            free -= add
            if caps[i] - out[i] < 0.01:
                live.remove(i)
    return out


ZOOM_MAX = 1.6          # largest scale-up of a figure (its drawing width shrinks to 640 / zoom, so text and bars grow with it)


def _scaled(draw, extra_mm: float, zmax: float = ZOOM_MAX) -> Tuple[str, float]:
    """`draw(width)` -> svg of a 640 px figure. Scales it up (up to `zmax`) to take `extra_mm` of height and returns (html, extra_mm
    still to give as padding). Drawing it narrower and showing it 640 px wide enlarges text, bars and rows together."""
    nat = _svg_mm(draw(640))
    z = max(1.0, min(zmax, (nat + extra_mm) / nat)) if nat > 0 else 1.0
    w = int(640 / z)
    svg = draw(w)
    if z > 1.001 and svg.startswith("<svg "):                  # explicit height: `height:auto` mis-sizes an inline svg in WeasyPrint
        svg = svg.replace("<svg ", f'<svg style="display:block;width:640px;height:{_svg_mm(svg) * 96 / 25.4 * 640 / w:.1f}px" ', 1)
    return svg, extra_mm - nat * (z - 1)


def _all_tile(approve: Optional[Dict[str, Any]], extra_mm: float = 0.0) -> str:
    """'Nếu duyệt tất cả đề xuất': one large before / after figure of the whole fleet (see `_approve_all`)."""
    ok_now, ok_after, n = approve["haOk"]
    ha = f" Cluster đạt dự phòng khi mất một host: {fmt_int(ok_now)}/{fmt_int(n)} → {fmt_int(ok_after)}/{fmt_int(n)}." if n else ""
    fig, left = _scaled(lambda w: svg_as_is_to_be(approve["visual"], width=w, bar_h=11), extra_mm, 1.3)
    return _tile("Nếu duyệt tất cả đề xuất", fig, left, approve["summary"] + ha,
                 f'<div class="small-note">{esc(approve["visual"]["caption"])} % là phần giới hạn cho phép đã dùng.</div>')


def _ha_tile(rows: List[Dict[str, Any]], extra_mm: float = 0.0, limit: int = 8) -> str:
    """'Dự phòng khi mất một host' (`rows` = eligible N+1 rows with the current load, worst first; at most `limit`)."""
    more = f'<div class="small-note">Còn {fmt_int(len(rows) - limit)} cluster ở Báo cáo Kỹ thuật.</div>' if len(rows) > limit else ""
    fig, left = _scaled(lambda w: svg_ha_before_after(rows[:limit], width=w), extra_mm, 1.3)
    return _tile("Dự phòng khi mất một host", fig, left,
                 "Thanh nhạt: hiện tại. Thanh đậm: sau khi mất máy chủ lớn nhất của cluster. Vạch: giới hạn 100%.", more)


def _cluster_table_tile(cluster_rows: List[Dict[str, Any]], ha_rows: List[Dict[str, Any]], limit: int, row_mm: float) -> str:
    """'Theo cluster' (no 12-month history to show): cluster · hosts / VMs · CPU % · RAM % · after losing a host · level; at most `limit` rows,
    each `row_mm` tall."""
    ha = {(r.get("vcenterKey") or "", r.get("cluster")): r for r in ha_rows if r.get("eligible")}
    rows = sorted(cluster_rows, key=lambda c: (LEVEL_RANK.get(c["overall"]["cls"], 3), -_worst_pct(c["model"]), c["label"]))
    td = f' style="padding-top:{row_mm / 2:.1f}mm;padding-bottom:{row_mm / 2:.1f}mm"'
    body = ""
    for c in rows[:limit]:
        m, r = c["model"], ha.get((c.get("vcenterKey") or "", c["name"]))
        cells = (f'<b>{esc(c["label"])}</b>', f'{fmt_int(c["hosts"])} / {fmt_int(c["vms"])}', fmt_pct(m["cpuPct"], 0), fmt_pct(m["ramPct"], 0),
                 fmt_pct(_worst_pct(r, "PctAfter"), 0) if r else "—", status_pill(c["overall"]))
        body += "<tr>" + "".join(f'<td{td}{"" if i in (0, 5) else " class=n"}>{x}</td>' for i, x in enumerate(cells)) + "</tr>"
    more = f'<div class="small-note">Còn {fmt_int(len(rows) - limit)} cluster ở Báo cáo Kỹ thuật.</div>' if len(rows) > limit else ""
    return (f'<div class="section"><div class="section-title">Theo cluster</div>'
            '<table><thead><tr><th>Cluster</th><th>Máy chủ / VM</th><th>CPU % giới hạn</th><th>RAM % giới hạn</th><th>Sau khi mất 1 host</th><th>Mức</th></tr></thead>'
            f'<tbody>{body}</tbody></table>{more}</div>')


def render_executive_html(hosts: List[Dict[str, Any]], vms: List[Dict[str, Any]], policy: capacity.Policy,
                           scope_label: str, run_meta: Optional[List[Dict[str, Any]]] = None,
                           include_types: Optional[List[str]] = None, logo_data_url: Optional[str] = None,
                           history: Optional[Dict[str, Any]] = None, vm_changes: Optional[Dict[str, Any]] = None) -> str:
    """Executive report, three full A4 sheets (wording: .vibe/tasks/R-01-copy.md, layout rule: section 9). Page 1 = summary for leadership,
    clusters, when to buy, resource use; page 2 = proposal cards with before / after figures (+ 'Nếu duyệt tất cả', N+1 when cards are few);
    page 3 = 12-month trend (or the cluster table + host map), owner work. Each sheet is planned in mm (estimates above): what the content
    leaves free of the sheet is shared out as extra height of the blocks, cards, panels and chart rows (`_share`), so no page is left
    mostly empty. `vm_changes` is only used by the Technical report."""
    model = capacity.build_capacity_model(hosts, vms, policy)
    cluster_rows = capacity.build_cluster_rows(hosts, vms, policy)
    type_filter = set(include_types) if include_types is not None else None
    findings = [f for f in capacity.build_compliance_findings(hosts, vms, policy) if type_filter is None or f.get("type") in type_filter]
    generated_at = _now_str()
    include_storage = bool(getattr(policy, "include_storage", False))
    headroom = capacity.estimate_capacity_headroom(model, vms, policy)
    growth = capacity.estimate_growth_scenarios(model)
    ha_rows = capacity.evaluate_ha_headroom(hosts, vms, policy)
    brief = _management_brief(model, cluster_rows, findings, policy, vms, headroom, growth, ha_rows, hosts)
    reclaim = _reclaimable_from_findings(findings, vms)

    from .documents.service import frame        # not at the top: a PDF worker process imports this module and must stay free of the database
    doc = frame("capacity")
    storage_line = (f"Storage đã dùng {fmt_pct(model.get('storagePct'), 0)} dung lượng cấp." if include_storage
                    else "Storage quản lý riêng ở tầng SAN, không tính trong báo cáo này.")
    ai_mm = _ai_box_mm(AI_BOX.get())
    picked = pick_cluster_blocks(cluster_rows, ha_rows, cap=6 if ai_mm else 9)
    if brief["recommendations"]:
        decision_line = f'<div class="exec-brief-decision">{esc(brief["decision_line"])}</div>'
    else:
        decision_line = ""
    off = reclaim["off"]
    off_line = (f'<div class="small-note">Thêm {fmt_int(off["count"])} VM đã tắt chiếm {fmt_int(off["diskGB"])} GB ổ đĩa, license và backup — trả lại khi xoá.</div>'
                if off["count"] else "")
    usable = SHEET_MM - _SAFE_MM

    # --- page 1: header, cluster blocks, timeline, resource use (page 3 when it does not fit) ---
    timeline = svg_capacity_timeline(growth, brief["binding"], _quarter_label(0))
    usage = svg_usage_stack(model, reclaim["on"], policy)
    n_rows = 0 if picked["compact"] else -(-(len(picked["blocks"]) + len(picked["rest"])) // CB_PER_ROW)
    blocks_mm = _SEC_MM + (len(picked["blocks"]) * 6.0 if picked["compact"] else n_rows * (_BLOCK_MM + 2.0)) + (4 if picked["more"] > 0 else 0)
    time_mm = _SEC_MM + _svg_mm(timeline) + 8 + 3
    usage_mm = _SEC_MM + _svg_mm(usage) + 14 + 3
    free1 = usable - _HEAD_MM - ai_mm - blocks_mm - time_mm
    usage_on_p1 = free1 >= usage_mm
    if usage_on_p1:
        free1 -= usage_mm
    caps = ([] if picked["compact"] else [_BLOCK_MAX_MM - _BLOCK_MM] * n_rows) + [60.0, 60.0 if usage_on_p1 else 0]
    sh = _share(free1, caps)
    block_x = sh[0] if n_rows else 0.0
    tl_fig, tl_left = _scaled(lambda w: svg_capacity_timeline(growth, brief["binding"], _quarter_label(0), width=w), sh[-2], 1.5)
    time_html = _tile("Khi nào cần mua thêm", tl_fig, tl_left, "Giả định nhu cầu tăng đều mỗi quý — để lập ngân sách, không phải dự báo từ lịch sử.",
                      '<div class="small-note">Hạn đặt hàng: mua và lắp đặt mất khoảng 3 tháng. Vạch mốc tính theo mức tăng vừa (10%/quý).</div>')
    use_fig, use_left = _scaled(lambda w: svg_usage_stack(model, reclaim["on"], policy, width=w), sh[-1] if usage_on_p1 else 0.0, 1.12)
    usage_html = _tile("Tài nguyên đang được dùng thế nào", use_fig + '<div class="small-note">Phần tô sọc là VM đang bật nhưng không hoạt động, nằm trong phần đang dùng.</div>' + off_line,
                       use_left)

    # --- page 2: cards at their natural height, then 'Nếu duyệt tất cả' / N+1 while they fit, the rest shared out ---
    recs = brief["recommendations"][:4]
    nat = [_card_mm(r) + 1.6 for r in recs] or [_CARD_MM]
    left = usable - _SEC_MM - sum(nat)
    tiles2: List[Tuple[str, float]] = []                    # (kind, natural mm)
    if brief["approveAll"] and brief["approveAll"].get("visual") and left >= _ALL_MM:
        tiles2.append(("all", _ALL_MM))
        left -= _ALL_MM
    ha_eligible = sorted([r for r in ha_with_now(ha_rows, cluster_rows) if r.get("eligible")], key=lambda r: (bool(r.get("survives")), -_worst_pct(r, "PctAfter")))
    ha_mm = _SEC_MM + 8 + 22 * min(len(ha_eligible), 8) / 3.78 + 6
    if ha_eligible and left >= ha_mm:
        tiles2.append(("ha", ha_mm))
        left -= ha_mm
    sh2 = _share(left, [_CARD_GROW_MM * len(nat)] + [120.0] * len(tiles2))
    card_x = sh2[0] / len(nat)
    fillers = "".join(_all_tile(brief["approveAll"], sh2[1 + i]) if kind == "all" else _ha_tile(ha_eligible, sh2[1 + i]) for i, (kind, _m) in enumerate(tiles2))

    # --- page 3: resource use (if not on page 1), 12-month trend, cluster table (always without history), host map, owner work ---
    hist_on = bool(history and history.get("available"))
    host_rows = capacity.build_host_rows(hosts, vms, policy)
    per_cluster: Dict[Tuple[Any, Any], int] = {}
    for h in host_rows:
        per_cluster[(h.get("cluster"), h.get("vcenterKey"))] = per_cluster.get((h.get("cluster"), h.get("vcenterKey")), 0) + 1
    heat_mm = _SEC_MM + 6 + sum(4.5 + 9.5 * -(-n // 4) for n in per_cluster.values())
    owner_for = lambda n: (_SEC_MM + 12 + 9.5 * n) if findings else _SEC_MM                    # noqa: E731
    trend_mm = _SEC_MM + 26 + 9                                                                       # with a 100 px chart
    usage_p3_mm = _SEC_MM + _svg_mm(usage) + 4
    n_owner = min(len(findings), 10)
    free3 = usable - (0 if usage_on_p1 else usage_p3_mm) - owner_for(n_owner) - (trend_mm if hist_on else 0)
    if hist_on and free3 < 20:                                # little room: owner list at 5 rows
        n_owner = min(len(findings), 5)
        free3 = usable - (0 if usage_on_p1 else usage_p3_mm) - owner_for(n_owner) - trend_mm
    n_tbl = min(len(cluster_rows), int((free3 - _SEC_MM - 12) / 5.2))
    with_tbl = n_tbl >= 1 and (not hist_on or n_tbl >= min(len(cluster_rows), 3))
    n_tbl = max(1, n_tbl) if not hist_on else n_tbl
    tbl_mm = (_SEC_MM + 6 + 5.2 * n_tbl) if with_tbl or not hist_on else 0
    free3 -= tbl_mm
    with_heat = bool(host_rows) and free3 >= heat_mm
    free3 -= heat_mm if with_heat else 0
    sh3 = _share(free3, [52.0 if hist_on else 0.0, 6.0 * (n_tbl + 1) if tbl_mm else 0.0, 90.0 if with_heat else 0.0, 90.0])
    mid = _exec_trend_html(history, int(100 + sh3[0] / 0.2646)) if hist_on else ""
    if tbl_mm:
        mid += _cluster_table_tile(cluster_rows, ha_rows, n_tbl, sh3[1] / (n_tbl + 1))
    if with_heat:
        mid += _tile("Máy chủ theo mức dùng", host_heatmap_html(sorted(host_rows, key=lambda h: (str(h.get("cluster")), str(h.get("host"))))), sh3[2])
    owner_x = sh3[3]

    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{_base_css('Báo cáo Capacity — Điều hành', generated_at, doc)}{_exec_visual_css()}{_exec_compact_css()}</style></head>
<body class="exec-compact">
 <div class="sheet sheet-1">
  {report_head(doc, "Báo cáo Capacity — Điều hành", f"Tóm tắt cho lãnh đạo · {esc(scope_label)} · {esc(generated_at.split(' ')[-1])}", logo_data_url)}

  <div class="exec-brief {brief['health_cls']}">
    <div class="exec-brief-head">{status_pill({"text": brief['health_word'], "cls": brief['health_cls']})}</div>
    <div class="exec-brief-headline">{esc(brief['headline'])}</div>
    {decision_line}
  </div>
  {_exec_tiles_html(brief["stats"])}
  <div class="small-note">{esc(storage_line)}</div>

  <div class="section">
    <div class="section-title">Hạ tầng hôm nay</div>
    <div class="section-sub">Mỗi khối là một cluster. Thanh cho biết CPU và RAM đã dùng bao nhiêu so với giới hạn cho phép.</div>
    {cluster_blocks_html(picked, block_x)}
  </div>

  {time_html}
  {usage_html if usage_on_p1 else ""}
 </div>

 <div class="sheet sheet-2">
    <div class="section" style="margin-top:0">
      <div class="section-title">Cần anh/chị quyết</div>
      {_exec_decision_cards_html(brief["recommendations"], extra_mm=card_x)}
    </div>
    {fillers}
 </div>

 <div class="sheet sheet-3">
    {"" if usage_on_p1 else usage_html}
    {mid}
    {_tile("Việc của chủ hệ thống", _exec_owner_html(findings, n_owner), owner_x)}
 </div>
</body></html>"""


# ---------------------------------------------------------------------------
# Technical detail report
# ---------------------------------------------------------------------------
# Technical report (wording: .vibe/tasks/R-01-copy.md section 7 / 8): summary → how to read → per cluster → N+1 → host heat map →
# actions → 12 months + runway → appendices A host, B findings (vượt ngưỡng + theo dõi, ≤ 200), C VM changes.
FINDINGS_MAX = 200     # rows of technical appendix B
_ACTION_DEADLINE = {"cao": "Quý này", "tb": "1–2 quý tới", "thap": "Quý sau"}


def _technical_css() -> str:
    return f"""
.read-box {{ background:{COLORS['surface']}; border:1px solid {COLORS['border']}; border-radius:6px; padding:6px 10px; font-size:8.4px; }}
.read-box div {{ margin:1.5px 0; }}
.tc-grid {{ font-size:0; }}      /* inline-block cards: a flex grid does not break across pages in WeasyPrint */
.tc-card {{ display:inline-block; vertical-align:top; width:32.4%; margin:0 .6% 5px 0; border:1px solid {COLORS['border']}; border-radius:4px; background:#fff; padding:4px 6px; font-size:8px; line-height:1.4; break-inside:avoid; overflow-wrap:anywhere; }}
.tc-card .num {{ white-space:nowrap; }}
.tc-card.fail {{ border-left:3px solid {COLORS['crit']}; }}
.heat-cl {{ margin-bottom:5px; }}
.heat-cl > div > div {{ break-inside:avoid; }}
.app-table {{ table-layout:fixed; font-size:7.5px; }}
.app-table th {{ font-size:7px; padding:3px 3px; }}
.app-table td {{ padding:2.5px 3px; overflow-wrap:anywhere; word-break:normal; vertical-align:top; }}
.app-table td.n {{ white-space:nowrap; overflow-wrap:normal; }}
.app-table .pill {{ font-size:6.6px; padding:1px 3px; white-space:normal; }}
.app-table .small-note {{ font-size:6.8px; margin-top:0; }}
.act-table td {{ vertical-align:top; }}
"""


def _read_box_html(policy: capacity.Policy) -> str:
    cpu_max, ram_max = vn_num(policy.cpu_overcommit_max, 1), vn_num(policy.ram_overcommit_max, 1)
    lines = [f"Overcommit = vCPU (hoặc RAM VM) chia cho năng lực vật lý. Giới hạn: CPU {cpu_max}x, RAM {ram_max}x.",
             "% ngưỡng = overcommit / giới hạn. Từ 80% là THEO DÕI, từ 100% là VƯỢT NGƯỠNG.",
             "N+1 = bỏ host lớn nhất của cluster, tính lại % ngưỡng.",
             f"VM idle = CPU trung bình dưới mức đặt trong {fmt_int(policy.idle_days)} ngày.",
             "Mã đối soát = mã FNV-1a, giống ở web và Excel."]
    return '<div class="read-box">' + "".join(f"<div>{esc(t)}</div>" for t in lines) + "</div>"


def _tech_cluster_blocks_html(cluster_rows: List[Dict[str, Any]], ha_rows: List[Dict[str, Any]], include_storage: bool) -> str:
    """One block per cluster (never capped): hosts · VMs, CPU / RAM overcommit and % of limit, the N+1 result, level pill."""
    if not cluster_rows:
        return '<div class="small-note">Không có cluster nào trong phạm vi.</div>'
    ha = {(r.get("vcenterKey") or "", r.get("cluster")): r for r in ha_rows}
    out = []
    for c in sorted(cluster_rows, key=lambda c: (LEVEL_RANK.get(c["overall"]["cls"], 3), -max(_pct_key(c["model"]["cpuPct"]), _pct_key(c["model"]["ramPct"])), c["label"])):
        m, r = c["model"], ha.get((c.get("vcenterKey") or "", c["name"]), {})
        fail = bool(r.get("eligible") and not r.get("survives"))
        loss = (f'Mất host lớn nhất: CPU {fmt_pct(r.get("cpuPctAfter"), 0)} · RAM {fmt_pct(r.get("ramPctAfter"), 0)}' if r.get("eligible")
                else "Mất host lớn nhất: không kiểm tra (dưới 2 host)")
        storage = f'<div class="num">Storage {fmt_pct(m.get("storagePct"), 0)}</div>' if include_storage else ""
        out.append(f'<div class="tc-card{" fail" if fail else ""}"><div><b>{esc(c["label"])}</b></div>'
                   f'<div class="small-note" style="margin:0">{fmt_int(c["hosts"])} host · {fmt_int(c["vms"])} VM</div>'
                   f'<div class="num">CPU {fmt_num(m["cpuOvercommit"], 2, "x")} · {fmt_pct(m["cpuPct"], 0)}</div>'
                   f'<div class="num">RAM {fmt_num(m["ramOvercommit"], 2, "x")} · {fmt_pct(m["ramPct"], 0)}</div>{storage}'
                   f'<div>{esc(loss)}</div><div>{status_pill(c["overall"])}'
                   + (f' <b style="color:{COLORS["crit"]}">Không đạt N+1</b>' if fail else "") + '</div></div>')
    return f'<div class="tc-grid">{"".join(out)}</div>'


def _tech_actions_html(actions: List[Dict[str, Any]]) -> str:
    if not actions:
        return '<div class="small-note">Không có cluster nào cần mở rộng.</div>'
    prio_label = {"cao": "Cao", "tb": "Trung bình", "thap": "Thấp"}
    rows = []
    for a in actions:
        need = ([f"Thêm {a['haK']} host dự phòng" if a.get("haK") else "Cần thiết kế lại cluster (thêm hơn 10 host không đủ)" if "haK" in a
                 else "Thêm host dự phòng"] if a["haFail"] else [])
        if a["extraPhysCores"] > 0.05:
            need.append(f"+{vn_num(a['extraPhysCores'], 1)} core vật lý (CPU)")
        if a["extraRamGB"] > 0.5:
            need.append(f"+{fmt_int(a['extraRamGB'])} GB RAM")
        rows.append(f'<tr><td style="overflow-wrap:anywhere"><b>{esc(a["cluster"])}</b></td>'
                    f'<td>CPU {fmt_pct(a["cpuPct"], 0)} · RAM {fmt_pct(a["ramPct"], 0)} ngưỡng '
                    f'<span class="priority-pill priority-{a["priority"]}">{prio_label[a["priority"]]}</span>'
                    + ('<div>Không đáp ứng dự phòng khi mất một host</div>' if a["haFail"] else '') + '</td>'
                    f'<td>{esc("; ".join(need) if need else "Chưa vượt ngưỡng. Theo dõi thêm.")}</td>'
                    f'<td>Đội hạ tầng</td><td>{esc("Trong 1 quý" if a["haFail"] else _ACTION_DEADLINE[a["priority"]])}</td></tr>')
    return ('<table class="act-table"><thead><tr><th>Cluster</th><th>Vấn đề</th><th>Đề xuất</th><th>Người làm</th><th>Hạn</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>')


def _app_table(widths: List[int], heads: List[str], rows: List[str], empty: str) -> str:
    th = "".join(f'<th style="width:{w}%">{h}</th>' for w, h in zip(widths, heads))
    body = "".join(rows) or f'<tr><td colspan="{len(heads)}" class="small-note">{esc(empty)}</td></tr>'
    return f'<table class="app-table"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>'


def _tech_appendix_html(host_rows: List[Dict[str, Any]], findings: List[Dict[str, Any]]) -> str:
    """Appendix A (every host) and B (findings: vượt ngưỡng + theo dõi only, at most FINDINGS_MAX rows, VM rows carry the IP);
    the VM list itself is left to Excel / CSV. Fixed narrow columns, headers repeat on each page."""
    hosts = [f'<tr><td>{esc(h.get("cluster"))}</td><td><b>{esc(h.get("host"))}</b></td>'
             f'<td class="n">{fmt_int(h.get("cores"))}</td><td class="n">{fmt_int(h.get("ramGB"))}</td><td class="n">{fmt_int(h.get("vcpuUsed"))}</td>'
             f'<td class="n">{bar_cell(h.get("cpuPct"), h["cpuStatus"]["cls"], width_px=44, height_px=8)}</td>'
             f'<td class="n">{fmt_num(h.get("ramUsedGB"), 1)}</td><td class="n">{bar_cell(h.get("ramPct"), h["ramStatus"]["cls"], width_px=44, height_px=8)}</td>'
             f'<td class="n">{fmt_int(h.get("vmCount"))}</td><td>{status_pill(h["overall"])}</td></tr>' for h in host_rows]
    shown = [f for f in findings if f.get("severity") in ("critical", "warning")]
    rest = len(shown) - FINDINGS_MAX
    shown = shown[:FINDINGS_MAX]
    f_rows = [f'<tr><td class="code-cell n">{esc(f.get("code"))}</td>'
              f'<td>{status_pill({"text": "Cảnh báo", "cls": "bad"} if f.get("level") == "bad" else {"text": SEVERITY_LABEL_VI.get(f.get("severity"), ""), "cls": SEVERITY_COLOR.get(f.get("severity"), ("na", "na_bg"))[0]})}</td>'
              f'<td>{esc(f.get("typeLabel"))}</td>'
              f'<td><b>{esc(f.get("entity"))}</b>' + (f'<div class="small-note">{esc(f.get("vcenterKey"))}</div>' if f.get("vcenterKey") else "") + '</td>'
              f'<td class="n">{esc(f.get("ip") or ("—" if str(f.get("type") or "").startswith("vm_") else ""))}</td>'
              f'<td>{esc(f.get("cluster") or "—")}</td><td>{esc(f.get("metric"))}</td><td>{esc(f.get("recommendation"))}</td></tr>'
              for f in shown]
    sec = lambda title, body: (f'<div class="section">'    # noqa: E731
                                            f'<div class="section-title">{title}</div>{body}</div>')
    return (sec(f"Phụ lục A — Host ({fmt_int(len(host_rows))})",
                _app_table([11, 24, 5, 6, 6, 11, 7, 11, 5, 14],
                           ["Cluster", "Host", "Core", "RAM GB", "vCPU dùng", "% CPU", "RAM dùng GB", "% RAM", "VM", "Mức"], hosts,
                           "Không có host nào trong phạm vi."))
            + sec(f"Phụ lục B — Findings ({fmt_int(len(shown) + max(rest, 0))})",
                  '<div class="small-note" style="margin:0 0 4px">Chỉ mức vượt ngưỡng và theo dõi, nghiêm trọng trước. Mã đối soát giống ở web và Excel. '
                  'Danh sách đầy đủ VM kèm IP: tải Excel "Bảng đang xem" hoặc CSV ở Trung tâm báo cáo.</div>'
                  + _app_table([9, 10, 12, 17, 9, 11, 9, 23], ["Mã", "Mức độ", "Loại", "Đối tượng", "IP (VM)", "Cluster", "Chỉ số", "Khuyến nghị"],
                               f_rows, "Không có phát hiện nào.")
                  + (f'<div class="small-note">Còn {fmt_int(rest)} điểm — xem Excel / web.</div>' if rest > 0 else "")))


def render_technical_html(hosts: List[Dict[str, Any]], vms: List[Dict[str, Any]], policy: capacity.Policy,
                           scope_label: str, run_meta: Optional[List[Dict[str, Any]]] = None,
                           include_types: Optional[List[str]] = None, logo_data_url: Optional[str] = None,
                           history: Optional[Dict[str, Any]] = None, vm_changes: Optional[Dict[str, Any]] = None) -> str:
    model = capacity.build_capacity_model(hosts, vms, policy)
    cluster_rows = capacity.build_cluster_rows(hosts, vms, policy)
    host_rows = sorted(capacity.build_host_rows(hosts, vms, policy),
                       key=lambda h: (-max(_pct_key(h["cpuPct"]), _pct_key(h["ramPct"])), str(h.get("cluster")), str(h.get("host"))))
    include_storage = bool(getattr(policy, "include_storage", False))
    ds_rows = capacity.build_datastore_rows(vms) if include_storage else []
    type_filter = set(include_types) if include_types is not None else None
    findings = sorted(
        [f for f in capacity.build_compliance_findings(hosts, vms, policy) if type_filter is None or f.get("type") in type_filter],
        key=lambda f: ({"critical": 0, "warning": 1, "info": 2}.get(f.get("severity"), 3), str(f.get("cluster") or ""), str(f.get("entity") or "")))
    generated_at = _now_str()
    headroom = capacity.estimate_capacity_headroom(model, vms, policy)
    growth = capacity.estimate_growth_scenarios(model)
    ha_rows = capacity.evaluate_ha_headroom(hosts, vms, policy)
    brief = _management_brief(model, cluster_rows, findings, policy, vms, headroom, growth, ha_rows, hosts)
    from .documents.service import frame        # not at the top: a PDF worker process imports this module and must stay free of the database
    doc = frame("capacity")
    storage_note = (f"Storage đã dùng {fmt_pct(model.get('storagePct'), 0)} dung lượng cấp." if include_storage
                    else "Storage quản lý riêng ở tầng SAN, không tính trong báo cáo này.")
    skipped = [r["label"] for r in ha_rows if not r.get("eligible")]
    skipped_note = (f'<div class="small-note">Không kiểm tra (dưới 2 host): {esc(", ".join(skipped))}.</div>' if skipped and len(skipped) < len(ha_rows) else "")
    trend_html = _history_section_html(history, vm_changes, capacity.n1_lost(ha_rows)) if history and history.get("available") else ""
    ds_html = "".join(f'<tr><td><b>{esc(d["name"])}</b></td><td>{fmt_num(d["provGB"], 1)}</td><td>{fmt_num(d["usedGB"], 1)}</td>'
                      f'<td>{bar_cell(d["pct"], d["status"]["cls"])}</td><td>{fmt_int(d["vmCount"])}</td><td>{status_pill(d["status"])}</td></tr>'
                      for d in ds_rows) or '<tr><td colspan="6" class="small-note">Không có dữ liệu datastore.</td></tr>'
    datastore_html = f"""
  <div class="section">
    <div class="section-title">Datastore theo % sử dụng</div>
    <div class="chart-card">{svg_ranked_bar_chart([{"name": d["name"], "pct": d["pct"], "cls": d["status"]["cls"]} for d in ds_rows],
                                                  width=680, height=None, max_scale=100.0, name_max_len=20, top_n=10)}</div>
    <table style="margin-top:6px"><thead><tr><th>Datastore</th><th>Provisioned GB</th><th>Used GB</th><th>% Storage</th><th>VM</th><th>Mức</th></tr></thead>
      <tbody>{ds_html}</tbody></table>
  </div>""" if include_storage else ""
    decision = f'<div class="exec-brief-decision">{esc(brief["decision_line"])}</div>'
    growth_note = "100% CPU/RAM, 90% Storage" if include_storage else "100% CPU/RAM"

    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{_base_css('Báo cáo Capacity — Kỹ thuật', generated_at, doc)}{_exec_visual_css()}{_technical_css()}</style></head>
<body>
  {report_head(doc, "Báo cáo Capacity — Kỹ thuật", f"Chi tiết kỹ thuật · {esc(scope_label)} · {esc(generated_at.split(' ')[-1])}", logo_data_url)}
  <div class="exec-brief {brief['health_cls']}">
    <div class="exec-brief-head">{status_pill({"text": brief['health_word'], "cls": brief['health_cls']})}</div>
    <div class="exec-brief-headline">{esc(brief['headline'])}</div>
    {decision}
  </div>
  {_exec_tiles_html(brief["stats"])}
  <div class="small-note">{esc(storage_note)}</div>

  <div class="section">
    <div class="section-title">Đọc báo cáo này</div>
    {_read_box_html(policy)}
  </div>

  <div class="section">
    <div class="section-title">Theo cluster</div>
    {_tech_cluster_blocks_html(cluster_rows, ha_rows, include_storage)}
  </div>

  <div class="section">
    <div class="section-title">Dự phòng khi mất một host (N+1)</div>
    {_ha_chunks_html(ha_with_now(ha_rows, cluster_rows))}
    {skipped_note}
    <div class="small-note">Thanh nhạt: hiện tại. Thanh đậm: sau khi mất host lớn nhất. Vạch: giới hạn 100%.</div>
  </div>

  <div class="section">
    <div class="section-title">Bản đồ nhiệt host</div>
    <div class="heat">{host_heatmap_html(host_rows)}</div>
  </div>

  <div class="section">
    <div class="section-title">Việc cần làm theo cluster</div>
    {_tech_actions_html(_technical_headroom_actions(cluster_rows, policy, ha_rows, hosts, vms))}
  </div>

{trend_html}

  <div class="section">
    <div class="section-title">Khi nào chạm giới hạn</div>
    <table>
      <thead><tr><th>Chỉ số</th><th>Hiện tại</th><th>Tăng 5%/quý</th><th>Tăng 10%/quý</th><th>Tăng 20%/quý</th></tr></thead>
      <tbody>{_growth_scenario_rows_html(growth, include_storage)}</tbody>
    </table>
    <div class="assumption-note">Giả định nhu cầu tăng đều mỗi quý, không phải dự báo từ lịch sử. Số tháng tính tới khi chạm giới hạn ({growth_note}).</div>
  </div>
{datastore_html}
{_tech_appendix_html(host_rows, findings)}
{_vm_changes_appendix_html(vm_changes)}
</body></html>"""


# Optional "Tổng kết (AI soạn)" box set by the endpoint for this request (super app SA4): inserted
# before the first summary / section block of whatever report is being rendered.
AI_BOX: "contextvars.ContextVar[Optional[str]]" = contextvars.ContextVar("ai_box", default=None)


def _inject_ai_box(html_str: str) -> str:
    box = AI_BOX.get()
    if not box:
        return html_str
    AI_BOX.set(None)                    # one-shot: never reused by another PDF of the same request
    for marker in ('<div class="exec-brief', '<div class="section"', "<body>"):
        i = html_str.find(marker)
        if i >= 0:
            if marker == "<body>":
                i += len(marker)
            return html_str[:i] + box + html_str[i:]
    return html_str


class DataOnlyURLFetcher(URLFetcher):
    """WeasyPrint URL fetcher that only serves inline `data:` URLs.

    Reports embed every image (logo, charts) as `data:`; anything else — http(s), file, ftp,
    or a relative path — comes from untrusted content (e.g. an uploaded SVG logo with
    `<image href="http://169.254.169.254/...">`) and would make the server fetch it (SSRF).
    WeasyPrint catches the ValueError and simply skips the resource."""

    def fetch(self, url, headers=None):
        scheme = url.split(":", 1)[0].strip().lower() if ":" in url else ""
        if scheme != "data":
            raise ValueError("Blocked non-data URL in PDF render")
        return super().fetch(url, headers)


def safe_url_fetcher() -> DataOnlyURLFetcher:
    """New fetcher per render (URLFetcher keeps per-request state). Use for every HTML(string=...)."""
    return DataOnlyURLFetcher(allowed_protocols={"data"}, allow_redirects=False)


def _render_pdf(html_str: str) -> bytes:
    """Runs in a PDF worker process (or inline when pdf_workers = 0)."""
    return HTML(string=html_str, url_fetcher=safe_url_fetcher()).write_pdf()


def html_to_pdf_bytes(html_str: str) -> bytes:
    """Every PDF of the app goes through here. CPU-heavy, so it runs in a worker process: a big report no longer slows
    every other request of the pod (measured: p50 of /api/data/latest 33 ms → 3 s with 4 PDFs rendering in-process)."""
    return workers.run(_render_pdf, _inject_ai_box(html_str))      # request context (ContextVar) read before leaving the thread


def build_report_pdf(view: str, hosts: List[Dict[str, Any]], vms: List[Dict[str, Any]], policy: capacity.Policy,
                      scope_label: str, run_meta: Optional[List[Dict[str, Any]]] = None,
                      include_types: Optional[List[str]] = None, logo_data_url: Optional[str] = None,
                      history: Optional[Dict[str, Any]] = None, vm_changes: Optional[Dict[str, Any]] = None) -> bytes:
    """`history` / `vm_changes` come from app.history; None renders an
    explanatory empty state so callers without a DB keep working."""
    if view == "technical":
        html_str = render_technical_html(hosts, vms, policy, scope_label, run_meta, include_types, logo_data_url, history, vm_changes)
    else:
        html_str = render_executive_html(hosts, vms, policy, scope_label, run_meta, include_types, logo_data_url, history, vm_changes)
    return html_to_pdf_bytes(html_str)
