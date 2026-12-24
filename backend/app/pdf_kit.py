"""Toolkit every PDF report imports (one look for all reports, HSC colours, A4): CSS, header / tiles,
SVG charts, number formats, HTML → PDF. Report modules import from here, not from report_pdf's
internals; report_pdf.py keeps the capacity reports themselves and implements these for now.

Public names drop the leading underscore (base_css, now_str, stat_tiles_html…); the underscored
names stay importable during the move."""
from typing import Callable, List, NamedTuple, Optional, Tuple

from .shared.levels import LEVEL_TEXT
from .report_pdf import (  # noqa: F401
    _fmt_short_date,
    AI_BOX,
    COLORS,
    PRIORITY_LABEL_VI,
    STATUS_COLOR,
    _base_css,
    css_text,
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
    status_pill,
    svg_bar_chart,
    svg_donut,
    svg_gauge,
    svg_line_chart,
)

base_css = _base_css
exec_visual_css = _exec_visual_css
finite = _finite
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
    return status_pill({"text": LEVEL_TEXT.get(level, "NA"), "cls": level if level in LEVEL_TEXT else "na"})


def level_or_unknown_pill(level: str) -> str:
    """`level_pill`, except that anything outside the four levels reads "không xác định"."""
    return level_pill(level) if level in LEVEL_TEXT else '<span class="small-note">không xác định</span>'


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


# ---- shared layout helpers (planned-in-mm sheets: Backup / Sizing Executive reports) ----
class Block(NamedTuple):
    nat: float                                  # natural height, mm (estimate)
    cap: float                                  # most it may grow, mm
    draw: Callable[[float], str]                # html given the extra height it was granted
    pages: Tuple[int, ...] = (1, 2, 3)          # sheets it may stand on (pool blocks)
    eager: bool = False                         # joins the sheet whenever it fits (otherwise only when the caps leave room)
    build: Optional[Callable[[int], Optional["Block"]]] = None     # a sheet-3 block that must be there: rebuilt with fewer rows (B-C11)
    limit: int = 0                              # rows `build` was called with
    spare: bool = False                         # last resort: joins only a sheet that would stay under ~85 % without it


def glyph_word(cls: str) -> str:
    """Level glyph + its word (ok / warn / bad / crit)."""
    from .report_pdf import _level_glyph
    return f'{_level_glyph(cls, 9)} <span style="font-size:7px;font-weight:600">{esc(LEVEL_TEXT.get(cls, ""))}</span>'


def pad_cell(extra_mm: float, n: int) -> str:
    """Row padding that shares `extra_mm` of height out over `n` rows."""
    return f' style="padding-top:{extra_mm / max(n, 1) / 2 + 1.1:.2f}mm;padding-bottom:{extra_mm / max(n, 1) / 2 + 1.1:.2f}mm"'


def table_html(head: List[str], rows: List[List[str]], extra_mm: float = 0.0, widths: Optional[List[str]] = None,
               num_cols: Tuple[int, ...] = ()) -> str:
    td = pad_cell(extra_mm, len(rows))
    ths = "".join(f'<th{f" style=width:{widths[i]}" if widths else ""}>{h}</th>' for i, h in enumerate(head))
    trs = "".join("<tr>" + "".join(f'<td{td}{" class=n" if i in num_cols else ""}>{c}</td>' for i, c in enumerate(r)) + "</tr>" for r in rows)
    return f'<table{" style=table-layout:fixed" if widths else ""}><thead><tr>{ths}</tr></thead><tbody>{trs}</tbody></table>'


def lines(text: str, per_line: int) -> int:
    """Lines a name takes in a column `per_line` characters wide (long names wrap anywhere, B-C15)."""
    return max(1, -(-len(text or "") // per_line))
