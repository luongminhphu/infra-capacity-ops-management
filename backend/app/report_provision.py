"""PDF "Đối soát cấp VM mới" (A4, HSC): request ↔ VM built. Numbers from itsm.fulfil.report.

  Tổng kết → 1 Phiếu lệch / chưa thấy VM → Phụ lục: phiếu đạt"""
from typing import Any, Dict, List

from .itsm.fulfil import POINT_NAMES, STATUS_LABELS, show
from .pdf_kit import base_css, data_table as _table, esc, html_to_pdf_bytes, now_str, short_date, stat_tiles_html, vn as _vn


def diffs(line: Dict[str, Any]) -> str:
    """"RAM (GB): 16 → 8; …" of the points that differ ("" when none)."""
    return "; ".join(f"{POINT_NAMES[k]}: {show(p['expected'])} → {show(p['actual'])}" for k, p in (line.get("points") or {}).items()
                     if p["state"] == "diff")


def rows_of(d: Dict[str, Any], states) -> List[List[str]]:
    return [[esc(r["reqId"]), esc(r["project"] or "—"), esc(ln["vmName"] or "—"), esc(ln["ip"] or ln["requestedIp"] or "—"),
             esc(ln["statusLabel"]), esc(short_date(r["resolvedAt"])), esc(diffs(ln) or "—")]
            for r in d["requests"] for ln in r["lines"] if ln["status"] in states]


def render_html(d: Dict[str, Any], username: str) -> str:
    generated = now_str()
    s = d["summary"]
    head = ["Phiếu SDP", "Dự án", "VM", "IP", "Trạng thái", "Đóng ngày", "Điểm lệch (phiếu → thực tế)"]
    bad = rows_of(d, ("diff", "missing", "unlinked"))
    ok = rows_of(d, ("ok",))
    tiles = stat_tiles_html([{"label": STATUS_LABELS[k], "value": _vn(s[k]), "sub": "phiếu", "cls": "na"}
                             for k in ("ok", "diff", "missing", "unlinked", "wait", "processing")])
    empty = '<div class="small-note">Không có.</div>'
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{base_css('Đối soát cấp VM mới', generated)}</style></head>
<body>
  <div class="cover-header"><div>
    <div class="eyebrow">Infrastructure Capacity Ops · Đối soát cấp VM mới · {esc(generated.split(' ')[-1])}</div>
    <div class="cover-title" style="margin-bottom:6px;">Phiếu cấp VM ↔ VM thực tế</div>
    <div class="meta-row"><span>Lập bởi: <b>{esc(username)}</b></span></div>
  </div></div>
  <div class="stat-row">{tiles}</div>
  <div class="section"><div class="section-title">1. Phiếu lệch / chưa thấy VM / chưa ghép được ({_vn(len(bad))} dòng)</div>{_table(head, bad) if bad else empty}</div>
  <div class="section"><div class="section-title">Phụ lục. Phiếu đạt ({_vn(len(ok))} dòng)</div>{_table(head[:6], [r[:6] for r in ok]) if ok else empty}</div>
</body></html>"""


def build_pdf(d: Dict[str, Any], username: str) -> bytes:
    return html_to_pdf_bytes(render_html(d, username))
