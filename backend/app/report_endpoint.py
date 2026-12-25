"""PDF "Bảo vệ endpoint" (A4, HSC) — Sophos Central: coverage of server VMs, agent health, alerts of 30 days.
Numbers from endpoint.service.report, the same as the page and the Excel.

  Tổng kết → 1 Mức bảo vệ → 2 VM chưa có agent → 3 Agent cần xử lý → 4 Cảnh báo 30 ngày"""
from typing import Any, Dict

from .pdf_kit import (bar_rows_html, base_css, data_table as _table, esc, exec_visual_css, html_to_pdf_bytes, level_pill as _pill, name_ip_cell,
                      now_str, stat_tiles_html, vn as _vn)


def _vm(v) -> str:
    return name_ip_cell(v.get("name"), v.get("ip")) if v else "—"


BY = {"mac": "MAC", "hostname": "tên máy", "fqdn": "FQDN", "ip": "IP", "ipam": "IPAM", "pin": "ghép tay"}
STATE = {"matched": "Đã ghép", "pinned": "Ghép tay", "ambiguous": "Nhiều ứng viên", "none": "Không ứng viên", "workstation": "Máy trạm",
         "pending": "Chưa tính"}


def match_text(m: Dict[str, Any]) -> str:
    """Plain text of an agent <-> VM match: state + how it was matched (pinned: by whom) or why not."""
    how = " · ".join(BY.get(x, x) for x in m["matchedBy"])
    if m["state"] == "pinned":
        how = f"bởi {m['pinnedBy']}" if m.get("pinnedBy") else how
    return f"{STATE.get(m['state'], m['state'])} — {how or m['reason'] or '—'}"


def render_html(d: Dict[str, Any], username: str) -> str:
    generated = now_str()
    k = d["kpi"]
    worst = "crit" if k["alertsActive"] else "bad" if k["vmsMissing"] or k["unhealthy"] or k["tamperOff"] else "warn" if k["stale"] else "ok"
    n = lambda v: "—" if v is None else _vn(v)       # vmsProtected / vmsMissing are None while the Sophos match is unknown
    cov = "—" if k["coveragePct"] is None else f"{_vn(k['coveragePct'])} %"
    headline = (f"{cov} VM máy chủ có agent Sophos ({n(k['vmsProtected'])} có, {n(k['vmsMissing'])} thiếu); "
                f"{_vn(k['unhealthy'])} agent không khoẻ, {_vn(k['tamperOff'])} tắt tamper protection; "
                f"{_vn(k['alertsActive'])} cảnh báo cần xử lý trong 30 ngày ({_vn(k['alertsHigh'])} mức cao, gồm cả đã chặn).")
    tiles = stat_tiles_html([
        {"label": "Độ phủ", "value": cov, "sub": f"{n(k['vmsMissing'])} VM thiếu agent", "cls": "bad" if k["vmsMissing"] else "ok"},
        {"label": "Agent", "value": _vn(k["endpoints"]), "sub": f"{_vn(k['stale'])} mất liên lạc > 7 ngày", "cls": "na"},
        {"label": "Không khoẻ", "value": _vn(k["unhealthy"]), "sub": f"{_vn(k['tamperOff'])} tắt tamper", "cls": "bad" if k["unhealthy"] else "ok"},
        {"label": "Cảnh báo 7 ngày", "value": _vn(k["alerts7d"]), "sub": f"{_vn(k['alertsActive'])} cần xử lý / {_vn(k['alertsHigh'])} mức cao (30 ngày)", "cls": "crit" if k["alertsActive"] else "ok"}])
    vms, eps = (k["vmsProtected"] or 0) + (k["vmsMissing"] or 0), k["endpoints"]
    cover = [(label, ok / n, f"{_vn(100 * ok / n)} %", f"{_vn(ok)} / {_vn(n)} {unit}") for label, ok, n, unit in (
        ("VM máy chủ có agent", k["vmsProtected"] or 0, vms if k["coveragePct"] is not None else 0, "VM"), ("Agent khoẻ", eps - k["unhealthy"], eps, "agent"),
        ("Tamper protection bật", eps - k["tamperOff"], eps, "agent"), ("Liên lạc trong 7 ngày", eps - k["stale"], eps, "agent")) if n]
    sec1 = _table(["Mã đối soát", "Mức", "VM"], [[f"<span class='mono'>{esc(m['code'])}</span>", _pill(m["level"]), _vm(m["vm"])]
                                                 for m in d["missing"]]) \
        if d["missing"] else f'<div class="small-note">{esc(d["note"])}</div>' if d.get("note") else '<div class="small-note">Mọi VM máy chủ đang chạy đều có agent Sophos.</div>'
    bad = [e for e in d["endpoints"] if e["level"] != "ok"]
    sec2 = _table(["Endpoint", "VM", "Ghép VM", "Trạng thái", "Tamper", "Liên lạc cuối"],
                  [[esc(e["hostname"] or e["endpointId"]), _vm(e["vm"]), esc(match_text(e["match"])),
                    _pill(e["level"]) + (f"<br><span class='small-note'>{esc(e['reason'])}</span>" if e.get("reason") else ""), "Tắt" if e["tamper"] is False else "Bật",
                    esc((e["lastSeenAt"] or "—")[:10])] for e in bad]) if bad else '<div class="small-note">Mọi agent khoẻ.</div>'
    sec3 = _table(["Thời điểm", "Mức", "Máy", "Nội dung"],
                  [[esc((a["at"] or "")[:16].replace("T", " ")), _pill(a["level"]), _vm(a["vm"]) if a["vm"] else esc(a["hostname"] or "—"),
                    esc(a["description"] or a["type"] or "") + (" <i>(đã chặn)</i>" if a.get("blocked") else "")] for a in d["alerts"]]) \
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
  <div class="section"><div class="section-title">1. Mức bảo vệ</div>{bar_rows_html(cover, 11) if cover else ''}</div>
  <div class="section"><div class="section-title">2. VM máy chủ chưa có agent</div>{sec1}</div>
  <div class="section"><div class="section-title">3. Agent cần xử lý</div>{sec2}</div>
  <div class="section"><div class="section-title">4. Cảnh báo 30 ngày</div>{sec3}</div>
</body></html>"""


def build_pdf(d: Dict[str, Any], username: str) -> bytes:
    return html_to_pdf_bytes(render_html(d, username))
