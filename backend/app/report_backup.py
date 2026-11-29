"""PDF report "Báo cáo hiện trạng Backup" (Veritas NetBackup).

Same page format and visual language as the capacity operations reports
(_base_css / _exec_visual_css, inline SVG charts, A4 portrait). Layout:

  Tóm tắt điều hành → 1 Tỷ lệ thành công theo ngày → 2 Nguyên nhân lỗi →
  3 Client cần xử lý (RPO) → 4 Độ phủ backup VM → 5 Storage → 6 Policy →
  7 Phát hiện & khuyến nghị → 8 Tiêu chí đánh giá → Phụ lục A job lỗi, B VM chưa backup
"""
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Tuple

from .pdf_kit import (AI_BOX, COLORS, STATUS_COLOR, _base_css, _exec_visual_css, _now_str, esc, html_to_pdf_bytes, status_pill,
                      svg_donut, svg_line_chart)
from .report_pdf import (SHEET_MM, _SAFE_MM, _SEC_MM, _ai_box_mm, _card_mm, _exec_compact_css, _exec_tiles_html, _scaled, _share,
                         _svg_mm, _tile, proposal_card_html, svg_as_is_to_be)
from .backup.brief import NO_VM_TEXT
from .report_sizing_charts import FONT, svg_hbars
from .shared.levels import LEVEL_TEXT
from .timeutil import to_vn_str, parse_iso_to_vn_str

SEV_CLS = {"critical": "crit", "warning": "warn", "info": "na"}
SEV_LABEL = {**{s: LEVEL_TEXT[c] for s, c in SEV_CLS.items() if c in LEVEL_TEXT}, "info": "Thông tin"}   # MASTER §3, same words as the page
READY = {k: (k, LEVEL_TEXT[k]) for k in ("ok", "warn", "crit")}
OUT_COLORS = {"success": "#21A33B", "partial": "#B89717", "failed": "#B82E37"}  # status meaning: HSC sg40 / sy30 / sr40
POOL_COLORS = ["#165AB8", "#23A4B8", "#B729FE", "#898C8F", "#074B9B", "#147E8F"]  # HSC series (not status colors)


def vn(v: Optional[float], d: int = 1) -> str:
    if v is None:
        return "—"
    return f"{v:,.{d}f}".replace(",", "§").replace(".", ",").replace("§", ".")


def _t(v: Any, fmt: str = "%H:%M %d/%m") -> str:
    if v is None:
        return "—"
    return parse_iso_to_vn_str(v, fmt) if isinstance(v, str) else to_vn_str(v, fmt)


def _pill(text: str, cls: str) -> str:
    """Same status mark as every report and the web (glyph + ink label; crit = solid block)."""
    from .report_pdf import status_pill
    return status_pill({"text": text, "cls": cls})


def _hours(h: Optional[float]) -> str:
    if h is None:
        return "—"
    return f"{vn(h / 24, 1)} ngày" if h >= 48 else f"{vn(h, 0)} giờ"


def _table(head: List[str], rows: List[List[str]], cls: str = "", widths: Optional[List[str]] = None) -> str:
    if not rows:
        return '<div class="small-note" style="font-size:9px;">Không có mục nào.</div>'
    ths = "".join(f'<th{f" style=\"width:{widths[i]}\"" if widths and widths[i] else ""}>{h}</th>' for i, h in enumerate(head))
    trs = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<table class="{cls}"><thead><tr>{ths}</tr></thead><tbody>{trs}</tbody></table>'


# ---------------------------------------------------------------------------
# Charts
# ---------------------------------------------------------------------------
def svg_daily_stack(daily: List[Dict[str, Any]], width: int = 690, height: int = 190) -> str:
    """Stacked bars per day (success / partial / failed) with the success rate printed on top."""
    if not daily:
        return '<div class="small-note">Không có dữ liệu.</div>'
    pad_l, pad_r, pad_t, pad_b = 34, 8, 18, 22
    pw, ph = width - pad_l - pad_r, height - pad_t - pad_b
    mx = max(1, max(d["success"] + d["partial"] + d["failed"] for d in daily))
    step = pw / len(daily)
    bw = min(34.0, step * 0.62)
    out = [f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" {FONT}>',
           f'<rect x="{pad_l}" y="{pad_t}" width="{pw}" height="{ph}" fill="{COLORS["surface"]}"/>']
    for i in range(5):
        v = mx * i / 4
        y = pad_t + ph - ph * i / 4
        out.append(f'<line x1="{pad_l}" x2="{pad_l + pw}" y1="{y:.1f}" y2="{y:.1f}" stroke="#fff" stroke-width="1"/>')
        out.append(f'<text x="{pad_l - 4}" y="{y + 3:.1f}" text-anchor="end" font-size="7" fill="{COLORS["faint"]}">{vn(v, 0)}</text>')
    every = max(1, len(daily) // 15)
    for i, d in enumerate(daily):
        x = pad_l + i * step + (step - bw) / 2
        y = pad_t + ph
        tot = d["success"] + d["partial"] + d["failed"]
        for k in ("success", "partial", "failed"):
            h = ph * d[k] / mx
            if h > 0:
                y -= h
                out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{h:.1f}" fill="{OUT_COLORS[k]}"/>')
        if tot:
            rate = (d["success"] + d["partial"]) * 100.0 / tot
            col = COLORS["crit"] if d["failed"] and rate < 95 else COLORS["muted"]
            out.append(f'<text x="{x + bw / 2:.1f}" y="{y - 3:.1f}" text-anchor="middle" font-size="6.8" font-weight="700" fill="{col}">{vn(rate, 0)}%</text>')
        if i % every == 0 or i == len(daily) - 1:
            lbl = f"{d['date'][8:10]}/{d['date'][5:7]}"
            out.append(f'<text x="{x + bw / 2:.1f}" y="{pad_t + ph + 11}" text-anchor="middle" font-size="7" fill="{COLORS["muted"]}">{lbl}</text>')
    out.append("</svg>")
    return "".join(out)


def _legend(items) -> str:
    return '<div class="legend">' + "".join(f'<span><span class="dot" style="background:{c}"></span>{esc(t)}</span>' for c, t in items) + "</div>"


# ---------------------------------------------------------------------------
# Sections
# ---------------------------------------------------------------------------
def _summary(r: Dict[str, Any]) -> str:
    k, th, cov = r["kpis"], r["thresholds"], r["coverage"]
    cls, label = READY[r["readiness"]]
    tone = {"ok": "ok", "warn": "warn", "crit": "crit"}[r["readiness"]]
    pts = []
    if k["jobs"]:
        pts.append(f"<b>{vn(k['jobs'], 0)}</b> job backup hoàn tất trong {r['period']['days']} ngày: {vn(k['success'], 0)} thành công, "
                   f"{vn(k['partial'], 0)} thành công một phần, <b>{vn(k['failed'], 0)} lỗi</b>; dữ liệu đã backup {vn(k['dataTB'], 2)} TB.")
    if k["clients"]:
        pts.append(f"<b>{vn(k['clientsCrit'], 0)}</b> client cần xử lý ngay, {vn(k['clientsWarn'], 0)} client cần theo dõi trên tổng {vn(k['clients'], 0)} client; "
                   f"{vn(k['rpoCompliancePct'])}% client có bản backup thành công trong {vn(th['rpo_hours'], 0)} giờ.")
    sc = r.get("schedule") or {}
    if sc.get("compliancePct") is not None:
        bad = sum((x.get("counts") or {}).get(k, 0) for x in sc.get("rules", []) for k in ("failed", "missing"))
        pts.append(f"Tuân thủ lịch backup: <b>{vn(sc['compliancePct'])}%</b> đêm đạt ({sc['evaluated']} đêm có lịch); "
                   f"<b>{vn(bad, 0)}</b> đêm có client lỗi hoặc không chạy.")
    if r["failureGroups"]:
        g = r["failureGroups"][0]
        pts.append(f"Nguyên nhân lỗi nhiều nhất: <b>{esc(g['label'].lower())}</b> ({vn(g['count'], 0)} job, {vn(g['clientCount'], 0)} client).")
    if cov.get("available"):
        pts.append(f"Độ phủ backup VM{' (trong phạm vi cần backup)' if cov.get('scopeActive') else ''}: <b>{vn(cov['pct'])}%</b> VM đang chạy có bản backup thành công trong {th['coverage_days']} ngày; "
                   f"<b>{vn(cov['unprotected'], 0)} VM</b> chưa có trong backup.")
    if k["storageMaxPct"] is not None:
        pts.append(f"Disk pool dùng nhiều nhất: {esc(k['storageMaxName'])} {vn(k['storageMaxPct'], 0)}%.")
    if k["copyJobs"]:
        pts.append(f"Bản sao sang DR (duplication/replication): {vn(k['copyRate'])}% thành công ({vn(k['copyFailed'], 0)} job lỗi).")
    if r.get("verdict"):
        pts.insert(0, esc(r["headline"]))
    tiles = [
        ("Tỷ lệ thành công", f"{vn(k['successRate'])}%", f"mục tiêu {vn(th['success_target_pct'], 0)}% · {r['period']['days']} ngày"),
        ("24 giờ qua", f"{vn(k['successRate24h'])}%", f"{vn(k['jobs24h'], 0)} job"),
        ("Client đạt RPO", f"{vn(k['rpoCompliancePct'])}%", f"RPO {vn(th['rpo_hours'], 0)} giờ"),
        ("Độ phủ VM", f"{vn(cov.get('pct'))}%" if cov.get("available") else "—", f"{vn(cov.get('unprotected'), 0)} VM chưa backup" if cov.get("available") else "chưa có dữ liệu vCenter"),
        ("Dữ liệu backup", f"{vn(k['dataTB'], 2)} TB", f"24 giờ: {vn(k['dataTB24h'], 2)} TB"),
        ("Disk pool cao nhất", f"{vn(k['storageMaxPct'], 0)}%" if k["storageMaxPct"] is not None else "—", esc(k["storageMaxName"] or "")),
    ]
    tiles_html = "".join(f'<div class="stat-tile"><div class="stat-label">{a}</div><div class="stat-value">{b}</div><div class="stat-sub">{c}</div></div>' for a, b, c in tiles)
    top = [f for f in r["findings"] if f["severity"] == "critical"][:4]
    decide = ("<div class=\"exec-brief-decision\"><b>Ưu tiên xử lý:</b> " + "; ".join(esc(f["title"]) for f in top) + ".</div>") if top else ""
    return f"""
  <div class="exec-brief {tone}">
    <div class="exec-brief-head"><span class="exec-brief-title">Tóm tắt điều hành</span>{_pill(label, cls)}</div>
    <div class="exec-brief-headline">{esc(r.get('verdict') or r['headline'])}</div>
    <ul class="brief-list">{''.join(f'<li>{p}</li>' for p in pts)}</ul>
    <div class="stat-row">{tiles_html}</div>
    {decide}
  </div>"""


def _daily(r: Dict[str, Any]) -> str:
    rows = [[f"{d['date'][8:10]}/{d['date'][5:7]}", vn(d["success"], 0), vn(d["partial"], 0),
             f'<b style="color:{COLORS["crit"]}">{vn(d["failed"], 0)}</b>' if d["failed"] else "0",
             vn((d["success"] + d["partial"]) * 100.0 / max(1, d["success"] + d["partial"] + d["failed"]), 1) + "%" if (d["success"] + d["partial"] + d["failed"]) else "—",
             vn(d["tb"], 2)] for d in r["daily"]]
    table = _table(["Ngày", "Thành công", "Một phần", "Lỗi", "Tỷ lệ", "Dữ liệu (TB)"], rows, cls="num-table") if len(rows) <= 14 else ""
    return f"""
  <div class="section">
    <div class="section-title"><span class="sec-num">1</span>Kết quả job backup theo ngày</div>
    <div class="section-sub">Đếm job backup ở cấp thực thi (job con của một lần chạy VMware / multistream không đếm trùng với job cha). Thành công một phần (status 1) được tính là thành công nhưng cần rà soát.</div>
    <div class="chart-card">{svg_daily_stack(r['daily'])}{_legend([(OUT_COLORS['success'], 'Thành công'), (OUT_COLORS['partial'], 'Thành công một phần'), (OUT_COLORS['failed'], 'Lỗi')])}</div>
    <div style="margin-top:6px;">{table}</div>
  </div>"""


NIGHT = {"ok": ("ok", "✓"), "partial": ("warn", "½"), "late": ("warn", "T"), "wrongtype": ("warn", "S"),
         "failed": ("crit", "✕"), "missing": ("crit", "!"), "running": ("na", "…"), "pending": ("na", "·")}
WD = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"]
SRC_LABEL = {"netbackup": "Từ policy", "fixed": "Khung cố định", "manual": "Lịch thủ công"}


def _schedule(r: Dict[str, Any]) -> str:
    sc = r.get("schedule") or {}
    unmapped = [x["system"] for x in sc.get("rules") or [] if not x.get("policies")]
    rules = [x for x in sc.get("rules") or [] if x.get("policies")]
    if not rules:
        return """
  <div class="section"><div class="section-title"><span class="sec-num">2</span>Tuân thủ lịch backup</div>
  <div class="small-note" style="font-size:9px;">Chưa có lịch backup (không đọc được schedule của policy và chưa khai báo lịch thủ công).</div></div>"""
    import datetime as _dt
    nights = (sc.get("nights") or [])[-14:]
    idx = len(sc.get("nights") or []) - len(nights)
    head = "".join(f"<th style='text-align:center'>{WD[_dt.date.fromisoformat(d).weekday()]}<br/>{d[8:10]}/{d[5:7]}</th>" for d in nights)
    rows = []
    for x in rules:
        cells = ""
        for c in x["nights"][idx:]:
            if not c.get("status"):
                cells += f"<td style='text-align:center;color:{COLORS['faint']}'>{'?' if c.get('expected') else ''}</td>"
                continue
            cls, sym = NIGHT[c["status"]]
            fg, bg = {"ok": ("ok", "ok_bg"), "warn": ("warn", "warn_bg"), "crit": ("crit", "crit_bg"), "na": ("na", "na_bg")}[cls]
            border = "2px solid" if c.get("expected") == "full" else "1px solid"
            cells += (f"<td style='text-align:center;padding:2px'><span style='display:inline-block;width:15px;line-height:13px;border-radius:3px;"
                      f"font-weight:700;color:{COLORS[fg]};background:{COLORS[bg]};border:{border} {COLORS[fg]}'>{sym}</span></td>")
        full = ("Mỗi đêm" if x.get("source") == "fixed" else f"Full mỗi {x['fullEveryDays']} ngày" if x.get("fullEveryDays")
                else "Full " + (", ".join(WD[d] for d in x["fullDays"]) or "—"))
        pct = x.get("compliancePct")
        col = COLORS["ok"] if pct is not None and pct >= 95 else (COLORS["warn"] if pct is not None and pct >= 80 else COLORS["crit"])
        rows.append(f"<tr><td><b>{esc(x['system'])}</b><div style='font-size:7px;color:{COLORS['muted']}'>{SRC_LABEL.get(x.get('source'), 'Lịch thủ công')}</div></td>"
                    f"<td style='font-size:7.6px'>{full}<br/>{esc(x['startTime'])}→{esc(x['endTime'])}</td>{cells}"
                    f"<td style='text-align:right'><b style='color:{col}'>{vn(pct)}%</b></td></tr>" if pct is not None else
                    f"<tr><td><b>{esc(x['system'])}</b></td><td style='font-size:7.6px'>{full}<br/>{esc(x['startTime'])}→{esc(x['endTime'])}</td>{cells}<td>—</td></tr>")
    legend = " · ".join(f"{s} {l}" for s, l in [("✓", "Đạt"), ("½", "Một phần"), ("T", "Trễ"), ("S", "Sai loại (đêm Full không chạy Full)"),
                                                 ("✕", "Lỗi"), ("!", "Thiếu"), ("…", "Đang chạy"), ("·", "Chưa đến lịch")])
    return f"""
  <div class="section">
    <div class="section-title"><span class="sec-num">2</span>Tuân thủ lịch backup</div>
    <div class="section-sub">Tỷ lệ đêm đạt: <b>{vn(sc.get('compliancePct'))}%</b> ({sc.get('evaluated', 0)} đêm có lịch). Mỗi đêm tính từ {sc.get('cutoffHour', 12)}:00 hôm đó đến trước {sc.get('cutoffHour', 12)}:00 hôm sau
    (job 20:00 → 04:00 thuộc đêm bắt đầu). Đạt = mọi client thành công, đúng loại Full / Incremental, xong trước giờ kết thúc + {sc.get('graceMinutes', 60)} phút. Ô viền đậm = đêm Full.</div>
    <table class="sched-grid"><thead><tr><th>Hệ thống / policy</th><th>Lịch</th>{head}<th style='text-align:right'>Tuân thủ</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
    <div class="small-note">{legend}</div>
    {f'<div class="small-note">Lịch chưa gán policy NetBackup (chưa kiểm tra): {esc(", ".join(unmapped))}.</div>' if unmapped else ''}
  </div>"""


def _failures(r: Dict[str, Any]) -> str:
    if not r["topCodes"]:
        return """
  <div class="section"><div class="section-title"><span class="sec-num">3</span>Nguyên nhân lỗi</div>
  <div class="small-note" style="font-size:9px;">Không có job lỗi trong kỳ.</div></div>"""
    bars = svg_hbars([{"label": g["short"], "value": g["count"], "color": COLORS["crit"] if i == 0 else COLORS["warn"],
                       "text": f"{g['count']} job · {g['clientCount']} client"} for i, g in enumerate(r["failureGroups"])], width=330, label_w=118)
    actions = "".join(f'<div class="rec-cell" style="margin-bottom:4px;"><div class="rec-label">{esc(g["label"])}</div>{esc(g["action"])}</div>'
                      for g in r["failureGroups"][:3])
    codes = _table(["Mã", "Mô tả", "Nhóm", "Số job", "Client"],
                   [[f"<b>{c['code']}</b>", esc(c["desc"]), esc(c["group"]), vn(c["count"], 0),
                     esc(", ".join(c["clients"][:4])) + (f" +{c['clientCount'] - 4}" if c["clientCount"] > 4 else "")] for c in r["topCodes"]],
                   widths=["7%", "33%", "20%", "9%", "31%"])
    return f"""
  <div class="section">
    <div class="section-title"><span class="sec-num">3</span>Nguyên nhân lỗi</div>
    <div class="section-sub">Mã lỗi backup được gom theo đầu mối xử lý để giao việc cho đúng bộ phận.</div>
    <div class="chart-row"><div class="chart-card"><div class="chart-card-title">Job lỗi theo nhóm nguyên nhân</div>{bars}</div>
      <div style="flex:1;font-size:8.6px;line-height:1.45;">{actions}</div></div>
    <div style="margin-top:8px;">{codes}</div>
  </div>"""


def _clients(r: Dict[str, Any]) -> str:
    th = r["thresholds"]
    bad = [c for c in r["clients"] if c["status"] != "ok"]
    rows = [[f"<b>{esc(c['client'])}</b>", esc(c.get("ip") or "—"), esc(", ".join(c["policies"][:2])), _t(c["lastSuccessAt"]), _hours(c["hoursSinceSuccess"]),
             vn(c["consecutiveFail"], 0) if c["consecutiveFail"] else "—", esc(c["lastStatusText"]),
             _pill(c["statusLabel"], c["status"])] for c in bad[:60]]
    more = f'<div class="small-note">Còn {len(bad) - 60} client khác — xem file Excel.</div>' if len(bad) > 60 else ""
    return f"""
  <div class="section">
    <div class="section-title"><span class="sec-num">4</span>Client cần xử lý — RPO và lỗi lặp lại</div>
    <div class="section-sub">{vn(len(bad), 0)} / {vn(len(r['clients']), 0)} client chưa đạt. Quá RPO: không có bản backup thành công trong {vn(th['rpo_hours'], 0)} giờ (nghiêm trọng khi quá {vn(th['rpo_crit_hours'], 0)} giờ hoặc lỗi liên tiếp từ {th['consecutive_fail']} lần).</div>
    {_table(["Client", "IP", "Policy", "Thành công gần nhất", "Đã qua", "Lỗi liên tiếp", "Kết quả lần cuối", "Đánh giá"], rows,
            widths=["16%", "11%", "15%", "12%", "8%", "7%", "19%", "12%"])}
    {more}
  </div>"""


def _coverage(r: Dict[str, Any]) -> str:
    cov, th = r["coverage"], r["thresholds"]
    if not cov.get("available"):
        return """
  <div class="section"><div class="section-title"><span class="sec-num">5</span>Độ phủ backup máy ảo</div>
  <div class="small-note" style="font-size:9px;">Chưa có dữ liệu inventory vCenter để đối chiếu — đồng bộ vCenter trước khi xuất báo cáo.</div></div>"""
    scope_txt = f"<b>Phạm vi cần backup:</b> {esc(cov['scopeLabel'])}. " if cov.get("scopeActive") else ""
    out_txt = f", {vn(cov['outOfScope'], 0)} VM ngoài phạm vi" if cov.get("scopeActive") else ""
    donut = svg_donut([{"label": "Có backup", "value": cov["protected"], "color": OUT_COLORS["success"]},
                       {"label": "Có job nhưng lỗi", "value": cov["failing"], "color": OUT_COLORS["partial"]},
                       {"label": "Chưa backup", "value": cov["unprotected"], "color": OUT_COLORS["failed"]}],
                      size=118, center_label=f"{vn(cov['pct'], 0)}%", center_sub="có backup")
    leg = "".join(f'<span class="donut-leg"><span class="dot" style="background:{c}"></span>{t}: <b>{vn(v, 0)}</b></span>'
                  for c, t, v in [(OUT_COLORS["success"], "Có backup", cov["protected"]), (OUT_COLORS["partial"], "Có job nhưng lỗi", cov["failing"]),
                                  (OUT_COLORS["failed"], "Chưa backup", cov["unprotected"])])
    rows = [[esc(c["vcenterKey"]), esc(c["cluster"]), vn(c["total"], 0), vn(c["protected"], 0), vn(c["failing"], 0),
             f'<b style="color:{COLORS["crit"]}">{vn(c["unprotected"], 0)}</b>' if c["unprotected"] else "0", vn(c["pct"]) + "%"] for c in cov["byCluster"]]
    return f"""
  <div class="section">
    <div class="section-title"><span class="sec-num">5</span>Độ phủ backup máy ảo</div>
    <div class="section-sub">{scope_txt}Đối chiếu {vn(cov['total'], 0)} VM đang chạy {'trong phạm vi' if cov.get('scopeActive') else 'trong inventory vCenter'} với client NetBackup (theo tên VM, hostname guest hoặc IP).
    Có backup = thành công trong {th['coverage_days']} ngày. Không tính {vn(cov['poweredOff'], 0)} VM đang tắt và {vn(cov['excluded'], 0)} VM loại trừ theo tên{out_txt}.</div>
    <div class="chart-row">
      <div class="chart-card" style="flex:0 0 34%;display:flex;gap:8px;align-items:center;">{donut}<div class="donut-legend">{leg}</div></div>
      <div style="flex:1;">{_table(["vCenter", "Cluster", "VM", "Có backup", "Lỗi", "Chưa backup", "Độ phủ"], rows)}</div>
    </div>
    <div class="small-note">Danh sách VM chưa backup: Phụ lục B.</div>
  </div>"""


def _storage(r: Dict[str, Any]) -> str:
    th = r["thresholds"]
    rows = [[f"<b>{esc(s['name'])}</b>", esc(s["type"] or "—"), esc(s["state"] or "—"), vn(s["totalTB"], 1), vn(s["usedTB"], 1), vn(s["freeTB"], 1),
             vn(s["usedPct"], 1) + "%" if s["usedPct"] is not None else "—",
             (("+" if (s["growthTBPerDay"] or 0) >= 0 else "") + vn(s["growthTBPerDay"], 2)) if s["growthTBPerDay"] is not None else "—",
             ("> 1 năm" if s["daysToFull"] > 365 else vn(s["daysToFull"], 0)) if s["daysToFull"] is not None else "—", _pill(s["statusLabel"], s["status"])] for s in r["storage"]]
    tr = r["storageTrend"]
    chart = ""
    if len(tr["dates"]) >= 2:
        series = [{"name": s["name"], "color": POOL_COLORS[i % len(POOL_COLORS)], "values": s["values"]} for i, s in enumerate(tr["series"])]
        chart = (f'<div class="chart-card" style="margin-top:8px;"><div class="chart-card-title">Mức dùng disk pool 30 ngày (%)</div>'
                 f'{svg_line_chart(tr["dates"], series, width=690, height=170, threshold=th["storage_crit_pct"], threshold_label="Nghiêm trọng", unit="%")}'
                 f'{_legend([(x["color"], x["name"]) for x in series])}</div>')
    return f"""
  <div class="section">
    <div class="section-title"><span class="sec-num">6</span>Dung lượng lưu trữ backup</div>
    <div class="section-sub">Cảnh báo từ {vn(th['storage_warn_pct'], 0)}%, nghiêm trọng từ {vn(th['storage_crit_pct'], 0)}% hoặc khi dự kiến chạm ngưỡng high-water trong {th['storage_days_warn']} ngày (xu hướng tuyến tính 30 ngày).</div>
    {_table(["Disk pool", "Loại", "Trạng thái", "Tổng (TB)", "Đã dùng", "Còn trống", "% dùng", "TB/ngày", "Ngày tới HWM", "Đánh giá"], rows)}
    {chart}
  </div>"""


def _size_gb(gb: Optional[float]) -> str:
    """GB → "512,4 GB" / "1,2 TB" (vi-VN, same as the web)."""
    if gb is None:
        return "—"
    return f"{vn(gb / 1024, 1)} TB" if gb >= 1024 else f"{vn(gb, 1)} GB"


def _size_bar(v: float, mx: float) -> str:
    """Relative bar against the largest row of the table (series colour: a size, not a status)."""
    w = max(2.0, min(100.0, v * 100.0 / mx)) if mx else 0
    return (f'<div style="height:4px;margin-top:2px;background:{COLORS["track_bg"]};border-radius:2px;">'
            f'<div style="width:{w:.1f}%;height:4px;background:{COLORS["series1"]};border-radius:2px;"></div></div>')


def _sizes(r: Dict[str, Any], top: int = 10) -> str:
    z = r.get("sizeStats") or {}
    by_size, by_total = (z.get("bySize") or [])[:top], (z.get("byTotal") or [])[:top]
    if not by_size:
        return """
  <div class="section"><div class="section-title"><span class="sec-num">7</span>Máy chủ dung lượng lớn nhất &amp; backup nhiều nhất</div>
  <div class="small-note" style="font-size:9px;">Chưa có job backup thành công trong kỳ.</div></div>"""
    mx_s = max(x["sizeGB"] or 0 for x in by_size)
    mx_t = max(x["totalGB"] or 0 for x in by_total) if by_total else 0
    name = lambda x: f"<b>{esc(x['vm'] or x['client'])}</b>" + (f'<div class="small-note">client {esc(x["client"])}</div>'
                                                             if x["vm"] and x["vm"].lower() != str(x["client"]).lower() else "")
    rows1 = [[vn(i + 1, 0), name(x), f"<b>{_size_gb(x['sizeGB'])}</b>{_size_bar(x['sizeGB'] or 0, mx_s)}",
              f"Full {_t(x['sizeAt'])}" if x["sizeBasis"] == "full" else "Job lớn nhất",
              f"{_size_gb(x['vmDiskUsedGB'])} / {_size_gb(x['vmDiskProvGB'])}" if x["vmDiskUsedGB"] is not None else "—",
              esc(", ".join(x["policies"][:2]) or "—")] for i, x in enumerate(by_size)]
    rows2 = [[vn(i + 1, 0), name(x), f"<b>{_size_gb(x['totalGB'])}</b>{_size_bar(x['totalGB'] or 0, mx_t)}", vn(x["jobs"], 0),
              f"{_size_gb(x['largestJob']['gb'])} · {esc(x['largestJob']['schedule'] or '—')} · {_t(x['largestJob']['startTime'])}"]
             for i, x in enumerate(by_total)]
    days = r["period"]["days"]
    return f"""
  <div class="section">
    <div class="section-title"><span class="sec-num">7</span>Máy chủ dung lượng lớn nhất &amp; backup nhiều nhất</div>
    <div class="section-sub">{vn(z.get('clients'), 0)} máy chủ có backup thành công trong {days} ngày, tổng <b>{_size_gb(z.get('totalGB'))}</b>;
    10 máy chủ lớn nhất chiếm <b>{vn(z.get('top10SharePct'))}%</b>. Dung lượng = bản Full thành công gần nhất trong kỳ (ước tính dữ liệu cần backup);
    chưa có Full thì lấy job thành công lớn nhất. Đĩa VM lấy từ vCenter khi khớp tên / IP.</div>
    <div class="chart-card-title" style="margin-top:4px;">Top {len(by_size)} máy chủ theo dung lượng</div>
    {_table(["#", "Máy chủ", "Dung lượng", "Căn cứ", "Đĩa VM dùng / cấp", "Policy"], rows1, widths=["5%", "24%", "18%", "15%", "18%", "20%"])}
    <div class="chart-card-title" style="margin-top:8px;">Top {len(by_total)} máy chủ theo dữ liệu đã backup trong kỳ</div>
    {_table(["#", "Máy chủ", "Đã backup", "Số job", "Job lớn nhất"], rows2, widths=["5%", "30%", "20%", "9%", "36%"])}
    <div class="small-note">Danh sách đầy đủ (top 50): sheet “Dung lượng” trong file Excel.</div>
  </div>"""


def _policies(r: Dict[str, Any]) -> str:
    rows = [[f"<b>{esc(p['name'])}</b>", esc(p["policyType"] or "—"), "Bật" if p["active"] else ("Tắt" if p["active"] is False else "—"),
             vn(p["clients"], 0), _t(p["lastRunAt"]), vn(p["jobs"], 0), vn(p["failed"], 0) if p["failed"] else "0",
             (vn(p["successRate"]) + "%") if p["successRate"] is not None else "—", _pill(p["statusLabel"], p["status"])] for p in r["policies"]]
    return f"""
  <div class="section">
    <div class="section-title"><span class="sec-num">8</span>Policy backup</div>
    <div class="section-sub">Policy đang bật mà không có job trong 48 giờ được đánh giá “Không chạy”. Số client của policy VMware lấy theo VM thực tế được backup (client chọn theo query).</div>
    {_table(["Policy", "Loại", "Hoạt động", "Client", "Chạy gần nhất", "Job", "Lỗi", "Tỷ lệ", "Đánh giá"], rows)}
  </div>"""


def _findings(r: Dict[str, Any]) -> str:
    rows = [[_pill(SEV_LABEL[f["severity"]], SEV_CLS[f["severity"]]), esc(f["area"]),
             f"<b>{esc(f['title'])}</b>" + (f'<div class="decision-action">{esc(f["detail"])}</div>' if f["detail"] else ""),
             esc(f["action"])] for f in r["findings"]]
    return f"""
  <div class="section">
    <div class="section-title"><span class="sec-num">9</span>Phát hiện &amp; khuyến nghị</div>
    {_table(["Mức độ", "Hạng mục", "Phát hiện", "Khuyến nghị"], rows, cls="decision-table", widths=["12%", "13%", "40%", "35%"])}
  </div>"""


def _criteria(r: Dict[str, Any], servers: List[Dict[str, Any]]) -> str:
    th = r["thresholds"]
    win = f"{th.get('fixed_window_start', '20:00')}–{th.get('fixed_window_end', '04:00')}"
    if th.get("schedule_mode") == "fixed":
        src = f"khung cố định {win} mỗi đêm cho mọi policy"
    else:
        src = f"đọc từ schedule của policy NetBackup (policy không suy ra được lịch: khung {win} mỗi đêm)"
    if any(x.get("source") == "manual" for x in (r.get("schedule") or {}).get("rules", [])):
        src += ", lịch thủ công / Excel được ưu tiên cho policy đã gán"
    items = [
        f"Tỷ lệ thành công = (thành công + thành công một phần) / job backup đã kết thúc trong kỳ; mục tiêu ≥ {vn(th['success_target_pct'], 0)}%, nghiêm trọng khi dưới {vn(th['success_crit_pct'], 0)}%.",
        f"RPO client theo lịch của policy (mỗi đêm ≈ 1 ngày + cửa sổ + ân hạn); policy không có lịch: ≤ {vn(th['rpo_hours'], 0)} giờ. Nghiêm trọng khi quá thêm {vn(th['rpo_crit_hours'] - th['rpo_hours'], 0)} giờ hoặc lỗi liên tiếp ≥ {th['consecutive_fail']} lần.",
        f"Job chạy quá {vn(th['long_running_hours'], 0)} giờ hoặc chờ quá {vn(th['queued_hours'], 0)} giờ.",
        f"Lịch backup: {src}; "
        f"mỗi đêm tính từ {th['backup_day_cutoff_hour']}:00 đến trước {th['backup_day_cutoff_hour']}:00 hôm sau; trễ khi xong sau giờ kết thúc + {th['schedule_grace_minutes']} phút; "
        f"RPO của client theo lịch hệ thống (hằng đêm ≈ 1 ngày + cửa sổ + ân hạn).",
        f"Disk pool: cảnh báo {vn(th['storage_warn_pct'], 0)}%, nghiêm trọng {vn(th['storage_crit_pct'], 0)}% hoặc chạm high-water trong {th['storage_days_warn']} ngày.",
        f"Độ phủ VM: VM đang chạy có bản backup thành công trong {th['coverage_days']} ngày; loại trừ VM có tên chứa “{esc(th['coverage_exclude'])}”"
        + (f"; chỉ tính hệ thống trong phạm vi cần backup: {esc(r['coverage'].get('scopeLabel'))}." if r["coverage"].get("scopeActive") else "."),
    ]
    src = "; ".join(f"{esc(s['name'])} ({esc(s['host'])}) — đồng bộ {_t(s['lastSyncAt'], '%H:%M %d/%m/%Y')}" + (" · dữ liệu demo" if s.get("demo") else "")
                    for s in servers) or "—"
    return f"""
  <div class="section">
    <div class="section-title"><span class="sec-num">10</span>Tiêu chí đánh giá &amp; nguồn dữ liệu</div>
    <ul class="brief-list">{''.join(f'<li>{x}</li>' for x in items)}</ul>
    <div class="assumption-note">Nguồn: REST API của hệ thống backup qua tài khoản chỉ đọc — {src}. Inventory VM: lần đồng bộ vCenter gần nhất.</div>
  </div>"""


def _appendix(r: Dict[str, Any]) -> str:
    jobs = r["failedJobs"][:300]
    jrows = [[esc(str(j["jobId"])), _t(j["startTime"]), esc(j["client"] or "—"), esc(j.get("ip") or "—"), esc(j["policy"] or "—"),
              esc(j["schedule"] or "—"),
              f"<b>{j['status']}</b>", esc(j["statusText"])] for j in jobs]
    cov = r["coverage"]
    vrows = [[esc(v["vm"]), esc(v["vcenterKey"] or "—"), esc(v["cluster"] or "—"), esc(v.get("ip") or "—"), vn(v.get("vcpu"), 0),
              vn(v.get("ramGB"), 0), vn(v.get("diskGB"), 0)] for v in (cov.get("unprotectedVms") or [])[:400]] if cov.get("available") else []
    return f"""
  <div class="section">
    <div class="section-title">Phụ lục A. Job backup lỗi trong kỳ ({vn(len(r['failedJobs']), 0)} job{', hiển thị 300 job gần nhất' if len(r['failedJobs']) > 300 else ''})</div>
    {_table(["Job ID", "Bắt đầu", "Client", "IP", "Policy", "Lịch", "Mã", "Mô tả"], jrows, cls="appendix-table",
            widths=["8%", "10%", "17%", "11%", "16%", "12%", "6%", "20%"])}
  </div>
  <div class="section">
    <div class="section-title">Phụ lục B. VM đang chạy chưa có backup ({vn(len(cov.get('unprotectedVms') or []), 0)} VM)</div>
    {_table(["VM", "vCenter", "Cluster", "IP", "vCPU", "RAM (GB)", "Disk (GB)"], vrows, cls="appendix-table")}
  </div>"""


def _css() -> str:
    return f"""
.sec-num {{ display:inline-block; min-width:16px; height:16px; line-height:16px; border-radius:3px; background:{COLORS['primary']}; color:#fff; font-size:9px; text-align:center; margin-right:6px; padding:0 3px; }}
.chart-row {{ display:flex; gap:12px; align-items:flex-start; }}
.num-table td:not(:first-child), .num-table th:not(:first-child) {{ text-align:right; }}
.rec-cell {{ background:{COLORS['surface']}; border:1px solid {COLORS['divider']}; border-radius:5px; padding:5px 7px; }}
.rec-label {{ font-size:7.4px; font-weight:700;   color:{COLORS['muted']}; margin-bottom:2px; }}
.decision-action {{ color:{COLORS['muted']}; font-size:7.8px; margin-top:1px; line-height:1.4; }}
.appendix-table th, .appendix-table td {{ font-size:7.6px; padding:3px 5px; }}
.appendix-table td {{ overflow-wrap:anywhere; }}
.meta-row {{ margin-bottom:8px; }}
.sched-grid th, .sched-grid td {{ font-size:7.6px; padding:3px 3px; }}
"""


def render_backup_html(r: Dict[str, Any], servers: List[Dict[str, Any]], scope_label: str,
                       logo_data_url: Optional[str] = None, appendix: bool = True) -> str:
    generated = _now_str()
    logo = f'<img class="cover-logo" src="{logo_data_url}" alt="logo"/>' if logo_data_url else ""
    p = r["period"]
    body = (_summary(r) + _daily(r) + _schedule(r) + _failures(r) + _clients(r) + _coverage(r) + _storage(r) + _sizes(r) + _policies(r)
            + _findings(r) + _criteria(r, servers) + (_appendix(r) if appendix else ""))
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{_base_css('Báo cáo hiện trạng backup', generated)}{_exec_visual_css()}{_css()}</style></head>
<body>
  <div class="cover-header">
    <div>
      <div class="eyebrow">Infrastructure Capacity Ops · Backup · {esc(scope_label)} · {esc(generated.split(' ')[-1])}</div>
      <div class="cover-title" style="margin-bottom:6px;">Báo cáo hiện trạng Backup</div>
      <div class="meta-row"><span>Kỳ báo cáo: <b>{_t(p['from'], '%d/%m/%Y')} – {_t(p['to'], '%d/%m/%Y')}</b> ({p['days']} ngày)</span>
        <span>Phạm vi: <b>{esc(scope_label)}</b></span><span>Lập lúc: <b>{esc(generated)}</b></span></div>
    </div>
    {logo}
  </div>
  {body}
</body></html>"""


def build_backup_pdf(*args, **kwargs) -> bytes:
    return html_to_pdf_bytes(render_backup_html(*args, **kwargs))


# ---------------------------------------------------------------------------
# Executive report (B-03): three full A4 sheets. Wording: .vibe/tasks/B-01-copy.md; every number comes from `backup.brief.backup_brief`.
# Layout follows `report_pdf.render_executive_html`: each sheet is planned in mm (estimates below), the room it has left is shared out as
# extra height of its blocks (`_share`), and a block of another sheet moves up when the caps cannot take the rest (`_compose`).
# ---------------------------------------------------------------------------
class _Block(NamedTuple):
    nat: float                                  # natural height, mm (estimate)
    cap: float                                  # most it may grow, mm
    draw: Callable[[float], str]                # html given the extra height it was granted
    pages: Tuple[int, ...] = (1, 2, 3)          # sheets it may stand on (pool blocks)
    eager: bool = False                         # joins the sheet whenever it fits (otherwise only when the caps leave room)


_TOL_MM = 6.0
_ROW_MM = 6.4                                   # a one-line table / bar row
_LEVEL_PILL = {"crit": "crit", "bad": "bad", "warn": "warn", "ok": "ok"}
_NA_TEXT = "CHƯA ĐỦ DỮ LIỆU"
GLOSSARY = [
    ("RPO", "Mất tối đa bao nhiêu giờ dữ liệu khi có sự cố. Mỗi mức quan trọng có một RPO."),
    ("RTO", "Thời gian khôi phục tối đa cho phép."),
    ("Bản WORM", "Bản backup không xoá hoặc sửa được, chống mã độc tống tiền."),
    ("Job", "Một lần chạy backup. Thành công một phần vẫn tính là thành công."),
    ("Độ phủ", "Tỷ lệ VM đang chạy có backup thành công trong {coverage_days} ngày."),
    ("Bản sao sang kho dự phòng", "Bản backup sao thêm sang kho khác, để còn dữ liệu khi kho chính hỏng."),
    ("Ngưỡng đầy", "Mức kho tự dọn bản cũ (khoảng 98%). Gần ngưỡng này, backup mới dễ lỗi."),
    ("Diễn tập khôi phục", "Khôi phục thử một hệ thống để chứng minh bản backup dùng được."),
]


def vms_without_system(db, vms: List[Dict[str, Any]], th, scope: Optional[List[Dict[str, Any]]] = None) -> int:
    """Running VMs of the backup coverage (in scope, not excluded by name) that belong to no system: the `no_system` argument of
    `backup.brief.backup_brief`. `vms` = the inventory rows the coverage used (Owner filter applied)."""
    import json
    from .backup.analysis import in_scope
    from .cmdb.models import Ci
    from .owners.models import SystemMember
    members = {(json.loads(a or "{}").get("vcenterKey") or "", n)
               for n, a in db.query(Ci.name, Ci.attrs).join(SystemMember, SystemMember.ci_id == Ci.id).filter(Ci.status == "active")}
    excl = [x.strip().lower() for x in (th.coverage_exclude or "").split(",") if x.strip()]
    return sum(1 for v in vms if v.get("isPoweredOn") and in_scope(v, scope) and not any(e in (v.get("vm") or "").lower() for e in excl)
               and ((v.get("vcenterKey") or ""), v.get("vm")) not in members)


def backup_exec_facts(brief: Dict[str, Any]) -> Dict[str, Any]:
    """Facts for the AI box of the Executive report (`ai_tasks.summarize`): the same words and numbers the report prints."""
    return {"tong_quan": brief["headline"], "trang_thai": brief["level"], "quyet_dinh": brief["decisionLine"],
            "chi_so": [{"ten": s["label"], "gia_tri": s["value"], "ghi_chu": s["sub"]} for s in brief["stats"]],
            "de_xuat": [{"tieu_de": p["title"], "tinh_hinh": p["meaning"], "hanh_dong": p["action"], "han": p["timeframe"],
                         "can_quyet": p["needsDecision"]} for p in brief["proposals"]],
            "con_lai": brief["moreCount"], "thieu_du_lieu": brief["emptyReasons"]}


def _lv(level: Optional[str]) -> Dict[str, str]:
    cls = _LEVEL_PILL.get(level or "", "na")
    return {"text": LEVEL_TEXT.get(cls, _NA_TEXT), "cls": cls}


def _glyph_word(cls: str) -> str:
    from .report_pdf import _level_glyph
    return f'{_level_glyph(cls, 9)} <span style="font-size:7px;font-weight:600">{esc(LEVEL_TEXT.get(cls, ""))}</span>'


def _pad_cell(extra_mm: float, n: int) -> str:
    """Row padding that shares `extra_mm` of height out over `n` rows."""
    return f' style="padding-top:{extra_mm / max(n, 1) / 2 + 1.1:.2f}mm;padding-bottom:{extra_mm / max(n, 1) / 2 + 1.1:.2f}mm"'


def _table_html(head: List[str], rows: List[List[str]], extra_mm: float = 0.0, widths: Optional[List[str]] = None,
                num_cols: Tuple[int, ...] = ()) -> str:
    td = _pad_cell(extra_mm, len(rows))
    ths = "".join(f'<th{f" style=width:{widths[i]}" if widths else ""}>{h}</th>' for i, h in enumerate(head))
    trs = "".join("<tr>" + "".join(f'<td{td}{" class=n" if i in num_cols else ""}>{c}</td>' for i, c in enumerate(r)) + "</tr>" for r in rows)
    return f'<table><thead><tr>{ths}</tr></thead><tbody>{trs}</tbody></table>'


def _table_tile(title: str, head: List[str], rows: List[List[str]], extra_mm: float = 0.0, note: str = "",
                widths: Optional[List[str]] = None, num_cols: Tuple[int, ...] = ()) -> str:
    return (f'<div class="section"><div class="section-title">{esc(title)}</div>'
            f'{_table_html(head, rows, extra_mm, widths, num_cols)}{note}</div>')


def _bar_cell(pct: float, cls: str, marks: Tuple[float, ...] = ()) -> str:
    """HTML bar (0-100) filled in the colour of `cls`; `marks` = vertical lines (e.g. warning / critical thresholds)."""
    col = COLORS[STATUS_COLOR[cls][0]]
    ticks = "".join(f'<div style="position:absolute;top:-1px;left:{m:.1f}%;width:1.2px;height:8px;background:{COLORS["ink"]}"></div>' for m in marks)
    return (f'<div style="position:relative;height:6px;background:{COLORS["track_bg"]};border-radius:3px">'
            f'<div style="width:{max(0.0, min(100.0, pct)):.1f}%;height:6px;background:{col};border-radius:3px"></div>{ticks}</div>')


def _bar_rows(rows: List[Dict[str, Any]], extra_mm: float, marks: Tuple[float, ...] = (), cols: Tuple[str, str, str] = ("27%", "43%", "30%")) -> str:
    """Rows of name | bar | glyph + figure (`rows`: name, sub, pct, cls, text)."""
    pad = _pad_cell(extra_mm, len(rows))[len(' style="'):-1]
    body = "".join(
        f'<tr><td style="width:{cols[0]};overflow-wrap:anywhere;{pad}"><b>{esc(r["name"])}</b>'
        + (f'<div class="small-note" style="margin:0">{esc(r["sub"])}</div>' if r.get("sub") else "") + "</td>"
        f'<td style="width:{cols[1]};{pad}">{_bar_cell(r["pct"], r["cls"], marks)}</td>'
        f'<td style="width:{cols[2]};{pad}">{_glyph_word(r["cls"])}<div class="small-note" style="margin:0">{esc(r["text"])}</div></td></tr>' for r in rows)
    return f'<table class="bar-rows"><tbody>{body}</tbody></table>'


def _svg_flow(v: Dict[str, Any], level: str, width: int = 640) -> str:
    """'VM được bảo vệ thế nào': running VMs → with backup → without backup (level colour, glyph + word), and the same split as one bar."""
    from .report_pdf import _STATUS_GLYPH
    total, prot, unprot, fail = v["total"], v["protected"], v["unprotected"], v.get("failing") or 0
    pct = lambda x: f"{vn(x * 100.0 / total, 0)}%" if total else "—"          # noqa: E731
    bw, gap, h = (width - 2 * 36) / 3, 36, 66
    cls = level if level in STATUS_COLOR else "ok"
    fg, bg = COLORS[STATUS_COLOR[cls][0]], COLORS[STATUS_COLOR[cls][1]]
    boxes = [("Đang chạy", total, "100% VM trong phạm vi", COLORS["surface"], COLORS["border"], None),
             ("Có backup trong 7 ngày", prot, f"{pct(prot)} VM đang chạy", COLORS["surface"], COLORS["border"], None),
             ("Chưa có backup", unprot, (f"{pct(unprot)} VM đang chạy" + (f" · lỗi gần đây {vn(fail, 0)}" if fail else "")), bg, fg, cls)]
    p = [f'<svg width="{width}" height="104" viewBox="0 0 {width} 104" {FONT}>']
    for i, (label, n, sub, fill, stroke, lcls) in enumerate(boxes):
        x = i * (bw + gap)
        p.append(f'<rect x="{x:.1f}" y="1" width="{bw:.1f}" height="{h}" rx="5" fill="{fill}" stroke="{stroke}" stroke-width="1.2"/>'
                 f'<text x="{x + 10:.1f}" y="17" font-size="8.4" font-weight="700" fill="{COLORS["muted"]}">{esc(label)}</text>'
                 f'<text x="{x + 10:.1f}" y="43" font-size="23" font-weight="800" fill="{COLORS["ink"]}">{vn(n, 0)}</text>'
                 f'<text x="{x + 10:.1f}" y="59" font-size="7.8" fill="{COLORS["muted"]}">{esc(sub)}</text>')
        if lcls:
            p.append(f'<g transform="translate({x + bw - 84:.1f},32) scale(.5)" fill="none" stroke="{COLORS["ink"] if lcls == "warn" else fg}" stroke-width="2.6" '
                     f'stroke-linecap="round" stroke-linejoin="round">{_STATUS_GLYPH[lcls]}</g>'
                     f'<text x="{x + bw - 69:.1f}" y="42" font-size="7.6" font-weight="700" fill="{COLORS["ink"]}">{esc(LEVEL_TEXT[lcls])}</text>')
        if i:
            ax = x - gap + 6
            p.append(f'<path d="M{ax:.1f} {1 + h / 2:.1f} H{ax + 20:.1f} M{ax + 14:.1f} {h / 2 - 5:.1f} L{ax + 20:.1f} {1 + h / 2:.1f} L{ax + 14:.1f} {h / 2 + 7:.1f}" '
                     f'fill="none" stroke="{COLORS["muted"]}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>')
    x = 0.0
    for key, n, label in (("success", prot, "Có backup"), ("partial", fail, "Có job nhưng lỗi"), ("failed", unprot, "Chưa có backup")):
        w = width * n / total if total else 0
        if w > 0:
            p.append(f'<rect x="{x:.1f}" y="78" width="{max(w, 1.5):.1f}" height="9" fill="{OUT_COLORS[key]}"/>')
            x += w
    lx = 0.0
    for key, label in (("success", "Có backup"), ("partial", "Có job nhưng lỗi"), ("failed", "Chưa có backup")):
        p.append(f'<rect x="{lx:.1f}" y="95" width="7" height="7" fill="{OUT_COLORS[key]}"/>'
                 f'<text x="{lx + 10:.1f}" y="101.5" font-size="7.2" fill="{COLORS["muted"]}">{label}</text>')
        lx += 16 + len(label) * 4.2
    p.append("</svg>")
    return "".join(p)


def _system_ratio_level(x: int, n: int) -> str:
    return "ok" if x == n else "crit" if x == 0 else "bad"


def _svg_system_bars(c: Dict[str, int], width: int = 640) -> str:
    """Three independent bars (each counts systems of level 1-2): within RPO · with a WORM copy · drilled within 12 months."""
    from .report_pdf import _STATUS_GLYPH
    n = c["n"]
    rows = (("Đạt RPO", c["rpoOk"]), ("Có bản WORM", c["worm"]), ("Diễn tập trong 12 tháng", c["drill"]))
    lw, tw = 160, width - 160 - 130
    p = [f'<svg width="{width}" height="{len(rows) * 22}" viewBox="0 0 {width} {len(rows) * 22}" {FONT}>']
    for i, (label, x) in enumerate(rows):
        y, cls = i * 22 + 3, _system_ratio_level(x, n)
        col = COLORS[STATUS_COLOR[cls][0]]
        fg = COLORS["ink"] if cls == "warn" else col
        w = tw * x / n
        p.append(f'<text x="{lw - 8}" y="{y + 10}" text-anchor="end" font-size="8.6" font-weight="600" fill="{COLORS["ink"]}">{esc(label)}</text>'
                 f'<rect x="{lw}" y="{y}" width="{tw}" height="14" rx="3" fill="{COLORS["surface2"]}"/>'
                 + (f'<rect x="{lw}" y="{y}" width="{max(w, 2):.1f}" height="14" rx="3" fill="{col}"/>' if x else "")
                 + f'<g transform="translate({lw + tw + 8},{y + 1}) scale(.5)" fill="none" stroke="{fg}" stroke-width="2.6" stroke-linecap="round" '
                   f'stroke-linejoin="round">{_STATUS_GLYPH[cls]}</g>'
                   f'<text x="{lw + tw + 24}" y="{y + 10.5}" font-size="9" font-weight="800" fill="{COLORS["ink"]}">{x}/{n} '
                   f'<tspan font-size="6.6" font-weight="600">{esc(LEVEL_TEXT[cls])}</tspan></text>')
    p.append("</svg>")
    return "".join(p)


def _system_row(s: Dict[str, Any]) -> List[str]:
    if s["unprotected"]:
        backup = f'{vn(s["unprotected"], 0)}/{vn(s["vms"], 0)} VM chưa có backup'
    elif s["hoursSince"] is not None:
        backup = f'Bản gần nhất {vn(s["hoursSince"], 0)} giờ trước / RPO {vn(s["rpoHours"], 0)} giờ'
    else:
        backup = "—"
    flags = [x for x in ("chưa có bản WORM" if not s["worm"] else "", "quá hạn diễn tập" if not s["drillOk"] else "") if x]
    return [f'<b>{esc(s["name"])}</b><div class="small-note" style="margin:0">Mức {s["criticality"]}</div>',
            esc(backup) + (f'<div class="small-note" style="margin:0">{esc(", ".join(flags))}</div>' if flags else ""), _pill(LEVEL_TEXT[s["level"]], s["level"])]


def _systems_block(b: Dict[str, Any], max_rows: int) -> _Block:
    s = b["systems"]
    title = "Hệ thống quan trọng (mức 1–2)"
    defs = '<div class="small-note">RPO: mất tối đa bao nhiêu giờ dữ liệu. Bản WORM: không xoá hoặc sửa được, chống mã độc tống tiền.</div>'
    if not s["items"]:
        msg = f'<div style="font-size:9.4px;padding:4px 0">{esc(s["empty"] or "")}</div>'
        return _Block(_SEC_MM + 14, 70.0, lambda x: _tile(title, msg, x, "", defs))
    unsafe = [i for i in s["items"] if not (i["rpoOk"] and i["worm"] and i["drillOk"] and i["level"] == "ok")]
    safe = [i for i in s["items"] if i not in unsafe]
    shown = unsafe[:max_rows]
    rows = [_system_row(i) for i in shown]
    rest = []
    if len(unsafe) > len(shown):
        rest.append(f'Còn {len(unsafe) - len(shown)} hệ thống cần xử lý ở bản Kỹ thuật.')
    if safe:
        names = ", ".join(i["name"] for i in safe[:3]) + (f" và {len(safe) - 3} hệ thống khác" if len(safe) > 3 else "")
        rest.append(f'{len(safe)} hệ thống an toàn: {names}.')
    fig_nat = _svg_mm(_svg_system_bars(s["counts"]))
    rows_mm = 6 + len(rows) * 9.0
    note = defs + "".join(f'<div class="small-note">{esc(t)}</div>' for t in rest)
    nat = _SEC_MM + fig_nat + 4 + rows_mm + 3 + 3.6 * (1 + len(rest))

    def draw(x: float) -> str:
        fig, left = _scaled(lambda w: _svg_system_bars(s["counts"], w), x * 0.4, 1.3)
        table = _table_html(["Hệ thống", "Bản backup", "Mức"], rows, left + x * 0.6, ["26%", "50%", "24%"]) if rows else ""
        return (f'<div class="section"><div class="section-title">{esc(title)}</div>'
                f'<div class="section-sub">Mỗi thanh đếm số hệ thống, không cộng dồn.</div><div class="panel">{fig}</div>'
                f'<div style="margin-top:5px">{table}</div>{note}</div>')
    return _Block(nat, 60.0, draw)


def _head_block(b: Dict[str, Any], scope_label: str, days: int, generated: str, logo: str, tiles: str) -> _Block:
    lv = _lv(b["level"])
    pill = status_pill(lv if b["level"] != "empty" else {"text": _NA_TEXT, "cls": "na"})
    notes = [t for t in b["emptyReasons"] if t != b["systems"]["empty"] and t.rstrip(".") not in b["headline"]]
    extra = "".join(f'<div class="small-note">{esc(t)}</div>' for t in notes)
    mm = 43.0 + 3.6 * -(-len(b["decisionLine"]) // 125) + (5.0 if len(b["headline"]) > 78 else 0) + 3.6 * len(notes)
    html = f"""<div class="cover-header">
    <div><div class="cover-title">Báo cáo Backup — Điều hành</div>
    <div class="cover-sub">Tóm tắt cho lãnh đạo · {esc(scope_label)} · {days} ngày · {esc(generated.split(' ')[-1])}</div></div>{logo}
  </div>
  <div class="exec-brief {lv['cls']}">
    <div class="exec-brief-head">{pill}</div>
    <div class="exec-brief-headline">{esc(b['headline'])}</div>
    <div class="exec-brief-decision">{esc(b['decisionLine'])}</div>
  </div>{tiles}{extra}"""
    return _Block(mm, 0.0, lambda x: html)


def _tiles(b: Dict[str, Any]) -> str:
    tiles = []
    for s in b["stats"]:
        sub = s["sub"] if s["period"] in s["sub"] else f'{s["sub"]} · {s["period"]}'
        if s["scopeAll"] and b["scopeAllLabel"]:
            sub += f' · {b["scopeAllLabel"]}'
        tiles.append({"label": s["label"], "value": s["value"], "sub": sub, "cls": s["level"] or "na"})
    return _exec_tiles_html(tiles)


def _vm_block(b: Dict[str, Any]) -> _Block:
    v, title = b["vmFigure"], "VM được bảo vệ thế nào"
    if v["total"] is None:
        msg = f'<div style="font-size:9.4px;padding:4px 0">{esc(NO_VM_TEXT)}</div>'
        return _Block(_SEC_MM + 12, 40.0, lambda x: _tile(title, msg, x))
    level = b["stats"][0]["level"] or "ok"
    line = (f'<div class="small-note">{vn(v["noSystem"], 0)} VM chưa thuộc hệ thống nào — chưa biết mức quan trọng.</div>' if v.get("noSystem") else "")
    note = '<div class="small-note">Chỉ tính VM đang chạy trong phạm vi cần backup.</div>' + line
    nat = _SEC_MM + _svg_mm(_svg_flow(v, level)) + 2 + 3.4 * (2 if line else 1)

    def draw(x: float) -> str:
        fig, left = _scaled(lambda w: _svg_flow(v, level, w), x, 1.35)
        return _tile(title, fig, left, "", note)
    return _Block(nat, 40.0, draw)


def _copy_block(b: Dict[str, Any], days: int) -> Optional[_Block]:
    r = b["copyRate"]
    if r is None:
        return None
    html = (f'<div class="panel" style="margin-top:7px"><b>{vn(r, 0)}%</b> job sao chép sang kho dự phòng thành công ({days} ngày qua).'
            f'<div style="height:5px;background:{COLORS["track_bg"]};border-radius:3px;margin-top:3px">'
            f'<div style="width:{min(100.0, r):.1f}%;height:5px;background:{COLORS["series1"]};border-radius:3px"></div></div></div>')
    return _Block(13.0, 0.0, lambda x: html)


def _trend_block(b: Dict[str, Any], rep: Dict[str, Any]) -> Optional[_Block]:
    t = b["trend"]
    if len(t) < 3:
        return None
    target = (rep.get("thresholds") or {}).get("success_target_pct") or 95.0
    series = [{"name": "Tỷ lệ thành công", "color": COLORS["series1"], "values": [x["pct"] for x in t]}]
    dates = [x["date"] for x in t]
    note = f'<div class="small-note">Vạch nét đứt: mục tiêu {vn(target, 0)}%.</div>'
    return _Block(_SEC_MM + 27 + 4 + 3.6, 45.0, lambda x: _tile(
        "Tỷ lệ job thành công theo ngày", svg_line_chart(dates, series, width=640, height=int(100 + x / 0.2646), threshold=target,
                                                       threshold_label="Mục tiêu", unit="%"), 0.0, "", note), (1, 3), True)


def _cluster_block(b: Dict[str, Any], limit: int = 10) -> Optional[_Block]:
    cl = b["details"]["byCluster"]
    if not cl:
        return None
    shown = cl[:limit]
    rows = [{"name": c["cluster"] or "—", "sub": c["vcenterKey"], "pct": c["pct"] or 0.0,
             "cls": "ok" if not c["unprotected"] else "bad" if (c["pct"] or 0) < 80 else "warn",
             "text": f'{vn(c["pct"], 0)}% · {vn(c["unprotected"], 0)} VM chưa có backup'} for c in shown]
    more = f'<div class="small-note">Còn {len(cl) - len(shown)} cụm ở bản Kỹ thuật.</div>' if len(cl) > limit else ""
    return _Block(_SEC_MM + 7 + len(rows) * 8.0 + 3.6 * bool(more), len(rows) * 6.0 + 6,
                  lambda x: _tile("Độ phủ theo cụm", _bar_rows(rows, x), 0.0, "Cụm có độ phủ thấp nhất đứng đầu.", more), (1, 2, 3))


def _scope_tag(b: Dict[str, Any], on: bool) -> str:
    return f' ({b["scopeAllLabel"]})' if on and b["scopeAllLabel"] else ""


def _cause_block(b: Dict[str, Any], limit: int = 6) -> _Block:
    d = b["details"]
    title = "Nguyên nhân lỗi" + _scope_tag(b, d["failuresScopeAll"])
    if not d["failures"]:
        msg = '<div style="font-size:9.4px;padding:4px 0">Không có job lỗi trong kỳ.</div>'
        return _Block(_SEC_MM + 12, 6.0, lambda x: _tile(title, msg, x), (1, 2, 3))
    shown = d["failures"][:limit]
    rows = [[f'<b>{esc(f["cause"])}</b>', vn(f["count"], 0), vn(f["clients"], 0), esc(f["action"])] for f in shown]
    more = f'<div class="small-note">Còn {len(d["failures"]) - len(shown)} nhóm lỗi ở bản Kỹ thuật.</div>' if len(d["failures"]) > limit else ""
    return _Block(_SEC_MM + 6 + len(rows) * 5.0 + 3.6 * bool(more), len(rows) * 8.0 + 20,
                  lambda x: _table_tile(title, ["Nguyên nhân", "Lần lỗi", "Số máy", "Việc cần làm"], rows, x, note=more,
                                        widths=["28%", "11%", "11%", "50%"], num_cols=(1, 2)), (1, 2, 3))


def _storage_block(b: Dict[str, Any], limit: int = 6) -> Optional[_Block]:
    d = b["details"]
    pools = [p for p in d["storage"] if p["usedPct"] is not None]
    if not pools:
        return None
    shown = pools[:limit]
    rows = []
    for p in shown:
        cls = p["level"] if p["level"] in STATUS_COLOR else "ok"
        dd = p["daysToFull"]
        text = f'{vn(p["usedPct"], 0)}% đã dùng' + ("" if dd is None else f' · còn ~{"hơn 1 năm" if dd > 365 else vn(dd, 0) + " ngày"} tới ngưỡng đầy')
        rows.append({"name": p["name"], "pct": p["usedPct"], "cls": cls, "text": text})
    marks = tuple(m for m in (shown[0]["warnPct"], shown[0]["critPct"]) if m)
    note = ('<div class="small-note">Vạch đen: ngưỡng cảnh báo '
            f'{vn(shown[0]["warnPct"], 0)}% và ngưỡng nghiêm trọng {vn(shown[0]["critPct"], 0)}%.</div>')
    return _Block(_SEC_MM + 7 + len(rows) * 6.2 + 3.6, len(rows) * 6.0 + 4, lambda x: _tile(
        "Kho lưu trữ backup" + _scope_tag(b, d["storageScopeAll"]), _bar_rows(rows, x, marks), 0.0, "", note), (1, 2, 3))


def _task_block(b: Dict[str, Any]) -> Optional[_Block]:
    tasks = b["details"]["ownerTasks"]
    if not tasks:
        return None
    rows = [[f'<b>{esc(t["name"])}</b>', esc(t.get("ip") or "—"), esc(t["task"])] for t in tasks]
    return _Block(_SEC_MM + 6 + len(rows) * 5.8 + 3.6, len(rows) * 6.0 + 10, lambda x: _table_tile(
        "Việc của chủ hệ thống", ["VM / máy", "IP", "Việc cần làm"], rows, x, note='<div class="small-note">Chủ hệ thống xử lý, đội backup hỗ trợ.</div>',
        widths=["36%", "20%", "44%"]), (1, 2, 3))


def _gloss_block(coverage_days: int) -> _Block:
    rows = [[f"<b>{esc(t)}</b>", esc(m.format(coverage_days=coverage_days))] for t, m in GLOSSARY]
    return _Block(_SEC_MM + 6 + len(rows) * 5.6, 90.0, lambda x: _table_tile(
        "Thuật ngữ trong báo cáo", ["Thuật ngữ", "Nghĩa"], rows, x, widths=["28%", "72%"]), (1, 2, 3))


def _systems_detail_block(b: Dict[str, Any], limit: int = 12) -> Optional[_Block]:
    items = b["systems"]["items"]
    if not items:
        return None
    shown = items[:limit]
    rows = [[f'<b>{esc(i["name"])}</b><div class="small-note" style="margin:0">Mức {i["criticality"]}</div>', f'{i["protected"]}/{i["vms"]}',
             (f'{vn(i["hoursSince"], 0)} giờ / RPO {vn(i["rpoHours"], 0)} giờ' if i["hoursSince"] is not None else "—"),
             "Có" if i["worm"] else "Chưa", "Đạt" if i["drillOk"] else "Quá hạn", _pill(LEVEL_TEXT[i["level"]], i["level"])] for i in shown]
    more = f'<div class="small-note">Còn {len(items) - len(shown)} hệ thống ở bản Kỹ thuật.</div>' if len(items) > limit else ""
    return _Block(_SEC_MM + 6 + len(rows) * 7.4 + 3.6 * bool(more), len(rows) * 6.0 + 10, lambda x: _table_tile(
        "Hệ thống quan trọng — chi tiết", ["Hệ thống", "VM có backup", "Bản gần nhất / RPO", "Bản WORM", "Diễn tập", "Mức"], rows, x, note=more,
        widths=["24%", "13%", "26%", "11%", "11%", "15%"]), (2, 3))


def _daily_block(rep: Dict[str, Any], days: int) -> Optional[_Block]:
    daily = rep.get("daily") or []
    if len(daily) < 3:
        return None
    legend = _legend([(OUT_COLORS["success"], "Thành công"), (OUT_COLORS["partial"], "Thành công một phần"), (OUT_COLORS["failed"], "Lỗi")])
    return _Block(_SEC_MM + 40 + 8, 60.0, lambda x: _tile(
        "Số job theo ngày", svg_daily_stack(daily, width=640, height=int(150 + x / 0.2646)) + legend, 0.0,
        f"{days} ngày qua. Số trên đầu cột: tỷ lệ thành công của ngày."), (1, 2, 3))


def _rpo_block(th: Dict[str, Any]) -> Optional[_Block]:
    """'RPO theo mức quan trọng' from the backup thresholds (`rpo_by_criticality`, one number of hours per level 1-4)."""
    hours = [x.strip() for x in str(th.get("rpo_by_criticality") or "").split(",") if x.strip()]
    if len(hours) != 4:
        return None
    names = ("Mức 1 — rất quan trọng", "Mức 2 — quan trọng", "Mức 3 — trung bình", "Mức 4 — thấp")
    rows = [[esc(n), f"{esc(h)} giờ", "Mỗi năm" if i < 2 else "Không bắt buộc"] for i, (n, h) in enumerate(zip(names, hours))]
    return _Block(_SEC_MM + 6 + len(rows) * 5.6, 60.0, lambda x: _table_tile(
        "RPO theo mức quan trọng", ["Mức quan trọng", "RPO", "Diễn tập khôi phục"], rows, x,
        note='<div class="small-note">Hệ thống mức 1–2 được theo dõi RPO, bản WORM và diễn tập ở trang đầu.</div>', widths=["44%", "28%", "28%"]),
        (1, 2, 3))


def _approve_block(b: Dict[str, Any]) -> Optional[_Block]:
    """'Nếu làm tất cả đề xuất': coverage, safe systems, WORM, drills and success rate before / after (goal 100 %), the store in words."""
    keys = {p["key"]: p for p in b["proposals"]}
    c = b["systems"]["counts"]
    pct = lambda x, n: round(x * 100.0 / n, 1)                                        # noqa: E731
    rows, parts = [], []
    if "cov" in keys:
        rows.append(keys["cov"]["visual"]["rows"][0])
        parts.append(f'độ phủ {vn(rows[-1]["now"], 0)}% → 100%')
    for key, label, x in (("sys", "Hệ thống an toàn", c["rpoOk"]), ("worm", "Hệ thống có bản WORM", c["worm"]), ("drill", "Hệ thống diễn tập đúng hạn", c["drill"])):
        if key in keys and c["n"]:
            rows.append({"label": label, "now": pct(x, c["n"]), "after": 100.0})
            parts.append(f'{label.lower()} {x}/{c["n"]} → {c["n"]}/{c["n"]}')
    if "fail" in keys:
        rows.append(keys["fail"]["visual"]["rows"][0])
        parts.append(f'job thành công {vn(rows[-1]["now"], 0)}% → tối đa {vn(rows[-1]["after"], 0)}%')
    if not rows:
        return None
    visual = {"kind": "computed", "better": "high", "target": 100, "rows": rows}
    store = next((p["visual"]["rows"][0] for p in b["proposals"] if p["key"] in ("store", "store_crit")), None)
    summary = "Nếu duyệt hết: " + "; ".join(parts) + "." + (f' Kho backup đã dùng {vn(store["now"], 0)}% → {vn(store["after"], 0)}% sau khi mở rộng.' if store else "")
    nat = _SEC_MM + 5 + _svg_mm(svg_as_is_to_be(visual, width=640, bar_h=11)) + 8

    def draw(x: float) -> str:
        fig, left = _scaled(lambda w: svg_as_is_to_be(visual, width=w, bar_h=11), x, 1.3)
        return _tile("Nếu làm tất cả đề xuất", fig, left, summary, '<div class="small-note">Vạch: mục tiêu. Số liệu hiện tại tính từ dữ liệu của báo cáo này.</div>')
    return _Block(nat, 90.0, draw, (2,), True)


def _cards_block(b: Dict[str, Any]) -> _Block:
    cards = []
    for p in b["proposals"]:
        scope = f' Số liệu {b["scopeAllLabel"]}.' if p["scopeAll"] and b["scopeAllLabel"] else ""
        cards.append({**p, "meaning": p["meaning"] + scope})
    head = '<div class="section" style="margin-top:0"><div class="section-title">Cần anh/chị quyết</div>'
    if not cards:
        msg = f'<div class="small-note">{esc(b["decisionLine"])}</div></div>'
        return _Block(_SEC_MM + 6, 0.0, lambda x: head + msg)
    more = f'<div class="small-note">Còn {b["moreCount"]} đề xuất ở bản Kỹ thuật.</div>' if b["moreCount"] else ""
    nat = _SEC_MM + sum(_card_mm(r) + 1.6 for r in cards) + 3.6 * bool(more)
    return _Block(nat, 40.0 * len(cards), lambda x: head + f'<div class="dc-grid">{"".join(proposal_card_html(r, x / len(cards)) for r in cards)}</div>{more}</div>')


def _compose(usable: float, fixed: List[_Block], pool: List[_Block], page: int) -> str:
    """One sheet: `fixed` blocks, then blocks of `pool` that fit (eager ones whenever they fit, the others while the caps of the sheet
    cannot take the room left); what remains of the room is shared out as extra height. Pulled blocks leave the pool."""
    blocks = list(fixed)
    while True:
        nat = sum(x.nat for x in blocks)
        share = _share(usable - nat, [x.cap for x in blocks])
        left = usable - nat - sum(share)
        # a sheet may pull a block only while what stays in the pool can still fill the last sheet
        keeps = lambda x: page == 3 or sum(y.nat + y.cap for y in pool if y is not x and 3 in y.pages) >= 0.9 * usable     # noqa: E731
        nxt = next((x for x in pool if page in x.pages and x.nat <= usable - nat and (x.eager or left > _TOL_MM) and keeps(x)), None)
        if nxt is None:
            return "".join(x.draw(e) for x, e in zip(blocks, share))
        blocks.append(nxt)
        pool.remove(nxt)


def render_backup_executive_html(brief: Dict[str, Any], rep: Dict[str, Any], dr: Optional[Dict[str, Any]], scope_label: str,
                                 logo_data_url: Optional[str] = None) -> str:
    """Executive Backup report, three full A4 sheets: 1 = summary for leadership (headline, four numbers, how VMs are protected, systems
    of level 1-2, copies, trend); 2 = 'Cần anh/chị quyết' (proposal cards + 'Nếu làm tất cả'); 3 = details (coverage by cluster, causes of
    failure, stores, work for system owners, terms). `brief` = `backup.brief.backup_brief(rep, dr, ...)`; `dr` is only the reason for an
    empty brief (already in `brief`) — kept so callers pass what they built it from. A sheet short of content pulls blocks up from the
    next one."""
    days = (rep.get("period") or {}).get("days") or 7
    generated = _now_str()
    logo = f'<img class="cover-logo" src="{esc(logo_data_url)}"/>' if logo_data_url else ""
    ai_mm = _ai_box_mm(AI_BOX.get())
    usable = SHEET_MM - _SAFE_MM
    pool: List[_Block] = [x for x in (_trend_block(brief, rep), _approve_block(brief), _cluster_block(brief), _cause_block(brief),
                                      _storage_block(brief), _task_block(brief), _systems_detail_block(brief), _daily_block(rep, days), _rpo_block(rep.get("thresholds") or {}), _gloss_block((rep.get("thresholds") or {}).get("coverage_days") or 7)) if x]
    p1 = [_head_block(brief, scope_label, days, generated, logo, _tiles(brief)), _vm_block(brief), _systems_block(brief, 3 if ai_mm else 5)]
    if (cp := _copy_block(brief, days)):
        p1.append(cp)
    s1 = _compose(usable - ai_mm, p1, pool, 1)
    s2 = _compose(usable, [_cards_block(brief)], pool, 2)
    for x in pool:
        pool[pool.index(x)] = x._replace(eager=True)
    s3 = _compose(usable, [], pool, 3)
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{_base_css('Báo cáo backup — điều hành', generated)}{_exec_visual_css()}{_exec_compact_css()}{_css_exec()}</style></head>
<body class="exec-compact">
 <div class="sheet sheet-1">{s1}</div>
 <div class="sheet sheet-2">{s2}</div>
 <div class="sheet sheet-3">{s3}</div>
</body></html>"""


def _css_exec() -> str:
    return f"""
.bar-rows {{ table-layout:fixed; }}
.bar-rows td {{ border-bottom:1px solid {COLORS['divider']}; vertical-align:middle; }}
"""
