"""PDF "Bằng chứng ISO 27001" — summary of the evidence pack (ICO v2 G10d): one section per control with its key figures and the
files of the pack with their SHA-256. Numbers from evidence.service.build."""
from typing import Any, Dict

from .pdf_kit import data_table as _table, esc, html_to_pdf_bytes, now_str, report_page, short_date, vn as _vn
from .evidence.service import NO_DATA


def _val(v: Any) -> str:
    return _vn(v) if isinstance(v, (int, float)) else esc(v)


def _state(c: Dict[str, Any]) -> str:
    if c["state"] == "error":
        return "Không đọc được"
    if c["state"] == "gap":
        return f"Còn thiếu: {c['missing']}"
    return "Có bằng chứng" + (" (lúc xuất)" if c["basis"] == "snapshot" else "")


def render_html(d: Dict[str, Any], username: str) -> str:
    generated = now_str()
    index = _table(["Control", "Nội dung", "Tình trạng", "Số file"],
                   [[f"<b>{esc(c['control'])}</b>", esc(c["title"]),
                     esc(_state(c)), _vn(len(c["files"]))] for c in d["controls"]], (3,))
    sections = []
    for i, c in enumerate(d["controls"], 1):
        note = (f'<div class="small-note"><b>{esc(c["error"])}</b></div>' if c["error"]
                else f'<div class="small-note"><b>{"Không phát sinh trong kỳ" if c["state"] == "have" else NO_DATA}.</b></div>' if c["empty"] else "")
        note = f'<p><b>{esc(_state(c))}</b></p>' + note
        facts = _table(["Chỉ số", "Giá trị"], [[esc(k), _val(v)] for k, v in c["facts"]], (1,)) if c["facts"] else ""
        files = _table(["File trong gói", "Dung lượng (byte)", "SHA-256"],
                       [[esc(f["path"]), _vn(f["bytes"]), f'<span style="font-family:monospace;font-size:7pt">{esc(f["sha256"])}</span>'] for f in c["files"]], (1,))
        sections.append(f"""<div class="section"><div class="section-title">{i}. {esc(c['control'])} — {esc(c['title'])}</div>
  <p>{esc(c['what'])}</p>{note}{facts}{files}</div>""")
    return report_page("evidence", f"""Gói bằng chứng ISO 27001 — {esc(d['label'])}""",
                       f"""<span>Kỳ: <b>{esc(short_date(d['from']))} → {esc(short_date(d['to']))}</b></span><span>Người lập: <b>{esc(username)}</b></span>""", f"""  <div class="section"><div class="section-title">Mục lục</div>{index}
    <p class="small-note"><b>Gói này là bằng chứng ICO có, không phải kết luận tuân thủ.</b> "Lúc xuất" = trạng thái tại thời điểm
    lập gói; các biện pháp còn lại lọc theo kỳ. Kiểm tính toàn vẹn: giải nén rồi chạy <b>sha256sum -c SHA256SUMS.txt</b> (Linux / macOS)
    hoặc
    so với <b>manifest.json</b>; hash của file này nằm trong manifest.</p></div>
  {''.join(sections)}""", generated)


def build_pdf(d: Dict[str, Any], username: str) -> bytes:
    return html_to_pdf_bytes(render_html(d, username))
