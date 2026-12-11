"""PDF "Kế hoạch nâng cấp theo đợt" (A4, HSC) — numbers come from rollout.service.detail (JSON-ready, as GET /api/rollout/{id} returns
it); the Excel file (excel_rollout.py) reads the same dict."""
from itertools import groupby
from typing import Any, Dict, List

from .pdf_kit import base_css, data_table as _table, esc, html_to_pdf_bytes, level_pill, now_str, vn as _vn
from .timeutil import parse_iso_to_vn_str

SCOPES = {"esxi": "ESXi", "firmware": "Firmware Dell", "both": "ESXi và firmware"}
STATUS = {"active": "Đang thực hiện", "closed": "Đã đóng"}
STATE = {"done": "Đã xong", "pending": "Đang chờ", "unconfirmed": "Chưa xác nhận", "skipped": "Bỏ qua", "failed": "Lỗi"}
STATE_LEVEL = {"done": "ok", "unconfirmed": "warn", "failed": "bad"}
KPI = (("total", "Tổng host"), ("done", "Đã xong"), ("pending", "Đang chờ"), ("unconfirmed", "Chưa xác nhận"), ("skipped", "Bỏ qua"), ("failed", "Lỗi"))
NOTE = "ICO không thực thi nâng cấp — chỉ lập lịch và theo dõi."


def vn_time(iso: Any) -> str:
    return parse_iso_to_vn_str(iso)


def target_text(t: Dict[str, Any]) -> str:
    esxi = t.get("esxi")
    parts = [f"ESXi {esxi.get('line') or '?'}" + (f" build {esxi['build']}" if esxi.get("build") else "")] if esxi else []
    return "; ".join(parts + [f"{f['component']} → {f['target']}" for f in t.get("firmware") or []])


def plan_info(d: Dict[str, Any]) -> List[List[Any]]:
    p = d["plan"]
    return [["Kế hoạch", p["title"]], ["Phạm vi", SCOPES.get(p["scope"], p["scope"])], ["Trạng thái", STATUS.get(p["status"], p["status"])],
            ["Người tạo", p.get("createdBy") or "—"], ["Ngày tạo", vn_time(p["createdAt"])], ["Lưu ý", NOTE]]


def host_rows(d: Dict[str, Any]) -> List[Dict[str, Any]]:
    """One flat dict of plain text per plan host: shared by the PDF tables and the Excel sheet."""
    return [{"wave": i["wave"], "night": parse_iso_to_vn_str(i["startsAt"], "%d/%m/%Y"), "start": vn_time(i["startsAt"]), "end": vn_time(i["endsAt"]),
             "from": parse_iso_to_vn_str(i["startsAt"], "%H:%M"), "to": parse_iso_to_vn_str(i["endsAt"], "%H:%M"),
             "vcenter": i["vcenterKey"], "cluster": i.get("cluster") or "Host đơn lẻ", "host": i.get("currentHost") or i["host"],
             "reasons": "; ".join(r.get("text") or "" for r in i["reasons"]), "esxi": ((i["target"].get("esxi") or {}).get("build") or ""),
             "firmware": "; ".join(f"{f['component']} → {f['target']}" for f in i["target"].get("firmware") or []),
             "target": target_text(i["target"]), "state": i["state"], "stateText": STATE.get(i["state"], i["state"]),
             "stateReasons": "; ".join(i.get("stateReasons") or []), "note": i.get("note") or ""} for i in d["items"]]


def _state_cell(h: Dict[str, Any]) -> str:
    lv = STATE_LEVEL.get(h["state"])
    return (level_pill(lv) + " " if lv else "") + esc(h["stateText"]) + (f"<br><span class='small-note'>{esc(h['stateReasons'])}</span>" if h["stateReasons"] else "")


def render_html(d: Dict[str, Any], username: str) -> str:
    generated = now_str()
    p, pr = d["plan"], d["progress"]
    kpi = _table([label for _, label in KPI], [[_vn(pr[k]) for k, _ in KPI]], tuple(range(len(KPI))))
    runbook = "".join(f"<li>{esc(s)}</li>" for s in d["runbook"])
    hosts = host_rows(d)
    waves = ""
    for wave, grp in groupby(hosts, key=lambda h: h["wave"]):
        rows = list(grp)
        body = [[esc(h["host"]), esc(h["cluster"]), esc(h["from"] + "–" + h["to"]),
                 esc(h["reasons"] or "—") + (f"<br><span class='small-note'>Đích: {esc(h['target'])}</span>" if h["target"] else ""),
                 _state_cell(h), esc(h["note"] or "—")] for h in rows]
        waves += (f'<div class="section"><div class="section-title">Đợt {wave} · {esc(rows[0]["night"])} · '
                  f'{esc(rows[0]["from"])}–{esc(rows[-1]["to"])} · {_vn(len(rows))} host</div>'
                  f'{_table(["Host", "Cluster", "Giờ", "Lý do lúc lập và đích", "Trạng thái", "Ghi chú"], body)}</div>')
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{base_css('Kế hoạch nâng cấp theo đợt', generated)}
.ro-runbook{{margin:4px 0 0 16px;padding:0;font-size:10px}}</style></head>
<body>
  <div class="cover-header"><div>
    <div class="eyebrow">Infrastructure Capacity Ops · Kế hoạch nâng cấp · {esc(generated.split(' ')[-1])}</div>
    <div class="cover-title" style="margin-bottom:6px;">{esc(p['title'])}</div>
    <div class="meta-row"><span>Phạm vi: <b>{esc(SCOPES.get(p['scope'], p['scope']))}</b></span><span>Trạng thái: <b>{esc(STATUS.get(p['status'], p['status']))}</b></span>
      <span>Tạo: <b>{esc(vn_time(p['createdAt']))}{esc(' bởi ' + p['createdBy']) if p.get('createdBy') else ''}</b></span><span>Xuất bởi: <b>{esc(username)}</b></span></div>
    <div class="small-note">{esc(NOTE)}</div>
  </div></div>
  <div class="section"><div class="section-title">Tiến độ</div>{kpi}</div>
  <div class="section"><div class="section-title">Runbook</div><ol class="ro-runbook">{runbook}</ol></div>
  {waves}
</body></html>"""


def build_pdf(d: Dict[str, Any], username: str) -> bytes:
    return html_to_pdf_bytes(render_html(d, username))
