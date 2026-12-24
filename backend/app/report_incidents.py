"""PDF "Sự cố & SLA" (A4, HSC) — numbers from events.report.build (also the Excel and the ISO A.5.24-A.5.27 evidence).

  Tổng kết → 1 Theo nguồn / hệ thống / đối tượng → 2 Danh sách sự cố → 3 Thay đổi → 4 SLA hệ thống"""
from typing import Any, Dict

from .events.models import STATUS_LABELS
from .events.report import PDF_ROWS, minutes, record_note, sla_pass_pct, vn_time
from .pdf_kit import base_css, data_table as _table, esc, exec_visual_css, html_to_pdf_bytes, level_pill, name_ip_cell, now_str, stat_tiles_html, vn as _vn
from .shared.levels import LEVEL_TEXT, worst as _worst

_EMPTY = '<div class="small-note">Không có.</div>'


def _more(total: int, shown: int) -> str:
    return f'<div class="small-note">Còn {_vn(total - shown)} dòng — xem bản Excel.</div>' if total > shown else ""


def _groups(st) -> str:
    def block(title, rows, head):
        return (f"<div class='small-note'>{esc(title)}</div>" + _table(head, rows, (1, 2, 3, 4)) if rows else "")
    cols = ["Sự cố", "Vượt ngưỡng", "MTTA", "MTTR"]
    row = lambda r: [_vn(r["incidents"]), _vn(r["crit"]), minutes(r["mttaMin"]), minutes(r["mttrMin"])]  # noqa: E731
    top = [[name_ip_cell((t["ci"] or {}).get("name"), (t["ci"] or {}).get("ip")), _vn(t["incidents"])] for t in st["topCis"]]
    return (block("Theo nguồn", [[esc(r["label"]), *row(r)] for r in st["bySource"]], ["Nguồn", *cols])
            + block("Theo hệ thống", [[esc(r["label"]), *row(r)] for r in st["bySystem"]], ["Hệ thống", *cols])
            + (_table(["Đối tượng nhiều sự cố nhất", "Sự cố"], top, (1,)) if top else "")) or _EMPTY


def _incidents(inc, total: int) -> str:
    items = inc["items"]
    if not items:
        return _EMPTY
    rows = [[level_pill(i["level"]), f"#{i['id']}", esc(i["title"]), name_ip_cell((i["ci"] or {}).get("name"), (i["ci"] or {}).get("ip")), esc(i["sourceLabel"]),
             esc(vn_time(i["openedAt"])), esc(STATUS_LABELS.get(i["status"], i["status"])), esc(i["ticketRef"] or "")] for i in items[:PDF_ROWS]]
    return (_table(["Mức", "Mã", "Sự cố", "Đối tượng", "Nguồn", "Mở lúc (giờ VN)", "Trạng thái", "Phiếu SDP"], rows)
            + _more(total if inc["truncated"] else len(items), PDF_ROWS))


def _changes(c) -> str:
    if not c["total"]:
        return _EMPTY
    kinds = _table(["Loại thay đổi", "Số lần"], [[esc(r["label"]), _vn(r["count"])] for r in c["byKind"]], (1,))
    rows = [[esc(vn_time(x["at"])), esc(x["kindLabel"]), esc(x["user"] or ""), esc(x["object"] or ""), esc(x.get("ip") or ""), esc(x["message"] or "")]
            for x in c["items"][:PDF_ROWS]]
    return kinds + _table(["Thời điểm (giờ VN)", "Loại", "Người thực hiện", "Đối tượng", "IP", "Nội dung"], rows) + _more(c["total"], len(rows))


def _sla(s) -> str:
    if s is None:
        return '<div class="small-note">SLA chỉ tính cho báo cáo theo tháng.</div>'
    if s["noData"]:
        return f'<div class="small-note">{esc(record_note(s))}</div>'
    if not s["items"]:
        return _EMPTY
    rows = [[level_pill(r["level"]), f"<b>{esc(r['code'])}</b> {esc(r['name'])}", _vn(r["criticality"]), _vn(r["target"], 2), _vn(r["availability"], 3),
             _vn(r["downtimeMinutes"]), _vn(r["maintenanceMinutes"]), _vn(r["incidents"])] for r in s["items"]]
    note = f'<div class="small-note">{esc(record_note(s))}</div>' if record_note(s) else ""
    return note + _table(["Mức", "Hệ thống", "Mức QT", "Mục tiêu (%)", "Khả dụng (%)", "Gián đoạn (phút)", "Bảo trì (phút)", "Sự cố"], rows, (2, 3, 4, 5, 6, 7))


def render_html(d: Dict[str, Any], username: str) -> str:
    generated = now_str()
    st = d["stats"]
    month = st["byMonth"][-1] if st["byMonth"] else {}
    levels = [i["level"] for i in d["incidents"]["items"] if i["status"] != "resolved"]
    worst = _worst(*levels) if levels else "ok"
    pct = sla_pass_pct(d)
    tiles = stat_tiles_html([
        {"label": "Sự cố trong kỳ", "value": _vn(st["total"]), "sub": f"{_vn(sum(r['crit'] for r in st['bySource']))} vượt ngưỡng · {_vn(st['open'])} chưa đóng", "cls": "na"},
        {"label": "MTTA", "value": minutes(month.get("mttaMin")), "sub": "tháng cuối kỳ", "cls": "na"},
        {"label": "MTTR", "value": minutes(month.get("mttrMin")), "sub": "tháng cuối kỳ", "cls": "na"},
        {"label": "Thay đổi vCenter", "value": _vn(d["changes"]["total"]), "sub": "", "cls": "na"},
        {"label": "Hệ thống đạt SLA", "value": "—" if pct is None else f"{_vn(pct, 1)}%", "sub": "" if pct is not None else "chỉ báo cáo tháng", "cls": "na"}])
    scope = f" · {esc(d['ownerScope'])}" if d["ownerScope"] else ""
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{base_css('Sự cố & SLA', generated)}{exec_visual_css()}</style></head>
<body>
  <div class="cover-header"><div>
    <div class="eyebrow">Infrastructure Capacity Ops · Sự cố &amp; SLA · {esc(generated.split(' ')[-1])}</div>
    <div class="cover-title" style="margin-bottom:6px;">Sự cố &amp; SLA {esc(d['label'])}{scope}</div>
    <div class="meta-row"><span>Trạng thái sự cố tính tại thời điểm xuất ({esc(vn_time(d['generatedAt']))}), không phải cuối kỳ</span><span>Lập bởi: <b>{esc(username)}</b></span></div>
  </div></div>
  <div class="exec-brief {worst}">
    <div class="exec-brief-head"><span class="status-pill {worst}">{esc(LEVEL_TEXT[worst])}</span><span class="exec-brief-title">Tổng kết</span></div>
    <div class="stat-row" style="margin-bottom:0;">{tiles}</div>
  </div>
  <div class="section"><div class="section-title">1. Thống kê theo nguồn, hệ thống, đối tượng</div>{_groups(st)}</div>
  <div class="section"><div class="section-title">2. Danh sách sự cố mở trong kỳ</div>{_incidents(d['incidents'], st['total'])}</div>
  <div class="section"><div class="section-title">3. Thay đổi trên vCenter</div>{_changes(d['changes'])}</div>
  <div class="section"><div class="section-title">4. SLA hệ thống</div>{_sla(d['sla'])}</div>
</body></html>"""


def build_pdf(d: Dict[str, Any], username: str) -> bytes:
    return html_to_pdf_bytes(render_html(d, username))
