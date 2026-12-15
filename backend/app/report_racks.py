"""PDF "Rack & điện" (A4, HSC): U, power and level of every rack, devices with the source of each number, position errors,
OME servers missing from the DC list. Numbers come from racks.service.report (same dict as the web page and the Excel).

  Tổng kết → 1 Rack → 2 Thiết bị theo rack → 3 Lỗi vị trí → 4 Máy OME chưa có trong danh sách DC"""
from typing import Any, Dict

from .pdf_kit import (base_css, data_table as _table, esc, exec_visual_css, html_to_pdf_bytes, level_pill as _pill, now_str,
                      stat_tiles_html, vn as _vn)
from .racks.text import FACE_TEXT, NOT_IN_SITE, POWER_STATUS_TEXT, SITE_NOTE, kind_text, site_text
from .shared.levels import LEVEL_TEXT


def _power(r: Dict[str, Any]) -> str:
    kw = f"{_vn(r['powerKw'], 1)} kW" if r.get("powerKw") else "chưa khai kW"
    if r["powerStatus"] == "ok":
        return f"{_vn(r['totalW'])} W / {kw}<br><span class='small-note'>{_vn(r['pctPower'], 1)} %</span>"
    note = POWER_STATUS_TEXT["none"].lower() if r["powerStatus"] == "none" else f"thiếu số của {_vn(r['missingPower'])} thiết bị"
    return f"{_vn(r['totalW'])} W / {kw}<br><span class='small-note'>{esc(note)}</span>"


def render_html(d: Dict[str, Any], username: str) -> str:
    generated = now_str()
    racks, k, worst = d["racks"], d["kpis"], d["worst"]
    cut = d["site"] is not None                   # cut to one site: OME / unplaced numbers are organisation-wide
    headline = (f"{_vn(k['racks'])} rack, còn {_vn(k['freeU'])} U trống; {_vn(k['high'])} rack từ THEO DÕI trở lên; "
                + (f"{SITE_NOTE}." if cut else f"{_vn(k['omeMissing'])} máy OME chưa có trong danh sách thiết bị DC."))
    tiles = stat_tiles_html([
        {"label": "Rack", "value": _vn(k["racks"]), "sub": f"{_vn(k['freeU'])} U trống", "cls": "na"},
        {"label": "Cần theo dõi", "value": _vn(k["high"]), "sub": "mức U hoặc công suất", "cls": worst},
        {"label": "Chưa đặt rack", "value": "—" if cut else _vn(k["unplaced"]),
         "sub": NOT_IN_SITE if cut else "thiết bị đang dùng", "cls": "na" if cut else "warn" if k["unplaced"] else "ok"},
        {"label": "OME chưa có trong DC", "value": "—" if cut else _vn(k["omeMissing"]),
         "sub": NOT_IN_SITE if cut else "máy chủ", "cls": "na" if cut else "warn" if k["omeMissing"] else "ok"}])
    sec1 = _table(["Rack", "Vị trí", "U dùng / tổng", "Khối trống lớn nhất", "Công suất", "Mức"],
                  [[f"<b>{esc(r['name'])}</b>", esc(r['place']), f"{_vn(r['usedU'])} / {_vn(r['uCount'])}<br><span class='small-note'>{_vn(r['pctU'], 1)} %</span>",
                    f"{_vn(r['largestFree'])} U", _power(r), _pill(r["level"])] for r in racks], (2, 3)) \
        if racks else '<div class="small-note">Chưa khai rack nào.</div>'
    sec2 = "".join(
        f"<div class='section-sub'><b>{esc(r['name'])}</b> — định mức PSU cộng lại {_vn(r['ratedSum'])} W (chỉ tham khảo, không dùng để chấm mức)"
        + (f"; {_vn(len(r['needsSplit']))} dòng số lượng &gt; 1 cần tách dòng để đặt rack" if r["needsSplit"] else "") + "</div>"
        + _table(["Thiết bị", "Loại", "U", "Mặt", "Cao (U)", "Công suất (W)", "Nguồn số", "Hiện tại / TB / đỉnh (W)"],
                 [[esc(x["name"]) + (f"<br><span class='small-note'>{esc(x['note'])}</span>" if x.get("note") else ""), esc(kind_text(x) or "—"), esc(x["uText"]), FACE_TEXT[x["face"]], _vn(x["uHeight"]) if x.get("uHeight") is not None else "—",
                   _vn(x["powerW"]) if x["powerW"] is not None else "—", esc(x["powerSourceText"]),
                   " / ".join(_vn(x[f]) if x.get(f) is not None else "—" for f in ("currentW", "avgW", "peakW"))]
                  for x in sorted(r["devices"], key=lambda x: x.get("uStart") or 0)], (4, 5))
        if r["devices"] else "<div class='small-note'>Chưa đặt thiết bị.</div>" for r in racks)
    errs = [(r["name"], e) for r in racks for e in r["errors"]]
    sec3 = _table(["Rack", "Lỗi"], [[esc(n), esc(e["text"])] for n, e in errs]) if errs else '<div class="small-note">Không có lỗi vị trí.</div>'
    sec4 = f'<div class="small-note">{NOT_IN_SITE}.</div>' if cut else _table(
        ["Máy", "Service tag", "Model", "iDRAC"],
        [[esc(m["name"]), esc(m["serviceTag"] or "—"), esc(m["model"] or "—"), esc(m["idracIp"] or "—")] for m in d["omeMissing"]]) \
        if d["omeMissing"] else '<div class="small-note">Mọi máy OME đã có trong danh sách thiết bị DC.</div>'
    if d["omeNoTag"]:
        sec4 += f'<div class="small-note">{_vn(d["omeNoTag"])} máy OME chưa có service tag hợp lệ nên không ghép được.</div>'
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{base_css('Rack & điện', generated)}{exec_visual_css()}</style></head>
<body>
  <div class="cover-header"><div>
    <div class="eyebrow">Infrastructure Capacity Ops · Kiểm kê · {esc(generated.split(' ')[-1])}</div>
    <div class="cover-title" style="margin-bottom:6px;">Rack &amp; điện — U trống và công suất</div>
    <div class="meta-row"><span>Rack: <b>{_vn(k['racks'])}</b></span><span>Lập bởi: <b>{esc(username)}</b></span>{f"<span><b>{esc(site_text(d))}</b></span>" if cut else ""}</div>
  </div></div>
  <div class="exec-brief {worst}">
    <div class="exec-brief-head">{_pill(worst)}<span class="exec-brief-title">Tổng kết — {esc(LEVEL_TEXT[worst])}</span></div>
    <div class="exec-brief-headline">{esc(headline)}</div>
    <div class="stat-row" style="margin-bottom:0;">{tiles}</div>
  </div>
  <div class="section"><div class="section-title">1. Rack</div>
    <div class="section-sub">Công suất = tổng số của từng thiết bị ÷ kW dùng được. Rack có thiết bị chưa rõ công suất thì chưa đủ dữ liệu để chấm mức công suất.</div>{sec1}</div>
  <div class="section"><div class="section-title">2. Thiết bị theo rack</div>
    <div class="section-sub">Nguồn số công suất: Khai tay (admin nhập, ưu tiên cao nhất) &gt; Đo qua OME (iDRAC; đỉnh nếu cửa sổ đo ≤ 35 ngày, ngoài ra trung bình; số đo quá 3 ngày bị bỏ) &gt; Chưa có.</div>{sec2}</div>
  <div class="section"><div class="section-title">3. Lỗi vị trí</div>{sec3}</div>
  <div class="section"><div class="section-title">4. Máy OME chưa có trong danh sách thiết bị DC</div>{sec4}</div>
</body></html>"""


def build_pdf(d: Dict[str, Any], username: str) -> bytes:
    return html_to_pdf_bytes(render_html(d, username))
