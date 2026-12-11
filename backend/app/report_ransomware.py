"""PDF "Sẵn sàng chống ransomware" (A4, HSC) — numbers come from ransomware.service.report (JSON-ready dict); the Excel file
(excel_ransomware.py, also the A.8.7 evidence) reads the same rows, so coverage and unmeasured reasons are never dropped."""
from typing import Any, Dict, List

from .pdf_kit import base_css, data_table as _table, esc, html_to_pdf_bytes, level_pill, name_ip_cell, now_str, vn as _vn
from .ransomware.calc import GROUPS

NO_SCORE = "Chưa đủ dữ liệu"
STATE = {"late": "Trễ RPO", "failed": "Backup lỗi", "none": "Chưa có backup", "ambiguous": "Trùng tên"}
KPI = (("systems", "Hệ thống"), ("ready", "Sẵn sàng"), ("attention", "Cần chú ý"), ("noData", NO_SCORE), ("noVms", "Không có VM bật"))
PASS_WHEN = {"worm": "VM đang bật có backup và có ít nhất một bản WORM còn hạn",
             "rpo": "VM đang bật có backup mới nhất trong ngưỡng RPO theo mức quan trọng",
             "drill": "Diễn tập gần nhất trong 12 tháng: đạt 1, một phần 0,5, không đạt 0; mức 3+ chưa diễn tập = không áp dụng",
             "sophos": "VM có agent Sophos sức khoẻ tốt, không tắt chống can thiệp, liên lạc trong 7 ngày",
             "patch": "VM có agent Patch Manager Plus còn liên lạc (không phải mức vá)",
             "ssh": "Host ESXi chạy VM của hệ thống tắt SSH và ESXi Shell (ngoại lệ đã duyệt = đạt)"}
COMPONENTS = (("worm", "WORM"), ("rpo", "RPO"), ("drill", "Diễn tập"), ("sophos", "Sophos"), ("patch", "PMP"), ("ssh", "SSH / Shell"))


def score_text(v: Any) -> str:
    return NO_SCORE if v is None else _vn(v, 1)


def coverage_text(s: Dict[str, Any]) -> str:
    c = s["coverage"]
    return f"Đo được {_vn(c['measured'])} / {_vn(c['applicable'])} thành phần"


def group_score(s: Dict[str, Any], key: str) -> Any:
    return next(g["score"] for g in s["groups"] if g["key"] == key)


def item_text(key: str, i: Dict[str, Any]) -> str:
    """One failing object as plain text (without the IP: the VM rows carry it in its own column)."""
    if key == "ssh":
        return f"SSH: {i['ssh']}; Shell: {i['shell']}"
    if i.get("reason"):
        return i["reason"]
    return (STATE.get(i.get("state"), "Không đạt") + ("" if i.get("immutable") else "; chưa có bản bất biến")) if key in ("rpo", "worm") else "Không đạt"


def failing(s: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Flat failing items of one system: component, object, vCenter, IP (VMs only), detail."""
    return [{"component": c["label"], "object": i["vm"] if "vm" in i else i["host"], "vcenter": i.get("vcenterKey") or "", "ip": i.get("ip") or "",
             "detail": item_text(c["key"], i)} for c in s["components"] for i in c["items"]]


def problem(s: Dict[str, Any]) -> bool:
    return s["score"] is None or s["level"] != "ok"


def _level_cell(s: Dict[str, Any]) -> str:
    return level_pill(s["level"]) if s["level"] else esc(NO_SCORE)


def render_html(d: Dict[str, Any], username: str) -> str:
    generated = now_str()
    sm = d["summary"]
    kpi = _table([label for _, label in KPI], [[_vn(sm[k]) for k, _ in KPI]], tuple(range(len(KPI))))
    rows = [[esc(s["code"]), esc(s["name"]), _vn(s["criticality"]), esc(score_text(group_score(s, "recover"))), esc(score_text(group_score(s, "prevent"))),
             esc(score_text(s["score"])), _level_cell(s), esc(coverage_text(s))] for s in d["systems"]]
    table = _table(["Mã", "Hệ thống", "Mức", "Khôi phục", "Chống lây", "Điểm chung", "Mức", "Độ phủ"], rows, (2, 3, 4, 5)) if rows else '<p class="small-note">Không có hệ thống.</p>'
    detail = ""
    for s in (x for x in d["systems"] if problem(x)):
        unm = "".join(f"<li>{esc(u['label'])}: {esc(u.get('reason') or 'chưa đo được')}</li>" for u in s["unmeasured"])
        fl = failing(s)
        comp = _table(["Thành phần", "Đối tượng", "vCenter", "Chi tiết"], [[esc(f["component"]), name_ip_cell(f["object"], f["ip"]), esc(f["vcenter"]), esc(f["detail"])] for f in fl]) if fl else ""
        notes = "".join(f"<li>{esc(n)}</li>" for n in
                        [f"{c['label']}: {_vn(c['p'] * 100)} % đạt" for c in s["components"] if c["state"] == "measured" and c["p"] < 1 and not c["items"]] + s["notes"])
        detail += (f'<div class="section"><div class="section-title">{esc(s["code"])} · {esc(s["name"])} · {esc(score_text(s["score"]))}</div>'
                   f'<div class="small-note">{esc(coverage_text(s))}</div>'
                   + (f'<div class="small-note">Chưa đo được:</div><ul class="small-note">{unm}</ul>' if unm else "") + comp
                   + (f'<ul class="small-note">{notes}</ul>' if notes else "") + "</div>")
    notes = "".join(f"<li>{esc(n)}</li>" for n in d["notes"])
    method = _table(["Nhóm", "Thành phần", "Trọng số", "Đạt khi"], [[esc(g), esc(c), _vn(w), esc(PASS_WHEN[k])] for _gk, g, defs in GROUPS for k, c, w in defs], (2,))
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{base_css('Sẵn sàng chống ransomware', generated)}</style></head>
<body>
  <div class="cover-header"><div>
    <div class="eyebrow">Infrastructure Capacity Ops · Sẵn sàng chống ransomware · {esc(generated.split(' ')[-1])}</div>
    <div class="cover-title" style="margin-bottom:6px;">Sẵn sàng chống ransomware theo hệ thống</div>
    <div class="meta-row"><span>Phạm vi: <b>{esc(d.get('ownerScope') or 'Toàn tổ chức')}</b></span><span>Lập lúc: <b>{esc(generated)}</b></span><span>Xuất bởi: <b>{esc(username)}</b></span></div>
  </div></div>
  <div class="section"><div class="section-title">Tổng quan</div>{kpi}</div>
  <div class="section"><div class="section-title">Điểm theo hệ thống</div>{table}</div>
  {detail}
  <div class="section"><div class="section-title">Cách tính</div>{method}
    <div class="small-note">Mỗi thành phần đạt / không áp dụng / chưa đo được. Chưa đo được (nguồn chưa khai, lỗi, dữ liệu cũ, đo được dưới 60 % đối tượng) không bao giờ tính là đạt: nhóm có thành phần chưa đo được, hoặc phần áp dụng dưới 60 % trọng số đầy đủ, thì không có điểm. Mức chung = mức xấu hơn của hai nhóm (≥ 85 an toàn, ≥ 70 theo dõi, ≥ 50 cảnh báo).</div></div>
  <div class="section"><div class="section-title">Ghi chú</div><ul class="small-note">{notes}</ul></div>
</body></html>"""


def build_pdf(d: Dict[str, Any], username: str) -> bytes:
    return html_to_pdf_bytes(render_html(d, username))
