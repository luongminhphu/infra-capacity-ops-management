"""PDF "Báo cáo vận hành tháng" (A4, HSC) — ICO v2 G10b. Numbers from monthly.service.build (each module's own function).

  Tổng kết → 1 Việc cần quyết định → 2 Sự cố → 3 Sức khoẻ → 4 Thay đổi → 5 Việc đang mở theo nguồn → 6 Khôi phục & DR, vòng đời
  → 7 Nhu cầu → 8 Đã dọn trong tháng → ô ký (documents/registry.py)"""
from typing import Any, Dict

from .pdf_kit import COLORS, data_table as _table, esc, html_to_pdf_bytes, level_pill, now_str, report_page, stat_tiles_html, svg_bar_chart, vn as _vn
from .shared.levels import LEVEL_TEXT, worst as _worst

_NA = '<div class="small-note">Không đọc được dữ liệu của phần này.</div>'
_EMPTY = '<div class="small-note">Không có.</div>'


def _min(v) -> str:
    return "—" if v is None else f"{_vn(v)} phút"


def _health(h) -> str:
    if h is None:
        return _NA
    rows = [[level_pill(x["level"]), esc(x["name"]), _vn(x["score"], 1), _vn(x["vms"])] for x in h["worstClusters"]]
    srows = [[level_pill(x["level"]), f"<b>{esc(x['code'])}</b> {esc(x['name'])}", _vn(x["score"], 1), _vn(x["vms"])] for x in h["worstSystems"]]
    return (f"<p>{_vn(h['clusters'])} cluster, điểm trung bình <b>{_vn(h['avg'], 1) if h['avg'] is not None else '—'}</b> / 100.</p>"
            + ("<div class='small-note'>Cluster điểm thấp nhất</div>" + _table(["Mức", "Cluster", "Điểm", "VM"], rows, (2, 3)) if rows else "")
            + ("<div class='small-note'>Hệ thống điểm thấp nhất</div>" + _table(["Mức", "Hệ thống", "Điểm", "VM"], srows, (2, 3)) if srows else ""))


def _incidents(i) -> str:
    if i is None:
        return _NA
    rows = [[esc(name), _vn(r["incidents"]), _vn(r["crit"]), _vn(r["open"]), _min(r["mttaMin"]), _min(r["mttrMin"])]
            for name, r in (("Tháng này", i["month"]), ("Tháng trước", i["prev"])) if r]
    t = i["trend"]
    chart = (f"<div class='small-note'>Số sự cố mở mới, {len(t)} tháng gần nhất</div>"
             + svg_bar_chart([x["label"] for x in t], [{"name": "Sự cố", "color": COLORS["series1"], "values": [x["incidents"] for x in t]}], width=690, height=130)) if len(t) > 1 else ""
    return chart + _table(["Kỳ", "Sự cố", "Vượt ngưỡng", "Còn mở", "Nhận việc (MTTA)", "Xử lý (MTTR)"], rows, (1, 2, 3, 4, 5)) if rows else chart or _EMPTY


MAX_DECISIONS = 6


def _decisions(rows, items) -> str:
    if rows is None:
        return _NA
    unread = [s["label"] for s in items.values() if s["error"]]
    more = f" Còn {_vn(len(rows) - MAX_DECISIONS)} nguồn khác ở mục 5." if len(rows) > MAX_DECISIONS else ""
    note = (f" Chưa đọc được: {esc(', '.join(unread))}." if unread else "") + more
    note = f"<div class='small-note'>{note.strip()}</div>" if note else ""
    if not rows:
        return note or "<div class='small-note'>Không có mục nào ở mức CẢNH BÁO hoặc VƯỢT NGƯỠNG.</div>"
    return _table(["Mức", "Vấn đề", "Đề nghị", "Quyết định, hạn"],
                  [[level_pill(r["level"]), f"<b>{esc(r['source'])}:</b> {esc(r['title'])}" + (f" và {_vn(r['more'])} mục khác" if r["more"] else ""),
                    esc(r["ask"]), '<div style="width:34mm;height:7mm"></div>'] for r in rows[:MAX_DECISIONS]]) + note


def _changes(c) -> str:
    if c is None:
        return _NA
    if not c["total"]:
        return _EMPTY
    return _table(["Loại thay đổi", "Số lần"], [[esc(r["label"]), _vn(r["count"])] for r in c["byKind"]], (1,))


def _items(items) -> str:
    if items is None:
        return _NA
    rows = []
    quiet = []
    for s in items.values():
        n = s["counts"]
        if not (s["error"] or any(n.values())):
            quiet.append(s["label"])
            continue
        top = "<br>".join(f"{level_pill(t['level'])} {esc(t['title'])}" for t in s["top"]) or "—"
        rows.append([esc(s["label"]), "lỗi đọc" if s["error"] else _vn(n["crit"]), "" if s["error"] else _vn(n["bad"]),
                     "" if s["error"] else _vn(n["warn"]), top])
    return ((_table(["Nguồn", LEVEL_TEXT["crit"], LEVEL_TEXT["bad"], LEVEL_TEXT["warn"], "Mục nặng nhất"], rows, (1, 2, 3)) if rows else "")
            + (f"<div class='small-note'>Không có mục đang mở: {esc(', '.join(quiet))}.</div>" if quiet else ""))


def _dr_lifecycle(dr, lc) -> str:
    rows = []
    if dr:
        rows += [["Hệ thống mức 1–2", _vn(dr["critical"])], ["Thiếu bản immutable", _vn(dr["noImmutable"])],
                 ["Cần diễn tập khôi phục", _vn(dr["drillDue"])], ["vCenter có vấn đề backup VCSA", _vn(dr["vcsaIssues"])]]
    if lc:
        bad = lambda k: _vn(lc[k]["crit"] + lc[k]["bad"])  # noqa: E731
        rows += [["Phiên bản hết / sắp hết hỗ trợ (mức cao)", bad("lifecycle")], ["Host thiếu bản vá VMSA (mức cao)", bad("vmsa")],
                 ["Chứng chỉ TLS sắp / đã hết hạn (mức cao)", bad("certs")]]
    return _table(["Chỉ số", "Số"], rows, (1,)) if rows else _NA


def _demand(dm) -> str:
    if dm is None:
        return _NA
    names = {"new_vm": "Cấp mới VM", "resize": "Đổi cấu hình", "decommission": "Thu hồi"}
    rows = [[names[k], _vn(dm[k]["requests"]), _vn(dm[k]["vms"]), _vn(dm[k]["vcpu"]), _vn(dm[k]["ramGB"]), _vn(dm[k]["diskGB"])]
            for k in names if k in dm and dm[k]["requests"]]
    return _table(["Loại yêu cầu", "Yêu cầu", "VM", "vCPU", "RAM (GB)", "Disk (GB)"], rows, (1, 2, 3, 4, 5)) if rows else _EMPTY


def _cleaned(c) -> str:
    if c is None:
        return _NA
    if not (c["byKind"] or c["reverted"]):
        return _EMPTY
    rows = [[esc(k["label"]), _vn(k["count"]), _vn(k["saving"]), _vn(k["savingUnsure"]), _vn(k["fileGb"], 1) if k["fileGb"] else "—"] for k in c["byKind"]]
    if rows:
        rows.append(["<b>Tổng</b>", _vn(c["count"]), f"<b>{_vn(c['saving'])}</b>", _vn(c["savingUnsure"]), _vn(c["fileGb"], 1) if c["fileGb"] else "—"])
    late = (f"<p>Trong số đã xác nhận có {_vn(c['lateSaving'])} đ / tháng là đĩa của VM gỡ từ các tháng trước, tháng này mới quét thấy đã xoá.</p>"
            if c["lateSaving"] else "")
    gone = f"<p>{_vn(c['unsureCount'])} VM rời danh sách nhưng chưa có gì xác nhận, không tính vào cột Số.</p>" if c["unsureCount"] else ""
    back = f"<p>{_vn(c['reverted'])} mục dọn trước đây đã quay lại, bớt {_vn(c['revertedSaving'])} đ / tháng.</p>" if c["reverted"] else ""
    return ((_table(["Việc đã dọn", "Số", "Đã xác nhận (đ / tháng)", "Chưa kiểm được (đ / tháng)", "File (GB)"], rows, (1, 2, 3, 4)) if rows else "") + late + gone + back
            + "<div class='small-note'>Mức mỗi tháng theo đơn giá showback nội bộ, không phải tiền mặt. Chưa kiểm được: VM đã rời vCenter nhưng chưa có căn cứ là đĩa đã xoá.</div>")


def render_html(d: Dict[str, Any], username: str) -> str:
    generated = now_str()
    items = d.get("items") or {}
    levels = [lv for s in items.values() for lv in ("crit", "bad", "warn") if s["counts"][lv]]
    worst = _worst(*levels) if levels else "ok"
    inc = (d.get("incidents") or {}).get("month") or {}
    prev = (d.get("incidents") or {}).get("prev")
    h = d.get("health") or {}
    tiles = stat_tiles_html([
        {"label": "Điểm sức khoẻ TB", "value": _vn(h["avg"], 1) if h.get("avg") is not None else "—", "sub": f"{_vn(h.get('clusters') or 0)} cluster", "cls": "na"},
        {"label": "Sự cố trong tháng", "value": _vn(inc.get("incidents") or 0), "sub": f"tháng trước {_vn(prev['incidents'])}" if prev else "", "cls": "na"},
        {"label": "Thay đổi vCenter", "value": _vn((d.get("changes") or {}).get("total") or 0), "sub": "", "cls": "na"},
        {"label": "Mục mức cao đang mở", "value": _vn(sum(s["counts"]["crit"] + s["counts"]["bad"] for s in items.values())), "sub": "", "cls": "na"}])
    return report_page("monthly", f"""Báo cáo vận hành tháng {esc(d['label'])}""",
                       f"""<span>Sự cố, thay đổi, nhu cầu: trong tháng; việc đang mở, DR, vòng đời: lúc lập báo cáo</span><span>Người lập: <b>{esc(username)}</b></span>""", f"""  <div class="exec-brief {worst}">
    <div class="exec-brief-head">{level_pill(worst)}<span class="exec-brief-title">Tổng kết</span></div>
    <div class="exec-brief-headline">{esc(d['headline'])}</div>
    <div class="stat-row" style="margin-bottom:0;">{tiles}</div>
  </div>
  <div class="section"><div class="section-title">1. Việc cần quyết định</div>{_decisions(d.get('decisions'), d.get('items'))}</div>
  <div class="section"><div class="section-title">2. Sự cố</div>{_incidents(d.get('incidents'))}</div>
  <div class="section"><div class="section-title">3. Điểm sức khoẻ</div>{_health(d.get('health'))}</div>
  <div class="section"><div class="section-title">4. Thay đổi trên vCenter</div>{_changes(d.get('changes'))}</div>
  <div class="section"><div class="section-title">5. Việc đang mở theo nguồn</div>{_items(d.get('items'))}</div>
  <div class="section"><div class="section-title">6. Khôi phục &amp; DR, vòng đời &amp; bảo mật</div>{_dr_lifecycle(d.get('dr'), d.get('lifecycle'))}</div>
  <div class="section"><div class="section-title">7. Nhu cầu hạ tầng (ServiceDesk)</div>{_demand(d.get('demand'))}</div>
  <div class="section"><div class="section-title">8. Đã dọn trong tháng</div>{_cleaned(d.get('cleaned'))}</div>""", generated)


def build_pdf(d: Dict[str, Any], username: str) -> bytes:
    return html_to_pdf_bytes(render_html(d, username))
