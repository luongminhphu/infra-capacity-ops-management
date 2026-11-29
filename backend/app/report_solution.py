"""PDF "Báo giá hãng — tóm tắt" (A4, HSC): one page a presale hands over with the Excel.

  Kết luận (tổng, số cấu hình, trạng thái kiểm tra) → 1 Tỷ trọng theo cấu hình → 2 Cấu hình → 3 Theo loại chi phí (đầu vào TCO) → 4 Hạng mục giá trị lớn nhất → 5 Cần kiểm tra
Numbers come from solution.service.out (the same dict as the page and the Excel)."""
from typing import Any, Dict

from .bom import CATEGORY_LABELS
from .shared.levels import LEVEL_TEXT
from .pdf_kit import (COLORS, bar_rows_html, base_css, data_table, esc, exec_visual_css, html_to_pdf_bytes, now_str, short_date, stat_tiles_html,
                      status_pill, svg_bar_chart, vn)

TOP_LINES = 6


def render_html(o: Dict[str, Any], username: str) -> str:
    generated = now_str()
    cur = o["currency"]
    dec = 2 if cur == "USD" else 0
    money = lambda v: f"{vn(v, dec)} {cur}"  # noqa: E731
    cfgs, findings = o["configs"], o["findings"]
    level = "ok" if o["state"] == "checked" and not findings else ("warn" if not findings else "bad")
    word = LEVEL_TEXT[level]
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
    shares = [(c["title"], c["total"] / o["total"], f"{vn(100 * c['total'] / o['total'], 1)}%", f"SL {vn(c['qty'])} · {vn(c['total'], dec)} {cur}")
              for c in sorted(cfgs, key=lambda c: -c["total"])[:8]] if o["total"] else []
    top = sorted((i for c in cfgs for i in c["items"] if i["total"] and not i["isModel"]), key=lambda i: -i["total"])[:TOP_LINES]
    lines = data_table(["Mã hàng", "Mô tả", "SL", f"Đơn giá ({cur})", f"Thành tiền ({cur})", "Chiết khấu"],
                       [[f"<span class='mono'>{esc(i['pn'] or '—')}</span>", esc(i["desc"][:110]), vn(i["qty"]), vn(i["price"], dec), vn(i["total"], dec),
                         f"{vn(i['discountPct'], 1)}%" if i["discountPct"] else "—"] for i in top], (2, 3, 4, 5))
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
  {f'<div class="section"><div class="section-title">1. Tỷ trọng thành tiền theo cấu hình</div>{bar_rows_html(shares, 11)}</div>' if shares else ''}
  <div class="section"><div class="section-title">2. Cấu hình</div>
    {data_table(["Cấu hình · thông số chính (mỗi thiết bị)", "Đầu mục", "SL", f"Thành tiền ({cur})"], rows, (2, 3))}</div>
  <div class="section"><div class="section-title">3. Theo loại chi phí — đầu vào TCO</div>{by_class}</div>
  {f'<div class="section"><div class="section-title">4. Hạng mục giá trị lớn nhất</div>{lines}</div>' if top else ''}
  {f'<div class="section"><div class="section-title">5. Cần kiểm tra</div><ul>{issues}</ul></div>' if issues else ''}
</body></html>"""


def build_pdf(o: Dict[str, Any], username: str) -> bytes:
    return html_to_pdf_bytes(render_html(o, username))


# ---------------------------------------------------------------- "So sánh phương án & TCO" (S3)
SERIES = [COLORS["primary"], COLORS["accent"], COLORS["primary_dark"], COLORS["faint"]]   # ≤ 4 options (MASTER §8: few series)


def _pct(v) -> str:
    return "—" if v is None else f"{vn(v, 1)}%"


def case_html(c: Dict[str, Any], username: str) -> str:
    """One source of numbers: solution.cases.out (same dict as the page and the Excel).
      Kết luận → 1 So sánh kỹ thuật → 2 Chi phí & TCO (bảng theo năm + biểu đồ luỹ kế) → 3 Nhu cầu & giả định → 4 Báo giá gắn."""
    generated = now_str()
    opts, years, cmp_, d = c["options"], c["years"], c["compare"], c["demand"]
    best = cmp_["best"]
    level = "ok" if best else ("warn" if any(o["check"] and o["check"]["level"] == "warn" for o in opts) else "bad")
    money = lambda v: "—" if v is None else f"{vn(v / 1e6, 1)} tr"  # noqa: E731
    head = ["", *[f"{o['label']}{' · ' + o['name'] if o['name'] else ''}" for o in opts]]
    cell = lambda o, f: f(o["check"]) if o["check"] else "—"  # noqa: E731
    tech = [["Nền tảng", *[esc(o["platformLabel"]) for o in opts]],
            ["Cấu hình host", *[esc(f"{o['host']['sockets']}×{o['host']['coresPerSocket']}C / {vn(o['host']['ramGB'])} GB")
                                if o["host"]["sockets"] and o["host"]["coresPerSocket"] and o["host"]["ramGB"] else "—" for o in opts]],
            ["Số host / cần", *[cell(o, lambda k: f"{vn(k['hosts'])} / {vn(k['hostsNeeded'])}") for o in opts]],
            ["Mức dùng CPU · RAM", *[cell(o, lambda k: f"{_pct(k['cpuPct'])} · {_pct(k['ramPct'])}") for o in opts]],
            [f"Mất {vn(c['params'].get('redundancy', 1))} host", *[cell(o, lambda k: "Gánh được" if k["failure"]["ok"] else "Không gánh được") for o in opts]],
            ["Phải mở rộng", *[cell(o, lambda k: "Không trong kỳ" if k["expandYear"] is None else ("Thiếu ngay" if k["expandYear"] == 0 else f"Năm thứ {k['expandYear']}")) for o in opts]],
            ["Storage cần / có", *[f"{vn(o['storage']['neededGB'] / 1000, 1)} / {vn((o['storage']['haveGB'] or 0) / 1000, 1) if o['storage']['haveGB'] else '—'} TB" for o in opts]],
            ["Kết luận", *[status_pill({"text": LEVEL_TEXT[o["check"]["level"]], "cls": o["check"]["level"]}) if o["check"] else "—" for o in opts]]]
    cost = [["Một lần (năm 1)", *[money(o["tco"].get("capex")) for o in opts]],
            ["Hằng năm (năm cuối)", *[money(o["tco"].get("recurring")) for o in opts]],
            [f"TCO {years} năm", *[f"<b>{money(o['tco'].get('tco'))}</b>" if o["tco"].get("tco") is not None else esc(o["tco"].get("missing") or "—") for o in opts]],
            ["TCO / VM / tháng", *[money((cmp_["byLabel"].get(o["label"]) or {}).get("perVmMonth")) for o in opts]],
            ["So với phương án chọn", *[_pct((cmp_["byLabel"].get(o["label"]) or {}).get("vsBestPct")) for o in opts]]]
    priced = [o for o in opts if o["tco"].get("yearly")]
    yearly = data_table(["Năm", *[o["label"] for o in priced]],
                        [[f"Năm {y}", *[money(o["tco"]["yearly"][y - 1]["total"]) for o in priced]] for y in range(1, years + 1)], tuple(range(1, len(priced) + 1)))
    chart = svg_bar_chart([f"Năm {y}" for y in range(1, years + 1)],
                          [{"name": o["label"], "color": SERIES[i % len(SERIES)], "values": [r["cumulative"] / 1e9 for r in o["tco"]["yearly"]]}
                           for i, o in enumerate(priced)], width=690, height=200, unit=" tỷ") if priced else ""
    assum = [[esc(k), esc(v)] for k, v in (
        ("VM", f"{vn(d['vmCount'])} VM · {vn(d['vcpu'])} vCPU · {vn(d['ramGB'])} GB RAM · {vn(d['diskGB'])} GB disk"),
        ("Giả định", f"vCPU : luồng {vn(c['params'].get('cpu_ratio'), 1)} · HT {vn(c['params'].get('ht_factor'), 1)} · dùng tối đa "
                     f"{vn(c['params'].get('max_util_pct'))}% · dự phòng {vn(c['params'].get('growth_pct'))}% · N+{vn(c['params'].get('redundancy'))} · "
                     f"tăng trưởng {vn(c['params'].get('annual_growth_pct'))}% / năm"),
        ("Tỷ giá", f"{vn(c['fxUsdVnd'])} VND / USD" if c["fxUsdVnd"] else "—"),
        ("TCO gồm", "báo giá hãng (một lần năm 1; hỗ trợ / subscription gia hạn theo giá năm sau khi hết kỳ), license hypervisor theo "
                    "core / năm khi không có trong báo giá, Windows Server Datacenter; không gồm điện, rack, vận hành."))]
    quotes = [[esc(o["label"]), esc(q["title"]), esc(q["vendor"] or "—"), f"{vn(q['total'], 2 if q['currency'] == 'USD' else 0)} {esc(q['currency'])}", esc(q["stateLabel"])]
              for o in opts for q in o["quotes"]]
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{base_css('So sánh phương án & TCO', generated)}{exec_visual_css()}</style></head>
<body>
  <div class="cover-header"><div>
    <div class="eyebrow">Infrastructure Capacity Ops · Giải pháp &amp; báo giá · {esc(generated.split(' ')[-1])}</div>
    <div class="cover-title" style="margin-bottom:6px;">{esc(c['name'])}</div>
    <div class="meta-row">{f"<span>Khách hàng / dự án: <b>{esc(c['customer'])}</b></span>" if c['customer'] else ''}<span>Kỳ: <b>{years} năm</b></span>
      <span>Phương án: <b>{len(opts)}</b></span><span>Lập bởi: <b>{esc(username)}</b></span></div>
  </div></div>
  <div class="exec-brief {level}">
    <div class="exec-brief-head"><span class="status-pill {level}">{LEVEL_TEXT[level]}</span><span class="exec-brief-title">Kết luận</span></div>
    <div class="exec-brief-headline">{esc(cmp_['text'])}</div>
    <ol class="rec-sum">{''.join(f'<li class="rec-sum-item"><span class="rec-num">{esc(o["label"])}</span><span class="rec-sum-text">{esc(o["verdict"])}</span></li>' for o in opts)}</ol>
  </div>
  <div class="section"><div class="section-title">1. So sánh kỹ thuật</div>{data_table(head, tech)}</div>
  <div class="section"><div class="section-title">2. Chi phí &amp; TCO {years} năm (VND)</div>{data_table(head, cost, tuple(range(1, len(opts) + 1)))}
    <div class="section-sub">Chi phí luỹ kế theo năm (tỷ đồng)</div>{chart}{yearly}</div>
  <div class="section"><div class="section-title">3. Nhu cầu &amp; giả định</div>{data_table(["Hạng mục", "Giá trị"], assum)}</div>
  {f'<div class="section"><div class="section-title">4. Báo giá hãng gắn với phương án</div>{data_table(["Phương án", "Báo giá", "Hãng", "Tổng (chưa VAT)", "Trạng thái"], quotes, (3,))}</div>' if quotes else ''}
</body></html>"""


def build_case_pdf(c: Dict[str, Any], username: str) -> bytes:
    return html_to_pdf_bytes(case_html(c, username))
