"""PDF "Biên bản kiểm tra trước thay đổi" (A4, HSC) — numbers come from prechange.service.report (JSON-ready, as GET /api/prechange
returns it); the Excel file (excel_prechange.py) reads the same dict."""
from typing import Any, Dict, List

from .report_pdf import status_pill
from .pdf_kit import base_css, data_table as _table, esc, html_to_pdf_bytes, level_pill, now_str, vn as _vn
from .shared.levels import LEVEL_TEXT
from .timeutil import parse_iso_to_vn_str

VM_CAP = 300                                       # PDF appendix rows; the Excel file carries every VM
TYPE_TEXT = {"host": "Host", "cluster": "Cluster", "datastore": "Datastore"}
VERDICT_LEVEL = {"stop": "crit", "review": "warn", "ready": "ok"}
BACKUP_TEXT = {"ok": "Trong RPO", "late": "Quá RPO", "none": "Chưa có bản", "ambiguous": "Không xác định"}
LEVEL_LABEL = {"unknown": "Không kiểm được", "info": "Thông tin"}


def target_text(d: Dict[str, Any]) -> str:
    t = d["target"]
    return f"{TYPE_TEXT[t['type']]} {t['name']} ({t['vcenterKey']})"


def window_text(d: Dict[str, Any]) -> str:
    return f"{parse_iso_to_vn_str(d['from'])} → {parse_iso_to_vn_str(d['to'])} (giờ Việt Nam)"


def level_text(level: str) -> str:
    return LEVEL_LABEL.get(level) or LEVEL_TEXT.get(level, level)


def notes(d: Dict[str, Any]) -> List[str]:
    return [f"Số liệu tính đến {parse_iso_to_vn_str(d['dataAt']) if d.get('dataAt') else 'chưa rõ'}.", d["ownerScopeNote"], d["limitNote"]]


def backup_map(d: Dict[str, Any]) -> Dict[tuple, str]:
    return {(i["vm"], i["vcenterKey"]): BACKUP_TEXT.get(i["state"], "—") for i in d["backup"].get("items") or []}


def vm_rows(d: Dict[str, Any]) -> List[List[Any]]:
    """Plain cells (text / None) of the VM table: one list for the PDF appendix and the Excel sheet."""
    sys = {s["id"]: s["name"] for s in d["systems"]}
    bk = backup_map(d)
    return [[v["vm"], v["ip"], sys.get(v["system"]), v["host"], v["datastore"], "Bật" if v["powerOn"] else "Tắt",
             bk.get((v["vm"], v["vcenterKey"]), "—") if d["backup"]["checked"] and v["powerOn"] else "—"] for v in d["vms"]]


VM_HEAD = ["Tên VM", "IP", "Hệ thống", "Host", "Datastore", "Nguồn", "Backup"]


def _cap_line(c: Dict[str, Any]) -> str:
    parts = [f"Host còn lại: {_vn(c['remainingHosts'])}" + (f" (đã trừ host lớn nhất {c['droppedHost']})" if c.get("droppedHost") else "")]
    if c.get("remainingRamGB") is not None:
        parts.append(f"RAM còn lại: {_vn(c['remainingRamGB'])} GB")
    for k, label in (("cpuPct", "CPU"), ("ramPct", "RAM")):
        if c.get(k) is not None:
            parts.append(f"{label} / ngưỡng overcommit: {_vn(c[k], 1)} %")
    return " · ".join(parts)


def render_html(d: Dict[str, Any], username: str) -> str:
    generated = now_str()
    lv = VERDICT_LEVEL[d["verdict"]["code"]]
    empty = '<div class="small-note">Không có.</div>'
    reasons = "".join(f'<li style="margin-bottom:3px;">{level_pill(r["level"]) if r["level"] in LEVEL_TEXT else esc(level_text(r["level"]))} {esc(r["text"])}</li>'
                      for r in d["reasons"]) or "<li>Không có lưu ý nào.</li>"
    vms = vm_rows(d)[:VM_CAP]
    vmrows = _table(VM_HEAD, [[esc(c) if c not in (None, "") else "—" for c in r] for r in vms])
    more = f'<div class="small-note">Hiển thị {_vn(len(vms))} / {_vn(len(d["vms"]))} VM đầu; đủ danh sách trong file Excel.</div>' if len(d["vms"]) > VM_CAP else ""
    events = _table(["Mức", "Nguồn", "Sự cố / sự kiện"], [[level_pill(e["level"]) if e["level"] in LEVEL_TEXT else esc(e["level"]), esc(e.get("source") or "—"),
                                                          esc(e.get("title") or "—")] for e in d["events"]]) if d["events"] else empty
    wins = _table(["Cửa sổ", "Bắt đầu", "Kết thúc"], [[esc(w["title"]), esc(parse_iso_to_vn_str(w["startsAt"])), esc(parse_iso_to_vn_str(w["endsAt"]))]
                                                      for w in d["windows"]]) if d["windows"] else empty
    rec = _table(["Owner", "Cc", "Hệ thống", "Số VM"], [[esc(o["name"] or o["email"]) + f"<br>{esc(o['email'])}", esc(", ".join(o["cc"]) or "—"),
                                                        esc(", ".join(s["code"] for s in o["systems"])), _vn(len(o["vms"]))] for o in d["recipients"]], (3,)) if d["recipients"] else empty
    nr = d["noRecipient"]
    cap = f'<div class="section"><div class="section-title">Sức chứa</div><div>{esc(_cap_line(d["capacity"]))}</div></div>' if d.get("capacity") else ""
    bk_note = f'<div class="small-note">{esc(d["backup"]["note"])}</div>' if d["backup"].get("note") else ""
    sign = "".join(f'<td style="width:50%;height:60px;vertical-align:bottom;border:1px solid #CBD5E1;padding:6px;">{esc(x)}<br><span class="small-note">Họ tên, chữ ký, ngày</span></td>'
                   for x in ("Người kiểm tra", "Người duyệt (CAB)"))
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{base_css('Biên bản kiểm tra trước thay đổi', generated)}
.pc-notes{{margin:4px 0 0 14px;padding:0;font-size:9px}} .pc-reasons{{margin:4px 0 0 0;padding:0;list-style:none;font-size:10px}}</style></head>
<body>
  <div class="cover-header"><div>
    <div class="eyebrow">Infrastructure Capacity Ops · Kiểm tra trước thay đổi · {esc(generated.split(' ')[-1])}</div>
    <div class="cover-title" style="margin-bottom:6px;">Biên bản kiểm tra trước thay đổi</div>
    <div class="meta-row"><span>Mục tiêu: <b>{esc(target_text(d))}</b></span><span>Khung giờ: <b>{esc(window_text(d))}</b></span><span>Lập bởi: <b>{esc(username)}</b></span></div>
  </div></div>
  <div class="exec-brief {lv}" style="padding:8px 10px;">
    <div class="exec-brief-head">{status_pill({"text": d['verdict']['text'], "cls": lv})}<span class="exec-brief-title">Kết luận</span></div>
    <div class="exec-brief-headline">{esc(f"{_vn(len(d['vms']))} VM bị ảnh hưởng, {_vn(len(d['systems']))} hệ thống.")}</div>
    <ul class="pc-reasons">{reasons}</ul>
  </div>
  <ul class="pc-notes">{"".join(f"<li>{esc(x)}</li>" for x in notes(d))}</ul>
  {cap}
  <div class="section"><div class="section-title">VM bị ảnh hưởng ({_vn(len(d['vms']))})</div>{bk_note}{vmrows if vms else empty}{more}</div>
  <div class="section"><div class="section-title">Sự cố và sự kiện đang mở</div>{events}</div>
  <div class="section"><div class="section-title">Cửa sổ bảo trì trùng khung giờ</div>{wins}</div>
  <div class="section"><div class="section-title">Người nhận thông báo</div>{rec}
    {f'<div class="small-note">{esc(_vn(nr["vms"]))} VM / {esc(_vn(nr["systems"]))} hệ thống không có người nhận.</div>' if nr['vms'] or nr['systems'] else ''}</div>
  <div class="section" style="break-inside:avoid;"><div class="section-title">Xác nhận</div><table style="width:100%;border-collapse:collapse;"><tr>{sign}</tr></table></div>
</body></html>"""


def build_pdf(d: Dict[str, Any], username: str) -> bytes:
    return html_to_pdf_bytes(render_html(d, username))
