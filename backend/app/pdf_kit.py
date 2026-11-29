"""Toolkit every PDF report imports (one look for all reports, HSC colours, A4): CSS, header / tiles,
SVG charts, number formats, HTML → PDF. Report modules import from here, not from report_pdf's
internals; report_pdf.py keeps the capacity reports themselves and implements these for now.

Public names drop the leading underscore (base_css, now_str, stat_tiles_html…); the underscored
names stay importable during the move."""
from .report_pdf import (  # noqa: F401
    _fmt_short_date,
    AI_BOX,
    COLORS,
    PRIORITY_LABEL_VI,
    STATUS_COLOR,
    _base_css,
    _exec_visual_css,
    _finite,
    _nice_ceiling,
    _now_str,
    _stat_tiles_html,
    bar_cell,
    esc,
    fmt_int,
    fmt_num,
    fmt_pct,
    html_to_pdf_bytes,
    safe_url_fetcher,
    status_pill,
    svg_bar_chart,
    svg_donut,
    svg_gauge,
    svg_line_chart,
)

base_css = _base_css
exec_visual_css = _exec_visual_css
finite = _finite
nice_ceiling = _nice_ceiling
now_str = _now_str
stat_tiles_html = _stat_tiles_html

short_date = _fmt_short_date          # ISO date / datetime → dd/mm/yyyy ("—" when empty)


def vn(v, decimals: int = 0) -> str:
    """vi-VN number for report text, 0 decimals by default ("—" for None / NaN): the short form the report_*.py
    modules use everywhere (fmt_num defaults to 1 decimal)."""
    return fmt_num(v, decimals)


def data_table(head, rows, num: tuple = ()) -> str:
    """HSC data table: `head` plain text (escaped here), `rows` cells already escaped HTML, `num` = right-aligned
    column indexes."""
    th = "".join(f'<th class="{"num" if i in num else ""}">{esc(h)}</th>' for i, h in enumerate(head))
    tr = "".join("<tr>" + "".join(f'<td class="{"num" if i in num else ""}">{c}</td>' for i, c in enumerate(r)) + "</tr>"
                 for r in rows)
    return f'<table class="data-table"><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>'


def name_ip_cell(name, ip=None) -> str:
    """A VM / object name with its IP under it (CLAUDE.md rule 9), escaped here."""
    return esc(name or "—") + (f"<br><span class='small-note'>{esc(ip)}</span>" if ip else "")


def level_pill(level: str) -> str:
    """Status mark of one of the four levels (shared/levels.py)."""
    from .shared.levels import LEVEL_TEXT
    return status_pill({"text": LEVEL_TEXT.get(level, "NA"), "cls": level if level in LEVEL_TEXT else "na"})


def bar_rows_html(rows, row_mm: float = 9, color: str = "") -> str:
    """Horizontal share bars, one row each: `rows` = (label, fraction 0..1, value text[, note]); label / text / note are escaped
    here. Table layout (WeasyPrint does not break flex); `row_mm` lets a report stretch the block to the space it has."""
    fill = color or COLORS["series1"]
    out = []
    for r in rows:
        label, frac, text = r[0], r[1], r[2]
        note = f"<br><span class='small-note'>{esc(r[3])}</span>" if len(r) > 3 and r[3] else ""
        w = max(0.0, min(1.0, frac if frac == frac else 0.0)) * 100
        out.append(
            f'<tr style="height:{row_mm}mm"><td style="width:34%;padding:1mm 3mm 1mm 0;vertical-align:middle"><b>{esc(label)}</b>{note}</td>'
            f'<td style="width:50%;vertical-align:middle"><div style="height:4.5mm;background:{COLORS["track_bg"]};border-radius:2mm">'
            f'<div style="height:4.5mm;width:{w:.1f}%;background:{fill};border-radius:2mm"></div></div></td>'
            f'<td style="width:16%;padding-left:3mm;text-align:right;vertical-align:middle;white-space:nowrap"><b>{esc(text)}</b></td></tr>')
    return f'<table style="width:100%;border-collapse:collapse;margin-top:2mm">{"".join(out)}</table>'
