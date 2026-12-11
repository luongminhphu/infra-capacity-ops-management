"""PDF "Chẩn đoán lỗi backup" (A4, HSC) — N0a. Numbers from backup.service.diagnose_report; no AI text in the PDF."""
from typing import Any, Dict

from .pdf_kit import base_css, data_table as _table, esc, html_to_pdf_bytes, level_pill, now_str, short_date, vn as _vn
from .timeutil import parse_iso_to_vn_str as vn_time

CONF_LABEL = {"matched": "Khớp phạm vi + thời gian", "code_only": "Chỉ khớp mã lỗi", "current_only": "Trạng thái hiện tại, không chắc lúc lỗi"}
KIND_LABEL = {"pool": "Disk pool", "volume": "Volume", "trylog": "Try-log", "code": "Mã lỗi"}
TRYLOG_LINES = 10
SAMPLE_ROWS = 20


def _jobs_table(rows) -> str:
    return _table(["Client", "IP", "Policy", "Mã", "Kết thúc"],
                  [[esc(s.get("client") or "—"), esc(s.get("ip") or "—"), esc(s.get("policy") or "—"), _vn(s.get("status")), esc(vn_time(s.get("endTime")))]
                   for s in rows[:SAMPLE_ROWS]], (3,))


def _block(d: Dict[str, Any]) -> str:
    ev = "".join(
        f"<li><b>{esc(KIND_LABEL.get(e['kind'], e['kind']))}</b> · {esc(vn_time(e['measuredAt']) if e.get('measuredAt') else 'không có giờ đo')} · "
        f"<span class='small-note'>{esc(CONF_LABEL.get(e['confidence'], ''))}</span>"
        + (f"<pre>{esc(chr(10).join(e['text'].splitlines()[:TRYLOG_LINES]))}</pre>" if e["kind"] == "trylog" else f"<br>{esc(e['text'])}")
        + "</li>" for e in d["evidence"])
    codes = ", ".join(f"{c['code']} ({_vn(c['jobs'])} job) — {c['desc']}" for c in d["codes"])
    line = "".join(f"<li>{esc(vn_time(t['at']))} — {esc(t['text'])}</li>" for t in d["timeline"])
    return f"""<div class="section" style="page-break-inside:avoid;">
  <div class="section-title">{level_pill(d['level'])} {esc(d['cause'])}</div>
  <div class="meta-row"><span>Phạm vi: <b>{esc(d['groupLabel'])} · {esc(d['scope'])}</b></span><span>Độ tin cậy: <b>{esc(CONF_LABEL.get(d['confidence'], ''))}</b></span>
  <span>{_vn(d['jobs'])} job · {_vn(d['clients'])} client · nền {_vn(d['baseline'], 1)} job / ngày</span></div>
  <p class="small-note">Mã lỗi: {esc(codes)}</p>
  <p><b>Bằng chứng</b></p><ul>{ev}</ul>
  <p><b>Dòng thời gian</b></p><ul>{line}</ul>
  <p><b>Việc cần làm:</b> {esc(d['action'])}</p>
  {_jobs_table(d['sampleJobs'])}
</div>"""


def render_html(d: Dict[str, Any], username: str, scope_label: str = "") -> str:
    generated = now_str()
    t = d["totals"]
    day = short_date(d["day"])
    worst = d["diagnoses"][0]["level"] if d["diagnoses"] else ("warn" if t["failed"] else "ok")
    tiles = _table(["Job leaf", "Job lỗi", "Client lỗi"], [[_vn(t["leafJobs"]), _vn(t["failed"]), _vn(t["failedClients"])]], (0, 1, 2))
    sc = d["scattered"]
    scat = (_table(["Nhóm lỗi", "Job"], [[esc(g["label"]), _vn(g["jobs"])] for g in sc["byGroup"]], (1,)) + _jobs_table(sc["sampleJobs"])
            if sc["jobs"] else '<div class="small-note">Không có.</div>')
    meta = "".join(f"<span>{x}</span>" for x in (f"Phạm vi: <b>{esc(scope_label)}</b>" if scope_label else "", f"Lập bởi: <b>{esc(username)}</b>") if x)
    blocks = "".join(_block(x) for x in d["diagnoses"]) or '<div class="small-note">Không có cụm lỗi bất thường.</div>'
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{base_css('Chẩn đoán lỗi backup', generated)}
pre{{white-space:pre-wrap;font-size:8pt;margin:2px 0;}}</style></head>
<body>
  <div class="cover-header"><div>
    <div class="eyebrow">Infrastructure Capacity Ops · Backup · {esc(generated.split(' ')[-1])}</div>
    <div class="cover-title" style="margin-bottom:6px;">Chẩn đoán lỗi backup — ngày {esc(day)}</div>
    <div class="meta-row">{meta}</div>
  </div></div>
  <div class="section"><div class="section-title">{level_pill(worst)} Tổng kết</div><p>{esc(d['headline'])}</p>{tiles}</div>
  {blocks}
  <div class="section"><div class="section-title">Lỗi rải rác</div>{scat}</div>
</body></html>"""


def build_pdf(d: Dict[str, Any], username: str, scope_label: str = "") -> bytes:
    return html_to_pdf_bytes(render_html(d, username, scope_label))
