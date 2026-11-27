"""PDF "Đối soát dữ liệu hạ tầng" (A4, HSC) — device × source coverage, findings by rule, detail of VƯỢT NGƯỠNG /
CẢNH BÁO. Numbers come from correlation.service (devices + findings), the same as the page Kiểm kê → Đối soát and the
Excel, so they always agree.

  Tổng kết → 1 Phát hiện theo quy tắc → 2 Cần xử lý (VƯỢT NGƯỠNG / CẢNH BÁO) → 3 Thiết bị × nguồn"""
from typing import Any, Dict

from .pdf_kit import (base_css, data_table as _table, esc, exec_visual_css, html_to_pdf_bytes, level_pill as _pill, now_str,
                      stat_tiles_html, vn as _vn)

CELL = {"yes": "●", "no": "—", "diff": "≠"}


def _ci(f: Dict[str, Any]) -> str:
    ci = f.get("ci")
    if not ci:
        return "—"
    return esc(ci["name"]) + (f"<br><span class='small-note'>{esc(ci['ip'])}</span>" if ci.get("ip") else "")


def render_html(d: Dict[str, Any], username: str) -> str:
    generated = now_str()
    k, fd = d["kpi"], d["findings"]
    lv = fd["levels"]
    worst = next((x for x in ("crit", "bad", "warn") if lv.get(x)), "ok")
    headline = (f"{_vn(k['devices'])} thiết bị, {_vn(k['running'])} đang chạy; "
                f"{'—' if k['completePct'] is None else _vn(k['completePct'])} % đủ 3 mảnh (đang chạy + sổ thiết bị + bảo hành); "
                f"{_vn(fd['total'])} phát hiện đang mở ({_vn(lv.get('crit', 0))} VƯỢT NGƯỠNG, {_vn(lv.get('bad', 0))} CẢNH BÁO).")
    tiles = stat_tiles_html([
        {"label": "Thiết bị", "value": _vn(k["devices"]), "sub": f"{_vn(k['running'])} đang chạy", "cls": "na"},
        {"label": "Đủ 3 mảnh", "value": "—" if k["completePct"] is None else f"{_vn(k['completePct'])} %", "sub": "chạy + sổ + bảo hành", "cls": "na"},
        {"label": "Phát hiện mở", "value": _vn(fd["total"]), "sub": f"{_vn(lv.get('crit', 0))} vượt ngưỡng", "cls": worst},
        {"label": "IP trùng", "value": _vn(k["ipConflicts"]), "sub": "quy tắc I01", "cls": "bad" if k["ipConflicts"] else "ok"}])
    sec1 = _table(["Quy tắc", "Tên", "Số phát hiện"], [[esc(r["rule"]), esc(r["label"]), _vn(r["count"])] for r in fd["rules"]], (2,)) \
        if fd["rules"] else '<div class="small-note">Không có phát hiện đối soát nào đang mở.</div>'
    need = [f for f in fd["items"] if f["level"] in ("crit", "bad")]
    sec2 = _table(["Mã đối soát", "Mức", "Phát hiện", "Đối tượng"],
                  [[f"<span class='mono'>{esc(f['code'])}</span>", _pill(f["level"]), esc(f["title"]), _ci(f)] for f in need]) \
        if need else '<div class="small-note">Không có phát hiện mức VƯỢT NGƯỠNG / CẢNH BÁO.</div>'
    fams = d["families"]
    sec3 = _table(["Serial", "Tên / model"] + [d["familyLabels"][f] for f in fams] + ["Phát hiện"],
                  [[f"<span class='mono'>{esc(r['serial'])}</span>", esc(r["name"]) + (f"<br><span class='small-note'>{esc(r['model'])}</span>" if r["model"] else "")]
                   + [CELL[r["cells"][f]] for f in fams] + [esc(" · ".join(x["code"] for x in r["findings"][:4]) or "—")] for r in d["items"]]) \
        if d["items"] else '<div class="small-note">Chưa có thiết bị trong chỉ mục serial (chờ vòng đồng bộ tới).</div>'
    scope = "; ".join(x for x in (d.get("ownerScope") or "", *(f"{k2} {v}" for k2, v in (d.get("filters") or {}).items() if v)) if x)
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{base_css('Đối soát dữ liệu hạ tầng', generated)}{exec_visual_css()}</style></head>
<body>
  <div class="cover-header"><div>
    <div class="eyebrow">Infrastructure Capacity Ops · Đối soát · {esc(generated.split(' ')[-1])}</div>
    <div class="cover-title" style="margin-bottom:6px;">Đối soát dữ liệu hạ tầng — serial, IP, tài sản</div>
    <div class="meta-row"><span>Thiết bị: <b>{_vn(k['devices'])}</b></span><span>Phạm vi: <b>{esc(scope or 'toàn bộ')}</b></span>
      <span>Lập bởi: <b>{esc(username)}</b></span></div>
  </div></div>
  <div class="exec-brief {worst}">
    <div class="exec-brief-head">{_pill(worst)}<span class="exec-brief-title">Tổng kết — các nguồn có khớp nhau không</span></div>
    <div class="exec-brief-headline">{esc(headline)}</div>
    <div class="stat-row" style="margin-bottom:0;">{tiles}</div>
  </div>
  <div class="section"><div class="section-title">1. Phát hiện theo quy tắc</div>{sec1}</div>
  <div class="section"><div class="section-title">2. Cần xử lý (VƯỢT NGƯỠNG / CẢNH BÁO)</div>{sec2}</div>
  <div class="section"><div class="section-title">3. Thiết bị × nguồn</div>
    <div class="section-sub">● có · — không có · ≠ có nhưng lệch model giữa nguồn.</div>{sec3}</div>
</body></html>"""


def build_pdf(d: Dict[str, Any], username: str) -> bytes:
    return html_to_pdf_bytes(render_html(d, username))
