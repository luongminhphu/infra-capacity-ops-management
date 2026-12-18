"""PDF "Thiết bị Data Center dùng từ 5 năm" (A4, HSC): devices past the age limit with the assessment and the recommendation.
Numbers come from dc_assets.aged_report (same dict as the Excel). The PDF never carries Opex contract codes (it is stored in the
report archive, readable by everyone): the route calls aged_report(opex_detail=False).

  Tổng kết → 1 Tổng hợp theo nhóm thiết bị → 2 Danh sách và đề xuất → 3 Cách đánh giá"""
from typing import Any, Dict

from .dc_assets import HW_STATE_TEXT, age_text
from .pdf_kit import (base_css, data_table as _table, esc, exec_visual_css, html_to_pdf_bytes, level_pill as _pill, now_str, short_date,
                      stat_tiles_html, vn as _vn)
from .shared.levels import LEVEL_TEXT, worst



def _note(text: str) -> str:
    return f"<br><span class='small-note'>{text}</span>"


def _cover(c: Dict[str, Any]) -> str:
    return esc(HW_STATE_TEXT[c["state"]]) + (_note(f"đến {short_date(c['endDate'])}") if c["endDate"] else "")


def _hw(x: Dict[str, Any]) -> str:
    return _cover(x["hw"]) + (_note(f"Dell OME: đến {short_date(x['dellEnd'])}") if x.get("dellEnd") else "")


def _device(x: Dict[str, Any]) -> str:
    small = " · ".join(filter(None, [x["assetTag"], x["serial"], x["siteCode"] or x["location"]]))
    return f"<b>{esc(x['deviceId'] or '—')}</b>" + (_note(esc(small)) if small else "")


def _row(x: Dict[str, Any]) -> list:
    r = x["recommend"]
    qty = f" × {_vn(x['qty'])}" if (x["qty"] or 1) > 1 else ""
    return [_device(x) + esc(qty),
            esc(x["categoryLabel"]) + _note(esc(' '.join(filter(None, [x['brand'], x['model']])) or '—')),
            short_date(x['acquiredOn']) + _note(esc(x['ageText'])), _hw(x), _cover(x["license"]),
            _pill(x["level"]) + "".join(_note(esc(t)) for t in x["reasons"][:3]),
            f"<b>{esc(r['priorityText'])}</b><br>{esc(r['text'])}"]


def render_html(d: Dict[str, Any], username: str) -> str:
    generated = now_str()
    k, items = d["kpis"], d["items"]
    limit = age_text(d["limitMonths"])
    level = worst(*(x["level"] for x in items)) if items else "ok"
    headline = (f"{_vn(k['devices'])} thiết bị đã dùng từ {limit}: {_vn(k['must'])} cần xử lý bắt buộc, {_vn(k['should'])} nên lên kế hoạch, "
                f"{_vn(k['review'])} xem lại khi đến hạn." if items else f"Không có thiết bị nào đã dùng từ {limit}.")
    tiles = stat_tiles_html([
        {"label": f"Thiết bị ≥ {limit}", "value": _vn(k["devices"]), "sub": f"lâu nhất {age_text(k['oldestMonths'])}", "cls": "na"},
        {"label": "Bắt buộc", "value": _vn(k["must"]), "sub": "không có bảo hành HW hiệu lực", "cls": "crit" if k["must"] else "ok"},
        {"label": "Nên có", "value": _vn(k["should"]), "sub": "còn bảo hành, cần kế hoạch", "cls": "warn" if k["should"] else "ok"},
        {"label": "Không còn bảo hành HW", "value": _vn(k["noHw"]), "sub": "hết / chưa ghép / chưa bắt đầu", "cls": "bad" if k["noHw"] else "ok"}])
    sec1 = _table(["Nhóm thiết bị", "Thiết bị", "Bắt buộc", "Nên có", "Xem lại khi đến hạn", "Lâu nhất"],
                  [[esc(c["label"]), _vn(c["devices"]), _vn(c["must"]), _vn(c["should"]), _vn(c["review"]), esc(age_text(c["oldestMonths"]))]
                   for c in d["byCategory"]], (1, 2, 3, 4)) if items else '<div class="small-note">Chưa có thiết bị đủ ngưỡng tuổi.</div>'
    sec2 = _table(["Thiết bị (mã · SN · vị trí)", "Nhóm · Hãng / Model", "Đưa vào dùng · Tuổi", "Bảo hành HW", "License / firmware", "Mức", "Đề xuất"],
                  [_row(x) for x in items]) if items else '<div class="small-note">Không có thiết bị để liệt kê.</div>'
    miss = (f'<div class="small-note">{_vn(d["unknown"])} thiết bị thiếu ngày đưa vào sử dụng nên chưa tính được tuổi và không có trong danh sách.</div>'
            if d["unknown"] else "")
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{base_css('Thiết bị dùng từ ' + limit, generated)}{exec_visual_css()}</style></head>
<body>
  <div class="cover-header"><div>
    <div class="eyebrow">Infrastructure Capacity Ops · Kiểm kê · {esc(generated.split(' ')[-1])}</div>
    <div class="cover-title" style="margin-bottom:6px;">Thiết bị Data Center dùng từ {esc(limit)} — đánh giá và đề xuất thay thế</div>
    <div class="meta-row"><span>Thiết bị: <b>{_vn(k['devices'])}</b></span><span>Lập bởi: <b>{esc(username)}</b></span></div>
  </div></div>
  <div class="exec-brief {level}">
    <div class="exec-brief-head">{_pill(level)}<span class="exec-brief-title">Tổng kết — {esc(LEVEL_TEXT[level])}</span></div>
    <div class="exec-brief-headline">{esc(headline)}</div>
    <div class="stat-row" style="margin-bottom:0;">{tiles}</div>
  </div>
  <div class="section"><div class="section-title">1. Tổng hợp theo nhóm thiết bị</div>{sec1}</div>
  <div class="section"><div class="section-title">2. Danh sách và đề xuất</div>
    <div class="section-sub">Sắp theo mức ưu tiên, rồi tuổi giảm dần. Thiết bị số lượng &gt; 1 tính theo số lượng ở các con số tổng hợp.</div>{sec2}{miss}</div>
  <div class="section"><div class="section-title">3. Cách đánh giá</div>
    <div class="section-sub">Thiết bị tính từ ngày đưa vào sử dụng; đủ ngưỡng khi đã dùng từ {esc(limit)}. Không tính thiết bị đã thanh lý hoặc luân chuyển và các thành phần
    (tuổi, bảo hành theo thiết bị cha). Bảo hành phần cứng và license / firmware ghép từ hợp đồng Opex theo số serial; ngày hết bảo hành Dell lấy từ OME chỉ để tham khảo.</div>
    <div class="section-sub"><b>Bắt buộc</b>: hôm nay không có bảo hành phần cứng đang hiệu lực (hết, chưa ghép hợp đồng, bảo hành mới chưa bắt đầu) — như dòng thay thế bắt buộc của Kế hoạch năm sau.
    <b>Nên có</b>: còn bảo hành, cần lên kế hoạch thay thế (kể cả đã quyết định thay thế). <b>Xem lại khi đến hạn</b>: đã quyết định dùng tiếp và còn trong hạn xem lại.</div></div>
</body></html>"""


def build_pdf(d: Dict[str, Any], username: str) -> bytes:
    return html_to_pdf_bytes(render_html(d, username))
