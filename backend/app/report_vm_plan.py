"""PDF "Kế hoạch tối ưu VM" (A4, HSC). Numbers from contention/advice.plan_report, same as the Excel and the page Hiệu suất VM.

  Tổng kết → 1 Kế hoạch từng VM → 2 Chưa xét giảm vCPU → 3 Trước / sau khi cắt"""
from typing import Any, Dict

from .pdf_kit import base_css, data_table as _table, esc, exec_visual_css, html_to_pdf_bytes, level_or_unknown_pill, name_ip_cell, now_str, short_date, stat_tiles_html, vn as _vn
from .showback.calc import system_label
from .shared.levels import LEVEL_TEXT

MAX_ROWS = 300


def _vm(name: str, ip: Any, more: Any = None) -> str:
    return name_ip_cell(name, ' · '.join(filter(None, (ip or 'không có IP', more))))


def _steps(r: Dict[str, Any]) -> str:
    lines = [f"{i}. {esc(s['text'])}{' <span class=small-note>(tắt VM)</span>' if s['off'] else ''}" for i, s in enumerate(r["steps"], 1)]
    if r["helps"]:
        lines.append(f"<span class='small-note'>Giúp giảm nghẽn: {esc(r['helps'])}</span>")
    return "<br>".join(lines)


def render_html(d: Dict[str, Any], username: str) -> str:
    generated, s = now_str(), d["summary"]
    level = "bad" if s["worse"] else "warn" if s["vms"] else "ok"
    headline = (f"{_vn(s['vms'])} VM có việc cần làm, {_vn(s['relief'])} VM trong số đó đang chậm hoặc giúp giảm nghẽn. Làm hết thì bớt {_vn(s['saving'])} đ mỗi tháng"
                + (f", thêm {_vn(s['cost'])} đ cho phần tăng tài nguyên" if s["cost"] else "") + "." if s["vms"] else "Không VM nào có việc cần làm.")
    if s["worse"]:
        headline += f" {_vn(s['worse'])} VM xấu đi sau khi cắt, cần trả lại cấu hình."
    tiles = stat_tiles_html([
        {"label": "VM có kế hoạch", "value": _vn(s["vms"]), "sub": f"{_vn(s['off'])} VM cần tắt để làm", "cls": "na"},
        {"label": "Tiết kiệm / tháng", "value": _vn(s["saving"]), "sub": f"đ, đơn giá năm {d['year']}", "cls": "na"},
        {"label": "Chi phí thêm / tháng", "value": _vn(s["cost"]), "sub": "đ, tăng vCPU / RAM", "cls": "na"},
        {"label": "Chưa xét giảm vCPU", "value": _vn(s["held"]), "sub": "VM, xử lý lý do trước", "cls": "na"}])
    rows = _table(["VM", "Hệ thống", "Các bước theo thứ tự", "Tiết kiệm (đ / tháng)", "Chi phí thêm (đ / tháng)"],
                  [[_vm(r["name"], r["ip"], r["cluster"]) + (f"<br>{level_or_unknown_pill(r['level'])}" if r["slow"] else ""), esc(r["system"] or "chưa gán"), _steps(r),
                    _vn(r["saving"]) if r["saving"] else "—", _vn(r["cost"]) if r["cost"] else "—"] for r in d["rows"][:MAX_ROWS]], (3, 4))
    held = _table(["VM", "Hệ thống", "vCPU", "Lý do"], [[_vm(r["vm"], r["ip"], r["vcenterKey"]), esc(system_label(r, "chưa gán")), _vn(r["vcpu"]), esc(r["reason"])] for r in d["held"][:MAX_ROWS]], (2,))
    cuts = _table(["VM", "Đã đổi", "Ngày", "Trước / sau"],
                  [[_vm(r["name"], r["ip"], r["vcenterKey"]), esc(r["evidence"] or ""), esc(short_date(r["doneAt"])),
                    (level_or_unknown_pill("bad") + " " if r["effect"]["level"] == "bad" else "") + esc(r["effect"]["text"])] for r in d["cuts"][:MAX_ROWS]])
    empty = '<div class="small-note">Không có.</div>'
    more = f"<div class='small-note'>Đang in {_vn(MAX_ROWS)} / {_vn(len(d['rows']))} VM, bản Excel có đủ.</div>" if len(d["rows"]) > MAX_ROWS else ""
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{base_css('Kế hoạch tối ưu VM', generated)}{exec_visual_css()}</style></head>
<body>
  <div class="cover-header"><div>
    <div class="eyebrow">Infrastructure Capacity Ops · Hiệu suất VM · {esc(generated.split(' ')[-1])}</div>
    <div class="cover-title" style="margin-bottom:6px;">Kế hoạch tối ưu VM</div>
    <div class="meta-row">{f'<span>Phạm vi: <b>{esc(d["ownerScope"])}</b></span>' if d.get('ownerScope') else ''}<span>Lập bởi: <b>{esc(username)}</b></span></div>
  </div></div>
  <div class="exec-brief {level}">
    <div class="exec-brief-head"><span class="status-pill {level}">{esc(LEVEL_TEXT[level])}</span><span class="exec-brief-title">Tổng kết</span></div>
    <div class="exec-brief-headline">{esc(headline)}</div>
    <div class="stat-row" style="margin-bottom:0;">{tiles}</div>
  </div>
  <div class="section"><div class="section-title">1. Kế hoạch từng VM</div>
    <div class="small-note">VM đang chậm hoặc giúp giảm nghẽn xếp trước, sau đó theo số tiền. Tiền theo đơn giá showback nội bộ. ICO chỉ đề xuất, không tự thay đổi.</div>
    {rows if d['rows'] else empty}{more}</div>
  <div class="section"><div class="section-title">2. Chưa xét giảm vCPU</div>{held if d['held'] else empty}</div>
  <div class="section"><div class="section-title">3. Trước và sau khi cắt</div>{cuts if d['cuts'] else empty}</div>
</body></html>"""


def build_pdf(d: Dict[str, Any], username: str) -> bytes:
    return html_to_pdf_bytes(render_html(d, username))
