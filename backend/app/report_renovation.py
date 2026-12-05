"""PDF "Cải tạo văn phòng — chi phí IT" (A4, same frame as the other spend reports).

  Tổng kết (cảnh báo → quyết định) → 1 Cơ cấu ba khối → 2 Báo giá theo khối → 3 So sánh lịch sử theo chỉ số →
  4 Chi tiết theo nhóm chi phí
Numbers come from routers.spend_renovations.build_detail (the same dict as the web page and the Excel).
"""
import datetime as dt
from typing import Any, Dict, Optional

from .pdf_kit import (_base_css, bar_rows_html, _exec_visual_css, _now_str, _stat_tiles_html, data_table, esc, html_to_pdf_bytes,
                      short_date, vn)
from .report_spend import _css, _pill, _table, money_short
from .spend import renovation as rv
from .spend.fiscal import today_vn
from .spend.service import money_vn

KIND = rv.KIND_LABELS


def _kpi_text(v: Optional[int]) -> str:
    return "không có số liệu" if v is None else money_vn(v)


def _summary(d: Dict[str, Any]) -> str:
    comp = d["comparison"]
    alerts = [a for ws in rv.WORKSTREAMS for a in comp[ws]["alerts"]]
    worst = "bad" if any(a["level"] == "crit" for a in alerts) else ("warn" if alerts or d["warnings"] else "ok")
    word = {"bad": "CẢNH BÁO", "warn": "THEO DÕI", "ok": "AN TOÀN"}[worst]
    total = sum(comp[ws]["total"] or 0 for ws in rv.WORKSTREAMS)
    items = [esc(a["message"]) for a in alerts] + [esc(w) for w in d["warnings"]]
    lst = "".join(f'<li class="rec-sum-item"><span class="rec-num">{i}</span><span class="rec-sum-text">{t}</span></li>'
                  for i, t in enumerate(items, 1)) or '<li class="rec-sum-item"><span class="rec-sum-text">Không có chênh lệch vượt ngưỡng ±15% so với lịch sử.</span></li>'
    tiles = _stat_tiles_html([{"label": rv.WS_LABELS[ws], "value": money_short(comp[ws]["total"]),
                               "sub": f"{_kpi_text(comp[ws]['kpi'][comp[ws]['mainKpi']])} {rv.KPI_LABELS[comp[ws]['mainKpi']]}"
                               if comp[ws]["kpi"][comp[ws]["mainKpi"]] is not None else "chưa tính được chỉ số",
                               "cls": "warn" if comp[ws]["alerts"] else "na"} for ws in rv.WORKSTREAMS] +
                             [{"label": "Tổng 3 khối", "value": money_short(total or None), "sub": "trước VAT"}])
    headline = (f"Dự án {d['floor']} ({d['year']}): tổng chi phí IT {money_vn(total)} trước VAT"
                f"{', ' + str(d['nodes']) + ' node' if d['nodes'] else ''}{', cấu hình ' + d['configTags'] if d['configTags'] else ''}.")
    return f"""
  <div class="exec-brief {worst}">
    <div class="exec-brief-head">{_pill(word, worst)}<span class="exec-brief-title">Tổng kết — chênh lệch &amp; quyết định</span></div>
    <div class="exec-brief-headline">{esc(headline)}</div>
    <ol class="rec-sum">{lst}</ol>
    <div class="stat-row" style="margin-bottom:0;">{tiles}</div>
  </div>"""


def _structure(d: Dict[str, Any]) -> str:
    comp = d["comparison"]
    total = sum(comp[ws]["total"] or 0 for ws in rv.WORKSTREAMS)
    if total:
        rows = [(rv.WS_LABELS[ws], (comp[ws]["total"] or 0) / total, money_short(comp[ws]["total"]),
                 f"{_kpi_text(comp[ws]['kpi'][comp[ws]['mainKpi']])} {rv.KPI_LABELS[comp[ws]['mainKpi']]} · {vn(100 * (comp[ws]['total'] or 0) / total)}% tổng")
                for ws in rv.WORKSTREAMS]
        body = bar_rows_html(rows, 16)
    else:  # no cost entered yet: show what is still missing per block
        body = _table(["Khối", "Chi phí", "Gói báo giá", "Dự án lịch sử"],
                      [[esc(rv.WS_LABELS[ws]), "chưa có", f"{len((d.get('vendors', {}).get(ws) or {}).get('columns', []))} nhà cung cấp",
                        f"{len(comp[ws]['history'])} dự án"] for ws in rv.WORKSTREAMS], td_style="padding:4mm 2mm")
    return f"""
  <div class="section"><div class="section-title">1. Cơ cấu chi phí ba khối</div>{body}</div>"""


def _vendors(d: Dict[str, Any]) -> str:
    rows = []
    for ws in rv.WORKSTREAMS:
        v = d.get("vendors", {}).get(ws)
        if not v:
            rows.append([esc(rv.WS_LABELS[ws]), "—", "Chưa có gói báo giá", ""])
            continue
        for c in v["columns"]:
            rows.append([esc(rv.WS_LABELS[ws]), esc(v["request"]), esc(c["label"]) + (" " + _pill("Được chọn", "ok") if c["id"] == v["selected"] else ""),
                         esc(money_vn(c["subtotal"]))])
    return f"""
  <div class="section"><div class="section-title">2. Báo giá theo khối</div>
    <div class="section-sub">Tổng trước VAT của từng nhà cung cấp (tên viết tắt).</div>
    {_table(["Khối", "Gói", "Nhà cung cấp", "Trước VAT"], rows, (3,))}</div>"""


def _history(d: Dict[str, Any]) -> str:
    comp = d["comparison"]
    blocks = ""
    for ws in rv.WORKSTREAMS:
        c = comp[ws]
        main = c["mainKpi"]
        rows = [[f"<b>{esc(d['floor'])} ({d['year']}) — dự án này</b>", esc(d["configTags"] or "—"), esc(money_vn(c["total"])),
                 f"<b>{esc(_kpi_text(c['kpi'][main]))}</b>"]]
        for h in c["history"]:
            rows.append([esc(h["label"]), esc(h["config"] or "—") + ("" if h["sameConfig"] else " " + _pill("khác cấu hình", "na")),
                         esc(money_vn(h["total"])) if h["total"] is not None else "không có số liệu", esc(_kpi_text(h["kpi"][main]))])
        dev = f"{'+' if c['deviationPct'] >= 0 else ''}{vn(c['deviationPct'], 1)}%" if c["deviationPct"] is not None else "—"
        blocks += (f'<div class="section-sub"><b>{esc(rv.WS_LABELS[ws])}</b> — trung vị lịch sử {esc(_kpi_text(c["median"]))} '
                   f'{esc(rv.KPI_LABELS[main])}, dự án này {esc(dev)}.</div>'
                   + _table(["Dự án", "Cấu hình", "Tổng", rv.KPI_LABELS[main]], rows, (2, 3)) + '<div style="height:8px"></div>')
    return f"""
  <div class="section"><div class="section-title">3. So sánh lịch sử theo chỉ số</div>
    <div class="section-sub">Lịch sử dùng thực chi (không có thì báo giá trúng). Chỉ số = ROUNDUP(tổng / số node hoặc số phòng họp VC).
    Ngưỡng cảnh báo ±15% so với trung vị các dự án cùng cấu hình.</div>{blocks}</div>"""


def _groups(d: Dict[str, Any]) -> str:
    comp = d["comparison"]
    out = ""
    for ws in rv.WORKSTREAMS:
        c = comp[ws]
        heads = [h["label"] for h in c["history"]]
        rows = []
        for r in c["rows"]:
            if r["current"] is None and not any(v is not None for v in r["history"]):
                continue
            dev = r["deviationPct"]
            rows.append([esc(r["name"]), esc(money_vn(r["current"])) if r["current"] is not None else "—"] +
                        [esc(money_vn(v)) if v is not None else "—" for v in r["history"]] +
                        [_pill(f"{dev:+.0f}%", "bad" if abs(dev) > 15 else "ok") if dev is not None else "—"])
        if rows:
            out += (f'<div class="section-sub"><b>{esc(rv.WS_LABELS[ws])}</b></div>' +
                    _table(["Nhóm chi phí", f"{d['floor']} ({d['year']})"] + heads + ["So trung vị"], rows,
                           tuple(range(1, len(heads) + 2))) + '<div style="height:8px"></div>')
    return f"""
  <div class="section"><div class="section-title">4. Chi tiết theo nhóm chi phí</div>{out or '<div class="small-note">Chưa có số liệu.</div>'}</div>"""


def _it_body(d: Dict[str, Any]) -> str:
    m, c = d["money"], d["compare"]
    scale = _table(["Chỉ số quy mô", "Giá trị"], [[esc(x["name"]), esc(vn(x["value"]))] for x in d["scale"]], (1,))
    kinds = _table(["Loại", "Số tiền"], [[esc(KIND[k]), esc(money_vn(m[k])) if m[k] is not None else "chưa có"]
                                         for k in ("estimate", "awarded", "actual")], (1,))
    note = ("Nguồn: Capex + hợp đồng + thanh toán. Dự toán / báo giá trúng trước VAT, thực chi theo thanh toán (sau VAT) — không quy đổi."
            if m.get("vatMixed") else "Nguồn: số nhập tay." if m["source"] == "manual" else "Nguồn: Capex + hợp đồng + thanh toán.")
    rows = [[esc(x["name"]), esc(money_vn(x["unit"])) if x["unit"] is not None else "—",
             esc(money_vn(x["median"])) if x["median"] is not None else "—",
             (f"{x['deviationPct']:+.1f}%".replace(".", ",") if x["deviationPct"] is not None else "—")] for x in c["metrics"]]
    return f"""
  <div class="section"><div class="section-title">1. Quy mô</div>{scale}</div>
  <div class="section"><div class="section-title">2. Chi phí</div><div class="section-sub">{esc(note)}</div>{kinds}</div>
  <div class="section"><div class="section-title">3. So sánh với dự án IT tương đồng</div>
    <div class="section-sub">Đơn giá = thực chi (không có thì báo giá trúng, dự toán) / giá trị chỉ số; ngưỡng ±{int(c['threshold'] * 100)}% so với trung vị.</div>
    {_table(["Chỉ số", "Đơn giá dự án này", "Trung vị dự án khác", "Chênh lệch"], rows, (1, 2, 3))}</div>"""


SERIALS_SHOWN = 5


def serials_text(serials: list, shown: Optional[int] = None) -> str:
    """Serial numbers joined; `shown` caps the list and appends "… +k"."""
    cut = serials if shown is None else serials[:shown]
    return ", ".join(cut) + (f" … +{len(serials) - len(cut)}" if len(cut) < len(serials) else "")


def _ms_status(m: Dict[str, Any], today: dt.date) -> str:
    if m["doneAt"]:
        return _pill("Xong", "ok")
    if m["overdue"]:
        return _pill("Quá hạn", "bad")
    due = dt.date.fromisoformat(m["dueDate"]) if m["dueDate"] else None
    return _pill("Sắp đến", "warn") if due and (due - today).days <= rv.MILESTONE_SOON_DAYS else "—"


def progress_html(d: Dict[str, Any], n: int) -> str:
    """Sections "Tiến độ" (phase, milestones, checklist) and "Tài liệu"; empty for a historical project (the page hides them)."""
    if d["isHistorical"]:
        return ""
    today = today_vn()
    strip = " › ".join(f"<b>{esc(p['label'])}</b>" if p["key"] == d["phase"] else esc(p["label"]) for p in d["phases"])
    ms = data_table(["Mốc", "Giai đoạn", "Hạn", "Xong", "Trạng thái"],
                    [[esc(m["name"]), esc(m["phaseLabel"]), esc(short_date(m["dueDate"])),
                      esc(f"{short_date(m['doneAt'])} · {m['doneBy'] or '—'}") if m["doneAt"] else "—", _ms_status(m, today)]
                     for m in d["milestones"]]) if d["milestones"] else '<div class="small-note">Chưa có mốc.</div>'
    chk = data_table(["Giai đoạn", "Tài liệu cần có", "Tình trạng"],
                     [[esc(rv.PHASE_LABELS[c["phase"]]), esc(c["label"]), _pill("Có", "ok") if c["done"] else _pill("Thiếu", "warn")]
                      for c in d["checklist"]]) if d["checklist"] else ""
    docs = data_table(["Loại", "Tiêu đề / số", "Ngày", "NCC", "Số tiền", "Serial", "Nguồn"],
                      [[esc(x["categoryLabel"]), esc(" · ".join(v for v in (x["title"], x["docNumber"]) if v) or "—"), esc(short_date(x["issuedOn"])),
                        esc(x["vendor"] or "—"), esc(money_vn(x["amount"])), esc(serials_text(x["serials"], SERIALS_SHOWN) or "—"),
                        esc(f"Hồ sơ {x['bundleCode']}" if x["bundleCode"] else "Tải lên")] for x in d["documents"]], (4,)) if d["documents"] \
        else '<div class="small-note">Chưa có tài liệu.</div>'
    return f"""
  <div class="section"><div class="section-title">{n}. Tiến độ</div><div class="section-sub">Giai đoạn: {strip}</div>{ms}
    <div style="height:8px"></div>{chk}</div>
  <div class="section"><div class="section-title">{n + 1}. Tài liệu</div>{docs}</div>"""


def render_it_html(d: Dict[str, Any], username: str) -> str:
    generated = _now_str()
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{_base_css('Hồ sơ dự án IT', generated)}{_exec_visual_css()}{_css()}</style></head>
<body>
  <div class="cover-header"><div>
    <div class="eyebrow">Infrastructure Capacity Ops · Chi phí &amp; Hợp đồng · {esc(generated.split(' ')[-1])}</div>
    <div class="cover-title" style="margin-bottom:6px;">Hồ sơ dự án IT — {esc(d['name'])}</div>
    <div class="meta-row"><span>Mã: <b>{esc(d['code'])}</b> · năm {d['year']}</span><span>Trạng thái: <b>{esc(d['statusLabel'])}</b></span>
      <span>Capex: <b>{esc(d['capex']['code']) if d['capex'] else 'không gắn'}</b></span><span>Lập bởi: <b>{esc(username)}</b></span></div>
  </div></div>
  {_it_body(d)}{progress_html(d, 4)}
</body></html>"""


def render_html(d: Dict[str, Any], username: str) -> str:
    if d["kind"] == "it":
        return render_it_html(d, username)
    generated = _now_str()
    scale = " · ".join(x for x in [f"{d['nodes']} node" if d["nodes"] else "", f"{d['headcount']} NS" if d["headcount"] else "",
                                   f"{d['vcRooms']} phòng VC" if d["vcRooms"] else ""] if x) or "chưa nhập quy mô"
    body = _summary(d) + _structure(d) + _vendors(d) + _history(d) + _groups(d) + progress_html(d, 5)
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{_base_css('Cải tạo văn phòng — chi phí IT', generated)}{_exec_visual_css()}{_css()}</style></head>
<body>
  <div class="cover-header"><div>
    <div class="eyebrow">Infrastructure Capacity Ops · Chi phí &amp; Hợp đồng · {esc(generated.split(' ')[-1])}</div>
    <div class="cover-title" style="margin-bottom:6px;">Cải tạo văn phòng {esc(d['floor'])} — chi phí IT</div>
    <div class="meta-row"><span>Dự án: <b>{esc(d['code'])}</b> · {esc(d['name'])}</span><span>Quy mô: <b>{esc(scale)}</b></span>
      <span>Số tiền: <b>VND, trước VAT</b></span><span>Lập bởi: <b>{esc(username)}</b></span></div>
  </div></div>
  {body}
</body></html>"""


def build_pdf(d: Dict[str, Any], username: str) -> bytes:
    return html_to_pdf_bytes(render_html(d, username))
