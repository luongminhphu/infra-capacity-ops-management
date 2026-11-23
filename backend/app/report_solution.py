"""PDF "Báo giá hãng — tóm tắt" (A4, HSC): one page a presale hands over with the Excel.

  Kết luận (tổng, số cấu hình, trạng thái kiểm tra) → 1 Cấu hình → 2 Theo loại chi phí (đầu vào TCO) → 3 Cần kiểm tra
Numbers come from solution.service.out (the same dict as the page and the Excel)."""
from typing import Any, Dict

from .bom import CATEGORY_LABELS
from .pdf_kit import base_css, data_table, esc, exec_visual_css, html_to_pdf_bytes, now_str, short_date, stat_tiles_html, vn


def render_html(o: Dict[str, Any], username: str) -> str:
    generated = now_str()
    cur = o["currency"]
    dec = 2 if cur == "USD" else 0
    money = lambda v: f"{vn(v, dec)} {cur}"  # noqa: E731
    cfgs, findings = o["configs"], o["findings"]
    level = "ok" if o["state"] == "checked" and not findings else ("warn" if not findings else "bad")
    word = {"ok": "AN TOÀN", "warn": "THEO DÕI", "bad": "CẢNH BÁO"}[level]
    headline = (f"{esc(o['vendor'] or 'Báo giá hãng')} · {len(cfgs)} cấu hình · tổng {money(o['total'])} (chưa VAT). "
                + ("Đã kiểm tra." if o["state"] == "checked" else "Chưa kiểm tra.")
                + (f" {len(findings)} điểm cần xem." if findings else ""))
    tiles = stat_tiles_html([
        {"label": "Tổng báo giá", "value": money(o["total"]), "sub": "chưa VAT", "cls": "na"},
        {"label": "Cấu hình", "value": vn(len(cfgs)), "sub": f"{vn(sum(c['qty'] for c in cfgs))} thiết bị / gói", "cls": "na"},
        {"label": "Cần kiểm tra", "value": vn(len(findings)), "sub": o["stateLabel"], "cls": level}])
    rows = []
    for c in cfgs:
        brief = " · ".join(f"{a}: {b}" for a, b in c["summary"] if a not in ("Model", "Số lượng") and not a.startswith(("Giá", "Thành tiền")))
        rows.append([f"<b>{esc(c['title'])}</b><br><span class='small-note'>{esc(brief[:400])}</span>",
                     esc(CATEGORY_LABELS.get(c["category"], "Khác")), vn(c["qty"]), vn(c["total"], dec)])
    by_class = data_table(["Loại chi phí", f"Thành tiền ({cur})", "Tỷ trọng"],
                          [[esc(x["label"]), vn(x["amount"], dec), f"{vn(x['amount'] / o['total'] * 100 if o['total'] else 0, 1)}%"]
                           for x in o["byClass"]], (1, 2))
    issues = "".join(f"<li><b>{esc(f['label'])}</b> — {esc(f['message'])}</li>" for f in findings)
    meta = " ".join(f"<span>{k}: <b>{esc(v)}</b></span>" for k, v in (
        ("Hãng", o["vendor"]), ("Nhà phân phối", o["distributor"]), ("Số báo giá", o["quoteNo"]),
        ("Ngày", short_date(o["quoteDate"]) if o["quoteDate"] else None), ("Hiệu lực đến", short_date(o["validUntil"]) if o["validUntil"] else None),
        ("Lập bởi", username)) if v)
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{base_css('Báo giá hãng', generated)}{exec_visual_css()}</style></head>
<body>
  <div class="cover-header"><div>
    <div class="eyebrow">Infrastructure Capacity Ops · Giải pháp &amp; báo giá · {esc(generated.split(' ')[-1])}</div>
    <div class="cover-title" style="margin-bottom:6px;">{esc(o['title'])}</div>
    <div class="meta-row">{meta}</div>
  </div></div>
  <div class="exec-brief {level}">
    <div class="exec-brief-head"><span class="status-pill {level}">{word}</span><span class="exec-brief-title">Tóm tắt báo giá</span></div>
    <div class="exec-brief-headline">{headline}</div>
    <div class="stat-row" style="margin-bottom:0;">{tiles}</div>
  </div>
  <div class="section"><div class="section-title">1. Cấu hình</div>
    {data_table(["Cấu hình · thông số chính (mỗi thiết bị)", "Đầu mục", "SL", f"Thành tiền ({cur})"], rows, (2, 3))}</div>
  <div class="section"><div class="section-title">2. Theo loại chi phí — đầu vào TCO</div>{by_class}</div>
  {f'<div class="section"><div class="section-title">3. Cần kiểm tra</div><ul>{issues}</ul></div>' if issues else ''}
</body></html>"""


def build_pdf(o: Dict[str, Any], username: str) -> bytes:
    return html_to_pdf_bytes(render_html(o, username))
