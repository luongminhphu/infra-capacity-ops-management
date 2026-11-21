"""PDF "Bằng chứng ISO 27001" — summary of the evidence pack (ICO v2 G10d): one section per control with its key figures and the
files of the pack with their SHA-256. Numbers from evidence.service.build."""
from typing import Any, Dict

from .pdf_kit import base_css, data_table as _table, esc, html_to_pdf_bytes, now_str, short_date, vn as _vn
from .evidence.service import NO_DATA


def _val(v: Any) -> str:
    return _vn(v) if isinstance(v, (int, float)) else esc(v)


def render_html(d: Dict[str, Any], username: str) -> str:
    generated = now_str()
    index = _table(["Control", "Nội dung", "Tình trạng", "Số file"],
                   [[f"<b>{esc(c['control'])}</b>", esc(c["title"]),
                     esc(c["error"] or (NO_DATA if c["empty"] else "Có bằng chứng")), _vn(len(c["files"]))] for c in d["controls"]], (3,))
    sections = []
    for i, c in enumerate(d["controls"], 1):
        note = (f'<div class="small-note"><b>{esc(c["error"])}</b></div>' if c["error"]
                else f'<div class="small-note"><b>{NO_DATA}.</b></div>' if c["empty"] else "")
        facts = _table(["Chỉ số", "Giá trị"], [[esc(k), _val(v)] for k, v in c["facts"]], (1,)) if c["facts"] else ""
        files = _table(["File trong gói", "Dung lượng (byte)", "SHA-256"],
                       [[esc(f["path"]), _vn(f["bytes"]), f'<span style="font-family:monospace;font-size:7pt">{esc(f["sha256"])}</span>'] for f in c["files"]], (1,))
        sections.append(f"""<div class="section breakable"><div class="section-title">{i}. {esc(c['control'])} — {esc(c['title'])}</div>
  <p>{esc(c['what'])}</p>{note}{facts}{files}</div>""")
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{base_css('Bằng chứng ISO 27001', generated)}</style></head>
<body>
  <div class="cover-header"><div>
    <div class="eyebrow">Infrastructure Capacity Ops · Bằng chứng ISO/IEC 27001:2022 · {esc(generated.split(' ')[-1])}</div>
    <div class="cover-title" style="margin-bottom:6px;">Gói bằng chứng ISO 27001 — {esc(d['label'])}</div>
    <div class="meta-row"><span>Kỳ: <b>{esc(short_date(d['from']))} → {esc(short_date(d['to']))}</b></span><span>Lập bởi: <b>{esc(username)}</b></span></div>
  </div></div>
  <div class="section"><div class="section-title">Mục lục</div>{index}
    <p class="small-note">Diễn tập, thay đổi, yêu cầu ServiceDesk và rà soát owner lọc theo kỳ; capacity, lỗ hổng, cấu hình và độ phủ
    backup là trạng thái lúc lập gói. Kiểm tính toàn vẹn: giải nén rồi chạy <b>sha256sum -c SHA256SUMS.txt</b> (Linux / macOS) hoặc
    so với <b>manifest.json</b>; hash của file này nằm trong manifest.</p></div>
  {''.join(sections)}
</body></html>"""


def build_pdf(d: Dict[str, Any], username: str) -> bytes:
    return html_to_pdf_bytes(render_html(d, username))
