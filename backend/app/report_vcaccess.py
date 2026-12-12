"""PDF "Quyền quản trị vCenter" (A4, HSC) — numbers come from vcaccess.service.report; excel_vcaccess.py (also the A.8.2
evidence) reads the same dict, so the fixed limitation (`note`) and the "could not check" states are never dropped."""
from typing import Any, Dict

from .pdf_kit import base_css, data_table as _table, esc, html_to_pdf_bytes, level_pill, now_str, vn as _vn
from .timeutil import parse_iso_to_vn_str
from .vcaccess.text import ASSUMPTIONS, ico_text, principal_text, review_text, scope_text

def render_html(d: Dict[str, Any], username: str) -> str:
    generated = now_str()
    sm = d["summary"]
    kpi = _table([k["label"] for k in d["kpi"]], [[_vn(sm[k["key"]]) for k in d["kpi"]]], tuple(range(len(d["kpi"]))))
    vcs = _table(["vCenter", "Lần đọc", "Tài khoản ICO", "Kết quả kiểm", "Quyền / bậc A", "Phát hiện"],
                 [[esc(v["name"]), esc(parse_iso_to_vn_str(v["capturedAt"]) + (" (dữ liệu cũ)" if v["stale"] else "")), esc(v["icoUser"] or "—"), esc(ico_text(v)),
                   f"{_vn(v['counts']['person'])} / {_vn(v['counts']['tierA'])}", _vn(v["counts"]["findings"])] for v in d["vcenters"]], (4, 5)) \
        if d["vcenters"] else '<p class="small-note">Chưa có vCenter VMware nào.</p>'
    grants = _table(["vCenter", "Principal", "Role", "Bậc", "Phạm vi", "Lan xuống", "Xác nhận", "Phát hiện"],
                    [[esc(r["vcenterName"]), esc(principal_text(r)), esc(r["roleName"]), esc(r["tier"]), esc(scope_text(r)), "Có" if r["propagate"] else "Không",
                      esc(review_text(r)), esc(", ".join(c.split("-")[0] for c in r["findings"]) or "—")] for r in d["grants"]]) \
        if d["grants"] else '<p class="small-note">Không có quyền nào cần rà soát.</p>'
    found = _table(["Mức", "Quy tắc", "vCenter", "Đối tượng", "Chi tiết"],
                   [[level_pill(f["level"]) if f["level"] else "—", esc(f["rule"]), esc(f["vcenterName"]),
                     esc(f"{f['principal'] or '—'}" + (f" · {f['roleName']} · {f['entityPath'] or 'Toàn vCenter'}" if f["roleName"] else "")), esc(f["detail"])]
                    for f in d["findings"]]) if d["findings"] else '<p class="small-note">Không có phát hiện.</p>'
    builtin = _table(["vCenter", "Tài khoản hệ thống", "Role", "Xác nhận"],
                     [[esc(r["vcenterName"]), esc(principal_text(r)), esc(r["roleName"]), esc(review_text(r))] for r in d["builtin"]]) \
        if d["builtin"] else '<p class="small-note">Không có.</p>'
    rules = "".join(f"<li>{esc(k)}: {esc(v)}</li>" for k, v in d["rules"].items())
    notes = "".join(f"<li>{esc(n)}</li>" for n in (d["note"], *ASSUMPTIONS))
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{base_css('Quyền quản trị vCenter', generated)}</style></head>
<body>
  <div class="cover-header"><div>
    <div class="eyebrow">Infrastructure Capacity Ops · Quyền quản trị vCenter · {esc(generated.split(' ')[-1])}</div>
    <div class="cover-title" style="margin-bottom:6px;">Quyền quản trị trên các vCenter</div>
    <div class="meta-row"><span>Lập lúc: <b>{esc(generated)}</b></span><span>Xuất bởi: <b>{esc(username)}</b></span></div>
  </div></div>
  <div class="section"><div class="section-title">Tổng quan</div>{kpi}
    <div class="small-note">{_vn(sm['vcenters'])} vCenter · {_vn(sm['unread'])} chưa đọc được · {_vn(sm['stale'])} dữ liệu cũ · {_vn(sm['builtin'])} tài khoản hệ thống ({_vn(sm['builtinPending'])} chưa xác nhận).</div></div>
  <div class="section"><div class="section-title">Theo vCenter</div>{vcs}</div>
  <div class="section"><div class="section-title">Quyền cần rà soát</div>{grants}</div>
  <div class="section"><div class="section-title">Phát hiện</div>{found}<ul class="small-note">{rules}</ul></div>
  <div class="section"><div class="section-title">Tài khoản hệ thống của vCenter</div>{builtin}</div>
  <div class="section"><div class="section-title">Ghi chú</div><ul class="small-note">{notes}</ul></div>
</body></html>"""


def build_pdf(d: Dict[str, Any], username: str) -> bytes:
    return html_to_pdf_bytes(render_html(d, username))
