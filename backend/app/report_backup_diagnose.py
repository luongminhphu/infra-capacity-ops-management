"""PDF "Chẩn đoán lỗi backup" (A4, HSC) — N0a. Numbers from backup.service.diagnose_report; no AI text in the PDF."""
from typing import Any, Dict

from .backup.status_codes import GROUP_SHORT
from .pdf_kit import base_css, data_table as _table, esc, html_to_pdf_bytes, level_pill, now_str, short_date, stat_tiles_html, vn as _vn
from .report_pdf import COLORS, svg_bar_chart
from .timeutil import parse_iso_to_vn_str as vn_time

CONF_LABEL = {"matched": "Bằng chứng đúng chỗ, đúng lúc lỗi", "code_only": "Chỉ khớp mã lỗi", "current_only": "Trạng thái hiện tại, không chắc lúc lỗi"}
KIND_LABEL = {"pool": "Disk pool", "volume": "Volume", "trylog": "Nhật ký job", "code": "Mã lỗi", "flex": "Phần cứng Flex"}
SAMPLE_ROWS = 20


def _jobs_table(rows) -> str:
    return _table(["Client", "IP", "Policy", "Mã", "Kết thúc"],
                  [[esc(s.get("client") or "—"), esc(s.get("ip") or "—"), esc(s.get("policy") or "—"), _vn(s.get("status")), esc(vn_time(s.get("endTime")))]
                   for s in rows[:SAMPLE_ROWS]], (3,))


def _history_html(d: Dict[str, Any]) -> str:
    """Last 14 days + the viewed day: chart of failed jobs and the table behind it."""
    h = d["history"]
    chart = svg_bar_chart([short_date(x["day"])[:5] for x in h], [{"name": "Job lỗi", "color": COLORS["series1"], "values": [x["failed"] for x in h]}],
                          width=690, height=150)
    rows = []
    for x in h:
        cells = [esc(short_date(x["day"])), _vn(x["leafJobs"]), _vn(x["failed"]), _vn(x["failedClients"]), esc(GROUP_SHORT.get(x["topGroup"], "—"))]
        rows.append([f"<b>{c}</b>" for c in cells] if x["day"] == d["day"] else cells)
    return chart + _table(["Ngày", "Job", "Lỗi", "Client lỗi", "Nhóm chính"], rows, (1, 2, 3))


def kind_label(d: Dict[str, Any]) -> str:
    return f"Kéo dài {d['persistDays']} ngày" if d.get("kind") == "persistent" else "Vượt mức nền"


READING = ("<ul><li><b>Cụm lỗi</b>: ít nhất 5 job lỗi cùng nhóm và phạm vi (storage unit hoặc media server) và gấp đôi mức nền, "
           "hoặc 3 client lỗi trong 2 giờ. Cụm không vượt mức nền là lỗi <i>kéo dài</i> (số ngày có lỗi cùng phạm vi trong 14 ngày trước). Mức nền = số lỗi trung bình mỗi ngày trong 14 ngày trước.</li>"
           "<li><b>Độ tin cậy</b>: <i>Bằng chứng đúng chỗ, đúng lúc lỗi</i> — số đo gần giờ lỗi; <i>Chỉ khớp mã lỗi</i> — chỉ có mã; "
           "<i>Trạng thái hiện tại</i> — số đo lúc khác, chưa chắc là nguyên nhân.</li>"
           "<li><b>Giới hạn</b>: một job thử lại thành công không tính là lỗi; giờ theo giờ Việt Nam; nhật ký job (try-log) chỉ có cho một phần job lỗi.</li></ul>")


def _block(d: Dict[str, Any]) -> str:
    ev = "".join(
        f"<li><b>{esc(KIND_LABEL.get(e['kind'], e['kind']))}</b> · {esc(vn_time(e['measuredAt']) if e.get('measuredAt') else 'không có giờ đo')} · "
        f"<span class='small-note'>{esc(CONF_LABEL.get(e['confidence'], ''))}</span>"
        + (f"<pre>{esc(e['text'])}</pre>" if e["kind"] == "trylog" else f"<br>{esc(e['text'])}")
        + "</li>" for e in d["evidence"])
    codes = ", ".join(f"{c['code']} ({_vn(c['jobs'])} job) — {c['desc']}" for c in d["codes"])
    line = "".join(f"<li>{esc(vn_time(t['at']))} — {esc(t['text'])}</li>" for t in d["timeline"])
    # only the head is kept together: a whole diagnosis (evidence + timeline + sample jobs) can be most of a page, and
    # keeping it whole left a gap whose size followed the demo clock (test_pdf_fill failed late in the Vietnam day)
    return f"""<div class="section"><div style="page-break-inside:avoid;">
  <div class="section-title">{level_pill(d['level'])} {esc(d['cause'])}</div>
  <div class="meta-row"><span>Phạm vi: <b>{esc(d['groupLabel'])} · {esc(d['scope'])}</b></span><span>Độ tin cậy: <b>{esc(CONF_LABEL.get(d['confidence'], ''))}</b></span>
  <span>{esc(kind_label(d))}</span><span>{_vn(d['jobs'])} job · {_vn(d['clients'])} client · nền {_vn(d['baseline'], 1)} job / ngày</span></div>
  <p class="small-note">Mã lỗi: {esc(codes)}</p></div>
  <p style="break-after:avoid;"><b>Bằng chứng</b></p><ul>{ev}</ul>
  <p style="break-after:avoid;"><b>Dòng thời gian</b></p><ul>{line}</ul>
  <p><b>Việc cần làm:</b> {esc(d['action'])}</p>
  {_jobs_table(d['sampleJobs'])}
</div>"""


def render_html(d: Dict[str, Any], username: str, scope_label: str = "") -> str:
    generated = now_str()
    t = d["totals"]
    day = short_date(d["day"])
    worst = d["diagnoses"][0]["level"] if d["diagnoses"] else ("warn" if t["failed"] else "ok" if t["leafJobs"] else "")
    tiles = stat_tiles_html([{"label": "Job leaf", "value": _vn(t["leafJobs"]), "sub": "", "cls": "na"},
                             {"label": "Job lỗi", "value": _vn(t["failed"]), "sub": "", "cls": "na"},
                             {"label": "Client lỗi", "value": _vn(t["failedClients"]), "sub": "", "cls": "na"}])
    sc = d["scattered"]
    scat = (_table(["Nhóm lỗi", "Job"], [[esc(g["label"]), _vn(g["jobs"])] for g in sc["byGroup"]], (1,)) + _jobs_table(sc["sampleJobs"])
            if sc["jobs"] else '<div class="small-note">Không có.</div>')
    meta = "".join(f"<span>{x}</span>" for x in (f"Phạm vi: <b>{esc(scope_label)}</b>" if scope_label else "", f"Lập bởi: <b>{esc(username)}</b>", esc(d.get("scopeNote") or "")) if x)
    blocks = "".join(_block(x) for x in d["diagnoses"]) or '<div class="small-note">Không có cụm lỗi bất thường.</div>'
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{base_css('Chẩn đoán lỗi backup', generated)}
pre{{white-space:pre-wrap;font-size:8pt;margin:2px 0;}}</style></head>
<body>
  <div class="cover-header"><div>
    <div class="eyebrow">Infrastructure Capacity Ops · Backup · {esc(generated.split(' ')[-1])}</div>
    <div class="cover-title" style="margin-bottom:6px;">Chẩn đoán lỗi backup — ngày {esc(day)}</div>
    <div class="meta-row">{meta}</div>
  </div></div>
  <div class="section"><div class="section-title">{level_pill(worst) if worst else ""} Tổng kết</div><p>{esc(d['headline'])}</p><div class="stat-row">{tiles}</div></div>
  <div class="section"><div class="section-title">14 ngày gần nhất</div>{_history_html(d)}</div>
  <div class="section"><div class="section-title">Cách đọc</div>{READING}</div>
  {blocks}
  <div class="section"><div class="section-title">Lỗi rải rác</div>{scat}</div>
</body></html>"""


def build_pdf(d: Dict[str, Any], username: str, scope_label: str = "") -> bytes:
    return html_to_pdf_bytes(render_html(d, username, scope_label))
