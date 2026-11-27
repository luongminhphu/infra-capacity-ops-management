"""PDF "Bảo vệ endpoint" (A4, HSC) — Sophos Central: coverage of server VMs, agent health, alerts of 30 days.
Numbers from endpoint.service.report, the same as the page and the Excel.

  Tổng kết → 1 VM chưa có agent → 2 Agent cần xử lý → 3 Cảnh báo 30 ngày"""
from typing import Any, Dict

from .pdf_kit import (base_css, data_table as _table, esc, exec_visual_css, html_to_pdf_bytes, level_pill as _pill, now_str,
                      stat_tiles_html, vn as _vn)


def _vm(v) -> str:
    if not v:
        return "—"
    return esc(v.get("name") or "—") + (f"<br><span class='small-note'>{esc(v['ip'])}</span>" if v.get("ip") else "")


def render_html(d: Dict[str, Any], username: str) -> str:
    generated = now_str()
    k = d["kpi"]
    worst = "crit" if k["alertsHigh"] else "bad" if k["vmsMissing"] or k["unhealthy"] or k["tamperOff"] else "warn" if k["stale"] else "ok"
    cov = "—" if k["coveragePct"] is None else f"{_vn(k['coveragePct'])} %"
    headline = (f"{cov} VM máy chủ có agent Sophos ({_vn(k['vmsProtected'])} có, {_vn(k['vmsMissing'])} thiếu); "
                f"{_vn(k['unhealthy'])} agent không khoẻ, {_vn(k['tamperOff'])} tắt tamper protection; "
                f"{_vn(k['alertsHigh'])} cảnh báo mức cao trong 30 ngày.")
    tiles = stat_tiles_html([
        {"label": "Độ phủ", "value": cov, "sub": f"{_vn(k['vmsMissing'])} VM thiếu agent", "cls": "bad" if k["vmsMissing"] else "ok"},
        {"label": "Agent", "value": _vn(k["endpoints"]), "sub": f"{_vn(k['stale'])} mất liên lạc > 7 ngày", "cls": "na"},
        {"label": "Không khoẻ", "value": _vn(k["unhealthy"]), "sub": f"{_vn(k['tamperOff'])} tắt tamper", "cls": "bad" if k["unhealthy"] else "ok"},
        {"label": "Cảnh báo 7 ngày", "value": _vn(k["alerts7d"]), "sub": f"{_vn(k['alertsHigh'])} mức cao / 30 ngày", "cls": "crit" if k["alertsHigh"] else "ok"}])
    sec1 = _table(["Mã đối soát", "Mức", "VM"], [[f"<span class='mono'>{esc(m['code'])}</span>", _pill(m["level"]), _vm(m["vm"])]
                                                 for m in d["missing"]]) \
        if d["missing"] else '<div class="small-note">Mọi VM máy chủ đang chạy đều có agent Sophos.</div>'
    bad = [e for e in d["endpoints"] if e["level"] != "ok"]
    sec2 = _table(["Endpoint", "VM", "Trạng thái", "Tamper", "Liên lạc cuối"],
                  [[esc(e["hostname"] or e["endpointId"]), _vm(e["vm"]), _pill(e["level"]), "Tắt" if e["tamper"] is False else "Bật",
                    esc((e["lastSeenAt"] or "—")[:10])] for e in bad]) if bad else '<div class="small-note">Mọi agent khoẻ.</div>'
    sec3 = _table(["Thời điểm", "Mức", "Máy", "Nội dung"],
                  [[esc((a["at"] or "")[:16].replace("T", " ")), _pill(a["level"]), _vm(a["vm"]) if a["vm"] else esc(a["hostname"] or "—"),
                    esc(a["description"] or a["type"] or "")] for a in d["alerts"]]) \
        if d["alerts"] else '<div class="small-note">Không có cảnh báo trong 30 ngày.</div>'
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{base_css('Bảo vệ endpoint', generated)}{exec_visual_css()}</style></head>
<body>
  <div class="cover-header"><div>
    <div class="eyebrow">Infrastructure Capacity Ops · Bảo vệ endpoint · {esc(generated.split(' ')[-1])}</div>
    <div class="cover-title" style="margin-bottom:6px;">Bảo vệ endpoint — Sophos Central</div>
    <div class="meta-row"><span>Agent: <b>{_vn(k['endpoints'])}</b></span><span>Phạm vi: <b>{esc(d.get('ownerScope') or 'toàn bộ')}</b></span>
      <span>Lập bởi: <b>{esc(username)}</b></span></div>
  </div></div>
  <div class="exec-brief {worst}">
    <div class="exec-brief-head">{_pill(worst)}<span class="exec-brief-title">Tổng kết — độ phủ, sức khoẻ agent, cảnh báo</span></div>
    <div class="exec-brief-headline">{esc(headline)}</div>
    <div class="stat-row" style="margin-bottom:0;">{tiles}</div>
  </div>
  <div class="section"><div class="section-title">1. VM máy chủ chưa có agent</div>{sec1}</div>
  <div class="section"><div class="section-title">2. Agent cần xử lý</div>{sec2}</div>
  <div class="section"><div class="section-title">3. Cảnh báo 30 ngày</div>{sec3}</div>
</body></html>"""


def build_pdf(d: Dict[str, Any], username: str) -> bytes:
    return html_to_pdf_bytes(render_html(d, username))
