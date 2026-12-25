"""PDF "Rack & điện" (A4, HSC): U, power and level of every rack, devices with the source of each number, position errors,
OME servers missing from the DC list. Numbers come from racks.service.report (same dict as the web page and the Excel).

  Tổng kết → 1 Rack → 2 Thiết bị theo rack → 3 Lỗi vị trí → 4 Máy OME chưa có trong danh sách DC → 5 Sơ đồ mặt sàn → 6 Tổng hợp theo khu vực → 7 Chỗ giữ"""
from typing import Any, Dict

from .pdf_kit import (base_css, data_table as _table, esc, exec_visual_css, html_to_pdf_bytes, now_str,
                      stat_tiles_html, status_pill, vn as _vn)
from .racks.text import (FACE_TEXT, NOT_IN_SITE, POWER_STATUS_TEXT, SITE_NOTE, area_summary, btu_text, feed_text, date_text, feeds_text, floor_grids, held_rows,
                         hold_u_text, kg_text, kind_text, level_mark, miss_text, overall, redundancy_text, site_text)


def _power(r: Dict[str, Any]) -> str:
    kw = f"{_vn(r['powerKw'], 1)} kW" if r.get("powerKw") else "chưa khai kW"
    if r["powerStatus"] == "ok":
        return f"{_vn(r['totalW'])} W / {kw}<br><span class='small-note'>{_vn(r['pctPower'], 1)} %</span>"
    note = POWER_STATUS_TEXT["none"].lower() if r["powerStatus"] == "none" else f"thiếu số của {_vn(r['missingPower'])} thiết bị"
    return f"{_vn(r['totalW'])} W / {kw}<br><span class='small-note'>{esc(note)}</span>"


def _floor(d: Dict[str, Any]) -> str:
    out = []
    for g in floor_grids(d):
        for i, st in enumerate(g["strips"]):
            head = ["Hàng"] + [f"Cột {c}" for c in st["cols"]]
            rows = [[f"<b>{row}</b>"] + [f"<b>{esc(r['name'])}</b><br>{level_mark(r)}<br><span class='small-note'>U {_vn(r['pctU'], 0)} % · kW "
                                         f"{_vn(r['pctPower'], 0) + ' %' if r['pctPower'] is not None else '—'}</span>" if r else "" for r in cells]
                    for row, cells in st["rows"]]
            out.append(f"<div class='section-sub'><b>{esc(g['title'])}</b>" + (f" — cột {st['cols'][0]}–{st['cols'][-1]}" if len(g["strips"]) > 1 else "") + "</div>"
                       + _table(head, rows))
    return "".join(out) or '<div class="small-note">Chưa khai khu vực nào.</div>'


def _areas(d: Dict[str, Any]) -> str:
    rows = [[esc(a["label"]), _vn(a["racks"]), f"{_vn(a['usedU'])} / {_vn(a['uCount'])}", f"{_vn(a['kw'], 1)} / {_vn(a['kwUsable'], 1)}",
             miss_text(_vn(a["btuH"]), a["btuMissing"]), miss_text(_vn(a["kg"]), a["kgMissing"]), _vn(a["strandedW"]), _vn(a["held"])] for a in area_summary(d)]
    return _table(["Khu vực", "Số rack", "U dùng / tổng", "kW tải / dùng được", "BTU/h", "kg", "Điện kẹt (W)", "Chỗ giữ"], rows, (1, 2, 3, 4, 5, 6, 7)) \
        if rows else '<div class="small-note">Chưa khai rack nào.</div>'


def render_html(d: Dict[str, Any], username: str) -> str:
    generated = now_str()
    racks, k = d["racks"], d["kpis"]
    worst, worst_text = overall(d)
    cut = d["site"] is not None                   # cut to one site: OME / unplaced numbers are organisation-wide
    headline = (f"{_vn(k['racks'])} rack, còn {_vn(k['freeU'])} U trống; {_vn(k['high'])} rack từ THEO DÕI trở lên; "
                + (f"{_vn(n)} rack chưa đủ dữ liệu; " if (n := sum(bool(r["gap"]) for r in racks)) else "")
                + (f"{SITE_NOTE}." if cut else f"{_vn(k['omeMissing'])} máy OME chưa có trong danh sách thiết bị DC."))
    tiles = stat_tiles_html([
        {"label": "Rack", "value": _vn(k["racks"]), "sub": f"{_vn(k['freeU'])} U trống", "cls": "na"},
        {"label": "Cần theo dõi", "value": _vn(k["high"]), "sub": "mức U hoặc công suất", "cls": worst},
        {"label": "Chưa đặt rack", "value": "—" if cut else _vn(k["unplaced"]),
         "sub": NOT_IN_SITE if cut else "thiết bị đang dùng", "cls": "na" if cut else "warn" if k["unplaced"] else "ok"},
        {"label": "OME chưa có trong DC", "value": "—" if cut else _vn(k["omeMissing"]),
         "sub": NOT_IN_SITE if cut else "máy chủ", "cls": "na" if cut else "warn" if k["omeMissing"] else "ok"}])
    sec1 = _table(["Rack", "Vị trí", "U dùng / tổng", "Khối trống lớn nhất", "Công suất", "Nhánh · dự phòng A/B", "BTU/h · kg", "Mức"],
                  [[f"<b>{esc(r['name'])}</b>", esc(r['place']), f"{_vn(r['usedU'])} / {_vn(r['uCount'])}<br><span class='small-note'>{_vn(r['pctU'], 1)} %</span>",
                    f"{_vn(r['largestFree'])} U", _power(r),
                    f"{esc(feeds_text(r) or '—')}<br><span class='small-note'>{esc(redundancy_text(r))}</span>",
                    f"{esc(btu_text(r))}<br><span class='small-note'>{esc(kg_text(r))} kg</span>", level_mark(r) + (f"<br><span class='small-note'>{esc(r['why'])}</span>" if r["why"] else "")] for r in racks], (2, 3)) \
        if racks else '<div class="small-note">Chưa khai rack nào.</div>'
    sec2 = "".join(
        f"<div class='section-sub'><b>{esc(r['name'])}</b> — định mức PSU cộng lại {_vn(r['ratedSum'])} W (chỉ tham khảo, không dùng để chấm mức)"
        + (f"; {_vn(len(r['needsSplit']))} dòng số lượng &gt; 1 cần tách dòng để đặt rack" if r["needsSplit"] else "") + "</div>"
        + _table(["Thiết bị", "Loại", "U", "Mặt", "Cao (U)", "Nhánh", "Công suất (W)", "Nguồn số", "Hiện tại / TB / đỉnh (W)"],
                 [[esc(x["name"]) + "".join(f"<br><span class='small-note'>{esc(n)}</span>" for n in (x.get("note"), x.get("feedNote")) if n), esc(kind_text(x) or "—"), esc(x["uText"]), FACE_TEXT[x["face"]], _vn(x["uHeight"]) if x.get("uHeight") is not None else "—",
                   feed_text(x),
                   _vn(x["powerW"]) if x["powerW"] is not None else "—", esc(x["powerSourceText"]),
                   " / ".join(_vn(x[f]) if x.get(f) is not None else "—" for f in ("currentW", "avgW", "peakW"))]
                  for x in sorted(r["devices"], key=lambda x: x.get("uStart") or 0)], (4, 6))
        if r["devices"] else "<div class='small-note'>Chưa đặt thiết bị.</div>" for r in racks)
    errs = [(r["name"], e) for r in racks for e in r["errors"]]
    sec3 = _table(["Rack", "Lỗi"], [[esc(n), esc(e["text"])] for n, e in errs]) if errs else '<div class="small-note">Không có lỗi vị trí.</div>'
    sec4 = f'<div class="small-note">{NOT_IN_SITE}.</div>' if cut else _table(
        ["Máy", "Service tag", "Model", "iDRAC"],
        [[esc(m["name"]), esc(m["serviceTag"] or "—"), esc(m["model"] or "—"), esc(m["idracIp"] or "—")] for m in d["omeMissing"]]) \
        if d["omeMissing"] else '<div class="small-note">Mọi máy OME đã có trong danh sách thiết bị DC.</div>'
    if d["omeNoTag"]:
        sec4 += f'<div class="small-note">{_vn(d["omeNoTag"])} máy OME chưa có service tag hợp lệ nên không ghép được.</div>'
    held = held_rows(d)
    sec7 = _table(["Rack", "U", "Mặt", "Điện (W)", "kg", "Dự án · người giữ", "Hạn", "Trạng thái"],
                  [[esc(r["name"]), esc(hold_u_text(h)), FACE_TEXT.get(h["face"], esc(h["face"])), _vn(h["powerW"] or 0), _vn(h["weightKg"] or 0),
                    esc(" · ".join(filter(None, [h["project"], h["holder"]])) or "—"), date_text(h["until"]),
                    ("Còn hạn" if h["active"] else "Hết hạn") + ("; chồng thiết bị" if h["overlapsDevice"] else "")] for r, h in held], (3, 4)) \
        if held else '<div class="small-note">Chưa có chỗ giữ.</div>'
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{base_css('Rack & điện', generated)}{exec_visual_css()}</style></head>
<body>
  <div class="cover-header"><div>
    <div class="eyebrow">Infrastructure Capacity Ops · Kiểm kê · {esc(generated.split(' ')[-1])}</div>
    <div class="cover-title" style="margin-bottom:6px;">Rack &amp; điện — U trống và công suất</div>
    <div class="meta-row"><span>Rack: <b>{_vn(k['racks'])}</b></span><span>Lập bởi: <b>{esc(username)}</b></span>{f"<span><b>{esc(site_text(d))}</b></span>" if cut else ""}</div>
  </div></div>
  <div class="exec-brief {worst}">
    <div class="exec-brief-head">{status_pill({"text": worst_text, "cls": worst})}<span class="exec-brief-title">Tổng kết — {esc(worst_text)}</span></div>
    <div class="exec-brief-headline">{esc(headline)}</div>
    <div class="stat-row" style="margin-bottom:0;">{tiles}</div>
  </div>
  <div class="section"><div class="section-title">1. Rack</div>
    <div class="section-sub">Công suất = tổng số của từng thiết bị ÷ kW dùng được. Rack có thiết bị chưa rõ công suất thì chưa đủ dữ liệu để chấm mức công suất.</div>{sec1}</div>
  <div class="section"><div class="section-title">2. Thiết bị theo rack</div>
    <div class="section-sub">Nguồn số công suất: Khai tay (admin nhập, ưu tiên cao nhất) &gt; Đo qua OME (iDRAC; đỉnh nếu cửa sổ đo ≤ 35 ngày, ngoài ra trung bình; số đo quá 3 ngày bị bỏ) &gt; Chưa có. Thiết bị thụ động không khai công suất tính 0 W.</div>{sec2}</div>
  <div class="section"><div class="section-title">3. Lỗi vị trí</div>{sec3}</div>
  <div class="section"><div class="section-title">4. Máy OME chưa có trong danh sách thiết bị DC</div>{sec4}</div>
  <div class="section"><div class="section-title">5. Sơ đồ mặt sàn</div>{_floor(d)}</div>
  <div class="section"><div class="section-title">6. Tổng hợp theo khu vực</div>{_areas(d)}</div>
  <div class="section"><div class="section-title">7. Chỗ giữ</div>
    <div class="section-sub">U, điện và kg đã giữ cho dự án; hết hạn thì không tính.</div>{sec7}</div>
</body></html>"""


def build_pdf(d: Dict[str, Any], username: str) -> bytes:
    return html_to_pdf_bytes(render_html(d, username))
