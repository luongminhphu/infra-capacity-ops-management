"""PDF reports "Backup" (Veritas NetBackup), two views of one analysis (`backup.service.build_summary` + `dr.service.report`,
text and numbers from `backup.brief.backup_brief`):

  * Executive (`render_backup_executive_html`): three full A4 sheets for leadership.
  * Technical (`render_backup_technical_html`): summary, "Đọc báo cáo này", every proposal, the detail sections, Khôi phục & DR, appendices.

Same page format and visual language as the capacity reports (base_css / exec_visual_css, inline SVG charts, A4 portrait)."""
import math
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

from .pdf_kit import (AI_BOX, COLORS, STATUS_COLOR, Block, base_css, exec_visual_css, now_str, esc, fmt_num as vn, glyph_word, html_to_pdf_bytes, lines,
                      pad_cell, status_pill, svg_donut, svg_line_chart, table_html)
from .report_pdf import (SHEET_MM, _SAFE_MM, _SEC_MM, _ai_box_mm, _card_mm, _exec_compact_css, _exec_tiles_html, _scaled, _share,
                         _svg_mm, _tile, proposal_card_html, svg_as_is_to_be)
from .backup.analysis import fill_label
from .backup.schedule import WD_SHORT, night_label
from .backup.brief import NO_CATALOG_TEXT, NO_DR_TEXT, NO_SYSTEMS_TEXT, NO_VM_TEXT, backup_brief, ratio_level
from .report_sizing_charts import FONT, svg_hbars
from .shared.levels import LEVEL_RANK, LEVEL_TEXT
from .timeutil import to_vn_str, parse_iso_to_vn_str

SEV_CLS = {"critical": "crit", "warning": "warn", "info": "na"}
SEV_LABEL = {**{s: LEVEL_TEXT[c] for s, c in SEV_CLS.items() if c in LEVEL_TEXT}, "info": "Thông tin"}   # MASTER §3, same words as the page
OUT_COLORS = {"success": "#21A33B", "partial": "#B89717", "failed": "#B82E37"}  # status meaning: HSC sg40 / sy30 / sr40
POOL_COLORS = ["#165AB8", "#23A4B8", "#B729FE", "#898C8F", "#074B9B", "#147E8F"]  # HSC series (not status colors)


def _t(v: Any, fmt: str = "%H:%M %d/%m") -> str:
    if v is None:
        return "—"
    return parse_iso_to_vn_str(v, fmt) if isinstance(v, str) else to_vn_str(v, fmt)


def _pill(text: str, cls: str) -> str:
    """Same status mark as every report and the web (glyph + ink label; crit = solid block)."""
    from .report_pdf import status_pill
    return status_pill({"text": text, "cls": cls})


def _lvl(status: str, reason: Optional[str] = None) -> str:
    """One of the 4 levels (never the old free-text label) + the short reason under it; "na" = policy switched off."""
    note = f'<div class="small-note" style="margin:0">{esc(reason)}</div>' if reason and status not in ("ok", "na") else ""
    return _pill(LEVEL_TEXT.get(status, "Không hoạt động"), status) + note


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
def svg_daily_stack(daily: List[Dict[str, Any]], width: int = 640, height: int = 190) -> str:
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
def _daily(r: Dict[str, Any]) -> str:
    rows = [[f"{d['date'][8:10]}/{d['date'][5:7]}", vn(d["success"], 0), vn(d["partial"], 0),
             f'<b style="color:{COLORS["crit"]}">{vn(d["failed"], 0)}</b>' if d["failed"] else "0",
             vn((d["success"] + d["partial"]) * 100.0 / max(1, d["success"] + d["partial"] + d["failed"]), 1) + "%" if (d["success"] + d["partial"] + d["failed"]) else "—",
             vn(d["tb"], 2)] for d in r["daily"]]
    table = _table(["Ngày", "Thành công", "Một phần", "Lỗi", "Tỷ lệ", "Dữ liệu (TB)"], rows, cls="num-table") if len(rows) <= 14 else ""
    legend = _legend([(OUT_COLORS['success'], 'Thành công'), (OUT_COLORS['partial'], 'Thành công một phần'), (OUT_COLORS['failed'], 'Lỗi')])
    return f"""
  <div class="section">
    <div class="section-title"><span class="sec-num">#</span>Kết quả job backup theo ngày</div>
    <div class="section-sub">Số job đã kết thúc mỗi ngày theo kết quả; số trên đầu cột là tỷ lệ thành công của ngày. Cách đếm job: mục Đọc báo cáo này.</div>
    <div class="chart-card">{svg_daily_stack(r['daily'], width=640, height=92)}</div>
    {legend}
    <div style="margin-top:6px;">{table}</div>
  </div>"""


NIGHT = {"ok": ("ok", "✓"), "partial": ("warn", "½"), "late": ("warn", "T"), "wrongtype": ("warn", "S"),
         "failed": ("crit", "✕"), "missing": ("crit", "!"), "running": ("na", "…"), "pending": ("na", "·")}
SRC_LABEL = {"netbackup": "Từ policy", "fixed": "Khung cố định", "manual": "Lịch thủ công"}


def _schedule(r: Dict[str, Any]) -> str:
    sc = r.get("schedule") or {}
    unmapped = [x["system"] for x in sc.get("rules") or [] if not x.get("policies")]
    rules = [x for x in sc.get("rules") or [] if x.get("policies")]
    if not rules:
        return """
  <div class="section"><div class="section-title"><span class="sec-num">#</span>Tuân thủ lịch backup</div>
  <div class="small-note" style="font-size:9px;">Chưa có lịch backup (không đọc được schedule của policy và chưa khai báo lịch thủ công).</div></div>"""
    nights = (sc.get("nights") or [])[-14:]
    idx = len(sc.get("nights") or []) - len(nights)
    head = "".join(f"<th style='text-align:center'>{night_label(d, '<br/>')}</th>" for d in nights)   # ISO dates only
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
                else "Full " + (", ".join(WD_SHORT[d] for d in x["fullDays"]) or "—"))
        pct = x.get("compliancePct")
        col = COLORS["ok"] if pct is not None and pct >= 95 else (COLORS["warn"] if pct is not None and pct >= 80 else COLORS["crit"])
        rows.append(f"<tr><td><b>{esc(x['system'])}</b><div style='font-size:7px;color:{COLORS['muted']}'>{SRC_LABEL.get(x.get('source'), 'Lịch thủ công')}</div></td>"
                    f"<td style='font-size:7.6px'>{full}<br/>{esc(x['windowLabel'])}</td>{cells}"
                    f"<td style='text-align:right'><b style='color:{col}'>{vn(pct)}%</b></td></tr>" if pct is not None else
                    f"<tr><td><b>{esc(x['system'])}</b></td><td style='font-size:7.6px'>{full}<br/>{esc(x['windowLabel'])}</td>{cells}<td>—</td></tr>")
    legend = " · ".join(f"{s} {l}" for s, l in [("✓", "Đạt"), ("½", "Một phần"), ("T", "Trễ"), ("S", "Sai loại (đêm Full không chạy Full)"),
                                                 ("✕", "Lỗi"), ("!", "Thiếu"), ("…", "Đang chạy"), ("·", "Chưa đến lịch")])
    return f"""
  <div class="section">
    <div class="section-title"><span class="sec-num">#</span>Tuân thủ lịch backup</div>
    <div class="section-sub">Tỷ lệ đêm đạt: <b>{vn(sc.get('compliancePct'))}%</b> ({sc.get('evaluated', 0)} đêm có lịch). Mỗi đêm tính từ {sc.get('cutoffHour', 12)}:00 hôm đó đến trước {sc.get('cutoffHour', 12)}:00 hôm sau
    (job 20:00 → 04:00 thuộc đêm bắt đầu). Đạt = mọi client thành công, đúng loại Full / Incremental, xong trước giờ kết thúc + {sc.get('graceMinutes', 120)} phút. Ô viền đậm = đêm Full.</div>
    <table class="sched-grid"><thead><tr><th>Hệ thống / policy</th><th>Lịch</th>{head}<th style='text-align:right'>Tuân thủ</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
    <div class="small-note">{legend}</div>
    {f'<div class="small-note">Lịch chưa gán policy NetBackup (chưa kiểm tra): {esc(", ".join(unmapped))}.</div>' if unmapped else ''}
  </div>"""


def _failures(r: Dict[str, Any]) -> str:
    if not r["topCodes"]:
        return """
  <div class="section"><div class="section-title"><span class="sec-num">#</span>Nguyên nhân lỗi</div>
  <div class="small-note" style="font-size:9px;">Không có job lỗi trong kỳ.</div></div>"""
    bars = svg_hbars([{"label": g["short"], "value": g["count"], "color": COLORS["series1"],
                       "text": f"{g['count']} job · {g['clientCount']} client"} for g in r["failureGroups"]], width=640, label_w=170, row_h=15)
    groups = _table(["Nhóm nguyên nhân", "Job", "Client", "Việc cần làm"],
                    [[f"<b>{esc(g['label'])}</b>", vn(g["count"], 0), vn(g["clientCount"], 0), esc(g["action"])] for g in r["failureGroups"]],
                    cls="num-lead", widths=["26%", "8%", "9%", "57%"])
    codes = _table(["Mã", "Mô tả", "Nhóm", "Số job", "Client"],
                   [[f"<b>{c['code']}</b>", esc(c["desc"]), esc(c["group"]), vn(c["count"], 0),
                     esc(", ".join(c["clients"][:4])) + (f" +{c['clientCount'] - 4}" if c["clientCount"] > 4 else "")] for c in r["topCodes"]],
                   widths=["7%", "33%", "20%", "9%", "31%"])
    return f"""
  <div class="section">
    <div class="section-title"><span class="sec-num">#</span>Nguyên nhân lỗi</div>
    <div class="section-sub">Job lỗi theo nhóm nguyên nhân. Mã lỗi backup được gom theo đầu mối xử lý để giao việc cho đúng bộ phận.</div>
    <div class="chart-card">{bars}</div>
    <div style="margin-top:6px;">{groups}</div>
    <div style="margin-top:8px;">{codes}</div>
  </div>"""


def _clients(r: Dict[str, Any]) -> str:
    th = r["thresholds"]
    bad = [c for c in r["clients"] if c["status"] != "ok"]
    rows = [[f"<b>{esc(c['client'])}</b>", esc(c.get("ip") or "—"), esc(", ".join(c["policies"][:2])), _t(c["lastSuccessAt"]), _hours(c["hoursSinceSuccess"]),
             vn(c["consecutiveFail"], 0) if c["consecutiveFail"] else "—", esc(c["lastStatusText"]),
             _lvl(c["status"], c["statusLabel"])] for c in bad[:60]]
    more = f'<div class="small-note">Còn {len(bad) - 60} client khác — xem file Excel.</div>' if len(bad) > 60 else ""
    return f"""
  <div class="section">
    <div class="section-title"><span class="sec-num">#</span>Client cần xử lý — RPO và lỗi lặp lại</div>
    <div class="section-sub">{vn(len(bad), 0)} / {vn(len(r['clients']), 0)} client chưa đạt RPO mục tiêu (VM thuộc hệ thống dùng RPO theo mức quan trọng; client khác dùng RPO theo lịch backup, chưa có lịch thì ngưỡng chung {vn(th['rpo_hours'], 0)} giờ). Nghiêm trọng khi quá RPO mục tiêu thêm {vn(max(0, th['rpo_crit_hours'] - th['rpo_hours']), 0)} giờ hoặc lỗi liên tiếp từ {th['consecutive_fail']} lần.</div>
    {_table(["Client", "IP", "Policy", "Thành công gần nhất", "Đã qua", "Lỗi liên tiếp", "Kết quả lần cuối", "Đánh giá"], rows,
            widths=["16%", "11%", "15%", "12%", "8%", "7%", "19%", "12%"])}
    {more}
  </div>"""


def _coverage(r: Dict[str, Any], appendix: bool = True) -> str:
    cov, th = r["coverage"], r["thresholds"]
    if not cov.get("available"):
        return """
  <div class="section"><div class="section-title"><span class="sec-num">#</span>Độ phủ backup máy ảo</div>
  <div class="small-note" style="font-size:9px;">Chưa có dữ liệu inventory vCenter để đối chiếu — đồng bộ vCenter trước khi xuất báo cáo.</div></div>"""
    scope_txt = f"<b>Phạm vi cần backup:</b> {esc(cov['scopeLabel'])}. " if cov.get("scopeActive") else ""
    out_txt = f", {vn(cov['outOfScope'], 0)} VM ngoài phạm vi" if cov.get("scopeActive") else ""
    donut = svg_donut([{"label": "Có backup", "value": cov["protected"], "color": OUT_COLORS["success"]},
                       {"label": "Có job nhưng lỗi", "value": cov["failing"], "color": OUT_COLORS["partial"]},
                       {"label": "Chưa backup", "value": cov["unprotected"], "color": OUT_COLORS["failed"]}],
                      size=92, center_label=f"{vn(cov['pct'], 0)}%", center_sub="có backup")
    leg = "".join(f'<span class="donut-leg"><span class="dot" style="background:{c}"></span>{t}: <b>{vn(v, 0)}</b></span>'
                  for c, t, v in [(OUT_COLORS["success"], "Có backup", cov["protected"]), (OUT_COLORS["partial"], "Có job nhưng lỗi", cov["failing"]),
                                  (OUT_COLORS["failed"], "Chưa backup", cov["unprotected"])])
    rows = [[esc(c["vcenterKey"]), esc(c["cluster"]), vn(c["total"], 0), vn(c["protected"], 0), vn(c["failing"], 0),
             f'<b style="color:{COLORS["crit"]}">{vn(c["unprotected"], 0)}</b>' if c["unprotected"] else "0", vn(c["pct"]) + "%"] for c in cov["byCluster"]]
    return f"""
  <div class="section">
    <div class="section-title"><span class="sec-num">#</span>Độ phủ backup máy ảo</div>
    <div class="section-sub">{scope_txt}Đối chiếu {vn(cov['total'], 0)} VM đang chạy {'trong phạm vi' if cov.get('scopeActive') else 'trong inventory vCenter'} với client NetBackup (theo tên VM, hostname guest hoặc IP).
      Có backup = thành công trong {th['coverage_days']} ngày. Không tính {vn(cov['poweredOff'], 0)} VM đang tắt và {vn(cov['excluded'], 0)} VM loại trừ theo tên{out_txt}.</div>
    <div style="display:flex;gap:12px;align-items:center;margin-bottom:6px;">{donut}<div class="donut-legend">{leg}</div></div>
    {_table(["vCenter", "Cluster", "VM", "Có backup", "Lỗi", "Chưa backup", "Độ phủ"], rows)}
    <div class="small-note">Danh sách VM chưa backup: {"Phụ lục B" if appendix else "file Excel"}.</div>
  </div>"""


def _storage(r: Dict[str, Any]) -> str:
    th = r["thresholds"]
    rows = [[f"<b>{esc(s['name'])}</b>", esc(s["type"] or "—"), esc(s["state"] or "—"), vn(s["totalTB"], 1), vn(s["usedTB"], 1), vn(s["freeTB"], 1),
             vn(s["usedPct"], 1) + "%" if s["usedPct"] is not None else "—",
             (("+" if (s["growthTBPerDay"] or 0) >= 0 else "") + vn(s["growthTBPerDay"], 2)) if s["growthTBPerDay"] is not None else "—",
             fill_label(s["fill"]) if s.get("fill") else ("> 1 năm" if s["daysToFull"] > 365 else vn(s["daysToFull"], 0)) if s["daysToFull"] is not None else "—",
             fill_label(s.get("fill"), "Full"), _lvl(s["status"], s["levelReason"])] for s in r["storage"]]
    tr = r["storageTrend"]
    chart = ""
    if len(tr["dates"]) >= 2:
        series = [{"name": s["name"], "color": POOL_COLORS[i % len(POOL_COLORS)], "values": s["values"]} for i, s in enumerate(tr["series"])]
        chart = (f'<div class="chart-card" style="margin-top:8px;">'
                 f'{svg_line_chart(tr["dates"], series, width=640, height=115, threshold=th["storage_crit_pct"], threshold_label="Nghiêm trọng", unit="%", label_left=True)}'
                 f'{_legend([(x["color"], x["name"]) for x in series])}<div class="small-note">Mức dùng disk pool 30 ngày (%).</div></div>')
    return f"""
  <div class="section">
    <div class="section-title"><span class="sec-num">#</span>Dung lượng lưu trữ backup</div>
    <div class="section-sub">Cảnh báo từ {vn(th['storage_warn_pct'], 0)}%, nghiêm trọng từ {vn(th['storage_crit_pct'], 0)}% hoặc khi dự kiến chạm ngưỡng dừng ghi trong {th['storage_days_warn']} ngày (xu hướng tuyến tính 30 ngày; pool chưa có xu hướng tăng thì ước tính từ dữ liệu mới ghi vào catalog 30 ngày, độ tin cậy thấp).</div>
    {_table(["Disk pool", "Loại", "Trạng thái", "Tổng (TB)", "Đã dùng", "Còn trống", "% dùng", "TB/ngày", "Tới HWM sau", "Đầy 100% sau", "Đánh giá"], rows)}
    {chart}
  </div>"""


def _size_gb(gb: Optional[float]) -> str:
    """GB → "512,4 GB" / "1,2 TB" (vi-VN, same as the web): one value, its own unit (sentences only)."""
    if gb is None:
        return "—"
    return f"{vn(gb / 1024, 1)} TB" if gb >= 1024 else f"{vn(gb, 1)} GB"


def _unit(values) -> Tuple[float, str]:
    """One unit for a whole table column (never GB and TB side by side): TB when its largest value reaches 10 TB, else GB."""
    return (1024.0, "TB") if max([v or 0 for v in values] or [0]) >= 10240 else (1.0, "GB")


def _in(gb: Optional[float], unit: Tuple[float, str]) -> str:
    return "—" if gb is None else vn(gb / unit[0], 1)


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
  <div class="section"><div class="section-title"><span class="sec-num">#</span>Máy chủ dung lượng lớn nhất &amp; backup nhiều nhất</div>
  <div class="small-note" style="font-size:9px;">Chưa có job backup thành công trong kỳ.</div></div>"""
    mx_s = max(x["sizeGB"] or 0 for x in by_size)
    mx_t = max(x["totalGB"] or 0 for x in by_total) if by_total else 0
    u_s, u_t = _unit([x["sizeGB"] for x in by_size]), _unit([x["totalGB"] for x in by_total])
    u_d = _unit([g for x in by_size for g in (x["vmDiskUsedGB"], x["vmDiskProvGB"])])
    u_j = _unit([x["largestJob"]["gb"] for x in by_total])
    name = lambda x: f"<b>{esc(x['vm'] or x['client'])}</b> <span class=\"small-note\">{esc(x.get('ip') or '—')}</span>" + (f'<div class="small-note">client {esc(x["client"])}</div>'
                                                             if x["vm"] and x["vm"].lower() != str(x["client"]).lower() else "")
    rows1 = [[vn(i + 1, 0), name(x), f"<b>{_in(x['sizeGB'], u_s)}</b>{_size_bar(x['sizeGB'] or 0, mx_s)}", _in(x["totalGB"], u_t),
              f"Full {_t(x['sizeAt'])}" if x["sizeBasis"] == "full" else "Job lớn nhất",
              f"{_in(x['vmDiskUsedGB'], u_d)} / {_in(x['vmDiskProvGB'], u_d)}" if x["vmDiskUsedGB"] is not None else "—",
              esc(", ".join(x["policies"][:2]) or "—")] for i, x in enumerate(by_size)]
    rows2 = [[vn(i + 1, 0), name(x), f"<b>{_in(x['totalGB'], u_t)}</b>{_size_bar(x['totalGB'] or 0, mx_t)}", _in(x["sizeGB"], u_s),
              vn(x["jobs"], 0),
              f"{_in(x['largestJob']['gb'], u_j)} · {esc(x['largestJob']['schedule'] or '—')} · {_t(x['largestJob']['startTime'])}"]
             for i, x in enumerate(by_total)]
    days = r["period"]["days"]
    return f"""
  <div class="section">
    <div class="section-title"><span class="sec-num">#</span>Máy chủ dung lượng lớn nhất &amp; backup nhiều nhất</div>
    <div class="section-sub">{vn(z.get('clients'), 0)} máy chủ có backup thành công trong {days} ngày, tổng <b>{_size_gb(z.get('totalGB'))}</b>;
    10 máy chủ lớn nhất chiếm <b>{vn(z.get('top10SharePct'))}%</b>. Dung lượng = bản Full thành công gần nhất trong kỳ (ước tính dữ liệu cần backup);
    chưa có Full thì lấy job thành công lớn nhất. Đĩa VM lấy từ vCenter khi khớp tên / IP.</div>
    <div class="chart-card-title" style="margin-top:4px;">Top {len(by_size)} máy chủ theo dung lượng</div>
    {_table(["#", "Máy chủ", f"Dung lượng ({u_s[1]})", f"Đã backup kỳ ({u_t[1]})", "Căn cứ", f"Đĩa VM dùng / cấp ({u_d[1]})", "Policy"], rows1,
            widths=["5%", "22%", "15%", "13%", "13%", "15%", "17%"])}
    <div class="chart-card-title" style="margin-top:8px;">Top {len(by_total)} máy chủ theo dữ liệu đã backup trong kỳ</div>
    {_table(["#", "Máy chủ", f"Đã backup ({u_t[1]})", f"Dung lượng máy chủ ({u_s[1]})", "Số job", f"Job lớn nhất ({u_j[1]})"], rows2,
            widths=["5%", "26%", "17%", "15%", "8%", "29%"])}
    <div class="small-note">Danh sách đầy đủ (top 50): sheet “Dung lượng” trong file Excel.</div>
  </div>"""


def _policies(r: Dict[str, Any]) -> str:
    rows = [[f"<b>{esc(p['name'])}</b>", esc(p["policyType"] or "—"), "Bật" if p["active"] else ("Tắt" if p["active"] is False else "—"),
             vn(p["clients"], 0), _t(p["lastRunAt"]), vn(p["jobs"], 0), vn(p["failed"], 0) if p["failed"] else "0",
             (vn(p["successRate"]) + "%") if p["successRate"] is not None else "—", _lvl(p["status"], p["statusLabel"])] for p in r["policies"]]
    return f"""
  <div class="section">
    <div class="section-title"><span class="sec-num">#</span>Policy backup</div>
    <div class="section-sub">Policy đang bật mà không có job trong 48 giờ được đánh giá “Không chạy”. Số client của policy VMware lấy theo VM thực tế được backup (client chọn theo query).</div>
    {_table(["Policy", "Loại", "Hoạt động", "Client", "Chạy gần nhất", "Job", "Lỗi", "Tỷ lệ", "Đánh giá"], rows)}
  </div>"""


def _findings(r: Dict[str, Any]) -> str:
    rows = [[_pill(SEV_LABEL[f["severity"]], SEV_CLS[f["severity"]]), esc(f["area"]),
             f"<b>{esc(f['title'])}</b>" + (f'<div class="decision-action">{esc(f["detail"])}</div>' if f["detail"] else ""),
             esc(f["action"])] for f in r["findings"]]
    return f"""
  <div class="section">
    <div class="section-title"><span class="sec-num">#</span>Phát hiện &amp; khuyến nghị</div>
    {_table(["Mức độ", "Hạng mục", "Phát hiện", "Khuyến nghị"], rows, cls="decision-table", widths=["12%", "13%", "40%", "35%"])}
  </div>"""




# ---------------------------------------------------------------------------
# Executive report (B-03): three full A4 sheets. Wording: .vibe/tasks/B-01-copy.md; every number comes from `backup.brief.backup_brief`.
# Layout follows `report_pdf.render_executive_html`: each sheet is planned in mm (estimates below), the room it has left is shared out as
# extra height of its blocks (`_share`), and a block of another sheet moves up when the caps cannot take the rest (`_compose`).
# ---------------------------------------------------------------------------
_TOL_MM = 6.0
_SPARE_FRAC = 0.15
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


def backup_exec_facts(brief: Dict[str, Any]) -> Dict[str, Any]:
    """Facts for the AI box of the Executive report (`ai_tasks.summarize`): the same words and numbers the report prints."""
    return {"tong_quan": brief["headline"], "trang_thai": brief["level"], "quyet_dinh": brief["decisionLine"],
            "chi_so": [{"ten": s["label"], "gia_tri": s["value"], "ghi_chu": s["sub"], "toan_he_thong": s["scopeAll"]} for s in brief["stats"]],
            "de_xuat": [{"tieu_de": p["title"], "tinh_hinh": p["meaning"], "hanh_dong": p["action"], "han": p["timeframe"],
                         "can_quyet": p["needsDecision"], "toan_he_thong": p["scopeAll"]} for p in brief["proposals"]],
            "con_lai": brief["moreCount"], "thieu_du_lieu": brief["emptyReasons"],
            "pham_vi_toan_he_thong": brief["scopeAllLabel"]}


def _lv(level: Optional[str]) -> Dict[str, str]:
    cls = level if level in ("crit", "bad", "warn", "ok") else "na"
    return {"text": LEVEL_TEXT.get(cls, _NA_TEXT), "cls": cls}


def _table_tile(title: str, head: List[str], rows: List[List[str]], extra_mm: float = 0.0, note: str = "",
                widths: Optional[List[str]] = None, num_cols: Tuple[int, ...] = ()) -> str:
    return (f'<div class="section"><div class="section-title">{esc(title)}</div>'
            f'{table_html(head, rows, extra_mm, widths, num_cols)}{note}</div>')


def _bar_cell(pct: float, cls: str, marks: Tuple[float, ...] = ()) -> str:
    """HTML bar (0-100) filled in the colour of `cls`; `marks` = vertical lines (e.g. warning / critical thresholds)."""
    col = COLORS[STATUS_COLOR[cls][0]]
    ticks = "".join(f'<div style="position:absolute;top:-1px;left:{m:.1f}%;width:1.2px;height:8px;background:{COLORS["ink"]}"></div>' for m in marks)
    return (f'<div style="position:relative;height:6px;background:{COLORS["track_bg"]};border-radius:3px">'
            f'<div style="width:{max(0.0, min(100.0, pct)):.1f}%;height:6px;background:{col};border-radius:3px"></div>{ticks}</div>')


def _bar_rows(rows: List[Dict[str, Any]], extra_mm: float, marks: Tuple[float, ...] = (), cols: Tuple[str, str, str] = ("27%", "43%", "30%")) -> str:
    """Rows of name | bar | glyph + figure (`rows`: name, sub, pct, cls, text)."""
    pad = pad_cell(extra_mm, len(rows))[len(' style="'):-1]
    body = "".join(
        f'<tr><td style="width:{cols[0]};overflow-wrap:anywhere;{pad}"><b>{esc(r["name"])}</b>'
        + (f'<div class="small-note" style="margin:0">{esc(r["sub"])}</div>' if r.get("sub") else "") + "</td>"
        f'<td style="width:{cols[1]};{pad}">{_bar_cell(r["pct"], r["cls"], marks)}</td>'
        f'<td style="width:{cols[2]};{pad}">{glyph_word(r["cls"])}<div class="small-note" style="margin:0">{esc(r["text"])}</div></td></tr>' for r in rows)
    return f'<table class="bar-rows"><tbody>{body}</tbody></table>'


def _svg_flow(v: Dict[str, Any], level: str, width: int = 640) -> str:
    """'VM được bảo vệ thế nào': running VMs → with backup in `days` → without a usable backup (no schedule + failing jobs; level colour,
    glyph + word), and the same split as one bar."""
    from .report_pdf import _STATUS_GLYPH
    total, prot, unprot, fail = v["total"], v["protected"], v["unprotected"], v.get("failing") or 0
    pct = lambda x: f"{vn(x * 100.0 / total, 0)}%" if total else "—"          # noqa: E731
    bw, gap, h = (width - 2 * 36) / 3, 36, 66
    cls = level if level in STATUS_COLOR else "ok"
    fg, bg = COLORS[STATUS_COLOR[cls][0]], COLORS[STATUS_COLOR[cls][1]]
    boxes = [("Đang chạy", total, "100% VM trong phạm vi", COLORS["surface"], COLORS["border"], None),
             (f"Có backup trong {v.get('days') or 7} ngày", prot, f"{pct(prot)} VM đang chạy", COLORS["surface"], COLORS["border"], None),
             ("Chưa có bản dùng được" if fail else "Chưa có backup", unprot + fail,
              f"{vn(unprot, 0)} chưa có lịch · {vn(fail, 0)} đang lỗi" if fail else f"{pct(unprot)} VM đang chạy", bg, fg, cls)]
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
    for key, n in (("success", prot), ("partial", fail), ("failed", unprot)):
        w = width * n / total if total else 0
        if w > 0:
            p.append(f'<rect x="{x:.1f}" y="78" width="{max(w, 1.5):.1f}" height="9" fill="{OUT_COLORS[key]}"/>')
            x += w
    lx = 0.0
    for key, label in (("success", "Có backup"), ("partial", "Có job nhưng đang lỗi"), ("failed", "Chưa có lịch backup")):
        p.append(f'<rect x="{lx:.1f}" y="95" width="7" height="7" fill="{OUT_COLORS[key]}"/>'
                 f'<text x="{lx + 10:.1f}" y="101.5" font-size="7.2" fill="{COLORS["muted"]}">{label}</text>')
        lx += 16 + len(label) * 4.2
    p.append("</svg>")
    return "".join(p)


def _svg_system_bars(c: Dict[str, int], width: int = 640) -> str:
    """Three independent bars (each counts systems of level 1-2): within RPO · with a WORM copy · drilled within 12 months."""
    from .report_pdf import _STATUS_GLYPH
    n = c["n"]
    rows = (("Đạt RPO", c["rpoOk"]), ("Có bản WORM", c["worm"]), ("Diễn tập trong 12 tháng", c["drill"]))
    lw, tw = 160, width - 160 - 130
    p = [f'<svg width="{width}" height="{len(rows) * 22}" viewBox="0 0 {width} {len(rows) * 22}" {FONT}>']
    for i, (label, x) in enumerate(rows):
        y, cls = i * 22 + 3, ratio_level(x, n)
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
    cls = "warn" if flags and s["level"] == "ok" else s["level"]                  # a row listed for WORM / drill is never printed AN TOÀN
    return [f'<b>{esc(s["name"])}</b><div class="small-note" style="margin:0">Mức {s["criticality"]}</div>',
            esc(backup) + (f'<div class="small-note" style="margin:0">{esc(", ".join(flags))}</div>' if flags else ""), _pill(LEVEL_TEXT[cls], cls)]


def _systems_block(b: Dict[str, Any], max_rows: int, budget: Optional[float] = None) -> Tuple[Block, bool]:
    """Systems of level 1-2 on sheet 1 and whether rows were cut. Rows shrink from `max_rows` until the block fits `budget` mm (long
    names take several lines), the rest is pointed to the Technical report."""
    s = b["systems"]
    title = "Hệ thống quan trọng (mức 1–2)"
    defs = '<div class="small-note">RPO: mất tối đa bao nhiêu giờ dữ liệu. Bản WORM: không xoá hoặc sửa được, chống mã độc tống tiền.</div>'
    if not s["items"]:
        msg = f'<div style="font-size:9.4px;padding:4px 0">{esc(s["empty"] or "")}</div>'
        return Block(_SEC_MM + 14, 70.0, lambda x: _tile(title, msg, x, "", defs)), False
    ok = [i for i in s["items"] if i["rpoOk"] and i["worm"] and i["drillOk"] and i["level"] == "ok"]
    unsafe = [i for i in s["items"] if i not in ok]
    fig_nat = _svg_mm(_svg_system_bars(s["counts"]))

    def plan(k: int) -> Tuple[List[Dict[str, Any]], List[str], float]:
        shown = unsafe[:k]
        rest = ([f"Còn {len(unsafe) - len(shown)} hệ thống chưa đạt ở bản Kỹ thuật."] if len(unsafe) > len(shown) else [])
        if ok:
            names = ", ".join(i["name"] for i in ok[:3]) + (f" và {len(ok) - 3} hệ thống khác" if len(ok) > 3 else "")
            rest.append(f"{len(ok)} hệ thống đạt đủ RPO, bản WORM và diễn tập: {names}.")
        rows_mm = 6 + sum(9.0 + 3.6 * (lines(i["name"], 24) - 1) for i in shown)
        return shown, rest, _SEC_MM + fig_nat + 4 + rows_mm + 3 + 3.6 * (1 + sum(lines(t, 110) for t in rest))

    k = min(max_rows, len(unsafe))
    while k > 1 and budget is not None and plan(k)[2] > budget:
        k -= 1
    shown, rest, nat = plan(k)
    rows = [_system_row(i) for i in shown]
    note = defs + "".join(f'<div class="small-note">{esc(t)}</div>' for t in rest)

    def draw(x: float) -> str:
        fig, left = _scaled(lambda w: _svg_system_bars(s["counts"], w), x * 0.4, 1.3)
        table = table_html(["Hệ thống", "Bản backup", "Mức"], rows, left + x * 0.6, ["26%", "50%", "24%"]) if rows else ""
        return (f'<div class="section"><div class="section-title">{esc(title)}</div>'
                f'<div class="section-sub">Mỗi thanh đếm số hệ thống, không cộng dồn.</div><div class="panel">{fig}</div>'
                f'<div style="margin-top:5px">{table}</div>{note}</div>')
    return Block(nat, 60.0, draw), len(unsafe) > len(shown)


def _brief_html(b: Dict[str, Any]) -> str:
    """Level pill, headline and decision line: the opening of both Backup reports."""
    lv = _lv(b["level"])
    pill = status_pill(lv if b["level"] != "empty" else {"text": _NA_TEXT, "cls": "na"})
    return (f'<div class="exec-brief {lv["cls"]}"><div class="exec-brief-head">{pill}</div>'
            f'<div class="exec-brief-headline">{esc(b["headline"])}</div><div class="exec-brief-decision">{esc(b["decisionLine"])}</div></div>')


def _head_block(b: Dict[str, Any], scope_label: str, days: int, generated: str, logo: str, tiles: str) -> Block:
    notes = [t for t in b["emptyReasons"] if t != b["systems"]["empty"] and t.rstrip(".") not in b["headline"]]
    extra = "".join(f'<div class="small-note">{esc(t)}</div>' for t in notes)
    mm = 43.0 + 3.6 * -(-len(b["decisionLine"]) // 125) + (5.0 if len(b["headline"]) > 78 else 0) + 3.6 * len(notes)
    html = f"""<div class="cover-header">
    <div><div class="cover-title">Báo cáo Backup — Điều hành</div>
    <div class="cover-sub">Tóm tắt cho lãnh đạo · {esc(scope_label)} · {days} ngày · {esc(generated.split(' ')[-1])}</div></div>{logo}
  </div>{_brief_html(b)}{tiles}{extra}"""
    return Block(mm, 0.0, lambda x: html)


def _tiles(b: Dict[str, Any]) -> str:
    tiles = []
    for s in b["stats"]:
        sub = s["sub"] if s["period"] in s["sub"] else f'{s["sub"]} · {s["period"]}'
        if s["scopeAll"] and b["scopeAllLabel"]:
            sub += f' · {b["scopeAllLabel"]}'
        tiles.append({"label": s["label"], "value": s["value"], "sub": sub, "cls": s["level"] or "na"})
    return _exec_tiles_html(tiles)


def _vm_block(b: Dict[str, Any]) -> Block:
    v, title = b["vmFigure"], "VM được bảo vệ thế nào"
    if v["total"] is None:
        msg = f'<div style="font-size:9.4px;padding:4px 0">{esc(NO_VM_TEXT)}</div>'
        return Block(_SEC_MM + 12, 40.0, lambda x: _tile(title, msg, x))
    level = b["stats"][0]["level"] or "ok"
    line = (f'<div class="small-note">{vn(v["noSystem"], 0)} VM chưa thuộc hệ thống nào — chưa biết mức quan trọng.</div>' if v.get("noSystem") else "")
    note = '<div class="small-note">Chỉ tính VM đang chạy trong phạm vi cần backup.</div>' + line
    nat = _SEC_MM + _svg_mm(_svg_flow(v, level)) + 2 + 3.4 * (2 if line else 1)

    def draw(x: float) -> str:
        fig, left = _scaled(lambda w: _svg_flow(v, level, w), x, 1.35)
        return _tile(title, fig, left, "", note)
    return Block(nat, 40.0, draw)


def _copy_block(b: Dict[str, Any], days: int) -> Optional[Block]:
    r = b["copyRate"]
    if r is None:
        return None
    html = (f'<div class="panel" style="margin-top:7px"><b>{vn(r, 0)}%</b> job sao chép sang kho dự phòng thành công ({days} ngày qua{", " + b["scopeAllLabel"] if b["scopeAllLabel"] else ""}).'
            f'<div style="height:5px;background:{COLORS["track_bg"]};border-radius:3px;margin-top:3px">'
            f'<div style="width:{min(100.0, r):.1f}%;height:5px;background:{COLORS["series1"]};border-radius:3px"></div></div></div>')
    return Block(13.0, 0.0, lambda x: html)


def _trend_floor(values: List[float], target: float) -> float:
    """Bottom of the success-rate scale: 10 points under the lower of the data and the target, on a multiple of 10 (never below 0)."""
    return max(0.0, math.floor((min(min(values), target) - 10) / 10.0) * 10.0)


def _trend_block(b: Dict[str, Any], rep: Dict[str, Any]) -> Optional[Block]:
    t = b["trend"]
    if len(t) < 3:
        return None
    target = (rep.get("thresholds") or {}).get("success_target_pct") or 95.0
    series = [{"name": "Tỷ lệ thành công", "color": COLORS["series1"], "values": [x["pct"] for x in t]}]
    dates = [x["date"] for x in t]
    note = f'<div class="small-note">Vạch nét đứt: mục tiêu {vn(target, 0)}%.</div>'
    return Block(_SEC_MM + 27 + 4 + 3.6, 45.0, lambda x: _tile(
        "Tỷ lệ job thành công theo ngày" + _scope_tag(b, True), svg_line_chart(dates, series, width=640, height=int(100 + x / 0.2646), threshold=target,
                                                       threshold_label="Mục tiêu", unit="%", y_min=_trend_floor(series[0]["values"], target), y_max=100.0,
                                                       label_left=True), 0.0, "", note), (1, 3), True)


def _cluster_block(b: Dict[str, Any], limit: int = 10) -> Optional[Block]:
    cl = b["details"]["byCluster"]
    if not cl:
        return None
    shown = cl[:limit]
    rows = [{"name": c["cluster"] or "—", "sub": c["vcenterKey"], "pct": c["pct"] or 0.0,
             "cls": "ok" if not c["unprotected"] else "bad" if (c["pct"] or 0) < 80 else "warn",
             "text": f'{vn(c["pct"], 0)}% · {vn(c["unprotected"], 0)} VM chưa có backup'} for c in shown]
    more = f'<div class="small-note">Còn {len(cl) - len(shown)} cụm ở bản Kỹ thuật.</div>' if len(cl) > limit else ""
    return Block(_SEC_MM + 7 + sum(8.0 + 3.6 * (lines(r["name"], 24) - 1) for r in rows) + 3.6 * bool(more), len(rows) * 10.0 + 6,
                  lambda x: _tile("Độ phủ theo cụm", _bar_rows(rows, x), 0.0, "Cụm có độ phủ thấp nhất đứng đầu.", more), (1, 2, 3))


def _scope_tag(b: Dict[str, Any], on: bool) -> str:
    return f' ({b["scopeAllLabel"]})' if on and b["scopeAllLabel"] else ""


def _cause_block(b: Dict[str, Any], limit: int = 6) -> Block:
    d = b["details"]
    title = "Nguyên nhân lỗi" + _scope_tag(b, d["failuresScopeAll"])
    if not d["failures"]:
        msg = '<div style="font-size:9.4px;padding:4px 0">Không có job lỗi trong kỳ.</div>'
        return Block(_SEC_MM + 12, 6.0, lambda x: _tile(title, msg, x), (1, 2, 3))
    shown = d["failures"][:limit]
    rows = [[f'<b>{esc(f["cause"])}</b>', vn(f["count"], 0), vn(f["clients"], 0), esc(f["action"])] for f in shown]
    more = f'<div class="small-note">Còn {len(d["failures"]) - len(shown)} nhóm lỗi ở bản Kỹ thuật.</div>' if len(d["failures"]) > limit else ""
    return Block(_SEC_MM + 6 + len(rows) * 5.0 + 3.6 * bool(more), len(rows) * 8.0 + 20,
                  lambda x: _table_tile(title, ["Nguyên nhân", "Lần lỗi", "Số máy", "Việc cần làm"], rows, x, note=more,
                                        widths=["28%", "11%", "11%", "50%"], num_cols=(1, 2)), (1, 2, 3))


def _storage_block(b: Dict[str, Any], limit: int = 6) -> Optional[Block]:
    d = b["details"]
    pools = [p for p in d["storage"] if p["usedPct"] is not None]
    if not pools:
        return None
    shown = pools[:limit]
    rows = []
    for p in shown:
        cls = p["level"] if p["level"] in STATUS_COLOR else "ok"
        dd, fl = p["daysToFull"], p.get("fill")
        text = f'{vn(p["usedPct"], 0)}% đã dùng' + (f' · chạm ngưỡng dừng ghi sau {fill_label(fl)}' if fl and fl["daysToHwm"] is not None else
                                                    "" if fl or dd is None else f' · còn {"hơn 1 năm" if dd > 365 else "khoảng " + vn(dd, 0) + " ngày"} tới ngưỡng đầy')
        rows.append({"name": p["name"], "pct": p["usedPct"], "cls": cls, "text": text})
    marks = tuple(m for m in (shown[0]["warnPct"], shown[0]["critPct"]) if m)
    note = ('<div class="small-note">Vạch đen: ngưỡng cảnh báo '
            f'{vn(shown[0]["warnPct"], 0)}% và ngưỡng nghiêm trọng {vn(shown[0]["critPct"], 0)}%.</div>')
    return Block(_SEC_MM + 7 + len(rows) * 6.2 + 3.6, len(rows) * 10.0 + 4, lambda x: _tile(
        "Kho lưu trữ backup" + _scope_tag(b, d["storageScopeAll"]), _bar_rows(rows, x, marks), 0.0, "", note), (1, 2, 3))


def _task_block(b: Dict[str, Any], limit: int = 10) -> Optional[Block]:
    tasks = b["details"]["ownerTasks"]
    if not tasks:
        return None
    shown = tasks[:limit]
    rows = [[f'<b>{esc(t["name"])}</b>', esc(t.get("ip") or "—"), esc(t["task"])] for t in shown]
    more = f'<div class="small-note">Còn {len(tasks) - len(shown)} việc ở bản Kỹ thuật.</div>' if len(tasks) > len(shown) else ""
    return Block(_SEC_MM + 6 + sum(5.8 + 3.6 * (lines(t["name"], 22) - 1) for t in shown) + 3.6 * (1 + bool(more)), len(rows) * 6.0 + 10, lambda x: _table_tile(
        "Việc của chủ hệ thống", ["VM / máy", "IP", "Việc cần làm"], rows, x,
        note='<div class="small-note">Chủ hệ thống xử lý, đội backup hỗ trợ.</div>' + more, widths=["36%", "20%", "44%"]), (1, 2, 3))


def _must(fn: Callable[..., Optional[Block]], b: Dict[str, Any], limit: int) -> Optional[Block]:
    """A block of sheet 3 that may not be dropped: remembers how to rebuild itself with fewer rows."""
    blk = fn(b, limit)
    return blk._replace(build=lambda n: fn(b, n), limit=limit) if blk else None


def _place_must(pool: List[Block], room: float) -> List[Block]:
    """Sheet 3: every `must` block of the pool in priority order (pool order), each cut to the rows that fit the room left (B-C11)."""
    out: List[Block] = []
    for x in [y for y in pool if y.build]:
        pool.remove(x)
        blk, n = x, x.limit
        while blk is not None and blk.nat > room and n > 1:
            n -= 1
            blk = x.build(n)
        if blk is not None and blk.nat <= room:
            out.append(blk)
            room -= blk.nat
    return out


def _gloss_block(coverage_days: int) -> Block:
    rows = [[f"<b>{esc(t)}</b>", esc(m.format(coverage_days=coverage_days))] for t, m in GLOSSARY]
    return Block(_SEC_MM + 6 + len(rows) * 5.6, 90.0, lambda x: _table_tile(
        "Thuật ngữ trong báo cáo", ["Thuật ngữ", "Nghĩa"], rows, x, widths=["28%", "72%"]), (1, 2, 3))


def _systems_detail_block(b: Dict[str, Any], limit: int = 12) -> Optional[Block]:
    items = b["systems"]["items"]
    if not items:
        return None
    shown = items[:limit]
    rows = [[f'<b>{esc(i["name"])}</b><div class="small-note" style="margin:0">Mức {i["criticality"]}</div>', f'{i["protected"]}/{i["vms"]}',
             (f'{vn(i["hoursSince"], 0)} giờ / RPO {vn(i["rpoHours"], 0)} giờ' if i["hoursSince"] is not None else "—"),
             "Có" if i["worm"] else "Chưa", "Đạt" if i["drillOk"] else "Quá hạn", _pill(LEVEL_TEXT[i["level"]], i["level"])] for i in shown]
    more = f'<div class="small-note">Còn {len(items) - len(shown)} hệ thống ở bản Kỹ thuật.</div>' if len(items) > limit else ""
    return Block(_SEC_MM + 6 + sum(7.4 + 3.6 * (lines(i["name"], 20) - 1) for i in shown) + 3.6 * bool(more), len(rows) * 6.0 + 10, lambda x: _table_tile(
        "Hệ thống quan trọng — chi tiết", ["Hệ thống", "VM có backup", "Bản gần nhất / RPO", "Bản WORM", "Diễn tập", "Mức"], rows, x, note=more,
        widths=["24%", "13%", "26%", "11%", "11%", "15%"]), (2, 3))


def _daily_block(b: Dict[str, Any], rep: Dict[str, Any], days: int, spare: bool = False) -> Optional[Block]:
    daily = rep.get("daily") or []
    if len(daily) < 3:
        return None
    legend = _legend([(OUT_COLORS["success"], "Thành công"), (OUT_COLORS["partial"], "Thành công một phần"), (OUT_COLORS["failed"], "Lỗi")])
    return Block(_SEC_MM + 40 + 8, 60.0, lambda x: _tile(
        "Số job theo ngày" + _scope_tag(b, True), svg_daily_stack(daily, width=640, height=int(150 + x / 0.2646)) + legend, 0.0,
        f"{days} ngày qua. Số trên đầu cột: tỷ lệ thành công của ngày."), (1, 2, 3), spare=spare)


def _rpo_block(th: Dict[str, Any]) -> Optional[Block]:
    """'RPO theo mức quan trọng' from the backup thresholds (`rpo_by_criticality`, one number of hours per level 1-4)."""
    hours = [x.strip() for x in str(th.get("rpo_by_criticality") or "").split(",") if x.strip()]
    if len(hours) != 4:
        return None
    names = ("Mức 1 — rất quan trọng", "Mức 2 — quan trọng", "Mức 3 — trung bình", "Mức 4 — thấp")
    rows = [[esc(n), f"{esc(h)} giờ", "Mỗi năm" if i < 2 else "Không bắt buộc"] for i, (n, h) in enumerate(zip(names, hours))]
    return Block(_SEC_MM + 6 + len(rows) * 5.6, 60.0, lambda x: _table_tile(
        "RPO theo mức quan trọng", ["Mức quan trọng", "RPO", "Diễn tập khôi phục"], rows, x,
        note='<div class="small-note">Hệ thống mức 1–2 được theo dõi RPO, bản WORM và diễn tập ở trang đầu.</div>', widths=["44%", "28%", "28%"]),
        (1, 2, 3))


def _approve_block(b: Dict[str, Any]) -> Optional[Block]:
    """'Nếu làm tất cả đề xuất': coverage, safe systems, WORM, drills and success rate before / after (goal 100 %), the store in words."""
    keys = {p["key"]: p for p in b["proposals"]}
    c = b["systems"]["counts"]
    pct = lambda x, n: round(x * 100.0 / n, 1)                                        # noqa: E731
    rows, parts = [], []
    if "cov" in keys:
        rows.append(keys["cov"]["visual"]["rows"][0])
        parts.append(f'độ phủ {vn(rows[-1]["now"], 0)}% → 100%')
    # systems: the same count the tiles print; the bar after is the goal, so it is named "Mục tiêu" (B-C13)
    for key, label, x in (("sys", "Hệ thống đạt RPO", c["rpoOk"]), ("worm", "Hệ thống có bản WORM", c["worm"]), ("drill", "Hệ thống diễn tập đúng hạn", c["drill"])):
        if key in keys and c["n"]:
            rows.append({"label": label, "now": pct(x, c["n"]), "after": 100.0, "nowCls": ratio_level(x, c["n"]), "afterCls": "ok", "afterLabel": "Mục tiêu"})
            parts.append(f'{label[0].lower() + label[1:]} {x}/{c["n"]} → {c["n"]}/{c["n"]}')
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
    return Block(nat, 90.0, draw, (2,), True)


def _tb(v: Optional[float], d: int = 1) -> str:
    return "—" if v is None else f"{vn(v, d)} TB"


def _rng(lo: Optional[float], hi: Optional[float], d: int = 1, unit: str = " TB") -> str:
    """A low–high range (one number when both ends agree)."""
    if lo is None or hi is None:
        return "—"
    return f"{vn(lo, d)}{unit}" if lo == hi else f"{vn(lo, d)}–{vn(hi, d)}{unit}"


def _no_catalog(off: Dict[str, Any]) -> str:
    """Chosen policies with no backup in the catalog: every total of the scenario leaves them out."""
    return ", ".join(p["name"] for p in off["policies"] if p["selected"] and p.get("noCatalog"))


def _nas_card(off: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """One information card of the Executive report for the chosen NAS scenario (None = no policy chosen / nothing on a disk pool)."""
    if not off or not off.get("total") or not off.get("nas"):
        return None
    t, n = off["total"], off["nas"]
    chosen = [p for p in off["policies"] if p["selected"]]
    pools = sorted((p for p in off["pools"] if p["selected"]), key=lambda p: -p["selected"]["logicTB"])
    used = sum(p["asIs"]["usedTB"] or 0 for p in pools)
    gap = _no_catalog(off)
    pct = f' ({_rng(t["afterLowTB"] / used * 100, t["afterHighTB"] / used * 100, 0, "%")} dung lượng đang dùng)' if used else ""
    rel = {r["label"]: r for r in off["released"]}
    visual = {"kind": "computed", "caption": "Mức dùng của disk pool (ước tính cận trên), trước và sau khi các bản cũ hết hạn.",
              "rows": [{"label": p["name"], "now": p["asIs"]["usedPct"], "after": p["toBe"]["usedPctHigh"], "nowCls": p["asIs"]["status"],
                        "afterCls": p["toBe"]["status"], "afterLabel": "Sau khi chuyển"} for p in pools[:3]]}
    return {"priority": "tb", "needsDecision": False, "visual": visual,
            "title": f"Chuyển {len(chosen)} policy ra NAS: kho chính giảm {_rng(t['afterLowTB'], t['afterHighTB'])}{pct}, NAS cần {_rng(n['afterLowTB'], n['afterHighTB'])}",
            "meaning": f"Các policy {', '.join(p['name'] for p in chosen[:4])}{' …' if len(chosen) > 4 else ''} giữ {_tb(t['beforeTB'])} trước dedup trên kho backup chính.",
            "impact": f"Kho chính chỉ nhẹ đi khi bản cũ hết hạn: {_rng(rel['90 ngày']['physicalLowTB'], rel['90 ngày']['physicalHighTB'])} sau 90 ngày, "
                      f"{_rng(rel['Hết retention']['physicalLowTB'], rel['Hết retention']['physicalHighTB'])} khi hết retention.",
            "action": f"NAS cần {_tb(n['beforeTB'])} trước dedup, {_rng(n['afterLowTB'], n['afterHighTB'])} sau dedup, gồm tăng trưởng 12 tháng{f', chưa gồm {gap}' if gap else ''}.",
            "timeframe": "Ước tính từ catalog, chi tiết ở mục Giả định chuyển policy ra NAS của bản Kỹ thuật.",
            "labels": {"meaning": "Giả định", "impact": "Kho chính", "action": "NAS cần", "timeframe": "Ghi chú"}}


def _cards_block(b: Dict[str, Any], extra: Optional[Dict[str, Any]] = None) -> Block:
    cards = []
    for p in b["proposals"]:
        scope = f' Số liệu {b["scopeAllLabel"]}.' if p["scopeAll"] and b["scopeAllLabel"] else ""
        cards.append({**p, "meaning": p["meaning"] + scope})
    cards += [extra] if extra else []
    head = '<div class="section" style="margin-top:0"><div class="section-title">Cần anh/chị quyết</div>'
    if not cards:
        msg = f'<div class="small-note">{esc(b["decisionLine"])}</div></div>'
        return Block(_SEC_MM + 6, 0.0, lambda x: head + msg)
    more = f'<div class="small-note">Còn {b["moreCount"]} đề xuất ở bản Kỹ thuật.</div>' if b["moreCount"] else ""
    nat = _SEC_MM + sum(_card_mm(r) + 1.6 for r in cards) + 3.6 * bool(more)
    return Block(nat, 40.0 * len(cards), lambda x: head + f'<div class="dc-grid">{"".join(proposal_card_html(r, x / len(cards)) for r in cards)}</div>{more}</div>')


def _compose(usable: float, fixed: List[Block], pool: List[Block], page: int, last: bool = False) -> str:
    """One sheet: `fixed` blocks, then blocks of `pool` that fit (eager ones whenever they fit, the others while the caps of the sheet
    cannot take the room left); what remains of the room is shared out as extra height. Pulled blocks leave the pool."""
    blocks = list(fixed)
    if last:
        blocks += _place_must(pool, usable - sum(x.nat for x in blocks))
    while True:
        nat = sum(x.nat for x in blocks)
        share = _share(usable - nat, [x.cap for x in blocks])
        left = usable - nat - sum(share)
        # a sheet may pull a block only while what stays in the pool can still fill the last sheet
        keeps = lambda x: last or sum(y.nat + y.cap for y in pool if y is not x and 3 in y.pages) >= 0.9 * usable     # noqa: E731
        nxt = next((x for x in pool if page in x.pages and x.nat <= usable - nat and (x.eager or left > _TOL_MM) and (not x.spare or left > _SPARE_FRAC * usable)
                    and keeps(x)), None)
        if nxt is None:
            return "".join(x.draw(e) for x, e in zip(blocks, share))
        blocks.append(nxt)
        pool.remove(nxt)


def render_backup_executive_html(brief: Dict[str, Any], rep: Dict[str, Any], dr: Optional[Dict[str, Any]], scope_label: str,
                                 logo_data_url: Optional[str] = None, offload: Optional[Dict[str, Any]] = None) -> str:
    """Executive Backup report, three full A4 sheets: 1 = summary for leadership (headline, four numbers, how VMs are protected, systems
    of level 1-2, copies, trend); 2 = 'Cần anh/chị quyết' (proposal cards + 'Nếu làm tất cả'); 3 = details (coverage by cluster, causes of
    failure, stores, work for system owners, terms). `brief` = `backup.brief.backup_brief(rep, dr, ...)`; `dr` is only the reason for an
    empty brief (already in `brief`) — kept so callers pass what they built it from. A sheet short of content pulls blocks up from the
    next one. `offload` = `backup.service.offload` of a chosen scenario: one more card on sheet 2 while it fits."""
    days = (rep.get("period") or {}).get("days") or 7
    generated = now_str()
    logo = f'<img class="cover-logo" src="{esc(logo_data_url)}"/>' if logo_data_url else ""
    ai_mm = _ai_box_mm(AI_BOX.get())
    usable = SHEET_MM - _SAFE_MM
    th = rep.get("thresholds") or {}
    head, vm = _head_block(brief, scope_label, days, generated, logo, _tiles(brief)), _vm_block(brief)
    copy = _copy_block(brief, days)
    p1_fixed = head.nat + vm.nat + (copy.nat if copy else 0.0)
    systems, cut = _systems_block(brief, 3 if ai_mm else 5, usable - ai_mm - p1_fixed)
    trend = _trend_block(brief, rep)
    # sheet 3: stores > causes > owner work > clusters are always there (cut to fit); the rest only fills (one chart by day, details only
    # when sheet 1 cut rows)
    pool: List[Block] = [x for x in (trend, _approve_block(brief), _must(_storage_block, brief, 6), _must(_cause_block, brief, 6), _must(_task_block, brief, 10),
                                      _must(_cluster_block, brief, 10), _systems_detail_block(brief) if cut else None,
                                      _daily_block(brief, rep, days, spare=bool(trend)), _rpo_block(th), _gloss_block(th.get("coverage_days") or 7)) if x]
    p1 = [head, vm, systems] + ([copy] if copy else [])
    s1 = _compose(usable - ai_mm, p1, pool, 1)
    cards = _cards_block(brief, _nas_card(offload))
    if cards.nat > usable:                          # no room for the extra card: sheet 2 stays as it is
        cards = _cards_block(brief)
    s2 = _compose(usable, [cards], pool, 2)
    pool[:] = [x._replace(eager=True) for x in pool]
    s3 = _compose(usable, [], pool, 3, last=True)
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{base_css('Báo cáo backup — điều hành', generated)}{exec_visual_css()}{_exec_compact_css()}{_css_exec()}</style></head>
<body class="exec-compact">
 <div class="sheet sheet-1">{s1}</div>
 <div class="sheet sheet-2">{s2}</div>
 <div class="sheet sheet-3">{s3}</div>
</body></html>"""


def _css_exec() -> str:
    return f"""
.bar-rows {{ table-layout:fixed; }}
td {{ overflow-wrap:anywhere; }}
.bar-rows td {{ border-bottom:1px solid {COLORS['divider']}; vertical-align:middle; }}
"""


# ---------------------------------------------------------------------------
# Technical report (B-04). Wording: .vibe/tasks/B-01-copy.md §7. A flowing document (not fixed sheets): summary half page, "Đọc báo cáo này",
# every proposal, the sections of the old report (numbered in order), Khôi phục & DR, appendices with a row limit and a pointer to Excel.
# ---------------------------------------------------------------------------
APPENDIX_MAX = 200
DR_ROWS_MAX = 60
_PRIORITY = {"cao": "Cao", "tb": "Trung bình", "thap": "Thấp"}


def _read_box(r: Dict[str, Any], servers: List[Dict[str, Any]]) -> str:
    th = r.get("thresholds") or {}
    hours = [x.strip() for x in str(th.get("rpo_by_criticality") or "").split(",") if x.strip()]
    by_level = f" Theo mức quan trọng của hệ thống (mức 1 đến {len(hours)}): " + ", ".join(f"{h} giờ" for h in hours) + "." if hours else ""
    src = "; ".join(f"{esc(s['name'])} ({esc(s['host'])}) — đồng bộ {_t(s['lastSyncAt'], '%H:%M %d/%m/%Y')}" + (" · dữ liệu demo" if s.get("demo") else "")
                    for s in servers) or "—"
    excl = th.get("coverage_exclude")
    lines = [
        "<b>Job</b> = một lần chạy backup. <b>Client</b> = máy được backup (VM hoặc máy chủ). <b>Policy</b> = nhóm client dùng chung một cấu hình backup; "
        "<b>schedule</b> = lịch chạy của policy. Job con của một lần chạy VMware hoặc multistream không đếm trùng với job cha.",
        f"<b>Tỷ lệ thành công</b> = (thành công + thành công một phần) / job đã kết thúc trong kỳ. Mục tiêu từ {vn(th.get('success_target_pct'), 0)}%, "
        f"nghiêm trọng khi dưới {vn(th.get('success_crit_pct'), 0)}%. Thành công một phần (mã 1) tính là thành công nhưng cần rà soát.",
        "<b>RPO</b> = mất tối đa bao nhiêu giờ dữ liệu. VM thuộc hệ thống dùng RPO theo mức quan trọng của hệ thống; "
        "client khác dùng RPO theo lịch của policy (mỗi đêm ≈ 1 ngày + cửa sổ + ân hạn)." + by_level
        + f" Client chưa có lịch: ngưỡng chung {vn(th.get('rpo_hours'), 0)} giờ. Nghiêm trọng khi quá RPO mục tiêu thêm {vn(max(0, (th.get('rpo_crit_hours') or 0) - (th.get('rpo_hours') or 0)), 0)} giờ "
          f"hoặc lỗi liên tiếp từ {th.get('consecutive_fail')} lần.",
        "<b>Bản WORM</b> = bản backup ở kho không xoá hoặc sửa được trong thời hạn khoá, chống mã độc tống tiền. Hệ thống có bản WORM khi mọi VM đã backup của nó có một bản ở kho WORM.",
        "<b>SLP</b> (storage lifecycle policy) điều khiển bản sao sang kho dự phòng (duplication / replication). Tỷ lệ sao chép = job sao chép thành công / tổng job sao chép.",
        f"<b>HWM</b> (high-water mark, khoảng 98%) là mức kho tự dọn bản cũ. Kho cảnh báo từ {vn(th.get('storage_warn_pct'), 0)}%, nghiêm trọng từ {vn(th.get('storage_crit_pct'), 0)}% "
        f"hoặc khi dự kiến chạm HWM trong {th.get('storage_days_warn')} ngày (xu hướng tuyến tính 30 ngày).",
        "<b>Mã lỗi</b> (status code) của NetBackup được gom thành nhóm nguyên nhân ở mục Nguyên nhân lỗi để giao việc cho đúng bộ phận.",
        f"<b>Độ phủ</b> = VM đang chạy trong phạm vi có job backup thành công trong {th.get('coverage_days')} ngày; không tính VM đang tắt"
        + (f" và VM có tên chứa “{esc(excl)}”" if excl else "") + (f"; chỉ tính hệ thống trong phạm vi cần backup: {esc(r['coverage'].get('scopeLabel'))}"
                                                              if (r.get("coverage") or {}).get("scopeActive") else "") + ".",
        f"<b>Lịch backup</b>: mỗi đêm tính từ {th.get('backup_day_cutoff_hour')}:00 đến trước {th.get('backup_day_cutoff_hour')}:00 hôm sau; trễ khi xong sau giờ kết thúc + "
        f"{th.get('schedule_grace_minutes')} phút. Job chạy quá {vn(th.get('long_running_hours'), 0)} giờ hoặc chờ quá {vn(th.get('queued_hours'), 0)} giờ bị nêu riêng.",
        f"<b>Nguồn</b>: REST API của hệ thống backup qua tài khoản chỉ đọc — {src}. Inventory VM: lần đồng bộ vCenter gần nhất. Bản khôi phục và diễn tập: mục Khôi phục & DR.",
    ]
    return '<div class="read-box">' + "".join(f"<div>{x}</div>" for x in lines) + "</div>"


def _proposals_html(b: Dict[str, Any]) -> str:
    cards = b["allProposals"]
    if not cards:
        return f'<div class="section"><div class="section-title"><span class="sec-num">#</span>Đề xuất</div><div class="small-note">{esc(b["decisionLine"])}</div></div>'
    rows = [[f"<b>{esc(c['title'])}</b>", esc(c["meaning"]), esc(c["impact"]), esc(c["action"]), esc(c["timeframe"]),
             _PRIORITY.get(c["priority"], "—"), "Có" if c["needsDecision"] else "Không"] for c in cards]
    scope = f' Số liệu {esc(b["scopeAllLabel"])} nằm ở các đề xuất kho backup và lỗi lặp lại.' if b["scopeAllLabel"] else ""
    return f"""
  <div class="section">
    <div class="section-title"><span class="sec-num">#</span>Đề xuất ({len(cards)})</div>
    <div class="section-sub">Đầy đủ các đề xuất, kể cả {b['moreCount']} đề xuất không có trong bản Điều hành. Xếp theo mức ưu tiên.{scope}</div>
    {_table(["Đề xuất", "Tình hình", "Ảnh hưởng nếu chưa xử lý", "Việc cần làm", "Thời hạn", "Ưu tiên", "Cần ý kiến"], rows, cls="decision-table",
            widths=["19%", "20%", "17%", "22%", "9%", "7%", "6%"])}
  </div>"""


def _dr_html(b: Dict[str, Any], dr: Optional[Dict[str, Any]]) -> str:
    head = '<div class="section"><div class="section-title"><span class="sec-num">#</span>Khôi phục &amp; DR</div>'
    if dr is None:
        return head + f'<div class="small-note" style="font-size:9px;">{esc(NO_DR_TEXT)}</div></div>'
    systems = sorted(dr.get("systems") or [], key=lambda s: (LEVEL_RANK.get(s.get("level") or "ok", 9), s.get("criticality") or 9, str(s.get("name"))))
    shown = systems[:DR_ROWS_MAX]
    rows = []
    for s in shown:
        hrs = [x["hoursSince"] for x in s.get("vmRows") or [] if x.get("hoursSince") is not None]
        ld, dd = s.get("lastDrill"), s.get("drill") or {}
        drill = (f"{_t(ld['on'], '%d/%m/%Y')} · {esc(ld.get('resultLabel') or '')}" if ld else "Chưa có") + (f'<div class="small-note" style="margin:0">{esc(dd["reason"])}</div>' if dd.get("reason") else "")
        rows.append([f"<b>{esc(s['name'])}</b>", vn(s.get("criticality"), 0), f"{vn(s.get('rpoHours'), 0)} giờ", f"{s.get('protected', 0)}/{s.get('vms', 0)}",
                     f"{vn(max(hrs), 0)} giờ" if hrs else "—", vn(s.get("overRpo") or 0, 0),
                     f"{s.get('immutable', 0)}/{s.get('protected', 0)}", drill, status_pill(_lv(s.get("level")))])
    more = f'<div class="small-note">Còn {len(systems) - len(shown)} hệ thống — xem file Excel Khôi phục &amp; DR.</div>' if len(systems) > len(shown) else ""
    reasons = [t for t in b["emptyReasons"] if t in (NO_CATALOG_TEXT, NO_SYSTEMS_TEXT)]
    table = (_table(["Hệ thống", "Mức", "RPO", "VM có backup", "Bản gần nhất (cũ nhất)", "VM quá RPO", "Bản WORM", "Diễn tập khôi phục", "Đánh giá"], rows,
                    cls="appendix-table", widths=["19%", "5%", "8%", "9%", "11%", "8%", "9%", "21%", "10%"]) if rows else "")
    notes = "".join(f'<div class="small-note">{esc(t)}</div>' for t in reasons)
    vrows = [[f"<b>{esc(v.get('vcenterKey'))}</b>", _t(v.get("lastSuccessAt"), "%d/%m/%Y %H:%M"), esc(v.get("lastJobStatus") or "—"),
              esc("; ".join(v.get("reasons") or []) or "Ổn"), status_pill(_lv(v.get("level")))] for v in dr.get("vcsa") or []]
    vcsa = ('<div class="chart-card-title" style="margin-top:8px;">Sao lưu cấu hình vCenter (VCSA)</div>'
            + _table(["vCenter", "Bản thành công gần nhất", "Lần backup gần nhất", "Ghi chú", "Đánh giá"], vrows, cls="appendix-table", widths=["16%", "20%", "16%", "34%", "14%"]))
    return (head + '<div class="section-sub">Theo từng hệ thống: RPO, bản backup gần nhất, bản WORM và lần diễn tập khôi phục. Hệ thống xếp theo mức xấu nhất trước.</div>'
            + notes + table + more + vcsa + "</div>")


def _nas_html(off: Optional[Dict[str, Any]]) -> str:
    """"Giả định chuyển policy ra NAS": always the candidate policies (top 10 by live data); with a chosen scenario also the
    as-is -> to-be figure and table per disk pool, the space given back over time and what the NAS needs. Numbers = `backup.offload.simulate`."""
    if not off or not off["policies"]:
        return ""
    chosen = [p for p in off["policies"] if p["selected"]]
    pct = lambda lo, hi: _rng(lo, hi, 1, "%")                                                  # noqa: E731
    row = lambda p, name: [name, f"<b>{_tb(p['beforeTB'])}</b>", _rng(p["afterLowTB"], p["afterHighTB"]), pct(p["reductionPctLow"], p["reductionPctHigh"]),  # noqa: E731
                           _rng(p["dedupRatioLow"], p["dedupRatioHigh"], 1, ":1")]
    shown = [p for i, p in enumerate(off["policies"]) if i < 10 or p["selected"]]
    rows = [row(p, f"{'<b>' if p['selected'] else ''}{esc(p['name'])}{'</b> (chọn)' if p['selected'] else ''}<div class=\"small-note\" style=\"margin:0\">{esc(p['nbuKey'])}</div>")
            for p in shown]
    if off["total"]:
        rows.append(row(off["total"], "<b>Tổng các policy chọn</b>"))
    warn = (f'<div class="small-note"><b>Số liệu chưa đủ tin cậy:</b> catalog chỉ gắn được {vn(off["coveragePct"], 1)}% dung lượng backup còn hạn với disk pool '
            f'(dưới {vn(off["minCoveragePct"], 0)}%); phần còn lại nằm trên tape, cloud hoặc storage unit chưa biết disk pool nên không được tính.</div>') if off["coverageWarn"] else ""
    head = (f'<div class="section"><div class="section-title"><span class="sec-num">#</span>Giả định chuyển policy ra NAS</div>'
            f'<div class="section-sub">Backup của các policy được chọn ghi sang NAS riêng. Ước tính từ các bản backup còn hạn trong catalog; chỉ tính toán, không thay đổi gì trên NetBackup. '
            f'{"" if chosen else "Chưa chọn policy nào: bảng dưới là 10 policy giữ nhiều dữ liệu nhất — chọn policy ở trang Backup hoặc Trung tâm báo cáo để xem kho giảm bao nhiêu. "}'
            f'Trước dedup = dung lượng logic; sau dedup = dung lượng thật trên disk pool, pool MSDP / PureDisk tính thành khoảng.</div>{warn}'
            + _table(["Policy", "Trước dedup", "Sau dedup (ước tính)", "Giảm", "Tỷ lệ dedup"], rows, cls="appendix-table num-table",
                     widths=["34%", "15%", "20%", "16%", "15%"]))
    if not chosen or not off["nas"]:
        return head + "</div>"
    pools = [p for p in off["pools"] if p["selected"]]
    dd = lambda v: "—" if v is None else "> 1 năm" if v > 365 else vn(v, 0)                    # noqa: E731
    prow = []
    for p in pools:
        a, s, t = p["asIs"], p["selected"], p["toBe"]
        days = dd(t["daysToFullLow"]) if dd(t["daysToFullLow"]) == dd(t["daysToFullHigh"]) else f"{dd(t['daysToFullLow'])}–{dd(t['daysToFullHigh'])}"
        fl, fh = t.get("fillLow"), t.get("fillHigh")
        full100 = (fill_label(fl, "Full") if fl["daysToFull"] == fh["daysToFull"] else f"{fill_label(fl, 'Full')} – {fill_label(fh, 'Full')}") if fl else "—"
        prow.append([f"<b>{esc(p['name'])}</b><div class=\"small-note\" style=\"margin:0\">{esc(p['nbuKey'])} · {esc(p['type'] or '—')}</div>",
                     f"{_tb(a['logicTB'])} trước dedup<br>{_tb(a['usedTB'])} sau dedup<br>{vn(a['usedPct'], 1)}% dùng · {vn(a['dedupRatio'], 1)}:1<br>{_lvl(a['status'], a['levelReason'])}",
                     f"{_tb(s['logicTB'])} trước dedup<br>{vn(s['logicSharePct'], 1)}% dữ liệu của pool<br>{_rng(s['physicalLowTB'], s['physicalHighTB'])} sau dedup<br>giảm {pct(s['usedReductionPctLow'], s['usedReductionPctHigh'])} đang dùng",
                     f"{_tb(t['logicTB'])} trước dedup<br>{_rng(t['usedLowTB'], t['usedHighTB'])} sau dedup<br>{pct(t['usedPctLow'], t['usedPctHigh'])} dùng<br>{_lvl(t['status'], t['levelReason'])}",
                     f"{vn(t['growthTBPerDay'], 2) if t['growthKnown'] else '—'}<div class=\"small-note\" style=\"margin:0\">trước: {vn(a['growthTBPerDay'], 2) if a['growthTBPerDay'] is not None else '—'}</div>",
                     f"{days}<div class=\"small-note\" style=\"margin:0\">trước: {fill_label(a.get('fill')) if a.get('fill') else dd(a['daysToFull'])}</div>"
                     f"<div class=\"small-note\" style=\"margin:0\">Đầy 100%: {full100} (trước: {fill_label(a.get('fill'), 'Full')})</div>"])
    visual = {"kind": "computed", "rows": [{"label": p["name"], "now": p["asIs"]["usedPct"], "after": p["toBe"]["usedPctHigh"], "nowCls": p["asIs"]["status"],
                                             "afterCls": p["toBe"]["status"], "afterLabel": "Sau khi chuyển"} for p in pools if p["asIs"]["usedPct"] is not None and p["toBe"]["usedPctHigh"] is not None]}
    fig = svg_as_is_to_be(visual, width=640, bar_h=9)
    figure = f'<div class="chart-card">{fig}<div class="small-note">Mức dùng disk pool trước và sau khi mọi bản cũ của policy chọn hết hạn (cận trên của khoảng sau dedup).</div></div>' if fig else ""
    rel = [[esc(x["label"]), _tb(x["logicTB"]), _rng(x["physicalLowTB"], x["physicalHighTB"])] for x in off["released"]]
    rel.append(["Không bao giờ hết hạn", _tb(off["neverLogicTB"]), "—"])
    n = off["nas"]
    i = off["inputs"]
    gap = _no_catalog(off)
    gap = f", chưa gồm {esc(gap)}" if gap else ""
    fit = ("" if "fits" not in n else f'<div><b>NAS {vn(i["nasCapacityTB"], 1)} TB: {"đủ" if n["fits"] else "thiếu " + vn(n["shortTB"], 1) + " TB"}</b> '
           f'(với dữ liệu hiện tại: {"thiếu" if n["freeTB"] < 0 else "còn trống"} {vn(abs(n["freeTB"]), 1)} TB, dùng {vn(n["usedPct"], 1)}%); đầy 100%: {fill_label(n.get("fill"), "Full")}.</div>')
    nas = (f'<div class="read-box">{fit}<div><b>NAS cần (gồm tăng trưởng 12 tháng{gap}):</b> {_tb(n["needTB"])} sau tỷ lệ NAS {vn(n["ratio"], 1)}:1;  {_tb(n["beforeTB"])} trước dedup, {_rng(n["afterLowTB"], n["afterHighTB"])} sau dedup nếu NAS dedup tương đương '
           f'({_tb(n["logicNowTB"])} đang có + {_tb(n["growth12mLogicTB"])} tăng thêm trước dedup). Bằng {pct(n["pctOfPoolsLow"], n["pctOfPoolsHigh"])} tổng dung lượng {_tb(n["poolsTotalTB"], 0)} của các disk pool liên quan.</div>'
           f'<div>Chỉ backup mới ghi sang NAS; dung lượng cũ chỉ trả lại khi bản backup hết hạn. Giả định chuyển mọi bản sao ở mọi disk pool; bản sao không có ngày hết hạn không bao giờ được trả. '
           f'Cận dưới của khoảng sau dedup theo tỷ lệ dedup trung bình của pool, cận trên khi policy không dedup được; pool loại khác tính hệ số 1. '
           f'Tăng mỗi ngày sau khi chuyển = tăng hiện tại trừ phần của policy chọn; chưa đủ lịch sử hoặc không tăng thì không tính.</div></div>')
    inputs = ('<div class="chart-card-title" style="margin-top:8px;">Giả định đầu vào</div>' + _table(["Thông số", "Giá trị"], [
        ["Policy chuyển ra NAS", esc(", ".join(x.split("|", 1)[-1] for x in i["policies"]) or "—")],
        ["Disk pool chuyển đi", esc(", ".join(x.split("|", 1)[-1] for x in i["pools"]) or "Tự động theo policy")],
        ["Dung lượng NAS dự kiến", f"{vn(i['nasCapacityTB'], 1)} TB" if i["nasCapacityTB"] else "Không nhập"],
        ["Tỷ lệ dedup NAS", f"{vn(i['nasRatio'], 1)}:1"], ["Ngày bắt đầu chuyển", "/".join(reversed(i["start"].split("-")))],
        ["Tăng trưởng dữ liệu", f"{vn(i['growthPctYear'], 1)}%/năm" if i["growthPctYear"] is not None else "Theo xu hướng"]],
        cls="appendix-table", widths=["40%", "60%"]))
    return (head + inputs + figure
            + _table(["Disk pool", "Hiện tại", "Chuyển ra NAS", "Sau khi chuyển", "TB/ngày", "Ngày tới HWM · đầy 100%"], prow, cls="appendix-table", widths=["14%", "19%", "19%", "19%", "8%", "21%"])
            + '<div class="chart-card-title" style="margin-top:8px;">Dung lượng trả lại kho chính theo thời gian</div>'
            + _table(["Mốc", "Trước dedup", "Sau dedup (ước tính)"], rel, cls="appendix-table num-table", widths=["40%", "30%", "30%"]) + nas + "</div>")


def _appendix(r: Dict[str, Any]) -> str:
    fj, cov = r.get("failedJobs") or [], r.get("coverage") or {}
    jobs = fj[:APPENDIX_MAX]
    jrows = [[esc(str(j["jobId"])), _t(j["startTime"]), esc(j["client"] or "—"), esc(j.get("ip") or "—"), esc(j["policy"] or "—"),
              esc(j["schedule"] or "—"), f"<b>{j['status']}</b>", esc(j["statusText"])] for j in jobs]
    unprot = cov.get("unprotectedVms") or []
    vrows = [[esc(v["vm"]), esc(v["vcenterKey"] or "—"), esc(v["cluster"] or "—"), esc(v.get("ip") or "—"), vn(v.get("vcpu"), 0),
              vn(v.get("ramGB"), 0), vn(v.get("diskGB"), 0)] for v in unprot[:APPENDIX_MAX]] if cov.get("available") else []
    rest = lambda n, what: (f'<div class="small-note">Còn {vn(n - APPENDIX_MAX, 0)} {what} — xem file Excel.</div>' if n > APPENDIX_MAX else "")   # noqa: E731
    return f"""
  <div class="section">
    <div class="section-title">Phụ lục A. Job backup lỗi trong kỳ ({vn(len(fj), 0)} job{f', hiển thị {APPENDIX_MAX} job gần nhất' if len(fj) > APPENDIX_MAX else ''})</div>
    {_table(["Job ID", "Bắt đầu", "Client", "IP", "Policy", "Lịch", "Mã", "Mô tả"], jrows, cls="appendix-table",
            widths=["8%", "10%", "17%", "11%", "16%", "12%", "6%", "20%"])}{rest(len(fj), "job")}
  </div>
  <div class="section">
    <div class="section-title">Phụ lục B. VM đang chạy chưa có backup ({vn(len(unprot), 0)} VM{f', hiển thị {APPENDIX_MAX} VM lớn nhất' if len(unprot) > APPENDIX_MAX else ''})</div>
    {_table(["VM", "vCenter", "Cluster", "IP", "vCPU", "RAM (GB)", "Disk (GB)"], vrows, cls="appendix-table")}{rest(len(unprot), "VM")}
  </div>"""


def _css() -> str:
    return f"""
/* .section-sub is kept with its title only: with the next table / figure it made a 42-45 mm block (> 15 % of a page) */
.sec-num {{ display:inline-block; min-width:16px; height:16px; line-height:16px; border-radius:3px; background:{COLORS['primary']}; color:#fff; font-size:9px; text-align:center; margin-right:6px; padding:0 3px; }}
.chart-card {{ overflow:hidden; box-sizing:border-box; max-width:100%; padding:6px 8px; }}
.num-table td:not(:first-child), .num-table th:not(:first-child) {{ text-align:right; }}
.rec-cell {{ background:{COLORS['surface']}; border:1px solid {COLORS['divider']}; border-radius:5px; padding:5px 7px; }}
.rec-label {{ font-size:7.4px; font-weight:700;   color:{COLORS['muted']}; margin-bottom:2px; }}
.decision-action {{ color:{COLORS['muted']}; font-size:7.8px; margin-top:1px; line-height:1.4; }}
.appendix-table, .decision-table {{ table-layout:fixed; }}
.appendix-table th, .appendix-table td {{ font-size:7.6px; padding:3px 5px; }}
.appendix-table td, .decision-table td {{ overflow-wrap:anywhere; }}
.decision-table th, .decision-table td {{ font-size:7.6px; padding:3px 5px; vertical-align:top; }}
.sched-grid th, .sched-grid td {{ font-size:7.6px; padding:3px 3px; }}
.read-box {{ background:{COLORS['surface']}; border:1px solid {COLORS['border']}; border-radius:6px; padding:6px 10px; font-size:8.4px; }}
.read-box div {{ margin:2px 0; }}
"""


def _number_sections(body: str) -> str:
    """Section numbers follow the order the sections are printed (a section left out never leaves a hole)."""
    it = iter(range(1, 100))
    return re.sub(r'(<span class="sec-num">)#(</span>)', lambda m: f"{m.group(1)}{next(it)}{m.group(2)}", body)


def render_backup_technical_html(brief: Dict[str, Any], rep: Dict[str, Any], dr: Optional[Dict[str, Any]], scope_label: str,
                                 appendix: bool = True, logo_data_url: Optional[str] = None, servers: Optional[List[Dict[str, Any]]] = None,
                                 offload: Optional[Dict[str, Any]] = None) -> str:
    """Technical Backup report: half-page summary (headline, four numbers, decision line) → "Đọc báo cáo này" → every proposal → the detail
    sections of the backup analysis → Khôi phục & DR → appendices (failed jobs, VMs without backup: at most APPENDIX_MAX rows each).
    `brief` = `backup.brief.backup_brief(rep, dr, ...)`, so the headline, tiles and proposals read exactly as in the Executive report."""
    generated = now_str()
    days = (rep.get("period") or {}).get("days") or 7
    logo = f'<img class="cover-logo" src="{esc(logo_data_url)}" alt="logo"/>' if logo_data_url else ""
    notes = "".join(f'<div class="small-note">{esc(t)}</div>' for t in brief["emptyReasons"] if t != brief["systems"]["empty"] and t.rstrip(".") not in brief["headline"])
    body = (_proposals_html(brief) + _daily(rep) + _schedule(rep) + _failures(rep) + _clients(rep) + _coverage(rep, appendix) + _storage(rep) + _sizes(rep)
            + _policies(rep) + _nas_html(offload) + (_dr_html(brief, dr) if brief["systems"]["read"] else "") + _findings(rep) + (_appendix(rep) if appendix else ""))
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{base_css('Báo cáo backup — kỹ thuật', generated)}{exec_visual_css()}{_css()}</style></head>
<body>
  <div class="cover-header">
    <div><div class="cover-title">Báo cáo Backup — Kỹ thuật</div>
    <div class="cover-sub">Chi tiết kỹ thuật · {esc(scope_label)} · {days} ngày · {esc(generated.split(' ')[-1])}</div></div>{logo}
  </div>
  {_brief_html(brief)}{_tiles(brief)}{notes}
  <div class="section"><div class="section-title">Đọc báo cáo này</div>{_read_box(rep, servers or [])}</div>
  {_number_sections(body)}
</body></html>"""


_NO_DR = object()


def build_backup_pdf(rep: Dict[str, Any], servers: Optional[List[Dict[str, Any]]] = None, scope_label: str = "", logo_data_url: Optional[str] = None,
                     appendix: bool = True, view: str = "technical", dr: Any = _NO_DR, brief: Optional[Dict[str, Any]] = None,
                     offload: Optional[Dict[str, Any]] = None) -> bytes:
    """`view` = "technical" (default) or "executive". `dr` = `dr.service.report` (None = the read failed); left out, the DR section and
    the two system tiles are dropped (callers that never read DR data). `brief` defaults to `backup_brief(rep, dr)`; callers that filter
    by Owner pass their own (`osc_active`, `no_system`). `offload` = `backup.service.offload` (NAS what-if): the Technical report prints it
    (candidate policies, plus the scenario of the chosen policies), the Executive one adds a card for a chosen scenario."""
    with_dr = dr is not _NO_DR
    dr = dr if with_dr else None
    brief = brief or backup_brief(rep, dr, with_dr=with_dr)
    html = (render_backup_executive_html(brief, rep, dr, scope_label, logo_data_url, offload) if view == "executive"
            else render_backup_technical_html(brief, rep, dr, scope_label, appendix, logo_data_url, servers, offload))
    return html_to_pdf_bytes(html)
