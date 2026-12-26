"""PDF "Khôi phục & DR" (A4, HSC) — ICO v2 G9d; evidence for ISO 27001 A.5.30 / A.8.13. Numbers from dr.service.report.

  Tổng kết → 1 Mức sẵn sàng → 2 Theo hệ thống → 3 VCSA → 4 Đĩa không nằm trong backup → 5 Sổ diễn tập"""
from typing import Any, Dict

from .pdf_kit import (bar_rows_html, data_table as _table, esc, html_to_pdf_bytes, level_or_unknown_pill, now_str, report_page, short_date,
                      stat_tiles_html, level_pill, vn as _vn)


def render_html(d: Dict[str, Any], username: str) -> str:
    generated = now_str()
    s = d["summary"]
    lv = [x["level"] for x in d["systems"] + d["vcsa"] if x["level"] != "na"]
    worst = next((x for x in ("crit", "bad", "warn") if x in lv), "ok")
    headline = (f"{_vn(s['critical'])} hệ thống mức 1–2: {_vn(s['noImmutable'])} thiếu bản backup immutable, {_vn(s['drillDue'])} cần diễn tập "
                f"khôi phục; {_vn(s['vcsaIssues'])} vCenter có vấn đề backup / sức khoẻ VCSA.")
    tiles = stat_tiles_html([
        {"label": "Hệ thống mức 1–2", "value": _vn(s["critical"]), "sub": f"trên {_vn(s['systems'])} hệ thống", "cls": "na"},
        {"label": "Thiếu immutable", "value": _vn(s["noImmutable"]), "sub": "hệ thống mức 1–2", "cls": "na"},
        {"label": "Cần diễn tập", "value": _vn(s["drillDue"]), "sub": "> 12 tháng, không đạt hoặc chưa có", "cls": "na"},
        {"label": "VCSA có vấn đề", "value": _vn(s["vcsaIssues"]), "sub": "", "cls": "na"}])
    sys_rows = _table(["Mức", "Hệ thống", "Mức QT · RPO", "VM có backup", "Immutable", "Quá RPO", "Diễn tập gần nhất", "Lý do"],
                      [[level_or_unknown_pill(x["level"]), f"<b>{esc(x['code'])}</b><br><span class='small-note'>{esc(x['name'])}</span>",
                        f"{x['criticality']} · {_vn(x['rpoHours'])} giờ", f"{_vn(x['protected'])} / {_vn(x['vms'])}", _vn(x["immutable"]), _vn(x["overRpo"]),
                        esc(f"{short_date(x['lastDrill']['on'])} · {x['lastDrill']['resultLabel']}") if x["lastDrill"] else "—",
                        esc("; ".join(x["reasons"]) or "—")] for x in d["systems"]], (3, 4, 5))
    vcsa = _table(["Mức", "vCenter", "Lịch", "Thành công gần nhất", "Lý do"],
                  [[level_or_unknown_pill(v["level"]), esc(v["vcenterKey"]), _vn(v["schedules"]), esc(short_date(v["lastSuccessAt"])),
                    esc("; ".join(v["reasons"]) or "—")] for v in d["vcsa"]], (2,))
    drills = _table(["Ngày", "Hệ thống", "VM", "Người thực hiện", "RTO (phút)", "Kết quả", "Biên bản"],
                    [[esc(short_date(x["on"])), esc(x["system"] or "—"), esc(x["vm"] or "—"), esc(x["performedBy"]), _vn(x["rtoMinutes"]),
                      esc(x["resultLabel"]), esc(x["evidence"] or "—")] for x in d["drills"]], (4,))
    gone = _table(["VM", "IP", "Hệ thống", "Đĩa", "GB", "Policy", "Kết luận"],
                  [[f"<b>{esc(r['vm'])}</b>", esc(r["ip"] or "—"), esc(r["system"] or "—"), esc(", ".join(f"{x['name']} ({x['why']})" for x in r["disks"])),
                    _vn(r["gb"]), esc(", ".join(r["policies"]) or "—"), esc(r["stateLabel"])] for r in d["disks"]["rows"]], (4,))
    empty = '<div class="small-note">Không có.</div>'
    vms, prot = sum(x["vms"] for x in d["systems"]), sum(x["protected"] for x in d["systems"])
    ready = [(label, ok / n, f"{_vn(100 * ok / n)} %", f"{_vn(ok)} / {_vn(n)} {unit}") for label, ok, n, unit in (
        ("VM có bản backup", prot, vms, "VM"),
        ("VM trong RPO", max(0, prot - sum(x["overRpo"] for x in d["systems"])), vms, "VM"),
        ("Có bản immutable (WORM)", s["critical"] - s["noImmutable"], s["critical"], "hệ thống mức 1–2"),
        ("Diễn tập khôi phục ≤ 12 tháng", s["critical"] - s["drillDue"], s["critical"], "hệ thống mức 1–2"),
        ("VCSA backup / sức khoẻ ổn", len(d["vcsa"]) - s["vcsaIssues"], len(d["vcsa"]), "vCenter")) if n]
    return report_page("dr", "Khôi phục &amp; DR theo mức quan trọng",
                       f"""<span>RPO theo mức: <b>{' / '.join(_vn(d['rpo'][k]) for k in sorted(d['rpo']))} giờ</b></span>{f'<span>Phạm vi: <b>{esc(d["ownerScope"])}</b></span>' if d.get('ownerScope') else ''}<span>Người lập: <b>{esc(username)}</b></span>""", f"""  <div class="exec-brief {worst}">
    <div class="exec-brief-head">{level_pill(worst)}<span class="exec-brief-title">Tổng kết</span></div>
    <div class="exec-brief-headline">{esc(headline)}</div>
    <div class="stat-row" style="margin-bottom:0;">{tiles}</div>
  </div>
  <div class="section"><div class="section-title">1. Mức sẵn sàng khôi phục</div>{bar_rows_html(ready, 11) if ready else empty}</div>
  <div class="section"><div class="section-title">2. Theo hệ thống</div>{sys_rows if d['systems'] else empty}</div>
  <div class="section"><div class="section-title">3. Backup &amp; sức khoẻ VCSA</div>{vcsa if d['vcsa'] else empty}</div>
  <div class="section"><div class="section-title">4. Đĩa không nằm trong backup VMware</div>{gone if d['disks']['rows'] else empty}<div class="small-note">{esc(d['disks']['note'])}</div></div>
  <div class="section"><div class="section-title">5. Sổ diễn tập khôi phục</div>{drills if d['drills'] else empty}</div>""", generated)


def build_pdf(d: Dict[str, Any], username: str) -> bytes:
    return html_to_pdf_bytes(render_html(d, username))
